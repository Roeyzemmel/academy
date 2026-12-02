# The style table's trial (issue #141, phase 0)

This is the trial's report, kept below, verbatim but for its heading levels. It chose
route (ii): the pattern table `references/style-patterns.md`, read by `check_paper.py`
(rule W6), with the extractor `scripts/tex2prose.py`; Vale was not adopted, and
ColonJustification was dropped (47% precision). The trial's working files (the Vale rule
files, `tex2prose.py` as first written, `measure.py`, `regex_table.py`, `sample.py`,
`judgements.tsv`, `fixtures/positives.tex`, `run.sh`) are in the academy's history at
commit 102aafc, folder `author/vale-trial/`; the positives are now
`tests/test_style_patterns.py`. Line numbers of `writing-style.md` below are those of the
commit the trial read (bf05016); the table cites the current lines.

---

## Vale trial on the paper (issue #141, phase 0)

Date 2026-12-01. Scope, per the human's rulings of the day: only two rule classes,
**(a)** no sentence begins with a symbol, and **(b)** connectives and voice. Findings
**never block**: every rule here is a warning or a suggestion. Nothing is wired into
`check_paper` or any workflow; this folder is the trial and its report.

**Recommendation: (ii).** Put a short pattern table in the paper's `style.md`, read by
`check_paper --style`, with warnings only. Do not adopt Vale for these two classes.
The reasons are in "Recommendation" below.

### Setup

- **Vale 3.13.1**, the linux 64-bit release tarball. Its SHA-256 (`99bd899f…a2db33df6`)
  matched the release's `checksums.txt`. The binary is not committed.
- **Inputs**, read with `git show` so that the paper's working tree was not touched:
  - `sections/flat_structures.tex` and `sections/markings.tex` at the paper's `main`
    tip `0ccf720a` (3615 and 2585 lines);
  - `sections/flat_structures.tex` at `57b3e21` (3462 lines). This is the text that the
    2026-11-27 style audit read (its line numbers match), from before that audit's
    fixes (passes A and B).
- **Rule sources:**
  - academy `academy/references/writing-style.md` at `bf05016`, the tip of branch
    `2026-11-28/style-rulings/human`; every rule file cites its lines;
  - the paper's `.claude/rules/style.md` at `0ccf720a`. It has no voice, tense or
    connective rule of its own: its "Statements and proofs" section (lines 50-54) defers
    to guide rules 1-11.
- **Audit files:** `flat-style-audit-2026-11-27.md` and `flat-wording-batch-2026-11-27.md`,
  from the workspace's `board/cowork/2026-11-27-flat-handoff/`.
- **To reproduce:** `run.sh VALE_BIN PAPER_REPO OUT_DIR`. It runs the self-check
  (`fixtures/positives.tex`, one positive example per rule; all 12 fire), both routes,
  the regex-table comparison and the sample draw. The verdicts are in `judgements.tsv`.
  The context column of `findings.tsv` lets each one be re-read. Two runs gave identical
  findings.

### Input route: the extractor, not native `.tex`

Settled by experiment, with the same 12 rules on the same three files.

- **Native `.tex`: unusable.**
  - With Vale 3.13.1 reading a `.tex` file, no rule of `sentence`, `paragraph` or `list`
    scope fires: 0 findings from all 12 rules on all three files. This holds with
    pandoc 3.1.3 on the PATH and without it, so pandoc plays no part.
  - Rules copied to `text` scope (`make_native.sh`) do fire, but on the **raw source**.
    Matches contain `$…$`, `\label{…}` and `\begin{…}`, and the margin notes are linted
    as if they were prose.
  - Every native-only finding of `WeTense` (9), `FutureTense` (2), `ItFollows` (2) and
    `JustifyByIndeed` (1) sits in a `\Claude` or human margin note. About 65-70 of the
    roughly 100 `ColonJustification` findings per file sit in or next to a note (a crude
    heuristic).
  - The native sentence-start pattern finds the same items as the extractor route for
    the flat-structures section. In markings it misses 8, at sentences opening a
    statement, an `\emph{…}` or a `\textbf{…}`. It adds 4-6 findings per file, all but one in margin notes.
  - The two occurrence rules (sentence length, inferences per sentence) cannot be stated
    at all.
  - It runs at about 4 s per file, against 0.35 s for the extractor route.
  - Line numbers do map back, since they are the `.tex` lines, but nothing worth
    mapping comes out.
