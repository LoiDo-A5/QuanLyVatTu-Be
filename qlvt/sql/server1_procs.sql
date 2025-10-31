-- Server1 (transactional shard for CN1): stored procedures and functions
-- NOTE: Adjust table/column names if your actual schema differs.

BEGIN;

-- Tổng đã nhập theo đơn đặt hàng: sp_received_sum_by_ddh(maso_ddh)
CREATE OR REPLACE FUNCTION sp_received_sum_by_ddh(p_maso_ddh text)
RETURNS TABLE (MAVT text, qty numeric)
LANGUAGE sql
AS $$
  SELECT c."MAVT_id" AS "MAVT", SUM(c."SOLUONG") AS qty
  FROM "CTPN" c
  JOIN "PhieuNhap" pn ON pn."MAPN" = c."MAPN_id"
  WHERE pn."MasoDDH_id" = p_maso_ddh
  GROUP BY c."MAVT_id";
$$;

-- Tổng đã đặt theo đơn đặt hàng: sp_ordered_sum_by_ddh(maso_ddh)
CREATE OR REPLACE FUNCTION sp_ordered_sum_by_ddh(p_maso_ddh text)
RETURNS TABLE (MAVT text, qty numeric)
LANGUAGE sql
AS $$
  SELECT d."MAVT_id" AS "MAVT", SUM(d."SOLUONG") AS qty
  FROM "CTDDH" d
  WHERE d."MasoDDH_id" = p_maso_ddh
  GROUP BY d."MAVT_id";
$$;

-- Báo cáo nhập theo tháng: sp_monthly_in(macn_or_null, from, to)
CREATE OR REPLACE FUNCTION sp_monthly_in(p_macn text, p_from date, p_to date)
RETURNS TABLE (year int, month int, MAVT text, total_qty numeric, total_value numeric)
LANGUAGE sql
AS $$
  SELECT EXTRACT(YEAR FROM pn."NGAY")::int AS year,
         EXTRACT(MONTH FROM pn."NGAY")::int AS month,
         c."MAVT_id" AS "MAVT",
         SUM(c."SOLUONG") AS total_qty,
         SUM(c."SOLUONG" * c."DONGIA") AS total_value
  FROM "CTPN" c
  JOIN "PhieuNhap" pn ON pn."MAPN" = c."MAPN_id"
  WHERE pn."NGAY" BETWEEN p_from AND p_to
    AND (p_macn IS NULL OR EXISTS (
      SELECT 1 FROM "Kho" k
      WHERE k."MAKHO" = pn."MAKHO_id" AND k."MACN_id" = p_macn
    ))
  GROUP BY year, month, c."MAVT_id"
  ORDER BY year, month, "MAVT";
$$;

-- Báo cáo xuất theo tháng: sp_monthly_out(macn_or_null, from, to)
CREATE OR REPLACE FUNCTION sp_monthly_out(p_macn text, p_from date, p_to date)
RETURNS TABLE (year int, month int, MAVT text, total_qty numeric, total_value numeric)
LANGUAGE sql
AS $$
  SELECT EXTRACT(YEAR FROM px."NGAY")::int AS year,
         EXTRACT(MONTH FROM px."NGAY")::int AS month,
         c."MAVT_id" AS "MAVT",
         SUM(c."SOLUONG") AS total_qty,
         SUM(c."SOLUONG" * c."DONGIA") AS total_value
  FROM "CTPX" c
  JOIN "PhieuXuat" px ON px."MAPX" = c."MAPX_id"
  WHERE px."NGAY" BETWEEN p_from AND p_to
    AND (p_macn IS NULL OR EXISTS (
      SELECT 1 FROM "Kho" k
      WHERE k."MAKHO" = px."MAKHO_id" AND k."MACN_id" = p_macn
    ))
  GROUP BY year, month, c."MAVT_id"
  ORDER BY year, month, "MAVT";
$$;

-- Tổng theo ngày (nhập): sp_daily_import(from, to, macn_or_null)
CREATE OR REPLACE FUNCTION sp_daily_import(p_from date, p_to date, p_macn text)
RETURNS TABLE (day date, amount numeric)
LANGUAGE sql
AS $$
  SELECT DATE(pn."NGAY") AS day,
         SUM(c."SOLUONG" * c."DONGIA") AS amount
  FROM "CTPN" c
  JOIN "PhieuNhap" pn ON pn."MAPN" = c."MAPN_id"
  WHERE pn."NGAY" BETWEEN p_from AND p_to
    AND (p_macn IS NULL OR EXISTS (
      SELECT 1 FROM "Kho" k
      WHERE k."MAKHO" = pn."MAKHO_id" AND k."MACN_id" = p_macn
    ))
  GROUP BY DATE(pn."NGAY")
  ORDER BY day;
