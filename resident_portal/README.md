# Blue Moon — Cổng cư dân

Module FE/BE được xây dựng lại độc lập trong `resident_portal/`. Source ở thư mục gốc tiếp tục là bản demo tham chiếu, không bị thay đổi. Giữ HTML/CSS/JavaScript thuần, Fetch API, Python chuẩn và SQLite; không cần cài package.

## Chức năng 01 đã triển khai

- Đăng nhập dành riêng cho tài khoản `CU_DAN`; báo lỗi thông tin sai, tài khoản bị khóa hoặc vai trò không phù hợp.
- Phiên đăng nhập 8 giờ được lưu phía server, cookie HttpOnly/SameSite, mật khẩu PBKDF2 có salt. Không lưu tài khoản/token vào localStorage.
- Khôi phục phiên khi tải lại, đăng xuất và hủy phiên; kiểm tra lại khi quay về tab.
- Trang tổng quan hiển thị đúng căn hộ và thông tin tài khoản đang đăng nhập.
- Tài khoản chưa gán hộ hiển thị hướng dẫn liên hệ BQT, không có hộ mặc định.
- Responsive desktop/mobile, kiểm tra form, nút hiện/ẩn mật khẩu và hỗ trợ đăng nhập.
- Giao diện theo bản demo: sidebar 260px, topbar, banner cư dân, thẻ thống kê và bảng thông tin; cùng màu xanh dương và chế độ sáng/tối.

## Chức năng 02 — Cập nhật liên hệ căn hộ

- Trong bảng **Thông Tin Căn Hộ**, chọn **Cập nhật liên hệ**, nhập số điện thoại rồi **Lưu thay đổi**.
- Chấp nhận số có 10–11 chữ số, bắt đầu bằng 0; FE và BE cùng kiểm tra.
- Lưu thành công cập nhật bảng ngay; tải lại trang vẫn giữ số mới. Hủy/Escape không lưu.
- Chỉ sửa số liên hệ của căn hộ đang đăng nhập; thông tin tài khoản và các trường căn hộ khác giữ nguyên.
- API: `POST /api/resident/apartment`, body `{ "so_dien_thoai": "0901234567" }`, cần cookie phiên và header `X-CSRF-Token`.

## Chức năng 03 — Thành viên gia đình

- Xem bảng **Thành Viên Gia Đình**, chọn **Đăng ký thành viên** để thêm người đang cư trú cùng hộ.
- Bắt buộc họ tên, ngày sinh, giới tính và quan hệ; ngày sinh không được ở tương lai. CCCD (12 số) và điện thoại có thể để trống.
- Kiểm tra CCCD trùng trên toàn module; chỉ được đăng ký vào hộ của tài khoản đang đăng nhập, không được tự thay đổi chủ hộ.
- Lưu thành công tải lại danh sách; lỗi giữ nội dung form để sửa. Chưa có sửa/xóa hoặc duyệt thành viên.
- `GET /api/resident/members` lấy danh sách; `POST /api/resident/members` đăng ký, cần cookie phiên và `X-CSRF-Token`.
- Khởi động lại server sẽ tự thêm bảng `NHAN_KHAU` và bổ sung chủ hộ đang có, giữ nguyên tài khoản và số liên hệ đã lưu. Dữ liệu chủ hộ chưa biết (ngày sinh, giới tính, CCCD) hiển thị **Chưa cập nhật**.

## Chức năng 04 — Phương tiện gửi xe

- Xem bảng **Phương Tiện Gửi Xe**, bấm **Đăng ký gửi xe** để thêm xe máy, ô tô hoặc xe đạp điện.
- Bắt buộc loại xe và biển số; tên/nhãn hiệu có thể để trống. Biển số cần 4–12 chữ/số (không tính dấu phân cách), có cả chữ và số; tên xe tối đa 100 ký tự.
- Biển số hiển thị viết hoa; kiểm tra trùng không phân biệt hoa/thường, khoảng trắng, dấu chấm hoặc gạch ngang.
- Chỉ xem/thêm xe của căn hộ đang đăng nhập. Lỗi giữ nội dung form để sửa; Hủy/Escape không lưu.
- `GET /api/resident/vehicles` lấy danh sách; `POST /api/resident/vehicles` đăng ký, cần cookie phiên và `X-CSRF-Token`.
- Khởi động lại server tự thêm bảng `PHUONG_TIEN`, giữ dữ liệu đã có. Phần này chưa sửa/xóa xe và chưa tính lại phí kỳ thu.

## Chức năng 05 — Khoản thu, công nợ và hạn nộp

