#!/usr/bin/env python3
"""macos_icons — this Mac's own app icons and default wallpaper, for assets/html/sysui/macos.js: never a drawn imitation.

    python3 scripts/macos_icons.py <film_dir> [--app id=/path/To.app ...]
        -> <film_dir>/macos/{<id>.png ..., wallpaper.jpg, macos.json}

The icons are the ones the Finder and the Dock show: NSWorkspace's icon for each installed app, drawn at 1024 px; the
Downloads folder and the empty Trash are the system's own (CoreTypes' DownloadsFolder, the Dock's s-trashempty). The
set is the default Dock of macOS 27 as Apple shows it (the newsroom iMac M6 image, sysui_refs): Finder, Apps, Safari,
Messages, Mail, Maps, Photos, FaceTime, Phone, Calendar, Contacts, Reminders, Notes, TV, Music, Keynote, Numbers,
Pages, App Store, iPhone Mirroring, Siri, System Settings, then Downloads and Trash; plus Terminal, and any app a film
names with --app (id=path). An app this Mac does not have is left out and said. The Calendar icon's date is drawn by
the Dock itself (a dock tile plugin), not by the icon file: macos.js draws the day and date on the real icon's blank
face for the film's clock.
The wallpaper is macOS 27's default ("Golden Gate", /System/Library/Wallpapers/.default/DefaultAerial.heic), as JPEG.
Apple's artwork: read from the Mac at film time, kept in the film folder, never committed or shipped (the repository's
.gitignore lists macos/ folders). macos.js falls back to its lookalikes, and says so, when they are absent.
Needs macOS with the Swift toolchain. Exit 0 written, 2 not a Mac / no swift / usage.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

SYS = "/System/Applications/"
DEFAULT = [  # (id, name, bundle) in the default Dock's order (Apple's iMac M6 image, 2026-10); Terminal is extra
    ("finder", "Finder", "/System/Library/CoreServices/Finder.app"), ("apps", "Apps", SYS + "Apps.app"),
    ("safari", "Safari", "/Applications/Safari.app"), ("messages", "Messages", SYS + "Messages.app"),
    ("mail", "Mail", SYS + "Mail.app"), ("maps", "Maps", SYS + "Maps.app"), ("photos", "Photos", SYS + "Photos.app"),
    ("facetime", "FaceTime", SYS + "FaceTime.app"), ("phone", "Phone", SYS + "Phone.app"),
    ("calendar", "Calendar", SYS + "Calendar.app"), ("contacts", "Contacts", SYS + "Contacts.app"),
    ("reminders", "Reminders", SYS + "Reminders.app"), ("notes", "Notes", SYS + "Notes.app"), ("tv", "TV", SYS + "TV.app"),
    ("music", "Music", SYS + "Music.app"), ("keynote", "Keynote", "/Applications/Keynote.app"),
    ("numbers", "Numbers", "/Applications/Numbers.app"), ("pages", "Pages", "/Applications/Pages.app"),
    ("appstore", "App Store", SYS + "App Store.app"), ("mirroring", "iPhone Mirroring", SYS + "iPhone Mirroring.app"),
    ("siri", "Siri", SYS + "Siri AI.app"), ("settings", "System Settings", SYS + "System Settings.app"),
    ("terminal", "Terminal", SYS + "Utilities/Terminal.app"),
]
CORE = "/System/Library/CoreServices/CoreTypes.bundle/Contents/Resources/"
FILES = [("downloads", "Downloads", CORE + "DownloadsFolder.icns"),
         ("trash", "Trash", "/System/Library/CoreServices/Dock.app/Contents/Resources/s-trashempty@2x.png")]
WALLPAPER = "/System/Library/Wallpapers/.default/DefaultAerial.heic"

SWIFT = r'''
import AppKit
_ = NSApplication.shared
let a = CommandLine.arguments, out = a[1]
var i = 2
while i + 2 < a.count + 1 && i + 1 < a.count {
  let id = a[i], path = a[i + 1], kind = a[i + 2]; i += 3
  let im: NSImage = kind == "app" ? NSWorkspace.shared.icon(forFile: path) : NSImage(contentsOfFile: path)!
  let N = 1024
  let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: N, pixelsHigh: N, bitsPerSample: 8, samplesPerPixel: 4,
    hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
  rep.size = NSSize(width: N, height: N)
  NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
  NSGraphicsContext.current!.imageInterpolation = .high
  im.size = NSSize(width: N, height: N)
  im.draw(in: NSRect(x: 0, y: 0, width: N, height: N))
  NSGraphicsContext.restoreGraphicsState()
  try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: out + "/" + id + ".png"))
  print(id)
}
'''


def calendar_face(out):
    """A blank Calendar face: Reminders' white glass icon (same body, rim and shading as the Calendar tile the Dock
    draws) with its list painted over, each row by the body's own colour at that row (sampled at its left margin)."""
    from PIL import Image
    im = Image.open(os.path.join(out, "reminders.png")).convert("RGBA")
    px = im.load()
    for y in range(150, 875):
        x0 = next((x for x in range(100, 512) if px[x, y][3] == 255), None)   # the row's first opaque pixel
        if x0 is None:
            continue
        c = px[x0 + 32, y]                                                   # the body there, inside the rim
        for x in range(max(150, x0 + 32), min(875, 1023 - x0 - 32)):
            px[x, y] = c
    im.save(os.path.join(out, "calendar_face.png"))
    return "calendar_face.png"


