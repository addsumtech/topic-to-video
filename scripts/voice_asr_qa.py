#!/usr/bin/env python3
"""voice_asr_qa — does the voice say what the script says, when the captions say it? Heard back by a speech recogniser.

    python3 scripts/voice_asr_qa.py <film_dir> [--model small] [--json]

Transcribes the film's voice track once (audio/voice.wav, else the plan video's audio) with faster-whisper, word
timestamps on, on the film's own clock, and holds every line of timeline.json against what was heard inside its span
(a deck voiced as-is has no timeline.json: each slide's narration is a line, timed from its storyboard.json):
  - DROPPED / MISREAD (red): three or more script words in a row not heard (a skipped clause, a garbled name, a line
    cut short by a trim); fewer is a place to LISTEN (warn): a recogniser mishears single words, a voice rarely drops one;
  - EXTRA (red): three or more words heard that the line does not have (a repeated phrase, a doubled take);
  - DRIFT (red): the line's words heard more than DRIFT s off the times the captions use (median over its matched
    words): captions running ahead of or behind the voice.
Numbers are compared as numbers ("sixty-four million" = "64 million", 六十 = 60, percent = %), and a line's
lexicon.json respelling ({written: spoken}) is accepted as well as its written form.

WHY. No agent can listen: a misread word, a skipped clause or captions drifting from the voice reached the user
unheard (every film's NOTES: "I could not listen to the audio myself"). The recogniser is an ear that writes down what
it heard. Measured on the MRI film (2026-11-20): 127 s of voice transcribed in about 40 s on a laptop CPU.
THE MODEL (bench 2026-11-25, film_work/voice_bench: EN + ZH films with a dropped 3-word phrase, a doubled one, and
captions 0.2 / 0.4 s off): `small` and `large-v3-turbo` caught the same defects with no false red on the clean films,
turbo 1.2-2x slower — `small` stays. The bench found Chinese caption drift was never measured (fixed: a Chinese line
is one word to split(), so its characters now take the times of the timed words they are in).
Needs faster-whisper (`pip install faster-whisper`; the model downloads once). Without it: NOT MEASURED, exit 2, never
a silent pass. Exit 0 clean (listen-warnings printed), 1 red, 2 usage error / not measured.
"""
import difflib
import json
import os
import re
import subprocess
import sys
import unicodedata

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

DRIFT = 0.35        # s; a caption this far off its word is seen (a recogniser's word times are good to ~0.1-0.2 s)
RUN = 3             # words in a row: a dropped or extra phrase, not a misheard word
RUN_CHARS = 6       # the same in a script read character by character other than Chinese: two or three words
HEARD_V = 10        # what a cached result was heard AND judged with: a change to either invalidates it (10: numbers)
_BY_CHAR = ("zh", "ja", "ko", "th", "lo", "my", "km")        # words not spaced, or spaced as the writer likes (Korean)
_USAGE = "usage: voice_asr_qa.py <film_dir> [--model small] [--json]"
_CJK = re.compile(r"[㐀-鿿豈-﫿]")
_EN_NUM = set(("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
               "seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand "
               "million billion trillion point").split())
_ZH_DIGIT = "零一二三四五六七八九"
_ZH_SAME = {"liang": "er", "yao": "yi"}     # 两 and 幺 are 二 and 一 said another way: a recogniser writes either (or 2, 1)
_DASH = "-~～–—"
_RANGE = re.compile(r"(?<=\d)\s*%?\s*[" + _DASH + r"]\s*(?=\d)")      # 7-30, 7%-30%: a range, said 七到三十 / seven to thirty


def _zh_int(n):
    """An integer as it is said in Chinese: 30 三十, 15 十五, 101 一百零一, 20500 二万零五百."""
    if n == 0:
        return "零"
    out, gap = "", False
    for unit, val in (("亿", 10 ** 8), ("万", 10 ** 4), ("", 1)):
        sec = n // val % 10000 if val < 10 ** 8 else n // val
        if not sec:
            gap = bool(out)
            continue
        part, zero = "", False
        for u, v in (("千", 1000), ("百", 100), ("十", 10), ("", 1)):
            dgt = sec // v % 10
            if dgt:
                part += ("零" if zero and part else "") + _ZH_DIGIT[dgt] + u
                zero = False
            elif part:
                zero = True
        out += ("零" if out and (gap or sec < 1000) else "") + (part if sec < 10 ** 4 else _zh_int(sec)) + unit
        gap = False
    return out[1:] if out.startswith("一十") else out


