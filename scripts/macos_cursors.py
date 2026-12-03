#!/usr/bin/env python3
"""macos_cursors — this Mac's own pointers, for assets/html/uikit.js (UIKit.cursors): never a drawn imitation.

    python3 scripts/macos_cursors.py <film_dir>          # -> <film_dir>/cursors/{arrow,pointinghand,ibeam,openhand,closedhand}.png + cursors.json

The arrow is NSCursor.arrow's own picture (its largest representation); the hands and the I-beam are the system's
vector cursor PDFs (HIServices, the macos27/ design where the system has one, as NSCursor itself uses), drawn with the
shadow their info.plist gives (blur, colour, offset). Each PNG is 8x; cursors.json gives each one's size and hot spot
in points, which on a screen laid out in CSS px is its real size (a 14" laptop at 1512x982 shows the arrow 28x40 pt
with its shadow margin). Apple's artwork: it is read from the Mac at film time and stays in the film folder (the
skill's repository does not carry it). Needs macOS with the Swift toolchain (Xcode command line tools).
Exit 0 written, 2 not a Mac / no swift / usage.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

SWIFT = r'''
import AppKit
_ = NSApplication.shared
let out = CommandLine.arguments[1]
let S: CGFloat = 8
let D = "/System/Library/Frameworks/ApplicationServices.framework/Versions/A/Frameworks/HIServices.framework/Versions/A/Resources/cursors"
func save(_ name: String, _ size: NSSize, _ drawIt: () -> Void) {
  let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int((size.width * S).rounded()), pixelsHigh: Int((size.height * S).rounded()),
    bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
  rep.size = size
  NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
  NSGraphicsContext.current!.imageInterpolation = .high
  drawIt(); NSGraphicsContext.restoreGraphicsState()
  try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: out + "/" + name + ".png"))
}
var meta: [String] = []
let a = NSCursor.arrow
save("arrow", a.image.size) { a.image.draw(in: NSRect(origin: .zero, size: a.image.size)) }
meta.append("\"arrow\": {\"size\": [\(a.image.size.width), \(a.image.size.height)], \"hot\": [\(a.hotSpot.x), \(a.hotSpot.y)], \"from\": \"NSCursor.arrow\"}")
for (n, dir) in [("pointinghand", "pointinghand"), ("ibeam", "ibeamhorizontal"), ("openhand", "openhand"), ("closedhand", "closedhand")] {
  let base = FileManager.default.fileExists(atPath: D + "/macos27/" + dir) ? D + "/macos27/" + dir : D + "/" + dir
  let im = NSImage(contentsOfFile: base + "/cursor.pdf")!
  let p = NSDictionary(contentsOfFile: base + "/info.plist")!
  let num = { (k: String) -> CGFloat in CGFloat((p[k] as? NSNumber)?.doubleValue ?? 0) }
  let sc = (p["shadowcolor"] as? [NSNumber]) ?? [0, 0, 0, 0]
  save(n, im.size) {
    if sc[3].doubleValue > 0 {
      let s = NSShadow(); s.shadowBlurRadius = num("blur"); s.shadowOffset = NSSize(width: num("shadowoffsetx"), height: num("shadowoffsety"))
      s.shadowColor = NSColor(deviceRed: CGFloat(sc[0].doubleValue), green: CGFloat(sc[1].doubleValue), blue: CGFloat(sc[2].doubleValue), alpha: CGFloat(sc[3].doubleValue)); s.set()
    }
    im.draw(in: NSRect(origin: .zero, size: im.size))
  }
  meta.append("\"\(n)\": {\"size\": [\(im.size.width), \(im.size.height)], \"hot\": [\(num("hotx")), \(num("hoty"))], \"from\": \"\(base.replacingOccurrences(of: D + "/", with: ""))\"}")
}
print("{" + meta.joined(separator: ", ") + "}")
'''


def main(argv):
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__, file=sys.stderr)
        return 2
    if sys.platform != "darwin" or not shutil.which("swift"):
        print("[macos_cursors] needs macOS with swift (xcode-select --install): the pointers are read from the Mac",
              file=sys.stderr)
        return 2
    out = os.path.join(os.path.abspath(argv[0]), "cursors")
    os.makedirs(out, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "cursors.swift")
        with open(src, "w") as f:
            f.write(SWIFT)
        r = subprocess.run(["swift", src, out], capture_output=True, text=True)
    if r.returncode != 0:
        print("[macos_cursors] swift failed: %s" % (r.stderr.strip()[-800:]), file=sys.stderr)
        return 2
    meta = json.loads(r.stdout.strip().splitlines()[-1])
    with open(os.path.join(out, "cursors.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print("[macos_cursors] %s: %s" % (out, ", ".join("%s %gx%g pt" % (k, v["size"][0], v["size"][1]) for k, v in meta.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
