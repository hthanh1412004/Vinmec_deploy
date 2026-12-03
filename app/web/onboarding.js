/* Hướng dẫn theo ngữ cảnh. Chỉ đọc giao diện, không tự lưu hay gửi nghiệp vụ. */
'use strict';
(() => {
  const STORAGE = 'ksk_huong_dan_v1';
  const memory = new Set();
  const step = (target, title, text) => ({ target, title, text });
  const tours = {
    demo: ['Không gian demo', [
      step('[data-role="bac_si"]', 'Bắt đầu bằng vai trò bác sĩ', 'Bấm nút này để vào màn hình bệnh viện bằng tài khoản mẫu. Bạn không cần nhập tên hay mật khẩu.'),
      step('[data-role="cong_ty"]', 'Đổi vai để thử xác nhận gói', 'Vai trò công ty giúp thêm người khám, lấy mã mời và xác nhận gói. Bạn có thể quay lại đây để chuyển vai bất cứ lúc nào.'),
      step('#patient', 'Thử quy trình của người khám', 'Mở màn nhập mã, gõ DEMO0001 rồi tự điền phiếu trống. Mã khám thông thường vẫn sử dụng như trước.'),
      step('#samples-title', 'Có sẵn hồ sơ để thực hành', 'Hồ sơ đã xác nhận có thể tải phiếu ngay. Sao chép mã mẫu và dán vào ô tìm kiếm ở màn hình bác sĩ.')]],
    login: ['Đăng nhập', [
      step('#demo-login-doctor', 'Thử nhanh với vai trò bác sĩ', 'Bấm “Vào vai trò bác sĩ” để đăng nhập tài khoản demo. Đây là cách nhanh nhất để xem hồ sơ và tải thử phiếu khám.'),
      step('#demo-login-company', 'Thử vai trò công ty', 'Nút này mở tài khoản nhân sự demo để bạn thử thêm danh sách và xác nhận gói khám.'),
      step('#patient-entry', 'Tự khai như người khám', 'Mở màn nhập mã khám. Để dùng thử, nhập DEMO0001 rồi tự điền thông tin giả lập từ đầu.'),
      step('#tendn', 'Dùng tài khoản riêng khi cần', 'Nếu đã được cấp tài khoản, nhập tên đăng nhập và mật khẩu ở hai ô bên dưới rồi bấm “Đăng nhập”.')]],
    login_regular: ['Đăng nhập', [
      step('#tendn', 'Nhập tên tài khoản', 'Dùng tên đăng nhập do người quản trị cấp cho bạn.'),
      step('#matkhau', 'Nhập mật khẩu', 'Bạn có thể bấm biểu tượng con mắt để kiểm tra nội dung vừa nhập.'),
      step('button[type="submit"]', 'Mở màn hình làm việc', 'Bấm “Đăng nhập”. Hệ thống sẽ mở đúng phần dành cho vai trò của tài khoản.')]],
    doctor: ['Màn hình bác sĩ', [
      step('#bv-ngay', 'Chọn ngày có hồ sơ', 'Danh sách được xem theo ngày đăng ký. Nếu chưa thấy hồ sơ, hãy chọn đúng ngày người khám đã gửi bản khai.'),
      step('#bv-ma', 'Tìm đúng người khám', 'Nhập mã KS hoặc họ tên để lọc danh sách. Với mã hồ sơ, nhấn Enter để tìm cả ở ngày khác.'),
      step('[id^="bv-sua-"]', 'Mở hồ sơ để kiểm tra', 'Bấm tên người khám để xem và sửa thông tin. Khi mở phần này lần đầu, bạn sẽ được hướng dẫn cách lưu thay đổi.'),
      step('[id^="bv-in-"]:not(:disabled)', 'Tải phiếu khám', 'Bấm “In phiếu” ở hồ sơ đã được công ty xác nhận để tải file Word. Nút chưa bật nghĩa là hồ sơ chưa đủ điều kiện in.'),
      step('#bv-xuat', 'Tải danh sách Excel', 'Bấm “Tải Excel” để xuất các hồ sơ đã xác nhận của công ty đang chọn. Nếu trình duyệt hỏi, chọn thư mục lưu file.')]],
    company: ['Màn hình công ty', [
      step('#b-them', 'Thêm người vào đợt khám', 'Nhập hoặc dán danh sách nhân viên. Mỗi người sẽ có mã khám và đường dẫn khai báo riêng.'),
      step('#b-export', 'Lấy đường dẫn mời khai báo', 'File Excel có mã khám và đường dẫn riêng để gửi cho từng người. Bản demo chưa gửi tin Zalo thật.'),
      step('#timkiem', 'Theo dõi tình trạng đăng ký', 'Tìm theo họ tên hoặc mã; dùng nhóm “Chưa đăng ký”, “Đã đăng ký” và “Chờ xác nhận” để lọc nhanh.'),
      step('#b-xac-nhan', 'Xác nhận người khám và gói', 'Khi đã có bản khai, mở “Xác nhận danh sách” để chọn người tham gia và gói khám. Bệnh viện sẽ thấy kết quả sau khi lưu.')]],
    add_people: ['Thêm danh sách', [
      step('#g-0-0', 'Nhập hoặc dán dữ liệu', 'Bắt đầu ở dòng đầu tiên. Bạn có thể sao chép các cột từ Excel rồi dán vào bảng; kiểm tra họ tên, ngày sinh, giới tính và số điện thoại.'),
      step('#ds-zalo', 'Kiểm tra tùy chọn gửi lời mời', 'Ở bản demo, hãy để tùy chọn gửi Zalo tắt. Bạn có thể lấy đường dẫn của người khám qua file Excel sau khi lưu.'),
      step('#ds-luu', 'Lưu danh sách', 'Bấm nút này sau khi kiểm tra các dòng. Những ô chưa hợp lệ sẽ được đánh dấu để bạn sửa; hướng dẫn không tự thêm người.')]],
    confirmation: ['Xác nhận gói khám', [
      step('.goi-chung', 'Chọn gói khám chung', 'Chọn gói cơ bản hoặc tiêu chuẩn làm mặc định. Bạn vẫn có thể đổi gói riêng cho từng người trong bảng.'),
      step('.xn-bang', 'Kiểm tra danh sách được chọn', 'Người được tích sẽ được xác nhận. Bỏ tích đồng nghĩa loại người đó khỏi danh sách khám; hãy kiểm tra kỹ trước khi lưu.'),
      step('#xn-luu', 'Xác nhận để bệnh viện nhận hồ sơ', 'Bấm “Xác nhận” khi danh sách và gói đã đúng. Sau đó chuyển sang vai trò bác sĩ để kiểm tra hoặc tải phiếu.')]],
    record_edit: ['Xem và sửa hồ sơ', [
      step('#sua-ho_ten', 'Kiểm tra thông tin người khám', 'Đối chiếu họ tên, ngày sinh, giấy tờ và địa chỉ trong biểu mẫu. Chỉ sửa những thông tin cần điều chỉnh.'),
      step('#sua-luu', 'Lưu sau khi đã kiểm tra', 'Bấm “Lưu thay đổi” để cập nhật. Muốn giữ nguyên hồ sơ, dùng nút Hủy hoặc dấu đóng của cửa sổ; hướng dẫn không tự lưu.')]],
    record_detail: ['Chi tiết đăng ký', [
      step('.dlg .bd', 'Xem thông tin đăng ký', 'Đây là thông tin công ty được phép xem. Nội dung sức khỏe chi tiết thuộc phần làm việc của bệnh viện.'),
      step('#b-close', 'Quay lại danh sách', 'Đóng cửa sổ này để tiếp tục lọc, xác nhận gói hoặc xuất danh sách.')]],
    export: ['Xuất Excel', [
      step('.dlg .bd', 'Kiểm tra phạm vi xuất', 'Xem số dòng và bộ lọc đang áp dụng. File xuất sẽ phản ánh danh sách hiện tại, bao gồm mã và đường dẫn khai báo.'),
      step('#b-download', 'Tải file về máy', 'Bấm “Tải xuống” rồi mở file Excel để kiểm tra. Việc tải danh sách không tự gửi lời mời cho người khám.')]],
    walkin: ['Khách lẻ', [
      step('#le-tim', 'Tìm khách theo mã KL hoặc họ tên', 'Tab này dành cho khách tự khai qua quầy tiếp đón. Nếu chưa có ai đăng ký, danh sách sẽ trống.'),
      step('.le-ds, .le-main .empty', 'Kiểm tra trước khi duyệt', 'Với mỗi hồ sơ, đối chiếu thông tin, chọn gói và kiểm tra tình trạng thu tiền trước khi duyệt. RPA và in trực tiếp cần máy Windows tại viện.')]],
    password: ['Đổi mật khẩu', [
      step('#mk-moi', 'Chọn mật khẩu mới', 'Nhập mật khẩu tối thiểu 10 ký tự, khác mật khẩu cũ và không chứa tên đăng nhập.'),
      step('#mk-lai', 'Xác nhận lại mật khẩu', 'Nhập lại chính xác mật khẩu mới, rồi lưu để tiếp tục làm việc.')]],
    patient_code: ['Mở phiếu khai báo', [
      step('#ma-kham', 'Nhập mã khám như thông thường', 'Nhập mã công ty đã gửi. Nếu đang dùng thử, nhập DEMO0001 để mở một phiếu demo trống.'),
      step('#ma-tiep', 'Mở phiếu để tự khai', 'Bấm “Tiếp tục” sau khi nhập mã. Với mã demo, bạn tự điền toàn bộ thông tin và dùng dữ liệu giả lập.')]],
    patient_personal: ['Thông tin cá nhân', [
      step('main h1', 'Khai báo theo từng phần', 'Thanh tiến trình cho biết bạn đang ở đâu. Thông tin nhập được giữ trong bản nháp trên trình duyệt này.'),
      step('[data-k="ho_ten"]', 'Nhập thông tin cá nhân', 'Điền họ tên, giới tính, ngày sinh và số điện thoại. Khi dùng mã demo, hãy tự nhập thông tin giả lập.'),
      step('.foot .btn.grow', 'Đi tiếp khi thông tin đã đúng', 'Bấm “Tiếp tục”. Nếu có ô thiếu hoặc chưa đúng, hệ thống sẽ chỉ rõ vị trí cần sửa.')]],
    patient_identity: ['Giấy tờ và địa chỉ', [
      step('[data-k="cccd"]', 'Nhập thông tin giấy tờ', 'Nhập số CCCD, ngày cấp và chọn nơi cấp. Khi dùng thử, chỉ nhập thông tin giả lập.'),
      step('.foot .btn.grow', 'Chọn đủ địa chỉ rồi đi tiếp', 'Chọn tỉnh/thành phố và phường/xã của địa chỉ thường trú trước khi bấm “Tiếp tục”.')]],
    patient_extra: ['Thông tin bổ sung', [
      step('main h1', 'Bổ sung thông tin còn lại', 'Chọn dân tộc, nghề nghiệp và cho biết nơi ở hiện tại có giống địa chỉ thường trú không.'),
      step('.foot .btn.grow', 'Tiếp tục sang phần tiền sử', 'Nếu địa chỉ hiện tại khác thường trú, điền địa chỉ hiện tại trước khi tiếp tục.')]],
    patient_family: ['Tiền sử gia đình', [
      step('main h1', 'Chọn thông tin phù hợp', 'Chọn những bệnh có người trong gia đình mắc, hoặc chọn “không có ai mắc bệnh”. Hai lựa chọn này loại trừ nhau.'),
      step('.foot .btn.grow', 'Kiểm tra trước khi tiếp tục', 'Chỉ chọn câu trả lời phù hợp. Không chọn đồng thời “không có” và một bệnh cụ thể.')]],
    patient_history: ['Tiền sử bản thân', [
      step('main h1', 'Trả lời từng câu hỏi', 'Chọn Có hoặc Không cho tất cả các câu. Nếu chọn bệnh khác, ghi rõ ở ô được yêu cầu.'),
      step('.foot .btn.grow', 'Đi qua các nhóm câu hỏi', 'Bấm “Tiếp tục” để sang nhóm kế tiếp. Bạn có thể dùng “Quay lại” để kiểm tra câu trả lời.')]],
    patient_package: ['Chọn gói khám', [
      step('main h1', 'Xem và chọn gói phù hợp', 'Đọc mô tả từng gói trước khi chọn. Lễ tân sẽ xác nhận lại khi tiếp nhận hồ sơ.'),
      step('.foot .btn.grow', 'Tiếp tục khai báo', 'Sau khi chọn gói, đi tiếp để hoàn thành các phần còn lại.')]],
    patient_review: ['Xem lại bản khai', [
      step('main h1', 'Kiểm tra toàn bộ thông tin', 'Đọc lại từng phần. Dùng nút sửa ở phần tương ứng nếu muốn điều chỉnh trước khi gửi.'),
      step('.foot .btn.grow', 'Gửi sau khi đã xem lại', 'Bấm “Gửi thông tin” để mở phần xác nhận đồng ý. Hồ sơ chỉ được gửi khi bạn xác nhận ở bước tiếp theo.')]],
    consent: ['Xác nhận gửi thông tin', [
      step('input[data-k="dong_y"]', 'Đọc và xác nhận đồng ý', 'Chỉ tích ô đồng ý sau khi đã đọc nội dung. Hướng dẫn không tự tích ô này thay bạn.'),
      step('.dlg .acts .btn:last-child', 'Bạn quyết định gửi hồ sơ', 'Bấm “Đồng ý và gửi” để gửi bản khai, hoặc “Quay lại” nếu cần kiểm tra thêm.')]],
    patient_done: ['Hoàn tất khai báo', [
      step('.mavach', 'Giữ mã đăng ký của bạn', 'Mã vạch này dùng để bệnh viện tìm đúng hồ sơ. Bạn có thể lưu lại để dùng khi đến khám.'),
      step('.demo-return a, .foot .btn', 'Tiếp tục trải nghiệm', 'Trong bản demo, quay lại hướng dẫn để chuyển sang vai trò công ty xác nhận gói, rồi vai trò bác sĩ để xem hồ sơ.')]],
    patient_existing: ['Bản khai đã được gửi', [
      step('#dieu-chinh', 'Cần điều chỉnh bản khai?', 'Bấm “Điều chỉnh thông tin” để mở lại bản khai đã gửi và sửa những phần cần thiết.'),
      step('#hien-ma, #xem-ma', 'Xem lại mã đăng ký', 'Dùng “Xem mã đăng ký” để hiện mã vạch đã được cấp cho hồ sơ này.')]],
  };

  function context() {
    if (document.body.dataset.onboarding === 'demo') return document.querySelector('#sample-list[aria-busy="false"]') ? 'demo' : null;
    if (typeof S === 'undefined') return null;
    if (typeof S.view === 'string') {
      if (S.view === 'login') return S.demo ? 'login' : 'login_regular';
      if (S.view === 'doi_mk') return 'password';
      if (S.view !== 'main' || S.expired) return null;
      const overlays = { them: 'add_people', xacnhan: 'confirmation', 'bv-sua': 'record_edit', detail: 'record_detail', export: 'export' };
      if (S.ov && S.ov !== 'none') {
        if (S.ov === 'bv-sua' && !(S.bv && S.bv.sua && S.bv.sua.f)) return null;
        return overlays[S.ov] || null;
      }
      if (S.vaiTro === 'benh_vien') {
        if (S.bv && S.bv.tab === 'le') return S.bv.le && S.bv.le.data ? 'walkin' : null;
        return S.bv && S.bv.data ? 'doctor' : null;
      }
      return S.state === 'ok' ? 'company' : null;
    }
    if (!S.cfg || !document.querySelector('#app main')) return null;
    if (document.querySelector('input[data-k="dong_y"]')) return 'consent';
    if (document.querySelector('.dim')) return null;
    if (document.getElementById('ma-kham')) return 'patient_code';
    return ({ ca_nhan: 'patient_personal', giay_to: 'patient_identity', bo_sung: 'patient_extra', gia_dinh: 'patient_family',
      ban_than: 'patient_history', goi: 'patient_package', xem_lai: 'patient_review', hoan_tat: 'patient_done', da_dang_ky: 'patient_existing' })[S.screen] || null;
  }

  function seen(key) {
    if (memory.has(key)) return true;
    try { return JSON.parse(localStorage.getItem(STORAGE) || '{}')[key] === true; } catch { return false; }
  }
  function remember(key) {
    memory.add(key);
    try { const saved = JSON.parse(localStorage.getItem(STORAGE) || '{}'); saved[key] = true; localStorage.setItem(STORAGE, JSON.stringify(saved)); } catch { /* vẫn dùng bộ nhớ của lần mở hiện tại */ }
  }
  function element(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text) el.textContent = text;
    return el;
  }
  function button(text, className, action) {
    const el = element('button', className, text); el.type = 'button'; el.addEventListener('click', action); return el;
  }

  function mount() {
    if (document.getElementById('onboard-layer')) return;
    let active = null, previousFocus = null, target = null, timer = null;
    let locked = new Map();
    const launcher = button('ⓘ Hướng dẫn từng bước', 'onboard-launcher', () => start(context()));
    launcher.id = 'onboard-launcher'; launcher.hidden = true;
    const layer = element('div', 'onboard-layer'); layer.id = 'onboard-layer'; layer.hidden = true;
    const spotlight = element('div', 'onboard-spot'); spotlight.setAttribute('aria-hidden', 'true');
    const panel = element('section', 'onboard-panel');
    panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-modal', 'true');
    panel.setAttribute('aria-labelledby', 'onboard-title'); panel.setAttribute('aria-describedby', 'onboard-description'); panel.tabIndex = -1;
    const header = element('div', 'onboard-header');
    const label = element('p', 'onboard-label');
    const close = button('×', 'onboard-close', () => finish(true)); close.setAttribute('aria-label', 'Đóng hướng dẫn');
    header.append(label, close);
    const count = element('p', 'onboard-count'); count.setAttribute('role', 'status'); count.setAttribute('aria-live', 'polite');
    const title = element('h2'); title.id = 'onboard-title';
    const description = element('p', 'onboard-description'); description.id = 'onboard-description';
    const progress = element('div', 'onboard-progress'); progress.setAttribute('aria-hidden', 'true'); const fill = element('span'); progress.append(fill);
    const footer = element('div', 'onboard-footer');
    const skip = button('Bỏ qua', 'onboard-skip', () => finish(true));
    const actions = element('div', 'onboard-actions');
    const back = button('Quay lại', 'onboard-back', () => move(-1));
    const next = button('Tiếp →', 'onboard-next', () => move(1));
    actions.append(back, next); footer.append(skip, actions);
    panel.append(header, count, title, description, progress, footer);
    layer.append(spotlight, panel); document.body.append(launcher, layer);

    function positionLauncher() {
      const dialog = document.querySelector('.dlg');
      const login = document.querySelector('.login .card');
      const app = document.getElementById('app');
      const host = dialog || login || app || document.body;
      let bar = host.querySelector(':scope > .onboard-help-bar');
      if (!bar) {
        bar = element('div', 'onboard-help-bar');
        if (login && !dialog) login.append(bar);
        else {
          const heading = host.querySelector(':scope > .hd, :scope > .top');
          if (heading) heading.after(bar);
          else host.prepend(bar);
        }
      }
      if (launcher.parentNode !== bar) bar.append(launcher);
    }

    function finish(save) {
      if (!active) return;
      if (save) remember(active.key);
      const focusable = el => el && el.isConnected && el.matches('button, input, select, textarea, a[href], [tabindex]') && !el.matches(':disabled');
      const focus = focusable(target) ? target : focusable(previousFocus) ? previousFocus : launcher;
      active = null; layer.hidden = true; launcher.hidden = !context();
      for (const [el, inert] of locked) el.inert = inert;
      locked = new Map();
      positionLauncher();
      if (focus && focus.isConnected) { try { focus.focus({ preventScroll: true }); } catch { /* phần tử chỉ để đọc */ } }
    }

    function place(scroll = false) {
      if (!active) return;
      const current = tours[active.key][1][active.index];
      target = current.target ? [...document.querySelectorAll(current.target)].find(el => el.getClientRects().length) : null;
      if (target && scroll) target.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' });
      const width = window.innerWidth, height = window.innerHeight, gap = 16;
      const box = target ? target.getBoundingClientRect() : null;
      const visible = box && box.bottom > 0 && box.top < height && box.width > 0 && box.height > 0;
      layer.classList.toggle('onboard-centered', !visible);
      spotlight.hidden = !visible;
      panel.style.maxHeight = `${Math.max(140, height - 32)}px`;
      const panelWidth = Math.min(400, width - 32);
      panel.style.width = `${panelWidth}px`;
      const panelHeight = panel.getBoundingClientRect().height;
      let x = (width - panelWidth) / 2, y = (height - panelHeight) / 2;
      if (visible) {
        const left = Math.max(4, box.left - 5), top = Math.max(4, box.top - 5);
        const right = Math.min(width - 4, box.right + 5), bottom = Math.min(height - 4, box.bottom + 5);
        Object.assign(spotlight.style, { left: `${left}px`, top: `${top}px`, width: `${Math.max(1, right - left)}px`, height: `${Math.max(1, bottom - top)}px` });
        x = Math.max(gap, Math.min(width - panelWidth - gap, box.left));
        if (height - bottom - gap >= panelHeight + gap) y = bottom + gap;
        else if (top - gap >= panelHeight + gap) y = top - panelHeight - gap;
        else if (width - right >= panelWidth + gap * 2) { x = right + gap; y = Math.max(gap, Math.min(height - panelHeight - gap, top)); }
        else if (left >= panelWidth + gap * 2) { x = left - panelWidth - gap; y = Math.max(gap, Math.min(height - panelHeight - gap, top)); }
      }
      Object.assign(panel.style, { left: `${x}px`, top: `${Math.max(gap, Math.min(height - panelHeight - gap, y))}px` });
    }

    function show() {
      const [name, steps] = tours[active.key], current = steps[active.index];
      label.textContent = 'LÀM QUEN · ' + name;
      count.textContent = `Bước ${active.index + 1} / ${steps.length}`;
      title.textContent = current.title; description.textContent = current.text;
      fill.style.width = `${(active.index + 1) / steps.length * 100}%`;
      back.disabled = active.index === 0;
      next.textContent = active.index === steps.length - 1 ? 'Bắt đầu thao tác' : 'Tiếp →';
      place(true); next.focus({ preventScroll: true });
    }

    function start(key) {
      if (!key || !tours[key]) return;
      if (active) finish(false);
      previousFocus = document.activeElement;
      active = { key, index: 0 }; layer.hidden = false; launcher.hidden = true;
      for (const child of document.body.children) if (child !== layer) { locked.set(child, child.inert); child.inert = true; }
      show();
    }
    function move(direction) {
      if (!active) return;
      const index = active.index + direction, length = tours[active.key][1].length;
      if (index >= length) { finish(true); return; }
      if (index < 0) return;
      active.index = index; show();
    }

    function scan() {
      const key = context();
      if (active && key !== active.key) finish(false);
      if (active) {
        for (const child of document.body.children) if (child !== layer && !locked.has(child)) { locked.set(child, child.inert); child.inert = true; }
        place(); return;
      }
      launcher.hidden = !key;
      if (key) positionLauncher();
      if (key && !seen(key)) start(key);
    }
    const observer = new MutationObserver(records => {
      if (records.every(record => layer.contains(record.target) || record.target === launcher)) return;
      clearTimeout(timer); timer = setTimeout(scan, 180);
    });
    observer.observe(document.body, { childList: true, subtree: true });
    window.addEventListener('resize', () => { if (active) place(); else scan(); });
    document.addEventListener('scroll', () => { if (active) place(); }, true);
    document.addEventListener('keydown', event => {
      if (!active) return;
      if (['Escape', 'Tab', 'ArrowLeft', 'ArrowRight'].includes(event.key)) { event.preventDefault(); event.stopImmediatePropagation(); }
      if (event.key === 'Escape') finish(true);
      else if (event.key === 'ArrowLeft') move(-1);
      else if (event.key === 'ArrowRight') move(1);
      else if (event.key === 'Tab') {
        const buttons = [...panel.querySelectorAll('button:not(:disabled)')];
        const index = buttons.indexOf(document.activeElement);
        buttons[(index + (event.shiftKey ? -1 : 1) + buttons.length) % buttons.length].focus();
      }
    }, true);
    setTimeout(scan, 250);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount, { once: true });
  else mount();
})();
