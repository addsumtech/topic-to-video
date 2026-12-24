"""Narration text -> per-slide audio. Default macOS 'say'; cloud optional.

Voice spec in storyboard meta['voice']:
  "say:Samantha"        -> local macOS say, voice Samantha
  "openai:alloy"        -> OpenAI TTS (needs OPENAI_API_KEY); falls back to say
  "edge:<id>"           -> edge-tts neural (free, network); also emits per-word timings
  "minimax:<voice_id>"  -> MiniMax T2A (very natural, esp. zh; needs MINIMAX_API_KEY); falls back
                           to say. "minimax" alone picks a voice by language+gender from the catalog.
  "voxcpm[:design=<description>|:ref=<clip.wav>]" -> VoxCPM2, local and offline (MLX, Apple Silicon); the DEFAULT
                           voice when it is ready (voxcpm_status), else edge. One voice per film: see voxcpm_voice.
"""
import argparse, json, os, platform, re, subprocess, sys
import _common
import storyboard as sb

def _read_key_file(path):
    """Read a single-line API key from `path` (e.g. ~/.minimax_key), or None. Never persisted by us."""
    try:
        return (open(os.path.expanduser(path)).read().strip() or None)
    except OSError:
        return None

SAY_EXT = "wav"


def aiff_to_wav(src, dest):
    """A `say` AIFF as 16-bit PCM WAV at its own sample rate — a lossless rewrap, so every measured duration
    holds to the sample. WHY: Remotion's bundled ffprobe cannot read the AIFF `say` (and ffmpeg's AIFF muxer
    after mastering) writes — "Invalid data found when processing input" — so a `say:` voice failed the
    cinematic tier at render time, after the whole board was built."""
    _common.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-c:a", "pcm_s16le", "-map_metadata", "-1", dest])


def _say(text, out_path, voice, rate=175):
    # say writes AIFF; a .wav destination gets it rewrapped losslessly (aiff_to_wav). ffprobe reads its real
    # duration later.
    if not out_path.endswith(".wav"):
        _common.run(["say", "-v", voice, "-r", str(rate), "-o", out_path, text])
        return
    tmp = out_path[:-4] + ".say.aiff"
    try:
        _common.run(["say", "-v", voice, "-r", str(rate), "-o", tmp, text])
        aiff_to_wav(tmp, out_path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _silence(out_path, seconds=1.2):
    """A REAL short silent clip for a deliberately-silent beat (a section divider, or tts run before the
    script is written). Holds the slide on screen for `seconds` instead of `say ' '` (which yields a
    header-only ~0s AIFF that crashes duration probing and flashes for one frame)."""
    sr = 22050 if out_path.endswith((".aiff", "." + SAY_EXT)) else 24000
    _common.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r={sr}:cl=mono",
                 "-t", f"{seconds:.2f}", out_path])

def _openai(text, out_path, voice):
    # Optional upgrade. Lazy import so the skill never hard-depends on it.
    import requests
    # accept the key from the env OR ~/.openai_key (parity with minimax) — the docs tell users to put it
    # in the key file, so reading only the env silently fell back to `say` for a paying OpenAI user.
    key = os.environ.get("OPENAI_API_KEY") or _read_key_file("~/.openai_key")
    if not key:
        raise RuntimeError("no OPENAI_API_KEY")
    r = requests.post(
        "https://api.openai.com/v1/audio/speech",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": "gpt-4o-mini-tts", "voice": voice, "input": text},
        timeout=60)
    r.raise_for_status()
    with open(out_path, "wb") as f:
        f.write(r.content)

# --- MiniMax T2A (cloud, paid, very natural — especially Chinese) ----------------------------
# Endpoint default is the INTERNATIONAL host (GroupId is carried by the key there). On the mainland
# host (api.minimaxi.chat / api.minimax.chat) set meta.minimax_group_id (or MINIMAX_GROUP_ID).
# Two regions with SEPARATE key namespaces — a key only works on the host of the account that
# issued it. We try both automatically (a wrong-region key returns 2049 "invalid api key", which we
# treat as "try the other host"), so the user doesn't have to know or set the region.
MINIMAX_INTL_BASE = "https://api.minimax.io/v1/t2a_v2"      # international accounts
MINIMAX_CN_BASE   = "https://api.minimax.chat/v1/t2a_v2"    # mainland accounts
_MINIMAX_BASE_BY_KEY = {}                                   # cache the working host per key (per run)
MINIMAX_DEFAULT_MODEL = "speech-02-hd"          # natural HD; bump via meta.tts_model (speech-2.6-hd, ...)
# language_boost improves pronunciation (MiniMax wants capitalised language names).
MINIMAX_LANG_BOOST = {
    "zh": "Chinese", "en": "English", "ja": "Japanese", "ko": "Korean", "es": "Spanish",
    "fr": "French", "de": "German", "it": "Italian", "pt": "Portuguese", "ru": "Russian",
    "nl": "Dutch", "hi": "Hindi",
}
# A few curated, professional system voices from MiniMax's current voice library (300+ exist —
# set meta.voice = "minimax:<any voice_id>", list at platform.minimax.io/docs/faq/system-voice-id).
MINIMAX_VOICE_CATALOG = {
    "en": {"female": "English_Graceful_Lady", "male": "English_Trustworth_Man"},
    "zh": {"female": "Chinese (Mandarin)_IntellectualGirl",
           "male": "Chinese (Mandarin)_Reliable_Executive"},
}
MINIMAX_DEFAULT_VOICE = "English_expressive_narrator"   # fallback for languages not in the catalog

# Curated HUMAN-LIKE candidates per language×gender for the voice-sample picker (voice_sample.py):
# natural, conversational, trustworthy — NOT theatrical/character voices (comedian/anime/robot). The
# user listens to these samples and picks; the first of each list is the catalog default.
MINIMAX_VOICE_CANDIDATES = {
    "en": {
        "female": ["English_Graceful_Lady", "English_CalmWoman", "English_SereneWoman",
                   "English_ConfidentWoman", "English_Upbeat_Woman"],
        "male":   ["English_Trustworth_Man", "English_expressive_narrator", "English_Steadymentor",
                   "English_Gentle-voiced_man", "English_Deep-VoicedGentleman"],
    },
    "zh": {
        "female": ["Chinese (Mandarin)_IntellectualGirl", "Chinese (Mandarin)_Warm_Girl",
                   "Chinese (Mandarin)_Sweet_Lady", "Chinese (Mandarin)_Mature_Woman",
                   "Chinese (Mandarin)_Wise_Women"],
        "male":   ["Chinese (Mandarin)_Reliable_Executive", "Chinese (Mandarin)_Gentleman",
                   "Chinese (Mandarin)_Sincere_Adult", "Chinese (Mandarin)_Radio_Host",
                   "Chinese (Mandarin)_Southern_Young_Man"],
    },
}

def minimax_voice_candidates(language, gender="female"):
    """Curated human-like MiniMax voice_ids to sample for (language, gender); [] if none curated
    (caller can still use any voice_id via meta.voice='minimax:<id>')."""
    lang = (language or "").lower().replace("_", "-").split("-")[0]
    g = gender if gender in ("female", "male") else "female"
    return list(MINIMAX_VOICE_CANDIDATES.get(lang, {}).get(g, []))

def resolve_minimax_voice(language, gender="female"):
    """Map (language, gender) to a curated MiniMax voice_id; falls back to a neutral narrator for
    languages not in the catalog. Any voice_id can be used directly via meta.voice='minimax:<id>'."""
    lang = (language or "").lower().replace("_", "-").split("-")[0]
    g = gender if gender in ("female", "male") else "female"
    tbl = MINIMAX_VOICE_CATALOG.get(lang)
    return tbl[g] if tbl else MINIMAX_DEFAULT_VOICE

def _minimax_bases(meta, key):
    """Ordered hosts to try. An explicit meta.minimax_base / MINIMAX_API_BASE forces exactly one.
    Otherwise try both regions (int'l then mainland), but front-load the host cached as working for
    this key so only the FIRST slide of a run pays the region probe."""
    explicit = (meta or {}).get("minimax_base") or os.environ.get("MINIMAX_API_BASE")
    if explicit:
        return [explicit]
    order = [MINIMAX_INTL_BASE, MINIMAX_CN_BASE]
    cached = _MINIMAX_BASE_BY_KEY.get(key)
    if cached in order:
        order = [cached] + [b for b in order if b != cached]
    return order

def _tts_speed(meta):
    """Narration pace multiplier from `meta.tts_speed` (1.0 = natural). Lets a dense deck land in a
    tighter runtime without cutting content. Clamped to MiniMax's valid [0.5, 2.0] band."""
    try:
        return max(0.5, min(2.0, float((meta or {}).get("tts_speed") or 1.0)))
    except (TypeError, ValueError):
        return 1.0

def _edge_rate(meta):
    """edge-tts `rate` string from meta.tts_speed (1.0 = natural → '+0%'). A dense deck can speed the
    neural voice a touch (edge handles ~±30% naturally) to land a tighter runtime without cutting
    content — the same knob _tts_speed feeds MiniMax, mapped to edge's percentage form."""
    pct = round((_tts_speed(meta) - 1.0) * 100)
    return f"{pct:+d}%"

