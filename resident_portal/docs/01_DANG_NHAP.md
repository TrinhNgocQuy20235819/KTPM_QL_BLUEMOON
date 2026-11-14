# Chức năng 01 — Đăng nhập và không gian cư dân

## Phạm vi và quyết định thiết kế

Chức năng đầu tiên tạo nền tảng độc lập cho các luồng cư dân. FE/BE mới nằm hoàn toàn trong `resident_portal/`; không mở rộng các file demo ở thư mục gốc. CSDL local riêng có bảng căn hộ, người dùng, phiên và lịch sử đăng nhập sai.

Các tên nghiệp vụ `HO_KHAU`, `NGUOI_DUNG`, `ma_ho`, `CU_DAN` được kế thừa. Schema riêng ở bước này là phần nền tảng, chưa phải bản sao toàn bộ 10 bảng demo. `HO_KHAU.ten_chu_ho` hiện là thông tin hiển thị của hộ; khi làm module nhân khẩu sẽ chuẩn hóa tham chiếu chủ hộ và có migration bảo toàn dữ liệu.

Không có tự đăng ký/chọn hộ, chỉnh sửa tài khoản, khôi phục mật khẩu tự động, quản trị hoặc tính phí trong chức năng 01. Liên kết hộ do dữ liệu được BQT/Admin cấp trước. Chức năng tiếp theo mở rộng qua API và file trong cùng module.

## Luồng xử lý

1. Trang mở gọi `GET /api/auth/me`.
2. Chưa có phiên hợp lệ: hiển thị form đăng nhập. Có phiên: hiển thị tài khoản/căn hộ tương ứng.
3. Form kiểm tra bắt buộc, gửi username/password qua JSON cùng origin. Không cắt khoảng trắng của mật khẩu.
4. BE kiểm tra mật khẩu PBKDF2, trạng thái tài khoản, vai trò cư dân và giới hạn đăng nhập sai theo IP.
5. Thành công: tạo phiên 8 giờ, chỉ lưu hash của token vào SQLite và gửi cookie HttpOnly/SameSite=Strict về trình duyệt. Token hiện tại được thay mới nếu đăng nhập lại.
6. FE hiển thị tên, căn hộ, diện tích, tầng, ngày chuyển đến, chủ hộ và thông tin liên hệ; nội dung dữ liệu đặt bằng `textContent`.
7. Tài khoản chưa có hộ: hiện thông báo liên hệ BQT và thông tin tài khoản, không dùng căn hộ fallback.
8. Đăng xuất: BE kiểm tra CSRF, xóa phiên, hết hạn cookie; FE trở về form.

## Hợp đồng API

| Method | Endpoint | Request | Response thành công |
| --- | --- | --- | --- |
| POST | `/api/auth/login` | `{ "username": "cudan_a1205", "password": "123456" }` | `{ "success": true, "data": { "user": {...}, "apartment": {...}, "csrf_token": "..." } }` và Set-Cookie |
| GET | `/api/auth/me` | Cookie phiên | Cấu trúc data như login; `apartment` có thể là null |
| POST | `/api/auth/logout` | Body `{}`, cookie và header `X-CSRF-Token` | `{ "success": true, "message": "Đã đăng xuất." }` |

Lỗi trả `{ "success": false, "message": "...", "code": "..." }`: 400 sai dữ liệu/JSON, 401 sai mật khẩu hoặc phiên, 403 tài khoản khóa/vai trò/CSRF/origin, 404 endpoint không có, 413 body quá lớn, 415 sai Content-Type, 429 quá nhiều lần sai và 500 lỗi nội bộ.

Không nhận role hay `ma_ho` từ request để cấp quyền. `/api/auth/me?ma_ho=...` vẫn trả hộ thuộc tài khoản trong phiên. Mỗi request kiểm tra lại trạng thái và vai trò trong CSDL. Không trả mật khẩu/hash mật khẩu/hash token trong JSON.

