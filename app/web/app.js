/* Khai báo thông tin khám sức khỏe — giao diện (không cần build, không cần thư viện ngoài) */
'use strict';

// ============================================================ tiện ích DOM
const NS = 'http://www.w3.org/2000/svg';
const ICONS = {
  check: '<path d="M20 6 9 17l-5-5"/>',
  right: '<path d="m9 18 6-6-6-6"/>',
  left: '<path d="m15 18-6-6 6-6"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  qr: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/>',
  cal: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  alert: '<circle cx="12" cy="12" r="10"/><path d="M12 8v5M12 16.5v.01"/>',
  wifi: '<path d="M2 2l20 20M8.5 16.4a5 5 0 0 1 7 0M2 8.8a15 15 0 0 1 4.2-2.6M10.7 5.1A15 15 0 0 1 22 8.8M5 12.9a10 10 0 0 1 5.2-2.7M15 11.1a10 10 0 0 1 4 1.8M12 20h.01"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  barcode: '<path d="M3 5v14M7 5v14M10 5v14M14 5v14M17 5v14M21 5v14"/>',
  send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  home: '<path d="m3 11 9-8 9 8"/><path d="M5 10v10h14V10"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
};

function ic(name, size = 24, sw = 2.4, color) {
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('width', size);
  s.setAttribute('height', size);
  s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('fill', 'none');
  s.setAttribute('stroke', color || 'currentColor');
  s.setAttribute('stroke-width', sw);
  s.setAttribute('stroke-linecap', 'round');
  s.setAttribute('stroke-linejoin', 'round');
  s.setAttribute('aria-hidden', 'true');
  s.innerHTML = ICONS[name];
  return s;
}

function add(el, kids) {
  for (const c of kids.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c.nodeType ? c : document.createTextNode(String(c)));
  }
}

// Văn bản người dùng luôn đi qua createTextNode nên không bị chèn HTML.
function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'class') e.className = v;
    else if (v === true) e.setAttribute(k, '');
    else e.setAttribute(k, v);
  }
  add(e, kids);
  return e;
}

const norm = (s) => String(s).normalize('NFD').replace(/[̀-ͯ]/g, '')
  .replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();

// ============================================================ trạng thái + bản nháp
const KEY = 'ksk_ban_nhap_v1';
const INVITATION_KEY = 'ksk_ma_dang_khai_v1';
let ORDER = ['ca_nhan', 'giay_to', 'bo_sung', 'gia_dinh', 'ban_than', 'xem_lai', 'hoan_tat'];
// Khách lẻ khám tổng quát (mở từ mã QR tại quầy): thêm bước chọn gói khám
const ORDER_LE = ['ca_nhan', 'giay_to', 'bo_sung', 'goi', 'gia_dinh', 'ban_than', 'xem_lai', 'hoan_tat'];
const TITLES = { ca_nhan: 'Thông tin cá nhân', giay_to: 'Giấy tờ và địa chỉ',
  bo_sung: 'Thông tin bổ sung', goi: 'Gói khám', gia_dinh: 'Tiền sử gia đình', ban_than: 'Tiền sử bản thân', xem_lai: 'Xem lại và gửi' };
const SECTION = { ca_nhan: 'a', giay_to: 'a', bo_sung: 'a', goi: 'd', gia_dinh: 'b', ban_than: 'c' };
const FIRST_OF = { a: 'ca_nhan', b: 'gia_dinh', c: 'ban_than', d: 'goi' };
const CCCD_KHONG_KHOP = 'Số CCCD không khớp với ngày sinh/giới tính, vui lòng kiểm tra lại';

// Tiền sử gia đình: tích từng bệnh; "khong" = Gia đình không có ai mắc bệnh nào (loại trừ các ô còn lại)
const blankGd = () => ({ khong: false, benh: [], khac_chon: false, khac: '' });

const blank = () => ({
  cong_ty: null,
  ho_ten: '', gioi_tinh: '', ns: { d: '', m: '', y: '' }, sdt: '',
  cccd: '', nc: { d: '', m: '', y: '' }, noi_cap: '', tt: { tinh: '', xa: '', so: '' },
  dan_toc: '', nghe: '', giong: null, nh: { tinh: '', xa: '', so: '' },
  gd: blankGd(), bt: {}, benh_khac: '',
  // khách lẻ: đối tượng khám, nơi làm việc / học tập (không bắt buộc), người giám hộ (dưới 18 tuổi), gói khám, đã kiểm tra CCCD
  doi_tuong: '', noi_lv: '', gh: { ten: '', qh: '', sdt: '' }, goi: '', da_kt: false,
});

const S = {
  cfg: null, screen: 'ca_nhan', group: 0, d: blank(), errs: {}, showErr: false,
  fromReview: false, ref: null, sending: false, netErr: null, srvErr: null, expand: false,
  saveOk: true, resume: null,
  moi: null, moiKhoa: '', maErr: '', maBusy: false,   // mã khám do công ty gửi (thông tin điền sẵn) + khóa đã dùng (chuỗi đường dẫn / mã)
  dieuChinh: false, taiBanCu: false,                   // đang điều chỉnh bản đã gửi (form điền lại toàn bộ) / đang tải bản đó
  le: false, leHet: false,                             // khách lẻ (phiên khai báo từ mã QR tại quầy) / phiên đã hết hạn
};
// Bản nháp riêng cho từng mã khám (thiết bị dùng chung); khách lẻ có bản nháp riêng
const khoaNhap = () => (S.le ? KEY + ':le' : S.moi ? KEY + ':' + S.moi.ma : KEY);
const cache = {};

function get(path) { return path.split('.').reduce((o, k) => o[k], S.d); }
function set(path, v) {
  const ks = path.split('.');
  const last = ks.pop();
  ks.reduce((o, k) => o[k], S.d)[last] = v;
  save();
}

function save() {
  if (S.resume) { S.resume = null; const r = document.getElementById('resume'); if (r) r.remove(); } // người dùng đã sửa → bỏ lời mời tiếp tục nháp cũ
  try {
    if (S.screen === 'hoan_tat') localStorage.removeItem(khoaNhap());
    else localStorage.setItem(khoaNhap(), JSON.stringify({ screen: S.screen, group: S.group, d: S.d }));
    S.saveOk = true;
  } catch { S.saveOk = false; }
  const el = document.getElementById('saved');
  if (el) el.className = 'saved' + (S.saveOk ? '' : ' bad');
}

function loadDraft() {
  try {
    const j = JSON.parse(localStorage.getItem(khoaNhap()) || 'null');
    if (j && j.d && typeof j.d === 'object' && ORDER.includes(j.screen) && j.screen !== 'hoan_tat') {
      const d = Object.assign(blank(), j.d);
      const g = j.d.gd; // bản nháp cũ (Có/Không) có kiểu khác → bỏ phần này
      d.gd = g && typeof g === 'object' && Array.isArray(g.benh) ? Object.assign(blankGd(), g) : blankGd();
      // Chưa đổ nháp lên màn hình: thiết bị dùng chung nên để người dùng chọn tiếp tục hay xóa.
      S.resume = { screen: j.screen, group: Math.min(3, Math.max(0, j.group | 0)), d };
    }
  } catch { /* bản nháp hỏng: bỏ qua */ }
}

function clearDraft() { try { localStorage.removeItem(khoaNhap()); } catch { /* bỏ qua */ } }

// Chỉ giữ mã truy cập trong tab hiện tại để tải lại trang không mất lượt khai.
function rememberInvitation() {
  if (!S.moi || !S.moiKhoa) return;
  try { sessionStorage.setItem(INVITATION_KEY, JSON.stringify({ token: S.moiKhoa, demo: !!S.moi.demo })); } catch { /* vẫn cho phép khai khi trình duyệt chặn lưu */ }
}
function forgetInvitation() { try { sessionStorage.removeItem(INVITATION_KEY); } catch { /* bỏ qua */ } }
function activeInvitation() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(INVITATION_KEY) || 'null');
    return saved && typeof saved.token === 'string' && /^[A-Za-z0-9_~-]{6,40}$/.test(saved.token) ? saved : null;
  } catch { return null; }
}

