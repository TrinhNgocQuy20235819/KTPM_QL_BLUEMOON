# -*- coding: utf-8 -*-
"""
Bộ điều phối yêu cầu (Router / Dispatcher)
Ánh xạ các HTTP Request (GET, POST, PUT, DELETE) tới các Handler theo từng vai trò (Role)
"""
from backend.helpers import send_json, serve_static_file
from backend.handlers import (
    auth_handler,
    admin_handler,
    bqt_handler,
    ketoan_handler,
    cudan_handler
)

def route_get(handler, path, query_params):
    """Điều phối các yêu cầu GET"""
    # 1. Ban Quản Trị & Chung
    if path == '/api/apartments':
        return bqt_handler.get_apartments(handler)
    elif path == '/api/residents':
        return bqt_handler.get_residents(handler, query_params)
    elif path == '/api/temporary-residence':
        return bqt_handler.get_temporary(handler)
    elif path == '/api/vehicles':
        return bqt_handler.get_vehicles(handler)
    elif path == '/api/fees':
        return bqt_handler.get_fees(handler)
    elif path == '/api/proposals':
        return bqt_handler.get_proposals(handler, query_params)

    # 2. Kế Toán & Thu Ngân
    elif path == '/api/periods':
        return ketoan_handler.get_periods(handler)
    elif path.startswith('/api/periods/') and path.endswith('/details'):
        # Dạng: /api/periods/<ma_dot>/details
        try:
            ma_dot = int(path.split('/')[3])
            return ketoan_handler.get_period_details(handler, ma_dot, query_params)
        except Exception:
            return send_json(handler, {"success": False, "message": "Mã đợt thu không hợp lệ"}, 400)
    elif path == '/api/household-debt':
        return ketoan_handler.get_household_debt(handler, query_params)
    elif path == '/api/receipts':
        return ketoan_handler.get_receipts(handler, query_params)
    elif path == '/api/statistics':
        return ketoan_handler.get_statistics(handler)

    # 3. Quản Trị Viên (Admin)
    elif path == '/api/users':
        return admin_handler.get_users(handler)
    elif path == '/api/backup':
        return admin_handler.backup_database(handler)

    # 4. Cư Dân (Portal)
    elif path == '/api/resident/portal':
        return cudan_handler.get_portal(handler, query_params)

    # 5. Phục vụ file tĩnh (Frontend SPA)
    else:
        serve_static_file(handler, path)


def route_post(handler, path, body):
    """Điều phối các yêu cầu POST"""
    # 1. Xác thực & Đăng nhập
    if path == '/api/auth/login':
        return auth_handler.handle_login(handler, body)
    elif path == '/api/auth/register':
        return auth_handler.handle_register(handler, body)

    # 2. Ban Quản Trị
    elif path == '/api/apartments':
        return bqt_handler.create_apartment(handler, body)
    elif path == '/api/residents':
        return bqt_handler.create_resident(handler, body)
    elif path == '/api/temporary-residence':
        return bqt_handler.create_temporary(handler, body)
    elif path == '/api/vehicles':
        return bqt_handler.create_vehicle(handler, body)
    elif path == '/api/fees':
        return bqt_handler.create_fee(handler, body)
    elif path == '/api/proposals/review':
        return bqt_handler.review_proposal(handler, body)

    # 3. Kế Toán
    elif path == '/api/periods':
        return ketoan_handler.create_period(handler, body)
    elif path == '/api/utility-bills':
        return ketoan_handler.update_utility_bills(handler, body)
    elif path == '/api/collect-fee':
        return ketoan_handler.collect_fee(handler, body)

    # 4. Quản Trị Viên (Admin)
    elif path == '/api/users':
        return admin_handler.create_user(handler, body)
    elif path == '/api/restore':
        return admin_handler.restore_database(handler, body)

    # 5. Cư Dân
    elif path == '/api/resident/pay-online':
        return cudan_handler.pay_online(handler, body)
    elif path == '/api/proposals':
        return cudan_handler.create_proposal(handler, body)
    elif path == '/api/resident/members':
        return cudan_handler.add_member(handler, body)
    elif path == '/api/resident/vehicles':
        return cudan_handler.add_vehicle(handler, body)
    elif path == '/api/resident/apartment':
        return cudan_handler.update_apartment(handler, body)

    else:
        send_json(handler, {"success": False, "message": "Endpoint không tồn tại"}, 404)


def route_put(handler, path, body):
    """Điều phối các yêu cầu PUT"""
    # Quản Trị Viên: Khóa / Mở khóa tài khoản
    if path.startswith('/api/users/') and path.endswith('/toggle'):
        try:
            ma_tk = int(path.split('/')[3])
            return admin_handler.toggle_user(handler, ma_tk)
        except Exception:
            return send_json(handler, {"success": False, "message": "Mã tài khoản không hợp lệ"}, 400)

    send_json(handler, {"success": False, "message": "Endpoint không hỗ trợ"}, 404)


def route_delete(handler, path):
    """Điều phối các yêu cầu DELETE"""
    try:
        if path.startswith('/api/apartments/'):
            ma_ho = int(path.split('/')[-1])
            return bqt_handler.delete_apartment(handler, ma_ho)

        elif path.startswith('/api/residents/'):
            ma_nk = int(path.split('/')[-1])
            return bqt_handler.delete_resident(handler, ma_nk)

        elif path.startswith('/api/vehicles/'):
            ma_pt = int(path.split('/')[-1])
            return bqt_handler.delete_vehicle(handler, ma_pt)

        elif path.startswith('/api/temporary-residence/'):
            ma_ttv = int(path.split('/')[-1])
            return bqt_handler.delete_temporary(handler, ma_ttv)
    except Exception as e:
        return send_json(handler, {"success": False, "message": f"Tham số ID không hợp lệ: {str(e)}"}, 400)

    send_json(handler, {"success": False, "message": "Endpoint không hỗ trợ"}, 404)
