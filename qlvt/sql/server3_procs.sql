-- Server3 (reference + stock): stored procedures and functions
-- NOTE: Adjust table/column names if your actual schema differs.

BEGIN;

-- Increase stock: sp_vattu_increase(mavt, qty)
CREATE OR REPLACE FUNCTION sp_vattu_increase(p_mavt text, p_qty numeric)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  UPDATE "VatTu"
  SET "SoLuongTon" = COALESCE("SoLuongTon", 0) + COALESCE(p_qty, 0)
  WHERE "MAVT" = p_mavt;
END;
$$;

-- Decrease stock atomically and validate: sp_vattu_decrease_atomic(mavt, qty)
CREATE OR REPLACE FUNCTION sp_vattu_decrease_atomic(p_mavt text, p_qty numeric)
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
  v_current numeric;
BEGIN
  -- lock the row
  SELECT COALESCE("SoLuongTon", 0) INTO v_current
  FROM "VatTu"
  WHERE "MAVT" = p_mavt
  FOR UPDATE;

  IF v_current IS NULL THEN
    RAISE EXCEPTION 'Vật tư % không tồn tại', p_mavt;
  END IF;

  IF COALESCE(p_qty,0) > v_current THEN
    RAISE EXCEPTION 'MAVT %: số lượng xuất (%) vượt tồn kho hiện tại (%)', p_mavt, p_qty, v_current;
  END IF;

  UPDATE "VatTu"
  SET "SoLuongTon" = v_current - COALESCE(p_qty, 0)
  WHERE "MAVT" = p_mavt;
END;
$$;

-- Danh sách NV theo chi nhánh (lọc TRANGTHAIXOA=False)
CREATE OR REPLACE FUNCTION sp_nv_by_branch(p_macn text)
RETURNS TABLE (MANV integer, HO text, TEN text, DIACHI text, NGAYSINH date, LUONG numeric, MACN text)
LANGUAGE sql
AS $$
  SELECT nv."MANV", nv."HO", nv."TEN", nv."DIACHI", nv."NGAYSINH", nv."LUONG", cn."MACN"
  FROM "NhanVien" nv
  JOIN "ChiNhanh" cn ON cn."MACN" = nv."MACN_id"
  WHERE cn."MACN" = p_macn
    AND COALESCE(nv."TRANGTHAIXOA", false) = false
  ORDER BY nv."TEN", nv."HO";
$$;

-- Danh sách nhân viên theo chi nhánh hoặc toàn bộ (nullable)
CREATE OR REPLACE FUNCTION sp_nhanvien_list(p_macn text)
RETURNS TABLE (MANV integer, HO text, TEN text, DIACHI text, NGAYSINH date, LUONG numeric, MACN text, TRANGTHAIXOA boolean)
LANGUAGE sql
AS $$
  SELECT nv."MANV", nv."HO", nv."TEN", nv."DIACHI", nv."NGAYSINH", nv."LUONG", cn."MACN" AS "MACN", nv."TRANGTHAIXOA"
  FROM "NhanVien" nv
  JOIN "ChiNhanh" cn ON cn."MACN" = nv."MACN_id"
  WHERE (p_macn IS NULL OR cn."MACN" = p_macn)
  ORDER BY nv."MANV";
$$;

-- Chi tiết nhân viên theo MANV
CREATE OR REPLACE FUNCTION sp_nhanvien_detail(p_manv integer)
RETURNS TABLE (MANV integer, HO text, TEN text, DIACHI text, NGAYSINH date, LUONG numeric, MACN text, TRANGTHAIXOA boolean)
LANGUAGE sql
AS $$
  SELECT nv."MANV", nv."HO", nv."TEN", nv."DIACHI", nv."NGAYSINH", nv."LUONG", cn."MACN" AS "MACN", nv."TRANGTHAIXOA"
  FROM "NhanVien" nv
  JOIN "ChiNhanh" cn ON cn."MACN" = nv."MACN_id"
  WHERE nv."MANV" = p_manv
  LIMIT 1;
$$;

