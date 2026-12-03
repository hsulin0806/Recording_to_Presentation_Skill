(() => {
  'use strict';
  const slides = Array.from(document.querySelectorAll('.slide'));
  if (!slides.length) return;
  const $ = id => document.getElementById(id);
  let current = 0;
  function show(index) {
    current = Math.min(slides.length - 1, Math.max(0, index));
    slides.forEach((slide, i) => { slide.hidden = i !== current; });
    $('prev').disabled = current === 0;
    $('next').disabled = current === slides.length - 1;
    $('counter').textContent = `${current + 1} / ${slides.length}`;
  }
  $('deck-tools').hidden = false;
  $('prev').onclick = () => show(current - 1);
  $('next').onclick = () => show(current + 1);
  $('full').hidden = !document.fullscreenEnabled;
  async function fullscreen() {
    if (!document.fullscreenEnabled) return;
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch { $('counter').textContent += ' · Fullscreen unavailable'; }
  }
  $('full').onclick = fullscreen;
  document.addEventListener('fullscreenchange', () => {
    $('full').textContent = document.fullscreenElement ? 'Exit fullscreen' : 'Fullscreen';
  });
  document.addEventListener('keydown', e => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
    if (e.target.closest('input,textarea,select,[contenteditable=true]')) return;
    switch (e.key) {
      case 'ArrowLeft': case 'PageUp': show(current - 1); break;
      case 'ArrowRight': case 'PageDown': show(current + 1); break;
      case 'Home': show(0); break;
      case 'End': show(slides.length - 1); break;
      case 'f': case 'F': fullscreen(); break;
      default: return;
    }
    e.preventDefault();
  });
  show(0);
})();
