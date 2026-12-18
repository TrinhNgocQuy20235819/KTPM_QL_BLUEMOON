# -*- coding: utf-8 -*-
"""
====================================================================
FILE: bql_handler.py
MÔ TẢ: Xử lý các API thuộc phân hệ Ban Quản Lý Chung Cư (BAN_QUAN_LY):
       - UC02: Quản lý Căn hộ / Hộ khẩu (Chỉ BAN_QUAN_LY thêm/sửa/xóa;
               Chặn xóa căn hộ đã có lịch sử công nợ/phiếu thu với HTTP 409)
       - UC03: Quản lý Nhân khẩu cư dân & Đồng bộ Chủ hộ (Chỉ BAN_QUAN_LY ghi)
       - UC04: Quản lý Tạm trú / Tạm vắng (Chỉ BAN_QUAN_LY ghi, den_ngay >= tu_ngay)
       - UC05: Quản lý Phương tiện gửi xe (Chỉ BAN_QUAN_LY ghi, bien_so UNIQUE)
       - UC06: Cấu hình Danh mục khoản thu & Đơn giá số nguyên VNĐ (Chỉ BAN_QUAN_LY ghi)
       - UC14: Duyệt và Trả lời Kiến nghị cư dân (ADMIN và BAN_QUAN_LY được duyệt
               trạng thái; CHỈ BAN_QUAN_LY được ghi/cập nhật nội dung trả lời phan_hoi).
====================================================================
"""

import sqlite3
from datetime import datetime
from decimal import Decimal, InvalidOperation
from backend.database import get_db
from backend.helpers import (
    rows_to_list,
    dict_from_row,
    send_json,
    get_caller_role,
    get_current_user
)


def _require_bql_write(handler, body, action_desc: str) -> bool:
    """
    Kiểm tra quyền ghi độc quyền của BAN_QUAN_LY cho các nghiệp vụ UC02..UC06 (BR-03..BR-07).
    Trả về True nếu hợp lệ (BAN_QUAN_LY), ngược lại gửi phản hồi HTTP 403 và trả về False.
    """
    role = get_caller_role(handler, body)
    if role != "BAN_QUAN_LY":
        send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": f"Từ chối truy cập (403): Chỉ Ban Quản Lý (BAN_QUAN_LY) mới có thẩm quyền {action_desc}!"
        }, 403)
        return False
    return True


# ====================================================================
# UC02: QUẢN LÝ HỘ KHẨU / CĂN HỘ
# ====================================================================
def get_apartments_public(handler):
    """GET /api/apartments/public - Danh sách mã căn hộ công khai phục vụ dropdown đăng ký Chủ hộ (không lộ CCCD/SĐT)."""
    conn = get_db()
    rows = conn.execute("""
        SELECT ma_ho, so_can_ho, dien_tich, so_tang, trang_thai
        FROM HO_KHAU
        ORDER BY so_can_ho ASC
    """).fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


def get_apartments(handler):
    """GET /api/apartments - Lấy danh sách căn hộ kèm chủ hộ, số nhân khẩu, số xe."""
    role = get_caller_role(handler)
    if role not in ("BAN_QUAN_LY", "KE_TOAN"):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Ban Quản Lý hoặc Kế toán mới có quyền xem danh sách căn hộ!"
        }, 403)

    conn = get_db()
    rows = conn.execute("""
        SELECT hk.*,
               nk.ho_ten as ten_chu_ho,
               nk.so_dien_thoai as sdt_chu_ho,
               nk.so_cccd as cccd_chu_ho,
               (SELECT COUNT(*) FROM NHAN_KHAU WHERE ma_ho = hk.ma_ho AND trang_thai != 'DA_CHUYEN_DI') as so_nhan_khau,
               (SELECT COUNT(*) FROM PHUONG_TIEN WHERE ma_ho = hk.ma_ho AND loai_xe = 'XE_MAY' AND trang_thai = 'DANG_GUI') as so_xe_may,
               (SELECT COUNT(*) FROM PHUONG_TIEN WHERE ma_ho = hk.ma_ho AND loai_xe = 'O_TO' AND trang_thai = 'DANG_GUI') as so_o_to,
               (SELECT COUNT(*) FROM PHUONG_TIEN WHERE ma_ho = hk.ma_ho AND loai_xe = 'XE_DAP_DIEN' AND trang_thai = 'DANG_GUI') as so_xe_dap_dien
        FROM HO_KHAU hk
        LEFT JOIN NHAN_KHAU nk ON hk.ma_chu_ho = nk.ma_nk
        ORDER BY hk.so_can_ho ASC
    """).fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


def create_apartment(handler, body):
    """POST /api/apartments - Ban Quản Lý thêm mới căn hộ (UC02, BR-03)."""
    if not _require_bql_write(handler, body, "thêm mới căn hộ"):
        return

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu căn hộ không hợp lệ!"}, 400)

    so_can_ho = str(body.get("so_can_ho") or "").strip().upper()
    raw_dien_tich = body.get("dien_tich")
    so_tang = body.get("so_tang", 1)
    ngay_chuyen_den = str(body.get("ngay_chuyen_den") or datetime.now().strftime("%Y-%m-%d")).strip()
    trang_thai = str(body.get("trang_thai") or "DANG_O").strip().upper()
    ghi_chu = str(body.get("ghi_chu") or "").strip()

    if not so_can_ho or raw_dien_tich is None or str(raw_dien_tich).strip() == "":
        return send_json(handler, {"success": False, "message": "Số căn hộ và diện tích là bắt buộc!"}, 400)

    try:
        dien_tich_dec = Decimal(str(raw_dien_tich))
        if dien_tich_dec <= 0:
            return send_json(handler, {"success": False, "message": "Diện tích thông thủy phải lớn hơn 0!"}, 400)
        so_tang_int = int(so_tang)
    except (InvalidOperation, ValueError, TypeError):
        return send_json(handler, {"success": False, "message": "Diện tích hoặc số tầng không đúng định dạng số!"}, 400)

    if trang_thai not in ("DANG_O", "TRONG", "CHO_THUE"):
        return send_json(handler, {"success": False, "message": "Trạng thái căn hộ không hợp lệ!"}, 400)

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO HO_KHAU (so_can_ho, dien_tich, so_tang, ngay_chuyen_den, trang_thai, ghi_chu)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (so_can_ho, float(dien_tich_dec), so_tang_int, ngay_chuyen_den, trang_thai, ghi_chu))
        ma_ho = cur.lastrowid
        conn.commit()
        conn.close()
        send_json(handler, {
            "success": True,
            "message": f"Thêm căn hộ {so_can_ho} thành công!",
            "data": {"ma_ho": ma_ho, "so_can_ho": so_can_ho, "dien_tich": float(dien_tich_dec)}
        }, 201)
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_DUPLICATE_APARTMENT",
            "message": f"Mã căn hộ '{so_can_ho}' đã tồn tại trong hệ thống!"
        }, 409)


