/* Giao diện BỆNH VIỆN. Dùng chung tiện ích trong quan-ly.js.
 * - Ô tìm mã đăng ký (Enter): gõ tay, máy quét mã vạch cắm USB, hoặc điện thoại quét (máy chủ chuyển mã sang trang này).
 * - In phiếu khám: điền form Word của In_Phieu cho người được chọn.
 * - Tạo danh sách: đưa thẳng người của các công ty đã chọn vào OH đang mở (máy chủ chạy RPA), xem tiến độ, dừng được.
 * - Tải Excel: ngày đăng ký + một hay nhiều công ty (mỗi công ty một file) → "web bung\<hôm nay>" hoặc thư mục tự chọn. */
'use strict';

const GOI_KHAM = { coban: 'Gói cơ bản', tieuchuan: 'Gói tiêu chuẩn' };
const bvMoi = () => ({ data: null, state: 'ok', chon: new Set(), page: 1, xuatDang: false, xuatLoi: '', busy: false, loi: '',
  tim: '', kq: null, timLoi: '', timBusy: false, noiBat: '', chonGoi: '', inDang: '', tb: null, quetSeq: -1,
  oh: null, ohDaHoi: false, ohBoQua: true, ohLoi: '', tab: 'doan', le: null });   // tab: 'doan' (khách đoàn) | 'le' (khách lẻ chờ duyệt)
S.bv = bvMoi();

async function bvTai(ngay) {
  S.bv.state = 'loading'; render();
  try {
    const d = await api('bv/du-lieu' + (ngay ? '?ngay=' + encodeURIComponent(ngay) : ''));
    Object.assign(S, { tk: d.tai_khoan, info: { ...S.info, ho_tro: d.ho_tro }, idleSec: d.het_phien_giay || 900 });
    S.bv.data = d; S.bv.state = 'ok'; S.bv.page = 1;
    S.bv.chon = new Set(d.cong_ty.filter((c) => c.so > 0).map((c) => c.ma));   // xuất / đưa vào OH: mọi công ty có đăng ký trong ngày
    armIdle();
  } catch (e) {
    if (e.status === 401) return xuLy401(e);
    S.bv.state = 'error'; S.bv.loi = e.status === 403 ? e.message : '';
  }
  render();
}

const tenCty = (ma) => ((S.bv.data.cong_ty.find((c) => c.ma === ma) || {}).ten || ma);
function dongDaChon() {
  const d = S.bv.data;
  if (!d) return [];
  const thuTu = new Map(d.cong_ty.map((c, i) => [c.ma, i]));
  return d.ban_ghi.filter((r) => S.bv.chon.has(r.cong_ty_ma))
    .sort((a, b) => thuTu.get(a.cong_ty_ma) - thuTu.get(b.cong_ty_ma) || a.ho_ten.localeCompare(b.ho_ten, 'vi') || a.id.localeCompare(b.id));
}

// Hai tab: khách đoàn (danh sách theo ngày, Tạo danh sách) và khách lẻ chờ duyệt (quan-ly-le.js)
function tabBv() {
  const b = S.bv, so = b.le && b.le.data ? b.le.data.khach.filter((k) => k.trang_thai === 'cho_duyet' || k.trang_thai === 'loi').length : 0;
  const tab = (id, ten, k) => h('button', { type: 'button', role: 'tab', id: 'tab-' + id, class: 'bv-tab' + (b.tab === id ? ' on' : ''), 'aria-selected': String(b.tab === id),
    onclick: () => { if (b.tab === id) return; if (id === 'le') moTabLe(); else { b.tab = 'doan'; render(); } } }, ten, k ? h('span', { class: 'dem-tab' }, k) : null);
  return h('div', { class: 'bv-tabs', role: 'tablist', 'aria-label': 'Loại khách' }, tab('doan', 'Khách đoàn'), tab('le', 'Khách lẻ chờ duyệt', so || null));
}

