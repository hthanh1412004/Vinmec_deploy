-- Schema mới, độc lập với SQLite. Migration chỉ tạo cấu trúc, không nhập dữ liệu.
-- Chạy trong transaction qua database/migrate.py. Không tự động rollback bằng DROP.
CREATE TABLE ksk.cong_ty (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ma text NOT NULL UNIQUE CHECK (btrim(ma) <> ''),
    ten text NOT NULL CHECK (btrim(ten) <> ''),
    hoat_dong boolean NOT NULL DEFAULT true,
    tao_luc timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ksk.tai_khoan (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ten_dang_nhap text NOT NULL CHECK (btrim(ten_dang_nhap) <> ''),
    vai_tro text NOT NULL CHECK (vai_tro IN ('cong_ty', 'benh_vien')),
    cong_ty_id bigint REFERENCES ksk.cong_ty(id),
    mat_khau_bam text NOT NULL CHECK (btrim(mat_khau_bam) <> ''),
    hoat_dong boolean NOT NULL DEFAULT true,
    tao_luc timestamptz NOT NULL DEFAULT now(),
    CHECK ((vai_tro = 'cong_ty' AND cong_ty_id IS NOT NULL)
        OR (vai_tro = 'benh_vien' AND cong_ty_id IS NULL))
);
CREATE UNIQUE INDEX uq_tai_khoan_ten ON ksk.tai_khoan (lower(ten_dang_nhap));
CREATE INDEX ix_tai_khoan_cong_ty ON ksk.tai_khoan (cong_ty_id);

CREATE TABLE ksk.dot_kham (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cong_ty_id bigint NOT NULL REFERENCES ksk.cong_ty(id),
    ma text NOT NULL CHECK (btrim(ma) <> ''),
    ten text NOT NULL CHECK (btrim(ten) <> ''),
    tu_ngay date,
    den_ngay date,
    tao_luc timestamptz NOT NULL DEFAULT now(),
    UNIQUE (cong_ty_id, ma),
    UNIQUE (id, cong_ty_id),
    CHECK (den_ngay IS NULL OR tu_ngay IS NULL OR den_ngay >= tu_ngay)
);

CREATE TABLE ksk.goi_kham (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ma text NOT NULL UNIQUE CHECK (btrim(ma) <> ''),
    ten text NOT NULL CHECK (btrim(ten) <> ''),
    mau_phieu text,
    hoat_dong boolean NOT NULL DEFAULT true
);

-- Mã công khai tách khỏi ID nội bộ; sequence an toàn khi nhiều yêu cầu đồng thời.
CREATE SEQUENCE ksk.so_dang_ky_doan;
CREATE SEQUENCE ksk.so_dang_ky_le;
CREATE TABLE ksk.dang_ky (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ma text NOT NULL UNIQUE CHECK (ma ~ '^(KS|KL)-[0-9]+$'),
    loai_khach text NOT NULL CHECK (loai_khach IN ('doan', 'le')),
    cong_ty_id bigint REFERENCES ksk.cong_ty(id),
    dot_kham_id bigint,
    -- Chỉ lưu HMAC-SHA256 của mã mời, khóa HMAC nằm ngoài DB.
    ma_kham_hash bytea UNIQUE CHECK (octet_length(ma_kham_hash) = 32),
    -- JSON đã mã hóa tại backend: thông tin từ danh sách công ty trước khi khách khai.
    thong_tin_moi_ma_hoa bytea,
    khoa_moi_id text,
    tao_boi bigint REFERENCES ksk.tai_khoan(id),
    tao_luc timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (dot_kham_id, cong_ty_id) REFERENCES ksk.dot_kham(id, cong_ty_id),
    CHECK ((loai_khach = 'doan' AND cong_ty_id IS NOT NULL
                AND dot_kham_id IS NOT NULL AND ma LIKE 'KS-%')
        OR (loai_khach = 'le' AND cong_ty_id IS NULL
                AND dot_kham_id IS NULL AND ma LIKE 'KL-%')),
    CHECK ((thong_tin_moi_ma_hoa IS NULL) = (khoa_moi_id IS NULL)),
    CHECK (thong_tin_moi_ma_hoa IS NULL OR octet_length(thong_tin_moi_ma_hoa) > 0),
    CHECK (khoa_moi_id IS NULL OR btrim(khoa_moi_id) <> '')
);
CREATE INDEX ix_dang_ky_cong_ty_ngay ON ksk.dang_ky (cong_ty_id, tao_luc, id);
CREATE INDEX ix_dang_ky_dot ON ksk.dang_ky (dot_kham_id, cong_ty_id);
CREATE INDEX ix_dang_ky_tao_boi ON ksk.dang_ky (tao_boi);

CREATE FUNCTION ksk.cap_ma_dang_ky() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE so bigint;
BEGIN
    IF NEW.ma IS NULL THEN
        IF NEW.loai_khach = 'doan' THEN
            so := nextval('ksk.so_dang_ky_doan');
            NEW.ma := 'KS-' || CASE WHEN so < 10000 THEN lpad(so::text, 4, '0') ELSE so::text END;
        ELSIF NEW.loai_khach = 'le' THEN
            so := nextval('ksk.so_dang_ky_le');
            NEW.ma := 'KL-' || CASE WHEN so < 10000 THEN lpad(so::text, 4, '0') ELSE so::text END;
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER cap_ma_dang_ky BEFORE INSERT ON ksk.dang_ky
FOR EACH ROW EXECUTE FUNCTION ksk.cap_ma_dang_ky();

-- Mỗi lần gửi/sửa là một phiên bản. Không ghi đè bản cũ.
CREATE TABLE ksk.ban_khai (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dang_ky_id bigint NOT NULL REFERENCES ksk.dang_ky(id),
    phien_ban integer NOT NULL CHECK (phien_ban > 0),
    du_lieu_ma_hoa bytea NOT NULL CHECK (octet_length(du_lieu_ma_hoa) > 0),
    khoa_id text NOT NULL CHECK (btrim(khoa_id) <> ''),
    schema_phien_ban integer NOT NULL DEFAULT 1 CHECK (schema_phien_ban > 0),
    dong_y boolean NOT NULL CHECK (dong_y),
    dong_y_luc timestamptz NOT NULL,
    noi_dung_dong_y_phien_ban text NOT NULL CHECK (btrim(noi_dung_dong_y_phien_ban) <> ''),
    nguon text NOT NULL CHECK (nguon IN ('khach', 'benh_vien', 'nhap_cu')),
    sua_boi bigint REFERENCES ksk.tai_khoan(id),
    gui_luc timestamptz NOT NULL DEFAULT now(),
    UNIQUE (dang_ky_id, phien_ban),
    UNIQUE (id, dang_ky_id)
);
CREATE INDEX ix_ban_khai_sua_boi ON ksk.ban_khai (sua_boi);
CREATE INDEX ix_ban_khai_gui_luc ON ksk.ban_khai (gui_luc, dang_ky_id);

-- Quyết định gắn với đúng phiên bản đã kiểm tra, không tự áp vào bản khách vừa sửa.
CREATE TABLE ksk.xac_nhan (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dang_ky_id bigint NOT NULL,
    ban_khai_id bigint NOT NULL,
    trang_thai text NOT NULL CHECK (trang_thai IN ('cho', 'xac_nhan', 'loai')),
    goi_kham_id bigint REFERENCES ksk.goi_kham(id),
    tai_khoan_id bigint NOT NULL REFERENCES ksk.tai_khoan(id),
    thoi_gian timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (ban_khai_id, dang_ky_id) REFERENCES ksk.ban_khai(id, dang_ky_id),
    CHECK ((trang_thai = 'xac_nhan' AND goi_kham_id IS NOT NULL)
        OR (trang_thai <> 'xac_nhan' AND goi_kham_id IS NULL))
);
CREATE INDEX ix_xac_nhan_ban ON ksk.xac_nhan (ban_khai_id, dang_ky_id, id DESC);
CREATE INDEX ix_xac_nhan_dang_ky ON ksk.xac_nhan (dang_ky_id, id DESC);
CREATE INDEX ix_xac_nhan_goi ON ksk.xac_nhan (goi_kham_id);
CREATE INDEX ix_xac_nhan_tai_khoan ON ksk.xac_nhan (tai_khoan_id);

CREATE TABLE ksk.duyet_khach_le (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dang_ky_id bigint NOT NULL,
    ban_khai_id bigint NOT NULL,
    trang_thai text NOT NULL CHECK (trang_thai IN ('cho_duyet', 'da_duyet', 'tu_choi')),
    goi_kham_id bigint REFERENCES ksk.goi_kham(id),
    da_thu_tien boolean NOT NULL DEFAULT false,
    tai_khoan_id bigint NOT NULL REFERENCES ksk.tai_khoan(id),
    thoi_gian timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (ban_khai_id, dang_ky_id) REFERENCES ksk.ban_khai(id, dang_ky_id),
    CHECK (trang_thai <> 'da_duyet' OR goi_kham_id IS NOT NULL)
);
CREATE INDEX ix_duyet_le_ban ON ksk.duyet_khach_le (ban_khai_id, dang_ky_id, id DESC);
CREATE INDEX ix_duyet_le_dang_ky ON ksk.duyet_khach_le (dang_ky_id, id DESC);
CREATE INDEX ix_duyet_le_goi ON ksk.duyet_khach_le (goi_kham_id);
CREATE INDEX ix_duyet_le_tai_khoan ON ksk.duyet_khach_le (tai_khoan_id);

-- Kiểm tra chủ thể của quyết định, kể cả khi backend truyền sai ID.
CREATE FUNCTION ksk.kiem_tra_nguoi_duyet() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE dk ksk.dang_ky; tk ksk.tai_khoan;
BEGIN
    SELECT * INTO STRICT dk FROM ksk.dang_ky WHERE id = NEW.dang_ky_id;
    SELECT * INTO STRICT tk FROM ksk.tai_khoan WHERE id = NEW.tai_khoan_id;
    IF NOT tk.hoat_dong THEN
        RAISE EXCEPTION 'Tài khoản đã ngừng hoạt động' USING ERRCODE = '23514';
    END IF;
    IF TG_TABLE_NAME = 'xac_nhan' THEN
        IF dk.loai_khach <> 'doan' OR tk.vai_tro <> 'cong_ty'
            OR tk.cong_ty_id IS DISTINCT FROM dk.cong_ty_id THEN
            RAISE EXCEPTION 'Xác nhận không đúng công ty/loại khách' USING ERRCODE = '23514';
        END IF;
    ELSIF dk.loai_khach <> 'le' OR tk.vai_tro <> 'benh_vien' THEN
        RAISE EXCEPTION 'Duyệt khách lẻ cần tài khoản bệnh viện' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER kiem_tra_xac_nhan BEFORE INSERT OR UPDATE ON ksk.xac_nhan
FOR EACH ROW EXECUTE FUNCTION ksk.kiem_tra_nguoi_duyet();
CREATE TRIGGER kiem_tra_duyet_le BEFORE INSERT OR UPDATE ON ksk.duyet_khach_le
FOR EACH ROW EXECUTE FUNCTION ksk.kiem_tra_nguoi_duyet();

CREATE TABLE ksk.oh_lan (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ma_lan text NOT NULL UNIQUE CHECK (btrim(ma_lan) <> ''),
    tai_khoan_id bigint NOT NULL REFERENCES ksk.tai_khoan(id),
    trang_thai text NOT NULL DEFAULT 'dang_noi'
        CHECK (trang_thai IN ('dang_noi', 'dang_chay', 'xong', 'loi', 'khong_noi_duoc', 'dung')),
    bat_dau timestamptz NOT NULL DEFAULT now(),
    ket_thuc timestamptz,
    CHECK (ket_thuc IS NULL OR ket_thuc >= bat_dau)
);
CREATE INDEX ix_oh_lan_tai_khoan ON ksk.oh_lan (tai_khoan_id);
CREATE TABLE ksk.oh_dong (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lan_id bigint NOT NULL REFERENCES ksk.oh_lan(id),
    dang_ky_id bigint NOT NULL,
    ban_khai_id bigint NOT NULL,
    dong integer NOT NULL CHECK (dong > 0),
    ket_qua text NOT NULL DEFAULT 'cho'
        CHECK (ket_qua IN ('cho', 'dang', 'tao', 'cap_nhat', 'khong_doi', 'can_dien', 'loi', 'dung')),
    pid text CHECK (pid IS NULL OR btrim(pid) <> ''),
    ma_loi text,
    -- Snapshot đã gửi + lý do lỗi (có thể chứa thông tin cá nhân), mã hóa tại backend.
    du_lieu_ma_hoa bytea NOT NULL CHECK (octet_length(du_lieu_ma_hoa) > 0),
    khoa_id text NOT NULL CHECK (btrim(khoa_id) <> ''),
    cap_nhat_luc timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (ban_khai_id, dang_ky_id) REFERENCES ksk.ban_khai(id, dang_ky_id),
    UNIQUE (lan_id, dong),
    UNIQUE (lan_id, dang_ky_id),
    CHECK (ket_qua NOT IN ('tao', 'cap_nhat', 'khong_doi') OR pid IS NOT NULL)
);
CREATE INDEX ix_oh_dong_dang_ky ON ksk.oh_dong (dang_ky_id, id DESC);
CREATE INDEX ix_oh_dong_ban ON ksk.oh_dong (ban_khai_id, dang_ky_id);
CREATE INDEX ix_oh_dong_pid ON ksk.oh_dong (pid) WHERE pid IS NOT NULL;
CREATE TABLE ksk.oh_thay_doi (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    oh_dong_id bigint NOT NULL REFERENCES ksk.oh_dong(id),
    hanh_dong text NOT NULL CHECK (btrim(hanh_dong) <> ''),
    du_lieu_ma_hoa bytea NOT NULL CHECK (octet_length(du_lieu_ma_hoa) > 0),
    khoa_id text NOT NULL CHECK (btrim(khoa_id) <> ''),
    thoi_gian timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_oh_thay_doi_dong ON ksk.oh_thay_doi (oh_dong_id, id);

CREATE TABLE ksk.thong_bao (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dang_ky_id bigint NOT NULL REFERENCES ksk.dang_ky(id),
    kenh text NOT NULL CHECK (kenh IN ('zalo', 'sms')),
    mo_phong boolean NOT NULL DEFAULT true,
    trang_thai text NOT NULL CHECK (trang_thai IN ('cho', 'da_gui', 'loi')),
    du_lieu_ma_hoa bytea NOT NULL CHECK (octet_length(du_lieu_ma_hoa) > 0),
    khoa_id text NOT NULL CHECK (btrim(khoa_id) <> ''),
    tao_luc timestamptz NOT NULL DEFAULT now(),
    gui_luc timestamptz,
    CHECK (trang_thai <> 'da_gui' OR gui_luc IS NOT NULL)
);
CREATE INDEX ix_thong_bao_dang_ky ON ksk.thong_bao (dang_ky_id, id DESC);

CREATE TABLE ksk.kiosk_su_kien (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dang_ky_id bigint NOT NULL REFERENCES ksk.dang_ky(id),
    loai text NOT NULL CHECK (loai IN ('in', 'bao_sai')),
    ma_thiet_bi text NOT NULL CHECK (btrim(ma_thiet_bi) <> ''),
    thoi_gian timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_kiosk_dang_ky ON ksk.kiosk_su_kien (dang_ky_id, thoi_gian DESC);
CREATE TABLE ksk.nhat_ky (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dang_ky_id bigint REFERENCES ksk.dang_ky(id),
    tai_khoan_id bigint REFERENCES ksk.tai_khoan(id),
    hanh_dong text NOT NULL CHECK (btrim(hanh_dong) <> ''),
    thoi_gian timestamptz NOT NULL DEFAULT now(),
    -- Chỉ metadata không nhạy cảm; backend không được ghi họ tên/CCCD/tiền sử vào đây.
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(metadata) = 'object')
);
CREATE INDEX ix_nhat_ky_dang_ky ON ksk.nhat_ky (dang_ky_id, thoi_gian DESC);
CREATE INDEX ix_nhat_ky_tai_khoan ON ksk.nhat_ky (tai_khoan_id, thoi_gian DESC);

CREATE VIEW ksk.ban_khai_moi_nhat AS
SELECT DISTINCT ON (dang_ky_id) * FROM ksk.ban_khai
ORDER BY dang_ky_id, phien_ban DESC;

-- Không tự suy luận trạng thái xác nhận/duyệt hay PID của bản mới từ bản cũ.
COMMENT ON TABLE ksk.ban_khai IS 'Snapshot JSON mã hóa tại backend; chỉ INSERT, lưu từng phiên bản.';
COMMENT ON TABLE ksk.dang_ky IS 'Một lượt khám; không phải hồ sơ người bệnh dùng chung nhiều đợt.';
COMMENT ON COLUMN ksk.oh_dong.pid IS 'PID ngoài OH, không UNIQUE: một người có thể khám nhiều lần.';
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA ksk FROM PUBLIC;
