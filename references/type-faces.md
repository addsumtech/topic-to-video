# Type faces: which letters this film should have

Open this when you choose the film's face (`agents/film-designer.md`, "Letters come from the subject").

**Two kinds of letters.** Letters that stand ON something in the picture (a shop sign, a page, a label, a dial) are part
of that object: set them as the real one is set, from its photograph. The film's OWN words (a number, a title, the
captions) are its second voice, and that is the one that gets left at a default: the Nellie Bly trial (2026-12-27) set
1889 in a wide modern grotesque and gave no reason; the same frame in a Bodoni of the period was the better one.

**Choose it like the colours.** Ask where the subject's own words were printed: the newspaper that ran the story, the
form that was filled in, the sign on the road, the manual, the screen. Take the closest free face. Then:
- Set the film's REAL words (its biggest number, its longest caption) in three candidates over one keyframe, look at
  100 %, choose. A name on a list tells you nothing about these words.
- One face, or two that differ clearly (a display face and its quiet companion), with the same jobs all film. Captions
  take the quiet one: a book weight that reads in a second at caption size. A Didone's hairlines vanish there.
- Digits are lining and even (`font-variant-numeric: lining-nums tabular-nums`); look at the face's digits first.
- Every language on screen needs its own choice; the Latin digits inside Chinese text come from the same choice.
- A neutral grotesque is right for a present-day product, an interface, a mechanism with no period. Say so, like any
  other choice. Not right: a period face as fancy dress (blackletter for "old", brush script for "China").

Record it in `shot_plan.json`: `"type": {"display": "Bodoni Moda", "text": "Libre Caslon Text", "why": "..."}`.

**Bundled** (`assets/fonts/`, all SIL OFL): Bodoni Moda, Playfair Display, Source Serif 4, Inter, IBM Plex Sans, IBM Plex
Mono, Space Grotesk, JetBrains Mono, Baloo 2, Bangers; Chinese, simplified: Noto Serif SC, Noto Sans SC, TTV Kai (a
written Kai), TTV Display (an oblique headline face).
**Any other free face**: `python3 scripts/asset_fetch.py <film_dir> font "<Family>"` fetches a Google Fonts family with its
licence into `assets/font/`; load it with `@font-face` (toolbox: every face loaded before the first frame). Each family
below was there on 2026-12-27.

| Where the subject's words lived | Faces |
|---|---|
| Books, pamphlets, letters before 1800 | IM Fell English, Libre Caslon Text, Libre Baskerville |
| Newspapers, magazines, science of the 1800s | Bodoni Moda, Old Standard TT, Libre Caslon Display |
| Posters, playbills, shop fronts of the 1800s | Abril Fatface, Ultra, Alfa Slab One, Rye (the American West only) |
| Headlines and advertising 1900-1950 | League Gothic, Libre Franklin |
| Typed records, telegrams, case files | Special Elite, Courier Prime |
| 1920s-30s glamour, cinema | Limelight, Poiret One |
| Modernism, transport, the space age | Jost (after Futura), Archivo, Inter |
| Roads, cockpits, plates | Overpass (highway signs), B612 (aircraft displays), Barlow |
| Terminals, code, early computers | VT323, IBM Plex Mono, JetBrains Mono |
| A person's own hand | Caveat; better, their real handwriting, photographed |
| Chinese print, history, literature | Noto Serif SC (Song), ZCOOL XiaoWei; TTV Kai for teaching and letters |
| Chinese headlines, today | Noto Sans SC heavy, TTV Display, ZCOOL QingKe HuangYou |
| Chinese brush, where a brush wrote it | Ma Shan Zheng (Kai), Zhi Mang Xing (running), Liu Jian Mao Cao (cursive) |
| Japanese print · Korean print · Arabic print | Shippori Mincho, Zen Old Mincho · Nanum Myeongjo · Amiri |
