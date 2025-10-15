ĐỀ TÀI MÔN  CƠ SỞ DỮ LIỆU PHÂN TÁN
Đề 2 . QUẢN LÝ NHẬP/XUẤT VẬT TƯ
Viết chương trình việc quản lý nhập/xuất vật tư của cửa hàng. 
Cho cơ sở dữ liệu QLVT, trong đó có các Table sau :
a.  Table ChiNhanh:
Field Name
Type
Constraint
MACN
nChar(10)
Primary key
ChiNhanh
nvarchar(100)
Unique
DIACHI
nvarchar(100)

SoDT
nVarchar(15)


b.  Table Nhanvien
Field Name
Type
Constraint
MANV
INT
Primary key
CMND
NVARCHAR(20)
 Not NULL
HO
nvarchar(40)
Not NULL
TEN
nvarchar(10)
Not NULL
DIACHI
nvarchar(100)

NGAYSINH
DateTime

LUONG
float
>=4000000
MACN
nChar(10)
FK
TRANGTHAIXOA
bit
Default :  false
c.  Table Kho:
Field Name
Type
Constraint
MAKHO
nChar(4)
Primary Key 
TENKHO
nvarchar(30)
Unique
DIACHI
nvarchar(100)

MACN
nChar(10)
FK
d. Table Vattu:
Field Name
Type
Constraint
MAVT
nChar(4)
Primary Key 
TENVT
nvarchar(30)
Unique
DVT
nvarchar(15)
Đơn vị tính
SoLuongTon
int
>=0
c. Table DatHang:
Field Name
Type
Constraint
MasoDDH
nChar(8)
Primary Key
NGAY
Date
Default : ngaøy hieän haønh GetDate()
NhaCC
Nvarchar(100)
Teân coâng ty, ñaïi lyù cung caáp haøng
MANV
int
Foreign key
MAKHO
nChar(4)
FK
d-Table CTDDH: chi tieát ñôn ñaët haøng
Field Name
Type
Properties
MasoDDH
nChar(8)
Foreign key
MAVT
nChar(4)
Foreign key
SOLUONG
int
>0
DONGIA
float
>0
Khoùa chính: MasoDDH +MAVT
e. Table PhieuNhap:
Field Name
Type
Constraint
MAPN
nChar(8)
Primary Key
NGAY
Date
Default: Getdate()
MasoDDH
nchar (8)
Foreign key, Unique
MANV
Int
Foreign key
MAKHO
nChar(4)
FK
f-Table CTPN: chi tieát phieáu nhaäp haøng
Field Name
Type
Properties
MAPN
nChar(8)
Foreign key
MAVT
nChar(4)
Foreign key
SOLUONG
int
>0
DONGIA
float
>=0
Khóa chính: MAPN +MAVT
g. Table PhieuXuat:
Field Name
Type
Constraint
MAPX
nChar(8)
Primary Key
NGAY
Date
Dafault: Getdate()
HOTENKH
nvarchar (100)
Hoï teân khaùch haøng
MANV
Int
Foreign key
MAKHO
nChar(4)
FK
h-Table CTPX: chi tieát phieáu xuất haøng
Field Name
Type
Properties
MAPX
nChar(8)
Foreign key
MAVT
nChar(4)
Foreign key
SOLUONG
int
>0
DONGIA
float
>=0
Khóa chính: MAPX +MAVT

Yêu cầu: 
Giả sử  công ty có  2 chi  nhánh: chi nhánh 1  (CN1), chi nhánh 2  (CN2) .
Phân tán cơ sở dữ liệu QLVT  ra làm 3 mảnh với điều kiện sau: 
        ◦ QLVT được đặt trên server1: chứa thông tin của các phiếu phát sinh thuộc chi nhánh 1.
        ◦ QLVT được đặt trên server2: chứa thông  tin của các phiếu phát sinh thuộc chi nhánh 2.
        ◦ QLVT được đặt trên server3: chứa thông tin  các nhân viên, kho của cả 2 chi nhánh 1 và 2. Server này dùng để tra cứu thông tin của nhân viên, kho của cả 2 chi nhánh

Viết chương trình tạo các Form và Report sau:

