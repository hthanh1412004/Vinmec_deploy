/* Tab "Khách lẻ chờ duyệt" của trang BỆNH VIỆN (lễ tân). Dùng chung tiện ích trong quan-ly.js, quan-ly-bv.js.
 * - Tự cập nhật mỗi 3 giây; tìm theo mã KL / họ tên, hoặc quét mã vạch (máy quét USB, điện thoại quét).
 * - CCCD, số điện thoại che mặc định; "Đối chiếu" hiện đủ để so với giấy tờ (máy chủ ghi nhật ký mỗi lần hiện).
 * - Tra PID (RPA chỉ đọc OH), Duyệt (xác nhận gói, ô "Đã thu tiền") → tự đưa vào hàng đợi RPA, Sửa, Từ chối. */
'use strict';

const LE_TT = { cho_duyet: 'Chờ duyệt', da_duyet: 'Đã duyệt', tu_choi: 'Từ chối', da_vao_oh: 'Đã vào OH', loi: 'Lỗi' };
const leMoi = () => ({ data: null, q: '', loi: '', busy: '', tb: null, doiChieu: {}, goi: {}, thu: {}, pid: {}, moPid: '' });

async function leTai() {
  const b = S.bv;
  if (!b.le) b.le = leMoi();
  const l = b.le;
  try {
    const d = await api('bv/le/ds' + (l.q.trim() ? '?q=' + encodeURIComponent(l.q.trim()) : ''));
    if (S.bv !== b || b.le !== l) return;
    l.data = d; l.loi = '';
  } catch (e) {
    if (e.status === 401) return xuLy401(e);
    l.loi = e.status ? e.message : 'Không kết nối được hệ thống.';
  }
  if (b.tab === 'le' && S.ov === 'none' && !dangGoLe()) render();
}
// đang gõ trong ô của tab (ô PID tay, ô tìm): không vẽ lại giữa chừng (render giữ tiêu điểm theo id nhưng tránh nháy)
const dangGoLe = () => { const a = document.activeElement; return !!(a && a.id && /^le-(pid|tim)/.test(a.id) && a.value); };

let dangHoiLe = false;
setInterval(async () => {
  if (dangHoiLe || S.view !== 'main' || S.expired || S.vaiTro !== 'benh_vien' || !S.bv || S.bv.tab !== 'le') return;
  dangHoiLe = true;
  try { await leTai(); } finally { dangHoiLe = false; }
}, 3000);

function moTabLe(ma) {
  const b = S.bv;
  b.tab = 'le';
  if (!b.le) b.le = leMoi();
  if (ma) b.le.q = ma;
  render();
  leTai();
}

async function leLam(viec, ma, body = {}) {
  const l = S.bv.le;
  if (l.busy) return;
  l.busy = viec + ':' + ma; l.tb = null; render();
  try {
    const r = await api('bv/le/' + viec, { body: { ma, ...body } });
    if (viec === 'doi-chieu') l.doiChieu[ma] = r;
    else l.tb = { ok: true, text: { duyet: `Đã duyệt ${ma}: đang đưa vào OH.`, 'tu-choi': `Đã từ chối ${ma}.`, 'tra-pid': `Đang tra PID của ${ma} trên OH…`,
      'dua-vao-oh': `Đã đưa ${ma} vào hàng đợi RPA.`, 'xu-ly-tay': `Đã ghi PID cho ${ma}.`, 'chay-tiep': 'RPA khách lẻ chạy tiếp.' }[viec] || 'Đã xong.' };
  } catch (e) {
    if (e.status === 401) { l.busy = ''; return xuLy401(e); }
    l.tb = { ok: false, text: e.status ? e.message : 'Không kết nối được hệ thống.' };
  }
  l.busy = ''; render();
  leTai();
}

