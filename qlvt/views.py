from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.contrib.auth.models import Group
from django.db import connections
from django.db.utils import ProgrammingError, OperationalError
from django.db.models import Sum, F, IntegerField, FloatField, ExpressionWrapper
from django.db.models.functions import ExtractYear, ExtractMonth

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
from .serializers import (
    ChiNhanhSerializer,
    NhanVienSerializer,
    KhoSerializer,
    VatTuSerializer,
    DatHangSerializer,
    CTDDHSerializer,
    PhieuNhapSerializer,
    CTPNSerializer,
    PhieuXuatSerializer,
    CTPXSerializer,
)
from .routers import get_active_branch, set_active_branch
from .models import UserProfile
from .permissions import RolePermission
from .dbutils import fetch_proc


class ChiNhanhViewSet(viewsets.ModelViewSet):
    queryset = ChiNhanh.objects.all()
    serializer_class = ChiNhanhSerializer


class NhanVienViewSet(viewsets.ModelViewSet):
    queryset = NhanVien.objects.all()
    serializer_class = NhanVienSerializer
    permission_classes = [RolePermission]

    # Local SP helper (delegates to common fetch_proc)
    def _sp(self, sql: str, params=None):
        return fetch_proc('server3', sql, params or [])

    def get_queryset(self):
        qs = super().get_queryset().using('server3')
        user = self.request.user if hasattr(self, 'request') else None
        # If user in CongTy group, allow optional filter by ?macn=; else filter by active branch
        is_congty = (
            getattr(user, 'is_authenticated', False)
            and getattr(user, 'groups', None)
            and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False))
        )
        branch = get_active_branch()
        macn = self.request.query_params.get('macn') if is_congty else branch
        if macn:
            qs = qs.filter(MACN__MACN=macn)
        # Exclude soft-deleted employees by default
        qs = qs.filter(TRANGTHAIXOA=False)
        return qs

    def list(self, request, *args, **kwargs):
        """
        Execute stored procedure to list employees. Falls back to ORM only for serialization edge cases.
        SP expected on server3: sp_nhanvien_list(macn_or_null)
        - CongTy/Admin: may pass ?macn=CN1|CN2; if omitted, return by active branch
        - ChiNhanh/User: forced to active branch
        """
        user = request.user if hasattr(self, 'request') else None
        is_congty = (
            getattr(user, 'is_authenticated', False)
            and getattr(user, 'groups', None)
            and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False))
        )
        branch = get_active_branch()
        macn = request.query_params.get('macn') if is_congty else branch
        if macn not in (None, '', 'CN1', 'CN2'):
            macn = branch
        try:
            rows = self._sp('SELECT * FROM sp_nhanvien_list(%s)', [macn])
        except Exception:
            # Fallback to existing ORM filtering
            queryset = self.filter_queryset(self.get_queryset())
            serializer = self.get_serializer(queryset, many=True)
            return Response(serializer.data)
        # Ensure consistent fields for serializer
        # If rows already have the needed keys, return directly
        return Response(rows)

    def retrieve(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        if not pk:
            return Response({'detail': 'Thiếu mã nhân viên'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            rows = self._sp('SELECT * FROM sp_nhanvien_detail(%s)', [pk])
            if not rows:
                return Response({'detail': 'Không tìm thấy'}, status=status.HTTP_404_NOT_FOUND)
            return Response(rows[0])
        except Exception:
            # Fallback to ORM
            return super().retrieve(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            fetch_proc(alias, 'SELECT sp_dathang_create(%s,%s,%s,%s)', [
                data.get('MasoDDH'), data.get('NhaCC'), getattr(data.get('MANV'), 'MANV', data.get('MANV')), getattr(data.get('MAKHO'), 'MAKHO', data.get('MAKHO'))
            ])
            # return detail via SP
            rows = fetch_proc(alias, 'SELECT * FROM sp_dathang_detail(%s)', [data.get('MasoDDH')])
            headers = self.get_success_headers({})
            return Response(rows[0] if rows else serializer.data, status=status.HTTP_201_CREATED, headers=headers)
        except Exception:
            return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        data = request.data or {}
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            fetch_proc(alias, 'SELECT sp_dathang_update(%s,%s,%s,%s)', [
                pk, data.get('NhaCC'), data.get('MANV'), data.get('MAKHO')
            ])
            rows = fetch_proc(alias, 'SELECT * FROM sp_dathang_detail(%s)', [pk])
            if rows:
                return Response(rows[0])
        except Exception:
            return super().update(request, *args, **kwargs)
        instance = self.get_object()
        ser = self.get_serializer(instance)
        return Response(ser.data)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            fetch_proc(alias, 'SELECT sp_dathang_delete(%s)', [pk])
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Exception:
            return super().destroy(request, *args, **kwargs)

    def perform_create(self, serializer):
        # Enforce that created NhanVien belongs to active branch for non-CongTy users
        user = self.request.user
        is_congty = getattr(user, 'is_authenticated', False) and getattr(user, 'groups', None) and user.groups.filter(name='CongTy').exists()
        if not is_congty:
            branch = get_active_branch()
            if branch:
                # Ensure MACN equals branch
                macn = serializer.validated_data.get('MACN')
                if macn and macn.MACN != branch:
                    raise ValueError('Không được tạo nhân viên khác chi nhánh đang hoạt động')
        # SP-first create on server3, fallback ORM
        data = serializer.validated_data
        try:
            new_id_rows = fetch_proc('server3', 'SELECT sp_nhanvien_create(%s,%s,%s,%s,%s,%s,%s) AS manv', [
                data.get('CMND'), data.get('HO'), data.get('TEN'), data.get('DIACHI'), data.get('NGAYSINH'), data.get('LUONG'), getattr(data.get('MACN'), 'MACN', None)
            ])
            new_id = None
            if new_id_rows:
                new_id = new_id_rows[0].get('manv') or list(new_id_rows[0].values())[0]
            if new_id:
                # load instance from server3 and attach to serializer
                instance = NhanVien.objects.using('server3').get(pk=new_id)
                serializer.instance = instance
                return
        except Exception:
            pass
        # Fallback ORM create
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        """
        Soft-delete NhanVien by setting TRANGTHAIXOA=True on server3.
        This avoids cross-database cascading checks that can fail
        because transactional tables (DatHang/PhieuNhap/PhieuXuat) live
        on server1/server2 and the relation traversal may target the wrong DB.
        """
        instance = self.get_object()  # fetched from server3 via queryset
        # SP-first soft delete
        try:
            fetch_proc('server3', 'SELECT sp_nhanvien_soft_delete(%s)', [getattr(instance, 'pk', None) or getattr(instance, 'MANV', None)])
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Exception:
            pass
        # Fallback: set TRANGTHAIXOA=True and save on server3
        instance.TRANGTHAIXOA = True
        instance.save(using='server3', update_fields=['TRANGTHAIXOA'])
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _enforce_branch_on_update(self, request):
        """
        Non-CongTy/Admin users cannot change MACN to a different branch than active.
        """
        user = request.user if hasattr(request, 'user') else None
        is_congty = (
            getattr(user, 'is_authenticated', False)
            and getattr(user, 'groups', None)
            and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False))
        )
        if is_congty:
            return None
        incoming_macn = request.data.get('MACN') or request.data.get('macn')
        if incoming_macn:
            active = get_active_branch() or 'CN1'
            if str(incoming_macn).strip().upper() != active:
                return Response({'detail': 'Không được đổi MACN khác chi nhánh đang hoạt động'}, status=status.HTTP_400_BAD_REQUEST)
        return None

    def update(self, request, *args, **kwargs):
        # Branch enforcement for non-CongTy/Admin
        err = self._enforce_branch_on_update(request)
        if err:
            return err
        # SP-first update on server3; allow nullable params to mean keep existing
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        data = request.data or {}
        params = [
            pk,
            data.get('HO'),
            data.get('TEN'),
            data.get('DIACHI'),
            data.get('NGAYSINH'),
            data.get('LUONG'),
            data.get('MACN') or data.get('macn'),
            data.get('TRANGTHAIXOA'),
        ]
        try:
            fetch_proc('server3', 'SELECT sp_nhanvien_update(%s,%s,%s,%s,%s,%s,%s,%s)', params)
            # Return refreshed record
            try:
                rows = self._sp('SELECT * FROM sp_nhanvien_detail(%s)', [pk])
                if rows:
                    return Response(rows[0])
            except Exception:
                pass
        except Exception:
            # Fallback to default ORM update
            return super().update(request, *args, **kwargs)
        # Fallback serialization if SP detail not available
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    def partial_update(self, request, *args, **kwargs):
        # Reuse update with same SP (NULL means keep current)
        return self.update(request, *args, **kwargs)


class KhoViewSet(viewsets.ModelViewSet):
    queryset = Kho.objects.all()
    serializer_class = KhoSerializer
    permission_classes = [RolePermission]

    def get_queryset(self):
        qs = super().get_queryset().using('server3')
        user = self.request.user if hasattr(self, 'request') else None
        is_congty = user.is_authenticated and Group.objects.filter(user=user, name='CongTy').exists()
        branch = get_active_branch()
        macn = self.request.query_params.get('macn') if is_congty else branch
        if macn:
            qs = qs.filter(MACN__MACN=macn)
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        is_congty = user.is_authenticated and Group.objects.filter(user=user, name='CongTy').exists()
        if not is_congty:
            branch = get_active_branch()
            if branch:
                macn = serializer.validated_data.get('MACN')
                if macn and macn.MACN != branch:
                    raise ValueError('Không được tạo kho khác chi nhánh đang hoạt động')
        # SP-first create
        data = serializer.validated_data
        try:
            fetch_proc('server3', 'SELECT sp_kho_create(%s,%s,%s,%s)', [
                data.get('MAKHO'), data.get('TENKHO'), data.get('DIACHI'), getattr(data.get('MACN'), 'MACN', None)
            ])
            return
        except Exception:
            # Fallback ORM
            serializer.save()

    def list(self, request, *args, **kwargs):
        # SP-first list with optional macn
        user = request.user if hasattr(self, 'request') else None
        is_congty = (
            getattr(user, 'is_authenticated', False)
            and getattr(user, 'groups', None)
            and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False))
        )
        branch = get_active_branch()
        macn = request.query_params.get('macn') if is_congty else branch
        if macn not in (None, '', 'CN1', 'CN2'):
            macn = branch
        try:
            rows = fetch_proc('server3', 'SELECT * FROM sp_kho_list(%s)', [macn])
            return Response(rows)
        except Exception:
            queryset = self.filter_queryset(self.get_queryset())
            serializer = self.get_serializer(queryset, many=True)
            return Response(serializer.data)

    def retrieve(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        if not pk:
            return Response({'detail': 'Thiếu mã kho'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            rows = fetch_proc('server3', 'SELECT * FROM sp_kho_detail(%s)', [pk])
            if rows:
                return Response(rows[0])
            return Response({'detail': 'Không tìm thấy'}, status=status.HTTP_404_NOT_FOUND)
        except Exception:
            return super().retrieve(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        data = request.data or {}
        try:
            fetch_proc('server3', 'SELECT sp_kho_update(%s,%s,%s,%s)', [
                pk, data.get('TENKHO'), data.get('DIACHI'), data.get('MACN') or data.get('macn')
            ])
            # return fresh detail via SP
            try:
                rows = fetch_proc('server3', 'SELECT * FROM sp_kho_detail(%s)', [pk])
                if rows:
                    return Response(rows[0])
            except Exception:
                pass
        except Exception:
            return super().update(request, *args, **kwargs)
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)


class VatTuViewSet(viewsets.ModelViewSet):
    queryset = VatTu.objects.all()
    serializer_class = VatTuSerializer
    permission_classes = [RolePermission]

    def get_queryset(self):
        # Ensure reads for VatTu always query server3
        return super().get_queryset().using('server3')

    def list(self, request, *args, **kwargs):
        try:
            rows = fetch_proc('server3', 'SELECT * FROM sp_vattu_list()', [])
            return Response(rows)
        except Exception:
            queryset = self.filter_queryset(self.get_queryset())
            serializer = self.get_serializer(queryset, many=True)
            return Response(serializer.data)

    def retrieve(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        if not pk:
            return Response({'detail': 'Thiếu mã vật tư'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            rows = fetch_proc('server3', 'SELECT * FROM sp_vattu_detail(%s)', [pk])
            if rows:
                return Response(rows[0])
            return Response({'detail': 'Không tìm thấy'}, status=status.HTTP_404_NOT_FOUND)
        except Exception:
            return super().retrieve(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            fetch_proc('server3', 'SELECT sp_vattu_create(%s,%s,%s,%s)', [
                data.get('MAVT'), data.get('TENVT'), data.get('DVT'), data.get('SoLuongTon')
            ])
            headers = self.get_success_headers({})
            # Return detail via SP
            rows = fetch_proc('server3', 'SELECT * FROM sp_vattu_detail(%s)', [data.get('MAVT')])
            return Response(rows[0] if rows else serializer.data, status=status.HTTP_201_CREATED, headers=headers)
        except Exception:
            return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        data = request.data or {}
        try:
            fetch_proc('server3', 'SELECT sp_vattu_update(%s,%s,%s,%s)', [
                pk, data.get('TENVT'), data.get('DVT'), data.get('SoLuongTon')
            ])
            try:
                rows = fetch_proc('server3', 'SELECT * FROM sp_vattu_detail(%s)', [pk])
                if rows:
                    return Response(rows[0])
            except Exception:
                pass
        except Exception:
            return super().update(request, *args, **kwargs)
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        """
        Custom delete to avoid Django's deletion collector traversing cross-DB
        relations (CTDDH/CTPN/CTPX) which do not exist on server3.

        Policy: If material is referenced in any transactional table in
        server1 or server2, block deletion. Otherwise, do a raw SQL delete on
        server3 to bypass collector.
        """
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk', None)
        if pk is None:
            return Response({"detail": "Thiếu mã vật tư"}, status=status.HTTP_400_BAD_REQUEST)

        # Prefer SP counts per shard; fallback ORM if SP not available
        total_refs = 0
        for alias in ['server1', 'server2']:
            try:
                rows = fetch_proc(alias, 'SELECT * FROM sp_vattu_ref_counts(%s)', [pk])
                # Expect either one row with total_count or rows with key 'count'
                if rows:
                    row = rows[0]
                    total_refs += int(row.get('total_count') or row.get('count') or 0)
                else:
                    # If SP returns empty, treat as zero
                    total_refs += 0
            except Exception:
                # Fallback ORM per alias
                def safe_count(model):
                    try:
                        return model.objects.using(alias).filter(MAVT=pk).count()
                    except (ProgrammingError, OperationalError):
                        return 0
                total_refs += safe_count(CTDDH) + safe_count(CTPN) + safe_count(CTPX)

        if total_refs > 0:
            return Response({
                "detail": "Không thể xóa vật tư vì đang được tham chiếu trong chứng từ."
            }, status=status.HTTP_400_BAD_REQUEST)

        # Prefer SP delete; fallback raw delete if SP missing
        try:
            fetch_proc('server3', 'SELECT sp_vattu_delete(%s)', [pk])
        except Exception:
            table = VatTu._meta.db_table  # "VatTu"
            with connections['server3'].cursor() as cur:
                cur.execute(f'DELETE FROM "{table}" WHERE "MAVT" = %s', [pk])
        return Response(status=status.HTTP_204_NO_CONTENT)

    def perform_destroy(self, instance):
        """If DRF calls the default destroy path, use the same safe deletion."""
        pk = getattr(instance, 'pk', None) or getattr(instance, 'MAVT', None)
        if not pk:
            return
        # Cross-shard reference checks (tolerate shards not yet migrated)
        def safe_count(alias, model):
            try:
                return model.objects.using(alias).filter(MAVT=pk).count()
            except (ProgrammingError, OperationalError):
                return 0
        ref_counts = (
            safe_count('server1', CTDDH) + safe_count('server1', CTPN) + safe_count('server1', CTPX) +
            safe_count('server2', CTDDH) + safe_count('server2', CTPN) + safe_count('server2', CTPX)
        )
        if ref_counts > 0:
            raise ValueError('Không thể xóa vật tư vì đang được tham chiếu trong chứng từ.')
        table = VatTu._meta.db_table
        with connections['server3'].cursor() as cur:
            cur.execute(f'DELETE FROM "{table}" WHERE "MAVT" = %s', [pk])


class DatHangViewSet(viewsets.ModelViewSet):
    queryset = DatHang.objects.all()
    serializer_class = DatHangSerializer
    permission_classes = [RolePermission]

    def list(self, request, *args, **kwargs):
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            rows = fetch_proc(alias, 'SELECT * FROM sp_dathang_list()', [])
            return Response(rows)
        except Exception:
            return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        if not pk:
            return Response({'detail': 'Thiếu mã đơn đặt hàng'}, status=status.HTTP_400_BAD_REQUEST)
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            rows = fetch_proc(alias, 'SELECT * FROM sp_dathang_detail(%s)', [pk])
            if rows:
                return Response(rows[0])
            return Response({'detail': 'Không tìm thấy'}, status=status.HTTP_404_NOT_FOUND)
        except Exception:
            return super().retrieve(request, *args, **kwargs)

    @action(detail=True, methods=["get"], url_path="details")
    def details(self, request, pk=None):
        dathang = self.get_object()
        # Prefer SP on transactional shard determined by active branch
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            rows = fetch_proc(alias, 'SELECT * FROM sp_ctddh_by_ddh(%s)', [getattr(dathang, 'pk', pk)])
            if rows:
                return Response(rows)
        except Exception:
            pass
        qs = CTDDH.objects.filter(MasoDDH=dathang)
        return Response(CTDDHSerializer(qs, many=True).data)


class PhieuNhapViewSet(viewsets.ModelViewSet):
    queryset = PhieuNhap.objects.all()
    serializer_class = PhieuNhapSerializer
    permission_classes = [RolePermission]

    def list(self, request, *args, **kwargs):
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            rows = fetch_proc(alias, 'SELECT * FROM sp_phieunhap_list()', [])
            return Response(rows)
        except Exception:
            return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        if not pk:
            return Response({'detail': 'Thiếu mã phiếu nhập'}, status=status.HTTP_400_BAD_REQUEST)
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            rows = fetch_proc(alias, 'SELECT * FROM sp_phieunhap_detail(%s)', [pk])
            if rows:
                return Response(rows[0])
            return Response({'detail': 'Không tìm thấy'}, status=status.HTTP_404_NOT_FOUND)
        except Exception:
            return super().retrieve(request, *args, **kwargs)

    @action(detail=True, methods=["get"], url_path="details")
    def details(self, request, pk=None):
        pn = self.get_object()
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            rows = fetch_proc(alias, 'SELECT * FROM sp_ctpn_by_pn(%s)', [getattr(pn, 'pk', pk)])
            if rows:
                return Response(rows)
        except Exception:
            pass
        qs = CTPN.objects.filter(MAPN=pn)
        return Response(CTPNSerializer(qs, many=True).data)

    def update(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        data = request.data or {}
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            fetch_proc(alias, 'SELECT sp_phieunhap_update(%s,%s,%s,%s)', [
                pk, data.get('MasoDDH'), data.get('MANV'), data.get('MAKHO')
            ])
            rows = fetch_proc(alias, 'SELECT * FROM sp_phieunhap_detail(%s)', [pk])
            if rows:
                return Response(rows[0])
        except Exception:
            return super().update(request, *args, **kwargs)
        instance = self.get_object()
        ser = self.get_serializer(instance)
        return Response(ser.data)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            fetch_proc(alias, 'SELECT sp_phieunhap_delete(%s)', [pk])
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Exception:
            return super().destroy(request, *args, **kwargs)


class PhieuXuatViewSet(viewsets.ModelViewSet):
    queryset = PhieuXuat.objects.all()
    serializer_class = PhieuXuatSerializer
    permission_classes = [RolePermission]

    def list(self, request, *args, **kwargs):
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            rows = fetch_proc(alias, 'SELECT * FROM sp_phieuxuat_list()', [])
            return Response(rows)
        except Exception:
            return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        if not pk:
            return Response({'detail': 'Thiếu mã phiếu xuất'}, status=status.HTTP_400_BAD_REQUEST)
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            rows = fetch_proc(alias, 'SELECT * FROM sp_phieuxuat_detail(%s)', [pk])
            if rows:
                return Response(rows[0])
            return Response({'detail': 'Không tìm thấy'}, status=status.HTTP_404_NOT_FOUND)
        except Exception:
            return super().retrieve(request, *args, **kwargs)

    @action(detail=True, methods=["get"], url_path="details")
    def details(self, request, pk=None):
        px = self.get_object()
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            rows = fetch_proc(alias, 'SELECT * FROM sp_ctpx_by_px(%s)', [getattr(px, 'pk', pk)])
            if rows:
                return Response(rows)
        except Exception:
            pass
        qs = CTPX.objects.filter(MAPX=px)
        return Response(CTPXSerializer(qs, many=True).data)

    def update(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        data = request.data or {}
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            fetch_proc(alias, 'SELECT sp_phieuxuat_update(%s,%s,%s,%s)', [
                pk, data.get('HOTENKH'), data.get('MANV'), data.get('MAKHO')
            ])
            rows = fetch_proc(alias, 'SELECT * FROM sp_phieuxuat_detail(%s)', [pk])
            if rows:
                return Response(rows[0])
        except Exception:
            return super().update(request, *args, **kwargs)
        instance = self.get_object()
        ser = self.get_serializer(instance)
        return Response(ser.data)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        pk = kwargs.get(self.lookup_field, None) or kwargs.get('pk')
        alias = 'server2' if (get_active_branch() == 'CN2') else 'server1'
        try:
            fetch_proc(alias, 'SELECT sp_phieuxuat_delete(%s)', [pk])
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Exception:
            return super().destroy(request, *args, **kwargs)


class HealthRoutingViewSet(viewsets.ViewSet):
    def _resolve_active_branch_post_auth(self, request):
        """
        Ensure active branch is computed AFTER DRF authentication (e.g., JWT),
        since Django middleware runs before DRF auth and request.user may be Anonymous.
        This mirrors the logic in ActiveBranchMiddleware for ChiNhanh/User.
        """
        user = getattr(request, 'user', None)
        branch = getattr(request, 'active_branch', None) or get_active_branch()
        if branch not in ("CN1", "CN2"):
            branch = "CN1"
        try:
            if getattr(user, 'is_authenticated', False):
                # CongTy/Admin keep chosen branch (header/session) as in middleware
                if getattr(user, 'groups', None) and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False)):
                    pass
                # ChiNhanh/User: lock to profile MACN from server3
                elif getattr(user, 'groups', None) and user.groups.filter(name__in=['ChiNhanh', 'User']).exists():
                    try:
                        profile = UserProfile.objects.using('server3').select_related('MACN').get(user=user)
                        if profile.MACN:
                            code = str(getattr(profile.MACN, 'MACN', '') or '').strip().upper()
                            if code in {"CN1", "CN2"}:
                                branch = code
                                try:
                                    request.session['active_branch'] = branch
                                except Exception:
                                    pass
                    except UserProfile.DoesNotExist:
                        pass
        finally:
            # Persist to router and request
            set_active_branch(branch)
            request.active_branch = branch
        return branch

    # -------- Stored Procedure helper --------
    def _fetch_proc(self, alias: str, sql: str, params=None):
        """
        Execute a stored procedure (or SQL function) and return list of dicts.
        Accepts either 'CALL proc(%s, ...)' where the proc itself RETURNS a refcursor
        or SELECT from a function like 'SELECT * FROM proc(%s, ...)'. We assume
        the latter style. On error, raise to allow caller to fallback to ORM.
        """
        params = params or []
        with connections[alias].cursor() as cur:
            cur.execute(sql, params)
            # Expect a tabular result
            cols = [c[0] for c in cur.description] if cur.description else []
            rows = cur.fetchall() if cur.description else []
            return [dict(zip(cols, r)) for r in rows]
    def list(self, request):
        # Provide a basic listing for the router base endpoint
        return self.status(request)

    @action(detail=False, methods=["get"], url_path="status")
    def status(self, request):
        self._resolve_active_branch_post_auth(request)
        from django.db import connections
        statuses = {}
        for name in ["server1", "server2", "server3", "default"]:
            try:
                with connections[name].cursor() as cur:
                    cur.execute("SELECT 1")
                statuses[name] = "OK"
            except Exception as e:
                statuses[name] = f"ERROR: {e}"
        branch = getattr(request, "active_branch", None)
        return Response({"active_branch": branch, "databases": statuses})

    @action(detail=False, methods=["get"], url_path="me")
    def me(self, request):
        self._resolve_active_branch_post_auth(request)
        user = request.user
        groups = []
        if getattr(user, 'is_authenticated', False):
            groups = list(user.groups.values_list('name', flat=True))
        branch = getattr(request, 'active_branch', None)
        return Response({
            "username": getattr(user, 'username', None),
            "groups": groups,
            "active_branch": branch,
            "is_admin": ('Admin' in groups) or getattr(user, 'is_superuser', False),
            "is_congty": 'CongTy' in groups,
            "is_chinhanh": 'ChiNhanh' in groups,
            "is_user": 'User' in groups,
        })

    @action(detail=False, methods=["post"], url_path="set-branch")
    def set_branch(self, request):
        self._resolve_active_branch_post_auth(request)
        # Only CongTy can change active branch arbitrarily
        user = request.user
        if not (user and getattr(user, 'is_authenticated', False) and getattr(user, 'groups', None) and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False))):
            return Response({"detail": "Chỉ nhóm CongTy được phép đổi chi nhánh hoạt động."}, status=status.HTTP_403_FORBIDDEN)
        # Persist chosen branch in session; middleware will pick it up if header absent
        macn = request.data.get('branch')
        if macn not in ('CN1', 'CN2'):
            return Response({"detail": "branch phải là CN1 hoặc CN2"}, status=status.HTTP_400_BAD_REQUEST)
        request.session['active_branch'] = macn
        return Response({"active_branch": macn})


class ReportsViewSet(viewsets.ViewSet):
    """
    Reporting endpoints.
    - employees: return list of employees ordered by TEN asc, HO asc.
      Branch selection:
        * CongTy/Admin: may specify ?branch=CN1|CN2, default to current active branch if not provided.
        * ChiNhanh/User: forced to their resolved branch (from profile/active).
    """

    def _resolve_branch_for_report(self, request):
        # start from current or default
        branch = getattr(request, 'active_branch', None) or get_active_branch() or 'CN1'
        user = getattr(request, 'user', None)
        chosen = request.query_params.get('branch')
        if chosen:
            chosen = chosen.strip().upper()
        # DRF auth already executed, so we can trust request.user
        if getattr(user, 'is_authenticated', False):
            groups = set(getattr(user, 'groups', None).values_list('name', flat=True)) if getattr(user, 'groups', None) else set()
            if ('CongTy' in groups) or ('Admin' in groups) or getattr(user, 'is_superuser', False):
                if chosen in {'CN1', 'CN2'}:
                    branch = chosen
            else:
                # ChiNhanh/User: respect request.active_branch that middleware/view set earlier
                if branch not in {'CN1', 'CN2'}:
                    branch = 'CN1'
        if branch not in {'CN1', 'CN2'}:
            branch = 'CN1'
        set_active_branch(branch)
        request.active_branch = branch
        return branch

    @action(detail=False, methods=["get"], url_path="employees")
    def employees(self, request):
        from .models import NhanVien
        branch = self._resolve_branch_for_report(request)
        # Try stored procedure on server3
        data = []
        try:
            # Expect a function 'sp_nv_by_branch(macn)' returning tabular rows
            data = self._fetch_proc('server3', 'SELECT * FROM sp_nv_by_branch(%s)', [branch])
        except Exception:
            # Fallback ORM
            qs = (
                NhanVien.objects.using('server3')
                .filter(MACN__MACN=branch)
                .order_by('TEN', 'HO')
            )
            data = list(qs.values('MANV', 'HO', 'TEN', 'DIACHI', 'NGAYSINH', 'LUONG', 'MACN'))
        resp = Response({
            'branch': branch,
            'count': len(data),
            'results': data,
        })
        try:
            resp['X-Active-Branch'] = branch
        except Exception:
            pass
        return resp

    @action(detail=False, methods=["get"], url_path="materials")
    def materials(self, request):
        """
        List all materials for the entire company, ordered by TENVT asc.
        Always read from reference database server3; no branch filtering.
        """
        from .models import VatTu
        # Try stored procedure
        try:
            data = self._fetch_proc('server3', 'SELECT * FROM sp_vattu_all()', [])
        except Exception:
            qs = VatTu.objects.using('server3').all().order_by('TENVT')
            data = list(qs.values('MAVT', 'TENVT', 'DVT', 'SoLuongTon'))
        return Response({
            'count': len(data),
            'results': data,
        })

    @action(detail=False, methods=["get"], url_path="monthly-io")
    def monthly_io(self, request):
        """
        Bảng kê chi tiết số lượng – trị giá hàng nhập hoặc xuất theo từng tháng
        trong khoảng thời gian chọn. Role rules:
        - ChiNhanh/User: dữ liệu thuộc chi nhánh của user
        - CongTy/Admin: dữ liệu tổng hợp của 2 chi nhánh (gộp server1 + server2)

        Query params:
        - type: 'in' | 'out'
        - from: 'YYYY-MM' (inclusive, default: 1900-01)
        - to:   'YYYY-MM' (inclusive, default: 2100-12)
        Returns: [{ year, month, MAVT, TENVT, total_qty, total_value }]
        """
        import datetime as dt
        from .models import CTPN, PhieuNhap, CTPX, PhieuXuat, VatTu

        io_type = (request.query_params.get('type') or 'in').strip().lower()
        y_from, m_from = (request.query_params.get('from') or '1900-01').split('-')[:2]
        y_to, m_to = (request.query_params.get('to') or '2100-12').split('-')[:2]
        try:
            start_date = dt.date(int(y_from), int(m_from), 1)
            # Compute end of month for y_to-m_to by taking first day next month minus 1
            end_year = int(y_to) + (1 if int(m_to) == 12 else 0)
            end_month = 1 if int(m_to) == 12 else int(m_to) + 1
            end_date = dt.date(end_year, end_month, 1) - dt.timedelta(days=1)
        except Exception:
            return Response({"detail": "from/to phải dạng YYYY-MM"}, status=status.HTTP_400_BAD_REQUEST)

        # Determine role and branch
        user = request.user
        is_congty = bool(getattr(user, 'is_authenticated', False) and getattr(user, 'groups', None) and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False)))
        branch = get_active_branch()
        if not is_congty:
            # Ensure branch is resolved for ChiNhanh/User
            if branch not in ('CN1', 'CN2'):
                # Try resolving from UserProfile on server3
                try:
                    from .models import UserProfile
                    profile = UserProfile.objects.using('server3').select_related('MACN').get(user=user)
                    code = str(getattr(getattr(profile, 'MACN', None), 'MACN', '') or '').strip().upper()
                    if code in ('CN1', 'CN2'):
                        branch = code
                except Exception:
                    # Fallback default to CN1
                    branch = 'CN1'

        shard_stats = { 'server1': 0, 'server2': 0 }

        # For ChiNhanh/User, prefetch list of warehouse codes (MAKHO) for their branch from server3
        makho_list = None
        if not is_congty:
            try:
                from .models import Kho as KhoModel
                makho_list = list(KhoModel.objects.using('server3').filter(MACN__MACN=branch).values_list('MAKHO', flat=True))
            except Exception:
                makho_list = []

        def shard_query(alias: str):
            try:
                # Prefer stored procedures if available
                if io_type == 'in':
                    try:
                        # sp_monthly_in(io_branch, from, to) with io_branch nullable for CongTy
                        branch_param = None if is_congty else branch
                        rows = self._fetch_proc(alias, 'SELECT * FROM sp_monthly_in(%s, %s, %s)', [branch_param, start_date, end_date])
                        shard_stats[alias] = len(rows)
                        return rows
                    except Exception:
                        pass
                    # CTPN join PhieuNhap by MAPN; filter PN.NGAY in range and (branch via PN.MAKHO.MACN)
                    qs = (
                        CTPN.objects.using(alias)
                        .filter(MAPN__NGAY__range=(start_date, end_date))
                    )
                    if not is_congty:
                        # Avoid cross-DB join: filter by MAKHO code list
                        qs = qs.filter(MAPN__MAKHO__in=(makho_list or []))
                    agg = (
                        qs.annotate(year=ExtractYear('MAPN__NGAY'), month=ExtractMonth('MAPN__NGAY'))
                          .values('year', 'month', 'MAVT')
                          .annotate(
                              total_qty=Sum('SOLUONG'),
                              total_value=Sum(ExpressionWrapper(F('SOLUONG') * F('DONGIA'), output_field=FloatField())),
                          )
                    )
                else:
                    try:
                        branch_param = None if is_congty else branch
                        rows = self._fetch_proc(alias, 'SELECT * FROM sp_monthly_out(%s, %s, %s)', [branch_param, start_date, end_date])
                        shard_stats[alias] = len(rows)
                        return rows
                    except Exception:
                        pass
                    qs = (
                        CTPX.objects.using(alias)
                        .filter(MAPX__NGAY__range=(start_date, end_date))
                    )
                    if not is_congty:
                        qs = qs.filter(MAPX__MAKHO__in=(makho_list or []))
                    agg = (
                        qs.annotate(year=ExtractYear('MAPX__NGAY'), month=ExtractMonth('MAPX__NGAY'))
                          .values('year', 'month', 'MAVT')
                          .annotate(
                              total_qty=Sum('SOLUONG'),
                              total_value=Sum(ExpressionWrapper(F('SOLUONG') * F('DONGIA'), output_field=FloatField())),
                          )
                    )
                rows = list(agg)
                shard_stats[alias] = len(rows)
                return rows
            except Exception:
                return []

        results = []
        if is_congty:
            # Sum across server1 and server2 by (year, month, MAVT)
            tmp = {}
            for alias in ['server1', 'server2']:
                for row in shard_query(alias):
                    key = (row['year'], row['month'], row['MAVT'])
                    acc = tmp.get(key, {'year': row['year'], 'month': row['month'], 'MAVT': row['MAVT'], 'total_qty': 0, 'total_value': 0.0})
                    acc['total_qty'] = (acc['total_qty'] or 0) + (row.get('total_qty') or 0)
                    acc['total_value'] = float(acc.get('total_value') or 0) + float(row.get('total_value') or 0)
                    tmp[key] = acc
            results = list(tmp.values())
        else:
            # Only from the shard that corresponds to branch; but data split by both shards per business? Safer to merge both, filter by branch done above
            tmp = {}
            for alias in ['server1', 'server2']:
                for row in shard_query(alias):
                    key = (row['year'], row['month'], row['MAVT'])
                    acc = tmp.get(key, {'year': row['year'], 'month': row['month'], 'MAVT': row['MAVT'], 'total_qty': 0, 'total_value': 0.0})
                    acc['total_qty'] = (acc['total_qty'] or 0) + (row.get('total_qty') or 0)
                    acc['total_value'] = float(acc.get('total_value') or 0) + float(row.get('total_value') or 0)
                    tmp[key] = acc
            results = list(tmp.values())

        # Attach TENVT from server3
        mavts = list({r['MAVT'] for r in results if r.get('MAVT')})
        name_map = {}
        if mavts:
            try:
                name_map = {v['MAVT']: v['TENVT'] for v in VatTu.objects.using('server3').filter(MAVT__in=mavts).values('MAVT', 'TENVT')}
            except Exception:
                name_map = {}
        for r in results:
            r['TENVT'] = name_map.get(r['MAVT'])

        # Sort by year, month, TENVT
        results.sort(key=lambda x: (x.get('year') or 0, x.get('month') or 0, (x.get('TENVT') or '')))

        payload = {
            'type': io_type,
            'from': str(start_date)[:7],
            'to': str(end_date)[:7],
            'count': len(results),
            'results': results,
            'scope': 'all' if is_congty else branch,
            'shard_hits': shard_stats,
        }
        return Response(payload)

    @action(detail=False, methods=["get"], url_path="summary-io")
    def summary_io(self, request):
        """
        BẢNG TỔNG HỢP NHẬP XUẤT theo ngày trong khoảng thời gian.
        Params: from=YYYY-MM-DD, to=YYYY-MM-DD
        Role:
        - CongTy/Admin: tổng hợp cả 2 chi nhánh
        - ChiNhanh/User: chỉ dữ liệu thuộc chi nhánh của user (lọc theo MAKHO list từ server3)
        Returns: {
          from, to,
          results: [ { date, import_amount, import_percent, export_amount, export_percent } ],
          total_import, total_export
        }
        """
        import datetime as dt
        from .models import CTPN, CTPX, Kho as KhoModel
        d_from = request.query_params.get('from') or '1900-01-01'
        d_to = request.query_params.get('to') or '2100-12-31'
        try:
            start_date = dt.datetime.strptime(d_from, '%Y-%m-%d').date()
            end_date = dt.datetime.strptime(d_to, '%Y-%m-%d').date()
        except Exception:
            return Response({"detail": "from/to phải dạng YYYY-MM-DD"}, status=status.HTTP_400_BAD_REQUEST)

        # Role and branch
        user = request.user
        is_congty = bool(getattr(user, 'is_authenticated', False) and getattr(user, 'groups', None) and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False)))
        branch = get_active_branch()
        makho_list = None
        if not is_congty:
            if branch not in ('CN1', 'CN2'):
                # Resolve from profile
                try:
                    from .models import UserProfile
                    profile = UserProfile.objects.using('server3').select_related('MACN').get(user=user)
                    code = str(getattr(getattr(profile, 'MACN', None), 'MACN', '') or '').strip().upper()
                    if code in ('CN1', 'CN2'):
                        branch = code
                except Exception:
                    branch = 'CN1'
            try:
                makho_list = list(KhoModel.objects.using('server3').filter(MACN__MACN=branch).values_list('MAKHO', flat=True))
            except Exception:
                makho_list = []

        # Aggregate per day per shard
        daily = {}
        def add_day(d: str, imp: float, exp: float):
            row = daily.get(d)
            if not row:
                row = {'date': d, 'import_amount': 0.0, 'export_amount': 0.0}
                daily[d] = row
            row['import_amount'] += float(imp or 0)
            row['export_amount'] += float(exp or 0)

        from django.db.models.functions import TruncDate
        for alias in ['server1', 'server2']:
            # Nhập amounts per day
            try:
                # Try stored procedure: sp_daily_import(from, to, branch_or_null)
                try:
                    branch_param = None if is_congty else branch
                    rows = self._fetch_proc(alias, 'SELECT * FROM sp_daily_import(%s, %s, %s)', [start_date, end_date, branch_param])
                    for r in rows:
                        add_day(str(r.get('day') or r.get('date')), r.get('amount') or 0, 0)
                except Exception:
                    qn = CTPN.objects.using(alias).filter(MAPN__NGAY__range=(start_date, end_date))
                    if not is_congty:
                        qn = qn.filter(MAPN__MAKHO__in=(makho_list or []))
                    aggn = (
                        qn.annotate(day=TruncDate('MAPN__NGAY'))
                          .values('day')
                          .annotate(amount=Sum(ExpressionWrapper(F('SOLUONG') * F('DONGIA'), output_field=FloatField())))
                    )
                    for r in aggn:
                        add_day(str(r['day']), r.get('amount') or 0, 0)
            except Exception:
                pass
            # Xuất amounts per day
            try:
                try:
                    branch_param = None if is_congty else branch
                    rows = self._fetch_proc(alias, 'SELECT * FROM sp_daily_export(%s, %s, %s)', [start_date, end_date, branch_param])
                    for r in rows:
                        add_day(str(r.get('day') or r.get('date')), 0, r.get('amount') or 0)
                except Exception:
                    qx = CTPX.objects.using(alias).filter(MAPX__NGAY__range=(start_date, end_date))
                    if not is_congty:
                        qx = qx.filter(MAPX__MAKHO__in=(makho_list or []))
                    aggx = (
                        qx.annotate(day=TruncDate('MAPX__NGAY'))
                          .values('day')
                          .annotate(amount=Sum(ExpressionWrapper(F('SOLUONG') * F('DONGIA'), output_field=FloatField())))
                    )
                    for r in aggx:
                        add_day(str(r['day']), 0, r.get('amount') or 0)
            except Exception:
                pass

        # Compute totals and percentages
        rows = list(daily.values())
        rows.sort(key=lambda x: x['date'])
        total_import = sum(x['import_amount'] for x in rows)
        total_export = sum(x['export_amount'] for x in rows)
        for x in rows:
            x['import_percent'] = (x['import_amount'] / total_import * 100.0) if total_import else 0.0
            x['export_percent'] = (x['export_amount'] / total_export * 100.0) if total_export else 0.0

        return Response({
            'from': str(start_date),
            'to': str(end_date),
            'results': rows,
            'total_import': total_import,
            'total_export': total_export,
            'scope': 'all' if is_congty else branch,
        })

    @action(detail=False, methods=["get"], url_path="orders-no-receipts")
    def orders_no_receipts(self, request):
        """
        Danh sách các đơn đặt hàng chưa có phiếu nhập.
        Output rows:
        - MasoDDH, NgayLap, NhaCC, HoTenNhanVien, TenVatTu, SoLuongDat, DonGia

        Role:
        - ChiNhanh/User: chỉ dữ liệu chi nhánh của user
        - CongTy/Admin: tổng hợp cả 2 chi nhánh
        """
        from .models import DatHang, CTDDH, PhieuNhap, NhanVien, VatTu

        # Determine role and branch
        user = request.user
        is_congty = bool(getattr(user, 'is_authenticated', False) and getattr(user, 'groups', None) and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False)))
        branch = get_active_branch()
        if not is_congty and branch not in ('CN1', 'CN2'):
            branch = 'CN1'

        def shard_rows(alias: str):
            try:
                # Try stored procedure first: sp_orders_no_receipts(branch_or_null)
                try:
                    branch_param = None if is_congty else branch
                    return self._fetch_proc(alias, 'SELECT * FROM sp_orders_no_receipts(%s)', [branch_param])
                except Exception:
                    pass
                dh_qs = DatHang.objects.using(alias).all()
                if not is_congty:
                    # filter by branch using related warehouse's branch
                    dh_qs = dh_qs.filter(MAKHO__MACN__MACN=branch)
                # exclude orders that have any receipt (PhieuNhap) referencing them
                pn_masoddh = PhieuNhap.objects.using(alias).values('MasoDDH')
                dh_qs = dh_qs.exclude(MasoDDH__in=pn_masoddh)

                masters = list(dh_qs.values('MasoDDH', 'NGAY', 'NhaCC', 'MANV'))
                if not masters:
                    return []
                order_ids = [m['MasoDDH'] for m in masters]
                details = list(CTDDH.objects.using(alias).filter(MasoDDH__in=order_ids).values('MasoDDH', 'MAVT', 'SOLUONG', 'DONGIA'))
                # maps
                master_map = {m['MasoDDH']: m for m in masters}
                manvs = list({m['MANV'] for m in masters if m.get('MANV') is not None})
                mavts = list({d['MAVT'] for d in details if d.get('MAVT')})
                name_nv = {}
                name_vt = {}
                if manvs:
                    try:
                        name_nv = {r['MANV']: (r['HO'] + ' ' + r['TEN']).strip() for r in NhanVien.objects.using('server3').filter(MANV__in=manvs).values('MANV', 'HO', 'TEN')}
                    except Exception:
                        name_nv = {}
                if mavts:
                    try:
                        name_vt = {r['MAVT']: r['TENVT'] for r in VatTu.objects.using('server3').filter(MAVT__in=mavts).values('MAVT', 'TENVT')}
                    except Exception:
                        name_vt = {}

                rows = []
                for d in details:
                    m = master_map.get(d['MasoDDH'])
                    if not m:
                        continue
                    rows.append({
                        'MasoDDH': d['MasoDDH'],
                        'NgayLap': m.get('NGAY'),
                        'NhaCC': m.get('NhaCC'),
                        'HoTenNhanVien': name_nv.get(m.get('MANV')), 
                        'TenVatTu': name_vt.get(d.get('MAVT')),
                        'SoLuongDat': d.get('SOLUONG'),
                        'DonGia': d.get('DONGIA'),
                    })
                return rows
            except Exception:
                return []

        results = []
        if is_congty:
            for alias in ['server1', 'server2']:
                results.extend(shard_rows(alias))
        else:
            # Pull from both shards, but dh_qs filtered by branch above ensures only this branch
            for alias in ['server1', 'server2']:
                results.extend(shard_rows(alias))

        # Sort by order date asc then MasoDDH asc
        results.sort(key=lambda r: (str(r.get('NgayLap') or ''), r.get('MasoDDH') or ''))
        return Response({
            'count': len(results),
            'results': results,
        })

    @action(detail=False, methods=["get"], url_path="employee-activity")
    def employee_activity(self, request):
        """
        Báo cáo tình hình hoạt động của 1 nhân viên trong 1 khoảng thời gian, nhóm theo tháng.
        Query: manv (required), from (YYYY-MM-DD), to (YYYY-MM-DD)
        Role:
        - CongTy/Admin: tổng hợp từ cả 2 chi nhánh
        - ChiNhanh/User: chỉ dữ liệu kho thuộc chi nhánh của user (theo MAKHO list)
        Output:
        {
          manv, employee_name, from, to, generated_on,
          sections: [ { year, month, items: [ { date, so_phieu, loai, khachhang, tenvt, soluong, dongia, trigia } ], subtotal_qty, subtotal_value } ],
          grand_qty, grand_value
        }
        """
        import datetime as dt
        from .models import CTPN, PhieuNhap, CTPX, PhieuXuat, VatTu, NhanVien, Kho as KhoModel

        try:
            manv = int(request.query_params.get('manv'))
        except Exception:
            return Response({"detail": "Thiếu hoặc sai manv"}, status=status.HTTP_400_BAD_REQUEST)
        d_from = request.query_params.get('from') or '1900-01-01'
        d_to = request.query_params.get('to') or '2100-12-31'
        try:
            start_date = dt.datetime.strptime(d_from, '%Y-%m-%d').date()
            end_date = dt.datetime.strptime(d_to, '%Y-%m-%d').date()
        except Exception:
            return Response({"detail": "from/to phải dạng YYYY-MM-DD"}, status=status.HTTP_400_BAD_REQUEST)

        # Role and branch
        user = request.user
        is_congty = bool(getattr(user, 'is_authenticated', False) and getattr(user, 'groups', None) and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False)))
        branch = get_active_branch()
        makho_list = None
        if not is_congty:
            # Resolve branch from user profile if needed
            if branch not in ('CN1', 'CN2'):
                try:
                    from .models import UserProfile
                    profile = UserProfile.objects.using('server3').select_related('MACN').get(user=user)
                    code = str(getattr(getattr(profile, 'MACN', None), 'MACN', '') or '').strip().upper()
                    if code in ('CN1', 'CN2'):
                        branch = code
                except Exception:
                    branch = 'CN1'
            try:
                makho_list = list(KhoModel.objects.using('server3').filter(MACN__MACN=branch).values_list('MAKHO', flat=True))
            except Exception:
                makho_list = []

        # Employee name from server3
        emp_name = None
        try:
            nv = NhanVien.objects.using('server3').filter(MANV=manv).values('HO', 'TEN').first()
            if nv:
                emp_name = f"{nv['HO']} {nv['TEN']}".strip()
        except Exception:
            pass

        # Build items from both import and export
        def shard_items(alias: str):
            rows = []
            # Nhap
            try:
                qn = CTPN.objects.using(alias).filter(
                    MAPN__NGAY__range=(start_date, end_date),
                    MAPN__MANV=manv,
                )
                if not is_congty:
                    qn = qn.filter(MAPN__MAKHO__in=(makho_list or []))
                # join supplier via MAPN__MasoDDH__NhaCC within shard
                for r in qn.values('MAPN__NGAY', 'MAPN__MAPN', 'MAVT', 'SOLUONG', 'DONGIA', 'MAPN__MasoDDH__NhaCC'):
                    rows.append({
                        'date': r['MAPN__NGAY'],
                        'so_phieu': r['MAPN__MAPN'],
                        'loai': 'Nhập',
                        'khachhang': r.get('MAPN__MasoDDH__NhaCC') or '',
                        'MAVT': r['MAVT'],
                        'soluong': r['SOLUONG'],
                        'dongia': r['DONGIA'],
                        'trigia': float(r['SOLUONG']) * float(r['DONGIA'] or 0),
                    })
            except Exception:
                pass
            # Xuat
            try:
                qx = CTPX.objects.using(alias).filter(
                    MAPX__NGAY__range=(start_date, end_date),
                    MAPX__MANV=manv,
                )
                if not is_congty:
                    qx = qx.filter(MAPX__MAKHO__in=(makho_list or []))
                for r in qx.values('MAPX__NGAY', 'MAPX__MAPX', 'MAVT', 'SOLUONG', 'DONGIA', 'MAPX__HOTENKH'):
                    rows.append({
                        'date': r['MAPX__NGAY'],
                        'so_phieu': r['MAPX__MAPX'],
                        'loai': 'Xuất',
                        'khachhang': r.get('MAPX__HOTENKH') or '',
                        'MAVT': r['MAVT'],
                        'soluong': r['SOLUONG'],
                        'dongia': r['DONGIA'],
                        'trigia': float(r['SOLUONG']) * float(r['DONGIA'] or 0),
                    })
            except Exception:
                pass
            return rows

        items = []
        # Try stored procedure per shard: sp_employee_activity(manv, from, to, branch_or_null)
        branch_param = None if is_congty else branch
        for alias in ['server1', 'server2']:
            try:
                rows = self._fetch_proc(alias, 'SELECT * FROM sp_employee_activity(%s, %s, %s, %s)', [manv, start_date, end_date, branch_param])
                # Expect rows: date, so_phieu, loai, khachhang, MAVT, soluong, dongia, trigia
                items.extend(rows)
            except Exception:
                items.extend(shard_items(alias))

        # Attach TENVT from server3
        mavts = list({it['MAVT'] for it in items})
        name_map = {}
        if mavts:
            try:
                name_map = {v['MAVT']: v['TENVT'] for v in VatTu.objects.using('server3').filter(MAVT__in=mavts).values('MAVT', 'TENVT')}
            except Exception:
                name_map = {}
        for it in items:
            it['tenvt'] = name_map.get(it['MAVT'])

        # Group by month
        sections_map = {}
        grand_qty = 0
        grand_value = 0.0
        for it in items:
            d = it['date']
            try:
                year = d.year
                month = d.month
            except Exception:
                # date as string
                dtp = dt.datetime.strptime(str(d), '%Y-%m-%d').date()
                year, month = dtp.year, dtp.month
            key = (year, month)
            sec = sections_map.get(key)
            if not sec:
                sec = {'year': year, 'month': month, 'items': [], 'subtotal_qty': 0, 'subtotal_value': 0.0}
                sections_map[key] = sec
            sec['items'].append(it)
            sec['subtotal_qty'] += it.get('soluong') or 0
            sec['subtotal_value'] += it.get('trigia') or 0.0
            grand_qty += it.get('soluong') or 0
            grand_value += it.get('trigia') or 0.0

        sections = sorted(sections_map.values(), key=lambda s: (s['year'], s['month']))

        payload = {
            'manv': manv,
            'employee_name': emp_name,
            'from': str(start_date),
            'to': str(end_date),
            'generated_on': str(dt.date.today()),
            'sections': sections,
            'grand_qty': grand_qty,
            'grand_value': grand_value,
        }
        return Response(payload)
