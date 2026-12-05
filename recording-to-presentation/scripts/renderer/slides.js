(() => {
  'use strict';
  const slides = Array.from(document.querySelectorAll('.slide'));
  if (!slides.length) return;
  const $ = id => document.getElementById(id);
  const tools = $('deck-tools');
  let current = 0, presenting = false;
  function show(index) {
    current = Math.min(slides.length - 1, Math.max(0, index));
    slides.forEach((slide, i) => { slide.hidden = presenting && i !== current; });
    $('prev').hidden = $('next').hidden = !presenting;
    $('prev').disabled = current === 0;
    $('next').disabled = current === slides.length - 1;
    $('counter').textContent = presenting ? `第 ${current + 1} / ${slides.length} 頁` : `共 ${slides.length} 頁，全部可讀`;
    $('deck-mode').textContent = presenting ? '閱讀全部' : '開始逐頁播放';
    $('deck-mode').setAttribute('aria-pressed', String(presenting));
  }
  tools.hidden = false;
  $('deck-mode').onclick = () => { presenting = !presenting; show(current); };
  $('prev').onclick = () => show(current - 1);
  $('next').onclick = () => show(current + 1);
  $('full').hidden = !document.fullscreenEnabled;
  async function fullscreen() {
    if (!document.fullscreenEnabled) return;
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await (document.getElementById('slides') || document.documentElement).requestFullscreen();
    } catch { $('counter').textContent += ' · 無法使用全螢幕'; }
  }
  $('full').onclick = fullscreen;
  document.addEventListener('fullscreenchange', () => {
    $('full').textContent = document.fullscreenElement ? '結束全螢幕' : '全螢幕';
  });
  document.addEventListener('keydown', e => {
    if (!presenting || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
    if (e.target.closest('input,textarea,select,[contenteditable]:not([contenteditable=false])')) return;
    // Do not take reading/search/navigation keys outside the active deck.
    if (!tools.contains(e.target) && !slides[current].contains(e.target)) return;
    switch (e.key) {
      case 'ArrowLeft': case 'PageUp': show(current - 1); break;
      case 'ArrowRight': case 'PageDown': show(current + 1); break;
      case 'Home': show(0); break;
      case 'End': show(slides.length - 1); break;
      case 'f': case 'F': fullscreen(); break;
      default: return;
    }
    if (slides.some(slide => slide.contains(e.target))) slides[current].focus({preventScroll: true});
    e.preventDefault();
  });
  function followFragment() {
    const target = document.getElementById(location.hash.slice(1));
    if (!target) return;
    const slide = target.closest('.slide');
    if (!slide) presenting = false;
    show(slide ? slides.indexOf(slide) : current);
    for (let ancestor = target.parentElement; ancestor; ancestor = ancestor.parentElement) {
      if (ancestor.tagName === 'DETAILS') ancestor.open = true;
    }
    target.scrollIntoView({block: 'nearest'});
    target.focus({preventScroll: true});
  }
  window.addEventListener('hashchange', followFragment);
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href^="#"]');
    if (link && link.hash === location.hash) followFragment();
  });
  show(0);
  followFragment();
})();