- **Extractor (`tex2prose.py`, about 300 lines): kept.**
  - What it does:
    - inline and display math becomes the token `MATHX<n>`;
    - `\cref`-like commands become `Ref`, and `\cite` becomes `Cite`;
    - the note macros of the home's `author.noteMacros`, `\label`, figure inclusion and
      headings are dropped with their arguments;
    - any other command keeps its text;
    - `\item`, `\begin` and `\end` start a new paragraph, so an item is a sentence start;
    - it writes a per-character map back to the `.tex` line.
  - Line mapping is exact. For example, the 7 sentence-start items that the audit
    listed come back at the audit's own lines, 910 to 1196.
  - Three Vale quirks forced workarounds. Each is documented in the code.
    1. Vale reports a sentence-scope match where the matched text first occurs, so two
       sentences that both read `MATHX.` would be reported at the first one. The math
       tokens are therefore numbered.
    2. In a `.txt` file, Vale does not split sentences at a blank line, so an item
       ending with ";" runs into the next one. The output is therefore Markdown with no
       markup, and leading spaces are dropped, since an indented line is code.
    3. In Markdown, Vale drops a match on a line that starts `(Ref): …` or `[cite]: …`.
       The output is therefore one line per paragraph, and the map stays per character.
       Before this fix, Vale had also missed 8 of the 17 two-inference sentences in the
       flat-structures section.

### Per rule

The two current files are `flat@main` and `markings@main`; `flat@57b3e21` is the
pre-audit text.

- **Findings**: the count per file, as `flat@main / markings@main / flat@57b3e21`.
- **TP/FP**: a sample from the two current files. It holds every finding when a rule
  has 30 or fewer, and otherwise 30 drawn with `random.Random(141)`. I read each
  sentence in its `.tex`.
- **Audit items caught**: the 11-27 audit's items in these classes, read on 57b3e21.
- **ms**: Vale run with this rule alone (`--filter`), minus the run with no rule
  (about 175-205 ms of start-up and parsing), over the three files. Every value is
  within noise.

| Rule | Source (`writing-style.md` @bf05016) | Findings | TP/FP (sample) | Audit items caught | ms |
|---|---|---|---|---|---|
| SymbolStart (a) | 442-443, "Never begin a sentence with a symbol" | 11 / 23 / 21 | 30 / 0 (of 34) | **7 of 7** (910, 914, 1062, 1083, 1084, 1085, 1196), plus 14 the audit did not list | 7-42 |
| ColonJustification | 440, "Justify by 'Indeed, …', not by a colon" | 62 / 53 / 64 | 14 / 16 (of 115) | none listed by the audit | 10-58 |
| JustifyByIndeed | 440 | 0 / 1 / 0 | 0 / 1 | none listed | 18-38 |
| IndeedComma | 440 | 0 / 0 / 0 | n/a | none listed | 3-15 |
| WeTense | 438, "'We', present tense" | 0 / 0 / 0 | n/a | none listed | 0-24 |
| FutureTense | 438; 447, "consistent tense, person" | 0 / 0 / 0 | n/a | none listed | 30-53 |
| ImpersonalVoice | 438; 447 | 2 / 0 / 2 | 1 / 1 | none listed | 30-53 |
| OffListConnective | 440-441, "Connectives hence, so, thus, therefore, in particular, indeed" | 2 / 0 / 2 | 1 / 1 | none listed | 13-47 |
| ItFollows | 370-372, "never 'it follows'" | 0 / 0 / 0 | n/a | none listed | 0-23 |
| NoObviousReason | 336-339, "No 'clearly', 'obviously', 'trivially'" | 0 / 0 / 0 | n/a | none listed | 9-51 |
| LongSentence (> 50 words, math = 1 word) | 438, "short declarative sentences" | 33 / 17 / 38 | 26 / 4 (of 50) | **4 of 5** (850-856, 1127-1132, 2111-2116, 3039-3047; missed 38-42) | 27-40 |
| TwoInferences (two of hence/thus/therefore/whence/", so") | 438, "one inference per sentence" | 17 / 17 / 16 | 30 / 0 (of 34) | none listed | 17-38 |

