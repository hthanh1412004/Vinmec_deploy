/* Màn hình mã QR tại quầy cho khách lẻ: hỏi máy chủ mỗi 2 giây; máy chủ đổi mã sau 60 giây hoặc ngay khi có người vừa quét.
 * Mỗi mã chứa một token dùng một lần, hết hạn sau 90 giây. Chỉ mở trên máy chạy server hoặc màn hình phụ đã ghép đôi. */
'use strict';
(() => {
  const khung = document.getElementById('khung'), dem = document.getElementById('dem');
  let seq = -1, doiLuc = 0;

  function ve(url) {
    const c = document.createElement('canvas');
    try { QR.draw(c, url, 10, 2); } catch { khung.textContent = 'Không tạo được mã QR.'; return; }
    c.setAttribute('role', 'img');
    c.setAttribute('aria-label', 'Mã QR mở trang khai báo');
    khung.replaceChildren(c);
  }

  function baoLoi(msg) {
    seq = -1;
    khung.replaceChildren(Object.assign(document.createElement('p'), { textContent: msg }));
    dem.textContent = '';
  }

  async function hoi() {
    try {
      const r = await fetch('/api/quay/ma', { credentials: 'same-origin', cache: 'no-store' });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) { baoLoi(j.loi || 'Không lấy được mã QR.'); return; }
      if (j.seq !== seq) { seq = j.seq; ve(j.url); }
      doiLuc = Date.now() + j.doi_sau * 1000;
    } catch { baoLoi('Mất kết nối với hệ thống. Đang thử lại…'); }
  }

  setInterval(() => {
    if (seq < 0) return;
    const con = Math.max(0, Math.round((doiLuc - Date.now()) / 1000));
    dem.textContent = `Mã tự đổi sau ${con} giây`;
  }, 500);
  hoi();
  setInterval(hoi, 2000);
})();
