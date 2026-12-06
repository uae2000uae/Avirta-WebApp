/* The join page (templates/Player/join.html): keeps the list of free players
 * current, and moves this phone into the game the moment the host admits it. */
(function () {
  'use strict';
  var root = document.querySelector('.seat-picker');
  if (!root) return;
  var list = document.getElementById('seat-list');
  var shown = null;

  function show(id, visible) { var el = document.getElementById(id); if (el) el.hidden = !visible; }

  function draw(state) {
    if (state.go) { window.location.href = state.go; return; }
    // Every player in the game: a free one can be tapped, a taken one (the host's
    // own, or held by another phone) is grey and cannot.
    var players = JSON.stringify(state.players);
    if (players !== shown) {
      shown = players;
      // Only the player buttons are redrawn; the note at the top of the box stays.
      Array.prototype.forEach.call(list.querySelectorAll('.seat-button'), function (b) { list.removeChild(b); });
      state.players.forEach(function (player) {
        var btn = document.createElement('button');
        btn.dir = 'auto';
        btn.textContent = player.name;
        if (player.free) {
          btn.type = 'submit';
          btn.name = 'seat';
          btn.value = player.name;
          btn.className = 'button seat-button';
        } else {
          btn.type = 'button';
          btn.className = 'button secondary seat-button';
          btn.disabled = true;
          btn.setAttribute('aria-disabled', 'true');
        }
        list.insertBefore(btn, document.getElementById('seat-none'));   // the buttons stay above the 'all taken' note
      });
    }
    show('seat-none', !state.seats.length);
    var request = state.request;
    var waiting = !!request && request.status === 'waiting';
    show('seat-waiting', waiting);
    if (request && request.status === 'rejected') show('seat-rejected', true);
    show('seat-new', state.can_request && !waiting);
  }

  shown = JSON.stringify(Array.prototype.map.call(list.querySelectorAll('button'), function (b) {
    return { name: b.textContent, free: !b.disabled };
  }));
  setInterval(function () {
    fetch(root.dataset.stateUrl, { headers: { Accept: 'application/json' }, cache: 'no-store' })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (state) { if (state) draw(state); })
      .catch(function () { /* try again on the next tick */ });
  }, 2000);
})();
