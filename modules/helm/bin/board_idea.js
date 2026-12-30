/* The Idea composer (idea-entry S18): one record, one copy of the words. An unanswered send keeps its envelope;
   only a receipt that confirms filing clears the words. A refused send unlocks them and the next send gets a new id.
   A recording (S9) is that one idea in sound: taken only while there are no typed words, sent and answered by the same
   rules. The sound stays in this page's memory, never in the browser's store, so a page that lost it cannot send again. */
(function () {
  'use strict';
  window.IDEA_VIEW = function (B, on) {
    var V = window.IDEA_VOICE, voice = null, clip = null, micWhy = '';   // voice: a recording being taken; clip: one taken, until it is filed or discarded
    var $ = on.$, esc = on.esc, loose = false, warned = '', tried = false, seen = '', draft = load();   // seen: the stored text this page last read or wrote
    /* the start word read back: a port of the reads of sextant's lib/startword.py (its parser decides; this only says what it
       will hear), held to it by tests/idea_word_cases.py. `when` is now, reset, time or unparsed; `said` the words
       after the head, as typed; `at` a full date's own minute. \p{Nd} stands where the parser's \d takes any script's digit, SP for its strip() */
    var WORDS = (function () {
      var N = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12, fifteen: 15,
        twenty: 20, thirty: 30, forty: 40, 'forty-five': 45, sixty: 60, ninety: 90, half: 30, an: 1, a: 1 };
      var SP = '[\\t-\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000]', EDGE = new RegExp('^' + SP + '+|' + SP + '+$', 'g');
      var DET = /^(the|a|an|this|that|what|which|whose|my|our|your|its|their)$/, MOST = 6;
      function toks(s) {
        return s.toLowerCase().replace(/([ap])\.m\.?/g, '$1m').replace(/\bo['\u2019]clock\b/g, 'oclock')
          .match(/\p{Nd}{4}-\p{Nd}{2}-\p{Nd}{2}|\p{Nd}{1,2}:\p{Nd}{2}|[0-9]+|[\p{L}\p{Nl}\p{No}]+(?:-[\p{L}\p{Nl}\p{No}]+)?/gu) || [];
      }
      function num(t) { return /^[0-9]+$/.test(t) ? +t : Object.prototype.hasOwnProperty.call(N, t) ? N[t] : null; }
      function digits(s) {   // a run of any script's decimal digits as a number: each script's ten stand together, 0 first
        return Array.from(s).reduce(function (v, ch) { var c = ch.codePointAt(0), k = 0; while (/\p{Nd}/u.test(String.fromCodePoint(c - k - 1))) k++; return v * 10 + k % 10; }, 0);
      }
      function clock(ts) {   // [hour, minute] where every token of TS is one clock time
        var m = /^(\p{Nd}{1,2}):(\p{Nd}{2})$/u.exec(ts[0] || ''), h = m ? digits(m[1]) : /^(a|an|half)$/.test(ts[0]) ? null : num(ts[0] || ''), mi = m ? digits(m[2]) : 0, used = 1;
        if (h == null || (!m && h > 23)) return null;
        if (!m && ts.length > 1 && !/^(a|an|half)$/.test(ts[1])) { var v = num(ts[1]); if (v != null && v < 60) { mi = v; used = 2; } }
        if (/^(am|pm)$/.test(ts[used] || '')) { if (h === 0 || h > 12) return null; h = h % 12 + (ts[used] === 'pm' ? 12 : 0); used++; }
        return h < 24 && mi < 60 && used === ts.length ? [h, mi] : null;
      }
      function plain(ts) { return ts.filter(function (t) { return !/^(the|please|right|oclock)$/.test(t); }); }
      function pad(n, w) { return ('000' + n).slice(-w); }
      function stamp(y, mo, d, h, mi) { return pad(y, 4) + '-' + pad(mo, 2) + '-' + pad(d, 2) + ' ' + pad(h, 2) + ':' + pad(mi, 2); }
      function dated(ts) {   // a full date's `YYYY-MM-DD HH:MM`, 09:00 with no clock
        var d = /^(\p{Nd}{4})-(0[1-9]|1[0-2])-(0[1-9]|[12]\p{Nd}|3[01])$/u.exec(ts[0] || ''), hm = ts.length === 1 ? [9, 0] : clock(ts.slice(1)); if (!d || !hm) return '';
        var y = digits(d[1]), day = digits(d[3]);
        return y && day <= new Date(Date.UTC(2000 + y % 400, +d[2], 0)).getUTCDate() ? stamp(y, +d[2], day, hm[0], hm[1]) : '';
      }
      function past(at) { var n = new Date(); return !!at && at < stamp(n.getFullYear(), n.getMonth() + 1, n.getDate(), n.getHours(), n.getMinutes()); }
      function minutes(ts, bare) {
        if (ts[0] === 'half') return /^(half( an?)? (hr|hrs|hour|hours))$/.test(ts.join(' '));
        var n = num(ts[0] || ''); if (!n) return false;
        if (ts.length === 1) return bare && !/^an?$/.test(ts[0]);
        return ts.length === 2 && (/^(min|mins|minute|minutes)$/.test(ts[1]) ? n < 4e9 : /^(hr|hrs|hour|hours)$/.test(ts[1]) && n < 6e7);
      }
      function when(ts) {
        ts = plain(ts);
        if (ts.length === 1 && /^(now|immediately|today)$/.test(ts[0])) return 'now';
        if (ts.length > 1 && /^(at|after|on)$/.test(ts[0]) && ts[1] === 'reset') ts = ts.slice(1);
        if (ts[0] === 'reset') return ts.length === 1 || (ts.length > 2 && /^(plus|and)$/.test(ts[1]) && minutes(ts.slice(2), true)) ? 'reset' : null;
        if (ts[0] === 'in') return minutes(ts.slice(1), false) ? 'time' : null;
        if (ts.length === 1 && ts[0] === 'tonight') return 'time';
        if (ts[0] === 'tomorrow') {
          var r = ts.slice(1).filter(function (t) { return t !== 'at'; });
          return !r.length || (r.length === 1 && /^(morning|noon|afternoon|evening|night)$/.test(r[0])) || clock(r) ? 'time' : null;
        }
        return dated(ts) || (ts[0] === 'at' && clock(ts.slice(1))) ? 'time' : null;
      }
      function clauses(t) {
        var out = [], pos = 0, m, re = /[.,!?;:\u2014\u2013\r\n]/g;
        while ((m = re.exec(t))) {
          var i = m.index, dot = /^[ap]\.m$/i.test(t.slice(i - 1, i + 2)) && !/\p{L}/u.test(t.charAt(i - 2)) && !/\p{L}/u.test(t.charAt(i + 2));
          if (m[0] === ':' ? /\p{Nd}$/u.test(t.slice(Math.max(0, i - 2), i)) && /^\p{Nd}/u.test(t.slice(i + 1, i + 3)) : dot) continue;
          if (t.slice(pos, i).replace(EDGE, '')) out.push([pos, i]);
          pos = i + 1;
        }
        if (t.slice(pos).replace(EDGE, '')) out.push([pos, t.length]);
        return out;
      }
      function hard(t, c, a, b) { for (var k = a; k < b; k++) if (/[.!?;:\u2014\u2013\r\n]/.test(t.slice(c[k][1], c[k + 1][0]))) return true; return false; }
      function said(s) { return s.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, '').replace(/\s+/g, ' '); }
      function hit(strength, w, ts, s) { return { strength: strength, when: w, said: said(s) || ts.join(' '), at: w === 'time' ? dated(plain(ts)) : '' }; }
      function read(text, tpl) {
        var parts = String(tpl || '').split('{when}'), h = parts.length === 2 && !parts[1].trim() ? toks(parts[0]) : [], t = String(text).trim().replace(EDGE, ''), c = clauses(t), n = c.length, late = null;
        if (!h.length || !n) return null;
        var lead = new RegExp('^[^\\p{L}\\p{N}]*' + h.join('[^\\p{L}\\p{N}]+'), 'iu');
        for (var p = 0; p < 2; p++) for (var j = 1; j < 4; j++) {   // at the end by 1, 2, 3 clauses, then at the start by 3, 2, 1
          var span = p ? 4 - j : j; if (span > n || (!p && n > 1 && span === n)) continue;
          var own = p ? t.slice(c[0][0], c[span - 1][1]) : t.slice(c[n - span][0], c[n - 1][1]), tk = toks(own), tail = tk.slice(h.length);
          if (tk.slice(0, h.length).join(' ') !== h.join(' ') || !tail.length || tail.length > MOST) continue;
          var w = when(tail); if (w) return hit('clause', w, tail, own.replace(lead, ''));
          if (!p && !late && (span === 1 || !hard(t, c, n - span, n - 1))) late = hit('clause', 'unparsed', tail, own.replace(lead, ''));
        }
        if (late) return late;
        var last = t.slice(c[n - 1][0], c[n - 1][1]), re = new RegExp('(^|[^\\p{L}\\p{N}_-])' + h.join('[^\\p{L}\\p{N}_]+') + '(?![\\p{L}\\p{N}_-])', 'giu'), m, end = null;
        while ((m = re.exec(last))) if (m.index + m[1].length > 0) end = [m.index + m[1].length, re.lastIndex];
        if (!end) return null;
        var after = toks(last.slice(end[1])), before = toks(last.slice(0, end[0])), w2 = after.length && after.length <= MOST ? when(after) : null;
        return w2 && !(before.length && DET.test(before[before.length - 1])) ? hit('trailing', w2, after, last.slice(end[1])) : null;
      }
      return { read: read, past: past };
    })();
    function load() {
      var raw = seen = on.get('idea-draft', '');
      try { var d = JSON.parse(raw); if (d && typeof d.text === 'string') return d; } catch (e) {}
      return { text: raw };   // plain text, as the replaced build of S18 stored it
    }
    // a page whose write failed goes on from memory; once the store has room it never writes over words another tab stored
    function theirs() { try { var raw = on.stored('idea-draft') || '', d = JSON.parse(raw); return !!(raw !== seen && d && (d.text || d.audio) && d.id !== (draft.id || 0)); } catch (e) { return false; } }
    function save() { if (loose && theirs()) return; var raw = JSON.stringify(draft); loose = !on.put('idea-draft', raw); if (!loose) seen = raw; }
    function state(r) { return r && (r.state || r.status) || 'sent'; }
    function why(r) { return r && (r.why || r.detail) || ''; }
    function uncertain(r) { return /may be filed/i.test(why(r)); }
    function filed(r) { return r && !r.transport && /^(queued|yours|kept)$/.test(state(r)) && !uncertain(r); }
    function refused(r) { return r && !r.transport && state(r) === 'refused'; }
    function rank(r) { return r && r.publisher_pending ? 1 : filed(r) ? 4 : uncertain(r) ? 3 : refused(r) ? 2 : 0; }
    function retry(r) { return r && !r.transport && !r.publisher_pending && state(r) === 'retry'; }
    function newer(v, x) {
      // A peer's claimed receipt is provisional: a proved-unfiled retry replaces it, whatever the peer's clock.
      if (x && x.publisher_pending && retry(v)) return true;
      if (v && v.publisher_pending && retry(x)) return false;
      return rank(v) > rank(x) || (rank(v) === rank(x) && (on.ts(v.at) || 0) >= (on.ts(x.at) || 0));
    }
    function locked() { return !!draft.id && !filed(draft.receipt) && !refused(draft.receipt); }
    function held() { return !!clip && clip.id === draft.id; }
    function lost() { return !!draft.audio && locked() && !held(); }   // its sound is in another page, or went with a reload
    function resend() { return locked() && !uncertain(draft.receipt) && !lost(); }   // the writer never repeats a drop that may be filed
    function mic() { return !!V && on.local() && V.can(); }
    function busy() { return !!voice || (!!clip && !draft.text.trim()); }   // the idea is the sound: no words beside it
    function mmss(s) { s = Math.floor(s); return Math.floor(s / 60) + ':' + ('0' + s % 60).slice(-2); }
    function asked() { return locked() && warned === draft.id; }   // the warning belongs to the idea it was given for
    function status() {
      var r = draft.receipt;
      if (filed(r)) return [state(r), 'ok'];
      if (refused(r)) return ['refused', 'bad'];
      if (uncertain(r) || (r && r.transport) || lost()) return ['not confirmed', 'wait'];
      if (/^(retry|not drained)$/.test(state(r))) return ['not filed yet', 'wait'];
      if (Date.now() - Math.max(draft.at * 1000, r && on.ts(r.at) || 0) >= 600000) return ['not confirmed', 'wait'];
      return ['sent', 'run'];
    }
    function course(r) { return r && /^https?:\/\//.test(r.course || '') ? r.course : ''; }
    function receiptHTML() {
      if (!draft.id) return '';
      var s = status(), r = draft.receipt, u = course(r);
      return '<span class="st ' + s[1] + '">' + esc(s[0]) + '</span><span>' + esc(lost() && !uncertain(r) ? 'This page does not hold the recording it was sent from: look in Sparks before saying it again.' : why(r) || 'Waiting for the board\'s writer.') + '</span>' +
        (u ? '<a href="' + esc(u) + '" target="_blank" rel="noopener">Course ↗</a>' : '');
    }
    function say(wait, word, url) { if (wait) setTimeout(function () { on.toast(word, url); }, wait); else on.toast(word, url); return wait + 2700; }   // when the next toast may come
    function strayed(wait) {   // another tab moved the draft on while this clip's send was out: its own answer still settles it, said once
      var r = clip && clip.id && on.receipts()[clip.id], sig = r && JSON.stringify(r), heard = r && clip.told === sig;
      if (!r) return wait;
      clip.told = sig;
      if (held()) return wait;   // the draft's own answer is settle's to say
      if (uncertain(r)) { clip = null; return say(wait, 'The recording may be in Sparks: look there before saying it again', course(r)); }
      if (filed(r)) clip = null;
      else if (heard || !(refused(r) || r.transport)) return wait;
      return say(wait, 'Recording ' + (r.transport ? 'not confirmed' : state(r)) + (why(r) ? ': ' + why(r) : ''), course(r));
    }
    function settle(told) {   // told: this pass already said something, which the idea's toast waits for and never replaces
      var wait = strayed(told ? 2700 : 0), r = draft.id && on.receipts()[draft.id], again = tried && r && r.transport;   // the same failure twice is said twice
      if (r && (!draft.receipt || newer(r, draft.receipt)) && (again || JSON.stringify(r) !== JSON.stringify(draft.receipt))) {
        var prev = draft.receipt;
        draft.receipt = r;
        if (filed(r)) { draft.text = ''; if (held()) clip = null; }
        if (filed(r) || refused(r)) delete draft.audio;
        if (state(r) !== 'sent') tried = false;
        save();
        if (state(r) !== 'sent' && (again || !prev || state(prev) !== state(r) || why(prev) !== why(r) || !!prev.transport !== !!r.transport)) {
          say(wait, 'Idea ' + status()[0] + (why(r) ? ': ' + why(r) : ''), course(r));
        }
      }
    }
    function wordTpl() { return on.S().idea && typeof on.S().idea.word === 'string' ? on.S().idea.word : ''; }
    function wordNow() { var w = wordTpl().replace('{when}', 'now'); return w.charAt(0).toUpperCase() + w.slice(1); }
    function ideaLine(text) {
      var tpl = wordTpl(), w = WORDS.read(text, tpl), flag = '<span class="flagmark">' + on.art('flag', 14) + '</span>', end = ' Nothing starts from here: the idea comes back as a proposal.';
      if (!tpl) return on.S().idea ? ['', flag + '<span>The start word did not read here, so its button is away. File it works as ever.</span>'] : ['', ''];
      if (!w) return ['', flag + '<span>Start word: <b>“' + esc(tpl.replace('{when}', 'now')) + '”</b>. End with it as its own sentence, or press <b>' + esc(wordNow()) + '</b>, to ask for a start with the idea.' + end + '</span>'];
      if (w.when === 'unparsed') return ['soft', flag + '<span><b>Start word heard, but not its time: “' + esc(w.said) + '”.</b> The idea is filed and asks for no start.</span>'];
      if (WORDS.past(w.at)) return ['soft', flag + '<span><b>Start word heard, but its time has passed: ' + esc(w.said) + '.</b> The idea is filed and asks for no start.</span>'];
      if (w.strength === 'trailing') return ['soft', flag + '<span><b>Start word heard at the end, with no pause before it: ' + esc(w.said) + '.</b> It only asks.' + end + '</span>'];
      return ['heard', flag + '<span><b>Start word heard: ' + esc(w.said) + '.</b> The idea is filed with that request.' + end + '</span>'];
    }
    function sync() {
      var ta = $('#idea-text'); if (!ta) return;
      if (ta.value !== draft.text) ta.value = draft.text;
      ta.readOnly = locked() || busy();
      var n = Array.from(draft.text.trim()).length, count = $('#idea-count'), word = $('#idea-word');
      count.textContent = n > 3600 ? n + ' of 4000 characters' : ''; count.className = n > 4000 ? 'over' : '';
      word.hidden = locked() || busy() || !wordTpl(); word.textContent = wordNow();
      $('#idea-file').hidden = locked() || !!voice;
      var m = $('#idea-mic');
      m.hidden = !voice && (locked() || !!clip || !mic()); m.disabled = !voice && !!draft.text.trim() || !!(voice && voice.reading);
      m.textContent = voice ? voice.at || voice.reading ? 'Stop' : 'Cancel' : 'Record';
      m.title = voice ? '' : m.disabled ? 'File or clear the typed words first' : 'Say it: up to ' + mmss(V ? V.MAX : 0);
      $('#idea-drop').hidden = locked() || !clip;
      heard();
      $('#idea-again').hidden = !resend(); $('#idea-new').hidden = !locked();
      $('#idea-new').textContent = asked() ? 'Start a new idea anyway' : 'Start a new idea';
      $('#idea-receipt').innerHTML = receiptHTML();
      $('#idea-store').textContent = loose ? 'This browser cannot store the draft: keep this page open or copy the words before leaving.' : '';
      $('#idea-warning').textContent = asked() ? 'The last idea may be in Sparks. Starting a new idea clears ' + (draft.audio ? 'its recording.' : 'these words.') : '';
      var line = ideaLine(draft.text), hint = $('#word-line');
      hint.className = 'word-line ' + line[0]; hint.innerHTML = line[1]; hint.hidden = locked() || busy() || !line[1];   // no page reads a recording; once sent, the envelope and its receipt say what was asked
    }
    function heard() {   // the recording's one line, on its own clock while the sound is taken
      var el = $('#idea-rec'); if (!el) return;
      el.className = voice && voice.at ? 'on' : '';
      el.textContent = voice ? voice.reading ? 'Reading the recording…' : voice.at ? 'Recording ' + mmss((Date.now() - voice.at) / 1000) + ' of ' + mmss(V.MAX) : 'Waiting for the microphone…'
        : clip ? 'Recording, ' + mmss(clip.secs) + (draft.text.trim() ? ': it waits for these words to be filed.' : locked() ? '.' : '. File it sends the sound to Sparks on this machine, where whisper writes its words.') : micWhy;
    }
    function record() {
      if (voice) { hush(); return; }
      if (locked() || clip || draft.text.trim() || !mic()) return;
      if (draft.id || draft.text) { draft = { text: '' }; save(); }   // the last idea's receipt says nothing of this one, and a blank line is no words
      var v = voice = { at: 0, reading: false }, clock = 0;
      function over() { clearInterval(clock); if (voice === v) voice = null; }
      micWhy = '';
      v.h = V.start({
        on: function () { v.at = Date.now(); clock = setInterval(function () { if (!$('#sheet.on #idea-text')) hush(); heard(); }, 500); sync(); },
        done: function (blob, secs) { over(); clip = { blob: blob, secs: secs, at: Math.floor(Date.now() / 1000) }; sync(); },
        fail: function (w) { over(); micWhy = w; sync(); }
      });
      sync();
    }
    function hush() {   // the button, or the composer closed: what was said is kept, and the microphone given back
      if (!voice || voice.reading) return;
      voice.h.stop();
      if (voice.at) { voice.at = 0; voice.reading = true; } else voice = null;
      sync();
    }
    function sheet() {
      settle(); save();
      $('#sheet').innerHTML = '<div class="idea-c"><button type="button" class="iconbtn x" data-act="close" title="Close  esc">✕</button><h2>New idea</h2>' +
        '<p class="sub">Type it' + (mic() ? ' or say it' : '') + '. It lands in Sparks as a note, and comes back with what it would take.</p>' +
        '<textarea id="idea-text" rows="5" title="Your idea" placeholder="Add CSV export to the reports view."></textarea>' +
        '<div id="word-line" class="word-line"></div><p id="idea-store"></p><div id="idea-receipt"></div><p id="idea-warning"></p>' +
        '<p id="idea-rec"></p>' +
        '<div class="acts"><button type="button" class="btn" id="idea-mic" data-act="idea-mic"></button><button type="button" class="btn" id="idea-drop" data-act="idea-drop">Discard recording</button><span id="idea-count"></span><span class="sp"></span><button type="button" class="btn" id="idea-file" data-act="idea-file">File it <span class="k">⌘↩</span></button>' +
        '<button type="button" class="btn primary" id="idea-word" data-act="idea-start"></button>' +
        '<button type="button" class="btn" id="idea-again" data-act="idea-again">Send again</button><button type="button" class="btn" id="idea-new" data-act="idea-new">Start a new idea</button></div></div>';
      on.openSheet(); sync(); $('#idea-text').focus();
    }
    function input() {
      if (locked() || busy()) { sync(); return; }
      micWhy = ''; draft = { text: $('#idea-text').value }; save(); sync();
    }
    function send() {
      tried = true;
      if (draft.audio) { on.upload(draft.id, clip.blob, clip.at); return; }
      B.act('idea', 'idea:' + draft.id, { id: draft.id, text: draft.text, start: draft.start, at: draft.at });
    }
    function file(start) {
      if (locked()) return;
      if (voice) { on.toast('Stop the recording first'); return; }
      if (clip && !draft.text.trim()) {   // no start of its own: a start word is in the sound, and a spoken one waits
        if (!clip.id || refused(on.receipts()[clip.id])) clip.id = on.uuid();   // one still out keeps its id: the server drops an id once
        draft = { text: '', audio: clip.secs, id: clip.id, start: '', at: Math.floor(Date.now() / 1000) };
        save(); sync(); send(); return;
      }
      var text = draft.text.trim(), n = Array.from(text).length;
      if (!text || n > 4000) { on.toast(text ? 'Too long: ' + n + ' characters, the most is 4000' : 'Type the idea first'); $('#idea-text').focus(); return; }
      draft = { text: text, id: on.uuid(), start: start || '', at: Math.floor(Date.now() / 1000) };
      save(); sync(); send();   // no optimistic toast: a synchronous transport refusal may follow
    }
    function act(a) {
      if (a === 'idea') { sheet(); return; }
      if (a === 'idea-mic') { record(); return; }
      if (a === 'idea-drop' && clip && !locked()) {
        if (clip.id && !refused(on.receipts()[clip.id])) on.toast('That recording was sent already: it may be in Sparks');
        clip = null; if (!draft.text.trim()) { draft = { text: '' }; save(); } on.render(); $('#idea-text').focus(); return;
      }
      if (a === 'idea-file' || a === 'idea-start') { file(a === 'idea-start' ? 'now' : ''); return; }
      if (a === 'idea-again' && resend()) { send(); return; }
      if (a === 'idea-new' && locked()) {
        if (asked()) { if (held()) clip = null; draft = { text: '' }; save(); on.render(); $('#idea-text').focus(); }
        else warned = draft.id;
        sync();
      }
    }
    function rows() {
      if (!draft.id || filed(draft.receipt) || (refused(draft.receipt) && !draft.text && !held())) return '';   // a refused recording whose sound is gone leaves nothing to do
      var s = status();
      return '<button type="button" class="idea-row" data-k="idea-pending" data-act="idea"><span class="st ' + s[1] + '">' + esc(s[0]) + '</span><span>Your idea · open composer</span></button>';
    }
    function icon() { return '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.4 1.1 2.2h5c0-.8.4-1.6 1.1-2.2A6 6 0 0 0 12 3z"/></svg>'; }
    if (window.addEventListener) window.addEventListener('beforeunload', function (e) { if (voice || clip) e.preventDefault(); });   // the sound is in this page alone
    return { icon: icon, rows: rows, settle: settle, sync: sync, input: input, act: act, newer: newer, close: hush,
      reload: function () { if (!loose) draft = load(); } };
  };
})();
