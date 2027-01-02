/* decision.js — keel's decision component (helm-ui S8): the helm council's round-6 decision.js
   (docs/helm-council-2026-11-01/fable/r6/decision.js) on keel's own markup, served by decision_js() as window.KDC.
   The Course page's form owns the answers: each decision's hidden `#ans-D<n>` box is what Save, Copy and the
   draft read, as before S8. This file owns what the owner sees and presses:
   - one answer per question: a letter, a marked set, or words; words replacing a pick offer to become a note
     beside it, only on the owner's tap (keel-answer-shapes S3, D1-D);
   - the guard: a one-way pick (tier irreversible or held) waits for its confirm, inline, Return again or the
     button; R takes a plain pick, or a conditional one as written (`= recommended`: the builder settles its
     condition), never a reopened, unmarked or absent one; Accept all takes
     every one-letter or one-set, unconditional `Reversible: yes` pick, then offers the irreversible ones behind one confirm
     (actions D1, answered C); a held or the owner's own is never taken in bulk;
   - the keys: ↓ ↑ walk the visual rows of a question's buttons to the nearest by x, and only from the last row
     (or the first) on to the next question; ← → across a row and on in reading order, the words last; J K
     question to question; Return chooses the ringed option and Return again confirms; R the recommended; A–F
     direct; Esc cancels a confirm, else lets go; ⌘↩ (Ctrl+↩) saves;
   - the mode switch: what each skipper mode would take, a decision it takes folded to two lines on this page.
     The run keeps the mode helm gave it: the switch is this browser's, kept per doc. */