def _minimax(text, out_path, voice, meta):
    """Synthesize via MiniMax T2A v2. Bearer auth; response `data.audio` is HEX-encoded mp3.
    Key from MINIMAX_API_KEY env or ~/.minimax_key (never persisted). Region is auto-detected: a
    wrong-region key returns 2049 ("invalid api key"), so we transparently try the other host. No
    per-word timings, so HTML reveals use the paced fallback (use edge-tts for exact audio-sync)."""
    import requests
    meta = meta or {}
    key = os.environ.get("MINIMAX_API_KEY") or _read_key_file("~/.minimax_key")
    if not key:
        raise RuntimeError("no MINIMAX_API_KEY")
    group = meta.get("minimax_group_id") or os.environ.get("MINIMAX_GROUP_ID")
    lang = (meta.get("language") or "auto").lower().replace("_", "-").split("-")[0]
    body = {
        "model": meta.get("tts_model") or MINIMAX_DEFAULT_MODEL,
        "text": text,
        "stream": False,
        "language_boost": MINIMAX_LANG_BOOST.get(lang, "auto"),
        "output_format": "hex",
        "voice_setting": {"voice_id": voice, "speed": _tts_speed(meta), "vol": 1.0, "pitch": 0},
        "audio_setting": {"sample_rate": 32000, "bitrate": 128000, "format": "mp3", "channel": 1},
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    bases = _minimax_bases(meta, key)
    last = None
    for i, base in enumerate(bases):
        url = f"{base}?GroupId={group}" if group else base
        more = i < len(bases) - 1
        try:
            r = requests.post(url, headers=headers, json=body, timeout=120)
            r.raise_for_status()
            j = r.json()
        except Exception as e:                      # network/HTTP: try the other host if we have one
            last = e
            if more:
                continue
            raise
        br = j.get("base_resp") or {}
        code = br.get("status_code")
        if code == 2049 and more:                   # wrong-region key — try the other host
            last = RuntimeError(f"2049 invalid api key @ {base}")
            continue
        if code not in (0, None):
            hint = ""
            if code == 2049:
                hint = (" — wrong-region key: an international key uses api.minimax.io, a mainland "
                        "key uses api.minimax.chat (tried both). Check the key.")
            elif code == 1008:
                hint = " — the MiniMax account has no balance; add credits in the console."
            raise RuntimeError(f"minimax error {code}: {br.get('status_msg')}{hint}")
        audio_hex = (j.get("data") or {}).get("audio")
        if not audio_hex:
            raise RuntimeError(f"minimax: no audio in response (status {br.get('status_msg')})")
        if not ((meta or {}).get("minimax_base") or os.environ.get("MINIMAX_API_BASE")):
            _MINIMAX_BASE_BY_KEY[key] = base        # remember the working host for the rest of the run
        with open(out_path, "wb") as f:
            f.write(bytes.fromhex(audio_hex))
        return
    raise RuntimeError(f"minimax: all hosts failed ({last})")


# --- VoxCPM2 (local, offline: MLX 8-bit on Apple Silicon) ------------------------------------
# THE DEFAULT VOICE WHEN IT IS READY (film_voice): Apple Silicon, the skill's own VoxCPM2 venv installed, the model on
# disk, and the local recogniser that times its words. `scripts/voxcpm_setup.py install` makes all of it (asked first,
# at the voice checkpoint); nothing here ever downloads (the model is loaded from its folder, HF_HUB_OFFLINE=1). The
# text never leaves the machine: not for the voice, not for the word timings (align_words: the local recogniser).
# ITS OWN PYTHON. mlx-audio pulls numpy 2.5 and transformers 5, so it lives in a venv (VOXCPM_VENV) and speaks through
# scripts/voxcpm_worker.py, one process per run that loads the model once and voices every line sent to it.
# ONE VOICE PER FILM. mlx-audio's VoxCPM2 (models/voxcpm2/voxcpm2.py, 0.6.12) samples its diffusion noise from
# mx.random (dit.py), so a zero-shot or voice-design line is a new speaker each time. A reference clip (`ref_audio`,
# cloning) fixes the speaker. So the voice is DESIGNED once (an instruct for the language, a fixed seed) into
# <film>/voxcpm_voice_<hash>.wav, drawn until it measures as the person described (scripts/voice_cast.py: a "young man"
# was one in 2 draws of 6) — or is the user's own clip — recorded in the script as `voxcpm:ref=<that clip>`, and
# every line, and every line voiced again later, is cloned from it under the same seed, or the next one when it came out
# far from the clip's pitch (voice_cast.steady). `ref_text` is accepted by
# mlx-audio and unused, so a reference clip needs no transcript.
VOXCPM_REPO = "mlx-community/VoxCPM2-8bit"
VOXCPM_SETUP = "python3 scripts/voxcpm_setup.py install"
VOXCPM_SEED = 1234
VOXCPM_STEPS = 7                    # inference_timesteps, as the model card runs it (mlx-audio's own default is 10)
VOXCPM_CFG = 2.0
WHISPER_REPO = "Systran/faster-whisper-small"       # the local recogniser (voice_asr_qa's `small`) that times the words
VOXCPM_DESIGN = {
    ("zh", "female"): "一位成年女性讲解员，声音温暖清晰，语速平稳自然",
    ("zh", "male"): "一位成年男性讲解员，声音沉稳清晰，语速平稳自然",
    ("_", "female"): "An adult female narrator, warm and clear, at a calm, natural pace",
    ("_", "male"): "An adult male narrator, steady and clear, at a calm, natural pace",
}
# what the designed voice says: a neutral sentence (no claim in it); another language designs from the film's own lines
VOXCPM_ANCHOR_TEXT = {
    "zh": "大家好，欢迎收看。今天我们用几分钟时间，把一件看似复杂的事情，从头到尾慢慢讲清楚。",
    "en": "Hello, and welcome. Over the next few minutes, we will take one idea that looks complicated "
          "and walk through it slowly, step by step.",
}
_VOXCPM_WORKER = {}


def voxcpm_venv():
    return os.environ.get("TTV_VOXCPM_VENV") or os.path.join(os.path.expanduser("~"), ".topic-to-video", "venvs", "voxcpm")


def voxcpm_python():
    return os.path.join(voxcpm_venv(), "bin", "python")


def voxcpm_marker():
    """Written by voxcpm_setup.py install once the venv's python has imported mlx_audio: readiness reads this file."""
    return os.path.join(voxcpm_venv(), ".voxcpm-ready")


def _have_module(name):
    import importlib.util
    return importlib.util.find_spec(name) is not None


def _hf_snapshot(repo, need):
    """The local folder of `repo` in the Hugging Face cache when it holds every file in `need` (a glob each), or None.
    A directory listing: no import, no network."""
    import glob
    hub = os.environ.get("HF_HUB_CACHE") or os.path.join(
        os.environ.get("HF_HOME") or os.path.expanduser("~/.cache/huggingface"), "hub")
    base = os.path.join(hub, "models--" + repo.replace("/", "--"))
    try:
        main = open(os.path.join(base, "refs", "main")).read().strip()
    except OSError:
        main = None
    snaps = sorted(glob.glob(os.path.join(base, "snapshots", "*")), key=lambda d: os.path.basename(d) != main)
    return next((d for d in snaps if all(glob.glob(os.path.join(d, n)) for n in need)), None)


def apple_silicon():
    return sys.platform == "darwin" and platform.machine() == "arm64"


def voxcpm_status():
    """(model folder, None) when VoxCPM2 can speak here, else (None, why — with the command that fixes it). Cheap: it
    looks at files, it loads nothing. `TTV_VOXCPM_MODEL` names a model folder of the user's own instead of the HF cache."""
    if not apple_silicon():
        return None, "not Apple Silicon: VoxCPM2 runs on MLX, an M-series Mac only"
    if not (os.path.isfile(voxcpm_python()) and os.path.isfile(voxcpm_marker())):
        return None, "not installed (its venv %s): %s" % (voxcpm_venv(), VOXCPM_SETUP)
    own = os.environ.get("TTV_VOXCPM_MODEL")
    if own:
        ok = os.path.isfile(os.path.join(own, "config.json")) and any(
            n.endswith(".safetensors") for n in (os.listdir(own) if os.path.isdir(own) else []))
        return (own, None) if ok else (None, "model missing at TTV_VOXCPM_MODEL=%s: hf download %s --local-dir %s"
                                       % (own, VOXCPM_REPO, own))
    d = _hf_snapshot(VOXCPM_REPO, ("config.json", "*.safetensors"))
    if not d:
        return None, "model missing: " + VOXCPM_SETUP
    if not (_have_module("faster_whisper") and _hf_snapshot(WHISPER_REPO, ("model.bin",))):
        return None, "no local word timings (faster-whisper and its small model): " + VOXCPM_SETUP
    return d, None


def voxcpm_parse(name):
    """('auto', None) | ('design', <voice description>) | ('ref', <clip path>) for the part after 'voxcpm:'."""
    name = (name or "auto").strip()
    if name == "auto":
        return "auto", None
    kind, _, arg = name.partition("=")
    if kind in ("design", "ref") and arg.strip():
        return kind, arg.strip()
    raise ValueError("meta.voice voxcpm:%s — the voice is voxcpm, voxcpm:design=<a voice description> or "
                     "voxcpm:ref=<a clip of your own voice>.wav" % name)


def voxcpm_design(meta):
    lang = (meta.get("language") or "").lower().split("-")[0]
    g = meta.get("voice_gender") if meta.get("voice_gender") in ("female", "male") else "female"
    return VOXCPM_DESIGN.get((lang, g)) or VOXCPM_DESIGN[("_", g)]


def _voxcpm_generate(text, out_path, seed=None, **kw):
    """One take of VoxCPM2 at the film's seed (a casting draw names its own) into out_path, through this run's worker
    (started once: the model loads once a process, however many lines follow)."""
    mdir, why = voxcpm_status()
    if why:
        raise RuntimeError("VoxCPM2: " + why)
    w = _VOXCPM_WORKER.get(mdir)
    if w is None or w.poll() is not None:
        worker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voxcpm_worker.py")
        w = subprocess.Popen([voxcpm_python(), worker, mdir], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                             encoding="utf-8", env=dict(os.environ, HF_HUB_OFFLINE="1", PYTHONPATH=""))
        _VOXCPM_WORKER[mdir] = w
    job = dict(kw, text=text, out=os.path.abspath(out_path), seed=VOXCPM_SEED if seed is None else seed,
               steps=VOXCPM_STEPS, cfg=VOXCPM_CFG)
    try:
        w.stdin.write(json.dumps(job, ensure_ascii=False) + "\n")
        w.stdin.flush()
        answer = w.stdout.readline()
    except (BrokenPipeError, OSError):
        answer = ""
    if not answer:
        _VOXCPM_WORKER.pop(mdir, None)
        raise RuntimeError("VoxCPM2: the worker stopped (exit %s; its own message is printed above)" % w.poll())
    r = json.loads(answer)
    if r.get("error"):
        raise RuntimeError("VoxCPM2: " + r["error"])


def _voxcpm(text, out_path, name, meta):
    kind, ref = voxcpm_parse(name)
    if kind != "ref" or not os.path.isabs(ref):
        raise ValueError("voxcpm:%s reached the engine unanchored: one voice per film means every line is cloned from the "
                         "film's clip (tts.voxcpm_voice resolves it)" % name)
    if not os.path.isfile(ref):
        raise RuntimeError("VoxCPM2: the voice's reference clip %s is missing" % ref)
    import voice_cast
    voice_cast.steady(text, out_path, ref, _voxcpm_generate, VOXCPM_SEED)


def voxcpm_voice(name, meta, film_dir, texts, log=print):
    """(name to RECORD in the script, name to SPEAK with) for a voxcpm voice in `film_dir`. 'auto' / 'design=…' design
    the voice once into <film_dir>/voxcpm_voice_<hash>.wav (kept: the same design reuses it) and become 'ref=<that clip>';
    'ref=<clip>' is checked to exist (relative to film_dir). A missing recorded clip stops: a new one is a new voice."""
    import hashlib
    import voice_cast
    kind, arg = voxcpm_parse(name)
    if kind == "ref":
        path = arg if os.path.isabs(arg) else os.path.join(film_dir, arg)
        if not os.path.isfile(path):
            raise ValueError("voxcpm: the film's voice clip %s is missing — restore it, or set the voice to voxcpm to "
                             "design a new one (lines already voiced will then not match)" % path)
        return name, "ref=" + os.path.abspath(path)
    design = arg if kind == "design" else voxcpm_design(meta)
    fn = "voxcpm_voice_%s.wav" % hashlib.sha1(design.encode("utf-8")).hexdigest()[:8]
    path = os.path.join(film_dir, fn)
    if not os.path.isfile(path):
        lang = (meta.get("language") or "").lower().split("-")[0]
        # a voice the film DESCRIBES is designed on the film's own opening lines: the clip's manner is cloned into every
        # line, and the neutral greeting made each "quick, playful" voice a slow, calm one
        said = VOXCPM_ANCHOR_TEXT.get(lang) if kind != "design" else ""
        if not said:
            said = ""
            for t in texts:
                if len(said) >= 80:
                    break
                said = (said + " " + (t or "").strip()).strip()
            said = said or VOXCPM_ANCHOR_TEXT.get(lang) or VOXCPM_ANCHOR_TEXT["en"]
        os.makedirs(film_dir or ".", exist_ok=True)
        log("[tts] VoxCPM2: designing the film's voice once (%s, from seed %d) -> %s" % (design, VOXCPM_SEED, path))
        line = max([t.strip() for t in texts if t and t.strip() and len(t) <= 120] or [said], key=len)
        voice_cast.cast(design, said, line, path, _voxcpm_generate, VOXCPM_SEED, log=log)
    return "ref=" + fn, "ref=" + os.path.abspath(path)


def _words_from_boundaries(chunks):
    """Pure: list of edge WordBoundary chunks -> [{'w':word,'t':start_seconds}]. offset is in 100ns ticks."""
    out = []
    for c in chunks:
        if c.get("type") == "WordBoundary":
            out.append({"w": c.get("text", ""), "t": round(c.get("offset", 0) / 1e7, 3)})
    return out

_EDGE_ATTEMPTS = 3


class EdgeNoAudio(RuntimeError):
    """edge-tts gave no audio after its attempts; `transient` is False when the cause was permanent (a 403)."""
    def __init__(self, msg, transient=True):
        super().__init__(msg)
        self.transient = transient

_EDGE_DEADLINE_S = 30.0          # per attempt, plus a little per character: a 200-character beat gets 60 s
_EDGE_DEADLINE_PER_CHAR = 0.15

def _edge(text, out_path, voice, rate="+0%"):
    # edge-tts neural voice via its Python API: streams audio + per-word boundaries in one pass.
    # asyncio.run at this leaf keeps the rest of the pipeline synchronous. `rate` (e.g. '+25%') speeds
    # or slows the voice — the word-boundary times scale with it, so cued reveals stay in sync.
    import asyncio, json, edge_tts
    async def _go():
        audio = bytearray(); chunks = []
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
        async for ch in comm.stream():
            if ch["type"] == "audio":
                audio.extend(ch["data"])
            elif ch["type"] == "WordBoundary":
                chunks.append(ch)
        return bytes(audio), chunks
    # A WALL-CLOCK DEADLINE PER ATTEMPT, then a retry. edge-tts's own receive_timeout bounds one read, not the
    # call: an audition once sat 7 minutes on an established socket that never delivered a byte (a 5-beat
    # audition normally takes seconds; one beat ~2-5 s). An empty stream is a failure too, not a silent mp3.
    deadline = _EDGE_DEADLINE_S + len(text) * _EDGE_DEADLINE_PER_CHAR
    last, audio, chunks = None, b"", []
    import time as _time
    for attempt in range(1, _EDGE_ATTEMPTS + 1):
        try:
            audio, chunks = asyncio.run(asyncio.wait_for(_go(), deadline))
            if not audio:
                raise RuntimeError("the voice service returned no audio")
            break
        except Exception as e:                                     # noqa: BLE001 - retried, then re-raised below
            last = e
            print(f"[tts] edge-tts attempt {attempt}/{_EDGE_ATTEMPTS} for {os.path.basename(out_path)} failed "
                  f"({type(e).__name__}: {str(e) or 'no reply within %.0f s' % deadline})")
            # a PERMANENT failure (a 403: the library is older than the service's token check) fails every attempt
            # the same way — it was retried at once, three times (audit 2026-11-15, step 8)
            if failure_hint("edge", e):
                break
            if attempt < _EDGE_ATTEMPTS:
                _time.sleep(EDGE_BACKOFF[min(attempt - 1, len(EDGE_BACKOFF) - 1)])
    if not audio:
        # it says whether the LAST failure was transient: a plain RuntimeError here was a type speak_retrying's
        # _transient never lists, so the outer backoff retry could never run
        raise EdgeNoAudio(f"edge-tts gave no audio for {out_path} after {attempt} attempts "
                          f"(last: {type(last).__name__}: {last}) — the network or the voice service; run it "
                          "again, or choose another voice engine", transient=not failure_hint("edge", last or "")) from last
    with open(out_path, "wb") as f:
        f.write(audio)
    try:
        words = _words_from_boundaries(chunks)
        if words:
            with open(os.path.splitext(out_path)[0] + ".words.json", "w") as f:
                json.dump(words, f)
    except Exception as e:
        print(f"[tts] word-timing capture failed for {out_path}: {e}")

# ── THE EAR'S TEXT ─────────────────────────────────────────────────────────────────────────────────────
# A Chinese neural voice reading an English initialism inside a Chinese sentence HESITATES. Measured on
# edge-tts zh-CN-XiaoxiaoNeural, in「它用的X很好」: before AI, TTS, API, SSH, CLI, GPU and MRI the voice holds
# the preceding 的 for ~0.23s and then pauses ~0.10s — against 0.11s and 0.025s before macOS, Claude Code,
# Codex or ChatGPT. Written with hyphens (A-I, T-T-S) the same voice reads the letters straight through
# (的 0.11s, pause 0.01-0.03s), and the listener this pipeline works for, given both, picked the hyphenated
# reading as the natural one. Spaces around the English changed nothing (measured identical boundaries).
#
# So the voice is sent the hyphenated form and the frame keeps the written one: this is applied to the text
# SENT TO THE VOICE only, never to `narration` or the caption, and the per-word timings coming back are
# mapped to the written spelling so karaoke still finds "AI" in the caption.
#
# SCOPE, deliberately narrow: 2-3 capitals standing alone. Four-letter and longer runs are where acronyms
# spoken as WORDS live (NASA, JSON, UNESCO), and a letter-by-letter reading would be wrong there; AGPL
# measured the same either way. Three-letter words read as words are listed. Anything else a film wants
# said differently goes in `meta.tts_lexicon` ({written: spoken}), which is applied first and mapped back.
# Off with `meta.tts_spell_initialisms: false`; on by default only for a Chinese edge voice, the one it was
# measured on.
_SPOKEN_AS_WORDS = {"RAM", "ROM", "GIF", "SIM", "LAN", "WAN", "NAT", "CAD", "PIN", "SIG", "ZIP"}
_SPACED_CAPS = re.compile(r"\b(?:[A-Z] ){1,7}[A-Z]\b")
_INITIALISM = re.compile(r"(?<![A-Za-z0-9-])([A-Z]{2,3})(?![A-Za-z0-9])")
_HYPHENATED = re.compile(r"^[A-Z](?:-[A-Z]){1,2}$")


def _spell_initialisms_on(meta, prov, name):
    flag = (meta or {}).get("tts_spell_initialisms", "auto")
    if flag in (True, False):
        return flag
    return prov == "edge" and str(name).lower().startswith("zh-")


def spoken_text(text, meta=None, prov="edge", name="zh-CN-XiaoxiaoNeural"):
    """(text for the voice, {spoken token: written token}) — see the block above. Pure."""
    meta = meta or {}
    t = str(text or "")
    back = {}
    lex = meta.get("tts_lexicon") or {}
    if not isinstance(lex, dict):
        raise ValueError("meta.tts_lexicon must be an object {written: spoken}, got %r" % type(lex).__name__)
    for written, said in sorted(lex.items(), key=lambda kv: -len(str(kv[0]))):
        written, said = str(written), str(said)
        if written and said and written in t:
            t = t.replace(written, said)
            back[said] = written
    # an author's old spelled-out form ("T T S") is rejoined first, so it gets the one reading below
    t = _SPACED_CAPS.sub(lambda m: m.group(0).replace(" ", ""), t)
    if _spell_initialisms_on(meta, prov, name):
        def _hy(m):
            w = m.group(1)
            if w in _SPOKEN_AS_WORDS:
                return w
            said = "-".join(w)
            back[said] = w
            return said
        t = _INITIALISM.sub(_hy, t)
    return t, back


def written_words(words, back):
    """Map the voice's word tokens back to the written spelling, so a caption's karaoke still matches. A reading the
    voice returns as SEVERAL tokens (a lexicon's 一比一比三比一比一 came back as 一 / 比 / 一 / 比 / 三比一比一) is
    rejoined: the run of tokens that spells it becomes one written token, timed at its first."""
    words = list(words or [])
    out, i = [], 0
    while i < len(words):
        w = words[i]; tok = str(w.get("w", ""))
        if tok in back:
            out.append(dict(w, w=back[tok])); i += 1; continue
        joined, j = "", i
        hit = None
        while j < len(words) and len(joined) < max((len(k) for k in back), default=0):
            joined += str(words[j].get("w", "")).replace(" ", "")
            j += 1
            if joined in back and j - i > 1:
                hit = (j, back[joined]); break
        if hit:
            out.append(dict(w, w=hit[1])); i = hit[0]; continue
        if _HYPHENATED.match(tok):
            tok = tok.replace("-", "")
        out.append(dict(w, w=tok)); i += 1
    return out


# An edge voice id written without its "edge:" prefix (zh-CN-XiaoxiaoNeural, zh-CN-liaoning-XiaobeiNeural) is still
# an edge voice: read as a `say` voice it was voiced by the system voice instead (see say_voices).
_EDGE_ID = re.compile(r"^[a-z]{2,3}-[A-Z]{2,4}(-[A-Za-z]+)?-[A-Za-z]+Neural$")


def _provider(voice_spec):
    if ":" in voice_spec:
        prov, name = voice_spec.split(":", 1)
    elif _EDGE_ID.match(voice_spec):
        prov, name = "edge", voice_spec
    else:
        prov, name = "say", voice_spec
    return prov, name


def _parse_say_voices(listing):
    """{lower-case name: (name, locale)} from `say -v ?` ("Samantha (English (US)) en_US    # Hello! ...")."""
    out = {}
    for line in listing.splitlines():
        m = re.match(r"^(.+?)\s+([a-z]{2,3}_[A-Z0-9]{2,3})\s+#", line)
        if m:
            name = re.sub(r"\s*\(.*$", "", m.group(1)).strip()
            out.setdefault(name.lower(), (name, m.group(2)))
    return out


_SAY_VOICES = []


def say_voices():
    """The voices `say` has, or None when there is no `say` to ask. `say -v <name>` EXITS 0 for a voice it does
    not have and reads in the system voice (probed 2026-11-05), so a voice is checked here, never by trying it."""
    if not _SAY_VOICES:
        listing = None
        if _common.have_tool("say"):
            try:
                listing = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=20).stdout
            except (OSError, subprocess.SubprocessError):
                listing = None
        _SAY_VOICES.append(_parse_say_voices(listing) if listing else None)
    return _SAY_VOICES[0]

