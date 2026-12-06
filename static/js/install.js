/* Install Avirta as an app on a phone.
 *
 * Any element with data-action="install-app" is an install button. It stays
 * hidden until installing is possible:
 *   - Android (Chrome, Edge, Samsung): the browser offers its own install
 *     prompt; the button opens it.
 *   - iPhone and iPad: there is no prompt, so the button explains the two taps
 *     (Share, then Add to Home Screen) in a pop-up at the bottom.
 * It is hidden again once Avirta runs as an installed app. */
(function () {
  'use strict';

  if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')) {
    window.addEventListener('load', function () { navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () {}); });
  }

  var prompt = null;
  var standalone = (window.matchMedia && matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  var ua = navigator.userAgent || '';
  var apple = /iphone|ipad|ipod/i.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

  function buttons() { return document.querySelectorAll('[data-action="install-app"]'); }
  function show(on) {
    buttons().forEach(function (b) {
      b.hidden = !on;
      var wrap = b.closest('[data-install-wrap]');
      if (wrap) wrap.hidden = !on;
    });
  }
  function refresh() { show(!standalone && (!!prompt || apple)); }

  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();          // keep it for the button instead of the browser's own bar
    prompt = e;
    refresh();
  });
  window.addEventListener('appinstalled', function () { prompt = null; standalone = true; refresh(); });

  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-action="install-app"]');
    if (!b) return;
    if (prompt) {
      prompt.prompt();
      prompt.userChoice.then(function () { prompt = null; refresh(); });
    } else if (apple && window.AvirtaToast) {
      window.AvirtaToast('<span class="bi bi-lines"><span class="bi-en">To install: tap Share, then “Add to Home Screen”.</span><br>' +
        '<span class="bi-ar" lang="ar" dir="rtl">للتثبيت: اضغط على «مشاركة» ثم «إضافة إلى الشاشة الرئيسية».</span></span>', 8000);
    }
  });

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', refresh); else refresh();
})();
