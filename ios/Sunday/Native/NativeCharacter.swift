import SwiftUI

/// The same vector character appears on launch and beside the latest reply.
struct SundayCharacter: View {
  var night: Bool
  var thinking: Bool
  @Environment(\.accessibilityReduceMotion) private var reduced
  var body: some View {
    let reduceMotion = reduced
    return TimelineView(.animation(minimumInterval: 0.08, paused: reduced)) { context in
      let t = reduced ? 0 : context.date.timeIntervalSinceReferenceDate
      Canvas { context, size in
        var c = context
        let scale = min(size.width, size.height) / 48
        c.translateBy(x: (size.width - 48 * scale) / 2, y: (size.height - 48 * scale) / 2)
        c.scaleBy(x: scale, y: scale)
        c.translateBy(x: 0, y: reduced ? 0 : sin(t * (thinking ? 2.5 : 1)) * 0.7)
        if night { moon(&c, t) } else { sun(&c, t) }
      }
    }
    .visualEffect { content, proxy in
      content.rotationEffect(
        .degrees(reduceMotion ? 0 : sin(Double(proxy.frame(in: .global).minY) / 130) * 3))
    }
    .accessibilityLabel(night ? "Moon and star" : "Sunny").allowsHitTesting(false)
  }
  private let ink = Color(red: 0.075, green: 0.137, blue: 0.192)
  private func stroke(
    _ c: inout GraphicsContext, _ path: Path, _ color: Color, _ width: Double = 1.2
  ) {
    c.stroke(
      path, with: .color(color),
      style: StrokeStyle(lineWidth: width, lineCap: .round, lineJoin: .round))
  }
  private func rotate(_ c: inout GraphicsContext, _ degrees: Double, around p: CGPoint) {
    c.translateBy(x: p.x, y: p.y)
    c.rotate(by: .degrees(degrees))
    c.translateBy(x: -p.x, y: -p.y)
  }
  private func moon(_ c: inout GraphicsContext, _ t: Double) {
    var pet = c
    pet.translateBy(x: 17, y: -1.2 + (reduced ? 0 : sin(t * 1.4) * 0.6))
    pet.scaleBy(x: 0.6, y: 0.6)
    let points: [CGPoint] = [
      .init(x: 35, y: 14.5), .init(x: 37.2, y: 19.2), .init(x: 42.4, y: 19.9),
      .init(x: 38.6, y: 23.6), .init(x: 39.5, y: 28.8), .init(x: 35, y: 26.3),
      .init(x: 30.5, y: 28.8), .init(x: 31.4, y: 23.6), .init(x: 27.6, y: 19.9),
      .init(x: 32.8, y: 19.2),
    ]
    var star = Path()
    star.addLines(points)
    star.closeSubpath()
    pet.fill(star, with: .color(Color(red: 0.65, green: 0.85, blue: 0.94).opacity(0.82)))
    for x in [33.0, 37.0] {
      pet.fill(
        Path(ellipseIn: CGRect(x: x - 0.7, y: 20.6, width: 1.4, height: 1.8)), with: .color(ink))
    }
    var smile = Path()
    smile.move(to: .init(x: 33.7, y: 24))
    smile.addQuadCurve(to: .init(x: 36.3, y: 24), control: .init(x: 35, y: 25.3))
    stroke(&pet, smile, ink, 0.8)
    rotate(&c, -12 + (reduced ? 0 : sin(t / 4) * 1.5), around: .init(x: 24, y: 24))
    var body = Path()
    body.move(to: .init(x: 31, y: 2))
    body.addCurve(
      to: .init(x: 2.5, y: 26), control1: .init(x: 15, y: -2), control2: .init(x: 1, y: 10))
    body.addCurve(
      to: .init(x: 36, y: 44), control1: .init(x: 4, y: 43), control2: .init(x: 21, y: 51))
    body.addCurve(
      to: .init(x: 17, y: 23), control1: .init(x: 24, y: 44), control2: .init(x: 16, y: 35))
    body.addCurve(
      to: .init(x: 31, y: 2), control1: .init(x: 17.8, y: 12), control2: .init(x: 22, y: 3))
    body.closeSubpath()
    c.fill(body, with: .color(Color(red: 0.827, green: 0.89, blue: 0.933)))
    var edge = Path()
    edge.move(to: .init(x: 16, y: 7))
    edge.addCurve(
      to: .init(x: 7, y: 31), control1: .init(x: 7, y: 12), control2: .init(x: 4, y: 23))
    stroke(&c, edge, Color(red: 0.65, green: 0.77, blue: 0.85).opacity(0.4), 1)
    c.translateBy(x: -2, y: -9.6)
    rotate(&c, -5, around: .init(x: 15, y: 34))
    let blink = !reduced && t.truncatingRemainder(dividingBy: 6) < 0.16
    let wink = !thinking && !reduced && t.truncatingRemainder(dividingBy: 13) > 12
    if !blink {
      var left = Path()
      left.move(to: .init(x: 10.5, y: 31.4))
      left.addLine(to: .init(x: 12.7, y: 32))
      left.addQuadCurve(to: .init(x: 11.5, y: 33.1), control: .init(x: 12.6, y: 33.2))
      left.addQuadCurve(to: .init(x: 10.5, y: 31.4), control: .init(x: 10.5, y: 32.9))
      c.fill(left, with: .color(ink))
      if !wink {
        var right = Path()
        right.move(to: .init(x: 15.9, y: 32))
        right.addLine(to: .init(x: 18.1, y: 31.3))
        right.addQuadCurve(to: .init(x: 17, y: 33), control: .init(x: 18, y: 32.9))
        right.addQuadCurve(to: .init(x: 15.9, y: 32), control: .init(x: 16, y: 33))
        c.fill(right, with: .color(ink))
      }
    }
    if blink || wink {
      var eye = Path()
      eye.move(to: .init(x: 15.9, y: 32))
      eye.addQuadCurve(to: .init(x: 18.1, y: 31.8), control: .init(x: 17, y: 31.1))
      stroke(&c, eye, ink, 1.1)
    }
    var brows = Path()
    brows.move(to: .init(x: 10.1, y: 28.9))
    brows.addLine(to: .init(x: 12.9, y: 30))
    brows.move(to: .init(x: 15.6, y: 29.9))
    brows.addLine(to: .init(x: 18.5, y: thinking ? 29 : 28.6))
    stroke(&c, brows, ink, 0.9)
    var mouth = Path()
    mouth.move(to: .init(x: thinking ? 13.6 : 12.6, y: 36.6))
    if thinking {
      mouth.addLine(to: .init(x: 16.2, y: 36.4))
    } else {
      mouth.addQuadCurve(to: .init(x: 17.2, y: 35.5), control: .init(x: 15.1, y: 38))
      mouth.move(to: .init(x: 16.9, y: 35))
      mouth.addLine(to: .init(x: 17.3, y: 36))
    }
    stroke(&c, mouth, ink, 1.1)
  }
  private func sun(_ c: inout GraphicsContext, _ t: Double) {
    let gold = Color(red: 0.98, green: 0.79, blue: 0.28)
    let wave = !thinking && !reduced && t.truncatingRemainder(dividingBy: 14) > 12
    var rays = c
    rotate(&rays, thinking ? sin(t / 2) * 4 : 0, around: .init(x: 24, y: 24))
    for i in 0..<8 {
      let a = Double(i) * Double.pi / 4
      var ray = Path()
      ray.move(to: .init(x: 24 + cos(a) * 18, y: 24 + sin(a) * 18))
      ray.addLine(to: .init(x: 24 + cos(a) * 22, y: 24 + sin(a) * 22))
      stroke(&rays, ray, gold, i % 2 == 0 ? 3 : 2.5)
    }
    if wave {
      var arm = Path()
      arm.move(to: .init(x: 35, y: 29))
      arm.addQuadCurve(to: .init(x: 42, y: 21), control: .init(x: 42, y: 29))
      arm.addLine(to: .init(x: 39, y: 19))
      arm.move(to: .init(x: 42, y: 21))
      arm.addLine(to: .init(x: 43, y: 17))
      arm.move(to: .init(x: 42, y: 21))
      arm.addLine(to: .init(x: 45, y: 19))
      stroke(&c, arm, gold, 2.4)
    }
    c.fill(Path(ellipseIn: CGRect(x: 10.5, y: 10.5, width: 27, height: 27)), with: .color(gold))
    for x in [16.0, 32.0] {
      c.fill(
        Path(ellipseIn: CGRect(x: x - 2.6, y: 25.5, width: 5.2, height: 3)),
        with: .color(Color.orange.opacity(0.3)))
    }
    var shades = c
    shades.translateBy(x: 0, y: wave ? -5 : 0)
    var bridge = Path()
    bridge.move(to: .init(x: 13, y: 19.5))
    bridge.addLine(to: .init(x: 35, y: 19.5))
    bridge.move(to: .init(x: 23, y: 21.5))
    bridge.addLine(to: .init(x: 25, y: 21.5))
    stroke(&shades, bridge, ink, 1.8)
    for x in [14.0, 25.0] {
      var glass = Path()
      glass.move(to: .init(x: x, y: 19.5))
      glass.addLine(to: .init(x: x + 9, y: 19.5))
      glass.addLine(to: .init(x: x + 8.2, y: 23.7))
      glass.addQuadCurve(to: .init(x: x + 4.6, y: 25.7), control: .init(x: x + 7.8, y: 25.7))
      glass.addQuadCurve(to: .init(x: x + 0.8, y: 23.7), control: .init(x: x + 1.2, y: 25.7))
      glass.closeSubpath()
      shades.fill(glass, with: .color(ink))
    }
    if wave {
      for x in [17.5, 26.5] {
        var eye = Path()
        eye.move(to: .init(x: x, y: 24))
        eye.addQuadCurve(to: .init(x: x + 4, y: 24), control: .init(x: x + 2, y: 21))
        stroke(&c, eye, ink, 1.5)
      }
    }
    var mouth = Path()
    mouth.move(to: .init(x: thinking ? 23 : 20.5, y: thinking ? 30 : 29))
    mouth.addQuadCurve(
      to: .init(x: 28, y: thinking ? 29.5 : 28),
      control: .init(x: thinking ? 25 : 24.5, y: thinking ? 29 : wave ? 37 : 32.5))
    if wave {
      mouth.closeSubpath()
      c.fill(mouth, with: .color(ink))
    } else {
      stroke(&c, mouth, ink, 1.8)
    }
  }
}