# A sensible default macOS `say` voice per language, so non-English narration isn't
# read by an English voice (which mangles the pronunciation). These are the common
# built-in voices; one that is not installed is swapped for an installed voice of the same language (say_voices)
# — install more via System Settings → Accessibility → Spoken Content.
SAY_VOICE_BY_LANG = {
    "en": "Samantha", "zh": "Tingting", "ja": "Kyoko", "ko": "Yuna",
    "es": "Monica", "fr": "Thomas", "de": "Anna", "it": "Alice",
    "pt": "Luciana", "ru": "Milena", "nl": "Xander", "hi": "Lekha",
}

def _resolve_say_voice(name, language):
    """If the storyboard still carries the default English voice ('Samantha') but the
    narration is in another language, swap in a matching voice. A voice the user picked
    explicitly (anything other than the default) is always respected."""
    lang = (language or "auto").lower().replace("_", "-").split("-")[0]
    if name == "Samantha" and lang not in ("", "en", "auto"):
        v = SAY_VOICE_BY_LANG.get(lang)
        have = say_voices()
        if v and have is not None and v.lower() not in have:
            # the table's voice is not installed: any installed voice of the language, never the system voice
            v = next((n for n, loc in sorted(have.values()) if loc.lower().startswith(lang + "_")), None)
        if v and v != name:
            return v, f"[tts] language={lang}: using say voice '{v}' (set meta.voice to override)"
    return name, None

