/* Kiosk tự phục vụ. Khách quét mã vạch đăng ký (máy quét USB gõ mã + Enter) → xem thông tin chính →
 * "Đúng – In phiếu" (máy chủ trả PDF chỉ trang 1, trình duyệt in ra máy in) hoặc "Chưa đúng" (đánh dấu cho nhân viên).
 * Không dùng chuột/bàn phím khác; màn hình tự quay về màn chờ khi không thao tác. */
'use strict';
(() => {
  const CHO_GIAY = 45;          // không bấm gì trên màn thông tin: tự xóa thông tin, quay về màn chờ
  const XONG_GIAY = 10;         // màn "đã in" / "gặp nhân viên" hiện bao lâu
  const $ = (id) => document.getElementById(id);
  const man = $('man'), oQuet = $('quet'), khungIn = $('khung-in');
  const MO_PHONG = new URLSearchParams(location.search).has('mo_phong') && window.parent !== window;   // nằm trong trang /user
  let hen = null, demNguoc = null, dangBan = false, hienTai = null;

  function h(tag, props, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v == null || v === false) continue;
      if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else if (k === 'class') e.className = v;
      else e.setAttribute(k, v === true ? '' : v);
    }
    for (const c of kids.flat()) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(String(c)));
    return e;
  }
  const NS = 'http://www.w3.org/2000/svg';
  function ic(path) {
    const s = document.createElementNS(NS, 'svg');
    for (const [k, v] of Object.entries({ viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2.2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' })) s.setAttribute(k, v);
    s.innerHTML = path;
    return s;
  }
  const IC = {
    in: '<path d="M6 9V2h12v7"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><path d="M6 14h12v8H6z"/>',
    nguoi: '<circle cx="12" cy="7" r="4"/><path d="M5.5 21a6.5 6.5 0 0 1 13 0"/>',
    ok: '<path d="M20 6 9 17l-5-5"/>',
    loi: '<circle cx="12" cy="12" r="10"/><path d="M12 7v6M12 16.5v.01"/>',
  };

  function hien(...nodes) { man.replaceChildren(...nodes.filter((n) => n != null)); giuTieuDiem(); }
  function hetHen() { clearTimeout(hen); clearInterval(demNguoc); hen = null; demNguoc = null; }
  function quayVe(giay) { hetHen(); hen = setTimeout(manCho, giay * 1000); }

  // ---------------------------------------------------------------- các màn hình
  function manCho() {
    hetHen(); hienTai = null; dangBan = false;
    const mayQuet = document.createElementNS(NS, 'svg');
    mayQuet.setAttribute('viewBox', '0 0 220 160'); mayQuet.setAttribute('class', 'may-quet'); mayQuet.setAttribute('aria-hidden', 'true');
    mayQuet.innerHTML = '<rect x="10" y="30" width="200" height="100" rx="16" fill="#fff" stroke="#0B7A73" stroke-width="6"/>'
      + [30, 42, 50, 62, 70, 86, 94, 106, 118, 126, 140, 150, 162, 174, 186].map((x, i) => `<rect x="${x}" y="50" width="${i % 3 ? 4 : 7}" height="60" fill="#12302D"/>`).join('')
      + '<rect class="nhap-nhay" x="18" y="78" width="184" height="5" fill="#E8590C"/>';
    hien(mayQuet,
      h('h1', {}, 'Mời Quý khách quét mã vạch đăng ký khám'),
      h('p', { class: 'phu' }, 'Mã vạch có trên màn hình điện thoại sau khi Quý khách khai báo thành công.'),
      h('div', { class: 'buoc' },
        h('div', {}, h('b', {}, '1'), h('p', {}, 'Đưa mã vạch vào máy quét')),
        h('div', {}, h('b', {}, '2'), h('p', {}, 'Kiểm tra thông tin trên màn hình')),
        h('div', {}, h('b', {}, '3'), h('p', {}, 'Bấm “In phiếu” và nhận phiếu khám'))));
  }

  function manDangTim() {
    hien(h('div', { class: 'quay', role: 'status', 'aria-label': 'Đang tìm' }), h('p', { class: 'phu' }, 'Đang tìm thông tin…'));
  }

  function manThongTin(t) {
    hetHen(); hienTai = t; dangBan = false;
    const o = (nhan, giaTri, rong) => h('div', { class: rong ? 'rong' : null }, h('dt', {}, nhan), h('dd', {}, giaTri || '—'));
    // mô phỏng (/user): một nút duy nhất, hiện đủ thông tin để khách kiểm tra
    const nutDung = h('button', { type: 'button', class: 'dung', id: 'k-in', onclick: inPhieu }, ic(IC.in), MO_PHONG ? 'Thông tin chính xác và in phiếu' : 'Đúng – In phiếu');
    const nutSai = MO_PHONG ? null : h('button', { type: 'button', class: 'sai', id: 'k-sai', onclick: baoSai }, ic(IC.nguoi), 'Chưa đúng – Gặp nhân viên');
    const dem = h('progress', { max: CHO_GIAY, value: CHO_GIAY });
    const chu = h('span', {}, `Tự quay lại sau ${CHO_GIAY} giây`);
    hien(
      h('article', { class: 'the', 'aria-label': 'Thông tin đăng ký' },
        h('p', { class: 'ho-ten', id: 'k-ten' }, t.ho_ten),
        h('p', { class: 'ma' }, `Mã đăng ký ${t.ma}` + (t.cong_ty ? ` · ${t.cong_ty}` : '') + (t.goi ? ` · ${t.goi}` : '')),
        h('dl', {}, (t.ngay_sinh ? o('Ngày sinh', t.ngay_sinh) : o('Năm sinh', t.nam_sinh)), o('Số điện thoại', t.so_dien_thoai), o('Số CCCD', t.cccd), o('Giới tính', t.gioi_tinh), o('Địa chỉ', t.dia_chi, true)),
        t.da_in ? h('p', { class: 'ghi' }, `Phiếu đã được in lúc ${t.da_in.slice(11, 16)} ngày ${t.da_in.slice(8, 10)}/${t.da_in.slice(5, 7)}. Bấm “In phiếu” nếu cần in lại.`) : null,
        !t.day_du ? h('p', { class: 'ghi' }, 'Để bảo vệ thông tin, một phần số CCCD, số điện thoại và số nhà được ẩn.') : null),
      MO_PHONG ? null : h('p', { class: 'hoi' }, 'Thông tin trên có đúng không?'),
      h('div', { class: 'nut' }, nutDung, nutSai),
      h('p', { class: 'dem' }, chu, dem));
    let con = CHO_GIAY;
    demNguoc = setInterval(() => { con -= 1; dem.value = con; chu.textContent = `Tự quay lại sau ${con} giây`; if (con <= 0) manCho(); }, 1000);
  }

  function manBao(loai, tieuDe, ...dong) {
    hetHen(); hienTai = null; dangBan = false;
    hien(h('div', { class: 'vong ' + loai }, ic(loai === 'ok' ? IC.ok : loai === 'cho' ? IC.nguoi : IC.loi)), h('h1', {}, tieuDe), ...dong);
    quayVe(XONG_GIAY);
  }

  // ---------------------------------------------------------------- thao tác
  async function goi(url, o) {
    let r;
    try { r = await fetch(url, { credentials: 'same-origin', ...o }); }
    catch { const e = new Error('Mất kết nối với hệ thống. Vui lòng gặp nhân viên tại quầy.'); e.status = 0; throw e; }
    if (!r.ok) {
      const j = await r.json().catch(() => ({}));
      const e = new Error(j.loi || 'Hệ thống đang bận. Vui lòng gặp nhân viên tại quầy.'); e.status = r.status; e.data = j; throw e;
    }
    return r;
  }

  async function traCuu(ma) {
    if (dangBan) return;
    dangBan = true; hetHen(); manDangTim();
    try {
      const t = await (await goi('/api/kiosk/tra-cuu?ma=' + encodeURIComponent(ma) + (MO_PHONG ? '&mo_phong=1' : ''))).json();
      manThongTin(t);
    } catch (e) {
      if (e.status === 404) manBao('loi', 'Không tìm thấy mã đăng ký', h('p', { class: 'phu' }, 'Vui lòng kiểm tra lại mã vạch, hoặc gặp nhân viên tại quầy tiếp đón.'));
      else if (e.status === 409 && e.data && e.data.khach_le) manBao('cho', e.data.tieu_de || 'Vui lòng đến quầy lễ tân', e.message !== e.data.tieu_de ? h('p', { class: 'phu' }, e.message) : null);   // khách lẻ chưa vào OH / dưới 18 tuổi
      else if (e.status === 409) manBao('cho', e.data && e.data.chua_vao_oh ? 'Chưa có thông tin trên hệ thống' : 'Chưa được công ty xác nhận', h('p', { class: 'phu' }, e.message));   // chưa vào OH / công ty chưa xác nhận
      else manBao('loi', 'Chưa tra cứu được', h('p', { class: 'phu' }, e.message));
    }
  }

  async function inPhieu() {
    const t = hienTai;
    if (!t || dangBan) return;
    dangBan = true; hetHen();
    hien(h('div', { class: 'quay', role: 'status', 'aria-label': 'Đang in' }), h('h1', {}, 'Đang in phiếu khám…'), h('p', { class: 'phu' }, 'Vui lòng chờ trong giây lát.'));
    try {
      const pdf = await (await goi('/api/kiosk/in', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ma: t.ma }) })).blob();
      await inPdf(pdf);
      manBao('ok', 'Đã in phiếu khám', h('p', { class: 'phu' }, 'Quý khách vui lòng nhận phiếu ở khay máy in và đi khám theo thứ tự các phòng ghi trên phiếu.'));
    } catch (e) {
      manBao('loi', 'Chưa in được phiếu', h('p', { class: 'phu' }, e.message), h('p', { class: 'phu' }, `Vui lòng gặp nhân viên tại quầy, đưa mã ${t.ma}.`));
    }
  }

  // In PDF qua khung ẩn. Trình duyệt mở chế độ kiosk với --kiosk-printing sẽ in thẳng ra máy in mặc định, không hỏi.
  function inPdf(blob) {
    if (MO_PHONG) {                         // mô phỏng: không in thật, trang /user hiện tờ phiếu "in ra"
      window.parent.postMessage({ loai: 'phieu-in', url: URL.createObjectURL(blob) }, location.origin);
      return new Promise((xong) => setTimeout(xong, 800));
    }
    return new Promise((xong) => {
      const url = URL.createObjectURL(blob);
      khungIn.onload = () => {
        setTimeout(() => {
          try { khungIn.contentWindow.focus(); khungIn.contentWindow.print(); } catch { /* bỏ qua */ }
          setTimeout(() => { URL.revokeObjectURL(url); xong(); }, 1500);
        }, 600);
      };
      khungIn.src = url;
    });
  }

  async function baoSai() {
    const t = hienTai;
    if (!t || dangBan) return;
    dangBan = true; hetHen();
    try { await goi('/api/kiosk/bao-sai', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ma: t.ma }) }); } catch { /* vẫn hướng dẫn gặp nhân viên */ }
    manBao('cho', 'Vui lòng gặp nhân viên tại quầy tiếp đón', h('p', { class: 'phu' }, 'Nhân viên sẽ điều chỉnh thông tin và in phiếu cho Quý khách. Mã đăng ký:'), h('p', { class: 'ma-lon' }, t.ma));
  }

  // ---------------------------------------------------------------- máy quét: luôn giữ tiêu điểm ở ô ẩn
  function giuTieuDiem() { if (!MO_PHONG && document.activeElement !== oQuet) oQuet.focus({ preventScroll: true }); }
  oQuet.addEventListener('blur', () => setTimeout(giuTieuDiem, 50));
  document.addEventListener('pointerup', () => setTimeout(giuTieuDiem, 50));
  oQuet.addEventListener('keydown', (ev) => {
    if (ev.key !== 'Enter') return;
    ev.preventDefault();
    const ma = oQuet.value.trim();
    oQuet.value = '';
    if (/^[A-Za-z]{0,4}-?\s?\d{1,8}$/.test(ma)) traCuu(ma);
  });
  document.addEventListener('contextmenu', (e) => e.preventDefault());

  const gio = $('gio');
  const capNhatGio = () => { const d = new Date(); gio.textContent = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`; };
  setInterval(capNhatGio, 10000); capNhatGio();
  const logo = document.querySelector('.logo');
  logo.addEventListener('error', () => { if (!logo.dataset.svg) { logo.dataset.svg = '1'; logo.src = 'logo-vinmec.svg'; } else logo.remove(); });
  window.kiosk = { traCuu };   // dùng khi kiểm thử
  manCho();
})();
