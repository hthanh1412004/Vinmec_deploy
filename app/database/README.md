# Cơ sở dữ liệu PostgreSQL cho app khám sức khỏe

Đã nối backend hiện có với schema PostgreSQL qua `postgres.py`. Khi có `DATABASE_URL`, các luồng tài khoản, danh sách công ty, khai khách đoàn/lẻ, xác nhận, nhật ký và RPA dùng PostgreSQL; đường ghi SQLite bị chặn để tránh ghi nhầm hai DB. Khi không có biến này, prototype vẫn dùng SQLite để tương thích bản cũ. Các lệnh dưới đây chạy từ thư mục chứa `server.py` (`prototype_app/` trong repo gốc, `app/` trong gói repo mới).

## Mô hình dữ liệu

```mermaid
erDiagram
    cong_ty ||--o{ dot_kham : co
    cong_ty ||--o{ tai_khoan : quan_ly
    dot_kham o|--o{ dang_ky : gom
    dang_ky ||--o{ ban_khai : phien_ban
    ban_khai ||--o{ xac_nhan : khach_doan
    ban_khai ||--o{ duyet_khach_le : khach_le
    goi_kham ||--o{ xac_nhan : chon
    goi_kham o|--o{ duyet_khach_le : chon
    oh_lan ||--o{ oh_dong : xu_ly
    ban_khai ||--o{ oh_dong : snapshot
    oh_dong ||--o{ oh_thay_doi : lich_su
    dang_ky ||--o{ thong_bao : moi_khai
    dang_ky ||--o{ kiosk_su_kien : in_bao_sai
    dang_ky o|--o{ nhat_ky : truy_vet
```

| Bảng | Dữ liệu và quy tắc chính |
| --- | --- |
| `cong_ty`, `dot_kham` | Mã công ty duy nhất; mã đợt duy nhất trong một công ty |
| `tai_khoan` | Tên đăng nhập duy nhất không phân biệt hoa thường; tài khoản công ty thuộc đúng một công ty; bệnh viện không gắn công ty |
| `goi_kham` | Danh mục gói và mã mẫu phiếu; chưa nạp gói/giá giả lập thành danh mục chính thức |
| `dang_ky` | Một lượt khám, khách đoàn thuộc một công ty và đợt; khách lẻ không gắn công ty/đợt |
| `ban_khai` | Snapshot đầy đủ sau mỗi lần gửi/sửa, số phiên bản, sự đồng ý và phiên bản nội dung đồng ý |
| `xac_nhan` | Lịch sử xác nhận/loại của công ty, gắn đúng phiên bản bản khai; xác nhận bắt buộc có gói |
| `duyet_khach_le` | Lịch sử duyệt của bệnh viện, gói và cờ đã thu tiền; chưa mô hình hóa hóa đơn vì nghiệp vụ chưa chốt |
| `oh_lan`, `oh_dong`, `oh_thay_doi` | Lượt chạy, bản khai nguồn, kết quả/PID và snapshot thay đổi trước/sau đã mã hóa |
| `thong_bao` | Lần gửi tin và kết quả; có cờ mô phỏng, không có tích hợp Zalo/SMS thật |
| `kiosk_su_kien`, `nhat_ky` | In/báo sai, nhật ký thao tác; không tự xóa lịch sử theo đăng ký |
| `thiet_lap` | Thiết lập vận hành mã hóa, gồm khóa tạo mã khám và mẫu kiểm tra khóa |
| `nhap_nguon`, `nhap_cu` | Dấu nhận diện và bản đối chiếu mã hóa của mọi dòng SQLite cũ, chỉ role owner truy cập |

Các ID nội bộ là `bigint`; thời điểm là `timestamptz`. DB lưu thời điểm có múi giờ, backend hiển thị theo `Asia/Ho_Chi_Minh`. Không lưu tuổi cố định: tính từ ngày sinh và ngày khám sau khi giải mã.

Mã `KS-0001`/`KL-0001` cấp bằng hai sequence độc lập, cho phép có khoảng trống khi transaction thất bại. Mã công khai không phải bằng chứng xác thực. Không dùng `COUNT(*) + 1` để cấp mã. PID không UNIQUE vì cùng người có thể khám nhiều lần; chưa tạo bảng người bệnh tổng vì quy tắc nhận diện OH thật chưa được xác nhận.

## Khởi tạo trên PostgreSQL

Mục tiêu tương thích PostgreSQL 17 trở lên, không cần extension. Cần một PostgreSQL server riêng và Python có Psycopg 3. Không có mật khẩu mặc định hay dữ liệu người bệnh trong bộ khởi tạo.