def main(argv):
    if not argv or argv[0].startswith("-"):
        print(__doc__, file=sys.stderr)
        return 2
    if sys.platform != "darwin" or not shutil.which("swift"):
        print("[macos_icons] needs macOS with swift (xcode-select --install): the icons are read from the Mac", file=sys.stderr)
        return 2
    extra = []
    for k, v in zip(argv[1:], argv[2:]):
        if k == "--app":
            if "=" not in v:
                print("[macos_icons] --app wants id=/path/To.app", file=sys.stderr)
                return 2
            i, p = v.split("=", 1)
            extra.append((i, os.path.splitext(os.path.basename(p))[0], p))
    out = os.path.join(os.path.abspath(argv[0]), "macos")
    os.makedirs(out, exist_ok=True)
    jobs, apps, missing = [], [], []
    for i, name, p in DEFAULT + extra:
        p = os.path.realpath(p)    # an app reached through a link (Safari) would carry the Finder's alias badge
        if os.path.isdir(p):
            jobs += [i, p, "app"]; apps.append({"id": i, "name": name, "from": p, "dock": i != "terminal" and (i, name) in [(d[0], d[1]) for d in DEFAULT]})
        else:
            missing.append(name)
    for i, name, p in FILES:
        jobs += [i, p, "file"]; apps.append({"id": i, "name": name, "from": p, "end": True})
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "icons.swift")
        with open(src, "w") as f:
            f.write(SWIFT)
        r = subprocess.run(["swift", src, out] + jobs, capture_output=True, text=True)
    if r.returncode != 0:
        print("[macos_icons] swift failed: %s" % r.stderr.strip()[-800:], file=sys.stderr)
        return 2
    face = calendar_face(out) if os.path.isfile(os.path.join(out, "reminders.png")) else None
    wall = None
    if os.path.isfile(WALLPAPER):
        wall = "wallpaper.jpg"
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "92", WALLPAPER, "--out", os.path.join(out, wall)],
                       check=True, capture_output=True)
    meta = {"apps": [dict(a, src=a["id"] + ".png") for a in apps], "wallpaper": wall, "calendarFace": face, "from": "this Mac, " + os.uname().release,
            "missing": missing}
    with open(os.path.join(out, "macos.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print("[macos_icons] %s: %d icons%s, wallpaper %s" % (out, len(apps), (" (not on this Mac: " + ", ".join(missing) + ")") if missing else "",
                                                       wall or "MISSING"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
