// sysui_ref_capture.swift — the real macOS window chrome, for assets/html/sysui/macos.js to be measured against.
// Opens TWO windows of its own (a SwiftUI sidebar + toolbar window and a plain titled one, generic words only) over a
// flat grey backdrop of its own, so no material samples anything personal; makes each key in turn as a non-activating
// panel (the user's app stays active; nothing is typed or clicked), prints AppKit's metrics (menu bar font, safe area,
// title bar heights, traffic-light frames) and captures each window with `screencapture -l <its id>` (with and without
// the shadow). Then the states (2026-12-03): the plain window's lights with their hover glyphs (NSThemeFrame's
// _mouseInGroup: answered yes; the pointer is never moved), and a menu of generic items dropped from a status item of its
// own (opened by performClick on its own button, lit with NSMenu's highlightItem:, closed after ~2 s; its window bounds
// vs the button frame give the drop offset). Never captures the screen, the Dock, the menu bar or another app's window.
//   swiftc -O scripts/sysui_ref_capture.swift -o /tmp/sysui_cap && /tmp/sysui_cap <out dir>
import AppKit
import ObjectiveC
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
  captureStates()
}

// the status item exists from launch (made later, its button would not open its menu)
let si = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
si.button?.title = "Probe"
let menu = NSMenu()
menu.autoenablesItems = false
for (t, k, mods) in [("New Window", "n", NSEvent.ModifierFlags.command), ("New Tab", "t", .command), ("Open…", "o", .command), ("", "", []), ("Close Window", "w", [.command, .shift]), ("Open Recent", "", []), ("Print…", "p", .command)] {
  if t.isEmpty { menu.addItem(.separator()); continue }
  let it = NSMenuItem(title: t, action: nil, keyEquivalent: k); it.keyEquivalentModifierMask = mods; menu.addItem(it)
  if t == "Open Recent" { let sm = NSMenu(); sm.addItem(withTitle: "Clear Menu", action: nil, keyEquivalent: ""); it.submenu = sm }
  it.isEnabled = t != "Print…"
}
si.menu = menu

func cap(_ wid: Int, _ name: String, shadow: Bool) {
  let p = Process(); p.launchPath = "/usr/sbin/screencapture"
  p.arguments = ["-x", "-l", String(wid)] + (shadow ? [] : ["-o"]) + ["\(out)/\(name).png"]; p.launch(); p.waitUntilExit()
}
func captureStates() {
  // the lights' hover glyphs: the theme frame asks _mouseInGroup: whether the pointer is over them
  let m = class_getInstanceMethod(NSClassFromString("NSThemeFrame")!, NSSelectorFromString("_mouseInGroup:"))!
  let yes: @convention(block) (AnyObject, AnyObject?) -> Bool = { _, _ in true }
  method_setImplementation(m, imp_implementationWithBlock(yes))
  wb.collectionBehavior = [.fullScreenPrimary]   // a document window's zoom light is full screen (the two triangles)
  wb.makeKeyAndOrderFront(nil)
  for b in [NSWindow.ButtonType.closeButton, .miniaturizeButton, .zoomButton] { wb.standardWindowButton(b)?.needsDisplay = true }
  RunLoop.current.run(until: Date().addingTimeInterval(0.8))
  cap(wb.windowNumber, "hover_plain_noshadow", shadow: false)
  // a dropped menu: generic items under a status item of our own, over our grey backdrop
  back.setFrame(NSRect(x: scr.frame.minX, y: scr.frame.maxY - 700, width: scr.frame.width, height: 700 - 34), display: true)
  back.level = .statusBar
  if let bw = si.button?.window { put("statusButton screenFrame \(bw.frame)") }
  let menuWins = { (CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as! [[String: Any]]).filter { ($0[kCGWindowLayer as String] as? Int) == 101 && ($0[kCGWindowOwnerPID as String] as? Int32) == getpid() } }
  var step = 0
  let tm = Timer(timeInterval: 0.9, repeats: true) { tm in   // fires inside the menu's tracking loop
    step += 1
    for w in menuWins() {
      let id = w[kCGWindowNumber as String] as! Int
      if step == 1 { put("menu bounds \(w[kCGWindowBounds as String]!)"); cap(id, "menu_plain_noshadow", shadow: false); cap(id, "menu_plain_shadow", shadow: true) }
      else { cap(id, "menu_hl_noshadow", shadow: false) }
    }
    if step == 1 { menu.perform(NSSelectorFromString("highlightItem:"), with: menu.item(at: 1)); return }
    menu.cancelTracking(); tm.invalidate()
    try? lines.joined(separator: "\n").write(toFile: "\(out)/metrics.txt", atomically: true, encoding: .utf8)
    DispatchQueue.main.async { app.terminate(nil) }
  }
  RunLoop.main.add(tm, forMode: .common)
  si.button?.performClick(nil)
}
app.run()
