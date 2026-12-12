#!/usr/bin/env python3
"""Draw README's top banner (EN and CN): the name and the promise on the left, a wall of REAL frames from films the
skill made on the right, one prompt bubble tied to the film it became. HTML + Lucide icons, rendered by headless Chrome.

    python3 docs/assets/banner.py          # -> docs/assets/banner.jpg, banner-cn.jpg

The frames are docs/assets/films/*.jpg (the README gallery's posters): add a film there and it can join the wall.
"""
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILMS = HERE / "films"
FONTS = HERE.parents[1] / "assets" / "fonts"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
W, H, SCALE = 1680, 640, 2

# the wall, row by row (4 x 3); FEATURE is the one the prompt bubble points at
WALL = ["mri-explainer", "sky-blue-sunset", "excalidraw-promo-45s", "gemini-4-models",
        "qr-torn-corner", "shenzhen-border-town", "titanic-sinking", "claude-getting-started",
        "diamond-sparkle-3d", "meta-muse-promo-52s", "slide-maker-promo-45s", "grok-bot-promo-38s"]
FEATURE = "diamond-sparkle-3d"

ICON = {  # Lucide (ISC)
    "box": '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/>',
    "chart": '<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
    "screen": '<rect width="20" height="14" x="2" y="3" rx="2"/><line x1="8" x2="16" y1="21" y2="21"/><line x1="12" x2="12" y1="17" y2="21"/>',
    "lang": '<path d="m5 8 6 6"/><path d="m4 14 6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/><path d="m22 22-5-10-5 10"/><path d="M14 18h6"/>',
    "shield": '<path d="M20 13c0 5-3.5 7.5-7.7 9a1 1 0 0 1-.7 0C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.2-2.7a1.2 1.2 0 0 1 1.5 0C14.5 3.8 17 5 19 5a1 1 0 0 1 1 1Z"/><path d="m9 12 2 2 4-4"/>',
}
TEXT = {
    "en": dict(eyebrow="A skill for Claude Code and Codex", tag="One sentence in.<br><em>A finished film out.</em>",
               sub="Researched, narrated, designed and fact-checked. Every frame built in code, on your own machine, free by default.",
               chips=[("box", "Real 3D"), ("chart", "Real data"), ("screen", "Real app screens"), ("shield", "Fact-checked"), ("lang", "Any language")],
               prompt="“Why does a diamond sparkle?”"),
    "cn": dict(eyebrow="Claude Code 与 Codex 技能", tag="一句话进去，<br><em>一部成片出来。</em>",
               sub="调研、解说、设计、事实核查一条龙；每一帧都用代码搭出来，在你自己的电脑上，默认免费。",
               chips=[("box", "真 3D"), ("chart", "真数据"), ("screen", "真实应用界面"), ("shield", "逐句核查"), ("lang", "任何语言")],
               prompt="「钻石为什么会闪？」"),
}