def _zh_number(m):
    """Digits in a Chinese line as they are said: an integer read whole, a decimal's fraction digit by digit (2.42
    二点四二), a year digit by digit (2025年 二零二五年)."""
    s = m.group(0).replace(",", "")
    whole, _, frac = s.partition(".")
    if len(whole) == 4 and not frac and m.string[m.end():m.end() + 1] == "年":
        return "".join(_ZH_DIGIT[int(c)] for c in whole)
    return _zh_int(int(whole)) + ("点" + "".join(_ZH_DIGIT[int(c)] for c in frac) if frac else "")


_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                    "fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 20 + 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_SCALE = {"thousand": 10 ** 3, "million": 10 ** 6, "billion": 10 ** 9, "trillion": 10 ** 12}


def number_value(parts):
    """The value of one spoken or written number (["sixty", "four", "million"], ["64,000"], ["nineteen", "twenty", "six"]
    -> 1926), or None when these pieces do not make one number. WHY: every number was one '#' to the comparison, so sixty
    read as sixteen, or 40 as 4,000, was the same word (audit, 2026-12-29)."""
    total, group, small, frac, seen = 0, None, [], None, False      # small: the 1-99 values since the last scale word
    for p in parts:
        p = p.replace(",", "").rstrip(".")
        if p in ("a", "and"):
            continue
        if frac is not None:
            if p in _ONES and _ONES[p] < 10 or p.isdigit():
                frac += str(_ONES.get(p, p))
                continue
            if p not in _SCALE:
                return None
        if re.fullmatch(r"\d+(?:\.\d+)?", p):
            if group is not None or small:
                return None
            group = float(p)
        elif p in _ONES:
            if small and small[-1][1] == "ten" and 0 < _ONES[p] < 10:
                small[-1] = (small[-1][0] + _ONES[p], "done")
            else:
                small.append((_ONES[p], "done"))
        elif p in _TENS:
            small.append((_TENS[p], "ten"))
        elif p == "hundred":
            head = _pairs(small) if small else group if group is not None else 1
            if head is None:
                return None
            group, small = head * 100, []
        elif p == "point":
            frac = ""
        elif p in _SCALE:
            head = _whole(group, small)
            if head is None and (group is not None or small):
                return None
            head = 1 if head is None else head
            if frac:
                head, frac = head + float("0." + frac), None
            total, group, small = total + head * _SCALE[p], None, []
        else:
            return None
        seen = True
    head = _whole(group, small)
    if not seen or (head is None and (group is not None or small)):
        return None
    return round(total + (head or 0) + (float("0." + frac) if frac else 0), 6)


def _pairs(small):
    """[19, 26] said as a year or in pairs -> 1926; one value is itself; more than two groups are read digit by digit."""
    v = [x for x, _k in small]
    if len(v) == 1:
        return v[0]
    if len(v) == 2 and v[0] >= 10 and v[1] >= 10:
        return v[0] * 100 + v[1]
    if len(v) == 3 and v[0] >= 10 and v[1] == 0 and v[2] < 10:          # nineteen oh eight
        return v[0] * 100 + v[2]
    if all(x < 10 for x in v):
        return int("".join(map(str, v)))
    return None


def _whole(group, small):
    rest = _pairs(small) if small else None
    if small and rest is None:
        return None
    if group is None:
        return rest
    return group if rest is None else group + rest if rest < 100 and group % 100 == 0 else None


def _tokens_any(text, lang, said=None):
    """`tokens` for a language other than English and Chinese: its words in its own letters (characters where words are
    not spaced), numbers as '#' (`said` collects each one's digits)."""
    pat = r"\d[\d.,]*|[^\W\d_]" + ("" if lang in _BY_CHAR else "+")
    out = []
    for wi, w in enumerate(unicodedata.normalize("NFKC", text).casefold().split()):
        for p in re.findall(pat, w):
            tok = "#" if p[0].isdigit() else p
            joins = tok == "#" and out and out[-1][0] == "#"
            if said is not None and tok == "#":
                digits = re.sub(r"\D", "", p)
                said[-1:] = [[said[-1][0] + digits]] if joins else said[-1:] + [[digits]]
            if not joins:
                out.append((tok, wi))
    return out