# Curated edge-tts neural voices: language -> accent -> {female, male} -> voice id.
# "_default" names the accent used when none is given. Escape hatch for anything not
# here: `python -m edge_tts --list-voices` and set meta.voice = "edge:<id>" directly.
#
# THE en/zh DEFAULTS WERE THE OLDEST GENERATION, and nobody had gone back. Microsoft's catalogue now
# splits into two eras: the News/Novel announcers this table was built from (Aria, Guy, Yunxi) and a
# Conversation/Copilot set written for dialogue (Ava, Emma, Andrew, Brian). Read aloud, the announcer
# voices are the ones that sound read.
#
# Chosen by measuring pitch movement on one identical sentence per voice — F0 standard deviation in
# semitones over voiced frames, because a flat contour is where machine-ness actually lives:
#     zh male    Yunyang 6.88   Yunjian 6.93   Yunxi 4.61 (was the default)
#     zh female  Xiaoxiao 4.05  Xiaoyi 3.62               -> Xiaoxiao already the best of a thin field
#     en female  Emma 4.89      Aria 3.38 (was)  Ava 3.49  Jenny 2.82
#     en male    Andrew 4.77    Guy 4.06 (was)   Brian 2.54
# The metric only measures whether a voice is FLAT; it cannot tell natural from theatrical, which is why
# Yunjian (6.93, tagged Passion/Sports) was not taken over Yunyang (6.88, Professional/Reliable) and why
# the shortlist went to the user with samples rather than being decided from the numbers alone. Brian is
# the useful counter-example: a Copilot-generation voice that measured flattest of all, so the generation
# label is not the criterion either.
# Only en-US and zh-CN Mainland change; the other accents have no Conversation-generation voice to move to.
EDGE_VOICE_CATALOG = {
    "en": {"_default": "US",
           "US": {"female": "en-US-EmmaNeural", "male": "en-US-AndrewNeural"},
           "UK": {"female": "en-GB-SoniaNeural", "male": "en-GB-RyanNeural"},
           "AU": {"female": "en-AU-NatashaNeural", "male": "en-AU-WilliamNeural"},
           "IN": {"female": "en-IN-NeerjaNeural", "male": "en-IN-PrabhatNeural"}},
    "zh": {"_default": "Mainland",
           "Mainland": {"female": "zh-CN-XiaoxiaoNeural", "male": "zh-CN-YunyangNeural"},
           "HK": {"female": "zh-HK-HiuMaanNeural", "male": "zh-HK-WanLungNeural"},
           "TW": {"female": "zh-TW-HsiaoChenNeural", "male": "zh-TW-YunJheNeural"}},
    "ja": {"_default": "JP", "JP": {"female": "ja-JP-NanamiNeural", "male": "ja-JP-KeitaNeural"}},
    "ko": {"_default": "KR", "KR": {"female": "ko-KR-SunHiNeural", "male": "ko-KR-InJoonNeural"}},
    "es": {"_default": "ES", "ES": {"female": "es-ES-ElviraNeural", "male": "es-ES-AlvaroNeural"}},
    "fr": {"_default": "FR", "FR": {"female": "fr-FR-DeniseNeural", "male": "fr-FR-HenriNeural"}},
    "de": {"_default": "DE", "DE": {"female": "de-DE-KatjaNeural", "male": "de-DE-ConradNeural"}},
    "pt": {"_default": "BR", "BR": {"female": "pt-BR-FranciscaNeural", "male": "pt-BR-AntonioNeural"}},
    "it": {"_default": "IT", "IT": {"female": "it-IT-ElsaNeural", "male": "it-IT-DiegoNeural"}},
    "ru": {"_default": "RU", "RU": {"female": "ru-RU-SvetlanaNeural", "male": "ru-RU-DmitryNeural"}},
    "nl": {"_default": "NL", "NL": {"female": "nl-NL-ColetteNeural", "male": "nl-NL-MaartenNeural"}},
    "hi": {"_default": "IN", "IN": {"female": "hi-IN-SwaraNeural", "male": "hi-IN-MadhurNeural"}},
}

def resolve_edge_voice(language, accent=None, gender="female"):
    """Map (language, accent, gender) to a concrete edge-tts voice id, or None if the
    language isn't in the curated catalog. Accent falls back to the language's default;
    gender falls back to female. Language/accent matching is case-insensitive."""
    lang = (language or "").lower().replace("_", "-").split("-")[0]
    table = EDGE_VOICE_CATALOG.get(lang)
    if not table:
        return None
    by_key = {k.lower(): k for k in table if k != "_default"}
    key = by_key.get((accent or "").lower(), table["_default"])
    g = gender if gender in ("female", "male") else "female"
    return table[key][g]

def _have_edge():
    """True if the edge-tts package is importable (no network check)."""
    import importlib.util
    return importlib.util.find_spec("edge_tts") is not None

def _resolve_voice(meta):
    """Turn meta.voice into a concrete 'provider:name'. The 'auto' sentinel prefers
    edge-tts (language + default accent + female) when available, else the language-
    matched macOS say voice. Any explicit 'edge:/say:/openai:' spec passes through."""
    spec = meta.get("voice", "auto")
    lang = meta.get("language", "auto")
    if spec and spec != "auto":
        # expand a bare "minimax" / "minimax:auto" to a concrete catalog voice for the language
        if spec in ("minimax", "minimax:auto"):
            return f"minimax:{resolve_minimax_voice(lang, meta.get('voice_gender', 'female'))}"
        if spec == "voxcpm":
            return "voxcpm:auto"
        return spec
    if _have_edge():
        vid = resolve_edge_voice(lang, gender="female")
        if vid:
            return f"edge:{vid}"
    name, _ = _resolve_say_voice("Samantha", lang)
    return f"say:{name}"

def _detect_language(slides):
    """Best-guess narration language from the script when meta.language is 'auto' — otherwise a
    non-English deck gets voiced by the English default. Covers the CJK scripts (the headline
    cross-language flow); Latin scripts default to English (an explicit meta.language still wins)."""
    txt = " ".join((s.get("narration") or "") for s in (slides or []))[:4000]
    import re as _re
    if _re.search(r"[぀-ヿ]", txt):   # kana → Japanese
        return "ja"
    if _re.search(r"[가-힣]", txt):   # hangul → Korean
        return "ko"
    if _re.search("[\u3400-\u9fff\uf900-\ufaff]", txt):   # Han incl. Ext-A + compat ideographs (matches render._HAN) → Chinese
        return "zh"
    return "en"

SCENE_PAUSE_DEFAULT = 0.55      # the silence a viewer should HEAR between two scenes


def _film_fps():
    """The Film composition's fps, READ from remotion/src/Root.tsx (30 if it cannot be read)."""
    try:
        src = open(os.path.join(os.path.dirname(__file__), "..", "remotion", "src", "Root.tsx"), encoding="utf-8").read()
        m = re.search(r'<Composition id="Film"[^>]*?fps=\{(\d+)\}', src, re.S)
        return int(m.group(1)) if m else 30
    except OSError:
        return 30


def _seam_seconds(meta):
    """How much of a scene's tail the RENDERER overlaps with the next scene, in seconds.

    The remotion tier cross-dissolves scene i+1 over the last SEAM_FRAMES of scene i — AUDIO INCLUDED —
    so on that tier the tail pad must cover the dissolve as well, or the pause the viewer hears is
    (pad - dissolve). The html/local tier concatenates clips, so nothing is eaten there.

    SEAM_FRAMES is PARSED from remotion/src/runtime/motion.ts rather than duplicated, so the two cannot
    drift; if it cannot be read, fall back to the value that file has always carried.
    """
    if str((meta or {}).get("renderer", "")).lower() not in ("remotion", "remotion-bespoke"):
        return 0.0
    # the FILM's frame rate, not the board's: the Film composition renders at 30 fps whatever `meta.fps` says
    # (remotion/src/Root.tsx; meta.fps is the html tier's) — read from the board, a 60-fps board halved the seam
    fps = _film_fps()
    frames = 12
    try:
        src = open(os.path.join(os.path.dirname(__file__), "..", "remotion", "src", "runtime", "motion.ts"),
                   encoding="utf-8").read()
        m = re.search(r"export const SEAM_FRAMES\s*=\s*(\d+)", src)
        if m:
            frames = int(m.group(1))
    except OSError:
        pass
    return frames / float(fps)


SENTENCE_PAUSE_BREATH = 0.45  # a scene break is the film's own full stop PLUS a breath
MAX_SCENE_PAUSE = 1.5         # ...but never a hold; reading time belongs in tts_speed, not in dead air


def _longest_internal_pause(path):
    """The longest silence INSIDE a clip — its own sentence boundary, as this voice actually renders it.

    Returns None when there is nothing to measure (one short sentence, or no ffmpeg).
    """
    if not _common.have_tool("ffmpeg"):
        return None
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af",
                              "silencedetect=noise=-55dB:d=0.12", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        dur = _common.audio_duration(path) or 0.0
    except Exception:                                       # noqa: BLE001 — never break synthesis over this
        return None
    starts = [float(x) for x in re.findall(r"silence_start: ([-\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([-\d.]+)", out)]
    inner = []
    for st in starts:
        after = [e for e in ends if e > st]
        if not after:
            continue                                        # runs to the end: that is the tail, not a pause
        en = after[0]
        if st > 0.15 and en < dur - 0.15:                    # strictly inside the speech
            inner.append(en - st)
    return max(inner) if inner else None


def _film_sentence_pause(paths):
    """How long THIS voice, in THIS language, at THIS rate holds a FULL STOP — measured on the film.

    Per clip we take its own longest internal pause; across the film we take the 75th percentile of
    those. Why not the median: roughly half the beats are one sentence, so their longest internal pause
    is a comma (~0.2s) and the median lands between the two populations, describing neither. Why not the
    max: one dramatic pause would then set every seam in the film. Returns None when nothing is
    measurable (every beat a single unbroken clause, or no ffmpeg) — the caller falls back to the floor.
    """
    tops = sorted(x for x in (_longest_internal_pause(p) for p in paths) if x)
    if not tops:
        return None
    return tops[min(len(tops) - 1, int(round(0.75 * (len(tops) - 1))))]


