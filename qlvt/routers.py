# Database router for QLVT multi-database setup
# - Reference data (ChiNhanh, NhanVien, Kho, VatTu) -> server3
# - Transactional data (DatHang, CTDDH, PhieuNhap, CTPN, PhieuXuat, CTPX) -> server1 or server2
#   selected by a thread-local active_branch variable (CN1 -> server1, CN2 -> server2)

from threading import local

_thread_locals = local()


def set_active_branch(branch_code: str):
    """
    Set current active branch code in thread-local storage.
    Expected values: 'CN1' or 'CN2'. Any other value defaults to server1.
    You can call this from a middleware based on the authenticated user's branch selection.
    """
    _thread_locals.active_branch = branch_code


def get_active_branch() -> str:
    return getattr(_thread_locals, 'active_branch', None)


class BranchRouter:
    app_label = 'qlvt'

    reference_models = {
        'chinhanh', 'nhanvien', 'kho', 'vattu'
    }
    transactional_models = {
        'dathang', 'ctddh', 'phieunhap', 'ctpn', 'phieuxuat', 'ctpx'
    }

    def db_for_read(self, model, **hints):
        if model._meta.app_label != self.app_label:
            return None
        model_name = model._meta.model_name
        if model_name in self.reference_models:
            return 'server3'
        if model_name in self.transactional_models:
            branch = get_active_branch()
            if branch == 'CN2':
                return 'server2'
            # Default to server1 if branch unknown or CN1
            return 'server1'
        return None

    def db_for_write(self, model, **hints):
        # Same routing as reads
        return self.db_for_read(model, **hints)

    def allow_relation(self, obj1, obj2, **hints):
        # Allow relations if both objects are in qlvt app
        if obj1._meta.app_label == self.app_label and obj2._meta.app_label == self.app_label:
            return True
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if app_label != self.app_label:
            return None
        # Place reference models only on server3 (and default for auth tables stays in 'default' which is server3)
        if model_name in self.reference_models:
            return db in {'server3', 'default'}
        # Place transactional models on server1 and server2 only
        if model_name in self.transactional_models:
            return db in {'server1', 'server2'}
        return None
