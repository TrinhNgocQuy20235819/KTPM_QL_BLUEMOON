# -*- coding: utf-8 -*-
"""
====================================================================
FILE: admin_handler.py
MÔ TẢ: Xử lý các API thuộc phân hệ Quản lý viên Hệ thống (ADMIN):
       - UC11: Quản lý tài khoản & Phân quyền (RBAC), Phê duyệt tài khoản
               Chủ hộ mới đăng ký (CHO_DUYET -> HOAT_DONG), Khóa/Mở khóa
               tài khoản (bảo vệ tài khoản Admin gốc).
       - UC12: Sao lưu toàn bộ 10 bảng CSDL ra JSON và Phục hồi 2 giai đoạn
               (Two-Phase Atomic Restore) xử lý khóa ngoại vòng HO_KHAU <-> NHAN_KHAU.
====================================================================
"""

import sqlite3
from datetime import datetime
from backend.database import get_db, hash_password
from backend.helpers import (
    rows_to_list,
    dict_from_row,
    send_json,
    get_caller_role,
    revoke_user_sessions,
    clear_all_sessions
)

ALL_10_TABLES = [
    "HO_KHAU",
    "NHAN_KHAU",
    "NGUOI_DUNG",
    "TAM_TRU_TAM_VANG",
    "PHUONG_TIEN",
    "KHOAN_THU",
    "DOT_THU",
    "CHI_TIET_THU",
    "PHIEU_THU",
    "YEU_CAU_KIEN_NGHI"
]


def get_users(handler):
    """
    GET /api/users
    Lấy danh sách tài khoản người dùng (cho phép ADMIN và BAN_QUAN_LY để BQL duyệt Chủ hộ).
    """
    role = get_caller_role(handler)
    if role not in ("ADMIN", "BAN_QUAN_LY"):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Quản lý viên (ADMIN) hoặc Ban Quản Lý (BAN_QUAN_LY) mới có quyền xem danh sách tài khoản!"
        }, 403)

    conn = get_db()
    rows = conn.execute("""
        SELECT nd.ma_tk, nd.ten_dang_nhap, nd.ho_ten, nd.vai_tro, nd.ma_ho,
               nd.so_dien_thoai, nd.trang_thai, nd.ngay_tao,
               hk.so_can_ho
        FROM NGUOI_DUNG nd
        LEFT JOIN HO_KHAU hk ON nd.ma_ho = hk.ma_ho
        ORDER BY
            CASE nd.trang_thai WHEN 'CHO_DUYET' THEN 0 WHEN 'HOAT_DONG' THEN 1 ELSE 2 END,
            nd.ma_tk ASC
    """).fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


