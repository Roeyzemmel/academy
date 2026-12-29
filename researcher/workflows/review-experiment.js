export const meta = {
  name: 'academy-review-experiment',
  description: 'Experiment review of one lab claim: experiment-reviewer A, B only when reviews.py decide says need-B, claim-keeper only on a clean clear; settle modes add the candidates plan and decision',
  whenToUse: 'Every review-experiment ticket, /researcher:review-experiment and /researcher:settle. args: {subject: "lab:<id>", home: "<the Researcher home the ticket is addressed to>", instance: "researcher@<x>", ticket? (settles home and instance when they are not given), report?: "P-NNNN", result?, mode?: "review"|"settle-audit"|"settle-review"|"settle-conclude", candidates?: <file>, verdicts?: [...], checklist?: <path>}',
  phases: [
    { title: 'Prepare', detail: 'take the ticket, where the pair stands' },
    { title: 'Review', detail: 'run A; run B only on need-B' },
    { title: 'Record', detail: 'claim-keeper, packet, settle plan or decision, the ticket' },
  ],
}

// The sequencing of /researcher:review-experiment and /researcher:settle, in code (the
// 2026-10-31 decision; docs/workflows.md). reviews.py decide is the table and the only
// thing the script branches on; the brief is reviews.py brief's text, built here byte
// for byte (a test pins it), so run B's brief carries nothing of A; a run that did not
// land is relaunched once; a lost run stops the pass; claim-keeper gets the decide
// grounds only on a clear without grounds problems; settle candidates are planned only
// after the audit cleared, and their tickets are returned for the main session to file
// (main is the liaison toward the Scientist and the Expert; the clerk files nothing).
// Runs are landed by the land_review hook, which fires for workflow agents.
// The home (#184, #174): a workspace has several Researchers, and the table read in another
// one's home says need-A whatever landed. So the pass decides in one home, args.home (else the
// home of the ticket's receiver, by script; else it does not start), every command carries it
// as --home, and every reading of the table says which home it read: another one is read once
// more, then the pass stops. A run is relaunched only after reviews.py landed found no new file
// of it in any Researcher home, and a run already landed in another home for this ticket stops
// the pass before a launch: the ticket is blocked on the human, naming the file and the move.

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
if (!A.subject || !/^[a-z][a-z0-9]*:\S+$/.test(A.subject)) {
  throw new Error('args.subject must be a namespaced lab claim id (lab:<id>), got ' + JSON.stringify(A.subject))
}
const MODE = ['review', 'settle-audit', 'settle-review', 'settle-conclude'].includes(A.mode) ? A.mode : 'review'
const LEAD = 'researcher:lead-researcher'   // a researcher -> scientist and researcher -> expert liaison
const TICKET = { type: 'object', properties: { found: { type: 'boolean' }, to: { type: 'string' }, kind: { type: 'string' }, status: { type: 'string' },
  refs: { type: 'array', items: { type: 'string' } } }, required: ['found', 'to', 'kind', 'status', 'refs'] }
const FILED1 = { type: 'object', properties: { ticket: { type: 'string' }, refusal: { type: 'string' } }, required: ['ticket', 'refusal'] }
// a ticket filed by the lead, then read back by the clerk: the right receiver role, kind and refs
async function fileChecked(label, ask, role, kind, mustRef) {
  const f = await launch(ask + actAs() + ' File exactly this one ticket (tickets_create) and return its id, or the refusal verbatim.',
    { label, phase: 'Record', agentType: LEAD, schema: FILED1, effort: 'low' })
  if (!f || !f.ticket) { notes.push(`${label}: not filed (${f ? f.refusal : 'no answer'})`); return null }
  const t = await clerk('get', [`tickets_get ${f.ticket} and return found, to, kind, status and refs.`], TICKET, `get ${f.ticket}`, 'Record')
  if (!t || !t.found || !new RegExp('^' + role + '@').test(t.to) || t.kind !== kind || !(t.refs || []).some(r => String(r).includes(mustRef)))
    notes.push(`ANOMALY: ${f.ticket} is not a ${kind} ticket to the ${role} naming ${mustRef}`)
  return f.ticket
}
if (MODE !== 'review' && !A.candidates) throw new Error('settle modes need args.candidates (the candidates file path)')
const CLERK = 'researcher:review-clerk'
const REVIEWER = 'researcher:experiment-reviewer'
const KEEPER = 'researcher:claim-keeper'
const CLEARED = ['cleared', 'cleared-modulo']

