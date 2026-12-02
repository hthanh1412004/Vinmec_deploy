-- Chỉ chạy trên DB thử nghiệm đã migrate. Mọi fixture đều rollback.
-- psql -X -v ON_ERROR_STOP=1 -f database/tests/constraints.sql
BEGIN;
DO $$
DECLARE
    c1 bigint; c2 bigint; d1 bigint; t1 bigint; t2 bigint; bv bigint;
    g bigint; dk bigint; le bigint; b1 bigint; b2 bigint; bl bigint;
    lan bigint; dong_id bigint; ma_doan text; ma_le text;
BEGIN
    INSERT INTO ksk.cong_ty (ma, ten) VALUES ('TEST-DB-A', 'Công ty kiểm thử A') RETURNING id INTO c1;
    INSERT INTO ksk.cong_ty (ma, ten) VALUES ('TEST-DB-B', 'Công ty kiểm thử B') RETURNING id INTO c2;
    INSERT INTO ksk.dot_kham (cong_ty_id, ma, ten) VALUES (c1, 'TEST', 'Đợt kiểm thử') RETURNING id INTO d1;
    INSERT INTO ksk.tai_khoan (ten_dang_nhap, vai_tro, cong_ty_id, mat_khau_bam)
        VALUES ('test.db.a', 'cong_ty', c1, 'hash-gia-lap-khong-dang-nhap') RETURNING id INTO t1;
    INSERT INTO ksk.tai_khoan (ten_dang_nhap, vai_tro, cong_ty_id, mat_khau_bam)
        VALUES ('test.db.b', 'cong_ty', c2, 'hash-gia-lap-khong-dang-nhap') RETURNING id INTO t2;
    INSERT INTO ksk.tai_khoan (ten_dang_nhap, vai_tro, mat_khau_bam)
        VALUES ('test.db.bv', 'benh_vien', 'hash-gia-lap-khong-dang-nhap') RETURNING id INTO bv;
    INSERT INTO ksk.goi_kham (ma, ten) VALUES ('TEST-DB', 'Gói kiểm thử') RETURNING id INTO g;
    INSERT INTO ksk.dang_ky (loai_khach, cong_ty_id, dot_kham_id)
        VALUES ('doan', c1, d1) RETURNING id, ma INTO dk, ma_doan;
    INSERT INTO ksk.dang_ky (loai_khach) VALUES ('le') RETURNING id, ma INTO le, ma_le;
    IF ma_doan NOT LIKE 'KS-%' OR ma_le NOT LIKE 'KL-%' THEN
        RAISE EXCEPTION 'Cấp mã đăng ký sai';
    END IF;
    -- Byte giả để kiểm tra ràng buộc, không phải ciphertext dùng thật.
    INSERT INTO ksk.ban_khai (dang_ky_id, phien_ban, du_lieu_ma_hoa, khoa_id,
        dong_y, dong_y_luc, noi_dung_dong_y_phien_ban, nguon)
        VALUES (dk, 1, decode('aa', 'hex'), 'test', true, now(), 'test-v1', 'khach') RETURNING id INTO b1;
    INSERT INTO ksk.ban_khai (dang_ky_id, phien_ban, du_lieu_ma_hoa, khoa_id,
        dong_y, dong_y_luc, noi_dung_dong_y_phien_ban, nguon)
        VALUES (dk, 2, decode('bb', 'hex'), 'test', true, now(), 'test-v1', 'khach') RETURNING id INTO b2;
    INSERT INTO ksk.ban_khai (dang_ky_id, phien_ban, du_lieu_ma_hoa, khoa_id,
        dong_y, dong_y_luc, noi_dung_dong_y_phien_ban, nguon)
        VALUES (le, 1, decode('cc', 'hex'), 'test', true, now(), 'test-v1', 'khach') RETURNING id INTO bl;
    IF (SELECT id FROM ksk.ban_khai_moi_nhat WHERE dang_ky_id = dk) <> b2 THEN
        RAISE EXCEPTION 'Không lấy đúng phiên bản mới nhất';
    END IF;
    INSERT INTO ksk.xac_nhan (dang_ky_id, ban_khai_id, trang_thai, goi_kham_id, tai_khoan_id)
        VALUES (dk, b1, 'xac_nhan', g, t1);
    IF EXISTS (SELECT 1 FROM ksk.xac_nhan WHERE ban_khai_id = b2) THEN
        RAISE EXCEPTION 'Xác nhận cũ bị áp sang bản mới';
    END IF;
    INSERT INTO ksk.duyet_khach_le (dang_ky_id, ban_khai_id, trang_thai, goi_kham_id, tai_khoan_id)
        VALUES (le, bl, 'da_duyet', g, bv);
    BEGIN
        INSERT INTO ksk.dang_ky (loai_khach, cong_ty_id, dot_kham_id) VALUES ('doan', c2, d1);
        RAISE EXCEPTION 'Không chặn đợt khám khác công ty';
    EXCEPTION WHEN foreign_key_violation THEN NULL; END;
    BEGIN
        INSERT INTO ksk.dang_ky (loai_khach, cong_ty_id) VALUES ('le', c1);
        RAISE EXCEPTION 'Không chặn khách lẻ gắn công ty';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        INSERT INTO ksk.dang_ky (loai_khach, khoa_moi_id) VALUES ('le', 'test');
        RAISE EXCEPTION 'Không chặn khóa mã hóa thiếu ciphertext';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        INSERT INTO ksk.dang_ky (loai_khach, ma) VALUES ('le', ma_le);
        RAISE EXCEPTION 'Không chặn trùng mã';
    EXCEPTION WHEN unique_violation THEN NULL; END;
    BEGIN
        INSERT INTO ksk.tai_khoan (ten_dang_nhap, vai_tro, mat_khau_bam)
            VALUES ('TEST.DB.BV', 'benh_vien', 'hash-gia-lap');
        RAISE EXCEPTION 'Không chặn tên đăng nhập trùng khác hoa thường';
    EXCEPTION WHEN unique_violation THEN NULL; END;
    BEGIN
        INSERT INTO ksk.ban_khai (dang_ky_id, phien_ban, du_lieu_ma_hoa, khoa_id,
            dong_y, dong_y_luc, noi_dung_dong_y_phien_ban, nguon)
            VALUES (dk, 2, decode('aa', 'hex'), 'test', true, now(), 'test-v1', 'khach');
        RAISE EXCEPTION 'Không chặn trùng phiên bản';
    EXCEPTION WHEN unique_violation THEN NULL; END;
    BEGIN
        INSERT INTO ksk.ban_khai (dang_ky_id, phien_ban, du_lieu_ma_hoa, khoa_id,
            dong_y, dong_y_luc, noi_dung_dong_y_phien_ban, nguon)
            VALUES (dk, 3, decode('aa', 'hex'), 'test', false, now(), 'test-v1', 'khach');
        RAISE EXCEPTION 'Không chặn bản khai chưa đồng ý';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        INSERT INTO ksk.xac_nhan (dang_ky_id, ban_khai_id, trang_thai, goi_kham_id, tai_khoan_id)
            VALUES (dk, bl, 'xac_nhan', g, t1);
        RAISE EXCEPTION 'Không chặn bản khai thuộc đăng ký khác';
    EXCEPTION WHEN foreign_key_violation THEN NULL; END;
    BEGIN
        INSERT INTO ksk.xac_nhan (dang_ky_id, ban_khai_id, trang_thai, tai_khoan_id)
            VALUES (dk, b1, 'xac_nhan', t1);
        RAISE EXCEPTION 'Không chặn xác nhận thiếu gói';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        INSERT INTO ksk.xac_nhan (dang_ky_id, ban_khai_id, trang_thai, goi_kham_id, tai_khoan_id)
            VALUES (dk, b1, 'xac_nhan', g, t2);
        RAISE EXCEPTION 'Không chặn người duyệt công ty khác';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        INSERT INTO ksk.duyet_khach_le (dang_ky_id, ban_khai_id, trang_thai, goi_kham_id, tai_khoan_id)
            VALUES (dk, b1, 'da_duyet', g, bv);
        RAISE EXCEPTION 'Không chặn duyệt khách đoàn như khách lẻ';
    EXCEPTION WHEN check_violation THEN NULL; END;
    INSERT INTO ksk.oh_lan (ma_lan, tai_khoan_id) VALUES ('TEST-DB-RUN', bv) RETURNING id INTO lan;
    INSERT INTO ksk.oh_dong (lan_id, dang_ky_id, ban_khai_id, dong, ket_qua, pid, du_lieu_ma_hoa, khoa_id)
        VALUES (lan, dk, b1, 1, 'tao', 'TEST-PID', decode('aa', 'hex'), 'test') RETURNING id INTO dong_id;
    -- PID ngoài OH được phép xuất hiện ở nhiều đăng ký/lượt khám.
    INSERT INTO ksk.oh_dong (lan_id, dang_ky_id, ban_khai_id, dong, ket_qua, pid, du_lieu_ma_hoa, khoa_id)
        VALUES (lan, le, bl, 2, 'khong_doi', 'TEST-PID', decode('bb', 'hex'), 'test');
    INSERT INTO ksk.oh_thay_doi (oh_dong_id, hanh_dong, du_lieu_ma_hoa, khoa_id)
        VALUES (dong_id, 'tao', decode('aa', 'hex'), 'test');
    BEGIN
        UPDATE ksk.oh_dong SET pid = NULL WHERE id = dong_id;
        RAISE EXCEPTION 'Không chặn thành công thiếu PID';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        DELETE FROM ksk.dang_ky WHERE id = dk;
        RAISE EXCEPTION 'Không chặn xóa đăng ký đang có lịch sử';
    EXCEPTION WHEN foreign_key_violation THEN NULL; END;
    RAISE NOTICE 'ĐẠT: cấp mã, phiên bản, xác nhận, phân công ty, khách lẻ, RPA và khóa ngoại';
END;
$$;
ROLLBACK;