function oTraPid(k) {
  const t = k.xu_ly.tra_pid;
  if (k.rpa && k.rpa_viec === 'tra') return h('span', { class: 'le-pid dang' }, 'Đang tra trên OH…');
  if (!t) return h('span', { class: 'le-pid chua' }, 'Chưa tra');
  if (t.ket_qua === 'chua_co') return h('span', { class: 'le-pid ok' }, 'Chưa có hồ sơ');
  if (t.ket_qua === 'khop') return h('span', { class: 'le-pid ok' }, `Khớp 1 hồ sơ: PID ${t.pid}`);
  if (t.ket_qua === 'mo_ho') return h('span', { class: 'le-pid mo-ho', title: t.chi_tiet || '' }, `Mơ hồ${t.pids && t.pids.length ? ': ' + t.pids.join(', ') : ''}`);
  return h('span', { class: 'le-pid loi', title: t.chi_tiet || '' }, `Không tra được${t.ma_loi ? ' (' + t.ma_loi + ')' : ''}`);
}

function theKhachLe(k) {
  const l = S.bv.le, dc = l.doiChieu[k.ma], tt = k.trang_thai, xl = k.xu_ly || {};
  const ban = !!l.busy || !!k.rpa;
  const o = (nhan, gt, cls) => h('div', { class: cls || null }, h('dt', {}, nhan), h('dd', {}, gt || '—'));
  const goiChon = l.goi[k.ma] || k.goi_kham;
  const ds = (l.data && l.data.goi_kham_le) || [];
  const nut = [];
  if (tt === 'cho_duyet' || tt === 'loi') {
    nut.push(btn(dc ? 'Ẩn đối chiếu' : 'Đối chiếu', 'eye', 'sec sm', () => { if (dc) { delete l.doiChieu[k.ma]; render(); } else leLam('doi-chieu', k.ma); },
      { id: 'le-dc-' + k.ma, disabled: !!l.busy }));
    nut.push(btn('Tra PID', 'search', 'sec sm', () => leLam('tra-pid', k.ma), { id: 'le-tra-' + k.ma, disabled: ban }));
    nut.push(btn('Sửa', 'edit', 'sec sm', () => moSua(k.ma), { id: 'le-sua-' + k.ma, disabled: ban }));
    nut.push(btn('Từ chối', 'x', 'sec sm', () => { if (confirm(`Từ chối ${k.ma} – ${k.ho_ten}?`)) leLam('tu-choi', k.ma); }, { id: 'le-tc-' + k.ma, disabled: ban }));
  }
  if (tt === 'loi' || (tt === 'da_duyet' && !k.rpa)) {
    nut.push(btn(tt === 'loi' ? 'Đưa vào OH lại' : 'Đưa vào OH', 'send', 'sm', () => leLam('dua-vao-oh', k.ma), { id: 'le-oh-' + k.ma, disabled: ban }));
    nut.push(btn('Ghi PID tay', 'edit', 'sec sm', () => { l.moPid = l.moPid === k.ma ? '' : k.ma; render(); }, { id: 'le-pidtay-' + k.ma, disabled: ban }));
  }
  if (tt === 'da_vao_oh') {
    nut.push(k.tuoi != null && k.tuoi < 18 ? h('span', { class: 'le-ghi' }, 'Dưới 18 tuổi: in phiếu tay (chưa có mẫu riêng).')
      : btn(S.bv.inDang === k.ma ? 'Đang tạo…' : 'In phiếu', 'print', 'sec sm', () => bvIn(k.ma), { id: 'le-in-' + k.ma, disabled: !!S.bv.inDang }));
  }
  const duyet = tt === 'cho_duyet' ? h('div', { class: 'le-duyet' },
    h('label', { for: 'le-goi-' + k.ma }, 'Gói khám'),
    h('select', { id: 'le-goi-' + k.ma, class: 'in', onchange: (e) => { l.goi[k.ma] = e.target.value; } },
      ds.map((g) => h('option', { value: g.ma, selected: g.ma === goiChon }, g.ten))),
    h('label', { class: 'chk' }, h('input', { type: 'checkbox', id: 'le-thu-' + k.ma, checked: !!l.thu[k.ma], onchange: (e) => { l.thu[k.ma] = e.target.checked; } }),
      h('span', {}, 'Đã thu tiền')),
    btn(l.busy === 'duyet:' + k.ma ? 'Đang duyệt…' : 'Duyệt', 'check', '', () => leLam('duyet', k.ma, { goi_kham: l.goi[k.ma] || k.goi_kham, da_thu_tien: !!l.thu[k.ma] }),
      { id: 'le-duyet-' + k.ma, disabled: ban })) : null;
  const pidTay = l.moPid === k.ma ? h('form', { class: 'le-duyet', onsubmit: (e) => { e.preventDefault(); leLam('xu-ly-tay', k.ma, { pid: l.pid[k.ma] || '' }); } },
    h('label', { for: 'le-pid-' + k.ma }, 'PID trên OH (đã xử lý tay)'),
    h('input', { id: 'le-pid-' + k.ma, class: 'in', value: l.pid[k.ma] || '', autocomplete: 'off', oninput: (e) => { l.pid[k.ma] = e.target.value; } }),
    btn('Ghi PID', 'check', '', null, { type: 'submit', id: 'le-pid-luu-' + k.ma, disabled: ban })) : null;
  const tinhTrang = k.rpa ? (k.rpa === 'dang_chay' ? (k.rpa_viec === 'tra' ? 'RPA đang tra PID…' : 'RPA đang nhập OH…') : 'Đang chờ RPA')
    : LE_TT[tt] || tt;
  return h('article', { class: 'panel le-the ' + tt + (k.ma === (l.data && l.data.ma_tim) ? ' tim-thay' : ''), 'data-ma': k.ma, id: 'le-' + k.ma },
    h('div', { class: 'le-dau' },
      h('span', { class: 'mk' }, k.ma), h('strong', { class: 'ten' }, k.ho_ten),
      h('span', { class: 'le-tt ' + (k.rpa ? 'dang' : tt), id: 'le-tt-' + k.ma }, tinhTrang),
      h('span', { class: 'le-luc' }, `Gửi ${fmtTime(k.thoi_gian_gui)} ${fmtDate(k.thoi_gian_gui)}`)),
    h('dl', { class: 'le-tt-kv' },
      o('Giới tính', k.gioi_tinh), o('Ngày sinh', `${fmtDate(k.ngay_sinh)}${k.tuoi != null ? ` (${k.tuoi} tuổi)` : ''}`),
      o('Số CCCD', dc ? h('b', { id: 'le-cccd-' + k.ma }, dc.cccd) : k.cccd_che), o('Số điện thoại', dc ? h('b', {}, dc.so_dien_thoai) : k.sdt_che),
      o('Ngày cấp / nơi cấp', `${fmtDate(k.ngay_cap)} · ${k.noi_cap}`), o('Dân tộc', k.dan_toc),
      o('Đối tượng', k.doi_tuong), o('Nghề nghiệp', k.nghe_nghiep), o('Nơi làm việc / học tập', k.noi_lam_viec_hoc_tap),
      o('Gói khám', k.goi_ten), o('Thường trú', k.thuong_tru, 'rong'), o('Nơi ở hiện tại', k.noi_o, 'rong'),
      k.nguoi_giam_ho ? o('Người giám hộ', `${k.nguoi_giam_ho.ho_ten} (${k.nguoi_giam_ho.quan_he}) · ${dc ? dc.sdt_giam_ho : k.nguoi_giam_ho.sdt_che}`, 'rong') : null,
      o('Tra PID trên OH', oTraPid(k)),
      tt === 'da_vao_oh' ? o('PID', h('b', { id: 'le-pid-oh-' + k.ma }, xl.pid || '—')) : null,
      xl.duyet ? o('Duyệt', `${xl.duyet.tai_khoan} · ${fmtTime(xl.duyet.luc)} · ${xl.duyet.da_thu_tien ? 'đã thu tiền' : 'chưa thu tiền'}`) : null),
    (tt === 'loi' || xl.ket_qua_oh === 'can_dien') && (xl.ma_loi || k.ly_do) ? h('div', { class: 'note ' + (tt === 'loi' ? 'alert' : 'warn'), role: 'note' }, ic('alert', 20, 2),
      h('p', {}, xl.ma_loi ? h('strong', {}, xl.ma_loi + ': ') : null, k.ly_do || '')) : null,
    k.xu_ly.tra_pid && k.xu_ly.tra_pid.ket_qua === 'mo_ho' && k.xu_ly.tra_pid.chi_tiet ? h('p', { class: 'le-ghi' }, k.xu_ly.tra_pid.chi_tiet) : null,
    dc ? h('p', { class: 'le-ghi' }, 'Đang hiện đủ CCCD và số điện thoại để đối chiếu (đã ghi nhật ký).') : null,
    duyet, pidTay,
    nut.length ? h('div', { class: 'le-nut' }, nut) : null);
}

