from rest_framework import serializers
from django.db import transaction
from django.db.models import Sum
from .routers import get_active_branch
from .models import (
    ChiNhanh,
    NhanVien,
    Kho,
    VatTu,
    DatHang,
    CTDDH,
    PhieuNhap,
    CTPN,
    PhieuXuat,
    CTPX,
)
from .dbutils import fetch_proc
import json


class ChiNhanhSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChiNhanh
        fields = '__all__'


class NhanVienSerializer(serializers.ModelSerializer):
    # Render MACN as a selectable field (by slug) in the browsable API
    MACN = serializers.SlugRelatedField(slug_field='MACN', queryset=ChiNhanh.objects.all())
    class Meta:
        model = NhanVien
        fields = '__all__'


class KhoSerializer(serializers.ModelSerializer):
    # Render MACN as a selectable field (by slug) in the browsable API
    MACN = serializers.SlugRelatedField(slug_field='MACN', queryset=ChiNhanh.objects.all())
    class Meta:
        model = Kho
        fields = '__all__'


class VatTuSerializer(serializers.ModelSerializer):
    class Meta:
        model = VatTu
        fields = '__all__'


class CTDDHSerializer(serializers.ModelSerializer):
    class Meta:
        model = CTDDH
        # For nested create under DatHang, MasoDDH comes from parent, so we don't require it here
        fields = ['MAVT', 'SOLUONG', 'DONGIA']


class DatHangSerializer(serializers.ModelSerializer):
    details = CTDDHSerializer(source='ctddh_set', many=True, write_only=True, required=False)

    class Meta:
        model = DatHang
        fields = ['MasoDDH', 'NGAY', 'NhaCC', 'MANV', 'MAKHO', 'details']
        read_only_fields = ['NGAY']

    def create(self, validated_data):
        details = validated_data.pop('ctddh_set', [])
        dathang = DatHang.objects.create(**validated_data)
        for item in details:
            CTDDH.objects.create(MasoDDH=dathang, **item)
        return dathang


class CTPNSerializer(serializers.ModelSerializer):
    class Meta:
        model = CTPN
        # For nested create under PhieuNhap, MAPN comes from parent, so we don't require it here
        fields = ['MAVT', 'SOLUONG', 'DONGIA']


class PhieuNhapSerializer(serializers.ModelSerializer):
    details = CTPNSerializer(source='ctpn_set', many=True, write_only=True, required=False)

    class Meta:
        model = PhieuNhap
        fields = ['MAPN', 'NGAY', 'MasoDDH', 'MANV', 'MAKHO', 'details']
        read_only_fields = ['NGAY']

    def create(self, validated_data):
        details = validated_data.pop('ctpn_set', [])
        maso_ddh = validated_data['MasoDDH']
        # Determine transactional DB by branch
        branch = get_active_branch() or 'CN1'
        using_db = 'server2' if branch == 'CN2' else 'server1'

        # Validate: total received per MAVT does not exceed ordered qty
        # Prefer SPs to compute aggregates; fallback to ORM if SPs not available
        maso_ddh_id = getattr(maso_ddh, 'pk', maso_ddh)
        try:
            rec_rows = fetch_proc(using_db, 'SELECT * FROM sp_received_sum_by_ddh(%s)', [maso_ddh_id])
            received_map = {row.get('mavt') or row.get('MAVT'): row.get('qty') for row in rec_rows}
        except Exception:
            already_received = (
                CTPN.objects.using(using_db)
                .filter(MAPN__MasoDDH=maso_ddh)
                .values('MAVT')
                .annotate(qty=Sum('SOLUONG'))
            )
            received_map = {row['MAVT']: row['qty'] for row in already_received}

        try:
            ord_rows = fetch_proc(using_db, 'SELECT * FROM sp_ordered_sum_by_ddh(%s)', [maso_ddh_id])
            ordered_map = {row.get('mavt') or row.get('MAVT'): row.get('qty') for row in ord_rows}
        except Exception:
            ordered = (
                CTDDH.objects.using(using_db)
                .filter(MasoDDH=maso_ddh)
                .values('MAVT')
                .annotate(qty=Sum('SOLUONG'))
            )
            ordered_map = {row['MAVT']: row['qty'] for row in ordered}

        incoming_map = {}
        for item in details:
            mavt = item['MAVT'].pk if hasattr(item['MAVT'], 'pk') else item['MAVT']
            incoming_map[mavt] = incoming_map.get(mavt, 0) + item['SOLUONG']

        for mavt, inc_qty in incoming_map.items():
            ordered_qty = ordered_map.get(mavt, 0) or 0
            prev_received = received_map.get(mavt, 0) or 0
            if prev_received + inc_qty > ordered_qty:
                raise serializers.ValidationError(
                    {"details": f"MAVT {mavt}: số lượng nhập ({prev_received + inc_qty}) vượt quá số lượng đã đặt ({ordered_qty})."}
                )

        # Create PN and details on shard using SP if available; fallback to ORM
        pn = None
        try:
            mapn = validated_data.get('MAPN')
            manv = validated_data.get('MANV')
            makho = validated_data.get('MAKHO')
            manv_id = getattr(manv, 'pk', manv)
            makho_id = getattr(makho, 'MAKHO', makho)
            # normalize details to JSON serializable payload
            det_payload = []
            for item in details:
                mavt = item['MAVT']
                det_payload.append({
                    'MAVT': getattr(mavt, 'pk', mavt),
                    'SOLUONG': item['SOLUONG'],
                    'DONGIA': item['DONGIA'],
                })
            fetch_proc(using_db, 'SELECT sp_phieunhap_create(%s,%s,%s,%s,%s)', [
                mapn, getattr(maso_ddh, 'pk', maso_ddh), manv_id, makho_id, json.dumps(det_payload)
            ])
            # load pn instance created by SP
            pn = PhieuNhap.objects.using(using_db).get(pk=mapn)
        except Exception:
            # Fallback to ORM insert
            with transaction.atomic(using=using_db):
                pn = PhieuNhap.objects.using(using_db).create(**validated_data)
                for item in details:
                    CTPN.objects.using(using_db).create(MAPN=pn, **item)
        # Update stock on server3 using SP if available; fallback to ORM
        try:
            with transaction.atomic(using='server3'):
                for item in details:
                    mavt = item['MAVT']
                    qty = item['SOLUONG']
                    mavt_id = getattr(mavt, 'pk', mavt)
                    # Expect SP to handle increment atomically
                    fetch_proc('server3', 'SELECT sp_vattu_increase(%s, %s)', [mavt_id, qty])
        except Exception:
            with transaction.atomic(using='server3'):
                for item in details:
                    mavt = item['MAVT']
                    qty = item['SOLUONG']
                    vt = VatTu.objects.using('server3').select_for_update().get(pk=mavt.pk if hasattr(mavt,'pk') else mavt)
                    vt.SoLuongTon = (vt.SoLuongTon or 0) + qty
                    vt.save(using='server3')
        return pn


