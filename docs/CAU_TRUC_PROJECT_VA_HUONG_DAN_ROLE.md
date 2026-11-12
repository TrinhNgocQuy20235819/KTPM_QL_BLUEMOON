# HƯỚNG DẪN CẤU TRÚC DỰ ÁN VÀ PHÂN CÔNG PHÁT TRIỂN THEO VAI TRÒ
# HỆ THỐNG QUẢN LÝ THU PHÍ CHUNG CƯ BLUE MOON (BMFM)

> **Mục tiêu tài liệu:** Giúp các thành viên trong nhóm 12 nắm bắt ngay lập tức file nào phụ trách vai trò nào, khi cần chỉnh sửa, thêm tính năng hoặc sửa lỗi thì thao tác ở đâu, tránh chồng chéo mã nguồn.

---

## 1. SƠ ĐỒ KIẾN TRÚC TỔNG THỂ

```
d:/Tit/KTPM/
├── server.py                       # [Entrypoint] Khởi chạy máy chủ HTTP (cổng 8000), định tuyến request
├── start.bat                       # [1-Click Run] Khởi động nhanh cho Windows và tự mở trình duyệt
├── database.db                     # File CSDL SQLite3 chứa toàn bộ dữ liệu hoạt động
├── database_mysql.sql              # Script CSDL MySQL 8.0 chuẩn đồ án môn học
│
├── public/                         # [FRONTEND] Giao diện người dùng Web SPA (HTML5/CSS3/JS)
│   ├── index.html                  # Khung giao diện chứa tất cả các tab theo 4 vai trò
│   ├── css/style.css               # Hệ thống giao diện, Responsive & Mẫu in Laser A4/A5
│   └── js/
│       ├── api.js                  # Lớp trừu tượng gọi REST API tới Backend
│       └── app.js                  # Logic hiển thị dữ liệu, chuyển tab, Modal, Chart.js
│
├── backend/                        # [BACKEND] Mã nguồn máy chủ được Module hóa
│   ├── config.py                   # Cấu hình cổng mạng, đường dẫn thư mục, UTF-8
│   ├── database.py                 # Kết nối SQLite, Schema 10 bảng và nạp dữ liệu mẫu ban đầu
│   ├── helpers.py                  # Hàm tiện ích HTTP: parse JSON, gửi response, static file
│   ├── router.py                   # Bộ điều phối request (GET, POST, PUT, DELETE) tới từng Handler
│   └── handlers/                   # CÁC MODULE NGHIỆP VỤ PHÂN THEO TỪNG VAI TRÒ (RBAC)
│       ├── auth_handler.py         # Xác thực chung: Đăng nhập & Đăng ký
│       ├── admin_handler.py        # Dành riêng cho Quản trị viên (ADMIN)
│       ├── bqt_handler.py          # Dành riêng cho Ban Quản Trị (BAN_QUAN_TRI)
│       ├── ketoan_handler.py       # Dành riêng cho Kế toán / Thu ngân (KE_TOAN)
│       └── cudan_handler.py        # Dành riêng cho Cư dân / Chủ hộ (CU_DAN)
│
└── docs/                           # Tài liệu đặc tả và kế hoạch dự án
```

---

## 2. BẢN ĐỒ PHÁT TRIỂN & CHỈNH SỬA THEO TỪNG VAI TRÒ (ROLE GUIDE)

### 👑 VAI TRÒ 1: QUẢN TRỊ VIÊN HỆ THỐNG (ADMIN)
- **Nghiệp vụ phụ trách:**
  - **UC11:** Quản lý tài khoản cán bộ, cấp quyền, Khóa / Mở khóa tài khoản.
  - **UC12:** Sao lưu (Backup) toàn bộ CSDL ra JSON và Phục hồi (Restore) CSDL khi có sự cố.
- **Tập tin cần thao tác:**
  - **Backend Logic:** `backend/handlers/admin_handler.py`
  - **Định tuyến API:** `backend/router.py` (nhóm routes `/api/users*`, `/api/backup`, `/api/restore`)
  - **Giao diện Frontend:**
    - `public/index.html`: Khối tab `#tab-users` và `#tab-system`.
    - `public/js/app.js`: Các hàm `loadUsersTable()`, `handleCreateUser()`, `toggleUserStatus()`, `handleBackup()`, `handleRestore()`.

---

### 🏢 VAI TRÒ 2: BAN QUẢN TRỊ (BAN_QUAN_TRI)
- **Nghiệp vụ phụ trách:**
  - **UC02:** Quản lý Căn hộ / Hộ khẩu (thêm mới, tìm kiếm, tình trạng phòng, gán chủ hộ).
  - **UC03:** Quản lý Nhân khẩu cư dân (hồ sơ nhân thân, CCCD, quan hệ chủ hộ).
  - **UC04:** Quản lý Tạm trú, Tạm vắng (ghi nhận biến động cư trú ngắn hạn).
  - **UC05:** Quản lý Phương tiện gửi xe (cấp thẻ xe máy, ô tô theo từng phòng).
  - **UC06:** Quản lý Danh mục Khoản thu & Đơn giá cấu hình linh hoạt.
  - **Xử lý kiến nghị:** Tiếp nhận, duyệt và phản hồi các đề xuất của cư dân các phòng gửi lên.
