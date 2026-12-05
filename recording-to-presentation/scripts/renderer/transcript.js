(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const rows = Array.from(document.querySelectorAll('.segment'));
  const audio = $('player'), picker = $('recording'), status = $('audio-status');
  const search = $('search');
  let url = '', pending = null;

  function filter() {
    const query = search.value.trim().toLocaleLowerCase();
    let count = 0;
    for (const row of rows) {
      row.hidden = !row.textContent.toLocaleLowerCase().includes(query);
      if (!row.hidden) count++;
    }
    $('matches').textContent = count ? `顯示 ${count} / ${rows.length} 段` : '沒有符合的片段。';
  }
  search.addEventListener('input', filter);
  filter();

  function seek(start, play) {
    pending = start;
    if (!url) {
      status.textContent = '請選取本機錄音，以聆聽這個片段。';
      return;
    }
    if (audio.readyState < 1) return;
    if (Number.isFinite(audio.duration) && start >= audio.duration) {
      status.textContent = '此時間戳超出所選錄音長度。';
      return;
    }
    audio.currentTime = start;
    status.textContent = play ? '正從所選時間戳播放。' : '已定位至所選時間戳。';
    if (play) audio.play().catch(() => { status.textContent = '請按音訊控制列的播放鍵。'; });
  }
  function followFragment() {
    const target = document.getElementById(location.hash.slice(1));
    if (!target) return;
    const segment = target.classList.contains('segment');
    if (segment) { search.value = ''; filter(); }
    for (let ancestor = target.parentElement; ancestor; ancestor = ancestor.parentElement) {
      if (ancestor.tagName === 'DETAILS') ancestor.open = true;
    }
    target.scrollIntoView({block: 'nearest'});
    target.focus({preventScroll: true});
    if (segment) seek(Number(target.querySelector('.seek').dataset.start), false);
  }
  window.addEventListener('hashchange', followFragment);
  followFragment();
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href^="#"]');
    if (link && link.hash === location.hash) followFragment();
    const button = event.target.closest('button.seek');
    if (button) seek(Number(button.dataset.start), true);
  });
  picker.addEventListener('change', () => {
    const file = picker.files[0];
    if (!file) return;
    audio.pause();
    if (url) URL.revokeObjectURL(url);
    url = URL.createObjectURL(file);
    status.textContent = '正在開啟本機錄音…';
    audio.src = url;
  });
  audio.addEventListener('loadedmetadata', () => {
    if (pending !== null) seek(pending, false);
    else status.textContent = '錄音已就緒，請選取時間戳以聆聽。';
  });
  audio.addEventListener('error', () => { status.textContent = '無法播放此錄音，請選取支援的音訊檔。'; });
})();
