/* Quản lý đăng ký khám sức khỏe — trang cho người quản lý công ty khách hàng.
 * Chỉ xem: họ tên, giới tính, ngày sinh, 4 số cuối CCCD, thời gian gửi. Máy chủ không bao giờ gửi thêm gì khác. */
'use strict';

// ============================================================ tiện ích DOM
const NS = 'http://www.w3.org/2000/svg';
const ICONS = {
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  help: '<circle cx="12" cy="12" r="10"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  left: '<path d="m15 18-6-6 6-6"/>',
  right: '<path d="m9 18 6-6-6-6"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  okc: '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="m9 11 3 3L22 4"/>',
  alert: '<circle cx="12" cy="12" r="10"/><path d="M12 8v5M12 16.5v.01"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  eyeoff: '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 19c-6.5 0-10-7-10-7a18.5 18.5 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c6.5 0 10 7 10 7a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><path d="M1 1l22 22"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15 6.7L3 16"/><path d="M3 21v-5h5"/>',
  phone: '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.8 19.8 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.12 4.18 2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"/>',
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  print: '<path d="M6 9V2h12v7"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><path d="M6 14h12v8H6z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  searchx: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5M8.5 8.5l5 5M13.5 8.5l-5 5"/>',
};
function ic(name, size = 20, sw = 2) {
  const s = document.createElementNS(NS, 'svg');
  for (const [k, v] of Object.entries({ width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': sw,
    'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' })) s.setAttribute(k, v);
  s.innerHTML = ICONS[name];
  return s;
}
function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'class') e.className = v;
    else if (v === true) e.setAttribute(k, '');
    else e.setAttribute(k, v);
  }
  for (const c of kids.flat(Infinity)) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(String(c)));
  return e;
}
const norm = (s) => String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[đĐ]/g, 'd').toLowerCase();
const p2 = (n) => String(n).padStart(2, '0');
const fmtDate = (iso) => (iso && iso.length >= 10 ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '');
const fmtTime = (iso) => (iso && iso.length >= 16 ? iso.slice(11, 16) : '');
const todayISO = () => { const n = new Date(); return `${n.getFullYear()}-${p2(n.getMonth() + 1)}-${p2(n.getDate())}`; };

// Logo Vinmec: web/logo-vinmec.png (hoặc .svg). Chưa có file thì hiện chữ "Vinmec" tạm.
function logo(cao = 56) {
  const img = h('img', { src: '/logo-vinmec.png', alt: 'Vinmec', height: cao, style: `display:block;height:${cao}px;width:auto;max-width:220px` });
  img.addEventListener('error', () => {
    if (!img.dataset.svg) { img.dataset.svg = '1'; img.src = '/logo-vinmec.svg'; return; }
    img.replaceWith(h('span', { style: 'font-size:30px;font-weight:700;letter-spacing:.5px;color:#0B7A73' }, 'Vinmec'));
  });
  return img;
}

// ============================================================ trạng thái
const S = {
  view: 'boot', demo: false, zaloMoPhong: false, vaiTro: 'cong_ty', tk: '', cty: null, rows: [], dots: [], dot: '', info: { ho_tro: { dien_thoai: '1900 xxxx', gio_lam_viec: '[Thứ Hai – Thứ Bảy, 7:00 – 16:30]' }, duong_dan_khai_bao: null },
  state: 'ok', q: '', from: '', to: '', sk: 'name', dir: 1, page: 1, ov: 'none', sel: null, toast: null, expired: false,
  loginErr: '', tendn: '', pw: false, busy: false, copied: false, exportBusy: false, exportErr: '', idleSec: 900, opener: null, focusOv: false,
  goiKham: { coban: 'Gói cơ bản', tieuchuan: 'Gói tiêu chuẩn' }, xn: null,
  ds: [], batBuocMa: true, nhom: 'tat_ca', them: null, zaloBusy: false,
};
const PER = 10;
let lastPing = Date.now(); // lần cuối trình duyệt báo với máy chủ (mọi lệnh gọi API đều tính)

async function api(path, o = {}) {
  lastPing = Date.now();
  const r = await fetch('/api/quan-ly/' + path, {
    method: o.body ? 'POST' : 'GET', credentials: 'same-origin',
    headers: o.body ? { 'Content-Type': 'application/json' } : {}, body: o.body ? JSON.stringify(o.body) : undefined,
  });
  if (o.raw && r.ok) return r;
  let j = null;
  try { j = await r.json(); } catch { /* không phải JSON */ }
  if (!r.ok) { const e = new Error((j && j.loi) || 'Lỗi máy chủ'); e.status = r.status; e.data = j || {}; throw e; }
  return j;
}

// ---- hết phiên: xóa dữ liệu khỏi bộ nhớ trình duyệt ngay
let idleTimer = null;
function armIdle() {
  clearTimeout(idleTimer);
  if (S.view !== 'main' || S.expired) return;
  idleTimer = setTimeout(async () => { try { await api('dang-xuat', { body: {} }); } catch { /* bỏ qua */ } expire(); }, S.idleSec * 1000);
}
// Người dùng thao tác: làm mới đồng hồ ở trình duyệt VÀ báo máy chủ giữ phiên (tối đa 1 lần mỗi 1/3 thời hạn),
// vì lọc/tìm kiếm/sắp xếp chạy ngay trên trình duyệt, không gọi máy chủ.
function chamHoatDong() {
  if (S.view !== 'main' || S.expired) return;
  armIdle();
  if (Date.now() - lastPing > (S.idleSec * 1000) / 3) api('toi').catch((e) => { if (e.status === 401) xuLy401(e); });
}
['pointerdown', 'keydown', 'wheel', 'touchstart'].forEach((ev) => addEventListener(ev, chamHoatDong, { passive: true }));

function clearData() { Object.assign(S, { rows: [], dots: [], sel: null, ov: 'none', toast: null, xn: null, ds: [], them: null, nhom: 'tat_ca', q: '', from: '', to: '', page: 1, sk: 'name', dir: 1, copied: false, exportErr: '', bv: bvMoi() }); }
function expire() { clearData(); clearTimeout(idleTimer); S.view = 'main'; S.expired = true; S.state = 'ok'; render(); }
function toLogin(msg) { mkVuaDangNhap = null; clearData(); clearTimeout(idleTimer); Object.assign(S, { view: 'login', expired: false, loginErr: msg || '', busy: false }); render(); }
function xuLy401(e) { if (e.data && e.data.het_phien) expire(); else toLogin(); }

function apDung(d) {
  Object.assign(S, { tk: d.tai_khoan, cty: d.cong_ty, rows: d.ban_ghi, dots: d.dot_kham, info: { ho_tro: d.ho_tro, duong_dan_khai_bao: d.duong_dan_khai_bao }, idleSec: d.het_phien_giay || 900 });
  if (d.goi_kham) S.goiKham = d.goi_kham;
  S.ds = d.danh_sach || []; S.batBuocMa = d.bat_buoc_ma !== false;
  const dots = d.dot_kham.length ? d.dot_kham : [d.dot_hien_tai];
  S.dots = dots;
  if (!S.dot || !dots.includes(S.dot)) S.dot = dots.includes(d.dot_hien_tai) ? d.dot_hien_tai : dots[0];
}

async function taiDanhSach() {
  S.state = 'loading'; render();
  try { apDung(await api('danh-sach')); S.state = 'ok'; armIdle(); }
  catch (e) { if (e.status === 401) return xuLy401(e); S.state = 'error'; }
  render();
}

const taiTrang = () => (S.vaiTro === 'benh_vien' ? bvTai() : taiDanhSach());

// ============================================================ dữ liệu hiển thị
const rowsDot = () => S.rows;                     // đã bỏ ô chọn đợt khám: hiện mọi người đã đăng ký của công ty
function loc() {
  const nq = norm(S.q.trim());
  return rowsDot().filter((r) => (!nq || norm(r.ho_ten).includes(nq)) && (!S.from || r.thoi_gian_gui.slice(0, 10) >= S.from) && (!S.to || r.thoi_gian_gui.slice(0, 10) <= S.to));
}
const KEYS = { name: (r) => r.ho_ten, g: (r) => r.gioi_tinh, dob: (r) => r.ngay_sinh, cccd: (r) => r.cccd4 || '', sent: (r) => (r.thoi_gian_gui || '').slice(0, 19), ma: (r) => r.ma || '' };
const LABELS = { name: 'Họ và tên', g: 'Giới tính', dob: 'Ngày sinh', cccd: 'Số CCCD', sent: 'Thời gian gửi' };
function sapXep(list) {
  const kf = KEYS[S.sk];
  return list.slice().sort((a, b) => {
    const x = kf(a), y = kf(b), c = typeof x === 'string' ? x.localeCompare(y, 'vi') : x - y;
    return (c || a.ho_ten.localeCompare(b.ho_ten, 'vi') || String(a.id || a.key).localeCompare(String(b.id || b.key))) * S.dir;
  });
}
const theoTen = (list) => list.slice().sort((a, b) => a.ho_ten.localeCompare(b.ho_ten, 'vi') || a.id.localeCompare(b.id));
// Tên file bỏ dấu, giữ chữ hoa gốc của từ ("Công ty ABC" -> "CongTyABC")
function tenFile(ext, prefix) {
  const ascii = String(S.cty.ten).normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[đĐ]/g, (c) => (c === 'đ' ? 'd' : 'D'));
  const ten = ascii.split(/[^A-Za-z0-9]+/).filter(Boolean).map((w) => w[0].toUpperCase() + w.slice(1)).join('');
  return `${prefix}_${ten}_${todayISO()}.${ext}`;
}
function linkUrl() { return S.info.duong_dan_khai_bao || `${location.origin}/?cty=${encodeURIComponent(S.cty.ma)}`; }

