# Hướng dẫn cài đặt và chạy project Django ở môi trường local sử dụng Docker Compose

## 🚀 Hướng dẫn cài đặt và chạy project ở môi trường local

### ⚙️ Yêu cầu
Trước khi bắt đầu, bạn cần đảm bảo máy đã cài đặt:
- Docker
- Docker Compose

### 🔧 Các bước cài đặt và chạy project

1. **Clone project từ GitHub (nếu cần)**
    ```bash
    git clone https://github.com/your-username/your-repo.git
    cd your-repo
    ```

2. **Build Docker containers**
    ```bash
    docker-compose build
    ```
    Lệnh này sẽ build toàn bộ các container định nghĩa trong file `docker-compose.yml`.

3. **Khởi chạy Docker containers**
    ```bash
    docker-compose up
    ```

4. **Kiểm tra các container đã chạy**
    ```bash
    docker-compose ps
    ```

5. **Apply migrations cho database**
    ```bash
    docker compose exec app poetry run python manage.py migrate
    ```

6. **Tạo superuser để đăng nhập vào Django admin**
    ```bash
    docker compose exec app poetry run python manage.py createsuperuser
    ```

7. **Truy cập ứng dụng**
    Mở trình duyệt và vào địa chỉ:
    ```bash
    http://localhost:8000/admin
    ```
    Đăng nhập bằng tài khoản user admin đã tạo.

8. **(Tuỳ chọn) Truy cập vào Django shell để test**
    ```bash
    docker compose exec app poetry run python manage.py shell
    ```

### 📁 Cấu trúc volume & network

#### Volumes:
- **postgres_data**: Dữ liệu PostgreSQL sẽ được lưu tại đây để không mất khi container bị xoá.

#### Networks:
- **backend**: Các service `app`, `db`, và `redis` nằm chung network này để có thể giao tiếp với nhau.






---------------------------------------------------------


I'll update your docker-compose to use the shared external network 'backend' and remove the unused 'db' service and DATABASE_URL so the app connects to db1/db2/db3. I'll also drop the depends_on for 'db' and keep 'redis'.

I'll update your docker-compose to make the app share the external 'backend' network with the Postgres stack and remove the unused 'db' service and DATABASE_URL so Django uses db1/db2/db3. This will resolve the DNS error and simplify the setup.

Here’s what I changed and what you need to do next so the app resolves db1/db2/db3 and migrations run OK.

What I changed
- docker-compose.yml
  - Removed the local service `db` and its `DATABASE_URL` (Django uses `DATABASES` in [chatroom/settings.py](cci:7://file:///home/doloi1/Documents/ProjectCoSoDuLieuPhanTan/Be-%20QU%E1%BA%A2N%20L%C3%9D%20NH%E1%BA%ACP%20XU%E1%BA%A4T%20V%E1%BA%ACT%20T%C6%AF/chatroom/settings.py:0:0-0:0) pointing to `db1/db2/db3`).
  - Kept `app` and `redis`.
  - Switched `networks.backend` to external: true so it can share the same network with the Postgres stack.
- compose-postgres.yml
  - Attached `db1`, `db2`, `db3` to the external network `backend`.

Why you got the error
- Inside the app container, Django tried to connect to host `db3`.
- DNS for `db3` only works if the app container and `db3` are on the same Docker network.
- Before, they weren’t, so you saw: could not translate host name "db3" to address.

Do this now
- Create the shared network (only once):
  - docker network create backend
- Start the database stack (3 Postgres containers):
  - docker compose -f compose-postgres.yml up -d
- Start the app and redis:
  - docker compose up -d
- Verify the app can resolve db3:
  - docker compose exec app getent hosts db3
  - Should output an IP. If it doesn’t, the two stacks aren’t on the same network named backend.

Run migrations (from inside the app container)
- docker compose exec app poetry run python manage.py makemigrations qlvt
- docker compose exec app poetry run python manage.py migrate
- docker compose exec app poetry run python manage.py migrate --database=server3 qlvt
- docker compose exec app poetry run python manage.py migrate --database=server1 qlvt
- docker compose exec app poetry run python manage.py migrate --database=server2 qlvt

Notes
- If you run Django on your host (not in Docker), set env to point to localhost and published ports:
  - DB1_HOST=127.0.0.1 DB1_PORT=5433
  - DB2_HOST=127.0.0.1 DB2_PORT=5434
  - DB3_HOST=127.0.0.1 DB3_PORT=5435

Want me to add a quick DRF endpoint so you can test routing immediately with X-Branch: CN1/CN2?



---- docker compose -f compose-postgres.yml ps
 
Lệnh kiểm tra nhanh qua Django ORM

Kiểm tra kết nối đến tất cả DB:
docker compose exec app poetry run python manage.py shell -c "from django.db import connections; [connections[name].cursor().execute('SELECT 1') or print(name,'OK') for name in ['server1','server2','server3','default']]"
Đếm bảng tham chiếu trên server3:
docker compose exec app poetry run python manage.py shell -c "from qlvt.models import ChiNhanh,Kho,NhanVien,VatTu; print('CN', ChiNhanh.objects.using('server3').count()); print('Kho', Kho.objects.using('server3').count()); print('NV', NhanVien.objects.using('server3').count()); print('VT', VatTu.objects.using('server3').count())"
Đếm bảng nghiệp vụ trên server1/server2:
docker compose exec app poetry run python manage.py shell -c "from qlvt.models import DatHang,PhieuNhap,PhieuXuat; print('S1-DH', DatHang.objects.using('server1').count(), 'PN', PhieuNhap.objects.using('server1').count(), 'PX', PhieuXuat.objects.using('server1').count())"
docker compose exec app poetry run python manage.py shell -c "from qlvt.models import DatHang,PhieuNhap,PhieuXuat; print('S2-DH', DatHang.objects.using('server2').count(), 'PN', PhieuNhap.objects.using('server2').count(), 'PX', PhieuXuat.objects.using('server2').count())"
