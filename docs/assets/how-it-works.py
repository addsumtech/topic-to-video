#!/usr/bin/env python3
"""Draw README's how-it-works banner (EN and CN) from one layout: HTML + Lucide line icons, rendered by headless Chrome.

    python3 docs/assets/how-it-works.py          # -> docs/assets/how-it-works.jpg, how-it-works-cn.jpg

Edit STATIONS / FLAGS when the pipeline changes; the five decision moments are the stations with a flag.
"""
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONTS = HERE.parents[1] / "assets" / "fonts"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
W, H, SCALE = 1680, 540, 2

I = {  # Lucide (ISC), 24-grid, one family
    "ask": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M13 8H7"/><path d="M17 12H7"/>',
    "research": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "understand": '<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/>',
    "script": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="m9 15 2 2 4-4"/>',
    "voice": '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/>',
    "design": '<circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/><circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/>'
              '<circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/><circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/>'
              '<path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z"/>',
    "cut": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M7 3v18"/><path d="M3 7.5h4"/><path d="M3 12h18"/>'
           '<path d="M3 16.5h4"/><path d="M17 3v18"/><path d="M17 7.5h4"/><path d="M17 16.5h4"/>',
    "build": '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/>'
             '<path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/>',
    "sound": '<path d="M2 13a2 2 0 0 0 2-2V7a2 2 0 0 1 4 0v13a2 2 0 0 0 4 0V4a2 2 0 0 1 4 0v13a2 2 0 0 0 4 0v-4a2 2 0 0 1 2-2"/>',
    "check": '<path d="M20 13c0 5-3.5 7.5-7.7 9a1 1 0 0 1-.7 0C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.2-2.7a1.2 1.2 0 0 1 1.5 0C14.5 3.8 17 5 19 5a1 1 0 0 1 1 1Z"/><path d="m9 12 2 2 4-4"/>',
    "film": '<polygon points="7 4 20 12 7 20 7 4"/>',
}

# (icon, EN name, EN line, CN name, CN line); CN lines break by hand (<br>): balance splits Chinese words
STATIONS = [
    ("ask", "Ask", "What, for whom, how long", "提需求", "做什么<br>给谁看、多长"),
    ("research", "Research", "Every fact pinned to its source page", "调研", "每个事实<br>钉在原文页面上"),
    ("understand", "Understanding", "How it works, on one screen", "理解确认", "一屏讲清<br>它怎么运作"),
    ("script", "Script", "Written for the ear, then fact-checked", "脚本", "为耳朵而写<br>逐句事实核查"),
    ("voice", "Voice", "Hear the script, then pick a voice", "配音", "先听稿<br>再选声音"),
    ("design", "Design", "Three concepts, finished keyframes", "设计", "三个方向<br>成品关键帧"),
    ("cut", "Rough cut", "The whole film on the real voice", "粗剪", "整部片<br>对上真实配音"),
    ("build", "Build", "Every frame built in code", "制作", "每一帧<br>用代码搭出来"),
    ("sound", "Sound", "Effects on real events", "声音", "音效只配<br>真实动作"),
    ("check", "Checks", "Auto-checks, then every shot by eye", "检查", "自动检查<br>再逐镜头过目"),
    ("film", "Your film", "MP4 + captions on your Desktop", "成片", "MP4 + 字幕<br>放到桌面"),
]
FLAGS = {0: ("What to make", "做什么"), 2: ("Got it right?", "理解对不对"), 4: ("The voice", "选声音"),
         5: ("The look", "选设计"), 6: ("The cut", "看粗剪")}
PHASES = [(0, 2, "Understand", "弄懂"), (3, 4, "Write and hear", "写与听"), (5, 6, "Design", "设计"),
          (7, 10, "Make", "制作")]
TEXT = {
    "en": dict(prompt='“Make a two-minute explainer on <span class="slot">your topic</span>.”', you="You",
               crew="The crew", legend='<b>★</b> You decide · five moments<br><span>everything between runs on its own</span>'),
    "cn": dict(prompt='「做一个两分钟的讲解片：<span class="slot">你的题目</span>」', you="你", crew="团队",
               legend='<b>★</b> 由你拍板 · 一共五处<br><span>其余全部自动完成</span>'),
}

