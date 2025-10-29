from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    ChiNhanhViewSet,
    NhanVienViewSet,
    KhoViewSet,
    VatTuViewSet,
    DatHangViewSet,
    PhieuNhapViewSet,
    PhieuXuatViewSet,
    HealthRoutingViewSet,
    ReportsViewSet,
)

router = DefaultRouter()
# Reference data (always server3)
router.register(r'chinhanh', ChiNhanhViewSet, basename='chinhanh')
router.register(r'nhanvien', NhanVienViewSet, basename='nhanvien')
router.register(r'kho', KhoViewSet, basename='kho')
router.register(r'vattu', VatTuViewSet, basename='vattu')
# Transactional (server1/server2 by X-Branch)
router.register(r'dathang', DatHangViewSet, basename='dathang')
router.register(r'phieunhap', PhieuNhapViewSet, basename='phieunhap')
router.register(r'phieuxuat', PhieuXuatViewSet, basename='phieuxuat')
# Health check
router.register(r'health', HealthRoutingViewSet, basename='health')
# Reports
router.register(r'reports', ReportsViewSet, basename='reports')

urlpatterns = [
    path('', include(router.urls)),
]