// Trạng thái công ty xác nhận: gói khám / chờ xác nhận / đã loại
const nhanXn = (r) => (r.xac_nhan === 'xac_nhan' ? h('span', { class: 'goi-nhan ' + r.goi }, S.goiKham[r.goi] || r.goi)
  : r.xac_nhan === 'loai' ? h('span', { class: 'xn-loai' }, 'Đã loại') : h('span', { class: 'goi-cho' }, 'Chờ xác nhận'));

// ============================================================ giao diện
function btn(text, icon, cls, onclick, extra = {}) {
  return h('button', { type: 'button', class: 'btn ' + (cls || ''), onclick, ...extra }, icon ? ic(icon, 20, 2) : null, text);
}
const closeBtn = (fn) => h('button', { type: 'button', class: 'ico', 'aria-label': 'Đóng', onclick: fn }, ic('x', 22, 2));
const moOv = (ov, sel) => { S.opener = document.activeElement && document.activeElement.id || null; S.ov = ov; if (sel !== undefined) S.sel = sel; S.copied = false; S.exportErr = ''; S.focusOv = true; render(); };
const dongOv = () => { S.ov = 'none'; render(); };

// Đầu màn đăng nhập / đổi mật khẩu: logo Vinmec + tên hệ thống, căn giữa phía trên thẻ
function dauDangNhap() {
  return h('header', { class: 'dn-dau' }, logo(72), h('h1', {}, 'Quản lý đăng ký khám sức khỏe'));
}
function quenMatKhau() {
  const so = S.info.ho_tro.dien_thoai;
  return h('p', { class: 'quen-mk' }, 'Quên mật khẩu? Gọi ', h('a', { href: 'tel:' + so.replace(/[^\d+]/g, '') }, so));
}

// Mật khẩu vừa đăng nhập (chỉ giữ trong bộ nhớ đến khi đổi xong) để không bắt nhập lại mật khẩu hiện tại
let mkVuaDangNhap = null;

async function dangNhapDemo(vaiTro) {
  if (S.busy) return;
  S.busy = true; S.loginErr = ''; render();
  try {
    const response = await fetch('/api/demo/dang-nhap', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ vai_tro: vaiTro }) });
    const result = await response.json();
    if (!response.ok) throw new Error(result.loi || 'Chưa đăng nhập được tài khoản demo.');
    location.assign('/quan-ly');
  } catch (e) { S.busy = false; S.loginErr = e.message || 'Không kết nối được. Vui lòng thử lại.'; render(); }
}

function loginView() {
  const submit = async (ev) => {
    ev.preventDefault();
    const ten = document.getElementById('tendn').value.trim(), mk = document.getElementById('matkhau').value;
    S.tendn = ten;
    if (!ten) { S.loginErr = 'Vui lòng nhập tên đăng nhập.'; render(); document.getElementById('tendn').focus(); return; }   // mật khẩu có thể trống: tài khoản cũ đặt mật khẩu rỗng vào được nhưng phải đổi ngay
    S.busy = true; S.loginErr = ''; render();
    try {
      const r = await api('dang-nhap', { body: { ten_dang_nhap: ten, mat_khau: mk } });
      Object.assign(S, { busy: false, expired: false, loginErr: '', vaiTro: r.vai_tro, tk: r.tai_khoan });
      if (r.phai_doi_mat_khau) { mkVuaDangNhap = mk; moDoiMatKhau(); return; }
      S.view = 'main';
      await taiTrang();
    } catch (e) {
      S.busy = false; S.loginErr = e.status ? e.message : 'Không kết nối được hệ thống. Vui lòng kiểm tra mạng rồi thử lại.';
      render();
      const el = document.getElementById('matkhau'); if (el) el.focus();
    }
  };
  return h('div', { class: 'login' },
    dauDangNhap(),
    h('div', { class: 'formside' },
      h('form', { class: 'card', onsubmit: submit, novalidate: true },
        h('h2', {}, 'Đăng nhập'),
        S.demo ? h('section', { class: 'demo-login', 'aria-label': 'Đăng nhập nhanh bản demo' },
          h('strong', {}, 'Dùng thử ngay, không cần mật khẩu'),
          btn(S.busy ? 'Đang đăng nhập…' : 'Vào vai trò bác sĩ', 'user', '', () => dangNhapDemo('bac_si'), { id: 'demo-login-doctor', disabled: S.busy }),
          btn('Vào vai trò công ty', 'users', 'sec', () => dangNhapDemo('cong_ty'), { id: 'demo-login-company', disabled: S.busy }),
          h('a', { href: '/khai-bao', id: 'patient-entry' }, 'Người khám: nhập mã khai báo'),
          h('a', { href: '/demo' }, 'Xem hướng dẫn và hồ sơ mẫu')) : null,
        S.loginErr ? h('div', { class: 'msg err', role: 'alert' }, ic('alert', 20, 2), h('span', {}, S.loginErr)) : null,
        h('div', { class: 'fld' }, h('label', { for: 'tendn' }, 'Tên đăng nhập'),
          h('input', { id: 'tendn', class: 'in', type: 'text', autocomplete: 'username', value: S.tendn, autocapitalize: 'none', spellcheck: 'false', 'aria-invalid': S.loginErr ? 'true' : null })),
        h('div', { class: 'fld' }, h('label', { for: 'matkhau' }, 'Mật khẩu'),
          h('div', { class: 'pw' },
            h('input', { id: 'matkhau', class: 'in', type: S.pw ? 'text' : 'password', autocomplete: 'current-password', 'aria-invalid': S.loginErr ? 'true' : null }),
            h('button', { type: 'button', class: 'ico', id: 'b-pw', 'aria-label': S.pw ? 'Ẩn mật khẩu' : 'Hiện mật khẩu', onclick: () => { S.tendn = document.getElementById('tendn').value; const mk = document.getElementById('matkhau').value; S.pw = !S.pw; render(); const m = document.getElementById('matkhau'); m.value = mk; } }, ic(S.pw ? 'eyeoff' : 'eye', 22, 2)))),
        h('button', { type: 'submit', class: 'btn', style: 'width:100%', disabled: S.busy }, S.busy ? 'Đang đăng nhập…' : 'Đăng nhập'),
        quenMatKhau())));
}

// ---- bắt đổi mật khẩu: tài khoản đang dùng mật khẩu rỗng hoặc quá yếu
function moDoiMatKhau() { Object.assign(S, { view: 'doi_mk', busy: false, dmk: { loi: '', o: '', hien: false } }); render(); }

function doiMatKhauView() {
  const canCu = mkVuaDangNhap === null;             // tải lại trang giữa chừng: phải nhập mật khẩu hiện tại
  const d = S.dmk || { loi: '', o: '', hien: false };
  const val = (id) => (document.getElementById(id) || {}).value || '';
  const baoLoi = (loi, o) => { d.loi = loi; d.o = o; S.busy = false; render(); const el = document.getElementById(o === 'cu' ? 'mk-cu' : o === 'lai' ? 'mk-lai' : 'mk-moi'); if (el) el.focus(); };
  const submit = async (ev) => {
    ev.preventDefault();
    const cu = canCu ? val('mk-cu') : mkVuaDangNhap, moi = val('mk-moi'), lai = val('mk-lai');
    if (moi.length < 10) return baoLoi('Mật khẩu mới tối thiểu 10 ký tự.', 'moi');
    if (moi !== lai) return baoLoi('Hai lần nhập mật khẩu mới không giống nhau.', 'lai');
    S.busy = true; d.loi = ''; d.o = ''; render();
    try {
      const r = await api('doi-mat-khau', { body: { mat_khau_cu: cu, mat_khau_moi: moi } });
      mkVuaDangNhap = null;
      Object.assign(S, { busy: false, view: 'main', expired: false, vaiTro: r.vai_tro, tk: r.tai_khoan, dmk: null });
      await taiTrang();
    } catch (e) {
      if (e.status === 401) { mkVuaDangNhap = null; return toLogin('Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.'); }
      baoLoi(e.status ? e.message : 'Không kết nối được hệ thống. Vui lòng kiểm tra mạng rồi thử lại.', e.data && e.data.o === 'cu' ? 'cu' : 'moi');
    }
  };
  const o = (id, nhan, ac, ma, goiY) => h('div', { class: 'fld' }, h('label', { for: id }, nhan),
    h('input', { id, class: 'in', type: d.hien ? 'text' : 'password', autocomplete: ac, 'aria-invalid': d.o === ma ? 'true' : null, 'aria-describedby': goiY ? id + '-gy' : null }),
    goiY ? h('p', { id: id + '-gy', class: 'goi-y-mk' }, goiY) : null);
  const giuGiaTri = () => { const v = ['mk-cu', 'mk-moi', 'mk-lai'].map(val); d.hien = !d.hien; render(); ['mk-cu', 'mk-moi', 'mk-lai'].forEach((id, i) => { const el = document.getElementById(id); if (el) el.value = v[i]; }); };
  return h('div', { class: 'login' },
    dauDangNhap(),
    h('div', { class: 'formside' },
      h('form', { class: 'card', onsubmit: submit, novalidate: true },
        h('div', {}, h('h2', {}, 'Đổi mật khẩu'),
          h('p', { class: 'lead' }, `Tài khoản ${S.tk} đang dùng mật khẩu không an toàn. Vui lòng đặt mật khẩu mới trước khi tiếp tục.`)),
        d.loi ? h('div', { class: 'msg err', role: 'alert' }, ic('alert', 20, 2), h('span', {}, d.loi)) : null,
        canCu ? o('mk-cu', 'Mật khẩu hiện tại', 'current-password', 'cu') : null,
        o('mk-moi', 'Mật khẩu mới', 'new-password', 'moi', 'Ít nhất 10 ký tự, không chứa tên đăng nhập.'),
        o('mk-lai', 'Nhập lại mật khẩu mới', 'new-password', 'lai'),
        h('label', { class: 'hien-mk' }, h('input', { type: 'checkbox', id: 'mk-hien', checked: d.hien, onchange: giuGiaTri }), 'Hiện mật khẩu'),
        h('button', { type: 'submit', class: 'btn', style: 'width:100%', disabled: S.busy }, S.busy ? 'Đang lưu…' : 'Lưu mật khẩu mới'),
        h('button', { type: 'button', class: 'btn sec', style: 'width:100%', onclick: () => { mkVuaDangNhap = null; dangXuat(); } }, 'Đăng xuất'))));
}