$$;

-- Tổng theo ngày (xuất): sp_daily_export(from, to, macn_or_null)
CREATE OR REPLACE FUNCTION sp_daily_export(p_from date, p_to date, p_macn text)
RETURNS TABLE (day date, amount numeric)
LANGUAGE sql
AS $$
  SELECT DATE(px."NGAY") AS day,
         SUM(c."SOLUONG" * c."DONGIA") AS amount
  FROM "CTPX" c
  JOIN "PhieuXuat" px ON px."MAPX" = c."MAPX_id"
  WHERE px."NGAY" BETWEEN p_from AND p_to
    AND (p_macn IS NULL OR EXISTS (
      SELECT 1 FROM "Kho" k
      WHERE k."MAKHO" = px."MAKHO_id" AND k."MACN_id" = p_macn
    ))
  GROUP BY DATE(px."NGAY")
  ORDER BY day;
$$;

-- Chi tiết CTDDH theo MasoDDH: sp_ctddh_by_ddh
CREATE OR REPLACE FUNCTION sp_ctddh_by_ddh(p_maso_ddh text)
RETURNS TABLE (MAVT text, SOLUONG numeric, DONGIA numeric)
LANGUAGE sql
AS $$
  SELECT d."MAVT_id" AS "MAVT", d."SOLUONG", d."DONGIA"
  FROM "CTDDH" d
  WHERE d."MasoDDH_id" = p_maso_ddh
  ORDER BY d."MAVT_id";
$$;

-- Chi tiết CTPN theo MAPN: sp_ctpn_by_pn
CREATE OR REPLACE FUNCTION sp_ctpn_by_pn(p_mapn text)
RETURNS TABLE (MAVT text, SOLUONG numeric, DONGIA numeric)
LANGUAGE sql
AS $$
  SELECT c."MAVT_id" AS "MAVT", c."SOLUONG", c."DONGIA"
  FROM "CTPN" c
  WHERE c."MAPN_id" = p_mapn
  ORDER BY c."MAVT_id";
$$;

-- Chi tiết CTPX theo MAPX: sp_ctpx_by_px
CREATE OR REPLACE FUNCTION sp_ctpx_by_px(p_mapx text)
RETURNS TABLE (MAVT text, SOLUONG numeric, DONGIA numeric)
LANGUAGE sql
AS $$
  SELECT c."MAVT_id" AS "MAVT", c."SOLUONG", c."DONGIA"
  FROM "CTPX" c
  WHERE c."MAPX_id" = p_mapx
  ORDER BY c."MAVT_id";
$$;

-- Đếm tham chiếu vật tư trên shard: sp_vattu_ref_counts
CREATE OR REPLACE FUNCTION sp_vattu_ref_counts(p_mavt text)
RETURNS TABLE (total_count bigint)
LANGUAGE plpgsql
AS $$
DECLARE
  v_ctddh bigint;
  v_ctpn bigint;
  v_ctpx bigint;
BEGIN
  SELECT COUNT(*) INTO v_ctddh FROM "CTDDH" WHERE "MAVT_id" = p_mavt;
  SELECT COUNT(*) INTO v_ctpn FROM "CTPN" WHERE "MAVT_id" = p_mavt;
  SELECT COUNT(*) INTO v_ctpx FROM "CTPX" WHERE "MAVT_id" = p_mavt;
  RETURN QUERY SELECT (COALESCE(v_ctddh,0) + COALESCE(v_ctpn,0) + COALESCE(v_ctpx,0))::bigint;
END;
$$;

-- ===================== LIST/DETAIL FOR ENTITIES =====================
-- DatHang list
CREATE OR REPLACE FUNCTION sp_dathang_list()
RETURNS TABLE (MasoDDH text, NGAY date, NhaCC text, MANV integer, MAKHO text)
LANGUAGE sql
AS $$
  SELECT dh."MasoDDH", dh."NGAY", dh."NhaCC", dh."MANV_id" AS "MANV", dh."MAKHO_id" AS "MAKHO"
  FROM "DatHang" dh
  ORDER BY dh."NGAY" DESC, dh."MasoDDH" DESC;
