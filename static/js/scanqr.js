/* Scan the join QR code with the phone's camera (templates/Player/join_room.html).
 *
 * A button marked [data-scan-qr] opens the rear camera in a centred pop-up and
 * reads the QR code on the host's screen (templates/_qr_tab.html), which holds
 * this site's own join address: <site>/join_room?room=<Room ID>.
 *
 *   data-join-url   the join page's address (the scanned Room ID is added to it)
 *   data-target     id of the Room ID field, filled in with what was scanned
 *   data-decoder    address of the self-hosted reader (vendor/jsQR.js), loaded
 *                   only when the browser has no QR reader of its own
 *
 * Only a code for this site, or a bare Room ID, is accepted. The page never
 * goes to the scanned text itself: the Room ID is taken out of it, checked,
 * and the address is built again from data-join-url. Scanned text is never
 * shown either; every message is one of the fixed texts below.
 *
 * The camera is released when the pop-up closes, after a good scan and when
 * the page is hidden. Typing the Room ID always stays possible.
 */
(function (root) {
  'use strict';

  /* A Room ID as the games make it: 8 hex digits, most with the game's name
   * in front (room_, fastest_, survival_, ladder_, photowall_; The Hive: none). */
  var BARE_CODE = /^(?:[a-z]{2,12}_)?[0-9a-f]{8}$/;
  /* Inside this site's own join address any plain Room ID may be carried;
   * the server then says whether that game exists. */
  var ROOM_ID = /^[A-Za-z0-9_-]{1,64}$/;
  var MAX_TEXT = 300;

  /* The Room ID a scanned text stands for, or '' when the text is not ours.
   *   host      this site's host (location.host)
   *   joinPath  the join page's path (default /join_room) */
  function roomFromScan(text, host, joinPath) {
    text = String(text === undefined || text === null ? '' : text).trim();
    if (!text || text.length > MAX_TEXT) return '';
    if (BARE_CODE.test(text)) return text;
    var url;
    try { url = new URL(text); } catch (e) { return ''; }
    /* http or https on this very host. The scheme is not compared: the address
     * that is opened is built from this page, never taken from the code. */
    if (url.protocol !== 'https:' && url.protocol !== 'http:') return '';
    if (!host || url.host !== host || url.username || url.password) return '';
    var id = '';
    if (url.pathname === (joinPath || '/join_room')) {
      id = url.searchParams.get('room') || '';
    } else {
      var seats = /^\/join\/([^\/]+)\/?$/.exec(url.pathname);
      if (seats) { try { id = decodeURIComponent(seats[1]); } catch (e) { id = ''; } }
    }
    return ROOM_ID.test(id) ? id : '';
  }

  if (typeof module === 'object' && module.exports) module.exports = { roomFromScan: roomFromScan };
  if (typeof document === 'undefined') return;

  var TEXT = {
    title: 'Scan the QR code | امسح رمز QR',
    hint: 'Point the camera at the QR code on the host\'s screen. | وجّه الكاميرا نحو رمز QR على شاشة المضيف.',
    close: 'Close | إغلاق',
    insecure: 'The camera only works on a secure (https) page. Type the Room ID instead. | الكاميرا تعمل فقط في صفحة آمنة (https). اكتب رقم الغرفة.',
    denied: 'The camera was not allowed. Type the Room ID instead. | لم يُسمح باستخدام الكاميرا. اكتب رقم الغرفة.',
    noCamera: 'No camera was found. Type the Room ID instead. | لم يُعثر على كاميرا. اكتب رقم الغرفة.',
    failed: 'The camera could not be opened. Type the Room ID instead. | تعذّر فتح الكاميرا. اكتب رقم الغرفة.',
    noReader: 'This browser cannot read QR codes. Type the Room ID instead. | هذا المتصفح لا يقرأ رموز QR. اكتب رقم الغرفة.',
    foreign: 'This QR code is not for an Avirta game. | رمز QR هذا ليس للعبة في Avirta.'
  };
  var SCAN_EVERY_MS = 150;
  var SAME_REFUSAL_MS = 4000;      // the same foreign code held in view: say it once, not every frame
  var FRAME_MAX = 480;             // the longer side of the frame handed to jsQR

  function say(message) { if (root.AvirtaToast) root.AvirtaToast(message); }
  function bi(text) { return root.AvirtaBi ? root.AvirtaBi.node(text) : document.createTextNode(text); }

  var scan = null;                 // the open pop-up: {button, wrap, video, stream, timer, read, native}
  var lastRefused = { text: '', at: 0 };

  function stopStream(stream) {
    if (stream) stream.getTracks().forEach(function (track) { track.stop(); });
  }

  /* -- the readers ----------------------------------------------------------- */
  var jsqrLoading = null;
  function loadJsQR(src) {
    if (root.jsQR) return Promise.resolve(root.jsQR);
    if (!src) return Promise.reject(new Error('no reader'));
    if (!jsqrLoading) {
      jsqrLoading = new Promise(function (resolve, reject) {
        var script = document.createElement('script');
        script.src = src;
        script.onload = function () { if (root.jsQR) resolve(root.jsQR); else reject(new Error('no reader')); };
        script.onerror = function () { jsqrLoading = null; script.remove(); reject(new Error('no reader')); };
        document.head.appendChild(script);
      });
    }
    return jsqrLoading;
  }

  function jsqrReader(src) {
    return loadJsQR(src).then(function (jsQR) {
      var canvas = document.createElement('canvas');
      var ctx = canvas.getContext('2d', { willReadFrequently: true });
      return function (video) {
        var scale = Math.min(1, FRAME_MAX / Math.max(video.videoWidth, video.videoHeight));
        var w = Math.max(1, Math.round(video.videoWidth * scale));
        var h = Math.max(1, Math.round(video.videoHeight * scale));
        if (canvas.width !== w) canvas.width = w;
        if (canvas.height !== h) canvas.height = h;
        ctx.drawImage(video, 0, 0, w, h);
        var found = jsQR(ctx.getImageData(0, 0, w, h).data, w, h, { inversionAttempts: 'dontInvert' });
        return Promise.resolve(found && found.data ? found.data : '');
      };
    });
  }

  function nativeReader() {
    if (!('BarcodeDetector' in root) || !root.BarcodeDetector.getSupportedFormats) return Promise.resolve(null);
    return root.BarcodeDetector.getSupportedFormats().then(function (formats) {
      if (formats.indexOf('qr_code') < 0) return null;
      var detector = new root.BarcodeDetector({ formats: ['qr_code'] });
      return function (video) {
        return detector.detect(video).then(function (codes) { return codes.length ? codes[0].rawValue : ''; });
      };
    }).catch(function () { return null; });
  }

  /* The browser's own reader when it has one for QR codes, else jsQR. */
  function pickReader(state) {
    return nativeReader().then(function (read) {
      if (read) { state.native = true; return read; }
      return jsqrReader(state.button.getAttribute('data-decoder'));
    });
  }

  /* -- the pop-up ------------------------------------------------------------- */
  function close() {
    var state = scan;
    if (!state) return;
    scan = null;
    clearTimeout(state.timer);
    stopStream(state.stream);
    state.video.srcObject = null;
    document.removeEventListener('keydown', state.onKey, true);
    state.wrap.remove();
    if (state.button.focus) state.button.focus();
  }

  function fail(state, message) {
    if (scan === state) close();
    say(message);
  }

  function cameraMessage(error) {
    var name = error && error.name;
    if (name === 'NotAllowedError' || name === 'SecurityError' || name === 'PermissionDeniedError') return TEXT.denied;
    if (name === 'NotFoundError' || name === 'OverconstrainedError' || name === 'DevicesNotFoundError') return TEXT.noCamera;
    return TEXT.failed;
  }

  /* What a read code leads to: this site's game, or a refusal. */
  function handle(text, button) {
    button = button || (scan && scan.button) || document.querySelector('[data-scan-qr]');
    if (!button) return false;
    var joinUrl = new URL(button.getAttribute('data-join-url') || '/join_room', root.location.href);
    var room = roomFromScan(text, root.location.host, joinUrl.pathname);
    if (!room) {
      var now = Date.now();
      if (text !== lastRefused.text || now - lastRefused.at > SAME_REFUSAL_MS) say(TEXT.foreign);
      lastRefused = { text: text, at: now };
      return false;
    }
    close();
    var field = document.getElementById(button.getAttribute('data-target') || '');
    if (field) field.value = room;
    joinUrl.search = '?room=' + encodeURIComponent(room);
    joinUrl.hash = '';
    root.location.assign(joinUrl.href);
    return true;
  }

  function watch(state) {
    function again() { if (scan === state) state.timer = setTimeout(tick, SCAN_EVERY_MS); }
    function tick() {
      if (scan !== state) return;
      var video = state.video;
      if (video.readyState < 2 || !video.videoWidth) { again(); return; }
      var reading;
      try { reading = state.read(video); } catch (e) { reading = Promise.reject(e); }
      reading.then(function (text) {
        if (scan !== state) return;
        if (text) handle(text, state.button);
        again();
      }, function () {
        if (scan !== state) return;
        if (!state.native) { again(); return; }          // one bad frame: try the next
        state.native = false;                            // the browser's reader broke: use jsQR
        jsqrReader(state.button.getAttribute('data-decoder')).then(function (read) {
          state.read = read;
          again();
        }, function () { fail(state, TEXT.noReader); });
      });
    }
    tick();
  }

  function open(button) {
    if (scan) return;
    if (!root.isSecureContext) { say(TEXT.insecure); return; }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { say(TEXT.noCamera); return; }

    var wrap = document.createElement('div');
    wrap.className = 'modal confirm-dialog scan-dialog';
    wrap.style.display = 'block';
    var titleId = 'scan-title-' + Date.now();
    wrap.innerHTML =
      '<div class="modal-content" role="dialog" aria-modal="true" aria-labelledby="' + titleId + '">' +
        '<h2 class="confirm-title" id="' + titleId + '"></h2>' +
        '<video class="scan-video" playsinline muted autoplay></video>' +
        '<p class="muted scan-hint"></p>' +
        '<div class="form-actions"><button type="button" class="button secondary" data-scan-close></button></div>' +
      '</div>';
    wrap.querySelector('.confirm-title').appendChild(bi(TEXT.title));
    wrap.querySelector('.scan-hint').appendChild(bi(TEXT.hint));
    var closeButton = wrap.querySelector('[data-scan-close]');
    closeButton.appendChild(bi(TEXT.close));
    var video = wrap.querySelector('video');
    video.muted = true;

    var state = { button: button, wrap: wrap, video: video, stream: null, timer: 0, read: null, native: false };
    state.onKey = function (e) {
      if (e.key === 'Escape') { e.preventDefault(); close(); }
      if (e.key === 'Tab') { e.preventDefault(); closeButton.focus(); }     // the one control in the pop-up
    };
    closeButton.addEventListener('click', close);
    wrap.addEventListener('click', function (e) { if (e.target === wrap) close(); });
    document.addEventListener('keydown', state.onKey, true);
    document.body.appendChild(wrap);
    closeButton.focus();
    scan = state;

    /* Asked for inside the tap itself, as phones require. */
    var asking;
    try {
      asking = navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false });
    } catch (e) { asking = Promise.reject(e); }
    asking.then(function (stream) {
      if (scan !== state) { stopStream(stream); return; }                    // closed while the phone was asking
      state.stream = stream;
      video.srcObject = stream;
      var playing = video.play();
      if (playing && playing.catch) playing.catch(function () {});
      return pickReader(state).then(function (read) {
        if (scan !== state) return;
        state.read = read;
        watch(state);
      }, function () { fail(state, TEXT.noReader); });
    }, function (error) { fail(state, cameraMessage(error)); });
  }

  /* Leaving the page, or putting it in the background, releases the camera. */
  document.addEventListener('visibilitychange', function () { if (document.hidden) close(); });
  root.addEventListener('pagehide', close);

  function start() {
    Array.prototype.forEach.call(document.querySelectorAll('[data-scan-qr]'), function (button) {
      /* No camera API on a secure page: the button stays hidden. On an insecure
       * page the API is always missing, so the button stays and says why. */
      var hasCamera = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
      if (root.isSecureContext && !hasCamera) return;
      button.hidden = false;
      button.addEventListener('click', function () { open(button); });
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();

  root.AvirtaScan = { roomFromScan: roomFromScan, handle: handle, open: open, close: close, isOpen: function () { return !!scan; } };
})(typeof window !== 'undefined' ? window : this);