1. Lập các Form sau:
1.1. Nhập danh sách nhân viên : có các chức năng: Thêm, Xóa, Ghi, Undo, Reload, Chuyển chi nhánh , Thoát. Nhân viên thuộc chi nhánh nào thì chi nhánh đó nhập. Trên từng chi nhánh ta chỉ thấy được danh sách nhân viên thuộc chi nhánh đó.
1.2. Nhập danh mục vật tư: Thêm, Xóa, Ghi, Undo, Reload , Thoát. 
1.3. Nhập danh mục kho: Thêm, Xóa, Ghi, Undo, Reload , Thoát. Kho thuộc chi nhánh nào thì chi nhánh đó nhập. Trên từng chi nhánh ta chỉ thấy được danh sách Kho thuộc chi nhánh đó.
1.4. Đơn đặt hàng: trình bày form dưới dạng SubForm. Nhân viên thuộc chi nhánh nào thì lập đơn đặt hàng của chi nhánh đó. Trên từng chi nhánh ta chỉ thấy được danh sách các đơn đặt hàng của chi nhánh đó.
1.5.Phiếu nhập/xuất vật tư: trình bày form dưới dạng SubForm. Nhân viên thuộc chi nhánh nào thì nhập dữ liệu nhập/xuất của chi nhánh đó. Trên từng chi nhánh ta chỉ thấy được danh sách các phiếu nhập/xuất của chi nhánh đó.
Phiếu nhập hàng chỉ lập khi có đơn đặt hàng, và không cho nhập quá số lượng đã đặt trên các vật tư trong đơn đặt.
 
2. Phân quyền: Chương trình có 3 nhóm : Công ty , ChiNhanh, User
-  Nếu login thuộc nhóm CongTy thì login đó có thể chọn bất kỳ chi nhánh nào trong form để xem số liệu bằng cách chọn tên chi nhánh, và chỉ có các chức năng sau:

 + Chỉ có thể xem dữ liệu của phân mảnh tương ứng.
 	 + Xem được các báo cáo.
	 + Tạo login thuộc nhóm Congty
-  Nếu login thuộc nhóm ChiNhanh thì chỉ cho phép toàn quyền làm việc trên chi nhánh đó , không được log vào chi nhánh khác ; Tạo login thuộc nhóm ChiNhanh, User .
- Nếu login thuộc nhóm User thì chỉ được quyền cập nhật dữ liệu, không được tạo tài khoản mới cho hệ thống.
Chương trình cho phép ta tạo các login, password cho các nhân viên và cho login này làm việc với 1 nhóm quyền. Căn cứ vào quyền này: khi user login vào hệ thống, ta sẽ biết người đó được quyền làm việc với mảnh phân tán nào hay trên tất cả các phân mảnh như đã nêu ở trên.
3. Lập các báo biểu:
3.1. In danh sách nhân viên: Tùy thuộc vào quyền hạn của login mà ta cho phép chọn chi nhánh để in theo thứ tự tăng dần tên + họ
 Nếu login thuộc nhóm Công ty thì ta cho chọn tên chi nhánh và tìm dữ liệu trên phân mảnh tương ứng để in. 
 Nếu login thuộc nhóm ChiNhánh thì ta lấy dữ liệu trên phân mảnh tương ứng để in.
3.2. In danh mục vật tư: theo thứ tự tên vật tư tăng dần của cả công ty
3.3. In Bảng kê chi tiết số lượng – trị giá hàng nhập hoặc xuất theo từng tháng trong 1 khoảng thời gian do người sử dụng chọn. 
Nếu login thuộc nhóm ChiNhanh hoặc User thì dữ liệu in ra sẽ thuộc chi nhánh tương ứng với nhân viên khi login vào. Nếu login vào thuộc nhóm Công ty thì dữ liệu sẽ là dữ liệu tổng hợp (Job) của cả 2 chi nhánh. Kết xuất: 
Tháng/năm       Tên vật tư        Tổng số lượng            Tổng trị giá
3.4. In Danh sách các đơn đặt hàng chưa có phiếu nhập. Kết xuất:
  MSĐĐH  Ngày lập  Nhà cung cấp  Họ tên nhân viên  Tên vật tư  Số lượng đặt  Đơn giá
