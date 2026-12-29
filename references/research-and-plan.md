<!-- Moved from references/classic-pipeline.md steps 3 and 3.5 on 2026-12-01, when the classic storyboard pipeline
was frozen on tag `v4.0.0`. SKILL.md's director path (step 2) and the voice-a-deck path both run these.
The text is the classic one, with `<out_dir>` read as the film's folder; nothing was dropped. -->
# Research and the content plan

Two steps that make the narration worth hearing: understand the material deeply, then plan the content as an
argument. The director path (SKILL.md step 2) runs both; voicing a deck as-is (`references/voice-a-deck.md`) runs
the first. `<film_dir>` is the film's folder (a storyboard film's `<out_dir>`).

## 1. Understand the material DEEPLY — never narrate from the slides alone

A good voice-over explains *why*, connects ideas, and is precise — that requires real understanding the bullets
don't carry. This step is what makes the script good.

- **Material provided** → read it properly, not skimmed: a paper end-to-end (intro → method → *every* results
  figure/table → conclusion); a codebase via its README + the key modules; a doc in full. A deck, PDF or image
  folder is read through `scripts/ingest.py` (`references/director-toolbox.md`, "Material"). Then write a
  **structured comprehension brief** and SAVE it to `<film_dir>/brief.json` (mirror a readable `brief.md`). It's
  the most decision-carrying artifact in the pipeline, so it must be **understanding-shaped, not
  summary-shaped**. Required keys:
  - `thesis` — the ONE claim the material argues, a full sentence **with a verb + object** ("X cuts Y by Z via
    M"), never a topic label ("about X").
  - `mechanism` — the causal **how/why**: ≥1 because/therefore chain, the load-bearing reason it works, in your
    OWN words (not copied verbatim off one slide — that's paraphrase, not understanding). Your words, the
    SOURCE's causes: each because/therefore link cites the passage that states it, or is marked `(our inference)`
    and goes to the fact-checker as such: an unmarked inference can become a film's spine (`agents/fact-checker.md`,
    "Why you exist").
  - `evidence` — array: each thesis/contribution → the specific figure/table/number/result that proves it, each
    with a `source_ref`.
  - `why_it_matters` — the stakes the hook will use · `the_one_thing` — a **single** sentence the viewer must
    leave with (the whole arc serves IT) · `misconceptions` — what a smart viewer would get wrong / what the
    material is NOT claiming.
  - `surprises` — 3-6 TRUE facts that break what this viewer expects, each `{expects, fact, source_ref, retell}`:
    the guess it breaks, the fact (sourced, or a measurement the film runs and records: a count, a time, a ratio on
    a real case), and the sentence a viewer would repeat to a friend. Hunt for them while you research, as hard as
    for the evidence: measure the subject on a real case; find the familiar thing with the same causal chain;
    look for what is hidden (the process, the absence, what happens without it); find the scale where it turns
    astonishing, with an anchor the viewer knows. The film's idea usually starts here, not at the design: two
    designers given the same script and numbers reach the same idea (the 2026-12-18 A/B).
  - `per_unit` — per slide: what it is *really* showing + the point to land · `unknowns` — what you couldn't
    determine (flag for extra fact-check) · `source_health` — `coherent|thin|contradictory` + a `conflicts` array
    of `{what, resolution}`.
  `python3 scripts/brief_qa.py <film_dir>` gates this structurally before planning; `agents/critic-content.md`
  **C0** audits it for DEPTH.
- **Look for the authority's own picture of the subject.** For a science, engineering or data subject, an agency,
  observatory, standards body or the maker often publishes its own visualization (NASA SVS, ESA, NOAA, USGS, a
  museum, the product's own animation). Read it as the reference for what is true to show; where its licence allows,
  fetch it as real footage or stills, credited (`scripts/asset_fetch.py <film_dir> svs <page> <file>` or
  `nasa-image <id>`, which refuse what is not theirs to give).
- **CAPTURE THE SOURCE TEXT as you read — `scripts/sources.py`.** A web page is captured WHOLE, in its own words:
  `python scripts/sources.py fetch <film_dir> --sid <slug> --url <url> --tier primary|reference|secondary|community --fetched <today> [--as-of <date>]`
  (a JS-rendered docs page goes through headless Chrome; a PDF is stored as its text or refused).
  Tiers: primary = the thing itself (the maker's page, the paper, a standard's own text); reference = an encyclopedia,
  textbook or handbook entry for SETTLED knowledge (a constant, a law, a textbook mechanism), which stands for primary
  unless the claim has a shelf life (a price, a version, a recent year, a current count); secondary = reporting or a
  tutorial about it. Never your notes on it, and never a summary tool's answer
  (WebFetch summarises): refs that resolve against a researcher's paraphrase let a framing the maker never wrote ship
  (`agents/fact-checker.md`, "Why you exist"). A page that will not fetch is copied
  by hand from the page itself (browser page text). A file, deck or transcript passage is persisted verbatim with:
  `python scripts/sources.py add <film_dir> --sid <slug> --origin <url|path> --kind web|pdf|doc|code|notes|transcript --title … --tier primary|reference|secondary|community|self --fetched <today> [--as-of <date>] --text-file <extract>`
  Then write each evidence `source_ref` as **`<sid>#<a literal quote from that extract>`** — or a **list** of such
  refs when a claim is cross-sourced.
  **Tier every source as you capture it**, and reach for the PRIMARY one on anything load-bearing: the real
  failure this catches is a figure every third-party guide repeats while the official page says something else —
  both quotes resolve, only the tier separates them. Put `--as-of` on any price / version / count / "currently"
  claim: it dates the FACT, where `--fetched` only dates your reading, and a page fetched today can still be
  quoting last quarter.
  Why this is not optional on a WEB-RESEARCHED film: the brief is otherwise the only record of what the material
  said, and **nothing downstream can verify it** — a content critic reviewing a real deck could audit `brief.json`
  as an artifact but could not re-verify its web-sourced figures. That is the one place a wrong INPUT yields a
  fully-green output: the gates check the brief's internal consistency, the plans inherit it, and every beat
  carries the error. With extracts captured, `brief_qa` ERRORs on a ref whose quote is absent from the text or
  whose source was never captured — an invented figure is stopped before the plan instead of shipping.
  **Know the boundary:** the match proves the passage EXISTS in what you read, not that the source ASSERTS it (a
  quote lifted out of a negation still resolves), and not that the source is RIGHT. The mechanical gates stop
  fabrication and surface weak sourcing; whether the source actually claims the thing, and whether it deserved to
  be believed, remain `critic-content`'s judgement — which is why the extract, not just the citation, is what gets
  persisted. In the director path that judgement is `agents/fact-checker.md`'s, on the script (SKILL.md step 3),
  gated by `scripts/fact_qa.py`. When a hardness warning fires and you cannot find a primary source, the honest fix is usually to
  **say it as reported** ("据报道…") or cut the number, not to silence the warning.
- **Record `coverage`** in the brief: `read_in_full` / `sampled` / `skipped`. `unknowns` says what you could not
  determine; coverage says what you never opened — the more dangerous of the two, because nothing else in the
  brief reveals that a chapter was skipped.
- **Before you plan — comprehension self-check** (record PASS/FAIL per gate in the brief, as `self_check`): ①
  **explain-back** — state thesis+mechanism from memory, slides closed; if you can only reword the bullets,
  re-read. ② **causal** — the mechanism has ≥1 because/therefore link not printed verbatim on any slide. ③
  **evidence-map** — every thesis/contribution maps to a specific evidence item. ④ **one-thing** — you can state
  `the_one_thing` in ONE sentence and the arc serves it. ⑤ **confusion** — you actively looked for a contradiction
  (slides vs source, source vs source) and named+resolved it in `source_health.conflicts` (or flagged it).
- **No material** → `WebSearch`/`WebFetch` the topic to ground and enrich: confirm the facts, numbers, names and
  framing the slides imply, and fold in current context. **Research the LATEST, up to today** — put the current
  year / "latest" in your queries, prefer the most recent sources, and verify every figure is current *as of
  today's date* (not a stale older number); for a time-sensitive fact, note its as-of date. Treat it as a
  **fact-check**, not flavour — with no source, you are the only thing standing between a confident-sounding wrong
  claim and the viewer.
- **Material provided but confusing / thin / contradictory** → (i) resolve internal contradictions by deferring
  to the primary source (paper > slides > notes), recording each in `source_health.conflicts`; (ii) when slides
  and source disagree, narrate the more authoritative source and NOTE the discrepancy — never silently pick one;
  (iii) when the source is too thin to reveal the mechanism, `WebSearch` to fill the gap and mark it your own
  verified addition; (iv) when a load-bearing contradiction can't be resolved, **STOP and ask the user**
  (AskUserQuestion). Never narrate over an unresolved contradiction.
- **Either way, stay faithful:** every claim and number in the narration must trace to the material or a
  verified source — never invent results, numbers, or citations the slide/paper doesn't support. A
  forward-looking aside is fine only if flagged as your own addition. (Faithfulness is TRACE-TO-SOURCE; the brief
  above is the orthogonal UNDERSTANDING layer — a script can be 100% faithful and still shallow.)

## 2. The content plan — design the film as CONTENT before any design

Dispatch `agents/content-planner.md` on the comprehension brief + material **AND pass the purpose from SKILL.md
step 1 as its `arc_kind` (narrative = one question, building to its answer: an explainer of why or how it works, a launch,
a story; expository = even-weight walkthrough: a how-to, a reference, a survey) + a
`director_note` (tone/audience)** — the planner ADOPTS that arc_kind (it may override only with a one-line
justification in `director_note`), so the user's purpose isn't silently re-derived. It returns an ordered set of
**content beats** — each with a learning point (traced to the material), a COARSE `visual_intent`
(`metric`/`contrast`/`sequence`/`list`/`structure`/`statement`/`section` — NOT a concrete layout), a narration
intent, `est_seconds`, per-beat `continuity` (inherits-from / hooks-into) and `relation`, and the narrative markers
`climax: true` (one beat ~75–80% through — the payoff) and `hold: true` (final beat, sparse). Plus top-level `arc`,
`director_note`, `anti_slop` (faithfulness bans), and `rhythm` (the pacing arc). It designs WHAT the film teaches —
not how it looks.
**Concept ledger (build understanding, not just tension):** each beat also carries `introduces` (the single NEW
concept it teaches, or null — never a list), `builds_on` (already-introduced concepts it depends on), and a
learning `stage` (`hook|ground|build|why|land`); plus top-level `assumed_known`.
**Save the returned plan to `<film_dir>/content_plan.json`** — `python3 scripts/pedagogy_qa.py <film_dir>` walks
the ledger for a concept-used-before-introduced ERROR, and `critic-content` reads it for the prerequisite gate.
**Re-conceive, don't mirror:** the content-planner designs a film arc (hook + throughline + resequencing), not the
slide order — faithful to the substance.
