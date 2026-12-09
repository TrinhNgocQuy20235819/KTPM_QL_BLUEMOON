# -*- coding: utf-8 -*-
"""
====================================================================
DỰ ÁN QUẢN LÝ THU PHÍ CHUNG CƯ BLUE MOON (BMFM)
Module: auth_handler.py
Phụ trách: Vũ Quang Nhật - MSSV: 20235800
Mô tả: Xử lý Đăng nhập (4 vai trò), Đăng ký Chủ hộ (UC01, BR-16),
       Băm mật khẩu có Salt (BR-01) và Kiểm soát phiên RBAC (BR-02).
====================================================================
"""

import hashlib
import os
import secrets
import sqlite3

# Bộ nhớ lưu phiên đăng nhập phía máy chủ: { token: {ma_tk, ten_dang_nhap, ho_ten, vai_tro, ma_ho} }
ACTIVE_SESSIONS = {}


# ====================================================================
# 1. TIỆN ÍCH BĂM & KIỂM TRA MẬT KHẨU CÓ SALT (BR-01)
# ====================================================================
def hash_password(plain_password: str) -> str:
    """Băm mật khẩu bằng PBKDF2-HMAC-SHA256 kèm Salt 16-byte ngẫu nhiên."""
    if plain_password.startswith("pbkdf2:sha256:"):
        return plain_password
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"pbkdf2:sha256:{salt}:{dk.hex()}"


def verify_password(plain_password: str, stored_password: str) -> bool:
    """Đối chiếu mật khẩu nhập vào với chuỗi băm trong CSDL."""
    if not stored_password:
        return False
    if stored_password.startswith("pbkdf2:sha256:"):
        try:
            _, _, salt, expected_hash = stored_password.split(":", 3)
            dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), 100_000)
            return secrets.compare_digest(dk.hex(), expected_hash)
        except ValueError:
            return False
    # Tương thích ngược nếu dữ liệu cũ chưa kịp băm
    return secrets.compare_digest(plain_password, stored_password)


# ====================================================================
# 2. QUẢN LÝ PHIÊN & XÁC THỰC RBAC PHÍA MÁY CHỦ (BR-02, BR-12)
# ====================================================================
def create_session(user_row: dict) -> str:
    """Khởi tạo Bearer Token mới và lưu thông tin định danh trên Server."""
    token = secrets.token_urlsafe(32)
    ACTIVE_SESSIONS[token] = {
        "ma_tk": user_row["ma_tk"],
        "ten_dang_nhap": user_row["ten_dang_nhap"],
        "ho_ten": user_row["ho_ten"],
        "vai_tro": user_row["vai_tro"],
        "ma_ho": user_row["ma_ho"],
    }
    return token


def revoke_user_sessions(ma_tk: int):
    """Thu hồi ngay lập tức mọi phiên đang hoạt động khi tài khoản bị KHÓA (BR-12)."""
    tokens_to_remove = [t for t, info in ACTIVE_SESSIONS.items() if info["ma_tk"] == ma_tk]
    for t in tokens_to_remove:
        ACTIVE_SESSIONS.pop(t, None)


def get_authenticated_user(headers, db_conn=None):
    """
    Trích xuất thông tin người dùng thực tế từ Header 'Authorization: Bearer <token>'.
    Tuyệt đối không tin header vai trò tự khai báo từ Client (NFR-SEC-01).
    Trả về dict user nếu hợp lệ, hoặc None nếu chưa đăng nhập / hết hạn / bị khóa.
    """
    auth_header = headers.get("Authorization", "").strip()
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:].strip()
    session_info = ACTIVE_SESSIONS.get(token)
    if not session_info:
        return None

    # Nếu có truyền kết nối DB, kiểm tra lại trạng thái mới nhất trong CSDL (BR-12)
    if db_conn is not None:
        row = db_conn.execute(
            "SELECT ma_tk, ten_dang_nhap, ho_ten, vai_tro, ma_ho, trang_thai FROM NGUOI_DUNG WHERE ma_tk = ?",
            (session_info["ma_tk"],),
        ).fetchone()
        if not row or row["trang_thai"] != "HOAT_DONG":
            revoke_user_sessions(session_info["ma_tk"])
            return None
        session_info["vai_tro"] = row["vai_tro"]
        session_info["ma_ho"] = row["ma_ho"]

    return session_info


