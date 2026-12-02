/**
 * category_availability.js - create-room forms (same behaviour as the
 * Knowledge Columns form). Works with static/js/setup_form.js, which shows
 * the "n / max selected" counter and the tag filter.
 *
 * 1. Disables the categories that do not have enough questions for the
 *    selected question types (asks /api/fastest/category_availability).
 * 2. Stops the host selecting more categories than the form's
 *    data-max-categories.
 */
(function () {
  'use strict';

  function selectedValues(name) {
    return Array.from(document.querySelectorAll('input[name="' + name + '"]:checked')).map(function (n) { return n.value; });
  }

  function labelFor(checkbox) {
    return document.querySelector('label[for="' + checkbox.id + '"]');
  }

  function enforceMaxCategories() {
    var form = document.querySelector('form[data-max-categories]');
    if (!form) return;
    var max = parseInt(form.getAttribute('data-max-categories'), 10) || 7;
    if (window.AvirtaSetup) window.AvirtaSetup.refresh(form);
    var full = document.querySelectorAll('input[name="categories"]:checked').length >= max;
    document.querySelectorAll('input[name="categories"]:not(:checked)').forEach(function (checkbox) {
      var label = labelFor(checkbox);
      var unavailable = label && label.classList.contains('disabled');
      checkbox.disabled = full || unavailable;
    });
  }

  function updateCategoryAvailability() {
    var params = new URLSearchParams();
    var types = selectedValues('question_types');
    if (types.length) params.set('question_types', types.join(','));
    // A game that sets its own board size (Photo Wall: photos per category).
    var size = document.querySelector('[name="tiles"]');
    if (size && size.value) params.set('per_category', size.value);
    // A game played in one language (Photo Wall): only cards in that language count.
    var language = document.querySelector('[name="language"]:checked') || document.querySelector('select[name="language"]');
    if (language && language.value) params.set('language', language.value);

    var form = document.querySelector('form[data-max-categories]');
    var address = (form && form.getAttribute('data-availability-url')) || '/api/fastest/category_availability';
    fetch(address + '?' + params.toString())
      .then(function (response) { return response.json(); })
      .then(function (data) {
        var required = data.required_per_category || 10;
        var availability = data.categories || {};
        document.querySelectorAll('input[name="categories"]').forEach(function (checkbox) {
          var info = availability[checkbox.value] || { count: 0, enough: false };
          var label = labelFor(checkbox);
          if (!info.enough) checkbox.checked = false;
          checkbox.disabled = !info.enough;
          if (label) {
            label.classList.toggle('disabled', !info.enough);
            label.title = info.enough ? '' : 'Not enough questions for selected filters (has ' + info.count + ', needs ' + required + ')';
          }
        });
        enforceMaxCategories();
      })
      .catch(function () { /* keep the current state */ });
  }

  document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('input[name="question_types"], [name="tiles"], [name="language"]').forEach(function (input) {
      input.addEventListener('change', updateCategoryAvailability);
    });
    document.querySelectorAll('input[name="categories"]').forEach(function (input) {
      input.addEventListener('change', enforceMaxCategories);
    });
    updateCategoryAvailability();
  });
})();
