export const meta = {
  name: 'academy-workplan',
  description: 'A campaign (autonomous, the Researcher\'s rounds of blind provers) or a cowork pass (human-led, the next actors of its released tickets): shared caps, state, next-actor and stop rules in code',
  whenToUse: '/researcher:campaign (kind campaign) and /academy:cowork step 3 (kind cowork). args: {kind, root: <academy repo>, home?: <Researcher home>, instance?: "researcher@<x>", target?, rounds?, agents?, runs?, profile?, cloud?, slug?}',
  phases: [
    { title: 'Caps', detail: 'the normalized caps (workplan.caps)' },
    { title: 'Seed', detail: 'campaign: at least four approaches, by the lead' },
    { title: 'Rounds', detail: 'the next actors, then (campaign) one blind prover per active approach and the lead\'s update' },
    { title: 'Report', detail: 'the shared final shape' },
  ],
}

// Campaign and cowork share their mechanics (academy/lib/workplan.py: tags, state, caps;
// the human's decision of 2026-10-31 that their workflow share components too): the
// caps are normalized once; the state is computed from the tagged tickets, never kept by
// hand; the next actor of a ticket is its role's inbox, run here nested and scoped to the
// tag; the stop rules are one function. A campaign then runs its rounds autonomously. A
// cowork is led by the human, so one call is one pass, and every question goes back to
// the skill (for_main), which asks and calls again.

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
if (!['campaign', 'cowork'].includes(A.kind)) throw new Error('args.kind must be campaign or cowork')
if (!A.root) throw new Error('args.root must be the academy repo')
const KIND = A.kind
const TAG = KIND === 'campaign' ? A.target : A.slug
if (!TAG) throw new Error(KIND === 'campaign' ? 'args.target is required' : 'args.slug is required')
if (KIND === 'campaign' && !A.home) throw new Error('a campaign needs args.home (the Researcher home)')
// ---- Code pin (docs/workflows.md, "Pinned code"; #97): the same block in inbox.js and workplan.js.
// The run reads its code from a worktree of the academy repo pinned at the commit HEAD pointed to
// when it started (academy/scripts/run_pin.py), so a merge, a branch switch or a publish during the
// run changes nothing it runs: every script command and nested workflow takes CODE.root, never
// args.root. args.code (the JSON object `run_pin.py start --json` printed, or its text) is a pin the
// caller made and ends; a nested run (nested: true) runs on the root it was given; pin: false runs on
// args.root, the live checkout. Otherwise the pin stage makes one, and the run ends it on every way
// out (pinEnd(), from a finally, which never throws: a lost unpin is CODE.end_error). A run that hands
// work back (a for_main or a gate: its args carry the pin's root) holds the pin longer (end --hold), and
// CODE.expires says until when. A pin stage that returns no pin is a note, never a failed run.
const PIN_OUT = { type: 'object', properties: { exit: { type: 'number', description: 'the exit code the shell printed' },
  output: { type: 'string', description: 'the command output, verbatim' } }, required: ['output'] }
const PIN_PY = `py ${String(A.root || '').replace(/[\\/]+$/, '')}/academy/scripts/run_pin.py`
const CODE = { sha: null, root: String(A.root || '').replace(/[\\/]+$/, ''), pinned: false, run: null, why: '' }
const PIN_NOTES = []
const PIN_OWN = { run: null, out: null }   // the pin this run made, and so ends; out: the run's result
const pinRead = v => {             // a pin (object or its JSON text, a code fence allowed), else null
  if (typeof v === 'string') {
    const t = v.trim().replace(/^```(?:json)?\s*/, '').replace(/\s*```$/, '')
    try { v = JSON.parse(t) } catch (e) { return null }
  }
  if (!v || typeof v !== 'object' || Array.isArray(v) || typeof v.root !== 'string' || !v.root) return null
  if (v.pinned && !/^[0-9a-f]{40}$/.test(String(v.sha || ''))) return null
  return v
}
const pinSet = (c, why) => Object.assign(CODE, { sha: c.sha || null, root: c.root.replace(/[\\/]+$/, ''),
  pinned: !!c.pinned, run: c.run || null, why })
