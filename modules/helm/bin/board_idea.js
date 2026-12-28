/* The Idea composer (idea-entry S18): one record, one copy of the words. An unanswered send keeps its envelope;
   only a receipt that confirms filing clears the words. A refused send unlocks them and the next send gets a new id. */
(function () {
  'use strict';
  window.IDEA_VIEW = function (B, on) {
    var $ = on.$, esc = on.esc, loose = false, warned = '', tried = false, seen = '', draft = load();   // seen: the stored text this page last read or wrote
    function load() {
      var raw = seen = on.get('idea-draft', '');
      try { var d = JSON.parse(raw); if (d && typeof d.text === 'string') return d; } catch (e) {}
      return { text: raw };   // plain text, as the replaced build of S18 stored it
    }
    // a page whose write failed goes on from memory; once the store has room it never writes over words another tab stored
    function theirs() { try { var raw = on.stored('idea-draft') || '', d = JSON.parse(raw); return !!(raw !== seen && d && d.text && d.id !== (draft.id || 0)); } catch (e) { return false; } }
    function save() { if (loose && theirs()) return; var raw = JSON.stringify(draft); loose = !on.put('idea-draft', raw); if (!loose) seen = raw; }
    function state(r) { return r && (r.state || r.status) || 'sent'; }
    function why(r) { return r && (r.why || r.detail) || ''; }
    function uncertain(r) { return /may be filed/i.test(why(r)); }
    function filed(r) { return r && !r.transport && /^(queued|yours|kept)$/.test(state(r)) && !uncertain(r); }
    function refused(r) { return r && !r.transport && state(r) === 'refused'; }
    function rank(r) { return filed(r) ? 3 : uncertain(r) ? 2 : refused(r) ? 1 : 0; }
    function newer(v, x) { return rank(v) > rank(x) || (rank(v) === rank(x) && (on.ts(v.at) || 0) >= (on.ts(x.at) || 0)); }
    function locked() { return !!draft.id && !filed(draft.receipt) && !refused(draft.receipt); }
    function resend() { return locked() && !uncertain(draft.receipt); }   // the writer never repeats a drop that may be filed
    function asked() { return locked() && warned === draft.id; }   // the warning belongs to the idea it was given for
    function status() {
      var r = draft.receipt;
      if (filed(r)) return [state(r), 'ok'];
      if (refused(r)) return ['refused', 'bad'];
      if (uncertain(r) || (r && r.transport)) return ['not confirmed', 'wait'];
      if (/^(retry|not drained)$/.test(state(r))) return ['not filed yet', 'wait'];
      if (Date.now() - Math.max(draft.at * 1000, r && on.ts(r.at) || 0) >= 600000) return ['not confirmed', 'wait'];
      return ['sent', 'run'];
    }
    function course(r) { return r && /^https?:\/\//.test(r.course || '') ? r.course : ''; }
    function receiptHTML() {
      if (!draft.id) return '';
      var s = status(), r = draft.receipt, u = course(r);
      return '<span class="st ' + s[1] + '">' + esc(s[0]) + '</span><span>' + esc(why(r) || 'Waiting for the board\'s writer.') + '</span>' +
        (u ? '<a href="' + esc(u) + '" target="_blank" rel="noopener">Course ↗</a>' : '');
    }
    function settle(told) {   // told: this pass already said something, which the idea's toast waits for and never replaces
      var r = draft.id && on.receipts()[draft.id], again = tried && r && r.transport;   // the same failure twice is said twice
      if (r && (!draft.receipt || newer(r, draft.receipt)) && (again || JSON.stringify(r) !== JSON.stringify(draft.receipt))) {
        var prev = draft.receipt;
        draft.receipt = r;
        if (filed(r)) draft.text = '';
        if (state(r) !== 'sent') tried = false;
        save();
        if (state(r) !== 'sent' && (again || !prev || state(prev) !== state(r) || why(prev) !== why(r) || !!prev.transport !== !!r.transport)) {
          var word = 'Idea ' + status()[0] + (why(r) ? ': ' + why(r) : ''), say = function () { on.toast(word, course(r)); };
          if (told) setTimeout(say, 2700); else say();
        }
      }
    }
    function wordTpl() { return on.S().idea && typeof on.S().idea.word === 'string' ? on.S().idea.word : ''; }
    function wordNow() { var w = wordTpl().replace('{when}', 'now'); return w.charAt(0).toUpperCase() + w.slice(1); }
    function sync() {
      var ta = $('#idea-text'); if (!ta) return;
      if (ta.value !== draft.text) ta.value = draft.text;
      ta.readOnly = locked();
      var n = Array.from(draft.text.trim()).length, count = $('#idea-count'), word = $('#idea-word');
      count.textContent = n > 3600 ? n + ' of 4000 characters' : ''; count.className = n > 4000 ? 'over' : '';
      word.hidden = locked() || !wordTpl(); word.textContent = wordNow();
      $('#idea-file').hidden = locked();
      $('#idea-again').hidden = !resend(); $('#idea-new').hidden = !locked();
      $('#idea-new').textContent = asked() ? 'Start a new idea anyway' : 'Start a new idea';
      $('#idea-receipt').innerHTML = receiptHTML();
      $('#idea-store').textContent = loose ? 'This browser cannot store the draft: keep this page open or copy the words before leaving.' : '';
      $('#idea-warning').textContent = asked() ? 'The last idea may be in Sparks. Starting a new idea clears these words.' : '';
      $('#word-line').textContent = wordTpl() ? 'A start word at the end of the text asks for a start: “' + wordNow() + '”.' : 'The start word did not read here; File it still works.';
    }
    function sheet() {
      settle(); save();
      $('#sheet').innerHTML = '<div class="idea-c"><button type="button" class="iconbtn x" data-act="close" title="Close  esc">✕</button><h2>New idea</h2>' +
        '<p class="sub">Type it. It lands in Sparks as a note, and comes back with what it would take.</p>' +
        '<textarea id="idea-text" rows="5" title="Your idea" placeholder="Add CSV export to the reports view."></textarea>' +
        '<div id="word-line" class="word-line"></div><p id="idea-store"></p><div id="idea-receipt"></div><p id="idea-warning"></p>' +
        '<div class="acts"><span id="idea-count"></span><span class="sp"></span><button type="button" class="btn" id="idea-file" data-act="idea-file">File it <span class="k">⌘↩</span></button>' +
        '<button type="button" class="btn primary" id="idea-word" data-act="idea-start"></button>' +
        '<button type="button" class="btn" id="idea-again" data-act="idea-again">Send again</button><button type="button" class="btn" id="idea-new" data-act="idea-new">Start a new idea</button></div></div>';
      on.openSheet(); sync(); $('#idea-text').focus();
    }
    function input() {
      if (locked()) { sync(); return; }
      draft = { text: $('#idea-text').value }; save(); sync();
    }
    function send() { tried = true; B.act('idea', 'idea:' + draft.id, { id: draft.id, text: draft.text, start: draft.start, at: draft.at }); }
    function file(start) {
      if (locked()) return;
      var text = draft.text.trim(), n = Array.from(text).length;
      if (!text || n > 4000) { on.toast(text ? 'Too long: ' + n + ' characters, the most is 4000' : 'Type the idea first'); $('#idea-text').focus(); return; }
      draft = { text: text, id: on.uuid(), start: start || '', at: Math.floor(Date.now() / 1000) };
      save(); sync(); send();   // no optimistic toast: a synchronous transport refusal may follow
    }
    function act(a) {
      if (a === 'idea') { sheet(); return; }
      if (a === 'idea-file' || a === 'idea-start') { file(a === 'idea-start' ? 'now' : ''); return; }
      if (a === 'idea-again' && resend()) { send(); return; }
      if (a === 'idea-new' && locked()) {
        if (asked()) { draft = { text: '' }; save(); on.render(); $('#idea-text').focus(); }
        else warned = draft.id;
        sync();
      }
    }
    function rows() {
      if (!draft.id || filed(draft.receipt)) return '';
      var s = status();
      return '<button type="button" class="idea-row" data-k="idea-pending" data-act="idea"><span class="st ' + s[1] + '">' + esc(s[0]) + '</span><span>Your idea · open composer</span></button>';
    }
    function icon() { return '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.4 1.1 2.2h5c0-.8.4-1.6 1.1-2.2A6 6 0 0 0 12 3z"/></svg>'; }
    return { icon: icon, rows: rows, settle: settle, sync: sync, input: input, act: act, newer: newer,
      reload: function () { if (!loose) draft = load(); } };
  };
})();
