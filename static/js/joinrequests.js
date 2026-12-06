/* Short messages on a game screen (loaded on every game page by
 * gamebase.html):
 *   - what a joined player just did on their phone: a pop-up for 3 seconds, on
 *     the host's screen and on the other phones (window.AvirtaNotice);
 *   - on the host's screen, people asking to join as a new player: a card with
 *     Admit and Reject. A page that is not the host's stops asking after the
 *     first answer. */
(function () {
  'use strict';
  var URL = '/api/join_requests';
  var NOTICE_MS = 3000;
  var SEEN_KEY = 'avirta-notice-seen';
  var box = null;                 // the join requests, in the centre of the screen
  var list = null;
  var shown = '';
  var timer = null;

  /* English and Arabic by the game's one rule (static/js/bitext.js). */
  function label(en, ar) { return window.AvirtaBi.node(en + ' | ' + ar); }

  function holder() {
    if (box) return box;
    box = document.createElement('div');
    box.className = 'join-requests';
    list = document.createElement('div');
    list.className = 'join-request-list';
    list.setAttribute('role', 'region');
    list.setAttribute('aria-label', 'Join requests');
    list.setAttribute('aria-live', 'polite');
    list.hidden = true;
    box.appendChild(list);
    document.body.appendChild(box);
    return box;
  }

  /* ---- pop-ups: "Sara picked a question" ---------------------------------- */
  /* text: "English | Arabic", {en, value, ar} (a name in the middle), or plain. */
  function say(text, ms) {
    window.AvirtaToast(text, ms || NOTICE_MS);          // the bottom pop-up (script.js)
    if (window.AvirtaSFX) window.AvirtaSFX.play('popup');
  }
  /* A notice from the server ({seq, text}) shows once. The move that caused it
     often changes the host's page too: the new page then shows it for the time
     it has left. */
  function show(notice) {
    if (!notice) return;
    var key = notice.seq + ':' + JSON.stringify(notice.text);
    if (show.last === key) return;            // already up on this page
    show.last = key;
    var left = NOTICE_MS;
    try {
      var seen = JSON.parse(sessionStorage.getItem(SEEN_KEY) || 'null');
      if (seen && seen.key === key) left = NOTICE_MS - (Date.now() - seen.at);
      else sessionStorage.setItem(SEEN_KEY, JSON.stringify({ key: key, at: Date.now() }));
    } catch (e) { /* no storage: show it in full */ }
    if (left > 300) say(notice.text, left);
  }
  window.AvirtaNotice = { say: say, show: show };

  /* ---- join requests, on the host's screen -------------------------------- */
  function answer(id, verdict) {
    fetch(URL + '/' + encodeURIComponent(id), { method: 'POST', body: new URLSearchParams({ answer: verdict }), headers: { Accept: 'application/json' } })
      .then(function (response) { return response.json(); })
      .then(function (data) {
        if (data.message && window.showModal) window.showModal(data.message);
        if (data.requests) draw(data.requests);
      })
      .catch(function () { /* the next poll shows it again */ });
  }

  function draw(requests) {
    var key = JSON.stringify(requests);
    if (key === shown) return;
    var grew = requests.length > (shown ? JSON.parse(shown).length : 0);
    shown = key;
    holder();
    while (list.firstChild) list.removeChild(list.firstChild);
    requests.forEach(function (item) {
      var card = document.createElement('div');
      card.className = 'join-request';
      var text = document.createElement('p');
      text.appendChild(window.AvirtaBi.node({ en: 'wants to join', value: item.name, ar: 'يريد الانضمام', ar_first: true }));
      var admit = document.createElement('button');
      admit.type = 'button';
      admit.className = 'success-button';
      admit.appendChild(label('Admit', 'قبول'));
      admit.addEventListener('click', function () { answer(item.id, 'admit'); });
      var reject = document.createElement('button');
      reject.type = 'button';
      reject.className = 'delete-button';
      reject.appendChild(label('Reject', 'رفض'));
      reject.addEventListener('click', function () { answer(item.id, 'reject'); });
      card.appendChild(text);
      card.appendChild(admit);
      card.appendChild(reject);
      list.appendChild(card);
    });
    list.hidden = !requests.length;
    if (grew && window.AvirtaSFX) window.AvirtaSFX.play('join');
  }

  function poll() {
    fetch(URL, { headers: { Accept: 'application/json' }, cache: 'no-store' })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (data) {
        if (!data) return;
        if (!data.host) { clearInterval(timer); return; }
        draw(data.requests);
        show(data.notice);
      })
      .catch(function () { /* try again on the next tick */ });
  }

  document.addEventListener('DOMContentLoaded', function () {
    if (document.getElementById('player-page')) return;      // a player's phone never hosts
    poll();
    timer = setInterval(poll, 1000);
  });
})();
