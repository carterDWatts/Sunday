import SwiftUI
import WidgetKit

struct NutritionEntry: TimelineEntry {
    let date: Date
    let nutrition: WatchNutrition?
}

struct NutritionProvider: TimelineProvider {
    func placeholder(in context: Context) -> NutritionEntry {
        let example = WatchNutrition(account: "", day: "", timeZone: nil, calories: "1,450", protein: "85",
                                    calorieFraction: 0.66, proteinFraction: 0.71, dark: false, calorieGoal: "2,200", proteinGoal: "120")
        return NutritionEntry(date: .now, nutrition: example)
    }

    private func entries(now: Date = .now) -> [NutritionEntry] {
        let value = WatchNutritionRefresh.cached(in: UserDefaults(suiteName: WatchNutritionRecord.group))
        guard let value, let midnight = value.endOfDay(containing: now) else {
            return [NutritionEntry(date: now, nutrition: nil)]
        }
        return [NutritionEntry(date: now, nutrition: value), NutritionEntry(date: midnight, nutrition: nil)]
    }

    func getSnapshot(in context: Context, completion: @escaping (NutritionEntry) -> Void) {
        completion(context.isPreview ? placeholder(in: context) : entries()[0])
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<NutritionEntry>) -> Void) {
        Task {
            let defaults = UserDefaults(suiteName: WatchNutritionRecord.group)
            let origin = (Bundle.main.object(forInfoDictionaryKey: "SundayOrigin") as? String).flatMap(URL.init(string:))
            // Render a just-delivered food log or target edit immediately, including offline.
            let record = WatchNutritionRecord.read(from: defaults)
            let now = Date()
            if record?.nutrition?.endOfDay(containing: now) == nil ||
                now.timeIntervalSince1970 - (record?.generation ?? 0) > 60 {
                await WatchNutritionRefresh.refresh(in: defaults, origin: origin)
            }
            let timeline = entries()
            let nextCheck = now.addingTimeInterval(20 * 60)
            completion(Timeline(entries: timeline, policy: .after(min(nextCheck, timeline.dropFirst().first?.date ?? nextCheck))))
        }
    }
}

struct NutritionFace: View {
    let entry: NutritionEntry
    @Environment(\.widgetFamily) private var family
    @Environment(\.widgetRenderingMode) private var renderingMode
    private var accent: Color {
        if renderingMode != .fullColor { return .primary }
        return entry.nutrition?.dark == true ? Color(red: 0.64, green: 0.85, blue: 0.92) : Color(red: 0.96, green: 0.81, blue: 0.31)
    }
    var body: some View {
        let data = entry.nutrition
        let calories = data.map { $0.pair($0.calories, goal: $0.calorieGoal) } ?? "—"
        let protein = data.map { $0.pair($0.protein, goal: $0.proteinGoal) } ?? "—"
        Group {
            switch family {
            case .accessoryInline:
                Text(verbatim: "\(calories) cal · \(protein) g")
            case .accessoryCircular:
                VStack(spacing: 2) {
                    Text(verbatim: compact(calories))
                    bar(data?.calorieFraction)
                    Text(verbatim: compact(protein) + "g")
                    bar(data?.proteinFraction)
                }
                .font(.system(size: 10, weight: .regular, design: .rounded)).monospacedDigit()
                .lineLimit(1).minimumScaleFactor(0.7).padding(.horizontal, 2)
            default:
                VStack(alignment: .leading, spacing: 3) {
                    metric("Calories", calories, data?.calorieFraction)
                    metric("Protein", protein + " g", data?.proteinFraction)
                }
            }
        }
        .privacySensitive()
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(data?.spoken ?? "No nutrition totals for today")
        .widgetURL(WatchNutritionRecord.destination)
        .containerBackground(for: .widget) { Color.clear }
    }

    private func metric(_ label: String, _ value: String, _ fraction: Double?) -> some View {
        VStack(spacing: 1) {
            HStack(spacing: 4) {
                Text(label).foregroundStyle(.secondary)
                Spacer(minLength: 0)
                Text(verbatim: value).monospacedDigit()
            }.font(.caption2).lineLimit(1).minimumScaleFactor(0.75)
            bar(fraction)
        }
    }

    private func compact(_ value: String) -> String {
        value.replacingOccurrences(of: Locale.current.groupingSeparator ?? ",", with: "")
    }

    @ViewBuilder private func bar(_ fraction: Double?) -> some View {
        if let fraction {
            GeometryReader { geometry in
                ZStack(alignment: .leading) {
                    Capsule().fill(.primary.opacity(0.17))
                    Capsule().fill(accent).widgetAccentable()
                        .frame(width: geometry.size.width * min(1, max(0, fraction)))
                }
            }.frame(height: 2).accessibilityHidden(true)
        }
    }
}

@main
struct SundayTodayWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: WatchNutritionRecord.kind, provider: NutritionProvider()) { entry in
            NutritionFace(entry: entry)
        }
        .configurationDisplayName("Today’s nutrition")
        .description("Today’s calories and protein against your targets.")
        .supportedFamilies([.accessoryRectangular, .accessoryCircular, .accessoryInline])
    }
}
