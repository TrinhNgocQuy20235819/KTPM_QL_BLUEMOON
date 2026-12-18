# -*- coding: utf-8 -*-
"""
====================================================================
DỰ ÁN QUẢN LÝ THU PHÍ CHUNG CƯ BLUE MOON (BMFM)
Đơn vị thực hiện: Nhóm 12 - Môn Kỹ thuật phần mềm (KTPM 2026)
File: server.py
Mô tả: Máy chủ Web Backend REST API & Static File Server chạy bằng Python chuẩn
       Kiến trúc Module hóa phân tầng theo 4 Vai trò:
       - ADMIN (Quản lý viên)
       - BAN_QUAN_LY (Ban Quản Lý)
       - KE_TOAN (Kế toán & Thu ngân)
       - CU_DAN (Cư dân & Chủ hộ)
====================================================================
"""

import http.server
from backend.config import PORT
from backend.database import init_database
from backend.router import BlueMoonRequestHandler


if __name__ == "__main__":
    print("====================================================================")
    print("    HỆ THỐNG QUẢN LÝ THU PHÍ CHUNG CƯ BLUE MOON (BMFM WEB APP)      ")
    print("              Nhóm 12 - Môn Kỹ thuật phần mềm (KTPM 2026)           ")
    print("====================================================================")

    # Khởi tạo CSDL SQLite 10 bảng chuẩn SRS và dữ liệu mẫu
    init_database()

    # Khởi động Web Server Đa luồng (ThreadingHTTPServer)
    with http.server.ThreadingHTTPServer(("", PORT), BlueMoonRequestHandler) as httpd:
        httpd.daemon_threads = True
        print(f"\n[OK] Máy chủ Web đang chạy tại: http://localhost:{PORT}")
        print(f"[OK] Mở trình duyệt web và truy cập địa chỉ trên để sử dụng.")
        print(f"[OK] Nhấn phím Ctrl + C để dừng máy chủ.\n")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[INFO] Đã dừng máy chủ Blue Moon.")
