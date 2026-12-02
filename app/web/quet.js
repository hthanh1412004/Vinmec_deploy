/* Điện thoại làm máy quét: đọc mã vạch bằng camera rồi gửi MÃ ĐĂNG KÝ sang máy tính của bệnh viện.
 * Trang này không đọc được dữ liệu nào của người đăng ký.
 * Trình duyệt có BarcodeDetector (Chrome Android) thì đọc ngay trên điện thoại; không có (iPhone) thì gửi ảnh để máy tính đọc. */
'use strict';
(() => {
  const $ = (id) => document.getElementById(id);
  const MA = /^\s*[A-Za-z]+-?\d{1,8}\s*$/;        // mã vạch khác (hàng hóa…) bị bỏ qua
  const video = $('video');
  // Logo: web/logo-vinmec.png (hoặc .svg); chưa có file thì hiện chữ "Vinmec"
  const logo = document.querySelector('.dau img');
  const doiLogo = () => {
    if (!logo.dataset.svg) { logo.dataset.svg = '1'; logo.src = 'logo-vinmec.svg'; return; }
    const chu = document.createElement('strong'); chu.textContent = 'Vinmec'; chu.style.cssText = 'font-size:26px;color:#0B7A73'; logo.replaceWith(chu);
  };
  logo.addEventListener('error', doiLogo);
  if (logo.complete && !logo.naturalWidth) doiLogo();
  let stream = null, dauDoc = null, luot = 0;

  function bao(text, cls) { const o = $('bao'); o.textContent = text; o.className = 'bao ' + (cls || ''); }

  async function goi(url, body, type) {
    let r;
    try { r = await fetch(url, { method: 'POST', headers: { 'Content-Type': type }, body, credentials: 'same-origin' }); }
    catch { throw new Error('Không kết nối được máy tính. Kiểm tra Wi-Fi và server.'); }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(j.loi || 'Máy tính từ chối yêu cầu.'); e.status = r.status; throw e; }
    return j;
  }
  const guiMa = (ma) => goi('/api/quet', JSON.stringify({ ma }), 'application/json').then((j) => j.ma);
  const guiAnh = (blob) => goi('/api/quet-anh', blob, 'image/jpeg').then((j) => j.ma);

  async function taoDauDoc() {
    try {
      if ('BarcodeDetector' in window && (await window.BarcodeDetector.getSupportedFormats()).includes('code_128')) {
        return new window.BarcodeDetector({ formats: ['code_128', 'qr_code'] });
      }
    } catch { /* dùng cách gửi ảnh */ }
    return null;
  }

  // Thu nhỏ khung hình / ảnh chụp (cạnh dài tối đa 1600 px) trước khi gửi
  function anhNho(nguon, w, ht) {
    const k = Math.min(1, 1600 / Math.max(w, ht)), cv = document.createElement('canvas');
    cv.width = Math.round(w * k); cv.height = Math.round(ht * k);
    cv.getContext('2d').drawImage(nguon, 0, 0, cv.width, cv.height);
    return new Promise((ok) => cv.toBlob(ok, 'image/jpeg', 0.8));
  }

  // Đọc một khung hình/ảnh. Trả mã đã được máy tính nhận, hoặc null nếu chưa thấy mã.
  async function docVaGui(nguon, w, ht) {
    if (dauDoc) {
      const kq = (await dauDoc.detect(nguon)).find((x) => MA.test(x.rawValue));
      return kq ? guiMa(kq.rawValue) : null;
    }
    return guiAnh(await anhNho(nguon, w, ht));
  }

  function tat() {
    luot++;
    if (stream) stream.getTracks().forEach((t) => t.stop());
    stream = null; video.srcObject = null; $('khung').hidden = true;
  }

  function xong(ma) {
    tat();
    bao(`✓ Đã gửi ${ma} sang máy tính`, 'ok');
    if (navigator.vibrate) navigator.vibrate(150);
    $('bat').hidden = false; $('bat').textContent = 'Quét mã tiếp theo';
  }

  async function bat() {
    tat();
    const toi = luot;
    $('bat').hidden = true; bao('Đang mở camera…');
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 } } });
      if (toi !== luot) { s.getTracks().forEach((t) => t.stop()); return; }
      stream = s; video.srcObject = s; $('khung').hidden = false; await video.play();
    } catch {
      if (toi !== luot) return;
      tat(); $('bat').hidden = false; $('bat').textContent = 'Bật camera quét';
      bao('Không mở được camera (chưa cho phép, hoặc trình duyệt chặn). Dùng “Chụp ảnh mã vạch” hoặc gõ mã.', 'loi');
      return;
    }
    bao('Đưa mã vạch vào giữa khung, ngang theo vạch vàng.');
    while (toi === luot) {
      await new Promise((ok) => setTimeout(ok, dauDoc ? 250 : 600));
      if (toi !== luot || !video.videoWidth) continue;
      try {
        const ma = await docVaGui(video, video.videoWidth, video.videoHeight);
        if (ma && toi === luot) return xong(ma);
      } catch (e) {
        if (toi !== luot) return;
        if (e.status === 403 || e.status === 501) { tat(); $('bat').hidden = false; bao(e.message, 'loi'); return; }
        bao(e.message, 'loi');
      }
    }
  }

  $('bat').addEventListener('click', bat);
  $('anh').addEventListener('change', async (ev) => {
    const f = ev.target.files[0];
    ev.target.value = '';
    if (!f) return;
    tat(); bao('Đang đọc ảnh…'); $('bat').hidden = false; $('bat').textContent = 'Bật camera quét';
    try {
      const img = await createImageBitmap(f);
      let ma = await docVaGui(img, img.width, img.height);
      if (!ma && dauDoc) ma = await guiAnh(await anhNho(img, img.width, img.height));     // thử thêm bằng máy tính
      if (ma) xong(ma); else bao('Không đọc được mã vạch trong ảnh. Chụp gần hơn, đủ sáng, giữ thẳng.', 'loi');
    } catch (e) { bao(e.status || /kết nối/.test(e.message) ? e.message : 'Không đọc được ảnh này.', 'loi'); }
  });
  $('tay').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const v = $('ma').value.trim();
    if (!v) { bao('Hãy gõ mã đăng ký.', 'loi'); return; }
    try { const ma = await guiMa(v); $('ma').value = ''; xong(ma); } catch (e) { bao(e.message, 'loi'); }
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden && stream) { tat(); $('bat').hidden = false; bao('Camera đã tạm tắt.'); } });
  addEventListener('pagehide', tat);

  taoDauDoc().then((d) => { dauDoc = d; bat(); });
})();
