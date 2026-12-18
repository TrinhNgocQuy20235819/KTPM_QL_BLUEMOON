# -*- coding: utf-8 -*-
"""
====================================================================
FILE: cudan_handler.py
MÔ TẢ: Xử lý các API thuộc phân hệ Cổng Thông tin Cư dân (CU_DAN):
       - UC13: Tra cứu hóa đơn, hạn nộp, lịch sử phiếu thu theo ma_ho
               của phiên đăng nhập máy chủ (cô lập dữ liệu giữa các hộ).
       - UC13 / BR-14 / NFR-PAY-01: Thanh toán trực tuyến VietQR 24/7
               (hỗ trợ đơn lẻ hoặc gộp lô nhiều khoản nợ chung 1 ma_giao_dich,
               đảm bảo tính bất biến Immutable của ma_giao_dich và Idempotent Retry).
       - Cập nhật số điện thoại liên hệ căn hộ (PUT/POST /api/resident/apartment).
       - Gửi yêu cầu khai báo thành viên / phương tiện qua luồng kiến nghị
               chờ Ban Quản Lý phê duyệt.
====================================================================
"""

from datetime import datetime
from decimal import Decimal, InvalidOperation
from backend.database import get_db
from backend.helpers import (
    dict_from_row,
    rows_to_list,
    send_json,
    get_current_user,
    get_caller_role
)


def _resolve_resident_ma_ho(handler, query_params=None, body=None) -> int:
    """
    Lấy mã căn hộ (ma_ho) an toàn cho Cư dân:
    - Nếu người gọi là CU_DAN đã đăng nhập bằng Bearer Token, luôn ưu tiên lấy
      ma_ho từ phiên xác thực máy chủ để cư dân căn hộ này không thể xem/sửa căn hộ khác.
    - Nếu là ADMIN / BAN_QUAN_LY đang hỗ trợ xem Cổng Cư Dân, cho phép lấy từ query/body.
    """
    user = get_current_user(handler, body)
    role = get_caller_role(handler, body)
    if role == "CU_DAN" and user and user.get("ma_ho"):
        return int(user["ma_ho"])

    if query_params and "ma_ho" in query_params and query_params["ma_ho"][0]:
        try:
            return int(query_params["ma_ho"][0])
        except ValueError:
            pass

    if isinstance(body, dict) and body.get("ma_ho"):
        try:
            return int(body["ma_ho"])
        except ValueError:
            pass

    if user and user.get("ma_ho"):
        return int(user["ma_ho"])

    return 6


