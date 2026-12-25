import SwiftUI
import UIKit
import WidgetKit

struct MoodGallery:View {
    let stats:WidgetStats
    @Binding var preference:MoodPreference
    @State private var preview=false
    @State private var stateFilter:String?=nil
    @State private var seasonFilter:String?=nil
    @State private var timeFilter:String?=nil
    @State private var occasionFilter:String?=nil
    @State private var message=""
    private let columns=[GridItem(.adaptive(minimum:92,maximum:150),spacing:10)]
    private var visible:[MoodScene] {MoodCatalog.scenes.filter{ item in
        (stateFilter==nil || item.state==stateFilter || item.eligibleStates.contains(stateFilter!)) &&
        (seasonFilter==nil || item.season==seasonFilter) &&
        (timeFilter==nil || item.timeOfDay==timeFilter) &&
        (occasionFilter==nil || item.occasion==occasionFilter)
    }}
    private var sceneID:String {MoodCatalog.resolve(stats,preference:preference)}
    private var previewStats:WidgetStats {
        guard preview else{return stats}
        return MoodCatalog.scene(sceneID).map(MoodCatalog.preview(for:)) ?? .sample
    }
    var body:some View {
        ScrollView {
            VStack(alignment:.leading,spacing:14) {
                VStack(spacing:8) {
                    FlameWidgetCard(stats:previewStats,artworkID:sceneID)
                        .frame(width:160,height:160)
                        .clipShape(RoundedRectangle(cornerRadius:36,style:.continuous))
                    Text(MoodCatalog.scene(sceneID)?.title ?? "Automatic").font(.headline)
                    Text(preview ? "Fictional preview • not saved" : "Your actual widget preview").font(.caption).foregroundStyle(.secondary)
                }.frame(maxWidth:.infinity)
                Toggle("Show fictional stats preview",isOn:$preview)
                Text("Art changes only the illustration. Your streak and completed items always use verified stats.").font(.caption).foregroundStyle(.secondary)
                HStack {
                    Button {
                        apply(.automatic)
                    } label: {Label("Automatic",systemImage:preference.sceneID==nil && preference.season==nil && preference.timeOfDay==nil && preference.occasion==nil ? "checkmark.circle.fill" : "circle")}
                    .buttonStyle(.borderedProminent)
                    if seasonFilter != nil || timeFilter != nil || occasionFilter != nil {
                        Button("Auto with style") {
                            apply(MoodPreference(sceneID:nil,season:seasonFilter,timeOfDay:timeFilter,occasion:occasionFilter))
                        }.buttonStyle(.bordered)
                    }
                }
                if !message.isEmpty{Text(message).font(.caption).foregroundStyle(.secondary)}
                VStack(spacing:6) {
                    HStack {filter("State",selection:$stateFilter,values: MoodCatalog.values(\.state))
                        filter("Season",selection:$seasonFilter,values:MoodCatalog.values(\.season))}
                    HStack {filter("Time",selection:$timeFilter,values:MoodCatalog.values(\.timeOfDay))
                        filter("Occasion",selection:$occasionFilter,values:MoodCatalog.values(\.occasion))}
                }
                HStack {
                    Text("\(visible.count) of \(MoodCatalog.scenes.count) scenes").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                    Spacer()
                    if stateFilter != nil || seasonFilter != nil || timeFilter != nil || occasionFilter != nil {
                        Button("Reset filters") {stateFilter=nil;seasonFilter=nil;timeFilter=nil;occasionFilter=nil}.font(.caption)
                    }
                }
                if visible.isEmpty {Text("No scenes match these filters.").foregroundStyle(.secondary).font(.subheadline)}
                LazyVGrid(columns:columns,spacing:12) {
                    ForEach(visible) { scene in
                        Button {
                            apply(MoodPreference(sceneID:scene.id,season:nil,timeOfDay:nil,occasion:nil))
                        } label: {
                            MoodThumbnail(scene:scene,selected:preference.sceneID==scene.id)
                        }.buttonStyle(.plain)
                        .accessibilityLabel(scene.title)
                        .accessibilityAddTraits(preference.sceneID==scene.id ? .isSelected : [])
                    }
                }
            }.padding(16)
        }.navigationTitle("Widget artwork").navigationBarTitleDisplayMode(.inline)
    }
    private func filter(_ title:String,selection:Binding<String?>,values:[String])->some View {
        Menu {
            Button("All") {selection.wrappedValue=nil}
            ForEach(values,id:\.self){value in
                Button(value.replacingOccurrences(of:"-",with:" ").capitalized) {selection.wrappedValue=value}
            }
        } label: {
            HStack(spacing:4) {
                Text(title).font(.caption.weight(.medium))
                Text(selection.wrappedValue?.replacingOccurrences(of:"-",with:" ").capitalized ?? "All").font(.caption).lineLimit(1)
                Spacer(minLength:0)
                Image(systemName:"chevron.down").font(.caption2)
            }.padding(8).frame(maxWidth:.infinity).background(.thinMaterial,in:RoundedRectangle(cornerRadius:8))
        }
    }
    private func apply(_ next:MoodPreference) {
        do {try WaypointMoodStore.save(next);preference=next
            WidgetCenter.shared.reloadTimelines(ofKind:"WaypointStreak")
            message=next.sceneID==nil ? "Automatic artwork saved." : "Pinned to your widget."
        } catch {message="Could not save artwork in the shared App Group."}
    }
}
private struct MoodThumbnail:View {
    let scene:MoodScene
    let selected:Bool
    @State private var thumbnail:UIImage?
    var body:some View {
        VStack(alignment:.leading,spacing:5) {
            ZStack(alignment:.topTrailing) {
                Group {
                    if let thumbnail {Image(uiImage:thumbnail).resizable().scaledToFill()}
                    else {WaypointSceneArtwork(sceneID:scene.id)}
                }.aspectRatio(1,contentMode:.fit).clipShape(RoundedRectangle(cornerRadius:15))
                if selected {Image(systemName:"checkmark.circle.fill").symbolRenderingMode(.palette).foregroundStyle(.white,.blue).font(.title3).padding(4)}
            }.overlay(RoundedRectangle(cornerRadius:15).strokeBorder(selected ? Color.accentColor : .clear,lineWidth:2))
            Text(scene.title).font(.caption.weight(.medium)).lineLimit(1).foregroundStyle(.primary)
        }.task(id:scene.id) {
            // Lazy grid creates a bounded 160px thumbnail only for visible cells.
            thumbnail=UIImage(named:scene.id)?.preparingThumbnail(of:CGSize(width:160,height:160))
        }
    }
}