# ── THE ROOM THE VOICE IS MISSING ───────────────────────────────────────────────────────────────────────
# TTS is anechoic. A person finishing a sentence in a real room is followed by ~150-250ms of reflections
# decaying away, and that decay is most of what "a sentence ending" sounds like. edge-tts has none: measured
# across a delivered film, the time from -20 dB to -55 dB at the end of a trimmed clip is ZERO milliseconds.
# The last syllable simply stops at full level.
#
# That is why no fade length worked. Short, and the ending is a wall (reported as 戛然而止). Long, and it
# lands on the last character instead, because the syllable runs to the cut with nothing after it (reported
# as 每句话的最后一个字有问题). The knob had no good setting because the material it needed did not exist.
#
# So the tail is SYNTHESISED as early reflections. Measured over 8 delivered clips, against the same clips
# with no room at all:
#   first tap -12 dB @30ms, five taps to 250ms  ->  decay 168ms, +233ms of tail, body -1.2 dB, peak -1.5 dB
#   a stronger room (-7.5 dB @25ms)             ->  decay 125ms: SHORTER, and boxy enough to hear
# The gentle one wins on every axis, which is the usual sign that the loud one was fighting itself.
# `apad` FIRST, because aecho does not extend the stream — without room to write into, the reflections are
# truncated at the input's end and the filter measurably does nothing (the first attempt added 0ms of tail).
ECHO_TAPS = "30|70|120|180|250"
ECHO_GAINS = "0.25|0.16|0.10|0.06|0.035"
ECHO = "apad=pad_dur=0.5,aecho=0.9:0.92:%s:%s" % (ECHO_TAPS, ECHO_GAINS)
# What comes OUT of the breath is the AUDIBLE part of the tail, not its whole length: the room adds 233ms
# of material but only the first ~168ms is above hearing, and the rest still occupies time like any silence.
# Subtracting the full 233 shortened every seam by 65ms and made the printed number wrong again — the exact
# defect fixed one commit earlier, reintroduced from the other side.
ECHO_TAIL = 0.178        # seconds of AUDIBLE decay at a sentence end, MEASURED (-20 dB -> -55 dB) across
                         # the 30 delivered clips: the source's own decay (kept by the -85dB trim) plus the
                         # room. It was 168 when the trim was still deleting the natural half.

def _lead_silence(path):
    """Seconds of silence BEFORE the first word of a clip. Never trimmed — trimming the head would move
    every word time in `NN.words.json` and desync the karaoke caption — so it has to be SUBTRACTED from
    the tail pad instead, or it is added to the pause the viewer hears."""
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af",
                              "silencedetect=noise=-55dB:d=0.05", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
    except Exception:
        return 0.0
    m = re.search(r"silence_start:\s*(-?[\d.]+)[\s\S]*?silence_end:\s*([\d.]+)", out)
    if not m:
        return 0.0
    start, end = float(m.group(1)), float(m.group(2))
    return round(end, 3) if start <= 0.02 else 0.0


