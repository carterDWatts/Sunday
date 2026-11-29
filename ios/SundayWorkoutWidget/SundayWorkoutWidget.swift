import ActivityKit
import SwiftUI
import WidgetKit

@main struct SundayWorkoutWidgets: WidgetBundle {
    var body: some Widget { SundayWorkoutActivity() }
}
struct SundayWorkoutActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for:WorkoutActivityAttributes.self) { context in
            WorkoutLockView(context:context)
                .activityBackgroundTint(context.state.dark ? Color(red:0.03,green:0.06,blue:0.08) : .white)
                .activitySystemActionForegroundColor(context.state.dark ? .white : .black)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) { Image(systemName:"dumbbell").foregroundStyle(accent(context.state)) }
                DynamicIslandExpandedRegion(.trailing) { clock(context.state) }
                DynamicIslandExpandedRegion(.bottom) { WorkoutLockView(context:context,compact:true) }
            } compactLeading: { Image(systemName:"dumbbell").foregroundStyle(accent(context.state)) }
            compactTrailing: { clock(context.state).frame(maxWidth:55) }
            minimal: { Image(systemName:"dumbbell") }
            .keylineTint(accent(context.state))
        }
    }
}
private func accent(_ state:WorkoutActivityAttributes.ContentState)->Color { state.dark ? Color(red:0.63,green:0.84,blue:0.91) : Color(red:0.87,green:0.68,blue:0.20) }
@ViewBuilder private func clock(_ state:WorkoutActivityAttributes.ContentState)->some View {
    if let end=state.restEnd { Text(timerInterval:Date()...max(Date(),end),countsDown:true).monospacedDigit().multilineTextAlignment(.trailing) }
    else { Text(state.started,style:.timer).monospacedDigit().multilineTextAlignment(.trailing) }
}
private struct WorkoutLockView:View {
    var context:ActivityViewContext<WorkoutActivityAttributes>
    var compact=false
    var body:some View {
        let state=context.state,id=context.attributes.workoutID
        VStack(alignment:.leading,spacing:8) {
            if !compact { HStack { Text(state.title).font(.caption).foregroundStyle(.secondary).lineLimit(1);Spacer();clock(state).font(.caption).frame(width:64,alignment:.trailing) } }
            HStack {
                VStack(alignment:.leading,spacing:2) { Text(state.exercise).font(.subheadline.weight(.semibold)).lineLimit(1);Text(state.detail).font(.caption).foregroundStyle(.secondary).lineLimit(1) }
                Spacer(minLength:12)
                if let token=state.setToken { Button(intent:WorkoutControlIntent(id,"complete",token)) { Image(systemName:"checkmark").frame(width:36,height:32) }.accessibilityLabel("Complete set").tint(accent(state)) }
            }
            if let end=state.restEnd,let start=state.restStart {
                HStack { Button("−10s",intent:WorkoutControlIntent(id,"less"));Spacer();Button("Skip",intent:WorkoutControlIntent(id,"skip"));Spacer();Button("+10s",intent:WorkoutControlIntent(id,"more")) }.font(.caption).buttonStyle(.plain).foregroundStyle(accent(state))
                ProgressView(timerInterval:start...max(start.addingTimeInterval(1),end),countsDown:true).tint(accent(state)).labelsHidden()
            }
        }.padding(compact ? 4 : 14).foregroundStyle(state.dark ? Color.white : Color.black)
    }
}
