'use strict';
(() => {
  const status = document.getElementById('status'), error = document.getElementById('error');
  const buttons = [...document.querySelectorAll('[data-role]')], patient = document.getElementById('patient');
  let ready = false, busy = false;
  function controls(disabled) {
    buttons.forEach(button => { button.disabled = disabled; });
    document.getElementById('refresh').disabled = disabled;
    patient.setAttribute('aria-disabled', String(disabled || !patient.hasAttribute('href')));
  }
  function fail(message) { document.getElementById('error-text').textContent = message; error.hidden = false; }
  async function request(url, options = {}) {
    const response = await fetch(url, { credentials: 'same-origin', ...options });
    let data;
    try { data = await response.json(); } catch { throw new Error('Máy chủ đang khởi động. Vui lòng chờ một chút rồi thử lại.'); }
    if (!response.ok) throw new Error(data.loi || 'Chưa kết nối được phiên demo. Vui lòng thử lại.');
    return data;
  }
  function samples(data) {
    const list = document.getElementById('sample-list');
    list.replaceChildren();
    for (const sample of data.samples) {
      const row = document.createElement('div'); row.className = 'sample';
      const name = document.createElement('span'); name.className = 'sample-name'; name.textContent = sample.name;
      const code = document.createElement('span'); code.className = 'sample-code'; code.textContent = sample.code || 'Chưa có mã';
      const state = document.createElement('span'); state.className = 'sample-status ' + (sample.confirmed ? 'ready' : 'pending');
      state.textContent = sample.confirmed ? 'Đã xác nhận gói khám' : sample.code ? 'Chờ công ty xác nhận' : 'Sẵn sàng tự khai thử';
      row.append(name, code, state);
      if (sample.code) {
        const copy = document.createElement('button'); copy.className = 'copy'; copy.type = 'button'; copy.textContent = 'Sao chép mã'; copy.setAttribute('aria-label', 'Sao chép mã ' + sample.code);
        copy.addEventListener('click', async () => {
          try { await navigator.clipboard.writeText(sample.code); copy.textContent = 'Đã sao chép'; status.textContent = 'Đã sao chép ' + sample.code + '. Dán mã vào ô tìm kiếm ở màn hình bác sĩ.'; }
          catch { status.textContent = 'Mã hồ sơ: ' + sample.code + '. Bạn có thể chọn và sao chép trực tiếp.'; }
        }); row.append(copy);
      }
      list.append(row);
    }
    if (!data.samples.length) { const empty = document.createElement('p'); empty.textContent = 'Chưa có hồ sơ mẫu. Bạn vẫn có thể vào vai trò công ty để thêm người khám.'; list.append(empty); }
    list.setAttribute('aria-busy', 'false');
    if (data.patient_url) patient.href = data.patient_url;
    else patient.removeAttribute('href');
    if (data.patient_code) document.getElementById('patient-code').textContent = data.patient_code;
  }
  async function load() {
    if (busy) return;
    busy = true; controls(true); error.hidden = true;
    status.textContent = 'Đang tải phiên demo… Lần mở đầu có thể mất khoảng một phút.';
    try {
      const data = await request('/api/demo/thong-tin');
      samples(data); ready = true;
      status.textContent = 'Đã sẵn sàng. Chọn vai trò bên dưới để bắt đầu.';
    } catch (e) { fail(e.message || 'Không kết nối được. Kiểm tra mạng rồi thử lại.'); status.textContent = ''; }
    finally { busy = false; controls(!ready); }
  }
  buttons.forEach(button => button.addEventListener('click', async () => {
    if (busy) return;
    busy = true; controls(true); error.hidden = true;
    status.textContent = 'Đang đăng nhập tài khoản demo…';
    try {
      await request('/api/demo/dang-nhap', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ vai_tro: button.dataset.role }) });
      status.textContent = 'Đã đăng nhập. Đang mở màn hình…';
      location.assign('/quan-ly');
    } catch (e) { fail(e.message || 'Đăng nhập chưa thành công. Vui lòng thử lại.'); status.textContent = ''; busy = false; controls(!ready); }
  }));
  document.getElementById('retry').addEventListener('click', load);
  document.getElementById('refresh').addEventListener('click', load);
  load();
})();