async function pinStart(label) {
  if (A.code !== undefined && A.code !== null) {
    const c = pinRead(A.code)
    if (!c) throw new Error(`args.code is no pin (${String(JSON.stringify(A.code)).slice(0, 80)}): pass the JSON object \`${PIN_PY} start --json\` prints, or leave it out`)
    return pinSet(c, 'given by the caller, which ends it' + (c.why ? ': ' + c.why : ''))
  }
  if (A.nested) { CODE.why = 'nested: the calling run pins the code and gave this root'; return CODE }
  if (A.pin === false) { CODE.why = 'args.pin false: the run reads the live checkout'; return CODE }
  const tag = String(label).replace(/[^A-Za-z0-9@+._-]/g, '-').slice(0, 60)
  const r = await launch(`WORKFLOW STAGE pin. Run \`${PIN_PY} start --label ${tag} --json\` once (python3 where there is no py). ` +
    'Fix nothing, whatever it prints: return the exit code the shell printed and its whole output verbatim.',
  { label: 'pin', agentType: 'general-purpose', tier: 'base', schema: PIN_OUT, effort: 'low' })
  const c = r ? pinRead(String(r.output || '')) : null
  if (!c) {
    CODE.why = 'the pin stage ' + (r ? `printed no pin (${JSON.stringify(String(r.output || '').slice(0, 160))})` : 'returned nothing')
    PIN_NOTES.push(`code not pinned: ${CODE.why}; the run reads the live checkout ${CODE.root}`)
    return CODE
  }
  pinSet(c, String(c.why || ''))
  if (!c.pinned) PIN_NOTES.push(`code not pinned: ${CODE.why || 'run_pin.py gave no reason'}`)
  else {
    PIN_OWN.run = c.run || null
    if (c.dirty) PIN_NOTES.push(`code pinned at ${CODE.sha.slice(0, 12)}: ${CODE.why}`)
  }
  return CODE
}
async function pinEnd() {         // once, on every way out of a run that made its pin; never throws
  if (!PIN_OWN.run) return
  const run = PIN_OWN.run
  PIN_OWN.run = null
  const o = PIN_OWN.out || {}
  const hold = !!((Array.isArray(o.for_main) ? o.for_main.length : o.for_main) || (o.gates && o.gates.length))
  try {
    const r = await launch(`WORKFLOW STAGE unpin. Run \`${PIN_PY} end --run ${run}${hold ? ' --hold' : ''} --json\` once (python3 where there is no py). ` +
      'Fix nothing, whatever it prints: return the exit code the shell printed and its whole output verbatim.',
    { label: 'unpin', agentType: 'general-purpose', tier: 'base', schema: PIN_OUT, effort: 'low', record: true })
    let e = null
    try { e = JSON.parse(String((r && r.output) || '').trim().replace(/^```(?:json)?\s*/, '').replace(/\s*```$/, '')) } catch (x) { e = null }
    CODE.ended = !!(e && e.ended === true)
    if (e && e.expires_iso) CODE.expires = e.expires_iso
    if (!CODE.ended) CODE.end_error = r ? `the unpin stage printed ${JSON.stringify(String(r.output || '').slice(0, 160))}` : 'the unpin stage returned nothing'
  } catch (x) {
    CODE.ended = false
    CODE.end_error = `the unpin stage threw: ${String(x && x.message || x).slice(0, 200)}; the marker goes stale on its own (run_pin.py end --run ${run} clears it)`
  }
}
// ---- end Code pin
// the run's code, pinned before anything reads it; the run below ends the pin in its finally
await pinStart(`workplan-${KIND}-${TAG}`)
const ROOT = CODE.root
const AR = ROOT
try {   // the whole run, unindented: its finally ends the pin on every way out (a return, a throw)
const CLERK = KIND === 'campaign' ? 'researcher:review-clerk' : 'academy:inbox-clerk'
// The prompts name the two scripts by their bare names; every prompt carries where they
// are (the ledger, 2026-11-07: nine failed guesses of cowork.py's folder in one cowork).
const SCRIPTS = KIND === 'campaign'
  ? `Scripts: notebook.py is \`py ${ROOT}/researcher/scripts/notebook.py --home ${A.home}\` (python3 where there is no py).\n`
  : `Scripts: cowork.py is \`py ${ROOT}/academy/scripts/cowork.py\` (python3 where there is no py).\n`
const STAGE = (name, lines) => `WORKFLOW STAGE ${name} of the academy-workplan workflow (${KIND} ${TAG}).` +
  (A.home ? ` Home: ${A.home}.` : '') + (A.instance ? ` Instance: ${A.instance}.` : '') + '\n' + SCRIPTS + lines.filter(Boolean).join('\n')

const CAPS = { type: 'object', properties: { ok: { type: 'boolean' }, error: { type: 'string' },
  rounds: { type: ['number', 'null'] }, agents: { type: 'number' }, runs: { type: 'number' }, profile: { type: ['string', 'null'] } },
  required: ['ok', 'rounds', 'agents', 'runs', 'profile'] }   // #124: error asked, never required
const APPROACH = { type: 'object', properties: { approach: { type: 'string' }, lifecycle: { type: 'string' }, state: { type: 'string' },
  directions: { type: 'array', items: { type: 'string' } }, waiting_tickets: { type: 'array', items: { type: 'string' } },
  decision_tickets: { type: 'array', items: { type: 'string' } } }, required: ['approach', 'lifecycle', 'state', 'directions', 'waiting_tickets', 'decision_tickets'] }
const STATE = { type: 'object', properties: {
  state: { type: 'string', enum: ['ACTIVE', 'WAITING', 'PAUSE', 'DONE'] },
  decision: { type: 'array', items: { type: 'string' }, description: 'tickets that wait on the human' },
  out: { type: 'array', items: { type: 'string' }, description: 'tickets out with another role\'s next actor' },
  own: { type: 'array', items: { type: 'string' } },
  receivers: { type: 'array', items: { type: 'string' }, description: 'the instances the open (own/out) tickets are addressed to' },
  approaches: { type: 'array', items: APPROACH, description: 'campaign only' },
  approach_count_ok: { type: 'boolean', description: 'campaign only: notebook.py approach check passes' },
  target_status: { type: 'string', description: 'campaign only: the target claim\'s status' },
  target_statement: { type: 'string', description: 'campaign only' } },
  required: ['state', 'decision', 'out', 'own', 'receivers'] }
const NEXT = { type: 'object', properties: { items: { type: 'array', items: { type: 'string' } } }, required: ['items'] }
const ARTIFACT = { type: 'object', properties: { artifact: { type: 'string', description: 'the path of the one artifact written' },
  kind: { type: 'string', enum: ['lemma', 'construction', 'equation', 'counterexample', 'none'] }, summary: { type: 'string' } }, required: ['artifact', 'kind', 'summary'] }
const EXISTS = { type: 'object', properties: { exists: { type: 'boolean' } }, required: ['exists'] }
const LEAD = { type: 'object', properties: { updates: { type: 'array', items: { type: 'string' } },
  tickets_filed: { type: 'array', items: { type: 'string' } }, notes: { type: 'string' } }, required: ['updates', 'tickets_filed', 'notes'] }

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

const out = { kind: KIND, tag: TAG, notes: [...PIN_NOTES], for_main: [], taken: [], rounds_run: 0, agents_used: 0, tickets_filed: [], launch_models: LAUNCH_MODELS, model_fallbacks: MODEL_FALLBACKS, code: CODE }
PIN_OWN.out = out

// ---- shared components ----------------------------------------------------------------
async function caps() {
  if (KIND === 'cowork') {
    const agents = A.agents == null ? 1 : A.agents
    return agents >= 1 ? { ok: true, error: '', rounds: null, agents, runs: 0, profile: null } : { ok: false, error: '--agents must be at least 1' }
  }
  return launch(STAGE('campaign-check', [`Run notebook.py campaign-check --rounds ${A.rounds} --agents ${A.agents}` +
    (A.runs != null ? ` --runs ${A.runs}` : '') + (A.profile ? ` --profile ${A.profile}` : '') + (A.cloud ? ' --cloud' : '') +
    ' --json and return its caps, or ok false with its error line.']), { label: 'caps', phase: 'Caps', agentType: CLERK, schema: CAPS, effort: 'low' })
}

function state(label) {
  return launch(STAGE('workplan-state', KIND === 'campaign'
    ? [`Return notebook.py approach status --campaign ${TAG} --json (its state, decision and waiting tickets, and every approach), whether notebook.py approach check --campaign ${TAG} passes,`,
       `the target ${TAG}'s status and statement (claims_show), and the receivers of the open tickets tagged campaign ${TAG}. Write nothing.`]
    : [`Return cowork.py status ${TAG} --json (state, decision, out, own) and the receivers (the "to" instances) of its open tickets. Write nothing.`]),
    { label: label || 'state', phase: 'Rounds', agentType: CLERK, schema: STATE, effort: 'low' })
}

async function nextActor(receivers, cap) {
  // the next actor of each ticket is its role's inbox, scoped to the tag, nested (so its own
  // nested routes come back as for_main); a lost agent in it stops the whole workplan
  const only = (receivers || []).filter(r => r && r !== 'human')
  if (!only.length) return { count: 0 }
  const r = await workflow({ scriptPath: ROOT + '/academy/workflows/inbox.js' },
    Object.assign({ models: await modelsMap(), root: ROOT, code: CODE, only, cap, nested: true }, KIND === 'campaign' ? { campaign: TAG } : { cowork: TAG }))
  if (!r) return { lost: true }
  out.taken.push(...(r.taken || []))
  if (r.for_main) out.for_main.push(r.for_main)
  out.notes.push(...(r.notes || []))
  return r.stopped ? { lost: true, why: r.stopped } : r
}
// A lead-researcher hand-back (for_main.handback, T-1271: /researcher:prove, which since
// 2026-11-20 attempts with or without a falsifier on record; a failed attempt or a GAP
// verdict triggers one) ends the campaign's rounds: its ticket stays
// in-progress and heads the list, so every later round's nested inbox would run its lead
// again and stop at it again. The session runs the item, then calls again. Any other
// for_main (the cost gate, a nested route the inbox cannot run) is reported and the rounds
// go on, as before.
const HANDED_BACK = 'the inbox handed work back to the session (for_main): run each for_main item, then call again to resume'

function stopRule(st) {
  if (!st) return 'the state stage returned nothing'
  if (st.state === 'DONE') return 'DONE'
  if (KIND === 'campaign' && /^proved/.test(st.target_status || '')) return 'the target is proved (two agreeing reviews)'
  if (st.state === 'PAUSE') { out.for_main.push({ why: 'decisions for the human (/academy:decide)', tickets: st.decision }); return 'PAUSE: every active group waits on the human' }
  if (st.state === 'WAITING') return 'WAITING: everything open is out with another role\'s next actor'
  if (budget.total && budget.remaining() < 30000) return 'the token budget is spent'
  return null
}

function report(st, why) {
  return Object.assign(out, { state: st ? st.state : 'unknown', stopped: why,
    waiting_on: st ? (st.out || []) : [], decisions: st ? (st.decision || []) : [] })
}

// ---- Caps ------------------------------------------------------------------------------
phase('Caps')
const cp = await caps()
if (!cp || !cp.ok) return report(null, 'caps: ' + (cp ? cp.error || 'no reason given' : 'the caps stage returned nothing') + (KIND === 'campaign' ? ' (stop and ask; suggest 3 rounds and 4 agents)' : ''))
out.caps = cp

// ---- Cowork: one pass ------------------------------------------------------------------------
if (KIND === 'cowork') {
  phase('Rounds')
  const before = await state('state before')
  const stop = stopRule(before)
  if (stop && stop !== 'WAITING: everything open is out with another role\'s next actor') return report(before, stop)
  const r = await nextActor(before.receivers, cp.agents)          // at most --agents tickets in flight
  const after = r.lost ? before : await state('state after')
  phase('Report')
  if (out.taken.some(t => /^author@/.test(t.instance)))
    out.notes.push('an Author ticket ran: run /author:sweep if tex was touched (the inbox swept before it)')
  out.plan_log = out.taken.map(t => `${t.id} (${t.instance}): ${t.outcome}${t.detail ? ' - ' + t.detail : ''}`)
  return report(after, r.lost ? ('an agent was lost: ' + (r.why || 'no result')) : (stopRule(after) ||
    (r.for_main ? 'pass done; ' + HANDED_BACK : 'pass done: report to the human, ask what needs asking, then call again')))
}

// ---- Campaign ---------------------------------------------------------------------------
const LEAD_TYPE = 'researcher:lead-researcher'
const PROVER = 'researcher:prover'
phase('Seed')
let st = await state('state')
if (!st) return report(null, 'the state stage returned nothing')
if (!st.approach_count_ok) {
  const seed = await launch(SCRIPTS + `Round 0 of the campaign on ${TAG} (home ${A.home}): seed at least four approach objects with notebook.py new approach ` +
    `(substantially different mechanisms, grouped by idea, duplicates merged), each with at least one concrete direction; file the one target-level ` +
    `prior-art check to the Expert as a lookup or cite ticket tagged campaign ${TAG}. Return the updates and the tickets filed.`,
    { label: 'seed', phase: 'Seed', agentType: LEAD_TYPE, schema: LEAD })
  if (seed === null) return report(st, 'the seeding run was lost (a limit?)')
  out.tickets_filed.push(...(seed.tickets_filed || []))
  st = await state('state after seeding')
  if (!st || !st.approach_count_ok) return report(st, 'notebook.py approach check still fails after seeding: fewer than four valid approaches')
}

phase('Rounds')
const rounds = {}                       // approach -> rounds it has had a prover
let reseed = false, why = null
for (let round = 1; round <= cp.rounds; round++) {
  // 1. take what came back: the Researcher's own inbox, scoped to the campaign
  const r = await nextActor([A.instance || (st.receivers || []).find(x => /^researcher@/.test(x))].filter(Boolean), 3)
  if (r.lost) { why = 'an agent was lost in the inbox run: ' + (r.why || 'no result'); break }
  if (r.for_main && r.for_main.handback) { why = HANDED_BACK; break }
  st = await state(`state round ${round}`)
  why = stopRule(st)
  if (why) break
  if (reseed) {
    const s = await launch(SCRIPTS + `The last round of the campaign on ${TAG} was a failed wave (no artifact, or every approach blocked). Reseed: fresh formulations, ` +
      `and reopen any approach whose reopen_if now holds (notebook.py approach set ... --note naming the new mechanism). Return the updates.`,
      { label: `reseed ${round}`, phase: 'Rounds', agentType: LEAD_TYPE, schema: LEAD })
    if (s === null) { why = 'the reseeding run was lost'; break }
    reseed = false
    st = await state(`state round ${round} reseeded`)
  }
  // 2-3. one blind prover per active, non-waiting approach, serially, against --agents
  const artifacts = []
  let used = 0                          // --agents binds per round: reaching it ends only the round
  for (const ap of (st.approaches || []).filter(a => a.lifecycle === 'active' && a.state === 'ACTIVE')) {
    if (used >= cp.agents) { out.notes.push(`round ${round}: --agents (${cp.agents}) reached; the round ends`); break }
    const items = []
    for (const d of ap.directions || []) {
      const n = await launch(STAGE('next', [`Return the items of notebook.py next ${d} --json (nothing for a blocked, dropped or delivered approach).`]),
        { label: `next ${d}`, phase: 'Rounds', agentType: CLERK, schema: NEXT, effort: 'low' })
      if (n) items.push(...n.items.map(x => `${d}: ${x}`))
    }
    if (!items.length) continue
    // blind: the approach, its next items and the target statement, nothing of the other approaches
    const a = await launchMax(`Campaign prover on approach ${ap.approach} (home ${A.home}). Target: ${TAG}: ${st.target_statement || '(claims_show it)'}\n` +
      `Your directions' next items:\n- ${items.join('\n- ')}\nProduce ONE concrete artifact (a lemma with a proof attempt, a construction, an equation, or a counterexample to a sublemma) ` +
      `as a file in the notebook, and return its path. Search background and standard theorems for your approach only; never whether the target is solved.`,
      { label: `prover ${ap.approach} r${round}`, phase: 'Rounds', agentType: PROVER, schema: ARTIFACT }, { agentType: CLERK, phase: 'Rounds', notes: out.notes })
    out.agents_used++
    used++
    if (a === null) { why = `the prover on ${ap.approach} was lost (a limit?)`; break }
    rounds[ap.approach] = (rounds[ap.approach] || 0) + 1
    const e = a.artifact && a.kind !== 'none' ? await launch(STAGE('exists', [`Does ${a.artifact} exist in the home? Return exists.`]),
      { label: `exists ${ap.approach} r${round}`, phase: 'Rounds', agentType: CLERK, schema: EXISTS, effort: 'low' }) : null
    if (e && e.exists) artifacts.push({ approach: ap.approach, artifact: a.artifact, kind: a.kind, summary: a.summary })
    else out.notes.push(`round ${round}: ${ap.approach} produced no artifact (a wasted slot)`)
  }
  if (why) break
  out.rounds_run = round
  // 4-7. the lead: reduction audit, approach updates, diversity check, hand-off tickets
  const survivors = (st.approaches || []).filter(a => a.lifecycle === 'active')
  const cross = survivors.length > 0 && survivors.every(a => (rounds[a.approach] || 0) >= 2)
  const l = await launch(SCRIPTS + `Round ${round} of the campaign on ${TAG} (home ${A.home}) is done. The artifacts: ${JSON.stringify(artifacts)}.\n` +
    `Audit them with the rigor reduction audit (anything claimed proved goes to /researcher:prove's verify route as a ticket; nothing is graded here). ` +
    `You cannot launch prover or run /researcher:prove here (no Agent or Workflow tool inside a workflow): a proof attempt is a prove ticket to this instance tagged campaign ${TAG}, ` +
    'which the next round\'s inbox hands to the session. Then ' +
    `update the approaches (notebook.py approach set AP-n <lifecycle> ...; blocked needs --blocked-by and --reopen-if); run the diversity check ` +
    `(more than half the active directions in one family: redirect the extras); file every ask for another role as a ticket tagged campaign ${TAG}. ` +
    (cross ? 'Every surviving approach has had two rounds: you may call cross-pollination. ' : 'No cross-pollination yet. ') +
    'Return the updates and the tickets filed.', { label: `lead r${round}`, phase: 'Rounds', agentType: LEAD_TYPE, schema: LEAD })
  if (l === null) { why = 'the lead\'s update was lost (a limit?)'; break }
  out.tickets_filed.push(...(l.tickets_filed || []))
  if (!artifacts.length) reseed = true                      // a failed wave: the next round reseeds
}
phase('Report')
st = await state('state final')
// Ship (docs/workflows.md, "Shipping is a step of the workflow"): the tickets the nested inbox took are
// checkpointed by its --check; the approaches and artifacts the campaign itself wrote belong to no
// ticket, so the stage is not-run and names the command for the session. A cowork pass writes only
// through the nested inbox, so it has no ship stage.
if (out.agents_used || out.tickets_filed.length)
  out.ship = { status: 'not-run', detail: 'no ticket: run the command from the workspace root (unless workspace.json says "shipCheckpoint": false)',
    command: `py scripts/ship.py checkpoint --ticket campaign-${String(TAG).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')} --role researcher --only <home submodule> board` }
return report(st, why || stopRule(st) || `--rounds (${cp.rounds}) reached`)
} finally { await pinEnd() }
