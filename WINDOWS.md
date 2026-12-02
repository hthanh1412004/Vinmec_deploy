# Thành phần chạy tại bệnh viện trên Windows

Giữ nguyên bố trí `app/` để các đường dẫn RPA và mẫu phiếu hoạt động. Chạy từ gốc repo mới:

```powershell
python -m pip install -r requirements-windows.txt
```

Đặt `DATABASE_URL` của role app, `KSK_KHOA_DU_LIEU`, `KSK_KHOA_ID`, `KSK_PUBLIC_URL` và tùy chọn `KSK_DATA_DIR` trong môi trường của tiến trình. Không commit bí mật. Khóa phải trùng với khóa đã dùng mã hóa PostgreSQL. Nếu DB ở máy khác, dùng đường kết nối được IT cho phép, mạng riêng/VPN và TLS xác minh chứng chỉ.

```powershell
cd app
python database/manage.py check
python server.py --dien-thoai
```

Cổng HTTP mặc định chỉ ở `127.0.0.1:8000`, trang bệnh viện `/quan-ly`. Điện thoại/kiosk dùng đường dẫn HTTPS được in khi chạy; dùng chứng chỉ do IT cấp để tránh cảnh báo tự ký. Khi cần chứng chỉ riêng, xem `python server.py --help`.

Máy này cần Microsoft Word để xuất PDF trang phiếu và máy in đã cấu hình. RPA cần phiên desktop đang mở và một phần mềm OH tương thích với bộ điều khiển. Mã điều khiển đi kèm hiện viết riêng cho OHDemo, **chưa được xác nhận với OH thật**. Repo mới không kèm OHDemo; không tự chạy RPA trên OH thật khi chưa chỉnh bộ điều khiển và kiểm thử.

Kiosk mở bằng `app/tools/mo_kiosk.cmd`; máy khác dùng đường dẫn ghép đôi từ server. Mẫu Word nằm ở `app/In_Phieu/Mau/`, phải được khoa duyệt trước khi in thật. Các file Excel/phiếu xuất ra có thể chứa dữ liệu cá nhân; lưu trong thư mục được phân quyền, không đưa vào Git.

Máy Windows đang chạy server có thể dùng cùng PostgreSQL với web khi được cấp quyền và kết nối mạng phù hợp. Hai tiến trình không chia sẻ phiên, mã ghép hoặc hàng đợi trong bộ nhớ. Bấm RPA tại trang bệnh viện trên chính máy Windows; bản cloud chưa gửi tác vụ desktop từ xa. Đây là máy chạy server cục bộ, chưa phải Windows agent nhận việc qua API.