function bvView() {
  const b = S.bv, d = b.data;
  const header = dauTrang(h('div', { class: 'bv-brand' }, logo(52)), true);
  if (b.tab === 'le' && !S.expired) {
    const tbLe = thongBaoIn();
    return [header, h('main', { class: 'le-main' }, h('div', { class: 'head' }, h('h1', {}, 'Khách lẻ chờ duyệt'), tabBv()), ...leView()), ...(tbLe ? [tbLe] : [])];
  }
  const dau = h('div', { class: 'head' },
    h('div', { class: 'bv-trai' }, h('h1', {}, 'Danh sách đăng ký khám'), tabBv()),
    h('div', { class: 'bv-phai' },
      h('div', { class: 'dot' }, h('label', { for: 'bv-ngay', class: 'lbl' }, 'Ngày đăng ký'),
        h('input', { id: 'bv-ngay', class: 'in', type: 'date', value: d ? d.ngay : '', max: todayISO(),
          onchange: (e) => { if (e.target.value) bvTai(e.target.value); } })),
      oTim()));
  if (S.expired || !d) {
    const than = b.state === 'error' ? h('div', { class: 'empty bad panel', role: 'alert' }, h('div', { class: 'circ' }, ic('alert', 34, 2)), h('h2', {}, 'Không tải được danh sách'),
      h('p', {}, b.loi || 'Kết nối đến hệ thống bị gián đoạn. Dữ liệu không bị ảnh hưởng. Vui lòng thử lại.'),
      h('div', { class: 'row' }, btn('Thử lại', 'refresh', '', () => bvTai(), { id: 'bv-retry' }))) : h('p', { class: 'loading', role: 'status' }, S.expired ? '' : 'Đang tải danh sách…');
    return [header, h('main', {}, dau, than)];
  }

  const tatCa = dongDaChon(), n = tatCa.length, rows = locTheoMa(tatCa), nXn = tatCa.filter((r) => r.goi).length;
  let than;
  if (!d.ban_ghi.length) than = h('div', { class: 'empty' }, h('div', { class: 'circ' }, ic('inbox', 34, 2)), h('h2', {}, 'Ngày này chưa có ai đăng ký'), h('p', {}, 'Chọn ngày khác ở ô “Ngày đăng ký”.'));
  else if (!rows.length) than = h('div', { class: 'empty' }, h('div', { class: 'circ' }, ic('searchx', 34, 2)), h('h2', {}, `Không có mã “${b.tim.trim()}” trong ngày ${fmtDate(d.ngay)}`), h('p', {}, 'Bấm Enter để tìm ở các ngày khác, hoặc xóa ô mã để xem cả danh sách.'));
  else {
    than = [
      h('div', { class: 'tw' }, h('table', { class: 'bv' }, h('caption', {}, `Người đăng ký ngày ${fmtDate(d.ngay)}`),
        h('thead', {}, h('tr', {}, ['STT', 'Mã đăng ký', 'Họ và tên', 'Công ty', 'Giới tính', 'Ngày sinh', 'CCCD', 'Số điện thoại', 'Gói khám', 'Ngày gửi', 'Giờ gửi', 'In phiếu khám'].map((t, i) => h('th', { scope: 'col', class: i === 0 ? 'n' : null }, t)))),
        h('tbody', {}, rows.map((r, i) => h('tr', { 'data-ma': r.id, class: r.id === b.noiBat ? 'tim-thay' : null },
          h('td', { class: 'n' }, i + 1), h('td', { class: 'mk' }, r.id), h('td', { class: 'nm' }, h('button', { type: 'button', class: 'open ten-sua', id: 'bv-sua-' + r.id, title: 'Xem và sửa thông tin', onclick: () => moSua(r.id) }, r.ho_ten), r.bao_sai ? h('span', { class: 'bao-sai', title: 'Khách bấm “Chưa đúng” ở kiosk lúc ' + fmtTime(r.bao_sai) + '. In phiếu sau khi sửa để bỏ dấu.' }, ic('alert', 14, 2.4), 'Khách báo sai') : null), h('td', {}, tenCty(r.cong_ty_ma)), h('td', {}, r.gioi_tinh), h('td', {}, fmtDate(r.ngay_sinh)),
          h('td', {}, '********' + r.cccd4), h('td', {}, r.sdt_che || '—'), h('td', { class: 'goi-o' }, oGoi(r)), h('td', {}, fmtDate(r.thoi_gian_gui)), h('td', {}, fmtTime(r.thoi_gian_gui)),
          h('td', { class: 'in-o' }, nutIn(r, 'bv-in-'))))))),
    ];
  }
  const ds = h('section', { class: 'panel ds-bv', 'aria-label': 'Danh sách' },
    h('div', { class: 'sec-t pad' }, h('h2', {}, 'Danh sách đăng ký khám'),
      h('div', { class: 'xuat' }, !nXn ? h('span', { id: 'bv-ly-do' }, n ? 'Chưa có ai được công ty xác nhận.' : 'Ngày này chưa có đăng ký.') : null,
        btn(b.xuatDang ? 'Đang xuất…' : 'Tải Excel', 'download', 'sec', bvXuat, { id: 'bv-xuat', disabled: !nXn || b.state === 'loading' || b.xuatDang, 'aria-describedby': nXn ? null : 'bv-ly-do' }),
        btn(dangDua(b) ? 'Đang đưa vào OH…' : 'Tạo danh sách', 'send', '', () => { b.ohLoi = ''; b.ohBoQua = true; moOv('bv-oh'); },
          { id: 'bv-tao', disabled: S.demo || !nXn || b.state === 'loading' || dangDua(b), title: S.demo ? 'Điều khiển OH cần máy Windows tại bệnh viện. Bản demo hỗ trợ tải Excel và phiếu Word.' : null, 'aria-describedby': nXn ? null : 'bv-ly-do' }))),
    than);


  const loiXuat = b.xuatLoi ? h('div', { class: 'note alert', role: 'alert', id: 'bv-xuat-loi' }, ic('alert', 20, 2),
    h('p', {}, h('strong', {}, 'Chưa tải được Excel: '), b.xuatLoi),
    h('button', { type: 'button', class: 'ico', 'aria-label': 'Đóng thông báo', onclick: () => { b.xuatLoi = ''; render(); } }, ic('x', 20, 2))) : null;
  const tbIn = thongBaoIn();                       // replaceChildren sẽ in chữ “null” nếu đưa null vào
  const demoTip = S.demo ? h('p', { class: 'demo-doctor-tip', role: 'note' },
    h('strong', {}, 'Thử ngay: '), 'bấm tên người khám để xem và sửa hồ sơ. Chọn “In phiếu” để tải Word hoặc “Tải Excel” để xem danh sách.') : null;
  return [header, h('main', {}, dau, demoTip, ketQuaTim(), ...(loiXuat ? [loiXuat] : []), ...(S.demo ? [] : [khungOh()]), ds), ...(tbIn ? [tbIn] : [])];
}

// Ô mã: lọc ngay bảng đăng ký theo mã (gõ "4", "ks4", "KS-0004") hoặc theo họ tên; Enter tìm cả ở ngày khác.
function locTheoMa(rows) {
  const q = norm(S.bv.tim.trim());
  if (!q) return rows;
  const so = /^(ks)?-?0*(\d+)$/.exec(q.replace(/\s+/g, ''));
  return rows.filter((r) => (so ? Number(r.id.replace(/\D/g, '')) === Number(so[2]) : norm(r.id + ' ' + r.ho_ten).includes(q)));
}

