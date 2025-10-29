from rest_framework.permissions import BasePermission, SAFE_METHODS
from django.contrib.auth.models import Group


class RolePermission(BasePermission):
    """
    Enforce role-based access:
    - CongTy: read-only on data endpoints (SAFE_METHODS only)
    - ChiNhanh: full CRUD on data endpoints
    - User: CRUD on data endpoints (no user management)

    Apply this permission on data ViewSets (NhanVien, Kho, VatTu, DatHang, PhieuNhap, PhieuXuat).
    Health/Report endpoints can use different rules.
    """

    def has_permission(self, request, view):
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated:
            # Let default authentication/permission handle anonymous if configured
            return False

        # Admins and superusers have full access
        if user.is_superuser or Group.objects.filter(user=user, name='Admin').exists():
            return True

        is_congty = Group.objects.filter(user=user, name='CongTy').exists()
        is_chinhanh = Group.objects.filter(user=user, name='ChiNhanh').exists()
        is_user = Group.objects.filter(user=user, name='User').exists()

        if is_congty:
            # CongTy: read-only on data endpoints
            return request.method in SAFE_METHODS

        # ChiNhanh and User: allow all data operations
        if is_chinhanh or is_user:
            return True

        # Unknown group: default deny
        return False