- **Tập tin cần thao tác:**
  - **Backend Logic:** `backend/handlers/bqt_handler.py`
  - **Định tuyến API:** `backend/router.py` (nhóm routes `/api/apartments*`, `/api/residents*`, `/api/temporary-residence*`, `/api/vehicles*`, `/api/fees*`, `/api/proposals*`)
  - **Giao diện Frontend:**
    - `public/index.html`: Khối tab `#tab-apartments`, `#tab-residents`, `#tab-temporary`, `#tab-vehicles`, `#tab-fees`, `#tab-proposals`.
    - `public/js/app.js`: Các hàm `loadApartments()`, `loadResidents()`, `loadTemporaryList()`, `loadVehicles()`, `loadFeesList()`, `loadProposals()`, `reviewProposal()`.

---

### 💼 VAI TRÒ 3: KẾ TOÁN / THU NGÂN (KE_TOAN)
- **Nghiệp vụ phụ trách:**
  - **UC07:** Lập đợt thu phí định kỳ tự động; thuật toán tính phí theo diện tích sàn, số lượng xe; xử lý Change Request **CR-003** tính theo số ngày ở thực tế đối với hộ chuyển đến giữa tháng.
  - **UC08:** Nhập số tiền điện, nước sinh hoạt thu hộ theo hóa đơn thực tế.
  - **UC09:** Tra cứu công nợ căn hộ, ghi nhận nộp tiền, tự sinh mã phiếu thu duy nhất và hiển thị mẫu **Biên lai in Laser chuẩn Quốc hiệu tiêu ngữ**.
  - **UC10:** Báo cáo Thống kê KPI tài chính, tỷ lệ thu nộp, biểu đồ doanh thu theo khoản thu, danh sách top căn hộ nợ đọng.
- **Tập tin cần thao tác:**
  - **Backend Logic:** `backend/handlers/ketoan_handler.py`
  - **Định tuyến API:** `backend/router.py` (nhóm routes `/api/periods*`, `/api/utility-bills*`, `/api/household-debt*`, `/api/collect-fee*`, `/api/receipts*`, `/api/statistics*`)
  - **Giao diện Frontend:**
    - `public/index.html`: Khối tab `#tab-periods`, `#tab-utilities`, `#tab-collection`, `#tab-reports` và Modal in biên lai `#receipt-modal`.
    - `public/js/app.js`: Các hàm `loadPeriods()`, `handleCreatePeriod()`, `loadUtilityTable()`, `searchHouseholdDebt()`, `handleCollectFee()`, `printLaserReceipt()`, `renderStatisticsChart()`.

---

### 🏡 VAI TRÒ 4: CƯ DÂN / CHỦ HỘ (CU_DAN)
- **Nghiệp vụ phụ trách:**
  - **UC13 (Mở rộng):** Cổng thông tin Cư dân (Resident Portal): tra cứu hóa đơn, thời hạn nộp tiền (deadline), cảnh báo quá hạn.
  - **UC13 (Mở rộng):** Đóng tiền trực tuyến qua cổng **VietQR 24/7**, trừ nợ tức thì và sinh biên lai điện tử.
  - **Tự phục vụ:** Gửi yêu cầu/kiến nghị lên BQT, tự đăng ký thành viên gia đình, tự khai báo xe gửi, cập nhật số điện thoại liên hệ của chủ hộ.
- **Tập tin cần thao tác:**
  - **Backend Logic:** `backend/handlers/cudan_handler.py`
  - **Định tuyến API:** `backend/router.py` (nhóm routes `/api/resident/*`, POST `/api/proposals`)
  - **Giao diện Frontend:**
    - `public/index.html`: Khối tab `#tab-resident-portal` và Modal VietQR `#vietqr-modal`.
    - `public/js/app.js`: Các hàm `loadResidentPortal()`, `openVietQRModal()`, `handleResidentPayOnline()`, `handleCreateProposal()`, `handleResidentAddMember()`, `handleResidentAddVehicle()`.

---

### 🔐 CHỨC NĂNG CHUNG & XÁC THỰC (CORE / AUTH)
- **Nghiệp vụ phụ trách:** Đăng nhập, Đăng ký tài khoản, Phân giải URL, CSDL chung.
- **Tập tin cần thao tác:**
  - `backend/handlers/auth_handler.py`: Xử lý `/api/auth/login`, `/api/auth/register`.
  - `backend/database.py`: Thêm bảng mới hoặc sửa cấu trúc bảng (Schema).
  - `public/js/api.js`: Thêm hàm gọi API mới từ Frontend.