// Gói khám theo công ty (mỗi công ty một gói cố định, máy chủ giả lập); phiếu in theo gói này
// Gói khám do công ty xác nhận; chưa xác nhận thì không hiện gói
const oGoi = (r) => (r.goi ? h('span', { class: 'goi-nhan ' + r.goi, id: 'bv-goi-' + r.id }, GOI_KHAM[r.goi] || r.goi)
  : h('span', { class: 'goi-cho', id: 'bv-goi-' + r.id, title: 'Công ty chưa xác nhận người này vào danh sách khám' }, 'Chờ công ty xác nhận'));

const nutIn = (r, tienTo) => btn(S.bv.inDang === r.id ? 'Đang tạo…' : 'In phiếu', 'print', 'sec sm in-phieu', () => bvIn(r.id),
  { id: tienTo + r.id, disabled: !!S.bv.inDang || !r.goi, title: r.goi ? null : 'Chờ công ty xác nhận gói khám',
    'aria-label': r.goi ? `In phiếu khám cho ${r.ho_ten} (${r.id})` : `${r.id}: chờ công ty xác nhận, chưa in được phiếu` });

// Ô tìm mã: Enter để tìm (máy quét mã vạch USB tự gửi Enter). Xóa trống ô (hoặc bấm ×) thì ẩn kết quả.
function oTim() {
  const b = S.bv;
  return h('form', { class: 'tim', role: 'search', novalidate: true, 'aria-busy': String(b.timBusy), onsubmit: (e) => { e.preventDefault(); bvTim(b.tim); } },
    h('div', { class: 'sbox' }, ic('search', 20, 2),
      h('input', { id: 'bv-ma', class: 'in', type: 'search', enterkeyhint: 'search', value: b.tim, placeholder: 'Ví dụ: KS-0004', 'aria-label': 'Mã đăng ký', autocomplete: 'off',
        autocapitalize: 'characters', spellcheck: 'false', 'aria-invalid': b.timLoi ? 'true' : null,
        oninput: (e) => { b.tim = e.target.value; b.kq = null; b.timLoi = ''; b.noiBat = ''; render(); } })));
}

// Dưới đầu trang: chỉ báo lỗi khi Enter mà không tìm thấy mã
function ketQuaTim() {
  const b = S.bv;
  return b.timLoi ? h('div', { class: 'note alert', role: 'alert', id: 'bv-tim-loi' }, ic('alert', 20, 2), h('p', {}, b.timLoi)) : null;
}

function thongBaoIn() {
  const t = S.bv.tb;
  if (!t) return null;
  return h('div', { class: 'tb-in note ' + (t.ok ? 'ok' : 'alert'), role: t.ok ? 'status' : 'alert', id: 'bv-tb' }, ic(t.ok ? 'okc' : 'alert', 22, 2),
    h('div', {}, h('p', {}, h('strong', {}, t.tieu)), t.text ? h('p', {}, t.text) : null),
    h('button', { type: 'button', class: 'ico', 'aria-label': 'Đóng thông báo in', onclick: () => { S.bv.tb = null; render(); } }, ic('x', 20, 2)));
}

async function bvTim(v) {
  const b = S.bv, ma = String(v || '').trim();
  b.timLoi = ''; b.kq = null; b.noiBat = '';
  if (!ma) { b.timLoi = 'Nhập hoặc quét mã đăng ký.'; render(); return; }
  b.tim = ma; b.timBusy = true; render();
  try {
    const r = await api('bv/tim?ma=' + encodeURIComponent(ma));
    if (S.bv !== b) return;
    if (r.khach_le) { b.timBusy = false; b.tim = ''; moTabLe(r.id); return; }      // mã KL: mở tab khách lẻ, lọc đúng khách này
    b.kq = r; b.tim = r.id; b.noiBat = r.id;
    if (r.ngay && b.data && r.ngay !== b.data.ngay) { await bvTai(r.ngay); if (S.bv !== b) return; }   // danh sách sang ngày đăng ký của người này
  } catch (e) {
    if (S.bv !== b) return;
    b.timBusy = false;
    if (e.status === 401) return xuLy401(e);
    b.timLoi = e.status === 404 ? `Không tìm thấy mã “${ma}”.` : e.status ? e.message : 'Không kết nối được hệ thống.';
  }
  b.timBusy = false; render();
  const dongTim = document.querySelector('table.bv tr.tim-thay');
  if (dongTim) dongTim.scrollIntoView({ block: 'nearest' });
  const o = document.getElementById('bv-ma');
  if (o) { o.focus({ preventScroll: true }); o.select(); }   // chọn sẵn để lần quét sau ghi đè
}

