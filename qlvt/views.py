from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.contrib.auth.models import Group
from django.db import connections
from django.db.utils import ProgrammingError, OperationalError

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


class ChiNhanhViewSet(viewsets.ModelViewSet):
    queryset = ChiNhanh.objects.all()
    serializer_class = ChiNhanhSerializer


class NhanVienViewSet(viewsets.ModelViewSet):
    queryset = NhanVien.objects.all()
    serializer_class = NhanVienSerializer
    permission_classes = [RolePermission]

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
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        """
        Soft-delete NhanVien by setting TRANGTHAIXOA=True on server3.
        This avoids cross-database cascading checks that can fail
        because transactional tables (DatHang/PhieuNhap/PhieuXuat) live
        on server1/server2 and the relation traversal may target the wrong DB.
        """
        instance = self.get_object()  # fetched from server3 via queryset
        instance.TRANGTHAIXOA = True
        # Ensure save happens on server3 explicitly
        instance.save(using='server3', update_fields=['TRANGTHAIXOA'])
        return Response(status=status.HTTP_204_NO_CONTENT)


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
        serializer.save()


class VatTuViewSet(viewsets.ModelViewSet):
    queryset = VatTu.objects.all()
    serializer_class = VatTuSerializer
    permission_classes = [RolePermission]

    def get_queryset(self):
        # Ensure reads for VatTu always query server3
        return super().get_queryset().using('server3')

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

        # Check references across shards (tolerate shards not yet migrated)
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
            return Response({
                "detail": "Không thể xóa vật tư vì đang được tham chiếu trong chứng từ."
            }, status=status.HTTP_400_BAD_REQUEST)

        # Raw delete on server3 to bypass collector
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

    @action(detail=True, methods=["get"], url_path="details")
    def details(self, request, pk=None):
        dathang = self.get_object()
        qs = CTDDH.objects.filter(MasoDDH=dathang)
        return Response(CTDDHSerializer(qs, many=True).data)


class PhieuNhapViewSet(viewsets.ModelViewSet):
    queryset = PhieuNhap.objects.all()
    serializer_class = PhieuNhapSerializer
    permission_classes = [RolePermission]

    @action(detail=True, methods=["get"], url_path="details")
    def details(self, request, pk=None):
        pn = self.get_object()
        qs = CTPN.objects.filter(MAPN=pn)
        return Response(CTPNSerializer(qs, many=True).data)


class PhieuXuatViewSet(viewsets.ModelViewSet):
    queryset = PhieuXuat.objects.all()
    serializer_class = PhieuXuatSerializer
    permission_classes = [RolePermission]

    @action(detail=True, methods=["get"], url_path="details")
    def details(self, request, pk=None):
        px = self.get_object()
        qs = CTPX.objects.filter(MAPX=px)
        return Response(CTPXSerializer(qs, many=True).data)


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
        # Query employees from reference DB (server3) filtered by selected branch
        qs = (
            NhanVien.objects.using('server3')
            .filter(MACN__MACN=branch)
            .order_by('TEN', 'HO')
        )
        data = list(
            qs.values('MANV', 'HO', 'TEN', 'DIACHI', 'NGAYSINH', 'LUONG', 'MACN')
        )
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
