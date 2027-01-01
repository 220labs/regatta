/* The composer's recorder (idea-entry S9): the microphone to a 16 kHz, 16-bit mono WAV, made in this page. Nothing here
   sends anything; no browser speech API is used, as it hands the sound to its vendor. */
(function () {
  'use strict';
  var RATE = 16000, MAX = 300;   // seconds; the server's cap (idea_capture.IDEA_AUDIO_MAX) holds five minutes of this
  function can() {   // a frame its page gave no microphone to says so before the button is drawn, where the browser tells
    var fp = document.permissionsPolicy || document.featurePolicy;
    try { if (fp && fp.allowsFeature && !fp.allowsFeature('microphone')) return false; } catch (e) { /* not told: the press finds out */ }
    return !!(window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder && window.OfflineAudioContext);
  }
  function wav(chans, rate) {   // the channels averaged, each sample held inside 16 bits
    var n = Math.min(chans[0].length, MAX * rate), v = new DataView(new ArrayBuffer(44 + n * 2)), peak = 0;
    function word(at, s) { for (var i = 0; i < s.length; i++) v.setUint8(at + i, s.charCodeAt(i)); }
    word(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); word(8, 'WAVEfmt '); v.setUint32(16, 16, true);
    v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true);
    v.setUint16(32, 2, true); v.setUint16(34, 16, true); word(36, 'data'); v.setUint32(40, n * 2, true);
    for (var i = 0; i < n; i++) {
      var s = 0;
      for (var c = 0; c < chans.length; c++) s += chans[c][i];
      s = Math.round(Math.max(-1, Math.min(1, s / chans.length)) * 32767); peak = Math.max(peak, Math.abs(s));   // as written: a codec leaves silence near zero, not at it
      v.setInt16(44 + i * 2, s, true);
    }
    return { buffer: v.buffer, secs: n / rate, peak: peak };
  }
  function read(blob) {   // decodeAudioData answers at its context's rate, so the browser's own resampler does the work
    return blob.arrayBuffer().then(function (b) { return new OfflineAudioContext(1, 1, RATE).decodeAudioData(b); }).then(function (a) {
      var chans = []; for (var c = 0; c < a.numberOfChannels; c++) chans.push(a.getChannelData(c));
      return wav(chans, a.sampleRate);
    });
  }
  function refusal(e) {
    var n = e && e.name || '';
    if (n === 'NotAllowedError' || n === 'SecurityError') return 'This page may not use the microphone: allow it in the browser, or type the idea.';
    if (n === 'NotFoundError') return 'No microphone was found: type the idea.';
    return 'The microphone did not open (' + (n || 'no reason given') + '): type the idea.';
  }
  /* cb.on() once sound is being taken, then exactly one of cb.done(blob, secs) and cb.fail(words); nothing after a stop
     that came before cb.on(), which only gives the microphone back */
  function start(cb) {
    var rec = null, stream = null, parts = [], off = false, ended = false, broke = false, timer = 0, BROKE = 'The recorder failed: record again, or type the idea.';
    function release() { clearTimeout(timer); if (stream) stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; }
    function end(f, a, b) { release(); if (!ended) { ended = true; f(a, b); } }
    function stop() { off = true; if (rec && rec.state !== 'inactive') rec.stop(); }
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (s) {
      stream = s;
      if (off) { release(); return; }
      rec = new MediaRecorder(s);
      rec.ondataavailable = function (e) { if (e.data && e.data.size) parts.push(e.data); };
      rec.onerror = function () {   // what was said before it still comes, then a stop: the three seconds are for a browser that sends neither
        broke = true; clearTimeout(timer); timer = setTimeout(function () { end(cb.fail, BROKE); }, 3000);
      };
      rec.onstop = function () {   // the button, the limit, or the microphone unplugged
        release();
        read(new Blob(parts, { type: rec.mimeType })).then(function (w) {
          if (w.secs < 0.3) end(cb.fail, broke ? BROKE : 'Nothing was recorded: record again, or type the idea.');
          else if (!w.peak) end(cb.fail, 'The microphone gave only silence: check that this browser may use it in the system settings.');
          else end(cb.done, new Blob([w.buffer], { type: 'audio/wav' }), w.secs);
        }, function () { end(cb.fail, broke ? BROKE : 'The recording did not read: record again, or type the idea.'); });
      };
      rec.start(); timer = setTimeout(stop, MAX * 1000); cb.on();
    }).catch(function (e) { if (off && !rec) release(); else end(cb.fail, refusal(e)); });
    return { stop: stop };
  }
  window.IDEA_VOICE = { MAX: MAX, can: can, wav: wav, start: start };
})();