def tokens(text, lang, said=None):
    """`said`: a list to fill with the pieces of each '#', in order (number_value reads them).
    [(token, index of the source word)] — words in English, characters in Chinese; every English number one '#'.
    Chinese numbers are compared by SOUND like every other character: digits are first written as they are said
    (30 三十), so 零 heard as 灵, 一 as 移 or 30 as 三十 is the same sound, while a number heard as another (三 as 四) is
    a different one. A range's dash between numbers is said 到 / "to"."""
    if lang not in ("zh", "en"):
        return _tokens_any(text, lang, said)
    out, zh = [], lang == "zh"
    text = _RANGE.sub("到" if zh else " to ", text)
    if not zh:                                   # nineteen oh eight: a nought inside a year, one number
        text = re.sub(r"(?i)\b(\w+(?:teen|ty|hundred)[\s-]+)oh(?=[\s-]+(?:one|two|three|four|five|six|seven|eight|nine)\b)", r"\1zero", text)
    text = text.replace("百分之", " ").replace("%", " " if zh else " percent ")   # 百分之六十 = 60% = sixty percent
    if zh:
        text = re.sub(r"\d[\d,]*(?:\.\d+)?", _zh_number, text)
    for wi, w in enumerate(text.split()):
        if zh and w in _DASH:
            w = "到"                         # a recogniser writes a spoken 到 between numbers as its own "-"

        parts = re.findall(r"[㐀-鿿豈-﫿]|[0-9][0-9.,]*|[a-zA-Z]+(?:'[a-z]+)?", w.lower().replace("-", " "))
        sound = [_ZH_SAME.get(x, x) for x in _sounds(parts)] if zh else parts
        for p, snd in zip(parts, sound):
            num = not zh and (p[0].isdigit() or p in _EN_NUM)
            tok = "#" if num else (p[:-1] if not zh and len(p) > 3 and p.endswith("s") and not p.endswith("ss") else snd)
            if tok == "#" and said is not None:
                if out and (out[-1][0] == "#" or (out[-1][0] == "and" and len(out) > 1 and out[-2][0] == "#")):
                    said[-1].append(p)
                else:
                    said.append([p])
            if tok == "#" and out and out[-1][0] == "#":
                continue                                    # "sixty four million" / 六十四 / 64,000: one number
            # "a hundred and twenty" = 120: the article before a number word and the "and" inside one belong to it
            if tok == "#" and out and out[-1][0] in ("a", "and") and (len(out) < 2 or out[-1][0] == "a" or out[-2][0] == "#"):
                out[-1] = ("#", out[-1][1])
                if len(out) >= 2 and out[-2][0] == "#":
                    out.pop()
                continue
            out.append((tok, wi))
    return out


def _sounds(parts):
    """Chinese compared by what is SAID: each character as its toneless pinyin, read in its phrase (多音字 by context).
    A recogniser writes a homophone as often as the script's character (河/和, 蛇/舌, 代/带: 24 false "misheard" words
    on the Shenzhen film), while a real misreading changes the sound (银行 read as 银星). Without pypinyin: the
    characters themselves."""
    try:
        from pypinyin import lazy_pinyin
    except ImportError:
        return parts
    out, run = list(parts), []
    for i, p in enumerate(parts + [""]):
        if p and _CJK.match(p):
            run.append(i)
            continue
        if run:
            for j, py in zip(run, lazy_pinyin("".join(parts[k] for k in run))):
                out[j] = py
            run = []
    return out


_LATIN = re.compile(r"^[a-z]+$")


def _join_latin(toks, times):
    """In a Chinese line, English heard in fragments ("sk" "ill", "c" "ode" "x") joined into one word, as the script's
    letters are: the recogniser splits a word it hears inside Chinese speech. Pinyin syllables are never joined (a
    character's sound is one token only on the script side)."""
    out, ot = [], []
    for t, tm in zip(toks, times):
        if out and _LATIN.match(t) and _LATIN.match(out[-1]) and not _is_syllable(t) and not _is_syllable(out[-1]):
            out[-1] += t
            continue
        out.append(t)
        ot.append(tm)
    return out, ot