Máy chủ chỉ phục vụ `frontend/`, kiểm tra đường dẫn đã resolve để chặn truy cập backend/data. Header CSP chỉ cho tài nguyên cùng origin; không phụ thuộc CDN, font hoặc ảnh bên ngoài.

## Thiết kế FE

- Đăng nhập dùng thẻ giữa màn hình, header gradient xanh và form theo mẫu `modal-auth` của demo, bỏ bố cục chia đôi và minh họa riêng.
- Sau đăng nhập giữ sidebar 260px, topbar, banner vai trò, banner căn hộ, thẻ thống kê và bảng thông tin theo bố cục demo. Tên class và màu chủ đạo được kế thừa từ `public/`.
- Mobile: sidebar thu gọn, mở/đóng bằng nút menu; form và các bảng vừa màn hình. Có nút chuyển sáng/tối trên topbar như bản demo.
- Form có label, autocomplete, trạng thái bắt buộc, lỗi server, loading, nút hiện mật khẩu và trợ giúp. Không tự động điền mật khẩu demo.
- Tài khoản demo nằm trong khối mở rộng riêng, ghi rõ dữ liệu minh họa.

## Kiểm thử tự động

`tests/test_auth.py` kiểm tra đăng nhập hai hộ, giả mạo hộ/role, thiếu phiên, khóa tài khoản, role nhân sự, chưa liên kết hộ, phiên hết hạn/khôi phục/đổi token, hủy phiên, CSRF/origin, JSON sai, SQL injection, giới hạn đăng nhập, hash mật khẩu/token, đường dẫn static và seed không ghi đè dữ liệu.

## Kiểm thử giao diện thủ công

1. Mở http://127.0.0.1:8001 trên desktop và màn hình 390px: form không tràn, dùng được bằng bàn phím.
2. Bấm đăng nhập khi trống: lỗi xuất hiện đúng trường, focus vào trường đầu tiên sai.
3. Nhập sai mật khẩu: form giữ username, không điều hướng; nút hết trạng thái loading sau lỗi.
4. Hiện/ẩn mật khẩu, mở/đóng trợ giúp và tài khoản demo.
5. Đăng nhập `cudan_a1205`: hiện A1205, 85,5m², tầng 12, chủ hộ Nguyễn Văn An.
6. Reload trang: vẫn ở đúng hộ. Đăng xuất: trở về form, reload không quay lại dữ liệu hộ.
7. Đăng nhập `cudan_b0402`: chỉ hiện B0402, 95m², tầng 4, chủ hộ Phạm Quỳnh Nga.
8. Tắt server khi form đang mở: gửi form báo lỗi có thể thử lại; không lặp request tự động.
9. Đăng xuất ở một tab, quay lại tab khác: phiên được kiểm tra và trở về form.
10. Chuyển sáng/tối; trên mobile mở menu, chọn liên kết hoặc bấm nền/Escape để đóng.

## Bước tiếp theo

Chuẩn hóa bảng nhân khẩu và chủ hộ; thiết kế API xem/thêm thành viên và cập nhật liên hệ. Tiếp tục dùng phiên và căn hộ phía server của chức năng này. Không lấy `ma_ho` do người dùng nhập để quyết định quyền sở hữu.

## Kết quả xác minh ngày 14/11/2026

- 26 kiểm thử Python chạy thành công với server HTTP và SQLite riêng cho từng test.
- Hai file JavaScript vượt qua kiểm tra cú pháp bằng Node; backend vượt qua kiểm tra biên dịch Python.
- Khởi động bằng `py server.py --demo`, trang `/` trả HTTP 200 tại cổng 8001.
- Chưa xác minh trực quan/tương tác bằng trình duyệt tự động do không có kết nối Browser trong phiên làm việc; cần chạy danh sách kiểm thử giao diện ở trên trước khi đánh dấu nghiệm thu UI.
- Chưa commit/push từ môi trường thực thi: quyền ghi `.git/index.lock` bị chặn; kết nối GitLab cũng chưa lấy được thông tin xác thực. Mã đã lưu ở workspace, hướng dẫn commit giới hạn phạm vi ở README.
