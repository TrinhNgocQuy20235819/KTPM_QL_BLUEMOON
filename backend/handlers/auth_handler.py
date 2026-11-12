# -*- coding: utf-8 -*-
"""
Handler: Xác thực & Đăng nhập / Đăng ký (UC01)
Dành cho tất cả vai trò: ADMIN, BAN_QUAN_TRI, KE_TOAN, CU_DAN
"""
from backend.database import get_db
from backend.helpers import send_json

def handle_login(handler, body):
    """Xử lý đăng nhập hệ thống (POST /api/auth/login)"""
    username = body.get('username', '').strip()
    password = body.get('password', '').strip()

    conn = get_db()
    cursor = conn.cursor()
    user = cursor.execute("""
    SELECT ma_tk, ten_dang_nhap, ho_ten, vai_tro, ma_ho, trang_thai 
    FROM NGUOI_DUNG 
    WHERE ten_dang_nhap = ? AND mat_khau = ?
    """, (username, password)).fetchone()
    conn.close()

    if user:
        if user['trang_thai'] == 'KHOA':
            send_json(handler, {"success": False, "message": "Tài khoản của bạn đã bị khóa bởi Quản trị viên!"}, 403)
        else:
            send_json(handler, {
                "success": True,
                "message": "Đăng nhập thành công!",
                "user": dict(user)
            })
    else:
        send_json(handler, {"success": False, "message": "Tên đăng nhập hoặc mật khẩu không chính xác!"}, 401)

def handle_register(handler, body):
    """Xử lý đăng ký tài khoản mới (POST /api/auth/register)"""
    username = body.get('username', '').strip()
    password = body.get('password', '').strip()
    fullname = body.get('fullname', '').strip()
    phone = body.get('phone', '').strip()
    so_can_ho = body.get('so_can_ho', '').strip().upper()
    role = body.get('role', 'CU_DAN')
    so_cccd = body.get('so_cccd', '').strip() or None

    if not username or not password or not fullname:
        send_json(handler, {"success": False, "message": "Vui lòng nhập đầy đủ Tên đăng nhập, Mật khẩu và Họ tên!"}, 400)
        return

    if len(password) < 6:
        send_json(handler, {"success": False, "message": "Mật khẩu bảo mật phải có ít nhất 6 ký tự!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()

    existing = cursor.execute("SELECT ma_tk FROM NGUOI_DUNG WHERE ten_dang_nhap = ?", (username,)).fetchone()
    if existing:
        conn.close()
        send_json(handler, {"success": False, "message": f"Tên đăng nhập '{username}' đã được đăng ký! Vui lòng chọn tên khác."}, 400)
        return

    ma_ho = None
    if so_can_ho:
        ho = cursor.execute("SELECT ma_ho FROM HO_KHAU WHERE so_can_ho = ?", (so_can_ho,)).fetchone()
        if ho:
            ma_ho = ho['ma_ho']
        else:
            cursor.execute("""
            INSERT INTO HO_KHAU (so_can_ho, dien_tich, so_tang, trang_thai, ngay_chuyen_den)
            VALUES (?, ?, ?, 'DANG_O', CURRENT_DATE)
            """, (so_can_ho, 75.0, 1))
            ma_ho = cursor.lastrowid

    try:
        cursor.execute("""
        INSERT INTO NGUOI_DUNG (ten_dang_nhap, mat_khau, ho_ten, vai_tro, ma_ho, so_dien_thoai, trang_thai)
        VALUES (?, ?, ?, ?, ?, ?, 'HOAT_DONG')
        """, (username, password, fullname, role, ma_ho, phone))
        new_user_id = cursor.lastrowid

        # Tự động đồng bộ vào danh sách nhân khẩu nếu là cư dân
        if role == 'CU_DAN' and ma_ho:
            nk = cursor.execute("SELECT ma_nk FROM NHAN_KHAU WHERE ma_ho = ? AND ho_ten = ?", (ma_ho, fullname)).fetchone()
            if not nk:
                cursor.execute("""
                INSERT INTO NHAN_KHAU (ma_ho, ho_ten, ngay_sinh, gioi_tinh, so_cccd, quan_he_chu_ho, so_dien_thoai)
                VALUES (?, ?, '1990-01-01', 'NAM', ?, 'Chủ hộ', ?)
                """, (ma_ho, fullname, so_cccd, phone))
                new_nk_id = cursor.lastrowid
                cursor.execute("UPDATE HO_KHAU SET ma_chu_ho = ? WHERE ma_ho = ? AND (ma_chu_ho IS NULL OR ma_chu_ho = '')", (new_nk_id, ma_ho))

        conn.commit()
        created = cursor.execute("""
        SELECT ma_tk, ten_dang_nhap, ho_ten, vai_tro, ma_ho, so_dien_thoai, trang_thai
        FROM NGUOI_DUNG WHERE ma_tk = ?
        """, (new_user_id,)).fetchone()
        conn.close()

        send_json(handler, {
            "success": True,
            "message": f"Chúc mừng! Đăng ký tài khoản '{username}' thành công!",
            "user": dict(created)
        }, 201)
    except Exception as e:
        conn.close()
        send_json(handler, {"success": False, "message": f"Lỗi đăng ký tài khoản: {str(e)}"}, 500)
