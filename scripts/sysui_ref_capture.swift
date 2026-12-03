// sysui_ref_capture.swift — the real macOS window chrome, for assets/html/sysui/macos.js to be measured against.
// Opens TWO windows of its own (a SwiftUI sidebar + toolbar window and a plain titled one, generic words only) over a
// flat grey backdrop of its own, so no material samples anything personal; makes each key in turn as a non-activating
// panel (the user's app stays active; nothing is typed or clicked), prints AppKit's metrics (menu bar font, safe area,
// title bar heights, traffic-light frames) and captures each window with `screencapture -l <its id>` (with and without
// the shadow), then quits. Never captures the screen, the Dock, the menu bar or another app's window.
//   swiftc -O scripts/sysui_ref_capture.swift -o /tmp/sysui_cap && /tmp/sysui_cap <out dir>
import AppKit
import SwiftUI

final class KeyLookWindow: NSPanel {
  override var canBecomeKey: Bool { true }
  override var canBecomeMain: Bool { true }
}

struct Sidebar: View {

  let items: [(String, String)] = [("Recents", "clock"), ("Applications", "square.grid.2x2"), ("Desktop", "menubar.dock.rectangle"), ("Documents", "doc"), ("Downloads", "arrow.down.circle")]
  var body: some View {
    NavigationSplitView {
      List(selection: .constant(Optional("Documents"))) {
        Section("Favorites") {
          ForEach(items, id: \.0) { it in Label(it.0, systemImage: it.1).tag(Optional(it.0)) }
        }
      }
      .navigationSplitViewColumnWidth(180)
    } detail: {
      Color(nsColor: .textBackgroundColor)
    }
    .navigationTitle("Documents")
    .toolbar {
      ToolbarItem(placement: .navigation) { Button(action: {}) { Image(systemName: "chevron.left") } }
      ToolbarItem { Button(action: {}) { Image(systemName: "square.grid.2x2") } }
      ToolbarItem { Button(action: {}) { Image(systemName: "magnifyingglass") } }
    }
  }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let scr = NSScreen.main!
let out = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "."
var lines: [String] = []
func put(_ s: String) { lines.append(s); print(s) }
put("os \(ProcessInfo.processInfo.operatingSystemVersionString)")
put("screen frame \(scr.frame) visible \(scr.visibleFrame) scale \(scr.backingScaleFactor) safeTop \(scr.safeAreaInsets.top)")
put("statusBarThickness \(NSStatusBar.system.thickness)")
let mb = NSFont.menuBarFont(ofSize: 0), tb = NSFont.titleBarFont(ofSize: 0), sys = NSFont.systemFont(ofSize: 0)
put("menuBarFont \(mb.fontName) \(mb.pointSize)  titleBarFont \(tb.fontName) \(tb.pointSize)  systemFont \(sys.fontName) \(sys.pointSize)")

// backdrop: a flat mid grey of our own, so no personal pixel is sampled by any material
let back = NSWindow(contentRect: NSRect(x: 60, y: 60, width: 1500, height: 820), styleMask: [.borderless], backing: .buffered, defer: false)
back.backgroundColor = NSColor(srgbRed: 0.55, green: 0.58, blue: 0.62, alpha: 1)
back.orderFrontRegardless()

let wa = KeyLookWindow(contentRect: NSRect(x: 120, y: 160, width: 760, height: 460),
  styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView, .nonactivatingPanel], backing: .buffered, defer: false)
wa.contentViewController = NSHostingController(rootView: Sidebar())
wa.setContentSize(NSSize(width: 760, height: 460))
wa.orderFrontRegardless()

let wb = KeyLookWindow(contentRect: NSRect(x: 940, y: 220, width: 520, height: 340), styleMask: [.titled, .closable, .miniaturizable, .resizable, .nonactivatingPanel], backing: .buffered, defer: false)
wb.title = "Untitled"
wb.orderFrontRegardless()

func report(_ w: NSWindow, _ name: String) {
  put("\(name) frame \(w.frame) contentLayoutRect \(w.contentLayoutRect) titlebarH \(w.frame.height - w.contentLayoutRect.height - w.contentLayoutRect.minY)")
  for (k, b) in [("close", NSWindow.ButtonType.closeButton), ("min", .miniaturizeButton), ("zoom", .zoomButton)] {
    if let v = w.standardWindowButton(b) { put("  \(k) frameInWindow \(v.convert(v.bounds, to: nil))") }
  }
}
DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) {
  report(wa, "sidebarWin"); report(wb, "plainWin")
  for (w, n) in [(wa, "sidebar"), (wb, "plain")] {
    w.makeKeyAndOrderFront(nil); w.makeMain()
    RunLoop.current.run(until: Date().addingTimeInterval(0.8))
    for (flag, suf) in [("-o", "noshadow"), ("", "shadow")] {
      let p = Process(); p.launchPath = "/usr/sbin/screencapture"
      p.arguments = ["-x", "-l", String(w.windowNumber)] + (flag.isEmpty ? [] : [flag]) + ["\(out)/key_\(n)_\(suf).png"]
      p.launch(); p.waitUntilExit()
    }
  }
  try? lines.joined(separator: "\n").write(toFile: "\(out)/metrics.txt", atomically: true, encoding: .utf8)
  app.terminate(nil)
}
app.run()
