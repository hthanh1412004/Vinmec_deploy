# Deploy bản demo lên Render

[Deploy Blueprint](https://render.com/deploy?repo=https://github.com/hthanh1412004/Vinmec_deploy)

Đăng nhập Render, mở liên kết trên, chọn repo/nhánh `main`, kiểm tra hai tài nguyên `vinmec-web` và `vinmec-db`, rồi deploy. Blueprint dùng gói **Free** ở Singapore cho cả hai tài nguyên. Nếu tài khoản đã có dịch vụ cùng tên, kiểm tra kỹ trước khi áp dụng; Render có thể liên kết tài nguyên hiện có theo tên.

`render_start.py` chạy migration, tạo/cấp quyền role `ksk_app`, kiểm tra khóa, seed danh mục khi DB mới và tạo tài khoản bệnh viện nếu chưa tồn tại. Sau đó Uvicorn chạy bằng kết nối role app, một worker. Migration được chạy lúc start vì gói Free không có pre-deploy command. Owner URL và mật khẩu bootstrap được gỡ khỏi môi trường tiến trình web trước khi chạy Uvicorn; cấu hình gốc vẫn nằm trong Render Environment.

Render tự sinh các bí mật qua `generateValue`. Không ghi chúng vào Git hoặc log. Sau khi deploy:

## Giao diện tự demo cho bác sĩ

Lần đầu vào từng phần, ứng dụng tự mở hướng dẫn tương tác: làm nổi bật nút/ô liên quan, giải thích theo bước và có Tiếp, Quay lại, Bỏ qua. Nút “Hướng dẫn từng bước” mở lại hướng dẫn của màn hình hoặc cửa sổ đang dùng. Trạng thái đã xem được nhớ trên trình duyệt, tách riêng cho đăng nhập, bác sĩ, công ty, các cửa sổ nghiệp vụ và từng phần của phiếu khai báo. Hướng dẫn không tự lưu hay gửi dữ liệu.

Blueprint bật `KSK_DEMO_MODE=1`. URL gốc hiển thị trang đăng nhập như `/quan-ly`, có nút đăng nhập nhanh và liên kết hướng dẫn. Trang `/demo` có hướng dẫn, nút vào vai trò bác sĩ (`bacsi.demo`), công ty (`nhansu.demo`) và lối vào màn nhập mã khám `/khai-bao`. Hai tài khoản này dùng phiên đăng nhập thông thường nhưng không yêu cầu nhập mật khẩu trên bản demo; không công khai mật khẩu của tài khoản quản trị. Các link mời `/?m=...` tiếp tục mở phiếu khai báo.

Người test nhập mã **DEMO0001** như mã khám bình thường để mở phiếu trống và tự điền toàn bộ thông tin giả lập. Mỗi lần nhập mã tạo lời mời riêng, không tải hồ sơ người thử trước và không tự gửi bản khai. Mã khám thông thường vẫn tra cứu theo luồng hiện có; mã demo chỉ hoạt động khi bật `KSK_DEMO_MODE=1`. Đã bỏ cơ chế điền sẵn phiếu qua `?demo=1`.

Tải lại trang trong cùng tab sẽ tìm lại lượt đang khai và cho người dùng chọn tiếp tục bản nháp; trang hoàn tất cũng giữ được mã đăng ký khi tải lại. Mã truy cập chỉ được giữ trong sessionStorage của tab, tách khỏi các tab khác. Dùng “Nhập mã khác / bắt đầu lượt mới” để trở lại màn nhập mã và mở phiếu demo mới.

Zalo chưa kết nối được hiển thị là chưa kết nối, không tự chọn gửi tin khi thêm danh sách. Có thể tải Excel để lấy mã và đường dẫn mời riêng.

Lần đầu bật demo, hệ thống thêm ba người khám giả thuộc VINFAST: một bản khai đã xác nhận gói cơ bản để tải phiếu, một bản khai chờ xác nhận và một lời mời để tự khai thử. Khởi động lại giữ nguyên những thao tác đã thực hiện, không xóa dữ liệu hay đặt lại hồ sơ. Đây là không gian dùng chung, không nhập thông tin người bệnh thật. Khi chuyển sang dùng thật, đặt `KSK_DEMO_MODE=0` và dùng DB mới: các API đăng nhập nhanh đóng mặc định khi không có cờ bật demo.

## Tài khoản quản trị và vận hành

1. Mở URL của `vinmec-web`; `/healthz` phải trả `{"status":"ok"}`.
2. Trong Render → `vinmec-web` → Environment, lấy `KSK_ADMIN_PASSWORD` để đăng nhập `/quan-ly` bằng tên `benhvien.admin`. Đổi mật khẩu trong ứng dụng; restart không đặt lại mật khẩu tài khoản đã tồn tại.
3. Sao lưu riêng `KSK_KHOA_DU_LIEU`, `KSK_KHOA_ID` và bí mật DB. Không sinh lại khóa khi DB đã có dữ liệu. Mất khóa sẽ không giải mã được dữ liệu.
4. Tài khoản công ty demo là `quanly.demo`, thuộc `VINFAST`; mật khẩu nằm ở `KSK_COMPANY_PASSWORD` trong Environment. Đăng nhập tài khoản này để thêm danh sách khám, lấy mã mời và thử khai báo khách đoàn. Restart không đặt lại mật khẩu đã đổi. Để tạo thêm tài khoản công ty, chạy `python tools/tao_tai_khoan.py` trong môi trường có `DATABASE_URL` của role app và cùng khóa mã hóa. Gói Free không có SSH/shell; có thể dùng máy quản trị với kết nối DB ngoài được cho phép, hoặc nâng gói để dùng Render Shell.

URL công khai tự lấy từ `RENDER_EXTERNAL_URL`. Nếu dùng tên miền riêng, đặt `KSK_PUBLIC_URL` đúng URL HTTPS của tên miền đó; app chỉ chấp nhận Host đã cấu hình. Health check không bị ràng buộc Host.

Múi giờ container là `Asia/Ho_Chi_Minh`. Mặc định vẫn chỉ tin proxy localhost; kiểm tra địa chỉ proxy Render và đặt `FORWARDED_ALLOW_IPS` phù hợp nếu cần nhận IP khách chính xác. Khi chưa cấu hình, giới hạn tần suất có thể gộp nhiều khách theo IP proxy. Không đặt `*` trên cổng có thể truy cập trực tiếp từ nguồn không tin cậy.

DB chỉ cho kết nối nội bộ Render (`ipAllowList: []`). Web chạy 1 instance/1 worker; phiên mất khi restart. Chọn tải Excel/Word về máy: file lưu trong container sẽ mất khi restart/redeploy. Không có persistent disk trong Blueprint này.

Đây là cấu hình demo: web Free ngủ sau 15 phút không có truy cập; PostgreSQL Free hết hạn sau 30 ngày, không có backup tự động. Danh mục mẫu có gói/giá giả lập. Không dùng cấu hình này để lưu dữ liệu bệnh nhân thật. RPA OH, in trực tiếp bằng Word, kiosk và luồng QR khách lẻ vẫn cần server Windows tại viện.

Tài liệu chính thức: [Blueprint](https://render.com/docs/blueprint-spec), [biến môi trường](https://render.com/docs/environment-variables), [giới hạn Free](https://render.com/docs/free).
