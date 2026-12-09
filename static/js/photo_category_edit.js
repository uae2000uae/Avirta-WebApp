/**
 * photo_category_edit.js - the photo category edit page.
 *
 * The "zoomed in / zoomed out by default" choice only applies when the
 * category has no Zoom Out help. While Zoom Out is ticked, the choice is
 * locked on "Zoomed in"; unticking it lets the admin pick.
 */
(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', function () {
    var zoomOut = document.getElementById('cat-zoom-out');
    var zoomedIn = document.getElementById('cat-start-in');
    var zoomedOut = document.getElementById('cat-start-out');
    if (!zoomOut || !zoomedIn || !zoomedOut) return;
    function sync() {
      var locked = zoomOut.checked;
      if (locked) zoomedIn.checked = true;
      zoomedIn.disabled = locked;
      zoomedOut.disabled = locked;
    }
    zoomOut.addEventListener('change', sync);
    sync();
  });
})();