def _film_lead_silence(paths):
    """The film's own median leading silence — one number, so every seam is corrected by the same amount."""
    leads = [_lead_silence(p) for p in paths if os.path.exists(p)]
    leads = [x for x in leads if x > 0]
    if not leads:
        return 0.0
    leads.sort()
    return round(leads[len(leads) // 2], 3)


def _tail_pad(meta, ref=None, lead=0.0):
    """Seconds of silence to append to a clip after its dead air is trimmed.

    MEASURED, on a delivered 37-beat remotion film with the old flat 0.42s pad: every one of the 36 scene
    seams carried 0.15-0.24s of silence (mean 0.18) while the narration's own WITHIN-sentence comma pauses
    ran to 0.55s. The pause between two scenes was shorter than the pause between two clauses — backwards,
    and it reads as the next scene cutting in before the sentence has landed. The cause was that the pad
    and the 12-frame cross-dissolve were the same length, so the dissolve consumed the whole breath.

    `meta.scene_pause` is therefore the AUDIBLE pause, and each tier converts it into a pad. An explicit
    `meta.audio_breath` still means the RAW pad (unchanged behaviour for boards that set it deliberately).
    """
    raw = (meta or {}).get("audio_breath")
    if raw is not None:
        try:
            return max(0.0, min(2.5, float(raw)))
        except (TypeError, ValueError):
            return SCENE_PAUSE_DEFAULT
    try:
        pause = float((meta or {}).get("scene_pause", SCENE_PAUSE_DEFAULT))
    except (TypeError, ValueError):
        pause = SCENE_PAUSE_DEFAULT
    pause = max(0.0, min(MAX_SCENE_PAUSE, pause))
    # SELF-CALIBRATING. A fixed number cannot know how long THIS voice, in THIS language, at THIS rate
    # leaves at a full stop — and a scene break that is barely longer than a sentence break inside a beat
    # reads as one continuous read. Measured on a delivered film: the seam was 0.72s against a 0.57s
    # in-beat sentence pause, only 27% longer, for a change of picture AND argument. So meta.scene_pause
    # is the FLOOR and the target is what this voice actually does at a full stop, PLUS a breath.
    # An INCREMENT, not a multiple, and that distinction is load-bearing. The first version multiplied by
    # 1.7, tuned on a Chinese voice whose full stop runs 0.57s -> 0.97s, which sounded right. Then an
    # English voice measured 0.90s at a full stop and the same rule asked for 1.53s: a multiple compounds
    # whatever the base already is, so a voice that pauses generously got a scene break that reads as the
    # film stopping. A breath is a fixed thing a listener needs on top of the stop they just heard, and it
    # lands at 1.02s / 1.35s for those two voices -- the first unchanged, the second no longer a hold.
    # The reference is FILM-WIDE on purpose: derived per clip, a two-sentence beat would get a 1.0s seam
    # and a one-sentence beat 0.55s — the seam would vary for a reason no viewer can perceive.
    if ref:
        pause = max(pause, min(MAX_SCENE_PAUSE, ref + SENTENCE_PAUSE_BREATH))
    # SUBTRACT THE NEXT CLIP'S LEADING SILENCE. The pause a viewer hears runs from the last word of one
    # beat to the first word of the next, and every TTS clip opens with a little silence of its own — the
    # head is deliberately never trimmed, because moving it would shift every word time in words.json and
    # desync the karaoke caption. That silence was simply never counted: measured on a delivered 30-beat
    # film, the pipeline printed "scene pause 0.75s audible" while the film's seams ran 0.98-1.00s, because
    # each clip opened with 0.191s of its own. The printed number was not the number, on every film this
    # skill has made. A floor keeps two clips from butting up against each other if a voice ever opens
    # with a very long lead.
    # The room tail is real sound that now occupies the first ~233ms of what used to be dead air, so it
    # comes OUT of the breath. Without this the seam simply grows by the length of the tail and the film
    # gets 7s longer for no reason a viewer could name.
    pad = pause + _seam_seconds(meta) - max(0.0, lead) - ECHO_TAIL
    return round(min(2.5, max(0.15 + _seam_seconds(meta), pad)), 3)


def audible_pause(meta, ref=None, lead=0.0):
    """The silence a viewer actually HEARS between two beats — the one number this file is trying to set.

    It is not the pad, and every term that separates the two has been got wrong once: the renderer eats
    `_seam_seconds` of the tail under the cross-dissolve; the NEXT clip opens with its own untrimmed lead;
    and the room tail now fills the first `ECHO_TAIL` of what used to be dead air with decaying sound. Each
    of those was discovered by measuring a delivered film against the number this pipeline printed.

    So it lives here once. The print statement and the tests both call it — they had a copy each, and the
    copies were what went stale the moment a term was added.
    """
    return _tail_pad(meta, ref=ref, lead=lead) - _seam_seconds(meta) + lead + ECHO_TAIL


# THE FILM OPENS AND CLOSES ON PICTURE, NOT ON A VOICE ALREADY TALKING. The peer study's R1 — a hold of at
# least a second before the first word and after the last — was measured on a delivered film here rather than
# ported: the first word arrived at 0.20s, so the opening frame never had a moment to be seen, and the sign-off
# held 0.95s. It was deferred because the captions were then timed over the CLIP, so a longer tail would have
# dragged the last caption late; they now follow the voice's own word times (Film.tsx `capWords`), so the
# hold can be added where it belongs — in the audio, which is what sets each beat's length. The first clip's
# word times are shifted by exactly the silence put in front of them. `meta.open_hold` / `meta.close_hold`
# (seconds; 0 turns one off).
OPEN_HOLD_S = 1.0
CLOSE_HOLD_S = 1.2


def _hold_seconds(meta, key, default):
    try:
        return max(0.0, min(5.0, float((meta or {}).get(key, default))))
    except (TypeError, ValueError):
        return default


def _tail_silence(path):
    """Seconds of silence AFTER the last sound of a clip (0 when it ends on sound)."""
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af",
                              "silencedetect=noise=-55dB:d=0.05", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
    except Exception:
        return 0.0
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", out)]
    dur = _common.audio_duration(path)
    if not starts:
        return 0.0
    # a silence still open at EOF has no silence_end line, or one that sits at the clip's end
    if len(ends) < len(starts) or (ends and abs(ends[-1] - dur) < 0.03):
        return round(max(0.0, dur - starts[-1]), 3)
    return 0.0


def _pad_clip(path, before=0.0, after=0.0):
    """Put `before` seconds of silence in front of a clip and `after` seconds behind it, in place."""
    if before <= 0.0005 and after <= 0.0005:
        return False
    tmp = path + ".hold" + os.path.splitext(path)[1]
    filters = []
    if before > 0.0005:
        filters.append("adelay=delays=%d:all=1" % round(before * 1000))
    if after > 0.0005:
        filters.append("apad=pad_dur=%.3f" % after)
    try:
        _common.run(["ffmpeg", "-y", "-i", path, "-af", ",".join(filters), "-map_metadata", "-1", tmp])
        if os.path.getsize(tmp) > 0:
            os.replace(tmp, path)
            return True
    except Exception:
        pass
    if os.path.exists(tmp):
        os.remove(tmp)
    return False


def append_demo(path, demo, gap=0.4, gain_db=0.0):
    """Put an audio demo (`slide.audio_demo`) after the voice of a mastered clip and before the pause that ends it,
    in place, at the demo's own level shifted by `gain_db` — the voice keeps its mastered loudness and the demo is
    heard as itself, not ducked. Returns the seconds into the clip where the demo starts, for the picture to time to."""
    tail = _tail_silence(path)
    dur = _common.audio_duration(path)
    core = max(0.0, dur - tail)
    tmp = path + ".demo" + os.path.splitext(path)[1]
    fc = ("[0:a]atrim=end=%.6f,aresample=48000,aformat=channel_layouts=mono[v];"
          "[1:a]aresample=48000,aformat=channel_layouts=mono,volume=%.2fdB,adelay=%d:all=1[d];"
          "[v][d]concat=n=2:v=0:a=1,apad=pad_dur=%.3f[o]") % (core, gain_db, round(gap * 1000), tail)
    _common.run(["ffmpeg", "-y", "-v", "error", "-i", path, "-i", demo, "-filter_complex", fc, "-map", "[o]",
                 "-map_metadata", "-1", tmp])
    os.replace(tmp, path)
    return round(core + gap, 3)


def _apply_holds(out_dir, data, only=None):
    """Open and close the film on a held picture — see OPEN_HOLD_S. Returns (added_before, added_after)."""
    spoken = [s for s in data["slides"] if (s.get("narration") or "").strip() and s.get("audio")]
    if not spoken:
        return 0.0, 0.0
    first, last = spoken[0], spoken[-1]
    added = [0.0, 0.0]
    want_open = _hold_seconds(data["meta"], "open_hold", OPEN_HOLD_S)
    if only is None or only == first["index"]:
        path = os.path.join(out_dir, first["audio"])
        need = round(want_open - _lead_silence(path), 3)
        if need > 0.02 and _pad_clip(path, before=need):
            added[0] = need
            wj = os.path.splitext(path)[0] + ".words.json"
            if os.path.exists(wj):
                with open(wj) as fh:
                    words = json.load(fh)
                with open(wj, "w") as fh:
                    json.dump([dict(w, t=round(float(w.get("t", 0)) + need, 3)) for w in words], fh)
            first["duration"] = round(_common.audio_duration(path), 3)
    want_close = _hold_seconds(data["meta"], "close_hold", CLOSE_HOLD_S)
    if only is None or only == last["index"]:
        path = os.path.join(out_dir, last["audio"])
        need = round(want_close - _tail_silence(path), 3)
        if need > 0.02 and _pad_clip(path, after=need):
            added[1] = need
            last["duration"] = round(_common.audio_duration(path), 3)
    return tuple(added)


def _set_clip_length(path, seconds):
    """Make a clip exactly `seconds` long by appending or removing TRAILING silence only — the head and every word
    stay where they are, so `NN.words.json` stays valid. Measured: ffmpeg writes these lengths to the sample (mp3 via
    its gapless header), so the board's duration is the length the plan asked for."""
    tmp = path + ".grid" + os.path.splitext(path)[1]
    try:
        _common.run(["ffmpeg", "-y", "-i", path, "-af", "apad=whole_dur=%.6f,atrim=end=%.6f" % (seconds, seconds),
                     "-map_metadata", "-1", tmp])
        if os.path.getsize(tmp) > 0:
            os.replace(tmp, path)
            return True
    except Exception:                                       # noqa: BLE001 — reported by the caller's re-measure
        pass
    if os.path.exists(tmp):
        os.remove(tmp)
    return False


def _music_stage(out_dir, data, ref, lead, only=None, log=print):
    """THE CUTS ONTO THE MUSIC (scripts/beatgrid.py). A board that asks for music (beatgrid.music_requested) gets a
    beat grid chosen for its cuts, and each scene's trailing pad stretched — or, by a few frames, trimmed, never
    under the scene_pause floor — so the cut after it lands on a beat. It runs HERE because this is the only stage
    that can lengthen a beat without moving a word: a clip only ever gains or loses silence at its tail.

    Writes `beats.json` (the grid, every cut before and after, what it cost); render_remotion reads it and hands it
    to sfx.mix. A board without music returns at the first check below, having touched nothing (proved byte-identical
    against the previous tts.py on boards without music)."""
    import beatgrid
    meta = data["meta"]
    path = os.path.join(out_dir, beatgrid.BEATS_FILE)
    slides = data["slides"]
    if not beatgrid.music_requested(meta):
        return None
    prev = beatgrid.read(out_dir) if only is not None else None
    base = []
    for k, s in enumerate(slides):
        d = float(s.get("duration") or 0.0)
        # A --only re-voice leaves every other clip as the last run made it, snap pad included. Its base is what it
        # was before that pad — known only when beats.json recorded it AND the clip is still the length it left.
        if prev and s["index"] != only and k < len(prev.get("base_s") or []) and k < len(prev.get("durations") or []) \
                and abs(prev["durations"][k] - d) < 0.002:
            d = float(prev["base_s"][k])
        base.append(d)
    # SLACK: how far a pad may SHRINK — its own breath above the scene_pause floor, and never into sound. Zero for a
    # silent beat, an unmastered clip (its tail is whatever the engine left), or an explicit audio_breath.
    import stage_runs as _sr
    slack = []
    for k, s in enumerate(slides):
        if (meta.get("audio_master") is False or meta.get("audio_breath") is not None
                or not (s.get("narration") or "").strip() or not s.get("audio") or k == len(slides) - 1):
            slack.append(0.0)
            continue
        nxt = slides[k + 1]
        joined = _sr.joined(s, nxt)
        breath = _tail_pad(meta, ref=ref, lead=lead)
        floor = _tail_pad(meta, ref=None, lead=lead)
        if joined:
            breath = max(0.15, breath - _seam_seconds(meta))
            floor = max(0.15, floor - _seam_seconds(meta))
        # the silence actually at the clip's tail, less any snap pad an earlier run left there (it is not the base's)
        tail = _tail_silence(os.path.join(out_dir, s["audio"])) - (float(s.get("duration") or 0.0) - base[k])
        slack.append(max(0.0, min(breath - floor, tail - 0.05)))
    bgm = meta.get("bgm")
    bgm_path = None if bgm == "auto" else os.path.join(out_dir, bgm)
    if bgm_path and not os.path.exists(bgm_path):
        log("[tts] music: meta.bgm %r does not exist — no grid; the cuts are not snapped" % bgm)
        bgm_path = False
    planned = [dict(s, duration=b) for s, b in zip(slides, base)]
    doc = None if bgm_path is False else beatgrid.plan_film(planned, meta, bgm_path=bgm_path or None, slack=slack,
                                                             log=log)
    if doc is None:
        if os.path.exists(path):
            os.remove(path)                                   # a stale grid must not outlive the board it was for
        return None
    bad = []
    for k, s in enumerate(slides):
        want = doc["durations"][k]
        cur = float(s.get("duration") or 0.0)
        if abs(want - cur) < 0.0005:
            continue
        p = os.path.join(out_dir, s["audio"])
        _set_clip_length(p, want)
        s["duration"] = round(_common.audio_duration(p), 3)
        if beatgrid.dur_frames(s["duration"]) != doc["durF"][k]:
            bad.append((s["index"], s["duration"], doc["durF"][k]))
    doc["base_s"] = [round(b, 6) for b in base]
    doc["durations"] = [float(s.get("duration") or 0.0) for s in slides]
    doc["durF"] = [beatgrid.dur_frames(d) for d in doc["durations"]]
    beatgrid.write(out_dir, doc)
    sm = doc["summary"]
    g = doc["grid"]
    log("[tts] music grid: %.2f BPM (%s%s), %d cut(s): mean %.0f ms off the beat -> %.0f ms; %d snapped, +%.2fs "
        "added / -%.2fs trimmed in all%s"
        % (g["bpm"], g["source"], ", frame-locked" if g["frame_locked"] else "", sm["cuts"],
           sm.get("mean_abs_err_ms_before", 0.0), sm.get("mean_abs_err_ms_after", 0.0), sm.get("snapped", 0),
           sm.get("added_total_s", 0.0), sm.get("trimmed_total_s", 0.0),
           ((" — snap is OFF (meta.music.snap): boundaries %s left where they are" if doc.get("snap") == "off" else
             " — UNSNAPPED (no beat within the pad's window): boundaries %s") % sm["unsnappable"])
           if sm.get("unsnappable") else ""))
    if bad:
        log("[tts] WARNING: %d clip(s) did not take the length the grid planned %s — those cuts are off their beat; "
            "re-run tts.py" % (len(bad), bad))
    return doc


MASTER_LUFS = -14.0       # EBU R128 integrated target of every speech clip (the platforms' voice level)
MASTER_TP = -1.5          # dBTP ceiling
MASTER_PASSES = 4         # renders of a clip at most while its measured level converges on the target
MAX_MASTER_GAIN = 24.0    # dB: a clip quieter than this is a failed synthesis, not a quiet voice — never pump its noise


def _integrated(path):
    """Integrated loudness (LUFS) of a clip by EBU R128, or None when unmeasurable (silence, unreadable)."""
    try:
        e = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=120).stderr
        m = re.search(r"I:\s+(-?[\d.]+)\s+LUFS", e[e.rfind("Summary"):])
        return float(m.group(1)) if m and float(m.group(1)) > -70 else None
    except Exception:                                    # noqa: BLE001 — the caller falls back to one-pass loudnorm
        return None


def _level_filter(gain_db):
    """A measured gain into a TRUE-peak limiter (at 4x the rate, where inter-sample peaks show). One-pass `loudnorm`
    runs dynamic and left every clip of five films at -15.0..-18.6 LUFS; two-pass linear kept the peak by giving up
    gain (-17.1 on a 2.7 s clip). This lands at the target with the peak at the ceiling."""
    # the room goes in BEFORE the limiter: its reflections add to the peaks, so limiting first let them past the
    # ceiling (-0.4..-0.7 dBTP measured)
    return ("aresample=192000,volume=%.2fdB,%s,alimiter=limit=%.4f:level=false:attack=1:release=50:latency=1,"
            "aresample=48000" % (gain_db, ECHO, 10 ** (MASTER_TP / 20.0)))


def _master(path, meta=None, ref=None, lead=0.0, joined_next=False):
    """Loudness-normalise + trim TRAILING dead-air of a SPEECH clip, in place. Two problems at once:
    (1) raw TTS ships at wildly different loudness across providers/scenes with no master, so a
    carefully-placed climax has no consistent sonic level; (2) the trailing tail (esp. say/openai/
    minimax) inflates the ffprobe duration, so the pacing gate + clip length are computed against dead
    air. A measured gain into a true-peak limiter (EBU R128, I=MASTER_LUFS; _level_filter) fixes level; a REVERSED silenceremove trims only the TAIL —
    leading & internal timing are untouched, so edge-tts `audio/NN.words.json` stays aligned (word
    times are relative to the start, which never moves) and karaoke/cues keep syncing. A fixed 0.12s
    pad keeps a uniform short breath so scene-edge dips never clip a word. The render re-encodes every
    clip to aac/48000/mono anyway, so this never touches sample-rate uniformity or the -c copy concat.
    Best-effort + deterministic: any ffmpeg failure keeps the original clip untouched. meta.audio_master
    == False opts out."""
    if meta is not None and meta.get("audio_master") is False:
        return
    if not _common.have_tool("ffmpeg"):
        return
    tmp = path + ".master" + os.path.splitext(path)[1]
    breath = _tail_pad(meta, ref=ref, lead=lead)
    if joined_next:
        # the next beat continues this one's stage run (scripts/stage_runs.py): no seam overlaps them, so the pad does
        # not have to cover one — left in, every pause inside a run would be a seam's length too long
        breath = round(max(0.15, breath - _seam_seconds(meta)), 3)
    # THE TAIL IS A DECAY, NOT A CLIFF — and the trim threshold is what decides whether one survives.
    #
    # -45dB removed the whole natural decay and apad spliced absolute silence onto the cut: a clip went
    # from -11dB to -99dB inside one 20ms window. Lowering it to -58 was supposed to fix that, and did not:
    # measured through each stage on the same clip, loudnorm leaves a proper tail (... -64 -75 -78 -76 -81)
    # and the -58 trim then deletes 0.57s of it, ending the clip at -22dB. Across engines the decay a
    # source actually HAS was being thrown away:
    #     edge zh  55ms -> 5ms      edge en 130ms -> 10ms      edge ja  ~ -> 45ms      say zh 35ms -> 0ms
    # At -85dB the same clips keep it (60 / 70 / 100 / 0 ms) and finish at -75 to -78dB instead of -23.
    # The cost is 48ms of retained noise floor per clip — 1.5s across a 30-beat film — against a decay that
    # is REAL rather than synthesised, on every engine and language tested.
    #
    # The synthesised room below still earns its place: `say` has no decay to preserve at any threshold
    # (0ms even at -85), so the room is the floor for engines that simply stop dead. With both, measured
    # with the fade in place: edge zh 190ms / -73dB, edge en 215 / -71, edge ja 200 / -72, say zh 180 / -76
    # — every source better than either half alone.
    # Two changes, both needed: trim at a lower threshold so more of the real decay survives, and fade the
    # last moments into the silence so there is no discontinuity left at all. The fade is applied in the
    # REVERSED domain (a fade-IN at the reversed start == a fade-out on the tail), which needs no
    # knowledge of the clip's length.
    tail = (","
          "areverse,silenceremove=start_periods=1:start_duration=0.06:"
          "start_threshold=-85dB:detection=peak,"
          # d=0.06, EXPONENTIAL — and the DURATION is the whole story here, twice over.
          #
          # 0.10 shipped and the endings were heard as 戛然而止, stopping dead. Widening to 0.18 fixed that
          # and broke something worse: measured across the film, the final syllable's body reaches the
          # trimmed clip's end (28 of 30 clips end above -50 dB — the trim cuts the syllable, it does not
          # find a decay to preserve), so an 0.18s fade lands ON the last character. Median 52% of the
          # final syllable sat inside it, and on four clips 100% did. The viewer's next report was exactly
          # that: 每句话的最后一个字有问题.
          #
          # So the window has to end before the syllable's body does. Measured on 12 delivered clips, as
          # attenuation applied 60ms from the end (where the character still is) against the level the clip
          # actually finishes at:
          #   0.06 exp —   0.0 dB at 60ms, ends -99 dB, 12/12 clips inaudible   <- the only one that does both
          #   0.08 exp — -21.3 dB at 60ms: already eating the character
          #   0.18 exp — -78.1 dB at 60ms: the character is gone
          #   0.06 tri / 0.06 qsin — 0.0 dB at 60ms, but finish at -52/-48 dB, so the splice to silence is
          #                          still a step; only the exponential reaches true silence in this window
          # The residual is that all the attenuation happens inside the last 60ms, where the signal is
          # already the syllable's tail rather than its body. That is the trade this file can make; the
          # deeper fix is a trim that stops cutting into the syllable, which needs the source audio to have
          # a decay to keep — and 28 of 30 edge-tts clips simply do not.
          "afade=t=in:st=0:d=0.06:curve=exp,"
          f"areverse,apad=pad_dur={breath}")
    level_in = _integrated(path)
    try:
        if level_in is None:                             # unmeasurable: the old one-pass normaliser, as before
            _common.run(["ffmpeg", "-y", "-i", path, "-af", "loudnorm=I=%s:TP=%s:LRA=11,%s" % (MASTER_LUFS, MASTER_TP, ECHO)
                         + tail, "-map_metadata", "-1", tmp])
        else:
            # The room and the limiter take level back — the limiter more, the more it is pushed (+2.2 dB bought +1.1
            # LU on a peaky clip) — so measure what came out and step the gain along the measured slope (secant).
            gain, prev = min(MAX_MASTER_GAIN, MASTER_LUFS - level_in), None
            for _ in range(MASTER_PASSES):
                _common.run(["ffmpeg", "-y", "-i", path, "-af", _level_filter(gain) + tail, "-map_metadata", "-1", tmp])
                out = _integrated(tmp)
                if out is None or abs(MASTER_LUFS - out) <= 0.25 or gain >= MAX_MASTER_GAIN:
                    break
                slope = (out - prev[1]) / (gain - prev[0]) if prev and abs(gain - prev[0]) > 0.05 else 1.0
                prev, gain = (gain, out), min(MAX_MASTER_GAIN, gain + (MASTER_LUFS - out) / max(0.2, min(1.0, slope)))
        # only adopt the mastered clip if it's a real, non-degenerate result (guards the pathological
        # case where a near-silent clip gets trimmed to ~nothing — keep the original instead)
        if os.path.getsize(tmp) > 0 and _common.audio_duration(tmp) >= 0.3:
            os.replace(tmp, path)
        elif os.path.exists(tmp):
            os.remove(tmp)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)