def update_apartment(handler, ma_ho, body):
    """PUT /api/apartments/{id} - Ban Quản Lý cập nhật thông tin căn hộ (UC02)."""
    if not _require_bql_write(handler, body, "cập nhật thông tin căn hộ"):
        return

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu cập nhật không hợp lệ!"}, 400)

    conn = get_db()
    existing = conn.execute("SELECT * FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone()
    if not existing:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy căn hộ cần cập nhật!"}, 404)

    so_can_ho = str(body.get("so_can_ho") or existing["so_can_ho"]).strip().upper()
    raw_dien_tich = body.get("dien_tich", existing["dien_tich"])
    so_tang = body.get("so_tang", existing["so_tang"])
    ngay_chuyen_den = str(body.get("ngay_chuyen_den") or existing["ngay_chuyen_den"]).strip()
    trang_thai = str(body.get("trang_thai") or existing["trang_thai"]).strip().upper()
    ghi_chu = body.get("ghi_chu", existing["ghi_chu"])
    raw_chu_ho = body.get("ma_chu_ho", existing["ma_chu_ho"])
    ma_chu_ho = None if raw_chu_ho in (None, "") else raw_chu_ho

    try:
        dien_tich_dec = Decimal(str(raw_dien_tich))
        if dien_tich_dec <= 0:
            conn.close()
            return send_json(handler, {"success": False, "message": "Diện tích căn hộ phải lớn hơn 0!"}, 400)
        so_tang_int = int(so_tang)
        if ma_chu_ho is not None:
            ma_chu_ho = int(ma_chu_ho)
    except (InvalidOperation, ValueError, TypeError):
        conn.close()
        return send_json(handler, {"success": False, "message": "Diện tích, số tầng hoặc mã chủ hộ không hợp lệ!"}, 400)

    if trang_thai not in ("DANG_O", "TRONG", "CHO_THUE"):
        conn.close()
        return send_json(handler, {"success": False, "message": "Trạng thái căn hộ không hợp lệ!"}, 400)

    if ma_chu_ho is not None:
        owner_nk = conn.execute("SELECT ma_nk, ma_ho FROM NHAN_KHAU WHERE ma_nk = ?", (ma_chu_ho,)).fetchone()
        if not owner_nk or int(owner_nk["ma_ho"]) != int(ma_ho):
            conn.close()
            return send_json(handler, {
                "success": False,
                "error_code": "ERR_INVALID_OWNER_APARTMENT",
                "message": "Chủ hộ được gán (ma_chu_ho) phải là nhân khẩu đang cư trú tại chính căn hộ này (BR-04)!"
            }, 400)

    try:
        conn.execute("""
            UPDATE HO_KHAU
            SET so_can_ho = ?, dien_tich = ?, so_tang = ?, ma_chu_ho = ?,
                ngay_chuyen_den = ?, trang_thai = ?, ghi_chu = ?
            WHERE ma_ho = ?
        """, (so_can_ho, float(dien_tich_dec), so_tang_int, ma_chu_ho, ngay_chuyen_den, trang_thai, ghi_chu, ma_ho))
        conn.commit()
        conn.close()
        send_json(handler, {
            "success": True,
            "message": f"Đã cập nhật thông tin căn hộ {so_can_ho} thành công!",
            "data": {"ma_ho": int(ma_ho), "so_can_ho": so_can_ho, "trang_thai": trang_thai}
        })
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_DUPLICATE_APARTMENT",
            "message": f"Mã số căn hộ '{so_can_ho}' bị trùng với căn hộ khác!"
        }, 409)


def delete_apartment(handler, ma_ho):
    """
    DELETE /api/apartments/{id}
    Xóa căn hộ (Chỉ BAN_QUAN_LY).
    Bảo vệ toàn vẹn lịch sử tài chính (BR-03): Chặn xóa với HTTP 409 Conflict nếu căn hộ
    đã phát sinh bản ghi công nợ (CHI_TIET_THU) hoặc biên lai (PHIEU_THU).
    """
    if not _require_bql_write(handler, None, "xóa căn hộ"):
        return

    conn = get_db()
    apt = conn.execute("SELECT ma_ho, so_can_ho FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone()
    if not apt:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy căn hộ cần xóa!"}, 404)

    # Kiểm tra lịch sử công nợ / biên lai (BR-03 - RESTRICT Delete)
    fin_count = conn.execute(
        "SELECT COUNT(*) as cnt FROM CHI_TIET_THU WHERE ma_ho = ?",
        (ma_ho,)
    ).fetchone()["cnt"]
    if fin_count > 0:
        conn.close()
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FINANCIAL_HISTORY_RESTRICT",
            "message": f"Không thể xóa vật lý căn hộ {apt['so_can_ho']} vì đã có {fin_count} bản ghi công nợ/lịch sử thu phí (BR-03)! Vui lòng cập nhật trạng thái căn hộ sang 'TRONG' (Còn trống)."
        }, 409)

    try:
        conn.execute("UPDATE HO_KHAU SET ma_chu_ho = NULL WHERE ma_ho = ?", (ma_ho,))
        conn.execute("DELETE FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,))
        conn.commit()
        conn.close()
        send_json(handler, {"success": True, "message": f"Đã xóa căn hộ {apt['so_can_ho']} thành công!"})
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_FINANCIAL_HISTORY_RESTRICT",
            "message": "Không thể xóa căn hộ đã phát sinh dữ liệu ràng buộc tài chính!"
        }, 409)


