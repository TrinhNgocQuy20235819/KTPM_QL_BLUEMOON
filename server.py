# -*- coding: utf-8 -*-
"""
====================================================================
DỰ ÁN QUẢN LÝ THU PHÍ CHUNG CƯ BLUE MOON (BMFM)
Đơn vị thực hiện: Nhóm 12 - Môn Kỹ thuật phần mềm (KTPM 2026)
File: server.py
Mô tả: Máy chủ Web Backend REST API & Static File Server chạy bằng Python chuẩn
       Kiến trúc Module hóa phân tầng theo 4 Vai trò:
       - ADMIN (Quản trị viên)
       - BAN_QUAN_TRI (Ban Quản Trị)
       - KE_TOAN (Kế toán & Thu ngân)
       - CU_DAN (Cư dân & Chủ hộ)
====================================================================
"""

import http.server
import urllib.parse
from backend.config import PORT
from backend.database import init_database
from backend.helpers import get_post_data
from backend import router

class BlueMoonRequestHandler(http.server.BaseHTTPRequestHandler):
    def end_headers(self):
        # Thiết lập CORS headers để hỗ trợ gọi API mượt mà từ browser
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-User-Role')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query_params = urllib.parse.parse_qs(parsed_url.query)
        router.route_get(self, path, query_params)

    def do_POST(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        body = get_post_data(self)
        router.route_post(self, path, body)

    def do_PUT(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        body = get_post_data(self)
        router.route_put(self, path, body)

    def do_DELETE(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        router.route_delete(self, path)


if __name__ == '__main__':
    print("====================================================================")
    print("    HỆ THỐNG QUẢN LÝ THU PHÍ CHUNG CƯ BLUE MOON (BMFM WEB APP)      ")
    print("              Nhóm 12 - Môn Kỹ thuật phần mềm (KTPM 2026)           ")
    print("====================================================================")
    
    # Khởi tạo CSDL SQLite và dữ liệu mẫu
    init_database()
    
    # Khởi động Web Server Đa luồng (ThreadingHTTPServer)
    handler = BlueMoonRequestHandler
    with http.server.ThreadingHTTPServer(("", PORT), handler) as httpd:
        httpd.daemon_threads = True
        print(f"\n[OK] Máy chủ Web đang chạy tại: http://localhost:{PORT}")
        print(f"[OK] Mở trình duyệt web và truy cập địa chỉ trên để sử dụng.")
        print(f"[OK] Nhấn phím Ctrl + C để dừng máy chủ.\n")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[INFO] Đã dừng máy chủ Blue Moon.")