function trangSo(cur, total) {
  if (total <= 9) return Array.from({ length: total }, (_, i) => i + 1);
  const s = new Set([1, total, cur - 1, cur, cur + 1]);
  const a = [...s].filter((n) => n >= 1 && n <= total).sort((x, y) => x - y), out = [];
  a.forEach((n, i) => { if (i && n - a[i - 1] > 1) out.push('…'); out.push(n); });
  return out;
}

const dangXuat = async () => { try { await api('dang-xuat', { body: {} }); } catch { /* bỏ qua */ } toLogin(); };
function dauTrang(thuongHieu, gon = false) {
  // gon: chỉ logo bên trái và tên tài khoản bên phải (bấm vào tên để đăng xuất)
  if (gon) {
    return h('header', { class: 'top gon' }, h('div', { class: 'top-in' }, thuongHieu,
      h('nav', { class: 'nav', 'aria-label': 'Tài khoản' },
        S.demo ? h('a', { href: '/demo', class: 'lnk demo-home' }, 'Hướng dẫn demo') : null,
        h('button', { type: 'button', class: 'lnk who-out', id: 'b-out', title: 'Bấm để đăng xuất', 'aria-label': `${S.tk} — bấm để đăng xuất`, onclick: dangXuat },
          ic('user', 20, 2), S.tk, ic('logout', 18, 2)))));
  }
  return h('header', { class: 'top' }, h('div', { class: 'top-in' },
    thuongHieu || h('div', { class: 'brand' }, logo(), h('div', { class: 'name' }, 'Quản lý đăng ký khám sức khỏe')),
    h('nav', { class: 'nav', 'aria-label': 'Tài khoản' },
      S.demo ? h('a', { href: '/demo', class: 'lnk demo-home' }, 'Hướng dẫn demo') : null,
      h('button', { type: 'button', class: 'lnk', id: 'b-help', onclick: () => moOv('help') }, ic('help', 20, 2), 'Hỗ trợ'),
      h('span', { class: 'lnk who' }, ic('user', 20, 2), S.tk),
      h('button', { type: 'button', class: 'lnk', id: 'b-out', onclick: async () => { try { await api('dang-xuat', { body: {} }); } catch { /* bỏ qua */ } toLogin(); } }, ic('logout', 20, 2), 'Đăng xuất'))));
}

// Một dòng của bảng công ty: người trong danh sách khám (có mã khám) ghép với bản khai (nếu đã đăng ký);
// bản khai không có trong danh sách (khai bằng đường dẫn chung trước đây) vẫn hiện, không có mã khám.
function dongCongTy() {
  const theoMa = new Map(S.rows.map((r) => [r.id, r])), dung = new Set();
  const out = (S.ds || []).map((p) => {
    const reg = p.ma_dk ? theoMa.get(p.ma_dk) || null : null;
    if (reg) dung.add(reg.id);
    return { key: 'ds-' + p.id, p, reg, ma: p.ma, ho_ten: reg ? reg.ho_ten : p.ho_ten, gioi_tinh: reg ? reg.gioi_tinh : p.gioi_tinh,
      ngay_sinh: reg ? reg.ngay_sinh : p.ngay_sinh, sdt: p.sdt, thoi_gian_gui: reg ? reg.thoi_gian_gui : '' };
  });
  S.rows.filter((r) => !dung.has(r.id)).forEach((reg) => out.push({ key: 'dk-' + reg.id, p: null, reg, ma: '', ho_ten: reg.ho_ten, gioi_tinh: reg.gioi_tinh,
    ngay_sinh: reg.ngay_sinh, sdt: '', thoi_gian_gui: reg.thoi_gian_gui }));
  return out;
}
const NHOM_LOC = { tat_ca: 'Tất cả', chua: 'Chưa đăng ký', da: 'Đã đăng ký', cho: 'Chờ xác nhận' };
function locCongTy(rows) {
  const nq = norm(S.q.trim());
  return rows.filter((r) => (!nq || norm(r.ho_ten + ' ' + r.ma + ' ' + (r.reg ? r.reg.id : '')).includes(nq))
    && (!S.from || (r.thoi_gian_gui && r.thoi_gian_gui.slice(0, 10) >= S.from)) && (!S.to || (r.thoi_gian_gui && r.thoi_gian_gui.slice(0, 10) <= S.to))
    && (S.nhom === 'chua' ? !r.reg : S.nhom === 'da' ? !!r.reg : S.nhom === 'cho' ? !!r.reg && r.reg.xac_nhan === 'cho' : true));
}
const fmtLuc = (iso) => `${fmtTime(iso)} ${fmtDate(iso)}`;
// Cột Zalo: trạng thái gửi; người chưa đăng ký có nút gửi lại (gửi lỗi, hoặc nhắc lại người chưa khai)
function oZalo(r) {
  if (!r.p) return '—';
  if (!S.zaloMoPhong) return h('span', { class: 'goi-cho', title: 'Xuất Excel để lấy đường dẫn gửi cho nhân viên.' }, 'Chưa kết nối');
  const z = r.p.zalo;
  const tt = !z ? h('span', { class: 'goi-cho' }, 'Chưa gửi')
    : z.trang_thai === 'da_gui' ? h('span', { class: 'zalo-ok', title: 'Đã gửi lúc ' + fmtLuc(z.luc) }, 'Đã gửi ', h('small', {}, fmtLuc(z.luc)))
      : h('span', { class: 'zalo-loi', title: z.loi }, 'Lỗi gửi');
  if (r.reg) return tt;
  const nhan = !z ? 'Gửi' : z.trang_thai === 'da_gui' ? 'Nhắc lại' : 'Gửi lại';
  const dangGui = S.zaloBusy === r.p.id;
  return h('span', { class: 'zalo-o' }, tt, h('button', { type: 'button', class: 'zalo-gui', id: 'zl-gui-' + r.p.id, disabled: !!S.zaloBusy,
    'aria-label': `${nhan} mã khám qua Zalo cho ${r.ho_ten}`, onclick: () => guiZalo(r.p.id, r.ho_ten) }, ic('send', 14, 2), dangGui ? 'Đang gửi…' : nhan));
}

