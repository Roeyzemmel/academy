export const meta = {
  name: 'academy-domain',
  description: 'One domain-pack change from a ticket: one librarian run (one change, a theorem entry pinned to a card or sent to unverified.md, a CHANGELOG line), the diff checked against the changelog line by script, a notation packet when other instances rely on what changed',
  whenToUse: '/expert:domain and every notation ticket routed to the Expert (also nested from the inbox), from the library home. args: {ticket: "T-NNNN", pack?: "<pack name>", home?: "<the library home>", root?: "<academy repo>"}',
  phases: [
    { title: 'Start', detail: 'the ticket; one change only' },
    { title: 'Edit', detail: 'one librarian run' },
    { title: 'Check', detail: 'the diff names only the changelog\'s files' },
    { title: 'Land', detail: 'the notation packet when needed, the ticket' },
  ],
}

// The order of /expert:domain in code (2026-10-31; docs/workflows.md): one change per ticket
// (a ticket asking for two is split: the first is taken and the thread says so), a brief
// built here, and a check the librarian's word cannot replace: `git diff --stat
// domains/<pack>` must list only the files the new CHANGELOG line names (plus CHANGELOG.md).
// Nothing is committed: the human commits the academy repo.

const A = args || {}

// ---- Models (docs/workflows.md, "Models"): the same block in every workflow. The skill
// that runs the workflow passes args.models, the JSON object `models.py launches` prints:
// the agents whose tier this workspace maps away from their file's model: line, and each
// such tier as "tier:<tier>". Every agent is launched through launch(): an agent the map
// names gets its workspace model; an agent with no academy file (general-purpose) is
// given a tier, never a model (launch(p, {agentType, tier: 'medium'})). Scripts name no
// model. Nested workflows get the same map (models: await modelsMap()).
// Given and not given differ (#83). Given (a JSON object, or its JSON text), the map stands,
// {} included: {} is what models.py launches prints when the workspace maps nothing away, so
// it means "no override". Not given (absent or null), the run's first launch() resolves it
// first: one general-purpose stage at tier base runs models.py launches, once per run.
// Anything else given, or a stage that returns no JSON object, throws, naming the command.
const TIER_MODELS = {}
const MODELS = { source: null, ready: null }   // source: 'args' | 'resolved'
const MODELS_PY = `${A.root ? String(A.root).replace(/[\\/]+$/, '') : '<academy repo>'}/academy/scripts/models.py launches`
const MODELS_CMD = `py ${MODELS_PY}`   // python3 where there is no py (the stage is told)
const MODELS_OUT = { type: 'object', properties: { output: { type: 'string', description: 'the command output, verbatim' } }, required: ['output'] }
const modelsRefused = why => new Error(`args.models ${why}: rerun with args.models = the JSON object \`${MODELS_CMD}\` prints` +
  ' ({} when it prints {}: no override)' + (A.root ? '' : '; <academy repo> is academy.root of the MCP tool workspace_get'))
