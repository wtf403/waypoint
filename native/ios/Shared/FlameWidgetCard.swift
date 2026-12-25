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

/// Original rounded streak glyph shared with the approved private HTML preview.
/// Its 75×92 padded viewBox encloses a visible 68.5×83.2876 outline; the inner
/// teardrop is a real transparent cutout, not a painted background patch.
struct StreakFlame: Shape {
    static let visibleHeight=83.2876
    static let viewWidth=75.0
    static let viewHeight=92.0
    func path(in rect:CGRect)->Path {
        let scale=min(rect.width/Self.viewWidth,rect.height/Self.viewHeight)
        let x=rect.midX-Self.viewWidth*scale/2
        let y=rect.midY-Self.viewHeight*scale/2
        func pt(_ a:CGFloat,_ b:CGFloat)->CGPoint{CGPoint(x:x+(a+2)*scale,y:y+(b+2)*scale)}
        var p=Path()
        p.move(to:pt(30.1,4.9))
        p.addCurve(to:pt(39.3,4.9),control1:pt(32.4,1.4),control2:pt(36.3,1.5))
        p.addLine(to:pt(57.7,26.4))
        p.addCurve(to:pt(69.5,54),control1:pt(65.3,35.2),control2:pt(69.5,43.8))
        p.addCurve(to:pt(35.2,85.6),control1:pt(69.5,73.1),control2:pt(54.3,85.6))
        p.addCurve(to:pt(1,54.6),control1:pt(15.8,85.6),control2:pt(1,72.5))
        p.addLine(to:pt(1,22.3))
        p.addCurve(to:pt(9.8,18),control1:pt(1,17.8),control2:pt(6.2,15.9))
        p.addLine(to:pt(18.8,23.3));p.addLine(to:pt(30.1,4.9));p.closeSubpath()
        p.move(to:pt(35.1,38.3))
        p.addCurve(to:pt(31.7,40.2),control1:pt(33.8,38.3),control2:pt(32.6,39))
        p.addCurve(to:pt(20.5,60.3),control1:pt(25.6,48.1),control2:pt(20.5,54))
        p.addCurve(to:pt(35,73.8),control1:pt(20.5,68.3),control2:pt(26.8,73.8))
        p.addCurve(to:pt(49.5,60.3),control1:pt(43.4,73.8),control2:pt(49.5,68))
        p.addCurve(to:pt(38.5,40.2),control1:pt(49.5,54),control2:pt(44.6,48.1))
        p.addCurve(to:pt(35.1,38.3),control1:pt(37.6,39),control2:pt(36.4,38.3))
        p.closeSubpath();return p
    }
}

