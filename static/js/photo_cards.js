/**
 * photo_cards.js - the Photo Cards admin page.
 *
 * 1. Starts an AI generation and follows its progress.
 * 2. Shows the generated cards next to their photos for review.
 * 3. Saves the ticked cards (to the category they were made for), and deletes
 *    saved cards from the library.
 * 4. The generator's category is one chip: "New category" (its name fields show)
 *    or an existing one. The saved cards filter by category and points (the
 *    counter follows). Each card is one row; a click or Enter on it opens its
 *    details row (photo, both languages, bonus), and the photo there opens full size.
 * 5. A category's "Cards" button opens the Questions tab filtered to it; its
 *    "Add cards" button (and the one beside the filters) opens the AI Generator
 *    with that category picked.
 * The tabs themselves are run by charts.js (.qb-tabs).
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
    var saveTarget = document.getElementById('photo-save-target');
    var jobId = null;
    var pollTimer = null;
    var nameWarning = false;

    function say(message, tone) {
      status.hidden = !message;
      status.className = 'status-message ' + (tone || 'status-info');
      status.textContent = message || '';
      nameWarning = false;
    }

    // The "type a name" warning goes once a category is picked; a job's own message stays.
    function clearNameWarning() {
      if (nameWarning) say('');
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
          saveTarget.textContent = job.category || '';
          showReview(job);
        })
        .catch(function () { /* keep polling: a single failed request is not the end */ });
    }

    function stop() {
      clearInterval(pollTimer);
      pollTimer = null;
      generateButton.disabled = false;
    }

    // -- the category: "New category" (typed name) or one existing category ----------------
    var categoryField = form.elements.category;
    var countField = form.elements.count;

    function pickedTopic() {
      return form.querySelector('input[name="topic_pick"]:checked');
    }

    // The name fields belong to "New category" only.
    function syncNewCategory() {
      var picked = pickedTopic();
      var isNew = !picked || !picked.value;
      form.querySelectorAll('[data-new-category]').forEach(function (node) { node.hidden = !isNew; });
    }
    form.addEventListener('change', function (event) {
      if (event.target.name === 'topic_pick') { syncNewCategory(); clearNameWarning(); }
    });
    syncNewCategory();

    // Opens the AI Generator tab with an existing category picked, ready to generate.
    function openGenerator(categoryId) {
      var chip = categoryId && form.querySelector('input[name="topic_pick"][data-category-id="' + categoryId + '"]');
      if (chip) chip.checked = true;
      syncNewCategory();
      clearNameWarning();
      document.getElementById('photo-tab-generator').click();
      form.scrollIntoView({ block: 'start' });
      (generateButton.disabled ? countField : generateButton).focus();
    }

    page.addEventListener('click', function (event) {
      var add = event.target.closest('[data-add-category]');
      if (add) openGenerator(add.getAttribute('data-add-category'));
    });

    form.addEventListener('submit', function (event) {
      event.preventDefault();
      var data = new FormData(form);
      var picked = pickedTopic();
      var category = (picked && picked.value) || String(data.get('category') || '').trim();
      if (!category) {
        say('Type a name for the new category, or pick an existing one.', 'status-error');
        nameWarning = true;
        categoryField.focus();
        return;
      }
      var max = parseInt(countField.max, 10);
      var count = Math.min(max, Math.max(1, parseInt(data.get('count'), 10) || parseInt(countField.dataset.default, 10)));
      countField.value = count;
      generateButton.disabled = true;
      review.hidden = true;
      say('Starting…');
      postJson(page.dataset.generateUrl, {
        category: category, category_ar: picked && picked.value ? '' : data.get('category_ar'),
        subjects: data.get('subjects'), count: count, points: data.get('points')
      }).then(function (answer) {
        if (!answer.ok && !answer.job_id) { stop(); say(answer.error || 'Could not start.', 'status-error'); return; }
        jobId = answer.job_id;
        pollTimer = setInterval(follow, 1500);
      }).catch(function () { stop(); say('Network error. Please try again.', 'status-error'); });
    });

    // -- the saved cards: filters, counter, photo at full size ---------------------------
    var table = document.getElementById('photo-card-table');
    var counter = document.getElementById('photo-card-count');
    var byCategory = document.getElementById('photo-filter-category');
    var byPoints = document.getElementById('photo-filter-points');
    var emptyNote = document.getElementById('photo-filter-empty');
    var addFiltered = document.getElementById('photo-add-filtered');

    function detailsOf(row) {
      return document.getElementById(row.getAttribute('aria-controls'));
    }

    // A card's details row shows only while its row is shown and opened.
    function syncDetails(row) {
      var details = detailsOf(row);
      if (details) details.hidden = row.hidden || row.getAttribute('aria-expanded') !== 'true';
    }

    function applyFilters() {
      if (!table) return;
      var rows = Array.from(table.querySelectorAll('tr[data-card]'));
      var shown = 0;
      rows.forEach(function (row) {
        var match = (!byCategory.value || row.dataset.category === byCategory.value)
          && (!byPoints.value || row.dataset.points === byPoints.value);
        row.hidden = !match;
        syncDetails(row);
        if (match) shown += 1;
      });
      var filtered = byCategory.value || byPoints.value;
      counter.textContent = filtered ? shown + ' of ' + rows.length : String(rows.length);
      emptyNote.hidden = shown > 0;
      addFiltered.hidden = !byCategory.value;
    }
    function toggleRow(row) {
      row.setAttribute('aria-expanded', row.getAttribute('aria-expanded') === 'true' ? 'false' : 'true');
      syncDetails(row);
    }

    if (table) {
      byCategory.addEventListener('change', applyFilters);
      byPoints.addEventListener('change', applyFilters);
      addFiltered.addEventListener('click', function () { openGenerator(byCategory.value); });
      applyFilters();
      // The row opens and closes its details, except when an action (edit, delete) is clicked.
      table.addEventListener('click', function (event) {
        var row = event.target.closest('tr[data-card]');
        if (!row || event.target.closest('a, button')) return;
        toggleRow(row);
      });
      table.addEventListener('keydown', function (event) {
        if ((event.key !== 'Enter' && event.key !== ' ') || !event.target.matches('tr[data-card]')) return;
        event.preventDefault();
        toggleRow(event.target);
      });
    }

    page.addEventListener('click', function (event) {
      var show = event.target.closest('[data-show-category]');
      if (!show || !table) return;
      byCategory.value = show.getAttribute('data-show-category');
      byPoints.value = '';
      applyFilters();
      var tab = document.getElementById('photo-tab-questions');
      tab.click();
      tab.focus();
    });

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
      postJson(page.dataset.saveUrl, { job_id: jobId, indexes: indexes })   // the job knows its category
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
      // Two clicks delete: the first arms the icon ("Delete?"), so nothing is deleted by accident.
      if (button.dataset.armed !== '1') {
        var icon = button.innerHTML;
        button.dataset.armed = '1';
        button.classList.add('is-armed');
        button.textContent = 'Delete?';
        setTimeout(function () {
          button.dataset.armed = '';
          button.classList.remove('is-armed');
          button.innerHTML = icon;
        }, 4000);
        return;
      }
      button.disabled = true;
      postJson(page.dataset.deleteUrl.replace('CARD', encodeURIComponent(cardId)))
        .then(function (answer) {
          if (!answer.ok) { button.disabled = false; notify(answer.error || 'Could not delete the card.'); return; }
          var row = page.querySelector('tr[data-card="' + cardId + '"]');
          if (row) { var details = detailsOf(row); if (details) details.remove(); row.remove(); }
          applyFilters();
        })
        .catch(function () { button.disabled = false; notify('Network error. Please try again.'); });
    });
  });
})();
