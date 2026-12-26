import cues

W = [{"w": "come", "t": 0.3}, {"w": "to", "t": 0.6}, {"w": "dujiangyan", "t": 2.0},
     {"w": "an irrigation system", "t": 3.1}, {"w": "leshan", "t": 6.0}, {"w": "buddha", "t": 6.4}]

def test_matches_in_order():
    assert cues.resolve_cues(W, ["Dujiangyan", "Leshan"]) == [2.0, 6.0]

def test_explicit_phrase_over_label():
    # anchor phrase "irrigation" matches the grouped cue, not the label "Dujiangyan"
    assert cues.resolve_cues(W, ["irrigation", "Leshan"]) == [3.1, 6.0]

def test_missing_anchor_interpolated_between_neighbors():
    r = cues.resolve_cues(W, ["Dujiangyan", "Mahjong", "Leshan"])  # middle not present
    assert r[0] == 2.0 and r[2] == 6.0
    assert 2.0 < r[1] < 6.0                # interpolated midpoint, monotonic

def test_no_match_even_spread():
    r = cues.resolve_cues(W, ["zzz", "qqq", "www"])
    assert len(r) == 3 and all(r[i] < r[i+1] for i in range(len(r)-1)) and all(0 < t < W[-1]["t"] + 1 for t in r)

def test_monotonic_nudge_on_collision():
    w = [{"w": "alpha beta", "t": 1.0}]
    r = cues.resolve_cues(w, ["alpha", "beta"])   # both match the same cue
    assert r[0] == 1.0 and r[1] > r[0]            # second nudged forward

def test_length_and_floats():
    r = cues.resolve_cues(W, ["come", "leshan"])
    assert len(r) == 2 and all(isinstance(x, float) for x in r)

def test_empty():
    assert cues.resolve_cues(W, []) == []
    r = cues.resolve_cues([], ["x"])
    assert len(r) == 1 and isinstance(r[0], float)

def test_zero_time_words_still_monotonic():
    r = cues.resolve_cues([{"w": "x", "t": 0.0}], ["zzz", "qqq"])
    assert len(r) == 2 and r[1] > r[0] and all(isinstance(x, float) for x in r)

def test_multiword_anchor_skips_stopwords():
    w = [{"w": "come", "t": 0.3}, {"w": "an irrigation system", "t": 3.1}, {"w": "leshan", "t": 6.0}]
    assert cues.resolve_cues(w, ["an irrigation system", "leshan"]) == [3.1, 6.0]


def test_estimate_from_text_tracks_char_position():
    # anchors at ~0% and ~50% of a 10s scene -> ~0s and ~5s (uniform-rate assumption)
    narr = "甲一二三四五六七八九"     # 甲 at index 0; each char ~10% of length
    t = cues.estimate_cues_from_text(["甲", "六"], narr, 10.0)
    assert len(t) == 2 and t[0] < 1.0 and 5.0 <= t[1] <= 7.0, t

def test_estimate_from_text_monotonic_and_length():
    narr = "先讲很多铺垫内容然后提到甲随后提到乙最后收尾。"
    t = cues.estimate_cues_from_text(["甲", "乙"], narr, 12.0)
    assert len(t) == 2 and t[0] < t[1]         # spoken order preserved, ascending
    assert all(0 <= x <= 12.0 for x in t)

def test_estimate_from_text_unmatched_interpolates():
    # a missing middle anchor is interpolated between its resolved neighbours (never crashes)
    t = cues.estimate_cues_from_text(["甲", "缺", "乙"], "甲……乙", 6.0)
    assert len(t) == 3 and t[0] <= t[1] <= t[2]


def test_anchor_pos_case_insensitive():
    assert cues._anchor_pos("we really use AI here", "ai") >= 0     # 'ai' matches 'AI'
    assert cues._anchor_pos("MRI reconstruction", "mri") == 0

def test_anchor_pos_whole_word_latin_not_midword():
    assert cues._anchor_pos("we start today", "art") == -1         # NOT inside 'start'
    assert cues._anchor_pos("modern art show", "art") == 7         # standalone word

def test_anchor_pos_cjk_plain_substring():
    assert cues._anchor_pos("公式是真概念现算", "概念") == 4          # CJK: substring, no word gaps

def test_estimate_latin_ignores_midword_and_case():
    # 'AI' is spoken late; must NOT resolve to the 'ai' inside 'brain' near the start
    t = cues.estimate_cues_from_text(["AI"], "the brain is not it, the real ai here is AI.", 10.0)
    assert t[0] > 5.0, t


