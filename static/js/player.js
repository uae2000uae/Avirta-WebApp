/* The page a joined player plays from on their own phone (templates/Player/play.html).
 *
 * One script for every game. The server sends a "view" (see blank_view in
 * contents/players/adapters.py) once a second; this draws it and sends back
 * what the player does. Nothing here knows the rules of a game: a button is
 * drawn when the view carries it, and the server checks every action again.
 */
(function () {
  'use strict';
  var root = document.getElementById('player-page');
  if (!root) return;

  var POLL_MS = 1000;
  var FLASH_MS = 7000;
  var view = JSON.parse(document.getElementById('player-view').textContent);
  var roomId = root.dataset.roomId;
  var drawn = {};                 // what each part showed last, to redraw only on change
  var busy = false;               // an action is on its way
  var stopped = false;            // the game is gone or the seat was lost
  var winnerShown = false;
  var flashTimer = null;
  var seenFlash = view.flash ? view.flash.key : null;   // an old result is not news on load
  var HOLD_MS = 1000;             // the picked question or cell stays on the board this long
  var hadQuestion = !!view.question;
  var joinedCount = (view.joined || []).length;   // who is in the game; more later: the join sound
  var holdUntil = 0;
  var TOOL_ICONS = { change: 'fa-shuffle', extend: 'fa-stopwatch', pull: 'fa-hand', double: 'fa-angles-up' };
  // Moves drawn as the main (primary) button on the phone: The Ladder's Climb.
  var PRIMARY_ACTIONS = { climb: true };

  /* ---- small helpers ------------------------------------------------------ */
  function byId(id) { return document.getElementById(id); }
  function make(tag, className, text, attrs) {
    var el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined && text !== null) el.textContent = text;
    Object.keys(attrs || {}).forEach(function (name) { el.setAttribute(name, attrs[name]); });
    return el;
  }
  /* English and Arabic by the game's one rule (static/js/bitext.js): a short
     title, a long sentence on two lines, or a title with a name in the middle. */
  function makeBi(tag, className, text, attrs) {
    var el = make(tag, className, null, attrs);
    el.appendChild(window.AvirtaBi.node(text));
    return el;
  }
  function icon(className) { return make('i', className, null, { 'aria-hidden': 'true' }); }
  function sfx(name) { if (window.AvirtaSFX) window.AvirtaSFX.play(name); }
  /* A pop-up for 3 seconds at the top of the screen (static/js/joinrequests.js). */
  function say(text) { if (window.AvirtaNotice) window.AvirtaNotice.say(text); }
  function holding() { return Date.now() < holdUntil; }
  function changed(part, value) {
    var text = JSON.stringify(value === undefined ? null : value);
    if (drawn[part] === text) return false;
    drawn[part] = text;
    return true;
  }
  function same(a, b) { return String(a).trim().toLowerCase() === String(b).trim().toLowerCase(); }
  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); }

  /* ---- talking to the server ---------------------------------------------- */
  function receive(response) {
    if (response.status === 404) { gameGone(); return null; }
    if (response.status === 409) {
      return response.json().then(function (data) { stopped = true; window.location.href = data.join_url; return null; });
    }
    return response.ok ? response.json() : null;
  }
  function poll() {
    if (stopped || busy) return;
    fetch(root.dataset.stateUrl, { headers: { Accept: 'application/json' }, cache: 'no-store' })
      .then(receive)
      .then(function (data) { if (data && !busy) { view = data; draw(); } })
      .catch(function () { /* a missed poll: the next one catches up */ });
  }
  function send(action, value) {
    if (stopped || busy) return;
    busy = true;
    root.classList.add('is-busy');
    var body = new URLSearchParams({ action: action });
    if (value !== undefined && value !== null) body.set('value', value);
    fetch(root.dataset.actionUrl, { method: 'POST', body: body, headers: { Accept: 'application/json' } })
      .then(receive)
      .then(function (data) {
        if (!data) return;
        view = data;
        draw();
        if (data.done === false) note('That is not available right now | غير متاح الآن');
      })
      .catch(function () { note('No connection. Try again | لا يوجد اتصال. حاول مجدداً'); })
      .then(function () { busy = false; root.classList.remove('is-busy'); });
  }
  /* The host ended the game: the room is gone. The winner pop-up, if up, stays. */
  function gameGone() {
    if (stopped) return;
    stopped = true;
    window.gameEnded = true;
    byId('player-status').replaceChildren(makeBi('span', null, 'The host ended the game | أنهى المضيف اللعبة'));
    ['player-buzz', 'player-question', 'player-actions', 'player-board', 'player-timer'].forEach(function (id) { byId(id).hidden = true; });
    var home = makeBi('a', 'button', 'Back to the home page | العودة للرئيسية', { href: root.dataset.homeUrl });
    var box = byId('player-actions');
    clear(box);
    box.appendChild(home);
    box.hidden = false;
  }
  /* A short message in the status line; the next real status replaces it. */
  function note(text) {
    drawn.status = null;
    byId('player-status').replaceChildren(makeBi('span', 'player-note', text));
  }

  /* ---- drawing ------------------------------------------------------------- */
  function draw() {
    root.dataset.game = view.game;
    root.classList.toggle('is-my-turn', !!view.my_turn);
    // A question or cell was just picked: the board shows it selected for a second, then the question.
    if (view.question && !hadQuestion && view.board) {
      holdUntil = Date.now() + HOLD_MS;
      setTimeout(draw, HOLD_MS + 20);
    }
    hadQuestion = !!view.question;
    if (view.notice && window.AvirtaNotice) window.AvirtaNotice.show(view.notice);   // what another player just did
    var joinedNow = (view.joined || []).length;
    if (joinedNow > joinedCount) sfx('join');      // a new player (or a team's phone) joined, as in Survival
    joinedCount = joinedNow;
    drawStatus();
    if (holding()) {
      // The picked question stays on the board, bordered, for a second; nothing
      // of the question itself shows until then.
      ['player-info', 'player-timer', 'player-question', 'player-buzz', 'player-actions', 'player-flash']
        .forEach(function (id) { byId(id).hidden = true; });
      drawBoard();
      drawEvents();
      return;
    }
    drawInfo();
    drawTimer();
    drawFlash();
    drawBuzz();
    drawQuestion();
    drawActions();
    drawBoard();
    drawEvents();
    drawWinner();
    if (scoresOpen) { fillScores(scoresOpen.table); fillScoreBoard(); }
  }

  function drawStatus() {
    byId('player-out').hidden = !view.out || view.over;
    if (!changed('status', [view.status, view.my_turn])) return;
    byId('player-status').replaceChildren(makeBi('span', null, view.status));
    if (view.my_turn && drawn.turnWas === false) sfx('turn');
    drawn.turnWas = !!view.my_turn;
  }

  function drawInfo() {
    var box = byId('player-info');
    box.hidden = !(view.info || []).length;
    if (!changed('info', view.info)) return;
    var body = box.tBodies[0];
    clear(body);
    // The host's facts table: English name, the value, Arabic name.
    (view.info || []).forEach(function (item) {
      var names = String(item.label).split(' | ');
      var row = make('tr');
      row.appendChild(make('th', 'info-en', names[0], { scope: 'row' }));
      if (item.level) row.appendChild(levelCell(item));
      else row.appendChild(makeBi('td', null, item.value));
      row.appendChild(make('th', 'info-ar', names[1] || '', { lang: 'ar', dir: 'rtl' }));
      body.appendChild(row);
    });
  }

  /* Difficulty: the host's five bars, lit up to the level, with the points
   * in the last lit bar in games with points. */
  function levelCell(item) {
    var cell = make('td', 'level-cell');     // same row style as the host card (style.css)
    var gauge = make('div', 'level-gauge' + (item.points ? '' : ' no-points'), null, {
      'data-level': item.level, role: 'img',
      'aria-label': 'Difficulty ' + item.level + ' of 5' + (item.points ? ', ' + item.points + ' points' : '')
    });
    for (var i = 1; i <= 5; i++) {
      var bar = make('span', 'level-bar' + (i <= item.level ? ' is-lit' : ''));
      var climbed = i < item.level && item.climbed ? item.climbed[i] : null;
      if (item.points && (i === item.level || climbed != null)) {
        bar.classList.add('level-points');   // The Ladder: the rungs climbed this turn show their points too
        bar.textContent = i === item.level ? item.points : climbed;
      }
      gauge.appendChild(bar);
    }
    cell.appendChild(gauge);
    return cell;
  }

  /* Photo Wall: the open photo, zoomed in on the same spot as the host's.
   * The same frame is kept for one card, so a zoom-out slides smoothly. */
  function photoFrame(photo) {
    var frame = drawn.photo && drawn.photo.card === photo.card ? drawn.photo.frame : null;
    if (!frame) {
      frame = make('div', 'photo-frame player-photo');
      if (photo.width && photo.height) frame.style.aspectRatio = photo.width + ' / ' + photo.height;
      frame.appendChild(make('img', null, null, { src: photo.src, alt: 'The photo for this question', draggable: 'false' }));
      drawn.photo = { card: photo.card, frame: frame };
    }
    var image = frame.firstChild;
    image.style.transformOrigin = (photo.focus[0] * 100) + '% ' + (photo.focus[1] * 100) + '%';
    if (!image.style.transform) image.style.transform = 'scale(' + photo.scale + ')';
    // Applied once the frame is back on the page, so the zoom change animates.
    requestAnimationFrame(function () { image.style.transform = 'scale(' + photo.scale + ')'; });
    return frame;
  }

  function drawTimer() {
    var box = byId('player-timer');
    var timer = view.timer;
    box.hidden = !timer;
    if (!timer) { drawn.timerLeft = null; return; }
    var left = Math.max(0, timer.left);
    var low = left <= 5 && !timer.paused;
    var count = byId('player-timer-count');
    count.textContent = String(left).padStart(2, '0');
    count.classList.toggle('error-text', low);
    count.classList.toggle('timer-pulsating', low && left > 0);
    byId('player-timer-fill').style.transform = 'scaleX(' + (timer.limit ? Math.min(1, left / timer.limit) : 0) + ')';
    byId('player-timer-bar').classList.toggle('is-low', low);
    box.classList.toggle('is-paused', !!timer.paused);
    if (!timer.paused && left <= 5 && left > 0 && drawn.timerLeft !== left) sfx('timerTick');
    drawn.timerLeft = left;
  }

  /* News that shows once: the answer to the last question, who got the cell... */
  function drawFlash() {
    var flash = view.flash;
    if (!flash || flash.key === seenFlash) return;
    seenFlash = flash.key;
    var box = byId('player-flash');
    clear(box);
    box.className = 'player-flash is-' + flash.tone;
    box.appendChild(makeBi('p', 'player-flash-title', flash.title));
    var lines = flash.lines || [];
    if (lines[0]) box.appendChild(make('p', 'player-flash-question', lines[0], { dir: 'auto' }));
    if (lines[1]) box.appendChild(make('p', 'player-flash-answer', lines[1], { dir: 'auto' }));
    if (lines[2]) box.appendChild(make('p', 'player-flash-why', lines[2], { dir: 'auto' }));
    box.hidden = false;
    sfx(flash.tone === 'good' ? 'correct' : 'wrong');
    clearTimeout(flashTimer);
    flashTimer = setTimeout(function () { box.hidden = true; }, FLASH_MS);
  }

  /* Who is the fastest: one big button; the first press gets to answer. */
  function drawBuzz() {
    var box = byId('player-buzz');
    box.hidden = !view.buzz;
    if (!changed('buzz', view.buzz) || !view.buzz) return;
    clear(box);
    var state = view.buzz.state;
    if (state === 'open') {
      // An icon only: the name is for screen readers.
      var press = make('button', 'player-buzz-btn', null, { type: 'button', 'aria-label': 'I know! أنا أعرف' });
      press.appendChild(icon('fas fa-bolt'));
      press.addEventListener('click', function () { press.disabled = true; send('buzz'); });
      box.appendChild(press);
      return;
    }
    var text = state === 'mine' ? 'You clicked first! Say your answer | أنت الأول! قل إجابتك'
      : state === 'other' ? { en: 'clicked first', value: view.buzz.by, ar: 'ضغط أولاً', ar_first: true }
      : 'You sit this question out | انتظر السؤال التالي';
    box.appendChild(makeBi('p', 'player-buzz-note is-' + state, text));
    if (state === 'mine') sfx('points');
    else if (state === 'other') sfx('popup');
  }

  function drawQuestion() {
    var box = byId('player-question');
    var question = view.question;
    var shown = !!question && question.answer !== null && question.answer !== undefined;
    // The host showed the answer before anyone answered: say so on every phone.
    if (shown && drawn.openText === question.text && (question.result === null || question.result === undefined)) {
      say('Answer revealed | ظهرت الإجابة');
      sfx('reveal');
    }
    drawn.openText = question && !shown ? question.text : null;
    box.hidden = !question || holding();
    if (!changed('question', question) || !question) return;
    clear(box);
    if (question.photo) box.appendChild(photoFrame(question.photo));
    if (question.hint) box.appendChild(make('p', 'player-hint', question.hint, { dir: 'auto' }));   // right under the photo
    box.appendChild(make('div', 'question-text', question.text, { dir: 'auto' }));

    var revealed = question.answer !== null && question.answer !== undefined;
    var action = question.answer_action;
    if ((question.choices || []).length) {
      var list = make('div', 'form-options player-choices');
      question.choices.forEach(function (choice) {
        var option = makeBi('button', 'option-button', choice.label, { type: 'button' });
        var isChosen = question.chosen !== null && question.chosen !== undefined && same(question.chosen, choice.value);
        if (isChosen) option.classList.add('is-chosen');
        if (revealed && (same(choice.value, question.answer) || same(choice.label, question.answer))) option.classList.add('correct');
        else if (revealed && isChosen) option.classList.add('incorrect');
        option.disabled = !action || revealed || (question.chosen !== null && question.chosen !== undefined);
        option.addEventListener('click', function () {
          list.querySelectorAll('button').forEach(function (b) { b.disabled = true; });
          option.classList.add('is-chosen');
          send(action, choice.value);
        });
        list.appendChild(option);
      });
      box.appendChild(list);
    } else if (question.typed && action) {
      // A written answer (Photo Wall, when every player answers on their phone).
      var form = make('form', 'player-typed');
      var input = make('input', null, null, { type: 'text', maxlength: '200', autocomplete: 'off', 'aria-label': 'Your answer', placeholder: 'Your answer | إجابتك', dir: 'auto' });
      var submit = makeBi('button', 'button', 'Send | أرسل', { type: 'submit' });
      form.appendChild(input);
      form.appendChild(submit);
      form.addEventListener('submit', function (event) {
        event.preventDefault();
        if (input.value.trim()) { submit.disabled = true; send(action, input.value.trim()); }
      });
      box.appendChild(form);
    }
    if (!revealed && question.chosen && !(question.choices || []).length) {
      box.appendChild(makeBi('p', 'player-note', 'Your answer is in | تم إرسال إجابتك'));
    }
    if (question.note) box.appendChild(makeBi('p', 'player-note', question.note));

    if (revealed) {
      var answer = make('div', 'player-answer');
      if (question.result !== null && question.result !== undefined) {
        answer.classList.add(question.result ? 'is-good' : 'is-bad');
        answer.appendChild(makeBi('p', 'player-answer-result', question.result ? 'Correct | صحيح' : 'Wrong | خطأ'));
      }
      answer.appendChild(makeBi('p', 'player-answer-label', 'Answer | الجواب'));
      answer.appendChild(make('p', 'player-answer-text', question.answer, { dir: 'auto' }));
      if (question.explanation) answer.appendChild(make('p', 'player-answer-why', question.explanation, { dir: 'auto' }));
      box.appendChild(answer);
    }
  }

  /* The player's own buttons: their tools, and the moves the game gives them. */
  function drawActions() {
    var box = byId('player-actions');
    if (stopped) return;
    var actions = view.actions || [];
    box.hidden = !actions.length;
    if (!changed('actions', actions)) return;
    clear(box);
    var kinds = { success: 'success-button', danger: 'delete-button', secondary: 'button secondary' };
    var tools = make('div', 'tool-row');
    actions.forEach(function (item) {
      var press = function (btn) {
        btn.disabled = !!item.disabled;
        if (item.used) btn.classList.add('is-used');
        btn.addEventListener('click', function () { btn.disabled = true; send(item.id, item.value); });
      };
      if (TOOL_ICONS[item.id]) {
        // A player's tool: the round icon with its name under it, as on the host's board.
        var tool = make('span', 'tool');
        var round = make('button', 'tool-icon', null, { type: 'button', 'aria-label': window.AvirtaBi.plain(item.label) });
        round.appendChild(icon('fas ' + TOOL_ICONS[item.id]));
        press(round);
        tool.appendChild(round);
        var names = String(item.label).split(' | ');
        var caption = make('span', 'tool-caption', null, { 'aria-hidden': 'true' });
        var stack = make('span', 'bi bi-stack');            // as the host's tool captions
        stack.appendChild(make('span', 'bi-en', names[0]));
        stack.appendChild(make('span', 'bi-ar', names[1] || '', { lang: 'ar', dir: 'rtl' }));
        caption.appendChild(stack);
        tool.appendChild(caption);
        tools.appendChild(tool);
        return;
      }
      var btn = makeBi('button', PRIMARY_ACTIONS[item.id] ? 'button primary' : (kinds[item.kind] || 'button'), item.label, { type: 'button' });
      press(btn);
      box.appendChild(btn);
    });
    if (tools.firstChild) {
      // All of this player's tools in one card, as on the host's question page.
      var card = make('div', 'tool-group player-tools', null, { role: 'group', 'aria-label': 'Tools' });
      card.appendChild(makeBi('p', 'tool-group-label', 'Tools | الأدوات'));
      card.appendChild(tools);
      box.insertBefore(card, box.firstChild);
    }
  }

  function drawBoard() {
    var box = byId('player-board');
    var board = view.board;
    // The board steps aside while a question is on the table.
    box.hidden = !board || (!!view.question && !holding());
    if (!changed('board', board) || !board) return;
    clear(box);
    box.className = 'player-board player-board-' + board.kind + (board.can_pick ? ' can-pick' : '');
    if (board.kind === 'hex') drawHex(box, board, false);
    else drawTiles(box, board);
  }

  /* The host's boards: Knowledge Columns cards of point buttons, or Photo Wall
     tiles with their level colour. A tile that is not this player's to pick
     looks the same and does nothing. */
  function drawTiles(box, board) {
    var wall = board.columns.some(function (column) { return column.tiles.some(function (tile) { return !!tile.level; }); });
    var grid = make('div', wall ? 'photo-wall' : 'game-board');
    board.columns.forEach(function (column) {
      var col = make('div', 'category' + (wall ? ' photo-wall-column' : ''));
      var head = make('div', 'category-header-grid');
      head.appendChild(make('span', 'title-fit', column.title, { dir: 'auto', title: column.title }));
      col.appendChild(head);
      var tiles = make('div', wall ? 'photo-wall-tiles' : 'question-list');
      column.tiles.forEach(function (tile) {
        var btn;
        if (wall) {
          btn = make('button', 'photo-tile' + (tile.done ? ' is-done' : ''), null, { type: 'button', 'data-level': tile.level });
          btn.appendChild(make('span', 'photo-tile-number', tile.label));
          if (tile.sub !== undefined && tile.sub !== null) btn.appendChild(make('span', 'photo-tile-note', tile.sub));
          tiles.appendChild(btn);
        } else {
          btn = make('button', 'question-button' + (tile.doubled ? ' doubled' : ''), tile.label, { type: 'button' });
          var item = make('div', 'question-item');
          var holder = make('div', 'question-box');
          holder.appendChild(btn);
          item.appendChild(holder);
          tiles.appendChild(item);
        }
        btn.disabled = !!tile.done;
        if (tile.open) btn.classList.add('is-picked');
        if (!board.can_pick) btn.setAttribute('aria-disabled', 'true');
        btn.addEventListener('click', function () {
          if (!board.can_pick || busy) return;
          if (!wall) sfx('pick');          // ui.js plays it for a photo tile
          btn.classList.add('is-picked');
          send('pick', tile.id);
        });
      });
      col.appendChild(tiles);
      grid.appendChild(col);
    });
    box.appendChild(grid);
  }

  /* The Hive: five rows of five cells, every second row shifted half a cell. */
  function drawHex(box, board, readOnly) {
    var legend = make('div', 'player-hex-legend');
    board.teams.forEach(function (team) {
      var item = make('p', 'player-hex-team');
      var swatch = make('span', 'hive-team-swatch', null, { 'aria-hidden': 'true' });
      swatch.style.background = team.color;
      item.appendChild(swatch);
      item.appendChild(make('strong', null, team.name, { dir: 'auto' }));
      item.appendChild(document.createTextNode(' '));
      item.appendChild(makeBi('span', 'muted', team.goal));
      legend.appendChild(item);
    });
    box.appendChild(legend);
    var grid = make('div', 'player-hex');
    grid.style.setProperty('--team-a', board.teams[0].color);
    grid.style.setProperty('--team-b', board.teams[1].color);
    for (var row = 0; row < 5; row++) {
      var line = make('div', 'player-hex-row' + (row % 2 ? ' is-shifted' : ''));
      board.cells.slice(row * 5, row * 5 + 5).forEach(function (cell) {
        var btn = make('button', 'player-hex-cell' + (cell.open ? ' is-open' : ''), cell.label, { type: 'button' });
        if (cell.color) { btn.style.background = cell.color; btn.classList.add('is-claimed'); }
        btn.disabled = readOnly || !!cell.color || !board.can_pick;
        btn.addEventListener('click', function () { sfx('pick'); btn.classList.add('is-open'); send('pick', cell.id); });
        line.appendChild(btn);
      });
      grid.appendChild(line);
    }
    box.appendChild(grid);
  }

  function drawEvents() {
    var events = (view.events || []).slice().reverse();
    if (!changed('events', events)) return;
    var box = byId('player-events');
    clear(box);
    events.forEach(function (event) { box.appendChild(make('p', 'status-message', event.text, { dir: 'auto' })); });
  }

  /* ---- scores: a pop-up, any time ------------------------------------------ */
  var scoresOpen = null;          // the open pop-up: {table, board}, kept live
  function scoreTable() {
    var table = make('table', 'leaderboard-table player-scores');
    var head = make('tr');
    (view.scores.columns || []).forEach(function (column) { head.appendChild(makeBi('th', null, column.label, { scope: 'col' })); });
    var thead = make('thead');
    thead.appendChild(head);
    table.appendChild(thead);
    table.appendChild(make('tbody'));
    fillScores(table);
    return table;
  }
  function fillScores(table) {
    var body = table.querySelector('tbody');
    clear(body);
    (view.scores.rows || []).forEach(function (row) {
      var tr = make('tr', (row.name === view.seat ? 'is-me' : '') + (row.out ? ' is-out' : ''));
      (view.scores.columns || []).forEach(function (column) {
        var value = row[column.key];
        if (column.key === 'lives') value = value > 0 ? '♥'.repeat(value) : '—';
        tr.appendChild(make('td', null, value === undefined || value === null ? '' : value, { dir: 'auto' }));
      });
      body.appendChild(tr);
    });
  }
  /* The Hive: the pop-up also shows the board, with the cell in play selected. */
  function fillScoreBoard() {
    var box = scoresOpen && scoresOpen.board;
    if (!box || !view.board || view.board.kind !== 'hex' || !changed('scoreBoard', view.board)) return;
    clear(box);
    drawHex(box, view.board, true);
  }
  function openScores() {
    if (scoresOpen) return;
    var overlay = make('div', 'score-popup', null, { role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Scores' });
    var card = make('div', 'score-card');
    var close = make('button', 'icon-btn score-close', '×', { type: 'button', 'aria-label': 'Close' });
    card.appendChild(close);
    card.appendChild(makeBi('h2', 'h4-like player-scores-title', 'Scores | النتائج'));
    var boardBox = null;
    if (view.board && view.board.kind === 'hex') {
      boardBox = make('div', 'score-board');
      card.appendChild(boardBox);
    }
    var wrap = make('div', 'leaderboard-display');
    var table = scoreTable();
    wrap.appendChild(table);
    card.appendChild(wrap);
    overlay.appendChild(card);
    function shut() { overlay.remove(); scoresOpen = null; document.removeEventListener('keydown', onKey); }
    function onKey(event) { if (event.key === 'Escape') shut(); }
    close.addEventListener('click', shut);
    overlay.addEventListener('click', function (event) { if (event.target === overlay) shut(); });
    document.addEventListener('keydown', onKey);
    document.body.appendChild(overlay);
    scoresOpen = { table: table, board: boardBox };
    drawn.scoreBoard = null;
    fillScoreBoard();
    close.focus();
    sfx('popup');
  }
  document.addEventListener('click', function (event) {
    if (event.target.closest('[data-player-scores]')) openScores();
  });

  /* ---- the end: the winner pop-up, with the scores under it ------------------ */
  function drawWinner() {
    if (!view.over || winnerShown) return;
    winnerShown = true;
    window.gameEnded = true;
    var winners = view.winners || [];
    var overlay = make('div', 'winner-popup player-winner', null, { role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'winner-popup-name' });
    var banner = make('div', 'winner-banner');
    var trophy = make('div', 'winner-trophy', null, { 'aria-hidden': 'true' });
    trophy.appendChild(icon('fas fa-trophy'));
    banner.appendChild(trophy);
    banner.appendChild(makeBi('div', 'winner-label', !winners.length ? 'Game over | انتهت اللعبة'
      : winners.length > 1 ? 'Shared win | تعادل على الفوز' : 'Winner | الفائز'));
    banner.appendChild(make('div', 'winner-name', winners.length ? winners.join(' & ') : '—', { dir: 'auto', id: 'winner-popup-name' }));
    var score = make('div', 'winner-score');
    var points = null;
    if (view.winner_note) {
      score.appendChild(makeBi('span', 'winner-unit', view.winner_note));
    } else if (winners.length && view.winner_score !== null && view.winner_score !== undefined) {
      points = make('span', 'winner-points', view.winner_score, { 'data-count': view.winner_score });
      score.appendChild(points);
      score.appendChild(document.createTextNode(' '));
      score.appendChild(makeBi('span', 'winner-unit', 'points | نقطة'));
    }
    banner.appendChild(score);
    var scores = make('div', 'player-winner-scores');
    scores.appendChild(scoreTable());
    banner.appendChild(scores);
    var buttons = make('div', 'form-actions');
    var close = makeBi('button', 'button', 'Close | إغلاق', { type: 'button' });
    var leave = makeBi('a', 'button secondary', 'Home | الرئيسية', { href: root.dataset.homeUrl });
    buttons.appendChild(close);
    buttons.appendChild(leave);
    banner.appendChild(buttons);
    overlay.appendChild(banner);
    function shut() { overlay.remove(); document.removeEventListener('keydown', onKey); }
    function onKey(event) { if (event.key === 'Escape') shut(); }
    close.addEventListener('click', shut);
    overlay.addEventListener('click', function (event) { if (event.target === overlay) shut(); });
    document.addEventListener('keydown', onKey);
    document.body.appendChild(overlay);
    close.focus();

    // Music and confetti once per game, even if the page is reloaded.
    var first = true;
    try {
      var key = 'avirta-player-won:' + roomId;
      first = !sessionStorage.getItem(key);
      sessionStorage.setItem(key, '1');
    } catch (e) { /* storage unavailable: celebrate anyway */ }
    if (!first) return;
    setTimeout(function () {
      sfx(winners.length ? 'win' : 'gameOver');
      if (!window.AvirtaUI || !winners.length) return;
      if (points && window.AvirtaUI.countUp) window.AvirtaUI.countUp(points);
      (window.AvirtaUI.celebrate || window.AvirtaUI.confetti)();
    }, 250);
  }

  draw();
  setInterval(poll, POLL_MS);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) poll(); });
})();