const modelsRead = (v, loose) => {   // a JSON object (or its text) into TIER_MODELS; null when it is none
  if (typeof v === 'string') {
    // loose: the stage's output may sit in a code fence, nothing else: a paraphrase or a map
    // inside prose is refused, never guessed (review of abf478f)
    const t = loose ? v.trim().replace(/^```(?:json)?\s*/, '').replace(/\s*```$/, '') : v
    try { v = JSON.parse(t) } catch (e) { return null }
  }
  if (!v || typeof v !== 'object' || Array.isArray(v)) return null
  for (const k of Object.keys(v)) if (typeof v[k] === 'string') TIER_MODELS[k] = v[k]
  return TIER_MODELS
}
if (A.models !== undefined && A.models !== null) {
  if (!modelsRead(A.models, false)) throw modelsRefused(`is no JSON object (${String(JSON.stringify(A.models)).slice(0, 80)})`)
  MODELS.source = 'args'
}
const modelsMap = () => MODELS.ready || (MODELS.ready = (async () => {
  if (MODELS.source) return TIER_MODELS
  const r = await launchOnce(`WORKFLOW STAGE models. Run \`${MODELS_CMD}\` once (\`python3 ${MODELS_PY}\` where there is no py)` +
    (A.root ? '' : ' (<academy repo> is academy.root of the MCP tool workspace_get)') +
    '. Fix nothing, whatever it prints: return its whole output verbatim.',
  { label: 'models', agentType: 'general-purpose', tier: 'base', schema: MODELS_OUT, effort: 'low' })
  if (r === null) {     // a usage limit at the start: the run stops as on three null launches (#115), it does not throw
    LAUNCH_LIMIT.nulls = 3
    LAUNCH_LIMIT.stopped = true
    MODELS.ready = null
    return null
  }
  const w = String((r && r.output) || '').trim()
  if (!modelsRead(w, true)) throw modelsRefused('was not given, and the models stage ' + (r ? `printed no JSON object (${JSON.stringify(w.slice(0, 160))})` : 'returned nothing'))
  MODELS.source = 'resolved'
  return TIER_MODELS
})())
const TIER_DEFAULTS = { base: 'haiku', medium: 'sonnet', large: 'opus', max: 'opus' }
// Three launches in a row that return nothing (a usage limit: every launch fails until the
// reset, #115; two can be one lost run and its fallback, whose record still runs) stop the run: launch() then launches nothing and returns null at once, so
// each caller's "returned nothing" path ends it; LAUNCH_LIMIT.stopped tells the result.
const LAUNCH_LIMIT = { nulls: 0, stopped: false }
const launch = async (prompt, opts) => {
  // record: true is the stage that writes down what came back: tried even after a stop
  // (litwatch's record after three lost scouts of a fan-out; review of aeba1f4)
  const rec = !!(opts && opts.record)
  if (rec) { opts = Object.assign({}, opts); delete opts.record }
  if (LAUNCH_LIMIT.stopped && !rec) return null
  if (!MODELS.source && !(await modelsMap())) return null   // the lookup returned nothing: stopped
  const r = await launchOnce(prompt, opts)
  if (r === null) { if (++LAUNCH_LIMIT.nulls >= 3) LAUNCH_LIMIT.stopped = true } else LAUNCH_LIMIT.nulls = 0
  return r
}
const launchOnce = (prompt, opts) => {
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k)
  const mapped = k => has(TIER_MODELS, k) && typeof TIER_MODELS[k] === 'string' && TIER_MODELS[k] ? TIER_MODELS[k] : null
  const t = opts && opts.agentType
  const m = t ? mapped(t) : null
  if (opts && has(opts, 'tier')) {
    if (!has(TIER_DEFAULTS, opts.tier)) throw new Error('launch: unknown tier ' + JSON.stringify(opts.tier))
    const o = Object.assign({}, opts, { model: m || mapped('tier:' + opts.tier) || TIER_DEFAULTS[opts.tier] })
    delete o.tier
    return agent(prompt, o)
  }
  if (opts && opts.exactModel) {   // the max-tier block's resolved model (or its fallback): it stands
    const o = Object.assign({}, opts, { model: opts.exactModel })
    delete o.exactModel
    return agent(prompt, o)
  }
  return agent(prompt, m ? Object.assign({}, opts, { model: m }) : opts)
}
// ---- end Models
if (!A.ticket) throw new Error('args.ticket is required: a pack change is always a ticket (confirm a one-line change with the human as a ticket first)')
const CLERK = 'academy:inbox-clerk'
const ROOT = A.root ? A.root.replace(/[\\/]+$/, '') : null
const AR = ROOT || '<academy repo>'
const LIB = 'expert:librarian'
const T = A.ticket
const clerk = (stage, lines, schema, label, phase) => launch(`WORKFLOW STAGE ${stage} of the academy-domain workflow.\n` + lines.filter(Boolean).join('\n'),
  { label: label || stage, phase, agentType: CLERK, schema, effort: 'low' })

const START = { type: 'object', properties: { ok: { type: 'boolean' }, detail: { type: 'string' }, pack: { type: 'string' },
  changes: { type: 'array', items: { type: 'string' }, description: 'the changes the ask requests, one line each (two unrelated ones are two entries)' },
  acted_as: { type: 'string' }, academy_root: { type: 'string' }, diff_before: { type: 'array', items: { type: 'string' }, description: 'git diff --name-only domains/<pack> before the edit' } },
  required: ['ok', 'pack', 'changes', 'acted_as', 'academy_root', 'diff_before'] }
