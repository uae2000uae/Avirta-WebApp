/* Avirta sound effects and short melodies, synthesised with the Web Audio
 * API (no audio files). On by default, quiet, and remembered when muted
 * (localStorage "avirta-sound" = "off").
 *
 *   AvirtaSFX.play(name)
 *     UI:       tick, pick, popup
 *     timer:    timerLow (each second), timerTick (last 5), timerEnd (melody)
 *     answers:  reveal, correct, wrong, noAnswer, points
 *     turns:    start, turn, roundStart (melody), join
 *     games:    claim (Hive cell), powerUp (Double Points), bonus,
 *               lifeLost, eliminated (melody)
 *     endings:  complete (melody), gameOver (melody, no winner), win (melody)
 *   AvirtaSFX.setMuted(bool) / AvirtaSFX.isMuted()
 *
 * The instruments (bell, mallet, pluck, piano, strings, pad, bass, glock)
 * are small oscillator recipes; every sound runs through a soft room echo
 * and a compressor so the levels stay even.
 *
 * Browsers only allow audio after a user gesture, so the context is created
 * lazily and resumed on the first pointer/key press. Sounds requested while
 * audio is still locked are dropped (never queued), so nothing plays late.
 */
(function () {
  'use strict';
  if (window.AvirtaSFX) return;

  var KEY = 'avirta-sound';
  var MASTER = 0.22;                 // overall volume: deliberately low
  var ctx = null, master = null, wet = null, noiseBuf = null;
  var muted = false;
  try { muted = localStorage.getItem(KEY) === 'off'; } catch (e) {}

  function context() {
    if (ctx) return ctx;
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    try {
      ctx = new AC();
      var comp = ctx.createDynamicsCompressor();
      comp.threshold.value = -14; comp.ratio.value = 4;
      master = ctx.createGain();
      master.gain.value = MASTER;
      master.connect(comp); comp.connect(ctx.destination);
      // A short generated room (decaying noise) for the echo.
      var len = Math.floor(ctx.sampleRate * 1.8), ir = ctx.createBuffer(2, len, ctx.sampleRate);
      for (var ch = 0; ch < 2; ch++) {
        var d = ir.getChannelData(ch);
        for (var i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 3.2);
      }
      var verb = ctx.createConvolver(); verb.buffer = ir;
      wet = ctx.createGain(); wet.gain.value = 0.22;
      wet.connect(verb); verb.connect(master);
      noiseBuf = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
      var nd = noiseBuf.getChannelData(0);
      for (var j = 0; j < nd.length; j++) nd[j] = Math.random() * 2 - 1;
    } catch (e) { ctx = null; }
    return ctx;
  }

  function unlock() {
    var c = context();
    if (c && c.state === 'suspended') c.resume().catch(function () {});
  }
  ['pointerdown', 'keydown', 'touchstart'].forEach(function (type) {
    window.addEventListener(type, unlock, { capture: true, passive: true });
  });

  // -- building blocks -------------------------------------------------------
  var NOTE = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
  /** 'C5', 'F#4', 'Eb4' -> Hz. */
  function hz(name) {
    var i = 1, acc = 0;
    if (name[1] === '#') { acc = 1; i = 2; } else if (name[1] === 'b') { acc = -1; i = 2; }
    var midi = NOTE[name[0]] + acc + (parseInt(name.slice(i), 10) + 1) * 12;
    return 440 * Math.pow(2, (midi - 69) / 12);
  }

  /** An output with its share of room echo (0..1) and an optional pan (-1..1). */
  function out(rev, pan) {
    var g = ctx.createGain(), dest = master;
    if (pan && ctx.createStereoPanner) {
      var p = ctx.createStereoPanner(); p.pan.value = pan; p.connect(master); dest = p;
    }
    g.connect(dest);
    if (rev) { var s = ctx.createGain(); s.gain.value = rev; g.connect(s); s.connect(wet); }
    return g;
  }

  function lowpass(freq, dest, q) {
    var f = ctx.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = freq;
    if (q) f.Q.value = q;
    f.connect(dest); return f;
  }

  /** One oscillator with an attack, an optional hold (rel) and an exponential release. */
  function osc(freq, t, dur, gain, type, dest, attack, detune, rel, vibrato) {
    var o = ctx.createOscillator(), g = ctx.createGain();
    o.type = type; o.frequency.setValueAtTime(freq, t);
    if (detune) o.detune.value = detune;
    if (vibrato) {
      var lfo = ctx.createOscillator(), lg = ctx.createGain();
      lfo.frequency.value = 5.5; lg.gain.value = freq * 0.006;
      lfo.connect(lg); lg.connect(o.frequency); lfo.start(t); lfo.stop(t + dur + 0.1);
    }
    var a = attack || 0.006;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(gain, t + a);
    if (rel) g.gain.setValueAtTime(gain, t + Math.max(a, dur - rel));
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g); g.connect(dest);
    o.start(t); o.stop(t + dur + 0.05);
  }

  /** Filtered noise: a whoosh (from -> to) or a short burst (to omitted). */
  function noise(at, dur, from, to, gain, type) {
    var t = ctx.currentTime + at, s = ctx.createBufferSource();
    s.buffer = noiseBuf;
    var f = ctx.createBiquadFilter(); f.type = type || 'bandpass'; f.Q.value = 1.2;
    f.frequency.setValueAtTime(from, t);
    if (to) f.frequency.exponentialRampToValueAtTime(to, t + dur);
    var g = ctx.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(gain, t + (to ? dur * 0.4 : 0.003));
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    s.connect(f); f.connect(g); g.connect(out(0.4));
    s.start(t); s.stop(t + dur + 0.02);
  }

  // -- instruments: (freq, seconds from now, duration, gain, echo) -----------
  var INST = {
    bell: function (f, t, dur, g, d) {
      osc(f, t, dur, g, 'sine', d, 0.004);
      osc(f, t, dur * 0.9, g * 0.35, 'sine', d, 0.004, 6);
      osc(f * 2, t, dur * 0.45, g * 0.22, 'sine', d, 0.003);
      osc(f * 3.01, t, dur * 0.2, g * 0.08, 'sine', d, 0.002);
    },
    chime: function (f, t, dur, g, d) {          // the original Avirta bell
      osc(f, t, dur, g, 'sine', d, 0.008);
      osc(f * 2.01, t, dur * 0.6, g * 0.18, 'sine', d, 0.008);
      osc(f, t, dur, g * 0.3, 'sine', d, 0.008, 6);
    },
    mallet: function (f, t, dur, g, d) {
      osc(f, t, dur, g, 'sine', d, 0.003);
      osc(f * 3.99, t, Math.min(0.06, dur), g * 0.25, 'sine', d, 0.001);
      osc(f * 10, t, 0.015, g * 0.05, 'triangle', d, 0.001);
    },
    pluck: function (f, t, dur, g, d) {
      var l = ctx.createBiquadFilter(); l.type = 'lowpass';
      l.frequency.setValueAtTime(f * 6, t); l.frequency.exponentialRampToValueAtTime(f * 1.2, t + dur);
      l.connect(d);
      osc(f, t, dur, g, 'triangle', l, 0.004);
      osc(f, t, dur, g * 0.5, 'sawtooth', l, 0.004, -5);
    },
    piano: function (f, t, dur, g, d) {
      osc(f, t, dur + 0.4, g, 'triangle', d, 0.003);
      osc(f * 2, t, dur * 0.5, g * 0.3, 'sine', d, 0.003);
      osc(f * 3, t, 0.15, g * 0.1, 'sine', d, 0.002);
    },
    strings: function (f, t, dur, g, d) {
      var l = lowpass(f * 4, d);
      [-9, -3, 4, 10].forEach(function (dt) { osc(f, t, dur, g * 0.3, 'sawtooth', l, 0.18, dt, 0.25, true); });
    },
    pad: function (f, t, dur, g, d) {
      var l = lowpass(f * 3, d), a = Math.min(0.25, dur * 0.3);
      osc(f, t, dur, g, 'triangle', l, a, -7);
      osc(f, t, dur, g, 'triangle', l, a, 7);
    },
    bass: function (f, t, dur, g, d) {
      osc(f, t, dur, g, 'sine', d, 0.01);
      osc(f * 2, t, dur * 0.5, g * 0.2, 'triangle', d, 0.01);
    },
    bassLow: function (f, t, dur, g, d) {        // a rounder bass for the band
      var l = lowpass(f * 4, d);
      osc(f, t, dur, g, 'triangle', l, 0.008, 0, 0.05);
      osc(f, t, dur, g * 0.4, 'sawtooth', l, 0.008, 0, 0.05);
    },
    glock: function (f, t, dur, g, d) {
      osc(f, t, 0.9, g, 'sine', d, 0.002);
      osc(f * 4, t, 0.2, g * 0.25, 'sine', d, 0.001);
    }
  };
  var ECHO = { bell: 0.6, chime: 0.6, mallet: 0.4, pluck: 0.3, piano: 0.4, strings: 0.8, pad: 0.6, bass: 0.1, bassLow: 0.05, glock: 0.6 };
  var PAN = { strings: -0.3, glock: 0.4, chime: 0.15 };

  /** Play one note (or a chord: an array of names) on an instrument. */
  function v(inst, notes, at, dur, gain, echo) {
    var t = ctx.currentTime + (at || 0);
    var d = out(echo == null ? ECHO[inst] : echo, PAN[inst]);
    [].concat(notes).forEach(function (n) { INST[inst](typeof n === 'number' ? n : hz(n), t, dur, gain || 0.3, d); });
  }

  /** A melody: [[note|chord|0 for a rest, beats], ...], each note held a little. */
  function seq(inst, notes, beat, gain, start, hold) {
    var at = start || 0;
    notes.forEach(function (step) {
      if (step[0]) v(inst, step[0], at, step[1] * beat * (hold || 1.6), step[2] || gain);
      at += step[1] * beat;
    });
    return at;
  }

  /** The Avirta motif: the C-E-G-C climb (an octave starting at `octave`). */
  function climb(inst, octave, at, step, gain) {
    ['C', 'E', 'G', 'C'].forEach(function (n, i) {
      v(inst, n + (i === 3 ? octave + 1 : octave), at + i * step, i === 3 ? step * 4 : step * 2.5, gain);
    });
  }
  function sparkle(at, gain) { v('chime', 'E6', at, 0.8, gain); v('glock', 'E7', at + 0.02, 0.6, gain * 0.4); }

  // -- the sounds --------------------------------------------------------------
  var SOUNDS = {
    tick: function () { v('mallet', 'G6', 0, 0.05, 0.16, 0.2); },
    pick: function () { v('mallet', 'G5', 0, 0.08, 0.26); v('mallet', 'C6', 0.06, 0.16, 0.26); },
    popup: function () { noise(0, 0.28, 900, 3200, 0.07); },

    timerLow: function () { v('mallet', 'A4', 0, 0.12, 0.28, 0.15); },
    timerTick: function () { v('mallet', 'E6', 0, 0.09, 0.3, 0.25); v('bell', 'E6', 0, 0.18, 0.08, 0.3); },
    // Time up: a falling phrase that settles on a low A minor chord (~2 s).
    timerEnd: function () {
      seq('bell', [['A5', 1], ['E5', 1], ['C5', 1], ['A4', 3]], 0.2, 0.32);
      v('pad', ['A3', 'E4'], 0.6, 1.4, 0.09); v('bass', 'A2', 0.6, 1.3, 0.22);
    },

    // Answer revealed: a bright two-note "ta-da".
    reveal: function () { v('bell', 'G5', 0, 0.18, 0.26); v('bell', 'C6', 0.14, 0.7, 0.3); v('mallet', 'C7', 0.14, 0.08, 0.06); },
    correct: function () {
      v('bell', 'E5', 0, 0.3, 0.32); v('bell', 'B5', 0.08, 0.6, 0.34); v('bell', 'E6', 0.16, 0.7, 0.14);
      noise(0, 0.35, 2500, 7000, 0.05);
    },
    wrong: function () { v('pluck', 'Eb4', 0, 0.22, 0.3, 0.2); v('pluck', 'C4', 0.13, 0.4, 0.3, 0.2); v('bass', 'C3', 0.13, 0.4, 0.12); },
    noAnswer: function () { seq('mallet', [['G4', 1], ['F4', 1], ['D4', 2]], 0.14, 0.3); v('pad', 'D3', 0.28, 0.6, 0.08); },
    points: function () { v('bell', 'B5', 0, 0.1, 0.24); v('bell', 'E6', 0.07, 0.5, 0.26); v('mallet', 'E7', 0.07, 0.05, 0.05); },

    start: function () {
      seq('mallet', [['C5', 1], ['E5', 1], ['G5', 1], ['C6', 3]], 0.08, 0.3);
      v('bell', 'G6', 0.24, 0.6, 0.1); v('pad', ['C4', 'G4'], 0, 0.8, 0.06);
    },
    turn: function () { v('bell', 'E5', 0, 0.5, 0.26); v('bell', 'C5', 0.22, 0.8, 0.24); },
    roundStart: function () {
      seq('bell', [['C5', 1], ['G5', 1], ['F5', 1], ['E5', 1], ['G5', 4]], 0.12, 0.28);
      v('bass', 'C3', 0, 0.5, 0.18); v('bass', 'G2', 0.48, 0.9, 0.18); v('pad', 'C4', 0, 1.4, 0.06);
    },
    join: function () { v('pluck', 'C5', 0, 0.2, 0.22); v('pluck', 'G5', 0.09, 0.35, 0.22); },

    claim: function () { v('mallet', 'C4', 0, 0.25, 0.32); v('mallet', 'G4', 0, 0.25, 0.2); v('bell', 'C6', 0.03, 0.4, 0.12); },
    powerUp: function () {
      noise(0, 0.45, 300, 4000, 0.08);
      seq('mallet', [['C5', 1], ['E5', 1], ['G5', 1], ['C6', 1], ['E6', 3]], 0.055, 0.24);
    },
    lifeLost: function () { v('pluck', 'A4', 0, 0.25, 0.28); v('pluck', 'F4', 0.12, 0.25, 0.28); v('bass', 'D3', 0.24, 0.6, 0.2); },
    eliminated: function () {
      seq('pluck', [['E4', 2], ['D4', 2], ['C4', 2], ['B3', 5]], 0.14, 0.26);
      v('pad', 'A3', 0.4, 1.4, 0.08); v('bass', 'E2', 0.84, 1, 0.14);
    },

    complete: function () {
      seq('bell', [['G5', 1], ['E5', 1], ['G5', 1], ['C6', 3]], 0.12, 0.3);
      v('pad', 'C4', 0.36, 1, 0.08); v('bass', 'C3', 0.36, 0.9, 0.16);
    },
    gameOver: function () {
      seq('bell', [['E5', 2], ['C5', 1], ['D5', 1], ['B4', 2], ['G4', 4]], 0.15, 0.26);
      v('pad', 'G3', 0.6, 1.5, 0.08); v('bass', 'G2', 0.9, 1.1, 0.16);
    },
    // Win: the Avirta climb on piano over soft strings, a short answer
    // phrase, then the climb again and the old sparkle (~3 s).
    win: function () {
      climb('piano', 4, 0, 0.16, 0.22);
      seq('strings', [[['C4', 'E4', 'G4'], 6], [['A3', 'C4', 'E4'], 4], [['F3', 'A3', 'C4'], 4], [['C4', 'E4', 'G4'], 8]], 0.16, 0.08, 0, 1.05);
      [['A4', 0.9], ['C5', 1.06], ['F5', 1.4], ['E5', 1.56], ['D5', 1.72]].forEach(function (n) { v('piano', n[0], n[1], 0.3, 0.18); });
      climb('piano', 5, 2.0, 0.1, 0.18);
      seq('bassLow', [['C3', 6], ['A2', 4], ['F2', 4], ['C2', 8]], 0.16, 0.18, 0, 1.05);
      sparkle(2.4, 0.18);
    }
  };
  SOUNDS.bonus = SOUNDS.claim;       // the bonus question uses the Hive claim sound

  function play(name) {
    if (muted || !SOUNDS[name]) return;
    var c = context();
    if (!c) return;
    if (c.state === 'suspended') {
      // Allowed when the page was reached by a click (sticky activation);
      // otherwise the browser keeps it locked and we stay silent.
      var asked = Date.now();
      c.resume().then(function () {
        if (c.state === 'running' && Date.now() - asked < 400) { try { SOUNDS[name](); } catch (e) {} }
      }).catch(function () {});
      return;
    }
    try { SOUNDS[name](); } catch (e) {}
  }

  function setMuted(m) {
    muted = !!m;
    try { localStorage.setItem(KEY, muted ? 'off' : 'on'); } catch (e) {}
    if (muted) document.documentElement.setAttribute('data-sound', 'off');
    else document.documentElement.removeAttribute('data-sound');
  }

  window.AvirtaSFX = {
    play: play,
    setMuted: setMuted,
    isMuted: function () { return muted; },
    names: function () { return Object.keys(SOUNDS); },
    state: function () { return ctx ? ctx.state : 'idle'; }   // 'running' once unlocked
  };
})();
