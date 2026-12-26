import Foundation

public enum EnergyEstimate {
    public enum Hour {
        case exertion(effort: Double)
        case quiet(stress: Double, observedFraction: Double)
    }

    public static func startingLevel(charge: Double, sleepMinutes: Double, needMinutes: Double) -> Double? {
        guard charge.isFinite, sleepMinutes.isFinite, needMinutes.isFinite,
              sleepMinutes > 0, needMinutes > 0 else { return nil }
        return min(clamp(charge), 100 * min(1, sleepMinutes / needMinutes))
    }

    public static func currentLevel(start: Double, hours: [Hour]) -> Double {
        let cost = hours.reduce(0.0) { sum, hour in
            switch hour {
            case .exertion(let effort):
                return sum + clamp(effort) * 0.16
            case .quiet(let stress, let observedFraction):
                return sum + min(1, max(0, stress - 1.5) / 1.5) * min(1, max(0, observedFraction)) * 3
            }
        }
        return clamp(start - cost)
    }

    public struct CheckIn: Codable, Equatable, Sendable {
        public let day: String
        public let timeBand: Int
        public let charge: Double
        public let sleepCeiling: Double
        public let estimate: Double
        public let rating: Int

        public init(day: String, timeBand: Int, charge: Double, sleepCeiling: Double,
                    estimate: Double, rating: Int) {
            self.day = day
            self.timeBand = timeBand
            self.charge = charge
            self.sleepCeiling = sleepCeiling
            self.estimate = estimate
            self.rating = rating
        }
    }

    public static func calibratedOffset(checkIns: [CheckIn]) -> Double? {
        let days = Array(Set(checkIns.map(\.day))).sorted()
        guard days.count >= 12 else { return nil }
        let validationDays = Set(days.suffix(4))
        let training = checkIns.filter { !validationDays.contains($0.day) }
        let validation = checkIns.filter { validationDays.contains($0.day) }
        let offsets = training.map { Double($0.rating) - $0.estimate }
        let offset = min(15, max(-15, mean(offsets)))
        let byTimeBand = Dictionary(grouping: training, by: \.timeBand)
        let comparable = validation.filter { (byTimeBand[$0.timeBand]?.count ?? 0) >= 3 }
        guard comparable.count >= 8, Set(comparable.map(\.day)).count == validationDays.count else { return nil }

        let modelError = mean(comparable.map {
            abs(Double($0.rating) - min($0.sleepCeiling, clamp($0.estimate + offset)).rounded(.down))
        })
        let chargeError = mean(comparable.map { abs(Double($0.rating) - $0.charge) })
        let clockError = mean(comparable.map { entry in
            abs(Double(entry.rating) - mean((byTimeBand[entry.timeBand] ?? []).map { Double($0.rating) }))
        })
        return modelError + 2 <= min(chargeError, clockError) ? offset : nil
    }

    public static func clamp(_ value: Double) -> Double { min(100, max(0, value)) }

    private static func mean(_ values: [Double]) -> Double {
        values.reduce(0, +) / Double(values.count)
    }
}
