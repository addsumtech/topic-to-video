# TTS Voices

## Voice spec format

Set `meta.voice` in `storyboard.json` before running `tts.py`:

```json
"meta": {
  "voice": "say:Samantha"
}
```

Format: `"provider:name"`. Provider is `voxcpm` (local VoxCPM2, the default when installed), `edge` (free neural, the
default otherwise), `say` (offline macOS fallback), `openai`, or `minimax` (cloud, paid).

**Word times, for every voice.** Captions, cuts and reveals follow when each word is spoken. edge reports that with its
audio. For every other voice `scripts/word_align.py` works it out from the finished clip and its words, on this machine:
an online voice's text goes to the service the user picked and nowhere else, and `say` and VoxCPM2 need no network at
all. It needs faster-whisper and its `small` model once (464 MB; `voxcpm_setup.py install` brings both on Apple Silicon):
`python3 -m pip install faster-whisper && hf download Systran/faster-whisper-small`. Without them a voice other than
edge is refused before it is made, so nothing is paid for a clip that cannot be used. A clip that does not say its words
is an error with the reason (`tts.py` exits 1, `validate.py` refuses the board), never times guessed from the text. An
existing recording: `python3 scripts/word_align.py clip.mp3 --text "the words it says"`.

---

## Local: macOS `say`

No network, no API key. `say` writes AIFF, which tts.py rewraps losslessly as `.wav` (Remotion's bundled
ffprobe refuses `say`'s AIFF); duration measured via `ffprobe`.

**Recommended English voices:**

| Voice | Character | Preview command |
|---|---|---|
| `Samantha` | Default, clear American female | `say -v Samantha "This is a test"` |
| `Alex` | American male, natural cadence | `say -v Alex "This is a test"` |
| `Daniel` | British English male | `say -v Daniel "This is a test"` |
| `Karen` | Australian English female | `say -v Karen "This is a test"` |
| `Moira` | Irish English female | `say -v Moira "This is a test"` |

List all voices installed on your system:
```bash
say -v '?'
```

### Non-English voices (multi-language)

The narration language lives in `meta.language` (`en`, `zh`, `ja`, …). When it is non-English
and you leave the default `say:Samantha`, `tts.py` automatically swaps in a matching voice so
the audio isn't read by an English engine. You can always override with an explicit
`meta.voice`.

| `meta.language` | Auto `say` voice | Notes |
|---|---|---|
| `en` | `Samantha` | default |
| `zh` | `Tingting` | Mandarin; `Sinji` (Cantonese), `Meijia` (Taiwan) also exist |
| `ja` | `Kyoko` | Japanese |
| `ko` | `Yuna` | Korean |
| `es` | `Monica` | Spanish; `Paulina` (Mexico) |
| `fr` | `Thomas` | French; `Amelie` (Canada) |
| `de` | `Anna` | German |
| `it` | `Alice` | Italian |
| `pt` | `Luciana` | Portuguese (Brazil) |
| `ru` | `Milena` | Russian |
| `nl` | `Xander` | Dutch |
| `hi` | `Lekha` | Hindi |

If a voice isn't installed, `say` errors and `tts.py` falls back to the language-matched say voice
(e.g. say:Tingting for zh) and prints a notice. Install voices via **System Settings → Accessibility →
Spoken Content → System Voice → Manage Voices**, or run `say -v '?'` to see what you have.

**Cloud TTS is language-agnostic:** OpenAI/ElevenLabs voices speak whatever language the
input text is in, so for `openai:*` you don't need a per-language voice — just write the
narration in the target language.

**Rate:** `say` runs at 175 wpm by default (tts.py hard-codes `-r 175`).
This maps well to the 140–160 wpm speaking target. **CJK note:** `-r` semantics differ for CJK voices
(rate is per-syllable, not wpm) — preview with e.g. `say -v Tingting 你好世界` and judge against the
4–6 chars/sec narration target instead — the synthesizer speaks
slightly faster than natural, which feels natural for voice-over.
To slow down for clarity you can edit the `rate` default in `tts.py`
(`_say` function, `rate=175`).

### Previewing narration before a full render

```bash
say -v Samantha "Your narration text here"
```

Run this for any slide where you're unsure about pacing or pronunciation
before committing to a full TTS pass.

---

## Local: VoxCPM2 (offline, Apple Silicon — the default voice when installed)

VoxCPM2 (`mlx-community/VoxCPM2-8bit`, Apache-2.0, 3.2 GB, 48 kHz, 30 languages incl. zh/en) runs on the Mac through
MLX: the text never leaves the machine, not for the voice and not for its word times (above).

**It is the default when ready**: Apple Silicon, the skill's VoxCPM2 venv installed, the model on disk, and
faster-whisper with its `small` model (the word times). Otherwise the default is edge, and every voicing says why
in one line: `[tts] VoxCPM2 not ready (not installed (its venv …): python3 scripts/voxcpm_setup.py install), using edge`.
An explicit `meta.voice` / `--voice` always wins. `python3 scripts/doctor.py` reports it.

**Offered at the voice checkpoint (SKILL.md step 4).** `python3 scripts/voxcpm_setup.py status` prints one line:
- `ready` — VoxCPM2 is the voice; nothing to ask.
- `ask: …` — Apple Silicon, not installed, never declined. Ask (`AskUserQuestion`, recommended first): **download
  VoxCPM2** (~3.5 GB: the model 3.0 GB + the word-timing model 464 MB, plus mlx-audio; local and offline afterwards; can
  clone a reference voice) · **edge-tts** (online, no download). Yes → `python3 scripts/voxcpm_setup.py install`.
  No → edge, remembered: `python3 scripts/user_profile.py set default voice_engine edge --said "<their words>"`.
- `edge: …` — not Apple Silicon, or the user already chose edge: use edge, ask nothing.
Changing one's mind: `voxcpm_setup.py install` at any time, or `user_profile.py forget default voice_engine` to be asked
again. With no one to ask (a non-interactive run): VoxCPM2 if ready, else edge — never a download unasked.

**`voxcpm_setup.py install`** is idempotent (run it again to resume a broken download), shows each download's progress
and verifies the result. It makes the skill's OWN venv, `~/.topic-to-video/venvs/voxcpm` (`TTV_VOXCPM_VENV`
overrides), and installs mlx-audio there — never into the Python the skill runs on, whose numpy and transformers
mlx-audio would replace. Voicing runs in that venv through `scripts/voxcpm_worker.py`, one process per run that loads
the model once for every line. The model goes to the Hugging Face cache (`~/.cache/huggingface/hub`, or
`$HF_HUB_CACHE`); nothing downloads at voicing time (the model is loaded from its folder with `HF_HUB_OFFLINE=1`).
A model kept elsewhere: `hf download mlx-community/VoxCPM2-8bit --local-dir <dir>` and `export TTV_VOXCPM_MODEL=<dir>`.
Off Apple Silicon it refuses (MLX is Apple-Silicon only).

