# -*- coding: utf-8 -*-
"""
====================================================================
FILE: router.py
MÔ TẢ: Bộ định tuyến HTTP Request (HTTP Router & Controller Dispatcher).
       Điều hướng các REST API (GET, POST, PUT, DELETE) tới đúng Handler
       của từng vai trò: Auth, Admin, Ban Quản Lý, Kế Toán và Cư Dân
       theo chuẩn REST URI tại Mục 5.3 Đặc tả SRS.
====================================================================
"""

import os
import urllib.parse
from http.server import SimpleHTTPRequestHandler

from backend.config import PUBLIC_DIR
from backend.helpers import read_json_body, send_json
from backend.handlers import (
    auth_handler,
    admin_handler,
    bql_handler,
    ketoan_handler,
    cudan_handler
)


class BlueMoonRequestHandler(SimpleHTTPRequestHandler):
    """Lớp điều hướng Request HTTP cho toàn bộ hệ thống Blue Moon (BMFM)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PUBLIC_DIR, **kwargs)

    def log_message(self, format, *args):
        """Ghi log gọn gàng các request gọi đến /api/."""
        if self.path.startswith("/api/"):
            print(f"[API] {self.command} {self.path}")

    def do_OPTIONS(self):
        """Xử lý Preflight Request cho CORS."""
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-User-Role")
        self.end_headers()

    # ================================================================
    # 1. XỬ LÝ CÁC YÊU CẦU TRUY VẤN DỮ LIỆU (HTTP GET)
    # ================================================================
    def do_GET(self):
        parsed_path = urllib.parse.urlparse(self.path)
        path = parsed_path.path.rstrip("/") or "/"
        query_params = urllib.parse.parse_qs(parsed_path.query)

        if path == "/api/auth/me":
            return auth_handler.handle_me(self)
        elif path == "/api/apartments/public":
            return bql_handler.get_apartments_public(self)
        elif path == "/api/apartments":
            return bql_handler.get_apartments(self)
        elif path == "/api/residents":
            return bql_handler.get_residents(self, query_params)
        elif path == "/api/temporary-residence":
            return bql_handler.get_temporary(self)
        elif path == "/api/vehicles":
            return bql_handler.get_vehicles(self)
        elif path == "/api/fees":
            return bql_handler.get_fees(self)
        elif path == "/api/proposals":
            return bql_handler.get_proposals(self, query_params)
        elif path == "/api/periods":
            return ketoan_handler.get_periods(self)
        elif path.startswith("/api/periods/") and path.endswith("/details"):
            parts = path.split("/")
            if len(parts) >= 4 and parts[3].isdigit():
                return ketoan_handler.get_period_details(self, int(parts[3]))
        elif path == "/api/household-debt":
            return ketoan_handler.get_household_debt(self, query_params)
        elif path == "/api/receipts":
            return ketoan_handler.get_receipts(self)
        elif path == "/api/statistics":
            return ketoan_handler.get_statistics(self)
        elif path == "/api/users":
            return admin_handler.get_users(self)
        elif path == "/api/backup":
            return admin_handler.backup_database(self)
        elif path == "/api/resident/portal":
            return cudan_handler.get_resident_portal(self, query_params)

        # Phục vụ file tĩnh giao diện Frontend (HTML, CSS, JS)
        if path == "/":
            self.path = "/index.html"
        return super().do_GET()

    # ================================================================
    # 2. XỬ LÝ CÁC YÊU CẦU TẠO MỚI & NGHIỆP VỤ (HTTP POST)
    # ================================================================
    def do_POST(self):
        parsed_path = urllib.parse.urlparse(self.path)
        path = parsed_path.path.rstrip("/")
        body = read_json_body(self)

        if body is None:
            return send_json(self, {"success": False, "message": "Dữ liệu JSON không hợp lệ!"}, 400)

        if path == "/api/auth/login":
            return auth_handler.handle_login(self, body)
        elif path == "/api/auth/register":
            return auth_handler.handle_register(self, body)
        elif path == "/api/auth/logout":
            return auth_handler.handle_logout(self)
        elif path == "/api/apartments":
            return bql_handler.create_apartment(self, body)
        elif path == "/api/residents":
            return bql_handler.create_resident(self, body)
        elif path == "/api/temporary-residence":
            return bql_handler.create_temporary(self, body)
        elif path == "/api/vehicles":
            return bql_handler.create_vehicle(self, body)
        elif path == "/api/fees":
            return bql_handler.create_fee(self, body)
        elif path == "/api/proposals":
            return bql_handler.create_proposal(self, body)
        elif path == "/api/proposals/review":
            return bql_handler.review_proposal(self, body)
        elif path == "/api/periods":
            return ketoan_handler.create_period(self, body)
        elif path == "/api/utility-bills":
            return ketoan_handler.update_utility_bills(self, body)
        elif path == "/api/collect-fee":
            return ketoan_handler.collect_fee(self, body)
        elif path == "/api/users":
            return admin_handler.create_user(self, body)
        elif path == "/api/restore":
            return admin_handler.restore_database(self, body)
        elif path == "/api/resident/pay-online":
            return cudan_handler.pay_online(self, body)
        elif path == "/api/resident/apartment":
            return cudan_handler.update_apartment(self, body)
        elif path == "/api/resident/members":
            return cudan_handler.add_member(self, body)
        elif path == "/api/resident/vehicles":
            return cudan_handler.add_vehicle(self, body)

        send_json(self, {"success": False, "message": "Không tìm thấy API Endpoint!"}, 404)

    # ================================================================
    # 3. XỬ LÝ CÁC YÊU CẦU CẬP NHẬT DỮ LIỆU CHUẨN REST (HTTP PUT)
    # ================================================================
    def do_PUT(self):
        parsed_path = urllib.parse.urlparse(self.path)
        path = parsed_path.path.rstrip("/")
        parts = path.split("/")
        body = read_json_body(self)

        if body is None:
            return send_json(self, {"success": False, "message": "Dữ liệu JSON không hợp lệ!"}, 400)

        # PUT /api/users/{id}/toggle
        if path.startswith("/api/users/") and path.endswith("/toggle") and len(parts) >= 4 and parts[3].isdigit():
            return admin_handler.toggle_user(self, int(parts[3]))

        # PUT /api/users/{id}/approve (BQL hoặc Admin phê duyệt tài khoản Chủ hộ CHO_DUYET -> HOAT_DONG)
        if path.startswith("/api/users/") and path.endswith("/approve") and len(parts) >= 4 and parts[3].isdigit():
            return admin_handler.approve_user(self, int(parts[3]))

        # PUT /api/periods/{id}/toggle-lock (Kế toán khóa sổ / mở lại đợt thu)
        if path.startswith("/api/periods/") and path.endswith("/toggle-lock") and len(parts) >= 4 and parts[3].isdigit():
            return ketoan_handler.toggle_period_lock(self, int(parts[3]))

        # PUT /api/apartments/{id}
        if len(parts) == 4 and parts[1] == "api" and parts[2] == "apartments" and parts[3].isdigit():
            return bql_handler.update_apartment(self, int(parts[3]), body)

        # PUT /api/residents/{id}
        if len(parts) == 4 and parts[1] == "api" and parts[2] == "residents" and parts[3].isdigit():
            return bql_handler.update_resident(self, int(parts[3]), body)

        # PUT /api/temporary-residence/{id}
        if len(parts) == 4 and parts[1] == "api" and parts[2] == "temporary-residence" and parts[3].isdigit():
            return bql_handler.update_temporary(self, int(parts[3]), body)

        # PUT /api/vehicles/{id}
        if len(parts) == 4 and parts[1] == "api" and parts[2] == "vehicles" and parts[3].isdigit():
            return bql_handler.update_vehicle(self, int(parts[3]), body)

        # PUT /api/fees/{id}
        if len(parts) == 4 and parts[1] == "api" and parts[2] == "fees" and parts[3].isdigit():
            return bql_handler.update_fee(self, int(parts[3]), body)

        # PUT /api/utility-bills
        if path == "/api/utility-bills":
            return ketoan_handler.update_utility_bills(self, body)

        # PUT /api/resident/apartment
        if path == "/api/resident/apartment":
            return cudan_handler.update_apartment(self, body)

        # PUT /api/proposals/review
        if path == "/api/proposals/review":
            return bql_handler.review_proposal(self, body)

        send_json(self, {"success": False, "message": "Không tìm thấy PUT Endpoint!"}, 404)

    # ================================================================
    # 4. XỬ LÝ CÁC YÊU CẦU XÓA DỮ LIỆU (HTTP DELETE)
    # ================================================================
    def do_DELETE(self):
        parsed_path = urllib.parse.urlparse(self.path)
        path = parsed_path.path.rstrip("/")
        parts = path.split("/")

        # DELETE /api/users/{id}/reject (Từ chối tài khoản Chủ hộ đang CHO_DUYET)
        if path.startswith("/api/users/") and path.endswith("/reject") and len(parts) >= 4 and parts[3].isdigit():
            return admin_handler.reject_user(self, int(parts[3]))

        if len(parts) == 4 and parts[1] == "api" and parts[3].isdigit():
            resource = parts[2]
            item_id = int(parts[3])
            if resource == "apartments":
                return bql_handler.delete_apartment(self, item_id)
            elif resource == "residents":
                return bql_handler.delete_resident(self, item_id)
            elif resource == "vehicles":
                return bql_handler.delete_vehicle(self, item_id)
            elif resource == "temporary-residence":
                return bql_handler.delete_temporary(self, item_id)
            elif resource == "fees":
                return bql_handler.delete_fee(self, item_id)

        send_json(self, {"success": False, "message": "Không tìm thấy tài nguyên cần xóa!"}, 404)