def test_resolve_cues_cjk_lands_on_word_starts():
    # CJK anchors must resolve to real edge word-start times, not a blind even spread
    words = [{"w": "扩散", "t": 0.975}, {"w": "模型", "t": 1.42}, {"w": "的", "t": 1.7},
             {"w": "原理", "t": 1.85}, {"w": "和", "t": 2.2}, {"w": "应用", "t": 2.362}]
    res = cues.resolve_cues(words, ["扩散模型", "原理", "应用"])
    assert abs(res[0] - 0.975) < 0.01 and abs(res[1] - 1.85) < 0.01 and abs(res[2] - 2.362) < 0.01

def test_resolve_cues_mixed_latin_unchanged():
    words = [{"w": "the", "t": 0.1}, {"w": "revenue", "t": 0.5}, {"w": "climbs", "t": 0.9}]
    assert cues.resolve_cues(words, ["revenue", "climbs"]) == [0.5, 0.9]


def test_estimate_weighted_by_script_speaking_time():
    # zh lead + latin tail: a latin anchor near the text-end must estimate LATER than uniform-per-char
    # (CJK chars speak ~3x slower, so the zh lead consumes more of the clock than its char share)
    narr = "扩散模型一步步去噪还原出清晰图像然后我们再仔细对比" + " then we compare the baseline"
    t_uniform = (len(narr) - 8) / len(narr) * 10.0
    t = cues.estimate_cues_from_text(["baseline"], narr, 10.0)[0]
    assert t > t_uniform + 0.5          # weighted estimate pushes the latin-tail anchor later


def test_anchor_pos_latin_anchor_touching_chinese():
    # \b counts a Han character as a word character, so a Latin anchor written straight against Chinese
    # ("的System One") had no word boundary and never matched; it must, while still refusing a match
    # inside a longer Latin word
    n = "这就是TypeSafe AI的System One模型"
    assert cues._anchor_pos(n, "System One") == n.index("System")
    assert cues._anchor_pos(n, "TypeSafe") == n.index("TypeSafe")
    assert cues._anchor_pos("不是start", "art") == -1
    assert cues._anchor_pos("the brain", "AI") == -1


def test_a_cjk_anchor_matches_an_edge_token_with_a_space_inside():
    """edge-tts emits a number and its measure word as ONE token with a space inside ('28 个'). The CJK matcher stripped
    the spaces from the anchor ('28个') but searched a stream that kept them, so the anchor never matched and its reveal
    fell back to 0.15 s after the previous cue — on a QR-code film, '28 个' and '最多修 14 个' fired ~2 s early."""
    import cues
    words = [{"w": "修好", "t": 0.1}, {"w": "两个", "t": 2.04}, {"w": "纠错", "t": 2.34}, {"w": "所以", "t": 3.54},
             {"w": "28 个", "t": 4.11}, {"w": "最多", "t": 4.96}, {"w": "修", "t": 5.33}, {"w": "14 个", "t": 5.55}]
    assert cues.resolve_cues(words, ["修好", "两个纠错", "28 个", "最多修 14 个"]) == [0.1, 2.04, 4.11, 4.96]
    assert cues.resolve_cues(words, ["28个"]) == [4.11]


def test_a_phrase_is_found_in_any_alphabet_and_as_a_whole():
    """Only a-z0-9 were kept: a Russian or Arabic anchor matched nothing and its reveal was spread evenly instead."""
    w = lambda s: [{"w": x, "t": float(i)} for i, x in enumerate(s.split())]  # noqa: E731
    assert cues.resolve_cues(w("Крыло отклоняет воздух вниз."), ["воздух", "вниз"]) == [2.0, 3.0]
    assert cues.resolve_cues(w("الجناح يدفع الهواء إلى الأسفل"), ["الهواء"]) == [2.0]
    assert cues.resolve_cues(w("Der f Test für alle"), ["für"]) == [3.0]            # not the "f" of a cut-up "für"
    # the wing that TURNS, not the first wing in the line
    assert cues.resolve_cues(w("The wing lifts, they say. The wing turns the air."), ["wing turns"]) == [6.0]
    # an engine that respelled part of the phrase still gives its first significant word
    assert cues.resolve_cues(w("the cost fell by thirty dollars"), ["cost fell $30"]) == [1.0]
