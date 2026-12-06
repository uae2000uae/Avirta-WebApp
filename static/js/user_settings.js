/* The user settings page: its tabs, the three inner tabs of Question
   Management, and the request form. The open tabs are remembered, and a link
   such as /settings#usage opens that tab (and the tab it sits in). */
(function () {
  'use strict';
  var KEY = 'avirta-settings-tab', SUBKEY = 'avirta-settings-subtab';
  var page = document.querySelector('.user-settings');
  if (!page) { return; }
  var buttons = page.querySelectorAll(':scope > .tab-nav .tab-button');
  var panes = page.querySelectorAll(':scope > .section > .tab-pane');
  var sub = page.querySelector('.settings-subtabs');
  var subButtons = sub ? sub.querySelectorAll(':scope > .tab-nav .tab-button') : [];
  var subPanes = sub ? sub.querySelectorAll(':scope > .tab-pane') : [];

  function store(key, value) { try { localStorage.setItem(key, value); } catch (e) {} }
  function stored(key) { try { return localStorage.getItem(key) || ''; } catch (e) { return ''; } }

  function pick(list, paneList, attribute, id) {
    var found = false;
    paneList.forEach(function (p) { if (p.id === id) { found = true; } });
    if (!found) { return false; }
    list.forEach(function (b) {
      var on = b.getAttribute(attribute) === id;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    paneList.forEach(function (p) { p.classList.toggle('active', p.id === id); });
    return true;
  }

  function show(id, remember) {
    if (pick(subButtons, subPanes, 'data-subtab', id)) {      // an inner tab: open its parent too
      pick(buttons, panes, 'data-tab', 'questions');
      if (remember) { store(KEY, 'questions'); store(SUBKEY, id); }
      return;
    }
    if (pick(buttons, panes, 'data-tab', id) && remember) { store(KEY, id); }
  }

  buttons.forEach(function (b) {
    b.addEventListener('click', function () { show(b.getAttribute('data-tab'), true); });
  });
  subButtons.forEach(function (b) {
    b.addEventListener('click', function () { show(b.getAttribute('data-subtab'), true); });
  });

  var wanted = (location.hash || '').slice(1);
  if (wanted) {
    show(wanted, true);
  } else {
    show(stored(SUBKEY) || 'requests', false);
    show(stored(KEY) || 'general', false);
  }
  window.addEventListener('hashchange', function () { show((location.hash || '').slice(1), true); });

  var kind = document.getElementById('request-kind');
  if (kind) {
    var fit = function () {
      document.querySelectorAll('[data-request-kind]').forEach(function (row) {
        row.hidden = row.getAttribute('data-request-kind') !== kind.value;
      });
    };
    kind.addEventListener('change', fit);
    fit();
  }
})();