# ====================================================================
# UC03: QUẢN LÝ NHÂN KHẨU / CƯ DÂN
# ====================================================================
def get_residents(handler, query_params):
    """GET /api/residents - Lấy danh sách nhân khẩu (BQL, Kế toán)."""
    role = get_caller_role(handler)
    if role not in ("BAN_QUAN_LY", "KE_TOAN"):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Ban Quản Lý hoặc Kế toán mới được phép tra cứu danh sách nhân khẩu!"
        }, 403)

    ma_ho = query_params.get("ma_ho", [None])[0]
    conn = get_db()
    if ma_ho:
        rows = conn.execute("""
            SELECT nk.*, hk.so_can_ho
            FROM NHAN_KHAU nk JOIN HO_KHAU hk ON nk.ma_ho = hk.ma_ho
            WHERE nk.ma_ho = ? ORDER BY nk.ma_nk ASC
        """, (ma_ho,)).fetchall()
    else:
        rows = conn.execute("""
            SELECT nk.*, hk.so_can_ho
            FROM NHAN_KHAU nk JOIN HO_KHAU hk ON nk.ma_ho = hk.ma_ho
            ORDER BY hk.so_can_ho ASC, nk.ma_nk ASC
        """).fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


def create_resident(handler, body):
    """POST /api/residents - Ban Quản Lý thêm mới hồ sơ nhân khẩu (UC03, BR-04)."""
    if not _require_bql_write(handler, body, "thêm mới nhân khẩu cư dân"):
        return

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu nhân khẩu không hợp lệ!"}, 400)

    ma_ho = body.get("ma_ho")
    ho_ten = str(body.get("ho_ten") or "").strip()
    so_cccd = str(body.get("so_cccd") or "").strip() or None
    ngay_sinh = str(body.get("ngay_sinh") or "").strip()
    gioi_tinh = str(body.get("gioi_tinh") or "NAM").strip().upper()
    quan_he = str(body.get("quan_he_chu_ho") or "Thành viên").strip()
    sdt = str(body.get("so_dien_thoai") or "").strip()
    trang_thai = str(body.get("trang_thai") or "THUONG_TRU").strip().upper()

    if not ma_ho or not ho_ten or not ngay_sinh:
        return send_json(handler, {"success": False, "message": "Vui lòng nhập đầy đủ Căn hộ, Họ tên và Ngày sinh!"}, 400)

    if gioi_tinh not in ("NAM", "NU", "KHAC"):
        return send_json(handler, {"success": False, "message": "Giới tính không hợp lệ!"}, 400)

    conn = get_db()
    apt = conn.execute("SELECT ma_ho FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone()
    if not apt:
        conn.close()
        return send_json(handler, {"success": False, "message": "Mã căn hộ không tồn tại!"}, 404)

    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO NHAN_KHAU (ma_ho, ho_ten, so_cccd, ngay_sinh, gioi_tinh, quan_he_chu_ho, so_dien_thoai, trang_thai)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (ma_ho, ho_ten, so_cccd, ngay_sinh, gioi_tinh, quan_he, sdt, trang_thai))
        ma_nk = cursor.lastrowid

        if quan_he == "Chủ hộ":
            cursor.execute("UPDATE HO_KHAU SET ma_chu_ho = ? WHERE ma_ho = ?", (ma_nk, ma_ho))

        conn.commit()
        conn.close()
        send_json(handler, {
            "success": True,
            "message": f"Đã đăng ký cư dân '{ho_ten}' thành công!",
            "data": {"ma_nk": ma_nk, "ma_ho": int(ma_ho), "ho_ten": ho_ten}
        }, 201)
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_DUPLICATE_CCCD",
            "message": f"Số CCCD '{so_cccd}' đã bị trùng lặp với nhân khẩu khác trong hệ thống (BR-04)!"
        }, 409)


def update_resident(handler, ma_nk, body):
    """PUT /api/residents/{id} - Ban Quản Lý cập nhật thông tin nhân khẩu & đồng bộ chủ hộ (UC03)."""
    if not _require_bql_write(handler, body, "cập nhật thông tin nhân khẩu"):
        return

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu cập nhật không hợp lệ!"}, 400)

    conn = get_db()
    existing = conn.execute("SELECT * FROM NHAN_KHAU WHERE ma_nk = ?", (ma_nk,)).fetchone()
    if not existing:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy hồ sơ nhân khẩu!"}, 404)

    ma_ho = body.get("ma_ho", existing["ma_ho"])
    ho_ten = str(body.get("ho_ten") or existing["ho_ten"]).strip()
    raw_cccd = body.get("so_cccd", existing["so_cccd"])
    so_cccd = str(raw_cccd).strip() if raw_cccd else None
    ngay_sinh = str(body.get("ngay_sinh") or existing["ngay_sinh"]).strip()
    gioi_tinh = str(body.get("gioi_tinh") or existing["gioi_tinh"]).strip().upper()
    quan_he = str(body.get("quan_he_chu_ho") or existing["quan_he_chu_ho"]).strip()
    sdt = str(body.get("so_dien_thoai") if body.get("so_dien_thoai") is not None else (existing["so_dien_thoai"] or "")).strip()
    trang_thai = str(body.get("trang_thai") or existing["trang_thai"]).strip().upper()

    if gioi_tinh not in ("NAM", "NU", "KHAC"):
        conn.close()
        return send_json(handler, {"success": False, "message": "Giới tính không hợp lệ!"}, 400)

    if trang_thai not in ("THUONG_TRU", "TAM_TRU", "TAM_VANG", "DA_CHUYEN_DI"):
        conn.close()
        return send_json(handler, {"success": False, "message": "Trạng thái cư trú nhân khẩu không hợp lệ!"}, 400)

    apt = conn.execute("SELECT ma_ho FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone()
    if not apt:
        conn.close()
        return send_json(handler, {"success": False, "message": "Mã căn hộ mới không tồn tại!"}, 404)

    try:
        conn.execute("""
            UPDATE NHAN_KHAU
            SET ma_ho = ?, ho_ten = ?, so_cccd = ?, ngay_sinh = ?, gioi_tinh = ?,
                quan_he_chu_ho = ?, so_dien_thoai = ?, trang_thai = ?
            WHERE ma_nk = ?
        """, (ma_ho, ho_ten, so_cccd, ngay_sinh, gioi_tinh, quan_he, sdt, trang_thai, ma_nk))

        if int(ma_ho) != int(existing["ma_ho"]) or quan_he != "Chủ hộ":
            conn.execute(
                "UPDATE HO_KHAU SET ma_chu_ho = NULL WHERE ma_ho = ? AND ma_chu_ho = ?",
                (existing["ma_ho"], ma_nk)
            )

        if quan_he == "Chủ hộ":
            conn.execute("UPDATE HO_KHAU SET ma_chu_ho = ? WHERE ma_ho = ?", (ma_nk, ma_ho))

        conn.commit()
        conn.close()
        send_json(handler, {
            "success": True,
            "message": f"Đã cập nhật hồ sơ nhân khẩu '{ho_ten}' thành công!",
            "data": {"ma_nk": int(ma_nk), "ho_ten": ho_ten}
        })
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_DUPLICATE_CCCD",
            "message": f"Số CCCD '{so_cccd}' đã tồn tại trên hệ thống!"
        }, 409)


