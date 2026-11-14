"""Nghiệp vụ đăng nhập, phiên làm việc và thông tin cư dân theo tài khoản."""

import time

from .database import connect
from .security import hash_password, new_token, token_digest, verify_password

SESSION_SECONDS = 8 * 60 * 60
ATTEMPT_WINDOW = 15 * 60
MAX_FAILED_ATTEMPTS = 8
# Chi phí kiểm tra tương đương cho tên đăng nhập không tồn tại.
DUMMY_PASSWORD = hash_password(new_token())


class APIError(Exception):
    def __init__(self, status, message, code):
        super().__init__(message)
        self.status = status
        self.code = code


def public_user(row):
    return {key: row[key] for key in (
        "ma_tk", "ten_dang_nhap", "ho_ten", "vai_tro", "ma_ho", "so_dien_thoai"
    )}


class AuthService:
    def __init__(self, database_path):
        self.database_path = database_path

    def login(self, body, ip_address, previous_token=None):
        username = body.get("username")
        password = body.get("password")
        if (not isinstance(username, str) or not isinstance(password, str)
                or not username.strip() or not password
                or len(username) > 50 or len(password) > 1024):
            raise APIError(400, "Vui lòng nhập tên đăng nhập và mật khẩu hợp lệ.", "INVALID_INPUT")
        now = int(time.time())
        conn = connect(self.database_path)
        try:
            # Khóa ghi trước khi kiểm tra để các request đồng thời không vượt giới hạn.
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM LAN_DANG_NHAP_SAI WHERE thoi_diem <= ?", (now - ATTEMPT_WINDOW,))
            failures = conn.execute("""
                SELECT COUNT(*) FROM LAN_DANG_NHAP_SAI WHERE dia_chi_ip = ?
            """, (ip_address,)).fetchone()[0]
            if failures >= MAX_FAILED_ATTEMPTS:
                raise APIError(429, "Bạn đã thử quá nhiều lần. Vui lòng thử lại sau 15 phút.", "TOO_MANY_ATTEMPTS")
            user = conn.execute("SELECT * FROM NGUOI_DUNG WHERE ten_dang_nhap = ?", (username.strip(),)).fetchone()
            valid = verify_password(password, user["mat_khau_hash"] if user else DUMMY_PASSWORD)
            if not user or not valid:
                conn.execute("INSERT INTO LAN_DANG_NHAP_SAI(dia_chi_ip, thoi_diem) VALUES (?, ?)", (ip_address, now))
                conn.commit()
                raise APIError(401, "Tên đăng nhập hoặc mật khẩu chưa chính xác.", "INVALID_CREDENTIALS")
            if user["trang_thai"] != "HOAT_DONG":
                raise APIError(403, "Tài khoản đã bị khóa. Vui lòng liên hệ Ban quản trị.", "ACCOUNT_LOCKED")
            if user["vai_tro"] != "CU_DAN":
                raise APIError(403, "Cổng này dành cho tài khoản cư dân.", "RESIDENT_ONLY")
            token, csrf = new_token(), new_token()
            conn.execute("DELETE FROM PHIEN_DANG_NHAP WHERE het_han <= ?", (now,))
            if previous_token:
                conn.execute("DELETE FROM PHIEN_DANG_NHAP WHERE token_hash = ?", (token_digest(previous_token),))
            conn.execute("""
                INSERT INTO PHIEN_DANG_NHAP(token_hash, ma_tk, csrf_token, het_han)
                VALUES (?, ?, ?, ?)
            """, (token_digest(token), user["ma_tk"], csrf, now + SESSION_SECONDS))
            conn.execute("DELETE FROM LAN_DANG_NHAP_SAI WHERE dia_chi_ip = ?", (ip_address,))
            conn.commit()
            return token
        finally:
            conn.close()

    def current(self, token):
        if not token:
            raise APIError(401, "Vui lòng đăng nhập để tiếp tục.", "UNAUTHENTICATED")
        conn = connect(self.database_path)
        try:
            row = conn.execute("""
                SELECT n.*, p.csrf_token, p.het_han
                FROM PHIEN_DANG_NHAP p JOIN NGUOI_DUNG n ON n.ma_tk = p.ma_tk
                WHERE p.token_hash = ?
            """, (token_digest(token),)).fetchone()
            if (not row or row["het_han"] <= int(time.time())
                    or row["trang_thai"] != "HOAT_DONG" or row["vai_tro"] != "CU_DAN"):
                with conn:
                    conn.execute("DELETE FROM PHIEN_DANG_NHAP WHERE token_hash = ?", (token_digest(token),))
                raise APIError(401, "Phiên làm việc đã kết thúc. Vui lòng đăng nhập lại.", "SESSION_EXPIRED")
            apartment = conn.execute("SELECT * FROM HO_KHAU WHERE ma_ho = ?", (row["ma_ho"],)).fetchone()
            return {
                "user": public_user(row),
                "apartment": dict(apartment) if apartment else None,
                "csrf_token": row["csrf_token"],
            }
        finally:
            conn.close()

    def logout(self, token):
        conn = connect(self.database_path)
        try:
            with conn:
                conn.execute("DELETE FROM PHIEN_DANG_NHAP WHERE token_hash = ?", (token_digest(token),))
        finally:
            conn.close()