const DECIDE = {
  type: 'object',
  properties: {
    state: { type: 'string', description: 'reviews.py decide state, verbatim' },
    next: { type: 'string' },
    verdicts: { type: 'array', items: { type: 'string' } },
    proposed_status: { type: ['string', 'null'] },
    grounds: { type: ['object', 'null'], description: 'the grounds object, verbatim from decide --json' },
    grounds_problems: { type: 'array', items: { type: 'string' } },
    reasons: { type: 'array', items: { type: 'string' } },
    reproduction: { type: 'string', description: 'a reproduction request a landed run made (another profile), or empty' },
    home: { type: 'string', description: 'the home decide --json printed, verbatim: where it looked' },
    instance: { type: 'string', description: 'the instance decide --json printed' },
    listed_home: { type: 'string', description: 'the listed_home decide --json printed, verbatim (empty when it is)' },
    landed: { type: 'array', items: { type: 'string' }, description: 'the landed run ids decide --json printed, verbatim' },
    kept: { type: 'array', items: { type: 'string' }, description: 'the kept list decide --json printed, verbatim' },
    elsewhere: { type: 'array', description: 'the elsewhere list decide --json printed, verbatim ([] when it is empty)', items: { type: 'object', properties: {
      run: { type: 'string' }, path: { type: 'string' }, home: { type: 'string' }, instance: { type: ['string', 'null'] }, ticket: { type: 'string' }, move_to: { type: 'string' } },
      required: ['run', 'path', 'ticket', 'move_to'] } },
    uncounted: { type: 'array', items: { type: 'string' }, description: 'the uncounted list decide --json printed, verbatim' },
    commit_remarks: { type: 'array', items: { type: 'string' }, description: 'the commit_remarks list decide --json printed, verbatim' },
    unparsed: { type: 'array', items: { type: 'string' }, description: 'files under the audits folder\'s _unparsed/ landed today whose subject is this subject (a report the hook could not parse), each with its problems; else empty' },
  },
  required: ['state', 'next', 'verdicts', 'proposed_status', 'grounds', 'grounds_problems', 'reasons', 'reproduction', 'home', 'landed', 'kept', 'elsewhere'],
}
const LANDED = { type: 'object', properties: {
  home: { type: 'string', description: 'the home it printed, verbatim' },
  found: { type: 'array', description: 'the found list it printed, verbatim ([] when it is empty)', items: { type: 'object', properties: {
    path: { type: 'string' }, run_id: { type: 'string' }, home: { type: 'string' }, instance: { type: ['string', 'null'] }, verdict: { type: 'string' }, here: { type: 'boolean' }, ticket: { type: 'string' }, move_to: { type: 'string' } },
    required: ['path', 'here', 'ticket'] } },
  unparsed: { type: 'array', description: 'the unparsed list it printed, verbatim ([] when it is empty)', items: { type: 'object', properties: {
    path: { type: 'string' }, home: { type: 'string' }, instance: { type: ['string', 'null'] }, here: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } }, subject: { type: 'string', description: 'empty when the report named none' } },
    required: ['path', 'here', 'problems'] } } }, required: ['home', 'found', 'unparsed'] }
const WHERE = { type: 'object', properties: { home: { type: 'string', description: 'the home it printed, or empty when it printed an error' },
  instance: { type: 'string', description: 'the instance it printed, or empty' }, error: { type: 'string', description: 'its error line, or empty' } }, required: ['home', 'instance'] }
const PREP = {
  type: 'object',
  properties: {
    ok: { type: 'boolean' },
    stop_reason: { type: 'string' },
    report: { type: 'string', description: 'the report packet id, or empty' },
    result: { type: 'string', description: 'the result file, or empty' },
    has_candidates: { type: 'boolean', description: 'the report lists candidate counterexamples' },
    decide: DECIDE,
    ticket_to: { type: 'string', description: 'the instance the ticket is addressed to (its to field), or empty without a ticket' },
    unparsed_before: { type: 'array', items: { type: 'string' }, description: 'the file names under the audits folder\'s _unparsed/ whose subject is this subject, as they are now (before any run of this pass)' },
  },
  required: ['ok', 'report', 'result', 'has_candidates', 'decide'],
}
const PLAN = {
  type: 'object',
  properties: {
    audit: { type: 'string' },
    file_now: { type: 'array', items: { type: 'object', properties: { name: { type: 'string' }, rank: { type: 'number' }, ref: { type: 'string' }, detail: { type: 'string' } }, required: ['name', 'ref'] } },
    waiting: { type: 'array', items: { type: 'string' } },
    deferred: { type: 'array', items: { type: 'string' } },
    notes: { type: 'array', items: { type: 'string' } },
  },
  required: ['audit', 'file_now', 'waiting', 'deferred', 'notes'],
}
const SETTLED = {
  type: 'object',
  properties: {
    recordable: { type: 'array', items: { type: 'string' } },
    rows: { type: 'array', items: { type: 'object' } },
    record: { type: 'string', description: 'the decision record written by settle.py record' },
    note: { type: 'string' },
  },
  required: ['recordable', 'rows', 'record', 'note'],
}
// #124 follow-up 2: the clerk stages ask for their free text (PREP.stop_reason, a candidate's detail,
// DONE.detail) and never require it (a clerk that left one out lost its run); a missing reason reads
// 'no reason given'. The packet id was read from DONE.detail: it is PACKET.packet now, a real answer.
const DONE = { type: 'object', properties: { ok: { type: 'boolean' }, detail: { type: 'string' } }, required: ['ok'] }
const PACKET = { type: 'object', properties: { ok: { type: 'boolean' }, packet: { type: 'string', description: 'the packet id P-NNNN, or empty' }, detail: { type: 'string' } }, required: ['ok', 'packet'] }