def delete_resident(handler, ma_nk):
    """DELETE /api/residents/{id} - Ban Quản Lý xóa nhân khẩu & đồng bộ chủ hộ."""
    if not _require_bql_write(handler, None, "xóa nhân khẩu cư dân"):
        return

    conn = get_db()
    existing = conn.execute("SELECT ma_nk, ma_ho, ho_ten FROM NHAN_KHAU WHERE ma_nk = ?", (ma_nk,)).fetchone()
    if not existing:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy nhân khẩu cần xóa!"}, 404)

    conn.execute("UPDATE HO_KHAU SET ma_chu_ho = NULL WHERE ma_chu_ho = ?", (ma_nk,))
    conn.execute("DELETE FROM NHAN_KHAU WHERE ma_nk = ?", (ma_nk,))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": f"Đã xóa nhân khẩu '{existing['ho_ten']}' khỏi danh sách!"})


# ====================================================================
# UC04: QUẢN LÝ TẠM TRÚ / TẠM VẮNG
# ====================================================================
def get_temporary(handler):
    """GET /api/temporary-residence - Lấy danh sách hồ sơ tạm trú, tạm vắng."""
    role = get_caller_role(handler)
    if role not in ("BAN_QUAN_LY", "KE_TOAN"):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Ban Quản Lý hoặc Kế toán mới có quyền truy cập sổ tạm trú/tạm vắng!"
        }, 403)

    conn = get_db()
    rows = conn.execute("""
        SELECT ttv.*, nk.ho_ten, nk.so_cccd, hk.so_can_ho
        FROM TAM_TRU_TAM_VANG ttv
        JOIN NHAN_KHAU nk ON ttv.ma_nk = nk.ma_nk
        JOIN HO_KHAU hk ON nk.ma_ho = hk.ma_ho
        ORDER BY ttv.ma_ttv DESC
    """).fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


def create_temporary(handler, body):
    """POST /api/temporary-residence - Ban Quản Lý khai báo tạm trú/tạm vắng (UC04, BR-05)."""
    if not _require_bql_write(handler, body, "khai báo tạm trú / tạm vắng"):
        return

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu khai báo không hợp lệ!"}, 400)

    ma_nk = body.get("ma_nk")
    loai = str(body.get("loai") or "TAM_TRU").strip().upper()
    tu_ngay = str(body.get("tu_ngay") or "").strip()
    den_ngay = str(body.get("den_ngay") or "").strip()
    ly_do = str(body.get("ly_do") or "").strip()

    if not ma_nk or not tu_ngay or not den_ngay:
        return send_json(handler, {"success": False, "message": "Vui lòng chọn nhân khẩu và nhập đầy đủ Từ ngày, Đến ngày!"}, 400)

    if loai not in ("TAM_TRU", "TAM_VANG"):
        return send_json(handler, {"success": False, "message": "Loại biến động phải là TAM_TRU hoặc TAM_VANG!"}, 400)

    # Kiểm tra ràng buộc BR-05: den_ngay >= tu_ngay
    if den_ngay < tu_ngay:
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_INVALID_DATE_RANGE",
            "message": "Ngày kết thúc (den_ngay) phải lớn hơn hoặc bằng ngày bắt đầu (tu_ngay) (BR-05)!"
        }, 400)

    conn = get_db()
    nk = conn.execute("SELECT ma_nk FROM NHAN_KHAU WHERE ma_nk = ?", (ma_nk,)).fetchone()
    if not nk:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy nhân khẩu khai báo!"}, 404)

    cur = conn.cursor()
    cur.execute("""
        INSERT INTO TAM_TRU_TAM_VANG (ma_nk, loai, tu_ngay, den_ngay, ly_do)
        VALUES (?, ?, ?, ?, ?)
    """, (ma_nk, loai, tu_ngay, den_ngay, ly_do))
    ma_ttv = cur.lastrowid
    conn.execute("UPDATE NHAN_KHAU SET trang_thai = ? WHERE ma_nk = ?", (loai, ma_nk))
    conn.commit()
    conn.close()
    send_json(handler, {
        "success": True,
        "message": "Đã lưu thông tin đăng ký tạm trú / tạm vắng!",
        "data": {"ma_ttv": ma_ttv, "ma_nk": int(ma_nk), "loai": loai}
    }, 201)


