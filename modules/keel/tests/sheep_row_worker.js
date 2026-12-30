// A stand-in for sessionpipe's hook and worker (sheep_row.sh): what 0.22.0's worker.js takes from an event for the
// three harnesses the gate fronts. fromHook's id and transcript (only a string path is one), facts (a title is the
// transcript's first ask, for Claude Code its newest custom or AI title before that, learnt on every event but a tool's
// and kept), and runJob's turn text: read from the
// session's cursor on, at a turn's or session's end, only where the event names a transcript. Then its sweep: every
// `.json` job left in the queue is run, whatever its session. No filter by tier.
//   node sheep_row_worker.js <harness> <Event>   (STUB_STATE: where given.jsonl and outbox.jsonl go; STUB_PUT_BACK,
//   "<from>:<to>": a job another worker had off the queue, put back as this event starts, as 0.5.0 does; STUB_LOCK, a
//   file: while it stands another worker holds the session's lock, so this event goes back on its own queue, unsent)
const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert');
const {spawnSync} = require('node:child_process');
const [name, event] = process.argv.slice(2);
const EVENTS = {
  'codex': ['SessionStart', 'UserPromptSubmit', 'PreToolUse', 'PostToolUse', 'Stop', 'Interrupt', 'SessionEnd'],
  'claude-code': ['SessionStart', 'UserPromptSubmit', 'PreToolUse', 'PostToolUse', 'Stop', 'StopFailure', 'Notification', 'SessionEnd'],
  'antigravity': ['PreInvocation', 'PostInvocation', 'PostToolUse', 'Stop'],
};
assert((EVENTS[name] || []).includes(event), name + ' has no ' + event);
const raw = fs.readFileSync(0, 'utf8'), s = JSON.parse(raw), root = process.env.STUB_STATE;
const add = (file, row) => fs.appendFileSync(path.join(root, file), JSON.stringify(row) + '\n');
add('given.jsonl', {name, event, raw, at: Date.now(), dir: process.cwd(), pwd: process.env.PWD ?? null,
                    host: process.env.CLAUDE_CODE_HOST_SESSION_ID ?? null, project: process.env.CLAUDE_PROJECT_DIR ?? null,
                    state: process.env.SESSIONPIPE_STATE, git: process.env.GIT_DIR ?? null,
                    attended: process.env.CLAUDE_CODE_SESSION_ATTENDED ?? null,
                    daemon: fs.existsSync(process.env.SESSIONPIPE_SOCKET || path.join(root, 'control.sock'))});
if (process.env.STUB_PUT_BACK) fs.renameSync(...process.env.STUB_PUT_BACK.split(':'));
if (process.env.STUB_LOCK && fs.existsSync(process.env.STUB_LOCK)) {
  fs.mkdirSync(path.join(process.env.SESSIONPIPE_STATE, 'jobs'), {recursive: true});
  fs.writeFileSync(path.join(process.env.SESSIONPIPE_STATE, 'jobs', `${process.pid}.json`), JSON.stringify({harness: name, event, stdin: raw}));
  process.exit(0);
}
const ag = name === 'antigravity';
if (ag) process.stdout.write('{}\n');
const id = ag ? s.conversationId ?? s.session_id ?? s.sessionId : s.session_id ?? s.sessionId;
if (!id || (name === 'codex' && s.transcript_path === null)) process.exit(0);
const mapped = {
  SessionStart: ['session.started', {source: s.source ?? 'unknown'}],
  UserPromptSubmit: ['turn.started', {turn_id: s.turn_id, prompt_chars: s.prompt?.length}],
  PreToolUse: ['tool.started', {tool: s.tool_name, input: s.tool_input}],
  PostToolUse: ['tool.ended', {tool: s.tool_name ?? s.toolCall?.name, input: s.tool_input, output: s.tool_response}],
  PreInvocation: ['session.started', {source: 'unknown'}],
  Stop: ['turn.ended', {turn_id: s.turn_id, reason: 'stop'}],
  StopFailure: ['turn.ended', {turn_id: s.turn_id, reason: 'error', error: s.error}],
  Notification: ['attention.needed', {kind: s.notification_type}],
  Interrupt: ['turn.ended', {turn_id: s.turn_id, reason: 'interrupt'}],
  SessionEnd: ['session.ended', {reason: s.reason ?? 'other'}],
}[event];
if (!mapped) process.exit(0);
const file = ag ? s.transcriptPath : s.transcript_path;
const transcript = typeof file === 'string' ? file : undefined;
const factsFile = path.join(root, `${name}-${id}.facts.json`);
const facts = fs.existsSync(factsFile) ? JSON.parse(fs.readFileSync(factsFile, 'utf8')) : {session: {}, line: 0};
let lines = [];
if (transcript && fs.existsSync(transcript))
  lines = fs.readFileSync(transcript, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l));
const said = (j) => ag ? (['USER_INPUT', 'PLANNER_RESPONSE'].includes(j.type) ? j.content : '')
  : j.type === 'response_item' && j.payload?.type === 'message' ? j.payload.content.map((c) => c.text).join('\n')
  : typeof j.message?.content === 'string' ? j.message.content : '';
const asks = (j) => ag ? j.type === 'USER_INPUT' : name === 'codex' ? j.payload?.role === 'user' : j.type === 'user';
if (!['PreToolUse', 'PostToolUse', 'PostInvocation'].includes(event)) {
  const meta = lines.find((j) => j.type === 'session_meta')?.payload, first = lines.find(asks);
  if (meta?.cwd) facts.session.cwd = meta.cwd;
  if (first) facts.ask ??= said(first).split('\n')[0];
  const named = (type, key) => lines.filter((j) => j.type === type).at(-1)?.[key];
  const title = named('custom-title', 'customTitle') ?? named('ai-title', 'aiTitle') ?? facts.ask;
  if (transcript && title) facts.session.title = title;
}
const cwd = (ag ? s.workspacePaths?.[0] : s.cwd) ?? process.cwd();
const session = {...facts.session, id, cwd};
const line = (type, data) => add('outbox.jsonl', {type, harness: name, session, data});
line(...mapped);
if (transcript && /^(turn|session)\.ended$/.test(mapped[0]) && lines.slice(facts.line).some(said)) {
  line('turn.transcript', {text: lines.slice(facts.line).map(said).join('\n')});
  facts.line = lines.length;
}
fs.writeFileSync(factsFile, JSON.stringify(facts));
const jobs = path.join(process.env.SESSIONPIPE_STATE, 'jobs');
for (const f of fs.existsSync(jobs) ? fs.readdirSync(jobs).filter((n) => n.endsWith(".json")) : []) {
  const job = JSON.parse(fs.readFileSync(path.join(jobs, f), 'utf8'));
  fs.unlinkSync(path.join(jobs, f));
  spawnSync(process.execPath, [process.argv[1], job.harness, job.event], {input: job.stdin});
}
