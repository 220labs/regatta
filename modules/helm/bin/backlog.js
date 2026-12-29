/* A read-only view: no answer storage or submission, even through keys. */
(function () {
  'use strict';
  window.BACKLOG_VIEW = function (ctx) {
    var project = '', open = Object.create(null), esc = ctx.esc;
    var groups = [['sailing', 'Sailing next · estimate preview'], ['ready', 'Ready, waiting their turn'],
      ['word', 'Needs your word'], ['blocked', 'Blocked'], ['at_sea', 'At sea']];
    function data() { return ctx.D() || { items: [], sources: {}, fenced: {}, projects: [], budgets: {}, course: {} }; }
    function eff(x) { return x == null ? 'unread' : '$' + Number(x).toFixed(2) + 'e'; }
    function port(label, value, note, pct) {
      var rivets = '', share = pct == null ? null : Math.max(0, Math.min(1, pct));
      for (var n = 0; n < 8; n++) { var a = n * Math.PI / 4 + Math.PI / 8;
        rivets += '<circle cx="' + (59 + 54 * Math.cos(a)).toFixed(1) + '" cy="' + (59 + 54 * Math.sin(a)).toFixed(1) + '" r="2.6" fill="var(--brass-2)"/>'; }
      return '<div class="bl-port"><svg viewBox="0 0 118 118" role="img"><title>' + esc(label) + '</title>' +
        '<circle cx="59" cy="59" r="57" fill="var(--brass)"/>' + rivets + '<circle cx="59" cy="59" r="48" fill="var(--glass-blue)"/>' +
        '<circle cx="59" cy="59" r="43" fill="none" stroke="var(--flag)" stroke-width="6" stroke-dasharray="' + (share == null ? 0 : 270 * share).toFixed(1) + ' 270" transform="rotate(-90 59 59)"/>' +
        '<text x="59" y="66" text-anchor="middle" font-size="22" fill="var(--ink)">' + (share == null ? '?' : Math.round(share * 100) + '%') + '</text></svg><div>' + esc(label) +
        '<b>' + esc(value) + '</b><small>' + esc(note) + '</small></div></div>';
    }
    function ports(d) {
      var b = d.budgets || {}, a = b.attention || {}, t = b.tokens || {}, f = b.infra || {}, lanes = (b.money || {}).lanes || {};
      var floors = Object.keys(f.start_floor || {}).map(function (p) { var v = f.start_floor[p]; return p + ': ' + (v || 'unread') + (v && /high|force/.test(v) ? ' (normal holds)' : ''); }).join(' · ');
      var prices = Object.keys(lanes).map(function (p) { var l = lanes[p]; return p + ': ' + (l.lane || 'unread') +
        ', ' + (l.usd_per_minute == null ? 'price unread' : '$' + l.usd_per_minute + '/min'); }).join(' · ');
      return '<div class="bl-ports">' +
        port('Attention', (a.allowance_decisions == null ? 'unread' : a.allowance_decisions) + ' words / week',
          a.used_decisions == null ? 'Course requests unread' : a.used_decisions + ' requests in the last seven days',
          a.used_decisions == null || !a.allowance_decisions ? null : a.used_decisions / a.allowance_decisions) +
        port('Tokens', t.ratio == null ? 'effective envelope unread' : eff(t.auto_list_week * t.ratio) + ' / week', 'Used and in flight: unread; shares below are estimate previews', null) +
        port('Fleet', (f.queue_waiting == null ? '?' : f.queue_waiting) + ' queued · ' + (f.queue_running == null ? '?' : f.queue_running) + ' running', floors || 'Start floors unread', null) +
        port('Money', 'CI lane read at run time', prices || 'Lane and price unread', null) + '</div>';
    }
    function options(i) {
      if (i.group === 'at_sea' || i.group === 'blocked' || i.kind === 'bug') return [];  // a bug is the desk's, never the Course's
      if (i.kind === 'idea' && i.proposal) return [['Go', !i.approval || i.approval === 'go']].concat(i.proposal.ways.filter(function (w) {
        return w.id !== i.proposal.pick;
      }).map(function (w) { return [w.label, i.approval === 'way:' + w.id]; }), [['Hold'], ['Kill']]);
      return i.group === 'sailing' ? [['Sail', true], ['Hold'], ['Kill']] : i.group === 'ready' ? [['Raise'], ['Hold'], ['Kill']] : [['Approve'], ['Hold', true], ['Kill']];
    }
    function course(d) { return (d.course || {}).url || '#backlog-course'; }
    function row(i, d) {
      var e = i.est || {}, opts = options(i), courseLink = '<a class="bl-opt" href="' + esc(course(d)) + '">answer on the Course doc →</a>';
      var bug = i.kind === 'bug' ? '<div class="bl-deck">' +
        (/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/issues\/[1-9]\d*$/.test(i.issue_url || '') ?
          '<a href="' + esc(i.issue_url) + '">' + esc(i.issue_ref) + '</a>' : esc(i.issue_ref || 'Issue unread')) +
        '<br>Desk: ' + esc(i.desk_verdict || 'unread') + '<br>Waiting on: ' + esc(i.at_sea ? 'existing fix' : i.blocked_why || i.wait_why || 'desk review') + '</div>' : '';
      var p = i.proposal, st = i.start_state || {}, idea = i.kind === 'idea' && p ? '<div class="bl-deck">' +
        esc(p.kind) + ' · home: ' + esc(i.guarded_home ? 'guarded' : p.home || 'unassigned') + ' · pick: ' + esc(p.pick) +
        '<br>Owner steps: ' + esc((p.held || []).join(', ') || 'none') + '<br>Start: ' + esc(st.state || 'waiting') +
        (st.when ? ' · ' + esc(st.when) : '') + (st.amount ? ' · ' + esc(st.amount) : '') + ' · ' + esc(st.why || '') + '</div>' : '';
      return '<details class="bl-hull" data-k="bl-' + esc(i.key) + '" data-bl-key="' + esc(i.key) + '"' + (open[i.key] ? ' open' : '') + '><summary>' +
        '<span class="bl-title">' + esc(i.rank) + ' · ' + esc(i.title) + '</span><span class="bl-source">' + esc(i.project) + ' · ' + esc(i.source) + '</span>' +
        '<span class="bl-chips"><span class="bl-chip">' + (e.decisions_before ? esc(e.decisions_before) + ' decisions first' : 'no decisions owed before start') + '</span>' +
        '<span class="bl-chip">' + esc(eff(e.cost_eff)) + ' · ' + esc(e.lines) + ' lines (' + esc(e.lines_from) + ')</span>' +
        '<span class="bl-chip">' + esc(e.runs) + ' run · ~' + esc(e.run_hours) + ' h · ' + esc(e.checks) + ' checks</span></span></summary>' +
        '<div class="bl-opts">' + opts.map(function (o) { return '<button type="button" class="bl-opt" disabled title="answer on the Course doc">' + (o[1] ? '✓ ' : '') + esc(o[0]) + '</button>'; }).join('') + (opts.length ? courseLink : '') + '</div>' +
        bug + idea + '<div class="bl-deck">' + esc(i.blocked_why || i.word_why || 'Attention-free and unblocked by its source.') + '<br>' +
        'Cost from: ' + esc(((e.basis || {}).cost_list || {}).from || 'backlog linear prior') + '. Run hours and week points (' + esc(e.week_points) + ') are assumptions; asks during a build are unmeasured. CI: ' + esc(e.ci_minutes) + ' min, ' +
        (e.money_usd == null ? 'price unread' : '$' + esc(e.money_usd)) + '.<br>Item key: ' + esc(i.key) + '</div></details>';
    }
    function html() {
      var d = data(), items = d.items || [], b = d.budgets || {};
      var h = '<div class="backlog">' + ports(d) + '<div class="bl-waterline"></div><div class="bl-pens">' +
        '<button class="bl-pen' + (!project ? ' on' : '') + '" data-bl-project="">All · ' + items.length + '</button>';
      (d.projects || []).forEach(function (p) { h += '<button class="bl-pen' + (project === p.name ? ' on' : '') + '" data-bl-project="' + esc(p.name) + '">' + esc(p.name) + ' · ' + p.items +
        ' · preview ' + ((b.tokens || {}).ratio == null ? 'unread' : eff(p.spent_list * b.tokens.ratio)) + ' of ' + ((b.tokens || {}).ratio == null ? 'unread' : eff(p.share_list * b.tokens.ratio)) + '</button>'; });
      h += '<span class="bl-note">confidential · ' + esc(d.fenced && d.fenced.items == null ? 'unknown' : (d.fenced || {}).items) + ' items</span></div>';
      groups.forEach(function (g) {
        var all = items.filter(function (i) { return i.group === g[0] && (!project || i.project === project); });
        var shown = all.filter(function (i) { return g[0] !== 'word' || i.shown; });
        h += '<section class="bl-group"><h2>' + g[1] + ' · ' + all.length + '</h2>' + shown.map(function (i) { return row(i, d); }).join('') +
          (all.length > shown.length ? '<p class="bl-note">' + (all.length - shown.length) + ' more wait, counted in the attention allowance.</p>' : '') + '</section>';
      });
      var unread = Object.keys(d.sources || {}).filter(function (s) { return d.sources[s] !== 'ok'; }).map(function (s) { return s + ': ' + d.sources[s]; });
      return h + '<p class="bl-note">' + esc(unread.join(' · ')) + '</p><p class="bl-note" id="backlog-course">Read-only estimate preview. Nothing started. ' +
        'Sailing next includes the Course reader’s words; live start budgets are judged by the starter. ' +
        'Answers belong on <a href="' + esc(course(d)) + '">the Course doc</a>: <code>docs/backlog/backlog.md</code>' + ((d.course || {}).url ? '.' : ' (not built yet).') +
        ' ↑/↓ moves; Return or Space opens an item; ←/→ and R use the Course doc. All ' + items.length + ' listed items are real; no synthetic items are added.</p></div>';
    }
    function click(e) {
      var pen = e.target.closest('[data-bl-project]');
      if (pen) { project = pen.getAttribute('data-bl-project'); ctx.render(); return true; }
      return false;
    }
    function remember() {
      document.querySelectorAll('[data-bl-key]').forEach(function (el) { open[el.getAttribute('data-bl-key')] = el.open; });
    }
    function key(e) {
      var rows = Array.prototype.slice.call(document.querySelectorAll('.backlog summary'));
      if (!rows.length) return false;
      var n = rows.indexOf(document.activeElement), el = n < 0 ? null : rows[n];
      // Links, filters and navigation keep their native activation. Only the
      // focused item's summary owns toggle/close keys.
      if (!el && (e.key === 'Enter' || e.key === ' ' || e.key === 'Escape')) return false;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { rows[Math.max(0, Math.min(rows.length - 1, n + (e.key === 'ArrowDown' ? 1 : -1)))].focus(); }
      else if (e.key === 'Enter' || e.key === ' ') { el.parentNode.open = !el.parentNode.open; remember(); }
      else if (e.key === 'Escape') { el.parentNode.open = false; remember(); }
      else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight' || /^r$/i.test(e.key)) { ctx.toast('Answer on the Course doc; this view is read-only.'); }
      else return false;
      e.preventDefault(); return true;
    }
    return { html: html, click: click, key: key, remember: remember };
  };
})();
