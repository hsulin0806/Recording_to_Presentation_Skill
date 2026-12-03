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
    $('matches').textContent = count ? `${count} of ${rows.length} segments` : 'No matching segments.';
  }
  search.addEventListener('input', filter);
  filter();

  function seek(start, play) {
    pending = start;
    if (!url) {
      status.textContent = 'Choose the local recording to hear this segment.';
      return;
    }
    if (audio.readyState < 1) return;
    if (Number.isFinite(audio.duration) && start >= audio.duration) {
      status.textContent = 'This timestamp is outside the selected recording.';
      return;
    }
    audio.currentTime = start;
    status.textContent = play ? 'Playing from the selected timestamp.' : 'Ready at the selected timestamp.';
    if (play) audio.play().catch(() => { status.textContent = 'Press Play on the audio controls to listen.'; });
  }
  function followFragment() {
    const target = document.getElementById(location.hash.slice(1));
    if (!target || !target.classList.contains('segment')) return;
    if (target.hidden) { search.value = ''; filter(); }
    target.scrollIntoView({block: 'nearest'});
    seek(Number(target.querySelector('.seek').dataset.start), false);
  }
  window.addEventListener('hashchange', followFragment);
  followFragment();
  document.addEventListener('click', event => {
    const button = event.target.closest('button.seek');
    if (button) seek(Number(button.dataset.start), true);
  });
  picker.addEventListener('change', () => {
    const file = picker.files[0];
    if (!file) return;
    audio.pause();
    if (url) URL.revokeObjectURL(url);
    url = URL.createObjectURL(file);
    status.textContent = 'Opening local recording…';
    audio.src = url;
  });
  audio.addEventListener('loadedmetadata', () => {
    if (pending !== null) seek(pending, false);
    else status.textContent = 'Recording ready. Select a timestamp to listen.';
  });
  audio.addEventListener('error', () => { status.textContent = 'This recording could not be played. Choose a supported audio file.'; });
})();