def create_user(handler, body):
    """
    POST /api/users
    Admin cấp mới tài khoản cán bộ hệ thống (Mật khẩu được băm có muối).
    """
    role = get_caller_role(handler, body)
    if role != "ADMIN":
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Quản lý viên (ADMIN) mới có quyền cấp tài khoản cán bộ mới!"
        }, 403)

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu đầu vào không hợp lệ!"}, 400)

    ten_dang_nhap = str(body.get("ten_dang_nhap") or body.get("username") or "").strip()
    mat_khau = str(body.get("mat_khau") or body.get("password") or "").strip()
    ho_ten = str(body.get("ho_ten") or body.get("fullname") or "").strip()
    vai_tro = str(body.get("vai_tro") or body.get("role") or "KE_TOAN").strip().upper()
    so_dien_thoai = str(body.get("so_dien_thoai") or body.get("phone") or "").strip()
    raw_ma_ho = body.get("ma_ho")
    ma_ho = None
    if raw_ma_ho is not None and str(raw_ma_ho).strip() != "":
        try:
            ma_ho = int(raw_ma_ho)
        except (ValueError, TypeError):
            return send_json(handler, {"success": False, "message": "Mã căn hộ không hợp lệ!"}, 400)

    if not ten_dang_nhap or not mat_khau or not ho_ten:
        return send_json(handler, {
            "success": False,
            "message": "Vui lòng nhập đầy đủ Tên đăng nhập, Mật khẩu và Họ tên cán bộ!"
        }, 400)

    if len(mat_khau) < 6:
        return send_json(handler, {
            "success": False,
            "message": "Mật khẩu phải có độ dài tối thiểu 6 ký tự (BR-01)!"
        }, 400)

    if vai_tro not in ("ADMIN", "BAN_QUAN_LY", "KE_TOAN", "CU_DAN"):
        return send_json(handler, {
            "success": False,
            "message": f"Vai trò '{vai_tro}' không hợp lệ!"
        }, 400)

    conn = get_db()
    if ma_ho is not None:
        apt = conn.execute("SELECT ma_ho FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone()
        if not apt:
            conn.close()
            return send_json(handler, {"success": False, "message": f"Không tìm thấy căn hộ ma_ho={ma_ho}!"}, 404)

    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO NGUOI_DUNG (ten_dang_nhap, mat_khau, ho_ten, vai_tro, ma_ho, so_dien_thoai, trang_thai)
            VALUES (?, ?, ?, ?, ?, ?, 'HOAT_DONG')
        """, (ten_dang_nhap, hash_password(mat_khau), ho_ten, vai_tro, ma_ho, so_dien_thoai))
        new_id = cur.lastrowid
        conn.commit()
        conn.close()
        send_json(handler, {
            "success": True,
            "message": "Tạo tài khoản người dùng thành công!",
            "data": {"ma_tk": new_id, "ten_dang_nhap": ten_dang_nhap, "vai_tro": vai_tro, "trang_thai": "HOAT_DONG"}
        }, 201)
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_DUPLICATE_USER",
            "message": f"Tên đăng nhập '{ten_dang_nhap}' đã tồn tại!"
        }, 409)


def approve_user(handler, ma_tk):
    """
    PUT /api/users/{id}/approve
    Phê duyệt kích hoạt tài khoản Chủ hộ mới đăng ký (chuyển từ 'CHO_DUYET' sang 'HOAT_DONG').
    Cho phép cả BAN_QUAN_LY và ADMIN thực hiện (UC11, BR-16).
    """
    role = get_caller_role(handler)
    if role not in ("BAN_QUAN_LY", "ADMIN"):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Ban Quản Lý hoặc Quản lý viên mới có quyền phê duyệt tài khoản Chủ hộ!"
        }, 403)

    conn = get_db()
    user = conn.execute(
        "SELECT ma_tk, ten_dang_nhap, ho_ten, vai_tro, trang_thai FROM NGUOI_DUNG WHERE ma_tk = ?",
        (ma_tk,)
    ).fetchone()
    if not user:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy tài khoản người dùng!"}, 404)

    if user["trang_thai"] != "CHO_DUYET":
        conn.close()
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_INVALID_STATE",
            "message": f"Tài khoản '{user['ten_dang_nhap']}' đang ở trạng thái '{user['trang_thai']}', chỉ phê duyệt được tài khoản đang 'CHO_DUYET'!"
        }, 409)

    conn.execute("UPDATE NGUOI_DUNG SET trang_thai = 'HOAT_DONG' WHERE ma_tk = ?", (ma_tk,))
    conn.commit()
    conn.close()

    send_json(handler, {
        "success": True,
        "message": f"Đã phê duyệt kích hoạt tài khoản '{user['ten_dang_nhap']}' ({user['ho_ten']}) sang trạng thái HOAT_DONG!",
        "data": {"ma_tk": int(ma_tk), "trang_thai": "HOAT_DONG"}
    })


def reject_user(handler, ma_tk):
    """
    DELETE /api/users/{id}/reject
    Từ chối và xóa yêu cầu đăng ký tài khoản Chủ hộ đang ở trạng thái 'CHO_DUYET'.
    """
    role = get_caller_role(handler)
    if role not in ("BAN_QUAN_LY", "ADMIN"):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Ban Quản Lý hoặc Quản lý viên mới có quyền từ chối tài khoản chờ duyệt!"
        }, 403)

    conn = get_db()
    user = conn.execute(
        "SELECT ma_tk, ten_dang_nhap, ho_ten, trang_thai FROM NGUOI_DUNG WHERE ma_tk = ?",
        (ma_tk,)
    ).fetchone()
    if not user:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy tài khoản người dùng!"}, 404)

    if user["trang_thai"] != "CHO_DUYET":
        conn.close()
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_INVALID_STATE",
            "message": f"Chỉ có thể từ chối xóa tài khoản đang ở trạng thái 'CHO_DUYET'!"
        }, 409)

    conn.execute("DELETE FROM NGUOI_DUNG WHERE ma_tk = ?", (ma_tk,))
    conn.commit()
    conn.close()
    send_json(handler, {
        "success": True,
        "message": f"Đã từ chối và gỡ bỏ yêu cầu đăng ký tài khoản '{user['ten_dang_nhap']}'!"
    })


def toggle_user(handler, ma_tk):
    """
    PUT /api/users/{id}/toggle
    Khóa ('KHOA') hoặc Mở khóa ('HOAT_DONG') tài khoản người dùng (Chỉ ADMIN, bảo vệ Admin gốc BR-12).
    """
    role = get_caller_role(handler)
    if role != "ADMIN":
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Quản lý viên (ADMIN) mới có quyền khóa/mở khóa tài khoản!"
        }, 403)

    conn = get_db()
    user = conn.execute(
        "SELECT ma_tk, ten_dang_nhap, ho_ten, vai_tro, trang_thai FROM NGUOI_DUNG WHERE ma_tk = ?",
        (ma_tk,)
    ).fetchone()
    if not user:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy người dùng!"}, 404)

    # Bảo vệ tài khoản Quản lý viên gốc (admin) không bị tự khóa (BR-12)
    if user["ten_dang_nhap"].lower() == "admin" or (int(user["ma_tk"]) == 1 and user["vai_tro"] == "ADMIN"):
        conn.close()
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_PROTECTED_ADMIN",
            "message": "Không được phép khóa tài khoản Quản lý viên gốc (admin) của hệ thống (BR-12)!"
        }, 403)

    new_status = "KHOA" if user["trang_thai"] == "HOAT_DONG" else "HOAT_DONG"
    conn.execute("UPDATE NGUOI_DUNG SET trang_thai = ? WHERE ma_tk = ?", (new_status, ma_tk))
    conn.commit()
    conn.close()

    if new_status == "KHOA":
        revoke_user_sessions(ma_tk)

    send_json(handler, {
        "success": True,
        "message": f"Đã chuyển trạng thái tài khoản '{user['ten_dang_nhap']}' sang {new_status}!",
        "data": {"ma_tk": int(ma_tk), "trang_thai": new_status}
    })


def backup_database(handler):
    """
    GET /api/backup
    Sao lưu toàn bộ 10 bảng CSDL ra định dạng JSON UTF-8 (UC12).
    """
    role = get_caller_role(handler)
    if role != "ADMIN":
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Quản lý viên (ADMIN) mới có quyền sao lưu CSDL!"
        }, 403)

    conn = get_db()
    backup_data = {}
    for t in ALL_10_TABLES:
        backup_data[t] = rows_to_list(conn.execute(f"SELECT * FROM {t}").fetchall())
    conn.close()

    send_json(handler, {
        "success": True,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "backup_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "data": backup_data
    })


def restore_database(handler, body):
    """
    POST /api/restore
    Phục hồi CSDL theo cơ chế 2 giai đoạn nguyên tử (Two-Phase Atomic Restore - UC12, BR-13, NFR-REL-01):
    1. Kiểm tra Schema JSON đầu vào nghiêm ngặt trước khi mở giao dịch.
    2. Mở 1 Atomic Transaction (BEGIN IMMEDIATE) với PRAGMA foreign_keys = ON:
       - Gỡ tham chiếu vòng: UPDATE HO_KHAU SET ma_chu_ho = NULL; UPDATE NGUOI_DUNG SET ma_ho = NULL.
       - Xóa dữ liệu cũ từ bảng con về bảng cha (PHIEU_THU -> ... -> NHAN_KHAU -> HO_KHAU).
       - Pha 1 Insert: Nạp HO_KHAU với ma_chu_ho = NULL tạm thời, sau đó nạp NHAN_KHAU.
       - Pha 2 Insert: UPDATE lại HO_KHAU.ma_chu_ho theo giá trị gốc, rồi nạp 8 bảng còn lại.
       - Kiểm tra PRAGMA foreign_key_check. Nếu có bất kỳ lỗi nào ở bất kỳ bảng/dòng nào -> ROLLBACK 100%!
    """
    role = get_caller_role(handler, body)
    if role != "ADMIN":
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Quản lý viên (ADMIN) mới có quyền phục hồi CSDL!"
        }, 403)

    if not isinstance(body, dict):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_INVALID_SCHEMA",
            "message": "Dữ liệu sao lưu không đúng định dạng đối tượng JSON!"
        }, 400)

    data = body.get("data") if isinstance(body.get("data"), dict) else body

    # Kiểm tra Schema bắt buộc: Phải có các bảng cốt lõi và mọi bảng truyền vào phải là list các dict
    required_tables = ["HO_KHAU", "NHAN_KHAU", "NGUOI_DUNG", "KHOAN_THU", "DOT_THU", "CHI_TIET_THU", "PHIEU_THU"]
    for req_t in required_tables:
        if req_t not in data or not isinstance(data[req_t], list):
            return send_json(handler, {
                "success": False,
                "error_code": "ERR_INVALID_BACKUP_SCHEMA",
                "message": f"Tệp JSON sao lưu không hợp lệ: Thiếu bảng bắt buộc '{req_t}' hoặc cấu trúc bảng không phải danh sách!"
            }, 400)

    for tbl_name in ALL_10_TABLES:
        if tbl_name in data:
            if not isinstance(data[tbl_name], list):
                return send_json(handler, {
                    "success": False,
                    "error_code": "ERR_INVALID_BACKUP_SCHEMA",
                    "message": f"Cấu trúc bảng '{tbl_name}' trong tệp sao lưu không hợp lệ!"
                }, 400)
            for row in data[tbl_name]:
                if not isinstance(row, dict) or len(row) == 0:
                    return send_json(handler, {
                        "success": False,
                        "error_code": "ERR_INVALID_ROW_SCHEMA",
                        "message": f"Phát hiện bản ghi rỗng hoặc sai định dạng trong bảng '{tbl_name}'!"
                    }, 400)

    conn = get_db()
    conn.isolation_level = None  # Quản lý Transaction thủ công (BEGIN IMMEDIATE / COMMIT / ROLLBACK)
    cursor = conn.cursor()

    # Kiểm tra cột hợp lệ cho từng bảng trước khi mở giao dịch để tránh chèn cột rác/lỗi SQL
    valid_cols_map = {}
    for tbl in ALL_10_TABLES:
        col_rows = cursor.execute(f"PRAGMA table_info({tbl});").fetchall()
        valid_cols_map[tbl] = {r["name"] for r in col_rows}

    for tbl_name in ALL_10_TABLES:
        if tbl_name in data:
            allowed_cols = valid_cols_map[tbl_name]
            for row in data[tbl_name]:
                unknown_cols = [c for c in row.keys() if c not in allowed_cols]
                if unknown_cols:
                    conn.close()
                    return send_json(handler, {
                        "success": False,
                        "error_code": "ERR_INVALID_COLUMN_SCHEMA",
                        "message": f"Bảng '{tbl_name}' chứa cột không hợp lệ: {', '.join(unknown_cols)}!"
                    }, 400)

    try:
        cursor.execute("PRAGMA foreign_keys = ON;")
        cursor.execute("BEGIN IMMEDIATE;")

        # ----------------------------------------------------------------
        # BƯỚC 1: GỠ KHÓA NGOẠI VÒNG VÀ XÓA DỮ LIỆU CŨ TỪ BẢNG CON VỀ BẢNG CHA
        # ----------------------------------------------------------------
        cursor.execute("UPDATE HO_KHAU SET ma_chu_ho = NULL;")
        cursor.execute("UPDATE NGUOI_DUNG SET ma_ho = NULL;")

        delete_order = [
            "PHIEU_THU",
            "CHI_TIET_THU",
            "DOT_THU",
            "KHOAN_THU",
            "TAM_TRU_TAM_VANG",
            "PHUONG_TIEN",
            "YEU_CAU_KIEN_NGHI",
            "NGUOI_DUNG",
            "NHAN_KHAU",
            "HO_KHAU"
        ]
        for tbl in delete_order:
            cursor.execute(f"DELETE FROM {tbl};")

        # ----------------------------------------------------------------
        # BƯỚC 2 (PHA 1): NẠP HO_KHAU VỚI ma_chu_ho = NULL, RỒI NẠP NHAN_KHAU
        # ----------------------------------------------------------------
        deferred_chu_ho = []
        for row in data.get("HO_KHAU", []):
            row_copy = dict(row)
            orig_chu_ho = row_copy.get("ma_chu_ho")
            ma_ho_val = row_copy.get("ma_ho")
            if orig_chu_ho is not None and ma_ho_val is not None:
                deferred_chu_ho.append((orig_chu_ho, ma_ho_val))
            row_copy["ma_chu_ho"] = None

            cols = list(row_copy.keys())
            placeholders = ", ".join(["?"] * len(cols))
            col_names = ", ".join(cols)
            cursor.execute(
                f"INSERT INTO HO_KHAU ({col_names}) VALUES ({placeholders})",
                [row_copy[c] for c in cols]
            )

        for row in data.get("NHAN_KHAU", []):
            cols = list(row.keys())
            placeholders = ", ".join(["?"] * len(cols))
            col_names = ", ".join(cols)
            cursor.execute(
                f"INSERT INTO NHAN_KHAU ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols]
            )

        # ----------------------------------------------------------------
        # BƯỚC 3 (PHA 2): KHÔI PHỤC KHÓA NGOẠI HO_KHAU.ma_chu_ho VÀ NẠP 8 BẢNG CÒN LẠI
        # ----------------------------------------------------------------
        for orig_chu_ho, ma_ho_val in deferred_chu_ho:
            cursor.execute(
                "UPDATE HO_KHAU SET ma_chu_ho = ? WHERE ma_ho = ?",
                (orig_chu_ho, ma_ho_val)
            )

        remaining_tables = [
            "NGUOI_DUNG",
            "TAM_TRU_TAM_VANG",
            "PHUONG_TIEN",
            "KHOAN_THU",
            "DOT_THU",
            "CHI_TIET_THU",
            "PHIEU_THU",
            "YEU_CAU_KIEN_NGHI"
        ]
        for tbl in remaining_tables:
            for row in data.get(tbl, []):
                row_copy = dict(row)
                if tbl == "NGUOI_DUNG" and "mat_khau" in row_copy:
                    row_copy["mat_khau"] = hash_password(row_copy["mat_khau"])
                cols = list(row_copy.keys())
                placeholders = ", ".join(["?"] * len(cols))
                col_names = ", ".join(cols)
                cursor.execute(
                    f"INSERT INTO {tbl} ({col_names}) VALUES ({placeholders})",
                    [row_copy[c] for c in cols]
                )

        # Kiểm tra toàn vẹn khóa ngoại toàn cục trước khi COMMIT
        fk_errors = cursor.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_errors:
            raise ValueError(f"Vi phạm ràng buộc khóa ngoại trong dữ liệu phục hồi: {len(fk_errors)} lỗi")

        # Đồng bộ lại sqlite_sequence theo giá trị PK lớn nhất của từng bảng
        pk_cols = {
            "HO_KHAU": "ma_ho",
            "NHAN_KHAU": "ma_nk",
            "NGUOI_DUNG": "ma_tk",
            "TAM_TRU_TAM_VANG": "ma_ttv",
            "PHUONG_TIEN": "ma_pt",
            "KHOAN_THU": "ma_kt",
            "DOT_THU": "ma_dot",
            "CHI_TIET_THU": "ma_ct",
            "PHIEU_THU": "ma_pt",
            "YEU_CAU_KIEN_NGHI": "ma_yc"
        }
        seq_exists = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
        ).fetchone()
        if seq_exists:
            cursor.execute("DELETE FROM sqlite_sequence;")
            for tbl, pk in pk_cols.items():
                max_row = cursor.execute(f"SELECT COALESCE(MAX({pk}), 0) AS m FROM {tbl};").fetchone()
                if max_row and max_row["m"] > 0:
                    cursor.execute(
                        "INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)",
                        (tbl, max_row["m"])
                    )

        cursor.execute("COMMIT;")
        conn.close()
        clear_all_sessions()
        send_json(handler, {
            "success": True,
            "message": "Phục hồi cơ sở dữ liệu 2 giai đoạn (Two-Phase Atomic Restore) thành công 100%!"
        })

    except Exception as e:
        try:
            cursor.execute("ROLLBACK;")
        except Exception:
            pass
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_RESTORE_ROLLBACK",
            "message": f"Lỗi khi phục hồi dữ liệu (Đã tự động ROLLBACK giữ nguyên 100% dữ liệu cũ): {str(e)}"
        }, 400)
