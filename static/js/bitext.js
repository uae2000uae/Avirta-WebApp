/* English and Arabic together: the one rule every game screen follows (the
 * same rule as the bi() macros in templates/_bi.html).
 *
 *   A short title, nothing added in it      "Double points | ضعف النقاط"
 *       -> English | Arabic, on one line.
 *   A long sentence                         "Press the button to answer first | اضغط الزر..."
 *       -> English, a line break, Arabic. No "|".
 *   A short title with a name or number     {en: 'picked a question', value: 'Sara', ar: 'اختار سؤالاً', ar_first: true}
 *       -> the value in the middle, on one line, no "|". With ar_first (what a
 *          player did: pop-ups, statuses, results) Arabic is at the left and
 *          English at the right; without it (the turn line) English is at the left.
 *
 * AvirtaBi.node(text) gives the markup for any of the three; plain text (no
 * " | ") stays as it is, in its own direction.
 */
(function () {
  'use strict';
  var LONG = 24;                  // English longer than this is a sentence: two lines

  function span(className, text, attrs) {
    var el = document.createElement('span');
    el.className = className;
    if (text !== undefined && text !== null) el.textContent = text;
    Object.keys(attrs || {}).forEach(function (name) { el.setAttribute(name, attrs[name]); });
    return el;
  }
  function arabic(text) { return span('bi-ar', text, { lang: 'ar', dir: 'rtl' }); }

  function isLong(en) { return String(en).length > LONG; }

  /* The .bi markup for "English | Arabic", {en, ar, value} or plain text. */
  function node(text) {
    if (text && typeof text === 'object') {
      var withValue = span('bi bi-value' + (text.ar_first ? ' bi-ar-first' : ''));
      withValue.appendChild(span('bi-en', text.en));
      withValue.appendChild(span('bi-val', text.value, { dir: 'auto' }));
      withValue.appendChild(arabic(text.ar));
      return withValue;
    }
    var parts = String(text === undefined || text === null ? '' : text).split(' | ');
    if (parts.length < 2) {
      var plain = span('', parts[0], { dir: 'auto' });
      plain.removeAttribute('class');
      return plain;
    }
    var en = parts[0];
    var ar = parts.slice(1).join(' | ');
    if (isLong(en)) {
      var lines = span('bi bi-lines');
      lines.appendChild(span('bi-en', en));
      lines.appendChild(document.createElement('br'));
      lines.appendChild(arabic(ar));
      return lines;
    }
    var short = span('bi');
    short.appendChild(span('bi-en', en));
    short.appendChild(span('bi-sep', '|', { 'aria-hidden': 'true' }));
    short.appendChild(arabic(ar));
    return short;
  }

  /* A text for a screen reader or a title attribute. */
  function plain(text) {
    if (text && typeof text === 'object') return text.en + ' ' + text.value;
    return String(text === undefined || text === null ? '' : text).split(' | ')[0];
  }

  window.AvirtaBi = { node: node, plain: plain, isLong: isLong, LONG: LONG };
})();