def _join_latin_tokens(st):
    out = []
    for tok, wi in st:
        if out and _LATIN.match(tok) and _LATIN.match(out[-1][0]) and not _is_syllable(tok) and not _is_syllable(out[-1][0]):
            out[-1] = (out[-1][0] + tok, out[-1][1])
            continue
        out.append((tok, wi))
    return out


_PINYIN = None


def _is_syllable(t):
    """A toneless pinyin syllable (the sound of one Chinese character), as _sounds writes them."""
    global _PINYIN
    if _PINYIN is None:
        try:
            from pypinyin.constants import PINYIN_DICT
            from pypinyin import lazy_pinyin
            _PINYIN = {lazy_pinyin(chr(c))[0] for c in list(PINYIN_DICT)[:30000]}
        except Exception:
            _PINYIN = set()
    return t in _PINYIN


def _decode(path):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                       capture_output=True)
    if p.returncode or not p.stdout:
        raise SystemExit("voice_asr_qa: could not decode the audio of %s" % path)
    return np.frombuffer(p.stdout, np.float32)


_MODELS = {}


def glossary(lines):
    """An English script's proper names as a recogniser prompt ("Glossary: Gemini 4, Hydrogen, Antigravity."), or
    None. Names only, never the script's sentences, so a dropped phrase still goes unheard. WHY: the Gemini 4 explainer
    (2026-12-11) was red on a clean line: `small` wrote "which Gemini 4 is" as "what jim and i for his" (a brand the
    model has not seen, its number a homophone); `medium.en` heard it right, and so does `small` told the names."""
    name = re.compile(r"\b([A-Z][A-Za-z]+(?:\s(?:[A-Z][A-Za-z]+|\d+(?:\.\d+)?))*)")
    mid, first = [], []                     # a name inside a sentence; a capital that only opens one ("The", "Neon")
    for l in lines:
        text = l.get("text") or ""
        for m in name.finditer(text):
            opens = m.start() == 0 or re.search(r"[.!?:]\s+$", text[:m.start()]) is not None
            (first if opens else mid).append(m.group(1))
    known = {w for n in mid for w in n.split()}
    names = []
    for k, n in enumerate(first):         # "But Carbon", "Open AI Studio": the opening word is a sentence's, not a name's
        w = n.split()
        if len(w) > 1 and w[0] not in known and w[1][0].isalpha():
            first[k] = " ".join(w[1:])
    for n in mid + [n for n in first if " " in n or n.split()[0] in known]:   # "Gemini 4", or named elsewhere
        if n not in names and n not in ("I", "OK"):
            names.append(n)
    return ("Glossary: " + ", ".join(names) + ".") if names else None