const ROOT = A.root ? A.root.replace(/[\\/]+$/, '') : null
const AR = ROOT || '<academy repo>'
const slashes = p => String(p || '').trim().replace(/\\/g, '/').replace(/\/+$/, '')
const absolute = p => /^([a-z]:)?\//i.test(p)
const tidy = p => {                  // as Python's abspath writes it: no '.', '..' or doubled slash
  const q = slashes(p), root = (/^\/\/(?!\/)|^([a-z]:)?\//i.exec(q) || [''])[0], parts = []   // '//': a UNC path
  for (const x of q.slice(root.length).split('/')) {
    if (!x || x === '.') continue
    if (x !== '..') parts.push(x)
    else if (parts.length && parts[parts.length - 1] !== '..') parts.pop()
    else if (!root) parts.push(x)
  }
  return root + parts.join('/')
}
// the one home this pass reads and writes, absolute; settled before any stage that needs it
const folded = p => absolute(HOME) && HOME[0] !== '/' ? p.toLowerCase() : p   // Windows paths compare without case
const GIVEN = tidy(A.home)
let HOME = absolute(GIVEN) ? GIVEN : ''
let INSTANCE = String(A.instance || '').trim()
const reviewsPy = () => `py ${AR}/researcher/scripts/reviews.py --home "${HOME}"`
const settlePy = () => `py ${AR}/researcher/scripts/settle.py --home "${HOME}"`
const actAs = () => INSTANCE ? ` You act for ${INSTANCE} (home ${HOME}): give it as instance on every board and claims call.` : ` The Researcher home is ${HOME}.`
const scripts = () => (HOME ? `Home: ${HOME}.` + (INSTANCE ? ` Instance: ${INSTANCE} (give it as instance on every board call).` : '') + '\n' +
  `Scripts: reviews.py is \`${reviewsPy()}\`, settle.py is \`${settlePy()}\` (python3 where there is no py). ` +
  'Run each command with that --home, as written, wherever you are: never from or for another Researcher home' : 'python3 where there is no py') +
  (ROOT ? '.\n' : '; <academy repo> is academy.root of the MCP tool workspace_get (academy.scripts.researcher is the scripts folder).\n')
const STAGE = (name, lines) =>
  `WORKFLOW STAGE ${name} of the academy-review-experiment workflow. Subject: ${A.subject}.\n` + scripts() +
  lines.filter(Boolean).join('\n')
const clerk = (name, lines, schema, a, b) =>   // (name, lines, schema, phase) or (name, lines, schema, label, phase)
  launch(STAGE(name, lines), { label: b ? a : name, phase: b || a, agentType: CLERK, schema, effort: 'low' })

// reviews.py brief, byte for byte (tests/test_review_experiment_workflow.py pins it)
function brief(run, result, ticket, report) {
  const lines = [
    `Review one computed result. You are run ${run} of an experiment-review pair; another ` +
    `run may exist, and you must not look for it or account for it.`,
    `Subject: ${A.subject}.`,
  ]
  if (result) lines.push(`Result: ${result}.`)
  if (report) lines.push(`Experiment report packet: ${report} (read it with packets_get).`)
  if (ticket) lines.push(`Ticket: ${ticket}.`)
  lines.push(`Follow your agent definition and the checklist ` +
    `skills/review-experiment/checklist.md. End with the '## Review record' ` +
    `block, Run: ${run}.`)
  return lines.join('\n')
}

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

// ---- Max-tier model (docs/config.md, "How the map takes effect"; T-1682): the same block in every
// workflow that launches a max-tier agent (the prover and the graders). The launch value is the
// Models block's map entry for "<plugin:agent>" (args.models, or the map that block resolved once
// for the run when none was given, #83; nested runs get it); an agent the map leaves out runs on its
// file's model:, which is then the workspace's. A value that is no Agent-tool alias is resolved by
// one clerk stage running models.py agent; one still unusable launches on the agent file's
// model:. The retry (2026-12-26): a run that returns nothing is relaunched once on FALLBACK_MODEL
// only when it ran on RETRY_FROM and hit that model's usage limit, as Claude Code recorded both:
// a launch gives no reason, so one clerk stage runs lost_run.py, which reads them from the lost
// run's transcript. Any other cause, or none on record, is noted and not relaunched. The fallback
// is noted (MODEL_FALLBACKS, for the record and the ticket).
const MODEL_ALIAS = /^(haiku|sonnet|opus|fable)$/
const RETRY_FROM = 'fable'
const FALLBACK_MODEL = 'opus'
const MODEL_OUT = { type: 'object', properties: { output: { type: 'string', description: 'the command output, verbatim' } }, required: ['output'] }
const LAUNCH_MODELS = {}
const MODEL_FALLBACKS = []
async function launchModel(name, s) {   // s: {agentType (a clerk with a shell), phase, notes}
  if (Object.prototype.hasOwnProperty.call(LAUNCH_MODELS, name)) return LAUNCH_MODELS[name]
  const map = await modelsMap()   // given, or resolved once for the run: never a stand-in {}
  const given = Object.prototype.hasOwnProperty.call(map, name) ? map[name] : undefined
  let m = null
  if (MODEL_ALIAS.test(String(given || ''))) m = given
  else if (!given) m = null   // the map leaves it out: its file's model is the workspace's
  else {
    if (given) s.notes.push(`args.models gave ${JSON.stringify(given)} for ${name}, which is no launch alias: resolved here`)
    const r = await launch(`WORKFLOW STAGE model. Run \`py ${AR}/academy/scripts/models.py agent ${name} --launch\` once, from the home` +
      (ROOT ? '' : ' (<academy repo> is academy.root of the MCP tool workspace_get)') +
      '. Fix nothing, whatever it prints: return its whole output verbatim.', { label: 'model ' + name, phase: s.phase, agentType: s.agentType, schema: MODEL_OUT, effort: 'low' })
    const w = String(r ? r.output : '').trim()
    if (MODEL_ALIAS.test(w)) m = w
    else s.notes.push(`the launch model of ${name} was not resolved (${r ? JSON.stringify(w.slice(0, 160)) : 'the model stage returned nothing'}): it runs on its agent file's model`)
  }
  LAUNCH_MODELS[name] = m
  return m
}
// lost_run.py is called in the main checkout, also by a pinned run (#187): it reads the session's records,
// not the pinned code, and a workspace's permission rule names that one path
const LOST_RUN_PY = `${AR.replace(/[\\/]\.worktrees[\\/]run-[0-9a-f]{12}$/, '')}/academy/scripts/lost_run.py`
let lostAsked = 0
function lostToken(prompt, label) {   // names this question on its command line: this run's args and prompt, hashed (a workflow has no random number)
  const t = JSON.stringify([A, prompt, label, ++lostAsked])
  let a = 0x811c9dc5, b = 0x1000193
  for (let i = 0; i < t.length; i++) { a = Math.imul(a ^ t.charCodeAt(i), 0x01000193) >>> 0; b = Math.imul(b ^ a ^ i, 0x5bd1e995) >>> 0 }
  return a.toString(16).padStart(8, '0') + b.toString(16).padStart(8, '0')
}
async function lostCause(prompt, opts, s) {   // {verdict: usage-limit | other | unknown, model, cause} of a run that returned nothing
  const r = await launch(`WORKFLOW STAGE lost-run. Run \`py ${LOST_RUN_PY} --label "${opts.label.replace(/["$\`\\]/g, '')}" --agent ${opts.agentType} --token ${lostToken(prompt, opts.label)}\` once` +
    ' (python3 where there is no py' + (ROOT ? '' : '; <academy repo> is academy.root of the MCP tool workspace_get') +
    '). Fix nothing, whatever it prints: return its whole output verbatim.', { label: 'cause of ' + opts.label, phase: s.phase, agentType: s.agentType, schema: MODEL_OUT, effort: 'low' })
  const w = String(r ? r.output : '').trim().replace(/^```(?:json)?\s*/, '').replace(/\s*```$/, '')
  let v = null
  try { v = JSON.parse(w) } catch (e) { v = null }
  if (v && (v.verdict === 'usage-limit' || v.verdict === 'other' || v.verdict === 'unknown')) return v
  return { verdict: 'unknown', model: null, cause: r ? `the cause stage printed no verdict (${JSON.stringify(w.slice(0, 160))})` : 'the cause stage returned nothing' }
}
async function launchMax(prompt, opts, s) {   // launch(prompt, opts) on the launch model of opts.agentType
  const model = await launchModel(opts.agentType, s)
  const r = await launch(prompt, model ? Object.assign({}, opts, { exactModel: model }) : opts)
  if (r !== null || (model && model !== RETRY_FROM)) return r
  const c = await lostCause(prompt, opts, s)   // model null: the agent file's, which only the record names
  if (c.verdict !== 'usage-limit' || c.model !== RETRY_FROM) {
    s.notes.push(`${opts.label}: the ${c.model || model || 'max-tier'} run returned nothing (${c.verdict}: ${c.cause || 'no cause given'}); not relaunched`)
    return null
  }
  MODEL_FALLBACKS.push(`${opts.label}: ${RETRY_FROM} -> ${FALLBACK_MODEL}`)
  s.notes.push(`${opts.label}: the ${RETRY_FROM} run hit its usage limit (${c.cause}); relaunched once on ${FALLBACK_MODEL} (a fallback-model run)`)
  // the lost run may have done part of its work: a stage that files or writes is not idempotent
  return launch('A previous run of this stage was cut off: check what it already did (files written, tickets filed) before doing it again.\n' + prompt,
    Object.assign({}, opts, { label: `${opts.label} (${FALLBACK_MODEL} fallback)`, exactModel: FALLBACK_MODEL }))
}
const fallbackLine = () => MODEL_FALLBACKS.length ? `; model fallback: ${MODEL_FALLBACKS.join(', ')}` : ''

const notes = []
const out = { subject: A.subject, mode: MODE, notes, runs: [], to_file: [], launch_models: LAUNCH_MODELS, model_fallbacks: MODEL_FALLBACKS }

// ---- Home -----------------------------------------------------------------------
// given, else the home of the instance the ticket (or args.instance) names; never a guess
phase('Prepare')
if (!HOME) {
  const from = (A.ticket ? ` --ticket ${A.ticket}` : '') + (INSTANCE ? ` --instance ${INSTANCE}` : '')
  // a relative home says nothing to a clerk that may sit anywhere: the ticket settles it
  const why = (GIVEN ? `args.home ${A.home} is not absolute` : 'no args.home') + ': give the Researcher home the ticket is addressed to (home and instance)'
  const w = from ? await clerk('home', [`Run \`py ${AR}/researcher/scripts/reviews.py home${from}\` once and return the home and the instance it prints; ` +
    'an error: both empty, and its line in error. Look for no home yourself.'], WHERE, 'Prepare') : null
  if (!w || !slashes(w.home)) {
    const reason = !from ? why + '; there is no ticket or instance to read it from' : `${why}; ${w ? w.error || 'no reason given' : 'the home stage returned nothing'}`
    log('not started: ' + reason)
    return Object.assign(out, { outcome: 'not-started', reason })
  }
  HOME = tidy(w.home)
  const tail = GIVEN.split('/').filter(x => x && x !== '..' && x !== '~').join('/')
  if (tail && !`/${folded(HOME)}`.endsWith('/' + folded(tail)))
    return Object.assign(out, { outcome: 'not-started', reason: `args.home ${A.home} is not absolute, and is not the home of ${w.instance} (${HOME})` })
  INSTANCE = INSTANCE || w.instance
}
Object.assign(out, { home: HOME, instance: INSTANCE })

// ---- The table, read in HOME ----------------------------------------------------------
const sameHome = x => !!(x && x.home) && folded(tidy(x.home)) === folded(HOME)
const DECIDE_CMD = () => `\`${reviewsPy()} decide ${A.subject} --json\``
const unread = x => `the table was read in ${(x && x.home) || 'a home it did not name'}, not in ${HOME}`
// null: a lost stage; a reading of another home is asked for once more, then returned as it is
async function readTable(extra, label) {
  const lines = [`Run ${DECIDE_CMD()} and return it parsed, home and landed included.`, extra, 'Write nothing.']
  const r = await clerk('decide', lines, DECIDE, label || 'decide', 'Review')
  if (!r || sameHome(r)) return r
  notes.push(`${unread(r)}: read once more`)
  return clerk('decide', [`A first reading said its home was ${r.home || '(none)'}; the home is ${HOME}.`].concat(lines), DECIDE, 'decide (again)', 'Review')
}

// ---- Prepare -----------------------------------------------------------------
const LATER = MODE === 'settle-conclude' || MODE === 'settle-review'   // the audit is already done
const prep = await clerk(LATER ? 'decide' : 'prepare', [
  A.ticket ? `ticket: ${A.ticket}` : 'ticket: none',
  A.report ? `report: ${A.report}` : '',
  A.ticket ? `Return in ticket_to the instance ${A.ticket} is addressed to (tickets_get).` + (INSTANCE ? ` If that is not ${INSTANCE}, move nothing: ok false, saying so.` : '') : '',
  LATER
    ? `Return ${DECIDE_CMD()} parsed, as prepare would (ok true, has_candidates true).`
    : `Take the ticket (open -> accepted -> in-progress), find the report packet and the result, say whether the report lists candidate counterexamples, list in unparsed_before the files under the audits folder\'s _unparsed/ whose subject is this subject, and return ${DECIDE_CMD()} parsed.`,
], PREP, 'Prepare')
if (!prep || !prep.ok) {
  log('not started: ' + (prep ? prep.stop_reason || 'no reason given' : 'prepare returned nothing'))
  return Object.assign(out, { outcome: 'not-started', reason: prep ? prep.stop_reason || 'no reason given' : 'prepare lost' })
}
INSTANCE = INSTANCE || (sameHome(prep.decide) && prep.decide.instance) || ''
out.instance = INSTANCE
if (A.ticket && prep.ticket_to && INSTANCE && prep.ticket_to !== INSTANCE)
  return Object.assign(out, { outcome: 'not-started', reason: `${A.ticket} is addressed to ${prep.ticket_to}, and this pass was given the home of ${INSTANCE} (${HOME})` })
if (MODE === 'review' && prep.has_candidates) {
  notes.push('the report lists candidate counterexamples: run this workflow in settle-audit mode instead (/researcher:settle)')
  return Object.assign(out, { outcome: 'needs-settle' })
}
const report = A.report || prep.report || ''
const result = A.result || prep.result || ''
let d = prep.decide
if (!sameHome(d)) {
  notes.push(`${unread(d)}: read once more`)
  d = await readTable('')
  if (!sameHome(d)) return Object.assign(out, { outcome: 'not-started', reason: d ? unread(d) : 'the decide stage returned nothing' })
}

// a run of THIS review in another home: its ticket, or no ticket and this instance's own second
// checkout. Another ticket's is another Researcher's review of the same subject: noted only.
const ours = f => f.ticket ? f.ticket === A.ticket : !!f.instance && f.instance === INSTANCE
const others = (d.elsewhere || []).filter(f => !ours(f))
if (others.length) notes.push(`runs of ${A.subject} landed for another review, not read here: ${others.map(f => f.path).join(', ')}`)
// The pass stops, and the ticket waits on the human: left in-progress, the next inbox run
// would launch the run again.
async function block(outcome, reason, todo) {
  const line = `${reason}. To do: ${todo}`
  notes.push(`${line}; not relaunched`)
  if (A.ticket) {
    const b = await clerk('block', [`ticket: ${A.ticket}`, `Move it to blocked, waiting_on ["human"], with exactly this reason: "${line.replace(/"/g, "'")}".`], DONE, 'Record')
    out.ticket_blocked = !!(b && b.ok)
    if (!out.ticket_blocked) notes.push(`${A.ticket} could not be blocked (${b ? b.detail || 'no reason given' : 'the stage returned nothing'}): block it by hand with that reason`)
  }
  return Object.assign(out, { outcome, reason: line })
}
async function landedElsewhere(run, f) {
  out.runs.push({ run, landed: true, file: f.path })
  return block('landed-elsewhere', `run ${run} landed at ${f.path}, in ${f.home || 'another home'}${f.instance ? ` (${f.instance})` : ''}, not in ${HOME}`,
    `if it counts for this review, move that file into ${f.move_to || `the subject's folder under the audits of ${HOME}`}; if it does not, take it out of the folder it is in, or delete ${f.path} when that is a kept copy; ` +
    'then answer "proceed" for this ticket in /academy:decide, and the pass goes on from where the pair stands. Decline cancels the ticket')
}

// ---- Review: the table says which run; one relaunch for a run that did not land ----
phase('Review')
if (!LATER) {
  // #193: the runs of a ticket land in the home workspace.json lists, so a pass that decides in
  // another checkout of it would never see them: said before a run is paid for
  if (A.ticket && d.listed_home && (d.state === 'need-A' || d.state === 'need-B'))
    return Object.assign(out, { outcome: 'not-started', reason: `${HOME} is a checkout workspace.json does not list: the runs of ${A.ticket} land in ${d.listed_home}. Give that home, or run the pass without a ticket from this checkout` })
  const tried = {}
  const known = new Set()            // the ids of the runs landed before the one just made
  while (d && (d.state === 'need-A' || d.state === 'need-B')) {
    const run = d.state === 'need-A' ? 'A' : 'B'
    tried[run] = (tried[run] || 0) + 1
    if (tried[run] > 2) { notes.push(`run ${run} did not land twice; the pass stops here`); break }
    const misplaced = (d.elsewhere || []).find(f => f.run === run && ours(f))
    if (misplaced) return await landedElsewhere(run, misplaced)
    const text = await launchMax(brief(run, result, A.ticket, report), {
      label: `run ${run}${tried[run] > 1 ? ' (relaunch)' : ''}`, phase: 'Review', agentType: REVIEWER }, { agentType: CLERK, phase: 'Review', notes })
    if (text === null) { notes.push(`run ${run} lost (no result: a limit or an API error); nothing further launched`); out.runs.push({ run, lost: true }); break }
    const before = d.state
    ;(d.landed || []).concat(d.kept || []).forEach(x => known.add(String(x)))
    // after A the table can say anything but need-A, after B neither need-A nor need-B
    const moved = x => run === 'A' ? x.state !== 'need-A' : !['need-A', 'need-B'].includes(x.state)
    const stop = (outcome, reason, row) => {
      notes.push(`run ${run}: ${reason}; not relaunched`)
      out.runs.push(Object.assign({ run }, row))
      return Object.assign(out, { outcome, reason: `run ${run}: ${reason}` })
    }
    d = await readTable('If the state is still ' + before +
      ', also list in unparsed the files under the audits folder\'s _unparsed/ whose subject is this subject, each as "<file name>: <its problems>".')
    if (!d) return stop('unread', 'the decide stage returned nothing', { landed: null })
    if (!sameHome(d)) return stop('unread', unread(d), { landed: null })
    if (!moved(d)) {
      // #93: a run that reported but did not land is not relaunched blind: the hook kept
      // it unparsed (the reviewer restated nothing), or it found no home to land in
      // only this pass's: a copy listed at prepare is an earlier run's (no clock in a workflow script)
      const old = new Set((prep.unparsed_before || []).map(f => String(f).split(/[\\/]/).pop()))
      d.unparsed = (d.unparsed || []).filter(u => !old.has(String(u).split(':')[0].split(/[\\/]/).pop()))
      if (d.unparsed.length) {
        notes.push(`run ${run} did not land: its report was kept unparsed (${d.unparsed.join('; ')}); not relaunched`)
        out.runs.push({ run, landed: false, unparsed: d.unparsed })
        return Object.assign(out, { outcome: 'unlanded', reason: `run ${run}'s report could not be parsed: ${d.unparsed.join('; ')}` })
      }
      // #174: the file of the run just made is looked for by its id (new since the run was
      // launched), in every Researcher home, before another blind run is paid for
      const ids = [...known].filter(x => /^[\w.@+-]+$/.test(x))
      const l = await clerk('landed', [`Run \`${reviewsPy()} landed ${A.subject} --run ${run}${ids.length ? ' --known ' + ids.join(' ') : ''} --json\` once and return its home, its found list and its unparsed list. Write nothing.`],
        LANDED, `landed ${run}`, 'Review')
      if (!l || !sameHome(l)) return stop('unread', `whether it landed is not known (${l ? `the landed stage looked for ${l.home || 'no home'}` : 'the landed stage returned nothing'})`, { landed: null })
      const here = l.found.find(f => f.here), there = l.found.find(f => !f.here && (!f.ticket || f.ticket === A.ticket))   // not a run another ticket's pass landed meanwhile
      const kept = (l.unparsed || []).find(f => !f.here)
      // one of this home that names the subject is the decide stage's to list, above; one with no
      // record block names none, so it is only found here
      const bare = (l.unparsed || []).filter(f => f.here && !f.subject)
      if (here) {
        notes.push(`run ${run} landed (${here.path}), but the table said ${d.state}: read once more`)
        d = await readTable(`${here.path} is a landed run ${run} of this subject.`, 'decide (landed)')
        if (!d || !sameHome(d) || !moved(d)) return stop('unread', `it landed at ${here.path}, and the table still reads ${d ? d.state : 'nothing'}`, { landed: true, file: here.path })
      } else if (there) {
        return await landedElsewhere(run, there)
      } else if (kept) {
        const why = (kept.problems || []).join('; ') || 'no problem named'
        out.runs.push({ run, landed: false, unparsed: [`${kept.path}: ${why}`] })
        return await block('unlanded', `run ${run}'s report could not be parsed and was kept in another home, at ${kept.path} (${why})`,
          `read it there; the pass does not count it. Answer "proceed" for this ticket in /academy:decide to have run ${run} done again. Decline cancels the ticket`)
      } else if (bare.length) {
        const list = bare.map(f => `${f.path}: ${(f.problems || []).join('; ') || 'no problem named'}`)
        notes.push(`run ${run} did not land: a report that names no subject was kept unparsed (${list.join('; ')}); not relaunched`)
        out.runs.push({ run, landed: false, unparsed: list })
        return Object.assign(out, { outcome: 'unlanded', reason: `run ${run}'s report could not be parsed: ${list.join('; ')}` })
      } else if (d.state !== before) {
        return stop('unread', `the table went from ${before} back to ${d.state}`, { landed: false })
      } else {
        notes.push(`run ${run} attempt ${tried[run]} did not land a review record (no new file in any Researcher home, no unparsed copy: the land_review hook found no Researcher home, or did not run; its systemMessage says which)`)
        continue
      }
    }
    if (tried[run] > 1) notes.push(`run ${run}: the kept run is the relaunch`)
    out.runs.push({ run, landed: true })
    if (run === 'A' && d.state !== 'need-B') notes.push(`run B skipped by design: the table on A says ${d.state}`)
  }
}
out.state = d ? d.state : 'unknown'
out.decide = d
const uncounted = (d && d.uncounted) || []
if (uncounted.length) notes.push(`landed runs of this round the table does not count: ${uncounted.join('; ')}`)
// #192: what a run said of the commit it checked, beside the hash: reported, never compared
const remarks = (d && d.commit_remarks) || []
if (remarks.length) notes.push(`the runs' remarks on the commit (read them before relying on the result): ${remarks.join('; ')}`)
log(`audit ${out.state}`)

// ---- Record --------------------------------------------------------------------
phase('Record')
const cleanClear = d && CLEARED.includes(d.state) && d.grounds && !(d.grounds_problems || []).length && d.proposed_status
if (d && !['need-A', 'need-B'].includes(d.state) && !LATER) {
  if (cleanClear) {
    out.keeper = await launch(
      `Set the status of ${A.subject} to ${d.proposed_status} with claims_set_status, grounds exactly as given ` +
      `(from reviews.py decide; the server re-checks them):\n${JSON.stringify(d.grounds)}\n` +
      (remarks.length ? `The runs' remarks on the commit, to report with the status: ${JSON.stringify(remarks)}.\n` : '') +
      `Ticket: ${A.ticket || 'none'}. Report what was set, or the refusal verbatim.` + actAs(),
      { label: 'claim-keeper status', phase: 'Record', agentType: KEEPER })
  } else if (out.runs.some(r => r.landed) || (d.verdicts || []).length) {
    out.keeper = await launch(
      `Attach the landed experiment-review verdicts of ${A.subject} as evidence rows (claims_attach_evidence); ` +
      `change no status. The pair stands at ${d.state}` +
      ((d.grounds_problems || []).length ? `, cleared but with grounds problems: ${d.grounds_problems.join('; ')}` : '') +
      `. Report the rows attached.` + actAs(),
      { label: 'claim-keeper evidence', phase: 'Record', agentType: KEEPER })
  }
  if (d.reproduction) {
    const tid = await fileChecked('reproduction ticket', `File a test ticket to the Scientist instance: title "Reproduce ${A.subject} on another profile", ` +
      `ask "${String(d.reproduction).replace(/"/g, "'").slice(0, 300)}", refs [${A.subject}]` + (A.ticket ? `, parent ${A.ticket}` : '') + '.', 'scientist', 'test', A.subject)
    if (tid) { out.reproduction_ticket = tid; notes.push(`a run asked for reproduction: the pair waits on the test ticket ${tid}`) }
  }
  if (d.state === 'unresolved' || d.reproduction) {
    const pk = await clerk('packet', [
      `The human must decide: the pair is ${d.state}${d.reproduction ? ' and a run asked for reproduction' : ''}.`,
      `Reasons: ${JSON.stringify(d.reasons || [])}. Verdicts: ${JSON.stringify(d.verdicts || [])}.` +
        (uncounted.length ? ` Landed, not counted by the table: ${JSON.stringify(uncounted)}.` : ''),
      'File one experiment-review packet with these facts and one decision (how to proceed); return ok and its id (packet).',
    ], PACKET, 'Record')
    if (pk && pk.ok && /^P-\d{4,}$/.test(String(pk.packet || '').trim())) out.packet = String(pk.packet).trim()
    else notes.push('the decision packet was not filed: ' + (pk ? pk.detail || (pk.packet ? `not a packet id: ${pk.packet}` : 'no reason given') : 'the stage returned nothing'))
  }
}

if (MODE === 'settle-audit' && !['need-A', 'need-B'].includes(out.state)) {
  const plan = await clerk('settle-plan', [
    `candidates file: ${A.candidates}`, report ? `report: ${report}` : '',
    'Write or check the candidates file from the report (settle/SKILL.md step 1), then return ' + `\`${settlePy()} plan ${A.subject} --candidates "${A.candidates}" --json\`` + ' parsed.',
  ], PLAN, 'Record')
  out.plan = plan
  if (plan && CLEARED.includes(out.state)) {
    out.rederivations = []
    for (const c of (plan.file_now || []).slice(0, 3)) {   // never more than three per run
      // the independent re-derivation (the reviewers cannot compute): another route, small cases
      const tid = await fileChecked(`rederive ${c.name}`, `File an experiment ticket to the Scientist instance for a verify-kind experiment: title "Re-derive ${c.name} independently", ` +
        `ask "Rebuild the decisive data of ${c.name} from its defining input alone, by a route the pipeline did not use (a second implementation, another library), ` +
        `small cases only, and report whether it agrees", deliverable "An experiment report stating agree or disagree, with the route used", refs [${A.subject}, ${c.ref}]` +
        (A.ticket ? `, parent ${A.ticket}` : '') + `, detail "${String(c.detail || '').replace(/"/g, "'").slice(0, 400)}".`, 'scientist', 'experiment', c.name)
      if (tid) out.rederivations.push({ candidate: c.name, ticket: tid })
    }
    if (out.rederivations.length)
      await clerk('record', [`In the candidates file ${A.candidates}, set "rederivation" of each candidate to its ticket: ${JSON.stringify(out.rederivations)} (a mechanical JSON edit, nothing else).`], DONE, 'record tickets', 'Record')
    if ((plan.file_now || []).length > 3) notes.push(`${plan.file_now.length - 3} candidate(s) over the cap of three deferred`)
  } else {
    notes.push(`the script audit is ${out.state}: no candidate ticket is filed`)
  }
}

if (MODE === 'settle-review') {
  // a later run: a verify ticket for each candidate whose re-derivation came back, never before
  const ST = { type: 'object', properties: { candidates: { type: 'array', items: { type: 'object', properties: { name: { type: 'string' }, ref: { type: 'string' },
    rederivation: { type: 'string' }, status: { type: 'string', description: 'the re-derivation ticket\'s status' }, report: { type: 'string', description: 'its report packet, if delivered' },
    verify: { type: 'string', description: 'the verify ticket already filed, or empty' }, detail: { type: 'string' } },
    required: ['name', 'ref', 'rederivation', 'status', 'report', 'verify'] } } }, required: ['candidates'] }
  const st = await clerk('settle-children', [`For each candidate in ${A.candidates}: its rederivation ticket, that ticket's status (tickets_get) and its report packet when delivered, and the verify ticket already recorded. Write nothing.`],
    ST, 'candidates state', 'Record')
  out.verifies = []
  for (const c of (st ? st.candidates : [])) {
    if (c.verify) continue
    if (c.status !== 'delivered') { notes.push(`${c.name}: the re-derivation ${c.rederivation || '(none)'} is ${c.status || 'not filed'}: no verify ticket yet`); continue }
    const tid = await fileChecked(`verify ${c.name}`, `File a verify ticket to the Expert instance: title "Is ${c.name} a counterexample to the claim ${A.subject} bears on?", ` +
      `ask "Review the candidate in refutation mode with the rigor-reviewer pair: the completeness of the enumeration first, then the re-derivation report ${c.report || c.rederivation} ` +
      `(it must exist, use another route and agree), then the witnesses` + (A.checklist ? `; work every item of the verification checklist ${A.checklist}` : '') + `", ` +
      `deliverable "A verification packet with two verdicts, or one negative verdict", refs [${A.subject}, ${c.ref}, ${c.rederivation}]` + (A.ticket ? `, parent ${A.ticket}` : '') + '.',
      'expert', 'verify', c.name)
    if (tid) out.verifies.push({ candidate: c.name, ticket: tid })
  }
  if (out.verifies.length)
    await clerk('record', [`In the candidates file ${A.candidates}, set "ticket" of each candidate to its verify ticket: ${JSON.stringify(out.verifies)} (a mechanical JSON edit).`], DONE, 'record verifies', 'Record')
}

if (MODE === 'settle-conclude') {
  const s = await clerk('settle-decide', [
    `candidates file: ${A.candidates}`,
    `verdicts to copy in (from the Expert packets): ${JSON.stringify(A.verdicts || [])}`,
    `Copy the verdicts into the candidates file, then run \`${settlePy()} decide ${A.subject} --candidates "${A.candidates}" --json\` and \`${settlePy()} record ${A.subject} --candidates "${A.candidates}"\`; return the decision parsed and the record path.`,
  ], SETTLED, 'Record')
  out.settle = s
  if (!s) notes.push('the settle-decide stage returned nothing: nothing is concluded and the ticket is not delivered; run settle-conclude again')
  for (const name of (s && CLEARED.includes(out.state) ? s.recordable : [])) {
    const row = (s.rows || []).find(r => r.name === name) || {}
    out.to_keeper = out.to_keeper || []
    out.to_keeper.push(await launch(
      `The candidate ${name} is a recordable refutation (settle.py decide: two CONFIRMED verdicts and a cleared audit; record ${s.record}). ` +
      `Set the status of the claim it refutes (refuted, or refuted-as-stated with the repaired statement the record names), ` +
      `with proof grounds from its two CONFIRMED verdicts: ${JSON.stringify(row)}. Report what was set, or the refusal verbatim.` + actAs(),
      { label: `claim-keeper ${name}`, phase: 'Record', agentType: KEEPER }))
  }
}

// ---- the ticket -----------------------------------------------------------------
// a ticket is delivered on a decision of the table, never on a stage that returned nothing
const decided = ['not-cleared', 'unresolved'].concat(CLEARED).includes(out.state) && !(MODE === 'settle-conclude' && !out.settle)
const waiting = !decided || out.to_file.length ||
  MODE === 'settle-audit' || MODE === 'settle-review' || !!out.reproduction_ticket   // tickets are out
if (A.ticket && !waiting) {
  const v = (d && d.verdicts || []).join(', ') || 'none'
  const res = await clerk('close', [`ticket: ${A.ticket}`, `Deliver it with result: "${out.state}; verdicts ${v}${out.packet ? '; packet ' + out.packet : ''}${uncounted.length ? '; landed, not counted: ' + uncounted.join(', ') : ''}${remarks.length ? '; ' + remarks.join('; ').replace(/"/g, "'") : ''}${fallbackLine()}".`], DONE, 'Record')
  out.ticket_closed = !!(res && res.ok)
}
out.outcome = out.state
if (!A.nested) out.ship = await ship({ role: 'researcher', ticket: A.ticket || '', done: !!out.ticket_closed, instance: INSTANCE, topic: 'review-' + A.subject,
  only: '<home submodule> board', agentType: CLERK, phase: 'Record', notes })
return out
