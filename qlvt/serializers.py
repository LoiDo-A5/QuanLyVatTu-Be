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
        # Compute already received for this DDH
        already_received = (
            CTPN.objects.using(using_db)
            .filter(MAPN__MasoDDH=maso_ddh)
            .values('MAVT')
            .annotate(qty=Sum('SOLUONG'))
        )
        received_map = {row['MAVT']: row['qty'] for row in already_received}

        # Ordered quantities from CTDDH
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

        # Create PN and details; update stock in server3
        with transaction.atomic(using=using_db):
            pn = PhieuNhap.objects.using(using_db).create(**validated_data)
            for item in details:
                CTPN.objects.using(using_db).create(MAPN=pn, **item)
        # Update stock on server3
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

        # Validate and update stock on server3: cannot export more than stock
        # Aggregate requested by MAVT
        request_map = {}
        for item in details:
            mavt = item['MAVT'].pk if hasattr(item['MAVT'], 'pk') else item['MAVT']
            request_map[mavt] = request_map.get(mavt, 0) + item['SOLUONG']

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

        # Create PX and details in transactional DB
        with transaction.atomic(using=using_db):
            px = PhieuXuat.objects.using(using_db).create(**validated_data)
            for item in details:
                CTPX.objects.using(using_db).create(MAPX=px, **item)
        return px
