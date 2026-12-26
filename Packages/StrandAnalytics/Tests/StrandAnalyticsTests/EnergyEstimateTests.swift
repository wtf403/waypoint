import XCTest
@testable import StrandAnalytics

final class EnergyEstimateTests: XCTestCase {
    func testShortSleepCapsRefillAndMissingSleepWithholdsIt() {
        XCTAssertEqual(EnergyEstimate.startingLevel(charge: 90, sleepMinutes: 360, needMinutes: 480), 75)
        XCTAssertEqual(EnergyEstimate.startingLevel(charge: 60, sleepMinutes: 480, needMinutes: 480), 60)
        XCTAssertNil(EnergyEstimate.startingLevel(charge: 90, sleepMinutes: 0, needMinutes: 480))
        XCTAssertNil(EnergyEstimate.startingLevel(charge: .nan, sleepMinutes: 480, needMinutes: 480))
    }

    func testDaytimeCostUsesObservedDataAndStaysBounded() {
        XCTAssertEqual(EnergyEstimate.currentLevel(start: 80, hours: []), 80)
        XCTAssertEqual(EnergyEstimate.currentLevel(
            start: 80, hours: [.exertion(effort: 50), .quiet(stress: 3, observedFraction: 0.5)]
        ), 70.5)
        XCTAssertEqual(EnergyEstimate.currentLevel(start: 5, hours: [.exertion(effort: 100)]), 0)
    }

    func testCalibrationUsesLaterDaysAndBothBaselines() {
        let entries = (0..<12).flatMap { day in
            [0, 1].map { band in
                let prediction = Double((day.isMultiple(of: 2) ? 45 : 65) - 10 * band)
                return EnergyEstimate.CheckIn(day: String(format: "%02d", day), timeBand: band, charge: 80,
                                              sleepCeiling: 100, estimate: prediction, rating: Int(prediction) + 10)
            }
        }
        XCTAssertNil(EnergyEstimate.calibratedOffset(checkIns: Array(entries.dropLast(2))))
        XCTAssertEqual(EnergyEstimate.calibratedOffset(checkIns: entries), 10)
        let constantRatings = entries.map {
            EnergyEstimate.CheckIn(day: $0.day, timeBand: $0.timeBand, charge: 80,
                                   sleepCeiling: 100, estimate: $0.estimate, rating: 60 - 10 * $0.timeBand)
        }
        XCTAssertNil(EnergyEstimate.calibratedOffset(checkIns: constantRatings))
    }
}