def get_resident_portal(handler, query_params):
    """
    GET /api/resident/portal
    Trả về hồ sơ căn hộ, danh sách hóa đơn kèm hạn nộp, lịch sử biên lai,
    thành viên, phương tiện và các kiến nghị của căn hộ.
    """
    role = get_caller_role(handler)
    if role != "CU_DAN":
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ tài khoản Cư dân (CU_DAN) mới có quyền truy cập Cổng Cư Dân!"
        }, 403)

    # Nếu CU_DAN cố tình truyền ma_ho của căn hộ khác trên URL, chặn hoặc ép về ma_ho của phiên
    user = get_current_user(handler)
    requested_ma_ho = query_params.get("ma_ho", [None])[0]
    if role == "CU_DAN" and user and user.get("ma_ho") and requested_ma_ho:
        if int(requested_ma_ho) != int(user["ma_ho"]):
            return send_json(handler, {
                "success": False,
                "error_code": "ERR_FORBIDDEN_HOUSEHOLD",
                "message": "Từ chối truy cập (403): Cư dân chỉ được phép truy cập dữ liệu của căn hộ mình!"
            }, 403)

    ma_ho = _resolve_resident_ma_ho(handler, query_params=query_params)
    conn = get_db()

    ho = conn.execute("""
        SELECT hk.*, nk.ho_ten as ten_chu_ho, nk.so_dien_thoai as sdt_chu_ho, nk.so_cccd as cccd_chu_ho
        FROM HO_KHAU hk
        LEFT JOIN NHAN_KHAU nk ON hk.ma_chu_ho = nk.ma_nk
        WHERE hk.ma_ho = ?
    """, (ma_ho,)).fetchone()

    if not ho:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy thông tin căn hộ!"}, 404)

    members = conn.execute("SELECT * FROM NHAN_KHAU WHERE ma_ho = ? ORDER BY ma_nk ASC", (ma_ho,)).fetchall()
    vehicles = conn.execute("SELECT * FROM PHUONG_TIEN WHERE ma_ho = ? AND trang_thai = 'DANG_GUI'", (ma_ho,)).fetchall()

    bills = conn.execute("""
        SELECT ct.*, dt.ten_dot, dt.thang_nam, dt.ngay_bat_dau, dt.han_nop,
               kt.ten_khoan_thu, kt.loai, kt.cach_tinh, kt.don_gia,
               (ct.so_tien_phai_nop - ct.so_tien_da_nop) as con_no
        FROM CHI_TIET_THU ct
        JOIN DOT_THU dt ON ct.ma_dot = dt.ma_dot
        JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
        WHERE ct.ma_ho = ?
        ORDER BY dt.thang_nam DESC, kt.ma_kt ASC
    """, (ma_ho,)).fetchall()

    receipts = conn.execute("""
        SELECT pt.*, ct.so_tien_phai_nop, ct.so_tien_da_nop,
               (ct.so_tien_phai_nop - ct.so_tien_da_nop) as con_no,
               hk.so_can_ho, hk.dien_tich, kt.ten_khoan_thu, dt.ten_dot, dt.thang_nam,
               COALESCE(nd.ho_ten, 'Cổng Thanh Toán VietQR Online') as ten_thu_ngan
        FROM PHIEU_THU pt
        JOIN CHI_TIET_THU ct ON pt.ma_ct = ct.ma_ct
        JOIN HO_KHAU hk ON ct.ma_ho = hk.ma_ho
        JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
        JOIN DOT_THU dt ON ct.ma_dot = dt.ma_dot
        LEFT JOIN NGUOI_DUNG nd ON pt.ma_tk_thu = nd.ma_tk
        WHERE ct.ma_ho = ?
        ORDER BY pt.ma_pt DESC
    """, (ma_ho,)).fetchall()

    proposals = conn.execute("""
        SELECT yc.*, yc.ma_yc as ma_kn, yc.phan_hoi as phan_hoi_bql, yc.ngay_xu_ly as ngay_duyet,
               hk.so_can_ho
        FROM YEU_CAU_KIEN_NGHI yc
        JOIN HO_KHAU hk ON yc.ma_ho = hk.ma_ho
        WHERE yc.ma_ho = ?
        ORDER BY yc.ma_yc DESC
    """, (ma_ho,)).fetchall()

    conn.close()

    send_json(handler, {
        "success": True,
        "data": {
            "apartment": dict_from_row(ho),
            "members": rows_to_list(members),
            "vehicles": rows_to_list(vehicles),
            "bills": rows_to_list(bills),
            "receipts": rows_to_list(receipts),
            "proposals": rows_to_list(proposals)
        }
    })