$$;

-- DatHang detail
CREATE OR REPLACE FUNCTION sp_dathang_detail(p_masoddh text)
RETURNS TABLE (MasoDDH text, NGAY date, NhaCC text, MANV integer, MAKHO text)
LANGUAGE sql
AS $$
  SELECT dh."MasoDDH", dh."NGAY", dh."NhaCC", dh."MANV_id" AS "MANV", dh."MAKHO_id" AS "MAKHO"
  FROM "DatHang" dh
  WHERE dh."MasoDDH" = p_masoddh
  LIMIT 1;
$$;

-- PhieuNhap list
CREATE OR REPLACE FUNCTION sp_phieunhap_list()
RETURNS TABLE (MAPN text, NGAY date, MasoDDH text, MANV integer, MAKHO text)
LANGUAGE sql
AS $$
  SELECT pn."MAPN", pn."NGAY", pn."MasoDDH_id" AS "MasoDDH", pn."MANV_id" AS "MANV", pn."MAKHO_id" AS "MAKHO"
  FROM "PhieuNhap" pn
  ORDER BY pn."NGAY" DESC, pn."MAPN" DESC;
$$;

-- PhieuNhap detail
CREATE OR REPLACE FUNCTION sp_phieunhap_detail(p_mapn text)
RETURNS TABLE (MAPN text, NGAY date, MasoDDH text, MANV integer, MAKHO text)
LANGUAGE sql
AS $$
  SELECT pn."MAPN", pn."NGAY", pn."MasoDDH_id" AS "MasoDDH", pn."MANV_id" AS "MANV", pn."MAKHO_id" AS "MAKHO"
  FROM "PhieuNhap" pn
  WHERE pn."MAPN" = p_mapn
  LIMIT 1;
$$;

-- PhieuXuat list
CREATE OR REPLACE FUNCTION sp_phieuxuat_list()
RETURNS TABLE (MAPX text, NGAY date, HOTENKH text, MANV integer, MAKHO text)
LANGUAGE sql
AS $$
  SELECT px."MAPX", px."NGAY", px."HOTENKH", px."MANV_id" AS "MANV", px."MAKHO_id" AS "MAKHO"
  FROM "PhieuXuat" px
  ORDER BY px."NGAY" DESC, px."MAPX" DESC;
$$;

-- PhieuXuat detail
CREATE OR REPLACE FUNCTION sp_phieuxuat_detail(p_mapx text)
RETURNS TABLE (MAPX text, NGAY date, HOTENKH text, MANV integer, MAKHO text)
LANGUAGE sql
AS $$
  SELECT px."MAPX", px."NGAY", px."HOTENKH", px."MANV_id" AS "MANV", px."MAKHO_id" AS "MAKHO"
  FROM "PhieuXuat" px
  WHERE px."MAPX" = p_mapx
  LIMIT 1;
$$;

