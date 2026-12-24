import SwiftUI
import UIKit
import CoreText

/// One layout matching approved proportions; verified private mood assets are
/// compiled into both targets with an original vector fallback if absent.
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
    // Only the explicitly labeled companion preview may select an illustrative pose.
    var previewAssetID:String? = nil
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
                        .frame(width:w*0.1361,height:visibleNumeralHeight(width:w)/0.95)
                    Text(stats.streakText)
                        .font(.system(size:numeralSize(width:w),weight:.heavy,design:.rounded))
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
    private func numeralSize(width w:CGFloat)->CGFloat {
        let count=max(1,stats.streakText.count)
        return w*(count>=4 ? 0.202*0.91 : 0.202)*min(1,4/CGFloat(count))
    }
    /// Measure the actual heavy rounded system-font outline at the rendered size.
    /// SmoothFlame's visible vertical bounds are y=.03... .98, so its frame
    /// compensates for the 5% non-ink area to match the visible digit height.
    private func visibleNumeralHeight(width w:CGFloat)->CGFloat {
        let size=numeralSize(width:w)
        let base=UIFont.systemFont(ofSize:size,weight:.heavy)
        let font=UIFont(descriptor:base.fontDescriptor.withDesign(.rounded) ?? base.fontDescriptor,size:size)
        let ct=CTFontCreateWithName(font.fontName as CFString,size,nil)
        // Unknown value shows the normal numeral cap-height flame, not an em-dash-sized icon.
        let value=stats.streakText=="—" ? "8" : stats.streakText
        let chars=Array(value.utf16)
        var glyphs=[CGGlyph](repeating:0,count:chars.count)
        guard !chars.isEmpty,CTFontGetGlyphsForCharacters(ct,chars,&glyphs,chars.count) else { return font.capHeight }
        var bounds=[CGRect](repeating:.zero,count:chars.count)
        _=CTFontGetBoundingRectsForGlyphs(ct,.default,glyphs,&bounds,chars.count)
        let high=bounds.map(\.maxY).max() ?? font.capHeight
        let low=bounds.map(\.minY).min() ?? 0
        return max(1,high-low)
    }
    @ViewBuilder private func artwork(width w:CGFloat)->some View {
        let id=stats.synthetic ? (previewAssetID ?? stats.assetID) : stats.assetID
        if let image=UIImage(named:id) {
            Image(uiImage:image).resizable().scaledToFill().frame(width:w,height:w).clipped()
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
                    Capsule().fill(.white.opacity(0.34))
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
