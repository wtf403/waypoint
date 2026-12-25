import Foundation

struct MoodScene:Codable,Identifiable,Equatable,Sendable {
    let id:String
    let title:String
    let state:String
    let eligibleStates:[String]
    let season:String
    let timeOfDay:String
    let occasion:String
    let recommendedForeground:String
}
struct MoodPreference:Codable,Equatable,Sendable {
    // nil sceneID means Automatic. Style values are explicit owner preferences,
    // not inferences about their calendar, activities, location, or health.
    var sceneID:String?
    var season:String?
    var timeOfDay:String?
    var occasion:String?
    static let automatic=MoodPreference(sceneID:nil,season:nil,timeOfDay:nil,occasion:nil)
}
enum MoodCatalog {
    private struct Catalog:Decodable {let schemaVersion:Int;let scenes:[MoodScene]}
    static let scenes:[MoodScene] = {
        guard let url=Bundle.main.url(forResource:"MoodCatalog",withExtension:"json"),
              let data=try? Data(contentsOf:url),data.count<=131072,
              let catalog=try? JSONDecoder().decode(Catalog.self,from:data),catalog.schemaVersion==1,catalog.scenes.count==104,
              Set(catalog.scenes.map(\.id)).count==104 else {return []}
        return catalog.scenes
    }()
    static func scene(_ id:String)->MoodScene? { scenes.first{$0.id==id} }
    static func values(_ key:KeyPath<MoodScene,String>)->[String] {Array(Set(scenes.map{$0[keyPath:key]})).sorted()}
    static func state(_ stats:WidgetStats)->String {
        guard stats.availability=="ready" else {return "unknown-data"}
        if stats.scheduled_total==0{return "planned-rest"}
        switch stats.state {
        case "complete":return "completed"
        case "not_started":return "zero-progress"
        case "in_progress":return stats.fraction>=0.80 ? "near-completion" : "partial-progress"
        default:return "unknown-data"
        }
    }
    static func resolve(_ stats:WidgetStats,preference:MoodPreference)->String {
        if let id=preference.sceneID,scene(id) != nil {return id}
        let eligible=state(stats)
        // State is primary. Exact style preferences can narrow the eligible
        // scenes only; never override unknown/rest/completed evidence.
        if preference.season != nil || preference.timeOfDay != nil || preference.occasion != nil {
            if let candidate=scenes.first(where:{ scene in
                scene.eligibleStates.contains(eligible) &&
                (preference.season==nil || scene.season==preference.season) &&
                (preference.timeOfDay==nil || scene.timeOfDay==preference.timeOfDay) &&
                (preference.occasion==nil || scene.occasion==preference.occasion)
            }) {return candidate.id}
        }
        // Deterministic original default, no timer/random cycling.
        return stats.assetID
    }
    static func preview(for scene:MoodScene)->WidgetStats {
        if scene.eligibleStates.contains("unknown-data") {return .preview(for:"data-unavailable")}
        if scene.state=="planned-rest" || scene.state=="no-tasks-scheduled" || scene.eligibleStates.contains("planned-rest") {return .preview(for:"planned-rest")}
        if scene.state=="streak-restart" {return .preview(for:"streak-restart")}
        if scene.state=="milestone" || scene.state=="completed" || (scene.eligibleStates.count==1 && scene.eligibleStates.contains("completed")) {return .preview(for:"golden-burst")}
        if scene.state=="near-completion" || (scene.eligibleStates.count==1 && scene.eligibleStates.contains("near-completion")) {return .preview(for:"reach-star")}
        if scene.state=="zero-progress" || scene.state=="zero-progress-early" || scene.state=="morning" || (scene.eligibleStates.count==1 && scene.eligibleStates.contains("zero-progress")) {return .preview(for:"curious-peek")}
        if scene.state=="first-progress"{return .preview(for:"first-spark")}
        return .sample
    }
}
enum WaypointMoodStore {
    private static let filename="waypoint-art-preference-v1.json"
    enum StoreError:Error {case invalid, unavailable}
    static func valid(_ preference:MoodPreference)->Bool {
        if let id=preference.sceneID, MoodCatalog.scene(id)==nil{return false}
        if let season=preference.season,!MoodCatalog.values(\.season).contains(season){return false}
        if let time=preference.timeOfDay,!MoodCatalog.values(\.timeOfDay).contains(time){return false}
        if let occasion=preference.occasion,!MoodCatalog.values(\.occasion).contains(occasion){return false}
        return true
    }
    static func read()->MoodPreference {
        guard let directory=WidgetStore.directory,
              let file=try? FileHandle(forReadingFrom:directory.appendingPathComponent(filename)) else {return .automatic}
        defer {try? file.close()}
        guard let data=try? file.read(upToCount:2049),data.count<=2048,
              let pref=try? JSONDecoder().decode(MoodPreference.self,from:data),valid(pref) else {return .automatic}
        return pref
    }
    static func save(_ preference:MoodPreference)throws {
        guard valid(preference) else {throw StoreError.invalid}
        guard let directory=WidgetStore.directory else {throw StoreError.unavailable}
        let data=try JSONEncoder().encode(preference)
        guard data.count<=2048 else {throw StoreError.invalid}
        try data.write(to:directory.appendingPathComponent(filename),options:[.atomic,.completeFileProtection])
    }
}