-- ===================== DatHang CRUD =====================
-- Create DatHang
CREATE OR REPLACE FUNCTION sp_dathang_create(p_masoddh text, p_nhacc text, p_manv integer, p_makho text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  INSERT INTO "DatHang" ("MasoDDH", "NGAY", "NhaCC", "MANV_id", "MAKHO_id")
  VALUES (p_masoddh, CURRENT_DATE, p_nhacc, p_manv, p_makho);
END;
$$;

-- Update DatHang (partial via COALESCE)
CREATE OR REPLACE FUNCTION sp_dathang_update(p_masoddh text, p_nhacc text, p_manv integer, p_makho text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  PERFORM 1 FROM "DatHang" WHERE "MasoDDH" = p_masoddh FOR UPDATE;
  UPDATE "DatHang"
  SET "NhaCC" = COALESCE(p_nhacc, "NhaCC"),
      "MANV_id" = COALESCE(p_manv, "MANV_id"),
      "MAKHO_id" = COALESCE(p_makho, "MAKHO_id")
  WHERE "MasoDDH" = p_masoddh;
END;
$$;

-- Delete DatHang (cascade deletes CTDDH due to FK on CASCADE)
CREATE OR REPLACE FUNCTION sp_dathang_delete(p_masoddh text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  DELETE FROM "DatHang" WHERE "MasoDDH" = p_masoddh;
END;
$$;

-- ===================== PhieuNhap CREATE with JSON details =====================
-- details format: [ {"MAVT": "VT01", "SOLUONG": 10, "DONGIA": 5000 }, ... ]
CREATE OR REPLACE FUNCTION sp_phieunhap_create(
  p_mapn text,
  p_masoddh text,
  p_manv integer,
  p_makho text,
  p_details jsonb
) RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
  r jsonb;
  v_mavt text;
  v_sl numeric;
  v_dg numeric;
BEGIN
  INSERT INTO "PhieuNhap" ("MAPN", "NGAY", "MasoDDH_id", "MANV_id", "MAKHO_id")
  VALUES (p_mapn, CURRENT_DATE, p_masoddh, p_manv, p_makho);

  FOR r IN SELECT * FROM jsonb_array_elements(p_details)
  LOOP
    v_mavt := (r->>'MAVT');
    v_sl := (r->>'SOLUONG')::numeric;
    v_dg := (r->>'DONGIA')::numeric;
    INSERT INTO "CTPN" ("MAPN_id", "MAVT_id", "SOLUONG", "DONGIA")
    VALUES (p_mapn, v_mavt, v_sl, v_dg);
  END LOOP;
END;
$$;

-- Update PhieuNhap (partial via COALESCE)
CREATE OR REPLACE FUNCTION sp_phieunhap_update(
  p_mapn text,
  p_masoddh text,
  p_manv integer,
  p_makho text
) RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  PERFORM 1 FROM "PhieuNhap" WHERE "MAPN" = p_mapn FOR UPDATE;
  UPDATE "PhieuNhap"
  SET "MasoDDH_id" = COALESCE(p_masoddh, "MasoDDH_id"),
      "MANV_id" = COALESCE(p_manv, "MANV_id"),
      "MAKHO_id" = COALESCE(p_makho, "MAKHO_id")
  WHERE "MAPN" = p_mapn;
END;
$$;

-- Delete PhieuNhap (cascade deletes CTPN due to FK on CASCADE)
CREATE OR REPLACE FUNCTION sp_phieunhap_delete(p_mapn text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  DELETE FROM "PhieuNhap" WHERE "MAPN" = p_mapn;
END;
$$;

-- ===================== PhieuXuat CREATE with JSON details =====================
-- details format: [ {"MAVT": "VT01", "SOLUONG": 5, "DONGIA": 6000 }, ... ]
CREATE OR REPLACE FUNCTION sp_phieuxuat_create(
  p_mapx text,
  p_hotenkh text,
  p_manv integer,
  p_makho text,
  p_details jsonb
) RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
  r jsonb;
  v_mavt text;
  v_sl numeric;
  v_dg numeric;
BEGIN
  INSERT INTO "PhieuXuat" ("MAPX", "NGAY", "HOTENKH", "MANV_id", "MAKHO_id")
  VALUES (p_mapx, CURRENT_DATE, p_hotenkh, p_manv, p_makho);

  FOR r IN SELECT * FROM jsonb_array_elements(p_details)
  LOOP
    v_mavt := (r->>'MAVT');
    v_sl := (r->>'SOLUONG')::numeric;
    v_dg := (r->>'DONGIA')::numeric;
    INSERT INTO "CTPX" ("MAPX_id", "MAVT_id", "SOLUONG", "DONGIA")
    VALUES (p_mapx, v_mavt, v_sl, v_dg);
  END LOOP;
END;
$$;

-- Update PhieuXuat (partial via COALESCE)
CREATE OR REPLACE FUNCTION sp_phieuxuat_update(
  p_mapx text,
  p_hotenkh text,
  p_manv integer,
  p_makho text
) RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  PERFORM 1 FROM "PhieuXuat" WHERE "MAPX" = p_mapx FOR UPDATE;
  UPDATE "PhieuXuat"
  SET "HOTENKH" = COALESCE(p_hotenkh, "HOTENKH"),
      "MANV_id" = COALESCE(p_manv, "MANV_id"),
      "MAKHO_id" = COALESCE(p_makho, "MAKHO_id")
  WHERE "MAPX" = p_mapx;
END;
$$;

-- Delete PhieuXuat (cascade deletes CTPX due to FK on CASCADE)
CREATE OR REPLACE FUNCTION sp_phieuxuat_delete(p_mapx text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  DELETE FROM "PhieuXuat" WHERE "MAPX" = p_mapx;
END;
$$;

COMMIT;
