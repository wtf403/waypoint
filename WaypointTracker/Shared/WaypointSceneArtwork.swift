import SwiftUI

/// Original procedural artwork. Deterministic, asset-free, and independent of personal data.
/// Scene metadata selects decoration only; it does not determine tracker progress.
struct WaypointSceneArtwork: View {
    let sceneID: String

    private var metadata: MoodScene? { MoodCatalog.scene(sceneID) }
    private var seed: UInt64 {
        sceneID.utf8.reduce(14695981039346656037) { ($0 ^ UInt64($1)) &* 1099511628211 }
    }
    private var darkInk: Bool { metadata?.recommendedForeground == "dark" }
    private var hue: Double { Double(seed % 360) / 360 }
    private var background: [Color] {
        if darkInk {
            return [Color(hue: hue, saturation: 0.17, brightness: 0.97),
                    Color(hue: hue, saturation: 0.27, brightness: 0.88)]
        }
        return [Color(hue: hue, saturation: 0.62, brightness: 0.30),
                Color(hue: hue, saturation: 0.64, brightness: 0.15)]
    }
    private var motif: String {
        switch metadata?.state {
        case "completed", "milestone", "near-completion": return "star.fill"
        case "morning", "zero-progress-early": return "sun.max"
        case "focus": return "sparkle"
        case "activity": return "bolt.fill"
        case "planned-rest", "no-tasks-scheduled": return "moon.stars"
        case "evening", "late-incomplete": return "moon"
        case "unknown-data": return "cloud"
        default:
            return ["sparkle", "leaf.fill", "star.fill", "bolt.fill", "sun.max"][Int(seed % 5)]
        }
    }
    private var flameColor: Color {
        metadata?.eligibleStates == ["unknown-data"] ? .gray :
            Color(hue: 0.025 + Double((seed >> 8) % 14) / 100, saturation: 0.84, brightness: 0.96)
    }

    var body: some View {
        GeometryReader { geometry in
            let w = min(geometry.size.width, geometry.size.height)
            ZStack {
                LinearGradient(colors: background, startPoint: .topLeading, endPoint: .bottomTrailing)
                // The upper text region and bottom progress region remain undecorated.
                Circle()
                    .fill(flameColor.opacity(darkInk ? 0.15 : 0.20))
                    .frame(width: w * 0.50, height: w * 0.50)
                    .position(x: w * 0.50, y: w * 0.63)
                ForEach(0..<4, id: \.self) { index in
                    let n = Int((seed >> (index * 8)) % 19)
                    Circle()
                        .fill((darkInk ? Color.black : Color.white).opacity(0.18))
                        .frame(width: w * CGFloat(0.015 + Double(n % 5) * 0.005))
                        .position(x: w * (index.isMultiple(of: 2) ? 0.15 + CGFloat(n) / 220 : 0.74 + CGFloat(n) / 220),
                                  y: w * (0.47 + CGFloat(index) * 0.085))
                }
                SmoothFlame()
                    .fill(LinearGradient(colors: [flameColor, flameColor.opacity(0.80)],
                                         startPoint: .top, endPoint: .bottom))
                    .frame(width: w * 0.37, height: w * 0.40)
                    .rotationEffect(.degrees(Double(Int((seed >> 16) % 13) - 6)))
                    .position(x: w * 0.50, y: w * 0.62)
                Image(systemName: motif)
                    .font(.system(size: w * 0.12, weight: .heavy))
                    .foregroundStyle(darkInk ? Color.black.opacity(0.70) : Color.white)
                    .position(x: w * 0.77, y: w * 0.51)
                HStack(spacing: w * 0.055) {
                    Capsule().fill(Color.black.opacity(0.70)).frame(width: w * 0.030, height: w * 0.048)
                    Capsule().fill(Color.black.opacity(0.70)).frame(width: w * 0.030, height: w * 0.048)
                }
                .position(x: w * 0.5, y: w * 0.65)
                Capsule().fill(Color.black.opacity(0.52))
                    .frame(width: w * 0.036, height: w * 0.014)
                    .position(x: w * 0.50, y: w * 0.69)
            }
            .frame(width: w, height: w)
            .clipped()
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .accessibilityHidden(true)
    }
}
