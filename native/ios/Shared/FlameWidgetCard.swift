import SwiftUI
import UIKit

/// One layout matching approved proportions. The artwork is a temporary original
/// SwiftUI vector fallback until the independent authorized asset pipeline is integrated.
struct SmoothFlame: Shape {
    func path(in r: CGRect) -> Path {
        let w=r.width,h=r.height
        func p(_ x:CGFloat,_ y:CGFloat)->CGPoint{CGPoint(x:r.minX+x*w,y:r.minY+y*h)}
        var path=Path()
        path.move(to:p(0.53,0.03))
        path.addCurve(to:p(0.72,0.39),control1:p(0.78,0.24),control2:p(0.67,0.30))
        path.addCurve(to:p(0.86,0.28),control1:p(0.79,0.43),control2:p(0.85,0.35))
        path.addCurve(to:p(0.92,0.68),control1:p(0.99,0.44),control2:p(0.98,0.57))
        path.addCurve(to:p(0.50,0.98),control1:p(0.84,0.86),control2:p(0.67,0.98))
        path.addCurve(to:p(0.08,0.69),control1:p(0.28,0.98),control2:p(0.12,0.85))
        path.addCurve(to:p(0.20,0.31),control1:p(0.02,0.50),control2:p(0.14,0.42))
        path.addCurve(to:p(0.30,0.47),control1:p(0.21,0.41),control2:p(0.25,0.46))
        path.addCurve(to:p(0.53,0.03),control1:p(0.42,0.35),control2:p(0.54,0.20))
        path.closeSubpath();return path
    }
}

struct FlameWidgetCard: View {
    let stats:WidgetStats
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.colorScheme) private var scheme
    private var connected:Bool { stats.availability=="ready" }
    private var motion:Animation? { reduceMotion ? nil : .easeOut(duration:0.24) }
    private var themeTop:Color {
        if !connected { return scheme == .dark ? Color(red:0.20,green:0.23,blue:0.29) : Color(red:0.23,green:0.32,blue:0.42) }
        if stats.state=="complete" { return Color(red:0.45,green:0.15,blue:0.04) }
        return Color(red:0.04,green:0.32,blue:0.64)
    }
    private var themeBottom:Color {
        if !connected { return Color(red:0.08,green:0.12,blue:0.18) }
        if stats.state=="complete" { return Color(red:0.24,green:0.06,blue:0.05) }
        return Color(red:0.04,green:0.14,blue:0.40)
    }
    var body: some View {
        GeometryReader { geometry in
            let w=min(geometry.size.width,geometry.size.height)
            ZStack(alignment:.topLeading) {
                LinearGradient(colors:[themeTop,themeBottom],startPoint:.top,endPoint:.bottom)
                artwork(width:w)
                    .accessibilityHidden(true)
                HStack(spacing:w*0.0385) {
                    SmoothFlame().fill(.white)
                        .frame(width:w*0.1361,height:w*0.1503)
                    Text(stats.streakText)
                        .font(.system(size:w*(stats.streakText.count>=4 ? 0.202*0.91 : 0.202),weight:.heavy,design:.rounded))
                        .monospacedDigit().tracking(w*0.005)
                        .lineLimit(1).minimumScaleFactor(0.55)
                        .contentTransition(.numericText(value:Double(stats.streak_days ?? 0)))
                        .animation(motion,value:stats.streak_days)
                }.foregroundStyle(.white)
                    .frame(width:w*0.92,height:w*0.167)
                    .position(x:w*0.5,y:w*(0.12+0.167/2))
                Text(stats.phrase)
                    .font(.system(size:w*0.068,weight:.heavy,design:.rounded))
                    .foregroundStyle(.white).lineLimit(1).minimumScaleFactor(0.65)
                    .frame(width:w*0.90,height:w*0.075)
                    .position(x:w*0.5,y:w*(0.303+0.075/2))
                progress(width:w)
                    .frame(width:w*0.72,height:w*0.0875)
                    .position(x:w*0.5,y:w*(1-0.07-0.0875/2))
            }.frame(width:w,height:w).clipped()
             .frame(maxWidth:.infinity,maxHeight:.infinity)
        }
        .accessibilityElement(children:.ignore)
        .accessibilityLabel(stats.accessibilityValue)
        .transaction { if reduceMotion { $0.animation=nil } }
    }
    @ViewBuilder private func artwork(width w:CGFloat)->some View {
        // Verified pipeline can later add named, licensed images to both targets.
        // No embedded private/reference photo or font is copied into this project.
        if let url=Bundle.main.url(forResource:stats.assetID,withExtension:"png",subdirectory:"WidgetArt"),
           let imageData=try? Data(contentsOf:url),let platform=UIImage(data:imageData) {
            Image(uiImage:platform).resizable().scaledToFill().frame(width:w,height:w).clipped()
        } else {
            ZStack(alignment:.bottom){
                SmoothFlame().fill(LinearGradient(colors:connected ? [.yellow,.orange,Color(red:0.96,green:0.22,blue:0.11)] : [.gray,.gray.opacity(0.50)],startPoint:.top,endPoint:.bottom))
                    .frame(width:w*0.43,height:w*0.43)
                SmoothFlame().fill(connected ? Color(red:1,green:0.87,blue:0.38) : .white.opacity(0.18))
                    .frame(width:w*0.21,height:w*0.25)
                    .offset(y:-w*0.035)
            }.frame(width:w,height:w).position(x:w/2,y:w*0.565)
        }
    }
    private func progress(width w:CGFloat)->some View {
        HStack(spacing:w*0.033) {
            GeometryReader { proxy in
                ZStack(alignment:.leading) {
                    Capsule().fill(.white.opacity(0.20))
                    Capsule().fill(.white).frame(width:proxy.size.width*stats.fraction)
                }.animation(motion,value:stats.fraction)
            }.frame(height:w*0.026)
            Text(stats.progressText)
                .font(.system(size:w*0.047,weight:.heavy,design:.rounded))
                .monospacedDigit().foregroundStyle(.white)
                .lineLimit(1).fixedSize()
        }.padding(.horizontal,w*0.0285)
    }
}