3.5. Báo cáo tình hình hoạt động của 1 nhân viên trong 1 khoảng thời gian: báo cáo được nhóm theo từng tháng. Ta chọn nhân viên, nhập vào Từ ngày , Đến ngày. Kết xuất của báo cáo:
HOẠT ĐỘNG NHÂN VIÊN
Từ ngày : dd/mm/yyyy đến ngày dd/mm/yyyy
  Họ tên nhân viên : XXXXXXXXXXXXXXXXX
  Ngày lập báo cáo: dd/mm/yyyy
Ngày
Số phiếu
Loại phiếu
Khách hàng
Tên vật tư
Số lượng
Đơn giá
Trị giá
Tháng : 01/2023
02/01/2023
PN01
Nhập





05/01/2023
PX01
Xuất





Tổng tháng 01/2023
#,###

#,##0
Tháng : 02/2023








Tổng cộng: #,##0 đồng (tiền chữ)

3.6. Lập Report tên ‘TONG HOP NHAP XUAT’ để:
- Tổng hợp số tiền Nhập và Xuất trong từng ngày
- Mỗi ngày chỉ thể hiện một dòng
- Tổng hợp trong khoảng thời gian nào
- Mỗi ngày phải cho biết tỷ lệ % so với tổng số.
- Cuối cùng phải cho biết tổng số tiền trong khoảng thời gian mà ta chỉ ra.
Mẫu in có dạng:
BẢNG TỔNG HỢP NHẬP XUẤT
TỪ dd/mm/yy ĐẾN dd/mm/yy
NGÀY
NHẬP
TỶ LỆ
XUẤT
TỶ LỆ
dd/mm/yyyy
#,##0
0.00%
#,##0
0.00%
dd/mm/yyyy
#,##0
0.00%
#,##0
0.00%
….




CỘNG
#,##0

#,##0

 Ghi chú: 
- Sinh viên tự kiểm tra các ràng buộc có thể có khi viết chương trình.
 - Thực hiện các lệnh truy vấn dưới dạng Stored Procedure.

HẾT






Bạn đang đúng ở chỗ: cả hệ thống dùng CHUNG một bộ “model” (lược đồ bảng) trong mã nguồn Django. Nhưng “3 mảnh” khác nhau ở CHỖ LƯU DỮ LIỆU (data) và CÁCH ĐỊNH TUYẾN (routing), không phải khác nhau ở model.

Giải thích rõ ràng
- Chi nhánh 1 (CN1) và Chi nhánh 2 (CN2) là 2 đơn vị kinh doanh. Mỗi chi nhánh phát sinh nghiệp vụ riêng (đơn đặt hàng, phiếu nhập, phiếu xuất).
- Ta tách dữ liệu ra 3 máy chủ (3 database vật lý/logic):
  - server1: chứa dữ liệu NGHIỆP VỤ của CN1 (các bảng: Đơn đặt/CTDDH, Phiếu nhập/CTPN, Phiếu xuất/CTPX thuộc CN1).
  - server2: chứa dữ liệu NGHIỆP VỤ của CN2 (các bảng: Đơn đặt/CTDDH, Phiếu nhập/CTPN, Phiếu xuất/CTPX thuộc CN2).
  - server3: chứa dữ liệu THAM CHIẾU dùng chung toàn công ty (ChiNhanh, NhanVien, Kho, VatTu) và các bảng auth.
