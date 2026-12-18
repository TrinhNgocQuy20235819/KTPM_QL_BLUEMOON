# -*- coding: utf-8 -*-
"""
====================================================================
FILE: auth_handler.py
MÔ TẢ: Xử lý nghiệp vụ Xác thực người dùng (UC01 - BR-01, BR-02, BR-16):
       - Đăng nhập đa vai trò với kiểm tra mật khẩu băm có muối
       - Chặn đăng nhập đối với tài khoản CHO_DUYET hoặc KHOA (HTTP 403)
       - Cấp phát Server Session Token (Bearer Token)
       - Đăng ký tài khoản Chủ hộ mới: Kiểm tra căn hộ tồn tại, đối chiếu
         hồ sơ Chủ hộ (CCCD/SĐT), tạo tài khoản ở trạng thái CHO_DUYET.
====================================================================
"""

from backend.database import get_db, hash_password, verify_password
from backend.helpers import (
    dict_from_row,
    send_json,
    create_session_token,
    get_current_user,
    revoke_token,
    _extract_bearer_token,
)


def handle_login(handler, body):
    """
    POST /api/auth/login
    Xác thực tài khoản người dùng, kiểm tra trạng thái HOAT_DONG và cấp Bearer Token.
    """
    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu yêu cầu không hợp lệ!"}, 400)

    username = str(body.get("username") or body.get("ten_dang_nhap") or "").strip()
    password = str(body.get("password") or body.get("mat_khau") or "").strip()

    if not username or not password:
        return send_json(handler, {"success": False, "message": "Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu!"}, 400)

    conn = get_db()
    user_row = conn.execute("""
        SELECT nd.ma_tk, nd.ten_dang_nhap, nd.mat_khau, nd.ho_ten, nd.vai_tro, nd.ma_ho,
               nd.so_dien_thoai, nd.trang_thai,
               hk.so_can_ho, hk.dien_tich, hk.so_tang
        FROM NGUOI_DUNG nd
        LEFT JOIN HO_KHAU hk ON nd.ma_ho = hk.ma_ho
        WHERE nd.ten_dang_nhap = ?
    """, (username,)).fetchone()
    conn.close()

    if not user_row or not verify_password(password, user_row["mat_khau"]):
        return send_json(handler, {"success": False, "message": "Tên đăng nhập hoặc mật khẩu không chính xác!"}, 401)

    if user_row["trang_thai"] == "CHO_DUYET":
        return send_json(handler, {
            "success": False,
            "message": "Tài khoản của bạn đang ở trạng thái CHỜ DUYỆT (CHO_DUYET). Vui lòng chờ Ban Quản Lý hoặc Quản lý viên phê duyệt!"
        }, 403)

    if user_row["trang_thai"] == "KHOA":
        return send_json(handler, {
            "success": False,
            "message": "Tài khoản này đã bị Quản lý viên khóa quyền truy cập!"
        }, 403)

    user_dict = dict_from_row(user_row)
    user_dict.pop("mat_khau", None)
    user_dict["role"] = user_dict["vai_tro"]
    user_dict["username"] = user_dict["ten_dang_nhap"]
    user_dict["fullname"] = user_dict["ho_ten"]

    token = create_session_token(user_dict)

    send_json(handler, {
        "success": True,
        "message": "Đăng nhập thành công!",
        "token": token,
        "user": user_dict
    })