def page(lang):
    t, cn = TEXT[lang], lang == "cn"
    sans = "'PingFang SC', 'Inter', sans-serif" if cn else "'Inter', 'PingFang SC', sans-serif"
    tiles = "".join(f'<div class="f{" feat" if k == FEATURE else ""}" id="{k}"><img src="{(FILMS / (k + ".jpg")).as_uri()}"></div>'
                    for k in WALL)
    chips = "".join(f'<span class="chip"><svg viewBox="0 0 24 24">{ICON[i]}</svg>{s}</span>' for i, s in t["chips"])
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: 'Inter'; src: url('{(FONTS / "Inter-VF.ttf").as_uri()}'); font-weight: 100 900; }}
* {{ margin: 0; box-sizing: border-box; }}
body {{ width: {W}px; height: {H}px; overflow: hidden; position: relative; font-family: {sans}; color: #fff;
  background: radial-gradient(900px 620px at 78% 40%, #24215e 0%, #14152c 52%, #0c0d1a 100%); }}
.grid {{ position: absolute; inset: 0; opacity: .5;
  background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px);
  background-size: 40px 40px; }}
.stage {{ position: absolute; left: 690px; top: -122px; width: 1240px; height: 720px; perspective: 1700px; }}
.wall {{ position: absolute; left: 40px; top: 84px; display: grid; grid-template-columns: repeat(4, 300px); gap: 20px;
  transform: rotateY(26deg) rotateX(7deg) rotateZ(-1.5deg); transform-origin: 0% 50%; }}
.f {{ width: 300px; height: 169px; border-radius: 10px; overflow: hidden; background: #000;
  box-shadow: 0 0 0 1px rgba(255,255,255,.10), 0 18px 40px rgba(0,0,0,.55); }}
.f img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
.f.feat {{ box-shadow: 0 0 0 3px #e5532a, 0 0 0 10px rgba(229,83,42,.22), 0 24px 60px rgba(0,0,0,.6); }}
.fade {{ position: absolute; inset: 0; pointer-events: none;
  background: linear-gradient(90deg, #0d0e1c 0%, #0d0e1c 36%, rgba(13,14,28,.85) 42%, rgba(13,14,28,0) 52%),
              linear-gradient(0deg, rgba(12,13,26,.55) 0%, rgba(12,13,26,0) 22%); }}
.copy {{ position: absolute; left: 76px; top: 82px; width: 600px; }}
.eyebrow {{ display: inline-flex; align-items: center; gap: 10px; font: 560 {17 if cn else 16}px/1 {sans};
  color: #c9c7ff; letter-spacing: {'.06em' if cn else '.01em'}; padding: 9px 16px; border-radius: 999px;
  background: rgba(120,114,255,.14); box-shadow: inset 0 0 0 1px rgba(160,155,255,.28); }}
.eyebrow i {{ width: 7px; height: 7px; border-radius: 50%; background: #e5532a; box-shadow: 0 0 10px #e5532a; }}
h1 {{ margin-top: 26px; font: 760 84px/1 'Inter', sans-serif; letter-spacing: -.035em; }}
.tag {{ margin-top: 22px; font: {640 if cn else 620} {40 if cn else 38}px/1.22 {sans}; letter-spacing: {'.01em' if cn else '-.02em'}; color: #e9e8f5; }}
.tag em {{ font-style: normal; background: linear-gradient(90deg, #ff8a5c, #e5532a 60%, #ffb38f); -webkit-background-clip: text; color: transparent; }}
.sub {{ margin-top: 20px; font: 440 {19 if cn else 18}px/1.55 {sans}; color: #a3a6bd; width: 540px; }}
.chips {{ margin-top: 26px; display: flex; flex-wrap: wrap; gap: 10px; width: 600px; }}
.chip {{ display: inline-flex; align-items: center; gap: 8px; padding: 9px 15px 9px 12px; border-radius: 12px;
  font: 560 {17 if cn else 16}px/1 {sans}; color: #e6e6f2; background: rgba(255,255,255,.06);
  box-shadow: inset 0 0 0 1px rgba(255,255,255,.12); }}
.chip svg {{ width: 18px; height: 18px; fill: none; stroke: #ff8a5c; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }}
.bubble {{ position: absolute; white-space: nowrap; background: #fff; color: #1b1e26; border-radius: 16px;
  padding: 13px 20px 13px 16px; font: 600 {21 if cn else 20}px/1 {sans}; display: flex; align-items: center; gap: 12px;
  box-shadow: 0 18px 44px rgba(0,0,0,.45); }}
.bubble b {{ width: 30px; height: 30px; border-radius: 50%; background: #3b37c9; color: #fff; display: grid; place-items: center;
  font: 650 {14 if cn else 12}px/1 {sans}; }}
.bubble:after {{ content: ''; position: absolute; left: 34px; top: -7px; width: 16px; height: 16px; background: #fff;
  transform: rotate(45deg); border-radius: 3px; }}
.link {{ position: absolute; height: 2px; background: repeating-linear-gradient(90deg, #e5532a 0 6px, transparent 6px 11px); transform-origin: 0 50%; }}
</style></head><body>
<div class="grid"></div>
<div class="stage"><div class="wall">{tiles}</div></div>
<div class="fade"></div>
<div class="copy">
  <div class="eyebrow"><i></i>{t['eyebrow']}</div>
  <h1>topic-to-video</h1>
  <div class="tag">{t['tag']}</div>
  <div class="sub">{t['sub']}</div>
  <div class="chips">{chips}</div>
</div>
<div class="bubble" id="bubble"><b>{'你' if cn else 'You'}</b>{t['prompt']}</div>
<script>
// pin the prompt bubble just under the featured frame (the sentence it began as), wherever the wall's perspective puts it
const r = document.getElementById('{FEATURE}').getBoundingClientRect(), b = document.getElementById('bubble');
const bw = b.offsetWidth, bh = b.offsetHeight;
b.style.left = Math.round(r.left + 18) + 'px'; b.style.top = Math.round(r.bottom + 20) + 'px';
</script>
</body></html>"""


def render(lang, out):
    with tempfile.TemporaryDirectory() as d:
        html = Path(d) / "p.html"
        html.write_text(page(lang), encoding="utf-8")
        png = Path(d) / "p.png"
        # Chrome exits non-zero after a good screenshot on some builds: judge by the fresh file
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                        f"--user-data-dir={d}/prof", f"--window-size={W},{H}", f"--force-device-scale-factor={SCALE}",
                        "--virtual-time-budget=4000", f"--screenshot={png}", html.as_uri()], capture_output=True, timeout=120)
        assert png.exists() and png.stat().st_size > 100_000, "chrome wrote no screenshot"
        from PIL import Image
        im = Image.open(png).convert("RGB")
        assert im.size == (W * SCALE, H * SCALE), im.size
        im.save(out, quality=90)
        print("->", out, im.size)


if __name__ == "__main__":
    render("en", HERE / "banner.jpg")
    render("cn", HERE / "banner-cn.jpg")