PAID_PROVIDERS = ("openai", "minimax")


def film_voice(meta, slides):
    """(provider, name, language, note) — the voice the film speaks in, resolved ONE way for every caller.

    The audition used to resolve its own and got a different answer. With `meta.language` unset it asked
    `_resolve_voice` directly, which cannot detect a language, and was handed `say:Samantha` — an English
    voice reading a Chinese script — while this module detected zh and spoke through edge Xiaoxiao. The
    person approving the script would have heard a voice the film never uses.
    """
    meta = meta or {}
    lang = meta.get("language") or "auto"
    if lang == "auto":
        lang = _detect_language(slides or [])
    spec = meta.get("voice") or "auto"
    if spec == "auto":
        # THE DEFAULT: VoxCPM2 (local, offline) when it is ready, else the language's edge voice — said, either way
        _mdir, why = voxcpm_status()
        if not why:
            print("[tts] voice: VoxCPM2, local and offline (installed; meta.voice / --voice picks another)")
            return "voxcpm", "auto", lang, None
        prov, name = _provider(_resolve_voice(dict(meta, language=lang)))
        print("[tts] VoxCPM2 not ready (%s), using %s" % (why, prov))
    else:
        prov, name = _provider(_resolve_voice(dict(meta, language=lang)))
    if prov == "voxcpm":
        voxcpm_parse(name)
        _mdir, why = voxcpm_status()
        if why:
            raise ValueError("meta.voice is voxcpm, and VoxCPM2 cannot speak here: " + why)
    note = None
    if prov == "say":
        name, note = _resolve_say_voice(name, lang)
        have = say_voices()
        if have is not None and name.lower() not in have:
            same = sorted(n for n, loc in have.values() if loc.lower().startswith(lang.split("-")[0].lower() + "_"))
            raise ValueError(
                "meta.voice: `say` has no voice %r — it would read the film in the system voice. %s; or name the "
                "engine: edge:<id> (python3 -m edge_tts --list-voices), minimax:<id>, openai:<voice>"
                % (name, ("installed for %s: %s" % (lang, ", ".join(same[:8]))) if same else "none installed for %s" % lang))
    return prov, name, lang, note


def failure_hint(prov, exc):
    """A next step for an engine failure that has one. edge-tts answering 403 'Invalid response status' is almost
    always the LIBRARY, not the network: Microsoft rotates the token check its client must pass, and an older
    edge-tts fails every request. Measured 2026-10-16: 7.2.8 got 403 on every beat, 7.3.1 spoke at once."""
    msg = str(exc)
    if prov == "edge" and ("403" in msg or "Invalid response status" in msg):
        try:
            import importlib.metadata as _md
            ver = _md.version("edge-tts")
        except Exception:                                     # noqa: BLE001 — the hint stands without a version
            ver = "?"
        return (" — edge-tts %s is probably older than the service's current token check: "
                "python3 -m pip install -U edge-tts, then run this again" % ver)
    return ""


# A TRANSIENT EDGE FAILURE IS RETRIED BEFORE THE FILM CHANGES VOICE. The service intermittently answers "No audio
# was received" for a line it speaks fine a second later. Measured 2026-10-17 on a 40-line English board: 8 lines
# failed on the first pass and fell back to macOS `say` (a mixed-voice film), 6 of them spoke on the next attempt,
# and every line spoke within three. A failure that names its own cause (a 403 = an outdated edge-tts,
# `failure_hint`) is not retried: the next attempt fails the same way.
EDGE_TRIES = 3
EDGE_BACKOFF = (1.5, 3.0)


def _transient(prov, exc):
    if prov != "edge" or failure_hint(prov, exc):
        return False
    if isinstance(exc, EdgeNoAudio):
        return exc.transient
    name = type(exc).__name__
    return name in ("NoAudioReceived", "WebSocketError", "TimeoutError", "ClientConnectorError",
                    "ServerDisconnectedError", "ClientOSError", "ConnectionResetError", "ConnectionError")


def speak_retrying(text, dest, meta, prov, name, sleep=None, log=print):
    """`speak`, with up to EDGE_TRIES attempts on a transient edge failure; anything else raises at once."""
    import time
    sleep = sleep or time.sleep
    for attempt in range(EDGE_TRIES):
        try:
            return speak(text, dest, meta, prov, name)
        except Exception as e:                                   # noqa: BLE001 — classified just below
            if attempt + 1 >= EDGE_TRIES or not _transient(prov, e):
                raise
            wait = EDGE_BACKOFF[min(attempt, len(EDGE_BACKOFF) - 1)]
            log(f"[tts] {prov} hiccup ({type(e).__name__}); retrying in {wait:.1f}s")
            sleep(wait)


def speak(text, dest, meta, prov, name):
    """One clip the way the film says it: the ear's text (`spoken_text`), then the engine.

    Raises on any failure. The `say` FALLBACK belongs to `synthesize()`, where a film has to finish; a
    caller that exists to let a person judge the voice must not be handed a different one in silence.
    """
    said, back = spoken_text(text, meta, prov, name)
    if prov == "openai":
        _openai(said, dest, name)
    elif prov == "edge":
        _edge(said, dest, name, _edge_rate(meta))
        wj = os.path.splitext(dest)[0] + ".words.json"
        if os.path.exists(wj):
            with open(wj) as fh:
                words = json.load(fh)
            with open(wj, "w") as fh:
                json.dump(written_words(words, back), fh)
    elif prov == "minimax":
        _minimax(said, dest, name, meta)
    elif prov == "say":
        _say(said, dest, name)
    elif prov == "voxcpm":
        _voxcpm(said, dest, name, meta)
    else:
        raise ValueError("unknown voice provider %r (edge / say / openai / minimax / voxcpm)" % prov)


def align_words(text, dest, meta, prov):
    """Word timings for a clip whose engine reports none: VoxCPM2's from the LOCAL recogniser (its text stays on the
    machine), every other engine's from the edge voice saying the same words (align_words_from_edge)."""
    if prov == "voxcpm":
        return align_words_local(text, dest, meta)
    return align_words_from_edge(text, dest, meta)


