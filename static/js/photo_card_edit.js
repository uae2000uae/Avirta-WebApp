/**
 * photo_card_edit.js - the photo card edit page.
 *
 * 1. A question's type shows only the fields that type uses (options, True/False, written answer).
 * 2. The bonus fields show while "This card has a bonus question" is ticked.
 * 3. The frame shows the first zoomed view: drag it (mouse, touch or pen), click the
 *    photo to move it there, or use the arrow keys on it (Shift moves further).
 *    A category that starts zoomed out shows the whole photo: the frame then covers
 *    it all and cannot move; this follows the Category field as it is typed.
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
    var note = document.getElementById('photo-full-view-note');
    var categoryField = document.getElementById('category');
    var fullViewNames = JSON.parse(picker.dataset.fullViewNames || '[]');
    var drag = null;   // while dragging: where in the frame it was grabbed

    function fullView() { return picker.classList.contains('is-full-view'); }
    function current() { return { x: parseFloat(fx.value) || 0, y: parseFloat(fy.value) || 0 }; }
    // Keep the zoomed view inside the photo: its centre stays at least 1/6 from each edge.
    function clamp(value) { return Math.min(0.83, Math.max(0.17, value)); }

    function place() {
      var point = fullView() ? { x: 0.5, y: 0.5 } : current();
      box.style.left = point.x * 100 + '%';
      box.style.top = point.y * 100 + '%';
    }

    function setFocus(x, y) {
      fx.value = clamp(x).toFixed(2);
      fy.value = clamp(y).toFixed(2);
      place();
    }

    function pointerAt(event) {
      var rect = picker.getBoundingClientRect();
      return { x: (event.clientX - rect.left) / rect.width, y: (event.clientY - rect.top) / rect.height };
    }

    // Grab the frame to move it as it is; press elsewhere on the photo to bring it there.
    picker.addEventListener('pointerdown', function (event) {
      if (fullView() || event.button !== 0) return;
      var point = pointerAt(event);
      if (event.target === box) {
        var now = current();
        drag = { dx: point.x - now.x, dy: point.y - now.y };
      } else {
        drag = { dx: 0, dy: 0 };
        setFocus(point.x, point.y);
      }
      picker.setPointerCapture(event.pointerId);
      picker.classList.add('is-dragging');
      box.focus({ preventScroll: true });
      event.preventDefault();
    });
    picker.addEventListener('pointermove', function (event) {
      if (!drag) return;
      var point = pointerAt(event);
      setFocus(point.x - drag.dx, point.y - drag.dy);
    });
    function endDrag() {
      drag = null;
      picker.classList.remove('is-dragging');
    }
    picker.addEventListener('pointerup', endDrag);
    picker.addEventListener('pointercancel', endDrag);

    box.addEventListener('keydown', function (event) {
      var steps = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
      var step = steps[event.key];
      if (!step || fullView()) return;
      var size = event.shiftKey ? 0.05 : 0.01;
      var now = current();
      setFocus(now.x + step[0] * size, now.y + step[1] * size);
      event.preventDefault();
    });

    // The frame is off while the Category field names a category that starts zoomed out.
    // The saved zoom point is kept as it is (the fields are read-only, not cleared).
    function followCategory() {
      var off = fullViewNames.indexOf(categoryField.value.trim().toLowerCase()) !== -1;
      picker.classList.toggle('is-full-view', off);
      note.hidden = !off;
      document.getElementById('photo-focus-help').hidden = off;
      fx.readOnly = off;
      fy.readOnly = off;
      box.tabIndex = off ? -1 : 0;
      place();
    }
    categoryField.addEventListener('input', followCategory);
    followCategory();

    fx.addEventListener('input', place);
    fy.addEventListener('input', place);
  });
})();
