export const meta = {
  name: 'survey-run',
  description: 'Build or refresh a wiki that documents code: survey, verify, plan, write, check, fix, then a pass across pages',
  whenToUse: 'A wiki or docs set grounded in the code of one or more repositories, written from nothing or brought up to date after the code moved. Run it through the /survey skill, which prepares the args.',
  phases: [
    { title: 'Survey', detail: 'one reader per area writes an evidence dossier to disk' },
    { title: 'Verify', detail: 'one adversarial checker per dossier appends its corrections' },
    { title: 'Plan', detail: 'pages for what no page covers, one owner each' },
    { title: 'Write', detail: 'one writer per area edits only the pages it owns' },
    { title: 'Check', detail: 'one fact-checker per area re-derives the claims from the code' },
    { title: 'Fix', detail: 'one fixer per area applies findings, refusing wrong ones on evidence' },
    { title: 'Across', detail: 'cross-page consistency and completeness, then their fixes' },
  ],
}

// Why this shape (the first run, 2026-10-22: 77 agents over five repositories):
// - Readers write evidence dossiers, not prose, and the dossiers are files on disk. A network
//   outage killed 26 of 40 agents mid-run; the files survived and a resume replayed the good
//   surveys for nothing. So every stage reads and writes files, and returns only a summary.
// - A checker per dossier earned its cost: fixers later refused corrections that were themselves
//   wrong, with evidence. Verification is adversarial on purpose, and fixers may refuse.
// - Writers own disjoint pages, so they run in one tree without worktrees.
// - The one barrier before writing is the plan: deciding new pages needs every area's findings.
// - Agents never cd and never run git outside the wiki's own repository: the /survey skill
//   prepares each source as a plain directory and a diff file (a subagent of a worktree-pinned
//   session loses its shell when it leaves the worktree).

const A = args || {}
for (const k of ['wiki', 'contract', 'work', 'today', 'sources', 'areas']) {
  if (A[k] === undefined || A[k] === null) throw new Error(`survey: args.${k} is required (see the /survey skill)`)
}
const MODE = A.mode === 'build' ? 'build' : 'refresh'
const SAMPLE = A.sample ?? 12
const RULES = A.rules ? `\nHouse rules for the pages, which win over your own taste:\n${A.rules}\n` : ''

// No retry here: agent() already retries API errors, and returns null for an agent the user
// skipped as well, which a retry would start again. A null or a throw (a stall) is reported in
// `lost`, and the run's resume replays what finished. The catch keeps a throw outside
// pipeline() and parallel() (the plan) from ending the run.
async function run(prompt, opts) {
  try {
    const got = await agent(prompt, opts)
    if (got === null || got === undefined) log(`${opts.label}: no result`)
    return got ?? null
  } catch (e) {
    log(`${opts.label}: ${(e && e.message) || e}`)
    return null
  }
}

const sourceLines = A.sources.map(s =>
  `- ${s.name}: tree at ${s.tree} (commit ${s.to})` +
  (!s.from ? '; read whole (no earlier commit)'
    : s.from === s.to ? '; unchanged since the wiki last read it, so its pages stand unless another source moved under them'
    : `; changed since ${s.from}: diff ${s.diff}, file list ${s.changed}`)
).join('\n')

const FRAME = `You are one stage of a survey that keeps a wiki true to the code it documents.
Ground truth is the code, not any document: the source repositories' own prose is a set of claims to check, often stale.
Sources (plain directories prepared for you; use Read, Grep and Glob on them). A path written <source>/<path> is <path> inside that source's tree:
${sourceLines}
The wiki: ${A.wiki}. Its page contract: ${A.contract} — read it before writing anything to the wiki.
Working files for this run: ${A.work}. Today: ${A.today}.
Rules for every stage: absolute paths only; never cd; never run git except read-only in the wiki's own repository; every claim you record carries path:line in a source tree, and every count carries the command or glob that produced it.${RULES}`