(function () {
  'use strict';
  var KDC = window.KDC = {};
  /* a words edit's prior pick, per question element: never a DOM attribute, which helm's redraw strips between
     keystrokes (its reconcile drops every attribute the new markup lacks), so a typed letter never becomes it */
  var KEPT = typeof WeakMap === 'function' ? new WeakMap() : null;
  function keptOf(s) { return KEPT ? KEPT.get(s) : s._kdcKept; }
  function keep(s, v) { if (KEPT) { if (v === undefined) KEPT.delete(s); else KEPT.set(s, v); } else s._kdcKept = v; }
  KDC.kept = keptOf;
  var REC_TAKEN = /^=\s*recommended(?:\s*\(accept all\))?$/i;
  KDC.ACCEPT_ALL = '= recommended (accept all)';
  KDC.MODES = ['ask', 'auto', 'dnd', 'yolo'];
  KDC.TAKES = { ask: [], auto: ['safe'], dnd: ['safe', 'irreversible'], yolo: ['safe', 'irreversible', 'held'] };
  /* plain yolo as keel's yolo() runs it: an unmarked pick taken too, and nothing at all while an open decision is
     reopened, conditional or has no pick (all or nothing: the run stops, writing none) */
  KDC.YOLO_STOPS = ['reopened', 'conditional', 'no pick', 'no set'];
  KDC.MODE_SAYS = { ask: 'nothing answers but you', auto: 'takes the safe picks (helm\'s default mode)', dnd: 'takes safe and irreversible picks; holds money, deletion, publish, a third party',
                    yolo: 'takes every plain pick, unmarked ones too; while one is reopened, conditional or has no pick, takes nothing' };
  /* a page of several docs (helm's board, helm-ui S11) gives each question an id of its own (`data-id`) and its number
     to show (`data-n`), and its mode per question (`modeOf`): the Course page gives neither and keeps one mode */
  var cfg = { changed: function () {}, save: function () {}, flash: function () {}, slug: '', mode: 'ask', modeOf: null, peers: null };
  var nm = function (s) { return s.dataset.n || s.dataset.id; };
  var modeOf = function (s) { return (cfg.modeOf && cfg.modeOf(s)) || mode; };
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  var vis = function (el) { return el.offsetParent !== null || el.getClientRects().length > 0; };
  KDC.pending = null;   // {id, letter}: a one-way pick waiting for its confirm
  var unfolded = {}, mode = 'ask';

  KDC.items = function () { return Array.prototype.slice.call(document.querySelectorAll('.dq[data-item]')); };
  function sec(id) { return $('card-' + id); }
  function box(s) { return $('ans-' + s.dataset.id); }
  function words(s) { return $('free-' + s.dataset.id); }
  function letters(s) { return Array.prototype.map.call(s.querySelectorAll('button.opt[data-letter]'), function (b) { return b.dataset.letter; }); }
  function optText(s, l) { var b = s.querySelector('button.opt[data-letter="' + l + '"] .ot'); return b ? b.textContent : ''; }
  /* the letter an answer box holds: a lone letter of the options, the recommendation's marker, or a resolved relay */
  KDC.chosen = function (s, v) {
    v = (v || '').trim();
    if (REC_TAKEN.test(v)) return s.dataset.rec || null;
    if (s.dataset.picked && v === (s.dataset.answer || '').trim()) return s.dataset.picked;
    return /^[A-Z]$/.test(v) && letters(s).indexOf(v) >= 0 ? v : null;
  };
  // a conditional's tier is yours; its data-oneway (`held:<class>`, `irreversible`) says what its take does (course-priority);
  // `unmarked` (no Reversible line) is no one-way class: R refuses that one (takeRec)
  KDC.oneWay = function (s) { return s.dataset.tier === 'irreversible' || s.dataset.tier === 'held' || (!!s.dataset.oneway && s.dataset.oneway !== 'unmarked'); };
  /* A decision marked `Pick: any` takes a set. Its box holds the letters in listed order
     (`A + C`), `none` for the empty set, or the recommendation's marker; anything else is the owner's own words. */
  function multi(s) { return s.dataset.pick === 'any'; }
  function recSet(s) { var r = s.dataset.rec || ''; return r === 'none' ? [] : r ? r.split(/\s*\+\s*/) : null; }
  function noneBtn(s) { return s.querySelector('button.opt[data-none]'); }
  /* a typed set's letters (upper case, as written) or [] for "none", by S2's walk; null for anything else. `(A) + (C)`,
     `A + C___` and `a, c` before a tab stay words, as S2 reads them; keel's bare page holds the same walk (bareSet) */
  function readSet(t) {
    if (/\uFEFF/.test(t || '')) return null;   // whitespace to JS, a character to S2's Python: never a set
    t = (t || '').trim();
    if (/^none(?:\s+of\s+(?:them|these|the\s+above))?[ .!]*$/i.test(t)) return [];
    var L = /[*_]{0,2}([A-Za-z])[*_]{0,2}(?![\w'’]|-\w)/y, S = /\s*(?:,\s*and\b|,|\+|&|\band\b)\s*/iy, C = /[*_)\]]*/y;
    var i = /^[\s(\[*_]*/.exec(t)[0].length, p = [], e;
    for (;;) {
      L.lastIndex = i; var m = L.exec(t); if (!m) return null;
      p.push(m[1]); e = L.lastIndex; S.lastIndex = e;
      var j = S.exec(t), n = null; if (j) { L.lastIndex = S.lastIndex; n = L.exec(t); }
      // S2's pronoun break: an `I` before a lower-case word or an apostrophe ends the run, unless a capital follows its joiner
      if (m[1] === 'I' && !(n && /[A-Z]/.test(n[1])) && /^[*_]*(?:\s+[a-z]|['’])/.test(t.slice(m.index + m[0].search(/[A-Za-z]/) + 1))) return null;
      if (!n) break;
      i = S.lastIndex;
    }
    C.lastIndex = e; C.exec(t);
    return /^[ .!]*$/.test(t.slice(C.lastIndex)) ? p.map(function (x) { return x.toUpperCase(); }) : null;
  }
  KDC.chosenSet = function (s, v) {
    var raw = v || '';   // readSet judges the text untrimmed: JS trims what S2 keeps (U+FEFF)
    v = raw.trim();
    if (!v) return null;
    if (REC_TAKEN.test(v)) return recSet(s);
    // S2 read the initial answer's full grammar; do not reinterpret its relays or closed tails here.
    if (v === s.dataset.answer) return s.dataset.set ? (s.dataset.set === 'none' ? [] : s.dataset.set.split(' + ')) : null;
    // S2's closed forms, no wider: the text walked as S2's _set_lead walks it (SET_OPEN_RE, SET_LETTER_RE with its
    // lookahead, SET_SEP_RE, SET_CLOSE_RE), then only spaces, full stops and `!`; "none of these" too
    var parts = readSet(raw), all = letters(s);
    if (!parts || !parts.every(function (p, i) { return all.indexOf(p) >= 0 && parts.indexOf(p) === i; })) return null;
    return all.filter(function (l) { return parts.indexOf(l) >= 0; });
  };
  /* a pick the box holds, as words for a person: `B`, `A + C`, `none of them` */
  function pickWords(s, v) {
    if (multi(s)) { var set = KDC.chosenSet(s, v); return set === null ? '' : set.length ? set.join(' + ') : 'none of them'; }
    return KDC.chosen(s, v) || '';
  }

  /* the page as the box says: the picked row, the words row, answered */
  KDC.sync = function (s) {
    var v = box(s).value, c = KDC.chosen(s, v), w = words(s), mine = !c && !REC_TAKEN.test(v.trim()) ? v : '';
    if (multi(s)) {
      var set = KDC.chosenSet(s, v);
      mine = set === null && !REC_TAKEN.test(v.trim()) ? v : '';
      Array.prototype.forEach.call(s.querySelectorAll('button.opt[data-letter]'), function (b) {
        var on = !!set && set.indexOf(b.dataset.letter) >= 0; b.classList.toggle('pick', on); });
      var nb = noneBtn(s), none = !!set && !set.length;
      if (nb) nb.classList.toggle('pick', none);
      Array.prototype.forEach.call(s.querySelectorAll('button.opt.chk'), function (b) {
        var label = b.classList.contains('pick') ? 'Ticked' : 'Not ticked', mark = b.querySelector('.box');
        if (mark) { mark.title = label; mark.querySelector('.sr').textContent = label; }
      });
    } else
    Array.prototype.forEach.call(s.querySelectorAll('button.opt[data-letter]'), function (b) { b.classList.toggle('pick', b.dataset.letter === c); });
    var kp = s.querySelector('.keep');
    if (kp) {   // the words took a pick's place: offer to keep both, the words as a note
      var kept = keptOf(s) || '';
      kp.hidden = !(kept && mine.trim());
      var kw = esc(pickWords(s, kept) || (REC_TAKEN.test(kept) ? 'the recommendation' : kept));
      if (!kp.hidden) kp.innerHTML = '<span>Your words replaced <b>' + kw + '</b>.</span>' +
        '<button type="button" class="btn sm go" data-act="keepnote">Keep ' + kw + ' — save the words as a note</button>';
    }
    if (w && document.activeElement !== w) {
      if (w.value !== mine) w.value = mine;
      // the words edit ended on a pick (a letter or set typed, then the row let go): forget the pick it replaced, so a
      // later edit offers, and its clearing restores, the pick on screen, never an older one
      if (!mine.trim() && v.trim() && keptOf(s) !== undefined) keep(s);
    }
    if (w) w.closest('.opt').classList.toggle('pick', !!mine.trim());
    s.classList.toggle('answered', !!v.trim());
    s.classList.toggle('cond-taken', s.dataset.cls === 'conditional' && REC_TAKEN.test(v.trim()));
    var p = KDC.pending;
    s.classList.toggle('confirming', !!(p && p.id === s.dataset.id));
  };
  KDC.syncAll = function () { KDC.items().forEach(KDC.sync); applyMode(); };

  function confirmHTML(s, l, rec) {
    var ow = (s.dataset.oneway || '').split(':'), tier = ow[0] || s.dataset.tier, cls = ow[0] ? ow[1] || '' : s.dataset.cls;
    var word = tier + (cls ? ' · ' + cls : ''), t = l && l !== 'none' ? optText(s, l) : '';
    var what = l === 'none' ? 'You chose none of them.' : l ? 'You chose ' + l + ' — “' + esc(t.slice(0, 90)) + (t.length > 90 ? '…' : '') + '”.' : 'You chose the recommendation.';
    if (multi(s)) {   // say what the tap does: a tick of a ticked row takes it away
      var now = KDC.chosenSet(s, box(s).value), off = !!now && (l === 'none' ? !now.length : now.indexOf(l) >= 0);
      // Take and R write the recommendation whatever the boxes hold: say that, never a tick (the build review's round 2)
      what = (rec || !l ? 'You take the recommendation: ' + esc(pickWords(s, '= recommended') || s.dataset.rec || 'as written') :
        (off ? 'You untick ' : 'You tick ') +
        (l === 'none' ? '“None of these”' : l + (t ? ' — “' + esc(t.slice(0, 90)) + (t.length > 90 ? '…' : '') + '”' : ''))) +
        '. Asked once: after this, tick and untick freely.';
    }
    return '<div class="cw"><b>' + esc(word.charAt(0).toUpperCase() + word.slice(1)) + '.</b> ' +
      (tier === 'held' ? 'A mode short of yolo holds this pick (' + esc(cls) + '). ' : 'The doc marks this decision one-way: a revert does not undo it. ') + what +
      '</div><div class="btns"><button type="button" class="btn sm" data-act="cancel">Cancel <span class="k">esc</span></button>' +
      '<button type="button" class="btn sm go" data-act="confirm">Confirm ' + (l || 'it') + ' <span class="k">⏎</span></button></div>';
  }
  /* a letter (or null for the recommendation's marker) into the box; a one-way pick asks first */
  KDC.pick = function (s, l, how) {
    how = how || {};
    if (multi(s) && !how.rec && l !== 'none' && letters(s).indexOf(l) < 0) return 'refused';
    if (multi(s) && s.dataset.confirmed) how.confirmed = true;   // a one-way pick-any asks once, not per tick
    if (KDC.oneWay(s) && !how.confirmed) {
      var was = KDC.pending && KDC.pending.id !== s.dataset.id ? sec(KDC.pending.id) : null;
      KDC.pending = { id: s.dataset.id, letter: l, rec: !!how.rec };
      if (was) KDC.sync(was);   // one confirm on the page: the decision asked before lets its box go
      if (s.classList.contains('folded')) { unfolded[s.dataset.id] = 1; applyMode(); }   // a confirm is never asked out of sight
      s.querySelector('.confirm').innerHTML = confirmHTML(s, l, !!how.rec);
      KDC.sync(s); return 'confirm';
    }
    KDC.pending = null;
    keep(s);
    if (multi(s)) s.dataset.confirmed = '1';
    if (multi(s) && !how.rec) {   // a tick toggles its letter; none clears the letters, and unticks itself
      var set = KDC.chosenSet(s, box(s).value), cur = set || [], was = set !== null && !set.length, next;
      if (l === 'none') next = was ? null : [];
      else { next = cur.slice(); var at = next.indexOf(l); if (at >= 0) next.splice(at, 1); else next.push(l);
             next = letters(s).filter(function (x) { return next.indexOf(x) >= 0; }); if (!next.length) next = null; }
      box(s).value = next === null ? '' : next.length ? next.join(' + ') : 'none';
      if (words(s)) words(s).value = '';
      KDC.sync(s); cfg.changed();
      return 'ticked';
    }
    box(s).value = how.rec ? '= recommended' : l;
    if (words(s)) words(s).value = '';
    KDC.sync(s); cfg.changed();
    if (window.FX && window.FX.light) setTimeout(function () { window.FX.light(s.querySelector('.opt.pick')); }, 20);
    return multi(s) ? 'ticked' : 'picked';
  };
  KDC.confirm = function () {
    var p = KDC.pending; if (!p) return null;
    var s = sec(p.id); KDC.pending = null;
    return KDC.pick(s, p.letter, { confirmed: true, rec: p.rec });
  };
  KDC.cancel = function () { var p = KDC.pending; KDC.pending = null; if (p) KDC.sync(sec(p.id)); };
  /* R and the card's Take: a plain pick, or a conditional as written — the refusals say why */
  KDC.takeRec = function (s) {
    var cls = s.dataset.cls;
    // a conditional pick ("A if X, else B"; "none until <probe>") is taken as written: the box holds the
    // recommendation's marker, and the builder runs the probe and applies the branch it names; a one-way one
    // (data-oneway) asks for its confirm first, as a one-way letter does
    // an unmarked one (data-oneway `unmarked`) is refused as an unmarked plain pick is: nothing says what taking it does
    if (s.dataset.tier === 'yours' && cls === 'conditional' && s.dataset.oneway !== 'unmarked') return KDC.pick(s, null, { rec: true });
    if (cls === 'conditional') cls = 'unmarked';
    if (s.dataset.tier === 'yours') {
      cfg.flash(cls === 'pre-filled' ? nm(s) + '\'s answer is pre-filled with its recommendation: leave it, or write your own; Back to the recommendation restores it.' :
        cls === 'reopened' ? 'R refuses a reopened decision: its recommendation was challenged.' :
        cls === 'unmarked' ? 'R refuses ' + nm(s) + ': its Reversible line is missing.' :
        cls === 'no tier' ? 'R refuses ' + nm(s) + ': the board could not read its tier; choose it yourself, or open the doc.' :
        'R has nothing to take: ' + nm(s) + ' has no recommended pick.', 'Yours');
      return 'refused';
    }
    return KDC.pick(s, s.dataset.rec || null, { rec: true });
  };
  KDC.free = function (s) {   // the words row: typed words are the answer at once, and the letter goes
    var w = words(s); if (!w) return;
    var v = box(s).value;
    // Presence marks a words edit even when it began without a pick; later keystrokes cannot become its prior pick.
    // A conditional taken as written has no letter to name, and its marker is still the pick.
    if (keptOf(s) === undefined) keep(s, pickWords(s, v) || REC_TAKEN.test(v.trim()) ? v.trim() : '');
    unfolded[s.dataset.id] = 1; KDC.pending = null;
    // words deleted: restore the pick or the empty state, unless the host says the question moved meanwhile (cfg.restore)
    if (!w.value.trim()) { var was = keptOf(s); box(s).value = was && cfg.restore ? cfg.restore(s, was) : was; keep(s); }
    else box(s).value = w.value;
    KDC.sync(s); cfg.changed();
  };
  /* the words, kept as a note under the decision; the pick they replaced, back in the box */
  KDC.keepNote = function (s) {
    var w = words(s), kept = keptOf(s); if (!w || !kept) return;
    // Save the words first: a host with no note adapter cannot silently discard them.
    if (!cfg.note || cfg.note(s, w.value) === false) return;
    w.value = ''; box(s).value = kept; keep(s);
    KDC.sync(s); cfg.changed();
  };

  /* Accept all: the safe one-letter picks at once; the irreversible ones behind one confirm; done() saves */
  KDC.acceptAll = function (done) {
    var safe = [], irr = [], left = 0;
    KDC.items().forEach(function (s) {
      if (s.dataset.shape !== 'new' || box(s).value.trim()) return;
      if (s.dataset.rec && s.dataset.tier === 'safe') safe.push(s);
      else if (s.dataset.rec && s.dataset.tier === 'irreversible') irr.push(s);
      else left++;
    });
    safe.forEach(function (s) { box(s).value = KDC.ACCEPT_ALL; KDC.sync(s); });
    if (safe.length) cfg.changed();
    var ta = $('takeall'), took = 'Took ' + safe.length + ' safe pick' + (safe.length === 1 ? '' : 's') + '.';
    var note = left ? took + ' ' + left + ' left for you: held, the owner\'s own (conditional, unmarked, reopened), or with no recommendation that is one letter or one set.' : '';
    if (!irr.length || !ta) { done(safe.length, note); return safe.length; }
    ta.innerHTML = '<span class="tw">' + took + ' <b>Also the ' + irr.length + ' irreversible?</b> ' + irr.map(function (s) {
      var t = optText(s, s.dataset.rec); return esc(nm(s)) + ' → ' + esc(s.dataset.rec) + (t ? ': ' + esc(t.slice(0, 60)) + (t.length > 60 ? '…' : '') : ''); }).join(' · ') +
      '</span><button type="button" class="btn sm" data-act="notnow">Not now</button><button type="button" class="btn sm go" data-act="takeirr">Take ' + irr.length + ' irreversible</button>';
    ta.hidden = false;
    KDC._irr = { list: irr.map(function (s) { return s.dataset.id; }), done: done, n: safe.length, note: note };
    return 'asked';
  };
  KDC.takeIrr = function (yes) {
    var q = KDC._irr; if (!q) return; KDC._irr = null; $('takeall').hidden = true;
    if (yes) { q.list.forEach(function (id) { var s = sec(id); if (!box(s).value.trim()) { box(s).value = KDC.ACCEPT_ALL; if (multi(s)) s.dataset.confirmed = '1'; KDC.sync(s); } }); cfg.changed(); }
    q.done(q.n + (yes ? q.list.length : 0), yes ? q.note : (q.note ? q.note + ' ' : '') + 'Not now: ' + q.list.length + ' irreversible left.');
  };

  /* the mode switch: this browser's per doc; a decision the mode takes folds, until opened */
  // a question helm's board marks answered elsewhere (data-elsewhere: its Course page's Save, or a board Save its writer took)
  // is no open one, though its box is empty here: no mode folds it as taken, and yolo's stop never counts it (read through
  // dataset, which decision.sh's Node stub carries too; it has no hasAttribute)
  function open_(s) { return s.dataset.shape === 'new' && !box(s).value.trim() && !(s.dataset && s.dataset.elsewhere); }
  /* with a question, its own doc's questions (cfg.peers: the board's), else the page's */
  KDC.yoloStopped = function (q) { return (q && cfg.peers ? cfg.peers(q) : KDC.items()).some(function (s) { return open_(s) && KDC.YOLO_STOPS.indexOf(s.dataset.cls) >= 0; }); };
  KDC.takes = function (s, m) {
    m = m || modeOf(s);
    if (m === 'yolo') return !KDC.yoloStopped(s) && (KDC.TAKES.yolo.indexOf(s.dataset.tier) >= 0 || s.dataset.cls === 'unmarked');
    return KDC.TAKES[m].indexOf(s.dataset.tier) >= 0;
  };
  function applyMode() {
    KDC.items().forEach(function (s) {
      var taken = open_(s) && KDC.takes(s) && !unfolded[s.dataset.id];
      s.classList.toggle('folded', taken);
      var who = s.querySelector('.fold .who');
      var sm = modeOf(s);
      if (who) { who.className = 'who ' + sm; who.textContent = sm + ' takes ' + (s.dataset.rec || 'the pick'); }
    });
    Array.prototype.forEach.call(document.querySelectorAll('.cmode .modes button[data-mode]'), function (b) { b.classList.toggle('on', b.dataset.mode === mode); });
    if ($('mode-says')) $('mode-says').textContent = (mode === 'yolo' && KDC.yoloStopped() ? 'yolo stops at this doc, taking nothing: a decision is reopened, conditional or has no pick' : KDC.MODE_SAYS[mode]) +
      ' — on this page only; the run keeps the mode helm gave it.';
  }
  KDC.setMode = function (m) {
    if (KDC.MODES.indexOf(m) < 0) return;
    mode = m; unfolded = {};
    try { localStorage.setItem('keel-mode:' + cfg.slug, m); } catch (e) { /* storage off */ }
    applyMode();
  };
  KDC.mode = function () { return mode; };
  KDC.applyMode = function () { applyMode(); };   // a page that redraws its questions (helm's board) folds them again
  KDC.isUnfolded = function (id) { return !!unfolded[id]; };
  // a page with a mode per doc (helm's board) refolds that doc's questions when its mode changes, as setMode refolds the page's
  KDC.refold = function (ids) { (ids || []).forEach(function (id) { delete unfolded[id]; }); };

  /* ── keys: the board's controller, on this page's decisions ── */
  var K = KDC.K = { i: -1, kopt: null };
  K.cur = function () { return KDC.items().filter(vis)[K.i] || null; };
  K.buttons = function (s) { return Array.prototype.slice.call(s.querySelectorAll('button.opt[data-letter], button.opt[data-none], .opt.free')).filter(vis); };
  K.keyOf = function (b) { return b.classList.contains('free') ? 'free' : b.dataset.none ? 'none' : b.dataset.letter; };
  K.btn = function (s, k) { return k === 'free' ? s.querySelector('.opt.free') : k === 'none' ? noneBtn(s) : k == null ? null : s.querySelector('button.opt[data-letter="' + k + '"]'); };
  /* the buttons grouped into the rows the eye sees: a new row wherever a button starts lower */
  K.rows = function (s) {
    var rows = [];
    K.buttons(s).forEach(function (b) {
      var r = b.getBoundingClientRect(), row = null;
      for (var i = 0; i < rows.length; i++) if (Math.abs(rows[i].top - r.top) < 8) { row = rows[i]; break; }
      if (!row) { row = { top: r.top, items: [] }; rows.push(row); }
      row.items.push({ k: K.keyOf(b), x: r.left + r.width / 2 });
    });
    rows.sort(function (a, b) { return a.top - b.top; });
    rows.forEach(function (r) { r.items.sort(function (a, b) { return a.x - b.x; }); });
    return rows;
  };
  K.order = function (s) { var o = []; K.rows(s).forEach(function (r) { r.items.forEach(function (it) { o.push(it.k); }); }); return o; };
  /* the ring: the focused decision, the ringed button, the browser's focus kept on it so Return and the ring agree */
  K.focus = function (s, k, scroll) {
    var all = KDC.items().filter(vis);
    var p = KDC.pending;
    if (p && (!s || p.id !== s.dataset.id || (k != null && k !== p.letter))) KDC.cancel();
    KDC.items().forEach(function (x) { if (x !== s) x.classList.remove('focus'); });
    Array.prototype.forEach.call(document.querySelectorAll('.dq .kfocus'), function (x) { x.classList.remove('kfocus'); });
    K.i = all.indexOf(s); K.kopt = k == null ? null : k;
    if (!s) return;
    s.classList.add('focus');
    var b = K.btn(s, K.kopt), a = document.activeElement;
    if (b) b.classList.add('kfocus');
    if (!(a && /^(TEXTAREA|INPUT|SELECT)$/.test(a.tagName))) {
      var t = b && b.classList.contains('free') ? null : b;
      // a control focused elsewhere (a mode, Save, Accept all) lets go too, or Return would press it again
      try { if (t) t.focus({ preventScroll: true }); else if (a && a !== b && a !== document.body && a.blur && (!s.contains(a) || (a.closest && a.closest('.dq .opt')))) a.blur(); } catch (e) { /* gone */ }
    }
    if (scroll === false) return;
    // keel's save strip (#kbar, sticky at the bottom; the board does not load this file): a decision
    // scrolled into view stops above its top, wherever the page lifts it (spacesheep's corners lift it 80 px on a phone)
    var r = (b || s).getBoundingClientRect(), top = 16, bottom = innerHeight - 16, kb = document.getElementById('kbar');
    if (kb && kb.offsetHeight) bottom = Math.min(bottom, kb.getBoundingClientRect().top - 16);
    if (!b) r = { top: r.top, bottom: Math.min(r.bottom, r.top + innerHeight * 0.6) };
    if (r.top < top) scrollBy(0, r.top - top - 8); else if (r.bottom > bottom) scrollBy(0, r.bottom - bottom + 8);
  };
  K.release = function () { KDC.pending = null; KDC.items().forEach(function (x) { x.classList.remove('focus'); KDC.sync(x); }); K.focus(null); K.i = -1; };
  /* J K: question to question, nothing ringed */
  K.move = function (d) {
    var it = KDC.items().filter(vis); if (!it.length) return;
    var j = K.cur() ? Math.max(0, Math.min(it.length - 1, K.i + d)) : (d > 0 ? 0 : it.length - 1);
    KDC.cancel(); K.focus(it[j], null);
  };
  /* ↓ ↑ from the last row (or the first) on to the next decision: its first row going down, its last going up */
  K.step = function (d) {
    var it = KDC.items().filter(vis); if (!it.length) return false;
    var j;
    if (K.cur()) j = K.i + d;
    else {   // nothing ringed: the first decision in view going down, the last going up; none in view, the page scrolls
      var seen = it.filter(function (x) { var r = x.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; });
      if (!seen.length) return false;
      j = it.indexOf(d > 0 ? seen[0] : seen[seen.length - 1]);
    }
    if (j < 0 || j >= it.length) return false;
    KDC.cancel();
    K.focus(it[j], null, false);   // focused first: the words row shows only on the focused question, and is a row then
    var rows = K.rows(it[j]), r = rows.length ? (d > 0 ? rows[0] : rows[rows.length - 1]) : null;
    K.focus(it[j], r ? r.items[0].k : null);
    return true;
  };
  K.vert = function (d) {   // false: nothing to move to, so the key is the page's (it scrolls)
    var s = K.cur(); if (!s) return K.step(d);
    var rows = K.rows(s);
    if (K.kopt == null) { if (d > 0 && rows.length) { K.focus(s, rows[0].items[0].k); return true; } return K.step(d); }
    var at = null;
    rows.forEach(function (r, i) { r.items.forEach(function (it, j) { if (it.k === K.kopt) at = [i, j]; }); });
    if (!at) return K.step(d);
    var ri = at[0] + d;
    if (ri >= 0 && ri < rows.length) {
      var x = rows[at[0]].items[at[1]].x, best = rows[ri].items[0];
      rows[ri].items.forEach(function (c) { if (Math.abs(c.x - x) < Math.abs(best.x - x)) best = c; });
      K.focus(s, best.k); return true;
    }
    return K.step(d);
  };
  /* ← → across a row and on in reading order, the words last */
  K.across = function (d) {
    var s = K.cur(); if (!s) return;
    var a = K.order(s); if (!a.length) return;
    var j = a.indexOf(K.kopt);
    j = j < 0 ? (d > 0 ? 0 : a.length - 1) : Math.max(0, Math.min(a.length - 1, j + d));
    K.focus(s, a[j]);
  };
  /* on to the next decision still owed, after a pick the keys made */
  K.advance = function (s) {
    setTimeout(function () {
      var it = KDC.items().filter(vis), i = it.indexOf(s);
      for (var j = i + 1; j < it.length; j++) if (!box(it[j]).value.trim() && !it[j].classList.contains('folded')) { K.focus(it[j], null); return; }
    }, 160);
  };
  K.choose = function (s, k) {
    if (k === 'free') { var w = words(s); if (w) { w.closest('.opt').classList.add('open'); w.focus(); } return; }
    K.focus(s, k, false);
    if (KDC.pick(s, k) === 'picked') K.advance(s);   // a tick (pick any) stays on its question: more may follow
  };
  K.handle = function (e) {
    var t = e.target, t0 = (e.composedPath && e.composedPath()[0]) || t, mod = e.metaKey || e.ctrlKey, k = e.key;
    var typing = !!t0 && (/^(TEXTAREA|INPUT|SELECT)$/.test(t0.tagName || '') || !!t0.isContentEditable);
    if (mod && k === 'Enter') { e.preventDefault(); cfg.save(); return; }
    if (t && t.closest && t.closest('video, audio')) return;   // the reel's native play and seek keys
    if (typing) {
      if (k === 'Escape') { e.preventDefault(); t.blur(); }
      if (k === 'Enter' && !e.shiftKey && t.id && t.id.indexOf('free-') === 0) { e.preventDefault(); t.blur(); }
      return;
    }
    if (mod || e.altKey) return;
    var s = K.cur();
    var nb = t && t.closest && t !== document.body ? t.closest('button, a, summary, [role="button"]') : null;   // a summary: a step card's fold (keel-requirements S1)
    if (nb && (k === 'Enter' || k === ' ')) {
      var host = nb.closest('.dq[data-item]');
      if (!(host && nb.matches('button.opt[data-letter], button.opt[data-none], .opt.free') && k === 'Enter')) return;   // any other control keeps its own keys
      e.preventDefault(); if (e.repeat) return;   // a held Return or R acts once: only a new press confirms, or picks the next
      K.i = KDC.items().filter(vis).indexOf(host);
      if (KDC.pending && KDC.pending.id === host.dataset.id) { if (KDC.confirm() === 'picked') K.advance(host); return; }
      K.choose(host, K.keyOf(nb)); return;
    }
    if (k === 'ArrowDown' || k === 'ArrowUp') { if (K.vert(k === 'ArrowDown' ? 1 : -1)) e.preventDefault(); return; }
    if (k === 'j' || k === 'J') { e.preventDefault(); K.move(1); return; }
    if (k === 'k' || k === 'K') { e.preventDefault(); K.move(-1); return; }
    if ((k === 'ArrowRight' || k === 'ArrowLeft') && s) { e.preventDefault(); K.across(k === 'ArrowRight' ? 1 : -1); return; }
    if (k === 'Escape') { if (!s) return; e.preventDefault(); if (KDC.pending) { KDC.cancel(); return; } K.release(); return; }
    if (!s) return;
    // a folded decision opens first: Return, R or a letter on it only unfolds it, so nothing is picked unseen
    if (s.classList.contains('folded') && (k === 'Enter' || k === 'r' || k === 'R' || /^[a-fA-F]$/.test(k))) {
      e.preventDefault(); unfolded[s.dataset.id] = 1; applyMode(); K.focus(s, null); return;
    }
    if (k === 'Enter') {
      e.preventDefault(); if (e.repeat) return;
      if (KDC.pending && KDC.pending.id === s.dataset.id) { if (KDC.confirm() === 'picked') K.advance(s); return; }
      if (K.kopt == null) { K.focus(s, s.dataset.rec && K.btn(s, s.dataset.rec) ? s.dataset.rec : K.order(s)[0]); return; }
      K.choose(s, K.kopt); return;
    }
    if ((k === 'r' || k === 'R') && !e.shiftKey) {
      e.preventDefault(); if (e.repeat) return;
      var rec = s.dataset.rec || null;
      K.focus(s, multi(s) && rec && rec !== 'none' ? recSet(s)[0] : rec, false);
      if (KDC.takeRec(s) === 'picked') K.advance(s); return;
    }
    if (/^[a-fA-F]$/.test(k) && !e.shiftKey) {
      var l = k.toUpperCase();
      if (letters(s).indexOf(l) >= 0) { e.preventDefault(); K.choose(s, l); }
    }
  };

  /* clicks: an option picks (a one-way one asks), the words row opens, the confirm's and Accept all's buttons answer */
  KDC.click = function (b) {
    var s = b.closest('.dq[data-item]'); if (!s) return;
    var l = b.dataset.none ? 'none' : b.dataset.letter;
    if (KDC.pending && KDC.pending.id === s.dataset.id && KDC.pending.letter === l) { KDC.confirm(); return; }
    K.focus(s, l, false); KDC.pick(s, l);
  };
  function onClick(e) {
    if (e.target.closest && e.target.closest('video, audio')) return;   // a player keeps focus even with an option ringed
    var a = e.target.closest && e.target.closest('[data-act], [data-mode]');
    if (a && a.dataset.mode && a.closest('.cmode')) { KDC.setMode(a.dataset.mode); return; }
    var s = e.target.closest && e.target.closest('.dq[data-item]');
    if (a) {
      var act = a.dataset.act;
      // a confirm answers its own decision only: a box another pick left behind confirms nothing
      if (act === 'confirm') { if (!s || !KDC.pending || KDC.pending.id !== s.dataset.id) { if (s) KDC.sync(s); return; }
        if (KDC.confirm() === 'picked') K.advance(s); return; }
      if (act === 'cancel') { KDC.cancel(); return; }
      if (act === 'unfold' && s) { unfolded[s.dataset.id] = 1; applyMode(); K.focus(s, null, false); return; }
      if (act === 'takeirr' || act === 'notnow') { KDC.takeIrr(act === 'takeirr'); return; }
      if (act === 'note' && s) { if (cfg.note) cfg.note(s, ''); return; }
      if (act === 'keepnote' && s) { KDC.keepNote(s); return; }
      // the ring moves to this card first, as the board's Take does, and the pressed button lets go (a click focuses it
      // in Chrome, and Return on a focused button presses it again), so a confirm's Return answers this one
      if (act === 'takecond' && s) { K.focus(s, null, false); if (document.activeElement === a && a.blur) a.blur();
        if (KDC.takeRec(s) === 'picked') K.advance(s); return; }
    }
    if (!s) return;
    var f = e.target.closest('.opt.free');
    if (f && !e.target.closest('textarea')) { f.classList.add('open'); words(s).focus(); }
    // the plain Take (`take-D<n>`, whose own listener asked already) lets go as Take it as written does
    var tk = e.target.closest('[id^="take-"]');
    if (!e.target.closest('button.opt')) K.focus(s, f ? 'free' : K.cur() === s && !tk ? K.kopt : null, false);
    if (tk && document.activeElement === tk) tk.blur();
  }

  KDC.init = function (c) {
    for (var k in c) cfg[k] = c[k];
    var m = null; try { m = localStorage.getItem('keel-mode:' + cfg.slug); } catch (e) { /* storage off */ }
    mode = KDC.MODES.indexOf(m) >= 0 ? m : (KDC.MODES.indexOf(cfg.mode) >= 0 ? cfg.mode : 'ask');
    if (window.ART) {   // the hand-drawn marks: the tier's buoy, the recommended flag (keel's foundation, art.js)
      Array.prototype.forEach.call(document.querySelectorAll('.dq [data-buoy]'), function (x) { x.innerHTML = window.ART.buoy(x.dataset.buoy, x.dataset.buoy, 18); });
      Array.prototype.forEach.call(document.querySelectorAll('.dq [data-art="flag"]'), function (x) { x.innerHTML = window.ART.flag(13); });
    }
    KDC.items().forEach(function (s) {
      var w = words(s);
      // Progressive note controls keep unmarked decision_html unchanged (R2); hosts opt in with cfg.note.
      if (w && cfg.note && !s.querySelector('.keep')) {
        var keep = document.createElement('div'); keep.className = 'keep'; keep.hidden = true;
        s.querySelector('.dq-f').insertAdjacentElement('beforebegin', keep);
        var note = document.createElement('button'); note.type = 'button'; note.className = 'btn ghost sm';
        note.dataset.act = 'note'; note.title = 'A note on this decision, your pick stays: saved under its question, or in Open feedback, marked with it, when it has none'; note.textContent = '✎ Note';
        s.querySelector('.dq-f').appendChild(note);
      }
      if (w) w.addEventListener('input', function () { KDC.free(s); });
    });
    document.addEventListener('keydown', K.handle);
    document.addEventListener('click', onClick);
    /* Tab onto an option or the words row moves the ring there too (a pointer's focus is left to its click), as the
       prototype's focusin does: the keys then walk on from where the browser's focus is */
    var lastPointer = 0;
    document.addEventListener('pointerdown', function () { lastPointer = Date.now(); }, true);
    document.addEventListener('focusin', function (e) {
      if (Date.now() - lastPointer < 400 || !e.target.closest) return;
      var b = e.target.closest('.dq button.opt[data-letter], .dq button.opt[data-none], .dq .opt.free'), s = b && b.closest('.dq[data-item]');
      if (!s || (K.cur() === s && K.kopt === K.keyOf(b))) return;
      K.focus(s, K.keyOf(b), false);
    });
    KDC.syncAll();
  };
})();