def update_temporary(handler, ma_ttv, body):
    """PUT /api/temporary-residence/{id} - Ban Quản Lý cập nhật bản ghi tạm trú/tạm vắng (UC04)."""
    if not _require_bql_write(handler, body, "cập nhật hồ sơ tạm trú / tạm vắng"):
        return

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu cập nhật không hợp lệ!"}, 400)

    conn = get_db()
    existing = conn.execute("SELECT * FROM TAM_TRU_TAM_VANG WHERE ma_ttv = ?", (ma_ttv,)).fetchone()
    if not existing:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy bản ghi tạm trú/tạm vắng!"}, 404)

    loai = str(body.get("loai") or existing["loai"]).strip().upper()
    tu_ngay = str(body.get("tu_ngay") or existing["tu_ngay"]).strip()
    den_ngay = str(body.get("den_ngay") or existing["den_ngay"]).strip()
    ly_do = str(body.get("ly_do") if body.get("ly_do") is not None else (existing["ly_do"] or "")).strip()

    if loai not in ("TAM_TRU", "TAM_VANG"):
        conn.close()
        return send_json(handler, {"success": False, "message": "Loại biến động phải là TAM_TRU hoặc TAM_VANG!"}, 400)

    if den_ngay < tu_ngay:
        conn.close()
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_INVALID_DATE_RANGE",
            "message": "Ngày kết thúc (den_ngay) không được nhỏ hơn ngày bắt đầu (tu_ngay) (BR-05)!"
        }, 400)

    conn.execute("""
        UPDATE TAM_TRU_TAM_VANG
        SET loai = ?, tu_ngay = ?, den_ngay = ?, ly_do = ?
        WHERE ma_ttv = ?
    """, (loai, tu_ngay, den_ngay, ly_do, ma_ttv))
    conn.execute("UPDATE NHAN_KHAU SET trang_thai = ? WHERE ma_nk = ?", (loai, existing["ma_nk"]))
    conn.commit()
    conn.close()
    send_json(handler, {
        "success": True,
        "message": "Cập nhật hồ sơ tạm trú / tạm vắng thành công!",
        "data": {"ma_ttv": int(ma_ttv), "loai": loai, "tu_ngay": tu_ngay, "den_ngay": den_ngay}
    })


def delete_temporary(handler, ma_ttv):
    """DELETE /api/temporary-residence/{id} - Ban Quản Lý xóa bản ghi tạm trú/tạm vắng."""
    if not _require_bql_write(handler, None, "xóa hồ sơ tạm trú / tạm vắng"):
        return

    conn = get_db()
    existing = conn.execute("SELECT ma_ttv, ma_nk FROM TAM_TRU_TAM_VANG WHERE ma_ttv = ?", (ma_ttv,)).fetchone()
    if not existing:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy bản ghi tạm trú/tạm vắng!"}, 404)

    conn.execute("DELETE FROM TAM_TRU_TAM_VANG WHERE ma_ttv = ?", (ma_ttv,))
    remain = conn.execute("SELECT loai FROM TAM_TRU_TAM_VANG WHERE ma_nk = ? ORDER BY ma_ttv DESC LIMIT 1", (existing["ma_nk"],)).fetchone()
    if remain:
        conn.execute("UPDATE NHAN_KHAU SET trang_thai = ? WHERE ma_nk = ?", (remain["loai"], existing["ma_nk"]))
    else:
        conn.execute(
            "UPDATE NHAN_KHAU SET trang_thai = 'THUONG_TRU' WHERE ma_nk = ? AND trang_thai IN ('TAM_TRU', 'TAM_VANG')",
            (existing["ma_nk"],)
        )
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": "Đã xóa bản ghi tạm trú / tạm vắng!"})


# ====================================================================
# UC05: QUẢN LÝ PHƯƠNG TIỆN GỬI XE
# ====================================================================
def get_vehicles(handler):
    """GET /api/vehicles - Lấy danh sách phương tiện gửi xe."""
    role = get_caller_role(handler)
    if role not in ("BAN_QUAN_LY", "KE_TOAN"):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Ban Quản Lý hoặc Kế toán mới được xem danh sách phương tiện toàn tòa nhà!"
        }, 403)

    conn = get_db()
    rows = conn.execute("""
        SELECT pt.*, hk.so_can_ho, nk.ho_ten as ten_chu_ho
        FROM PHUONG_TIEN pt
        JOIN HO_KHAU hk ON pt.ma_ho = hk.ma_ho
        LEFT JOIN NHAN_KHAU nk ON hk.ma_chu_ho = nk.ma_nk
        ORDER BY hk.so_can_ho ASC, pt.loai_xe ASC
    """).fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