const EDITED = { type: 'object', properties: { files: { type: 'array', items: { type: 'string' }, description: 'pack files changed, relative to the pack' },
  changelog: { type: 'string', description: 'the CHANGELOG.md line appended' }, card: { type: 'string', description: 'a card written for a theorem entry, or empty' },
  unverified: { type: 'boolean', description: 'an entry that could not be pinned went to theorems/unverified.md' },
  shared: { type: 'boolean', description: 'the change alters a symbol or a statement other instances rely on' },
  clash: { type: 'string', description: 'a project decision it could clash with, or empty' },
  already_present: { type: 'boolean', description: 'the change was already in the pack (an earlier run made it): nothing edited and no CHANGELOG line appended' },
  where: { type: 'string', description: 'when already present: the file and the row or entry that already carries it' } },
  required: ['files', 'changelog', 'card', 'unverified', 'shared', 'clash', 'already_present', 'where'] }
const DIFF = { type: 'object', properties: { changed: { type: 'array', items: { type: 'string' }, description: 'git diff --name-only domains/<pack>, relative to the pack' },
  changelog_last: { type: 'string', description: 'the last line of the pack\'s CHANGELOG.md' },
  logged_before: { type: 'array', items: { type: 'string' }, description: 'the lines of the COMMITTED CHANGELOG.md (git show HEAD:...) that name the ticket' } }, required: ['changed', 'changelog_last'] }
const PACKET = { type: 'object', properties: { packet: { type: 'string' }, error: { type: 'string' } }, required: ['packet', 'error'] }
// #124: the clerk stages ask for detail (and stop_reason) and never require them (a clerk that left one
// out lost its run); a missing one reads 'no reason given'
const MOVE = { type: 'object', properties: { ok: { type: 'boolean' }, status: { type: 'string' }, detail: { type: 'string' } }, required: ['ok', 'status'] }

// ---- Ship (docs/workflows.md, "Shipping is a step of the workflow"): the same block in every
// workflow that writes. Standalone only (a nested run's parent ships), run once, never retried. A
// finished ticket gets the inbox's own scoped checkpoint (inbox.py --check, which honours
// "shipCheckpoint": false); anything else is not-run, with the command for the session.
const SHIP = { type: 'object', properties: { status: { type: 'string', enum: ['pushed', 'nothing', 'refused', 'not-run'] }, detail: { type: 'string' },
  branches: { type: 'array', items: { type: 'string' } }, output: { type: 'string', description: 'the whole output, stdout and stderr, verbatim' } },
  required: ['status', 'output'] }     // detail and branches: asked, defaulted below (#124: no free-text field required)
async function ship(s) {   // {role, ticket, done, instance, topic, only, agentType, phase, notes}
  // #136 item 4: without a ticket the run ships its slug's branch through inbox.py --ship-slug,
  // under --check's guards and scope (never a direct ship.py checkpoint, which bypasses them)
  const slug = String(s.topic).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
  const id = s.ticket || slug
  const inbox = `py ${AR}/${s.role}/scripts/inbox.py${s.instance ? ' --instance ' + s.instance : ''}`
  const check = s.ticket ? `${inbox} --check ${s.ticket}` : `${inbox} --ship-slug ${slug}`
  if (s.ticket && !s.done) return { status: 'not-run', detail: `${s.ticket} is not finished: its checkpoint runs once it is (as in the inbox)`, command: check }
  const r = await launch(`WORKFLOW STAGE ship. Run \`${check} 2>&1\` once, from the home` + (ROOT ? '' : ' (<academy repo> is academy.root of the MCP tool workspace_get)') +
    '. Never run it again and fix nothing, whatever it prints: return its whole output verbatim.', { label: 'ship', phase: s.phase, agentType: s.agentType, schema: SHIP, effort: 'low' })
  const lines = String(r ? r.output : '').split(/\r?\n/)
  const m = lines.map(l => new RegExp('^' + id + ': (\\S+) \\(').exec(l)).find(Boolean)
  const rows = lines.map(l => /^(\S+) (\S+) @ \S+ \(\d+ files\) (.*)$/.exec(l)).filter(Boolean)
  const bad = lines.find(l => /REFUSED|PUSH FAILED|checkpoint incomplete|checkpoint for \S+ (exited [1-9]|timed out|could not start|failed)/.test(l))
  const skipped = lines.find(l => /checkpoint not run/.test(l))
  const branches = rows.filter(x => /^pushed/.test(x[3])).map(x => x[1] + ' ' + x[2])
  const res = !r ? { status: 'not-run', detail: 'the ship stage returned nothing' }
    : m && !/^(delivered|rejected|partial)$/.test(m[1]) ? { status: 'not-run', detail: `${id} is ${m[1]}: no checkpoint for an unfinished ticket` }
    : bad ? { status: 'refused', detail: bad.trim() }
    : skipped ? { status: 'not-run', detail: skipped.trim() }
    : branches.length ? { status: 'pushed', detail: `pushed ${branches.join(', ')}`, branches }
    : rows.length ? { status: 'nothing', detail: 'nothing to commit or push' }
    : m ? { status: 'not-run', detail: 'no checkpoint ran ("shipCheckpoint": false, another board, or no ship script)' }
    : { status: r.status || 'not-run', detail: r.detail || 'no detail given' }
  if (!/^(pushed|nothing)$/.test(res.status)) res.command = check
  if (res.status === 'refused' && s.notes) s.notes.push(`the ship stage was refused (${res.detail}); fix the cause, then run \`${check}\` once by hand`)
  return res
}