// ============================================================ ngày tháng
function isoOf(t) {
  const { d, m, y } = t;
  if (!/^\d{1,2}$/.test(d) || !/^\d{1,2}$/.test(m) || !/^\d{4}$/.test(y)) return null;
  const D = +d, M = +m, Y = +y;
  const dt = new Date(Y, M - 1, D);
  if (Y < 1900 || dt.getFullYear() !== Y || dt.getMonth() !== M - 1 || dt.getDate() !== D) return null;
  return `${y}-${String(M).padStart(2, '0')}-${String(D).padStart(2, '0')}`;
}
const todayISO = () => { const n = new Date(); return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}-${String(n.getDate()).padStart(2, '0')}`; };
function ageOf(iso) {
  const n = new Date(), [y, m, d] = iso.split('-').map(Number);
  return n.getFullYear() - y - ((n.getMonth() + 1 < m || (n.getMonth() + 1 === m && n.getDate() < d)) ? 1 : 0);
}
const vnDate = (iso) => iso.split('-').reverse().join('/');
const anyFilled = (t) => !!(t.d || t.m || t.y);
const soNgayThang = (M, Y) => new Date(Y, M, 0).getDate();
const namNay = () => new Date().getFullYear();

// Lỗi cụ thể của một ngày (ten: 'Ngày sinh' / 'Ngày cấp'; sinh: ngày sinh ISO để so với ngày cấp). Đúng thì trả null.
function loiNgay(t, ten, sinh) {
  const { d, m, y } = t;
  if (!anyFilled(t)) return `Nhập ${ten.toLowerCase()}`;
  if (!d) return 'Chưa nhập ngày';
  if (!m) return 'Chưa nhập tháng';
  if (!y) return 'Chưa nhập năm';
  const D = +d, M = +m, Y = +y;
  if (D < 1 || D > 31) return 'Ngày chỉ từ 1 đến 31';
  if (M < 1 || M > 12) return 'Tháng chỉ từ 1 đến 12';
  if (y.length !== 4) return 'Năm gồm 4 chữ số, ví dụ 1975';
  if (Y < 1900) return `Năm chỉ từ 1900 đến ${namNay()}`;
  const n = soNgayThang(M, Y);
  if (D > n) return M === 2 ? (D === 29 ? `Năm ${Y} không phải năm nhuận, tháng 2 chỉ có 28 ngày` : `Tháng 2 năm ${Y} chỉ có ${n} ngày`) : `Tháng ${M} chỉ có ${n} ngày`;
  const iso = isoOf(t);
  if (!iso) return `${ten} chưa đúng. Ví dụ: 12 – 05 – 1975`;
  if (iso > todayISO()) return `${ten} không được sau hôm nay`;
  if (sinh && iso < sinh) return `${ten} không được trước ngày sinh (${vnDate(sinh)})`;
  return null;
}

// Lỗi thấy được ngay trong lúc gõ: chỉ xét những phần đã gõ xong (ngày "1" còn có thể thành 10–19, tháng "1" thành 10–12)
function loiNgayDangGo(t, ten, sinh) {
  const { d, m, y } = t;
  const xongD = d.length === 2 || +d >= 4, xongM = m.length === 2 || +m >= 2;
  if (d && xongD && m && xongM && y.length === 4) return loiNgay(t, ten, sinh);
  if (y.length === 4 && +y > namNay()) return `${ten} không được sau hôm nay`;
  if (d && xongD && m && xongM && +d > soNgayThang(+m, 2000)) return +m === 2 ? 'Tháng 2 chỉ có 28 hoặc 29 ngày' : `Tháng ${+m} chỉ có ${soNgayThang(+m, 2000)} ngày`;
  return null;
}

// Chặn ngay khi gõ những số không thể có. Trả câu báo lỗi nếu phải chặn.
function chanNgay(key, v) {
  if (!v) return null;
  if (key === 'd' && (v === '00' || +v > 31)) return 'Ngày chỉ từ 1 đến 31';
  if (key === 'm' && (v === '00' || +v > 12)) return 'Tháng chỉ từ 1 đến 12';
  // năm: còn ít nhất một năm từ 1900 đến năm nay bắt đầu bằng các số đã gõ (gõ "18", "3", "21"… là chặn)
  if (key === 'y' && (+v.padEnd(4, '9') < 1900 || +v.padEnd(4, '0') > namNay())) return `Năm chỉ từ 1900 đến ${namNay()}`;
  return null;
}

// ============================================================ kiểm tra từng màn
function validate(screen) {
  const e = {};
  const d = S.d;
  const addr = (a, k) => {
    if (!a.tinh) e[k + '.tinh'] = 'Chọn tỉnh / thành phố';
    if (!a.xa) e[k + '.phuong_xa'] = 'Chọn phường / xã';
  };
  if (screen === 'ca_nhan') {
    if (d.ho_ten.trim().length < 2) e.ho_ten = 'Nhập họ và tên';
    if (!d.gioi_tinh) e.gioi_tinh = 'Chọn Nam hoặc Nữ';
    const loiNs = loiNgay(d.ns, 'Ngày sinh');
    if (loiNs) e.ngay_sinh = loiNs;
    if (!d.sdt) e.sdt = 'Nhập số điện thoại';
    else if (!/^0\d{9,10}$/.test(d.sdt)) e.sdt = 'Số điện thoại chưa đúng: gồm 10 chữ số, bắt đầu bằng số 0';
    if (S.le) { if (!doiTuong()) e.doi_tuong = 'Chọn đối tượng khám'; }
    else if (!d.cong_ty) e.cong_ty = 'Chọn công ty';
  }
  if (screen === 'giay_to') {
    if (!/^\d{12}$/.test(d.cccd)) e.cccd = d.cccd ? `Số CCCD gồm 12 chữ số (đã nhập ${d.cccd.length} số)` : 'Nhập số CCCD gồm 12 chữ số';
    else if (S.le && loiCccdCheo(d.cccd, isoOf(d.ns), d.gioi_tinh)) e.cccd = CCCD_KHONG_KHOP;
    const loiNc = loiNgay(d.nc, 'Ngày cấp', isoOf(d.ns));
    if (loiNc) e.ngay_cap = loiNc;
    if (!d.noi_cap) e.noi_cap = 'Chọn nơi cấp CCCD';
    addr(d.tt, 'thuong_tru');
  }
  if (screen === 'bo_sung') {
    if (!d.dan_toc) e.dan_toc = 'Chọn dân tộc';
    if ((!S.le || (doiTuong() || {}).nhap_nghe) && !d.nghe.trim()) e.nghe_nghiep = 'Nhập nghề nghiệp';
    if (S.le && duoi18()) {
      if (d.gh.ten.trim().length < 2) e['giam_ho.ho_ten'] = 'Nhập họ tên người giám hộ';
      if (!d.gh.qh.trim()) e['giam_ho.quan_he'] = 'Nhập quan hệ với người khám';
      if (!/^0\d{9,10}$/.test(d.gh.sdt)) e['giam_ho.so_dien_thoai'] = 'Số điện thoại gồm 10 chữ số, bắt đầu bằng số 0';
    }
    if (d.giong === null) e.giong = 'Chọn Có hoặc Không';
    else if (d.giong === false) addr(d.nh, 'noi_o');
  }
  if (screen === 'goi' && !(S.cfg.goi_kham_le || []).some((g) => g.ma === d.goi)) e.goi_kham = 'Chọn gói khám';
  if (screen === 'gia_dinh') {
    if (!d.gd.khong && !d.gd.benh.length && !d.gd.khac_chon) e.gia_dinh = 'Tích vào bệnh có người mắc, hoặc chọn “Gia đình không có ai mắc bệnh nào”';
    else if (d.gd.khac_chon && !d.gd.khac.trim()) e.gd_khac = 'Ghi rõ tên bệnh';
  }
  if (screen === 'ban_than') {
    const [a, b] = S.cfg.tien_su_ban_than.nhom[S.group];
    for (let n = a; n <= b; n++) if (!d.bt[n]) e['q' + n] = 'Chưa trả lời câu này';
    const k = S.cfg.tien_su_ban_than.cau_benh_khac;
    if (k >= a && k <= b && d.bt[k] === 'co' && !d.benh_khac.trim()) e.benh_khac = 'Ghi rõ tên bệnh';
  }
  return e;
}

function validateAll() {
  const save0 = S.group;
  for (const sc of S.le ? ['ca_nhan', 'giay_to', 'bo_sung', 'goi', 'gia_dinh'] : ['ca_nhan', 'giay_to', 'bo_sung', 'gia_dinh']) {
    const e = validate(sc);
    if (Object.keys(e).length) return { screen: sc, errs: e };
  }
  for (let g = 0; g < S.cfg.tien_su_ban_than.nhom.length; g++) {
    S.group = g;
    const e = validate('ban_than');
    if (Object.keys(e).length) return { screen: 'ban_than', group: g, errs: e };
  }
  S.group = save0;
  return null;
}

// Khách lẻ: kiểm tra chéo CCCD với ngày sinh và giới tính (máy chủ kiểm tra lại y hệt).
// Chữ số thứ 4 = thế kỷ + giới tính (1900–1999: Nam 0, Nữ 1; 2000–2099: Nam 2, Nữ 3; 2100–2199: Nam 4, Nữ 5);
// chữ số 5–6 = 2 số cuối năm sinh.
function loiCccdCheo(cccd, iso, gioi) {
  if (!/^\d{12}$/.test(cccd) || !iso || !['Nam', 'Nữ'].includes(gioi)) return null;   // thiếu dữ liệu: các ô đó tự báo lỗi
  const y = +iso.slice(0, 4), tk = Math.floor(y / 100) - 19;
  if (tk < 0 || tk > 2) return CCCD_KHONG_KHOP;
  if (+cccd[3] !== 2 * tk + (gioi === 'Nữ' ? 1 : 0) || cccd.slice(4, 6) !== String(y % 100).padStart(2, '0')) return CCCD_KHONG_KHOP;
  return null;
}
const doiTuong = () => (S.cfg.doi_tuong_kham || []).find((x) => x.ma === S.d.doi_tuong);
const goiLe = () => (S.cfg.goi_kham_le || []).find((x) => x.ma === S.d.goi);
// Chưa đủ 18 tuổi (tính từ ngày sinh tại ngày khai): cần người giám hộ
const duoi18 = () => { const iso = isoOf(S.d.ns); return !!iso && ageOf(iso) < 18; };

// ============================================================ điều hướng
function go(screen, opts = {}) {
  if (screen === 'xem_lai') {
    // chỉ cho vào màn Xem lại khi dữ liệu đã đủ (bản nháp dở, nút lùi/tiến của trình duyệt)
    const bad = validateAll();
    if (bad) { go(bad.screen, { group: bad.group, pop: opts.pop }); showErrors(bad.errs); return; }
  }
  S.screen = screen;
  S.errs = {};
  S.showErr = false;
  S.netErr = S.srvErr = null;
  if (screen === 'xem_lai') { S.fromReview = false; S.expand = false; }
  S.group = opts.group ?? (screen === 'ban_than' ? 0 : S.group);
  if (opts.replace) history.replaceState({ screen }, '');
  else if (!opts.pop) history.pushState({ screen }, '');
  if (!opts.keepDraft) save();
  render();
  window.scrollTo(0, 0);
  const t = document.querySelector('h1');
  if (t) { t.tabIndex = -1; t.focus({ preventScroll: true }); }
}

function nextOf(screen) {
  const n = ORDER[ORDER.indexOf(screen) + 1];
  if (S.fromReview && SECTION[n] !== SECTION[screen]) return 'xem_lai';
  return n;
}
function prevOf(screen) {
  const p = ORDER[ORDER.indexOf(screen) - 1];
  if (S.fromReview && SECTION[p] !== SECTION[screen]) return 'xem_lai';
  return p;
}

function tryNext(screen) {
  const e = validate(screen);
  if (Object.keys(e).length) { showErrors(e); return; }
  if (screen === 'ban_than' && S.group < S.cfg.tien_su_ban_than.nhom.length - 1) {
    S.group++; S.showErr = false; S.errs = {}; save(); render(); window.scrollTo(0, 0);
    return;
  }
  go(nextOf(screen));
}

function showErrors(e) {
  S.errs = e;
  S.showErr = true;
  render();
  const first = document.querySelector('[data-err], .q.miss');
  if (first) first.scrollIntoView({ block: 'center', behavior: 'smooth' });
  const bad = document.querySelector('[aria-invalid="true"]');
  if (bad) bad.focus({ preventScroll: true });
}

function clearErr(k) {
  if (!k || !S.errs[k]) return;
  delete S.errs[k];
  document.querySelectorAll(`[data-err="${k}"]`).forEach((n) => n.remove());
  document.querySelectorAll(`[data-e="${k}"]`).forEach((n) => n.removeAttribute('aria-invalid'));
}

// vẽ lại nhưng giữ vị trí cuộn và ô đang chọn
function rerender() {
  const y = window.scrollY, a = document.activeElement;
  const k = a && a.dataset && a.dataset.k;
  const ss = a && a.selectionStart, se = a && a.selectionEnd;
  render();
  window.scrollTo(0, y);
  if (k) {
    const el = document.querySelector(`[data-k="${CSS.escape(k)}"]`);
    if (el) { el.focus({ preventScroll: true }); try { if (ss != null) el.setSelectionRange(ss, se); } catch { /* không phải ô văn bản */ } }
  }
}

// ============================================================ thành phần dùng chung
const errNode = (k) => (S.errs[k] ? h('div', { class: 'err', 'data-err': k, role: 'alert' }, ic('alert', 20, 2.4), S.errs[k]) : null);

// o.ta: dùng <textarea> một dòng thay cho <input>. Chrome cắt phần trên chữ hoa có hai dấu chồng (Ễ, Ổ, Ể...)
// trong <input> (NGUYỄN hiện thành NGUYÊN); <textarea> có khoảng đệm phía trên thì không bị cắt.
function textIn(path, o = {}) {
  const common = {
    class: 'in ' + (o.cls || '') + (o.ta ? ' ta' : ''), inputmode: o.mode, maxlength: o.max,
    autocomplete: o.ac || 'off', placeholder: o.ph, 'data-k': path, 'data-e': o.e,
    'aria-invalid': o.e && S.errs[o.e] ? 'true' : null, 'aria-label': o.aria,
  };
  const el = o.ta ? h('textarea', { ...common, rows: '1', wrap: 'off', spellcheck: 'false' })
    : h('input', { ...common, type: 'text', value: get(path) });
  if (o.ta) {
    el.value = get(path);
    el.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') ev.preventDefault(); });
  }
  el.addEventListener('input', () => {
    let v = o.ta ? el.value.replace(/[\r\n]+/g, ' ') : el.value;
    if (o.digits) v = v.replace(/\D/g, '');
    if (o.caps) v = v.toUpperCase();
    const biChan = o.chan ? o.chan(v) : null;            // số không thể có: giữ giá trị cũ
    if (biChan) v = get(path);
    if (v !== el.value) { const p = Math.min(el.selectionStart, v.length); el.value = v; try { el.setSelectionRange(p, p); } catch { /* bỏ qua */ } }
    set(path, v);
    if (o.onLoi) o.onLoi(biChan);                        // ô tự lo báo lỗi (ô ngày tháng năm)
    else clearErr(o.e);
    if (o.onInput) o.onInput(v);
    if (o.max && v.length >= o.max && o.next) {
      const n = document.querySelector(`[data-k="${o.next}"]`);
      if (n) n.focus();
    }
  });
  return el;
}

// Hiện / cập nhật / xóa lỗi của một nhóm ô ngày ngay trong lúc gõ, không vẽ lại trang (giữ con trỏ)
function datLoiNgay(e, msg) {
  const fs = document.querySelector(`[data-trio="${e}"]`);
  if (!fs) return;
  if (!msg) { clearErr(e); return; }
  S.errs[e] = msg;
  fs.querySelectorAll('[data-e]').forEach((n) => n.setAttribute('aria-invalid', 'true'));
  const cu = fs.querySelector(`[data-err="${e}"]`);
  if (cu && cu.textContent === msg) return;
  const moi = errNode(e);
  if (cu) cu.replaceWith(moi); else fs.append(moi);
}

// Ngày / Tháng / Năm: chặn số không thể có ngay khi gõ (ngày > 31, tháng > 12, năm ngoài 1900 – năm nay)
// và báo lỗi cụ thể khi đã gõ đủ (tháng 4 chỉ có 30 ngày, năm không nhuận, sau hôm nay, ngày cấp trước ngày sinh…).
function dateTrio(path, e, hint) {
  const sinh = () => (path === 'nc' ? isoOf(S.d.ns) : null);
  const onLoi = (biChan) => datLoiNgay(e, biChan || loiNgayDangGo(get(path), hint, sinh()));
  const f = (key, ph, max, next) => textIn(`${path}.${key}`, { cls: 'c', mode: 'numeric', digits: true, max, e, ph, next: next && `${path}.${next}`, aria: `${hint} – ${ph}`,
    chan: (v) => chanNgay(key, v), onLoi });
  return h('fieldset', { class: 'field', 'data-trio': e }, h('legend', { class: 'lab' }, hint),
    h('div', { class: 'dob' }, f('d', 'Ngày', 2, 'm'), f('m', 'Tháng', 2, 'y'), f('y', 'Năm', 4)), errNode(e));
}

function toggles(path, items, e, o = {}) {
  return h('div', { class: 'seg' + (o.stack ? ' stack' : '') }, items.map(([val, label]) => {
    const on = get(path) === val;
    return h('button', { type: 'button', class: 'tog', 'aria-pressed': String(on), 'data-k': `${path}:${label}`,
      onclick: () => { set(path, val); clearErr(e); rerender(); } }, on ? ic('check', 26, 3) : null, label);
  }));
}

function radios(name, options, path, e, labelOf = (x) => x) {
  return h('div', { class: 'list' }, options.map((opt) => {
    const on = get(path) === opt;
    return h('label', { class: 'choice' + (on ? ' on' : '') },
      h('input', { type: 'radio', name, checked: on, 'data-k': `${path}=${opt}`, onchange: () => { set(path, opt); clearErr(e); rerender(); } }),
      h('span', {}, labelOf(opt)));
  }));
}

function pickBtn(text, ph, onclick, e, opts = {}) {
  return h('button', { type: 'button', class: 'pick', disabled: opts.disabled, onclick, 'data-e': e, 'data-k': opts.k,
    'aria-invalid': e && S.errs[e] ? 'true' : null, 'aria-haspopup': 'dialog',
    'aria-label': opts.aria ? `${opts.aria}: ${text || 'chưa chọn'}` : null },
  h('span', { class: text ? '' : 'ph' }, text || ph), ic('right', 24, 2.4));
}

async function api(url, opts) {
  const r = await fetch(url, opts);
  let j = null;
  try { j = await r.json(); } catch { /* không phải JSON */ }
  if (!r.ok) { const er = new Error((j && j.loi) || 'Lỗi máy chủ'); er.status = r.status; er.chi_tiet = j && j.chi_tiet; throw er; }
  return j;
}
async function cached(url) { return cache[url] || (cache[url] = await api(url).catch((er) => { delete cache[url]; throw er; })); }

function addrGroup(path, ek, legend) {
  const a = get(path);
  const tinhBtn = pickBtn(a.tinh, 'Tỉnh / thành phố', async () => {
    try {
      const items = await cached('/api/dia-chi/tinh');
      openSheet({ title: 'Tỉnh / thành phố', items, selected: a.tinh, placeholder: 'Gõ tên tỉnh để tìm', opener: tinhBtn, onPick: (v) => {
        if (v !== a.tinh) { set(path + '.tinh', v); set(path + '.xa', ''); }
        clearErr(ek + '.tinh'); rerender();
      } });
    } catch (er) { notify('Không tải được danh sách tỉnh: ' + er.message); }
  }, ek + '.tinh', { k: path + '.tinh', aria: 'Tỉnh / thành phố' });
  const xaBtn = pickBtn(a.xa, 'Phường / xã', async () => {
    try {
      const items = await cached('/api/dia-chi/xa?tinh=' + encodeURIComponent(a.tinh));
      openSheet({ title: 'Phường / xã · ' + a.tinh, items, selected: a.xa, placeholder: 'Gõ tên phường / xã để tìm', opener: xaBtn, onPick: (v) => {
        set(path + '.xa', v); clearErr(ek + '.phuong_xa'); rerender();
      } });
    } catch (er) { notify('Không tải được danh sách phường / xã: ' + er.message); }
  }, ek + '.phuong_xa', { disabled: !a.tinh, k: path + '.xa', aria: 'Phường / xã' });
  return h('fieldset', { class: 'field group' }, h('legend', { class: 'lab' }, legend),
    h('div', { class: 'cols' },
      h('div', {}, tinhBtn, errNode(ek + '.tinh')),
      h('div', {}, xaBtn, errNode(ek + '.phuong_xa'))),
    textIn(path + '.so', { cls: 'text', ac: 'street-address', ph: 'Số nhà, tên đường', aria: 'Số nhà, tên đường' }));
}

// ============================================================ hộp thoại
function modal(content, { label, onClose } = {}) {
  const prev = document.activeElement;
  const dim = h('div', { class: 'dim' });
  const box = h('div', { class: 'dlg' + (content.big ? ' sheet' : '') + (content.compact ? ' compact' : ''), role: 'dialog', 'aria-modal': 'true', 'aria-label': label }, content.node || content);
  dim.append(box);
  function close() {
    document.removeEventListener('keydown', onKey, true);
    dim.remove();
    document.body.style.overflow = '';
    if (onClose) onClose();
    if (prev && prev.isConnected) prev.focus({ preventScroll: true });
  }
  function onKey(ev) {
    if (ev.key === 'Escape') { ev.stopPropagation(); close(); return; }
    if (ev.key !== 'Tab') return;
    const f = [...box.querySelectorAll('button, input, [tabindex]:not([tabindex="-1"])')].filter((x) => !x.disabled && x.offsetParent !== null);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
    else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
  }
  dim.addEventListener('mousedown', (ev) => { if (ev.target === dim) close(); });
  document.addEventListener('keydown', onKey, true);
  document.body.style.overflow = 'hidden';
  document.body.append(dim);
  return { close, box };
}

function openSheet({ title, items, selected, onPick, placeholder, search = true }) {
  const q = search ? h('input', { type: 'text', placeholder, 'aria-label': placeholder, autocomplete: 'off' }) : null;
  const list = h('div', { class: 'opts', role: 'listbox', 'aria-label': title });
  let m;
  const draw = () => {
    const f = q ? norm(q.value.trim()) : '';
    const rows = items.filter((x) => !f || norm(x).includes(f));
    list.replaceChildren(...(rows.length
      ? rows.map((x) => h('button', { type: 'button', class: 'opt', role: 'option', 'aria-selected': String(x === selected),
        onclick: () => { m.close(); onPick(x); } }, h('span', {}, x), x === selected ? ic('check', 24, 3) : null))
      : [h('div', { class: 'empty' }, 'Không tìm thấy. Thử gõ ít chữ hơn.')]));
  };
  if (q) q.addEventListener('input', draw);
  const body = h('div', { style: 'display:contents' },
    h('div', { class: 'sheet-h' }, h('h2', {}, title),
      h('button', { type: 'button', class: 'btn ghost sm', onclick: () => m.close() }, ic('x', 22, 2.5), 'Đóng')),
    q ? h('label', { class: 'search' }, ic('search', 26, 2.2, '#3F5A57'), q) : null, list);
  m = modal({ node: body, big: true, compact: !search }, { label: title });
  draw();
  const sel = list.querySelector('[aria-selected="true"]');
  if (sel) sel.scrollIntoView({ block: 'center' });
  if (q && matchMedia('(pointer: fine)').matches) q.focus();
}

function notify(msg) {
  let m;
  const body = h('div', { style: 'display:contents' }, h('h2', {}, 'Thông báo'), h('p', {}, msg),
    h('div', { class: 'acts' }, h('button', { type: 'button', class: 'btn', onclick: () => m.close() }, 'Đã hiểu')));
  m = modal({ node: body }, { label: 'Thông báo' });
}

// ============================================================ khung màn hình
// Logo Vinmec: web/logo-vinmec.png (hoặc .svg). Chưa có file thì hiện chữ "Vinmec" tạm.
function logo() {
  const img = h('img', { class: 'logo-img', src: '/logo-vinmec.png', alt: 'Vinmec', height: 56 });
  img.addEventListener('error', () => {
    if (!img.dataset.svg) { img.dataset.svg = '1'; img.src = '/logo-vinmec.svg'; return; }
    img.replaceWith(h('span', { class: 'logo-text' }, 'Vinmec'));
  });
  return img;
}

function shell(screen, main, foot) {
  const step = ORDER.indexOf(screen) + 1;
  const total = ORDER.indexOf('xem_lai') + 1;
  const hdr = h('header', { class: 'hdr' },
    h('div', { class: 'brand' }, logo()),
    screen === 'hoan_tat' || screen === 'da_dang_ky' ? null
      : h('div', { id: 'saved', class: 'saved' + (S.saveOk ? '' : ' bad'), role: 'status' }, ic('check', 22, 2.4),
        h('span', { class: 'long' }, S.saveOk ? 'Đã tự lưu nháp' : 'Chưa lưu được nháp'), h('span', { class: 'short' }, S.saveOk ? 'Đã lưu' : 'Chưa lưu')));
  const top = h('div', { class: 'top' }, hdr);
  if (step >= 1 && step <= total) {
    top.append(h('div', { class: 'prog' },
      h('div', { class: 'prog-row' }, h('b', {}, `Bước ${step}/${total}`), h('span', {}, TITLES[screen])),
      h('div', { class: 'bars', role: 'img', 'aria-label': `Đang ở bước ${step} trên ${total}`, style: `grid-template-columns:repeat(${total},minmax(0,1fr))` },
        Array.from({ length: total }, (_, i) => h('i', { class: i < step ? 'on' : '' })))));
  }
  const app = document.getElementById('app');
  const switchCode = S.moi && !S.le ? [h('div', { class: 'patient-tools' }, h('a', { href: '/khai-bao?moi=1' }, 'Nhập mã khác / bắt đầu lượt mới'))] : [];
  app.replaceChildren(top, ...switchCode, h('main', {}, main), ...(foot ? [h('footer', { class: 'foot' }, foot)] : []));   // không có thanh nút: không in chữ "null"
}

function navFoot(screen, label) {
  const prev = prevOf(screen);
  const nextLabel = label || (S.fromReview && nextOf(screen) === 'xem_lai' ? 'Xong, xem lại' : 'Tiếp tục');
  return [
    screen === ORDER[0] ? null : h('button', { type: 'button', class: 'btn ghost back', onclick: () => {
      if (screen === 'ban_than' && S.group > 0) { S.group--; S.showErr = false; S.errs = {}; save(); render(); window.scrollTo(0, 0); } else go(prev);
    } }, ic('left', 26, 2.5), 'Quay lại'),
    h('button', { type: 'button', class: 'btn grow', onclick: () => tryNext(screen) }, nextLabel, ic('right', 26, 2.5)),
  ];
}

// ============================================================ các màn hình
const SCREENS = {};

function chonDoiTuong(ma) {
  const d = S.d, dt = (S.cfg.doi_tuong_kham || []).find((x) => x.ma === ma);
  d.doi_tuong = ma;
  if (dt && dt.nghe_nghiep) d.nghe = dt.nghe_nghiep;                    // Học sinh, sinh viên: tự ghi nghề nghiệp
  else if (dt && !dt.nhap_nghe) d.nghe = '';                            // đối tượng không cần nghề nghiệp
  else if ((S.cfg.doi_tuong_kham || []).some((x) => x.nghe_nghiep && x.nghe_nghiep === d.nghe)) d.nghe = '';
  save(); clearErr('doi_tuong'); clearErr('nghe_nghiep'); rerender();
}

function phanKhachLe() {
  const ds = S.cfg.doi_tuong_kham || [];
  return [
    h('fieldset', { class: 'field group', style: 'gap:10px' }, h('legend', { class: 'lab', style: 'margin-bottom:12px' }, 'Đối tượng khám'),
      h('div', { class: 'list' }, ds.map((x) => h('label', { class: 'choice' + (S.d.doi_tuong === x.ma ? ' on' : '') },
        h('input', { type: 'radio', name: 'doi_tuong', checked: S.d.doi_tuong === x.ma, 'data-k': 'doi_tuong=' + x.ma, 'data-e': 'doi_tuong',
          onchange: () => chonDoiTuong(x.ma) }), h('span', {}, x.ten)))),
      errNode('doi_tuong')),
    h('label', { class: 'field' }, h('span', { class: 'lab' }, 'Nơi làm việc / học tập ', h('small', { class: 'muted' }, '(không bắt buộc)')),
      textIn('noi_lv', { cls: 'text', max: 200, ph: 'Ví dụ: Trường THPT ABC' })),
  ];
}

SCREENS.ca_nhan = () => {
  if (S.cfg.bat_buoc_ma && !S.moi && !S.le) return SCREENS.ma();
  const company = S.le ? phanKhachLe() : S.moi ? h('div', { class: 'field' }, h('div', { class: 'lab' }, 'Công ty'),
    h('div', { class: 'co-dinh', 'data-k': 'cong_ty' }, S.moi.cong_ty.ten, h('small', {}, 'Mã khám ' + (S.moi.demo ? S.cfg.ma_demo : S.moi.ma))))
    : h('div', { class: 'field' }, h('div', { class: 'lab' }, 'Ông/Bà làm việc ở công ty nào?'),
    pickBtn(S.d.cong_ty ? S.d.cong_ty.ten : '', 'Chọn công ty', () => {
      openSheet({ title: 'Công ty', items: S.cfg.cong_ty.map((c) => c.ten), selected: S.d.cong_ty && S.d.cong_ty.ten, search: false,
        onPick: (ten) => { const c = S.cfg.cong_ty.find((x) => x.ten === ten); S.d.cong_ty = { ma: c.ma, ten: c.ten }; save(); clearErr('cong_ty'); rerender(); } });
    }, 'cong_ty', { k: 'cong_ty', aria: 'Công ty' }), errNode('cong_ty'));
  const main = [
    S.resume ? h('div', { id: 'resume', class: 'notice info', role: 'status' }, ic('check', 26, 2.4),
      h('div', {}, h('b', {}, 'Có bản nháp chưa gửi'), h('span', {}, 'Có người đang khai dở trên thiết bị này. Chỉ chọn "Tiếp tục" nếu đó là Ông/Bà.'),
        h('div', { class: 'row' },
          h('button', { type: 'button', class: 'btn sm', onclick: () => { const r = S.resume; S.resume = null; S.d = r.d; go(r.screen, { group: r.group }); } }, 'Tiếp tục chỗ đang dở'),
          h('button', { type: 'button', class: 'btn ghost sm', onclick: () => { S.resume = null; clearDraft(); render(); } }, 'Xóa và khai lại')))) : null,
    h('h1', {}, 'Thông tin cá nhân'),
    // khai lần đầu: nhắc thông tin do công ty cung cấp; điều chỉnh (đã đăng ký) thì không hiện thông báo nào
    S.moi && !S.moi.da_khai ? h('div', { class: 'notice info', role: 'note', id: 'dien-san' }, ic('check', 26, 2.4),
      h('div', {}, h('b', {}, S.moi.demo ? 'Phiếu demo trống' : `Thông tin do ${S.moi.cong_ty.ten} cung cấp`),
        h('span', {}, S.moi.demo ? 'Tự nhập thông tin giả lập để trải nghiệm. Mỗi lần nhập mã demo sẽ mở một lượt thử riêng.' : 'Ông/Bà kiểm tra lại; đúng thì bấm Tiếp tục, chưa đúng thì sửa trực tiếp.'))) : null,
    h('label', { class: 'field' }, h('span', { class: 'lab' }, 'Họ và tên'),
      textIn('ho_ten', { cls: 'caps', caps: true, ta: true, ac: 'name', e: 'ho_ten' }),
      errNode('ho_ten')),
    h('fieldset', { class: 'field' }, h('legend', { class: 'lab', style: 'margin-bottom:12px' }, 'Giới tính'),
      toggles('gioi_tinh', [['Nam', 'Nam'], ['Nữ', 'Nữ']], 'gioi_tinh'), errNode('gioi_tinh')),
    dateTrio('ns', 'ngay_sinh', 'Ngày sinh'),
    h('label', { class: 'field' }, h('span', { class: 'lab' }, 'Số điện thoại'),
      textIn('sdt', { mode: 'tel', digits: true, max: 11, ac: 'tel', e: 'sdt' }), errNode('sdt')),
    company,
  ];
  shell('ca_nhan', main, navFoot('ca_nhan'));
};

SCREENS.giay_to = () => {
  const noi = S.cfg.noi_cap_cccd;
  const main = [
    h('h1', {}, 'Giấy tờ và địa chỉ'),
    h('label', { class: 'field' }, h('span', { class: 'lab' }, 'Số CCCD'),
      textIn('cccd', { cls: 'cccd', mode: 'numeric', digits: true, max: 12, e: 'cccd' }),
      errNode('cccd')),
    dateTrio('nc', 'ngay_cap', 'Ngày cấp'),
    h('fieldset', { class: 'field group', style: 'gap:10px' }, h('legend', { class: 'lab', style: 'margin-bottom:12px' }, 'Nơi cấp CCCD'),
      radios('noicap', noi, 'noi_cap', 'noi_cap'),
      errNode('noi_cap')),
    addrGroup('tt', 'thuong_tru', 'Địa chỉ thường trú'),
  ];
  shell('giay_to', main, navFoot('giay_to'));
};

// Nghề nghiệp: khách đoàn luôn nhập; khách lẻ chỉ nhập khi là "Người lao động", học sinh / sinh viên thì tự ghi
function oNghe() {
  const dt = S.le ? doiTuong() : null;
  if (S.le && !(dt && dt.nhap_nghe)) {
    return dt && dt.nghe_nghiep ? h('div', { class: 'field', style: 'gap:8px' }, h('div', { class: 'lab' }, 'Nghề nghiệp'),
      h('div', { class: 'co-dinh', 'data-k': 'nghe' }, dt.nghe_nghiep)) : h('div', {});
  }
  return h('label', { class: 'field', style: 'gap:8px' }, h('span', { class: 'lab' }, 'Nghề nghiệp'),
    textIn('nghe', { cls: 'text', e: 'nghe_nghiep' }), errNode('nghe_nghiep'));
}

function phanGiamHo() {
  return h('fieldset', { class: 'field group', id: 'giam-ho' }, h('legend', { class: 'lab', style: 'margin-bottom:6px' }, 'Người giám hộ'),
    h('p', { class: 'muted', style: 'margin:0 0 8px' }, 'Người khám chưa đủ 18 tuổi: cần thông tin người giám hộ (cha, mẹ hoặc người giám hộ hợp pháp).'),
    h('label', { class: 'field' }, h('span', { class: 'lab' }, 'Họ và tên người giám hộ'),
      textIn('gh.ten', { cls: 'caps', caps: true, ta: true, e: 'giam_ho.ho_ten' }), errNode('giam_ho.ho_ten')),
    h('label', { class: 'field' }, h('span', { class: 'lab' }, 'Quan hệ với người khám'),
      textIn('gh.qh', { cls: 'text', max: 50, ph: 'Ví dụ: Mẹ', e: 'giam_ho.quan_he' }), errNode('giam_ho.quan_he')),
    h('label', { class: 'field' }, h('span', { class: 'lab' }, 'Số điện thoại người giám hộ'),
      textIn('gh.sdt', { mode: 'tel', digits: true, max: 11, e: 'giam_ho.so_dien_thoai' }), errNode('giam_ho.so_dien_thoai')));
}

// Bước chọn gói khám tổng quát (khách lẻ). Danh mục: cau_hinh.json "goi_kham_le".
SCREENS.goi = () => {
  const ds = S.cfg.goi_kham_le || [];
  const main = [
    h('h1', {}, 'Gói khám'),
    h('p', { class: 'muted' }, 'Chọn gói khám sức khỏe tổng quát. Lễ tân sẽ xác nhận lại gói khám khi duyệt.'),
    h('fieldset', { class: 'field group', style: 'gap:10px' }, h('legend', { class: 'lab', style: 'margin-bottom:12px' }, 'Gói khám tổng quát'),
      h('div', { class: 'list' }, ds.map((g) => h('label', { class: 'choice' + (S.d.goi === g.ma ? ' on' : '') },
        h('input', { type: 'radio', name: 'goi', checked: S.d.goi === g.ma, 'data-k': 'goi=' + g.ma, 'data-e': 'goi_kham',
          onchange: () => { set('goi', g.ma); clearErr('goi_kham'); rerender(); } }),
        h('span', {}, h('b', {}, g.ten), g.gia ? h('small', { style: 'display:block' }, g.gia) : null,
          g.mo_ta ? h('small', { class: 'muted', style: 'display:block' }, g.mo_ta) : null)))),
      errNode('goi_kham')),
  ];
  shell('goi', main, navFoot('goi'));
};

SCREENS.bo_sung = () => {
  const main = [
    h('h1', {}, 'Thông tin bổ sung'),
    h('div', { class: 'cols' },
      h('div', {}, h('div', { class: 'lab' }, 'Dân tộc'),
        pickBtn(S.d.dan_toc, 'Chọn dân tộc', function () {
          openSheet({ title: 'Dân tộc', items: S.cfg.dan_toc, selected: S.d.dan_toc, placeholder: 'Gõ tên dân tộc để tìm',
            onPick: (v) => { set('dan_toc', v); clearErr('dan_toc'); rerender(); } });
        }, 'dan_toc', { k: 'dan_toc', aria: 'Dân tộc' }),
        errNode('dan_toc')),
      oNghe()),
    h('fieldset', { class: 'field group' }, h('legend', { class: 'lab', style: 'margin-bottom:12px' }, 'Nơi ở hiện tại có giống địa chỉ thường trú không?'),
      toggles('giong', [[true, 'Có'], [false, 'Không']], 'giong'), errNode('giong'),
      S.d.giong === false ? addrGroup('nh', 'noi_o', 'Địa chỉ nơi ở hiện tại') : null),
    S.le && duoi18() ? phanGiamHo() : null,
  ];
  shell('bo_sung', main, navFoot('bo_sung'));
};

SCREENS.gia_dinh = () => {
  const g = S.d.gd;
  const upd = (fn) => { fn(g); clearErr('gia_dinh'); save(); rerender(); };
  const box = (key, label, on, onchange, cls) => h('label', { class: 'choice' + (on ? ' on' : '') + (cls ? ' ' + cls : '') },
    h('input', { type: 'checkbox', checked: on, 'data-k': key, onchange }), h('span', {}, label));
  const items = S.cfg.benh_gia_dinh.map((b) => box('gd:' + b, b, g.benh.includes(b), (ev) => upd((x) => {
    x.benh = ev.target.checked ? [...x.benh, b] : x.benh.filter((y) => y !== b);
    if (ev.target.checked) x.khong = false;
  })));
  items.push(box('gd:khac', 'Bệnh khác', g.khac_chon, (ev) => upd((x) => {
    x.khac_chon = ev.target.checked;
    if (ev.target.checked) x.khong = false; else x.khac = '';
  })));
  const main = [
    h('h1', {}, 'Tiền sử gia đình'),
    h('div', { class: 'card fam' }, h('p', {}, 'Có ai trong gia đình ông (bà) mắc một trong các bệnh:'),
      h('div', { class: 'sub' }, 'Tích vào từng bệnh có người mắc. Được chọn nhiều bệnh.')),
    h('div', { class: 'checks', role: 'group', 'aria-label': 'Bệnh trong gia đình' }, items),
    g.khac_chon ? h('label', { class: 'field' }, h('span', { class: 'lab' }, 'Ghi rõ tên bệnh khác'),
      (() => {
        const el = h('input', { type: 'text', class: 'in text', value: g.khac, placeholder: 'Ví dụ: viêm khớp', autocomplete: 'off',
          'data-k': 'gd.khac', 'data-e': 'gd_khac', 'aria-invalid': S.errs.gd_khac ? 'true' : null });
        el.addEventListener('input', () => { g.khac = el.value; clearErr('gd_khac'); save(); });
        return el;
      })(), errNode('gd_khac')) : null,
    h('div', { class: 'or' }, h('i'), 'hoặc', h('i')),
    box('gd:khong', 'Gia đình không có ai mắc bệnh nào ở trên', g.khong, (ev) => upd((x) => {
      x.khong = ev.target.checked;
      if (ev.target.checked) { x.benh = []; x.khac_chon = false; x.khac = ''; }
    }), 'big'),
    errNode('gia_dinh'),
  ];
  shell('gia_dinh', main, navFoot('gia_dinh'));
};

SCREENS.ban_than = () => {
  const T = S.cfg.tien_su_ban_than;
  const [a, b] = T.nhom[S.group];
  const qs = [];
  let remaining = 0;
  for (let n = a; n <= b; n++) {
    const ans = S.d.bt[n];
    if (!ans) remaining++;
    const miss = !ans && S.showErr;
    const pick = (v) => { S.d.bt[n] = v; save(); if (v === 'khong' && n === T.cau_benh_khac) { S.d.benh_khac = ''; save(); } rerender(); };
    const btn = (v, label) => h('button', { type: 'button', 'aria-pressed': String(ans === v), 'data-k': `q${n}:${v}`, onclick: () => pick(v) }, ans === v ? ic('check', 22, 3) : null, label);
    qs.push(h('div', { class: 'q' + (miss ? ' miss' : ''), 'data-q': n },
      h('div', { class: 'q-row' }, h('div', { class: 'q-n' }, n), h('div', { class: 'q-t' }, T.cau_hoi[n - 1]),
        h('div', { class: 'q-b', role: 'group', 'aria-label': `Câu ${n}` }, btn('co', 'Có'), btn('khong', 'Không'))),
      miss ? h('div', { class: 'warn', role: 'alert' }, ic('alert', 22, 2.4), 'Chưa trả lời câu này') : null,
      n === T.cau_benh_khac && ans === 'co' ? h('label', { class: 'field' }, h('span', { class: 'sub' }, 'Ghi rõ tên bệnh'),
        textIn('benh_khac', { cls: 'text', ph: 'Ví dụ: viêm khớp', e: 'benh_khac' }), errNode('benh_khac')) : null));
  }
  const count = b - a + 1;
  const done = remaining === 0;
  const main = [
    h('div', { class: 'hist-top' }, h('h1', {}, 'Tiền sử bản thân'),
      h('div', { class: 'muted small' }, `Phần ${S.group + 1}/${T.nhom.length} · Câu ${a}–${b}`),
      h('div', { class: 'hist-bars', 'aria-hidden': 'true' }, T.nhom.map((_, i) => h('i', { class: i <= S.group ? 'on' : '' })))),
    h('div', { class: 'counter ' + (done ? 'done' : S.showErr ? 'warn' : ''), role: 'status' },
      done ? ic('check', 26, 3) : ic('alert', 26, 2.4), done ? `Đã trả lời đủ ${count} câu` : `Còn ${remaining} câu chưa trả lời`),
    h('div', { class: 'list' }, qs),
  ];
  shell('ban_than', main, navFoot('ban_than'));
};

const fmtCCCD = (s) => s.replace(/(\d{3})(?=\d)/g, '$1 ');
const fmtAddr = (a) => [a.so.trim(), a.xa, a.tinh].filter(Boolean).join(', ');

SCREENS.xem_lai = () => {
  const d = S.d, T = S.cfg.tien_su_ban_than;
  const edit = (sec) => h('button', { type: 'button', class: 'btn ghost sm', onclick: () => { S.fromReview = true; go(FIRST_OF[sec], { group: 0 }); } }, ic('edit', 22, 2.2), 'Sửa');
  const kv = (k, v, big) => h('div', {}, h('dt', {}, k), h('dd', { class: big ? 'big' : '' }, v));
  const yes = (kids) => h('div', { class: 'yes' }, h('span', { class: 'pill' }, ic('check', 20, 3), 'CÓ'), h('div', {}, kids));
  const iso = isoOf(d.ns);
  const yesQs = Object.keys(d.bt).map(Number).filter((n) => d.bt[n] === 'co').sort((x, y) => x - y);
  const noCount = T.cau_hoi.length - yesQs.length;
  const dt = S.le ? doiTuong() : null, goi = S.le ? goiLe() : null;
  const kiemTra = S.le ? (() => {                       // khách lẻ: họ tên và số CCCD chữ lớn, phải tích đã kiểm tra mới gửi được
    const cb = h('input', { type: 'checkbox', id: 'da-kt', 'data-k': 'da_kt', 'data-e': 'da_kiem_tra_cccd', checked: d.da_kt,
      onchange: () => { set('da_kt', cb.checked); clearErr('da_kiem_tra_cccd'); rerender(); } });
    return h('section', { class: 'sec kiem-tra-cccd', id: 'kiem-tra' },
      h('div', { class: 'lon' }, h('small', {}, 'Họ và tên'), h('b', { id: 'kt-ten' }, d.ho_ten.trim())),
      h('div', { class: 'lon' }, h('small', {}, 'Số CCCD'), h('b', { id: 'kt-cccd' }, fmtCCCD(d.cccd))),
      h('label', { class: 'consent' + (d.da_kt ? ' on' : '') + (S.errs.da_kiem_tra_cccd ? ' bad' : '') }, cb,
        h('span', {}, 'Tôi đã kiểm tra họ tên và số CCCD')), errNode('da_kiem_tra_cccd'));
  })() : null;
  const main = [
    h('h1', {}, 'Xem lại và gửi'),
    h('p', { class: 'muted' }, 'Ông/Bà kiểm tra lần cuối. Muốn sửa phần nào, bấm ', h('b', { style: 'color:#12302D' }, 'Sửa'), ' ở phần đó.'),
    kiemTra,
    h('section', { class: 'sec' }, h('div', { class: 'sec-h' }, h('h2', {}, '1. Thông tin cá nhân'), edit('a')),
      h('dl', { class: 'kv', style: 'margin:0' },
        kv('Họ và tên', d.ho_ten.trim(), true), kv('Giới tính', d.gioi_tinh),
        kv('Ngày sinh', `${vnDate(iso)} (${ageOf(iso)} tuổi)`), kv('Số điện thoại', d.sdt), kv('Số CCCD', fmtCCCD(d.cccd)),
        kv('Ngày cấp', vnDate(isoOf(d.nc))), kv('Dân tộc', d.dan_toc), kv('Nghề nghiệp', d.nghe.trim() || '—'),
        S.le ? kv('Đối tượng khám', dt ? dt.ten : '') : kv('Công ty', d.cong_ty.ten),
        S.le ? kv('Nơi làm việc / học tập', d.noi_lv.trim() || '—') : null),
      h('dl', { class: 'kv one split', style: 'margin:0' },
        kv('Nơi cấp CCCD', d.noi_cap),
        kv('Địa chỉ thường trú', fmtAddr(d.tt)),
        kv('Nơi ở hiện tại', d.giong ? 'Giống địa chỉ thường trú' : fmtAddr(d.nh)),
        S.le && duoi18() ? kv('Người giám hộ', `${d.gh.ten.trim()} (${d.gh.qh.trim()}) · ${d.gh.sdt}`) : null)),
    S.le ? h('section', { class: 'sec' }, h('div', { class: 'sec-h' }, h('h2', {}, 'Gói khám'), edit('d')),
      h('dl', { class: 'kv one', style: 'margin:0' }, kv('Gói khám', goi ? goi.ten : ''))) : null,
    h('section', { class: 'sec' }, h('div', { class: 'sec-h' }, h('h2', {}, '2. Tiền sử gia đình'), edit('b')),
      d.gd.khong ? h('div', { class: 'no-row' }, h('div', {}, 'Trả lời ', h('b', {}, 'KHÔNG'), ': gia đình không có ai mắc các bệnh đã nêu'))
        : [...d.gd.benh, ...(d.gd.khac_chon ? ['Bệnh khác: ' + d.gd.khac.trim()] : [])].map((t) => yes(h('div', {}, h('span', { class: 'k' }, 'Gia đình có người mắc bệnh'), h('b', {}, t))))),
    h('section', { class: 'sec', style: 'gap:14px' }, h('div', { class: 'sec-h' }, h('h2', {}, '3. Tiền sử bản thân'), edit('c')),
      yesQs.length ? h('div', { style: 'font-weight:700' }, 'Trả lời ', h('span', { style: 'color:#6B4400' }, 'CÓ'), `: ${yesQs.length} câu`) : null,
      yesQs.map((n) => yes(h('div', {}, h('span', { class: 'n' }, `Câu ${n}. `), T.cau_hoi[n - 1],
        n === T.cau_benh_khac && d.benh_khac.trim() ? h('div', { class: 'muted small' }, 'Ghi rõ: ' + d.benh_khac.trim()) : null))),
      h('div', { class: 'no-row' }, h('div', {}, 'Trả lời ', h('b', {}, 'KHÔNG'), yesQs.length ? `: ${noCount} câu còn lại` : `: cả ${noCount} câu`),
        h('button', { type: 'button', class: 'link', 'aria-expanded': String(S.expand), onclick: () => { S.expand = !S.expand; rerender(); } },
          S.expand ? 'Thu gọn' : `Xem cả ${T.cau_hoi.length} câu`, ic(S.expand ? 'down' : 'right', 22, 2.5))),
      S.expand ? h('div', { class: 'all' }, T.cau_hoi.map((q, i) => h('div', {}, h('b', {}, `${i + 1}.`), h('span', {}, q),
        h('em', { class: d.bt[i + 1] === 'co' ? 'co' : '' }, d.bt[i + 1] === 'co' ? 'CÓ' : 'KHÔNG')))) : null),
  ];
  if (S.netErr) main.push(h('div', { class: 'notice', role: 'alert' }, ic('wifi', 28, 2.2),
    h('div', {}, h('b', {}, 'Mất kết nối mạng'), h('span', {}, 'Thông tin đã nhập vẫn được giữ nguyên, Ông/Bà không cần nhập lại. Kiểm tra mạng rồi bấm Gửi lại.'))));
  if (S.srvErr) main.push(h('div', { class: 'notice bad', role: 'alert' }, ic('alert', 28, 2.2),
    h('div', {}, h('b', {}, 'Chưa gửi được'), h('span', {}, S.srvErr))));
  const foot = [
    h('button', { type: 'button', class: 'btn ghost back', onclick: () => go('ban_than', { group: T.nhom.length - 1 }) }, ic('left', 26, 2.5), 'Quay lại'),
    h('button', { type: 'button', class: 'btn grow' + (S.sending ? ' wait' : ''), 'aria-busy': String(S.sending), onclick: confirmAndSend },
      ic('send', 26, 2.3), S.sending ? 'Đang gửi…' : (S.netErr ? 'Gửi lại' : 'Gửi thông tin')),
  ];
  shell('xem_lai', main, foot);
};

// Màn nhập mã khám (khi công ty yêu cầu khai báo bằng mã; mở từ đường dẫn Zalo thì bỏ qua màn này)
SCREENS.ma = () => {
  const o = h('input', { id: 'ma-kham', class: 'in caps', type: 'text', autocomplete: 'off', autocapitalize: 'characters', spellcheck: 'false',
    placeholder: 'Ví dụ: MK7KQ4MX', 'aria-label': 'Mã khám', 'aria-invalid': S.maErr ? 'true' : null, value: S.maNhap || '',
    // mã khám chỉ gồm chữ và số: bỏ dấu gạch, khoảng trắng, ký tự khác ngay khi gõ / dán; tự viết hoa
    oninput: (e) => {
      const x = e.target, sach = x.value.replace(/[^0-9a-z]/gi, '').toUpperCase().slice(0, 8);
      if (sach !== x.value) { const c = Math.max(0, (x.selectionStart || 0) - (x.value.length - sach.length)); x.value = sach; x.setSelectionRange(c, c); }
      S.maNhap = sach;
    } });
  const gui = (e) => { e.preventDefault(); traMa({ ma: S.maNhap || '' }); };
  const main = [
    h('h1', {}, 'Nhập mã khám'),
    h('p', { class: 'muted' }, 'Mã khám do công ty gửi cho Ông/Bà qua Zalo hoặc tin nhắn, gồm 8 chữ và số (không có dấu gạch). Nếu Ông/Bà mở bằng đường dẫn trong tin nhắn thì không cần nhập mã.'),
    S.cfg.ma_demo ? h('div', { class: 'notice info', role: 'note', id: 'demo-code-hint' }, ic('user', 26, 2.2),
      h('div', {}, h('b', {}, 'Dùng thử với mã ' + S.cfg.ma_demo), h('span', {}, 'Nhập mã này vào ô bên dưới để mở phiếu trống và tự điền thông tin giả lập. Mã khám thông thường vẫn dùng như trước.'))) : null,
    h('form', { class: 'field', onsubmit: gui, novalidate: true }, h('label', { class: 'lab', for: 'ma-kham' }, 'Mã khám'), o,
      S.maErr ? h('div', { class: 'err', role: 'alert', id: 'ma-loi' }, ic('alert', 20, 2.4), S.maErr) : null),
  ];
  shell('ma', main, h('button', { type: 'button', class: 'btn grow' + (S.maBusy ? ' wait' : ''), id: 'ma-tiep', onclick: gui }, S.maBusy ? 'Đang kiểm tra…' : 'Tiếp tục', ic('right', 26, 2.5)));
  setTimeout(() => { const x = document.getElementById('ma-kham'); if (x && !S.maBusy) x.focus(); }, 0);
};

// Tra mã khám (hoặc chuỗi trong đường dẫn) → điền sẵn thông tin công ty đã cung cấp
async function traMa(q, options = {}) {
  if (S.maBusy) return;
  const khoa = q.m || q.ma;
  if (!String(khoa || '').trim()) { S.maErr = 'Nhập mã khám'; render(); return; }
  S.maBusy = true; S.maErr = ''; if (!q.m) render();
  try {
    const isDemo = S.cfg.ma_demo && String(khoa).trim().toUpperCase() === S.cfg.ma_demo;
    const r = isDemo
      ? await api('/api/demo/ma-kham', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ma: khoa }) })
      : await api('/api/ma-kham?' + new URLSearchParams(q).toString());
    if (options.demo) {
      r.demo = true;
      if (!r.da_khai) Object.assign(r, { ho_ten: '', gioi_tinh: '', ngay_sinh: '', sdt: '' });
    }
    S.maBusy = false; S.moi = r; S.moiKhoa = r.demo && r.chuoi ? r.chuoi : khoa.trim(); S.dieuChinh = false;
    rememberInvitation();
    const [y = '', m = '', d = ''] = String(r.ngay_sinh || '').split('-');
    S.d = Object.assign(blank(), { ho_ten: r.ho_ten, gioi_tinh: r.gioi_tinh, ns: { d, m, y }, sdt: r.sdt, cong_ty: r.cong_ty });
    loadDraft();
    if (S.resume) { S.dieuChinh = !!r.da_khai; go('ca_nhan', { keepDraft: true, replace: true }); }
    else if (r.da_khai && r.ma_dk) { S.xemMa = !!options.resume; S.screen = 'da_dang_ky'; render(); window.scrollTo(0, 0); }   // đã đăng ký: hiện màn đã hoàn thành
    else go('ca_nhan');
  } catch (er) {
    S.maBusy = false; S.moi = null;
    S.maErr = er.status ? er.message : 'Chưa kết nối được máy chủ. Kiểm tra mạng rồi thử lại.';
    S.screen = 'ma'; render();
  }
}

// Mã đăng ký hiện bằng mã vạch (không in chữ) để nhân viên quét tại bàn tiếp nhận.
// Chỉ khi không vẽ được mã vạch mới hiện mã bằng chữ, để người khai không mất mã.
function maVach(ma) {
  try { return h('div', { class: 'mavach' }, Code128.svg(ma, { module: 4, height: 150, text: false })); }
  catch { return h('div', { class: 'refbox' }, h('small', {}, 'Mã số tham chiếu'), h('b', {}, ma)); }
}

// Mở lại đường dẫn khi đã đăng ký thành công: (1) đã hoàn thành + Điều chỉnh thông tin, (2) xem lại mã đăng ký (mã vạch)
SCREENS.da_dang_ky = () => {
  const m = S.moi;
  if (!m || !m.ma_dk) return SCREENS.ca_nhan();
  const luc = m.gui_luc ? new Date(m.gui_luc) : null;
  const khi = luc && !isNaN(luc) ? ` lúc ${String(luc.getHours()).padStart(2, '0')}:${String(luc.getMinutes()).padStart(2, '0')} ngày ${luc.toLocaleDateString('vi-VN')}` : '';
  const main = [
    h('h1', { tabindex: '-1' }, 'Đăng ký khám sức khỏe'),
    h('div', { class: 'notice info the-dk', role: 'status', id: 'da-hoan-thanh' }, ic('check', 26, 2.4),
      h('div', {}, h('b', {}, 'Đã hoàn thành đăng ký'),
        h('span', {}, `Ông/Bà ${m.ho_ten} đã gửi thông tin khai báo${khi}.`),
        h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn ghost sm' + (S.taiBanCu ? ' wait' : ''), id: 'dieu-chinh', onclick: batDauDieuChinh },
          ic('edit', 22, 2.2), S.taiBanCu ? 'Đang tải thông tin đã gửi…' : 'Điều chỉnh thông tin')))),
    h('div', { class: 'notice info the-dk', role: 'note', id: 'xem-ma' }, ic('barcode', 26, 2.2),
      h('div', {}, h('b', {}, 'Xem mã đăng ký khám'),
        S.xemMa
          ? [maVach(m.ma_dk), h('span', {}, 'Vui lòng đưa mã vạch này cho nhân viên hoặc quét tại quầy tự in phiếu.')]
          : [h('span', {}, 'Dùng khi Ông/Bà quên hoặc làm mất mã vạch đã nhận.'),
            h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn sm', id: 'hien-ma', onclick: () => { S.xemMa = true; render(); } }, 'Xem mã đăng ký'))])),
  ];
  shell('da_dang_ky', main, null);
};

// Bản khai đã gửi (dạng lưu trên máy chủ) → dữ liệu form
function tuBanDaGui(r) {
  const cn = r.ca_nhan || {}, gt = r.giay_to || {}, bs = r.bo_sung || {}, gd = r.tien_su_gia_dinh || {}, bt = r.tien_su_ban_than || {};
  const ngay = (iso) => { const [y, m, d] = String(iso || '').split('-'); return y && m && d ? { d, m, y } : { d: '', m: '', y: '' }; };
  const dc = (a) => ({ tinh: (a && a.tinh) || '', xa: (a && a.phuong_xa) || '', so: (a && a.so_nha_duong) || '' });
  const giong = typeof bs.noi_o_giong_thuong_tru === 'boolean' ? bs.noi_o_giong_thuong_tru : null;
  return Object.assign(blank(), {
    cong_ty: S.d.cong_ty,
    ho_ten: cn.ho_ten || '', gioi_tinh: cn.gioi_tinh || '', ns: ngay(cn.ngay_sinh), sdt: cn.so_dien_thoai || '',
    cccd: String(gt.cccd || ''), nc: ngay(gt.ngay_cap), noi_cap: gt.noi_cap || '', tt: dc(gt.thuong_tru),
    dan_toc: bs.dan_toc || '', nghe: bs.nghe_nghiep || '', giong, nh: giong === false ? dc(bs.noi_o_hien_tai) : dc(null),
    gd: { khong: gd.co === false, benh: Array.isArray(gd.benh) ? gd.benh.slice() : [], khac_chon: !!gd.benh_khac, khac: gd.benh_khac || '' },
    bt: Object.fromEntries((Array.isArray(bt.tra_loi) ? bt.tra_loi : []).filter((x) => x && x.stt).map((x) => [x.stt, x.tra_loi])),
    benh_khac: bt.benh_khac || '',
  });
}

// "Điều chỉnh thông tin": tải bản đã gửi (bản mới nhất trên máy chủ) và điền lại toàn bộ form
async function batDauDieuChinh() {
  if (S.taiBanCu) return;
  S.taiBanCu = true; rerender();
  try {
    const r = await api('/api/ma-kham/da-gui?' + new URLSearchParams({ m: S.moiKhoa }).toString());
    S.taiBanCu = false;
    S.d = tuBanDaGui(r); S.dieuChinh = true; S.errs = {}; S.showErr = false;
    go('ca_nhan');
  } catch (er) {
    S.taiBanCu = false; rerender();
    notify('Không tải được thông tin đã gửi: ' + (er.status ? er.message : 'chưa kết nối được máy chủ') + '. Vui lòng thử lại.');
  }
}

// Khi điều chỉnh: bấm (hoặc Tab) vào một ô chữ thì bôi đen toàn bộ nội dung ô đó, gõ là thay luôn nội dung sai.
// Bấm thêm lần nữa vào ô đang chọn thì đặt con trỏ như bình thường (để sửa một vài ký tự).
(() => {
  let truocDo = null;
  const laO = (t) => S.dieuChinh && t instanceof Element && t.matches('input.in[type=text], textarea.in');
  const boiDen = (el) => { try { el.setSelectionRange(0, el.value.length); } catch { el.select(); } };
  document.addEventListener('pointerdown', () => { truocDo = document.activeElement; }, true);
  document.addEventListener('focusin', (ev) => { if (laO(ev.target)) boiDen(ev.target); });
  document.addEventListener('click', (ev) => { if (laO(ev.target) && truocDo !== ev.target) boiDen(ev.target); truocDo = document.activeElement; });
})();

SCREENS.hoan_tat = () => {
  if (S.le) {
    return shell('hoan_tat', h('div', { class: 'finish' },
      h('div', { class: 'ok', 'aria-hidden': 'true' }, ic('check', 72, 3, '#0A6F69')),
      h('h1', { tabindex: '-1' }, 'Đã gửi thông tin thành công'),
      maVach(S.ref),
      h('p', { class: 'muted', id: 'le-tiep' }, 'Vui lòng đến quầy lễ tân và đưa mã vạch này để được xác nhận gói khám. Sau khi lễ tân duyệt, Quý khách quét mã vạch tại quầy tự in để nhận phiếu khám.')), null);
  }
  const main = h('div', { style: 'display:contents' },
    h('div', { class: 'ok', 'aria-hidden': 'true' }, ic('check', 72, 3, '#0A6F69')),
    h('h1', { tabindex: '-1' }, 'Đã gửi thông tin thành công'),
    maVach(S.ref),
    h('p', { class: 'muted' }, 'Vui lòng đưa mã vạch này cho nhân viên.'));
  shell('hoan_tat', h('div', { class: 'finish' }, main),
    h('button', { type: 'button', class: 'btn ghost grow', onclick: () => { clearDraft(); forgetInvitation(); location.assign('/khai-bao?moi=1'); } }, ic('home', 26, 2.3), 'Về trang đầu'));
};

// ============================================================ gửi dữ liệu
function payload() {
  const d = S.d, T = S.cfg.tien_su_ban_than;
  const addr = (a) => ({ tinh: a.tinh, phuong_xa: a.xa, so_nha_duong: a.so.trim() });
  return {
    dong_y: true, // chỉ gửi sau khi người dùng xác nhận ở hộp cam kết
    ...(S.le ? { loai_khach: 'le', doi_tuong: d.doi_tuong, noi_lam_viec_hoc_tap: d.noi_lv.trim(), goi_kham: d.goi, da_kiem_tra_cccd: d.da_kt === true,
      nguoi_giam_ho: duoi18() ? { ho_ten: d.gh.ten, quan_he: d.gh.qh, so_dien_thoai: d.gh.sdt } : null } : { cong_ty_ma: d.cong_ty.ma }),
    ...(S.moi ? { ma_kham: S.moiKhoa } : {}),
    ca_nhan: { ho_ten: d.ho_ten, gioi_tinh: d.gioi_tinh, ngay_sinh: isoOf(d.ns), so_dien_thoai: d.sdt },
    giay_to: { cccd: d.cccd, ngay_cap: isoOf(d.nc), noi_cap: d.noi_cap, thuong_tru: addr(d.tt) },
    bo_sung: { dan_toc: d.dan_toc, nghe_nghiep: d.nghe, noi_o_giong_thuong_tru: d.giong, noi_o_hien_tai: d.giong ? null : addr(d.nh) },
    gia_dinh: { khong: d.gd.khong, benh: d.gd.benh, benh_khac: d.gd.khac_chon ? d.gd.khac.trim() : '' },
    ban_than: { tra_loi: Object.fromEntries(T.cau_hoi.map((_, i) => [String(i + 1), d.bt[i + 1]])), benh_khac: d.benh_khac },
  };
}

// Bấm "Gửi thông tin" → hiện hộp cam kết; chỉ khi người dùng xác nhận mới gửi.
function confirmAndSend() {
  if (S.sending) return;
  const bad = validateAll();
  if (bad) { go(bad.screen, { group: bad.group }); showErrors(bad.errs); return; }
  if (S.le && !S.d.da_kt) { showErrors({ da_kiem_tra_cccd: 'Tích vào ô “Tôi đã kiểm tra họ tên và số CCCD” trước khi gửi' }); return; }
  const giamHo = S.le && duoi18();
  let m;
  const err = h('div', { class: 'err', role: 'alert', hidden: true }, ic('alert', 20, 2.4), 'Bấm vào ô “Tôi đã đọc và đồng ý” để gửi thông tin');
  const cb = h('input', { type: 'checkbox', 'data-k': 'dong_y' });
  const lab = h('label', { class: 'consent' }, cb, h('span', {}, giamHo ? 'Tôi là người giám hộ, đã đọc và đồng ý' : 'Tôi đã đọc và đồng ý'));
  cb.addEventListener('change', () => { lab.classList.toggle('on', cb.checked); lab.classList.remove('bad'); err.hidden = true; cb.removeAttribute('aria-invalid'); });
  const tick = (t) => h('div', { class: 'tick' }, ic('check', 24, 2.4, '#0A6F69'), h('span', {}, t));
  const body = h('div', { style: 'display:contents' },
    h('h2', {}, 'Đồng ý sử dụng thông tin'),
    h('div', { class: 'lead' }, ic('shield', 44, 2, '#0A6F69'), h('p', {}, S.le ? 'Thông tin khai báo chỉ dùng cho việc khám sức khỏe lần này.' : 'Thông tin Ông/Bà khai báo chỉ dùng cho việc khám sức khỏe trong đợt này.')),
    giamHo ? h('p', { class: 'giam-ho-xn', id: 'giam-ho-xn' }, 'Người khám chưa đủ 18 tuổi. Người giám hộ ', h('b', {}, `${S.d.gh.ten.trim()} (${S.d.gh.qh.trim()})`),
      ' là người xác nhận đồng ý sử dụng thông tin.') : null,
    tick('Chỉ bác sĩ và nhân viên của đợt khám được xem.'), tick('Không dùng vào việc khác.'),
    lab, err,
    h('div', { class: 'acts' },
      h('button', { type: 'button', class: 'btn ghost', onclick: () => m.close() }, 'Quay lại'),
      h('button', { type: 'button', class: 'btn', onclick: () => {
        if (!cb.checked) { lab.classList.add('bad'); err.hidden = false; cb.setAttribute('aria-invalid', 'true'); cb.focus(); return; }
        m.close();
        submit();
      } }, 'Đồng ý và gửi')));
  m = modal({ node: body }, { label: 'Đồng ý sử dụng thông tin' });
}

async function submit() {
  if (S.sending) return;
  S.sending = true; S.netErr = S.srvErr = null;
  rerender();
  try {
    const r = await api(S.le ? '/api/le/khai-bao' : '/api/khai-bao', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload()) });
    S.sending = false; S.ref = r.ma; S.dieuChinh = false;
    clearDraft();
    go('hoan_tat');
  } catch (er) {
    S.sending = false;
    if (er.status) {
      const ct = er.chi_tiet ? Object.values(er.chi_tiet).join('; ') : '';
      S.srvErr = er.message + (ct ? ': ' + ct : '') + (S.le && (er.status === 403 || er.status === 409) ? '' : '. Thông tin đã nhập vẫn được giữ.');
    } else S.netErr = true;
    rerender();
    const n = document.querySelector('.notice');
    if (n) n.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }
}

// ============================================================ chọn sẵn công ty qua đường dẫn ?cty=MA
function pickCompanyFromCode(raw) {
  let code = String(raw || '').trim();
  try { const u = new URL(code); code = u.searchParams.get('cty') || code; } catch { /* không phải URL */ }
  const c = S.cfg.cong_ty.find((x) => x.ma.toLowerCase() === code.toLowerCase());
  if (c) { S.d.cong_ty = { ma: c.ma, ten: c.ten }; save(); clearErr('cong_ty'); }
  return !!c;
}

// ============================================================ khởi động
function render() {
  const fn = SCREENS[S.screen] || SCREENS.ca_nhan;
  fn();
}

window.addEventListener('popstate', (ev) => {
  const sc = ev.state && ev.state.screen;
  if (!sc || !ORDER.includes(sc) || sc === 'hoan_tat' || (S.ref && sc !== ORDER[0])) { S.screen = ORDER[0]; S.errs = {}; render(); return; }
  S.fromReview = false;
  go(sc, { pop: true });
});

async function boot() {
  const app = document.getElementById('app');
  app.replaceChildren(h('main', { style: 'justify-content:center;align-items:center' }, h('p', { class: 'muted', role: 'status' }, 'Đang mở…')));
  try {
    S.cfg = await api('/api/cau-hinh');
  } catch (er) {
    app.replaceChildren(h('main', { style: 'justify-content:center' },
      h('div', { class: 'notice bad', role: 'alert' }, ic('wifi', 28, 2.2), h('div', {}, h('b', {}, 'Không mở được ứng dụng'),
        h('span', {}, 'Chưa kết nối được máy chủ. Kiểm tra máy chủ đã chạy chưa và mạng còn kết nối không.'),
        h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn sm', onclick: boot }, 'Thử lại'))))));
    return;
  }
  const qs = new URLSearchParams(location.search);
  if (qs.get('moi') === '1') forgetInvitation();
  history.replaceState({ screen: 'ca_nhan' }, '');
  if (qs.get('le')) {                                  // khách lẻ: phiên khai báo do máy chủ mở khi quét mã QR tại quầy
    try {
      const ph = await api('/api/le/phien');
      S.le = true; ORDER = ORDER_LE;
      if (ph.da_gui) { S.ref = ph.da_gui; S.screen = 'hoan_tat'; render(); return; }
    } catch (er) {
      app.replaceChildren(h('main', { style: 'justify-content:center' },
        h('div', { class: 'notice bad', role: 'alert', id: 'le-het' }, ic('qr', 28, 2.2), h('div', {}, h('b', {}, 'Vui lòng quét lại mã tại quầy'),
          h('span', {}, er.status ? er.message : 'Chưa kết nối được máy chủ. Kiểm tra Wi-Fi rồi quét lại mã tại quầy.')))));
      return;
    }
    loadDraft();
    render();
    return;
  }
  if (qs.get('m')) {                                   // mở từ đường dẫn mời (Zalo): tự tra mã, bỏ qua màn nhập mã
    await traMa({ m: qs.get('m') });
    return;
  }
  const savedInvitation = activeInvitation();
  if (savedInvitation) {
    await traMa({ m: savedInvitation.token }, { demo: savedInvitation.demo, resume: true });
    return;
  }
  loadDraft();
  const q = qs.get('cty');
  if (q && !S.cfg.bat_buoc_ma) pickCompanyFromCode(q);
  render();
}

boot();