1. DBA tạo DB trống `ksk`, role owner để migrate và role `ksk_app` để backend kết nối. Role app không phải owner, superuser, hoặc thành viên role owner. Ví dụ thực hiện tương tác bằng tài khoản quản trị:

   ```sql
   CREATE ROLE ksk_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
   CREATE ROLE ksk_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
   CREATE DATABASE ksk OWNER ksk_owner ENCODING 'UTF8';
   ```

   Trong `psql`, dùng `\password ksk_owner` và `\password ksk_app` để đặt mật khẩu tương tác. Lưu bí mật bằng kho bí mật hoặc file mật khẩu libpq ngoài repo; Windows dùng `%APPDATA%\postgresql\pgpass.conf`. Không đưa DSN có mật khẩu vào Git hay shell history. [Hướng dẫn libpq](https://www.postgresql.org/docs/17/libpq-pgpass.html).

2. Cài driver, đặt kết nối owner và áp dụng migration:

   ```powershell
   python -m pip install -r database/requirements.txt
   $env:DATABASE_URL = 'postgresql://ksk_owner@127.0.0.1:5432/ksk'
   python database/migrate.py --status
   python database/migrate.py
   python database/migrate.py --status
   ```

   Khi kết nối server từ xa, dùng TLS với `sslmode=verify-full` và CA được tin cậy. DB chỉ mở cho backend và máy quản trị được phép. Các trình duyệt và máy RPA gọi API, không kết nối DB trực tiếp.

3. Cấp quyền bằng kết nối owner, nhập mật khẩu khi `psql` yêu cầu:

   ```powershell
   psql -X -h 127.0.0.1 -U ksk_owner -d ksk -v ON_ERROR_STOP=1 -v app_role=ksk_app -f database/grant_app.sql
   ```

   Script cấp quyền trên các bảng hiện có; chạy lại sau migration thêm bảng. App được đọc/thêm/cập nhật nghiệp vụ nhưng không được DELETE; các bảng lịch sử chỉ được đọc/thêm, không sửa. App không được đọc/sửa bảng quản lý migration. Không dùng kết nối owner để chạy backend.

   Có thể thay việc tạo role/cấp quyền thủ công bằng `python database/provision.py` với `DATABASE_URL` của owner, `KSK_APP_DB_ROLE` và `KSK_APP_DB_PASSWORD` từ kho bí mật. Công cụ từ chối role quản trị hoặc role đang kế thừa quyền khác; không in mật khẩu.

   Đặt khóa dữ liệu 32 byte base64 vào `KSK_KHOA_DU_LIEU`, mã tham chiếu vào `KSK_KHOA_ID`. Nếu khởi tạo DB mới, nhập danh mục từ file cấu hình đã kiểm tra bằng `python database/manage.py seed-config`, tạo tài khoản bằng `tools/tao_tai_khoan.py`, rồi đổi `DATABASE_URL` sang role app và chạy `python database/manage.py check`. Nếu chuyển dữ liệu cũ, thực hiện phần chuyển SQLite trước khi mở app.

4. Kiểm tra trên **DB thử nghiệm riêng**, bằng owner:

   ```powershell
   psql -X -h 127.0.0.1 -U ksk_owner -d ksk_test -v ON_ERROR_STOP=1 -f database/tests/constraints.sql
   ```

   Migrate `ksk_test` trước bằng `DATABASE_URL` tương ứng. Fixture được rollback, nhưng sequence vẫn tăng, vì vậy không chạy kiểm thử này trên DB thật.

   Kiểm tra điều phối migration bằng Python (không cần server):

   ```powershell
   python -m unittest discover -s database/tests -p 'test_*.py' -v
   ```

   Bộ này dùng connection double để kiểm tra checksum, chạy lại, trạng thái chỉ đọc, thứ tự phiên bản và file bị thiếu/trùng. Nó không xác minh driver hoặc transaction trên PostgreSQL server.

## Migration và khôi phục

`migrate.py` dùng transaction và advisory lock để tránh hai tiến trình migrate đồng thời. Checksum SHA-256 lưu trong `ksk.schema_migrations`; chuẩn hóa CRLF/LF trước khi tính để không lệch giữa Windows/Linux. Chạy lại bỏ qua migration đã áp dụng. `--status` chỉ đọc, không tạo schema. Thiếu file đã chạy, sửa nội dung file đã chạy hoặc chèn phiên bản cũ sẽ bị chặn.

Migration đầu tiên chỉ tạo schema mới, không sửa SQLite. Không có lệnh `down` xóa hàng loạt dữ liệu. Đây là migration tiến một chiều: nếu lỗi khi đang chạy thì toàn bộ transaction rollback; nếu đã commit, tạo migration sửa tiếp hoặc khôi phục vào DB riêng từ bản sao lưu. Không sửa file migration đã được áp dụng.

Trước khi chuyển dữ liệu thật: sao lưu SQLite và khóa mã hóa; sau khi chuyển cần sao lưu PostgreSQL, khóa và tập tin phiếu bằng cơ chế riêng, rồi thử khôi phục. DB backup không chứa khóa giải mã của ứng dụng.

## Dữ liệu nhạy cảm và quyền truy cập

- Các cột `*_ma_hoa` chứa JSON đã mã hóa AES-GCM tại backend, bao gồm họ tên, ngày sinh, giấy tờ, liên hệ, địa chỉ, tiền sử, người giám hộ và snapshot RPA. `khoa_id` chỉ là mã tham chiếu khóa, không phải khóa giải mã. DB kiểm tra có dữ liệu, không xác minh ciphertext hợp lệ.
- Envelope dùng mã hóa `mh1` AES-GCM sẵn có: nonce ngẫu nhiên 12 byte, AAD theo loại dữ liệu và mã bản khai/mã mời. Khóa từ môi trường, không tự sinh khóa thay thế khi chạy PostgreSQL. `KSK_KHOA_ID` phải khớp khóa của dữ liệu; công cụ xoay khóa chưa triển khai, phải giữ bản sao lưu khóa hiện hành.
- `ma_kham_hash` và `chuoi_hash` dùng HMAC-SHA256 với khóa con dẫn xuất theo ngữ cảnh từ khóa dữ liệu. Mã/link mời nằm trong snapshot mã hóa để API công ty tiếp tục hiển thị/gửi được; chuyển SQLite giữ nguyên mã/link. API vẫn dùng giới hạn tra cứu của prototype.
- Mật khẩu giữ thuật toán PBKDF2-SHA256 hiện có; cột `mat_khau_bam` lưu JSON chứa salt, số vòng và hash, không chứa mật khẩu. CLI tạo tài khoản và công cụ chuyển nhận dạng này.
- Role app dùng chung cho backend. **Schema này chưa bật RLS theo công ty**; backend bắt buộc lọc công ty theo phiên đăng nhập và giới hạn dữ liệu trả về. Trigger xác nhận chặn tài khoản công ty khác nhưng không thay thế kiểm tra quyền đọc API.
- Nội dung đầy đủ của nhật ký đã được mã hóa; `nhat_ky.metadata` để trống khi ghi mới. Tên đăng nhập, mã lượt và PID vẫn là metadata vận hành. Không tạo chỉ mục tìm họ tên/CCCD trên ciphertext; tìm tên hiện tại giải mã/lọc trong backend, cần tối ưu trước khi tăng quy mô.

## Quy tắc backend hiện tại

1. `manage.py seed-config` nạp công ty, đợt và gói từ cấu hình người vận hành chỉ định; migration không tự seed danh mục. Cấu hình mẫu còn gói giả lập, phải được khoa duyệt trước khi dùng thật.
2. Thêm người từ danh sách công ty vào `dang_ky`, lưu snapshot mời đã mã hóa. Khách lẻ tạo đăng ký loại `le`.
3. Khi gửi/sửa: khóa dòng `dang_ky` bằng `SELECT ... FOR UPDATE`, lấy phiên bản tiếp theo và INSERT `ban_khai` trong cùng transaction. Mỗi bản chứa snapshot đầy đủ và sự đồng ý; việc sửa tại bệnh viện phải bảo toàn căn cứ đồng ý, không tự giả lập sự đồng ý mới.
4. Đọc bản hiện tại từ `ban_khai_moi_nhat`; quyết định xác nhận, duyệt và kết quả OH phải khớp `ban_khai_id`. Bản khai mới không kế thừa xác nhận của bản cũ; thay đổi trạng thái xử lý khách lẻ không tạo phiên bản lâm sàng mới. Cần khoa duyệt quy tắc xác nhận lại trước khi áp dụng chính thức.
5. Một lượt RPA tạo `oh_lan` và các `oh_dong`, lưu đúng snapshot đã gửi; cập nhật kết quả/PID sau khi đọc lại OH. Không giữ transaction DB mở trong lúc điều khiển OH. `oh_thay_doi` gắn từng dòng/lượt, không gộp theo tên file. Hàng đợi, lease và cơ chế chạy lại RPA chưa nằm trong bộ DB này.
6. Mã KS được cấp khi thêm lời mời, vì vậy số thứ tự có thể có khoảng trống hoặc không theo thứ tự gửi. Mã KL được cấp khi khách lẻ gửi. Read-modify-write dùng advisory lock chung giữa các tiến trình và transaction; đây là phương án đơn giản cho quy mô thử nghiệm, chưa phải thiết kế ghi song song tải lớn.

## Chuyển SQLite cũ

Sao lưu nguồn, khóa và JSON tài khoản trước. Công cụ mở SQLite ở chế độ chỉ đọc, không chuyển/xóa file gốc. Cần DB đích chưa có dữ liệu nghiệp vụ. Dùng kết nối **owner** để nhập; role app không có quyền đọc/ghi kho đối chiếu.

```powershell
python database/manage.py import-sqlite --source D:\du-lieu\ksk.db
python database/manage.py import-sqlite --source D:\du-lieu\ksk.db --accounts D:\du-lieu\tai_khoan.json --apply
```

Lệnh đầu chỉ kiểm tra/đếm dòng, không ghi PostgreSQL. Khóa nguồn lấy từ `KSK_KHOA_NGUON` (32 byte base64), hoặc file `khoa_du_lieu.bin` cạnh SQLite nếu máy/tài khoản Windows mở được; nếu không có thì dùng `KSK_KHOA_DU_LIEU`. Khóa đích luôn lấy từ `KSK_KHOA_DU_LIEU`, nên có thể chuyển sang máy khác và mã hóa lại bằng khóa đích. Không đưa đường dẫn dữ liệu thật vào tài liệu trong repo.

Toàn bộ lượt nhập nằm trong một transaction: giữ mã KS/KL, link mời, bản khai hiện tại, xác nhận, nhật ký và các dòng RPA gắn đủ mã/lượt. Sequence được điều chỉnh sau khi nhập mã cũ. Thiếu căn cứ đồng ý, thời gian, tài khoản người duyệt hoặc PID của dòng RPA thành công thì hủy lượt nhập để xác minh, không tự điền dữ liệu thiếu. Công cụ không thể tái tạo phiên bản bản khai đã bị SQLite ghi đè trước đây.

Mọi dòng nguồn đều có bản đối chiếu mã hóa trong `nhap_cu`, bao gồm thiết lập và các dòng RPA rời chưa ánh xạ được. Kết quả nhập in số dòng đã ánh xạ và số dòng chỉ lưu đối chiếu. Những dòng chỉ lưu đối chiếu chưa xuất hiện trong màn hình nhật ký mới. Khi cần đối chiếu, dùng owner:

```powershell
python database/manage.py export-archive --source-id 1 --output D:\doi-chieu\nguon.json
```

File xuất chứa dữ liệu cá nhân và có thể chứa giá trị nguồn đã mã hóa; phải giữ cả khóa nguồn để kiểm tra các giá trị đó. Lệnh không ghi đè file đã có. Sau nhập, so số lượng, kiểm tra giải mã, kiểm tra mã khám/PID và thử sao lưu/khôi phục trước khi mở app. Không nhập lại cùng nguồn; không tự gộp vào DB đã có dữ liệu nghiệp vụ.

## Kết quả kiểm tra khi xây dựng

Schema và `tests/constraints.sql` đã chạy trên PostgreSQL nhúng **PGlite 0.6.1 (PostgreSQL 19.0)** bằng dữ liệu giả. Đã kiểm tra cấp mã, giữ phiên bản cũ, bản mới không kế thừa xác nhận, khóa ngoại giữa công ty/đợt, chống trùng, đồng ý sử dụng thông tin, người duyệt, PID và chặn xóa dữ liệu đang được tham chiếu. Đã kiểm tra quyền role app: được thêm lịch sử, không sửa lịch sử/xóa nhật ký/đọc bảng migration.

**19/19 kiểm thử đạt**, chạy lại ngay trong gói repo mới: 7 kiểm thử điều phối migration và 12 kiểm thử tích hợp trên PostgreSQL 19 thật với role app ít quyền, gồm migration chạy lại, tài khoản, HTTP API, adapter ASGI qua Uvicorn, khai/khai lại, duyệt khách lẻ, RPA, gửi đồng thời, sai khóa, rollback, cấp quyền role, nhập SQLite không sửa nguồn, xuất Excel và điền phiếu Word. Bộ hồi quy SQLite cũ cũng đạt 14 kiểm thử; nhóm tra PID desktop được bỏ qua vì thiếu `win32api`.

Để chạy toàn bộ kiểm thử, cài các thư viện web/xuất phiếu: `deploy/requirements.txt` ở repo gốc, hoặc `requirements.txt` ở gốc repo mới. Chỉ `database/requirements.txt` đủ cho migration nhưng chưa đủ cho kiểm thử xuất Excel/Word/Uvicorn.

Chưa kiểm thử PostgreSQL 17, TLS, Docker/Compose, tải production hoặc sao lưu/khôi phục. PGlite chỉ dùng xác minh SQL ban đầu, không nằm trong kiến trúc triển khai. Phiên và hàng đợi RPA còn trong bộ nhớ; chỉ chạy một worker cho mỗi web/server desktop.