def create_vehicle(handler, body):
    """POST /api/vehicles - Ban Quản Lý đăng ký phương tiện gửi xe (UC05, BR-06)."""
    if not _require_bql_write(handler, body, "đăng ký phương tiện gửi xe"):
        return

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu phương tiện không hợp lệ!"}, 400)

    ma_ho = body.get("ma_ho")
    bien_so = str(body.get("bien_so") or "").strip().upper()
    loai_xe = str(body.get("loai_xe") or "XE_MAY").strip().upper()
    ten_xe = str(body.get("ten_xe") or "").strip()
    ngay_dk = str(body.get("ngay_dang_ky") or datetime.now().strftime("%Y-%m-%d")).strip()

    if not ma_ho or not bien_so:
        return send_json(handler, {"success": False, "message": "Vui lòng chọn căn hộ và nhập biển số xe!"}, 400)

    if loai_xe not in ("XE_MAY", "O_TO", "XE_DAP_DIEN"):
        return send_json(handler, {"success": False, "message": "Loại xe phải thuộc XE_MAY, O_TO hoặc XE_DAP_DIEN!"}, 400)

    conn = get_db()
    apt = conn.execute("SELECT ma_ho FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone()
    if not apt:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy căn hộ sở hữu phương tiện!"}, 404)

    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO PHUONG_TIEN (ma_ho, bien_so, loai_xe, ten_xe, ngay_dang_ky, trang_thai)
            VALUES (?, ?, ?, ?, ?, 'DANG_GUI')
        """, (ma_ho, bien_so, loai_xe, ten_xe, ngay_dk))
        ma_pt = cur.lastrowid
        conn.commit()
        conn.close()
        send_json(handler, {
            "success": True,
            "message": f"Đã đăng ký gửi xe biển số {bien_so} thành công!",
            "data": {"ma_pt": ma_pt, "bien_so": bien_so, "loai_xe": loai_xe}
        }, 201)
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_DUPLICATE_PLATE",
            "message": f"Biển số xe '{bien_so}' đã được đăng ký trên hệ thống (BR-06)!"
        }, 409)


def update_vehicle(handler, ma_pt, body):
    """PUT /api/vehicles/{id} - Ban Quản Lý cập nhật thông tin phương tiện (UC05)."""
    if not _require_bql_write(handler, body, "cập nhật phương tiện gửi xe"):
        return

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu cập nhật không hợp lệ!"}, 400)

    conn = get_db()
    existing = conn.execute("SELECT * FROM PHUONG_TIEN WHERE ma_pt = ?", (ma_pt,)).fetchone()
    if not existing:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy phương tiện!"}, 404)

    ma_ho = body.get("ma_ho", existing["ma_ho"])
    bien_so = str(body.get("bien_so") or existing["bien_so"]).strip().upper()
    loai_xe = str(body.get("loai_xe") or existing["loai_xe"]).strip().upper()
    ten_xe = str(body.get("ten_xe") if body.get("ten_xe") is not None else (existing["ten_xe"] or "")).strip()
    trang_thai = str(body.get("trang_thai") or existing["trang_thai"]).strip().upper()

    if loai_xe not in ("XE_MAY", "O_TO", "XE_DAP_DIEN"):
        conn.close()
        return send_json(handler, {"success": False, "message": "Loại phương tiện không hợp lệ!"}, 400)

    if trang_thai not in ("DANG_GUI", "DA_HUY"):
        conn.close()
        return send_json(handler, {"success": False, "message": "Trạng thái phương tiện phải là DANG_GUI hoặc DA_HUY!"}, 400)

    apt = conn.execute("SELECT ma_ho FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone()
    if not apt:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy căn hộ sở hữu phương tiện!"}, 404)

    try:
        conn.execute("""
            UPDATE PHUONG_TIEN
            SET ma_ho = ?, bien_so = ?, loai_xe = ?, ten_xe = ?, trang_thai = ?
            WHERE ma_pt = ?
        """, (ma_ho, bien_so, loai_xe, ten_xe, trang_thai, ma_pt))
        conn.commit()
        conn.close()
        send_json(handler, {
            "success": True,
            "message": f"Đã cập nhật thông tin phương tiện {bien_so}!",
            "data": {"ma_pt": int(ma_pt), "bien_so": bien_so, "loai_xe": loai_xe}
        })
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_DUPLICATE_PLATE",
            "message": f"Biển số xe '{bien_so}' đã trùng với phương tiện khác (BR-06)!"
        }, 409)


def delete_vehicle(handler, ma_pt):
    """DELETE /api/vehicles/{id} - Ban Quản Lý hủy đăng ký gửi xe."""
    if not _require_bql_write(handler, None, "xóa phương tiện gửi xe"):
        return

    conn = get_db()
    existing = conn.execute("SELECT ma_pt, bien_so FROM PHUONG_TIEN WHERE ma_pt = ?", (ma_pt,)).fetchone()
    if not existing:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy phương tiện cần xóa!"}, 404)

    conn.execute("DELETE FROM PHUONG_TIEN WHERE ma_pt = ?", (ma_pt,))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": f"Đã hủy đăng ký gửi xe {existing['bien_so']}!"})


# ====================================================================
# UC06: QUẢN LÝ DANH MỤC KHOẢN THU & ĐƠN GIÁ ĐỘNG
# ====================================================================
def get_fees(handler):
    """GET /api/fees - Lấy danh mục các khoản thu và đơn giá."""
    role = get_caller_role(handler)
    if role == "INVALID_TOKEN":
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_UNAUTHORIZED",
            "message": "Phiên làm việc không hợp lệ hoặc đã bị thu hồi!"
        }, 401)

    conn = get_db()
    rows = conn.execute("SELECT * FROM KHOAN_THU ORDER BY ma_kt ASC").fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


def create_fee(handler, body):
    """POST /api/fees - Ban Quản Lý thêm mới danh mục khoản thu (UC06, BR-07)."""
    if not _require_bql_write(handler, body, "thêm mới danh mục khoản thu"):
        return

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu khoản thu không hợp lệ!"}, 400)

    ten_kt = str(body.get("ten_khoan_thu") or "").strip()
    loai = str(body.get("loai") or "BAT_BUOC").strip().upper()
    cach_tinh = str(body.get("cach_tinh") or "THEO_HO").strip().upper()
    raw_don_gia = body.get("don_gia", 0)
    ghi_chu = str(body.get("ghi_chu") or "").strip()

    if not ten_kt:
        return send_json(handler, {"success": False, "message": "Vui lòng nhập tên khoản thu!"}, 400)

    if loai not in ("BAT_BUOC", "TU_NGUYEN", "THU_HO"):
        return send_json(handler, {"success": False, "message": "Phân loại khoản thu không hợp lệ!"}, 400)

    if cach_tinh not in ("THEO_DIEN_TICH", "THEO_XE_MAY", "THEO_O_TO", "THEO_XE_DAP_DIEN", "THEO_HO", "NHAP_TAY"):
        return send_json(handler, {"success": False, "message": "Công thức tính phí không hợp lệ!"}, 400)

    try:
        don_gia_int = int(Decimal(str(raw_don_gia)))
        if don_gia_int < 0:
            return send_json(handler, {"success": False, "message": "Đơn giá khoản thu không được là số âm!"}, 400)
    except (InvalidOperation, ValueError, TypeError):
        return send_json(handler, {"success": False, "message": "Đơn giá khoản thu phải là số nguyên VNĐ hợp lệ!"}, 400)

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO KHOAN_THU (ten_khoan_thu, loai, cach_tinh, don_gia, ghi_chu, trang_thai)
        VALUES (?, ?, ?, ?, ?, 'DANG_AP_DUNG')
    """, (ten_kt, loai, cach_tinh, don_gia_int, ghi_chu))
    ma_kt = cur.lastrowid
    conn.commit()
    conn.close()
    send_json(handler, {
        "success": True,
        "message": f"Đã tạo khoản thu '{ten_kt}' thành công!",
        "data": {"ma_kt": ma_kt, "ten_khoan_thu": ten_kt, "don_gia": don_gia_int}
    }, 201)


