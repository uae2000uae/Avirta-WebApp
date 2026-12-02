/**
 * photo_card_edit.js - the photo card edit page.
 *
 * 1. A question's type shows only the fields that type uses (options, True/False, written answer).
 * 2. The bonus fields show while "This card has a bonus question" is ticked.
 * 3. Clicking the photo sets the zoom point; the box shows the first zoomed view.
 */
(function () {
  'use strict';

  document.addEventListener('DOMContentLoaded', function () {
    var form = document.getElementById('photo-edit-form');
    if (!form) return;

    function showType(select) {
      var scope = select.dataset.typeSelect;
      form.querySelectorAll('[data-type-scope="' + scope + '"] [data-for-type]').forEach(function (block) {
        block.hidden = block.dataset.forType !== select.value;
      });
    }
    form.querySelectorAll('[data-type-select]').forEach(function (select) {
      select.addEventListener('change', function () { showType(select); });
      showType(select);
    });

    var hasBonus = document.getElementById('has_bonus');
    var bonusFields = document.getElementById('bonus-fields');
    hasBonus.addEventListener('change', function () { bonusFields.hidden = !hasBonus.checked; });

    var picker = document.getElementById('photo-focus-picker');
    var box = document.getElementById('photo-focus-box');
    var fx = document.getElementById('focus_x');
    var fy = document.getElementById('focus_y');
    function place() {
      box.style.left = (parseFloat(fx.value) || 0) * 100 + '%';
      box.style.top = (parseFloat(fy.value) || 0) * 100 + '%';
    }
    picker.addEventListener('click', function (event) {
      var rect = picker.getBoundingClientRect();
      // Keep the zoomed view inside the photo: its centre stays at least 1/6 from each edge.
      var x = Math.min(0.83, Math.max(0.17, (event.clientX - rect.left) / rect.width));
      var y = Math.min(0.83, Math.max(0.17, (event.clientY - rect.top) / rect.height));
      fx.value = x.toFixed(2);
      fy.value = y.toFixed(2);
      place();
    });
    fx.addEventListener('input', place);
    fy.addEventListener('input', place);
  });
})();