// args.areas is every area, so every page's owner is known even in a refresh that runs a few;
// args.run names the ones that run (all when absent). A page is a path relative to the wiki
// folder: a page written another way would point a writer at a file that is not there.
// Writers run at once in one tree, so a page has one owner or the run does not start.
const wikiDir = A.wiki.replace(/\/+$/, '')
const wikiName = wikiDir.split('/').pop()
// The wiki folder as git prints it (survey.json's \`wiki\`), which an agent may copy from \`git diff\`.
const wikiRel = String(A.wiki_rel || wikiName).replace(/^\.\//, '').replace(/\/+$/, '')
const relPage = p => {
  let q = String(p || '').replace(/^\.\//, '')
  for (const pre of [wikiDir + '/', wikiRel + '/']) if (q.startsWith(pre)) q = q.slice(pre.length)
  return q
}
const badPage = p => !p || p.startsWith('/') || p.split('/').includes('..')
const ids = new Set()
const pageOwner = {}
for (const a of A.areas) {
  if (ids.has(a.id)) throw new Error(`survey: area id ${a.id} is listed twice`)
  ids.add(a.id)
  a.pages = (a.pages || []).map(p => p.replace(/^\.\//, ''))
  for (const p of a.pages) {
    if (badPage(p) || p.startsWith(wikiName + '/') || p.startsWith(wikiRel + '/')) throw new Error(`survey: page ${p} of area ${a.id} must be relative to the wiki folder (${A.wiki})`)
    if (pageOwner[p]) throw new Error(`survey: page ${p} is listed by areas ${pageOwner[p]} and ${a.id}`)
    pageOwner[p] = a.id
  }
}
const RUN = A.run ? A.areas.filter(a => A.run.includes(a.id)) : A.areas
for (const id of A.run || []) if (!ids.has(id)) throw new Error(`survey: args.run names ${id}, which no area has`)
const dossier = id => `${A.work}/dossiers/${id}.md`

const describeArea = a =>
  `Area "${a.id}"${a.focus ? ` — ${a.focus}` : ''}.
Sources: ${(a.sources || []).join(', ') || 'any'}. Paths: ${(a.paths || []).join(', ') || '(none named: find them)'}.
Pages it owns${a.pages && a.pages.length ? `: ${a.pages.join(', ')}` : ': none yet'}.`

const SURVEY_SCHEMA = {
  type: 'object',
  properties: {
    id: { type: 'string' },
    dossier: { type: 'string' },
    stale: { type: 'integer', description: 'claims on the owned pages the code no longer supports' },
    confirmed: { type: 'integer' },
    new_topics: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          topic: { type: 'string' },
          evidence: { type: 'string' },
          suggested_page: { type: 'string', description: 'an existing page path, or "new: <title>"' },
        },
        required: ['topic', 'evidence', 'suggested_page'],
      },
    },
  },
  required: ['id', 'dossier', 'stale', 'confirmed', 'new_topics'],
}

const surveyPrompt = a => `${FRAME}
${describeArea(a)}

${MODE === 'refresh'
    ? `Read every page this area owns. Then read what changed in its paths (the diff and file list of each source above; grep the diff for the paths). For each claim on the owned pages — counts, names, paths, behaviour, status, what is and is not built — decide whether the code at the new commit still supports it.`
    : `Read the area's code whole. Record what a newcomer needs to understand and change it: what it is for, its parts, its data, how it runs, how it is tested and deployed, what is not built, and where the repository's own prose disagrees with the code.`}
Write the dossier to ${dossier(a.id)} (create the folder if needed), in Markdown, with these sections:
## Stale — page, the quoted line, what the code shows now, evidence. ${MODE === 'build' ? '(Empty in a build.)' : ''}
## New — what the code has that no owned page says: modules, tables, routes, operations, jobs, scripts, deploy pieces, removals. Each with evidence and the page that should hold it.
## Confirmed — claims you checked and found true, one line each with evidence.
## Prose that disagrees — where the source repositories' own documents contradict the code.
Facts only, no prose for readers. Return the summary.`

const VERIFY_SCHEMA = {
  type: 'object',
  properties: {
    id: { type: 'string' },
    checked: { type: 'integer' },
    wrong: { type: 'integer' },
    missed: { type: 'integer', description: 'things in the area the reader did not record' },
  },
  required: ['id', 'checked', 'wrong', 'missed'],
}

const verifyPrompt = a => `${FRAME}
${describeArea(a)}

You are the adversarial checker of the dossier ${dossier(a.id)}. Your job is to find what its reader got wrong or missed. Re-derive every entry from the source trees yourself — do not take the reader's evidence on trust; a count is recounted. Then look for what the reader missed in the area's changed files${MODE === 'build' ? ' (in a build: its whole paths)' : ''}.
Append to the dossier a section "## Corrections from the checker": each wrong or unsupported entry, the right value and its evidence, and each missed fact. Never delete the reader's text; a writer reads both, and your corrections win. Return the counts.`

phase('Survey')
const surveyed = (await pipeline(
  RUN,
  a => run(surveyPrompt(a), { label: `survey:${a.id}`, phase: 'Survey', schema: SURVEY_SCHEMA }),
  (s, a) => s ? run(verifyPrompt(a), { label: `verify:${a.id}`, phase: 'Verify', schema: VERIFY_SCHEMA }).then(v => ({ ...s, verify: v })) : null,
))
const lostSurvey = RUN.filter((a, i) => !surveyed[i]).map(a => a.id)
if (lostSurvey.length) log(`no dossier for: ${lostSurvey.join(', ')} — their pages are left as they were`)
const live = RUN.filter((a, i) => surveyed[i])
const isLive = id => live.some(a => a.id === id)
const lostVerify = RUN.filter((a, i) => surveyed[i] && !surveyed[i].verify).map(a => a.id)
if (lostVerify.length) log(`no checker for: ${lostVerify.join(', ')} — their writers work from unchecked dossiers`)

// The plan needs every area's new topics at once: it merges duplicates and gives each new page one owner.
phase('Plan')
// The area's own id, never the one the reader reported: writers open the dossier by it.
const allTopics = surveyed.flatMap((s, i) => s ? s.new_topics.map(t => ({ ...t, from: RUN[i].id })) : [])
let plan = { new_pages: [], routed: [] }
if (allTopics.length) {
  const got = await run(`${FRAME}
Areas and the pages each owns (relative to ${A.wiki}); only those marked "writes" can take a new page or a topic:
${A.areas.map(a => `- ${a.id}${isLive(a.id) ? ' (writes)' : ''}: ${(a.pages || []).join(', ') || 'none'}`).join('\n')}

These topics were found in the code with no page saying them:
${allTopics.map(t => `- [${t.from}] ${t.topic} — suggested: ${t.suggested_page} — ${t.evidence}`).join('\n')}

List the wiki's pages yourself (${A.wiki}). Decide where each topic goes. Prefer an existing page; propose a new page only for a subsystem or concern a reader would look for by name and no page holds — merge duplicates across areas. Each new page gets a path inside the wiki that follows its folder scheme, a title, and one owner area (the one whose dossier holds most of its facts; never \`unmapped\`, which owns no pages — give its topics to the named area whose code they sit beside). Each topic that fits an existing page is routed to that page's owner. A new page must also be linked from a hub page (the wiki's front door or its section index): name that page in its \`hub\`; the link is routed to the hub's owner for you.`, {
    label: 'plan', phase: 'Plan',
    schema: {
      type: 'object',
      properties: {
        new_pages: {
          type: 'array',
          items: {
            type: 'object',
            properties: {
              path: { type: 'string', description: 'relative to the wiki folder' },
              title: { type: 'string' },
              owner: { type: 'string' },
              topics: { type: 'array', items: { type: 'string' } },
              hub: { type: 'string', description: 'the existing or new page that links it, relative to the wiki folder' },
            },
            required: ['path', 'title', 'owner', 'topics', 'hub'],
          },
        },
        routed: {
          type: 'array',
          items: {
            type: 'object',
            properties: { topic: { type: 'string' }, page: { type: 'string' }, owner: { type: 'string' }, from: { type: 'string' } },
            required: ['topic', 'page', 'owner', 'from'],
          },
        },
      },
      required: ['new_pages', 'routed'],
    },
  })
  if (got) plan = got
  else { log('plan: no result — new topics go unplaced, listed in the return'); plan = { new_pages: [], routed: [], failed: true, topics: allTopics } }
}
// Every page keeps one writer: a "new" page at a path some area already owns, or a second new
// page at one path, becomes topics routed to that page's owner; a routed topic goes to its
// page's owner, whatever the plan named. A path outside the wiki, or an owner that does not
// write, sends the page back to the session, never to a guess, and its hub link goes with it:
// the code routes each kept page's link, so a dropped page leaves no dangling one.
const orphanPages = []
const newPages = []
for (const p of plan.new_pages) {
  p.path = relPage(p.path)
  if (badPage(p.path)) { orphanPages.push(p); continue }
  if (pageOwner[p.path]) {
    log(`plan: new page ${p.path} is already ${pageOwner[p.path]}'s — its topics are routed there`)
    for (const t of p.topics) plan.routed.push({ topic: t, page: p.path, owner: pageOwner[p.path], from: p.owner })
    continue
  }
  if (!isLive(p.owner)) { orphanPages.push(p); continue }
  pageOwner[p.path] = p.owner
  newPages.push(p)
}
if (orphanPages.length) log(`plan: ${orphanPages.length} new page(s) outside the wiki or owned by no area that writes — returned unwritten`)
plan.new_pages = newPages
for (const p of newPages) if (p.hub) plan.routed.push({ topic: `link the new page ${p.path} (${p.title})`, page: p.hub, from: p.owner })
for (const r of plan.routed) { r.page = relPage(r.page); r.owner = pageOwner[r.page] }
const orphanRouted = plan.routed.filter(r => !r.owner || !isLive(r.owner))
if (orphanRouted.length) log(`plan: ${orphanRouted.length} routed topic(s) on pages no writing area owns — returned unplaced`)
plan.routed = plan.routed.filter(r => !orphanRouted.includes(r))
log(`plan: ${plan.new_pages.length} new page(s), ${plan.routed.length} topic(s) routed to existing pages`)

const WRITE_SCHEMA = {
  type: 'object',
  properties: {
    id: { type: 'string' },
    pages_changed: { type: 'array', items: { type: 'string' } },
    pages_created: { type: 'array', items: { type: 'string' } },
    changed_claims: {
      type: 'array',
      description: 'every claim written or changed, quoted as it now stands',
      items: { type: 'object', properties: { page: { type: 'string' }, quote: { type: 'string' } }, required: ['page', 'quote'] },
    },
    left_unverified: { type: 'array', items: { type: 'string' }, description: 'claims kept but not re-derived, marked so on the page' },
  },
  required: ['id', 'pages_changed', 'pages_created', 'changed_claims', 'left_unverified'],
}

const writePrompt = a => {
  const mine = plan.new_pages.filter(p => p.owner === a.id)
  const routed = plan.routed.filter(r => r.owner === a.id)
  const own = [...(a.pages || []), ...mine.map(p => p.path)]
  return `${FRAME}
${describeArea(a)}

You are this area's writer. You may edit only these pages, all relative to ${A.wiki}: ${own.join(', ') || '(none)'}. Other pages are other writers'; never touch them.
Write from the dossier ${dossier(a.id)}; where its checker's corrections disagree with the reader, the corrections win. Where a fact is in neither and you need it, derive it from the code yourself.
${mine.length ? `New pages to create:\n${mine.map(p => `- ${p.path} — ${p.title}: ${p.topics.join('; ')}`).join('\n')}\n` : ''}${routed.length ? `Topics routed to your pages (their facts are in the named area's dossier, ${A.work}/dossiers/<area>.md):\n${routed.map(r => `- ${r.page}: ${r.topic} (from ${r.from})`).join('\n')}\n` : ''}
Follow the page contract. ${MODE === 'refresh' ? 'Fix every stale claim, add what is new, remove what the code no longer has, and keep what is still true in its words.' : 'Write each page whole.'} On every page you touch, bring the sources footer and the verified date (${A.today}) and any line naming the commit read up to date; a claim you keep without re-deriving is marked as not verified since its old date, per the contract. Return every claim you wrote or changed, quoted.`
}

// Writers of other areas may still be creating their new pages while this area is checked and
// fixed (pipeline() holds no barrier between areas): a link to one is no finding here; the
// cross-page pass checks links once every writer is done.
const pendingNote = plan.new_pages.length
  ? `Pages other writers are creating in this run, which may not exist yet: ${plan.new_pages.map(p => p.path).join(', ')}. A link to one of them is not a finding.\n`
  : ''
const CHECK_SCHEMA = {
  type: 'object',
  properties: {
    id: { type: 'string' },
    checked: { type: 'integer' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          page: { type: 'string' },
          quote: { type: 'string' },
          verdict: { type: 'string', enum: ['wrong', 'unsupported', 'contract'] },
          right: { type: 'string', description: 'what the code shows, or what the contract needs' },
          evidence: { type: 'string' },
        },
        required: ['page', 'quote', 'verdict', 'right', 'evidence'],
      },
    },
  },
  required: ['id', 'checked', 'findings'],
}

const checkPrompt = (w, a) => `${FRAME}
${describeArea(a)}

You are the fact-checker for this area's writer, who changed ${w.pages_changed.length + w.pages_created.length} page(s): ${[...w.pages_changed, ...w.pages_created].join(', ') || 'none'}.
Re-derive from the code each of these claims, as they now stand (\`git diff\` in the wiki's repository shows the rest of what changed on tracked pages; a page created this run is untracked, so \`git diff\` omits it: read it whole):
${w.changed_claims.slice(0, 60).map(c => `- ${c.page}: ${c.quote}`).join('\n') || '- (none listed: read the diff)'}
${w.changed_claims.length > 60 ? `(and ${w.changed_claims.length - 60} more on these pages: check a spread of them)\n` : ''}${pendingNote}Then ${SAMPLE} claims on the same pages that the writer did not change, chosen where the code moved most. Also check each page against the contract (its required parts, links, sources footer, diagrams). Report only what is wrong, unsupported, or breaks the contract — each with the right value and evidence. Edit nothing.`

const FIX_SCHEMA = {
  type: 'object',
  properties: {
    id: { type: 'string' },
    applied: { type: 'integer' },
    refused: {
      type: 'array',
      items: { type: 'object', properties: { quote: { type: 'string' }, why: { type: 'string' } }, required: ['quote', 'why'] },
    },
  },
  required: ['id', 'applied', 'refused'],
}

const fixPrompt = (findings, a, own, pending = pendingNote) => `${FRAME}
${describeArea(a)}

You are this area's fixer. You may edit only these pages, all relative to ${A.wiki}: ${own.join(', ')}. ${pending}Apply these findings — but re-derive each from the code first: a finding can itself be wrong, and then you refuse it, with the evidence. Never smooth a real disagreement between two dated documents into one sentence; record it.
${findings.map((f, i) => `${i + 1}. [${f.verdict}] ${f.page}: "${f.quote}" → ${f.right} (${f.evidence})`).join('\n')}
Return how many you applied and each refusal with why.`

const ownedBy = id => [...(A.areas.find(a => a.id === id).pages || []), ...plan.new_pages.filter(p => p.owner === id).map(p => p.path)]

// An area with no page of its own and no topic routed to it (\`unmapped\`) has nothing to write.
const writers = live.filter(a => ownedBy(a.id).length || plan.routed.some(r => r.owner === a.id))
// A check finding on a page the area does not own goes to that page's owner in the Across pass,
// once every writer is done, never to this area's fixer.
const strays = []

phase('Write')
const written = await pipeline(
  writers,
  a => run(writePrompt(a), { label: `write:${a.id}`, phase: 'Write', schema: WRITE_SCHEMA }),
  (w, a) => w ? run(checkPrompt(w, a), { label: `check:${a.id}`, phase: 'Check', schema: CHECK_SCHEMA }).then(c => ({ write: w, check: c })) : null,
  (wc, a, i) => {
    if (!wc) return null
    if (!wc.check) return wc
    const own = ownedBy(a.id)
    const all = (wc.check.findings || []).map(f => ({ ...f, page: relPage(f.page) }))
    strays[i] = all.filter(f => !own.includes(f.page))
    const findings = all.filter(f => own.includes(f.page))
    if (!findings.length) return { ...wc, fix: { id: a.id, applied: 0, refused: [] } }
    return run(fixPrompt(findings, a, ownedBy(a.id)), { label: `fix:${a.id}`, phase: 'Fix', schema: FIX_SCHEMA }).then(f => ({ ...wc, fix: f }))
  },
)
// In writers' order, not the order checkers finished: a resume replays prompts it has seen.
const strayChecks = writers.flatMap((a, i) => strays[i] || [])
const lostWrite = writers.filter((a, i) => !written[i]).map(a => a.id)
if (lostWrite.length) log(`no write for: ${lostWrite.join(', ')} — resume the run to finish them`)
// A dead checker or fixer must not read as a clean area.
const lostCheck = writers.filter((a, i) => written[i] && !written[i].check).map(a => a.id)
const lostFix = writers.filter((a, i) => written[i] && written[i].check && !written[i].fix).map(a => a.id)
if (lostCheck.length) log(`no fact-check for: ${lostCheck.join(', ')} — their pages are written but unchecked`)
if (lostFix.length) log(`no fix for: ${lostFix.join(', ')} — their check findings are unapplied`)

// Across pages: needs every page written, so it waits for all of them.
phase('Across')
const ACROSS_SCHEMA = { // page: relative to the wiki folder, the one exception to FRAME's absolute paths
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          page: { type: 'string', description: 'relative to the wiki folder' },
          quote: { type: 'string' },
          verdict: { type: 'string', enum: ['wrong', 'unsupported', 'contract'] },
          right: { type: 'string' },
          evidence: { type: 'string' },
        },
        required: ['page', 'quote', 'verdict', 'right', 'evidence'],
      },
    },
    uncovered: { type: 'array', items: { type: 'string' }, description: 'things in the code no page holds, for the owner' },
  },
  required: ['findings', 'uncovered'],
}
const critics = await parallel([
  () => run(`${FRAME}
You are the consistency critic. Read every page of the wiki. Find each fact stated on more than one page — a count, a name, a status, a date, a commit — and every place two pages disagree, or a page's summary of another page no longer matches it. For each, settle the right value from the code and report every page that states it wrongly, each page named relative to ${A.wiki} (not absolute). Also report links between pages that no longer resolve. Edit nothing.`,
  { label: 'across:consistency', phase: 'Across', schema: ACROSS_SCHEMA }),
  () => run(`${FRAME}
You are the completeness critic. Read the dossiers in ${A.work}/dossiers/ and the pages. Report what a dossier's "New" section or its checker's corrections hold that no page now says (as uncovered, with evidence), and any page whose sources footer names a path that no longer exists in its source tree (as a finding, the page named relative to ${A.wiki}). Edit nothing.`,
  { label: 'across:completeness', phase: 'Across', schema: ACROSS_SCHEMA }),
])
const lostCritics = ['consistency', 'completeness'].filter((n, i) => !critics[i])
if (lostCritics.length) log(`no ${lostCritics.join(', ')} critic — that pass did not run`)
const across = critics.filter(Boolean).flatMap(c => c.findings).map(f => ({ ...f, page: relPage(f.page) }))
const uncovered = critics.filter(Boolean).flatMap(c => c.uncovered)
const byOwner = {}
const unowned = []
for (const f of [...across, ...strayChecks]) {
  const o = pageOwner[f.page]
  if (o) (byOwner[o] = byOwner[o] || []).push(f)
  else unowned.push(f)
}
if (unowned.length) log(`${unowned.length} cross-page finding(s) on pages no area owns — returned for the session`)
const acrossOwners = A.areas.map(a => a.id).filter(id => byOwner[id])
const acrossFixed = await parallel(acrossOwners.map(id => () =>
  run(fixPrompt(byOwner[id], A.areas.find(a => a.id === id), ownedBy(id), ''), { label: `across-fix:${id}`, phase: 'Across', schema: FIX_SCHEMA })))