Notes on the judgements:

- **SymbolStart.**
  - Every finding is an item, a sentence, a statement or an `\emph`/`\textbf` run-in
    that opens with math.
  - Eleven of the 21 pre-audit findings are still in `main` after the audit's fixes: the
    pathology list items, the case items "`$K \le \{\pm\Id\}$`. Then …", and the
    self-equivalence items.
  - The audit itself said that its scan was a heuristic and that "other cases may
    exist".
- **ColonJustification (47% precision).**
  - True positives read "X: (a reason for X)", for example "No translation … does: it
    would be …" or "This is impossible: the forgetful map …".
  - False positives are elaborations, appositions, definitions and lists, along with
    "The idea:", "The plan:", "Step 2:", "Define:" and the caption labels "Left:",
    "Top:", "Shading:".
  - Telling a reason from an elaboration is the judgement the rule asks for, and a
    pattern cannot make it.
- **LongSentence.**
  - The 4 false positives are single-clause definitions or questions. Splitting them
    would not help.
  - The miss at 38-42 has 48 words when each formula counts as one. The audit's "~86"
    counted the LaTeX.
- **TwoInferences.**
  - All 30 are true to the letter of "one inference per sentence". Many are idiomatic
    chains ("…, hence closed, so …"), so the rule fits a suggestion better than a
    warning.
  - Vale put 1 of the 30 one sentence too early (`markings@main` 2216 for 2215).
- **Small rules.**
  - The two `ImpersonalVoice` findings: "one has" is a true positive; "one may" is a
    false positive, since it sits in a `meta` block in the human's own words.
  - The two `OffListConnective` findings: "whence" is a true positive; "accordingly" is
    a false positive, since it means "respectively" there.
  - The `JustifyByIndeed` finding is a false positive: "it suffices to see that" is a
    reduction, which rule 8 allows.
- **Zero-finding rules** (`IndeedComma`, `WeTense`, `FutureTense`, `ItFollows`,
  `NoObviousReason`).
  - Both sections already follow these rules, so their precision could not be measured
    here.
  - Over every section of the paper at `0ccf720a`, which I counted but did not judge,
    they find only a handful. Examples: "Clearly each partial Schreier graph …"; "Our
    focus will be …"; "not trivially preserved", which is a false positive because the
    word is not used as a reason.

**Overall false-positive rate on the judged sample: 23 of 125 = 18%.** Without
`ColonJustification` it is 7 of 95 = 7%.

**The audit's other items** are outside these two classes, and no rule here was meant to
catch them: notation clashes, statement count, proof length, structure, and the wording
batch's "which" ambiguities.

### How many of the two classes' rules can be mechanised

In the style sources the two classes hold 12 rule statements: guide rule 11 (lines
438-447), rule 7 (336-339) and rule 9 (370-372). The paper's `style.md` adds none.

| Rule statement | Mechanisable? |
|---|---|
| Never begin a sentence with a symbol | **yes**, with the extractor; 100% precision here |
| Listed connectives (hence, so, thus, therefore, in particular, indeed) | **yes**, as an off-list word table |
| No "clearly", "obviously", "trivially" as a reason | **yes**, as a word table ("as a reason" leaves a few false positives) |
| Never "it follows" | **yes** for the phrase; whether a pinpoint is given is judgement |
| "We" (person) | proxy only (one can, it can be shown, the reader) |
| Present tense | proxy only (we will/shall, we have shown, will be) |
| Short declarative sentences | proxy only (word count) |
| One inference per sentence | proxy only (counting connectives) |
| Justify by "Indeed, …", not by a colon | the "Indeed" form yes; the colon needs judgement (47%) |
| One voice across sections | proxy only (the tense and person proxies) |
| Reason or existence first ("As g > 1, ω has a zero; let σ be one.") | judgement |
| Signpost before you act | judgement |

That gives 4 mechanisable, 6 by proxy and 2 judgement.

### What Vale adds over a ~30-line regex table in `check_paper`

Measured with `regex_table.py`: the same 12 patterns in Python, over the same extracted
prose, with a naive sentence splitter.

