'use strict';
(() => {
  fetch('/api/quan-ly/thong-tin', { credentials: 'same-origin' }).then(r => r.json()).then(info => {
    if (!info.demo) return;
    const bar = document.createElement('aside'); bar.className = 'demo-return'; bar.setAttribute('aria-label', 'Điều hướng demo');
    const label = document.createElement('span'); label.textContent = 'DEMO · Dữ liệu giả lập';
    const back = document.createElement('a'); back.href = '/demo'; back.textContent = 'Về hướng dẫn demo →';
    bar.append(label, back); document.body.prepend(bar);
  }).catch(() => {});
})();
