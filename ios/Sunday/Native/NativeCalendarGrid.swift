import SwiftUI

/// One calendar treatment for recorded sessions and enabled program windows.
struct NativeCalendarGrid: View {
  @EnvironmentObject var store: NativeStore
  @Binding var selected: Date
  @State private var month = Date()
  private let calendar = Calendar.current
  private var first: Date {
    calendar.date(from: calendar.dateComponents([.year, .month], from: month))!
  }
  private var count: Int { calendar.range(of: .day, in: .month, for: first)!.count }
  private var offset: Int { calendar.component(.weekday, from: first) - 1 }
  private func scheduled(_ date: Date) -> Bool {
    let day = dayString(date)
    return store.training["program_calendar"].array.contains {
      day >= $0["from"].string && ($0["until"].isNull || day < $0["until"].string)
    }
  }
  private func recorded(_ date: Date) -> Bool {
    store.state["workouts"].array.contains { $0["day"].string == dayString(date) }
  }
  var body: some View {
    VStack(spacing: 14) {
      HStack {
        Button {
          shift(-1)
        } label: {
          Image(systemName: "chevron.left").frame(width: 44, height: 44)
        }.accessibilityLabel("Previous month")
        Spacer()
        Text(month.formatted(.dateTime.month(.wide).year())).font(.headline)
        Spacer()
        Button {
          shift(1)
        } label: {
          Image(systemName: "chevron.right").frame(width: 44, height: 44)
        }.accessibilityLabel("Next month")
      }
      LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 4), count: 7), spacing: 8)
      {
        ForEach(Array(calendar.veryShortWeekdaySymbols.enumerated()), id: \.offset) { _, day in
          Text(day).font(.caption).foregroundStyle(.secondary)
        }
        ForEach(0..<(count + offset), id: \.self) { cell in
          if cell < offset {
            Color.clear.frame(height: 43)
          } else {
            let date = calendar.date(byAdding: .day, value: cell - offset, to: first)!
            let active = dayString(date) == dayString(selected)
            let done = recorded(date)
            Button {
              selected = dateFromDay(dayString(date))
            } label: {
              VStack(spacing: 3) {
                Text("\(cell - offset + 1)").font(
                  .body.weight(active || done ? .semibold : .regular)
                )
                .frame(width: 33, height: 33)
                .background(
                  active
                    ? SundayPalette(night: store.night).chart
                    : done ? SundayPalette(night: store.night).chart.opacity(0.17) : .clear,
                  in: Circle()
                )
                .foregroundStyle(active ? Color.white : .primary)
                Capsule().fill(scheduled(date) ? SundayPalette(night: store.night).chart : .clear)
                  .frame(width: 13, height: 3)
              }.frame(maxWidth: .infinity, minHeight: 43)
            }.buttonStyle(SundayButtonStyle())
              .accessibilityLabel(
                dateTitle(dayString(date)) + (done ? ", workout recorded" : "")
                  + (scheduled(date) ? ", program scheduled" : "")
              )
              .accessibilityAddTraits(active ? .isSelected : [])
          }
        }
      }
    }.onAppear { month = selected }
  }
  private func shift(_ amount: Int) {
    month = calendar.date(byAdding: .month, value: amount, to: first)!
  }
}
