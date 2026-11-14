"""Nghiệp vụ dành cho căn hộ của tài khoản cư dân đang đăng nhập."""

import re
import sqlite3
from datetime import date, datetime, timedelta, timezone

from .auth import APIError
from .database import connect

MEMBER_RELATIONS = ("Vợ", "Chồng", "Con", "Bố", "Mẹ", "Anh/Chị/Em", "Người thân", "Người thuê")


def linked_apartment(conn, user_id):
    apartment = conn.execute("""
        SELECT h.* FROM HO_KHAU h JOIN NGUOI_DUNG n ON n.ma_ho = h.ma_ho
        WHERE n.ma_tk = ? AND n.vai_tro = 'CU_DAN' AND n.trang_thai = 'HOAT_DONG'
    """, (user_id,)).fetchone()
    if not apartment:
        raise APIError(403, "Tài khoản chưa liên kết căn hộ. Vui lòng liên hệ Ban quản trị.", "APARTMENT_NOT_LINKED")
    return apartment


def update_contact(database_path, user_id, body):
    if set(body) != {"so_dien_thoai"}:
        raise APIError(400, "Chỉ được cập nhật số điện thoại liên hệ căn hộ.", "INVALID_FIELDS")
    phone = body["so_dien_thoai"]
    if not isinstance(phone, str) or not re.fullmatch(r"0[0-9]{9,10}", phone.strip()):
        raise APIError(400, "Số điện thoại cần có 10–11 chữ số, bắt đầu bằng 0.", "INVALID_PHONE")

    conn = connect(database_path)
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            apartment = linked_apartment(conn, user_id)
            conn.execute("UPDATE HO_KHAU SET so_dien_thoai = ? WHERE ma_ho = ?",
                         (phone.strip(), apartment["ma_ho"]))
            return {**dict(apartment), "so_dien_thoai": phone.strip()}
    finally:
        conn.close()


def list_members(database_path, user_id):
    conn = connect(database_path)
    try:
        conn.execute("BEGIN")
        apartment = linked_apartment(conn, user_id)
        return [dict(row) for row in conn.execute("""
            SELECT * FROM NHAN_KHAU WHERE ma_ho = ?
            ORDER BY (quan_he_chu_ho = 'Chủ hộ') DESC, ma_nk
        """, (apartment["ma_ho"],)).fetchall()]
    finally:
        conn.close()


def add_member(database_path, user_id, body):
    fields = ("ho_ten", "ngay_sinh", "gioi_tinh", "quan_he_chu_ho", "so_cccd", "so_dien_thoai")
    if set(body) - set(fields) or any(not isinstance(body.get(key, ""), str) for key in fields):
        raise APIError(400, "Thông tin thành viên không hợp lệ.", "INVALID_FIELDS")
    data = {key: body.get(key, "").strip() for key in fields}
    if not 1 <= len(data["ho_ten"]) <= 100:
        raise APIError(400, "Họ tên cần có từ 1 đến 100 ký tự.", "INVALID_NAME")
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", data["ngay_sinh"]):
            raise ValueError
        birthday = date.fromisoformat(data["ngay_sinh"])
        if birthday > datetime.now(timezone(timedelta(hours=7))).date():
            raise ValueError
    except ValueError:
        raise APIError(400, "Ngày sinh không hợp lệ hoặc nằm trong tương lai.", "INVALID_BIRTHDAY") from None
    if data["gioi_tinh"] not in ("NAM", "NU", "KHAC"):
        raise APIError(400, "Vui lòng chọn giới tính hợp lệ.", "INVALID_GENDER")
    if data["quan_he_chu_ho"] not in MEMBER_RELATIONS:
        raise APIError(400, "Quan hệ không hợp lệ. Thay đổi chủ hộ cần liên hệ Ban quản trị.", "INVALID_RELATION")
    if data["so_cccd"] and not re.fullmatch(r"[0-9]{12}", data["so_cccd"]):
        raise APIError(400, "CCCD cần có đúng 12 chữ số hoặc để trống.", "INVALID_CCCD")
    if data["so_dien_thoai"] and not re.fullmatch(r"0[0-9]{9,10}", data["so_dien_thoai"]):
        raise APIError(400, "Số điện thoại cần có 10–11 chữ số, bắt đầu bằng 0.", "INVALID_PHONE")

    conn = connect(database_path)
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            apartment = linked_apartment(conn, user_id)
            cursor = conn.execute("""
                INSERT INTO NHAN_KHAU
                (ma_ho, ho_ten, ngay_sinh, gioi_tinh, quan_he_chu_ho, so_cccd, so_dien_thoai)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (apartment["ma_ho"], data["ho_ten"], data["ngay_sinh"], data["gioi_tinh"],
                  data["quan_he_chu_ho"], data["so_cccd"] or None, data["so_dien_thoai"] or None))
            return dict(conn.execute("SELECT * FROM NHAN_KHAU WHERE ma_nk = ?", (cursor.lastrowid,)).fetchone())
    except sqlite3.IntegrityError as error:
        if "NHAN_KHAU.so_cccd" in str(error):
            raise APIError(409, "CCCD đã được đăng ký trong hệ thống.", "DUPLICATE_CCCD") from None
        raise
    finally:
        conn.close()