- Xem bảng **Khoản Thu & Công Nợ Căn Hộ**, lọc theo kỳ thu và trạng thái thanh toán.
- Tổng phải nộp, đã nộp, còn nợ được tính theo các dòng đang lọc; các khoản quá hạn còn nợ có cảnh báo riêng.
- Hạn nộp xét theo ngày tại Việt Nam: còn 0–3 ngày là sắp đến hạn; sau ngày hạn là quá hạn. Khoản đã nộp đủ luôn hiển thị đã hoàn tất.
- `GET /api/resident/bills` chỉ trả dữ liệu căn hộ theo phiên, gồm khoản thu và danh sách kỳ thu của hộ đó. Trạng thái thanh toán được suy ra từ số phải nộp/đã nộp.
- Khởi động lại server tự thêm `KHOAN_THU`, `DOT_THU`, `CHI_TIET_THU`. Chạy `--demo` tạo số liệu tháng 10 và 11/2026 cho A1205/B0402 khi chưa có dữ liệu kỳ thu/khoản thu; các dòng mẫu được đánh dấu rõ trên giao diện và không tạo lại khi khởi động lần sau.
- Đây là phần chỉ đọc. Lập kỳ, tính phí và cập nhật tiền đã thu thuộc nghiệp vụ kế toán/BQT; đăng ký xe không tự thay đổi các khoản đã lập.

Thanh toán, biên lai và kiến nghị sẽ được làm ở các bước tiếp theo.

## Chạy trên Windows

Nhấp đúp `resident_portal/start.bat`, sau đó mở **http://127.0.0.1:8001**.

Hoặc từ terminal ở thư mục gốc repo:

```powershell
cd resident_portal
py server.py --demo
```

Giữ terminal khi sử dụng. Cổng 8001 tách biệt bản demo gốc ở cổng 8000. Dừng bằng Ctrl+C.

| Căn hộ | Tên đăng nhập | Mật khẩu demo |
| --- | --- | --- |
| A1205 | `cudan_a1205` | `123456` |
| B0402 | `cudan_b0402` | `123456` |

`--demo` tạo tài khoản mẫu khi chưa có tài khoản và bổ sung khoản thu minh họa khi chưa có kỳ thu/khoản thu. Không reset dữ liệu khi khởi động lại. Bỏ `--demo` để khởi tạo schema mà không thêm tài khoản/khoản thu mẫu. Dữ liệu riêng ở `data/resident.db` được Git bỏ qua, không sử dụng `../database.db`. Tài khoản demo chỉ dành cho chạy local.

Đổi cổng hoặc dùng CSDL khác:

```powershell
py server.py --demo --port 8002 --database data/another.db
```

Máy chủ chỉ bind `127.0.0.1`, dành cho phát triển local; triển khai Internet/HTTPS và tích hợp tài khoản của hệ thống chung là bước riêng.

## Cấu trúc

```text
resident_portal/
├── server.py                 # Điểm khởi động và cấu hình CLI
├── start.bat                 # Khởi động Windows
├── backend/
│   ├── database.py           # Schema và seed riêng, không reset dữ liệu
│   ├── security.py           # Mật khẩu và token
│   ├── auth.py               # Nghiệp vụ tài khoản, phiên và căn hộ
│   ├── resident.py           # Căn hộ, thành viên, phương tiện và tra cứu công nợ
│   └── http.py               # Route HTTP, kiểm tra request, static files
├── frontend/
│   ├── index.html
│   ├── css/style.css
│   ├── js/api.js
│   ├── js/app.js
│   └── assets/mark.svg
├── data/                     # Tự tạo lúc chạy, dữ liệu không commit
├── tests/test_auth.py        # Kiểm thử với CSDL tạm
└── docs/01_DANG_NHAP.md      # Thiết kế, hợp đồng API, nghiệm thu
```

## Kiểm thử

Chạy từ `resident_portal/`:

```powershell
py -m unittest discover -s tests -v
Get-Content -Raw frontend/js/api.js | node --input-type=module --check
Get-Content -Raw frontend/js/app.js | node --input-type=module --check
```

Test dùng server ở cổng ngẫu nhiên và SQLite trong thư mục tạm, không ghi vào dữ liệu đang chạy. Kịch bản kiểm thử giao diện thủ công nằm trong tài liệu chức năng.

## Thứ tự phát triển tiếp

1. Thanh toán mô phỏng VietQR từng khoản/toàn bộ, lịch sử và biên lai.
2. Gửi và theo dõi kiến nghị, tích hợp phản hồi BQT.

Mỗi chức năng có thiết kế/API và commit riêng trước khi push lên `truong_cu_dan`. Chỉ stage file trong module này, không đưa `database.db` của demo vào commit.

## Commit chức năng 01

Chạy ở thư mục gốc repository, trên nhánh `truong_cu_dan`:

```powershell
git add -- resident_portal
git diff --cached --stat
git commit -m "feat(resident): add standalone login and resident workspace"
git push origin truong_cu_dan
```

Nếu đã stage các file khác từ trước, kiểm tra chúng trước khi commit để giữ phạm vi chức năng này. Các lệnh trên không stage tài liệu kế hoạch cũ hoặc `database.db` ở thư mục gốc.