// Lọc theo ngày gửi. Ô ngày của trình duyệt đổi giá trị ngay khi gõ từng phần (gõ chữ số "2" đầu của năm đã thành năm 0002),
// mà vẽ lại trang thì ô ngày bị thay mới và con trỏ nhảy về phần "ngày". Nên chỉ áp dụng khi ngày đầy đủ, hợp lệ và
// đã ngừng gõ 0,7 giây (hoặc bấm Enter); không vẽ lại trong lúc đang gõ.
const ngayLocHopLe = (v) => !v || (/^\d{4}-\d{2}-\d{2}$/.test(v) && v >= '2000-01-01' && v <= '2100-12-31');
let henLocNgay = null, locDangCho = null, locDangChoO = null;
function chotLocNgay() { clearTimeout(henLocNgay); const f = locDangCho; locDangCho = null; locDangChoO = null; if (f) f(); }
function huyLocNgay() { clearTimeout(henLocNgay); locDangCho = null; locDangChoO = null; }
function locNgay(k, el, ngay = false) {
  const v = el.value, goDo = !v && el.validity.badInput;   // gõ dở (chưa đủ ngày/tháng/năm): giá trị rỗng nhưng không phải là xóa
  if (locDangCho && locDangChoO !== k) chotLocNgay();      // ô kia còn chờ áp dụng: áp dụng trước, không bỏ mất
  clearTimeout(henLocNgay);
  locDangChoO = k;
  locDangCho = () => { if (!goDo && ngayLocHopLe(v) && S[k] !== v) { S[k] = v; S.page = 1; render(); } };
  if (ngay) chotLocNgay(); else henLocNgay = setTimeout(chotLocNgay, 700);
}
// ô bấm Tab được tới (trong trang) ngay trước / sau ô `tu`
function oKeTiep(tu, lui) {
  const ds = [...document.querySelectorAll('button, input, select, textarea, a[href], [tabindex]')].filter((x) => !x.disabled && x.tabIndex >= 0 && x.offsetParent !== null);
  const i = ds.indexOf(tu);
  return i < 0 ? null : ds[i + (lui ? -1 : 1)] || null;
}
// Bấm vào đâu trong ô (trừ biểu tượng lịch) cũng bắt đầu gõ từ phần "ngày"; Tab / Shift+Tab sang ô kế tiếp (không đi qua tháng, năm);
// Esc hoặc Delete xóa cả ô (bỏ lọc theo ô đó).
function oNgay(id, k, min, max, sai) {
  return h('input', { id, class: 'in', type: 'date', min: min || null, max: max || null, value: S[k], 'aria-invalid': sai ? 'true' : null,
    'aria-describedby': sai ? 'loi-ngay' : null, title: 'Gõ ngày, tháng, năm. Esc hoặc Delete để xóa ngày.',
    oninput: (e) => locNgay(k, e.target),
    onmousedown: (e) => {
      if (e.button !== 0 || e.clientX > e.target.getBoundingClientRect().right - 36) return;   // biểu tượng lịch: để trình duyệt mở lịch
      e.preventDefault();
      chotLocNgay();                                   // ô kia còn lọc chờ áp dụng thì áp dụng luôn (trang có thể được vẽ lại)
      const o = document.getElementById(id);
      if (!o) return;
      if (document.activeElement === o) o.blur();
      o.focus();                                       // đưa con trỏ về phần đầu tiên của ô: "ngày"
    },
    onkeydown: (e) => {
      const el = e.target;
      if (e.key === 'Enter') { e.preventDefault(); locNgay(k, el, true); }
      else if (e.key === 'Escape' || e.key === 'Delete') { e.preventDefault(); el.value = ''; locNgay(k, el, true); }
      else if (e.key === 'Backspace') setTimeout(() => { if (el.isConnected && !el.value && !el.validity.badInput) locNgay(k, el); }, 0);   // xóa nốt phần cuối: trình duyệt không báo "input" (giá trị vẫn rỗng)
      else if (e.key === 'Tab' && !e.altKey && !e.ctrlKey) {
        e.preventDefault();
        locNgay(k, el, true);
        const o = document.getElementById(id), t = o && oKeTiep(o, e.shiftKey);
        if (t) t.focus();
      }
    } });
}

function mainView() {
  const all = S.state === 'error' ? [] : dongCongTy();
  const list = S.state === 'ok' ? sapXep(locCongTy(all)) : [];
  const n = list.length;
  const stErr = S.state === 'error', stLoad = S.state === 'loading';
  const stEmpty = S.state === 'ok' && all.length === 0, stNoRes = S.state === 'ok' && all.length > 0 && n === 0;
  const regs = S.rows;
  const minD = regs.map((r) => r.thoi_gian_gui.slice(0, 10)).sort()[0] || '';
  const boLoc = () => { huyLocNgay(); S.q = ''; S.from = ''; S.to = ''; S.nhom = 'tat_ca'; render(); };
  const ngayNguoc = !!(S.from && S.to && S.from > S.to);
  const xuatTat = stErr || stLoad || n === 0;
  const soDk = all.filter((r) => r.reg).length, soChuaDk = all.length - soDk;
  const soXn = regs.filter((r) => r.xac_nhan === 'xac_nhan').length, soLoai = regs.filter((r) => r.xac_nhan === 'loai').length, soCho = regs.length - soXn - soLoai;
  const dirTxt = (k) => (S.sk === k ? (S.dir === 1 ? 'ascending' : 'descending') : 'none');
  const header = dauTrang(h('div', { class: 'bv-brand' }, logo(52)), true);   // như trang bệnh viện: chỉ logo + tên tài khoản (bấm để đăng xuất)

  const tools = h('div', { class: 'tools' },
    h('div', { class: 'fld grow' },
      h('div', { class: 'sbox' }, ic('search', 20, 2),
        h('input', { id: 'timkiem', class: 'in', type: 'search', value: S.q, placeholder: 'Tìm theo họ tên, mã khám hoặc mã đăng ký', 'aria-label': 'Tìm theo họ tên, mã khám hoặc mã đăng ký', autocomplete: 'off',
          oninput: (e) => { S.q = e.target.value; render(); } }))),
    h('fieldset', { class: 'dates' }, h('legend', {}, 'Ngày gửi'),
      h('div', { class: 'row' }, h('label', { for: 'tungay' }, 'Từ'),
        oNgay('tungay', 'from', minD, S.to || todayISO(), ngayNguoc),
        h('label', { for: 'denngay' }, 'đến'),
        oNgay('denngay', 'to', S.from || minD, todayISO(), ngayNguoc)),
      ngayNguoc ? h('p', { id: 'loi-ngay', class: 'loi-ngay', role: 'alert' }, 'Ngày “Từ” đang sau ngày “đến”.') : null),
    (S.q.trim() || S.nhom !== 'tat_ca') ? h('button', { type: 'button', class: 'txt', onclick: boLoc }, 'Xóa bộ lọc') : null,   // lọc theo ngày thì xóa ngay trong ô ngày (Esc / Delete)
    h('div', { class: 'acts' },
      btn('Thêm danh sách', 'plus', 'sec', moThem, { id: 'b-them', disabled: stErr || stLoad }),
      S.batBuocMa ? null : btn('Gửi đường dẫn khai báo', 'link', 'sec', () => moOv('link'), { id: 'b-link' }),
      btn('Xuất Excel', 'download', 'sec', () => moOv('export'), { id: 'b-export', disabled: xuatTat, 'aria-describedby': xuatTat ? 'xuat-ly-do' : null }),
      btn(soCho ? `Xác nhận danh sách (${soCho} chờ)` : 'Xác nhận danh sách', 'check', '', moXacNhan, { id: 'b-xac-nhan', disabled: stErr || stLoad || !regs.length })));
  const nhom = h('div', { class: 'nhom', role: 'group', 'aria-label': 'Lọc theo trạng thái' },
    Object.entries(NHOM_LOC).map(([k, t]) => {
      const so = k === 'tat_ca' ? all.length : k === 'chua' ? soChuaDk : k === 'da' ? soDk : soCho;
      return h('button', { type: 'button', class: 'chip' + (S.nhom === k ? ' on' : ''), id: 'nhom-' + k, 'aria-pressed': String(S.nhom === k), onclick: () => { S.nhom = k; render(); } }, `${t} (${so})`);
    }));

  const lyDo = xuatTat && !stEmpty ? h('p', { id: 'xuat-ly-do', class: 'stat', style: 'border-top:0;padding-top:0' }, stErr ? 'Chưa xuất được Excel vì chưa tải được danh sách.' : stLoad ? 'Đang tải danh sách…' : 'Chưa có dòng nào để xuất Excel.') : null;

  let body;
  if (stLoad) body = h('p', { class: 'loading', role: 'status' }, 'Đang tải danh sách…');
  else if (stErr) body = h('div', { class: 'empty bad', role: 'alert' }, h('div', { class: 'circ' }, ic('alert', 34, 2)), h('h2', {}, 'Không tải được danh sách'),
    h('p', {}, `Kết nối đến hệ thống bị gián đoạn. Dữ liệu không bị ảnh hưởng. Vui lòng thử lại; nếu vẫn lỗi, gọi hỗ trợ phòng khám ${S.info.ho_tro.dien_thoai}.`),
    h('div', { class: 'row' }, btn('Thử lại', 'refresh', '', taiDanhSach, { id: 'b-retry' })));
  else if (stEmpty) body = h('div', { class: 'empty' }, h('div', { class: 'circ' }, ic('inbox', 34, 2)), h('h2', {}, 'Chưa có danh sách khám'),
    h('p', {}, 'Bấm “Thêm danh sách”, dán danh sách nhân viên (họ tên, ngày sinh, giới tính, số điện thoại) từ Excel. Mỗi người sẽ có một mã khám để khai báo.'),
    h('div', { class: 'row' }, btn('Thêm danh sách', 'plus', '', moThem, { id: 'b-them2' })));
  else if (stNoRes) body = h('div', { class: 'empty' }, h('div', { class: 'circ' }, ic('searchx', 34, 2)), h('h2', {}, 'Không tìm thấy kết quả'),
    h('p', {}, 'Không có ai khớp với bộ lọc hiện tại.'),
    h('div', { class: 'row' }, btn('Xóa bộ lọc', null, 'sec', boLoc, { id: 'b-clear' })));
  else {
    const th = (k, t) => h('th', { scope: 'col', 'aria-sort': dirTxt(k) },
      h('button', { type: 'button', id: 'sap-' + k, onclick: () => { S.dir = S.sk === k ? -S.dir : 1; S.sk = k; render(); } },
        t, h('span', { class: 'ar', 'aria-hidden': 'true' }, S.sk === k ? (S.dir === 1 ? '▲' : '▼') : '↕')));
    body = [
      h('div', { class: 'tw' }, h('table', { class: 'ct' },
        h('caption', {}, `Danh sách khám của ${S.cty.ten}`),
        h('thead', {}, h('tr', {}, h('th', { scope: 'col', class: 'n' }, 'STT'), th('ma', 'Mã khám'), h('th', { scope: 'col', title: 'Cấp khi nhân viên gửi khai báo; dùng tại bệnh viện (mã vạch, kiosk, in phiếu)' }, 'Mã đăng ký'), th('name', 'Họ và tên'), th('g', 'Giới tính'), th('dob', 'Ngày sinh'),
          h('th', { scope: 'col' }, 'Số điện thoại'), th('sent', 'Đăng ký'), h('th', { scope: 'col' }, 'Xác nhận'), h('th', { scope: 'col' }, 'Zalo'))),
        h('tbody', {}, list.map((r, i) => h('tr', { class: r.reg && r.reg.xac_nhan === 'loai' ? 'loai' : null, 'data-ma': r.ma || null },
          h('td', { class: 'n' }, i + 1),
          h('td', { class: 'mk' }, r.ma || '—'),
          h('td', { class: 'mk', id: 'madk-' + (r.ma || r.reg.id) }, r.reg ? r.reg.id : '—'),      // mã đăng ký: chỉ có khi đã khai báo
          h('td', {}, r.reg ? h('button', { type: 'button', class: 'open', id: 'mo-' + r.reg.id, onclick: () => moOv('detail', r.reg.id) }, r.ho_ten) : h('span', { class: 'ten-ds' }, r.ho_ten)),
          h('td', {}, r.gioi_tinh), h('td', {}, fmtDate(r.ngay_sinh)), h('td', {}, r.sdt || '—'),
          h('td', { id: 'dk-' + (r.ma || r.reg.id) }, r.reg ? h('span', { class: 'dk-ok' }, 'Đã đăng ký ', h('small', {}, fmtLuc(r.reg.thoi_gian_gui))) : h('span', { class: 'dk-chua' }, 'Chưa đăng ký')),
          h('td', { id: 'xn-' + (r.reg ? r.reg.id : r.ma) }, r.reg ? nhanXn(r.reg) : '—'),
          h('td', { id: 'zl-' + (r.ma || r.reg.id) }, oZalo(r))))))),
    ];
  }

  const main = h('main', {},
    h('div', { class: 'head' }, h('h1', {}, 'Danh sách đã đăng ký')),
    // không hiện thẻ tổng hợp và dòng thông báo: bảng nằm ngay dưới tiêu đề (số lượng xem ở các nút lọc nhanh)
    h('section', { class: 'panel', 'aria-label': 'Danh sách khám' }, tools, stEmpty || stErr || stLoad ? null : nhom, lyDo, body));
  return [header, main];
}

