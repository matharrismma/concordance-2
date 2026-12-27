/* NHBibleAudio — a person reading the chapter aloud.
 *
 * The recording is LibriVox's complete World English Bible, read by Ron Altman (public domain), played
 * straight from archive.org. Its 124 files each hold a run of chapters; /bible-audio.json says which file
 * a chapter is in and the second it starts and ends, so the player shows one chapter, not an hour of them.
 * Nothing is fetched from archive.org until the reader presses Listen.
 *
 *   NHBibleAudio.attach(box, book, chapter) -> Promise<bool>   true when this chapter has a recording
 *   NHBibleAudio.stop()                                         stop whatever is playing
 */
(function () {
  "use strict";
  var _map = null, _audio = null, _turn = 0;

  function load() {
    if (!_map) {
      _map = fetch('/bible-audio.json').then(function (r) {
        if (!r.ok) throw new Error('no map');
        return r.json();
      }).catch(function () { _map = null; return null; });    // a miss is asked again next time
    }
    return _map;
  }

  function clock(s) {
    s = Math.max(0, Math.floor(s));
    return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2);
  }

  function stop() {
    _turn++;
    if (_audio) { _audio.pause(); _audio.removeAttribute('src'); _audio.load(); _audio = null; }
  }

  function attach(box, book, chapter) {
    stop();
    var turn = _turn;
    return load().then(function (map) {
      var row = map && map.books && map.books[book] && map.books[book][chapter - 1];
      if (!row || turn !== _turn) return false;               // no recording, or the reader has moved on
      var start = row[1], end = row[2], length = end - start;
      var name = book === 'Psalms' ? 'Psalm ' + chapter : book + ' ' + chapter;

      box.className = 'listen';
      box.innerHTML = '<button type="button" class="lplay"></button>' +
        '<input type="range" class="lseek" min="0" step="1" value="0" hidden>' +
        '<span class="ltime"></span><div class="lby"></div>';
      var btn = box.querySelector('.lplay'), seek = box.querySelector('.lseek'),
          time = box.querySelector('.ltime'), by = box.querySelector('.lby');
      var audio = null, dragging = false;

      seek.max = Math.floor(length);
      seek.setAttribute('aria-label', 'Place in ' + name);
      time.textContent = clock(length);
      by.innerHTML = 'Read by Ron Altman for <a target="_blank" rel="noopener">LibriVox</a>, public domain. Plays from archive.org.';
      by.querySelector('a').href = map.source;

      function label(playing) { btn.textContent = playing ? '\u275A\u275A Pause' : '\u25B6 Listen to ' + name; }
      function place(at) {
        seek.value = Math.floor(at);
        seek.setAttribute('aria-valuetext', clock(at) + ' of ' + clock(length));
        time.textContent = clock(at) + ' / ' + clock(length);
      }
      label(false);

      function open() {
        audio = _audio = new Audio();
        audio.preload = 'metadata';
        audio.src = map.base + map.file.replace('{n}', ('00' + row[0]).slice(-3));
        audio.currentTime = start;                            // kept by the browser until the file is open
        audio.addEventListener('play', function () { label(true); });
        audio.addEventListener('pause', function () { label(false); });
        audio.addEventListener('timeupdate', function () {
          if (audio.currentTime >= end) {                     // the next chapter is in the same file
            audio.pause(); audio.currentTime = start; place(0); return;
          }
          if (!dragging && audio.currentTime >= start) place(audio.currentTime - start);
        });
        audio.addEventListener('error', function () {
          if (_audio !== audio) return;                       // stop() empties the player; that is not a failure
          audio = _audio = null; label(false); seek.hidden = true;
          time.textContent = 'The recording could not be reached. Try again in a moment.';
        });
        seek.hidden = false; place(0);
      }

      btn.addEventListener('click', function () {
        try { window.speechSynthesis && window.speechSynthesis.cancel(); } catch (e) {}
        if (!audio) open();
        if (audio.paused) { var p = audio.play(); if (p) p.catch(function () {}); }
        else audio.pause();
      });
      seek.addEventListener('input', function () { dragging = true; time.textContent = clock(+seek.value) + ' / ' + clock(length); });
      seek.addEventListener('change', function () { dragging = false; if (audio) audio.currentTime = start + (+seek.value); });
      return true;
    });
  }

  window.NHBibleAudio = { attach: attach, stop: stop };
})();
