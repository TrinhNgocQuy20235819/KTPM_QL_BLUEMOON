# -*- coding: utf-8 -*-
"""
Handler: Quản trị viên Hệ thống (ADMIN)
- UC11: Quản lý tài khoản cán bộ, phân quyền RBAC, khóa/mở khóa tài khoản
- UC12: Sao lưu & Phục hồi cơ sở dữ liệu (JSON)
"""
import sqlite3
from datetime import datetime
from backend.database import get_db
from backend.helpers import send_json

def get_users(handler):
    """Lấy danh sách người dùng hệ thống (GET /api/users) - UC11"""
    conn = get_db()
    cursor = conn.cursor()
    rows = cursor.execute("""
    SELECT ma_tk, ten_dang_nhap, ho_ten, vai_tro, so_dien_thoai, trang_thai, ngay_tao 
    FROM NGUOI_DUNG 
    ORDER BY ma_tk ASC
    """).fetchall()
    users = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": users})

def create_user(handler, body):
    """Tạo mới tài khoản cán bộ (POST /api/users) - UC11"""
    username = body.get('ten_dang_nhap', '').strip()
    password = body.get('mat_khau', '123456').strip()
    fullname = body.get('ho_ten', '').strip()
    role = body.get('vai_tro', 'KE_TOAN')
    phone = body.get('so_dien_thoai', '').strip()

    if not username or not fullname:
        send_json(handler, {"success": False, "message": "Tên đăng nhập và họ tên là bắt buộc!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO NGUOI_DUNG (ten_dang_nhap, mat_khau, ho_ten, vai_tro, so_dien_thoai)
        VALUES (?, ?, ?, ?, ?)
        """, (username, password, fullname, role, phone))
        conn.commit()
        conn.close()
        send_json(handler, {"success": True, "message": f"Đã tạo tài khoản cho {fullname} thành công!"})
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {"success": False, "message": f"Tên đăng nhập '{username}' đã tồn tại!"}, 400)

def toggle_user(handler, ma_tk):
    """Khóa hoặc Mở khóa tài khoản người dùng (PUT /api/users/<id>/toggle) - UC11"""
    conn = get_db()
    cursor = conn.cursor()
    user = cursor.execute("SELECT trang_thai FROM NGUOI_DUNG WHERE ma_tk = ?", (ma_tk,)).fetchone()
    if not user:
        conn.close()
        send_json(handler, {"success": False, "message": "Không tìm thấy người dùng"}, 404)
        return

    new_status = 'KHOA' if user['trang_thai'] == 'HOAT_DONG' else 'HOAT_DONG'
    cursor.execute("UPDATE NGUOI_DUNG SET trang_thai = ? WHERE ma_tk = ?", (new_status, ma_tk))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": f"Đã chuyển trạng thái tài khoản sang {new_status}"})

def backup_database(handler):
    """Sao lưu toàn bộ dữ liệu CSDL ra JSON (GET /api/backup) - UC12"""
    conn = get_db()
    cursor = conn.cursor()
    backup_data = {}
    tables = [
        'NGUOI_DUNG', 'HO_KHAU', 'NHAN_KHAU', 'TAM_TRU_TAM_VANG', 
        'PHUONG_TIEN', 'KHOAN_THU', 'DOT_THU', 'CHI_TIET_THU', 
        'PHIEU_THU', 'YEU_CAU_KIEN_NGHI'
    ]
    for t in tables:
        try:
            rows = cursor.execute(f"SELECT * FROM {t}").fetchall()
            backup_data[t] = [dict(r) for r in rows]
        except Exception:
            pass
    conn.close()
    send_json(handler, {
        "success": True, 
        "backup_date": datetime.now().isoformat(), 
        "database": backup_data
    })

def restore_database(handler, body):
    """Khôi phục dữ liệu CSDL từ tệp JSON sao lưu (POST /api/restore) - UC12"""
    backup = body.get('database')
    if not backup:
        send_json(handler, {"success": False, "message": "Dữ liệu phục hồi không hợp lệ!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    try:
        # Xóa sạch dữ liệu cũ theo thứ tự khóa ngoại
        for table in [
            'PHIEU_THU', 'CHI_TIET_THU', 'DOT_THU', 'KHOAN_THU', 
            'PHUONG_TIEN', 'TAM_TRU_TAM_VANG', 'NHAN_KHAU', 
            'YEU_CAU_KIEN_NGHI', 'HO_KHAU', 'NGUOI_DUNG'
        ]:
            try:
                cursor.execute(f"DELETE FROM {table}")
            except Exception:
                pass

        # Khôi phục theo thứ tự khóa ngoại cha trước, con sau
        restore_tables = [
            'NGUOI_DUNG', 'HO_KHAU', 'NHAN_KHAU', 'TAM_TRU_TAM_VANG', 
            'PHUONG_TIEN', 'KHOAN_THU', 'DOT_THU', 'CHI_TIET_THU', 
            'PHIEU_THU', 'YEU_CAU_KIEN_NGHI'
        ]
        for table in restore_tables:
            if table in backup and len(backup[table]) > 0:
                records = backup[table]
                columns = list(records[0].keys())
                placeholders = ', '.join(['?'] * len(columns))
                sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
                data_to_insert = [tuple(r[c] for c in columns) for r in records]
                cursor.executemany(sql, data_to_insert)

        conn.commit()
        conn.close()
        send_json(handler, {"success": True, "message": "Khôi phục dữ liệu hệ thống thành công!"})
    except Exception as e:
        conn.close()
        send_json(handler, {"success": False, "message": f"Lỗi trong quá trình khôi phục: {str(e)}"}, 500)
