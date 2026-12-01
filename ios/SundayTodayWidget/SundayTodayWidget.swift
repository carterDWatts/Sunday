import SwiftUI
import WidgetKit

struct NutritionEntry: TimelineEntry {
    let date: Date
    let nutrition: WatchNutrition?
}

struct NutritionProvider: TimelineProvider {
    func placeholder(in context: Context) -> NutritionEntry {
        let example = WatchNutrition(account: "", day: "", timeZone: nil, calories: "1,450", protein: "85",
                                    calorieFraction: 0.66, proteinFraction: 0.71, dark: false)
        return NutritionEntry(date: .now, nutrition: example)
    }

    private func entries(now: Date = .now) -> [NutritionEntry] {
        let value = WatchNutritionRecord.read(from: UserDefaults(suiteName: WatchNutritionRecord.group))?.nutrition
        guard let value, let midnight = value.endOfDay(containing: now) else {
            return [NutritionEntry(date: now, nutrition: nil)]
        }
        return [NutritionEntry(date: now, nutrition: value), NutritionEntry(date: midnight, nutrition: nil)]
    }

    func getSnapshot(in context: Context, completion: @escaping (NutritionEntry) -> Void) {
        completion(context.isPreview ? placeholder(in: context) : entries()[0])
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<NutritionEntry>) -> Void) {
        completion(Timeline(entries: entries(), policy: .never))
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
        let calories = data?.calories ?? "—", protein = data?.protein ?? "—"
        Group {
            switch family {
            case .accessoryInline:
                Text(verbatim: "\(calories) cal · \(protein) g protein")
            case .accessoryCircular:
                VStack(spacing: 1) {
                    HStack(spacing: 1) {
                        Image(systemName: "flame").font(.system(size: 8)).widgetAccentable()
                        Text(verbatim: calories)
                    }
                    Text(verbatim: protein + " g")
                }.font(.system(.caption2, design: .rounded)).monospacedDigit()
                 .lineLimit(1).minimumScaleFactor(0.65).padding(.horizontal, 2)
            default:
                VStack(alignment: .leading, spacing: 3) {
                    metric("Calories", calories + " cal", data?.calorieFraction)
                    metric("Protein", protein + " g", data?.proteinFraction)
                }
            }
        }
        .privacySensitive()
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(data == nil ? "No nutrition totals for today" : "\(calories) calories, \(protein) grams of protein")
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
}

@main
struct SundayTodayWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: WatchNutritionRecord.kind, provider: NutritionProvider()) { entry in
            NutritionFace(entry: entry)
        }
        .configurationDisplayName("Today’s nutrition")
        .description("Calories and protein logged today.")
        .supportedFamilies([.accessoryRectangular, .accessoryCircular, .accessoryInline])
    }
}
