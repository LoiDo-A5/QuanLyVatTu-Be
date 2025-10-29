from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator


class ChiNhanh(models.Model):
    MACN = models.CharField(max_length=10, primary_key=True)
    ChiNhanh = models.CharField(max_length=100, unique=True)
    DIACHI = models.CharField(max_length=100, blank=True, null=True)
    SoDT = models.CharField(max_length=15, blank=True, null=True)

    class Meta:
        db_table = 'ChiNhanh'
        verbose_name = 'Chi nhánh'
        verbose_name_plural = 'Chi nhánh'

    def __str__(self):
        return f"{self.MACN} - {self.ChiNhanh}"


class NhanVien(models.Model):
    MANV = models.AutoField(primary_key=True)
    CMND = models.CharField(max_length=20)
    HO = models.CharField(max_length=40)
    TEN = models.CharField(max_length=10)
    DIACHI = models.CharField(max_length=100, blank=True, null=True)
    NGAYSINH = models.DateField(blank=True, null=True)
    LUONG = models.FloatField(validators=[MinValueValidator(4000000)])
    MACN = models.ForeignKey(ChiNhanh, on_delete=models.PROTECT, db_column='MACN')
    TRANGTHAIXOA = models.BooleanField(default=False)

    class Meta:
        db_table = 'NhanVien'
        constraints = [
            models.UniqueConstraint(fields=['CMND'], name='uq_nhanvien_cmnd'),
        ]

    def __str__(self):
        return f"{self.HO} {self.TEN}"


class Kho(models.Model):
    MAKHO = models.CharField(max_length=4, primary_key=True)
    TENKHO = models.CharField(max_length=30, unique=True)
    DIACHI = models.CharField(max_length=100, blank=True, null=True)
    MACN = models.ForeignKey(ChiNhanh, on_delete=models.PROTECT, db_column='MACN')

    class Meta:
        db_table = 'Kho'

    def __str__(self):
        return self.TENKHO


class VatTu(models.Model):
    MAVT = models.CharField(max_length=4, primary_key=True)
    TENVT = models.CharField(max_length=30, unique=True)
    DVT = models.CharField(max_length=15)
    SoLuongTon = models.IntegerField(validators=[MinValueValidator(0)], default=0)

    class Meta:
        db_table = 'VatTu'

    def __str__(self):
        return self.TENVT


class DatHang(models.Model):
    MasoDDH = models.CharField(max_length=8, primary_key=True)
    NGAY = models.DateField(auto_now_add=True)
    NhaCC = models.CharField(max_length=100)
    # Cross-database references: disable DB-level FK constraints
    MANV = models.ForeignKey(NhanVien, on_delete=models.PROTECT, db_column='MANV', db_constraint=False)
    MAKHO = models.ForeignKey(Kho, on_delete=models.PROTECT, db_column='MAKHO', db_constraint=False)

    class Meta:
        db_table = 'DatHang'


class CTDDH(models.Model): #Chi Tiết Đơn Đặt Hàng
    MasoDDH = models.ForeignKey(DatHang, on_delete=models.CASCADE, db_column='MasoDDH')
    # Cross-database reference to VatTu
    MAVT = models.ForeignKey(VatTu, on_delete=models.PROTECT, db_column='MAVT', db_constraint=False)
    SOLUONG = models.IntegerField(validators=[MinValueValidator(1)])
    DONGIA = models.FloatField(validators=[MinValueValidator(0.0000001)])

    class Meta:
        db_table = 'CTDDH'
        constraints = [
            models.UniqueConstraint(fields=['MasoDDH', 'MAVT'], name='pk_ctddh_maso_mavt'),
        ]


class PhieuNhap(models.Model):
    MAPN = models.CharField(max_length=8, primary_key=True)
    NGAY = models.DateField(auto_now_add=True)
    MasoDDH = models.OneToOneField(DatHang, on_delete=models.PROTECT, db_column='MasoDDH')
    # Cross-database references
    MANV = models.ForeignKey(NhanVien, on_delete=models.PROTECT, db_column='MANV', db_constraint=False)
    MAKHO = models.ForeignKey(Kho, on_delete=models.PROTECT, db_column='MAKHO', db_constraint=False)

    class Meta:
        db_table = 'PhieuNhap'


class CTPN(models.Model): #Chi Tiết Phiếu Nhập
    MAPN = models.ForeignKey(PhieuNhap, on_delete=models.CASCADE, db_column='MAPN')
    # Cross-database reference
    MAVT = models.ForeignKey(VatTu, on_delete=models.PROTECT, db_column='MAVT', db_constraint=False)
    SOLUONG = models.IntegerField(validators=[MinValueValidator(1)])
    DONGIA = models.FloatField(validators=[MinValueValidator(0.0)])

    class Meta:
        db_table = 'CTPN'
        constraints = [
            models.UniqueConstraint(fields=['MAPN', 'MAVT'], name='pk_ctpn_mapn_mavt'),
        ]


class PhieuXuat(models.Model):
    MAPX = models.CharField(max_length=8, primary_key=True)
    NGAY = models.DateField(auto_now_add=True)
    HOTENKH = models.CharField(max_length=100)
    # Cross-database references
    MANV = models.ForeignKey(NhanVien, on_delete=models.PROTECT, db_column='MANV', db_constraint=False)
    MAKHO = models.ForeignKey(Kho, on_delete=models.PROTECT, db_column='MAKHO', db_constraint=False)

    class Meta:
        db_table = 'PhieuXuat'


class CTPX(models.Model): #Chi Tiết Phiếu Xuất
    MAPX = models.ForeignKey(PhieuXuat, on_delete=models.CASCADE, db_column='MAPX')
    # Cross-database reference
    MAVT = models.ForeignKey(VatTu, on_delete=models.PROTECT, db_column='MAVT', db_constraint=False)
    SOLUONG = models.IntegerField(validators=[MinValueValidator(1)])
    DONGIA = models.FloatField(validators=[MinValueValidator(0.0)])

    class Meta:
        db_table = 'CTPX'
        constraints = [
            models.UniqueConstraint(fields=['MAPX', 'MAVT'], name='pk_ctpx_mapx_mavt'),
        ]


class UserProfile(models.Model):
    """
    Map Django auth User to a working branch (ChiNhanh).
    Used to lock branch for users in groups ChiNhanh/User.
    """
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    MACN = models.ForeignKey(ChiNhanh, on_delete=models.PROTECT, db_column='MACN')

    class Meta:
        db_table = 'UserProfile'

    def __str__(self):
        return f"{self.user.username} -> {self.MACN.MACN}"