**Try it** (one Chinese sentence to a file, run in the skill folder):

```bash
python3 scripts/say.py "今天我们用三分钟，讲清楚地球内部是什么样子。" --out ~/Desktop/voxcpm_try.mp3 --voice voxcpm
```

**Compare it with edge by ear** (the same lines in both engines -> `edge.wav`, `voxcpm.wav`, `text.txt`):

```bash
python3 scripts/voice_compare.py "第一句。" "第二句。" "第三句。" --out-dir ~/Desktop/voice_compare
```

**Pick it**: `meta.voice` (storyboard.json) / `voice` (script.json) / `say.py --voice` / `script_audition.py --voice`:

| Spec | Voice |
|---|---|
| `voxcpm` | the default designed voice for the language (female; `meta.voice_gender: male` for male) |
| `voxcpm:design=<description>` | a voice designed from your description, e.g. `voxcpm:design=A calm adult male narrator` |
| `voxcpm:ref=<clip.wav>` | cloned from a clip (path relative to the film folder) |

**One voice for the whole film.** Generated from text alone, VoxCPM2 samples a new speaker on every line. So the voice
is designed ONCE (a description, a fixed seed) into `<film>/voxcpm_voice_<hash>.wav`, and the first voicing — the
audition, `say.py --lines`, or `tts.py` — records `voxcpm:ref=voxcpm_voice_<hash>.wav` in the script. Every line, and
every line voiced again after an edit, is cloned from that clip under the same seed. Keep the clip with the film: if
it is gone, voicing stops rather than invent a new voice.