async function bvIn(ma) {               // gói khám: theo xác nhận của công ty (máy chủ tự lấy)
  const b = S.bv;
  if (b.inDang) return;
  b.inDang = ma; b.tb = null; S.ov = 'none'; render();
  try {
    const r = await api('bv/in-phieu', { body: { ma } });
    // In thành công: không hiện thông báo (phiếu tự mở bằng Word). Chỉ báo khi không tự mở được.
    if (r.noi_dung) luuFile(new Blob([Uint8Array.from(atob(r.noi_dung), (c) => c.charCodeAt(0))], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' }), r.ten);
    else if (!r.mo) b.tb = { ok: false, tieu: `Đã tạo phiếu ${r.ma} nhưng chưa tự mở được`, text: 'Hãy mở file: ' + r.duong_dan };
  } catch (e) {
    if (e.status === 401) return xuLy401(e);
    b.tb = { ok: false, tieu: 'Không in được phiếu khám', text: e.status ? e.message : 'Không kết nối được hệ thống.' };
  }
  b.inDang = ''; render();
  const tb = b.tb;                                  // báo thành công tự ẩn để không che danh sách; báo lỗi thì giữ lại
  if (tb && tb.ok) setTimeout(() => { if (S.bv === b && b.tb === tb) { b.tb = null; render(); } }, 12000);
}

function hopGoi() {
  const b = S.bv, ma = b.chonGoi;
  return h('div', { class: 'dim', onmousedown: (e) => { if (e.target === e.currentTarget) dongOv(); } },
    h('div', { class: 'dlg sm', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'goi-title' },
      h('div', { class: 'hd' }, h('h2', { id: 'goi-title' }, 'Chọn gói khám để in phiếu'), closeBtn(dongOv)),
      h('div', { class: 'bd' }, h('p', {}, 'Mã đăng ký ', h('strong', {}, ma), '. Form Nam/Nữ được chọn theo giới tính đã khai.'),
        h('div', { class: 'goi-nut' }, Object.entries(GOI_KHAM).map(([v, t]) => btn(t, 'print', '', () => bvIn(ma, v), { id: 'bv-goi-' + v })))),
      h('div', { class: 'ft' }, btn('Hủy', null, 'sec', dongOv, { id: 'b-cancel' }))));
}

// ---- quét mã vạch: điện thoại gửi mã lên máy chủ, trang này hỏi máy chủ mỗi 1,5 giây (không kéo dài phiên)
let dangHoiQuet = false;
async function hoiQuet() {
  if (dangHoiQuet || S.view !== 'main' || S.expired || S.vaiTro !== 'benh_vien' || !S.bv.data) return;
  dangHoiQuet = true;
  const b = S.bv;
  try {
    const r = await fetch('/api/quan-ly/bv/quet?sau=' + b.quetSeq, { credentials: 'same-origin' });
    if (S.bv !== b || S.view !== 'main' || S.expired) return;
    if (r.status === 401) { const j = await r.json().catch(() => ({})); xuLy401({ data: j }); return; }
    if (!r.ok) return;
    const j = await r.json();
    b.quetSeq = j.seq;
    if (j.ma) nhanMaQuet(j.ma);
  } catch { /* mất kết nối tạm thời: lần sau hỏi lại */ } finally { dangHoiQuet = false; }
}
function nhanMaQuet(ma) {
  chamHoatDong();                       // quét mã là thao tác thật của người dùng
  if (S.ov !== 'none' && !S.bv.busy) { S.ov = 'none'; S.opener = null; }
  S.bv.tim = ma;
  bvTim(ma);
}
setInterval(hoiQuet, 1500);

// ---- "Tạo danh sách": máy chủ chạy RPA điền vào OH; trang này hỏi tiến độ mỗi giây (không kéo dài phiên)
const dangDua = (b) => !!b.oh && (b.oh.trang_thai === 'dang_noi' || b.oh.trang_thai === 'dang_chay');
const OH_LOAI = { cho: 'Chờ', dang: 'Đang xử lý…', tao: 'Đã tạo', cap_nhat: 'Đã cập nhật', khong_doi: 'Không đổi', can_dien: 'Cần điền tay', loi: 'Lỗi', dung: 'Đã dừng' };

function hopOh() {
  const b = S.bv, d = b.data, tatCa = dongDaChon(), rows = tatCa.filter((r) => r.goi), choXn = tatCa.length - rows.length;
  const daVao = rows.filter((r) => r.da_vao_oh).length, gui = b.ohBoQua ? rows.filter((r) => !r.da_vao_oh) : rows;
  const theoCty = d.cong_ty.filter((c) => b.chon.has(c.ma)).map((c) => ({ ten: c.ten, so: gui.filter((r) => r.cong_ty_ma === c.ma).length }));
  const loi = gui.filter((r) => r.van_de);
  const note = (cls, icon, ...kids) => h('div', { class: 'note ' + cls, role: 'note' }, ic(icon, 20, 2), h('p', {}, ...kids));
  return h('div', { class: 'dim', onmousedown: (e) => { if (e.target === e.currentTarget && !b.busy) dongOv(); } },
    h('div', { class: 'dlg', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'oh-title' },
      h('div', { class: 'hd' }, h('h2', { id: 'oh-title' }, 'Tạo danh sách trên OH'), closeBtn(dongOv)),
      h('div', { class: 'bd' },
        h('div', {}, h('p', {}, 'Ngày đăng ký: ', h('strong', {}, fmtDate(d.ngay)), ' · ', h('strong', { id: 'oh-so' }, `${gui.length} người`), ' sẽ được đưa vào OH:'),
          h('ul', { class: 'cols' }, theoCty.map((c) => h('li', {}, ic('users', 18, 2), `${c.ten}: ${c.so} người`)))),
        choXn ? note('warn', 'info', h('strong', {}, `${choXn} người chờ công ty xác nhận `), 'chưa được đưa vào OH (công ty xác nhận xong thì bấm Tạo danh sách lại).') : null,
        daVao ? h('label', { class: 'chk' }, h('input', { type: 'checkbox', id: 'oh-bo-qua', checked: b.ohBoQua, onchange: (e) => { b.ohBoQua = e.target.checked; b.ohLoi = ''; render(); } }),
          h('span', {}, `Bỏ qua ${daVao} người đã đưa vào OH trước đó`)) : null,
        daVao && b.ohBoQua && !gui.length ? note('warn', 'info', h('strong', {}, 'Tất cả đã được đưa vào OH trước đó. '),
          'Nếu OH đã đóng và mở lại (OHDemo mất dữ liệu khi đóng) hoặc cần đưa lại, hãy bỏ tích ô trên.') : null,
        daVao && !b.ohBoQua ? note('warn', 'alert', h('strong', {}, 'Chạy lại người đã nhập: '), 'những chỗ đã sửa tay trên OH có thể bị ghi đè bằng dữ liệu đăng ký.') : null,
        loi.length ? note('warn', 'alert', h('strong', {}, `${loi.length} người cần xem lại: `), 'RPA sẽ đưa họ vào danh sách lỗi hoặc để điền tay.') : null,
        loi.length ? h('ul', { class: 'can-xem', 'aria-label': 'Người cần xem lại' }, loi.map((r) => h('li', {}, h('b', {}, `${r.id} · ${r.ho_ten}`), ': ' + r.van_de))) : null,
        // lỗi "OH chưa mở" hiện nguyên câu; lỗi khác có thêm "Chưa chạy được:"
        b.ohLoi ? h('div', { class: 'note alert', role: 'alert', id: 'oh-loi' }, ic('alert', 20, 2),
          h('p', {}, b.ohLoi.startsWith('Ứng dụng OH chưa được khởi động') ? null : h('strong', {}, 'Chưa chạy được: '), b.ohLoi)) : null),
      h('div', { class: 'ft' }, btn('Hủy', null, 'sec', dongOv, { id: 'b-cancel' }),
        btn(b.busy ? 'Đang nối với OH…' : `Đưa ${gui.length} người vào OH`, 'send', '', ohChay, { id: 'oh-do', disabled: b.busy || !gui.length }))));
}

async function ohChay() {
  const b = S.bv, d = b.data;
  if (b.busy) return;
  b.busy = true; b.ohLoi = ''; render();
  try {
    const r = await api('bv/oh/chay', { body: { ngay: d.ngay, cong_ty: d.cong_ty.map((c) => c.ma).filter((m) => b.chon.has(m)), bo_qua_da_vao: b.ohBoQua } });
    b.busy = false; S.ov = 'none'; S.opener = null; b.oh = r.luot; b.ohDaHoi = true;
    render();
    const el = document.getElementById('bv-oh');
    if (el) el.scrollIntoView({ block: 'start' });
    if (!dangDua(b)) ohLamMoi();                       // lượt rất ngắn đã xong ngay
  } catch (e) {
    b.busy = false;
    if (e.status === 401) return xuLy401(e);
    b.ohLoi = e.status ? e.message : 'Không kết nối được hệ thống.';
    render();
  }
}

// Excel các người Lỗi / Cần điền tay của lượt vừa chạy: mã lỗi, lý do và dữ liệu cần để nhập tay vào OH
async function ohTaiLoi() {
  const b = S.bv;
  if (b.ohTaiLoi || !b.oh) return;
  b.ohTaiLoi = true; render();
  try {
    const r = await api('bv/oh/tai-loi', { body: { lan_id: b.oh.id }, raw: true });
    if ((r.headers.get('Content-Type') || '').includes('json')) {      // máy chủ đã lưu và mở file trong Excel (toàn màn hình)
      const d = await r.json();
      b.tb = { ok: true, tieu: 'Đã mở danh sách lỗi trong Excel', text: d.duong_dan };
    } else {
      const ten = (/filename="([^"]+)"/.exec(r.headers.get('Content-Disposition') || '') || [])[1] || 'ds_loi_OH.xlsx';
      luuFile(await r.blob(), ten);
      b.tb = { ok: true, tieu: 'Đã tải danh sách lỗi', text: ten };
    }
  } catch (e) {
    if (e.status === 401) { b.ohTaiLoi = false; return xuLy401(e); }
    b.tb = { ok: false, tieu: 'Không tải được danh sách lỗi', text: e.status ? e.message : 'Không kết nối được hệ thống.' };
  }
  b.ohTaiLoi = false; render();
}

async function ohDung() {
  try { const r = await api('bv/oh/dung', { body: {} }); if (r.luot) S.bv.oh = r.luot; render(); }
  catch (e) { if (e.status === 401) xuLy401(e); }
}

async function ohLamMoi() {                            // cập nhật dấu "đã vào OH" mà không đặt lại trang đang xem
  const b = S.bv;
  if (!b.data) return;
  try { const d = await api('bv/du-lieu?ngay=' + encodeURIComponent(b.data.ngay)); if (S.bv === b && d.ngay === b.data.ngay) { b.data = d; render(); } }
  catch (e) { if (e.status === 401) xuLy401(e); }
}

let dangHoiOh = false;
async function hoiTienDo() {
  const b = S.bv;
  if (dangHoiOh || S.view !== 'main' || S.expired || S.vaiTro !== 'benh_vien' || !b.data || (b.ohDaHoi && !dangDua(b))) return;
  dangHoiOh = true;
  try {
    const r = await fetch('/api/quan-ly/bv/oh/tien-do', { credentials: 'same-origin' });
    if (S.bv !== b || S.view !== 'main' || S.expired) return;
    if (r.status === 401) { const j = await r.json().catch(() => ({})); xuLy401({ data: j }); return; }
    if (r.status === 403) { b.ohDaHoi = true; return; }
    if (!r.ok) return;
    const j = await r.json(), truoc = dangDua(b);
    b.ohDaHoi = true;
    if (JSON.stringify(j.luot) !== JSON.stringify(b.oh)) {
      b.oh = j.luot; render();
      const dong = document.querySelector('.oh-bang tr.dang');
      if (dong) { const o = dong.closest('.oh-bang'); o.scrollTop = dong.offsetTop - o.clientHeight / 2; }
      if (truoc && !dangDua(b)) ohLamMoi();
    }
  } catch { /* mất kết nối tạm thời: lần sau hỏi lại */ } finally { dangHoiOh = false; }
}
setInterval(hoiTienDo, 1000);

function khungOh() {
  const b = S.bv, l = b.oh;
  const dongDs = l ? l.dong : [];
  const chay = dangDua(b), tong = dongDs.length, dem = {};
  dongDs.forEach((x) => { dem[x.loai] = (dem[x.loai] || 0) + 1; });
  const xong = tong - (dem.cho || 0) - (dem.dang || 0) - (dem.dung || 0), soLoi = (dem.loi || 0) + (dem.can_dien || 0);
  // dòng tiến độ: đã hoàn thành bao nhiêu / bao nhiêu, lỗi bao nhiêu (cập nhật mỗi giây cho tới khi xong, giữ kết quả cuối)
  const trangThai = chay ? (l.yeu_cau_dung ? 'Đang dừng sau người hiện tại…' : 'Đang đưa vào OH…')
    : l && l.trang_thai === 'loi' ? 'RPA dừng vì lỗi' : l && dem.dung ? 'Đã dừng giữa chừng' : l ? 'Hoàn tất' : '';
  const tienDo = l && tong ? h('p', { class: 'oh-tien-do' + (chay ? ' dang' : ''), role: 'status', id: 'oh-tien-do' },
    h('span', {}, trangThai), ' · Đã hoàn thành ', h('b', {}, `${xong}/${tong}`), ' · Lỗi ', h('b', { class: soLoi ? 'co-loi' : null }, String(soLoi))) : null;
  const bang = l ? h('tbody', {}, dongDs.map((x, i) => h('tr', { class: x.loai, 'data-ma': x.ma },
    h('td', { class: 'n' }, i + 1), h('td', { class: 'mk' }, x.ma), h('td', {}, x.ho_ten), h('td', {}, x.cong_ty),
    h('td', { class: 'tt-oh' }, h('b', {}, OH_LOAI[x.loai] || x.loai), x.chi_tiet && x.loai !== 'dang' && x.loai !== 'dung' ? h('small', {}, x.chi_tiet.replace(/^(Đã tạo|Đã cập nhật|Không đổi|Cần điền tay|Lỗi) · /, '')) : null))))
    : h('tbody', {});                                  // chưa có lượt chạy: bảng trống
  return h('section', { class: 'panel oh', id: 'bv-oh', 'aria-label': 'Danh sách đã lên gói khám' },
    h('div', { class: 'sec-t pad' }, h('div', { class: 'oh-tieu' }, h('h2', { id: 'oh-tieu-de' }, 'Danh sách đã lên gói khám'),
      tienDo),
      h('div', { class: 'xuat' },
        l && !chay && (dem.loi || dem.can_dien) ? btn(b.ohTaiLoi ? 'Đang tạo file…' : `Tải Excel lỗi (${(dem.loi || 0) + (dem.can_dien || 0)})`, 'download', 'sec', ohTaiLoi, { id: 'oh-tai-loi', disabled: !!b.ohTaiLoi }) : null,
        chay ? btn('Dừng', 'x', 'sec', ohDung, { id: 'oh-dung', disabled: l.yeu_cau_dung }) : null)),
    l && chay ? h('progress', { max: tong, value: xong, 'aria-label': 'Đã xử lý' }) : null,
    l && l.thong_bao ? h('div', { class: 'note alert', role: 'alert' }, ic('alert', 20, 2), h('p', {}, l.thong_bao)) : null,
    h('div', { class: 'tw oh-bang' }, h('table', { class: 'oh-t' }, h('caption', {}, 'Kết quả đưa từng người vào OH'),
      h('thead', {}, h('tr', {}, ['STT', 'Mã đăng ký', 'Họ và tên', 'Công ty', 'Trạng thái'].map((t, i) => h('th', { scope: 'col', class: i === 0 ? 'n' : null }, t)))),
      bang)));
}

// ---- sửa thông tin cơ bản của một người (bấm vào tên trong bảng)
async function moSua(ma) {
  const b = S.bv;
  b.sua = { ma, f: null, loi: {}, busy: false, tb: '', xa: {} };
  moOv('bv-sua');
  try {
    const d = await api('bv/ho-so?ma=' + encodeURIComponent(ma));
    if (!b.sua || b.sua.ma !== ma) return;
    Object.assign(b.sua, { f: d.ho_so, ds: d });
    await Promise.all([taiXa(d.ho_so.thuong_tru.tinh), taiXa(d.ho_so.noi_o_hien_tai.tinh)]);
  } catch (e) {
    if (e.status === 401) return xuLy401(e);
    b.sua.tb = e.status ? e.message : 'Không kết nối được hệ thống.';
  }
  S.focusOv = true; render();
}
async function taiXa(tinh) {
  const s = S.bv.sua;
  if (!s || !tinh || s.xa[tinh]) return;
  try { const r = await fetch('/api/dia-chi/xa?tinh=' + encodeURIComponent(tinh)); if (r.ok) s.xa[tinh] = await r.json(); } catch { /* bỏ qua */ }
}
async function luuSua() {
  const b = S.bv, s = b.sua;
  if (!s || !s.f || s.busy) return;
  s.busy = true; s.loi = {}; s.tb = ''; render();
  try {
    const r = await api('bv/sua', { body: { ma: s.ma, ho_so: s.f } });
    b.sua = null; S.ov = 'none';
    b.tb = { ok: true, tieu: r.truong.length ? `Đã cập nhật ${r.ma}` : `${r.ma}: không có thay đổi`, text: r.truong.length ? 'Đã sửa: ' + r.truong.join(', ') + '.' : '' };
    const tb = b.tb;
    setTimeout(() => { if (S.bv === b && b.tb === tb) { b.tb = null; render(); } }, 6000);
    if (b.tab === 'le') { render(); await leTai(); } else await bvTai(b.data.ngay);
  } catch (e) {
    if (e.status === 401) return xuLy401(e);
    s.busy = false; s.loi = (e.data && e.data.chi_tiet) || {}; s.tb = e.status ? e.message : 'Không kết nối được hệ thống.';
    if (e.status === 409) s.loi = {};
    render();
    const o = document.querySelector('.form-sua [aria-invalid="true"]'); if (o) o.focus();
  }
}
function hopSua() {
  const b = S.bv, s = b.sua;
  const dong = (...k) => h('div', { class: 'hang' }, ...k);
  const truong = (khoa, nhan, o) => h('div', { class: 'fld' + (s.loi[khoa] ? ' co-loi' : '') }, h('label', { for: 'sua-' + khoa }, nhan), o, s.loi[khoa] ? h('small', { class: 'loi-o' }, s.loi[khoa]) : null);
  const datGt = (duong, v) => { let o = s.f; const p = duong.split('.'); while (p.length > 1) o = o[p.shift()]; o[p[0]] = v; };
  const layGt = (duong) => duong.split('.').reduce((o, k) => (o || {})[k], s.f);
  const oNhap = (khoa, duong, kieu = 'text', them = {}) => h('input', { id: 'sua-' + khoa, class: 'in', type: kieu, value: layGt(duong) || '', 'aria-invalid': s.loi[khoa] ? 'true' : null, oninput: (e) => datGt(duong, e.target.value), onchange: (e) => datGt(duong, e.target.value), ...them });
  const oChon = (khoa, duong, ds, onchange) => h('select', { id: 'sua-' + khoa, class: 'in', 'aria-invalid': s.loi[khoa] ? 'true' : null,
    onchange: async (e) => { datGt(duong, e.target.value); if (onchange) { await onchange(e.target.value); render(); } } },
    !ds.some((x) => (x.ma || x) === layGt(duong)) ? h('option', { value: '', selected: true }, '— Chọn —') : null,
    ds.map((x) => h('option', { value: x.ma || x, selected: (x.ma || x) === layGt(duong) }, x.ten || x)));
  const diaChi = (goc, nhan) => {
    const tinh = s.f[goc].tinh;
    return [h('h3', {}, nhan), dong(
      truong(goc + '.tinh', 'Tỉnh / thành phố', oChon(goc + '.tinh', goc + '.tinh', s.ds.tinh, async (v) => { s.f[goc].phuong_xa = ''; await taiXa(v); })),
      truong(goc + '.phuong_xa', 'Phường / xã', oChon(goc + '.phuong_xa', goc + '.phuong_xa', s.xa[tinh] || []))),
    truong(goc + '.so_nha_duong', 'Số nhà, đường, thôn/xóm', oNhap(goc + '.so_nha_duong', goc + '.so_nha_duong'))];
  };
  let than;
  if (!s.f) than = s.tb ? h('div', { class: 'note alert', role: 'alert' }, ic('alert', 20, 2), h('p', {}, s.tb)) : h('p', { role: 'status' }, 'Đang tải thông tin…');
  else {
    const f = s.f;
    than = h('div', { class: 'form-sua' },
      s.tb ? h('div', { class: 'note alert', role: 'alert' }, ic('alert', 20, 2), h('p', {}, s.tb)) : null,
      h('p', { class: 'goi-y' }, `Mã ${f.ma} · gửi lúc ${fmtTime(f.thoi_gian_gui)} ${fmtDate(f.thoi_gian_gui)}` + (f.sua_lan_cuoi ? ` · sửa lần cuối ${fmtTime(f.sua_lan_cuoi.thoi_gian)} ${fmtDate(f.sua_lan_cuoi.thoi_gian)} (${f.sua_lan_cuoi.tai_khoan})` : '')),
      h('h3', {}, 'Thông tin cá nhân'),
      // ô nhiều dòng (để 1 dòng): ô một dòng của Chrome cắt dấu chồng trên chữ in hoa (Ễ, Ổ…)
      truong('ho_ten', 'Họ và tên', h('textarea', { id: 'sua-ho_ten', class: 'in ho-ten', rows: 1, spellcheck: 'false', 'aria-invalid': s.loi.ho_ten ? 'true' : null,
        oninput: (e) => { e.target.value = e.target.value.replace(/[\r\n]+/g, ' '); f.ho_ten = e.target.value; } }, f.ho_ten)),
      dong(truong('gioi_tinh', 'Giới tính', oChon('gioi_tinh', 'gioi_tinh', ['Nam', 'Nữ'])),
        truong('ngay_sinh', 'Ngày sinh', oNhap('ngay_sinh', 'ngay_sinh', 'date', { max: todayISO() })),
        truong('so_dien_thoai', 'Số điện thoại', oNhap('so_dien_thoai', 'so_dien_thoai', 'tel', { inputmode: 'numeric' }))),
      f.loai_khach === 'le' ? phanSuaLe(s, f, dong, truong, oNhap, oChon) : truong('cong_ty', 'Công ty', oChon('cong_ty', 'cong_ty_ma', s.ds.cong_ty)),
      h('h3', {}, 'Giấy tờ'),
      dong(truong('cccd', 'Số CCCD', oNhap('cccd', 'cccd', 'text', { inputmode: 'numeric', maxlength: 12 })),
        truong('ngay_cap', 'Ngày cấp', oNhap('ngay_cap', 'ngay_cap', 'date', { max: todayISO() })),
        truong('noi_cap', 'Nơi cấp', oChon('noi_cap', 'noi_cap', s.ds.noi_cap))),
      ...diaChi('thuong_tru', 'Địa chỉ thường trú'),
      h('h3', {}, 'Thông tin bổ sung'),
      dong(truong('dan_toc', 'Dân tộc', oChon('dan_toc', 'dan_toc', s.ds.dan_toc)), truong('nghe_nghiep', 'Nghề nghiệp', oNhap('nghe_nghiep', 'nghe_nghiep'))),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', id: 'sua-giong', checked: f.noi_o_giong_thuong_tru,
        onchange: async (e) => { f.noi_o_giong_thuong_tru = e.target.checked; if (!e.target.checked) await taiXa(f.noi_o_hien_tai.tinh); render(); } }), h('span', {}, 'Nơi ở hiện tại giống địa chỉ thường trú')),
      f.noi_o_giong_thuong_tru ? null : diaChi('noi_o_hien_tai', 'Nơi ở hiện tại'),
      h('p', { class: 'goi-y' }, f.loai_khach === 'le' ? 'Tiền sử bệnh không sửa ở đây. Khách lẻ đang lỗi: sửa xong quay về “Chờ duyệt”, duyệt lại để đưa vào OH.'
        : 'Tiền sử bệnh không sửa ở đây. Người đã đưa vào OH: sau khi sửa, bấm “Tạo danh sách” để cập nhật lại OH, rồi in lại phiếu.'));
  }
  return h('div', { class: 'dim side', onmousedown: (e) => { if (e.target === e.currentTarget && !(s && s.busy)) dongOv(); } },
    h('div', { class: 'dlg drawer sua', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'sua-title' },
      h('div', { class: 'hd' }, h('h2', { id: 'sua-title' }, s.f ? s.f.ho_ten || 'Thông tin khách hàng' : 'Thông tin khách hàng'), closeBtn(dongOv)),
      h('div', { class: 'bd' }, than),
      h('div', { class: 'ft' }, btn('Hủy', null, 'sec', dongOv, { id: 'b-cancel' }),
        btn(s.busy ? 'Đang lưu…' : 'Lưu thay đổi', 'check', '', luuSua, { id: 'sua-luu', disabled: !s.f || s.busy }))));
}