- **The same findings.**
  - Every rule gives the same count on all three files.
  - The only differences are one sentence-start false positive at "(loc.\ cit., p. 508)",
    which the naive splitter broke at the abbreviation and Vale's segmenter did not, and
    the location of 3 `TwoInferences` findings, which shift by one or two lines.
  - So for these two classes Vale contributes its sentence segmenter, mainly its
    handling of abbreviations, and nothing else. A list of a dozen abbreviations closes
    that gap.
- **Time.** The regex table takes 55-75 ms per file. Vale takes 320-360 ms per file,
  of which 175-205 ms is start-up. Extraction costs about 0.2-0.3 s either way.
- **The extractor is the real work, and Vale needs it too.** Vale does not read LaTeX
  usefully, so route (i) carries both the extractor and Vale.
- **Vale costs these:**
  - an external binary to install and pin, on the laptop and in the cloud image;
  - three location quirks found in this trial, each needing a workaround;
  - a "missing Vale" path in the checker.
- **What Vale does better** (`consistency`, `substitution` with exceptions, spelling and
  capitalisation) belongs to the terminology class. That class was excluded today, and a
  substitution table is also a regex table.

### Recommendation

**(ii), a mini pattern table in `style.md` read by `check_paper --style`.** Reasons:

1. For classes (a) and (b), Vale found nothing that the regex table did not. It is about
   5x slower and adds a dependency.
2. The rule with the clearest value, SymbolStart, needs the extractor, not Vale.
   - It caught all 7 sentence-start items of the 11-27 audit, plus 14 that the audit
     missed.
   - 11 of those 14 survive in `main`.
   - It had no false positive in 34 findings.
3. **Findings never block** (the human, 2026-12-01). The table's rows are warnings or
   suggestions, and they enter `.claude/paper-gate-baseline.txt` so that only new ones
   are reported.
   - This shapes the integration: a `--style` pass prints warnings, `--strict` does not
     turn them into failures, and a style finding is reported, never auto-fixed (issue
     #141's scope guard).

Proposed rows for phase 1:

| Row | Level |
|---|---|
| SymbolStart | warning |
| LongSentence | suggestion, threshold for the human to set |
| TwoInferences | suggestion |
| OffListConnective, NoObviousReason, ItFollows, WeTense, FutureTense, ImpersonalVoice, JustifyByIndeed, IndeedComma | warning, cheap and quiet |
| ColonJustification | dropped, or kept only as an aid for a reviewer who reads it (47% precision) |

### What phase 1 would cost

- **Route (ii), recommended: about half a day.**
  - Fold `tex2prose.py` into the Author scripts. `check_paper.py` already has
    `blank_comments`, `read_braced` and a line-offset helper to build on.
  - Add a `## Style patterns` table to `style.md` (pattern, level, scope, source line)
    and its parser, about 40 lines.
  - Add `check_paper --style`, emitting warnings in the baseline format.
  - Tests: this folder's `positives.tex` as a fixture, a negative fixture, and a
    line-map test.
- **Route (i), Vale with generated rules: about a day or more.**
  - Everything in (ii), plus `vale_rules.py`, which generates the YAML from the
    `style.md` rows, and a test that the generated files match the rows.
  - Vale installed and pinned in the cloud setup and on the laptop.
  - The three workarounds kept in the extractor.
  - A note line in `check_paper` when Vale is missing.
- **Route (iii), drop:** nothing to do. The audit's sentence-start item would then
  remain a manual scan.

### Files

| File | Contents |
|---|---|
| `.vale.ini`, `styles/AcademyTrial/*.yml` | the 12 rules; each cites its source lines |
| `tex2prose.py` | the extractor (`--notes` reads a home's `author.noteMacros`) |
| `measure.py` | both routes, findings and timings |
| `make_native.sh` | the text-scope copy of the rules for the native route |
| `regex_table.py` | the comparison without Vale |
| `sample.py`, `judgements.tsv` | the judged sample and its verdicts |
| `fixtures/positives.tex` | one positive example per rule |
| `run.sh` | runs all of it |

Not done:

- The rules were not run on Windows.
- No class B (terminology) rule was written, as the human ruled.
- Nothing was wired into `check_paper`.
- The output-line count of the long sentences was not built from the PDF.
