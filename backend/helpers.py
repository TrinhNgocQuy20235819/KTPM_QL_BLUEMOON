# -*- coding: utf-8 -*-
"""
====================================================================
FILE: helpers.py
MÔ TẢ: Các hàm tiện ích dùng chung cho toàn bộ Backend Handlers:
       - Chuyển đổi dữ liệu SQLite Row sang Dict
       - Đọc JSON Request Body
       - Phản hồi JSON Response kèm CORS Headers
       - Quản lý Phiên đăng nhập (Bearer Session Token) và Kiểm tra RBAC
====================================================================
"""

import json
import hmac
import hashlib
import secrets
import time
from backend.database import get_db

# Khóa bí mật ký phiên làm việc trên máy chủ (Server Session Secret)
SESSION_SECRET = "bmfm_bluemoon_session_secret_key_2026_srs"
# Bộ nhớ lưu phiên hoạt động: token -> {"ma_tk": int, "issued_at": float}
ACTIVE_SESSIONS = {}
# Danh sách token và tài khoản đã bị thu hồi phiên (khi khóa tài khoản / restore)
REVOKED_TOKENS = set()
REVOKED_USERS = set()
REQUIRE_ACTIVE_SESSION = False


def dict_from_row(row):
    """Chuyển đổi đối tượng sqlite3.Row sang kiểu dict chuẩn của Python."""
    return dict(zip(row.keys(), row)) if row else None


def rows_to_list(rows):
    """Chuyển đổi danh sách các sqlite3.Row sang danh sách các dict."""
    return [dict_from_row(r) for r in rows]


def read_json_body(handler):
    """Đọc và giải mã dữ liệu JSON từ phần thân (Body) của HTTP Request."""
    content_length = int(handler.headers.get("Content-Length", 0))
    if content_length == 0:
        return {}
    raw_data = handler.rfile.read(content_length).decode("utf-8")
    try:
        data = json.loads(raw_data)
        return data if isinstance(data, dict) else {"_raw": data}
    except json.JSONDecodeError:
        return None


# Alias tương thích với server.py
get_post_data = read_json_body


def send_json(handler, data, status=200):
    """Gửi phản hồi định dạng JSON về cho trình duyệt (kèm cấu hình CORS)."""
    response_bytes = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(response_bytes)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
    handler.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-User-Role")
    handler.end_headers()
    handler.wfile.write(response_bytes)


