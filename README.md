# Vinmec — khai báo khám sức khỏe

Thư mục này là mã nguồn để tạo repo mới: copy **toàn bộ nội dung**, gồm cả file bắt đầu bằng dấu chấm, rồi `git init` trong repo đích. Không có `.git`, dữ liệu cá nhân, tài khoản đang dùng, khóa mã hóa, ảnh/video demo hoặc bản OH mô phỏng trong gói.

## Deploy Render

Cấu hình demo có sẵn trong `render.yaml`: web Docker + PostgreSQL Free, tự khởi tạo DB và tài khoản bệnh viện. Xem [hướng dẫn Render](RENDER.md).

## Cấu trúc

```text
app/
  server.py, asgi.py         API và web hiện tại
  web/                      giao diện và font
  database/                 repository PostgreSQL, migration, CLI, kiểm thử
  data/cau_hinh.json         cấu hình mẫu, đã tắt mật khẩu rỗng và Zalo mô phỏng
  tools/                    quản lý tài khoản, xuất nhật ký, điền phiếu và RPA
  In_Phieu/                 mã điền phiếu và mẫu Word
  RPA/                      bộ điều khiển desktop, không kèm OH_Demo
  mapping địa chỉ/           dữ liệu danh mục địa chỉ và giấy phép
Dockerfile, compose.yaml     web + PostgreSQL cho một máy chủ
.env.example                danh sách biến môi trường, không chứa bí mật
requirements*.txt           thư viện web và thư viện Windows
```

DB đã nối vào các luồng đang có: tài khoản, danh sách công ty, bản khai khách đoàn/lẻ, xác nhận gói, nhật ký, thông báo mô phỏng nội bộ và kết quả RPA. Chi tiết schema, chuyển SQLite, bảo vệ khóa và kiểm thử ở [app/database/README.md](app/database/README.md).

## Khởi tạo bằng Docker Compose

1. Copy `.env.example` thành `.env`. Điền mật khẩu owner, mật khẩu role app riêng (ít nhất 16 ký tự), khóa mã hóa và tên miền HTTPS. Hai URL trỏ tới DB `ksk`, host `db`; `DATABASE_URL` dùng role `ksk_app`, `MIGRATION_DATABASE_URL` dùng `ksk_owner`. Mật khẩu trong URL phải URL-encode đúng.
2. Khóa dữ liệu là 32 byte ngẫu nhiên dạng base64, lấy từ kho bí mật hoặc sinh **một lần** trong môi trường quản trị. Sao lưu khóa riêng với DB; mất khóa không thể đọc lại dữ liệu. Không đưa khóa vào repo. Nếu chuyển SQLite, chuẩn bị khóa nguồn riêng và đọc hướng dẫn trước bước nhập.
3. Chạy từ thư mục gốc repo mới:

   ```powershell
   docker compose up -d db
   docker compose run --rm migrate
   docker compose run --rm migrate python database/provision.py
   docker compose run --rm migrate python database/manage.py seed-config
   docker compose run --rm migrate python tools/tao_tai_khoan.py tao --benh-vien --ten benhvien.admin
   docker compose run --rm migrate python tools/tao_tai_khoan.py tao --cong-ty VINFAST --ten quanly.vinfast
   docker compose up -d --build web
   ```

   Hai lệnh tạo tài khoản hỏi mật khẩu tương tác, không có tài khoản mặc định. Mã công ty trong ví dụ phải tồn tại trong cấu hình đã được xác nhận. `seed-config` nhập đúng danh mục trong file, vì vậy hãy sửa và duyệt file trước khi dùng thật. Các gói khách lẻ hiện còn mang tên/giá giả lập để nhận biết; chưa phải danh mục chính thức.

4. Đặt reverse proxy HTTPS trước `127.0.0.1:8000`, giữ nguyên Host và cấu hình `FORWARDED_ALLOW_IPS` bằng đúng IP của proxy mà Uvicorn nhìn thấy. Mặc định chỉ tin localhost. Không mở cổng DB ra Internet. Với nền tảng cung cấp PostgreSQL sẵn, có thể dùng Dockerfile riêng và bỏ service DB; chạy migration bằng kết nối owner trước khi khởi động web.

Web chạy **một worker/một instance** vì phiên đăng nhập, giới hạn tần suất và hàng đợi desktop còn ở bộ nhớ. Khởi động lại sẽ đăng xuất người dùng; dữ liệu PostgreSQL vẫn giữ. Thay mật khẩu trong `.env` không tự đổi mật khẩu role của DB volume đã tồn tại; cần thực hiện đổi mật khẩu DB và cập nhật các URL tương ứng.

## Phạm vi bản web

Uvicorn nhận HTTP; adapter ASGI gọi lại nghiệp vụ hiện có. Trang khai báo khách đoàn, quản lý công ty, bệnh viện và tải Excel hoạt động qua PostgreSQL. `/healthz` kiểm tra kết nối DB. Không dùng `http.server` làm HTTP server cho bản Docker.

Luồng khách lẻ tại quầy, quét điện thoại, kiosk và RPA/in bằng Word tiếp tục chạy bằng `server.py --dien-thoai` trên Windows tại viện. Bản cloud chưa có giao thức giao việc cho Windows từ xa; không thể bấm từ cloud để điều khiển OH tại viện. [Hướng dẫn Windows](WINDOWS.md).

Zalo/SMS thật chưa tích hợp. Gói này tắt chế độ gửi Zalo giả lập, nên nút gửi sẽ báo chưa cấu hình thay vì báo đã gửi. Cần xác minh bộ điều khiển với OH thật; bộ điều khiển hiện tại viết theo OHDemo. Không kèm phần mềm mô phỏng trong repo mới.

## Kiểm tra trước khi đưa vào sử dụng

Kiểm thử hồi quy bản nháp phía trình duyệt (Node.js, không cần thư viện ngoài): `node tests/patient-draft.test.cjs`. Bộ này kiểm tra giữ nháp khi mở lại, giữ mã sau gửi, tách mã truy cập giữa các tab và xử lý khi trình duyệt chặn lưu.

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s app/database/tests -p 'test_migrate.py' -v
```

Kiểm thử tích hợp cần PostgreSQL thử nghiệm và `TEST_DATABASE_URL` của tài khoản có quyền tạo DB/role. Bộ test tạo và xóa DB/role ngẫu nhiên riêng, chỉ dùng dữ liệu giả:

```powershell
python -m unittest discover -s app/database/tests -p 'test_postgres.py' -v
```

Đã chạy kiểm thử DB, API và chuyển SQLite trên PostgreSQL 19 tại môi trường phát triển; chưa chạy Docker build/Compose, TLS hoặc thử tải production. Trước khi mở dữ liệu thật, kiểm tra phân quyền công ty, danh mục/mẫu phiếu đã duyệt, sao lưu và khôi phục cả DB lẫn khóa.