-- Danh sách vật tư toàn bộ công ty
CREATE OR REPLACE FUNCTION sp_vattu_all()
RETURNS TABLE (MAVT text, TENVT text, DVT text, SoLuongTon numeric)
LANGUAGE sql
AS $$
  SELECT v."MAVT", v."TENVT", v."DVT", COALESCE(v."SoLuongTon", 0) AS "SoLuongTon"
  FROM "VatTu" v
  ORDER BY v."TENVT";
$$;

-- Cập nhật nhân viên: chỉ cập nhật các trường không NULL, giữ nguyên trường NULL
-- sp_nhanvien_update(manv, ho, ten, diachi, ngaysinh, luong, macn, trangthaixoa)
CREATE OR REPLACE FUNCTION sp_nhanvien_update(
  p_manv integer,
  p_ho text,
  p_ten text,
  p_diachi text,
  p_ngaysinh date,
  p_luong numeric,
  p_macn text,
  p_trangthaixoa boolean
)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  -- lock target row
  PERFORM 1 FROM "NhanVien" WHERE "MANV" = p_manv FOR UPDATE;
  -- apply updates with COALESCE to keep current when NULL
  UPDATE "NhanVien"
  SET "HO" = COALESCE(p_ho, "HO"),
      "TEN" = COALESCE(p_ten, "TEN"),
      "DIACHI" = COALESCE(p_diachi, "DIACHI"),
      "NGAYSINH" = COALESCE(p_ngaysinh, "NGAYSINH"),
      "LUONG" = COALESCE(p_luong, "LUONG"),
      "MACN_id" = COALESCE(p_macn, "MACN_id"),
      "TRANGTHAIXOA" = COALESCE(p_trangthaixoa, "TRANGTHAIXOA")
  WHERE "MANV" = p_manv;
END;
$$;

-- Tạo nhân viên mới, trả về MANV vừa tạo
-- sp_nhanvien_create(cmnd, ho, ten, diachi, ngaysinh, luong, macn) RETURNS integer
CREATE OR REPLACE FUNCTION sp_nhanvien_create(
  p_cmnd text,
  p_ho text,
  p_ten text,
  p_diachi text,
  p_ngaysinh date,
  p_luong numeric,
  p_macn text
)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
  v_manv integer;
BEGIN
  INSERT INTO "NhanVien" ("CMND", "HO", "TEN", "DIACHI", "NGAYSINH", "LUONG", "MACN_id", "TRANGTHAIXOA")
  VALUES (p_cmnd, p_ho, p_ten, p_diachi, p_ngaysinh, p_luong, p_macn, FALSE)
  RETURNING "MANV" INTO v_manv;
  RETURN v_manv;
END;
$$;

-- Xóa mềm nhân viên: đặt TRANGTHAIXOA = TRUE
CREATE OR REPLACE FUNCTION sp_nhanvien_soft_delete(p_manv integer)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  UPDATE "NhanVien" SET "TRANGTHAIXOA" = TRUE WHERE "MANV" = p_manv;
END;
$$;

-- ===================== KHO (server3) =====================
-- Danh sách kho theo chi nhánh (nullable): sp_kho_list(macn_or_null)
CREATE OR REPLACE FUNCTION sp_kho_list(p_macn text)
RETURNS TABLE (MAKHO text, TENKHO text, DIACHI text, MACN text)
LANGUAGE sql
AS $$
  SELECT k."MAKHO", k."TENKHO", k."DIACHI", cn."MACN" AS "MACN"
  FROM "Kho" k
  JOIN "ChiNhanh" cn ON cn."MACN" = k."MACN_id"
  WHERE (p_macn IS NULL OR cn."MACN" = p_macn)
  ORDER BY k."MAKHO";
$$;

-- Chi tiết kho: sp_kho_detail(makho)
CREATE OR REPLACE FUNCTION sp_kho_detail(p_makho text)
RETURNS TABLE (MAKHO text, TENKHO text, DIACHI text, MACN text)
LANGUAGE sql
AS $$
  SELECT k."MAKHO", k."TENKHO", k."DIACHI", cn."MACN" AS "MACN"
  FROM "Kho" k
  JOIN "ChiNhanh" cn ON cn."MACN" = k."MACN_id"
  WHERE k."MAKHO" = p_makho
  LIMIT 1;