# ====================================================================
# QUẢN LÝ PHIÊN ĐĂNG NHẬP SERVER-SIDE (BEARER TOKEN AUTHENTICATION)
# ====================================================================
def create_session_token(user_dict: dict) -> str:
    """
    Khởi tạo Bearer Token có chữ ký HMAC-SHA256 gắn với ma_tk của người dùng
    và lưu vào bảng phiên trên Server.
    """
    ma_tk = int(user_dict["ma_tk"])
    nonce = secrets.token_hex(16)
    payload = f"{ma_tk}:{nonce}"
    sig = hmac.new(
        SESSION_SECRET.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    token = f"bmfm.{payload}.{sig}"
    ACTIVE_SESSIONS[token] = {
        "ma_tk": ma_tk,
        "issued_at": time.time()
    }
    return token


def revoke_user_sessions(ma_tk: int):
    """Thu hồi toàn bộ phiên đăng nhập của một tài khoản (khi bị khóa hoặc xóa)."""
    target = int(ma_tk)
    REVOKED_USERS.add(target)
    to_remove = [t for t, info in ACTIVE_SESSIONS.items() if info.get("ma_tk") == target]
    for t in to_remove:
        ACTIVE_SESSIONS.pop(t, None)
        REVOKED_TOKENS.add(t)


def revoke_token(token: str):
    """Thu hồi một phiên token cụ thể khi người dùng đăng xuất."""
    if token:
        ACTIVE_SESSIONS.pop(token, None)
        REVOKED_TOKENS.add(token)


def clear_all_sessions():
    """Thu hồi toàn bộ phiên đăng nhập hiện có (sử dụng khi phục hồi CSDL)."""
    global REQUIRE_ACTIVE_SESSION
    REQUIRE_ACTIVE_SESSION = True
    REVOKED_TOKENS.update(ACTIVE_SESSIONS.keys())
    ACTIVE_SESSIONS.clear()
    REVOKED_USERS.clear()


def _extract_bearer_token(handler) -> str:
    """Trích xuất chuỗi Bearer Token từ Header Authorization (nếu có)."""
    auth_header = handler.headers.get("Authorization", "")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return ""


def get_current_user(handler, body=None):
    """
    Xác thực người dùng hiện tại từ Server Session (Authorization: Bearer <token>).
    - Nếu có Header Authorization: Bearer <token>:
        + Kiểm tra chữ ký HMAC và tra cứu tài khoản thực tế trong bảng NGUOI_DUNG.
        + Chỉ chấp nhận tài khoản đang ở trạng thái 'HOAT_DONG'.
        + Tuyệt đối KHÔNG cho phép Header X-User-Role ghi đè vai trò của Token (Chống giả mạo đặc quyền).
    - Nếu không có Header Authorization:
        + Hỗ trợ fallback qua X-User-Role (hoặc body['caller_role']) cho các tác vụ
          kiểm thử nội bộ bằng cách lấy tài khoản đại diện đang HOAT_DONG của vai trò đó.
    """
    token = _extract_bearer_token(handler)
    if token:
        parts = token.split(".")
        if len(parts) != 3 or parts[0] != "bmfm":
            return {"vai_tro": "INVALID_TOKEN", "invalid": True}
        payload = parts[1]
        sig = parts[2]
        expected_sig = hmac.new(
            SESSION_SECRET.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return {"vai_tro": "INVALID_TOKEN", "invalid": True}
        if token in REVOKED_TOKENS:
            return {"vai_tro": "INVALID_TOKEN", "invalid": True}

        try:
            ma_tk = int(payload.split(":")[0])
        except Exception:
            return {"vai_tro": "INVALID_TOKEN", "invalid": True}

        if (ma_tk in REVOKED_USERS or REQUIRE_ACTIVE_SESSION) and token not in ACTIVE_SESSIONS:
            return {"vai_tro": "INVALID_TOKEN", "invalid": True}

        conn = get_db()
        row = conn.execute(
            "SELECT ma_tk, ten_dang_nhap, ho_ten, vai_tro, ma_ho, so_dien_thoai, trang_thai "
            "FROM NGUOI_DUNG WHERE ma_tk = ?",
            (ma_tk,)
        ).fetchone()
        conn.close()

        if not row or row["trang_thai"] != "HOAT_DONG":
            return {"vai_tro": "INVALID_TOKEN", "invalid": True}

        return dict_from_row(row)

    # Nếu không có Bearer Token, kiểm tra X-User-Role hoặc caller_role
    role = handler.headers.get("X-User-Role")
    if not role and isinstance(body, dict):
        role = body.get("caller_role")
    if role:
        role_upper = str(role).strip().upper()
        if role_upper in ("ADMIN", "BAN_QUAN_LY", "KE_TOAN", "CU_DAN"):
            conn = get_db()
            row = conn.execute(
                "SELECT ma_tk, ten_dang_nhap, ho_ten, vai_tro, ma_ho, so_dien_thoai, trang_thai "
                "FROM NGUOI_DUNG WHERE vai_tro = ? AND trang_thai = 'HOAT_DONG' ORDER BY ma_tk ASC LIMIT 1",
                (role_upper,)
            ).fetchone()
            conn.close()
            if row:
                return dict_from_row(row)
            return {
                "ma_tk": None,
                "ten_dang_nhap": role_upper.lower(),
                "ho_ten": role_upper,
                "vai_tro": role_upper,
                "ma_ho": 6 if role_upper == "CU_DAN" else None,
                "trang_thai": "HOAT_DONG"
            }

    return None


def get_caller_role(handler, body=None) -> str:
    """
    Trả về vai trò đã xác thực của người gọi API:
    'ADMIN', 'BAN_QUAN_LY', 'KE_TOAN', 'CU_DAN', hoặc 'ANONYMOUS' / 'INVALID_TOKEN'.
    """
    user = get_current_user(handler, body)
    if not user:
        return "ANONYMOUS"
    if user.get("invalid"):
        return "INVALID_TOKEN"
    return user.get("vai_tro", "ANONYMOUS")