class CTPXSerializer(serializers.ModelSerializer):
    class Meta:
        model = CTPX
        # For nested create under PhieuXuat, MAPX comes from parent, so we don't require it here
        fields = ['MAVT', 'SOLUONG', 'DONGIA']


class PhieuXuatSerializer(serializers.ModelSerializer):
    details = CTPXSerializer(source='ctpx_set', many=True, write_only=True, required=False)

    class Meta:
        model = PhieuXuat
        fields = ['MAPX', 'NGAY', 'HOTENKH', 'MANV', 'MAKHO', 'details']
        read_only_fields = ['NGAY']

    def create(self, validated_data):
        details = validated_data.pop('ctpx_set', [])
        branch = get_active_branch() or 'CN1'
        using_db = 'server2' if branch == 'CN2' else 'server1'

        # Validate and update stock on server3 with SP if possible (atomic), fallback to ORM
        # Aggregate requested by MAVT
        request_map = {}
        for item in details:
            mavt = item['MAVT'].pk if hasattr(item['MAVT'], 'pk') else item['MAVT']
            request_map[mavt] = request_map.get(mavt, 0) + item['SOLUONG']

        # Try SP-based atomic deduction which should raise if insufficient stock
        sp_ok = True
        try:
            with transaction.atomic(using='server3'):
                for mavt, req_qty in request_map.items():
                    fetch_proc('server3', 'SELECT sp_vattu_decrease_atomic(%s, %s)', [mavt, req_qty])
        except Exception:
            sp_ok = False

        if not sp_ok:
            with transaction.atomic(using='server3'):
                # Check all first
                stocks = {}
                for mavt, req_qty in request_map.items():
                    vt = VatTu.objects.using('server3').select_for_update().get(pk=mavt)
                    stocks[mavt] = vt
                    current = vt.SoLuongTon or 0
                    if req_qty > current:
                        raise serializers.ValidationError(
                            {"details": f"MAVT {mavt}: số lượng xuất ({req_qty}) vượt tồn kho hiện tại ({current})."}
                        )
                # If ok, deduct
                for mavt, req_qty in request_map.items():
                    vt = stocks[mavt]
                    vt.SoLuongTon = (vt.SoLuongTon or 0) - req_qty
                    vt.save(using='server3')

        # Create PX and details on shard using SP if available; fallback to ORM
        try:
            mapx = validated_data.get('MAPX')
            manv = validated_data.get('MANV')
            makho = validated_data.get('MAKHO')
            manv_id = getattr(manv, 'pk', manv)
            makho_id = getattr(makho, 'MAKHO', makho)
            det_payload = []
            for item in details:
                mavt = item['MAVT']
                det_payload.append({
                    'MAVT': getattr(mavt, 'pk', mavt),
                    'SOLUONG': item['SOLUONG'],
                    'DONGIA': item['DONGIA'],
                })
            fetch_proc(using_db, 'SELECT sp_phieuxuat_create(%s,%s,%s,%s,%s)', [
                mapx, validated_data.get('HOTENKH'), manv_id, makho_id, json.dumps(det_payload)
            ])
            px = PhieuXuat.objects.using(using_db).get(pk=mapx)
        except Exception:
            # Fallback ORM
            with transaction.atomic(using=using_db):
                px = PhieuXuat.objects.using(using_db).create(**validated_data)
                for item in details:
                    CTPX.objects.using(using_db).create(MAPX=px, **item)
        return px