- Tất cả các “bảng” vẫn là các class model giống nhau trong [qlvt/models.py](cci:7://file:///home/doloi1/Documents/ProjectCoSoDuLieuPhanTan/Be-%20QU%E1%BA%A2N%20L%C3%9D%20NH%E1%BA%ACP%20XU%E1%BA%A4T%20V%E1%BA%ACT%20T%C6%AF/qlvt/models.py:0:0-0:0). Sự khác nhau nằm ở “fragment” nào giữ bản ghi nào.

Cách hệ thống quyết định lưu/đọc ở đâu
- Middleware [qlvt/middleware.py](cci:7://file:///home/doloi1/Documents/ProjectCoSoDuLieuPhanTan/Be-%20QU%E1%BA%A2N%20L%C3%9D%20NH%E1%BA%ACP%20XU%E1%BA%A4T%20V%E1%BA%ACT%20T%C6%AF/qlvt/middleware.py:0:0-0:0) đọc `X-Branch: CN1|CN2` để biết “chi nhánh đang hoạt động”.
- Router [qlvt/routers.py](cci:7://file:///home/doloi1/Documents/ProjectCoSoDuLieuPhanTan/Be-%20QU%E1%BA%A2N%20L%C3%9D%20NH%E1%BA%ACP%20XU%E1%BA%A4T%20V%E1%BA%ACT%20T%C6%AF/qlvt/routers.py:0:0-0:0) định tuyến:
  - Model tham chiếu: luôn truy cập `server3`.
  - Model nghiệp vụ: nếu `X-Branch=CN1` → `server1`; nếu `CN2` → `server2`.
- Vì có phân tán, các khóa ngoại cross-DB (ví dụ PhieuNhap.MANV → NhanVien) không thể ràng buộc ở cấp DB, nên trong model dùng `db_constraint=False` (toàn vẹn sẽ do code kiểm tra).

Ví dụ nhanh
- Tạo Đơn đặt hàng cho CN1:
  - Gửi request với `X-Branch: CN1` → bản ghi [DatHang](cci:2://file:///home/doloi1/Documents/ProjectCoSoDuLieuPhanTan/Be-%20QU%E1%BA%A2N%20L%C3%9D%20NH%E1%BA%ACP%20XU%E1%BA%A4T%20V%E1%BA%ACT%20T%C6%AF/qlvt/models.py:66:0-75:28) và [CTDDH](cci:2://file:///home/doloi1/Documents/ProjectCoSoDuLieuPhanTan/Be-%20QU%E1%BA%A2N%20L%C3%9D%20NH%E1%BA%ACP%20XU%E1%BA%A4T%20V%E1%BA%ACT%20T%C6%AF/qlvt/models.py:78:0-89:9) được ghi vào `server1`.
- Lấy danh sách vật tư để chọn:
  - Dù `X-Branch` là gì, [VatTu](cci:2://file:///home/doloi1/Documents/ProjectCoSoDuLieuPhanTan/Be-%20QU%E1%BA%A2N%20L%C3%9D%20NH%E1%BA%ACP%20XU%E1%BA%A4T%20V%E1%BA%ACT%20T%C6%AF/qlvt/models.py:53:0-63:25) vẫn đọc từ `server3` (tham chiếu toàn công ty).
- Tạo Phiếu nhập cho Đơn đặt ở CN1:
  - `X-Branch: CN1` → [PhieuNhap](cci:2://file:///home/doloi1/Documents/ProjectCoSoDuLieuPhanTan/Be-%20QU%E1%BA%A2N%20L%C3%9D%20NH%E1%BA%ACP%20XU%E1%BA%A4T%20V%E1%BA%ACT%20T%C6%AF/qlvt/models.py:90:0-98:30) và [CTPN](cci:2://file:///home/doloi1/Documents/ProjectCoSoDuLieuPhanTan/Be-%20QU%E1%BA%A2N%20L%C3%9D%20NH%E1%BA%ACP%20XU%E1%BA%A4T%20V%E1%BA%ACT%20T%C6%AF/qlvt/models.py:101:0-111:9) vào `server1`.
  - Khi cần đọc tên nhân viên/kho/vật tư, hệ thống tự lấy sang `server3`.

Vì sao làm vậy?
- Phù hợp yêu cầu phân tán: mỗi chi nhánh giữ nghiệp vụ của mình → giảm tải, độc lập, an toàn.
- Dữ liệu tham chiếu dùng chung ở server3 giúp đồng nhất thông tin nhân viên, kho, vật tư toàn công ty.
- Nhóm Công ty có thể “chọn chi nhánh” để xem dữ liệu theo từng mảnh (hoặc tổng hợp).

Tóm lại
- “Model” (schema) là chung trong mã nguồn.
- “Data” được phân vùng: nghiệp vụ của CN1 ở server1, của CN2 ở server2; tham chiếu chung ở server3.
- Middleware + Router quyết định đọc/ghi đúng mảnh theo `X-Branch` và loại model.