# The style pattern table

The mechanical part of the style guide's rules on voice, connectives and sentence starts
(`academy/references/writing-style.md`, rules 7, 9 and 11), as patterns over the paper's
prose. `check_paper.py` reads this table (`scripts/style_patterns.py`) and runs it over the
prose of every section file (`scripts/tex2prose.py`: math is the token `MATHX<n>`, an
`\item` or a statement starts a sentence, margin notes are dropped). Issue #141; the trial
that chose the rules is `docs/style-table-trial.md`.

**Every finding is a warning, never blocking** (rule W6): it is reported as
`file:line: style:<id>#<key>: [W6] "<the sentence's tex>" <message>`, enters the gate's
baseline like any warning (`commit_gate.py --write-baseline`), and neither `--strict` nor
the commit or build gate fails on it. A finding is reported, never fixed by a script. Only
the text of a **reviewed claim** is protected (the human's ruling of 2026-12-01): a
statement whose paper record, read through the registry engine under any of its labels, is
of kind `claim` with status `proved` or `proved-modulo`, or a `sketch` carrying a `verdict`
or `audit` evidence row from a review under the library (`.../reviews/...`) with verdict
CONFIRMED or PLAUSIBLE. A finding there says so (`statement text of <label>`) and is listed
for the human, since rewording it is a reword, not a style fix. A remark, a definition, a
question, an example, a conjecture and a claim with no such review are ordinary prose the
writer may rephrase. An unreadable registry or record counts as reviewed, and a NOTE on
stderr says so.

## The rows

Columns:

- **id**: the rule's name, as reported (`style:<id>`).
- **pattern**: a Python regular expression, in backticks. A `|` inside it is written `\|`
  (a literal pipe is `[|]`). Case-insensitive rules start with `(?i)`.
- **scope**: `sentence` or `paragraph`, the unit the pattern is run on.
- **test**: `start` (the pattern matches at the unit's start), `match` (anywhere) or
  `count>N` (more than N matches in one unit). One finding per rule and unit.
- **level**: `W` (a warning), or `off` in a paper's own row to switch a rule off.
- **source**: the guide's line, as `writing-style.md:<line> "<words on that line>"`; a test
  checks that the line says those words, so a citation that drifts fails.
- **message**: what to do.

| id | pattern | scope | test | level | source | message |
|---|---|---|---|---|---|---|
| SymbolStart | `[\s("\[]*(?:MATHX\d+\|[0-9])` | sentence | start | W | writing-style.md:616 "Never begin a sentence with a symbol" | Sentence begins with a symbol: begin it with a word (guide rule 17). |
| LongSentence | `\S+` | sentence | count>50 | W | writing-style.md:612 "short declarative sentences" | More than 50 words (a formula counts as one): split it (guide rule 17). |
| TwoInferences | `(?i)\b(?:hence\|thus\|therefore\|consequently\|whence)\b\|, so\b` | sentence | count>1 | W | writing-style.md:612 "one inference per sentence" | Two inferences in one sentence: split it (guide rule 17). |
| WeTense | `(?i)\b(?:we (?:will\|shall\|would\|are going to)\|we (?:have\|had) (?:seen\|shown\|proved\|proven\|defined\|introduced\|established\|used\|chosen\|fixed)\|we (?:saw\|showed\|proved\|defined\|introduced\|established\|chose\|fixed\|did\|had)\|let us\|let's)\b` | sentence | match | W | writing-style.md:612 "present tense" | Use "we" with the present tense (guide rule 17). |
| FutureTense | `(?i)\b(?:(?:it\|this\|these\|they\|which\|that\|there\|MATHX\d+\|Ref\|section\|lemma\|proof) (?:will\|shall)\|will (?:be\|now\|then\|also\|need\|use\|show\|give\|follow))\b` | sentence | match | W | writing-style.md:621 "consistent tense, person" | Write the present tense (guide rule 17). |
| ImpersonalVoice | `(?i)\b(?:one (?:can\|could\|may\|might\|has\|gets\|obtains\|checks\|sees\|verifies\|finds\|needs\|should\|must)\|it (?:can\|could\|may) (?:be\|easily be) (?:shown\|seen\|checked\|verified\|proved\|deduced)\|it is (?:easily )?(?:seen\|checked\|verified\|shown)\|the reader)\b` | sentence | match | W | writing-style.md:612 "\"We\", present tense" | Write it with "we" (guide rule 17). |
| OffListConnective | `(?i)\b(?:consequently\|accordingly\|whence\|thence\|thereby\|ergo\|as a consequence\|as a result)\b` | sentence | match | W | writing-style.md:614 "Connectives *hence, so, thus, therefore," | Use a listed connective: hence, so, thus, therefore, in particular, indeed (guide rule 17). |
| ItFollows | `(?i)\b(?:it follows\|this follows\|follows (?:easily\|immediately\|directly\|readily))\b` | sentence | match | W | writing-style.md:571 "never \"it follows\"" | Name the reason (by a reference, from a fact) or use "hence" (guide rules 16 and 17). |
| NoObviousReason | `(?i)\b(?:clearly\|obviously\|trivially\|evidently\|it is easy to see\|it is clear that\|it is obvious\|it is straightforward)\b` | sentence | match | W | writing-style.md:346 "No \"clearly\", \"obviously\", \"trivially\"" | Give the reason (a reference, a named routine) instead (guide rule 9). |
| JustifyByIndeed | `(?i)\b(?:this is because\|the reason is that\|the reason being\|to see this\|to see that\|this holds because\|this is so because\|this is true because\|in fact)\b` | sentence | match | W | writing-style.md:614 "Justify by \"Indeed, …\"" | A justification: write "Indeed, ..." (guide rule 17). |
| IndeedComma | `\bIndeed\s+[A-Za-z]` | sentence | match | W | writing-style.md:614 "Justify by \"Indeed, …\"" | Write "Indeed," with its comma (guide rule 17). |

Not in the table: the colon used as a justification ("X: (a reason)"), dropped at 47%
precision in the trial; telling a reason from an elaboration is a reader's judgement.

## A paper's own rows

A paper adds rows in its own `.claude/rules/style.md` (the paper's style file), under a
heading `## Style patterns`, as a table with the same seven columns in the same order. A
paper row with the id of a row here replaces it (another threshold, a narrower pattern);
level `off` switches the rule off for that paper. A paper row's source cites the line of
the paper's style file (or of the guide) it mechanises. A row that does not parse (a
regular expression that does not compile, an unknown scope, test or level) is skipped with
a `NOTE` on stderr; the other rows still run. The table here is the plugin's; a paper never
edits it.
