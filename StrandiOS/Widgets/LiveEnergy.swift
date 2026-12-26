#if os(iOS)
import Foundation
import StrandAnalytics

@MainActor
final class LiveEnergy {
    static let shared = LiveEnergy()
    static let enabledKey = "liveActivity.estimatedEnergy.enabled"
    static let checkInDidChange = Notification.Name("liveActivity.estimatedEnergy.checkInDidChange")
    private static let checkInsKey = "liveActivity.estimatedEnergy.checkIns.v1"
    private static let interval: TimeInterval = 300
    static var isEnabled: Bool { UserDefaults.standard.bool(forKey: enabledKey) }

    private struct Reading {
        let day: String
        let charge: Double
        let raw: Double
        let updated: Date
        let sleepCeiling: Double
    }

    private var reading: Reading?
    private var deviceId: String?
    private var lastRequest: Date = .distantPast
    private var lastRevision: Int?
    private var inFlight = false

    private lazy var checkIns: [EnergyEstimate.CheckIn] = {
        guard let data = UserDefaults.standard.data(forKey: Self.checkInsKey) else { return [] }
        return (try? JSONDecoder().decode([EnergyEstimate.CheckIn].self, from: data)) ?? []
    }()
    private lazy var offset = EnergyEstimate.calibratedOffset(checkIns: checkIns)

    var checkInCount: Int { checkIns.count }
    var isCalibrated: Bool { offset != nil }

    func record(_ rating: Int, deviceId: String, now: Date = Date()) -> Bool {
        guard let reading, self.deviceId == deviceId,
              (0...100).contains(rating), (0...3600).contains(now.timeIntervalSince(reading.updated)) else { return false }
        let timeBand = Calendar.current.component(.hour, from: now) / 4
        var entries = checkIns
        entries.removeAll { $0.day == reading.day && $0.timeBand == timeBand }
        entries.append(.init(day: reading.day, timeBand: timeBand, charge: reading.charge,
                             sleepCeiling: reading.sleepCeiling,
                             estimate: reading.raw, rating: rating))
        let retained = Array(entries.suffix(360))
        guard let data = try? JSONEncoder().encode(retained) else { return false }
        UserDefaults.standard.set(data, forKey: Self.checkInsKey)
        checkIns = retained
        offset = EnergyEstimate.calibratedOffset(checkIns: retained)
        NotificationCenter.default.post(name: Self.checkInDidChange, object: nil)
        return true
    }

    func readingForBanner(deviceId: String) -> NOOPActivityAttributes.Energy? {
        guard self.deviceId == deviceId, let reading else { return nil }
        let level = min(reading.sleepCeiling, EnergyEstimate.clamp(reading.raw + (offset ?? 0)))
        return .init(level: Int(level.rounded(.down)), updated: reading.updated)
    }

    func needsRefresh(deviceId: String, revision: Int, now: Date) -> Bool {
        !inFlight && (self.deviceId != deviceId || lastRevision != revision
            || now.timeIntervalSince(lastRequest) >= Self.interval)
    }