// ---- bảng nhập danh sách (kiểu Excel: gõ hoặc dán từ Excel)
const COT_DS = [['ho_ten', 'Họ và tên'], ['ngay_sinh', 'Ngày sinh (dd/mm/yyyy)'], ['gioi_tinh', 'Giới tính (Nam/Nữ)'], ['sdt', 'Số điện thoại']];
const dongTrong = () => ({ ho_ten: '', ngay_sinh: '', gioi_tinh: '', sdt: '' });
const khoaNhapDs = () => 'ksk_ds_nhap_' + S.tk;
function nhanDang(v) {                                   // nhận dạng tiêu đề cột khi dán cả bảng có dòng tiêu đề
  const t = norm(v).replace(/[^a-z ]/g, ' ').replace(/\s+/g, ' ').trim();
  if (/(ho va ten|ho ten|^ten|ten nhan vien|full ?name|name)/.test(t)) return 'ho_ten';
  if (/(ngay sinh|nam sinh|sinh|dob|birth)/.test(t)) return 'ngay_sinh';
  if (/(gioi tinh|gioi|gender|sex)/.test(t)) return 'gioi_tinh';
  if (/(dien thoai|sdt|so dt|phone|mobile|zalo)/.test(t)) return 'sdt';
  return null;
}
function ngayIso(v) {
  const s = String(v || '').trim();
  let m = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/.exec(s);
  if (m) { const [, d, mo, y] = m; const iso = `${y}-${mo.padStart(2, '0')}-${d.padStart(2, '0')}`; const t = new Date(iso + 'T00:00:00'); return !isNaN(t) && t.getDate() === Number(d) && iso <= todayISO() ? iso : null; }
  m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (m) { const t = new Date(s + 'T00:00:00'); return !isNaN(t) && t.getDate() === Number(m[3]) && s <= todayISO() ? s : null; }
  return null;
}
function gioiTinh(v) {
  const t = norm(v).trim();
  return ['nam', 'm', 'male', 'trai'].includes(t) ? 'Nam' : ['nu', 'f', 'female', 'gai'].includes(t) ? 'Nữ' : null;
}
function soDt(v) {
  let s = String(v || '').replace(/\D/g, '');
  if (s.startsWith('84') && s.length === 11) s = '0' + s.slice(2);
  if (s.length === 9 && !s.startsWith('0')) s = '0' + s;              // Excel làm mất số 0 đầu
  return /^0\d{9}$/.test(s) ? s : null;
}
function loiDong(r) {
  if (!r.ho_ten.trim() && !r.ngay_sinh.trim() && !r.gioi_tinh.trim() && !r.sdt.trim()) return null;   // dòng trống: bỏ qua
  const e = {};
  if (r.ho_ten.trim().length < 2) e.ho_ten = 'Nhập họ tên';
  if (!ngayIso(r.ngay_sinh)) e.ngay_sinh = 'Ngày sinh chưa đúng (dd/mm/yyyy)';
  if (!gioiTinh(r.gioi_tinh)) e.gioi_tinh = 'Nam hoặc Nữ';
  if (!soDt(r.sdt)) e.sdt = 'SĐT 10 số, bắt đầu bằng 0';
  return e;
}
function moThem() {
  let rows = null;
  try { rows = JSON.parse(localStorage.getItem(khoaNhapDs()) || 'null'); } catch { rows = null; }
  if (!Array.isArray(rows) || !rows.length) rows = Array.from({ length: 10 }, dongTrong);
  S.them = { rows, busy: false, loi: '', kq: null, srv: {}, guiZalo: S.zaloMoPhong };
  moOv('them');
}
function luuNhap() { try { localStorage.setItem(khoaNhapDs(), JSON.stringify(S.them.rows)); } catch { /* bỏ qua */ } }
function danDuLieu(ev, r0, c0) {                           // Ctrl+V: dán nhiều dòng/cột từ Excel (tab giữa các cột)
  const txt = ev.clipboardData && ev.clipboardData.getData('text/plain');
  if (!txt || (!txt.includes('\t') && !txt.includes('\n'))) return;   // dán 1 ô: để trình duyệt tự xử lý
  ev.preventDefault();
  danVanBan(txt, r0, c0);
}
function danVanBan(txt, r0, c0) {
  const dong = txt.replace(/\r/g, '').split('\n'); if (dong[dong.length - 1] === '') dong.pop();
  let o = dong.map((l) => l.split('\t'));
  const x = S.them, keys = COT_DS.map((c) => c[0]);
  const tieuDe = o[0].map(nhanDang);
  let cot;
  if (tieuDe.filter(Boolean).length >= 2) { cot = tieuDe; o = o.slice(1); r0 = x.rows.findIndex((r) => !loiDong(r) && !r.ho_ten.trim()); if (r0 < 0) r0 = x.rows.length; }
  else cot = o[0].map((_, j) => keys[c0 + j] || null);
  o.forEach((cells, i) => {
    while (x.rows.length <= r0 + i) x.rows.push(dongTrong());
    cells.forEach((v, j) => { if (cot[j]) x.rows[r0 + i][cot[j]] = cot[j] === 'gioi_tinh' ? (gioiTinh(v) || v.trim()) : v.trim(); });
  });
  const cuoi = x.rows[x.rows.length - 1];
  if (cuoi.ho_ten || cuoi.ngay_sinh || cuoi.gioi_tinh || cuoi.sdt) x.rows.push(dongTrong());   // luôn còn một dòng trống ở cuối
  x.srv = {}; luuNhap(); S.focusOv = false; render();
}
async function luuDanhSach() {
  const x = S.them;
  if (!x || x.busy) return;
  const day = x.rows.map((r, i) => ({ r, i, e: loiDong(r) })).filter((k) => k.e);
  if (!day.length) { x.loi = 'Chưa có dòng nào.'; render(); return; }
  if (day.some((k) => Object.keys(k.e).length)) { x.loi = 'Còn ô chưa đúng (tô đỏ). Sửa rồi lưu lại.'; S.focusOv = false; render(); return; }
  x.busy = true; x.loi = ''; render();
  try {
    const nguoi = day.map(({ r }) => ({ ho_ten: r.ho_ten.trim(), ngay_sinh: ngayIso(r.ngay_sinh), gioi_tinh: gioiTinh(r.gioi_tinh), sdt: soDt(r.sdt) }));
    const kq = await api('danh-sach-kham', { body: { nguoi, gui_zalo: x.guiZalo } });
    try { localStorage.removeItem(khoaNhapDs()); } catch { /* bỏ qua */ }
    S.ov = 'none'; S.them = null;
    const zl = kq.zalo || [], zlLoi = zl.filter((k) => k.trang_thai !== 'da_gui').length;
    S.toast = { text: `Đã thêm ${kq.them} người vào danh sách khám, mỗi người một mã khám.`
      + (zl.length ? ` Đã gửi mã khám qua Zalo cho ${zl.length - zlLoi} người` + (zlLoi ? `; ${zlLoi} người gửi lỗi (xem cột Zalo, bấm “Gửi lại”).` : '.') : '')
      + (kq.trung.length ? ` ${kq.trung.length} người đã có trong danh sách (bỏ qua): ${kq.trung.map((t) => t.ho_ten).slice(0, 5).join(', ')}${kq.trung.length > 5 ? '…' : ''}.` : '') };
    await taiDanhSach();
  } catch (e) {
    if (e.status === 401) return xuLy401(e);
    x.busy = false; x.loi = e.status ? e.message : 'Không kết nối được hệ thống.';
    x.srv = (e.data && e.data.chi_tiet) || {};
    render();
  }
}
// Gửi (lại) mã khám qua Zalo cho một người từ cột Zalo; lần gửi đầu nằm trong "Thêm danh sách".
// Kết quả hiện ngay ở cột Zalo (Đã gửi + giờ mới / Lỗi gửi, rê chuột xem lý do).
async function guiZalo(id, ten) {
  if (S.zaloBusy) return;
  S.zaloBusy = id; render();
  try {
    const kq = (await api('zalo/gui', { body: { ids: [id] } })).ket_qua;
    const loi = kq.filter((k) => k.trang_thai !== 'da_gui');
    S.toast = { text: loi.length ? `Gửi Zalo cho ${ten} không thành công: ${loi[0].loi || 'lỗi gửi'}.` : `Đã gửi mã khám qua Zalo cho ${ten}.` };
    S.zaloBusy = false;
    await taiDanhSach();
    return;
  } catch (e) {
    S.zaloBusy = false;
    if (e.status === 401) return xuLy401(e);
    S.toast = { text: `Chưa gửi được Zalo cho ${ten}: ${e.status ? e.message : 'không kết nối được hệ thống'}.` };
  }
  render();
}