const out = { ticket: T, notes: [], anomalies: [] }

// ---- Start ------------------------------------------------------------------------------
phase('Start')
const s = await clerk('start', [`ticket: ${T}`,
  'Move it to in-progress acting as its receiver (open -> accepted -> in-progress; leave it if in progress). Return the pack it names' +
  (A.pack ? ` (given: ${A.pack})` : '') + ', the changes it asks for (one line each; two unrelated changes are two entries), the instance you acted as, ' +
  'the academy repo root (the folder holding domains/), and git -C <academy> diff --name-only domains/<pack> as it is now.'], START, 'start', 'Start')
if (!s || !s.ok) return Object.assign(out, { outcome: 'not-started', reason: s ? s.detail || 'no reason given' : 'the start stage returned nothing' })
const pack = A.pack || s.pack
if (!pack || !s.changes.length) return Object.assign(out, { outcome: 'not-started', reason: 'the ticket names no pack or no change' })
if (s.changes.length > 1) {
  out.notes.push(`the ticket asks for ${s.changes.length} changes: the first is taken, the rest wait for a ticket of their own`)
  await clerk('move', [`ticket: ${T}`, `act as: ${s.acted_as}`, `note: append to the thread "split: this run takes only the first change (${s.changes[0].replace(/"/g, "'").slice(0, 120)}); the others need a ticket of their own"`], MOVE, 'split note', 'Start')
}
if ((s.diff_before || []).length) out.notes.push('the pack already had uncommitted changes before this run: ' + s.diff_before.join(', '))

// ---- Edit ---------------------------------------------------------------------------------
phase('Edit')
const e = await launch(`Edit the ${pack} domain pack for ${T}: ${s.changes[0]}. ${A.home ? `Your library home is ${A.home}: a card goes there (\`py ${AR}/expert/scripts/cards.py\`, --home "${A.home}" after its subcommand). ` : ''}Read the current file with domain_get first. A theorem entry carries its real ` +
  'hypotheses and a pinpoint that has a card (write the card first if it has none; an entry you cannot pin goes to theorems/unverified.md). Change one thing, ' +
  `keep the file's structure, and append "- <date> ${T}: <one line naming the file(s) changed>" to CHANGELOG.md. If the pack already carries the change (an earlier run of ${T} made it), ` +
  'edit nothing and append no line: say already_present with where it is (#118: a second line for a row already there blocked the ticket). Say whether the change alters a symbol or a ' +
  'statement other instances rely on, and any project decision it could clash with. Commit nothing.',
  { label: 'librarian', phase: 'Edit', agentType: LIB, schema: EDITED })
if (e === null) return Object.assign(out, { outcome: 'lost', reason: 'the librarian run returned nothing (a limit?): nothing further launched' })
Object.assign(out, { pack, files: e.files, changelog: e.changelog, card: e.card || null })
if (e.unverified) out.notes.push('the entry could not be pinned to a card: it went to theorems/unverified.md')

