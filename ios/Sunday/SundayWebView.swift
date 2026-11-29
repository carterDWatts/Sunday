import UIKit
import WebKit

/// Keep native text selection and the system keyboard without WebKit's form toolbar.
/// WebKit forwards the content responder's accessory request to this public override.
final class SundayWebView: WKWebView {
    override var inputAccessoryView: UIView? { nil }
}