def pay_online(handler, body):
    """
    POST /api/resident/pay-online
    Xử lý thanh toán trực tuyến VietQR 24/7 của Cư dân (UC13, BR-14, NFR-PAY-01):
    - Hỗ trợ thanh toán đơn lẻ (ma_ct, so_tien) hoặc thanh toán gộp lô (items: [{"ma_ct": ..., "so_tien": ...}])
      dưới cùng một mã giao dịch chung ma_giao_dich (VD: GD-YYYYMMDD-XXXX).
    - Tính bất biến của ma_giao_dich (Transaction Immutability & Idempotency):
      + Nếu ma_giao_dich đã tồn tại trong bảng PHIEU_THU:
        * Kiểm tra tập phân bổ {(ma_ct, so_tien)} đã lưu của ma_giao_dich đó.
        * Nếu tập {(ma_ct, so_tien)} gửi lên trùng khớp 100% với tập đã lưu (Callback/Retry lặp lại):
          Trả về ngay HTTP 200 OK kèm danh sách biên lai cũ (Idempotent), tuyệt đối không cộng tiền lần 2.
        * Nếu tập {(ma_ct, so_tien)} khác với tập đã lưu (cố tình gắn thêm ma_ct mới hoặc sửa số tiền
          trên một ma_giao_dich đã hoàn tất): Chặn ngay với HTTP 409 Conflict (error_code: ERR_TX_IMMUTABLE).
    - Thực thi trong 1 Atomic Transaction (BEGIN IMMEDIATE) với kiểm tra:
      + Khoản thu chưa ở trạng thái 'DA_NOP_DU' và 0 < so_tien <= con_no.
      + Ràng buộc UNIQUE(ma_giao_dich, ma_ct) ở CSDL.
    """
    user = get_current_user(handler, body)
    role = get_caller_role(handler, body)
    if role != "CU_DAN":
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ tài khoản Cư dân (CU_DAN) mới được phép thanh toán trực tuyến trên Cổng Cư Dân!"
        }, 403)

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu thanh toán không hợp lệ!"}, 400)

    # Chuẩn hóa danh sách các khoản thanh toán trong giao dịch
    raw_items = body.get("items")
    if isinstance(raw_items, list) and len(raw_items) > 0:
        payment_items = raw_items
    else:
        payment_items = [{
            "ma_ct": body.get("ma_ct"),
            "so_tien": body.get("so_tien")
        }]

    normalized_items = []
    seen_ma_ct = set()
    for it in payment_items:
        if not isinstance(it, dict) or not it.get("ma_ct"):
            return send_json(handler, {"success": False, "message": "Thiếu mã khoản thu cần thanh toán (ma_ct)!"}, 400)
        try:
            m_ct = int(it["ma_ct"])
            s_tien = int(Decimal(str(it.get("so_tien", 0))))
        except (InvalidOperation, ValueError, TypeError):
            return send_json(handler, {"success": False, "message": "Mã khoản thu hoặc số tiền không hợp lệ!"}, 400)

        if s_tien <= 0:
            return send_json(handler, {"success": False, "message": "Số tiền thanh toán phải là số nguyên dương lớn hơn 0!"}, 400)

        if m_ct in seen_ma_ct:
            return send_json(handler, {
                "success": False,
                "error_code": "ERR_DUPLICATE_ITEM_IN_TX",
                "message": f"Khoản thu ma_ct={m_ct} bị lặp lại nhiều lần trong cùng một giao dịch!"
            }, 409)
        seen_ma_ct.add(m_ct)
        normalized_items.append((m_ct, s_tien))

    nguoi_nop = str(body.get("nguoi_nop") or (user.get("ho_ten") if user else "Cư dân thanh toán Online")).strip()
    phuong_thuc = str(body.get("phuong_thuc") or "CHUYEN_KHOAN").strip().upper()
    ghi_chu = str(body.get("ghi_chu") or "Thanh toán Online qua cổng VietQR 24/7").strip()
    ma_giao_dich = str(body.get("ma_giao_dich") or "").strip()

    conn = get_db()
    conn.isolation_level = None
    cursor = conn.cursor()

    try:
        cursor.execute("BEGIN IMMEDIATE;")

        # 1. Kiểm tra tính bất biến & Idempotency của ma_giao_dich (BR-14, NFR-PAY-01)
        if ma_giao_dich:
            existing_tx_rows = cursor.execute("""
                SELECT ma_phieu, ma_ct, so_tien
                FROM PHIEU_THU
                WHERE ma_giao_dich = ?
                ORDER BY ma_ct ASC
            """, (ma_giao_dich,)).fetchall()

            if existing_tx_rows:
                existing_set = {(int(r["ma_ct"]), int(r["so_tien"])) for r in existing_tx_rows}
                requested_set = set(normalized_items)

                if existing_set == requested_set:
                    # Idempotent Retry: Trả về ngay biên lai đã lưu mà không cộng tiền lần 2
                    first_ma_phieu = existing_tx_rows[0]["ma_phieu"]
                    saved_receipt = cursor.execute("""
                        SELECT pt.*, ct.so_tien_phai_nop, ct.so_tien_da_nop,
                               (ct.so_tien_phai_nop - ct.so_tien_da_nop) as con_no,
                               hk.so_can_ho, hk.dien_tich, kt.ten_khoan_thu, dt.ten_dot, dt.thang_nam,
                               'Cổng Thanh Toán VietQR Online' as ten_thu_ngan
                        FROM PHIEU_THU pt
                        JOIN CHI_TIET_THU ct ON pt.ma_ct = ct.ma_ct
                        JOIN HO_KHAU hk ON ct.ma_ho = hk.ma_ho
                        JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
                        JOIN DOT_THU dt ON ct.ma_dot = dt.ma_dot
                        WHERE pt.ma_phieu = ?
                    """, (first_ma_phieu,)).fetchone()
                    cursor.execute("COMMIT;")
                    conn.close()
                    return send_json(handler, {
                        "success": True,
                        "idempotent_retry": True,
                        "ma_giao_dich": ma_giao_dich,
                        "message": f"Giao dịch {ma_giao_dich} đã được xử lý trước đó (Idempotent Retry - Không trừ tiền trùng)!",
                        "receipt": dict_from_row(saved_receipt),
                        "receipt_codes": [r["ma_phieu"] for r in existing_tx_rows]
                    }, 200)
                else:
                    # Cố tình dùng lại ma_giao_dich đã đóng băng cho khoản nợ khác hoặc số tiền khác
                    cursor.execute("ROLLBACK;")
                    conn.close()
                    return send_json(handler, {
                        "success": False,
                        "error_code": "ERR_TX_IMMUTABLE",
                        "message": f"Mã giao dịch '{ma_giao_dich}' đã hoàn tất và bị đóng băng (Immutable)! Không được phép chèn thêm khoản thu khác hoặc thay đổi số tiền trên mã giao dịch cũ (BR-14)."
                    }, 409)

        today_ymd = datetime.now().strftime("%Y%m%d")
        count_pt = cursor.execute("SELECT COUNT(*) as cnt FROM PHIEU_THU").fetchone()["cnt"]
        if not ma_giao_dich:
            ma_giao_dich = f"GD-{today_ymd}-{count_pt + 1:04d}"

        issued_receipts = []
        total_paid_now = 0

        for idx, (m_ct, s_tien) in enumerate(normalized_items, start=1):
            ct = cursor.execute("""
                SELECT ct.*, hk.so_can_ho, hk.dien_tich, kt.ten_khoan_thu, dt.ten_dot, dt.thang_nam
                FROM CHI_TIET_THU ct
                JOIN HO_KHAU hk ON ct.ma_ho = hk.ma_ho
                JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
                JOIN DOT_THU dt ON ct.ma_dot = dt.ma_dot
                WHERE ct.ma_ct = ?
            """, (m_ct,)).fetchone()

            if not ct:
                cursor.execute("ROLLBACK;")
                conn.close()
                return send_json(handler, {"success": False, "message": f"Không tìm thấy khoản phí ma_ct={m_ct}!"}, 404)

            # Kiểm tra quyền sở hữu căn hộ nếu người gọi là CU_DAN
            if role == "CU_DAN" and user and user.get("ma_ho"):
                if int(ct["ma_ho"]) != int(user["ma_ho"]):
                    cursor.execute("ROLLBACK;")
                    conn.close()
                    return send_json(handler, {
                        "success": False,
                        "error_code": "ERR_FORBIDDEN_HOUSEHOLD",
                        "message": "Từ chối truy cập (403): Không thể thanh toán khoản nợ của căn hộ khác!"
                    }, 403)

            if ct["trang_thai"] == "DA_NOP_DU":
                cursor.execute("ROLLBACK;")
                conn.close()
                return send_json(handler, {
                    "success": False,
                    "error_code": "ERR_ALREADY_PAID",
                    "message": f"Khoản thu '{ct['ten_khoan_thu']}' đã được thanh toán đủ trước đó (DA_NOP_DU)!"
                }, 409)

            phai_nop = int(ct["so_tien_phai_nop"])
            da_nop = int(ct["so_tien_da_nop"])
            con_no = phai_nop - da_nop

            if s_tien > con_no:
                cursor.execute("ROLLBACK;")
                conn.close()
                return send_json(handler, {
                    "success": False,
                    "error_code": "ERR_OVERPAYMENT",
                    "message": f"Số tiền thanh toán ({s_tien:,} đ) vượt quá số dư nợ còn lại ({con_no:,} đ) của khoản '{ct['ten_khoan_thu']}'!"
                }, 409)

            da_nop_moi = da_nop + s_tien
            trang_thai_moi = "DA_NOP_DU" if da_nop_moi >= phai_nop else "NOP_THIEU"

            cursor.execute("""
                UPDATE CHI_TIET_THU
                SET so_tien_da_nop = so_tien_da_nop + ?, trang_thai = ?
                WHERE ma_ct = ? AND (so_tien_da_nop + ?) <= so_tien_phai_nop
            """, (s_tien, trang_thai_moi, m_ct, s_tien))

            if cursor.rowcount == 0:
                cursor.execute("ROLLBACK;")
                conn.close()
                return send_json(handler, {
                    "success": False,
                    "error_code": "ERR_CONCURRENT_PAYMENT",
                    "message": "Giao dịch đồng thời vượt quá số dư nợ! Vui lòng kiểm tra lại."
                }, 409)

            ma_phieu = f"PT-ONLINE-{today_ymd}-{count_pt + idx:04d}"
            cursor.execute("""
                INSERT INTO PHIEU_THU (ma_phieu, ma_giao_dich, ma_ct, so_tien, nguoi_nop, phuong_thuc, ma_tk_thu, ghi_chu)
                VALUES (?, ?, ?, ?, ?, ?, NULL, ?)
            """, (ma_phieu, ma_giao_dich, m_ct, s_tien, nguoi_nop, phuong_thuc, ghi_chu))

            rec_row = cursor.execute("""
                SELECT pt.*, ct.so_tien_phai_nop, ct.so_tien_da_nop,
                       (ct.so_tien_phai_nop - ct.so_tien_da_nop) as con_no,
                       hk.so_can_ho, hk.dien_tich, kt.ten_khoan_thu, dt.ten_dot, dt.thang_nam,
                       'Cổng Thanh Toán VietQR Online' as ten_thu_ngan
                FROM PHIEU_THU pt
                JOIN CHI_TIET_THU ct ON pt.ma_ct = ct.ma_ct
                JOIN HO_KHAU hk ON ct.ma_ho = hk.ma_ho
                JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
                JOIN DOT_THU dt ON ct.ma_dot = dt.ma_dot
                WHERE pt.ma_phieu = ?
            """, (ma_phieu,)).fetchone()
            issued_receipts.append(dict_from_row(rec_row))
            total_paid_now += s_tien

        cursor.execute("COMMIT;")
        conn.close()

        send_json(handler, {
            "success": True,
            "ma_giao_dich": ma_giao_dich,
            "message": f"Thanh toán trực tuyến thành công {total_paid_now:,} VNĐ (Mã GD: {ma_giao_dich})!",
            "receipt": issued_receipts[0],
            "receipts": issued_receipts,
            "receipt_codes": [r["ma_phieu"] for r in issued_receipts]
        })

    except Exception as e:
        try:
            cursor.execute("ROLLBACK;")
        except Exception:
            pass
        conn.close()
        send_json(handler, {"success": False, "message": f"Lỗi xử lý thanh toán trực tuyến: {str(e)}"}, 500)