def handle_register(handler, body):
    """
    POST /api/auth/register
    Đăng ký tài khoản dành cho Chủ hộ (UC01 - BR-16):
    1. Cư dân không được tự tạo mới căn hộ (so_can_ho phải tồn tại sẵn trong HO_KHAU).
    2. Chỉ Chủ hộ đại diện (HO_KHAU.ma_chu_ho -> NHAN_KHAU) có số CCCD khớp với hồ sơ BQL
       mới được phép đăng ký tài khoản cho căn hộ (Mỗi căn hộ tối đa 01 tài khoản Chủ hộ).
    3. Tài khoản mới được khởi tạo ở trạng thái 'CHO_DUYET' và mật khẩu được băm có muối.
    """
    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu đăng ký không hợp lệ!"}, 400)

    username = str(body.get("username") or body.get("ten_dang_nhap") or "").strip()
    password = str(body.get("password") or body.get("mat_khau") or "").strip()
    fullname = str(body.get("fullname") or body.get("ho_ten") or "").strip()
    phone = str(body.get("phone") or body.get("so_dien_thoai") or "").strip()
    so_can_ho = str(body.get("so_can_ho") or "").strip().upper()
    so_cccd = str(body.get("so_cccd") or "").strip()

    if not username or not password or not fullname or not so_can_ho:
        return send_json(handler, {
            "success": False,
            "message": "Vui lòng điền đầy đủ Tên đăng nhập, Mật khẩu, Họ tên và Số căn hộ!"
        }, 400)

    if len(password) < 6:
        return send_json(handler, {
            "success": False,
            "message": "Mật khẩu phải có độ dài tối thiểu 6 ký tự!"
        }, 400)

    conn = get_db()
    try:
        # 1. Kiểm tra trùng tên đăng nhập
        existing_user = conn.execute(
            "SELECT ma_tk FROM NGUOI_DUNG WHERE ten_dang_nhap = ?",
            (username,)
        ).fetchone()
        if existing_user:
            conn.close()
            return send_json(handler, {
                "success": False,
                "message": f"Tên đăng nhập '{username}' đã tồn tại! Vui lòng chọn tên khác."
            }, 409)

        # 2. Kiểm tra căn hộ phải tồn tại sẵn trong HO_KHAU (BR-16: Cư dân không được tự tạo căn hộ)
        apt_row = conn.execute(
            "SELECT ma_ho, so_can_ho, dien_tich, so_tang, ma_chu_ho, trang_thai FROM HO_KHAU WHERE UPPER(so_can_ho) = ?",
            (so_can_ho,)
        ).fetchone()
        if not apt_row:
            conn.close()
            return send_json(handler, {
                "success": False,
                "message": f"Căn hộ '{so_can_ho}' không tồn tại trên hệ thống! Cư dân không được tự khởi tạo căn hộ mới."
            }, 400)

        ma_ho = apt_row["ma_ho"]

        # 3. Kiểm tra mỗi căn hộ chỉ được cấp tối đa 01 tài khoản Chủ hộ
        existing_apt_account = conn.execute(
            "SELECT ma_tk, ten_dang_nhap, trang_thai FROM NGUOI_DUNG WHERE ma_ho = ? AND vai_tro = 'CU_DAN'",
            (ma_ho,)
        ).fetchone()
        if existing_apt_account:
            conn.close()
            return send_json(handler, {
                "success": False,
                "message": f"Căn hộ {so_can_ho} đã có tài khoản Chủ hộ ('{existing_apt_account['ten_dang_nhap']}'). Mỗi căn hộ chỉ được cấp 01 tài khoản đại diện!"
            }, 409)

        # 4. Đối chiếu thông tin Chủ hộ (HO_KHAU.ma_chu_ho -> NHAN_KHAU) theo BR-16
        owner_row = None
        if apt_row["ma_chu_ho"]:
            owner_row = conn.execute(
                "SELECT ma_nk, ho_ten, so_cccd, so_dien_thoai FROM NHAN_KHAU WHERE ma_nk = ?",
                (apt_row["ma_chu_ho"],)
            ).fetchone()
        if not owner_row:
            owner_row = conn.execute(
                "SELECT ma_nk, ho_ten, so_cccd, so_dien_thoai FROM NHAN_KHAU WHERE ma_ho = ? AND quan_he_chu_ho = 'Chủ hộ' LIMIT 1",
                (ma_ho,)
            ).fetchone()

        if not owner_row:
            conn.close()
            return send_json(handler, {
                "success": False,
                "message": f"Căn hộ {so_can_ho} chưa được Ban Quản Lý khai báo hồ sơ Chủ hộ. Vui lòng liên hệ BQL trước khi đăng ký tài khoản!"
            }, 403)

        # Kiểm tra CCCD của Chủ hộ (bắt buộc khớp với CCCD trong hồ sơ BQL)
        expected_cccd = (owner_row["so_cccd"] or "").strip()
        if expected_cccd:
            if not so_cccd or so_cccd != expected_cccd:
                conn.close()
                return send_json(handler, {
                    "success": False,
                    "message": "Số CCCD không trùng khớp với hồ sơ Chủ hộ đã đăng ký tại Ban Quản Lý (BR-16)! Chỉ Chủ hộ chính thức mới được đăng ký tài khoản."
                }, 403)

        # 5. Lưu tài khoản mới với mật khẩu băm có muối và trạng thái CHO_DUYET
        hashed_pw = hash_password(password)
        final_phone = phone or owner_row["so_dien_thoai"] or ""
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO NGUOI_DUNG (ten_dang_nhap, mat_khau, ho_ten, vai_tro, ma_ho, so_dien_thoai, trang_thai)
            VALUES (?, ?, ?, 'CU_DAN', ?, ?, 'CHO_DUYET')
        """, (username, hashed_pw, fullname, ma_ho, final_phone))
        ma_tk = cur.lastrowid

        conn.commit()

        new_user = {
            "ma_tk": ma_tk,
            "ten_dang_nhap": username,
            "username": username,
            "ho_ten": fullname,
            "fullname": fullname,
            "vai_tro": "CU_DAN",
            "role": "CU_DAN",
            "ma_ho": ma_ho,
            "so_can_ho": apt_row["so_can_ho"],
            "so_dien_thoai": final_phone,
            "trang_thai": "CHO_DUYET"
        }
        conn.close()

        send_json(handler, {
            "success": True,
            "message": f"Đăng ký thành công cho căn hộ {so_can_ho}! Tài khoản đang ở trạng thái CHỜ DUYỆT (CHO_DUYET). Vui lòng chờ Ban Quản Lý hoặc Admin phê duyệt để đăng nhập.",
            "user": new_user
        }, 201)

    except Exception as e:
        conn.close()
        send_json(handler, {"success": False, "message": f"Lỗi khi đăng ký tài khoản: {str(e)}"}, 500)


def handle_me(handler):
    """GET /api/auth/me - Kiểm tra và trả về thông tin phiên đăng nhập hiện tại."""
    token = _extract_bearer_token(handler)
    if not token:
        return send_json(handler, {"success": False, "message": "Chưa đăng nhập hoặc thiếu mã phiên!"}, 401)
    user = get_current_user(handler)
    if not user or user.get("invalid"):
        return send_json(handler, {"success": False, "message": "Phiên đăng nhập không hợp lệ hoặc đã hết hạn!"}, 401)
    user_dict = dict(user)
    user_dict["role"] = user_dict.get("vai_tro")
    user_dict["username"] = user_dict.get("ten_dang_nhap")
    user_dict["fullname"] = user_dict.get("ho_ten")
    send_json(handler, {"success": True, "user": user_dict})


def handle_logout(handler):
    """POST /api/auth/logout - Thu hồi phiên đăng nhập hiện tại trên máy chủ."""
    token = _extract_bearer_token(handler)
    if token:
        revoke_token(token)
    send_json(handler, {"success": True, "message": "Đã đăng xuất khỏi hệ thống."})