def align_words_local(text, dest, meta):
    """<dest>.words.json from the local recogniser (faster-whisper `small`, offline) hearing `dest`: word_align.
    from_recogniser carries its times onto the words the voice was given. Raises RuntimeError when it cannot."""
    import word_align
    mdir = _hf_snapshot(WHISPER_REPO, ("model.bin",))
    if not (_have_module("faster_whisper") and mdir):
        raise RuntimeError("no word timings: VoxCPM2's are heard back by the local recogniser — python3 -m pip install "
                           "faster-whisper && hf download " + WHISPER_REPO)
    lang = meta.get("language") or "auto"
    if lang == "auto":
        lang = _detect_language([{"narration": text}])
    said, back = spoken_text(text, meta, "voxcpm", "")
    try:
        words = word_align.from_recogniser(said, dest, lang, mdir)
    except ValueError as e:
        raise RuntimeError("word timing failed: %s" % e) from e
    out = os.path.splitext(dest)[0] + ".words.json"
    with open(out, "w") as fh:
        json.dump(written_words(words, back), fh, ensure_ascii=False)
    return out


def align_words_from_edge(text, dest, meta):
    """Word timings for a clip from an engine that reports none (minimax / openai / say): the free edge voice speaks
    the SAME words as a reference, and scripts/word_align.py carries its per-word starts across onto `dest` by aligning
    the two recordings. Writes <dest>.words.json (edge's format, under the WRITTEN words) and returns its path.
    Raises RuntimeError when it cannot (no edge-tts, no reference timings): the director path builds its clock from
    these words, so a voice without them is an error to report, never a guess."""
    import tempfile
    import word_align
    if not _have_edge():
        raise RuntimeError("no word timings: this engine reports none, and edge-tts (the alignment reference) is "
                           "not installed (python3 -m pip install edge-tts)")
    lang = meta.get("language") or "auto"
    if lang == "auto":
        lang = _detect_language([{"narration": text}])
    ref_voice = resolve_edge_voice(lang, gender="female") or "en-US-JennyNeural"
    said, back = spoken_text(text, meta, "edge", ref_voice)
    with tempfile.TemporaryDirectory(prefix="align_") as td:
        ref = os.path.join(td, "ref.mp3")
        _edge(said, ref, ref_voice, _edge_rate(meta))
        rwj = os.path.join(td, "ref.words.json")
        if not os.path.exists(rwj):
            raise RuntimeError("the edge reference returned no word timings: nothing to align")
        with open(rwj) as fh:
            ref_words = json.load(fh)
        try:
            words = word_align.align(ref, ref_words, dest)
        except ValueError as e:
            raise RuntimeError("word alignment failed: %s" % e) from e
    out = os.path.splitext(dest)[0] + ".words.json"
    with open(out, "w") as fh:
        json.dump(written_words(words, back), fh)
    return out


def synthesize(out_dir, only=None):
    path = os.path.join(out_dir, "storyboard.json")
    data = sb.load(path)
    audio_dir = os.path.join(out_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)
    prov, name, lang, note = film_voice(data["meta"], data["slides"])
    data["meta"]["language"] = lang          # filled so voice selection is right (an explicit one is kept)
    if note:
        print(note)
    if prov == "voxcpm":                     # one voice for the film: designed once, recorded, every line cloned from it
        rec, name = voxcpm_voice(name, data["meta"], out_dir, [s.get("narration") for s in data["slides"]])
        data["meta"]["voice"] = "voxcpm:" + rec
    # A malformed `meta.tts_lexicon` is an authoring error, not an engine failure: check it HERE, before the
    # loop, or the per-clip fallback below would catch it and quietly voice every beat with `say`.
    spoken_text("", data["meta"], prov, name)
    # ...and so is a malformed `meta.music`, found before any voice is made rather than after the whole film is
    import beatgrid as _bg
    _merr, _mwarn = _bg.music_problems(data["meta"])
    if _merr:
        raise ValueError("; ".join(_merr))
    for _w in _mwarn:
        print("[tts] " + _w)

    fell_back = []        # indices that dropped to the say fallback (a cloud/edge failure)
    used_primary = []     # indices that actually used the requested non-say provider
    pending = []          # (slide, path) awaiting mastering — the tail pad is a film-wide measurement
    for s in data["slides"]:
        if only is not None and s["index"] != only:
            continue
        text = (s.get("narration") or "").strip()
        ext = SAY_EXT if prov == "say" else "mp3"
        rel = os.path.join("audio", f"{s['index']:02d}.{ext}")
        dest = os.path.join(out_dir, rel)
        if not text:
            # a deliberately-silent beat (divider / pre-script ingest): a real short silent clip so the
            # slide HOLDS, and NO tts call (say ' ' crashes duration probing) — degrade this ONE slide only.
            _silence(dest)
            wj = os.path.join(audio_dir, f"{s['index']:02d}.words.json")
            if os.path.exists(wj):
                os.remove(wj)
            s["audio"] = rel
            s["duration"] = round(max(1.0, _common.audio_duration(dest)), 3)
            continue
        ok_primary = False
        try:
            speak_retrying(text, dest, data["meta"], prov, name)
            ok_primary = prov != "say"
        except Exception as e:
            # Fall back to the LANGUAGE-MATCHED say voice — not a hardcoded English one,
            # or a non-English project (e.g. zh) would get garbled English audio.
            fb, _ = _resolve_say_voice("Samantha", data["meta"].get("language", "auto"))
            print(f"[tts] {prov} failed ({e}){failure_hint(prov, e)}; falling back to say:{fb}")
            rel = os.path.join("audio", f"{s['index']:02d}.{SAY_EXT}")
            dest = os.path.join(out_dir, rel)
            _say(text, dest, fb)
            fell_back.append(s["index"])
            wj = os.path.join(out_dir, "audio", f"{s['index']:02d}.words.json")
            if os.path.exists(wj):
                os.remove(wj)   # drop stale per-word timings — say has none; a leftover would mis-cue render_html
        if ok_primary:
            used_primary.append(s["index"])
        s["audio"] = rel
        pending.append((s, dest))   # mastered below, once the film's own sentence pause is known
        # Only edge-tts emits per-word timings. For any other provider (say/openai/minimax/voxcpm) drop a
        # leftover words.json from a PRIOR edge run (stale timings would mis-cue render_html), then ALIGN this clip's
        # own from the edge voice saying the same words, as say.py does for the director path: deleting them left a
        # paid voice's reveals and captions on text-position estimates. Alignment needs edge-tts; without it the
        # clip keeps no timings and that is said, not hidden.
        if rel.endswith(("." + SAY_EXT, ".aiff")) or prov != "edge":
            wj = os.path.join(audio_dir, f"{s['index']:02d}.words.json")
            if os.path.exists(wj):
                os.remove(wj)
            try:
                align_words(text, dest, data["meta"], prov)     # a VoxCPM2 film's text stays local, fallback lines too
            except RuntimeError as e:
                print(f"[tts] scene {s['index']}: no word timings ({e}); reveals follow text positions")

    # MASTER LAST. Level + tail-trim must happen before we measure a duration (pacing must see speech,
    # not dead air), but the tail PAD is derived from the whole film's sentence pause — so the clips wait
    # here until every one of them exists to be measured. On a --only re-synth the already-delivered
    # clips still supply the reference (their pause is internal; the pad sits past it).
    ref = _film_sentence_pause([os.path.join(out_dir, s["audio"]) for s in data["slides"]
                                if s.get("audio") and os.path.exists(os.path.join(out_dir, s["audio"]))])
    lead = _film_lead_silence([os.path.join(out_dir, s["audio"]) for s in data["slides"]
                               if s.get("audio") and os.path.exists(os.path.join(out_dir, s["audio"]))])
    import stage_runs as _sr
    order = data["slides"]
    pos = {id(x): k for k, x in enumerate(order)}
    for s, dest in pending:
        k = pos.get(id(s), -1)
        nxt = order[k + 1] if 0 <= k < len(order) - 1 else None
        _master(dest, data["meta"], ref=ref, lead=lead, joined_next=_sr.joined(s, nxt))
        demo = s.get("audio_demo")
        if isinstance(demo, dict) and demo.get("clip"):
            clip = os.path.join(out_dir, demo["clip"])
            if not os.path.isfile(clip):
                raise ValueError("beat %s: audio_demo.clip %s does not exist" % (s.get("index"), demo["clip"]))
            demo["at_s"] = append_demo(dest, clip, float(demo.get("gap", 0.4)), float(demo.get("gain_db", 0.0)))
            try:
                demo["switch_s"] = round(demo["at_s"] + float(json.load(open(clip + ".json"))["switch_s"]), 3)
            except (OSError, ValueError, KeyError, TypeError):
                demo.pop("switch_s", None)
            print("[tts] beat %s: audio demo %s starts at %.2fs" % (s.get("index"), demo["clip"], demo["at_s"]))
        s["duration"] = round(_common.audio_duration(dest), 3)
    held = _apply_holds(out_dir, data, only) if pending else (0.0, 0.0)
    if any(held):
        print("[tts] held the open %.2fs and the close %.2fs longer (open_hold / close_hold)" % held)
    if pending:
        _music_stage(out_dir, data, ref, lead, only)
    if pending:
        print("[tts] scene pause %.2fs audible (film full-stop %s + %.2fs breath, floor %.2f; "
              "next clip's own lead %.2fs subtracted)"
              % (audible_pause(data["meta"], ref=ref, lead=lead),
                 ("%.2fs" % ref) if ref else "unmeasurable", SENTENCE_PAUSE_BREATH,
                 float(data["meta"].get("scene_pause", SCENE_PAUSE_DEFAULT)), lead))

    # MIXED-VOICE guard: a cloud/edge run that fell back to `say` on SOME (not all) scenes ships an
    # INCONSISTENT narration voice (and mixed sample rates the render must normalize). This happens on a
    # systemic mid-run failure (MiniMax 1008 insufficient-balance, an expired key, a network outage) that
    # succeeds early then fails for the rest. It used to ship silently — surface it LOUDLY + actionably.
    if only is None and prov != "say" and fell_back and used_primary:
        print(f"[tts] ⚠️  MIXED-VOICE RUN — {len(used_primary)} scene(s) used {prov}, "
              f"{len(fell_back)} fell back to say (indices {fell_back}). The narration voice is "
              f"INCONSISTENT across the deck. Fix {prov} (e.g. top up MiniMax balance / check the key / "
              f"network) and re-run `tts.py`, OR set meta.voice to 'edge:<id>' (free, consistent) or "
              f"'say:<voice>' so every scene uses ONE engine. Do NOT ship this as-is.")
        data["meta"]["_tts_mixed_voice"] = {"provider": prov, "fell_back": fell_back}
    elif data["meta"].pop("_tts_mixed_voice", None):
        pass   # a clean re-run clears a prior mixed-voice flag

    sb.save(data, path)
    return data

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("--only", type=int, default=None)
    a = ap.parse_args()
    data = synthesize(a.out_dir, a.only)
    total = sum(s["duration"] or 0 for s in data["slides"])
    print(f"Synthesized {len(data['slides'])} clips, ~{total:.1f}s total.")

if __name__ == "__main__":
    main()
