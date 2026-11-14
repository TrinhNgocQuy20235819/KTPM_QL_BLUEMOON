"""Nghiệp vụ dành cho căn hộ của tài khoản cư dân đang đăng nhập."""

import re

from .auth import APIError
from .database import connect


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
            apartment = conn.execute("""
                SELECT h.* FROM HO_KHAU h
                JOIN NGUOI_DUNG n ON n.ma_ho = h.ma_ho
                WHERE n.ma_tk = ? AND n.vai_tro = 'CU_DAN' AND n.trang_thai = 'HOAT_DONG'
            """, (user_id,)).fetchone()
            if not apartment:
                raise APIError(403, "Tài khoản chưa liên kết căn hộ. Vui lòng liên hệ Ban quản trị.", "APARTMENT_NOT_LINKED")
            conn.execute("UPDATE HO_KHAU SET so_dien_thoai = ? WHERE ma_ho = ?",
                         (phone.strip(), apartment["ma_ho"]))
            return {**dict(apartment), "so_dien_thoai": phone.strip()}
    finally:
        conn.close()