def update_fee(handler, ma_kt, body):
    """
    PUT /api/fees/{id}
    Ban Quản Lý cập nhật đơn giá / thông tin khoản thu (UC06, BR-07).
    Lưu ý: Chỉ cập nhật bảng KHOAN_THU cho các đợt thu lập mới về sau, tuyệt đối không
    làm thay đổi so_tien_phai_nop đã lưu Snapshot trong CHI_TIET_THU của các kỳ cũ.
    """
    if not _require_bql_write(handler, body, "cập nhật cấu hình khoản thu"):
        return

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu cập nhật không hợp lệ!"}, 400)

    conn = get_db()
    existing = conn.execute("SELECT * FROM KHOAN_THU WHERE ma_kt = ?", (ma_kt,)).fetchone()
    if not existing:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy danh mục khoản thu!"}, 404)

    ten_kt = str(body.get("ten_khoan_thu") or existing["ten_khoan_thu"]).strip()
    loai = str(body.get("loai") or existing["loai"]).strip().upper()
    cach_tinh = str(body.get("cach_tinh") or existing["cach_tinh"]).strip().upper()
    raw_don_gia = body.get("don_gia", existing["don_gia"])
    ghi_chu = str(body.get("ghi_chu") if body.get("ghi_chu") is not None else (existing["ghi_chu"] or "")).strip()
    trang_thai = str(body.get("trang_thai") or existing["trang_thai"]).strip().upper()

    if loai not in ("BAT_BUOC", "TU_NGUYEN", "THU_HO"):
        conn.close()
        return send_json(handler, {"success": False, "message": "Phân loại khoản thu không hợp lệ!"}, 400)

    if cach_tinh not in ("THEO_DIEN_TICH", "THEO_XE_MAY", "THEO_O_TO", "THEO_XE_DAP_DIEN", "THEO_HO", "NHAP_TAY"):
        conn.close()
        return send_json(handler, {"success": False, "message": "Công thức tính phí không hợp lệ!"}, 400)

    if trang_thai not in ("DANG_AP_DUNG", "NGUNG_AP_DUNG"):
        conn.close()
        return send_json(handler, {"success": False, "message": "Trạng thái khoản thu phải là DANG_AP_DUNG hoặc NGUNG_AP_DUNG!"}, 400)

    try:
        don_gia_int = int(Decimal(str(raw_don_gia)))
        if don_gia_int < 0:
            conn.close()
            return send_json(handler, {"success": False, "message": "Đơn giá không được nhỏ hơn 0!"}, 400)
    except (InvalidOperation, ValueError, TypeError):
        conn.close()
        return send_json(handler, {"success": False, "message": "Đơn giá không hợp lệ!"}, 400)

    conn.execute("""
        UPDATE KHOAN_THU
        SET ten_khoan_thu = ?, loai = ?, cach_tinh = ?, don_gia = ?, ghi_chu = ?, trang_thai = ?
        WHERE ma_kt = ?
    """, (ten_kt, loai, cach_tinh, don_gia_int, ghi_chu, trang_thai, ma_kt))
    conn.commit()
    conn.close()
    send_json(handler, {
        "success": True,
        "message": f"Đã cập nhật khoản thu '{ten_kt}' (Đơn giá mới: {don_gia_int:,} VNĐ chỉ áp dụng cho các đợt thu mới)!",
        "data": {"ma_kt": int(ma_kt), "ten_khoan_thu": ten_kt, "don_gia": don_gia_int, "trang_thai": trang_thai}
    })


def delete_fee(handler, ma_kt):
    """DELETE /api/fees/{id} - Ban Quản Lý xóa khoản thu (chặn HTTP 409 nếu đã phát sinh công nợ)."""
    if not _require_bql_write(handler, None, "xóa danh mục khoản thu"):
        return

    conn = get_db()
    existing = conn.execute("SELECT ma_kt, ten_khoan_thu FROM KHOAN_THU WHERE ma_kt = ?", (ma_kt,)).fetchone()
    if not existing:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy danh mục khoản thu!"}, 404)

    used_cnt = conn.execute("SELECT COUNT(*) as cnt FROM CHI_TIET_THU WHERE ma_kt = ?", (ma_kt,)).fetchone()["cnt"]
    if used_cnt > 0:
        conn.close()
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FEE_IN_USE",
            "message": f"Không thể xóa khoản thu '{existing['ten_khoan_thu']}' vì đã phát sinh {used_cnt} bản ghi công nợ lịch sử! Vui lòng chuyển trạng thái sang 'NGUNG_AP_DUNG'."
        }, 409)

    conn.execute("DELETE FROM KHOAN_THU WHERE ma_kt = ?", (ma_kt,))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": f"Đã xóa khoản thu '{existing['ten_khoan_thu']}'!"})


# ====================================================================
# UC14: QUẢN LÝ YÊU CẦU / ĐỀ XUẤT KIẾN NGHỊ CỦA CƯ DÂN
# ====================================================================
def get_proposals(handler, query_params):
    """GET /api/proposals - Lấy danh sách kiến nghị của cư dân (BQL, Admin, Cư dân)."""
    user = get_current_user(handler)
    role = get_caller_role(handler)
    if role not in ("BAN_QUAN_LY", "ADMIN", "CU_DAN"):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Vai trò của bạn không có quyền truy cập danh sách kiến nghị cư dân!"
        }, 403)

    ma_ho = query_params.get("ma_ho", [None])[0]
    if role == "CU_DAN" and user and user.get("ma_ho"):
        ma_ho = user.get("ma_ho")

    conn = get_db()
    if ma_ho:
        rows = conn.execute("""
            SELECT yc.*, yc.ma_yc as ma_kn, yc.phan_hoi as phan_hoi_bql, yc.ngay_xu_ly as ngay_duyet,
                   hk.so_can_ho, hk.so_tang
            FROM YEU_CAU_KIEN_NGHI yc
            JOIN HO_KHAU hk ON yc.ma_ho = hk.ma_ho
            WHERE yc.ma_ho = ?
            ORDER BY yc.ma_yc DESC
        """, (ma_ho,)).fetchall()
    else:
        rows = conn.execute("""
            SELECT yc.*, yc.ma_yc as ma_kn, yc.phan_hoi as phan_hoi_bql, yc.ngay_xu_ly as ngay_duyet,
                   hk.so_can_ho, hk.so_tang
            FROM YEU_CAU_KIEN_NGHI yc
            JOIN HO_KHAU hk ON yc.ma_ho = hk.ma_ho
            ORDER BY
                CASE yc.trang_thai WHEN 'CHO_DUYET' THEN 0 WHEN 'DANG_XU_LY' THEN 1 ELSE 2 END,
                yc.ma_yc DESC
        """).fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