// ---- lớp phủ
function overlay() {
  if (S.expired) {
    return h('div', { class: 'dim' }, h('div', { class: 'dlg alertdlg', role: 'alertdialog', 'aria-modal': 'true', 'aria-labelledby': 'hp-title', 'aria-describedby': 'hp-desc' },
      h('div', { class: 'circ', 'aria-hidden': 'true' }, ic('clock', 32, 2)),
      h('h2', { id: 'hp-title' }, 'Phiên đăng nhập đã hết hạn'),
      h('p', { id: 'hp-desc' }, 'Để bảo vệ thông tin cá nhân, hệ thống đã tự đăng xuất do lâu không thao tác. Vui lòng đăng nhập lại để tiếp tục.'),
      btn('Đăng nhập lại', null, '', () => toLogin(), { id: 'b-relogin' })));
  }
  if (S.ov === 'none') return null;
  const wrap = (cls, side, inner) => h('div', { class: 'dim' + (side ? ' side' : ''), onmousedown: (e) => { if (e.target === e.currentTarget) dongOv(); } }, h('div', { class: 'dlg ' + cls, role: 'dialog', 'aria-modal': 'true' }, ...inner));
  const hd = (id, title) => h('div', { class: 'hd' }, h('h2', { id }, title), closeBtn(dongOv));

  if (S.ov === 'detail') {
    const r = S.rows.find((x) => x.id === S.sel) || { ho_ten: '', gioi_tinh: '', ngay_sinh: '', cccd4: '', thoi_gian_gui: '' };
    const d = wrap('drawer', true, [hd('dt-title', 'Thông tin người đăng ký'),
      h('div', { class: 'bd' },
        h('div', { class: 'who2' }, h('div', { class: 'av', 'aria-hidden': 'true' }, r.ho_ten.split(' ').pop().charAt(0)), h('div', {}, h('div', { class: 'nm' }, r.ho_ten), h('div', { class: 'sub' }, 'Đợt khám: ' + (S.dot || '')))),
        h('dl', {}, ...[['Họ và tên', r.ho_ten], ['Giới tính', r.gioi_tinh], ['Ngày sinh', fmtDate(r.ngay_sinh)], ['Số CCCD', ['********' + r.cccd4, ' ', h('span', { class: 'tm' }, '(4 số cuối)')]],
          ['Thời gian gửi', `${fmtDate(r.thoi_gian_gui)} lúc ${fmtTime(r.thoi_gian_gui)}`], ['Gói khám', nhanXn(r)]].map(([k, v]) => h('div', { class: 'r' }, h('dt', {}, k), h('dd', {}, v)))),
        h('div', { class: 'note', role: 'note' }, ic('lock', 20, 2), h('div', {}, h('p', { style: 'font-weight:700' }, 'Thông tin sức khỏe không hiển thị cho công ty'),
          h('p', { style: 'color:var(--ink2)' }, 'Bệnh viện chỉ chia sẻ thông tin cơ bản để công ty đối chiếu danh sách đăng ký.')))),
      h('div', { class: 'ft' }, btn('Đóng', null, 'sec', dongOv, { id: 'b-close' }))]);
    d.firstChild.setAttribute('aria-labelledby', 'dt-title');
    return d;
  }
  if (S.ov === 'export') {
    const list = locCongTy(dongCongTy()), parts = [];
    if (S.q.trim()) parts.push(`họ tên chứa “${S.q.trim()}”`);
    if (S.from || S.to) parts.push('ngày gửi' + (S.from ? ' từ ' + fmtDate(S.from) : '') + (S.to ? ' đến ' + fmtDate(S.to) : ''));
    const d = wrap('', false, [hd('ex-title', 'Xuất danh sách ra Excel'),
      h('div', { class: 'bd' },
        h('div', {}, h('p', {}, 'Số dòng sẽ xuất: ', h('strong', {}, list.length), ' người'), h('p', { style: 'color:var(--ink2)' }, 'Bộ lọc hiện tại: ' + (parts.length ? parts.join('; ') : 'không có (xuất toàn bộ)'))),
        h('div', {}, h('h3', {}, 'Các cột trong file'), h('ul', { class: 'cols' }, ['STT', 'Mã khám', 'Họ và tên', 'Giới tính', 'Ngày sinh', 'Số điện thoại', 'Đăng ký', 'Gói khám', 'Đường dẫn khai báo'].map((c) => h('li', {}, ic('check', 18, 2.4), c))),
          h('p', { style: 'color:var(--ink2);margin-top:8px' }, 'Sắp xếp theo họ và tên (A–Z). File không chứa thông tin sức khỏe.')),
        h('div', {}, h('h3', {}, 'Tên file'), h('div', { class: 'fname' }, ic('file', 20, 2), h('span', {}, tenFile('xlsx', 'DanhSachDaDangKy')))),
        h('div', { class: 'note warn', role: 'note' }, ic('alert', 20, 2), h('p', {}, h('strong', {}, 'Lưu ý: '), 'File chứa thông tin cá nhân, vui lòng bảo quản cẩn thận.')),
        S.exportErr ? h('div', { class: 'note alert', role: 'alert' }, ic('alert', 20, 2), h('p', {}, h('strong', {}, 'Lỗi: '), S.exportErr)) : null),
      h('div', { class: 'ft' }, btn('Hủy', null, 'sec', dongOv, { id: 'b-cancel' }), btn(S.exportBusy ? 'Đang tạo file…' : 'Tải xuống', 'download', '', taiXuong, { id: 'b-download', disabled: S.exportBusy }))]);
    d.firstChild.setAttribute('aria-labelledby', 'ex-title');
    return d;
  }
  if (S.ov === 'link') {
    const url = linkUrl(), cv = h('canvas', { role: 'img', 'aria-label': 'Mã QR dẫn đến trang khai báo' });
    let qrOk = true;
    try { QR.draw(cv, url, 6, 2); } catch { qrOk = false; }
    const local = !S.info.duong_dan_khai_bao && ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
    const d = wrap('', false, [hd('lk-title', 'Gửi đường dẫn khai báo'),
      h('div', { class: 'bd' },
        h('p', {}, 'Gửi đường dẫn hoặc mã QR này cho nhân viên chưa khai báo. Mỗi người tự điền thông tin trên điện thoại của mình.'),
        local ? h('div', { class: 'note warn', role: 'note' }, ic('alert', 20, 2), h('p', {}, h('strong', {}, 'Lưu ý: '), 'Đường dẫn này chỉ mở được trên máy đang chạy hệ thống (localhost). Để gửi cho nhân viên, bệnh viện cần đặt “dia_chi_cong_khai” trong data/cau_hinh.json.')) : null,
        h('div', { class: 'fld' }, h('label', { for: 'dlink' }, `Đường dẫn khai báo – ${S.dot || ''}`),
          h('div', { class: 'lk' }, h('input', { id: 'dlink', class: 'in', type: 'text', readonly: true, value: url }), btn(S.copied ? 'Đã sao chép' : 'Sao chép', 'copy', '', copy, { id: 'b-copy' })),
          h('p', { role: 'status', style: 'color:var(--action);font-size:14px;min-height:20px' }, S.copied ? '✓ Đã sao chép đường dẫn vào bộ nhớ tạm.' : '')),
        h('div', { class: 'qrbox' }, h('div', { class: 'cv' }, qrOk ? cv : h('p', {}, 'Không tạo được mã QR.')),
          h('div', {}, h('h3', {}, 'Mã QR'), h('p', {}, 'Nhân viên mở camera điện thoại và quét mã để vào trang khai báo. Có thể in và dán tại bảng tin công ty.'),
            qrOk ? btn('Tải mã QR (PNG)', 'download', 'sec', () => taiQr(url), { id: 'b-qr' }) : null))),
      h('div', { class: 'ft' }, btn('Đóng', null, 'sec', dongOv, { id: 'b-close' }))]);
    d.firstChild.setAttribute('aria-labelledby', 'lk-title');
    return d;
  }
  if (S.ov === 'them' && S.them) {
    const x = S.them;
    const kiem = x.rows.map((r) => loiDong(r));
    // vẽ lại SAU khi con trỏ đã sang ô mới (Tab / bấm chuột), để không kéo con trỏ về ô cũ
    const veLai = () => setTimeout(() => { x.srv = {}; S.focusOv = false; render(); }, 0);
    const themDongCuoi = (i) => { if (i === x.rows.length - 1) { x.rows.push(dongTrong()); veLai(); } };   // nhập vào dòng cuối: thêm dòng trống
    const diChuyen = (ev, i, j, chon) => {
      const di = ev.key === 'Enter' || (!chon && ev.key === 'ArrowDown') ? 1 : !chon && ev.key === 'ArrowUp' ? -1 : 0;   // ô chọn: mũi tên để đổi Nam/Nữ
      if (!di) return;
      ev.preventDefault();
      if (i + di >= x.rows.length) { x.rows.push(dongTrong()); S.focusOv = false; render(); }
      const n = document.getElementById(`g-${Math.max(0, i + di)}-${j}`); if (n) { n.focus(); if (n.select) n.select(); }
    };
    const o = (r, i, k, j) => {
      const e = (kiem[i] || {})[k] || ((x.srv[String(kiem.slice(0, i + 1).filter(Boolean).length)] || {})[k]);
      const chung = { id: `g-${i}-${j}`, class: 'o', 'aria-label': `${COT_DS[j][1]} dòng ${i + 1}`, 'aria-invalid': e ? 'true' : null };
      if (k === 'gioi_tinh') {                                    // giới tính: chọn Nam / Nữ (dán vẫn tự điền)
        const gt = gioiTinh(r[k]), la = r[k] && !gt ? r[k] : null;          // giá trị dán vào không phải Nam/Nữ: vẫn hiện để sửa (ô đỏ)
        return h('td', { class: e ? 'sai' : null, title: e || null }, h('select', { ...chung,
          onchange: (ev) => { r[k] = ev.target.value; luuNhap(); themDongCuoi(i); veLai(); },
          onpaste: (ev) => {                                       // dán vào ô chọn: 1 giá trị ("nam", "Nữ"…) hoặc cả bảng
            const t = ev.clipboardData && ev.clipboardData.getData('text/plain');
            if (t) { ev.preventDefault(); danVanBan(t, i, j); }
          },
          onkeydown: (ev) => diChuyen(ev, i, j, true) },
          h('option', { value: '', selected: !r[k] }, ''), la ? h('option', { value: la, selected: true }, la) : null,
          ['Nam', 'Nữ'].map((v) => h('option', { value: v, selected: gt === v }, v))));
      }
      return h('td', { class: e ? 'sai' : null, title: e || null }, h('input', { ...chung, value: r[k],
        oninput: (ev) => { r[k] = ev.target.value; luuNhap(); if (ev.target.value) themDongCuoi(i); },
        onchange: veLai,
        onpaste: (ev) => danDuLieu(ev, i, j),
        onkeydown: (ev) => diChuyen(ev, i, j, false) }));
    };
    const d = wrap('rong-lon', false, [hd('ds-title', 'Thêm danh sách khám'),
      h('div', { class: 'bd form-ds' },
        h('div', { class: 'tw bang-ds' }, h('table', { class: 'ds-t' },
          h('caption', {}, 'Danh sách nhân viên khám'),
          h('thead', {}, h('tr', {}, h('th', { class: 'n', scope: 'col' }, '#'), COT_DS.map(([, t]) => h('th', { scope: 'col' }, t, ' *')))),
          h('tbody', {}, x.rows.map((r, i) => h('tr', {}, h('td', { class: 'n' }, i + 1), COT_DS.map(([k], j) => o(r, i, k, j))))))),
        x.loi ? h('div', { class: 'note alert', role: 'alert' }, ic('alert', 20, 2), h('p', {}, h('strong', {}, 'Chưa lưu được: '), x.loi)) : null),
      h('div', { class: 'ft ft-zalo' },
        h('div', { class: 'chon-zalo' },
            h('label', {}, h('input', { type: 'checkbox', id: 'ds-zalo', checked: x.guiZalo, disabled: x.busy || !S.zaloMoPhong,
            onchange: (ev) => { x.guiZalo = ev.target.checked; S.focusOv = false; render(); } }), S.zaloMoPhong ? 'Mô phỏng gửi mã khám qua Zalo sau khi lưu' : 'Gửi qua Zalo (chưa kết nối)'),
          h('p', { id: 'ds-zalo-gy' }, S.zaloMoPhong
            ? 'Chỉ mô phỏng, không gửi tin thật. Mỗi người có mã khám và đường dẫn riêng; người đã có trong danh sách không được gửi lại.'
            : 'Zalo chưa được tích hợp. Lưu danh sách rồi xuất Excel để lấy mã khám và đường dẫn riêng gửi cho nhân viên.')),
        h('div', { class: 'ft-nut' },
          btn('Hủy', null, 'sec', () => { try { localStorage.removeItem(khoaNhapDs()); } catch { /* bỏ qua */ } dongOv(); }, { id: 'b-cancel' }),   // Hủy: bỏ bản nháp
          btn(x.busy ? 'Đang lưu…' : x.guiZalo ? 'Lưu, cấp mã khám và gửi Zalo' : 'Lưu và cấp mã khám', x.guiZalo ? 'send' : 'check', '', luuDanhSach,
            { id: 'ds-luu', disabled: x.busy, 'aria-describedby': 'ds-zalo-gy' })))]);
    d.firstChild.setAttribute('aria-labelledby', 'ds-title');
    return d;
  }
  if (S.ov === 'xacnhan' && S.xn) {
    const x = S.xn, rows = theoTen(rowsDot()), goi = Object.entries(S.goiKham);
    const ketQua = rows.map((r) => ({ r, d: x.dong[r.id] })), xnDs = ketQua.filter((k) => k.d.chon);
    const demGoi = goi.map(([v, t]) => [t, xnDs.filter((k) => (k.d.khoa ? k.r.goi : k.d.goi || x.macDinh) === v).length]).filter(([, n]) => n);
    const moKhoa = ketQua.filter((k) => !k.d.khoa);
    const tatCa = moKhoa.length && moKhoa.every((k) => k.d.chon);
    const d = wrap('drawer rong', true, [hd('xn-title', 'Xác nhận danh sách khám'),
      h('div', { class: 'bd form-xn' },
        h('p', {}, 'Chọn gói khám chung cho cả danh sách. Có thể nâng gói cho từng người (ví dụ nhân viên cấp cao) và bỏ tích người không thuộc danh sách khám. Chỉ người đã xác nhận mới được bệnh viện đưa vào khám, in phiếu.'),
        h('fieldset', { class: 'goi-chung' }, h('legend', {}, 'Gói khám chung'),
          goi.map(([v, t]) => h('label', { class: 'rad' + (x.macDinh === v ? ' on' : '') },
            h('input', { type: 'radio', name: 'xn-goi', id: 'xn-goi-' + v, checked: x.macDinh === v, onchange: () => { x.macDinh = v; S.focusOv = false; render(); } }), h('b', {}, t)))),
        h('div', { class: 'tw xn-bang' }, h('table', { class: 'xn-t' },
          h('caption', {}, 'Người đăng ký cần xác nhận'),
          h('thead', {}, h('tr', {},
            h('th', { scope: 'col', class: 'c' }, h('input', { type: 'checkbox', id: 'xn-tat-ca', 'aria-label': 'Chọn tất cả', checked: !!tatCa, disabled: !moKhoa.length,
              onchange: (e) => { moKhoa.forEach((k) => { k.d.chon = e.target.checked; }); S.focusOv = false; render(); } })),
            h('th', { scope: 'col' }, 'Họ và tên'), h('th', { scope: 'col' }, 'Ngày sinh'), h('th', { scope: 'col' }, 'Gói khám'), h('th', { scope: 'col' }, 'Hiện tại'))),
          h('tbody', {}, ketQua.map(({ r, d: dg }) => h('tr', { class: dg.chon ? null : 'loai' },
            h('td', { class: 'c' }, h('input', { type: 'checkbox', id: 'xn-chon-' + r.id, checked: dg.chon, disabled: dg.khoa, 'aria-label': `Xác nhận ${r.ho_ten}`,
              onchange: (e) => { dg.chon = e.target.checked; S.focusOv = false; render(); } })),
            h('td', {}, h('label', { for: 'xn-chon-' + r.id }, r.ho_ten)), h('td', {}, fmtDate(r.ngay_sinh)),
            h('td', {}, dg.khoa ? h('span', { class: 'goi-cho' }, 'Đã vào OH — liên hệ bệnh viện để đổi')
              : h('select', { id: 'xn-g-' + r.id, class: 'in sm', disabled: !dg.chon, 'aria-label': `Gói khám của ${r.ho_ten}`,
                onchange: (e) => { dg.goi = e.target.value || null; S.focusOv = false; render(); } },
                h('option', { value: '', selected: !dg.goi }, `Theo gói chung (${S.goiKham[x.macDinh]})`),
                goi.map(([v, t]) => h('option', { value: v, selected: dg.goi === v }, t)))),
            h('td', {}, nhanXn(r))))))),
        h('p', { class: 'xn-tom', role: 'status' }, `Sẽ xác nhận ${xnDs.length} người`, demGoi.length ? ` (${demGoi.map(([t, n]) => `${t}: ${n}`).join(', ')})` : '',
          ` · loại ${ketQua.length - xnDs.length} người.`),
        x.loi ? h('div', { class: 'note alert', role: 'alert' }, ic('alert', 20, 2), h('p', {}, h('strong', {}, 'Chưa lưu được: '), x.loi)) : null),
      h('div', { class: 'ft' }, btn('Hủy', null, 'sec', dongOv, { id: 'b-cancel' }),
        btn(x.busy ? 'Đang lưu…' : 'Xác nhận', 'check', '', luuXacNhan, { id: 'xn-luu', disabled: x.busy || !moKhoa.length }))]);
    d.firstChild.setAttribute('aria-labelledby', 'xn-title');
    return d;
  }
  if (S.ov === 'help') {
    const ht = S.info.ho_tro;
    const d = wrap('sm', false, [hd('ht-title', 'Hỗ trợ'),
      h('div', { class: 'bd' },
        h('div', { class: 'sup' }, h('div', { class: 'circ', 'aria-hidden': 'true' }, ic('phone', 22, 2)), h('div', {}, h('p', {}, 'Điện thoại phòng khám'), h('a', { href: 'tel:' + ht.dien_thoai.replace(/\s+/g, '') }, ht.dien_thoai))),
        h('div', { class: 'sup' }, h('div', { class: 'circ', 'aria-hidden': 'true' }, ic('clock', 22, 2)), h('div', {}, h('p', {}, 'Giờ làm việc'), h('p', { style: 'color:var(--ink);font-size:16px;line-height:24px' }, ht.gio_lam_viec))),
        h('p', { style: 'color:var(--ink2)' }, 'Khi gọi, vui lòng cho biết tên công ty và đợt khám.')),
      h('div', { class: 'ft' }, btn('Đóng', null, 'sec', dongOv, { id: 'b-close' }))]);
    d.firstChild.setAttribute('aria-labelledby', 'ht-title');
    return d;
  }
  return null;
}