// ---- Check: the diff, not the word ---------------------------------------------------------
phase('Check')
const d = await clerk('diff', [`Return git -C ${s.academy_root} diff --name-only -- domains/${pack} (paths relative to domains/${pack}/, untracked new files included via git status --porcelain) and the last line of domains/${pack}/CHANGELOG.md, and in logged_before the lines of the committed CHANGELOG.md (git show HEAD:domains/${pack}/CHANGELOG.md) that name ${T}. Change nothing.`],
  DIFF, 'diff', 'Check')
const before = new Set((s.diff_before || []).map(x => x.replace(new RegExp('^domains/' + pack + '/'), '')))
const changed = (d ? d.changed : []).map(x => x.replace(new RegExp('^domains/' + pack + '/'), '')).filter(x => !before.has(x))
const named = new Set(['CHANGELOG.md'].concat(e.files || []))
const extra = changed.filter(x => !named.has(x))
if (!d) out.anomalies.push('the diff stage returned nothing')
else if (e.already_present) {
  // #118: nothing to change is delivered as such; a line or edit made anyway is the anomaly
  out.already_present = e.where || true
  // the librarian's word is not enough (review of 1d7dcf6): it names where, and an earlier run
  // of this ticket logged it
  if (!String(e.where || '').trim()) out.anomalies.push('the change was reported already present without saying where')
  if (!(d.logged_before || []).length) out.anomalies.push(`the change was reported already present, but the committed CHANGELOG has no line naming ${T}`)
  if (changed.length) out.anomalies.push(`the change was reported already present (${e.where || 'no place named'}), yet the run changed ${changed.join(', ')}`)
} else {
  if (!changed.includes('CHANGELOG.md')) out.anomalies.push('CHANGELOG.md has no new line')
  if (!(d.changelog_last || '').includes(T)) out.anomalies.push(`the last CHANGELOG line does not name ${T}`)
  if (extra.length) out.anomalies.push('files changed that the change does not name: ' + extra.join(', '))
  if (!changed.some(x => x !== 'CHANGELOG.md')) out.anomalies.push('no pack file besides CHANGELOG.md changed')
}
out.changed = changed

// ---- Land -----------------------------------------------------------------------------------
phase('Land')
if (e.shared && !out.already_present) {     // an earlier run announced it already
  const p = await launch(`File a notation packet for ${T} (packets_create kind notation, ticket ${T}): the ${pack} pack changed (${e.changelog}); it alters a symbol or a ` +
    'statement other instances rely on.' + (e.clash ? ` It could clash with a project decision (${e.clash}): put that to the human as one decision with a recommendation.` : ' ## Decisions needed: None.') +
    ' Return the packet id.', { label: 'packet', phase: 'Land', agentType: LIB, schema: PACKET, effort: 'low' })
  out.packet = p && p.packet ? p.packet : null
  if (!out.packet) out.notes.push('the notation packet was not filed: ' + (p ? p.error : 'no answer'))
}
const result = (out.already_present && !out.anomalies.length
  ? `${pack}: already present (${e.where || 'an earlier run'}); no change, no CHANGELOG line`
  : `${pack}: ${(e.files || []).join(', ')}; ${e.changelog}`) + (out.packet ? `; packet ${out.packet}` : '') + (out.anomalies.length ? '; CHECK: ' + out.anomalies.join('; ') : '')
const m = await clerk('move', [`ticket: ${T}`, `act as: ${s.acted_as}`,
  out.anomalies.length
    ? `block-human: blocked, waiting_on [human], reason "the pack diff does not match the change: ${out.anomalies.join('; ').replace(/"/g, "'").slice(0, 200)}"`
    : `deliver: deliver: true with result "${result.replace(/"/g, "'").slice(0, 240)}"` + (out.packet ? ` and fields.packets [${out.packet}]` : '')], MOVE, 'close', 'Land')
out.ticket_status = m ? m.status : 'unknown'
out.outcome = out.anomalies.length ? 'blocked-on-check' : out.already_present ? 'already-present' : 'edited'
// the pack itself is in the academy repo, outside the checkpoint's scope: the human commits it
if (!A.nested) out.ship = await ship({ role: 'expert', ticket: T, done: !out.anomalies.length && /^(delivered|closed)$/.test(out.ticket_status), instance: s.acted_as,
  topic: T, only: 'library board', agentType: CLERK, phase: 'Land', notes: out.notes })
return out