def create_proposal(handler, body):
    """POST /api/proposals - Cư dân gửi đề xuất / kiến nghị lên Ban Quản Lý (UC14)."""
    user = get_current_user(handler, body)
    role = get_caller_role(handler, body)
    if role != "CU_DAN":
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ tài khoản Cư dân (CU_DAN) mới có quyền gửi đề xuất kiến nghị!"
        }, 403)

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu kiến nghị không hợp lệ!"}, 400)

    # Nếu là CU_DAN có phiên xác thực, lấy ma_ho trực tiếp từ phiên máy chủ
    ma_ho = (user.get("ma_ho") if (role == "CU_DAN" and user and user.get("ma_ho")) else None) or body.get("ma_ho") or 6
    loai_yeu_cau = str(body.get("loai_yeu_cau") or "SUA_CHUA").strip().upper()
    tieu_de = str(body.get("tieu_de") or "").strip()
    noi_dung = str(body.get("noi_dung") or "").strip()
    nguoi_gui = str(body.get("nguoi_gui") or (user.get("ho_ten") if user else "Cư dân")).strip()
    sdt_nguoi_gui = str(body.get("sdt_nguoi_gui") or (user.get("so_dien_thoai") if user else "")).strip()

    if not tieu_de or not noi_dung:
        return send_json(handler, {"success": False, "message": "Vui lòng nhập đầy đủ tiêu đề và nội dung kiến nghị!"}, 400)

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO YEU_CAU_KIEN_NGHI (ma_ho, loai_yeu_cau, tieu_de, noi_dung, nguoi_gui, sdt_nguoi_gui, trang_thai)
        VALUES (?, ?, ?, ?, ?, ?, 'CHO_DUYET')
    """, (ma_ho, loai_yeu_cau, tieu_de, noi_dung, nguoi_gui, sdt_nguoi_gui))
    ma_yc = cur.lastrowid
    conn.commit()
    conn.close()
    send_json(handler, {
        "success": True,
        "message": "Đã gửi đề xuất / kiến nghị tới Ban Quản Lý thành công!",
        "data": {"ma_yc": ma_yc, "trang_thai": "CHO_DUYET"}
    }, 201)


def review_proposal(handler, body):
    """
    POST /api/proposals/review
    Phân tách thẩm quyền giữa ADMIN và BAN_QUAN_LY theo UC14 & BR-15:
    - Cả ADMIN và BAN_QUAN_LY đều có quyền duyệt trạng thái kiến nghị (trang_thai).
    - CHỈ MÌNH BAN_QUAN_LY có thẩm quyền ghi hoặc cập nhật nội dung trả lời kiến nghị (phan_hoi).
      Nếu ADMIN hoặc vai trò khác cố tình gửi nội dung trả lời mới thuộc thẩm quyền BQL -> Chặn HTTP 403 Forbidden.
    """
    user = get_current_user(handler, body)
    role = get_caller_role(handler, body)
    if role not in ("BAN_QUAN_LY", "ADMIN"):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Ban Quản Lý hoặc Quản lý viên mới có quyền duyệt đề xuất kiến nghị!"
        }, 403)

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu phê duyệt không hợp lệ!"}, 400)

    ma_yc = body.get("ma_yc") or body.get("ma_kn")
    trang_thai = str(body.get("trang_thai") or "DA_DUYET").strip().upper()
    if trang_thai == "HOAN_THANH":
        trang_thai = "DA_XU_LY"

    raw_phan_hoi = body.get("phan_hoi") if "phan_hoi" in body else body.get("phan_hoi_bql")
    phan_hoi = str(raw_phan_hoi).strip() if raw_phan_hoi is not None else None
    nguoi_duyet = str(body.get("nguoi_duyet") or (user.get("ho_ten") if user else ("Ban Quản Lý" if role == "BAN_QUAN_LY" else "Admin"))).strip()

    if not ma_yc:
        return send_json(handler, {"success": False, "message": "Thiếu mã yêu cầu cần duyệt!"}, 400)

    if trang_thai not in ("CHO_DUYET", "DA_DUYET", "DANG_XU_LY", "DA_XU_LY", "TU_CHOI"):
        return send_json(handler, {"success": False, "message": f"Trạng thái '{trang_thai}' không hợp lệ!"}, 400)

    conn = get_db()
    existing = conn.execute("SELECT * FROM YEU_CAU_KIEN_NGHI WHERE ma_yc = ?", (ma_yc,)).fetchone()
    if not existing:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy yêu cầu/kiến nghị!"}, 404)

    existing_reply = (existing["phan_hoi"] or "").strip()

    # Kiểm tra BR-15: Chỉ BAN_QUAN_LY mới có quyền trả lời kiến nghị (ghi/thay đổi phan_hoi)
    if role == "ADMIN" and raw_phan_hoi is not None and phan_hoi != existing_reply:
        conn.close()
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_BQL_REPLY_ONLY",
            "message": "Từ chối truy cập (403): Quản lý viên (ADMIN) có quyền duyệt trạng thái kiến nghị, nhưng chỉ Ban Quản Lý (BAN_QUAN_LY) mới có thẩm quyền trả lời kiến nghị của cư dân (BR-15)!"
        }, 403)

    final_reply = phan_hoi if (role == "BAN_QUAN_LY" and phan_hoi is not None) else existing["phan_hoi"]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn.execute("""
        UPDATE YEU_CAU_KIEN_NGHI
        SET trang_thai = ?, phan_hoi = ?, nguoi_duyet = ?, ngay_xu_ly = ?
        WHERE ma_yc = ?
    """, (trang_thai, final_reply, nguoi_duyet, now_str, ma_yc))
    conn.commit()
    conn.close()
    send_json(handler, {
        "success": True,
        "message": "Đã cập nhật trạng thái duyệt và phản hồi kiến nghị cư dân!",
        "data": {"ma_yc": int(ma_yc), "trang_thai": trang_thai, "phan_hoi": final_reply}
    })