def _model(model):
    from faster_whisper import WhisperModel
    if model not in _MODELS:
        import tts
        # the copy on this disk, when it is there: by its name, faster-whisper asks huggingface.co about it at every start
        local = tts.aligner_status()[0] if model == "small" else None
        _MODELS[model] = WhisperModel(local or model, device="cpu", compute_type="int8",
                                      cpu_threads=max(2, (os.cpu_count() or 4) // 2))
    return _MODELS[model]


def film_language(d, text):
    """The language the voice speaks ("de"): what the script or board says, else what its characters show; None when
    they cannot tell (Latin letters), and the recogniser listens for it. A German film heard as English came back
    TRANSLATED, every line of it "dropped"."""
    for name in ("script.json", "storyboard.json"):
        try:
            doc = json.load(open(os.path.join(d, name), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        lang = str(doc.get("language") or (doc.get("meta") or {}).get("language") or "").lower().replace("_", "-").split("-")[0]
        if lang and lang != "auto":
            return "zh" if lang in ("yue", "cmn") else lang
    import tts
    lang = tts._detect_language([{"narration": text}])
    return lang if lang != "en" else None


def hear(audio, lang, model="small", offset=0.0, prompt=None):
    """[(word, start s)] heard in the audio, on its own clock plus `offset`; `prompt` (English: glossary()) primes
    the recogniser with the script's names."""
    # a Chinese voice is written down in traditional characters as often as not (這裡 for 这里, 萬 for 万: every one a
    # false "misheard" on the Shenzhen film); a simplified sentence as the prompt keeps it in the script's own script
    segs, _ = _model(model).transcribe(audio, language=lang, word_timestamps=True, beam_size=5,
                                       condition_on_previous_text=False,
                                       initial_prompt="以下是普通话的句子，使用简体中文。" if lang == "zh" else prompt)
    return [(w.word.strip(), float(w.start) + offset) for s in segs for w in (s.words or []) if w.word.strip()]


def judge_line(line, heard, lang, lexicon):
    """{line, ratio, dropped, extra, listen, drift} for one timeline line against the words heard on the clock."""
    zh, run = lang == "zh", RUN_CHARS if lang in _BY_CHAR and lang != "zh" else RUN
    a, b = float(line["start"]), float(line["end"])
    # a recogniser starts a phrase's first word early (up to ~0.5 s at a segment's start); the neighbours' words this
    # takes in sit at the window's edges and are not judged
    near = [(w, t) for w, t in heard if a - 0.6 <= t <= b + 0.2]
    script_words = line.get("words") or [{"w": w, "t": a} for w in line["text"].split()]
    variants = [line["text"]]
    lex = {str(k): str(v) for k, v in (lexicon or {}).items()}
    spoken = _c.lexicon_words(lex).sub(lambda m: lex[m.group(0)], line["text"])
    if spoken != line["text"]:
        variants.append(spoken)
    htoks, htimes, hsaid = [], [], []
    joined = []
    for w, t in near:                   # a decimal heard in two words ("99." "8"): one number, as it was said
        if joined and re.search(r"\d\.$", joined[-1][0]) and re.match(r"\d", w):
            joined[-1] = (joined[-1][0] + w, joined[-1][1])
        else:
            joined.append((w, t))
    for w, t in joined:
        said_here = []
        for tok, _ in tokens(w, lang, said_here):
            if tok == "#" and htoks and htoks[-1] == "#":
                hsaid[-1] += said_here.pop(0)
                continue
            if tok == "#":
                hsaid.append(said_here.pop(0))
            htoks.append(tok)
            htimes.append(t)
    if zh:
        htoks, htimes = _join_latin(htoks, htimes)
    best = None
    for vi, text in enumerate(variants):
        ssaid = []
        st = tokens(text, lang, ssaid)
        if zh:
            st = _join_latin_tokens(st)
        sm = difflib.SequenceMatcher(None, [x[0] for x in st], htoks, autojunk=False)
        if best is None or sm.ratio() > best[1].ratio():
            best = (st, sm, vi, ssaid)
    st, sm, vi, ssaid = best
    wtime = [w["t"] for w in script_words]
    # word times line up with the written words only (a respelling changes the count)
    timed = vi == 0 and line.get("words") is not None and len(line["text"].split()) == len(wtime)
    if lang in _BY_CHAR and vi == 0 and line.get("words") and not timed:
        # Chinese has no spaces: the line is ONE "word" to split(), so its tokens could never be given the timed words'
        # times and drift was never measured on a Chinese film (a caption track 0.4 s late passed, 2026-11-25). The
        # timed words tokenised the same way give each character the time of the word it is in.
        wst = tokens(" ".join(w["w"] for w in script_words), lang)
        wst = _join_latin_tokens(wst) if zh else wst
        if len(wst) == len(st):
            st = [(tok, wi) for (tok, _), (_, wi) in zip(st, wst)]
            timed = True
    res = {"line": line.get("id", ""), "text": line["text"], "ratio": round(sm.ratio(), 3), "dropped": [], "extra": [],
           "listen": [], "drift": None}
    heard_here = [t for t in htimes if a - 0.1 <= t <= b + 0.1]
    if st and not heard_here:                    # three words in a row are a dropped phrase; a line of one or two never was
        res["dropped"].append({"said": " ".join(x[0] for x in st), "heard": ""})
        return res
    numbers = lambda toks, said: dict(zip([i for i, t in enumerate(toks) if t == "#"], said))      # noqa: E731
    snum, hnum = numbers([x[0] for x in st], ssaid), numbers(htoks, hsaid)
    if line.get("words") and vi == 0 and not timed:
        res["untimed"] = True                    # said, never a silent pass: this line's drift could not be measured
    ops = sm.get_opcodes()
    offs = []
    for k, (op, i1, i2, j1, j2) in enumerate(ops):
        said = " ".join(x[0] for x in st[i1:i2])
        got = " ".join(htoks[j1:j2])
        if op == "equal":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                if i in snum and j in hnum:
                    va, vb = (number_value(v) if lang == "en" else v[0] for v in (snum[i], hnum[j]))
                    if None not in (va, vb) and va != vb:
                        res["listen"].append({"said": " ".join(snum[i]), "heard": " ".join(hnum[j]), "number": True})
                if timed:
                    offs.append(htimes[j] - wtime[st[i][1]])
            continue
        edge = k == 0 or k == len(ops) - 1          # the window's edges overlap the next line's words
        if op in ("delete", "replace") and i2 - i1 >= run:
            res["dropped"].append({"said": said, "heard": got})
        elif op == "insert" and j2 - j1 >= run and not edge:
            res["extra"].append(got)
        elif op in ("delete", "replace") or (op == "insert" and not edge):
            res["listen"].append({"said": said, "heard": got})
    if len(offs) >= 3:
        res["drift"] = round(float(np.median(offs)), 3)
    return res


def main(argv):
    _c.refuse_unknown(argv, valued=("model",), switches=("json",), usage=_USAGE)
    model = _c.argflag(argv, "model", "small")
    args = [a for a in argv if not a.startswith("--") and a != model]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    tp = os.path.join(d, "timeline.json")
    if os.path.isfile(tp):
        tl = json.load(open(tp, encoding="utf-8"))
    else:
        tp = os.path.join(d, "storyboard.json")
        tl = storyboard_timeline(d)
        if tl is None:
            print("voice_asr_qa: no timeline.json (or voiced storyboard.json of a deck) in %s" % d, file=sys.stderr)
            return 2
    src = os.path.join(d, "audio", "voice.wav")
    if not os.path.isfile(src):
        pp = os.path.join(d, "_plan.json")
        src = os.path.join(d, json.load(open(pp, encoding="utf-8")).get("video", "final.mp4")) if os.path.isfile(pp) else ""
    if not os.path.isfile(src):
        print("voice_asr_qa: no audio/voice.wav and no film video in %s" % d, file=sys.stderr)
        return 2
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        print("[voice_asr_qa] NOT MEASURED — faster-whisper is not installed (pip install faster-whisper)")
        return 2
    text = " ".join(l["text"] for l in tl.get("lines") or [])
    lang = film_language(d, text)
    lp = os.path.join(d, "lexicon.json")
    lexicon = json.load(open(lp, encoding="utf-8")) if os.path.isfile(lp) else tl.get("lexicon") or {}
    if isinstance(lexicon, dict) and "words" in lexicon and isinstance(lexicon["words"], dict):
        lexicon = lexicon["words"]
    # heard once per voice: the voice is checked at step 4 and rarely changes after, so film_qc's run reads that
    # result instead of transcribing again (the recogniser took half the cores beside picture_glide_qa: +69 s)
    key = [_stamp(src), _stamp(tp), _stamp(lp), model, HEARD_V, lang]
    cp = os.path.join(d, "_voice_qc.json")
    cached = None
    if os.path.isfile(cp):
        try:
            c = json.load(open(cp, encoding="utf-8"))
            cached = c["rows"] if c.get("key") == key else None
        except (ValueError, KeyError):
            cached = None
    rows = cached if cached is not None else _judge_all(d, src, tl, lang, lexicon, model)
    if cached is None:
        with open(cp + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"key": key, "rows": rows}, f, ensure_ascii=False)
        os.replace(cp + ".tmp", cp)
    return _report(rows, argv, cached is not None)


def storyboard_timeline(d):
    """A deck voiced as-is (references/voice-a-deck.md): render.py plays its slides back to back, so each slide's
    narration is a line from the sum of the durations before it, its words.json times shifted by the same, and
    meta.tts_lexicon is its lexicon. None when the folder holds no such board (no storyboard, a slide not yet voiced,
    or a remotion board, whose clips overlap at the seams)."""
    sp = os.path.join(d, "storyboard.json")
    if not os.path.isfile(sp):
        return None
    sb = json.load(open(sp, encoding="utf-8"))
    meta = sb.get("meta") or {}
    if meta.get("renderer") == "remotion":
        return None
    t0, lines = 0.0, []
    for i, s in enumerate(sb.get("slides") or []):
        if s.get("duration") is None:
            return None
        text = (s.get("narration") or "").strip()
        wp = os.path.join(d, os.path.splitext(s.get("audio") or "")[0] + ".words.json")
        words = json.load(open(wp, encoding="utf-8")) if text and s.get("audio") and os.path.isfile(wp) else None
        if text:
            lines.append({"id": "slide %s" % s.get("index", i + 1), "text": text, "start": t0,
                          "end": t0 + float(s["duration"]),
                          "words": [{"w": w["w"], "t": t0 + float(w["t"])} for w in words] if words else None})
        t0 += float(s["duration"])
    return {"lines": lines, "lexicon": meta.get("tts_lexicon") or {}} if lines else None


def _stamp(p):
    return [os.path.getmtime(p), os.path.getsize(p)] if os.path.isfile(p) else None


def _judge_all(d, src, tl, lang, lexicon, model):
    audio = _decode(src)
    lang = lang or _model(model).detect_language(audio)[0]
    prompt = glossary(tl.get("lines") or []) if lang == "en" else None
    heard = hear(audio, lang, model, prompt=prompt)
    lex = lexicon if isinstance(lexicon, dict) else {}
    rows = []
    for l in tl.get("lines") or []:
        r = judge_line(l, heard, lang, lex)
        # a recogniser running over the whole film can skip a stretch it did hear (whisper dropped the end of a line and
        # all of the next on the job-hunt film, both voiced at -23 dB): a line found short is heard again on its own
        # before it is called dropped
        if r["dropped"] or r["extra"]:
            a0 = max(0.0, float(l["start"]) - 0.6)
            again = hear(audio[int(a0 * 16000):int((float(l["end"]) + 0.3) * 16000)], lang, model, offset=a0, prompt=prompt)
            r2 = judge_line(l, again, lang, lex)
            if len(r2["dropped"]) + len(r2["extra"]) < len(r["dropped"]) + len(r["extra"]):
                r = r2
        rows.append(r)
    return rows


def _report(rows, argv, cached):
    red = [r for r in rows if r["dropped"] or r["extra"] or (r["drift"] is not None and abs(r["drift"]) > DRIFT)]
    if "--json" in argv:
        print(json.dumps({"lines": rows, "red": [r["line"] for r in red]}, ensure_ascii=False))
        return 1 if red else 0
    for r in rows:
        for x in r["dropped"]:
            print("DROPPED  %-5s said %r, heard %r" % (r["line"], x["said"], x["heard"] or "nothing"))
        for x in r["extra"]:
            print("EXTRA    %-5s heard %r, not in the line" % (r["line"], x))
        if r["drift"] is not None and abs(r["drift"]) > DRIFT:
            print("DRIFT    %-5s the voice is %+.2f s off its captions" % (r["line"], r["drift"]))
        if r.get("untimed"):
            print("NOTE     %-5s caption drift NOT measured: its timed words do not line up with its text" % r["line"])
        for x in r["listen"]:
            if x.get("number"):
                print("WARN number %-5s the script says %r, heard %r: listen to that figure (a wrong one is fixed in the lexicon "
                      "and the line voiced again)" % (r["line"], x["said"], x["heard"]))
                continue
            print("WARN listen %-5s said %r, heard %r (a recogniser mishears single words: listen before changing)"
                  % (r["line"], x["said"], x["heard"] or "nothing"))
    drifts = [r["drift"] for r in rows if r["drift"] is not None]
    print("[voice_asr_qa] %s  %d line(s), %d red; median match %.2f; caption offset median %+.2f s%s"
          % ("OK" if not red else "RED", len(rows), len(red), float(np.median([r["ratio"] for r in rows])) if rows else 0,
             float(np.median(drifts)) if drifts else 0.0, " (the voice, timeline and lexicon unchanged since it was heard)" if cached else ""))
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
