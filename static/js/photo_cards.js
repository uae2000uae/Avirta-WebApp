/**
 * photo_cards.js - the Photo Cards admin page.
 *
 * 1. Starts an AI generation and follows its progress.
 * 2. Shows the generated cards next to their photos for review.
 * 3. Saves the ticked cards, and deletes saved cards from the library.
 * 4. Category tags fill the Category field; the saved cards filter by category
 *    and points (the counter follows), and a thumbnail opens the photo full size.
 */
(function () {
  'use strict';

  function notify(message, callback) {
    if (typeof showModal === 'function') { showModal(message, callback); }
    else { alert(message); if (callback) callback(); }
  }

  function make(tag, className, text, attrs) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    return node;
  }

  function postJson(url, data) {
    return fetch(url, {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify(data || {})
    }).then(function (response) { return response.json(); });
  }

  document.addEventListener('DOMContentLoaded', function () {
    var page = document.getElementById('photo-cards');
    if (!page) return;
    var form = document.getElementById('photo-generate-form');
    var status = document.getElementById('photo-status');
    var review = document.getElementById('photo-review');
    var list = document.getElementById('photo-review-list');
    var generateButton = document.getElementById('photo-generate-button');
    var saveButton = document.getElementById('photo-save-button');
    var jobId = null;
    var pollTimer = null;

    function say(message, tone) {
      status.hidden = !message;
      status.className = 'status-message ' + (tone || 'status-info');
      status.textContent = message || '';
    }

    // -- one generated card in the review list ---------------------------------
    function questionBlock(title, question) {
      var block = make('div', 'photo-review-question');
      block.appendChild(make('p', '', null)).appendChild(make('strong', '', title + ': '));
      block.firstChild.appendChild(document.createTextNode(question.question));
      block.firstChild.setAttribute('dir', 'auto');
      if (question.options && question.options.length) {
        var options = make('ul', 'photo-review-options');
        question.options.forEach(function (option) {
          options.appendChild(make('li', option === question.correct_answer ? 'is-answer' : '', option, { dir: 'auto' }));
        });
        block.appendChild(options);
      } else {
        block.appendChild(make('p', 'is-answer', question.correct_answer, { dir: 'auto' }));
      }
      if (question.explanation) block.appendChild(make('p', 'muted', question.explanation, { dir: 'auto' }));
      return block;
    }

    function reviewCard(card) {
      var item = make('article', 'photo-review-card');
      item.appendChild(make('img', '', null, { src: card.preview, alt: 'Photo for ' + card.subject, loading: 'lazy' }));
      var body = make('div', 'photo-review-body');
      var head = make('label', 'photo-review-head');
      head.appendChild(make('input', '', null, { type: 'checkbox', checked: 'checked', 'data-index': card.index }));
      head.appendChild(make('strong', '', ' ' + card.subject, { dir: 'auto' }));
      head.appendChild(make('span', 'badge', card.points + ' points'));
      body.appendChild(head);
      body.appendChild(questionBlock('Question', card));
      if (card.bonus) body.appendChild(questionBlock('Bonus', card.bonus));
      if (card.hint) body.appendChild(make('p', '', 'Hint: ' + card.hint, { dir: 'auto' }));
      if (card.ar) {
        var arabic = make('div', 'photo-review-arabic', null, { lang: 'ar', dir: 'rtl' });
        arabic.appendChild(questionBlock('السؤال', card.ar));
        if (card.ar.bonus) arabic.appendChild(questionBlock('السؤال الإضافي', card.ar.bonus));
        if (card.ar.hint) arabic.appendChild(make('p', '', 'تلميح: ' + card.ar.hint));
        body.appendChild(arabic);
      }
      var credit = make('p', 'photo-credit', 'Photo: ' + card.photo.author + ' · ' + card.photo.license + ' · ');
      credit.appendChild(make('a', '', 'source', { href: card.photo.source_url, target: '_blank', rel: 'noopener noreferrer' }));
      body.appendChild(credit);
      item.appendChild(body);
      return item;
    }

    function showReview(job) {
      list.replaceChildren();
      (job.cards || []).forEach(function (card) { list.appendChild(reviewCard(card)); });
      review.hidden = !(job.cards || []).length;
    }

    // -- generation --------------------------------------------------------------
    function follow() {
      fetch(page.dataset.jobUrl.replace('JOB', encodeURIComponent(jobId)), { headers: { 'Accept': 'application/json' } })
        .then(function (response) { return response.json(); })
        .then(function (data) {
          if (!data.ok) { stop(); say(data.error || 'The job was lost.', 'status-error'); return; }
          var job = data.job;
          if (job.status === 'running') { say(job.percent + '% · ' + job.stage); return; }
          stop();
          if (job.status === 'error') { say(job.error || 'The generation stopped.', 'status-error'); return; }
          say(job.stage, 'status-success');
          showReview(job);
        })
        .catch(function () { /* keep polling: a single failed request is not the end */ });
    }

    function stop() {
      clearInterval(pollTimer);
      pollTimer = null;
      generateButton.disabled = false;
    }

    form.addEventListener('submit', function (event) {
      event.preventDefault();
      var data = new FormData(form);
      generateButton.disabled = true;
      review.hidden = true;
      say('Starting…');
      postJson(page.dataset.generateUrl, {
        category: data.get('category'), subjects: data.get('subjects'), count: parseInt(data.get('count'), 10),
        points: data.get('points')
      }).then(function (answer) {
        if (!answer.ok && !answer.job_id) { stop(); say(answer.error || 'Could not start.', 'status-error'); return; }
        jobId = answer.job_id;
        pollTimer = setInterval(follow, 1500);
      }).catch(function () { stop(); say('Network error. Please try again.', 'status-error'); });
    });

    // -- category tags: one at a time, its name goes into the Category field -------------
    var categoryField = form.elements.category;
    form.addEventListener('change', function (event) {
      if (event.target.name === 'topic_pick') categoryField.value = event.target.value;
    });
    categoryField.addEventListener('input', function () {
      form.querySelectorAll('input[name="topic_pick"]').forEach(function (tag) {
        tag.checked = tag.value === categoryField.value;
      });
    });

    // -- the saved cards: filters, counter, photo at full size ---------------------------
    var table = document.getElementById('photo-card-table');
    var counter = document.getElementById('photo-card-count');
    var byCategory = document.getElementById('photo-filter-category');
    var byPoints = document.getElementById('photo-filter-points');
    var emptyNote = document.getElementById('photo-filter-empty');

    function applyFilters() {
      if (!table) return;
      var rows = Array.from(table.tBodies[0].rows);
      var shown = 0;
      rows.forEach(function (row) {
        var match = (!byCategory.value || row.dataset.category === byCategory.value)
          && (!byPoints.value || row.dataset.points === byPoints.value);
        row.hidden = !match;
        if (match) shown += 1;
      });
      var filtered = byCategory.value || byPoints.value;
      counter.textContent = filtered ? shown + ' of ' + rows.length : String(rows.length);
      emptyNote.hidden = shown > 0;
    }
    if (table) {
      byCategory.addEventListener('change', applyFilters);
      byPoints.addEventListener('change', applyFilters);
      applyFilters();
    }

    var dialog = document.getElementById('photo-dialog');
    if (dialog) {
      var dialogImage = document.getElementById('photo-dialog-image');
      document.getElementById('photo-dialog-close').addEventListener('click', function () { dialog.close(); });
      dialog.addEventListener('click', function (event) { if (event.target === dialog) dialog.close(); });
      dialog.addEventListener('close', function () { dialogImage.removeAttribute('src'); });
      page.addEventListener('click', function (event) {
        var thumb = event.target.closest('[data-photo-src]');
        if (!thumb) return;
        dialogImage.src = thumb.dataset.photoSrc;
        dialogImage.alt = 'Photo of ' + thumb.dataset.photoTitle;
        document.getElementById('photo-dialog-title').textContent = thumb.dataset.photoTitle;
        dialog.showModal();
      });
    }

    // -- saving and deleting ---------------------------------------------------------
    saveButton.addEventListener('click', function () {
      var indexes = Array.from(list.querySelectorAll('input[data-index]:checked')).map(function (box) {
        return parseInt(box.dataset.index, 10);
      });
      if (!indexes.length) { notify('Tick at least one card to save.'); return; }
      saveButton.disabled = true;
      postJson(page.dataset.saveUrl, { job_id: jobId, indexes: indexes, category: form.elements.category.value })
        .then(function (answer) {
          saveButton.disabled = false;
          if (!answer.ok) { notify(answer.error || 'Could not save the cards.'); return; }
          notify('Saved ' + answer.saved.length + ' photo card(s).', function () { window.location.reload(); });
        })
        .catch(function () { saveButton.disabled = false; notify('Network error. Please try again.'); });
    });

    page.addEventListener('click', function (event) {
      var button = event.target.closest('[data-delete-card]');
      if (!button) return;
      var cardId = button.getAttribute('data-delete-card');
      // Two clicks delete: the first arms the button, so nothing is deleted by accident.
      if (button.dataset.armed !== '1') {
        button.dataset.armed = '1';
        button.textContent = 'Delete for good?';
        setTimeout(function () { button.dataset.armed = ''; button.textContent = 'Delete'; }, 4000);
        return;
      }
      button.disabled = true;
      postJson(page.dataset.deleteUrl.replace('CARD', encodeURIComponent(cardId)))
        .then(function (answer) {
          if (!answer.ok) { button.disabled = false; notify(answer.error || 'Could not delete the card.'); return; }
          var row = page.querySelector('tr[data-card="' + cardId + '"]');
          if (row) row.remove();
          applyFilters();
        })
        .catch(function () { button.disabled = false; notify('Network error. Please try again.'); });
    });
  });
})();
