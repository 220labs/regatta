/* board_selftest.js — test_board.sh's reads inside the helm board (helm-board-ux S3), injected after board.js; never shipped.
   ?selftest=<label> posts [{name, ok, got}] to the parent: the shell's facts at the frame's width and theme, or, with
   ?selftest=reconcile, the poll case — a typed answer and the find field survive three polls, a reorder and their card
   leaving the board (the doc's "The poll steals a draft" check). With ?selftest=decide (and decide390), Decide's
   S11 cases: the groups by why, the counted tabs, the tier line, the memo, the folds a mode makes, keel's keys and
   confirms on the board's questions, Take N safe, the mode switch and yolo's confirm, step 1 and step 2 on both roads;
   ?selftest=g8 measures the doc's G8 night. Every read is synchronous after load (the keys' advance waits 160 ms:
   none is read), so a frame that throws posts what it read so far and the error. */
(function () {
  var q = new URLSearchParams(location.search), label = q.get('selftest'), out = [], H = window.HELM;
  function read(name, ok, got) { out.push({ name: name, ok: !!ok, got: got === undefined ? '' : String(got) }); }
  function shown(el) { return !!el && getComputedStyle(el).display !== 'none' && el.getClientRects().length > 0; }
  function $(s, el) { return (el && el.querySelector ? el : document).querySelector(s); }
  function $$(s, el) { return Array.prototype.slice.call((el && el.querySelector ? el : document).querySelectorAll(s)); }
  var later = null;   // a case whose reads settle after its task: its promise
  function post() { parent.postMessage({ board: label, out: out }, '*'); }
  function key(k, repeat) { document.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true, repeat: !!repeat })); }
  function clone(o) { return JSON.parse(JSON.stringify(o)); }

  /* a day as the collectors and the ship join give it (docs/daily-report-v3-2026-12-29.md, the data contract). An
     achievement, an issue and an anomaly each stand here both as {text, refs} and as the plain string an older day keeps */
  var drawn = function (w, h) { return 'data:image/svg+xml;base64,' + btoa('<svg xmlns="http://www.w3.org/2000/svg" width="' + w + '" height="' + h + '"><rect width="' + w + '" height="' + h + '" fill="#cde"/></svg>'); };
  var SVG = drawn(2400, 380), TALL = drawn(500, 900);
  function dayFixture() {
    var pr = function (n) { return [{ what: '#' + n, url: 'https://example.invalid/pr/' + n }]; };
    var row = function (n, t, why) { return { ship: null, ship_name: null, repo: 'demo', kind: 'pr', what: '#' + n, url: 'https://example.invalid/pr/' + n, step: null, t: t, why: why }; };
    var fixes = [row(2601, '08:10'), row(2602, '09:40')], upkeep = [row(2603, '07:30')], orphans = [row(2590, '10:02', 'no ship names this branch')];
    var step = function (n, t) { var x = row(n, t); x.ship = 'harbour'; x.ship_name = 'Harbour lights'; return x; }, far = row(2611, '12:20'); far.repo = 'lagoon';
    var T0 = Date.UTC(2026, 9, 24, 18) / 1000;
    return {
      landed: [step(2573, '01:13'), step(2575, '02:40'), step(2580, '11:05')].concat(fixes, upkeep, orphans, [far]),
      stopped: [{ repo: 'demo', t: '09:12', what: '#2620', why: 'its check failed twice', url: 'https://example.invalid/pr/2620' }],
      blocked: [{ id: 'harbour', repo: 'demo', ship: 'Harbour lights', step: 'S16', title: 'Print the chart', why: 'waits for the printer', url: 'https://example.invalid/ship/harbour' }],
      brief: { state: 'ok', made: '13:05', model: 'a small model',
        headline: 'Every harbour got its tide tables',
        achievements: [{ text: 'Harbour lights draws the tides on the chart', repo: 'demo', big: true, refs: [{ label: '#2573', url: 'https://example.invalid/pr/2573', kind: 'pr' }, { label: 'Harbour lights', url: 'https://example.invalid/ship/harbour', kind: 'ship', id: 'harbour' }] },
          { text: 'The tide ship finished', repo: 'demo', big: true }, { text: 'The lagoon page opens faster', repo: 'lagoon', refs: [{ label: 'a plan with no address', url: '', kind: 'doc' }] },
          'An older line with no source'],
        issues: ['The chart export is slow on a phone', { text: 'Two runners are offline, so checks queue for about an hour', blocker: true, refs: [{ label: 'S16 · Print the chart', url: 'https://example.invalid/ship/harbour', kind: 'ship' }] }],
        anomalies: ['Token spend is three times the week’s usual day'] },
      ships: [{ id: 'tides', name: 'Tide tables for every harbour', url: 'https://example.invalid/ship/tides', repo: 'demo',
        brings: 'A skipper reads the next high water for any harbour on the chart, without opening a second page.', steps: [12, 12], days: 9.2, prs: 14, cost: 41.2, eff: 97.3, decisions: 1, started: T0,
        figures: [{ kind: 'figure', src: SVG, caption: 'How a tide reaches the chart', url: 'https://example.invalid/doc', w: 2400, h: 380 }, { kind: 'shot', src: TALL, caption: 'The page on a phone', url: '', w: 500, h: 900 }],
        timeline: [{ step: 'S1', title: 'Read one harbour', at: T0 + 86400 }, { step: 'S2', title: 'Read them all', at: T0 + 90000 }, { step: 'S12', title: 'Publish the page', at: T0 + 9.2 * 86400 }],
        impact: [{ metric: 'Lookups answered on the chart', today: '0 %', target: '90 %', measured: null }, { metric: 'Time to the next high water', today: '40 s', target: '3 s', measured: '2 s', chart: { was: 40, target: 3, landed: 2, unit: 's' } },
          { metric: 'Pages opened per lookup', today: '2', target: '1', measured: '1' }, { metric: 'Harbours covered', today: '12', target: '140', measured: null },
          { metric: 'Stale tables a week', today: '5', target: '0', measured: null }, { metric: 'Support asks a month', today: '7', target: '2', measured: null }] }],
      resources: {
        // counted before 2026-12-29: no parts, so it renders as it did; timeFixture() is one counted since
        attention: { state: 'ok', why: '', active_min: 312, messages: 148, sessions: 21, switches: 63, longest_focus_min: 41,
          interruptions: { total: 97, paste: 40, handback: 31, permission: 11, ask: 14, login: 1, repeat: 0 }, predictable: 9 },
        infra: { state: 'ok', why: '', usd: 14.2, rows: [{ name: 'CI machines', usd: 9.1, detail: '212 machine-hours, 14 machines' },
          { name: 'Cloud nodes', usd: 5.1, detail: '3 nodes' }, { name: 'GitHub Actions', usd: 0, detail: '41 minutes' }] },
        tokens: { state: 'partial', why: 'one host did not answer', vendors: [{ vendor: 'claude', name: 'Claude', tokens: 812e6, list: 1090, eff: 82.5, runs: 143, state: 'ok' },
          { vendor: 'codex', name: 'Codex', tokens: 96e6, list: 120, eff: 8.4, runs: 31, state: 'ok' }] } },
      groups: [{ id: 'harbour', name: 'Harbour lights', url: 'https://example.invalid/ship/harbour', repo: 'demo', done: 11, of: 17, finished: false,
          steps: [{ step: 'S14', title: 'Read the tide tables', t: '01:13', prs: pr(2573) }, { step: 'S15', title: 'Draw them on the chart, with the moon’s phase beside each high water', t: '02:40', prs: pr(2575).concat(pr(2576)) }] },
        { id: 'tides', name: 'Tide tables for every harbour', url: 'https://example.invalid/ship/tides', repo: 'demo', done: 12, of: 12, finished: true,
          steps: [{ step: 'S12', title: 'Publish the page', t: '11:05', prs: pr(2580) }] }],
      fixes: fixes, upkeep: upkeep, orphans: orphans
    };
  }
  function hostileDay() {   // every new string is markup, every address a script, every number a string of markup
    var x = '"\'><img src=x onerror="window.__pwned=1">', js = 'javascript:window.__pwned=2';
    var row = { ship: x, ship_name: x, repo: x, kind: x, what: x, url: js, step: x, t: x, why: x };
    return {
      brief: { state: 'ok', made: x, model: x, headline: x, achievements: [x, { toString: 1 }, { text: x, repo: x, big: true, refs: [{ label: x, url: js, kind: x, id: x }, null, { label: x, url: 'https://example.invalid/"onmouseover="x' }] }],
        issues: [{ text: x, blocker: x, refs: x }], anomalies: [x, { text: x, refs: [{ label: x, url: js }] }] },
      stopped: [row, null], blocked: [{ id: x, repo: x, ship: x, step: x, title: x, why: x, url: js }],
      ships: [{ id: x, figures: [{ src: 'https://example.invalid/a.png', caption: x }, { src: 'data:image/svg+xml;utf8,<svg onload="window.__pwned=3">', caption: x }, { src: 'data:text/html;base64,AAAA', caption: x }, { src: SVG + '" onerror="window.__pwned=4', caption: x }, { src: x }],
        timeline: [{ step: x, title: x, at: 1793000000 }, { step: x, title: x, at: x }, null], started: x, name: x, url: js, repo: x, brings: x, steps: [x, x], days: x, prs: x, cost: x, decisions: x, impact: [{ metric: x, today: x, target: x, measured: x, chart: { was: x, target: 4, landed: x, unit: x } }, { metric: x, today: x, target: x, measured: x, chart: { was: 9, target: 4, landed: 5, unit: x } }, null] }, null],
      resources: { attention: { state: 'partial', why: x, misses: x, parts: { typing: { min: x, state: x, why: x }, reading: { min: 3, state: 'partial', why: x }, pages: x, overhead: { min: x } },
        top: [{ title: x, url: js, min: 2 }, { title: x, url: 'vscode://anthropic.claude-code/open?session="onmouseover="x', min: 2 }, { title: { toString: 1 }, min: 3 }, null], other_min: x, confidential_min: x, active_min: 5, messages: x, sessions: x, switches: x, interruptions: { total: 2, '__proto__x': 2 } },
        infra: { state: 'ok', why: x, usd: 3, rows: [{ name: x, usd: x, detail: x }] }, tokens: { state: 'partial', why: x, vendors: [{ vendor: x, name: x, tokens: x, eff: 1, state: x }] } },
      groups: [{ id: x, name: x, url: js, repo: x, done: x, of: x, finished: x, steps: [{ step: x, title: x, t: x, prs: [{ what: x, url: js }] }] }],
      fixes: [row], upkeep: [row], orphans: [row, { what: 'plain', url: 'http://example.invalid/plain' }]
    };
  }

  /* the owner's time as day_brief's owner_time hands it over since 2026-12-29 */
  function timeFixture() {
    var url = 'vscode://anthropic.claude-code/open?session=0a1b2c3d-0000-4000-8000-00000000000', part = function (n, state, why) { return { min: n, state: state || 'ok', why: why || '' }; };
    return { state: 'partial', why: 'one Mac did not answer', active_min: 552, messages: 148, sessions: 21, switches: 63, interruptions: { total: 97, paste: 40, handback: 31, permission: 11, ask: 14, login: 1 },
      misses: 'the Helm board’s log starts later; decks say nothing of who reads them',
      parts: { typing: part(138), reading: part(302, 'partial', 'one Mac did not answer'), pages: part(72), recordings: part(null, 'unread', 'no memo folder'), vscode: part(40), overhead: part(64) },
      top: [{ title: 'Tide tables: read every harbour once a day', url: url + '1', min: 118 }, { title: 'Harbour lights on the chart, with the moon’s phase beside each high water', url: url + '2', min: 74 },
        { title: 'A crew rota that knows the tides', url: null, min: 61 }, { title: 'Buoys: the first map', url: url + '4', min: 32 }], other_min: 221, confidential_min: 46 };
  }

  function shell() {
    var w = innerWidth, wide = w >= 1100, S = H.S(), h = S.header || {};
    read('no script error', !(window.__errs || []).length, (window.__errs || []).join(' | '));
    read('the theme asked for', document.documentElement.dataset.theme === q.get('theme'), document.documentElement.dataset.theme);
    read('no sideways scroll', document.documentElement.scrollWidth <= w + 1, document.documentElement.scrollWidth + ' > ' + w);
    read(wide ? 'the side column, no tab bar' : 'the tab bar, no side column', wide ? shown($('#side')) && !shown($('#tabbar')) : shown($('#tabbar')) && !shown($('#side')));
    var views = wide ? $$('#side .vw') : $$('#tabbar .tab');
    // six since backlog S1 added its read-only view (docs/backlog-approval-2026-11-05.md, option A of its table); the Engine room is the side column's seventh
    read('the views: six, Backlog the sixth (backlog S1)' + (wide ? ' and the Engine room' : ''), views.length === (wide ? 7 : 6) && views[5].dataset.view === 'backlog', views.map(function (a) { return a.dataset.view; }).join(','));
    // every label whole, never cut to an ellipsis: a tab that shrinks keeps the page from scrolling sideways, so that read
    // alone passes a row too tight for its labels; the text's own width against its box, as a cut of 0.1 px rounds away
    // in scrollWidth (nightly-red-1110). The 921 frame is the row under spacesheep's reserves, its tightest place
    var cut = views.filter(function (a) { var l = a.querySelector('.vl'), r = document.createRange(); if (!l) return false;
      r.selectNodeContents(l); return r.getBoundingClientRect().width > l.getBoundingClientRect().width + 0.01; });
    read('every view\'s label whole', !cut.length, cut.map(function (a) { return a.dataset.view; }).join(','));
    read('the Engine room has its slot', !!document.querySelector('#csheet [data-view="engine"]') && (!wide || shown($('#side [data-view="engine"]'))));
    var dec = (wide ? $('#side .vw[data-view="decide"] .vb') : $('#tabbar .tab[data-view="decide"] .vb')), all = $('.cat[data-cat="all"] b');
    read('Decide counts what needs the owner, as the All tab does (decisions a mode takes left out)', dec && all && dec.textContent === all.textContent && dec.textContent === '10', dec && dec.textContent);
    // a shipped boat hides on a narrow sea, as the prototype's does: only the boats shown are read
    var boats = $$('#strip .boat').filter(shown), sea = $('#strip .sea'), W = sea ? sea.getBoundingClientRect() : null;
    var sail = boats.filter(function (b) { return !b.classList.contains('shipped'); });
    read('the sea holds a boat per tenth when crowded: 4 for the 15 sailing', sail.length === 4 && sail.reduce(function (a, b) { var n = b.querySelector('.bn'); return a + (n ? +n.textContent : 1); }, 0) === 15,
      sail.map(function (b) { return (b.querySelector('.bn') || {}).textContent || 1; }).join(','));
    read('every boat shown inside the sea', W && boats.every(function (b) { var r = b.getBoundingClientRect(); return r.left >= W.left - 12 && r.right <= W.right + 26; }),
      boats.map(function (b) { return Math.round(b.getBoundingClientRect().left - W.left); }).join(','));
    var st = $('#strip .stat'), stt = st ? st.textContent : '';
    read('the strip names the time and the week', /\d\d:\d\d/.test(stt) && /week/.test(stt), stt);
    var sin = $('#strip .strip-in'); read('the strip holds its last button', sin.scrollWidth <= sin.clientWidth + 1, sin.scrollWidth + ' in ' + sin.clientWidth);
    if (w >= 760) read('the strip names the host', stt.indexOf(S.host) >= 0, stt);
    var notes = $$('.hnotes .st').map(function (n) { return n.textContent; }).join(' | ');
    read('the header keeps the sheep and talk notes', notes.indexOf(h.sheep) >= 0 && notes.indexOf(h.talk) >= 0, notes);
    read('the h1 says you, never a name', /need you\.$/.test(($('.vh h1') || {}).textContent || ''), ($('.vh h1') || {}).textContent);
    views12(w);
    H.go('decide');
    // a card whose title and ref hold a 60-character unbroken path wraps inside the card at a phone's width; .cards clips
    // its overflow, so the page's scrollWidth alone would never see it (keel-code-wrap, 2026-11-06)
    var pr = $('#main .card[data-k="pr-1"]'), pt = pr && pr.querySelector('.tt'), pR = pr && pr.getBoundingClientRect();
    read('a card holding a 60-character unbroken path keeps it inside', pr && pt.scrollWidth <= pt.clientWidth + 1 && pt.getBoundingClientRect().right <= pR.right + 1 && pR.right <= w + 1 && document.documentElement.scrollWidth <= w + 1,
      pr ? pt.scrollWidth + '/' + pt.clientWidth + ', card right ' + Math.round(pR.right) + ', page ' + document.documentElement.scrollWidth + ' in ' + w : 'no pr-1 card');
    key('?');
    read('? opens the keys sheet', $('#sheet').classList.contains('on') && /\$0\.07e/.test($('#sheet').textContent));
    key('Escape');
    read('esc closes it', !$('#sheet').classList.contains('on'));
    // T steps light → dark → night → light; night is data-theme dark plus data-night, so the state is both
    // (keel-night-strip, 2026-11-21). Three presses come back to the frame's own theme for the reads after.
    var ts = function () { var r = document.documentElement; return r.dataset.theme + (r.hasAttribute('data-night') ? '+night' : ''); };
    var th = ts(); key('t'); var t1 = ts(); key('t'); var t2 = ts(); key('t');
    read('T steps the theme through light, dark and night', t1 !== th && t2 !== th && t2 !== t1 && ts() === th, [th, t1, t2, ts()].join(' → '));
    key('g'); key('s');
    read('G then S goes to Ships', $('#main').dataset.view === 'ships', $('#main').dataset.view);
    H.go('decide');
    var docs = $$('#main article.doc');
    H.find('zzz-no-such-word');
    read('find hides what does not match', docs.length && docs.every(function (d) { return d.classList.contains('hid'); }), docs.filter(function (d) { return !d.classList.contains('hid'); }).length + ' shown');
    H.find('');
    read('an empty find shows every doc', docs.every(function (d) { return !d.classList.contains('hid'); }));
    read('no save strip while nothing is unsaved', !$('#savebar').classList.contains('on'));
    var d0 = (S.queue.docs[0] || {}).key;
    H.draft(d0, 'D1', 'B, with a note');
    read('an answer makes the save strip sticky', $('#savebar').classList.contains('dirty') && /1 answer/.test($('#savebar').textContent), $('#savebar').textContent);
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', metaKey: true, bubbles: true }));
    var kept = (H.drafts()[d0] || {}).D1;
    read('Save keeps the answer\'s text and marks its doc saved', kept && kept.text === 'B, with a note' && H.saved()[d0] && H.saved()[d0].at >= kept.at, JSON.stringify(H.drafts()) + ' ' + JSON.stringify(H.saved()));
    read('saved, the strip says so and is no longer sticky', $('#savebar').classList.contains('on') && !$('#savebar').classList.contains('dirty') && /1 answer saved at \d\d:\d\d/.test($('#savebar').textContent), $('#savebar').textContent);
    H.draft(d0, 'D1', '');   // a saved answer cleared is a change to save: the strip stays until a Save takes it
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', metaKey: true, bubbles: true }));
    read('cleared and saved, the strip goes', !$('#savebar').classList.contains('on') && !H.saved()[d0], $('#savebar').className + ' ' + JSON.stringify(H.saved()));
    // helm-course-links: one link a doc, its spacesheep page before GitHub's, and a sibling branch's page by its own word
    var pages = clone(H.S()), was = clone(H.S()), pd = pages.queue.docs, docCards0;
    pages.as_of += 1; was.as_of += 2; pd[0].course_from = 'claude/laptop/2026-10-30-older'; pd[1].course = null;
    H.apply(pages);
    var outs = [0, 1, 2].map(function (n) {
      var art = $$('#main article.doc').filter(function (a) { return a.querySelector('[data-whole="' + pd[n].key + '"]'); })[0];
      return art ? Array.prototype.slice.call(art.querySelectorAll('a.btn.ghost[target="_blank"]')) : [];
    });
    var all3 = outs.every(function (l) { return l.length === 1; });
    read('a doc has one page link: its spacesheep page, GitHub only without one', all3 && /course\/d2$/.test(outs[2][0].href) && /^Course/.test(outs[2][0].textContent) &&
      !/course/.test(outs[1][0].href) && /^GitHub/.test(outs[1][0].textContent), outs.map(function (l) { return l.map(function (a) { return a.textContent + ' ' + a.href; }).join(','); }).join(' | '));
    read('a sibling branch\'s page says whose it is', all3 && /^Page/.test(outs[0][0].textContent) && /2026-10-30-older/.test(outs[0][0].title), all3 && outs[0][0].title);
    pages.as_of += 1; was.as_of += 2; docCards0 = pages.columns[0].cards.filter(function (c) { return c.kind === 'ask'; })[0];
    if (docCards0) { docCards0.title = 'Which `road` to take'; H.apply(pages); }
    var tk = $$('#main .dq-t').filter(function (x) { return /Which road to take/.test(x.textContent); })[0];
    read('a question\'s `code` is drawn as code', !!tk && !!tk.querySelector('code') && !/`/.test((tk ? tk.textContent : "")), tk ? tk.innerHTML : 'no title');
    var wl = $$('#main [data-whole="' + pd[0].key + '"]')[0];
    read('the whole doc\'s link names the branch its page is from', !!wl && /2026-10-30-older/.test(wl.title) === !/^(127\.0\.0\.1|localhost)$/.test(location.hostname), wl ? wl.outerHTML.slice(0, 200) : 'no link');
    H.apply(was); docs = $$('#main article.doc');
    var folds = $$('#main [data-act="feedback"]');
    read('one feedback box per doc, including single-question docs, folded at rest', folds.length === S.queue.docs.length && !$('#main textarea[data-feedback]') && new Set(folds.map(function (b) { return b.dataset.doc; })).size === folds.length, folds.length);
    folds[0].click();
    var fb = $('#main textarea[data-feedback]'), dk = fb.dataset.feedback;
    fb.focus(); fb.value = 'More context for the whole doc'; fb.dispatchEvent(new Event('input', { bubbles: true }));
    var next = clone(H.S()); next.as_of += 1; H.apply(next);
    read('feedback survives a poll with the same focused box', document.activeElement === fb && fb.value === 'More context for the whole doc' && H.drafts()[dk].feedback.text === fb.value);
    read('feedback offers the doc Save and shared Save', !!fb.closest('[data-docid]').querySelector('[data-act="savedoc"]') && $('#savebar').classList.contains('dirty'));
    fb.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', ctrlKey: true, bubbles: true }));
    var entry = H.drafts()[dk].feedback, rc = {};
    read('feedback-only keyboard Save keeps its draft and marks the doc saved', entry && H.saved()[dk] && H.saved()[dk].items.feedback === entry.text);
    rc[entry.id] = { id: entry.id, key: dk, doc: dk, kind: 'feedback', state: 'pushed', at: Date.now() / 1000 };
    H.takeReceipts(rc);
    read('a feedback receipt clears the focused box and both draft stores', fb.value === '' && !H.drafts()[dk] && !H.saved()[dk]);
    fb.blur();
  }

  /* S12: Fleet, Ships and a ship's page at this frame's width and theme */
  function views12(w) {
    var phone = w <= 520;
    function click(el) { if (el) el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true })); return !!el; }
    function noScroll(v) { read(v + ': no sideways scroll', document.documentElement.scrollWidth <= w + 1, document.documentElement.scrollWidth + ' > ' + w); }
    function txt(el) { return el ? el.textContent : ''; }
    H.go('fleet');
    var rows = $$('#main .lanes .row:not(.hd)');
    read('Fleet: a lane per ship and one loose lane', rows.length === 18 && /loose/.test(txt(rows[17] && rows[17].querySelector('.ln'))), rows.length);
    var bg = function (r) { return r ? getComputedStyle(r).backgroundColor : ''; };
    read('Fleet: every other lane striped', rows.length > 2 && bg(rows[0]) !== bg(rows[1]) && bg(rows[0]) === bg(rows[2]), bg(rows[0]) + ' / ' + bg(rows[1]));
    read('Fleet: a column per status, each counted', $$('#main .lanes .hd > div').length === 6 && /Needs you\s*3/.test(txt($('#main .lanes .hd'))), txt($('#main .lanes .hd')));
    var cost = $$('#main .fc .spend').map(function (n) { return n.textContent; });
    read('prices are effective only, as the core\'s usd() prints them ($0.07e, spent/total, no exponent)',
      cost.slice().sort().join(' ') === ['$0.00000083e', '$0.012e/$0.015e', '$0.020e'].sort().join(' '), cost.join(' '));
    var l0 = txt(rows[0]);
    read('Fleet: ship 0\'s lane says what it needs, its run with its last report, its parked step', /3 decisions/.test(l0) && /writing the ladder/.test(l0) && /parked: S4, S5/.test(l0) && /3 open/.test(l0), l0.slice(0, 300));
    read('Fleet: the loose lane counts the PR to land', /1\s*to land/.test(txt(rows[17])), txt(rows[17]).slice(0, 120));
    var l2 = txt(rows[2]);
    read('Fleet: another person\'s card is listed in its lane, never only counted', /PERSONCARD/.test(l2) && !!rows[2].querySelector('.fc.people'), l2.slice(0, 200));
    read('Fleet: a blocked stall keeps its evidence and its rule → action', /EVIDENCELINE/.test(l2) && /S1 gone 3h → retry/.test(l2) && !!rows[2].querySelector('.fc.block .st.bad'), l2.slice(0, 200));
    read('Fleet: one line to the Engine room', $$('#main .engine-line a[data-view="engine"]').length === 1);
    H.find('zzz-no-such-word'); var fcs = $$('#main .fc[data-find]');
    read('Fleet: find hides the run cards that do not match (the S11 merge kept Decide\'s filter from dropping them)', fcs.length > 0 && fcs.every(function (x) { return x.classList.contains('hid'); }), fcs.filter(function (x) { return !x.classList.contains('hid'); }).length + ' of ' + fcs.length + ' shown');
    H.find('');
    noScroll('Fleet');
    click($('#main [data-group="repos"]'));
    var rl = $$('#main .lanes .row:not(.hd) .ln').map(function (n) { return n.textContent; });
    read('Fleet by repos: a lane per repo, then loose', rl.length === 2 && /demo/.test(rl[0]) && /loose/.test(rl[1]), rl.join(' | '));
    click($('#main [data-group="ships"]'));
    var clean = clone(H.S()), safeLanes = true;
    ['constructor', 'toString', 'hasOwnProperty'].forEach(function (id) {
      var odd = clone(clean); odd.as_of += 1; odd.timeline[0].id = id; odd.timeline[4].id = 'valueOf';
      odd.columns.forEach(function (c) { c.cards.forEach(function (a) { if (a.plan_id === 'ship0') { a.plan_id = id; a.repo = id; a.by = id; } }); });
      H.apply(odd);
      ['ships', 'repos', 'whom'].forEach(function (g) {
        click($('#main [data-group="' + g + '"]'));
        var lane = $('#main [data-k="lane-' + g + ':' + id + '"]');
        safeLanes = safeLanes && !!lane && !!lane.querySelector('.fc.need') && !!lane.querySelector('.fc.run');
      });
      click($('#main [data-group="ships"]'));
    });
    read('Fleet: inherited property names work as empty or populated lanes in every grouping', safeLanes);
    H.apply(clean);
    H.go('ships');
    var sr = $$('#main .ladder .ship-row'), cardsN = $$('#main .shiplist .sl-card');
    if (phone) read('Ships at 390: a card per ship, the ladder hidden', cardsN.length === 17 && shown(cardsN[0]) && !shown($('#main .ladder')), cardsN.length);
    else read('Ships: a ladder row per ship, the cards hidden', sr.length === 17 && shown(sr[0]) && !shown($('#main .shiplist')), sr.length);
    var nm = phone ? cardsN[0] && cardsN[0].querySelector('.ship') : sr[0] && sr[0].querySelector('.lc .ship'), ow = sr[0] && sr[0].querySelector('.owed');
    read('Ships: a short name stays whole beside its count for you', !!nm && nm.scrollWidth <= nm.clientWidth + 1 && (phone || shown(ow) && /^3( for you)?$/.test(txt(ow))),
      nm ? nm.scrollWidth + '/' + nm.clientWidth + ' ' + txt(ow) : 'no name');
    // board-fixes (2026-11-14): every time in the state's zone, whatever the browser's (headless Chrome here reads its
    // own); the axis labels never overlap each other or the now pill; a long name ellipsizes and keeps its chip whole
    var zf = new Intl.DateTimeFormat('en-US', { timeZone: H.S().tz, hourCycle: 'h23', hour: '2-digit', minute: '2-digit' }), want = zf.format(new Date(H.S().as_of * 1000));
    var nowp = $('#main .ladder .lr.axis .nowp');
    read('Ships: the now pill reads the state\'s zone (' + H.S().tz + ')', phone || txt(nowp) === 'now ' + want, txt(nowp) + ' want ' + want);
    // the head's stalls line: a failed read whole, the check's own failure apart; a skipper's run (no ship) reads its card
    var hn = clone(H.S()); hn.as_of += 4; hn.header.stalls_notes = ['peer-x: unreachable (5 s) — refused', 'orca: run R1 names no coordinator: its questions are unread']; H.apply(hn);
    var nt = txt($('.vh .hnotes'));
    read('the head names a failed stall read whole, never a count of split text', /the stall check could not read 2 things, first: peer-x: unreachable \(5 s\) — refused/.test(nt) && !/records read/.test(nt), nt);
    hn = clone(hn); hn.as_of += 1; hn.header.stalls_error = 'stalls: ValueError: boom'; H.apply(hn); nt = txt($('.vh .hnotes'));
    read('the head says the stall check did not run, whole', /the stall check did not run: stalls: ValueError: boom/.test(nt) && !/could not read/.test(nt), nt);
    var lr = clone(clean); lr.as_of += 5; lr.columns.forEach(function (c) { if (c.name === 'Running') c.cards.push({ column: 'Running', kind: 'task', title: 'LOOSERUN', by: 'worker', started: lr.as_of - 600, progress: 'LOOSEQUOTE', updated: lr.as_of - 60 }); });
    H.apply(lr); H.go('fleet');
    var lc = $$('#main .lanes .fc').filter(function (x) { return /LOOSERUN/.test(txt(x)); })[0];
    read('Fleet: a run in no ship reads its start and last report from its card', !!lc && /since (\d\d:\d\d|[A-Z][a-z]{2} \d+ [A-Z][a-z]{2})/.test(txt(lc)) && /LOOSEQUOTE/.test(txt(lc)), txt(lc));
    // a task still marked running that has said nothing for a day is no run at work: the headline leaves it out, its card says so
    var quiet = clone(lr); quiet.as_of += 5; quiet.columns.forEach(function (c) { if (c.name === 'Running') c.cards.unshift({ column: 'Running', kind: 'task', status: 'running', title: 'SILENTRUN', by: 'worker', started: quiet.as_of - 9 * 86400, eta: quiet.as_of - 8 * 86400, overrun: true, updated: quiet.as_of - 9 * 86400 }); });
    var atWork = txt($('#main .vh h1')).split(' across ')[0];
    H.apply(quiet);
    var run2 = $$('#main .lanes .fc.run'), sc = run2.filter(function (x) { return /SILENTRUN/.test(txt(x)); })[0], lc2 = run2.filter(function (x) { return /LOOSERUN/.test(txt(x)); })[0];
    read('Fleet: a run silent for a day is counted apart, after the live ones', !!sc && /no word for/.test(txt(sc)) && !/ETA/.test(txt(sc)) && run2.indexOf(sc) > run2.indexOf(lc2) &&
      txt($('#main .vh h1')).split(' across ')[0] === atWork && /1 marked running but silent/.test(txt($('#main .vh'))), txt($('#main .vh')) + ' | ' + (sc ? txt(sc) : 'no card'));
    H.go('ships'); H.apply(clean);
    if (!phone) {
      var lab = $$('#main .ladder .lr.axis .tl, #main .ladder .lr.axis .mo2').filter(function (l) { return !l.classList.contains('ax-hid'); }).map(function (l) { return [l.getBoundingClientRect(), l.className.indexOf('mo2') >= 0 ? 'mo2' : 'tl', txt(l)]; });
      var np = $('#main .ladder .lr.axis .nowp').getBoundingClientRect(), clash = [];   // drawn anew after the trip to Fleet
      lab.forEach(function (a, i) {
        if (a[0].left < np.right && a[0].right > np.left && a[0].top < np.bottom && a[0].bottom > np.top) clash.push(a[2] + '/now');
        lab.slice(i + 1).forEach(function (b) { if (a[1] === b[1] && a[0].left < b[0].right && a[0].right > b[0].left) clash.push(a[2] + '/' + b[2]); });
      });
      read('Ships: no axis label overlaps another or the now pill', lab.length > 3 && !clash.length, lab.length + ' shown; ' + clash.join(', '));
      var lg = clone(H.S()); lg.as_of += 3; lg.timeline[0].plan = 'a very long ship name that cannot fit beside its count for you in the column'; H.apply(lg);
      var r0 = $('#main .ladder .ship-row[data-k="sr-ship0"]'), nm2 = r0 && r0.querySelector('.lc .ship'), ow2 = r0 && r0.querySelector('.owed');
      var a2 = nm2 && nm2.getBoundingClientRect(), b2 = ow2 && ow2.getBoundingClientRect();
      read('Ships: a long name ellipsizes beside its count for you, never over it', !!a2 && !!b2 && a2.right <= b2.left + 0.5 && nm2.scrollWidth > nm2.clientWidth && shown(ow2) && /^3( for you)?$/.test(txt(ow2)),
        a2 && b2 ? Math.round(a2.right) + ' vs ' + Math.round(b2.left) + ' ' + txt(ow2) : 'no row');
      H.apply(clean);
    }
    var milestone = $(phone ? '#main .shiplist .milestones' : '#main .ladder .milestone');
    read('Ships: milestones keep their names, dates and open counts in the visible layout', shown(milestone) && /S3 lands/.test(txt(milestone)) && /2 open/.test(txt(milestone)) && /\d\d:\d\d/.test(txt(milestone)), txt(milestone));
    var ids = sr.map(function (r) { return r.getAttribute('data-k'); });
    read('Ships: the soonest ETA first, the shipped ships last', ids[0] === 'sr-ship0' && sr.length === 17 && sr[15].classList.contains('shipped') && sr[16].classList.contains('shipped'), ids.slice(0, 2).join() + '…' + ids.slice(-2).join());
    read('Ships: a due flag per ship, a ring per sailing ship, a burst per shipped one', $$('#main .ladder .duef').length === 17 && $$('#main .ladder .etar:not(.fin)').length === 15 && $$('#main .ladder .etar.fin').length === 2,
      $$('#main .ladder .duef').length + ' ' + $$('#main .ladder .etar:not(.fin)').length + ' ' + $$('#main .ladder .etar.fin').length);
    var slips = $$('#main .ladder .slip.late').length, ahead = $$('#main .ladder .slip.ahead').length;
    read('Ships: the slip in days, late in red and early in green', slips > 0 && ahead > 0 && /^[+−]\d+\.\dd$/.test(txt($('#main .ladder .slip'))), slips + ' late, ' + ahead + ' ahead, ' + txt($('#main .ladder .slip')));
    var S1 = H.S(), hr = clone(S1), l4 = hr.timeline[4].ladder; hr.as_of += 1; l4.eta = l4.due + 3600; l4.slip_days = 0.0; l4.late = true; H.apply(hr);
    read('Ships: a ship an hour past due reads 0.0d in amber, never green', !!$('#main [data-k="sr-ship4"] .etar.warn') && /^0\.0d$/.test(txt($('#main [data-k="sr-ship4"] .slip.warn'))), ($('#main [data-k="sr-ship4"] .etar') || {}).className);
    var far = clone(S1); far.as_of += 2; far.timeline[5].ladder.eta = Date.parse('9999-12-31') / 1000; var t0 = Date.now(); H.apply(far);
    read('Ships: a year-9999 ETA keeps the axis to months, drawn in time', $$('#main .ladder .lr.axis .tick').length < 200 && Date.now() - t0 < 5000, $$('#main .ladder .lr.axis .tick').length + ' ticks, ' + (Date.now() - t0) + ' ms');
    var back = clone(S1); back.as_of += 3; H.apply(back);
    read('Ships: the head counts the ships that will miss their due date', /will miss/.test(txt($('.vh h1'))), txt($('.vh h1')));
    if (!phone) {
      click($('#main .ship-row[data-k="sr-ship0"] .tr'));
      var tk = $$('#main .ladder .lr.task'), dp = $$('#main .ladder .deps path');
      read('Ships: a click unfolds a ship\'s steps, its dependencies as elbows, a broken one red', tk.length === 4 && dp.length === 3 && $$('#main .ladder .deps path.broken').length === 1,
        tk.length + ' steps, ' + dp.length + ' elbows, ' + $$('#main .ladder .deps path.broken').length + ' broken');
      var S0 = H.S(), ov = clone(S0); ov.as_of += 1; ov.timeline[0].bars[2].overrun = true; H.apply(ov);
      var t2 = $$('#main .ladder .lr.task')[2];
      read('Ships: a parked step past its ETA stays parked and says so, never a fix round', !!(t2 && t2.querySelector('.tbar.parked')) && /past its ETA/.test(txt(t2)) && !/fix round/.test(txt(t2)), txt(t2));
      var back = clone(S0); back.as_of += 2; H.apply(back); tk = $$('#main .ladder .lr.task');
      read('Ships: a blocked step names its blocker, a parked one its hatch', /D2/.test(txt(tk[3])) && !!$('#main .ladder .tbar.parked') && !!$('#main .ladder .tbar.blocked'), txt(tk[3]));
      click($('#main .ship-row[data-k="sr-ship0"] .tr'));
      read('Ships: a second click folds it again', !$$('#main .ladder .lr.task').length);
    }
    noScroll('Ships');
    click(phone ? $('#main .shiplist [data-goship="ship0"]') : $('#main .ship-row[data-k="sr-ship0"] a.ship'));
    read('a ship\'s link opens its page, Ships lit in the views', $('#main').dataset.view === 'ship' && /ship 0/.test(txt($('.vh h1'))) && !!$('.vw.on[data-view="ships"], .tab.on[data-view="ships"]'), $('#main').dataset.view);
    // six, the grid's row: the charterer design's S6 names the charterers on the skipper's fact
    read('a ship\'s page: six facts, due and ETA with its slip, the spend, its charterers', $$('#main .facts .fact').length === 6 && /Chartered by/.test(txt($('#main .facts'))) && /Projected ETA/.test(txt($('#main .facts'))) && /[+−]\d+\.\d d against due/.test(txt($('#main .facts'))) && /\$/.test(txt($('#main .facts'))), txt($('#main .facts')).slice(0, 200));
    H.find('zzz-no-such-word'); var oc = $$('#main .sec .card[data-find]');
    read('a ship\'s page: find hides its For you cards that do not match', oc.length > 0 && oc.every(function (x) { return x.classList.contains('hid'); }), oc.filter(function (x) { return !x.classList.contains('hid'); }).length + ' of ' + oc.length + ' shown');
    H.find('');
    var on = function () { return txt($('#main .shipbar .modes button.on')); };
    read('a ship\'s page: the mode switch reads the ship\'s mode (helm\'s default is auto)', $$('#main .shipbar .modes button').length === 4 && on() === 'auto', on());
    click($('#main .shipbar [data-mode="dnd"]'));
    var lm = JSON.parse(localStorage.getItem('helm-modes') || '{}');
    read('a mode picked is kept in this browser and said so', on() === 'dnd' && lm.ship0 && lm.ship0.mode === 'dnd' && lm.ship0.from === 'auto' && /kept in this browser/.test(txt($('#main .shipbar'))), on() + ' ' + JSON.stringify(lm));
    // the yolo cases read ship 0's asks as main's fixture drew them, with no keel tier: the shared fixture's doc 0 carries
    // S11's tiers (its D3 conditional stops the doc), and keel's tier decides alone over the fields these cases edit
    var bare = clone(H.S()); bare.as_of += 1;
    bare.columns[0].cards.forEach(function (c) { if (c.kind === 'ask' && c.plan_id === 'ship0') { delete c.tier; delete c.cls; delete c.rec; c.recommended = 'A'; c.reversible = /#D2$/.test(c.key) ? 'no' : 'yes'; } });
    H.apply(bare);
    click($('#main .shipbar [data-mode="yolo"]'));
    read('yolo asks first, naming the irreversible picks it would take', $('#sheet').classList.contains('on') && /Switch ship 0 to yolo/.test(txt($('#sheet'))) && $$('#sheet .yolo-list li').length === 2 && /RELAYED one-way ask/.test(txt($('#sheet .yolo-list'))) && on() === 'dnd', txt($('#sheet')).slice(0, 120));
    var picks = clone(H.S()), correct = true;
    ['A if probe passes else B', 'A IF probe passes ELSE **option B**', 'A if probe passes else B, else b', 'None until the probe passes', '', 'A if the probe on the yard node shows the bridge answering within the', 'A'].forEach(function (pick, i) {
      key('Escape'); var conditional = clone(picks); conditional.as_of += 1;
      var c = conditional.columns[0].cards[0]; c.recommended = pick; c.reversible = i % 2 ? 'yes' : 'no';   // either kind stops the doc's picks
      if (i === 5) c.tier = ['yours', 'conditional', 'reversible'];   // the poll cut this pick at 80 characters; keel judged the whole one
      if (i === 6) c.tier = ['yours', 'pre-filled'];   // keel's tier for an open item with no Recommended line: yolo stops
      H.apply(conditional); click($('#main .shipbar [data-mode="yolo"]'));
      correct = correct && $$('#sheet .yolo-list li').length === 1 && /RELAYED one-way ask/.test(txt($('#sheet .yolo-list'))) && /takes nothing/.test(txt($('#sheet .yolo-stops')));
    });
    read('yolo: a conditional or absent pick stops its whole doc; another doc still has its picks', correct);
    key('Escape'); var plain = clone(picks); plain.as_of += 1; plain.columns[0].cards[1].recommended = 'A, simplest even if the probe fails';
    H.apply(plain); click($('#main .shipbar [data-mode="yolo"]'));
    var plainIf = $$('#sheet .yolo-list li').length === 2 && /simplest even if/.test(txt($('#sheet .yolo-list')));
    key('Escape'); var money = clone(picks); money.as_of += 1; money.columns[0].cards[1].reversible = 'yes'; money.columns[0].cards[1].tier = ['held', 'money'];
    H.apply(money); click($('#main .shipbar [data-mode="yolo"]'));
    read('yolo: a plain pick with an if in its reason still counts, and keel\'s held tier names a Reversible: yes pick', plainIf && $$('#sheet .yolo-list .st.held').length === 1);
    key('Escape'); var snoozed = clone(picks); snoozed.as_of += 1;
    snoozed.later = [{ key: snoozed.columns[0].cards[1].key, kind: 'snooze' }];
    H.apply(snoozed); click($('#main .shipbar [data-mode="yolo"]'));
    var laterPicks = $$('#sheet .yolo-list li').length === 2;
    key('Escape'); snoozed.columns[0].cards[1].recommended = 'none until probe'; snoozed.as_of += 1;
    H.apply(snoozed); click($('#main .shipbar [data-mode="yolo"]'));
    read('yolo: snoozing hides neither a takeable pick nor a stop on its document', laterPicks && $$('#sheet .yolo-list li').length === 1 && /takes nothing/.test(txt($('#sheet .yolo-stops'))));
    key('Escape'); var fallback = clone(picks); fallback.as_of += 1;
    fallback.columns[0].cards = [
      { kind: 'ask', plan_id: 'ship0', task: 't', key: 'ask:ship0/t#D1', ref: 'docs/a.md#D1', repo: 'demo', branch: 'claude/a', title: 'Fallback A', recommended: 'A', reversible: 'no' },
      { kind: 'ask', plan_id: 'ship0', task: 't', key: 'ask:ship0/t#D2', ref: 'docs/b.md#D2', repo: 'demo', branch: 'claude/a', title: 'Fallback B', recommended: 'none until probe' },
      // `ask relay`'s placeholders: `none` is no pick (its doc stops), `unmarked` a pick yolo takes
      { kind: 'ask', plan_id: 'ship0', task: 't', key: 'ask:ship0/t#D3', ref: 'docs/c.md#D3', repo: 'demo', title: 'Fallback C', recommended: 'none', reversible: 'yes' },
      { kind: 'ask', plan_id: 'ship0', task: 't', key: 'ask:ship0/t#D4', ref: 'docs/d.md#D4', repo: 'demo', title: 'Fallback D', recommended: 'B', reversible: 'unmarked' },
      // a guarded ask as strip_guarded leaves it: judged neither way, counted apart (build review, round 1)
      { kind: 'ask', plan_id: 'ship0', task: 'g', key: 'guarded:0123456789ab', repo: 'guarded', title: 'guarded — open it', reversible: 'no', guarded: true }
    ];
    H.apply(fallback); click($('#main .shipbar [data-mode="yolo"]'));
    read('yolo: without poll rows, documents asked by one task keep separate stops; a relay\'s none stops, its unmarked is taken', $$('#sheet .yolo-list li').length === 3 && /Fallback A/.test(txt($('#sheet .yolo-list'))) && /Fallback D/.test(txt($('#sheet .yolo-list'))) && /Fallback B/.test(txt($('#sheet .yolo-stops'))) && /Fallback C/.test(txt($('#sheet .yolo-stops'))) && !/guarded/.test(txt($('#sheet .yolo-stops')) + txt($('#sheet .yolo-list'))) && /One guarded ask is not judged here/.test(txt($('#sheet .yolo-guarded'))), txt($('#sheet')).slice(0, 300));
    key('Escape'); var reopened = clone(picks); reopened.as_of += 1; reopened.columns[0].cards[0].reopened = true;
    H.apply(reopened); click($('#main .shipbar [data-mode="yolo"]'));
    read('yolo: a reopened ask stops its whole document, even with a plain recommendation', $$('#sheet .yolo-list li').length === 1 && /RELAYED one-way ask/.test(txt($('#sheet .yolo-list'))) && /reopened/.test(txt($('#sheet .yolo-stops'))));
    key('Escape'); H.apply(picks); click($('#main .shipbar [data-mode="yolo"]'));
    key('Enter', true); var held = $('#sheet').classList.contains('on') && on() !== 'yolo';   // a held key's repeat
    key('Enter');
    read('Return confirms yolo; a held Enter\'s repeat does not', held && !$('#sheet').classList.contains('on') && on() === 'yolo', on());
    // a mode set on the ship since the pick is the newer word: the pick here is ignored, and back again once it is not
    var moved = clone(H.S()); moved.as_of += 1; moved.timeline.filter(function (t) { return t.id === 'ship0'; })[0].mode = 'ask'; H.apply(moved);
    var stale = on() === 'ask' && !/picked here/.test(txt($('#main .shipbar')));
    var again = clone(moved); again.as_of += 1; again.timeline.filter(function (t) { return t.id === 'ship0'; })[0].mode = 'default'; H.apply(again);
    stale = stale && on() === 'yolo' && /picked here/.test(txt($('#main .shipbar')));
    click($('#main .shipbar [data-mode="auto"]'));
    read('the ship\'s own mode again leaves nothing in this browser; a mode set on the ship since a pick outranks it', stale && on() === 'auto' && !JSON.parse(localStorage.getItem('helm-modes') || '{}').ship0, localStorage.getItem('helm-modes'));
    read('a ship\'s page: its cards for you and its tasks', $$('#main [data-k="ship-owed"] .card').length === 3 && $$('#main .tasktbl tbody tr').length === 4, $$('#main [data-k="ship-owed"] .card').length + ' cards, ' + $$('#main .tasktbl tbody tr').length + ' tasks');
    var original = clone(H.S()), compiled = clone(original), joined = true;
    compiled.columns.forEach(function (col, i) { col.cards = i === 0 ? [compiled.compiled_pick] : []; });
    var relay = clone(compiled.compiled_pick); relay.key = 'ask:ship0/S1#D1'; relay.plan_id = 'ship0'; delete relay.plan_ids; delete relay.branch;   // a task's relay may carry no branch
    compiled.columns.filter(function (col) { return col.name === 'Parked / Relayed'; })[0].cards.push(relay);
    compiled.as_of += 1; H.apply(compiled);
    ['ship0', 'ship1'].forEach(function (id) {
      H.ship(id); click($('#main .shipbar [data-mode="yolo"]'));
      joined = joined && $$('#main [data-k="ship-owed"] .card').length === 1 && /A one-way pick/.test(txt($('#main [data-k="ship-owed"]'))) &&
        $$('#sheet .yolo-list li').length === 1 && /A one-way pick/.test(txt($('#sheet .yolo-list')));
      key('Escape');
    });
    read('a polled decision appears in For you and yolo on every compiled ship; a later task relay never repeats its pick', joined);
    H.go('fleet');
    var fleetJoined = ['ship0', 'ship1'].every(function (id) {
      return txt($('#main [data-k="lane-ships:' + id + '"] .fc.need .ft')) === '1 decision';
    });
    ['repos', 'whom'].forEach(function (g) {
      click($('#main [data-group="' + g + '"]'));
      fleetJoined = fleetJoined && $$('#main .fc.need').length === 1 && txt($('#main .fc.need .ft')) === '1 decision';
    });
    click($('#main [data-group="ships"]'));
    var snoozed = clone(compiled); snoozed.as_of += 1; snoozed.later = [{ key: 'compiled-pick' }]; H.apply(snoozed);
    fleetJoined = fleetJoined && $$('#main .fc.need').length === 0;
    read('Fleet counts a shared decision once per ship, once per repo or person, and nowhere while Later holds it', fleetJoined);
    H.apply(original); H.ship('ship0');
    if (phone) read('a ship\'s page at 390: its steps as cards, the ladder hidden', $$('#main .tasklist .sl-card').filter(shown).length === 4 && !shown($('#main [data-k="ship-ladder"] .ladder')));
    else read('a ship\'s page: its ladder unfolded on its own axis', $$('#main [data-k="ship-ladder"] .lr.task').length === 4 && !!$('#main [data-k="ship-ladder"] .lr.axis'));
    milestone = $(phone ? '#main .tasklist .milestones' : '#main .ladder .milestone');
    read('a ship\'s page: its milestone and open count remain visible', shown(milestone) && /S3 lands/.test(txt(milestone)) && /2 open/.test(txt(milestone)), txt(milestone));
    noScroll('A ship\'s page');
    var shortName = clone(H.S()), fits = true, widths = [];
    ['Fleet dispatch queue capacity and runner eligibility', 'FleetDispatchQueueCapacityAndRunnerEligibility'].forEach(function (topic) {
      var named = clone(shortName); named.as_of += 1; named.timeline[0].plan = topic; H.apply(named);
      var title = $('#main .vh h1 .ship.big'), box = title.getBoundingClientRect();
      fits = fits && txt(title) === topic && title.scrollWidth <= title.clientWidth + 1 && box.right <= w + 1 && document.documentElement.scrollWidth <= w + 1;
      widths.push(title.scrollWidth + '/' + title.clientWidth + ', page ' + document.documentElement.scrollWidth);
    });
    read('a ship\'s page: long and unbroken topics remain complete within the page width', fits, widths.join(' | '));
    H.apply(shortName);
    H.go('ships');
    click(phone ? $('#main .shiplist [data-goship="ship15"]') : $('#main .ship-row[data-k="sr-ship15"] a.ship'));
    var reduced = matchMedia('(prefers-reduced-motion: reduce)').matches, fired = $$('.fxlayer').length === 1;
    read('a shipped ship\'s first open sets off the fireworks (the still burst when motion is reduced)', (reduced || fired) && /Shipped/.test(txt($('.vh'))) && !!$('.vh .shipped-line'), 'reduced ' + reduced + ', layer ' + fired);
    if (window.FX && FX.stop) FX.stop();
    H.go('ships'); click(phone ? $('#main .shiplist [data-goship="ship15"]') : $('#main .ship-row[data-k="sr-ship15"] a.ship'));
    read('a second open of it is quiet', !$$('.fxlayer').length, $$('.fxlayer').length);
    click($('#main [data-act="fireworks"]'));
    read('"fireworks again" plays them again', reduced || $$('.fxlayer').length === 1, $$('.fxlayer').length);
    if (window.FX && FX.stop) FX.stop();
    var receipt = clone(H.S()), directions = true;
    [-3600, 0, 3600].forEach(function (delta) {
      var near = clone(receipt), L = near.timeline[15].ladder; near.as_of += 1;
      L.shipped = L.due + delta; L.slip_days = 0.0; L.late = delta > 0; H.apply(near);
      var fact = $('#main .fact.shipped .fs');
      directions = directions && txt(fact).indexOf(delta > 0 ? '0.0 d after due' : delta < 0 ? '0.0 d before due' : 'on time') >= 0 &&
        !!fact.querySelector(delta > 0 ? '.t-wait' : '.t-ok');
    });
    read('a shipped receipt uses the timestamps for before, on time and after due when slip rounds to zero', directions);
    H.apply(receipt);
    H.ship('no-such-ship');
    read('a ship no longer on the board says so', /not on the board/.test(txt($('#main'))));
    var S0 = H.S(), few = clone(S0); few.as_of += 1; few.timeline = few.timeline.slice(0, 3); H.apply(few);   // three ships: a boat each
    var boats = $$('#strip .boat'), lone = boats.filter(function (b) { return !b.querySelector('.bn'); });
    read('the sea: a lone boat opens its ship\'s page', lone.length === 3 && lone.every(function (b) { return /view=ship&ship=ship\d+$/.test(b.getAttribute('href')) && b.dataset.goship; }), lone.length + ' lone of ' + boats.length);
    var all = clone(S0); all.as_of += 2; H.apply(all);
    var many = $$('#strip .boat').filter(function (b) { return b.querySelector('.bn'); });
    read('the sea: past twelve ships, a boat for several opens Ships', many.length > 0 && many.every(function (b) { return b.dataset.view === 'ships' && !b.dataset.goship; }), many.length);
    H.go('decide');
  }

  function round2() {   // round 2: the strip stays, a focused button keeps its focus, a select is typing, the stall count may be unknown
    var S0 = H.S(), waves = $('#strip .waves'), boat = $('#strip .boat'), q1 = clone(S0); q1.as_of += 1; H.apply(q1);
    read('a poll that moves nothing on the strip keeps its waves and boats (their motion goes on)', waves === $('#strip .waves') && boat === $('#strip .boat') && waves.isConnected);
    // the theme is data-theme plus data-night (dark → night keeps data-theme dark), and three presses come back to it
    var tst = function () { var r = document.documentElement; return r.dataset.theme + (r.hasAttribute('data-night') ? '+night' : ''); };
    var tb = $('#strip [data-act="theme"]'), th = tst(); tb.focus(); tb.click();
    read('the theme button keeps its focus when pressed', tst() !== th && document.activeElement === tb && tb.isConnected, document.activeElement && document.activeElement.outerHTML.slice(0, 60));
    tb.click(); tb.click(); tb.blur();
    read('three presses of the theme button come back to the theme it started at', tst() === th, tst() + ' from ' + th);
    var sel = document.createElement('select'); sel.innerHTML = '<option>A</option><option>B</option>'; $('#main article.doc .dq').appendChild(sel); sel.focus();
    th = document.documentElement.dataset.theme; sel.dispatchEvent(new KeyboardEvent('keydown', { key: 't', bubbles: true }));
    read('a key typed into a select fires no shortcut', document.documentElement.dataset.theme === th);
    sel.blur(); sel.remove();
    var q2 = clone(H.S()); q2.as_of += 30; q2.header.stalled = null; H.apply(q2); H.go('fleet');
    read('a stall count the judge could not read says unknown, never 0', /stalls unknown/.test($('#side').textContent) && !/\b0 stalls\b/.test($('#side').textContent), $('#side .watch') && $('#side .watch').textContent);
    H.go('decide');
    // the save strip: a clear or an edit after a Save is unsaved again
    var d0 = H.S().queue.docs[0].key, bar = $('#savebar');
    H.draft(d0, 'D1', 'A'); H.draft(d0, 'D2', 'B'); document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', metaKey: true, bubbles: true }));
    var clean = !bar.classList.contains('dirty');
    H.draft(d0, 'D2', '');
    read('a clear after a Save is unsaved again', clean && bar.classList.contains('dirty'), bar.textContent);
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', metaKey: true, bubbles: true }));
    var clean2 = !bar.classList.contains('dirty'); H.draft(d0, 'D1', 'A, changed');
    read('an edit after a Save is unsaved again, and a Save keeps what it saved', clean2 && bar.classList.contains('dirty') && H.saved()[d0].items.D1 === 'A', JSON.stringify(H.saved()[d0]));
    H.draft(d0, 'D1', '');
    // the theme set from outside (theme.js following the system): the strip's icon follows, read after the observer
    // a set from outside writes light or dark, never night: data-night goes with it, as theme.js's set() does
    window.__th = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.removeAttribute('data-night'); document.documentElement.dataset.theme = window.__th;
  }
  function after() {
    var icon = ($('#strip [data-act="theme"] svg') || {}).innerHTML || '';
    // what a press goes to: from light the moon (dark), from dark the stars (night); the sun (light) only in night
    read('a theme set from outside redraws the strip\'s icon', !/circle/.test(icon) && /M8 2\.5/.test(icon) === (window.__th === 'dark') && /M14\.5 11\.2/.test(icon) === (window.__th === 'light'), window.__th + ' ' + icon.slice(0, 40));
  }
  function reconcile() {
    var S0 = H.S(), find = $('#side .findin');
    find.focus(); find.value = 'tide'; find.setSelectionRange(1, 3);
    var card = $('#main article.doc .dq'), ck = card.getAttribute('data-k');
    var ta = document.createElement('textarea'); ta.setAttribute('data-k', 'answer'); card.appendChild(ta); ta.value = 'A, and keep the old pin';
    var before = $$('#main article.doc').map(function (a) { return a.getAttribute('data-k'); });
    // poll 1: change the ages as well as the input order: equal ages sort by key, so reversing them alone moves nothing.
    var S1 = clone(S0); S1.as_of += 30; S1.queue.docs.reverse();
    S1.queue.docs.forEach(function (d, i) { d.oldest = S1.as_of - (S1.queue.docs.length - i) * 86400; });
    S1.columns[0].cards.push({ column: S1.columns[0].name, kind: 'pr', key: 'pr-new', title: 'Another pull request', repo: 'demo' });
    S1.queue.groups.forEach(function (g) { if (g[0] === 'land') g[1].push('pr-new'); }); H.apply(S1);
    var after = $$('#main article.doc').map(function (a) { return a.getAttribute('data-k'); });
    read('poll 1 reorders the docs within their groups', after.join() !== before.join() && after.slice().sort().join() === before.slice().sort().join(), after.join());
    read('poll 1 keeps the find field focused, its text and selection', document.activeElement === find && find.value === 'tide' && find.selectionStart === 1 && find.selectionEnd === 3,
      (document.activeElement === find) + ' ' + find.value + ' ' + find.selectionStart + '-' + find.selectionEnd);
    read('poll 1 keeps the typed answer in its card', ta.isConnected && ta.value === 'A, and keep the old pin' && ta.parentNode && ta.parentNode.getAttribute('data-k') === ck);
    read('poll 1 draws the new count', ($('#side .vw[data-view="decide"] .vb') || {}).textContent === '11', ($('#side .vw[data-view="decide"] .vb') || {}).textContent);
    // poll 2: the doc's items reordered and a card's title changed
    var S2 = clone(S1); S2.as_of += 30; var d = S2.queue.docs.filter(function (x) { return x.items.indexOf(ck) >= 0; })[0]; d.items.reverse();
    S2.columns[0].cards.forEach(function (c) { if (c.key !== ck) c.title += ' (moved)'; }); H.apply(S2);
    read('poll 2 keeps the answer through a reorder of its doc', ta.isConnected && ta.value === 'A, and keep the old pin');
    read('poll 2 draws the changed titles', /\(moved\)/.test($('#main').textContent));
    // poll 3: the card the answer sits in has left the board
    var S3 = clone(S2); S3.as_of += 30; S3.columns[0].cards = S3.columns[0].cards.filter(function (c) { return c.key !== ck; });
    S3.queue.docs.forEach(function (x) { x.items = x.items.filter(function (k) { return k !== ck; }); }); H.apply(S3);
    read('poll 3 keeps a draft whose card left', ta.isConnected && ta.value === 'A, and keep the old pin');
    read('poll 3 still keeps the find field', document.activeElement === find && find.value === 'tide');
    // no draft: a card that left is gone
    find.value = ''; find.blur(); ta.value = ''; var S4 = clone(S3); S4.as_of += 30; H.apply(S4);
    read('with no draft a card that left is removed', !ta.isConnected);
    // a focused link holds nothing: its card is drawn once when its key changes, and a view switch leaves one body
    var link = $('#main article.doc .dq button.opt'), lk = link.closest('.dq').getAttribute('data-k'), lt = link.closest('.dq').querySelector('.dq-t').textContent;
    link.focus();
    var S5 = clone(S4); S5.as_of += 30; S5.columns[0].cards.forEach(function (c) { if (c.key === lk) c.key = lk + '~2'; });
    S5.queue.docs.forEach(function (x) { x.items = x.items.map(function (k) { return k === lk ? lk + '~2' : k; }); }); H.apply(S5);
    read('a focused option\'s question is drawn once when its key changes', $$('#main .dq .dq-t').filter(function (t) { return t.textContent === lt; }).length === 1,
      $$('#main .dq .dq-t').filter(function (t) { return t.textContent === lt; }).length);
    $('#main article.doc .dq button.opt').focus(); key('g'); key('f');
    var bodies = $$('#main > .vbody').filter(function (b) { return !b.hidden; });
    read('a view switch with a focused link leaves one body shown, the new view\'s', bodies.length === 1 && bodies[0].getAttribute('data-k') === 'body-fleet' && !$$('#main article.doc').filter(shown).length,
      bodies.map(function (b) { return b.getAttribute('data-k'); }).join(','));
    H.go('decide');
    var ta2 = document.createElement('textarea'); ta2.setAttribute('data-k', 'answer2'); $('#main article.doc .dq').appendChild(ta2); ta2.value = 'kept while away'; ta2.focus();
    H.go('ships');
    bodies = $$('#main > .vbody').filter(function (b) { return !b.hidden; });
    read('a switch away from a typed answer shows the new view alone, the answer kept hidden', bodies.length === 1 && bodies[0].getAttribute('data-k') === 'body-ships' && ta2.isConnected && !shown(ta2),
      bodies.map(function (b) { return b.getAttribute('data-k'); }).join(',') + ' ' + ta2.isConnected);
    H.go('decide');
    read('back on Decide the typed answer is there', ta2.isConnected && shown(ta2) && ta2.value === 'kept while away');
    // a select and a checkbox: a choice holds, an untouched box does not
    var c0 = $('#main article.doc .dq'), sel = document.createElement('select'); sel.setAttribute('data-k', 'pick');
    sel.innerHTML = '<option>A</option><option>B</option>'; c0.appendChild(sel); sel.value = 'B';
    var c1 = $$('#main article.doc .dq')[1], box = document.createElement('input'); box.type = 'checkbox'; box.setAttribute('data-k', 'box'); c1.appendChild(box);
    ta2.value = ''; ta2.blur(); var S6 = clone(H.S()); S6.as_of += 30; H.apply(S6);
    read('a changed select holds its choice; an untouched checkbox holds nothing', sel.isConnected && sel.value === 'B' && !box.isConnected, sel.isConnected + ' ' + box.isConnected);
    var cs = $$('#main article.doc .dq'), us = document.createElement('select'), rg = document.createElement('input');
    us.innerHTML = '<option>A</option><option>B</option>'; cs[2].appendChild(us); rg.type = 'range'; cs[3].appendChild(rg);
    var gone = [cs[2].getAttribute('data-k'), cs[3].getAttribute('data-k')], S7 = clone(H.S()); S7.as_of += 30;
    S7.columns[0].cards = S7.columns[0].cards.filter(function (c) { return gone.indexOf(c.key) < 0; });
    var sd = sel.closest('article.doc').dataset.docid, sg = sel.closest('.grp').id;
    S7.queue.docs.forEach(function (x) { x.items = x.items.filter(function (k) { return gone.indexOf(k) < 0; }); }); H.apply(S7);
    var drawn7 = $$('#main article.doc').filter(function (a) { return a.dataset.docid === sd; });
    read('a doc that changes group holding a draft is drawn once, in its new group, the draft kept (S11)', drawn7.length === 1 && sel.isConnected && sel.value === 'B' && sel.closest('.grp').id !== sg,
      drawn7.map(function (a) { return a.closest('.grp').id; }).join(',') + ' from ' + sg + ' ' + sel.isConnected);
    read('an untouched select or range holds nothing: their cards leave', !us.isConnected && !rg.isConnected, us.isConnected + ' ' + rg.isConnected);
    sel.value = 'A';
    round2();
    clicks();
  }
  function clicks() {   // the landing review: a bare [data-view] matched #main and <body>, so every click was a view change
    var seen = null; function spy(e) { seen = e.defaultPrevented; e.preventDefault(); }   // runs after the board's handler; never navigates
    addEventListener('click', spy);
    function click(el) { seen = null; el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true })); return seen; }
    var card = $('#main article.doc .dq'), ln = document.createElement('a'); ln.href = 'https://example.org/'; ln.target = '_blank'; ln.textContent = 'Course'; card.appendChild(ln);
    read('a card\'s link opens: its click is not taken as a view change', click(ln) === false, seen);
    ln.remove();
    H.go('decide'); key('?'); var h2 = $('#sheet h2') || $('#sheet');
    click(h2); read('a click inside the keys sheet leaves it open', $('#sheet').classList.contains('on'), $('#sheet').className);
    H.go('decide'); $('[data-act="contents"]') ? click($('[data-act="contents"]')) : null; $('#csheet').classList.add('on');
    click($('#csheet .findin')); read('a click on the contents sheet\'s find field leaves it open', $('#csheet').classList.contains('on'), $('#csheet').className);
    H.go('decide'); removeEventListener('click', spy);
    var t0 = Date.now; key('g'); Date.now = function () { return t0.call(Date) + 5000; }; key('f'); Date.now = t0;
    read('a g left waiting goes stale: an f 5 s later stays on Decide', document.body.dataset.view === 'decide', document.body.dataset.view);
  }

  function decide() {
    var S = H.S(), K = H.kdc, docs = S.queue.docs, wide = innerWidth >= 1100, opened = [];
    window.open = function (u) { opened.push(u); return null; };   // step 2 on a deploy opens the Course page's own tab
    var spy = function (e) { e.preventDefault(); }; addEventListener('click', spy);   // runs after the board's handler; never navigates
    function click(el) { el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true })); }
    function q(d, n) { var k = docs[d].key + '#D' + n; return $$('#main .dq[data-item]').filter(function (x) { return x.dataset.k === k; })[0]; }
    function dr(d, n) { var x = (H.drafts()[docs[d].key] || {})['D' + n]; return x ? x.text : ''; }
    function at(el, kopt) { K.K.focus(el, kopt === undefined ? null : kopt, false); }
    function k2(k, o) { var e = new KeyboardEvent('keydown', Object.assign({ key: k, bubbles: true, cancelable: true }, o || {})); (document.activeElement && document.activeElement !== document.body ? document.activeElement : document).dispatchEvent(e); }
    read('no script error', !(window.__errs || []).length, (window.__errs || []).join(' | '));
    read('no sideways scroll', document.documentElement.scrollWidth <= innerWidth + 1, document.documentElement.scrollWidth + ' > ' + innerWidth);
    read('keel\'s controller runs the board\'s questions', !!K && $$('#main .dq[data-item]').length === 12, $$('#main .dq[data-item]').length);
    // the groups by why: a step waits, one way or held, the rest; one-question docs batched
    var ids = function (g) { return $$('#g-' + g + ' article.doc, #g-' + g + ' .one').map(function (x) { return x.dataset.docid === docs[0].key ? 0 : docs.map(function (d) { return d.key; }).indexOf(x.dataset.docid); }).join(','); };
    read('the groups by why: a step waits (0), one way or held (1, 5 and the batched 4), the rest (2 and the batched 3)', ids('waits') === '0' && ids('oneway') === '1,5,4' && ids('rest') === '2,3',
      ids('waits') + ' | ' + ids('oneway') + ' | ' + ids('rest'));
    read('a one-question doc sits in its group\'s batch', $$('#g-oneway .batch .one').length === 1 && $$('#g-rest .batch .one').length === 1);
    // the counted tabs, the tier line, the memo
    var cats = $$('.cats .cat').map(function (c) { return c.dataset.cat + ' ' + c.querySelector('b').textContent; }).join(', ');
    read('the counted tabs: All, Decisions, To land, Stuck, Waiting, People, Later', cats === 'all 10, decisions 9, land 1, stuck 0, waiting 0, people 0, later 0', cats);
    var seg = $$('.spectrum i').map(function (i) { return i.className + ':' + i.style.flexGrow; }).join(' ');
    read('the tier line: yours, held, irreversible, safe, what the skippers take', seg === 'yours:1 held:1 irreversible:3 safe:4 taken:3', seg);
    read('the head says the decisions owed, in a sentence', ($('.vh h1') || {}).textContent === '9 decisions need you.', ($('.vh h1') || {}).textContent);
    // a mode folds what it takes: auto takes the safe questions of the docs left to it
    var fold = $$('#main .dq.folded').map(function (x) { return x.dataset.k.split('/d').pop() + ' ' + x.querySelector('.who').textContent; }).join(' | ');
    read('auto folds the safe questions it takes to two lines, saying so', $$('#main .dq.folded').length === 3 && /auto takes A/.test(fold) && /auto takes C/.test(fold) && /auto takes B/.test(fold), fold);
    var tab = $('.cat[data-cat="land"]'); click(tab);
    read('a tab filters the feed to its kind', !$$('#main .doc').length && !!$('#g-land') && $('.cat.on').dataset.cat === 'land', $$('#main .doc').length + ' docs');
    click($('.cat[data-cat="all"]'));
    read('All brings every group back', $$('#main .dq[data-item]').length === 12);
    // keel's keys on a board question: ↓ rows, → across, Return chooses, a one-way pick asks for its confirm, Return again takes it
    var h1 = q(1, 1); at(h1);
    k2('ArrowDown'); var r1 = K.K.kopt; k2('ArrowRight'); var r2 = K.K.kopt;
    read('↓ rings the first row\'s first option, → the next', r1 === 'A' && r2 === 'B', r1 + ' ' + r2);
    k2('Enter');
    read('Return on a held pick asks for its confirm and saves nothing yet', q(1, 1).classList.contains('confirming') && !dr(1, 1) && /held/i.test(q(1, 1).querySelector('.confirm').textContent), q(1, 1).className);
    k2('Enter');
    read('Return again takes it: the pick is this browser\'s draft', dr(1, 1) === 'B' && q(1, 1).querySelector('.opt.pick') && q(1, 1).querySelector('.opt.pick').dataset.letter === 'B', dr(1, 1));
    var r0 = clone(H.S()); r0.as_of += 30; H.apply(r0);   // the redraw a pick schedules: the doc moves from one way to the rest
    // a pick keeps its doc in its group (the owner, 2026-12-13: a doc whose last item was picked ran to the end of the rest,
    // and read as gone before its Save); only a mode's take moves a doc, as the cases below on auto and yolo read
    read('a pick keeps its doc in its group, drawn once', $$('#main .dq[data-item]').length === 12 && $$('#main [data-docid="' + docs[1].key.replace(/"/g, '\\"') + '"]').length === 1 && !!q(1, 1).closest('#g-oneway'),
      $$('#main .dq[data-item]').length + ' questions; doc 1 in ' + $$('#main [data-docid="' + docs[1].key.replace(/"/g, '\\"') + '"]').map(function (x) { return x.closest('.grp').id; }).join(','));
    var age = clone(H.S()); age.as_of += 30; age.queue.docs[1].oldest = new Date(age.as_of * 1000).toISOString(); H.apply(age);
    read('a picked doc sorts by its own age in the group it keeps', ids('oneway') === '5,1,4', ids('oneway'));
    r0.as_of = age.as_of + 30; H.apply(r0);
    at(q(1, 2)); k2('r');
    read('R takes the recommended on a safe question', dr(1, 2) === '= recommended', dr(1, 2));
    at(q(0, 3)); k2('r');
    // course-priority: a conditional is the owner's to take as written; the builder settles the condition
    read('R takes a conditional pick as written', dr(0, 3) === '= recommended' && q(0, 3).classList.contains('cond-taken'), dr(0, 3) + ' ' + q(0, 3).className);
    H.draft(docs[0].key, 'D3', ''); var rc = clone(H.S()); rc.as_of += 30; H.apply(rc);   // owed again, as the cases below expect
    // an unmarked conditional (keel's third tier field `unmarked`: no Reversible line) is refused, as an unmarked plain pick
    // is, and draws no Take button
    var unPre = clone(H.S()), un = clone(unPre); un.as_of += 30;
    un.columns[0].cards.forEach(function (c) { if (c.key === docs[0].key + '#D3') c.tier = ['yours', 'conditional', 'unmarked']; }); H.apply(un);
    at(q(0, 3)); k2('r');
    read('R refuses an unmarked conditional pick and says why', !dr(0, 3) && /Reversible line is missing/.test($('#toast').textContent) && !q(0, 3).querySelector('.dq-f [data-act="rec"]'),
      dr(0, 3) + ' / ' + $('#toast').textContent);
    unPre.as_of = un.as_of + 30; H.apply(unPre);
    // a conditional row with no third field comes from a helmlib older than it: it reads unmarked, so R refuses it until the
    // next poll (fail-closed, as tierOf); a row carrying `reversible` is taken as written
    var two = clone(unPre); two.as_of += 30;
    two.columns[0].cards.forEach(function (c) { if (c.key === docs[0].key + '#D3') c.tier = ['yours', 'conditional']; }); H.apply(two);
    at(q(0, 3)); k2('r');
    // so does a word this board does not know, and a row that names tier and class apart
    var fails = [['yours', 'conditional', 'something new'], 'yours'].map(function (t) { var y = clone(two); two.as_of = y.as_of += 30;
      y.columns[0].cards.forEach(function (c) { if (c.key === docs[0].key + '#D3') { c.tier = t; c.cls = 'conditional'; } }); H.apply(y); return q(0, 3).dataset.oneway; }).join();
    // a tick on a `Pick: any` whose one-way class was not known yet asked nothing: once it is, R still asks
    function any(tier) { var y = clone(two); two.as_of = y.as_of += 30; y.columns[0].cards.forEach(function (c) { if (c.key === docs[0].key + '#D3') {
      c.tier = tier; c.pick_mode = 'any'; c.hash = 'p1'; } }); H.apply(y); }
    any(['yours', 'conditional']); at(q(0, 3)); k2('a'); var ticked = q(0, 3).dataset.confirmed === '1' && dr(0, 3) === 'A';
    any(['yours', 'conditional', 'irreversible']); at(q(0, 3)); k2('r'); var anyAsks = q(0, 3).classList.contains('confirming') && dr(0, 3) === 'A';
    k2('Escape'); H.draft(docs[0].key, 'D3', ''); two.as_of += 30; H.apply(two); at(q(0, 3)); k2('r');
    read('R refuses a two-field conditional row (no third tier field) as unmarked, and any row that does not say reversible; a tick from before the class was known confirms nothing',
      fails === 'unmarked,unmarked' && ticked && anyAsks && !dr(0, 3) && /Reversible line is missing/.test($('#toast').textContent) && q(0, 3).dataset.oneway === 'unmarked',
      [fails, ticked, anyAsks, dr(0, 3), q(0, 3).dataset.oneway, $('#toast').textContent].join(' / '));
    var rev = clone(two); rev.as_of += 30;
    rev.columns[0].cards.forEach(function (c) { if (c.key === docs[0].key + '#D3') c.tier = ['yours', 'conditional', 'reversible']; }); H.apply(rev);
    at(q(0, 3)); k2('r');
    read('R takes a conditional row whose third field is reversible, with no confirm', dr(0, 3) === '= recommended' && !q(0, 3).dataset.oneway, dr(0, 3) + ' / ' + q(0, 3).dataset.oneway);
    H.draft(docs[0].key, 'D3', ''); rev.as_of += 30;
    rev.columns[0].cards.forEach(function (c) { if (c.key === docs[0].key + '#D3') c.tier = ['yours', 'conditional', 'irreversible']; }); H.apply(rev);
    // a click on a one-way conditional's Take (Chrome focuses the button), then Return: the button lets go, so Return confirms
    var tk = q(0, 3).querySelector('.dq-f [data-act="rec"]'); tk.focus(); click(tk);
    var asks = q(0, 3).classList.contains('confirming') && !dr(0, 3), letGo = document.activeElement !== tk; k2('Enter');
    read('a one-way conditional\'s Take asks first, and Return then confirms it', asks && letGo && dr(0, 3) === '= recommended', asks + ' / ' + letGo + ' / ' + dr(0, 3));
    H.draft(docs[0].key, 'D3', ''); rev.as_of += 30; H.apply(rev);
    // the poll cuts a recommendation at 80 characters: the card shows the whole of what it offers to take, from the item's text
    var whole = 'A if the probe on the yard node shows the bridge answering within the hour, else B with the old road kept';
    function cut(item, hash) { var x = clone(rev); x.as_of = rev.as_of += 30; x.columns[0].cards.forEach(function (c) { if (c.key === docs[0].key + '#D3') {
      c.recommended = whole.slice(0, 80); c.hash = hash; c.section = Object.assign({}, c.section, { item: item }); } }); H.apply(x); }
    cut('- **D3 — Which?**\n\n  ➤ Recommended: ' + whole.replace(', else', ',\n  else') + '\n', 'h1');
    var said = q(0, 3).querySelector('.dq-cond').textContent; cut('- **D3 — Which?**', 'h1');
    var note = q(0, 3).querySelector('.dq-cond').textContent, tail = '\n  - the bridge answers\n  1. the old road reads';
    // keel keeps plain list lines in the recommendation, and ends it at the options; the item's own cap leaves a cut one
    cut('- **D3 — Which?**\n\n  ➤ Recommended: ' + whole + tail + '\n  - A — fast\n  - B — safe\n', 'h1');
    var listed = q(0, 3).querySelector('.dq-cond').textContent; cut('- **D3 — Which?**\n\n  ➤ Recommended: ' + whole + ' and …', 'h1');
    var capped = q(0, 3).querySelector('.dq-cond').textContent; cut('- **D3 — Which?**', 'h1');
    read('a conditional the poll cut shows whole beside its Take, its list lines too, or says it is cut', said.indexOf(whole) >= 0 && !/cut here/.test(said) &&
      listed.indexOf(whole + ' - the bridge answers 1. the old road reads') >= 0 && !/A — fast|cut here/.test(listed) && /cut here: the doc/.test(capped) && /answering within the.*… \(cut here/.test(note),
      [said, listed, capped, note].join(' / '));
    // a take under typed words does not come back once a poll edited its item; on an unmoved item it does
    function type(v) { var w = q(0, 3).querySelector('textarea'); w.value = v; w.dispatchEvent(new Event('input', { bubbles: true })); }
    at(q(0, 3)); k2('r'); k2('Enter'); type('wait'); type(''); var same = dr(0, 3);
    type('wait'); cut('- **D3 — Which?**', 'h2'); type('');
    var moved = dr(0, 3), movedSays = $('#toast').textContent;
    // the words Saved, then deleted on an edited item, do not come back either; nor does an R on a question made the owner's
    var keptSaved = localStorage.getItem('helm-saved');
    k2('r'); k2('Enter'); type('wait'); var sv = H.saved(); sv[docs[0].key] = { at: 1, items: { D3: 'wait' } }; localStorage.setItem('helm-saved', JSON.stringify(sv)); cut('- **D3 — Which?**', 'h3'); type(''); var savedBack = dr(0, 3);
    if (keptSaved == null) localStorage.removeItem('helm-saved'); else localStorage.setItem('helm-saved', keptSaved);
    H.draft(docs[0].key, 'D3', ''); cut('- **D3 — Which?**', 'h3'); at(q(0, 3)); k2('r'); k2('Enter'); type('wait');
    var ro = clone(H.S()); ro.as_of = rev.as_of += 30; ro.columns[0].cards.forEach(function (c) { if (c.key === docs[0].key + '#D3') c.tier = ['yours', 'reopened']; }); H.apply(ro);
    type(''); var reopened = dr(0, 3);
    read('a take under typed words comes back on the same item, never on an edited or a reopened one, nor do the words once Saved', same === '= recommended' && !moved && /text changed: your R on it was dropped$/.test(movedSays) &&
      !savedBack && !reopened && /yours now \(reopened\)/.test($('#toast').textContent), [same, moved, movedSays, savedBack, reopened, $('#toast').textContent].join(' / '));
    unPre.as_of = rev.as_of + 30; H.apply(unPre);
    // the rows as the eye sees them: three short options in one row at 1440, two then one at 720, one a row on a phone
    at(q(0, 2)); var nrows = K.K.rows(q(0, 2)).length, walk = [];
    for (var wi = 0; wi < 8 && K.K.cur() === q(0, 2); wi++) { k2('ArrowDown'); walk.push(K.K.cur() === q(0, 2) ? K.K.kopt : 'next'); }
    var rows = { 1440: 'A free next', 720: 'A C free next', 390: 'A B C free next' }[innerWidth];
    read('↓ walks the ' + nrows + ' rows (' + rows + '), the words last, then on to the next question', walk.join(' ') === rows && walk.length === nrows + 1 && K.K.cur() === q(0, 3), walk.join(' '));
    at(q(0, 1)); k2('c');
    read('a letter picks directly', dr(0, 1) === 'C', dr(0, 1));
    var wd = $('#free-' + q(0, 1).dataset.id); wd.value = 'Neither: wait for the node'; wd.dispatchEvent(new Event('input', { bubbles: true }));
    read('typed words are the answer and the letter goes (one answer, never both)', dr(0, 1) === 'Neither: wait for the node' && !q(0, 1).querySelector('button.opt.pick'), dr(0, 1));
    at(q(0, 1)); k2('j');
    read('J moves to the next question', K.K.cur() === q(0, 2), K.K.cur() && K.K.cur().dataset.k);
    // round 1's regressions: a poll during a one-way confirm draws its box again; a ringed question that leaves rings nothing
    var ir = q(0, 2); at(ir); click(ir.querySelector('button.opt[data-letter="A"]'));
    var p1 = clone(H.S()); p1.as_of += 30; H.apply(p1);
    read('a poll during a one-way confirm keeps its words and buttons', q(0, 2).classList.contains('confirming') && q(0, 2).querySelectorAll('.confirm .btns button').length === 2 && /Irreversible/.test(q(0, 2).querySelector('.confirm').textContent),
      q(0, 2).querySelector('.confirm').textContent.slice(0, 60));
    k2('Escape');
    var keep = clone(H.S()); at(q(5, 1)); var gone = q(5, 1).dataset.k, p2 = clone(H.S()); p2.as_of += 30;   // an unanswered one: a fresh pick holds its question until the redraw
    p2.columns[0].cards = p2.columns[0].cards.filter(function (c) { return c.key !== gone; }); p2.queue.docs.forEach(function (x) { x.items = x.items.filter(function (k) { return k !== gone; }); });
    var before = JSON.stringify(H.drafts()); H.apply(p2); k2('r');
    var dd = H.drafts(), bb = JSON.parse(before), diff = []; Object.keys(dd).forEach(function (k) { Object.keys(dd[k]).forEach(function (i) { if (!bb[k] || !bb[k][i] || bb[k][i].text !== dd[k][i].text) diff.push(k.split(':').pop() + '#' + i + '=' + dd[k][i].text); }); });
    read('a ringed question that left the board rings nothing: R then answers nothing', !diff.length && !K.K.cur(), diff.join(' ') + ' cur=' + (K.K.cur() && K.K.cur().dataset.k));
    keep.as_of += 60; H.apply(keep);   // the question back for Take's case
    // round 3: the find field itself re-derives keel's index: a ringed question it hides rings nothing
    at(q(0, 2)); H.find('small'); var dr0 = JSON.stringify(H.drafts()); k2('r');
    read('a find that hides the ringed question rings nothing: R answers nothing', JSON.stringify(H.drafts()) === dr0 && !K.K.cur(), K.K.cur() && K.K.cur().dataset.k);
    H.find('');
    // the find filter and the keys: a poll leaves the ring where it is drawn
    H.find('Harbour'); at(q(1, 2)); var fp = clone(H.S()); fp.as_of += 30; H.apply(fp);
    read('with a find on, a poll keeps the keys on the ringed question', K.K.cur() === q(1, 2), K.K.cur() && K.K.cur().dataset.k);
    H.find('');
    // Take N safe, then the irreversible behind one confirm
    var take = $('[data-take="' + docs[5].key.replace(/"/g, '\\"') + '"]');
    read('a doc offers Take N safe for its safe questions owed', !!take && /Take 2 safe/.test(take.textContent), take && take.textContent);
    if (take) click(take);
    var ta = $$('.takeall').filter(function (x) { return !x.hidden; })[0];
    read('Take N safe takes the safe picks, then asks once for the irreversible', dr(5, 1) === '= recommended' && dr(5, 2) === '= recommended' && !dr(5, 3) && ta && /Take 1 irreversible/.test(ta.textContent), [dr(5, 1), dr(5, 2), dr(5, 3), ta && ta.textContent].join(' | '));
    var p4 = clone(H.S()); p4.as_of += 30; H.apply(p4);
    ta = $$('.takeall').filter(function (x) { return !x.hidden; })[0];
    read('a redraw keeps Take N\'s second question', !!ta && /Take 1 irreversible/.test(ta.textContent), ta && ta.textContent);
    if (ta) click(ta.querySelector('[data-takeirr]'));
    read('its confirm takes the irreversible one', dr(5, 3) === '= recommended' && !$$('.takeall').filter(function (x) { return !x.hidden; }).length, dr(5, 3));
    // a kept '= recommended' whose question a poll made conditional, the item unchanged (its hash), stays: keel's R takes a
    // conditional as written (course-priority; the Mac render round dropped it); and R on a one-way prose recommendation
    // (no letter) keeps its confirm through a poll
    var back = clone(H.S()), v0 = clone(back); v0.as_of += 30;
    v0.columns[0].cards.forEach(function (c) { if (c.key === docs[5].key + '#D3') { c.tier = ['yours', 'conditional', 'reversible']; c.cls = 'conditional'; c.rec = ''; c.recommended = 'C, if the node is up, else A'; } }); H.apply(v0);
    read('a kept "= recommended" stays once its unchanged question is conditional: taken as written', dr(5, 3) === '= recommended' && /picked/.test(q(5, 3).querySelector('.chip').textContent), dr(5, 3) + ' ' + q(5, 3).querySelector('.chip').textContent);
    var v1 = clone(back); v1.as_of += 60;
    v1.columns[0].cards.forEach(function (c) { if (c.key === docs[0].key + '#D2') { c.tier = 'irreversible'; c.cls = ''; c.rec = ''; c.recommended = 'whichever keeps one host'; } }); H.apply(v1);
    at(q(0, 2)); k2('r'); var v2 = clone(v1); v2.as_of += 30; H.apply(v2);
    read('R on a one-way prose recommendation keeps its confirm through a poll', q(0, 2).classList.contains('confirming') && q(0, 2).querySelectorAll('.confirm .btns button').length === 2 && !dr(0, 2), q(0, 2).className + ' ' + dr(0, 2));
    k2('Escape'); back.as_of = v2.as_of + 30; H.apply(back); H.draft(docs[5].key, 'D3', '= recommended');
    // round 3: words typed in a doc's only one-way question keep it where it is drawn, once, never twice
    var wq = q(4, 1), ww = $('#free-' + wq.dataset.id); at(wq); ww.focus(); ww.value = 'Not yet: after the node\'s week'; ww.dispatchEvent(new Event('input', { bubbles: true }));
    var w1 = clone(H.S()); w1.as_of += 30; H.apply(w1);
    var drawn = function () { return $$('#main [data-docid="' + docs[4].key.replace(/"/g, '\\"') + '"]').map(function (x) { return x.closest('.grp').id; }).join(','); };
    read('typing keeps its doc where it is drawn, once', drawn() === 'g-oneway' && $$('#main .dq[data-item]').length === 12 && document.activeElement === ww, drawn() + ' ' + $$('#main .dq[data-item]').length);
    ww.blur(); var w2 = clone(H.S()); w2.as_of += 30; H.apply(w2);
    read('then, let go, it stays in its group, once', drawn() === 'g-oneway' && $$('#main .dq[data-item]').length === 12 && dr(4, 1) === 'Not yet: after the node\'s week', drawn() + ' ' + $$('#main .dq[data-item]').length);
    // a letter keel refused is never re-derived: a conditional pick keel tiered shows no flag
    var c0 = clone(H.S()); c0.as_of += 30; c0.columns[0].cards.forEach(function (c) { if (c.key === docs[0].key + '#D3') { c.recommended = 'B, if the probe passes, else C'; c.rec = ''; } }); H.apply(c0);
    read('a pick keel names no letter for flags none', q(0, 3).dataset.rec === '' && !q(0, 3).querySelector('.opt.rec'), q(0, 3).dataset.rec);
    // a row with no keel tier is the owner's: no mode folds it, Take never takes it (fail-closed)
    var p5 = clone(H.S()); p5.as_of += 30; p5.columns[0].cards.forEach(function (c) { if (c.key === docs[3].key + '#D1') { delete c.tier; delete c.cls; } }); H.apply(p5);
    read('a row without keel\'s tier reads yours, never folded', q(3, 1).dataset.tier === 'yours' && q(3, 1).dataset.cls === 'no tier' && !q(3, 1).classList.contains('folded'), q(3, 1).dataset.tier + ' ' + q(3, 1).className);
    var p6 = clone(p5); p6.as_of += 30; p6.columns[0].cards.forEach(function (c) { if (c.key === docs[3].key + '#D1') { c.tier = 'safe'; c.cls = ''; } }); H.apply(p6);
    // the mode switch: ask unfolds what auto took; yolo asks first, listing what it would take
    var mb = function (d, m) { return $('[data-modes="' + docs[d].key.replace(/"/g, '\\"') + '"] [data-mode="' + m + '"]'); };
    click(mb(2, 'ask'));
    read('ask on a doc unfolds the questions auto took', !q(2, 1).classList.contains('folded') && !q(2, 2).classList.contains('folded') && mb(2, 'ask').classList.contains('on'), q(2, 1).className);
    click(mb(2, 'auto'));
    read('auto folds them again', q(2, 1).classList.contains('folded'));
    H.draft(docs[0].key, 'D1', ''); click(mb(0, 'auto'));
    read('auto takes the safe blocker and moves the doc to one way or held, clearing its waits label', q(0, 1).classList.contains('folded') && !!q(0, 1).closest('#g-oneway') && !q(0, 1).closest('article.doc').querySelector('.doc-meta .waits'),
      [q(0, 1).className, (q(0, 1).closest('.grp') || {}).id, !!q(0, 1).closest('article.doc').querySelector('.doc-meta .waits'), dr(0, 1)].join(' | '));
    click(mb(0, 'ask'));
    read('ask owes the blocker again and returns the doc to a step waits', !!q(0, 1).closest('#g-waits') && !!q(0, 1).closest('article.doc').querySelector('.doc-meta .waits'));
    click(mb(0, 'yolo'));
    var sh = $('#sheet'), stx = sh.textContent;
    read('yolo asks first: a doc yolo stops at lists no pick as taken (its held D2 is not), and the stop is named', sh.classList.contains('on') && /Switch fleet-queue to yolo/.test(stx) && !/D2 →/.test(stx) && /no held, irreversible or unmarked pick now/.test(stx) && /takes nothing while D3 \(conditional\)/.test(stx), stx.slice(0, 200));
    k2('Escape');
    read('esc cancels yolo: the mode stays', !sh.classList.contains('on') && mb(0, 'ask').classList.contains('on'));
    click(mb(0, 'yolo')); k2('Enter');
    read('Return confirms yolo, kept in this browser per ship', !sh.classList.contains('on') && mb(0, 'yolo').classList.contains('on') && (JSON.parse(localStorage.getItem('helm-modes'))['fleet-queue'] || {}).mode === 'yolo', localStorage.getItem('helm-modes'));
    // step 1 and step 2: space opens the question's section, then the whole doc — framed locally, its own tab on a deploy
    var one = q(4, 1); at(one); k2(' ');
    read('space opens the question\'s section (step 1)', q(4, 1).dataset.step === '1' && /The hard trade-off/.test((q(4, 1).querySelector('.sect') || {}).textContent || '') && !!q(4, 1).querySelector('.sect table'), q(4, 1).dataset.step);
    H.onServer = false; k2(' ');
    read('on a deploy, step 2 opens the Course page in its own tab', opened.length === 1 && opened[0] === docs[4].course && !$('#pane iframe') && !$('.inline-doc'), opened.join(' '));
    k2(' ', { shiftKey: true });
    read('shift-space steps back', q(4, 1).dataset.step === '0' && !q(4, 1).querySelector('.sect'), q(4, 1).dataset.step);
    H.onServer = true; at(q(4, 1)); k2(' '); k2(' ');
    var fr = innerWidth >= 1300 ? $('#pane iframe') : $('.inline-doc iframe'), want = '/doc?k=' + encodeURIComponent(docs[4].key);
    read('locally, step 2 frames the whole doc from the server\'s /doc' + (innerWidth >= 1300 ? ', beside the feed' : ', under its question'),
      fr && fr.getAttribute('src').indexOf(want) === 0 && (innerWidth >= 1300 ? document.body.classList.contains('paned') : q(4, 1).contains(fr)), fr && fr.getAttribute('src'));
    var q2 = clone(H.S()); q2.as_of += 30; H.apply(q2);
    var fr2 = innerWidth >= 1300 ? $('#pane iframe') : $('.inline-doc iframe');
    read('a poll keeps the framed doc, never reloading it', fr2 === fr && fr.isConnected, fr.isConnected + ' ' + !!fr2 + ' ' + (fr2 && fr2.outerHTML.slice(0, 120)) + ' / ' + fr.outerHTML.slice(0, 120));
    k2('Escape');
    read('esc closes the whole doc, back to step 1', !$('#pane iframe') && !$('.inline-doc') && !document.body.classList.contains('paned') && q(4, 1).dataset.step === '1', q(4, 1).dataset.step);
    // the memo: Read it opens it and it leaves Decide
    var memo = $('#g-memo [data-act="memo-read"]');
    if (memo) click(memo);
    setTimeout(function () { read('the Embark memo, read once, leaves Decide', !!memo && !$('#g-memo'), !!memo); }, 0);
    // ⌘⏎ saves every picked doc
    k2('Enter', { metaKey: true });
    var sv = H.saved(), keys = Object.keys(H.drafts());
    read('⌘⏎ saves every picked doc in this browser', keys.length >= 3 && keys.every(function (k) { return sv[k] && sv[k].sig; }) && !$('#savebar').classList.contains('dirty'), keys.length + ' docs; saved ' + Object.keys(sv).length);
    // the merge: Engine room beside Decide at every width, and their keys (G E, G D, Escape) do not step on each other
    H.applyEngine({ at: S.as_of, sources: { hosts: { state: 'ok', at: S.as_of }, ops: { state: 'off', at: null }, budgets: { state: 'off', at: null }, alarms: { state: 'off', at: null }, intake: { state: 'ok', at: S.as_of } },
      hosts: { at: S.as_of, here: 'host-a', hosts: { 'host-a': { host: 'host-a', os: 'darwin', role: 'mac', at: S.as_of, headroom: { room: true, reason: 'ready' }, limits: { cap: 2 }, runs: [] } },
        queue: { entries: [{ qid: 'q1', topic: 'demo', repo: 'r', state: 'queued', priority: 'normal', queued_at: S.as_of - 60 }] }, logins: [] }, intake: { open: [] } });
    at(q(4, 1), 'A'); k2('g'); k2('e');
    read('G then E opens the Engine room without sideways scroll, and releases keel\'s focus', $('#main').dataset.view === 'engine' && !!$('#main .eroom') && document.documentElement.scrollWidth <= innerWidth + 1 && !K.K.cur(), $('#main').dataset.view + ' ' + document.documentElement.scrollWidth + '/' + innerWidth);
    click($('table.equeue [data-verb^="e:pin"]'));
    var ein = document.createElement('input'); $('#main .eroom').appendChild(ein); ein.focus();
    k2('Escape'); var keptCf = !!$('#main .econfirm') && document.activeElement !== ein;
    k2('Escape'); ein.remove();
    read('on the Engine room, esc while typing leaves its confirm open; esc at rest closes it', keptCf && !$('#main .econfirm'), keptCf + ' ' + !!$('#main .econfirm'));
    click($('table.equeue [data-verb^="e:pin"]')); k2('g'); k2('d');
    var backOk = $('#main').dataset.view === 'decide' && !!$('#feed');
    H.go('engine'); var clearedCf = !$('#main .econfirm'); H.go('decide'); k2('j');
    read('G then D returns to Decide, clears an open Engine confirm, and J focuses from the top', backOk && clearedCf && K.K.cur() === $$('#main .dq[data-item]')[0], [backOk, clearedCf, K.K.i].join(' '));
    K.K.release();
    // the S11 render pass's review, round 1: the whole doc opened from its title, then a question stepped to step 2, threw
    // mid-render below 1300 px (a frame a deeper sync adopted was removed by its old parent)
    H.onServer = true; var e0 = (window.__errs || []).length, tl = $$('[data-whole]').filter(function (a) { return a.dataset.whole === docs[1].key; })[0];
    if (tl) click(tl);
    at(q(1, 1)); k2(' '); k2(' ');
    var fs = innerWidth >= 1300 ? $$('#pane iframe') : $$('.inline-doc'), es = (window.__errs || []).slice(e0);
    read('the whole doc from its title, then its question to step 2: no script error, one frame', !!tl && !es.length && fs.length === 1, !!tl + ' ' + fs.length + ' ' + es.join(' | '));
    k2('Escape'); K.K.release();
    // …and a poll that takes the doc being typed in from two questions to one draws it once, the words after it kept
    var k1 = docs[1].key + '#D1', k2k = docs[1].key + '#D2', d1 = q(1, 1), w1 = $('#free-' + d1.dataset.id);
    at(d1); w1.focus(); w1.value = 'Neither, wait'; w1.dispatchEvent(new Event('input', { bubbles: true }));
    var p7 = clone(H.S()); p7.as_of += 30; p7.columns[0].cards = p7.columns[0].cards.filter(function (c) { return c.key !== k2k; });
    p7.queue.docs.forEach(function (x) { x.items = x.items.filter(function (k) { return k !== k2k; }); }); H.apply(p7);
    var dn = $$('#main [data-docid]').filter(function (x) { return x.dataset.docid === docs[1].key; });
    read('a poll that leaves the typed doc one question draws it once', dn.length === 1 && $$('[id="free-' + d1.dataset.id + '"]').length === 1, dn.map(function (x) { return x.tagName + '.' + x.className; }).join(', '));
    w1.value = 'Neither, wait for the node'; w1.dispatchEvent(new Event('input', { bubbles: true }));
    read('…and the words typed after it reach the draft', ((H.drafts()[docs[1].key] || {}).D1 || {}).text === 'Neither, wait for the node', ((H.drafts()[docs[1].key] || {}).D1 || {}).text + ' ' + k1);
    w1.blur(); K.K.release();
    removeEventListener('click', spy);
    read('no script error after the cases', !(window.__errs || []).length, (window.__errs || []).join(' | '));
  }
  function r2() {   // round 2 of S11's render pass's review, on a fresh frame: each case a defect a probe showed
    var docs = H.S().queue.docs, K = H.kdc;
    function qq(d, n) { var k = docs[d].key + '#D' + n; return $$('#main .dq[data-item]').filter(function (x) { return x.dataset.k === k; })[0]; }
    function dr(d, n) { var x = (H.drafts()[docs[d].key] || {})['D' + n]; return x ? x.text : '(none)'; }
    function click(el) { el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true })); }
    addEventListener('click', function (e) { e.preventDefault(); });
    // a ringed folded question is its fold alone; Space opens it, never a step nobody sees
    var f = $$('#main .dq.folded')[0];
    K.K.focus(f, null, false);
    read('a ringed folded question shows no foot', !!f && getComputedStyle(f.querySelector('.dq-f')).display === 'none', f && getComputedStyle(f.querySelector('.dq-f')).display);
    f.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', bubbles: true, cancelable: true }));
    f = $$('#main .dq[data-item]').filter(function (x) { return x.dataset.k === (f && f.dataset.k); })[0];
    read('Space on it opens it, at step 0', !!f && !f.classList.contains('folded') && f.dataset.step === '0', f && f.className + ' ' + f.dataset.step);
    K.K.release();
    // a saved pick says saved
    click(qq(5, 1).querySelector('button.opt[data-letter="A"]')); H.apply(clone(H.S()));   // the redraw a pick schedules
    var sd = $$('[data-act="savedoc"]').filter(function (b) { return b.dataset.doc === docs[5].key; })[0]; if (sd) click(sd);
    read('a picked question of a saved doc says saved', !!sd && (qq(5, 1).querySelector('.dq-f .chip') || {}).textContent === 'picked · saved', (qq(5, 1).querySelector('.dq-f .chip') || {}).textContent);
    // another tab's pick survives this tab's picks, in its doc and in another
    var o = {}; o[docs[5].key] = { D1: { text: 'B', at: Date.now() } }; localStorage.setItem('helm-drafts', JSON.stringify(o));
    click(qq(5, 2).querySelector('button.opt[data-letter="A"]'));
    read('another tab\'s pick survives this tab\'s pick in its doc', dr(5, 1) === 'B' && dr(5, 2) === 'A', dr(5, 1) + ' ' + dr(5, 2));
    var o2 = H.drafts(); o2[docs[5].key].D3 = { text: 'C', at: Date.now() }; localStorage.setItem('helm-drafts', JSON.stringify(o2));
    click(qq(2, 1).querySelector('button.opt[data-letter="B"]'));
    read('…and a pick in another doc', dr(5, 3) === 'C', dr(5, 3));
    // a refused copy shows the words (the owner, 2026-12-13: "I copied the answers to clipboard, and nothing copied. Answers lost.")
    try { Object.defineProperty(navigator, 'clipboard', { configurable: true, value: undefined }); } catch (e) { /* kept */ }
    var cb = $('[data-act="copy"]'); if (cb) click(cb);
    var cp = $('#copy-panel'), cpt = cp && cp.querySelector('textarea');
    read('a refused copy opens the panel with the answers, focused for the keyboard\'s copy',
         !!cpt && !cp.hidden && cpt.value.indexOf(docs[5].key + ' D1: B') >= 0 && document.activeElement === cpt,
         cp ? (cp.hidden ? 'hidden ' : '') + (cpt ? cpt.value.slice(0, 160) : '') : 'no panel' + (cb ? '' : ' (no copy button)'));
    if (cp) click(cp.querySelector('.cp-x'));
    read('…and its Close hides it', !cp || cp.hidden, cp && cp.hidden);
    try { delete navigator.clipboard; } catch (e) { /* the prototype's comes back */ }
    // an unmarked pick: yolo takes it, and every word says so
    var p = clone(H.S()); p.as_of += 30;
    p.columns[0].cards.forEach(function (c) { if (c.key === docs[2].key + '#D2') { c.tier = 'yours'; c.cls = 'unmarked'; c.rec = 'C'; c.recommended = 'C'; } });
    H.apply(p);
    var tip = qq(2, 2).querySelector('.dq-h .tier').getAttribute('title');
    read('an unmarked question\'s tier says yolo takes it', /plain yolo takes it/.test(tip), tip);
    var yb = $$('[data-modes] [data-mode="yolo"]').filter(function (b) { return b.closest('[data-modes]').dataset.modes === docs[2].key; })[0];
    click(yb);
    var sh = $('#sheet');
    read('yolo\'s confirm lists the unmarked pick it would take', sh.classList.contains('on') && /D2 → C/.test(sh.textContent), sh.textContent.replace(/\s+/g, ' ').slice(0, 200));
    click(sh.querySelector('[data-act="yolo-ok"]'));
    read('…which yolo then takes', qq(2, 2).classList.contains('folded'), qq(2, 2).className);
    var d5 = docs[5].key, sd2 = $$('[data-act="savedoc"]').filter(function (b) { return b.dataset.doc === d5; })[0]; if (sd2) click(sd2);
    var r5 = H.docReceipt(d5);
    read('S4: a Save records a sent receipt on the doc', !!r5 && r5.state === 'sent' && /sent/.test(($('#main [data-docid="' + d5.replace(/"/g, '\\"') + '"] .rcpt') || {}).textContent || ''), JSON.stringify(r5));
    var stale = {}, rs5 = H.receipts(); Object.keys(rs5).forEach(function (k) { var x = rs5[k]; if (k === d5 || (x && x.doc === d5)) stale[k] = Object.assign({}, x, { at: Math.round(Date.now() / 1000) - 605 }); }); H.takeReceipts(stale);
    read('S4: a sent receipt past 10 min turns not drained and names helm act --drain', H.docReceipt(d5).state === 'not drained' && /helm act --drain/.test(H.docReceipt(d5).label), JSON.stringify(H.docReceipt(d5)));
    // a poll's question card carries its item hash (helmlib.doc_decisions), which this fixture's lack: the doc's get one
    // here, as a rung counts only for the hash it answered (issue [donemap-hash])
    var allCards = function () { return [].concat.apply([], H.S().columns.map(function (c) { return c.cards || []; })); };
    allCards().forEach(function (c) { if (c.kind === 'ask' && !c.hash) c.hash = 'h-' + c.key; });
    H.drainDoc(d5, { sha: '1234567890abcdef' });
    read('S4: a drained doc clears both helm-drafts and helm-saved, and shows pushed · sha', !H.drafts()[d5] && !H.saved()[d5] && /pushed to the doc's branch · 1234567/.test(($('#main [data-docid="' + d5.replace(/"/g, '\\"') + '"] .rcpt') || {}).textContent || ''), JSON.stringify([H.drafts()[d5], H.saved()[d5], H.docReceipt(d5)]));
    // a drained answer reads answered where it stood, never owed again before the poll drops its card, and Your saves
    // follows it (the owner, 2026-12-13: "were the answers actually written and picked up?")
    var took5 = Object.keys(H.receipts()).map(function (k) { return H.receipts()[k]; }).filter(function (x) { return x && x.doc === d5 && x.kind !== 'page' && x.id && x.key && x.key.indexOf('#') > 0; });
    var else5 = took5.map(function (x) { var c = $$('#main .dq[data-item]').filter(function (e) { return e.dataset.k === x.key; })[0]; return c ? (c.hasAttribute('data-elsewhere') ? 'else' : 'owed') + ':' + ((c.querySelector('.chip') || {}).textContent || '') : 'gone'; });
    read('a drained answer reads saved here · in git on its question, never owed', took5.length > 0 && else5.every(function (x) { return /^else:saved here · in git/.test(x); }), else5.join(' | '));
    var svr = $('#g-saves');
    read('Your saves lists each answer the writer took, on the way until the poll drops its card', !!svr && /Your saves/.test(svr.textContent) && /pushed to the doc's branch · 1234567/.test(svr.textContent) && /on the way/.test(svr.textContent), svr ? svr.textContent.replace(/\s+/g, ' ').slice(0, 200) : 'no row');
    // a Course page's Save, as keel's watch noted it and helm's listener pushed it: answered on its page, at once
    var po = $$('#main .dq[data-item]').filter(function (e) { return !e.hasAttribute('data-elsewhere') && !e.classList.contains('folded') && /^open$/.test(((e.querySelector('.chip') || {}).textContent || '')); })[0];
    var nd0 = +($('.cat[data-cat="decisions"] b') || {}).textContent, pr = {};
    // as page_rungs carries it: keel's owner verdict and the item's hash at the page's commit (issues [page-rung-outcome], [donemap-hash])
    var pcard = po && allCards().filter(function (c) { return c.key === po.dataset.k; })[0];
    if (po) { var pk = po.dataset.k; pr['page:' + pk] = { id: 'page:' + pk, kind: 'page', key: pk, doc: pk.split('#')[0], state: 'page', pick: 'A', owner: true, hash: String((pcard || {}).hash || ''), at: Math.round(Date.now() / 1000) - 5 }; H.takeReceipts(pr); }
    var po2 = po && $$('#main .dq[data-item]').filter(function (e) { return e.dataset.k === po.dataset.k; })[0];
    read('a page Save reads answered on its page, and the decisions owed drop by one', !!po2 && po2.hasAttribute('data-elsewhere') && /answered on its page · A/.test(po2.querySelector('.chip').textContent) &&
      +$('.cat[data-cat="decisions"] b').textContent === nd0 - 1, po2 ? po2.querySelector('.chip').textContent + ' ' + nd0 + '→' + $('.cat[data-cat="decisions"] b').textContent : 'no open question');
    // an answer given in another browser and refused there (no draft here) still shows on its card with its words, until
    // the doc's Answer replaces the card (the owner, 2026-12-13: "I want to see reasonably recent version of answers I have
    // already provided")
    var pg = $$('#main .dq[data-item]').filter(function (e) { return !e.hasAttribute('data-elsewhere') && !e.classList.contains('folded') && /^open$/.test(((e.querySelector('.chip') || {}).textContent || '')); })[0], gr = {};
    if (pg) { gr['ev-given'] = { id: 'ev-given', kind: 'answer', key: pg.dataset.k, doc: pg.dataset.k.split('#')[0], state: 'refused', why: 'diverged: answer where the doc is', text: 'C, and keep the old road a week', at: Math.round(Date.now() / 1000) - 60 }; H.takeReceipts(gr); }
    var pg2 = pg && $$('#main .dq[data-item]').filter(function (e) { return e.dataset.k === pg.dataset.k; })[0], gl = pg2 && pg2.querySelector('.dq-given');
    read('an answer refused elsewhere shows its words on its card, marked refused', !!gl && /You answered here at \d\d:\d\d: C, and keep the old road a week · refused — diverged/.test(gl.textContent) && gl.classList.contains('bad'), gl ? gl.textContent : 'no line');
    // the finish review, round 1: a Save the room road never carries (no spacesheep bridge) is refused, not left sent, and its Save comes back
    H.bridgeWaitMs = 0;
    var qb = qq(5, 1) && qq(5, 1).querySelector('button.opt[data-letter="B"]'); if (qb) { click(qb); H.apply(clone(H.S())); }
    var sd3 = $$('[data-act="savedoc"]').filter(function (b) { return b.dataset.doc === d5; })[0]; if (sd3) click(sd3);
    var r6 = H.docReceipt(d5);
    read('a Save with no spacesheep bridge is refused, and the doc reads unsaved again', !!qb && !!sd3 && !!r6 && r6.state === 'refused' && /bridge did not load/.test(JSON.stringify(r6)) && !H.saved()[d5], JSON.stringify([!!qb, !!sd3, r6, H.saved()[d5]]));
    H.bridgeWaitMs = 5000;
    // board-dead-reopened-asks: a poll finds the ringed question's box filled, so this page (no token) cannot answer it: its
    // pending confirm ends unasked, the ring leaves, the keys pass it by, and why and the roads stand where the options were
    var lock = clone(H.S()), k2 = docs[0].key + '#D2'; H.draft(docs[0].key, 'D2', ''); H.apply(lock);
    K.K.focus(qq(0, 2), 'B', false); K.pick(qq(0, 2), 'B'); var asked = !!K.pending;
    lock = clone(H.S()); lock.as_of += 30; lock.columns[0].cards.forEach(function (c) { if (c.key === k2) { c.tier = ['yours', 'reopened']; c.reopened = c.signed_only = true; } }); H.apply(lock);
    var shut = $$('#main .dq').filter(function (x) { return x.dataset.k === k2; })[0];
    read('a question only a signed answer settles shows why and its roads here, no control', shown(shut) && !shut.querySelector('button, textarea, input') && /This board cannot answer it/.test(shut.textContent) &&
      shut.querySelectorAll('.dq-roads li').length === 3 && shown(shut.querySelector('.dq-roads a')), shut && shut.textContent);
    read('its pending confirm ends unasked and its ring leaves', asked && !K.pending && !shut.classList.contains('focus') && !K.K.cur() && dr(0, 2) === '(none)', asked + ' ' + !!K.pending + ' ' + dr(0, 2));
    H.draft(docs[0].key, 'D2', 'neither, both cost too much'); H.apply(clone(H.S())); shut = $$('#main .dq').filter(function (x) { return x.dataset.k === k2; })[0];
    read('words kept from before the lock stay readable, and Copy takes them', /You wrote here, not sent: neither, both cost too much/.test(shut.textContent) && shown($('#savebar [data-act="copy"]')), shut.textContent + ' / ' + $('#savebar').textContent);
    // the lock lands while the owner types in the question's own words: the box stays till it lets go, and loses no word
    H.draft(docs[0].key, 'D2', ''); H.token = 'tk'; H.apply(clone(H.S())); H.token = '';
    var unlock = clone(H.S()), relock = clone(H.S()); unlock.as_of += 30; relock.as_of += 60;
    unlock.columns[0].cards.forEach(function (c) { if (c.key === k2) c.signed_only = false; }); H.apply(unlock);
    var words = $('#free-' + qq(0, 2).dataset.id), say = function (v) { words.value = v; words.dispatchEvent(new Event('input', { bubbles: true })); };
    // …an empty box too: why and the roads stand beside it at once, and nothing else on the card takes a click
    K.K.focus(qq(0, 2), null, false); words.focus(); H.apply(relock); var bare = words.closest('.dq');
    read('an empty words box a poll locks keeps itself alone: why and the roads at once, no option to click', document.activeElement === words && !bare.querySelector('button.opt, [data-act="rec"]') &&
      /This board cannot answer it/.test(bare.textContent) && bare.querySelectorAll('.dq-roads li').length === 3 && (bare.querySelector('.chip') || {}).textContent === 'this board cannot send it', bare.textContent);
    H.apply(unlock = Object.assign(clone(unlock), { as_of: relock.as_of + 10 })); relock = Object.assign(clone(relock), { as_of: relock.as_of + 20 });
    say('neither, both'); H.apply(relock); say('neither, both cost too much');
    var typed = document.activeElement === words && words.isConnected && ((H.drafts()[docs[0].key] || {}).D2 || {}).text, chip = (words.closest('.dq').querySelector('.chip') || {}).textContent;
    words.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', metaKey: true, bubbles: true, cancelable: true }));
    read('⌘⏎ there says this board cannot send it, and keeps the words', /1 answer this board cannot send: the question says where to answer/.test($('#toast').textContent) &&
      ((H.drafts()[docs[0].key] || {}).D2 || {}).text === 'neither, both cost too much', $('#toast').textContent);
    var later = window.setTimeout, turn = null; window.setTimeout = function (f, ms) { if (ms === 180) { turn = f; return 0; } return later.apply(window, arguments); };
    words.blur(); window.setTimeout = later; if (turn) turn();   // the box lets go: its own redraw turns the card, no poll
    shut = $$('#main .dq').filter(function (x) { return x.dataset.k === k2; })[0];
    read('a poll that locks a question under the typing loses no word, and the card turns once the box lets go', typed === 'neither, both cost too much' && chip === 'this board cannot send it' &&
      !shut.querySelector('button, textarea, input') && /You wrote here, not sent: neither, both cost too much/.test(shut.textContent), typed + ' / ' + chip + ' / ' + shut.textContent);
    H.draft(docs[0].key, 'D2', ''); H.apply(clone(H.S()));
    K.K.focus(qq(0, 1), null, false); K.K.move(1); var past = K.K.cur();
    read('the keys pass it by', !!past && past.dataset.k !== k2 && past.dataset.k !== docs[0].key + '#D1', past && past.dataset.k);
    H.token = 'tk'; H.apply(clone(H.S())); var open = qq(0, 2);
    read('with the local token it is answered as ever', !!open && open.querySelectorAll('button.opt[data-letter]').length === 3, open && open.className);
    H.token = ''; H.apply(clone(H.S()));
    read('no script error', !(window.__errs || []).length, (window.__errs || []).join(' | '));
  }
  function g8() {   // the doc's G8: the 106-card night at rest, against the council's prototype at the same counts (19,816 px)
    var S = H.S(), n = S.columns[0].cards.length, a = S.columns[0].cards.filter(function (c) { return c.kind === 'ask'; }).length, H0 = document.documentElement.scrollHeight;
    read('the G8 night: 106 owner cards, 55 decisions in 33 docs', n === 106 && a === 55 && S.queue.docs.length === 33, n + ' ' + a + ' ' + S.queue.docs.length);
    read('the feed at rest is no taller than the prototype\'s own night: ' + H0 + ' px, ' + (H0 / 900).toFixed(1) + ' screens of 900 (G8\'s six-screen target is unmet by the prototype too: 19,816 px)', H0 <= 19816, H0 + ' px');
    read('no sideways scroll', document.documentElement.scrollWidth <= innerWidth + 1);
    read('no script error', !(window.__errs || []).length, (window.__errs || []).join(' | '));
  }

  function s6() {
    var w = innerWidth, wide = w >= 1100, K = H.kdc, emitted = [], clickedUrls = [];
    window.ss = { emit: function (name, env) { emitted.push([name, env]); } };
    function click(el) { if (el) el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true })); return !!el; }
    function k2(k, o) { var t = document.activeElement || document; t.dispatchEvent(new KeyboardEvent('keydown', Object.assign({ key: k, bubbles: true, cancelable: true }, o || {}))); }
    function txt(el) { return el ? el.textContent : ''; }
    addEventListener('click', function (e) { var a = e.target.closest && e.target.closest('a'); if (a) { clickedUrls.push(a.getAttribute('href') || ''); e.preventDefault(); } });

    // 1. Skippers view (G then K)
    k2('g'); k2('k');
    read('Skippers: G then K opens Skippers without sideways scroll', $('#main').dataset.view === 'skippers' && !!$('#main .skgrid') && document.documentElement.scrollWidth <= w + 1, $('#main').dataset.view + ' ' + document.documentElement.scrollWidth + '/' + w);
    var vbSk = $(wide ? '#side .vw[data-view="skippers"] .vb' : '#tabbar .tab[data-view="skippers"] .vb');
    read('Skippers: head, badge and On watch count live, troubled and open asks',
      /5 skippers · 1 live, 4 need a look/.test(txt($('.vh h1'))) && /1 open ask/.test(txt($('.vh .vsub'))) && txt(vbSk) === '4' && /4 skippers need a look/.test(txt($('#csheet .watch'))),
      txt($('.vh h1')) + ' | ' + txt(vbSk));
    var skOrd = $$('#main .sk').map(function (el) { return el.getAttribute('data-k'); }).sort(function (a, b) {
      return (+$('#main [data-k="' + a + '"]').dataset.ord) - (+$('#main [data-k="' + b + '"]').dataset.ord);
    });
    read('Skippers: troubled skippers lead in health order', skOrd.join(',') === 'sk-alpha,sk-beta,sk-gamma,sk-delta,sk-epsilon', skOrd.join(','));
    var cols = $$('#main .skcol');
    read('Skippers: balanced across two columns at >=1100, stacked in one below',
      wide ? (cols[0].children.length >= 2 && cols[1].children.length >= 2 && cols[0].children.length + cols[1].children.length === 5) : (cols[0].children.length === 5 && cols[1].children.length === 0),
      cols.map(function (c) { return c.children.length; }).join('+'));
    var skBeta = $('#main [data-k="sk-beta"]'), skDelta = $('#main [data-k="sk-delta"]');
    read('Skippers: lease ring, dashed non-lease, context and age meters, Coordinates link',
      /4m/.test(txt(skBeta.querySelector('.lease'))) && /gen 5/.test(txt(skBeta.querySelector('.lease'))) && /typed/.test(txt(skDelta.querySelector('.lease'))) &&
      skBeta.querySelectorAll('.meter.warn').length === 2 && !!skBeta.querySelector('.hold a[data-goship="ship0"]'), txt(skBeta).slice(0, 200));
    var skAlpha = $('#main [data-k="sk-alpha"]'), futBtns = $$('#main [data-k="sk-beta"] .future button.off');
    read('Skippers: Stop and Hand over drawn disabled with verified-author note; sessionless Hail disabled',
      futBtns.length === 2 && futBtns.every(function (b) { return b.disabled; }) && /needs a verified author/.test(txt(skBeta.querySelector('.future'))) && skAlpha.querySelector('[data-hail]').disabled,
      txt(skBeta.querySelector('.sk-f')));
    var cardUpds = skBeta.querySelectorAll('.upd li').length;
    click(skBeta.querySelector('[data-act="stream"]'));
    var sheetUpds = $$('#sheet.on .upd.big li').length;
    k2('Escape');
    read('Skippers: 4 updates on card, Read its stream opens full list in sheet, esc closes',
      cardUpds === 4 && sheetUpds === 5 && !$('#sheet').classList.contains('on'), cardUpds + ' / ' + sheetUpds);
    var skDq = skBeta.querySelector('.ask .dq'), skShadow = getComputedStyle(skDq).boxShadow, skFree = $('#free-' + skDq.dataset.id);
    K.K.focus(skDq, null, false); skFree.focus(); skFree.value = 'Rotate after 04:00'; skFree.dispatchEvent(new Event('input', { bubbles: true }));
    var pSk = clone(H.S()); pSk.as_of += 30; pSk.skippers[4].updates.unshift(['09:20', 'another step green']); H.apply(pSk);
    read('Skippers: unfocused embedded ask has no card shadow; typing survives a poll and rebalance',
      skShadow === 'none' && document.activeElement === skFree && skFree.value === 'Rotate after 04:00' && $$('#main .ask .dq').length === 1,
      skShadow + ' | ' + skFree.value + ' | n=' + $$('#main .ask .dq').length);
    skFree.blur(); click(skDq.querySelector('button.opt[data-letter="A"]')); H.apply(clone(H.S()));
    var dirtyOnSk = $('#savebar').classList.contains('dirty') && !!skBeta.querySelector('.ask-h [data-act="savedoc"]');
    k2('Enter', { metaKey: true });
    read('Skippers: answering an open ask lights savebar, and ⌘⏎ saves with a receipt on the ask',
      dirtyOnSk && /sent/.test(txt(skBeta.querySelector('.ask-h .rcpt'))), dirtyOnSk + ' | ' + txt(skBeta.querySelector('.ask-h')));
    click(skBeta.querySelector('[data-hail="beta"]'));
    var hta = $('#sheet.on #hailtext'); if (hta) hta.value = 'Check S3 relayed ask now';
    click($('#sheet [data-act="hail-send"]'));
    var hailEnv = emitted.map(function (x) { return x[1]; }).filter(function (e) { return e && e.kind === 'hail'; })[0];
    read('Skippers: Hail sheet sends a 400-char pointer for the skipper\'s session',
      !$('#sheet').classList.contains('on') && !!hailEnv && hailEnv.key === 'skipper:beta' && hailEnv.session === 'sess-beta-1111' && hailEnv.text === 'Check S3 relayed ask now',
      JSON.stringify(hailEnv));
    H.find('gamma');
    var shownSk = $$('#main .sk').filter(function (x) { return !x.classList.contains('hid'); });
    H.find('');
    read('Skippers: find filters watch cards', shownSk.length === 1 && shownSk[0].getAttribute('data-k') === 'sk-gamma', shownSk.length);

    var snzBeforeSk = emitted.filter(function (x) { return x[1] && x[1].kind === 'snooze'; }).length;
    K.K.focus(skBeta.querySelector('.ask .dq'), null, false); k2('s'); k2('1');
    var snzAfterSk = emitted.filter(function (x) { return x[1] && x[1].kind === 'snooze'; }).length;
    var baseSkSnap = clone(H.S()), modSk = clone(baseSkSnap);
    modSk.skippers[1].asks.push({ key: 'ask:ship0/s2#D2', doc: 'ask:ship0/s2', item: 'D2', repo: 'demo', branch: '', rel: 'docs/r.md',
      answerable: false, title: 'Branchless relay?', recommended: 'B', reversible: 'yes', ship_id: 'ship0', ship: 'ship 0', task: 's2', status: 'relayed' });
    modSk.skippers.push(
      { id: 'typed:s-twin-1', scope: 'twin', host: 'laptop', login: '—', model: 'opus 5.5', mode: 'auto', typed: true, health: 'live', why: '', session: 's-twin-1', ships: [], asks: [], updates: [['09:01', 'first twin']] },
      { id: 'typed:s-twin-2', scope: 'twin', host: 'laptop', login: '—', model: 'opus 5.5', mode: 'auto', typed: true, health: 'live', why: '', session: 's-twin-2', ships: [], asks: [], updates: [['09:02', 'second twin']] }
    );
    H.apply(modSk);
    var roAsk = $('#main [data-k="skask-ask:ship0/s2#D2"]'), tw2 = $('#main [data-k="sk-typed:s-twin-2"]');
    click(tw2 && tw2.querySelector('[data-act="stream"]'));
    var tw2Stream = txt($('#sheet.on')); k2('Escape');
    click(tw2 && tw2.querySelector('[data-hail]'));
    var hta2 = $('#sheet.on #hailtext'); if (hta2) hta2.value = 'Hail second twin';
    click($('#sheet [data-act="hail-send"]'));
    var twinHail = emitted.map(function (x) { return x[1]; }).filter(function (e) { return e && e.kind === 'hail' && e.session === 's-twin-2'; })[0];
    H.apply(baseSkSnap);
    read('Skippers: S snooze shortcut ignored on Skippers; branchless relayed ask is read-only; duplicate-named typed skippers route stream and Hail to the clicked session',
      snzAfterSk === snzBeforeSk && !!roAsk && !roAsk.querySelector('.dq') && !roAsk.querySelector('[data-act="savedoc"]') &&
      /second twin/.test(tw2Stream) && !/first twin/.test(tw2Stream) && !!twinHail && twinHail.key === 'skipper:typed:s-twin-2',
      [snzBeforeSk, snzAfterSk, !!roAsk, tw2Stream.slice(0, 80), JSON.stringify(twinHail)].join(' | '));

    // 2. Reports view (G then R, ←/→ and [/])
    K.K.release(); k2('g'); k2('r');
    read('Reports: G then R opens Reports without sideways scroll, Completed lit and future tabs marked not yet',
      $('#main').dataset.view === 'reports' && txt($('#main .rbar .seg a.on')) === 'Completed' && $$('#main .rbar .seg a.later small').length === 3 && document.documentElement.scrollWidth <= w + 1,
      txt($('#main .rbar')) + ' ' + document.documentElement.scrollWidth + '/' + w);
    read('Reports: 7-day strip with scaled bars, 3 resource tiles, the landed and decided figures, spend in effective $e',
      $$('#main .days .day').length === 7 && /today/.test(txt($('#main .days .day.on'))) && $$('#main .tiles .tile').length === 3 && $$('#main .figs .fig').length === 3 &&
      new Set($$('#main .days .day .dbar em').map(function (e) { return e.style.height; })).size > 1 && !$('#main .spendt') && /\$0\.050e/.test(txt($('#main [data-k="rfold-spend"]'))) && /1 branch launched/.test(txt($('#main .figs'))),
      $$('#main .days .day').length + ' | ' + txt($('#main .tiles')) + ' | ' + txt($('#main .figs')));
    var hadQuietToday = !!$('#main .quietday');
    k2('ArrowLeft'); var dLeft = ($('#main .days .day.on') || {}).dataset.day, quietLeft = !!$('#main .quietday');
    k2('['); var dBrk = ($('#main .days .day.on') || {}).dataset.day;
    k2(']'); k2('ArrowRight'); var dBack = ($('#main .days .day.on') || {}).dataset.day;
    read('Reports: ← and [ step to an earlier quiet day (quietday banner), → and ] step back to today',
      !hadQuietToday && dLeft === '2026-11-01' && quietLeft && dBrk === '2026-10-31' && dBack === '2026-11-02' && !$('#main .quietday'),
      [hadQuietToday, dLeft, quietLeft, dBrk, dBack].join(' '));
    var unfold = function (name) { click($('#main [data-act="fold"][data-fold$="|' + name + '"]')); };
    var allShut = !$('#main .fbody') && !$('#main .rline.ev');
    ['landed', 'finished', 'decided', 'spend'].forEach(unfold);
    var listBtn = $('#main [data-act="listmode"][data-mode2="auto"]');
    var evBefore = $$('#main .rline.ev').length;
    click(listBtn); var evExpanded = $$('#main .rline.ev').length;
    click($('#main [data-act="listmode"][data-mode2="auto"]'));
    read('Reports: each long list is one line until it is opened: landed by ship and loose, steps done, decided by you and expandable modes, the spend table',
      allShut && $$('#main .rgroup').length === 3 && /#401/.test(txt($('#main .lists'))) && /step 0/.test(txt($('#main .lists'))) &&
      evBefore === 1 && evExpanded === 2 && /the day/.test(txt($('#main .spendt'))) && /\$0\.050e/.test(txt($('#main .spendt tr.tot'))),
      [allShut, evBefore + '->' + evExpanded, 'groups=' + $$('#main .rgroup').length].join(' '));
    ['landed', 'finished', 'decided', 'spend'].forEach(unfold);

    // 2b. The day report (the issue loop's S16): day-report's report.json as the poll read it
    click($('#main .rbar [data-seg="day"]'));
    var drb = txt($('#main .drbody')), drt = txt($('#main .tiles'));
    read('Day report: the segment opens the latest day, tiles and rows by reason with the report\'s own cost strings, guarded and confidential counted, no sideways scroll',
      txt($('#main .rbar .seg a.on')) === 'Day report' && $$('#main .tiles .tile').length === 4 && /\$19\.50 \(\$0\.78 effective\)/.test(drt) &&
      /Fixes of filed issues/.test(drb) && /#42 a clock reads the wrong zone/.test(drb) && /\$12\.50 \(\$0\.50 effective\)/.test(drb) &&
      /Guarded repos.*\$2\.00/.test(drb) && /Confidential scopes.*\$7\.00/.test(drb) && /Not read in full: mac-b/.test(txt($('#main .drwarn'))) && document.documentElement.scrollWidth <= w + 1,
      txt($('#main .rbar')) + ' | ' + drt.slice(0, 120) + ' | ' + drb.slice(0, 200) + ' ' + document.documentElement.scrollWidth + '/' + w);
    var drLink = ($('#main .rbar a.rpage') || {}).href, drSrcs = txt($('#main .drsrcs'));
    var completed = $('#main [data-k="drcompleted"]'), machineOpen = $('#main [data-k="drmachine"]'), backlogEl = $('#main [data-k="drbacklog"]');
    read('backlog-flow S6: the day report shows the per-repo bound line and filer counts, with escaped text and no sideways scroll',
      /demo: 90 takeable live, bound 40 · 14 days: 99 filed, 33 fixed, 0 forgotten · latent 600 · held 165/.test(txt(backlogEl)) &&
      /filer \(14 days\): not_here 3 \(host 1, landed 2, brief 0\) · own-diff B 4 · comment-left 1 · unfixed refusals 1 of 2/.test(txt(backlogEl)) &&
      /1 repo counted, never named/.test(txt(backlogEl)) && !backlogEl.querySelector('b') && document.documentElement.scrollWidth <= w + 1,
      txt(backlogEl));
    read('S20: the day report carries completion roads and the unattended headline, with escaped titles',
      /Fixed unattended 1 of 2 issues; last week 3 of 4/.test(txt(completed)) && /backlog.*unattended/.test(txt(completed)) &&
      /todo moved.*clock-moved.*Clock <b>markup<\/b>.*session.*typed/.test(txt(completed)) && !completed.querySelector('b') && document.documentElement.scrollWidth <= w + 1,
      txt(completed));
    read('S22: the day report lists open machine-class issues and counts confidential scopes unnamed, with escaped titles',
      /2 silent machine-class issues still open; 1 in confidential scopes \(counted, never named\)/.test(txt(machineOpen)) &&
      /acme\/logbook#77.*opened 09:15.*clock <b>markup<\/b> · S1 gone/.test(txt(machineOpen)) && !machineOpen.querySelector('b') && document.documentElement.scrollWidth <= w + 1,
      txt(machineOpen));
    click($('#main .drday[data-day="2026-11-02"]'));
    var drHref = ($('#main .drchips [data-rf="stopped"]') || { getAttribute: function () { return ''; } }).getAttribute('href');
    click($('#main .drtabs [data-rtab="yours"]'));
    var drYours = txt($('#main .drbody'));
    click($('#main .drtabs [data-rtab="dispatched"]'));
    click($('#main .drchips [data-rf="stopped"]'));
    var drStopped = $$('#main .drbody .drow').length;
    click($('#main .drchips [data-rf="all"]'));
    read('Day report: the page\'s stable link, an unread source said so, Your sessions under their tab, the filter chips',
      drLink === 'https://example.invalid/day' && /unread\s*usage on mac-b/.test(drSrcs) && /Look at the board/.test(drYours) && /started fix-bl-bug-42/.test(drYours) && drStopped === 0 && $$('#main .drbody .drow').length === 1 && /day=2026-11-02&rtab=dispatched&rf=stopped$/.test(drHref),
      [drLink, drSrcs.slice(0, 100), drYours.slice(0, 100), drStopped, drHref].join(' | '));
    k2('ArrowLeft');
    var drUnread = txt($('#main .drunread')), drNoTiles = !$('#main .tiles'), drOn = ($('#main .drday.on') || {}).dataset.day;
    k2(']'); click($('#main .rbar [data-seg="completed"]'));
    read('Day report: left arrow steps to an unread day, which says why and shows no zeros; Completed comes back',
      drOn === '2026-11-01' && /Unread, not zero\..*no report was written/.test(drUnread) && drNoTiles && txt($('#main .rbar .seg a.on')) === 'Completed' && $$('#main .days .day').length === 7,
      [drOn, drUnread, drNoTiles, txt($('#main .rbar .seg a.on'))].join(' | '));

    // 2c. Reports · Completed, the third cut (docs/daily-report-v3-2026-12-29.md part C): the fixtures are the day the
    // collectors and the join give, set on the last day over the poll's own road (H.apply), and taken back after
    var baseDay = clone(H.S()), lastDay = function (snap) { return snap.days[snap.days.length - 1]; };
    var dayWith = function (fields, drop) {
      var snap = clone(baseDay), d = lastDay(snap); snap.as_of += 1;
      Object.keys(fields).forEach(function (k) { d[k] = fields[k]; });
      (drop || []).forEach(function (k) { delete d[k]; });
      H.apply(snap); return snap;
    };
    var before = function (a, b) { return !!a && !!b && !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING); };
    var sideways = function () { return document.documentElement.scrollWidth <= w + 1; };
    var inTurn = function (sels) { return sels.every(function (x, i) { return !!$(x) && (!i || before($(sels[i - 1]), $(x))); }); };
    // the one-file page's slot of pictures (null, or not there, on every other), read when the first figure asks
    var slot = document.getElementById('figures-snapshot');
    if (!slot) { slot = document.createElement('script'); slot.type = 'application/json'; slot.id = 'figures-snapshot'; document.body.appendChild(slot); }
    slot.textContent = JSON.stringify({ inlined: SVG });
    var full = dayFixture();
    dayWith(full);
    var headTxt = txt($('#main .vh')), wins = $$('#main .win'), looks = txt($('#main .looks')), sea = $('#main .dsea');
    read('Reports, a full day in one screen: the summary\'s headline over the counts, the big wins as cards, the blocker first, the oddities, the day at sea, then projects, ships, what it took and the lists',
      txt($('#main .vh h1')) === 'Every harbour got its tide tables' && /8 changes landed across 2 ships\. At least \$91e of tokens, \$14 of infra, 5 h 12 m of your time\./.test(headTxt) &&
      inTurn(['#main .days', '#main .wins', '#main .looks', '#main .dsea', '#main .projs', '#main .rships', '#main .tiles.res', '#main .sway', '#main .lists']) &&
      wins.length === 2 && /Harbour lights draws the tides/.test(txt(wins[0])) && txt($('#main .look.iss li')).indexOf('blocker') === 0 && /slow on a phone/.test(looks) && /three times/.test(txt($('#main .look.anom'))) &&
      /An older line with no source/.test(txt($('#main .also2'))) && /written 13:05/.test(txt($('#main .brief-by'))) && sideways(),
      [headTxt, wins.length, looks.slice(0, 160), document.documentElement.scrollWidth + '/' + w].join(' | '));
    var links = function (el) { return $$('a[href]', el).map(function (a) { return a.getAttribute('href'); }); };
    read('Reports: a source is a link to its https page, a source with no address is plain words, and one naming a ship this board knows opens its page here',
      links(wins[0]).join(' ') === 'https://example.invalid/pr/2573 https://example.invalid/ship/harbour' && $$('a', wins[0]).every(function (a) { return a.target === '_blank' && /noopener/.test(a.rel); }) &&
      !!$('#main .look.iss li a.rref[href="https://example.invalid/ship/harbour"]') && /a plan with no address/.test(txt($('#main .proj span.rref.off'))),
      links(wins[0]).join(' '));
    var known = (H.S().timeline || [])[0], refDay = dayFixture();
    refDay.brief.achievements = [{ text: 'A ship of this board', big: true, refs: [{ label: 'its name', url: '', kind: 'ship', id: known && known.id }, { label: 'a stranger', url: '', kind: 'ship', id: 'no-such-ship' }] }];
    dayWith(refDay);
    var here = $('#main .win a.rref'), alone = !!$('#main .wins.n1');
    read('Reports: a ship named by its id alone links to this board\'s page of it, an id the board does not know stays words',
      !!known && !!here && here.dataset.goship === known.id && here.getAttribute('href') === '?view=ship&ship=' + encodeURIComponent(known.id) && !here.target && /a stranger/.test(txt($('#main .win span.rref.off'))) && alone,
      here ? here.outerHTML.slice(0, 160) : 'no link');
    dayWith(full);
    var pj = $$('#main .proj').map(txt), hrs = $$('#main .hours > i em').filter(function (e) { return parseFloat(e.style.height) > 0; }).length, held = $('#main .look [data-fold$="|held"]');
    var pipsOf = function (k) { return $$('#main .proj .pip.' + k).length; }, heldTxt = txt(held);
    click(held);
    read('Reports: every landing is one dot under its project by kind, linked to its PR, the project\'s own wins beside it; the hours stand on the sea; what stopped and what is blocked opens from one line',
      pj.length === 2 && /^7\s*demo/.test(pj[0]) && /^1\s*lagoon.*opens faster/.test(pj[1]) && [pipsOf('s'), pipsOf('o'), pipsOf('f'), pipsOf('u')].join() === '3,2,2,1' &&
      !!$('#main .proj a.pip[href="https://example.invalid/pr/2601"][target="_blank"]') && hrs === 8 && /8\s*landed/.test(txt(sea)) &&
      /1 landing did not merge · 1 step blocked/.test(heldTxt) && /#2620.*its check failed twice/.test(txt($('#main .held-rows'))) && /S16.*Print the chart.*waits for the printer/.test(txt($('#main .held-rows'))),
      [pj.join(' / '), ['s', 'o', 'f', 'u'].map(pipsOf).join(), hrs, heldTxt, txt($('#main .held-rows'))].join(' | '));
    click($('#main .look [data-fold$="|held"]'));
    var card = $('#main .rship'), img = $('img', card), marks = $$('.vm', card), bars = $$('.ib', card);
    read('Reports: a finished ship leads with its picture on white with its caption for alt text, then what it brings, its numbers, a chart where the goal is numbers and words where not, and its course',
      $$('#main .rship').length === 1 && Math.abs(card.getBoundingClientRect().width - $('#main .dsea').getBoundingClientRect().width) <= 1 && !!img && img.src === SVG && img.alt === 'How a tide reaches the chart' &&
      getComputedStyle($('.fg-b', card)).backgroundColor === 'rgb(255, 255, 255)' && before(img, $('.rs-h', card)) && $$('img', card).length === 2 && $$('img', card)[1].getBoundingClientRect().height <= 381 && img.getBoundingClientRect().width <= card.getBoundingClientRect().width && !!$('figcaption a[href="https://example.invalid/doc"]', card) && !!card.querySelector('a.ship[href="https://example.invalid/ship/tides"]') &&
      /12 of 12\s*steps/.test(txt(card)) && /\$97e/.test(txt(card)) && /1\s*decision(?!s)/.test(txt(card)) && $$('.imp', card).length === 2 && /\+4 more/.test(txt(card)) &&
      bars.length === 3 && /was\s*40/.test(txt(bars[0])) && parseFloat($('em', bars[0]).style.width) === 100 && parseFloat($('em', bars[1]).style.width) === 7.5 && /landed\s*2/.test(txt(bars[2])) && /not measured yet/.test(txt(card)) &&
      marks.length === 3 && marks.map(txt).join() === '1,2,12' && /S12 · Publish the page/.test(marks[2].title) && parseFloat(marks[2].style.left) > parseFloat(marks[0].style.left),
      [$$('.imp', card).length, bars.length, marks.map(function (m) { return m.style.left; }).join(), txt(card).slice(0, 240)].join(' | '));
    $('.fg-b', card).focus(); click($('.fg-b', card));
    var big = $('#sheet.on img'), boxEl = $('#sheet .fg-b'), bigOk = !!big && big.src === SVG && /Tide tables for every harbour/.test(txt($('#sheet'))) && boxEl.tabIndex === 0 && big.getBoundingClientRect().width >= 2400 && boxEl.scrollWidth > boxEl.clientWidth && big.getBoundingClientRect().left >= boxEl.getBoundingClientRect().left && sideways();
    key('Escape'); bigOk = bigOk && !$('#sheet').classList.contains('on') && document.activeElement === $('#main .rship .fg-b');
    click($$('#main .rship .fg-b')[1]); var tall = $('#sheet.on img'); bigOk = bigOk && !!tall && tall.src === TALL && tall.getBoundingClientRect().height <= innerHeight;
    click($('#sheet [data-act="close"]'));
    var tilesTxt = txt($('#main .tiles.res'));
    read('Reports: a wide picture opens at its own size and scrolls in its box, a tall one whole on the screen, Esc closes it and gives the focus back; the three resources each show one split with its key, a partial one as a floor',
      bigOk && !$('#sheet').classList.contains('on') && /about\s*5 h 12 m/.test(tilesTxt) && /148 messages · 21 sessions · 63 switches/.test(tilesTxt) && /97 distractions/.test(tilesTxt) && /pastes\s*40\s*hand-backs\s*31/.test(tilesTxt) &&
      /at least\s*\$91e/.test(tilesTxt) && /Claude\s*812M tokens\s*\$83e/.test(tilesTxt) && /\$14(?!\.)/.test(tilesTxt) && !!$('#main .sk1[title^="212 machine-hours"]') && !!$('#main .tile.part .big[title="one host did not answer"]') &&
      $$('#main .tiles.res .split').map(function (x) { return x.children.length; }).join() === '5,2,2',
      [bigOk, tilesTxt.slice(0, 260), $$('#main .tiles.res .split').map(function (x) { return x.children.length; }).join()].join(' | '));
    // folds and "+N more" are kept over a redraw, keep the focus, and are buttons Return and Space reach
    var foldOf = function (name) { return $('#main [data-act="fold"][data-fold$="|' + name + '"]'); }, moreOf = function () { return $('#main .rship [data-act="fold"]'); };
    var shut = txt($('#main .sway')) + txt($('#main .lists')), keyFree = [foldOf('fixes'), moreOf()].every(function (b) { return !!b && b.tagName === 'BUTTON' && b.type === 'button' && ['Enter', ' '].every(function (k) {
      b.focus(); var ev = new KeyboardEvent('keydown', { key: k, bubbles: true, cancelable: true }); b.dispatchEvent(ev); return !ev.defaultPrevented; }); });
    click(moreOf()); click(foldOf('ship|harbour')); click(foldOf('orphans')); click(foldOf('spend')); click(foldOf('fixes')); foldOf('fixes').focus();
    var again = clone(H.S()); again.as_of += 1; again.header.today_cost = 9; H.apply(again);
    var opened = txt($('#main .sway')) + txt($('#main .lists')), impOpen = $$('#main .rship .imp').length, heldFocus = document.activeElement === foldOf('fixes');
    click(moreOf()); ['ship|harbour', 'orphans', 'spend', 'fixes'].forEach(function (n) { click(foldOf(n)); });
    read('Reports: the ships that moved and the lists stand folded as one line with its count, open on a click, stay open over a redraw with the focus on the button, and close again',
      /\+2 · 11 of 17/.test(shut) && /Other landings\s*1/.test(shut) && /Bug fixes\s*2/.test(shut) && /Upkeep\s*1/.test(shut) && !/#2601|#2603|Read the tide tables/.test(shut) && keyFree && impOpen === 6 && heldFocus &&
      /S14\s*Read the tide tables\s*#2573/.test(opened) && /no ship names this branch/.test(opened) && /#2601/.test(opened) && /#2602/.test(opened) && /\$91e/.test(opened) && /other machines and vendors/.test(opened) &&
      $$('#main .rship .imp').length === 2 && txt($('#main .sway')) + txt($('#main .lists')) === shut,
      [shut.slice(0, 200), keyFree, impOpen, heldFocus, opened.slice(0, 300)].join(' | '));
    H.find('#2601'); var foundRows = $$('#main .rline[data-find]:not(.hid)').map(txt); H.find('');
    read('Reports: a word in the find box reaches a row inside a folded list, and the lists fold again without it',
      foundRows.length === 1 && /#2601/.test(foundRows[0]) && !$('#main .fbody'), foundRows.join(' | '));
    // the PDF: this page stands in a frame, where the board writes the day into a tab of its own (dayPdf)
    var realOpen = window.open, page = '', saved = null, realClick = HTMLAnchorElement.prototype.click, wasTheme = document.documentElement.dataset.theme;
    window.open = function () { return { document: { open: function () {}, write: function (x) { page += x; }, close: function () {} } }; };
    click($('#main .rbar [data-act="daypdf"]'));
    window.open = function () { return null; };
    HTMLAnchorElement.prototype.click = function () { saved = this.download; };
    click($('#main .rbar [data-act="daypdf"]'));
    window.open = realOpen; HTMLAnchorElement.prototype.click = realClick;
    var paper = new DOMParser().parseFromString(page, 'text/html'), pm = paper.querySelector('main') || paper.body, pq = function (x) { return pm.querySelectorAll(x).length; };
    read('Reports: Export PDF in a frame writes the day alone into its own tab, light, with its styles, its picture, https links only and each list as its one line; where no tab opens the same page is saved as a file',
      window.parent !== window && paper.title === 'Daily report 2026-11-02' && paper.documentElement.className === 'dayprint' && paper.documentElement.dataset.theme === 'light' && /@page/.test(page) && /Every harbour got its tide tables/.test(pm.textContent) &&
      pq('.rship img') === 2 && pq('.rbar, .days, button, [href^="?"], [href^="#"]') === 0 && pq('a[href^="https://"]') > 8 && /Bug fixes 2/.test(pm.textContent.replace(/\s+/g, ' ')) && !/#2601/.test(pm.textContent) && (page.match(/<script/g) || []).length === 1 &&
      saved === 'daily-report-2026-11-02.html' && !!$('#main .rbar') && document.documentElement.dataset.theme === wasTheme,
      [paper.title, pq('.rship img'), pq('.rbar, .days, button, [href^="?"], [href^="#"]'), pq('a[href^="https://"]'), saved].join(' | '));
    var titleWas = document.title;
    dispatchEvent(new Event('beforeprint'));
    var onPaper = [document.documentElement.classList.contains('dayprint'), document.documentElement.dataset.theme, document.title, !$('#main .rbar'), !$('#main .days'), !$('#main button'), !!$('#main .foldbtn'), !$('#main a[href^="?"]')].join();
    dispatchEvent(new Event('afterprint'));
    read('Reports: the browser\'s own print draws the day for paper and puts the board back after',
      onPaper === 'true,light,Daily report 2026-11-02,true,true,true,true,true' && !document.documentElement.classList.contains('dayprint') && document.documentElement.dataset.theme === wasTheme && document.title === titleWas && !!$('#main .rbar') && !!$('#main .days'),
      [onPaper, document.title].join(' | '));
    var bare = dayFixture(); bare.ships[0].figures = []; bare.brief.issues = []; bare.brief.headline = ''; bare.prs_unread = ['one-repo']; bare.blocked = null;
    dayWith(bare);
    var solo = $('#main .rship .voy.solo'), firstHeld = txt($('#main .held-rows')), floor = txt($('#main .figs')), h1Bare = txt($('#main .vh h1')), blockedTxt = txt($('#main .look.iss'));
    bare.brief = { state: 'none' }; bare.ships = [{ id: 'tides', name: 'Tide tables' }]; dayWith(bare);
    var thin = txt($('#main .rship'));
    read('Reports: a ship with no picture shows its course large, a day with no issue written shows what stopped at once, an unread repo makes a floor, and a ship with nothing collected says so',
      !!solo && $$('.vm', solo).length === 3 && !$('#main .rship img') && /#2620/.test(firstHeld) && /at least 8/.test(floor) && /^At least 8 changes landed/.test(h1Bare) && !/Clear water/.test(blockedTxt) &&
      thin.split('not collected yet').length >= 7 && !/\b0\b/.test(thin) && sideways(),
      [firstHeld, floor.slice(0, 60), h1Bare, thin].join(' | '));
    dayWith({ resources: null, landed: [], finished: [], ships: [], groups: [], fixes: [], upkeep: [], orphans: [], brief: { state: 'none' } });
    var empty = txt($('#main .vbody:not([hidden])')), emptyTiles = txt($('#main .tiles.res'));
    var noShips = !$('#main .rships') && !$('#main .projs') && !$('#main .sway'), noFolds = !$('#main [data-k="rfold-fixes"], #main [data-k="rfold-landed"]'), noCard = !$('#main .wins'), quietEmpty = txt($('#main .quietday'));
    dayWith({ resources: { attention: { state: 'unread', why: 'no transcript read' }, infra: { state: 'ok' }, tokens: { state: 'partial', vendors: [{ name: 'Codex', tokens: null, eff: null, state: 'unread' }] } } });
    var unreadTiles = txt($('#main .tiles.res'));
    read('Reports, a day with nothing collected: one line for the summary, the quiet card, no ships, each resource says not collected yet or unread with why, never a zero',
      /No summary yet for this day\./.test(empty) && noCard && noShips && noFolds && /Nothing has landed so far/.test(quietEmpty) && /Nothing landed in this window/.test(empty) && emptyTiles.split('not collected yet').length === 4 && !/\$0|\b0 m\b/.test(emptyTiles) &&
      /unread\s*no transcript read/.test(unreadTiles) && unreadTiles.split('not collected yet').length >= 3 && !/\$0/.test(unreadTiles),
      [emptyTiles, unreadTiles, quietEmpty].join(' | '));
    var spent = timeFixture(), resT = dayFixture().resources; resT.attention = spent;
    dayWith({ resources: resT });
    var tp = $('#main [data-k="tparts"]'), bar = tp && $('.split', tp), ts = $('#main [data-k="tsess"]'), flex = bar ? $$('i', bar).map(function (i) { return parseFloat(i.style.flexGrow); }) : [];
    var tTile = txt($('#main [data-k="res-time"]')), tKeys = tp ? $$('.sk1', tp).map(txt) : [], tRows = ts ? $$('.ts', ts).map(txt) : [], tLinks = ts ? $$('a', ts) : [], tSide = sideways();
    dispatchEvent(new Event('beforeprint'));
    var inkT = txt($('#main [data-k="res-time"]')) === tTile, inkRows = $$('#main [data-k="tsess"] .ts').length, inkLinks = $$('#main [data-k="tsess"] a').length;
    dispatchEvent(new Event('afterprint'));
    read('Reports: the owner\'s time is one bar by part that sums to the day, an unread part said so, the overhead said to be of the same minutes, reading said to be assumed, what is not seen in small, and the longest sessions with their links, plain names on paper',
      /at least\s*9 h 12 m/.test(tTile) && flex.length === 4 && Math.abs(flex.reduce(function (a, b) { return a + b; }, 0) - 1) < 0.001 && flex[1] > flex[0] && flex[0] > flex[2] &&
      tKeys.length === 6 && /^typing\s*2 h 18 m$/.test(tKeys[0]) && /^reading\s*≥ 5 h 2 m$/.test(tKeys[1]) && /^recordings\s*unread$/.test(tKeys[3]) && /^of which overhead.*1 h 4 m$/.test(tKeys[5]) && $$('.sw', tp)[3].className === 'sw sh3' && $$('.sw', tp)[5].className === 'sw none' &&
      /assumed.*not measured/.test(txt(tp)) && /Not seen: the Helm board/.test(tTile) && /97 distractions/.test(tTile) &&
      tRows.length === 6 && /1 h 58 m$/.test(tRows[0]) && /^other sessions\s*3 h 41 m$/.test(tRows[4]) && /^confidential scopes\s*46 m$/.test(tRows[5]) && tLinks.length === 3 && tLinks.every(function (a) { return /^vscode:\/\/anthropic\.claude-code\/open\?session=[\w-]+$/.test(a.getAttribute('href')); }) &&
      inkT && inkRows === 6 && inkLinks === 0 && tSide,
      [tTile.slice(0, 300), flex.join(), tKeys.join(' / '), tRows.join(' / '), tLinks.length, inkT, inkRows, inkLinks, tSide].join(' | '));
    spent.parts.recordings = { min: 0, state: 'ok' }; spent.parts.overhead = { min: 0 }; spent.top = []; spent.misses = ''; dayWith({ resources: resT });
    var bareT = [$$('#main [data-k="tparts"] .sk1').length, !$('#main [data-k="tsess"]'), !$('#main [data-k="tmiss"]')];
    dayWith({ resources: dayFixture().resources }); bareT.push(!$('#main [data-k="tparts"], #main [data-k="tsess"], #main [data-k="tmiss"]'), /about\s*5 h 12 m/.test(txt($('#main [data-k="res-time"]'))));
    read('Reports: a source with nothing that day is left out, a day with no session named lists none, and a day counted before the parts shows its total and distractions as it did', bareT.join() === '4,true,true,true,true', bareT.join());
    dayWith({}, ['brief', 'resources', 'ships', 'groups', 'fixes', 'upkeep', 'orphans']);
    unfold('landed'); unfold('finished');
    var oldTxt = txt($('#main .lists'));
    read('Reports, a kept copy with no groups: the landed and finished lists by ship and loose, each behind its line',
      $$('#main .rgroup').length === 3 && /loose/.test(oldTxt) && /ship 0 s1/.test(oldTxt) && /Steps done\s*1/.test(oldTxt) && /step 0/.test(oldTxt) && /No summary yet/.test(txt($('#main'))) && !$('#main .rships'),
      oldTxt.slice(0, 200));
    unfold('landed'); unfold('finished');
    window.__pwned = 0;
    var bad = hostileDay();
    dayWith(bad);
    $$('#main [data-act="fold"]').forEach(function (b) { click($('#main [data-act="fold"][data-fold="' + b.dataset.fold.replace(/["\\]/g, '\\$&') + '"]')); });
    var view = $('#main .vbody:not([hidden])'), bt = txt($('#main')), hrefs = [].slice.call(view.querySelectorAll('a[href]')).map(function (a) { return a.getAttribute('href'); });
    var said = bt.split('<img src=x').length - 1;
    read('Reports: a hostile string in every field is printed as text, only an https address is linked, and only a picture\'s own bytes make an image',
      !view.querySelector('img') && !$('#main [onerror], #main [onmouseover], #main [onload]') && !window.__pwned && said >= 30 && hrefs.every(function (h2) { return !/^\s*(javascript|data|http|vscode):/i.test(h2); }) && sideways(),
      [said, !!view.querySelector('img'), window.__pwned, hrefs.join(' ').slice(0, 200), document.documentElement.scrollWidth + '/' + w].join(' | '));
    H.apply(baseDay);

    // 3. The Later shelf (G then L, S then 1/3, Bring back)
    k2('g'); k2('l');
    read('Later: G then L opens the empty Later shelf with nothingLater art',
      $('#main').dataset.view === 'decide' && !!$('.cat.on[data-cat="later"]') && /Nothing put off/.test(txt($('#g-later'))),
      txt($('#g-later')));
    click($('.cat[data-cat="all"]'));
    click($('#main .card[data-k="pr-1"] [data-act="snooze"]'));
    var prSnz = emitted.filter(function (x) { return x[1] && x[1].kind === 'snooze'; }).pop();
    var prUntil = prSnz && Date.parse(((prSnz[1].payload || prSnz[1]) || {}).until || '');
    read('Later: the Later button wakes at the next 07:00 by the clock, never one already past on a stale snapshot',
      prUntil > Date.now() && prUntil - Date.now() <= 24 * 3600e3 + 60e3, JSON.stringify(prSnz && prSnz[1]));
    var dq0 = $$('#main .dq[data-item]')[0]; K.K.focus(dq0, null, false); k2('s'); k2('1');
    var dq1 = $$('#main .dq[data-item]')[0]; K.K.focus(dq1, null, false); k2('s'); k2('3');
    K.K.release(); k2('g'); k2('l');
    var latTxt = txt($('#g-later')), latCount = $$('#g-later .card:not(.empty)').length;
    click($('#g-later [data-act="bringback"]'));
    read('Later: card Later button and S then 1 / S then 3 snooze questions off Decide with wake labels, Bring back restores',
      latCount === 3 && /wakes 07:00 tomorrow/.test(latTxt) && /until it changes/.test(latTxt) && $$('#g-later .card:not(.empty)').length === 2,
      latCount + ' -> ' + $$('#g-later .card:not(.empty)').length + ' | ' + latTxt.slice(0, 180));

    // Verify Bring back on a polled 1-item snoozed doc (open: 0) and yoloStops across a snoozed conditional sibling
    var prePollSnap = clone(H.S()), pollSnz = clone(prePollSnap);
    var loneDoc = pollSnz.queue.docs.filter(function (d) { return d.items && d.items.length === 1; })[0];
    var loneKey = loneDoc.items[0];
    loneDoc.open = 0;
    pollSnz.later = [{ key: loneKey, kind: 'snooze', until: null, at: pollSnz.as_of, title: 'Lone snoozed', repo: loneDoc.repo }];
    var twoDoc = pollSnz.queue.docs.filter(function (d) { return d.items && d.items.length >= 2; })[0];
    if (twoDoc) {
      var condC = pollSnz.columns[0].cards.filter(function (c) { return c.key === twoDoc.items[0]; })[0];
      var safeC = pollSnz.columns[0].cards.filter(function (c) { return c.key === twoDoc.items[1]; })[0];
      if (condC && safeC) {
        twoDoc.mode = 'yolo'; twoDoc.ship_id = null;
        condC.tier = ['yours', 'conditional', 'reversible']; condC.recommended = 'A if green';
        safeC.tier = ['safe', '']; safeC.rec = 'A'; safeC.recommended = 'A';
        pollSnz.later.push({ key: condC.key, kind: 'snooze', until: null, at: pollSnz.as_of, title: condC.title, repo: twoDoc.repo });
      }
    }
    H.apply(pollSnz);
    var bbBtn = $$('#g-later [data-act="bringback"]').filter(function (b) { return b.dataset.card === loneKey; })[0];
    click(bbBtn);
    click($('.cat[data-cat="all"]'));
    var loneRestored = !!$('#main .dq[data-k="' + loneKey + '"]');
    var safeDq = twoDoc ? $('#main .dq[data-k="' + twoDoc.items[1] + '"]') : null;
    var yoloHeldBySnoozed = !!safeDq && !safeDq.classList.contains('folded');
    H.apply(prePollSnap);
    read('Later: Bring back restores a 1-item doc after a poll, and yoloStops retains snoozed conditional siblings',
      loneRestored && yoloHeldBySnoozed, loneRestored + ' / ' + yoloHeldBySnoozed);

    // 4. The new-window VS Code route (local server POST vs browser-local vscode://file + vscode: session card)
    click($('.cat[data-cat="all"]'));
    var noWtSnap = clone(H.S()); noWtSnap.queue.docs[0].worktree = '';
    H.onServer = true; H.apply(noWtSnap);
    var firstDocEl = $('#main [data-docid="' + noWtSnap.queue.docs[0].key + '"]');
    var noOpenWithoutWt = !!firstDocEl && !firstDocEl.querySelector('[data-act="open"]');
    var visDq0 = $$('#main .dq[data-item]')[0], visKey0 = visDq0 ? visDq0.dataset.k : '';
    var cHashSnap = clone(H.S());
    var cHashCard = cHashSnap.columns[0].cards.filter(function (c) { return c.key === visKey0; })[0];
    cHashCard.hash = 'c216d5bc09da3578'; cHashCard.tier = ['safe', '']; cHashCard.reversible = 'yes';
    H.onServer = true; H.apply(cHashSnap);
    var openBtn = $('#main .dq-f [data-act="open"]'); click(openBtn);
    var openEnv = emitted.map(function (x) { return x[1]; }).filter(function (e) { return e && e.kind === 'open'; })[0];
    var cHashDq = $('#main .dq[data-k="' + cHashCard.key + '"]');
    if (cHashDq && cHashDq.classList.contains('folded')) click(cHashDq.querySelector('button.fold'));
    cHashDq = $('#main .dq[data-k="' + cHashCard.key + '"]');
    if (cHashDq) click(cHashDq.querySelector('button.opt[data-letter="A"]'));
    var savedDrafts = JSON.parse(localStorage.getItem('helm-drafts') || '{}');
    var keptCHash = (((savedDrafts[cHashCard.key.split('#')[0]] || {})[cHashCard.item]) || {}).hash === 'c216d5bc09da3578';
    H.onServer = false; H.apply(clone(cHashSnap));
    clickedUrls.length = 0;
    click($('#main .dq-f [data-act="vscode-root"]'));
    var vsInp = $('#sheet.on #vsroot'); if (vsInp) vsInp.value = '/srv/acct-a';
    click($('#sheet [data-act="vsroot-save"]'));
    var launchedHref = clickedUrls.filter(function (u) { return /^vscode:\/\/file\//.test(u); })[0] || '';
    var vsLink = $('#main .dq-f a[href^="vscode://file/"]'), vsCardLink = $('#main .card[data-k="wait-vs"] a[href^="vscode:"]');
    read('VS Code: local server POSTs open only when worktree exists; Save and open launches vscode://file/ immediately; vscode: card says Open in VS Code',
      noOpenWithoutWt && !!openEnv && /#D\d+$/.test(openEnv.key) && /^vscode:\/\/file\/srv\/acct-a\/wt\/docs\/d\d+\.md:12$/.test(launchedHref) &&
      !!vsLink && /^vscode:\/\/file\/srv\/acct-a\/wt\/docs\/d\d+\.md:12$/.test(vsLink.getAttribute('href')) &&
      !/\/srv\/acct-a/.test(JSON.stringify(H.S())) && !!vsCardLink && txt(vsCardLink) === 'Open in VS Code' && !vsCardLink.hasAttribute('target'),
      JSON.stringify([noOpenWithoutWt, openEnv && openEnv.key, launchedHref, vsLink && vsLink.getAttribute('href'), vsCardLink && txt(vsCardLink)]));
    read('Hashes: real 16-hex c-prefixed item_hash is preserved on drafts (only k<15> fallback is stripped)', keptCHash, JSON.stringify(savedDrafts));
    function pictures() {   // last, for its reads settle after this task: the runner posts once it has
      K.K.release(); k2('g'); k2('r'); var wasOpen = window.open;
      // the pictures' own file: named by key, read once for the day on screen, never by the poll
      var realFetch = window.fetch, asks = [], answer = null;
      window.fetch = function (u) { if (String(u) !== 'figures.json') return realFetch.apply(window, arguments); asks.push(u); return new Promise(function (ok, no) { answer = function (m) { if (!m) no(new Error('offline')); else if (typeof m === 'number') ok({ ok: false, status: m }); else ok({ ok: true, status: 200, json: function () { return Promise.resolve(m); } }); }; }); };
      var settle = function () { return new Promise(function (ok) { setTimeout(ok, 30); }); };
      var keyed = function (keys) { var d = dayFixture(); d.ships[0].figures = keys.map(function (k) { return { kind: 'diagram', key: k, caption: 'picture ' + k, url: '', w: 2400, h: 380 }; }); return d; };
      dayWith(keyed(['inlined']));
      var inl = $('#main .rship img'), inlOk = !!inl && inl.src === SVG && !asks.length;
      dayWith(keyed(['late', 'bad']));
      var blanks = $$('#main .rship .fg-b.wait .pic-b'), blankBox = blanks[0] && blanks[0].getBoundingClientRect(), asked1 = asks.length, noPress = !$('#main .rship [data-act="figure"]');
      var tick = clone(H.S()); tick.as_of += 1; H.apply(tick); var asked2 = asks.length;
      var held2 = '', tabs = 0; window.open = function () { tabs++; return { document: { open: function () {}, write: function (x) { held2 += x; }, close: function () {} } }; };
      click($('#main .rbar [data-act="daypdf"]')); var early = held2.length;
      answer({ late: SVG, bad: 'data:image/svg+xml;base64,AAAA" onerror="window.__pwned=5', other: 'https://example.invalid/a.png' });
      return settle().then(function () {
        var shown = $$('#main .rship img'), box = shown[0] && shown[0].getBoundingClientRect(), printed = new DOMParser().parseFromString(held2, 'text/html').querySelectorAll('.rship img').length;
        read('Reports: a picture named by its key comes from the page\'s own slot, else from one read of figures.json; its place is kept meanwhile, a value that is no picture is refused, and the poll never asks',
          inlOk && blanks.length === 2 && noPress && asked1 === 1 && asked2 === 1 && shown.length === 1 && shown[0].src === SVG && Math.abs(box.width - blankBox.width) <= 1 && Math.abs(box.height - blankBox.height) <= 1 && !window.__pwned && !!$('#main .rship [data-act="figure"]'),
          [inlOk, blanks.length, noPress, asked1, asked2, shown.length, box && box.height, blankBox && blankBox.height].join(' | '));
        read('Reports: Export PDF opens its tab at once and writes the day only when the pictures have come', tabs === 1 && early === 0 && printed === 1, [tabs, early, printed].join(' | '));
        window.open = wasOpen;
        dayWith(keyed(['never'])); var second = asks.length; answer(404);
        return settle().then(function () {
          var gone = !$('#main .rship img') && !!$('#main .rship .voy.solo');
          var next = clone(H.S()); next.as_of += 1; H.apply(next); k2('ArrowLeft'); k2('ArrowRight'); var quiet = asks.length;
          dayWith(keyed(['never', 'fresh'])); var third = asks.length; answer({ never: SVG, fresh: TALL });
          return settle().then(function () {
            read('Reports: with figures.json gone the card shows its course as with no picture and asks no more, until the state names a new key, whose read brings the old one too',
              second === 2 && gone && quiet === 2 && third === 3 && $$('#main .rship img').map(function (i) { return i.src; }).join() === [SVG, TALL].join(), [second, gone, quiet, third, $$('#main .rship img').length].join(' | '));
            // a read that failed is not an answer: nothing for a minute, then a render asks again, the card on its course all along
            var now = Date.now, ahead = 0, log = [], on = []; Date.now = function () { return now() + ahead; };
            var poll = function () { var s = clone(H.S()); s.as_of += 1; H.apply(s); log.push(asks.length - third); };
            var course = function () { return !!$('#main .rship .voy.solo') && !$('#main .rship .fg-b'); };
            dayWith(keyed(['shaky'])); log.push(asks.length - third); answer(null);
            return settle().then(function () {
              on.push(course()); poll(); ahead = 50000; poll(); ahead = 61000; poll(); on.push(course()); answer(503);
              return settle();
            }).then(function () {
              on.push(course()); poll(); ahead = 122000; poll(); answer({ shaky: SVG });
              return settle();
            }).then(function () {
              poll(); Date.now = now;
              read('Reports: a read of figures.json that failed is asked again by a render a minute later, never sooner, and the card shows its course meanwhile',
                log.join() === '1,1,1,2,2,3,3' && on.join() === 'true,true,true' && $$('#main .rship img').length === 1, [log.join(), on.join(), $$('#main .rship img').length].join(' | '));
              window.fetch = realFetch;
              H.apply(baseDay);
            });
          });
        });
      });
    }
    later = pictures();
    read('no script error in S6 cases', !(window.__errs || []).length, (window.__errs || []).join(' | '));
  }

  function sets() {
    var K = window.KDC, snap = clone(H.S()), d = snap.queue.docs[0], c = snap.columns[0].cards.filter(function (x) { return x.key === d.items[0]; })[0];
    d.mode = 'ask'; d.ship_id = null; d.ship = null; d.items = [c.key]; snap.queue.docs = [d];
    c.options = [['A', 'Alerts'], ['B', 'Notes'], ['C', 'Reports']]; c.pick_mode = 'any'; c.rec = 'A + C';
    c.recommended = 'A + C'; c.reversible = 'yes'; c.tier = ['safe', '']; c.hash = '1111111111111111';
    snap.columns.forEach(function (col, i) { col.cards = i ? [] : [c]; });
    H.apply(snap); H.go('decide');
    function card() { return $('#main .dq[data-item]'); }
    function box() { return document.getElementById('ans-' + card().dataset.id); }
    function click(l) { card().querySelector(l === 'none' ? '[data-none]' : '[data-letter="' + l + '"] .ot').click(); }
    function poll() { var next = clone(H.S()); next.as_of += 1; H.apply(next); }
    read('pick-any uses keel controller and boxes, with both recommendations flagged', !!K && card().dataset.pick === 'any' && $$('#main button.opt.chk').length === 4 && $$('#main button.rec').length === 2);
    click('C'); click('A');
    read('row taps write a set in listed order, with ticked words', box().value === 'A + C' && $$('#main .box[title="Ticked"] .sr').length === 2, box().value);
    poll();
    read('poll retains the draft set and its ticks', box().value === 'A + C' && $$('#main button.opt.pick').length === 2, box().value);
    click('A'); click('C');
    read('unticking every letter leaves an empty box', box().value === '', box().value);
    click('none'); poll();
    read('None is an explicit set through a poll', box().value === 'none' && card().querySelector('[data-none]').classList.contains('pick'), box().value);
    click('B');
    read('a letter clears None', box().value === 'B' && !card().querySelector('[data-none]').classList.contains('pick'), box().value);
    card().querySelector('[data-act="rec"]').click();
    read('Take uses the recommended set', box().value === '= recommended' && $$('#main button.opt.pick').length === 2, box().value);
    H.draft(d.key, c.item || c.key.split('#').pop(), ''); poll();
    var one = clone(H.S()); one.as_of += 1; one.columns[0].cards[0].tier = ['irreversible', '']; H.apply(one);
    click('none'); poll();
    read('a changed tier asks for confirmation even at the same hash; None survives a poll', !!K.pending && !!card().querySelector('.confirm [data-act="confirm"]'));
    card().querySelector('[data-act="confirm"]').click(); poll(); click('C'); poll(); click('A');
    read('one-way confirms once across polls, then toggles freely', !K.pending && box().value === 'A + C', box().value);
    H.draft(d.key, c.item || c.key.split('#').pop(), ''); poll();
    var bulk = clone(H.S()), safe = clone(bulk.columns[0].cards[0]); bulk.as_of += 1;
    bulk.columns[0].cards[0].hash = '5555555555555555';
    safe.key = d.key + '#D99'; safe.item = 'D99'; safe.tier = ['safe', '']; safe.rec = safe.recommended = 'B'; delete safe.pick_mode;
    bulk.columns[0].cards.push(safe); bulk.queue.docs[0].items.push(safe.key); H.apply(bulk);
    $('#main [data-take]').click(); $('#main [data-takeirr]').click(); poll();
    var accepted = box().value === '= recommended' && card().dataset.confirmed === '1';
    click('B'); poll();
    read('bulk irreversible acceptance confirms subsequent checkbox toggles across polls', accepted && !K.pending && box().value === 'A + B + C', box().value);
    var newer = clone(H.S()); newer.as_of += 1; newer.columns[0].cards[0].hash = '3333333333333333'; H.apply(newer); click('B');
    read('an edited item asks for its own confirmation', !!K.pending); K.cancel();
    read('checkbox cards fit the frame', document.documentElement.scrollWidth <= innerWidth + 1, document.documentElement.scrollWidth);
    var forbidden = [].some.call(card().querySelectorAll('*'), function (el) {
      return [].some.call(el.attributes, function (attr) { return attr.name.indexOf('ar' + 'ia-') === 0; });
    });
    read('checkboxes ship no forbidden attributes', !forbidden);
    read('no script error in pick-any cases', !(window.__errs || []).length, (window.__errs || []).join(' | '));
  }

  function idea() {
    var w = innerWidth, sent = [], at = Math.floor(Date.now() / 1000), st = clone(H.S());
    function act(a) { $('#sheet [data-act="' + a + '"]').click(); }
    function type(t) { var ta = $('#idea-text'); ta.value = t; ta.dispatchEvent(new Event('input', { bubbles: true })); }
    function draft() { return JSON.parse(localStorage.getItem('helm-idea-draft')); }
    function status() { return $('#idea-receipt').textContent; }
    function receipt(e, r) { var m = {}; at = Math.max(at, Date.now() / 1000) + 1; m[e.id] = Object.assign({ id: e.id, kind: 'idea', at: at }, r);   // past the press, however slow the frame
      H.takeReceipts(m); }
    function startNew() { act('idea-new'); act('idea-new'); }
    function command(repeat) { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', metaKey: true, repeat: !!repeat, bubbles: true })); }
    function open() { if ($('#sheet.on')) act('close'); key('i'); }
    window.fetch = function (u, o) { sent.push(JSON.parse(o.body).actions[0]); return new Promise(function () {}); };
    H.token = 'x'; st.as_of += 1; st.idea = { word: 'hoist away {when}' }; H.apply(st);
    var strip = $('#strip .idea-btn'), fab = $('.idea-fab'), way = w > 720 ? strip : fab;
    read('Idea has one visible button at this width', shown(way) && !shown(w > 720 ? fab : strip));
    var fb = fab.getBoundingClientRect();
    read('the phone button clears the page host corner', w > 720 || !document.documentElement.classList.contains('sheep') || innerHeight - fb.bottom >= 68);
    way.click();
    read('Idea opens the composer with focus', !!$('#sheet.on #idea-text') && document.activeElement === $('#idea-text'));
    read('the word button reads the configured template', $('#idea-word').textContent === 'Hoist away now');
    function preview(t) { type(t); return $('#word-line'); }
    read('the hint uses the configured word and promises only a proposal', /hoist away now/.test($('#word-line').textContent) && /Nothing starts from here/.test($('#word-line').textContent));
    var line = preview('Add an export. Hoist away tomorrow at 9.');
    read('an own-clause word is read back with its time', line.classList.contains('heard') && /tomorrow at 9/.test(line.textContent), line.textContent);
    line = preview('Add an export hoist away now');
    read('a word with no pause before it only asks', line.classList.contains('soft') && /only asks/.test(line.textContent), line.textContent);
    line = preview('Add an export. Hoist away someday.');
    read('an unparsed time asks for no start', line.classList.contains('soft') && /not its time.*someday/.test(line.textContent) && /asks for no start/.test(line.textContent), line.textContent);
    line = preview('Watch the hoist away now');
    read('talk about the word returns to the hint', !line.classList.contains('heard') && !line.classList.contains('soft') && /End with it/.test(line.textContent), line.textContent);
    line = preview('Add an export. Hoist away reset plus half an hour.');
    read('a reset offset is read back whole', line.classList.contains('heard') && /reset plus half an hour/.test(line.textContent), line.textContent);
    st = clone(H.S()); st.as_of += 1; st.idea.word = 'cast off {when}'; H.apply(st);
    line = preview('Add an export. Cast off at 7:30 p.m.');
    read('the public template reads a clock time too', line.classList.contains('heard') && /at 7:30 p\.m/.test(line.textContent), line.textContent);
    st = clone(H.S()); st.as_of += 1; st.idea.word = 'hoist away {when}'; H.apply(st);
    type('Add an export. Hoist away tomorrow.');
    act('idea-file'); var e1 = sent[0];
    read('File it posts the idea envelope without a start override', sent.length === 1 && e1.kind === 'idea' && e1.key === 'idea:' + e1.id && e1.text === 'Add an export. Hoist away tomorrow.' && !e1.start);
    read('sent words stay visible and read-only beside their state', $('#sheet.on') && $('#idea-text').readOnly && $('#idea-text').value === e1.text && /^sent/.test(status()) && !shown($('#word-line')));
    read('one record keeps the envelope and no sent-ideas list exists', draft().id === e1.id && draft().at === e1.at && draft().text === e1.text && localStorage.getItem('helm-ideas') === null);
    read('Decide has one line without a second copy of the words', $$('#main .idea-row').length === 1 && !$('#main .idea-row').textContent.includes(e1.text));
    act('close'); $('#main .idea-row').click();
    read('Decide reopens the same locked composer', $('#sheet.on') && $('#idea-text').readOnly && $('#idea-text').value === e1.text);
    act('idea-again');
    read('Send again posts the identical id, words, start and time', sent.length === 2 && JSON.stringify(sent[1]) === JSON.stringify(e1));
    receipt(e1, { state: 'not drained', why: 'drain has no time left' });
    read('not drained says not filed yet and keeps the words locked', /^not filed yet/.test(status()) && $('#idea-text').readOnly && draft().text === e1.text);
    receipt(e1, { state: 'refused', why: 'server unavailable', transport: true });
    read('a failed transport is not confirmed, with its cause beside the words', /^not confirmed/.test(status()) && /server unavailable/.test(status()) && $('#idea-text').readOnly);
    receipt(e1, { state: 'retry', why: 'drop will retry' });
    read('a drop retry is not filed yet', /^not filed yet/.test(status()));
    receipt(e1, { state: 'refused', why: 'not here' });
    read('a refusal unlocks the original words', /^refused/.test(status()) && !$('#idea-text').readOnly && $('#idea-text').value === e1.text);
    act('idea-file'); var e2 = sent[sent.length - 1];
    read('the next send after refusal gets a new id', e2.id !== e1.id && e2.text === e1.text);
    receipt(e2, { state: 'kept', detail: 'may be filed: look in Sparks', course: 'https://example.invalid/course' });
    read('may be filed keeps the full words locked', /^not confirmed/.test(status()) && $('#idea-text').readOnly && draft().text === e2.text);
    read('an idea that may be filed offers no second send', !shown($('#idea-again')) && shown($('#idea-new')) && /may be filed/.test(status()));
    act('idea-new');
    read('starting another idea first warns without clearing', /last idea may be in Sparks/.test($('#idea-warning').textContent) && $('#idea-text').value === e2.text);
    act('idea-new');
    read('confirming the warning starts an empty editable idea', $('#idea-text').value === '' && !$('#idea-text').readOnly && !draft().id && !$('#main .idea-row'));
    type('New words');
    receipt(e2, { state: 'kept', detail: 'filed in Sparks' });
    read('a late receipt never clears the new words', $('#idea-text').value === 'New words');
    act('idea-start'); var e3 = sent[sent.length - 1];
    read('the word button sends start now', e3.start === 'now' && draft().start === 'now' && !shown($('#word-line')));
    receipt(e3, { state: 'queued', detail: 'filed in Sparks', course: 'https://example.invalid/course' });
    read('a confirmed filed receipt clears words and leaves its Course link in the composer', draft().text === '' && $('#idea-text').value === '' && /^queued/.test(status()) && !!$('#idea-receipt a'));
    read('the receipt toast also links Course', /^Idea queued/.test($('#toast').textContent) && !!$('#toast a') && getComputedStyle($('#toast a')).pointerEvents === 'auto');
    read('a filed idea leaves no settled row on Decide', !$('#main .idea-row'));
    ['yours', 'kept'].forEach(function (s) {
      type('A ' + s + ' idea'); act('idea-file'); var e = sent[sent.length - 1];
      receipt(e, { state: s, detail: 'filed in Sparks' });
      read(s + ' confirms filing and clears the words', draft().text === '' && status().indexOf(s) === 0);
    });
    var set = localStorage.setItem;
    localStorage.setItem = function (k, v) { if (k === 'helm-idea-draft') throw new Error('full'); set.call(this, k, v); };
    type('Memory alone'); act('idea-file'); var em = sent[sent.length - 1];
    read('no store shows one warning and still sends', /cannot store the draft/.test($('#idea-store').textContent) && em.text === 'Memory alone' && $('#idea-text').readOnly);
    open();
    read('the memory draft survives closing and opening the composer', $('#idea-text').value === em.text && /cannot store/.test($('#idea-store').textContent));
    act('idea-again');
    read('the memory retry keeps the same id', sent[sent.length - 1].id === em.id);
    receipt(em, { state: 'refused', why: 'not filed' });
    read('no store still unlocks a refused idea', !$('#idea-text').readOnly && $('#idea-text').value === em.text);
    localStorage.setItem = set; type('Storage returned'); act('idea-file'); var es = sent[sent.length - 1];
    read('storage recovery saves the single current record', draft().id === es.id && !$('#idea-store').textContent);
    startNew(); type(''); var n = sent.length; act('idea-file');
    read('empty words send nothing', sent.length === n);
    type(new Array(4002).join('x')); act('idea-file');
    read('overlong words send nothing and stay editable', sent.length === n && !$('#idea-text').readOnly);
    type('By key'); var doc = H.S().queue.docs[0].key; H.draft(doc, 'D1', 'B'); command(false);
    read('Command-Return sends one idea', sent.length === n + 1 && sent[n].text === 'By key');
    command(true); act('close'); command(true);
    read('held Command-Return neither resends nor saves a board pick after closing', sent.length === n + 1 && !H.saved()[doc]);
    H.draft(doc, 'D1', ''); open(); startNew();
    // S9: the recorder stands in; its own cases are idea_voice.py's
    var heard = null, ups = [], IV = window.IDEA_VOICE, was = [IV.can, IV.start, window.fetch]; IV.can = function () { return true; }; IV.start = function (cb) { heard = cb; return { stop: function () {} }; };
    window.fetch = function (u, o) { ups.push([u, o]); return new Promise(function () {}); };
    open(); act('idea-mic'); heard.on();
    read('recording shows its clock and Stop in place of File it', shown($('#idea-rec.on')) && /^Recording 0:00/.test($('#idea-rec').textContent) && $('#idea-mic').textContent === 'Stop' && !shown($('#idea-file')) && $('#idea-text').readOnly);
    act('close'); heard.done('sound', 5); open();
    read('closing the composer keeps the recording, with a way to discard it', /^Recording, 0:05/.test($('#idea-rec').textContent) && shown($('#idea-drop')) && !shown($('#idea-mic')) && $('#sheet').scrollWidth <= $('#sheet').clientWidth);
    act('idea-file');
    read('File it posts the sound alone to this board\'s own server', ups.length === 1 && ups[0][0] === '/idea-audio' && ups[0][1].body === 'sound' && ups[0][1].headers['X-Helm-Token'] === 'x' && ups[0][1].headers['X-Idea-Id'] === draft().id && /^sent/.test(status()));
    startNew(); H.token = '';
    st = clone(H.S()); st.as_of += 1; H.apply(st);
    read('the hosted board offers no recording', !shown($('#idea-mic')));
    IV.can = was[0]; IV.start = was[1]; window.fetch = was[2];
    H.token = ''; window.ss = { emit: function () { throw new Error('bridge down'); } };
    type('The bridge refuses'); act('idea-file');
    read('a synchronous failed send keeps the composer and says not confirmed, with no sent toast', $('#sheet.on') && /^not confirmed/.test(status()) && /^Idea not confirmed/.test($('#toast').textContent) && $('#idea-text').value === 'The bridge refuses');
    startNew(); var room = []; window.ss.emit = function (name, e) { room.push([name, e]); };
    type('From the hosted board'); act('idea-start');
    read('the hosted board emits one idea with start now', room.length === 1 && room[0][0] === 'helm-action' && room[0][1].start === 'now');
    st = clone(H.S()); st.as_of += 1; st.idea = { word: null }; H.apply(st); startNew();
    read('an unavailable template hides only its word button', !shown($('#idea-word')) && shown($('#idea-file')) && /did not read/.test($('#word-line').textContent));
    // the landing review's round 1
    st = clone(H.S()); st.as_of += 1; st.idea = { word: 'hoist away {when}' }; H.apply(st);
    var now = Date.now, late = 0; Date.now = function () { return now() + late; };
    window.ss.emit = function () { throw new Error('bridge down'); };
    type('Sent twice'); act('idea-file'); $('#toast').textContent = ''; late = 20000; act('idea-again');
    read('a second failure is said again', /^Idea not confirmed/.test($('#toast').textContent));
    late = 40000; window.ss.emit = function () {}; act('idea-again');
    read('a resend shows as sent, not as the failure it retries', /^sent/.test(status()));
    Date.now = function () { return 4e12 + 600; }; act('idea-again');
    var idq = draft().id, q = {}; q[idq] = { id: idq, kind: 'idea', state: 'not drained', why: 'the board is blocked', at: 4e9 + 0.75 }; H.takeReceipts(q);
    read('an answer in the same second as the press is shown', /^not filed yet/.test(status()) && /blocked/.test(status()), status());
    Date.now = now;
    var held = ['idea-again', 'idea-new'].map(function (a) { var e = new KeyboardEvent('keydown', { key: 'Enter', repeat: true, bubbles: true, cancelable: true }); $('#' + a).dispatchEvent(e); return e.defaultPrevented; });
    var once = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }); $('#idea-new').dispatchEvent(once);
    read('a held Return presses a composer button once', held[0] && held[1] && !once.defaultPrevented);
    var idn = draft().id, m = {}; H.draft(doc, 'feedback', 'my long words'); H.go('decide'); H.token = 'x'; $('#savebar [data-act="save"]').click();
    var fe = sent[sent.length - 1]; m[fe.id] = { id: fe.id, kind: fe.kind, key: fe.key, state: 'refused', why: 'the branch is gone from origin', at: 4e9 + 90 };
    m[idn] = { id: idn, kind: 'idea', state: 'queued', detail: 'filed in Sparks', at: 4e9 + 90 }; H.takeReceipts(m);
    read('an idea receipt never replaces what the same pass said of refused words', /my long words/.test($('#toast').textContent), $('#toast').textContent);
    type('With a dropped R'); act('idea-file');
    function rehash(s, h) { (function walk(o) { if (o && typeof o === 'object') { if (o.key === doc + '#D1') o.hash = h; Object.keys(o).forEach(function (k) { walk(o[k]); }); } })(s); s.as_of += 1; return s; }
    H.apply(rehash(clone(H.S()), 'before')); H.draft(doc, 'D1', '= recommended');
    var real = window.setTimeout, waits = []; window.setTimeout = function (f, ms) { waits.push([f, ms]); return 0; };
    st = rehash(clone(H.S()), 'after'); st.receipts = {}; st.receipts[draft().id] = { id: draft().id, kind: 'idea', state: 'queued', at: 4e9 + 95 };
    H.apply(st); var first = $('#toast').textContent; waits.filter(function (x) { return x[1] === 2700; }).forEach(function (x) { x[0](); }); window.setTimeout = real;
    read('a dropped R is said first and the idea filed in that poll after it', /your R on it was dropped/.test(first) && /^Idea queued/.test($('#toast').textContent), first + ' / ' + $('#toast').textContent);
    act('close'); key('i'); type('Held');
    var rep = new KeyboardEvent('keydown', { key: 'i', repeat: true, bubbles: true, cancelable: true }); $('#idea-text').dispatchEvent(rep);
    var typed = new KeyboardEvent('keydown', { key: 'i', bubbles: true, cancelable: true }); $('#idea-text').dispatchEvent(typed);
    read('a held I types nothing into the idea, and a later i does', rep.defaultPrevented && !typed.defaultPrevented);
    act('close'); H.draft(doc, 'D1', 'B');
    var bar = $('#savebar'), meets = function () { scrollTo(0, document.documentElement.scrollHeight); var a = way.getBoundingClientRect(), b = bar.getBoundingClientRect(); return a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom; };
    var root = document.documentElement, bare = function () { var had = root.classList.contains('sheep'); root.classList.remove('sheep'); var m = meets(); if (had) root.classList.add('sheep'); return m; };   // the local server's page too
    read('an unsaved pick leaves the Idea button in view, clear of the save strip', /dirty/.test(bar.className) && shown(way) && !meets() && !bare());
    $('#savebar [data-act="save"]').click();
    read('the Idea button clears the saved strip at the end of the page', /\bon\b/.test(bar.className) && !/dirty/.test(bar.className) && !meets() && !bare(), bar.className);
    H.draft(doc, 'D1', ''); scrollTo(0, 0); open();
    var box = $('#sheet').getBoundingClientRect();
    read('the composer fits the frame', box.left >= 0 && box.right <= w && document.documentElement.scrollWidth <= w + 1, box.left + '-' + box.right);
    read('no script error in the idea cases', !(window.__errs || []).length, (window.__errs || []).join(' | '));
  }

  try { if (/^idea/.test(label)) idea(); else if (/^sets/.test(label)) sets(); else if (label === 'reconcile') reconcile(); else if (/^decide/.test(label)) decide(); else if (/^s6/.test(label)) s6(); else if (label === 'g8') g8(); else if (label === 'r2') r2(); else shell(); } catch (e) { read('the case ran', false, e && (e.stack || e.message) || e); }
  // the theme's observer runs after this task: read it, then post
  setTimeout(function () {
    try { if (label === 'reconcile') after(); } catch (e) { read('the case ran (after)', false, e && (e.stack || e.message) || e); }
    if (later) later.catch(function (e) { read('the late cases ran', false, e && (e.stack || e.message) || e); }).then(post); else post();
  }, 60);
})();