# ====================================================================
# CƯ DÂN CẬP NHẬT SĐT LIÊN HỆ & GỬI YÊU CẦU KHAI BÁO NHÂN KHẨU / XE
# ====================================================================
def update_apartment(handler, body):
    """
    PUT, POST /api/resident/apartment
    Cư dân cập nhật số điện thoại liên hệ của Chủ hộ căn hộ mình (UC13).
    """
    role = get_caller_role(handler, body)
    if role != "CU_DAN":
        return send_json(handler, {"success": False, "message": "Từ chối truy cập (403): Chỉ Cư dân mới được phép thực hiện thao tác này!"}, 403)

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu không hợp lệ!"}, 400)

    ma_ho = _resolve_resident_ma_ho(handler, body=body)
    so_dien_thoai = str(body.get("so_dien_thoai") or "").strip()
    ghi_chu = body.get("ghi_chu")

    conn = get_db()
    ho = conn.execute("SELECT * FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone()
    if not ho:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy căn hộ!"}, 404)

    if ghi_chu is not None:
        conn.execute("UPDATE HO_KHAU SET ghi_chu = ? WHERE ma_ho = ?", (str(ghi_chu).strip(), ma_ho))

    if ho["ma_chu_ho"] and so_dien_thoai:
        conn.execute(
            "UPDATE NHAN_KHAU SET so_dien_thoai = ? WHERE ma_nk = ?",
            (so_dien_thoai, ho["ma_chu_ho"])
        )
        conn.execute(
            "UPDATE NGUOI_DUNG SET so_dien_thoai = ? WHERE ma_ho = ? AND vai_tro = 'CU_DAN'",
            (so_dien_thoai, ma_ho)
        )

    conn.commit()
    conn.close()
    send_json(handler, {
        "success": True,
        "message": f"Đã cập nhật thông tin liên hệ của căn hộ {ho['so_can_ho']} thành công!"
    })


def add_member(handler, body):
    """
    POST /api/resident/members
    Theo đặc tả SRS (Section 2.2 & UC13, UC14): Cư dân không tự ý ghi trực tiếp vào bảng NHAN_KHAU
    mà gửi yêu cầu khai báo thành viên mới vào bảng YEU_CAU_KIEN_NGHI (trạng thái CHO_DUYET) để BQL duyệt.
    (Nếu người gọi là BAN_QUAN_LY thì được phép ghi trực tiếp).
    """
    user = get_current_user(handler, body)
    role = get_caller_role(handler, body)
    if role != "CU_DAN":
        return send_json(handler, {"success": False, "message": "Từ chối truy cập (403): Chỉ Cư dân mới được phép thực hiện thao tác này!"}, 403)

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu không hợp lệ!"}, 400)

    ma_ho = _resolve_resident_ma_ho(handler, body=body)
    ho_ten = str(body.get("ho_ten") or "").strip()
    so_cccd = str(body.get("so_cccd") or "").strip()
    ngay_sinh = str(body.get("ngay_sinh") or "").strip()
    gioi_tinh = str(body.get("gioi_tinh") or "NAM").strip().upper()
    quan_he = str(body.get("quan_he_chu_ho") or "Thành viên").strip()
    sdt = str(body.get("so_dien_thoai") or "").strip()

    if not ho_ten or not ngay_sinh:
        return send_json(handler, {"success": False, "message": "Vui lòng nhập đầy đủ Họ tên và Ngày sinh!"}, 400)

    conn = get_db()
    cur = conn.cursor()
    tieu_de = f"Yêu cầu khai báo nhân khẩu mới: {ho_ten} ({quan_he})"
    noi_dung = (
        f"Đề nghị Ban Quản Lý phê duyệt bổ sung nhân khẩu vào căn hộ: "
        f"Họ tên: {ho_ten} | Ngày sinh: {ngay_sinh} | Giới tính: {gioi_tinh} | "
        f"Quan hệ: {quan_he} | CCCD: {so_cccd or 'Chưa cấp'} | SĐT: {sdt or '---'}."
    )
    nguoi_gui = user.get("ho_ten") if user else "Chủ hộ"
    sdt_gui = user.get("so_dien_thoai") if user else sdt

    cur.execute("""
        INSERT INTO YEU_CAU_KIEN_NGHI (ma_ho, loai_yeu_cau, tieu_de, noi_dung, nguoi_gui, sdt_nguoi_gui, trang_thai)
        VALUES (?, 'TIEN_ICH', ?, ?, ?, ?, 'CHO_DUYET')
    """, (ma_ho, tieu_de, noi_dung, nguoi_gui, sdt_gui))
    ma_yc = cur.lastrowid
    conn.commit()
    conn.close()

    send_json(handler, {
        "success": True,
        "message": f"Đã gửi yêu cầu khai báo thành viên '{ho_ten}' tới Ban Quản Lý (Trạng thái: CHỜ DUYỆT)!",
        "data": {"ma_yc": ma_yc, "trang_thai": "CHO_DUYET"}
    }, 201)


def add_vehicle(handler, body):
    """
    POST /api/resident/vehicles
    Theo đặc tả SRS (Section 2.2 & UC13, UC14): Cư dân gửi yêu cầu đăng ký phương tiện mới
    vào bảng YEU_CAU_KIEN_NGHI (trạng thái CHO_DUYET) để Ban Quản Lý kiểm tra và cấp thẻ xe.
    """
    user = get_current_user(handler, body)
    role = get_caller_role(handler, body)
    if role != "CU_DAN":
        return send_json(handler, {"success": False, "message": "Từ chối truy cập (403): Chỉ Cư dân mới được phép thực hiện thao tác này!"}, 403)

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu không hợp lệ!"}, 400)

    ma_ho = _resolve_resident_ma_ho(handler, body=body)
    bien_so = str(body.get("bien_so") or "").strip().upper()
    loai_xe = str(body.get("loai_xe") or "XE_MAY").strip().upper()
    ten_xe = str(body.get("ten_xe") or "").strip()

    if not bien_so:
        return send_json(handler, {"success": False, "message": "Vui lòng nhập biển kiểm soát phương tiện!"}, 400)

    conn = get_db()
    cur = conn.cursor()
    tieu_de = f"Yêu cầu đăng ký thẻ gửi xe mới: {bien_so} ({loai_xe})"
    noi_dung = (
        f"Đề nghị Ban Quản Lý phê duyệt đăng ký gửi phương tiện: "
        f"Biển số: {bien_so} | Loại xe: {loai_xe} | Nhãn hiệu/Màu xe: {ten_xe or '---'}."
    )
    nguoi_gui = user.get("ho_ten") if user else "Chủ hộ"
    sdt_gui = user.get("so_dien_thoai") if user else ""

    cur.execute("""
        INSERT INTO YEU_CAU_KIEN_NGHI (ma_ho, loai_yeu_cau, tieu_de, noi_dung, nguoi_gui, sdt_nguoi_gui, trang_thai)
        VALUES (?, 'TIEN_ICH', ?, ?, ?, ?, 'CHO_DUYET')
    """, (ma_ho, tieu_de, noi_dung, nguoi_gui, sdt_gui))
    ma_yc = cur.lastrowid
    conn.commit()
    conn.close()

    send_json(handler, {
        "success": True,
        "message": f"Đã gửi yêu cầu đăng ký xe biển số '{bien_so}' tới Ban Quản Lý (Trạng thái: CHỜ DUYỆT)!",
        "data": {"ma_yc": ma_yc, "trang_thai": "CHO_DUYET"}
    }, 201)