# ====================================================================
# 3. XỬ LÝ ENDPOINT ĐĂNG NHẬP & ĐĂNG KÝ CHỦ HỘ (UC01)
# ====================================================================
def handle_login(body: dict, get_db_func):
    """
    POST /api/auth/login
    Trả về tuple: (response_dict, http_status_code)
    """
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", "")).strip()

    if not username or not password:
        return {
            "success": False,
            "error_code": "ERR_MISSING_CREDENTIALS",
            "message": "Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu!",
        }, 400

    conn = get_db_func()
    try:
        user = conn.execute(
            """
            SELECT u.ma_tk, u.ten_dang_nhap, u.mat_khau, u.ho_ten, u.vai_tro,
                   u.ma_ho, u.so_dien_thoai, u.trang_thai, h.so_can_ho
            FROM NGUOI_DUNG u
            LEFT JOIN HO_KHAU h ON u.ma_ho = h.ma_ho
            WHERE u.ten_dang_nhap = ?
            """,
            (username,),
        ).fetchone()

        if not user or not verify_password(password, user["mat_khau"]):
            return {
                "success": False,
                "error_code": "ERR_INVALID_CREDENTIALS",
                "message": "Tên đăng nhập hoặc mật khẩu không chính xác!",
            }, 401

        if user["trang_thai"] == "CHO_DUYET":
            return {
                "success": False,
                "error_code": "ERR_ACCOUNT_PENDING",
                "message": "Tài khoản của bạn đang chờ Ban Quản Trị phê duyệt. Vui lòng quay lại sau!",
            }, 403

        if user["trang_thai"] == "KHOA":
            return {
                "success": False,
                "error_code": "ERR_ACCOUNT_LOCKED",
                "message": "Tài khoản của bạn đã bị khóa bởi Quản trị viên Hệ thống!",
            }, 403

        user_data = {
            "ma_tk": user["ma_tk"],
            "ten_dang_nhap": user["ten_dang_nhap"],
            "ho_ten": user["ho_ten"],
            "vai_tro": user["vai_tro"],
            "ma_ho": user["ma_ho"],
            "so_can_ho": user["so_can_ho"],
            "so_dien_thoai": user["so_dien_thoai"],
            "trang_thai": user["trang_thai"],
        }
        token = create_session(user_data)

        return {
            "success": True,
            "message": f"Đăng nhập thành công! Xin chào {user['ho_ten']}.",
            "token": token,
            "user": user_data,
        }, 200
    finally:
        conn.close()