const lostAcrossFix = acrossOwners.filter((id, i) => !acrossFixed[i])
if (lostAcrossFix.length) log(`no cross-page fix for: ${lostAcrossFix.join(', ')}`)

return {
  mode: MODE,
  areas: RUN.map((a, i) => {
    const s = surveyed[i]
    const w = written[writers.indexOf(a)]
    return {
      id: a.id,
      stale: s ? s.stale : null,
      confirmed: s ? s.confirmed : null,
      verify: s ? s.verify : null,
      pages_changed: w ? w.write.pages_changed : [],
      pages_created: w ? w.write.pages_created : [],
      left_unverified: w ? w.write.left_unverified : [],
      check_findings: w && w.check ? w.check.findings.length : null,
      fixed: w && w.fix ? w.fix.applied : null,
      refused: w && w.fix ? w.fix.refused : [],
    }
  }),
  plan: { ...plan, orphan_pages: orphanPages, orphan_routed: orphanRouted },
  across: { findings: across.length, from_checks: strayChecks.length, fixed: acrossFixed.filter(Boolean).reduce((n, f) => n + f.applied, 0), refused: acrossFixed.filter(Boolean).flatMap(f => f.refused), unowned },
  uncovered,
  lost: { survey: lostSurvey, verify: lostVerify, plan: plan.failed ? ['plan'] : [], write: lostWrite, check: lostCheck, fix: lostFix, critics: lostCritics, across_fix: lostAcrossFix },
}