    func refresh(from model: AppModel, now: Date) async -> Bool {
        let repo = model.repo
        let source = repo.deviceId
        let revision = repo.refreshSeq
        guard Self.isEnabled, needsRefresh(deviceId: source, revision: revision, now: now) else { return false }
        if deviceId != source { reading = nil }
        deviceId = source
        lastRequest = now
        lastRevision = revision
        inFlight = true
        defer { inFlight = false }

        let end = Int(now.timeIntervalSince1970)
        let offset = TimeZone.current.secondsFromGMT(for: now)
        let habitualMidsleep = model.habitualMidsleepCache
        let candidateNights = Dictionary(grouping: repo.sleeps.filter {
            $0.endTs > end - 86_400 && $0.endTs <= end && $0.effectiveStartTs < $0.endTs
        }) { session in
            Repository.localDayKey(Date(timeIntervalSince1970: TimeInterval(session.endTs)))
        }
        let night = candidateNights.keys.sorted().reversed().lazy.compactMap { day in
            let blocks = SleepView.mainNightGroup(candidateNights[day] ?? [], habitualMidsleepSec: habitualMidsleep)
            return blocks.isEmpty ? nil : (day, blocks)
        }.first
        guard let (dayKey, blocks) = night, let wake = blocks.map(\.endTs).max(),
              blocks.allSatisfy({ $0.stagingSparse != true }),
              let row = repo.days.last(where: { $0.day == dayKey }),
              let charge = row.recovery, let sleep = row.totalSleepMin else {
            reading = nil
            return true
        }
        let history = repo.days.lazy.filter { $0.day < dayKey }.compactMap { $0.totalSleepMin.map { $0 / 60 } }
        let need = AnalyticsEngine.Rest.personalizedNeedHours(nightlyHours: Array(history), age: model.profile.age) * 60
        guard let start = EnergyEstimate.startingLevel(charge: charge, sleepMinutes: sleep, needMinutes: need) else {
            reading = nil
            return true
        }
        let sleepCeiling = 100 * min(1, sleep / need)
        let naps = (candidateNights[dayKey] ?? [])
            .filter { $0.effectiveStartTs >= wake }
            .map { $0.effectiveStartTs..<$0.endTs }
        let hr = await repo.hrSamples(from: wake, to: end, limit: 100_000)
        let gravity = await repo.gravitySamplesUnion(from: wake, to: end, limit: 200_000)
        let rr = await repo.rrIntervals(from: wake, to: end, limit: 200_000)
        let walkingHours = await repo.observedWalkingHours(from: wake, to: end, offset: offset,
                                                           ticksPerStep: model.profile.stepTicksPerStep)
        let maxHR = Double(model.profile.hrMax)
        let restingHR = row.restingHr.map(Double.init) ?? StrainScorer.defaultRestingHR
        let sex = model.profile.sex
        let method = PuffinExperiment.effortMethod
        let daytime = await runUnescalated {
            func awake(_ timestamp: Int) -> Bool { !naps.contains { $0.contains(timestamp) } }
            let wakingHR = naps.isEmpty ? hr : hr.filter { awake($0.ts) }
            let wakingMotion = naps.isEmpty ? gravity : gravity.filter { awake($0.ts) }
            let wakingRR = naps.isEmpty ? rr : rr.filter { awake($0.ts) }
            let stress = DaytimeStress.analyze(hr: wakingHR, rr: wakingRR,
                                              gravity: wakingMotion, tzOffsetSeconds: offset)
            let byHour = Dictionary(grouping: wakingHR) { ($0.ts + offset) / 3600 }
            let motionByHour = Dictionary(grouping: wakingMotion) { ($0.ts + offset) / 3600 }
            let stressByHour = Dictionary(uniqueKeysWithValues: stress.hours.map { (($0.startTs + offset) / 3600, $0) })
            var hours: [EnergyEstimate.Hour] = []
            var updated = wake
            for hour in byHour.keys.sorted() {
                guard let samples = byHour[hour],
                      let first = samples.first, let last = samples.last else { continue }
                let point = stressByHour[hour]
                let motion = motionByHour[hour] ?? []
                let motionSpan = (motion.last?.ts ?? 0) - (motion.first?.ts ?? 0)
                if !walkingHours.contains(hour), motionSpan >= StrainScorer.minSpanSeconds,
                   point?.maskedForActivity == false, let level = point?.level {
                    let fraction = Double(min(last.ts - first.ts, samples.count)) / 3600
                    hours.append(.quiet(stress: level, observedFraction: fraction))
                } else if let effort = StrainScorer.strain(samples, maxHR: maxHR, restingHR: restingHR,
                                                           method: method, sex: sex) {
                    hours.append(.exertion(effort: effort))
                } else {
                    continue
                }
                updated = max(updated, last.ts)
            }
            return (EnergyEstimate.currentLevel(start: start, hours: hours), updated)
        }
        guard repo.deviceId == source else { return true }
        reading = Reading(day: dayKey, charge: charge, raw: daytime.0,
                          updated: Date(timeIntervalSince1970: TimeInterval(daytime.1)), sleepCeiling: sleepCeiling)
        return true
    }
}
#endif