def handle_register(body: dict, get_db_func):
    """
    POST /api/auth/register (UC01 & BR-16)
    Chỉ dành cho Chủ hộ chính thức đăng ký; lưu trạng thái 'CHO_DUYET'.
    Trả về tuple: (response_dict, http_status_code)
    """
    so_can_ho = str(body.get("so_can_ho", "")).strip().upper()
    fullname = str(body.get("fullname") or body.get("ho_ten", "")).strip()
    phone = str(body.get("phone") or body.get("so_dien_thoai", "")).strip()
    so_cccd = str(body.get("so_cccd", "")).strip()
    username = str(body.get("username") or body.get("ten_dang_nhap", "")).strip()
    password = str(body.get("password") or body.get("mat_khau", "")).strip()

    # 1. Kiểm tra dữ liệu đầu vào cơ bản
    if not all([so_can_ho, fullname, phone, so_cccd, username, password]):
        return {
            "success": False,
            "error_code": "ERR_MISSING_FIELDS",
            "message": "Vui lòng nhập đầy đủ: Số căn hộ, Họ tên, SĐT, Số CCCD 12 số, Tên đăng nhập và Mật khẩu!",
        }, 400

    if len(so_cccd) != 12 or not so_cccd.isdigit():
        return {
            "success": False,
            "error_code": "ERR_INVALID_CCCD",
            "message": "Số CCCD không hợp lệ (bắt buộc gồm đúng 12 chữ số)!",
        }, 400

    if len(password) < 6:
        return {
            "success": False,
            "error_code": "ERR_WEAK_PASSWORD",
            "message": "Mật khẩu phải có tối thiểu 6 ký tự!",
        }, 400

    conn = get_db_func()
    try:
        cursor = conn.cursor()

        # 2. Kiểm tra căn hộ phải tồn tại sẵn trong HO_KHAU (cư dân không tự tạo căn hộ)
        ho = cursor.execute(
            "SELECT ma_ho, so_can_ho, ma_chu_ho FROM HO_KHAU WHERE so_can_ho = ?",
            (so_can_ho,),
        ).fetchone()
        if not ho:
            return {
                "success": False,
                "error_code": "ERR_APARTMENT_NOT_FOUND",
                "message": f"Căn hộ '{so_can_ho}' chưa tồn tại trong hệ thống. Vui lòng liên hệ Ban Quản Trị!",
            }, 400

        if not ho["ma_chu_ho"]:
            return {
                "success": False,
                "error_code": "ERR_OWNER_NOT_DECLARED",
                "message": f"Căn hộ '{so_can_ho}' chưa được BQT khai báo hồ sơ Chủ hộ!",
            }, 403

        # 3. Đối chiếu CCCD + SĐT với hồ sơ Chủ hộ (HO_KHAU.ma_chu_ho) trong NHAN_KHAU
        chu_ho = cursor.execute(
            "SELECT ma_nk, ho_ten, so_cccd, so_dien_thoai FROM NHAN_KHAU WHERE ma_nk = ? AND ma_ho = ?",
            (ho["ma_chu_ho"], ho["ma_ho"]),
        ).fetchone()

        if (
            not chu_ho
            or (chu_ho["so_cccd"] or "").strip() != so_cccd
            or (chu_ho["so_dien_thoai"] or "").strip() != phone
        ):
            return {
                "success": False,
                "error_code": "ERR_OWNER_MISMATCH",
                "message": "Thông tin Số CCCD hoặc Số điện thoại không khớp với hồ sơ Chủ hộ đã đăng ký tại BQT!",
            }, 403

        # 4. Kiểm tra căn hộ đã có tài khoản cư dân chưa (409 Conflict)
        existing_apt_acc = cursor.execute(
            "SELECT ma_tk FROM NGUOI_DUNG WHERE ma_ho = ? AND vai_tro = 'CU_DAN'",
            (ho["ma_ho"],),
        ).fetchone()
        if existing_apt_acc:
            return {
                "success": False,
                "error_code": "ERR_APARTMENT_HAS_ACCOUNT",
                "message": f"Căn hộ '{so_can_ho}' đã có tài khoản Chủ hộ trên hệ thống!",
            }, 409

        # 5. Kiểm tra trùng tên đăng nhập (409 Conflict)
        existing_username = cursor.execute(
            "SELECT ma_tk FROM NGUOI_DUNG WHERE ten_dang_nhap = ?",
            (username,),
        ).fetchone()
        if existing_username:
            return {
                "success": False,
                "error_code": "ERR_USERNAME_EXISTS",
                "message": f"Tên đăng nhập '{username}' đã tồn tại. Vui lòng chọn tên khác!",
            }, 409

        # 6. Lưu tài khoản mới với mật khẩu băm và trạng thái CHO_DUYET
        hashed_pw = hash_password(password)
        cursor.execute(
            """
            INSERT INTO NGUOI_DUNG (ten_dang_nhap, mat_khau, ho_ten, vai_tro, ma_ho, so_dien_thoai, trang_thai)
            VALUES (?, ?, ?, 'CU_DAN', ?, ?, 'CHO_DUYET')
            """,
            (username, hashed_pw, chu_ho["ho_ten"], ho["ma_ho"], phone),
        )
        new_id = cursor.lastrowid
        conn.commit()

        return {
            "success": True,
            "message": f"Đăng ký tài khoản '{username}' cho Chủ hộ căn hộ {so_can_ho} thành công! Tài khoản đang ở trạng thái CHỜ DUYỆT bởi Ban Quản Trị.",
            "user": {
                "ma_tk": new_id,
                "ten_dang_nhap": username,
                "ho_ten": chu_ho["ho_ten"],
                "vai_tro": "CU_DAN",
                "ma_ho": ho["ma_ho"],
                "so_can_ho": so_can_ho,
                "trang_thai": "CHO_DUYET",
            },
        }, 201
    except sqlite3.IntegrityError as e:
        return {
            "success": False,
            "error_code": "ERR_DB_CONFLICT",
            "message": f"Xung đột dữ liệu khi đăng ký: {str(e)}",
        }, 409
    finally:
        conn.close()


def handle_logout(headers):
    """POST /api/auth/logout - Hủy phiên đăng nhập hiện tại."""
    auth_header = headers.get("Authorization", "").strip()
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        ACTIVE_SESSIONS.pop(token, None)
    return {"success": True, "message": "Đã đăng xuất khỏi hệ thống."}, 200

def handle_me(headers, get_db_func):
    """GET /api/auth/me - Kiểm tra phiên hiện tại khi tải lại trang."""
    conn = get_db_func()
    try:
        user = get_authenticated_user(headers, conn)
        if not user:
            return {"success": False, "message": "Phiên đăng nhập không hợp lệ hoặc đã hết hạn!"}, 401
        return {"success": True, "user": user}, 200
    finally:
        conn.close()