struct FlameWidgetCard: View {
    let stats:WidgetStats
    // Owner-selected visual only; the stats are independent and unmodified.
    var artworkID:String? = nil
    private var resolvedID:String {
        if let id=artworkID,MoodCatalog.scene(id) != nil {return id}
        return stats.assetID
    }
    private var ink:Color { MoodCatalog.scene(resolvedID)?.recommendedForeground=="dark" ? Color(red:0.15,green:0.12,blue:0.18) : .white }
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
                let layout=numeralLayout(width:w)
                HStack(spacing:w*0.0385) {
                    StreakFlame().fill(ink,style:FillStyle(eoFill:true))
                        .frame(width:layout.visibleHeight*StreakFlame.viewWidth/StreakFlame.visibleHeight,
                               height:layout.visibleHeight*StreakFlame.viewHeight/StreakFlame.visibleHeight)
                    Text(stats.streakText)
                        .font(layout.isCustom ? .custom("WaypointDigits-Regular",fixedSize:layout.size) : .system(size:layout.size,weight:.heavy,design:.rounded))
                        .tracking(layout.isCustom ? 0 : w*0.005)
                        .lineLimit(1).fixedSize()
                        .offset(y:layout.verticalCorrection)
                        .contentTransition(.numericText(value:Double(stats.streak_days ?? 0)))
                        .animation(motion,value:stats.streak_days)
                }.foregroundStyle(ink)
                    .frame(width:w*0.92,height:w*0.167)
                    .position(x:w*0.5,y:w*(0.12+0.167/2))
                Text(stats.phrase)
                    .font(captionFont(size:w*0.082))
                    .foregroundStyle(ink).lineLimit(1).minimumScaleFactor(0.65)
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
    private struct NumeralLayout {
        let size:CGFloat
        let visibleHeight:CGFloat
        let verticalCorrection:CGFloat
        let isCustom:Bool
    }
    private static let digitsAvailable:Bool = {
        // UIAppFonts is declared in both bundles; process-only registration is
        // a fallback if the extension has not registered the bundled font yet.
        if UIFont(name:"WaypointDigits-Regular",size:12) != nil { return true }
        if let url=Bundle.main.url(forResource:"WaypointDigits-Regular",withExtension:"ttf") {
            CTFontManagerRegisterFontsForURL(url as CFURL,.process,nil)
        }
        return UIFont(name:"WaypointDigits-Regular",size:12) != nil
    }()
    private static let dosisAvailable:Bool = {
        if UIFont(name:"Dosis-Regular",size:12) != nil { return true }
        if let url=Bundle.main.url(forResource:"Dosis-Variable",withExtension:"ttf") {
            CTFontManagerRegisterFontsForURL(url as CFURL,.process,nil)
        }
        return UIFont(name:"Dosis-Regular",size:12) != nil
    }()
    private func captionFont(size:CGFloat)->Font {
        guard Self.dosisAvailable else { return .system(size:size,weight:.medium,design:.rounded) }
        if UIFont(name:"Dosis-Medium",size:size) != nil { return .custom("Dosis-Medium",fixedSize:size) }
        let base=CTFontCreateWithName("Dosis-Regular" as CFString,size,nil)
        let variation:[NSNumber:Double]=[NSNumber(value:0x77676874):500]
        let descriptor=CTFontDescriptorCreateCopyWithAttributes(CTFontCopyFontDescriptor(base),
            [kCTFontVariationAttribute:variation] as CFDictionary)
        let medium=CTFontCreateWithFontDescriptor(descriptor,size,nil)
        return Font(medium)
    }
    private func fontMetrics(size:CGFloat,custom:Bool,value:String)->(UIFont,CGRect,CGFloat) {
        let base=UIFont.systemFont(ofSize:size,weight:.heavy)
        let system=UIFont(descriptor:base.fontDescriptor.withDesign(.rounded) ?? base.fontDescriptor,size:size)
        let font=(custom ? UIFont(name:"WaypointDigits-Regular",size:size) : nil) ?? system
        let ct=CTFontCreateWithName(font.fontName as CFString,size,nil)
        let chars=Array(value.utf16)
        var glyphs=[CGGlyph](repeating:0,count:chars.count)
        guard !chars.isEmpty,CTFontGetGlyphsForCharacters(ct,chars,&glyphs,chars.count) else {
            return (font,CGRect(x:0,y:0,width:0,height:font.capHeight),size*CGFloat(chars.count))
        }
        var bounds=[CGRect](repeating:.zero,count:chars.count)
        _=CTFontGetBoundingRectsForGlyphs(ct,.default,glyphs,&bounds,chars.count)
        let high=bounds.map(\.maxY).max() ?? font.capHeight
        let low=bounds.map(\.minY).min() ?? 0
        let advance=CTFontGetAdvancesForGlyphs(ct,.default,glyphs,nil,chars.count)
        return (font,CGRect(x:0,y:low,width:advance,height:max(1,high-low)),advance)
    }
    /// Measure visible glyphs, not the font's em box. The reference cap spans
    /// 16.5% of card width; match flame ink, preserve natural aspect, fit score row.
    private func numeralLayout(width w:CGFloat)->NumeralLayout {
        let value=stats.streakText
        let custom=Self.digitsAvailable && !value.isEmpty && value.utf8.allSatisfy { $0>=48 && $0<=57 }
        let count=max(1,value.count)
        let nominal=w*(count>=4 ? 0.202*0.91 : 0.202)
        // The dash is still unknown text, but its adjacent icon uses a normal
        // digit from the same custom typeface as the verified numeral display.
        let unknown=value=="—"
        let measuredValue=unknown ? "8" : value
        let referenceCustom=unknown ? Self.digitsAvailable : custom
        let (_,bounds,advance)=fontMetrics(size:nominal,custom:referenceCustom,value:measuredValue)
        let tracking=custom ? 0 : w*0.005*CGFloat(count)
        let targetCap=w*0.165
        let iconViewportWidth=targetCap*StreakFlame.viewWidth/StreakFlame.visibleHeight
        let maxWidth=w*0.92-iconViewportWidth-w*0.0385-tracking
        let factor=min(1,targetCap/bounds.height,max(1,maxWidth)/max(1,advance))
        let size=nominal*factor
        let (font,actual,_)=fontMetrics(size:size,custom:referenceCustom,value:measuredValue)
        // SwiftUI line box is centered; place the actual glyph ink vertically
        // centered with the flame. For unknown dash keep normal system alignment.
        let correction=custom ? actual.midY-(font.ascender+font.descender)/2 : 0
        return NumeralLayout(size:size,visibleHeight:unknown ? targetCap : actual.height,verticalCorrection:correction,isCustom:custom)
    }
    @ViewBuilder private func artwork(width w:CGFloat)->some View {
        if let image=UIImage(named:resolvedID) {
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
                    Capsule().fill(ink.opacity(0.34))
                    Capsule().fill(ink).frame(width:proxy.size.width*stats.fraction)
                }.animation(motion,value:stats.fraction)
            }.frame(height:w*0.026)
            Text(stats.progressText)
                .font(.system(size:w*0.047,weight:.heavy,design:.rounded))
                .monospacedDigit().foregroundStyle(ink)
                .lineLimit(1).fixedSize()
        }.padding(.horizontal,w*0.0285)
    }
}