// ---- hành động
function moXacNhan() {
  const rows = rowsDot(), dem = {};
  rows.filter((r) => r.xac_nhan === 'xac_nhan').forEach((r) => { dem[r.goi] = (dem[r.goi] || 0) + 1; });
  const macDinh = Object.keys(dem).sort((a, b) => dem[b] - dem[a])[0] || Object.keys(S.goiKham)[0];
  const dong = {};
  rows.forEach((r) => { dong[r.id] = { chon: r.xac_nhan !== 'loai', goi: r.xac_nhan === 'xac_nhan' && r.goi !== macDinh ? r.goi : null, khoa: !!r.khoa }; });
  S.xn = { macDinh, dong, busy: false, loi: '' };
  moOv('xacnhan');
}
async function luuXacNhan() {
  const x = S.xn;
  if (!x || x.busy) return;
  const muc = Object.entries(x.dong).filter(([, d]) => !d.khoa)
    .map(([ma, d]) => (d.chon ? { ma, trang_thai: 'xac_nhan', goi: d.goi || x.macDinh } : { ma, trang_thai: 'loai' }));
  x.busy = true; x.loi = ''; S.focusOv = false; render();
  try {
    await api('xac-nhan', { body: { muc } });
    const so = muc.filter((m) => m.trang_thai === 'xac_nhan').length;
    S.ov = 'none'; S.xn = null;
    S.toast = { text: `Đã xác nhận ${so} người${muc.length - so ? `, loại ${muc.length - so} người` : ''}. Bệnh viện thấy gói khám ngay.` };
    await taiDanhSach();
  } catch (e) {
    if (e.status === 401) return xuLy401(e);
    x.busy = false; x.loi = e.status ? e.message : 'Không kết nối được hệ thống.'; render();
  }
}
async function taiXuong() {
  S.exportBusy = true; S.exportErr = ''; render();
  try {
    const dong = theoTen(locCongTy(dongCongTy()));
    const ds = dong.filter((r) => r.p).map((r) => r.p.id), ids = dong.filter((r) => !r.p).map((r) => r.reg.id);
    const r = await api('xuat-excel', { body: { ds, ids }, raw: true });
    const blob = await r.blob(), name = tenFile('xlsx', 'DanhSachDaDangKy');
    luuFile(blob, name);
    S.ov = 'none'; S.toast = { name, n: dong.length };
  } catch (e) {
    if (e.status === 401) { S.exportBusy = false; return xuLy401(e); }
    S.exportErr = 'Không tải được file. Vui lòng thử lại; nếu vẫn lỗi, gọi hỗ trợ phòng khám.';
  }
  S.exportBusy = false; armIdle(); render();
}
function luuFile(blob, name) {
  const u = URL.createObjectURL(blob), a = h('a', { href: u, download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(u), 10000);
}
async function copy() {
  const url = linkUrl();
  let ok = false;
  try { await navigator.clipboard.writeText(url); ok = true; } catch {
    const i = document.getElementById('dlink'); i.select();
    try { ok = document.execCommand('copy'); } catch { ok = false; }
  }
  S.copied = ok; S.focusOv = false; render();
}
function taiQr(url) {
  const cv = document.createElement('canvas');
  QR.draw(cv, url, 12, 4);
  cv.toBlob((b) => luuFile(b, tenFile('png', 'MaQR')), 'image/png');
}

// ---- vẽ
function render() {
  const a = document.activeElement, id = a && a.id, ss = a && a.selectionStart, se = a && a.selectionEnd, y = window.scrollY;
  const root = document.getElementById('app');
  const bv = S.vaiTro === 'benh_vien';
  const nodes = S.view === 'login' ? [loginView()] : S.view === 'doi_mk' ? [doiMatKhauView()] : S.view === 'main' ? (bv ? bvView() : mainView()) : [h('p', { class: 'loading', role: 'status' }, 'Đang mở…')];
  const ov = S.view === 'main' ? (bv && !S.expired ? bvOverlay() : overlay()) : null;
  root.replaceChildren(...nodes, ...(ov ? [ov] : []));
  document.body.style.overflow = ov ? 'hidden' : '';
  document.body.classList.toggle('bv-co-dinh', bv && S.view === 'main' && !S.expired && !!(S.bv && S.bv.data) && S.bv.tab !== 'le');   // trang bệnh viện: chỉ cuộn trong bảng (tab khách lẻ cuộn cả trang)
  document.body.classList.toggle('ct-co-dinh', !bv && S.view === 'main' && !S.expired && S.state === 'ok');              // trang công ty: cũng chỉ cuộn trong bảng
  document.body.classList.toggle('trang-bv', S.view === 'main');                                                         // trang quản lý (bệnh viện, công ty): rộng hết màn hình
  window.scrollTo(0, y);
  if (ov && S.focusOv) {
    S.focusOv = false;
    const f = (S.ov === 'them' && document.getElementById('g-0-0')) || ov.querySelector('button, input, [href]');   // bảng nhập danh sách: ô đầu tiên
    if (f) f.focus({ preventScroll: true });
  } else if (!ov && S.opener && !id) {
    const o = document.getElementById(S.opener); S.opener = null; if (o) o.focus({ preventScroll: true });
  } else if (id) {
    const el = document.getElementById(id);
    if (el) { el.focus({ preventScroll: true }); try { if (ss != null) el.setSelectionRange(ss, se); } catch { /* không phải ô văn bản */ } }
  }
}

// Esc đóng hộp thoại; Tab xoay vòng trong hộp thoại đang mở
document.addEventListener('keydown', (ev) => {
  if (S.view !== 'main') return;
  const dlg = document.querySelector('.dlg');
  if (!dlg) return;
  if (ev.key === 'Escape' && !S.expired) { ev.preventDefault(); dongOv(); return; }
  if (ev.key !== 'Tab') return;
  const f = [...dlg.querySelectorAll('button, input, a[href], select, [tabindex]:not([tabindex="-1"])')].filter((x) => !x.disabled && x.offsetParent !== null);
  if (!f.length) return;
  const first = f[0], last = f[f.length - 1];
  if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
  else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
});

async function boot() {
  render();
  try { const info = await api('thong-tin'); S.info.ho_tro = info.ho_tro; S.demo = info.demo === true; S.zaloMoPhong = info.zalo_mo_phong === true; } catch { /* dùng giá trị giữ chỗ */ }
  try {
    const t = await api('toi');
    Object.assign(S, { view: 'main', vaiTro: t.vai_tro, tk: t.tai_khoan, idleSec: t.het_phien_giay || 900 });
    if (t.phai_doi_mat_khau) return moDoiMatKhau();
    await taiTrang();
  } catch (e) {
    S.view = 'login';
    S.loginErr = e.status ? '' : 'Không kết nối được hệ thống. Vui lòng kiểm tra mạng rồi thử lại.';
    render();
  }
}
addEventListener('DOMContentLoaded', boot); // chờ mọi file script (gồm quan-ly-bv.js) nạp xong
