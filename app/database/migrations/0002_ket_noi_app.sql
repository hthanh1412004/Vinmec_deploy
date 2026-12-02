-- Các trường vận hành cần để giữ hợp đồng API hiện có, không tạo bản sao SQLite.
CREATE TABLE ksk.thiet_lap (
    khoa text PRIMARY KEY,
    du_lieu_ma_hoa bytea NOT NULL,
    khoa_id text NOT NULL
);
ALTER TABLE ksk.dang_ky
    ADD COLUMN nguoi_id text UNIQUE,
    ADD COLUMN chuoi_hash bytea UNIQUE CHECK (octet_length(chuoi_hash) = 32),
    ADD COLUMN moi_hoat_dong boolean NOT NULL DEFAULT true,
    ADD COLUMN trang_thai text,
    ADD COLUMN xu_ly_ma_hoa bytea,
    ADD COLUMN khoa_xu_ly_id text,
    ADD COLUMN bao_sai_luc timestamptz,
    ADD CONSTRAINT ck_xu_ly_khoa CHECK ((xu_ly_ma_hoa IS NULL) = (khoa_xu_ly_id IS NULL));
ALTER TABLE ksk.tai_khoan ADD COLUMN cap_nhat_luc timestamptz NOT NULL DEFAULT now();
ALTER TABLE ksk.oh_lan
    ADD COLUMN ten_lan text,
    ADD COLUMN ngay_dang_ky date,
    ADD COLUMN loai_khach text,
    ADD COLUMN so_nguoi integer,
    ADD COLUMN thong_bao_ma_hoa bytea,
    ADD COLUMN khoa_id text;
ALTER TABLE ksk.oh_dong ADD COLUMN nhom_loi text;
ALTER TABLE ksk.nhat_ky ADD COLUMN loai text NOT NULL DEFAULT 'khac';
ALTER TABLE ksk.nhat_ky ADD COLUMN du_lieu_ma_hoa bytea, ADD COLUMN khoa_id text;
CREATE INDEX ix_nhat_ky_loai ON ksk.nhat_ky (loai, id);
CREATE TABLE ksk.nhap_nguon (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sha256 text NOT NULL UNIQUE,
    tao_luc timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE ksk.nhap_cu (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nguon_id bigint NOT NULL REFERENCES ksk.nhap_nguon(id),
    bang text NOT NULL,
    dong integer NOT NULL,
    du_lieu_ma_hoa bytea NOT NULL,
    khoa_id text NOT NULL,
    UNIQUE(nguon_id,bang,dong)
);
