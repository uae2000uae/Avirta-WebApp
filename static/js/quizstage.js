/**
 * quizstage.js - the play page of the turn-based quiz games (Survival, The Ladder).
 *
 * The server sends the whole stage as one "game state" object (see
 * QuizStageRoom.get_state). This script:
 *   1. draws the stage from that state, touching only the parts that changed (PRJ-009);
 *   2. polls /api/game_updates/<room_id> every second for the latest state and events (PRJ-010);
 *   3. sends the host's actions to the game's action URL with AJAX;
 *   4. runs the question timer and, on the host's page, reveals the answer when time is up.
 */
(function () {
  'use strict';

  var POLL_MS = 1000;

  function notify(message, callback) {
    if (typeof showModal === 'function') { showModal(message, callback); }
    else { alert(message); if (callback) callback(); }
  }

  function sfx(name) {
    if (window.AvirtaSFX) window.AvirtaSFX.play(name);
  }

  /** Create an element: make('p', 'class names', 'text', {attr: value}). */
  function make(tag, className, text, attrs) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    return node;
  }

  function icon(name) {
    return make('i', name, null, { 'aria-hidden': 'true' });
  }

  /** A bilingual label ("English | Arabic") in the .bi markup used across the
   *  site: the Arabic part carries lang/dir, like bi() in templates/_bi.html. */
  function bi(text) {
    if (window.AvirtaBi) return window.AvirtaBi.node(text);     // the game's one rule
    var parts = String(text).split(' | ');
    if (parts.length !== 2) return document.createTextNode(text);
    var node = make('span', 'bi');
    node.appendChild(make('span', 'bi-en', parts[0]));
    node.appendChild(make('span', 'bi-sep', '|', { 'aria-hidden': 'true' }));
    node.appendChild(make('span', 'bi-ar', parts[1], { lang: 'ar', dir: 'rtl' }));
    return node;
  }

  /** make() with a bilingual label as its content. */
  function makeBi(tag, className, text, attrs) {
    var node = make(tag, className, null, attrs);
    node.appendChild(bi(text));
    return node;
  }

  document.addEventListener('DOMContentLoaded', function () {
    var root = document.querySelector('.page-section[data-action-url]');
    var stateNode = document.getElementById('stage-state');
    if (!root || !stateNode) return;

    var roomId = root.dataset.roomId;
    var isHost = root.dataset.isHost === 'true';
    var playerName = root.dataset.playerName || '';
    var actionUrl = root.dataset.actionUrl;
    var byId = function (id) { return document.getElementById(id); };

    var state = null;
    var drawn = {};            // last drawn value of each part of the page
    var wallDrawn = false;     // Photo Wall: the wall was just drawn, its titles are not sized yet
    var deadline = 0;          // when the open question runs out (ms)
    var timerSeq = 0;          // question the deadline belongs to
    var shownSeconds = null;
    var autoRevealed = 0;      // question already revealed by the timer
    var busy = false;
    var pollTimer = null;

    /** True when `value` differs from what was last drawn for `part`. */
    function changed(part, value) {
      var text = JSON.stringify(value);
      if (drawn[part] === text) return false;
      drawn[part] = text;
      return true;
    }

    // -- drawing ------------------------------------------------------------
    /* The game card: the question count, and the game's own figures (Round,
     * At risk...) as rows under Host and Question. */
    function drawChips() {
      if (!changed('chips', [state.chips, state.progress])) return;
      var progress = byId('stage-progress');
      progress.textContent = state.progress || '';             // "3 / 15"
      progress.parentNode.hidden = !state.progress;            // The Ladder has no question count
      var rows = byId('stage-chips');
      rows.replaceChildren();
      state.chips.forEach(function (chip) {
        var tr = make('tr');
        tr.appendChild(make('th', 'info-en', chip.label, { scope: 'row' }));
        tr.appendChild(make('td', '', chip.value, { dir: 'auto' }));
        tr.appendChild(make('th', 'info-ar', chip.ar || '', { scope: 'row', lang: 'ar', dir: 'rtl' }));
        rows.appendChild(tr);
      });
    }

    /* Turn, category and difficulty in a plain three-column table: the English
     * title on the left, the value in the centre, the Arabic title on the right.
     * Difficulty is a row like the others, so the three are spaced alike. */
    function drawTurn() {
      var q = state.question || (state.phase === 'ready' && !state.wall ? state.upcoming : null);
      var rows = [['Turn', state.current_player, 'الدور']];
      if (q) {
        rows.push(['Category', q.category, 'الفئة']);
        rows.push(['Difficulty', q, 'الصعوبة']);
      }
      var over = state.phase === 'over';
      if (!changed('turn', [over, rows, state.scoring, state.climbed])) return;

      var title = byId('stage-over');
      title.hidden = !over;
      title.replaceChildren(bi('Game Over | انتهت اللعبة'));
      var table = byId('stage-info');
      table.hidden = over;
      var body = table.tBodies[0];
      body.replaceChildren();
      if (over) return;
      rows.forEach(function (row) {
        var tr = make('tr');
        tr.appendChild(make('th', 'info-en', row[0], { scope: 'row' }));
        var isLevel = row[0] === 'Difficulty';
        var cell = make('td', isLevel ? 'level-cell' : '', isLevel ? null : row[1], { dir: 'auto' });
        if (isLevel) cell.appendChild(levelGauge(row[1]));
        tr.appendChild(cell);
        tr.appendChild(make('th', 'info-ar', row[2], { lang: 'ar', dir: 'rtl' }));
        body.appendChild(tr);
      });
    }

    /* Difficulty gauge (the Difficulty row of the table above): five bars, lit
     * up to the question's level and all in that level's colour (green = easy
     * ... red = hard). In games with points the value sits in the last lit bar. */
    function levelGauge(q) {
      var label = 'Difficulty ' + q.level + ' of 5' + (state.scoring ? ', ' + q.points + ' points' : '');
      var gauge = make('div', 'level-gauge' + (state.scoring ? '' : ' no-points'),
        null, { 'data-level': q.level, role: 'img', 'aria-label': label });
      for (var i = 1; i <= 5; i++) {
        var bar = make('span', 'level-bar' + (i <= q.level ? ' is-lit' : ''));
        // The Ladder also shows the points of the rungs already climbed this turn.
        var climbed = i < q.level && state.climbed ? state.climbed[i] : null;
        if (state.scoring && (i === q.level || climbed != null)) {
          bar.classList.add('level-points');
          bar.textContent = i === q.level ? q.points : climbed;
        }
        gauge.appendChild(bar);
      }
      return gauge;
    }

    /* Photo Wall: the wall of face-down photo tiles, a column per category.
     * It shows while a tile is being picked; a tile is a button for whoever
     * may pick (the host, or the player whose turn it is). */
    function drawWall() {
      var box = byId('stage-wall');
      if (!box) return;
      var show = !!state.wall && state.phase === 'ready';
      drawStrip(show);
      if (!changed('wall', [show, state.wall, state.can_pick])) return;
      box.hidden = !show;
      box.replaceChildren();
      if (!show) return;
      var wall = make('div', 'photo-wall');
      state.wall.forEach(function (group) {
        // A column like Knowledge Columns: a card with the category title on top.
        var column = make('div', 'photo-wall-column category');
        column.appendChild(make('div', 'category-header-grid', group.category, { dir: 'auto', role: 'heading', 'aria-level': '3' }));
        var tiles = make('div', 'photo-wall-tiles');
        column.appendChild(tiles);
        group.tiles.forEach(function (tile) {
          var label = 'Photo ' + tile.number + ', ' + group.category + ', difficulty ' + tile.level + ' of 5' + (tile.done ? ', done' : '');
          var button = make('button', 'photo-tile' + (tile.done ? ' is-done' : ''), null,
            { type: 'button', 'data-level': tile.level, 'aria-label': label });
          button.appendChild(make('span', 'photo-tile-number', tile.number));
          button.appendChild(make('span', 'photo-tile-note', tile.done ? tile.by : tile.points, { dir: 'auto' }));
          button.disabled = tile.done || !state.can_pick;
          button.addEventListener('click', function () { send('pick', tile.id); });
          tiles.appendChild(button);
        });
        wall.appendChild(column);
      });
      box.appendChild(wall);
      wallDrawn = true;                     // photoLayout sizes the titles, once the wall has its real width
    }

    /* Photo Wall: the live scores above the wall, the chips of the Knowledge
     * Columns board, in turn order. They stand in for the side column. */
    function drawStrip(show) {
      var strip = byId('stage-strip');
      if (!strip) return;
      strip.parentNode.classList.toggle('on-wall', show);
      strip.hidden = !show;
      if (!show || !changed('strip', [state.seats, state.players, state.current_player])) return;
      var rows = {};
      state.players.forEach(function (row) { rows[row.name] = row; });
      strip.replaceChildren();
      (state.seats || Object.keys(rows)).forEach(function (name, i) {
        var isTurn = name === state.current_player;
        var chip = make('li', 'score-chip' + (isTurn ? ' is-turn' : ''));
        if (isTurn) chip.setAttribute('aria-current', 'true');
        chip.appendChild(make('span', 'score-badge', 'P' + (i + 1), { 'aria-hidden': 'true' }));
        chip.appendChild(make('span', 'score-name', name, { dir: 'auto' }));
        chip.appendChild(make('strong', 'score-value', rows[name] ? rows[name].score : 0));
        strip.appendChild(chip);
      });
    }

    /* Photo Wall: the photo's zoom, hint and credit. The frame itself is built
     * with the question; this only updates it, so zooming out never reloads
     * the picture. The credit waits for the answer because it names the file. */
    function drawPhoto() {
      var photo = state.photo;
      var frame = byId('stage-photo');
      if (!photo || !frame) return;
      if (!changed('photo', [photo, state.hint])) return;
      var image = frame.querySelector('img');
      image.style.transformOrigin = (photo.focus[0] * 100) + '% ' + (photo.focus[1] * 100) + '%';
      image.style.transform = 'scale(' + photo.scale + ')';
      var note = byId('stage-photo-note');
      note.replaceChildren();
      if (state.hint) {
        // Full width, like the photo and the question (no .text-center: its margin would inset it).
        var hint = make('p', 'status-message status-warning', null, { dir: 'auto' });
        hint.appendChild(bi({ en: 'Hint', value: state.hint, ar: 'تلميح' }));
        note.appendChild(hint);
      }
      // The photo's source: an "!" in the corner of the photo that shows the
      // credit when pointed at (or focused). It comes with the answer.
      frame.querySelectorAll('.photo-info, .photo-info-tip').forEach(function (old) { old.remove(); });
      if (photo.credit) {
        var info = make('button', 'photo-info', null, { type: 'button', 'aria-label': 'Photo source', 'aria-describedby': 'stage-photo-credit' });
        info.appendChild(icon('fas fa-exclamation'));
        var tip = make('p', 'photo-info-tip', '', { id: 'stage-photo-credit', role: 'tooltip' });
        // A picture made of several photos ("parts") credits each of them.
        var parts = photo.credit.parts && photo.credit.parts.length ? photo.credit.parts : [photo.credit];
        parts.forEach(function (part, i) {
          if (i) tip.appendChild(document.createElement('br'));
          tip.appendChild(document.createTextNode((part.label || 'Photo') + ': ' + part.author + ' · ' + part.license));
          if (!part.source_url) return;
          tip.appendChild(document.createTextNode(' · '));
          tip.appendChild(make('a', '', 'source', { href: part.source_url, target: '_blank', rel: 'noopener noreferrer' }));
        });
        if (photo.credit.edited) {
          tip.appendChild(document.createElement('br'));
          tip.appendChild(document.createTextNode('Edited: ' + photo.credit.edited));
        }
        frame.appendChild(info);
        frame.appendChild(tip);
      }
    }

    /* Photo Wall: while a photo is open the question card takes the whole
     * width (style.css, .has-photo), growing and shrinking in 200ms. The new
     * content is drawn inside the transition, so its first picture is the old
     * screen and its last the new one, never the new content in the old layout. */
    function photoLayout(on, draw) {
      var body = document.querySelector('.quiz-body');
      var swap = function () {
        draw();
        if (body) body.classList.toggle('has-photo', on);
        // Only now: coming back from a photo, the wall is drawn while the page still
        // has the photo's layout, and titles fitted to that narrow half stay tiny.
        if (wallDrawn && window.AvirtaUI && window.AvirtaUI.fitTitles) window.AvirtaUI.fitTitles(byId('stage-wall'));
        wallDrawn = false;
      };
      var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      if (!body || body.classList.contains('has-photo') === on || !document.startViewTransition || still || document.hidden) {
        swap();
        return;
      }
      var root = document.documentElement;
      root.classList.add('vt-photo');
      document.startViewTransition(swap).finished.finally(function () { root.classList.remove('vt-photo'); });
    }

    /* Photo Wall: the question timer starts when the photo has loaded on the
     * host's screen, so nobody loses time to a slow picture. */
    function photoReady() {
      if (isHost && state && state.timer_waiting) send('photo_ready');
    }

    function drawQuestion() {
      var q = state.question;
      // What a click on an answer does for this viewer. Games without player
      // answers leave it out: there only the host records the answer.
      var answerAction = state.answer_action !== undefined ? state.answer_action : (isHost ? 'choose' : null);
      if (!changed('question', [state.phase, state.question_seq, q, isHost, answerAction, state.upcoming, state.climbed])) return;
      var box = byId('stage-question');
      box.replaceChildren();
      shownSeconds = null;
      delete drawn.photo;
      if (!q) {
        if (state.phase === 'ready' && !state.wall) {
          // The coming question's category and difficulty show already, in the Turn table.
          box.appendChild(makeBi('p', 'info-text', 'Get ready for your question | استعد للسؤال'));
        } else if (state.phase === 'ready') {
          box.appendChild(makeBi('p', 'info-text', state.can_pick
            ? 'Pick a photo | اختر صورة'
            : 'Waiting for a photo to be picked | بانتظار اختيار صورة'));
        }
        return;
      }

      if (state.photo) {
        var frame = make('div', 'photo-frame', null, { id: 'stage-photo' });
        // The frame always has the photo's own shape (style.css sizes it from
        // --photo-ratio), so zooming crops the same part on every screen.
        var shape = function (w, h) {
          if (!w || !h) return;
          frame.style.aspectRatio = w + ' / ' + h;
          frame.style.setProperty('--photo-ratio', String(w / h));
        };
        shape(state.photo.width, state.photo.height);
        var picture = make('img', '', null, { alt: 'The photo for this question', draggable: 'false' });
        picture.addEventListener('load', function () {
          // The photo's own size wins: the card may not know it, or know it wrongly.
          shape(picture.naturalWidth, picture.naturalHeight);
          photoReady();
        });
        picture.addEventListener('error', photoReady);            // a broken photo must not hold the game
        picture.src = '/photowall/photo/' + encodeURIComponent(state.photo.card)
          + (state.photo.version ? '?v=' + encodeURIComponent(state.photo.version) : '');
        frame.appendChild(picture);
        // The photo and its note (hint, then credit) stay together: the hint is always right under the photo.
        var column = make('div', 'photo-column');
        column.appendChild(frame);
        column.appendChild(make('div', '', null, { id: 'stage-photo-note' }));
        box.appendChild(column);
      }
      box.appendChild(make('div', 'question-text', q.text, { dir: 'auto' }));

      if (q.choices.length) {
        var options = make('div', 'form-options');
        var answered = state.phase === 'answer';
        q.choices.forEach(function (choice) {
          var button = makeBi('button', 'option-button', choice.label, { type: 'button', dir: 'auto' });
          if (answered) {
            var isAnswer = String(choice.value).trim().toLowerCase() === String(q.answer).trim().toLowerCase();
            if (isAnswer) button.classList.add('correct');
            else if (choice.value === q.chosen) button.classList.add('incorrect');
          }
          button.disabled = answered || !answerAction;
          button.addEventListener('click', function () { send(answerAction, choice.value); });
          options.appendChild(button);
        });
        box.appendChild(options);
      }

      if (state.phase === 'question') {
        var timer = make('div', 'timer-container');
        timer.appendChild(make('p', '', 'Time remaining:'));
        var count = make('h4');
        count.appendChild(make('span', '', '', { id: 'timer' }));
        timer.appendChild(count);
        timer.appendChild(make('p', '', 'الوقت المتبقي :', { lang: 'ar', dir: 'rtl' }));
        box.appendChild(timer);
        // Drains with the countdown, as in Fastest.
        var bar = make('div', 'timer-bar stage-timer-bar', null, { id: 'stage-timer-bar', 'aria-hidden': 'true' });
        bar.appendChild(make('span', 'timer-bar-fill'));
        box.appendChild(bar);
        tick();
      } else {
        var answer = make('div', 'fastest-answer', null, { dir: 'auto' });
        answer.appendChild(make('h2', 'text-center', q.answer));
        var flag = make('button', 'report-button', null, { type: 'button', 'aria-label': 'Report this question', title: 'Report question | الإبلاغ عن السؤال' });
        flag.appendChild(icon('fas fa-flag'));
        flag.addEventListener('click', function () { openReport(q.id); });
        answer.appendChild(flag);
        box.appendChild(answer);
      }
    }

    function drawActions() {
      if (!changed('actions', state.actions)) return;
      var box = byId('stage-actions');
      box.replaceChildren();
      var styles = { primary: 'button primary', secondary: 'button secondary', success: 'button success-button', danger: 'button red-button' };
      state.actions.forEach(function (item) {
        var button = makeBi('button', styles[item.kind] || styles.primary, item.label, { type: 'button' });
        button.addEventListener('click', function () { send(item.id); });
        box.appendChild(button);
      });
    }

    function livesCell(row) {
      var cell = make('td', '', null, { 'aria-label': row.lives + ' / ' + row.max_lives });
      for (var i = 0; i < row.max_lives; i++) {
        cell.appendChild(icon(i < row.lives ? 'fas fa-heart life' : 'far fa-heart life lost'));
      }
      return cell;
    }

    function drawScores() {
      if (changed('columns', state.columns)) {
        var head = byId('stage-scores-head');
        head.replaceChildren();
        state.columns.forEach(function (column) { head.appendChild(makeBi('th', '', column.label)); });
      }
      if (!changed('scores', [state.players, state.current_player, state.phase])) return;
      // Games with lives: the table's caption counts the players still in.
      var table = byId('stage-scores').closest('table');
      if (table.caption) table.deleteCaption();
      if (state.columns.some(function (column) { return column.key === 'lives'; })) {
        var still = state.players.filter(function (row) { return !row.out; }).length;
        var caption = table.createCaption();
        caption.appendChild(bi({ en: 'Still in', value: still + ' / ' + state.players.length, ar: 'باقون' }));
      }
      var body = byId('stage-scores');
      body.replaceChildren();
      state.players.forEach(function (row) {
        var isTurn = state.phase !== 'over' && row.name === state.current_player;
        var tr = make('tr', row.out ? 'is-out' : isTurn ? 'is-turn' : '');
        if (isTurn) tr.setAttribute('aria-current', 'true');
        state.columns.forEach(function (column) {
          if (column.key === 'lives') { tr.appendChild(livesCell(row)); return; }
          var cell = make('td', '', column.key === 'name' ? null : row[column.key], { dir: 'auto' });
          if (column.key === 'name') {
            cell.appendChild(document.createTextNode(row.name + ' '));
            if (row.out) cell.appendChild(makeBi('span', 'badge red-badge', 'Out | خرج'));
          }
          tr.appendChild(cell);
        });
        body.appendChild(tr);
      });
    }

    /* The answer result, in a pop-up over the stage (the same one as Knowledge
     * Columns): right or wrong, what it did, the question, the answer and its
     * explanation. It closes with a click anywhere outside it, its Continue
     * button or Escape, and by itself when the game moves on. */
    var GLYPH_RIGHT = '<svg class="result-glyph" viewBox="0 0 24 24" aria-hidden="true"><path d="M4.5 12.8l4.6 4.6L19.5 7" style="--len: 22"/></svg> ';
    var GLYPH_WRONG = '<svg class="result-glyph" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12" style="--len: 17"/><path d="M18 6L6 18" style="--len: 17"/></svg> ';
    var answerPopup = null;

    function closeAnswerPopup() {
      if (!answerPopup) return;
      answerPopup.remove();
      answerPopup = null;
      document.removeEventListener('keydown', answerPopupKey);
    }

    function answerPopupKey(event) {
      if (event.key === 'Escape' && reportModal.style.display !== 'block') closeAnswerPopup();
    }

    function showAnswerPopup() {
      var q = state.question;
      closeAnswerPopup();
      if (!q || state.result === null) return;

      var popup = make('div', 'answer-popup', null, { id: 'answer-popup', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'answer-popup-title' });
      var card = make('div', 'answer-card');
      var result = make('div', 'result ' + (state.result ? 'correct' : 'incorrect'), null, { role: 'status' });
      var title = make('h2', 'result-icon', null, { id: 'answer-popup-title' });
      title.innerHTML = state.result ? GLYPH_RIGHT : GLYPH_WRONG;          // fixed markup, no page data
      title.appendChild(bi(state.result ? 'Correct | صح' : 'Wrong | خطأ'));
      result.appendChild(title);
      if (state.notice) result.appendChild(make('p', '', state.notice, { dir: 'auto' }));
      card.appendChild(result);
      card.appendChild(make('p', 'answer-question', q.text, { dir: 'auto' }));
      // The correct answer, with the report flag right next to it.
      var answerRow = make('div', 'fastest-answer');
      answerRow.appendChild(make('p', 'answer-correct', q.answer, { dir: 'auto' }));
      var flag = make('button', 'report-button', null, { type: 'button', 'aria-label': 'Report this question', title: 'Report question | الإبلاغ عن السؤال' });
      flag.appendChild(icon('fas fa-flag'));
      flag.addEventListener('click', function () { openReport(q.id); });
      answerRow.appendChild(flag);
      card.appendChild(answerRow);
      if (q.explanation) card.appendChild(make('p', 'answer-why', q.explanation, { dir: 'auto' }));

      var actions = make('div', 'answer-actions');
      var done = makeBi('button', 'button primary', 'Continue | متابعة', { type: 'button' });
      done.addEventListener('click', closeAnswerPopup);
      actions.appendChild(done);
      card.appendChild(actions);
      popup.appendChild(card);

      popup.addEventListener('click', function (event) { if (event.target === popup) closeAnswerPopup(); });
      document.addEventListener('keydown', answerPopupKey);
      document.body.appendChild(popup);
      answerPopup = popup;
      done.focus();
    }

    function drawWinner() {
      if (!changed('winner', [state.phase, state.winners])) return;
      if (state.phase !== 'over') return;
      window.gameEnded = true;                       // players may now leave the page (PRJ-008)
      if (state.winners.length) showWinnerPopup();
    }

    /* The winner pop-up shared with the other games (PRJ-018): the winner
     * banner in a pop-up over the page, with the trophy turning in, the score
     * counting up and confetti. Sound and confetti play once per room. */
    function showWinnerPopup() {
      var top = 0;
      state.players.forEach(function (row) { if (row.name === state.winners[0]) top = row.score; });

      var overlay = make('div', 'winner-popup', null, { role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'winner-popup-name' });
      var banner = make('div', 'winner-banner');
      var trophy = make('div', 'winner-trophy', null, { 'aria-hidden': 'true' });
      trophy.appendChild(icon('fas fa-trophy'));
      banner.appendChild(trophy);
      banner.appendChild(makeBi('div', 'winner-label', state.winners.length > 1 ? 'Shared win | تعادل على الفوز' : 'Winner | الفائز'));
      banner.appendChild(make('div', 'winner-name', state.winners.join(' & '), { dir: 'auto', id: 'winner-popup-name' }));
      var score = make('div', 'winner-score');
      var points = null;
      if (state.winner_note) {
        score.appendChild(makeBi('span', 'winner-unit', state.winner_note));   // games without points
      } else {
        points = make('span', 'winner-points', top);
        score.appendChild(points);
        score.appendChild(document.createTextNode(' '));
        score.appendChild(makeBi('span', 'winner-unit', 'points | نقطة'));
      }
      banner.appendChild(score);

      var buttons = make('div', 'form-actions');
      var seeScores = makeBi('button', 'button', 'See the scores | عرض النتائج', { type: 'button' });
      buttons.appendChild(seeScores);
      if (root.dataset.playAgainUrl) {
        buttons.appendChild(makeBi('a', 'button primary', 'Play again | العب مرة أخرى', { href: root.dataset.playAgainUrl }));
      }
      var exit = makeBi('button', 'button red-button', isHost ? 'End Game | إنهاء اللعبة' : 'Leave Game | مغادرة اللعبة', { type: 'button' });
      buttons.appendChild(exit);
      banner.appendChild(buttons);
      overlay.appendChild(banner);

      function close() {
        overlay.remove();
        document.removeEventListener('keydown', onKey);
      }
      function onKey(event) { if (event.key === 'Escape') close(); }
      seeScores.addEventListener('click', close);
      exit.addEventListener('click', function () { close(); leaveGame(); });
      overlay.addEventListener('click', function (event) { if (event.target === overlay) close(); });
      document.addEventListener('keydown', onKey);
      document.body.appendChild(overlay);
      seeScores.focus();

      var first = true;
      try {
        var key = 'avirta-quiz-won:' + roomId;
        first = !sessionStorage.getItem(key);
        sessionStorage.setItem(key, '1');
      } catch (e) { /* storage unavailable: celebrate anyway */ }
      if (!first) return;
      setTimeout(function () {
        sfx('win');
        if (!window.AvirtaUI) return;
        if (points) window.AvirtaUI.countUp(points);
        (window.AvirtaUI.celebrate || window.AvirtaUI.confetti)();
      }, 250);
    }

    function drawEvents(events) {
      var recent = (events || []).slice(-8).reverse();
      if (!changed('events', recent.map(function (e) { return e.timestamp; }))) return;
      var box = byId('status-updates');
      if (!box) return;                              // the host's screen has no game status (PRJ-018)
      box.replaceChildren();
      recent.forEach(function (event) {
        var tone = 'status-info';
        if (event.type === 'answer_evaluated') tone = event.data.is_correct ? 'status-success' : 'status-error';
        else if (event.type === 'turn_switch') tone = 'status-warning';
        box.appendChild(make('p', 'status-message ' + tone, event.data.message, { dir: 'auto' }));
      });
    }

    // -- state --------------------------------------------------------------
    function apply(next, quiet) {
      var previous = state;
      state = next;
      if (state.phase === 'question') {
        // The clock starts a second after the question shows (starts_in), then runs.
        var end = Date.now() + (state.time_left + (state.starts_in || 0)) * 1000;
        if (timerSeq !== state.question_seq || state.timer_waiting || Math.abs(end - deadline) > 1500) {
          deadline = end;
          timerSeq = state.question_seq;
        }
      }
      photoLayout(!!state.photo, function () {
        drawChips(); drawTurn(); drawWall(); drawQuestion(); drawPhoto(); drawActions(); drawScores(); drawWinner();
      });

      // The answer pop-up belongs to one judged answer: it goes when the game moves on.
      if (answerPopup && (state.phase !== 'answer' || !previous || state.question_seq !== previous.question_seq)) closeAnswerPopup();
      if (window.AvirtaUI && window.AvirtaUI.fit) window.AvirtaUI.fit();   // re-fit a phone screen to the new content

      if (quiet || !previous) return;
      playChangeSounds(previous);
    }

    /* One sound per update, the most telling first: what happened to an
     * answer, then lives, then the start of a question or turn. */
    function roundOf(s) {
      var chip = (s.chips || []).find(function (c) { return c.label === 'Round'; });
      return chip ? parseInt(String(chip.value), 10) : null;
    }
    function playChangeSounds(previous) {
      var newQuestion = state.question_seq !== previous.question_seq;
      var judged = state.result !== null && (previous.result === null || newQuestion);
      var before = {};
      (previous.players || []).forEach(function (p) { before[p.name] = p; });
      var lost = false, out = false, gained = false;
      (state.players || []).forEach(function (p) {
        var was = before[p.name];
        if (!was) return;
        if (p.out && !was.out) out = true;
        else if (p.lives !== undefined && p.lives < was.lives) lost = true;
        if (p.score > was.score) gained = true;
      });
      var joined = (state.players || []).length > (previous.players || []).length;

      if (judged) { sfx(state.result ? 'correct' : 'wrong'); showAnswerPopup(); }
      if (state.phase === 'over' && previous.phase !== 'over') {
        if (!state.winners.length) sfx('gameOver');       // a winner gets the win music with the pop-up
        return;
      }
      if (out) { setTimeout(function () { sfx('eliminated'); }, judged ? 450 : 0); return; }
      if (lost) { setTimeout(function () { sfx('lifeLost'); }, judged ? 450 : 0); return; }
      if (judged) return;
      if (state.phase === 'answer' && previous.phase === 'question') { sfx('reveal'); return; }
      if (newQuestion) {
        if (state.stage === 'bonus') sfx('bonus');
        else if (roundOf(state) !== null && roundOf(state) > roundOf(previous)) sfx('roundStart');
        else sfx('start');
        return;
      }
      if (gained) { sfx('points'); return; }
      if (joined) { sfx('join'); return; }
      if (!isHost && state.current_player !== previous.current_player && state.current_player === playerName) sfx('turn');
    }

    // -- timer --------------------------------------------------------------
    function tick() {
      var node = byId('timer');
      if (!state || state.phase !== 'question' || !node) return;
      var seconds = Math.max(0, Math.min(state.time_limit, Math.ceil((deadline - Date.now()) / 1000)));
      if (state.timer_waiting) {                // the photo is still loading: the clock has not started
        seconds = state.time_limit;
        var loaded = document.querySelector('#stage-photo img');
        if (loaded && loaded.complete) photoReady();              // in case the load event came too early
      }
      // Shown only while it runs: not while the photo loads, not once time is up.
      var box = node.closest('.timer-container');
      var off = !!state.timer_waiting || seconds === 0;
      if (box) box.classList.toggle('timer-off', off);
      var bar = byId('stage-timer-bar');
      if (bar) {
        bar.classList.toggle('timer-off', off);
        bar.classList.toggle('is-low', seconds <= 5);
        bar.firstChild.style.transform = 'scaleX(' + Math.max(0, Math.min(1, seconds / (state.time_limit || seconds || 1))) + ')';
      }
      if (seconds === shownSeconds) return;
      var first = shownSeconds === null;
      shownSeconds = seconds;
      node.textContent = String(seconds).padStart(2, '0');
      node.classList.toggle('timer-pulsating', seconds <= 5 && seconds > 0);
      node.classList.toggle('error-text', seconds <= 5);
      if (first) return;
      if (state.timer_waiting) return;
      if (seconds === 0) sfx('timerEnd');
      else sfx(seconds <= 5 ? 'timerTick' : 'timerLow');
      // Time is up: one second later the host's page reveals the answer by itself.
      if (seconds === 0 && isHost && autoRevealed !== state.question_seq) {
        autoRevealed = state.question_seq;
        setTimeout(function () {
          if (state.phase === 'question' && state.question_seq === autoRevealed) send('reveal_answer');
        }, 1000);
      }
    }

    // -- server ---------------------------------------------------------------
    function send(action, value) {
      // The host runs the game. A player may only do what the state offers them:
      // pick a tile on their turn (Photo Wall).
      var mine = action === 'pick' && state.can_pick;
      if (busy || !action || (!isHost && !mine)) return;
      busy = true;
      var body = new URLSearchParams({ room_id: roomId, action: action });
      if (value !== undefined) body.set('value', value);
      fetch(actionUrl, { method: 'POST', body: body, headers: { 'Accept': 'application/json' } })
        .then(function (response) { return response.json(); })
        .then(function (data) {
          if (data.game_state) apply(data.game_state);
          if (!data.success && data.message) notify(data.message);
        })
        .catch(function (error) { console.error('Action failed:', error); notify('Network error. Please try again.'); })
        .finally(function () { busy = false; });
    }

    function gameClosed() {
      if (window.gameEnded === 'closed') return;
      window.gameEnded = 'closed';
      clearInterval(pollTimer);
      notify('The game has been ended by the host. | أنهى المضيف اللعبة', function () { window.location.href = '/'; });
    }

    function poll() {
      fetch('/api/game_updates/' + encodeURIComponent(roomId), { headers: { 'Accept': 'application/json' } })
        .then(function (response) {
          if (response.status === 404 || response.status === 403) { gameClosed(); return null; }
          return response.json();
        })
        .then(function (data) {
          if (!data) return;
          if (data.game_state && !busy) apply(data.game_state);
          drawEvents(data.events);
        })
        .catch(function (error) { console.error('Error checking for updates:', error); });
    }

    // -- report a question ----------------------------------------------------
    var reportModal = byId('report-modal');
    var reportForm = byId('report-form');

    function closeReport() { reportModal.style.display = 'none'; }

    function openReport(questionId) {
      reportForm.elements.question_id.value = questionId;
      reportModal.style.display = 'block';
    }

    reportModal.querySelector('.close-modal').addEventListener('click', closeReport);
    reportModal.querySelector('.cancel-report').addEventListener('click', closeReport);
    reportModal.addEventListener('click', function (event) { if (event.target === reportModal) closeReport(); });
    reportForm.addEventListener('submit', function (event) {
      event.preventDefault();
      fetch(reportForm.action, {
        method: 'POST', body: new FormData(reportForm),
        headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' }
      })
        .then(function (response) { return response.json(); })
        .then(function (data) { closeReport(); notify(data.message || 'Question reported. Thank you!'); })
        .catch(function () { closeReport(); notify('Network error. Please try again.'); });
    });

    // -- leaving ----------------------------------------------------------------
    // Players other than the host stay on the page until the game ends or they
    // press Leave Game (PRJ-008).
    var leaving = false;
    var exitBox = byId('game-menu');
    exitBox.addEventListener('click', function (event) { if (event.target.closest('a')) leaving = true; });

    /* The way out of the game: End Game for the host (a POST form that asks
     * for confirmation first), Leave Game for everyone else. */
    function leaveGame() {
      var form = exitBox.querySelector('form');
      var link = exitBox.querySelector('a');
      if (form) { if (form.requestSubmit) form.requestSubmit(); else form.submit(); }
      else if (link) link.click();
    }
    if (!isHost) {
      window.addEventListener('beforeunload', function (event) {
        if (leaving || window.gameEnded) return;
        event.preventDefault();
        event.returnValue = '';
      });
    }

    // -- start ------------------------------------------------------------------
    apply(JSON.parse(stateNode.textContent), true);
    poll();
    pollTimer = setInterval(poll, POLL_MS);
    var tickTimer = setInterval(tick, 250);
    window.addEventListener('pagehide', function () { clearInterval(pollTimer); clearInterval(tickTimer); });
  });
})();
