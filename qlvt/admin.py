from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    UserProfile,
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


@admin.register(ChiNhanh)
class ChiNhanhAdmin(admin.ModelAdmin):
    list_display = ("MACN", "ChiNhanh", "DIACHI", "SoDT")
    search_fields = ("MACN", "ChiNhanh")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "MACN")
    search_fields = ("user__username", "user__email", "MACN__MACN", "MACN__ChiNhanh")
    list_filter = ("MACN",)
    autocomplete_fields = ("user", "MACN")


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = True
    fk_name = "user"
    autocomplete_fields = ("MACN",)
    extra = 0


# Attach UserProfile as inline to the User admin
User = get_user_model()
try:
    admin.site.unregister(User)
except admin.sites.NotRegistered:
    pass

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = [UserProfileInline]
    list_display = ("username", "email", "first_name", "last_name", "is_staff", "branch")

    def branch(self, obj):
        try:
            return getattr(getattr(obj, 'profile', None), 'MACN', None)
        except Exception:
            return None
    branch.short_description = "MACN"


# --- Reference models on server3 ---

@admin.register(NhanVien)
class NhanVienAdmin(admin.ModelAdmin):
    list_display = ("MANV", "HO", "TEN", "CMND", "MACN", "TRANGTHAIXOA")
    search_fields = ("MANV", "HO", "TEN", "CMND", "MACN__MACN")
    list_filter = ("MACN", "TRANGTHAIXOA")

    def get_queryset(self, request):
        return NhanVien.objects.using('server3').all()


@admin.register(Kho)
class KhoAdmin(admin.ModelAdmin):
    list_display = ("MAKHO", "TENKHO", "DIACHI", "MACN")
    search_fields = ("MAKHO", "TENKHO", "MACN__MACN")
    list_filter = ("MACN",)

    def get_queryset(self, request):
        return Kho.objects.using('server3').all()


@admin.register(VatTu)
class VatTuAdmin(admin.ModelAdmin):
    list_display = ("MAVT", "TENVT", "DVT", "SoLuongTon")
    search_fields = ("MAVT", "TENVT", "DVT")

    def get_queryset(self, request):
        return VatTu.objects.using('server3').all()


# --- Transactional models on server1/server2 by branch ---

def _using_txn_db(request):
    branch = getattr(request, 'active_branch', 'CN1') or 'CN1'
    return 'server2' if branch == 'CN2' else 'server1'


@admin.register(DatHang)
class DatHangAdmin(admin.ModelAdmin):
    list_display = ("MasoDDH", "NGAY", "NhaCC", "MANV_id", "MAKHO_id")
    search_fields = ("MasoDDH", "NhaCC")

    def get_queryset(self, request):
        return DatHang.objects.using(_using_txn_db(request)).all()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CTDDH)
class CTDDHAdmin(admin.ModelAdmin):
    list_display = ("MasoDDH_id", "MAVT_id", "SOLUONG", "DONGIA")
    search_fields = ("MasoDDH__MasoDDH", "MAVT__MAVT")

    def get_queryset(self, request):
        return CTDDH.objects.using(_using_txn_db(request)).all()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PhieuNhap)
class PhieuNhapAdmin(admin.ModelAdmin):
    list_display = ("MAPN", "NGAY", "MasoDDH_id", "MANV_id", "MAKHO_id")
    search_fields = ("MAPN", "MasoDDH__MasoDDH")

    def get_queryset(self, request):
        return PhieuNhap.objects.using(_using_txn_db(request)).all()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CTPN)
class CTPNAdmin(admin.ModelAdmin):
    list_display = ("MAPN_id", "MAVT_id", "SOLUONG", "DONGIA")
    search_fields = ("MAPN__MAPN", "MAVT__MAVT")

    def get_queryset(self, request):
        return CTPN.objects.using(_using_txn_db(request)).all()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PhieuXuat)
class PhieuXuatAdmin(admin.ModelAdmin):
    list_display = ("MAPX", "NGAY", "HOTENKH", "MANV_id", "MAKHO_id")
    search_fields = ("MAPX", "HOTENKH")

    def get_queryset(self, request):
        return PhieuXuat.objects.using(_using_txn_db(request)).all()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CTPX)
class CTPXAdmin(admin.ModelAdmin):
    list_display = ("MAPX_id", "MAVT_id", "SOLUONG", "DONGIA")
    search_fields = ("MAPX__MAPX", "MAVT__MAVT")

    def get_queryset(self, request):
        return CTPX.objects.using(_using_txn_db(request)).all()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