X0, DX = 214, 140          # station centres
TRACK_Y, FLAG_Y = 258, 160


def page(lang):
    t, cn = TEXT[lang], lang == "cn"
    sans = "'Inter', 'PingFang SC', sans-serif" if not cn else "'PingFang SC', 'Inter', sans-serif"
    nodes, flags, phases = [], [], []
    for i, (icon, en, enl, zh, zhl) in enumerate(STATIONS):
        x = X0 + i * DX
        name, line = (zh, zhl) if cn else (en, enl)
        cls = "node" + (" decide" if i in FLAGS else "") + (" last" if icon == "film" else "")
        nodes.append(f'<div class="{cls}" style="left:{x - 36}px;top:{TRACK_Y - 36}px"><svg viewBox="0 0 24 24">{I[icon]}</svg></div>'
                     f'<div class="lab" style="left:{x - 68}px;top:{TRACK_Y + 52}px"><b>{name}</b><span>{line}</span></div>')
        if i in FLAGS:
            f = FLAGS[i][1 if cn else 0]
            flags.append(f'<div class="flag" style="left:{x}px;top:{FLAG_Y}px"><i>★</i>{f}</div>'
                         f'<div class="stem" style="left:{x - 1}px;top:{FLAG_Y + 20}px;height:{TRACK_Y - 37 - FLAG_Y - 20}px"></div>')
    for a, b, en, zh in PHASES:
        xa, xb = X0 + a * DX - 58, X0 + b * DX + 58
        phases.append(f'<div class="phase" style="left:{xa}px;width:{xb - xa}px"><span>{zh if cn else en}</span></div>')
    holes = "".join(f'<i style="left:{x}px"></i>' for x in range(8, 10 * DX + 60, 18))
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: 'Inter'; src: url('file://{FONTS}/Inter-VF.ttf'); font-weight: 100 900; }}
* {{ margin: 0; box-sizing: border-box; }}
body {{ width: {W}px; height: {H}px; overflow: hidden; font-family: {sans}; color: #1b1e26;
  background: radial-gradient(1200px 520px at 50% 46%, #fbfaf7 0%, #f1eee8 62%, #e9e5dd 100%);
  font-feature-settings: 'tnum' 0, 'lnum' 1; }}
.abs, .node, .lab, .flag, .stem, .phase {{ position: absolute; }}
.you {{ position: absolute; left: 56px; top: 44px; display: flex; align-items: center; gap: 16px; }}
.av {{ width: 46px; height: 46px; border-radius: 50%; background: #3b37c9; color: #fff; display: grid; place-items: center;
  font: 650 {17 if cn else 15}px/1 {sans}; letter-spacing: .01em; box-shadow: 0 6px 16px rgba(59,55,201,.28); }}
.bubble {{ background: #fff; border-radius: 18px; padding: 15px 26px; font: 560 24px/1.2 {sans}; letter-spacing: -.005em;
  box-shadow: 0 1px 0 rgba(0,0,0,.04), 0 14px 34px rgba(40,34,20,.10); position: relative; }}
.bubble:before {{ content: ''; position: absolute; left: -7px; top: 19px; width: 16px; height: 16px; background: #fff;
  transform: rotate(45deg); border-radius: 3px; }}
.slot {{ color: #3b37c9; background: #eceafd; border-radius: 8px; padding: 2px 10px; margin: 0 2px; }}
.legend {{ position: absolute; right: 56px; top: 50px; text-align: right; font: 560 18px/1.5 {sans}; color: #2a2e38; }}
.legend b {{ color: #e5532a; font-weight: 700; }}
.legend span {{ color: #6b7180; font-weight: 450; font-size: 15px; }}
.lane {{ position: absolute; left: 56px; font: 650 12px/1 'Inter', sans-serif; letter-spacing: .16em; text-transform: uppercase; color: #8a8f9b; }}
.lane.cn {{ font: 600 14px/1 {sans}; letter-spacing: .3em; }}
.lane.y {{ color: #e5532a; }}
.track {{ position: absolute; left: {X0 - 30}px; top: {TRACK_Y - 13}px; width: {10 * DX + 60}px; height: 26px; border-radius: 6px;
  background: linear-gradient(90deg, #4743d6, #3b37c9 60%, #2c28a8);
  box-shadow: 0 0 0 1px rgba(59,55,201,.18), 0 8px 26px rgba(59,55,201,.30); overflow: hidden; }}
.track i {{ position: absolute; top: 5px; width: 8px; height: 4px; border-radius: 1.5px; background: rgba(255,255,255,.55); }}
.track i:nth-child(n) {{ box-shadow: 0 12px 0 rgba(255,255,255,.55); }}
.node {{ width: 72px; height: 72px; border-radius: 50%; background: #fff; display: grid; place-items: center;
  box-shadow: 0 0 0 1px rgba(27,30,38,.06), 0 10px 24px rgba(30,28,60,.16); }}
.node svg {{ width: 30px; height: 30px; fill: none; stroke: #1f232c; stroke-width: 1.75; stroke-linecap: round; stroke-linejoin: round; }}
.node.decide {{ box-shadow: 0 0 0 3px #e5532a, 0 0 0 9px rgba(229,83,42,.13), 0 10px 24px rgba(30,28,60,.16); }}
.node.last {{ background: #1b1e26; box-shadow: 0 0 0 6px rgba(59,55,201,.20), 0 12px 30px rgba(20,18,50,.35); }}
.node.last svg {{ stroke: #fff; fill: #fff; width: 26px; height: 26px; margin-left: 4px; }}
.lab {{ width: 136px; text-align: center; text-wrap: balance; }}
.lab span {{ text-wrap: balance; }}
.lab b {{ display: block; font: 680 {19 if cn else 17}px/1.2 {sans}; letter-spacing: {'.02em' if cn else '-.01em'}; }}
.lab span {{ display: block; margin-top: 7px; font: 450 {14 if cn else 13}px/1.45 {sans}; color: #5d6371; }}
.flag {{ transform: translateX(-50%); white-space: nowrap; background: #e5532a; color: #fff; border-radius: 999px;
  padding: 0 14px 0 11px; height: 30px; display: flex; align-items: center; gap: 6px;
  font: 620 {15 if cn else 14}px/1 {sans}; box-shadow: 0 6px 16px rgba(229,83,42,.32); }}
.flag i {{ font-style: normal; font-size: 13px; opacity: .95; }}
.stem {{ width: 2px; background: repeating-linear-gradient(#e5532a 0 5px, transparent 5px 9px); opacity: .8; }}
.phase {{ top: 440px; height: 14px; border: 1.5px solid #c9c3b8; border-top: 0; border-radius: 0 0 10px 10px; }}
.phase span {{ position: absolute; left: 50%; top: 22px; transform: translateX(-50%); white-space: nowrap;
  font: 640 12px/1 'Inter', {sans}; letter-spacing: .16em; text-transform: uppercase; color: #8a8f9b; }}
.cn .phase span {{ font: 600 14px/1 {sans}; letter-spacing: .3em; }}
</style></head><body class="{lang}">
<div class="you"><div class="av">{t['you']}</div><div class="bubble">{t['prompt']}</div></div>
<div class="legend">{t['legend']}</div>
<div class="lane y{' cn' if cn else ''}" style="top:{FLAG_Y + 9}px">{t['you']}</div>
<div class="lane{' cn' if cn else ''}" style="top:{TRACK_Y - 6}px">{t['crew']}</div>
<div class="track">{holes}</div>
{''.join(flags)}{''.join(nodes)}{''.join(phases)}
</body></html>"""


def render(lang, out):
    with tempfile.TemporaryDirectory() as d:
        html = Path(d) / "p.html"
        html.write_text(page(lang), encoding="utf-8")
        png = Path(d) / "p.png"
        # Chrome exits non-zero after a good screenshot on some builds: judge by the fresh file
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={d}/prof",
                        f"--window-size={W},{H}", f"--force-device-scale-factor={SCALE}", "--virtual-time-budget=3000",
                        f"--screenshot={png}", html.as_uri()], capture_output=True, timeout=120)
        assert png.exists() and png.stat().st_size > 50_000, "chrome wrote no screenshot"
        from PIL import Image
        im = Image.open(png).convert("RGB")
        assert im.size == (W * SCALE, H * SCALE), im.size
        im.save(out, quality=90)
        print("->", out, im.size)


if __name__ == "__main__":
    render("en", HERE / "how-it-works.jpg")
    render("cn", HERE / "how-it-works-cn.jpg")