**The voice is measured before it is kept** (`scripts/voice_cast.py`, run by every design). The same description is
another speaker at every seed: "A young man, lively and curious" came out at 113, 159, 196, 211, 157 and 128 Hz over
six seeds, and the first draw used to be the film's voice. Now it draws again (up to 8 times) until the clip and a
line cloned from it are both in the pitch range of the person described. `NOT AS DESCRIBED` means none was: reword it,
and do not offer that voice under that description. What a description should be: who (man or woman, an age), then two
or three words of manner. The manner moves the pitch: "warm and friendly, relaxed storyteller" gave a man in 7 draws
of 7, "lively and curious" or "playful" in 7 of 47 (it pulls a man's voice up into a woman's range). A voice you
describe is designed on the film's own first lines, whose manner every line then copies. Every line is then held to
the film: one that comes out more than 2.5 semitones off the clip, or 5 dB off the lines voiced before it, is spoken
again, up to 4 takes, 10 for a short line, which strays most (cloned under one seed, a film's lines still ran from 172 to
281 Hz; a four-word line came out as a shout). Age, warmth and humour are for the user's ear.
`voice_cast.py <clip> --want "<description>"` measures any clip, whichever engine made it.

**A reference voice** — offered at the same checkpoint: a voice designed from a description (the default) or "use my
reference clip". 5-15 s of clean speech, any format ffmpeg reads; no transcript is needed (mlx-audio's VoxCPM2 clones
from the audio alone — its `ref_text` is accepted and unused). It must be **the user's own voice or one they have the
right to use** — never anyone else's. The skill never clones a real person by default.

```bash
python3 scripts/voxcpm_setup.py reference <film_dir> ~/Desktop/my_voice.m4a
```

It copies the clip into the film as `voxcpm_ref_<hash>.wav` and records `voxcpm:ref=voxcpm_ref_<hash>.wav` as the
film's voice, so every line and every re-voiced line is cloned from it.

---

## edge-tts (free online neural voice — the default when VoxCPM2 is not installed)

`edge-tts` uses Microsoft Edge's free online neural voices — far more natural than `say`,
and it runs on any OS (not just macOS). Install once:

```bash
pip install edge-tts
```

Set a voice by accent + gender; the id goes in `meta.voice` as `edge:<id>`:

```json
"meta": { "voice": "edge:en-GB-SoniaNeural" }
```

| Lang | Accent | Female | Male |
|---|---|---|---|
| en | US | en-US-EmmaNeural | en-US-AndrewNeural |
| en | UK | en-GB-SoniaNeural | en-GB-RyanNeural |
| en | AU | en-AU-NatashaNeural | en-AU-WilliamNeural |
| en | IN | en-IN-NeerjaNeural | en-IN-PrabhatNeural |
| zh | Mainland | zh-CN-XiaoxiaoNeural | zh-CN-YunyangNeural |
| zh | HK | zh-HK-HiuMaanNeural | zh-HK-WanLungNeural |
| zh | TW | zh-TW-HsiaoChenNeural | zh-TW-YunJheNeural |
| ja | — | ja-JP-NanamiNeural | ja-JP-KeitaNeural |
| ko | — | ko-KR-SunHiNeural | ko-KR-InJoonNeural |
| es | — | es-ES-ElviraNeural | es-ES-AlvaroNeural |
| fr | — | fr-FR-DeniseNeural | fr-FR-HenriNeural |
| de | — | de-DE-KatjaNeural | de-DE-ConradNeural |
| pt | — | pt-BR-FranciscaNeural | pt-BR-AntonioNeural |
| it | — | it-IT-ElsaNeural | it-IT-DiegoNeural |
| ru | — | ru-RU-SvetlanaNeural | ru-RU-DmitryNeural |
| nl | — | nl-NL-ColetteNeural | nl-NL-MaartenNeural |
| hi | — | hi-IN-SwaraNeural | hi-IN-MadhurNeural |

Anything not listed: `python -m edge_tts --list-voices` and use any id as `edge:<id>`.

**Notes:** needs network (it's a free, unauthenticated cloud endpoint — an unofficial Edge
service, stable for years but not contractual). When edge-tts is unavailable, tts.py falls
back to macOS `say`. edge-tts also writes `audio/NN.words.json` (per-word start times) alongside
the `.mp3`; when present, `render_html` uses these timings to reveal each cued HTML point exactly
when its anchor phrase is spoken (audio-synced reveals).

---

## Cloud: OpenAI TTS