// Form sửa của khách lẻ: đối tượng, nơi làm việc / học tập, gói khám, người giám hộ (bắt buộc khi dưới 18 tuổi)
function phanSuaLe(s, f, dong, truong, oNhap, oChon) {
  const dt = (s.ds.doi_tuong_kham || []).map((x) => ({ ma: x.ma, ten: x.ten })), goi = (s.ds.goi_kham_le || []).map((x) => ({ ma: x.ma, ten: x.ten }));
  return h('div', { class: 'sua-le' },
    dong(truong('doi_tuong', 'Đối tượng khám', oChon('doi_tuong', 'doi_tuong', dt)), truong('goi_kham', 'Gói khám', oChon('goi_kham', 'goi_kham', goi))),
    truong('noi_lam_viec_hoc_tap', 'Nơi làm việc / học tập (không bắt buộc)', oNhap('noi_lam_viec_hoc_tap', 'noi_lam_viec_hoc_tap')),
    h('h3', {}, 'Người giám hộ (bắt buộc khi dưới 18 tuổi)'),
    dong(truong('giam_ho.ho_ten', 'Họ và tên', oNhap('giam_ho.ho_ten', 'nguoi_giam_ho.ho_ten')),
      truong('giam_ho.quan_he', 'Quan hệ', oNhap('giam_ho.quan_he', 'nguoi_giam_ho.quan_he')),
      truong('giam_ho.so_dien_thoai', 'Số điện thoại', oNhap('giam_ho.so_dien_thoai', 'nguoi_giam_ho.so_dien_thoai', 'tel', { inputmode: 'numeric' }))));
}