$$;

-- Tạo kho: sp_kho_create(makho, tenkho, diachi, macn)
CREATE OR REPLACE FUNCTION sp_kho_create(p_makho text, p_tenkho text, p_diachi text, p_macn text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  INSERT INTO "Kho" ("MAKHO", "TENKHO", "DIACHI", "MACN_id")
  VALUES (p_makho, p_tenkho, p_diachi, p_macn);
END;
$$;

-- Cập nhật kho: sp_kho_update(makho, tenkho, diachi, macn)
CREATE OR REPLACE FUNCTION sp_kho_update(p_makho text, p_tenkho text, p_diachi text, p_macn text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  PERFORM 1 FROM "Kho" WHERE "MAKHO" = p_makho FOR UPDATE;
  UPDATE "Kho"
  SET "TENKHO" = COALESCE(p_tenkho, "TENKHO"),
      "DIACHI" = COALESCE(p_diachi, "DIACHI"),
      "MACN_id" = COALESCE(p_macn, "MACN_id")
  WHERE "MAKHO" = p_makho;
END;
$$;

-- Xóa kho: sp_kho_delete(makho)
CREATE OR REPLACE FUNCTION sp_kho_delete(p_makho text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  DELETE FROM "Kho" WHERE "MAKHO" = p_makho;
END;
$$;

-- ===================== VATTU (server3) =====================
-- Danh sách vật tư toàn bộ công ty: sp_vattu_list()
CREATE OR REPLACE FUNCTION sp_vattu_list()
RETURNS TABLE (MAVT text, TENVT text, DVT text, SoLuongTon numeric)
LANGUAGE sql
AS $$
  SELECT v."MAVT", v."TENVT", v."DVT", COALESCE(v."SoLuongTon", 0) AS "SoLuongTon"
  FROM "VatTu" v
  ORDER BY v."TENVT";
$$;

-- Chi tiết vật tư: sp_vattu_detail(mavt)
CREATE OR REPLACE FUNCTION sp_vattu_detail(p_mavt text)
RETURNS TABLE (MAVT text, TENVT text, DVT text, SoLuongTon numeric)
LANGUAGE sql
AS $$
  SELECT v."MAVT", v."TENVT", v."DVT", COALESCE(v."SoLuongTon", 0) AS "SoLuongTon"
  FROM "VatTu" v
  WHERE v."MAVT" = p_mavt
  LIMIT 1;
$$;

-- Tạo vật tư: sp_vattu_create(mavt, tenvt, dvt, soluongton)
CREATE OR REPLACE FUNCTION sp_vattu_create(p_mavt text, p_tenvt text, p_dvt text, p_slt numeric)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  INSERT INTO "VatTu" ("MAVT", "TENVT", "DVT", "SoLuongTon")
  VALUES (p_mavt, p_tenvt, p_dvt, p_slt);
END;
$$;

-- Cập nhật vật tư: sp_vattu_update(mavt, tenvt, dvt, soluongton)
CREATE OR REPLACE FUNCTION sp_vattu_update(p_mavt text, p_tenvt text, p_dvt text, p_slt numeric)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  PERFORM 1 FROM "VatTu" WHERE "MAVT" = p_mavt FOR UPDATE;
  UPDATE "VatTu"
  SET "TENVT" = COALESCE(p_tenvt, "TENVT"),
      "DVT" = COALESCE(p_dvt, "DVT"),
      "SoLuongTon" = COALESCE(p_slt, "SoLuongTon")
  WHERE "MAVT" = p_mavt;
END;
$$;

-- Xóa vật tư: sp_vattu_delete(mavt)
CREATE OR REPLACE FUNCTION sp_vattu_delete(p_mavt text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  DELETE FROM "VatTu" WHERE "MAVT" = p_mavt;
END;
$$;

COMMIT;