```json
"meta": {
  "voice": "openai:alloy"
}
```

Requires:
```bash
export OPENAI_API_KEY="sk-..."
```

Model used: `gpt-4o-mini-tts`. Audio is returned as `.mp3`.

**Available OpenAI voices:** `alloy`, `echo`, `fable`, `onyx`, `nova`, `shimmer`.

`alloy` and `nova` work well for technical presentations. `onyx` is a deeper
male voice. Preview at: https://platform.openai.com/docs/guides/text-to-speech

### Fallback behavior

If the OpenAI call fails for any reason (missing key, network error, rate
limit), `tts.py` automatically falls back to the language-matched say voice (e.g. say:Tingting for zh)
and logs:

```
[tts] openai failed (<reason>); falling back to say:Tingting for zh
```

The fallback slide gets a `.wav` file instead of `.mp3`. Rendering continues
normally — `ffprobe` measures the actual duration from whichever file was
produced.

---

## Cloud: MiniMax T2A (most natural — especially Chinese)

MiniMax's neural voices sound markedly more human than edge-tts, and its Mandarin is excellent.
Paid (per-character), needs an API key. Pick it when naturalness matters more than the free tier.

```json
"meta": {
  "voice": "minimax:Chinese (Mandarin)_IntellectualGirl",
  "language": "zh"
}
```

Or let the skill choose a curated voice for the language + gender:
```json
"meta": { "voice": "minimax", "language": "zh", "voice_gender": "female" }
```

Key (never persisted — request fresh each run):
```bash
export MINIMAX_API_KEY="..."        # or put it in ~/.minimax_key
```

**Region — auto-detected, nothing to set.** MiniMax has two account regions with separate key
namespaces (international `api.minimax.io`, mainland `api.minimax.chat`); a key only works on its own
region's host. `tts.py` tries both automatically — a wrong-region key returns `2049 "invalid api key"`,
which the skill treats as "try the other host" — then caches whichever works for the rest of the run.
So an international **or** mainland key just works. To pin one host explicitly, set
`"minimax_base": "https://api.minimax.chat/v1/t2a_v2"` (this disables the auto-retry). If a mainland
setup returns a group error, add `"minimax_group_id": "<your GroupId>"`.

**Model:** `meta.tts_model` (default `speech-02-hd`; bump to `speech-2.6-hd` / `speech-2.8-hd` for the
latest if your account has them). Audio comes back hex-encoded and is written as `.mp3`.

**Curated voices (the skill's catalog):**

| language | female | male |
|---|---|---|
| `zh` | `Chinese (Mandarin)_IntellectualGirl` | `Chinese (Mandarin)_Reliable_Executive` |
| `en` | `English_Graceful_Lady` | `English_Trustworth_Man` |

Any of MiniMax's 300+ system voices works — set `meta.voice` to `minimax:<voice_id>`. Other good
picks: `English_expressive_narrator`, `Chinese (Mandarin)_News_Anchor`. Full list:
https://platform.minimax.io/docs/faq/system-voice-id

The **auto catalog covers `en` and `zh`** (used by a bare `"minimax"`). For any other language, pass an
**explicit** `minimax:<voice_id>` — MiniMax has `Japanese_*`, `Korean_*`, `Spanish_*`, … voices; a bare
`"minimax"` outside en/zh falls back to a neutral English narrator, which won't pronounce that language
well. Tip: list your account's exact voices with a POST to `/v1/get_voice` (`{"voice_type":"system"}`).

**Word times** are worked out on this machine from the clip it returns ("Word times, for every voice", at the top), so
captions and `data-cue` reveals follow its words as they do edge's.

### Fallback behavior

If the MiniMax call fails (missing key, network, bad `voice_id`/`tts_model`, quota), `tts.py` falls
back to the language-matched `say` voice and logs `[tts] minimax failed (<reason>); falling back to
say:<voice>`. That slide gets a `.wav`; rendering continues.

---

## Changing voice mid-project

1. Edit `meta.voice` in `storyboard.json`.
2. Re-run `tts.py`:
   ```bash
   python scripts/tts.py out/
   ```
   This re-synthesizes all slides and updates `audio` + `duration` fields.
3. Re-run `render.py` to pick up the new audio.

To re-synthesize only one slide (e.g., index 3):
```bash
python scripts/tts.py out/ --only 3
```