function bvOverlay() {
  if (S.ov === 'help') return overlay();
  if (S.ov === 'bv-goi') return hopGoi();
  if (S.ov === 'bv-oh' && S.bv.data) return hopOh();
  if (S.ov === 'bv-sua') return hopSua();
  return null;
}

// "Tải Excel": mỗi lần bấm mở hộp chọn thư mục (Edge/Chrome), lưu mỗi công ty đang tích một file vào thư mục đã chọn.
// Trình duyệt không chọn được thư mục: file vào thư mục Tải xuống. Xong không hiện thông báo; chỉ báo khi lỗi.
async function bvXuat() {
  const b = S.bv, d = b.data;
  if (b.xuatDang || !d) return;
  b.xuatLoi = '';
  let dir = null;
  if (typeof window.showDirectoryPicker === 'function') {
    try { dir = await window.showDirectoryPicker({ mode: 'readwrite', startIn: 'downloads' }); }   // gọi ngay trong lúc bấm (yêu cầu của trình duyệt)
    catch (e) {
      if (e.name === 'AbortError') return;                    // người dùng bấm Hủy trong hộp chọn thư mục
      b.xuatLoi = 'Không mở được hộp chọn thư mục: ' + e.message; render(); return;
    }
  }
  b.xuatDang = true; render();
  try {
    const r = await api('bv/xuat', { body: { ngay: d.ngay, cong_ty: d.cong_ty.map((c) => c.ma).filter((m) => b.chon.has(m)), noi_luu: 'tra_ve' } });
    for (const t of r.tep) {
      const bytes = Uint8Array.from(atob(t.noi_dung), (c) => c.charCodeAt(0));
      if (dir) await ghiVaoThuMuc(dir, t.ten, bytes);
      else luuFile(new Blob([bytes], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }), t.ten);
    }
    await api('bv/xac-nhan', { body: { lan_id: r.lan_id } });   // chỉ đánh dấu "đã xuất" khi đã ghi xong
    b.xuatDang = false;
    await bvTai(d.ngay);
    render();
  } catch (e) {
    b.xuatDang = false;
    if (e.status === 401) return xuLy401(e);
    b.xuatLoi = e.status ? e.message : 'Không lưu được file: ' + e.message;
    render();
  }
}

// Ghi vào thư mục đã chọn; không ghi đè file đã có (thêm _2, _3...).
async function ghiVaoThuMuc(dir, ten, bytes) {
  const goc = ten.replace(/\.xlsx$/, '');
  let name = ten;
  for (let i = 2; ; i++) {
    try { await dir.getFileHandle(name); name = `${goc}_${i}.xlsx`; } catch (e) { if (e.name === 'NotFoundError' || e.name === 'TypeMismatchError') break; throw e; }
  }
  const w = await (await dir.getFileHandle(name, { create: true })).createWritable();
  await w.write(bytes);
  await w.close();
  return name;
}