function leView() {
  const b = S.bv, l = b.le || (b.le = leMoi()), d = l.data;
  const hang = d && d.hang;
  const tim = h('form', { class: 'tim', role: 'search', novalidate: true, onsubmit: (e) => { e.preventDefault(); leTai(); } },
    h('div', { class: 'sbox' }, ic('search', 20, 2),
      h('input', { id: 'le-tim', class: 'in', type: 'search', value: l.q, placeholder: 'Mã KL hoặc họ tên', 'aria-label': 'Tìm khách lẻ', autocomplete: 'off',
        oninput: (e) => { l.q = e.target.value; if (!e.target.value) leTai(); } })));
  const banner = [];
  if (hang && hang.tam_dung) {
    banner.push(h('div', { class: 'note alert', role: 'alert', id: 'le-tam-dung' }, ic('alert', 20, 2),
      h('p', {}, h('strong', {}, 'RPA khách lẻ đang dừng: '), hang.tam_dung, '. Kiểm tra cửa sổ OH rồi bấm Chạy tiếp.'),
      btn('Chạy tiếp', 'refresh', 'sec sm', () => leLam('chay-tiep', ''), { id: 'le-chay-tiep', disabled: !!l.busy })));
  }
  if (hang && hang.dang) banner.push(h('div', { class: 'note', role: 'status', id: 'le-dang' }, ic('info', 20, 2),
    h('p', {}, `RPA đang ${hang.dang.loai === 'tra' ? 'tra PID' : 'nhập OH'} cho ${hang.dang.ma}` + (hang.cho.length ? ` · ${hang.cho.length} việc đang chờ` : '') + '. Không thao tác trên OH lúc này.')));
  if (l.tb) banner.push(h('div', { class: 'note ' + (l.tb.ok ? 'ok' : 'alert'), role: l.tb.ok ? 'status' : 'alert', id: 'le-tb' }, ic(l.tb.ok ? 'okc' : 'alert', 20, 2),
    h('p', {}, l.tb.text), h('button', { type: 'button', class: 'ico', 'aria-label': 'Đóng thông báo', onclick: () => { l.tb = null; render(); } }, ic('x', 20, 2))));
  if (l.loi) banner.push(h('div', { class: 'note alert', role: 'alert' }, ic('alert', 20, 2), h('p', {}, l.loi)));
  const khach = d ? d.khach : [];
  const than = !d ? h('p', { class: 'loading', role: 'status' }, 'Đang tải danh sách khách lẻ…')
    : !khach.length ? h('div', { class: 'empty' }, h('div', { class: 'circ' }, ic('inbox', 34, 2)),
      h('h2', {}, d.tim ? `Không có khách lẻ “${d.tim}”` : 'Chưa có khách lẻ chờ duyệt'), h('p', {}, 'Khách quét mã QR trên màn hình tại quầy để tự khai báo.'))
      : h('div', { class: 'le-ds' }, khach.map(theKhachLe));
  return [h('div', { class: 'le-thanh' }, tim, h('span', { class: 'le-ghi' }, 'Tự cập nhật mỗi 3 giây · CCCD, số điện thoại được che, bấm “Đối chiếu” để hiện đủ.')),
    ...banner, than];
}
