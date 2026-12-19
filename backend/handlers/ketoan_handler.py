# -*- coding: utf-8 -*-
"""
====================================================================
FILE: ketoan_handler.py
MÔ TẢ: Xử lý các API thuộc phân hệ Kế toán / Thu ngân (KE_TOAN):
       - UC07: Lập đợt thu phí tự động theo tháng (Số học Decimal + Quy ước
               tháng kế toán 30 ngày CR-003 + Làm tròn 100 VNĐ + Đếm 3 loại xe).
               Chặn trùng kỳ thu với HTTP 409 Conflict.
       - UC08: Nhập hóa đơn Điện, Nước thu hộ (POST/PUT). Chặn sửa phải nộp
               nhỏ hơn số tiền đã nộp với HTTP 409 Conflict (BR-09).
       - UC09: Tra cứu công nợ, Thu tiền nguyên tử (Atomic Transaction chống
               thu vượt nợ/gạch nợ kép) và Xuất biên lai in Laser chuẩn.
       - UC10: Thống kê tài chính KPI, Biểu đồ doanh thu & Top hộ nợ đọng.
====================================================================
"""

import re
import sqlite3
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from backend.database import get_db, calc_prorated_area_fee
from backend.helpers import (
    rows_to_list,
    dict_from_row,
    send_json,
    get_caller_role,
    get_current_user
)

# Vai trò được phép gọi từng nhóm API kế toán (NFR-SEC-01, BR-02)
ROLES_THU_TIEN = ("KE_TOAN",)                        # UC08, UC09 (ghi) và tra cứu công nợ / biên lai
ROLES_BAO_CAO = ("KE_TOAN", "BAN_QUAN_LY")           # UC07 (xem/lập), UC10

PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _deny_unless(handler, allowed, body=None):
    """Trả HTTP 403 và False nếu vai trò đã xác thực của người gọi không nằm trong `allowed`."""
    role = get_caller_role(handler, body)
    if role in allowed:
        return True
    send_json(handler, {
        "success": False,
        "error_code": "ERR_FORBIDDEN",
        "message": "Từ chối truy cập (403): Vai trò của bạn không được phép thực hiện chức năng này!"
    }, 403)
    return False


def _to_vnd(raw):
    """Chuyển giá trị sang số nguyên VNĐ (làm tròn nửa lên). Trả None nếu không phải số hữu hạn."""
    try:
        d = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not d.is_finite():
        return None
    return int(d.quantize(Decimal(1), rounding=ROUND_HALF_UP))


# ====================================================================
# UC07: LẬP ĐỢT THU PHÍ ĐỊNH KỲ & TÍNH PHÍ TỰ ĐỘNG (CR-003)
# ====================================================================
def get_periods(handler):
    """GET /api/periods - Lấy danh sách các đợt thu phí."""
    if not _deny_unless(handler, ROLES_BAO_CAO):
        return

    conn = get_db()
    rows = conn.execute("""
        SELECT dt.*,
               (SELECT COUNT(DISTINCT ma_ho) FROM CHI_TIET_THU WHERE ma_dot = dt.ma_dot) as tong_so_ho,
               (SELECT COALESCE(SUM(so_tien_phai_nop), 0) FROM CHI_TIET_THU WHERE ma_dot = dt.ma_dot) as tong_phai_thu,
               (SELECT COALESCE(SUM(so_tien_da_nop), 0) FROM CHI_TIET_THU WHERE ma_dot = dt.ma_dot) as tong_da_thu
        FROM DOT_THU dt
        ORDER BY dt.thang_nam DESC
    """).fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


def create_period(handler, body):
    """
    POST /api/periods
    Khởi tạo đợt thu mới và tự động tính phí cho toàn bộ căn hộ đang sử dụng (UC07, BR-08, RULE-01..03).
    """
    role = get_caller_role(handler, body)
    if role not in ("KE_TOAN", "BAN_QUAN_LY"):
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Kế toán hoặc Ban Quản Lý mới được phép lập đợt thu phí!"
        }, 403)

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu đợt thu không hợp lệ!"}, 400)

    ten_dot = str(body.get("ten_dot") or "").strip()
    thang_nam = str(body.get("thang_nam") or "").strip()
    ngay_bd = str(body.get("ngay_bat_dau") or f"{thang_nam}-01").strip()
    han_nop = str(body.get("han_nop") or f"{thang_nam}-25").strip()

    if not ten_dot or not thang_nam:
        return send_json(handler, {"success": False, "message": "Vui lòng nhập Tên đợt thu và Kỳ thu (YYYY-MM)!"}, 400)
    if not PERIOD_RE.match(thang_nam):
        return send_json(handler, {"success": False, "message": "Kỳ thu phải có định dạng YYYY-MM (ví dụ 2026-11)!"}, 400)
    try:
        d_bd = datetime.strptime(ngay_bd, "%Y-%m-%d")
        d_han = datetime.strptime(han_nop, "%Y-%m-%d")
    except ValueError:
        return send_json(handler, {"success": False, "message": "Ngày bắt đầu và hạn nộp phải có định dạng YYYY-MM-DD!"}, 400)
    if d_han < d_bd:
        return send_json(handler, {"success": False, "message": "Hạn nộp không được trước ngày bắt đầu!"}, 400)

    conn = get_db()
    existing_period = conn.execute(
        "SELECT ma_dot FROM DOT_THU WHERE thang_nam = ?",
        (thang_nam,)
    ).fetchone()
    if existing_period:
        conn.close()
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_DUPLICATE_PERIOD",
            "message": f"Kỳ thu phí tháng '{thang_nam}' đã tồn tại trên hệ thống!"
        }, 409)

    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO DOT_THU (ten_dot, thang_nam, ngay_bat_dau, han_nop, trang_thai)
            VALUES (?, ?, ?, ?, 'DANG_MO')
        """, (ten_dot, thang_nam, ngay_bd, han_nop))
        ma_dot = cursor.lastrowid

        apartments = cursor.execute("""
            SELECT hk.*,
                   (SELECT COUNT(*) FROM PHUONG_TIEN WHERE ma_ho = hk.ma_ho AND loai_xe = 'XE_MAY' AND trang_thai = 'DANG_GUI') as so_xe_may,
                   (SELECT COUNT(*) FROM PHUONG_TIEN WHERE ma_ho = hk.ma_ho AND loai_xe = 'O_TO' AND trang_thai = 'DANG_GUI') as so_o_to,
                   (SELECT COUNT(*) FROM PHUONG_TIEN WHERE ma_ho = hk.ma_ho AND loai_xe = 'XE_DAP_DIEN' AND trang_thai = 'DANG_GUI') as so_xe_dap_dien
            FROM HO_KHAU hk
            WHERE hk.trang_thai != 'TRONG'
        """).fetchall()

        khoan_thus = cursor.execute(
            "SELECT * FROM KHOAN_THU WHERE trang_thai = 'DANG_AP_DUNG'"
        ).fetchall()

        generated_count = 0
        for apt in apartments:
            for kt in khoan_thus:
                so_tien = 0
                ghi_chu = ""
                cach_tinh = kt["cach_tinh"]
                don_gia = int(kt["don_gia"])

                if cach_tinh == "THEO_DIEN_TICH":
                    so_tien, ghi_chu = calc_prorated_area_fee(
                        apt["dien_tich"],
                        don_gia,
                        thang_nam,
                        apt["ngay_chuyen_den"]
                    )
                elif cach_tinh == "THEO_XE_MAY":
                    so_tien = int(apt["so_xe_may"]) * don_gia
                    ghi_chu = f"{apt['so_xe_may']} xe máy x {don_gia:,}đ"
                elif cach_tinh == "THEO_O_TO":
                    so_tien = int(apt["so_o_to"]) * don_gia
                    ghi_chu = f"{apt['so_o_to']} ô tô x {don_gia:,}đ"
                elif cach_tinh == "THEO_XE_DAP_DIEN":
                    so_tien = int(apt["so_xe_dap_dien"]) * don_gia
                    ghi_chu = f"{apt['so_xe_dap_dien']} xe đạp điện x {don_gia:,}đ"
                elif cach_tinh == "THEO_HO":
                    if kt["loai"] == "BAT_BUOC":
                        so_tien = don_gia
                        ghi_chu = "Định mức cố định theo hộ"

                if so_tien > 0:
                    cursor.execute("""
                        INSERT INTO CHI_TIET_THU (ma_dot, ma_ho, ma_kt, so_tien_phai_nop, so_tien_da_nop, trang_thai, ghi_chu)
                        VALUES (?, ?, ?, ?, 0, 'CHUA_NOP', ?)
                    """, (ma_dot, apt["ma_ho"], kt["ma_kt"], int(so_tien), ghi_chu))
                    generated_count += 1

        conn.commit()
        conn.close()
        send_json(handler, {
            "success": True,
            "message": f"Đã lập đợt thu '{ten_dot}' và tự động tính {generated_count} khoản phí cho {len(apartments)} căn hộ!",
            "data": {"ma_dot": ma_dot, "thang_nam": thang_nam, "generated_count": generated_count}
        }, 201)
    except sqlite3.IntegrityError:
        conn.rollback()
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_DUPLICATE_PERIOD",
            "message": f"Kỳ thu '{thang_nam}' đã tồn tại!"
        }, 409)
    except Exception as e:
        # Lỗi bất kỳ giữa chừng: hoàn tác toàn bộ, không để lại đợt thu dở dang
        conn.rollback()
        conn.close()
        send_json(handler, {"success": False, "message": f"Lỗi khi lập đợt thu, đã hoàn tác: {str(e)}"}, 500)


def toggle_period_lock(handler, ma_dot):
    """PUT /api/periods/{id}/toggle-lock - Kế toán khóa sổ ('DA_KHOA') hoặc mở lại ('DANG_MO') đợt thu phí."""
    if not _deny_unless(handler, ROLES_THU_TIEN):
        return
    conn = get_db()
    period = conn.execute("SELECT ma_dot, ten_dot, trang_thai FROM DOT_THU WHERE ma_dot = ?", (ma_dot,)).fetchone()
    if not period:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy đợt thu phí!"}, 404)

    new_status = "DA_KHOA" if period["trang_thai"] == "DANG_MO" else "DANG_MO"
    conn.execute("UPDATE DOT_THU SET trang_thai = ? WHERE ma_dot = ?", (new_status, ma_dot))
    conn.commit()
    conn.close()
    label = "khóa sổ" if new_status == "DA_KHOA" else "mở lại"
    send_json(handler, {
        "success": True,
        "message": f"Đã {label} đợt thu '{period['ten_dot']}' ({new_status})!",
        "data": {"ma_dot": int(ma_dot), "trang_thai": new_status}
    })


def get_period_details(handler, ma_dot):
    """GET /api/periods/{id}/details - Xem bảng kê chi tiết công nợ trong 1 đợt thu."""
    if not _deny_unless(handler, ROLES_BAO_CAO):
        return
    conn = get_db()
    rows = conn.execute("""
        SELECT ct.*, hk.so_can_ho, hk.dien_tich, nk.ho_ten as ten_chu_ho,
               kt.ten_khoan_thu, kt.loai, kt.cach_tinh,
               (ct.so_tien_phai_nop - ct.so_tien_da_nop) as con_no
        FROM CHI_TIET_THU ct
        JOIN HO_KHAU hk ON ct.ma_ho = hk.ma_ho
        LEFT JOIN NHAN_KHAU nk ON hk.ma_chu_ho = nk.ma_nk
        JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
        WHERE ct.ma_dot = ?
        ORDER BY hk.so_can_ho ASC, kt.ma_kt ASC
    """, (ma_dot,)).fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


# ====================================================================
# UC08: NHẬP HÓA ĐƠN ĐIỆN, NƯỚC THU HỘ (BẤT BIẾN CÔNG NỢ BR-09)
# ====================================================================
def update_utility_bills(handler, body):
    """
    POST, PUT /api/utility-bills
    Cập nhật số tiền hóa đơn Điện / Nước thu hộ cho căn hộ trong đợt thu (UC08, BR-09):
    - Chặn nếu đợt thu đã khóa ('DA_KHOA') hoặc số tiền < 0 (HTTP 400).
    - Chặn với HTTP 409 Conflict nếu số tiền phải nộp mới nhỏ hơn số tiền đã nộp (so_tien < so_tien_da_nop).
    """
    role = get_caller_role(handler, body)
    if role != "KE_TOAN":
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Kế toán / Thu ngân mới được phép nhập hóa đơn Điện Nước thu hộ!"
        }, 403)

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu hóa đơn không hợp lệ!"}, 400)

    items = body.get("items") if isinstance(body.get("items"), list) else [body]

    conn = get_db()
    try:
        for item in items:
            ma_dot = item.get("ma_dot")
            ma_ho = item.get("ma_ho")
            ma_kt = item.get("ma_kt")
            raw_so_tien = item.get("so_tien")
            ghi_chu = str(item.get("ghi_chu") or "Thu hộ theo hóa đơn nhà cung cấp").strip()

            if not ma_dot or not ma_ho or not ma_kt or raw_so_tien is None:
                conn.close()
                return send_json(handler, {"success": False, "message": "Vui lòng cung cấp đủ Đợt thu, Căn hộ, Khoản thu hộ và Số tiền!"}, 400)

            so_tien = _to_vnd(raw_so_tien)
            if so_tien is None:
                conn.close()
                return send_json(handler, {"success": False, "message": "Số tiền hóa đơn không đúng định dạng số!"}, 400)

            if so_tien < 0:
                conn.close()
                return send_json(handler, {"success": False, "message": "Số tiền hóa đơn điện/nước không được âm!"}, 400)

            period = conn.execute("SELECT ma_dot, trang_thai FROM DOT_THU WHERE ma_dot = ?", (ma_dot,)).fetchone()
            if not period:
                conn.close()
                return send_json(handler, {"success": False, "message": "Không tìm thấy đợt thu phí!"}, 404)

            if period["trang_thai"] == "DA_KHOA":
                conn.close()
                return send_json(handler, {
                    "success": False,
                    "error_code": "ERR_PERIOD_LOCKED",
                    "message": "Đợt thu phí này đã khóa sổ (DA_KHOA), không thể cập nhật hóa đơn thu hộ!"
                }, 400)

            khoan = conn.execute("SELECT loai FROM KHOAN_THU WHERE ma_kt = ?", (ma_kt,)).fetchone()
            if not khoan:
                conn.close()
                return send_json(handler, {"success": False, "message": "Không tìm thấy khoản thu!"}, 404)
            if khoan["loai"] != "THU_HO":
                conn.close()
                return send_json(handler, {"success": False, "message": "Chỉ được nhập hóa đơn cho khoản thu hộ (điện, nước)!"}, 400)
            if not conn.execute("SELECT 1 FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone():
                conn.close()
                return send_json(handler, {"success": False, "message": "Không tìm thấy căn hộ!"}, 404)

            existing = conn.execute("""
                SELECT ma_ct, so_tien_phai_nop, so_tien_da_nop
                FROM CHI_TIET_THU
                WHERE ma_dot = ? AND ma_ho = ? AND ma_kt = ?
            """, (ma_dot, ma_ho, ma_kt)).fetchone()

            if existing:
                da_nop = int(existing["so_tien_da_nop"])
                # Ràng buộc BR-09: Không cho phép sửa phải nộp xuống thấp hơn số tiền hộ dân đã nộp
                if so_tien < da_nop:
                    conn.close()
                    return send_json(handler, {
                        "success": False,
                        "error_code": "ERR_AMOUNT_BELOW_PAID",
                        "message": f"Không thể cập nhật số tiền phải nộp ({so_tien:,} đ) nhỏ hơn số tiền hộ dân đã thanh toán ({da_nop:,} đ) (BR-09)!"
                    }, 409)

                if da_nop >= so_tien and so_tien > 0:
                    new_status = "DA_NOP_DU"
                elif da_nop > 0:
                    new_status = "NOP_THIEU"
                else:
                    new_status = "CHUA_NOP"

                # Điều kiện so_tien_da_nop <= so_tien chặn tranh chấp với giao dịch thu tiền đồng thời (BR-09)
                cur = conn.execute("""
                    UPDATE CHI_TIET_THU
                    SET so_tien_phai_nop = ?, trang_thai = ?, ghi_chu = ?
                    WHERE ma_ct = ? AND so_tien_da_nop <= ?
                """, (so_tien, new_status, ghi_chu, existing["ma_ct"], so_tien))
                if cur.rowcount == 0:
                    conn.rollback()
                    conn.close()
                    return send_json(handler, {
                        "success": False,
                        "error_code": "ERR_AMOUNT_BELOW_PAID",
                        "message": "Khoản này vừa được hộ dân thanh toán thêm, số tiền mới đang nhỏ hơn số đã nộp (BR-09)!"
                    }, 409)
            else:
                conn.execute("""
                    INSERT INTO CHI_TIET_THU (ma_dot, ma_ho, ma_kt, so_tien_phai_nop, so_tien_da_nop, trang_thai, ghi_chu)
                    VALUES (?, ?, ?, ?, 0, 'CHUA_NOP', ?)
                """, (ma_dot, ma_ho, ma_kt, so_tien, ghi_chu))

        conn.commit()
        conn.close()
        send_json(handler, {"success": True, "message": "Đã cập nhật hóa đơn Điện / Nước thu hộ thành công!"})
    except Exception as e:
        conn.close()
        send_json(handler, {"success": False, "message": f"Lỗi khi cập nhật hóa đơn thu hộ: {str(e)}"}, 500)


# ====================================================================
# UC09: TRA CỨU CÔNG NỢ, THU PHÍ TẠI QUẦY & XUẤT BIÊN LAI IN LASER
# ====================================================================
def get_household_debt(handler, query_params):
    """GET /api/household-debt - Tra cứu công nợ theo mã căn hộ hoặc số căn hộ."""
    if not _deny_unless(handler, ROLES_THU_TIEN):
        return
    so_can_ho = query_params.get("so_can_ho", [None])[0]
    ma_ho = query_params.get("ma_ho", [None])[0]

    conn = get_db()
    if so_can_ho:
        ho = conn.execute("""
            SELECT hk.*, nk.ho_ten as ten_chu_ho, nk.so_dien_thoai
            FROM HO_KHAU hk LEFT JOIN NHAN_KHAU nk ON hk.ma_chu_ho = nk.ma_nk
            WHERE UPPER(hk.so_can_ho) = UPPER(?)
        """, (so_can_ho,)).fetchone()
    elif ma_ho:
        ho = conn.execute("""
            SELECT hk.*, nk.ho_ten as ten_chu_ho, nk.so_dien_thoai
            FROM HO_KHAU hk LEFT JOIN NHAN_KHAU nk ON hk.ma_chu_ho = nk.ma_nk
            WHERE hk.ma_ho = ?
        """, (ma_ho,)).fetchone()
    else:
        conn.close()
        return send_json(handler, {"success": False, "message": "Vui lòng nhập số căn hộ cần tra cứu!"}, 400)

    if not ho:
        conn.close()
        return send_json(handler, {"success": False, "message": "Không tìm thấy căn hộ này!"}, 404)

    debts = conn.execute("""
        SELECT ct.*, dt.ten_dot, dt.thang_nam, dt.han_nop, kt.ten_khoan_thu, kt.loai,
               (ct.so_tien_phai_nop - ct.so_tien_da_nop) as con_no
        FROM CHI_TIET_THU ct
        JOIN DOT_THU dt ON ct.ma_dot = dt.ma_dot
        JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
        WHERE ct.ma_ho = ? AND ct.trang_thai != 'DA_NOP_DU'
        ORDER BY dt.thang_nam ASC, kt.ma_kt ASC
    """, (ho["ma_ho"],)).fetchall()
    conn.close()

    send_json(handler, {
        "success": True,
        "household": dict_from_row(ho),
        "debts": rows_to_list(debts)
    })


_RECEIPT_SQL = """
    SELECT pt.*, ct.so_tien_phai_nop, ct.so_tien_da_nop,
           (ct.so_tien_phai_nop - ct.so_tien_da_nop) as con_no,
           hk.so_can_ho, hk.dien_tich, kt.ten_khoan_thu, dt.ten_dot, dt.thang_nam,
           nd.ho_ten as ten_thu_ngan
    FROM PHIEU_THU pt
    JOIN CHI_TIET_THU ct ON pt.ma_ct = ct.ma_ct
    JOIN HO_KHAU hk ON ct.ma_ho = hk.ma_ho
    JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
    JOIN DOT_THU dt ON ct.ma_dot = dt.ma_dot
    LEFT JOIN NGUOI_DUNG nd ON pt.ma_tk_thu = nd.ma_tk
"""


def collect_fee(handler, body):
    """
    POST /api/collect-fee
    Thu tiền phí tại quầy trong 1 Atomic Transaction (UC09, BR-10, RULE-04):
    - Nếu khoản thu đã 'DA_NOP_DU': Chặn với HTTP 409 Conflict.
    - Nếu số tiền nộp <= 0 hoặc > con_no: Chặn với HTTP 400 Bad Request.
    - Cập nhật nguyên tử với điều kiện so_tien_da_nop + so_tien_nop <= so_tien_phai_nop.
    """
    user = get_current_user(handler, body)
    role = get_caller_role(handler, body)
    if role != "KE_TOAN":
        return send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Từ chối truy cập (403): Chỉ Kế toán / Thu ngân mới có thẩm quyền thu phí và lập phiếu thu!"
        }, 403)

    if not isinstance(body, dict):
        return send_json(handler, {"success": False, "message": "Dữ liệu thu phí không hợp lệ!"}, 400)

    ma_ct = body.get("ma_ct")
    raw_so_tien = body.get("so_tien", 0)
    nguoi_nop = str(body.get("nguoi_nop") or "").strip()
    phuong_thuc = str(body.get("phuong_thuc") or "TIEN_MAT").strip().upper()
    # Cán bộ thu lấy từ phiên xác thực; chỉ chấp nhận ma_tk_thu trong body nếu tài khoản đó tồn tại
    ma_tk_thu = user.get("ma_tk") if user and user.get("ma_tk") else body.get("ma_tk_thu")
    ghi_chu = str(body.get("ghi_chu") or "").strip()
    ma_giao_dich = str(body.get("ma_giao_dich") or "").strip() or None
    gd_do_client_gui = ma_giao_dich is not None

    if not ma_ct:
        return send_json(handler, {"success": False, "message": "Thiếu mã khoản thu chi tiết (ma_ct)!"}, 400)
    if ma_giao_dich and len(ma_giao_dich) > 64:
        return send_json(handler, {"success": False, "message": "Mã giao dịch quá dài (tối đa 64 ký tự)!"}, 400)

    so_tien_nop = _to_vnd(raw_so_tien)
    if so_tien_nop is None:
        return send_json(handler, {"success": False, "message": "Số tiền thu không đúng định dạng số!"}, 400)

    if so_tien_nop <= 0:
        return send_json(handler, {"success": False, "message": "Số tiền thực nộp phải lớn hơn 0!"}, 400)

    if phuong_thuc not in ("TIEN_MAT", "CHUYEN_KHOAN"):
        return send_json(handler, {"success": False, "message": "Phương thức thanh toán không hợp lệ!"}, 400)

    conn = get_db()
    conn.isolation_level = None
    cursor = conn.cursor()

    try:
        cursor.execute("BEGIN IMMEDIATE;")

        # NFR-PAY-01: mã giao dịch do client gửi là bất biến và idempotent
        if gd_do_client_gui:
            cu = cursor.execute(
                "SELECT ma_phieu, ma_ct, so_tien FROM PHIEU_THU WHERE ma_giao_dich = ?", (ma_giao_dich,)
            ).fetchall()
            if cu:
                giong = len(cu) == 1 and str(cu[0]["ma_ct"]) == str(ma_ct) and int(cu[0]["so_tien"]) == so_tien_nop
                if not giong:
                    cursor.execute("ROLLBACK;")
                    conn.close()
                    return send_json(handler, {
                        "success": False,
                        "error_code": "ERR_TX_IMMUTABLE",
                        "message": "Mã giao dịch đã được xác nhận với nội dung khác, không thể thay đổi (NFR-PAY-01)!"
                    }, 409)
                bien_lai_cu = cursor.execute(_RECEIPT_SQL + " WHERE pt.ma_phieu = ?", (cu[0]["ma_phieu"],)).fetchone()
                cursor.execute("ROLLBACK;")
                conn.close()
                return send_json(handler, {
                    "success": True,
                    "idempotent": True,
                    "message": f"Giao dịch đã được ghi nhận trước đó, biên lai {cu[0]['ma_phieu']}.",
                    "receipt": dict_from_row(bien_lai_cu)
                })

        if ma_tk_thu is not None and not cursor.execute(
                "SELECT 1 FROM NGUOI_DUNG WHERE ma_tk = ?", (ma_tk_thu,)).fetchone():
            ma_tk_thu = None

        ct = cursor.execute("""
            SELECT ct.*, hk.so_can_ho, hk.dien_tich, kt.ten_khoan_thu, dt.ten_dot, dt.thang_nam
            FROM CHI_TIET_THU ct
            JOIN HO_KHAU hk ON ct.ma_ho = hk.ma_ho
            JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
            JOIN DOT_THU dt ON ct.ma_dot = dt.ma_dot
            WHERE ct.ma_ct = ?
        """, (ma_ct,)).fetchone()

        if not ct:
            cursor.execute("ROLLBACK;")
            conn.close()
            return send_json(handler, {"success": False, "message": "Không tìm thấy khoản phải thu!"}, 404)

        if ct["trang_thai"] == "DA_NOP_DU":
            cursor.execute("ROLLBACK;")
            conn.close()
            return send_json(handler, {
                "success": False,
                "error_code": "ERR_ALREADY_PAID",
                "message": "Khoản thu này đã được thanh toán đủ (DA_NOP_DU), không thể thu trùng (BR-10)!"
            }, 409)

        phai_nop = int(ct["so_tien_phai_nop"])
        da_nop = int(ct["so_tien_da_nop"])
        con_no = phai_nop - da_nop

        if so_tien_nop > con_no:
            cursor.execute("ROLLBACK;")
            conn.close()
            return send_json(handler, {
                "success": False,
                "error_code": "ERR_OVERPAYMENT",
                "message": f"Số tiền thu ({so_tien_nop:,} đ) vượt quá số tiền còn nợ ({con_no:,} đ) (BR-10)!"
            }, 400)

        da_nop_moi = da_nop + so_tien_nop
        trang_thai_moi = "DA_NOP_DU" if da_nop_moi >= phai_nop else "NOP_THIEU"

        # Cập nhật nguyên tử có kiểm tra điều kiện chống Race Condition
        cursor.execute("""
            UPDATE CHI_TIET_THU
            SET so_tien_da_nop = so_tien_da_nop + ?, trang_thai = ?
            WHERE ma_ct = ? AND (so_tien_da_nop + ?) <= so_tien_phai_nop
        """, (so_tien_nop, trang_thai_moi, ma_ct, so_tien_nop))

        if cursor.rowcount == 0:
            cursor.execute("ROLLBACK;")
            conn.close()
            return send_json(handler, {
                "success": False,
                "error_code": "ERR_CONCURRENT_OVERPAYMENT",
                "message": "Giao dịch đồng thời làm vượt quá số dư nợ! Vui lòng tải lại công nợ."
            }, 409)

        count_pt = cursor.execute("SELECT COUNT(*) as cnt FROM PHIEU_THU").fetchone()["cnt"] + 1
        today_ymd = datetime.now().strftime("%Y%m%d")
        ma_phieu = f"PT-{today_ymd}-{count_pt:04d}"
        # Đảm bảo mã phiếu thu duy nhất (kể cả khi đã có bản ghi bị xóa hoặc mã trùng ngày)
        while cursor.execute("SELECT 1 FROM PHIEU_THU WHERE ma_phieu = ?", (ma_phieu,)).fetchone():
            count_pt += 1
            ma_phieu = f"PT-{today_ymd}-{count_pt:04d}"
        if not ma_giao_dich:
            ma_giao_dich = f"GD-{today_ymd}-{count_pt:04d}"
        final_payer = nguoi_nop or f"Cư dân căn {ct['so_can_ho']}"

        cursor.execute("""
            INSERT INTO PHIEU_THU (ma_phieu, ma_giao_dich, ma_ct, so_tien, nguoi_nop, phuong_thuc, ma_tk_thu, ghi_chu)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (ma_phieu, ma_giao_dich, ma_ct, so_tien_nop, final_payer, phuong_thuc, ma_tk_thu, ghi_chu))

        receipt = cursor.execute(_RECEIPT_SQL + " WHERE pt.ma_phieu = ?", (ma_phieu,)).fetchone()

        cursor.execute("COMMIT;")
        conn.close()

        send_json(handler, {
            "success": True,
            "message": f"Đã thu {so_tien_nop:,} VNĐ và phát hành biên lai {ma_phieu}!",
            "receipt": dict_from_row(receipt)
        })
    except Exception as e:
        try:
            cursor.execute("ROLLBACK;")
        except Exception:
            pass
        conn.close()
        send_json(handler, {"success": False, "message": f"Lỗi khi lập phiếu thu: {str(e)}"}, 500)


def get_receipts(handler):
    """GET /api/receipts - Lấy lịch sử các phiếu thu / biên lai đã phát hành."""
    if not _deny_unless(handler, ROLES_THU_TIEN):
        return
    conn = get_db()
    rows = conn.execute("""
        SELECT pt.*, ct.so_tien_phai_nop, ct.so_tien_da_nop,
               (ct.so_tien_phai_nop - ct.so_tien_da_nop) as con_no,
               hk.so_can_ho, hk.dien_tich, kt.ten_khoan_thu, dt.ten_dot, dt.thang_nam,
               nd.ho_ten as ten_thu_ngan
        FROM PHIEU_THU pt
        JOIN CHI_TIET_THU ct ON pt.ma_ct = ct.ma_ct
        JOIN HO_KHAU hk ON ct.ma_ho = hk.ma_ho
        JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
        JOIN DOT_THU dt ON ct.ma_dot = dt.ma_dot
        LEFT JOIN NGUOI_DUNG nd ON pt.ma_tk_thu = nd.ma_tk
        ORDER BY pt.ma_pt DESC
    """).fetchall()
    conn.close()
    send_json(handler, {"success": True, "data": rows_to_list(rows)})


# ====================================================================
# UC10: THỐNG KÊ BÁO CÁO & BIỂU ĐỒ TÀI CHÍNH (BR-11)
# ====================================================================
def get_statistics(handler):
    """GET /api/statistics - Tổng hợp chỉ số KPI, biểu đồ theo khoản thu & Top hộ nợ đọng."""
    if not _deny_unless(handler, ROLES_BAO_CAO):
        return
    conn = get_db()
    total_apartments = conn.execute("SELECT COUNT(*) as c FROM HO_KHAU").fetchone()["c"]
    occupied_apartments = conn.execute("SELECT COUNT(*) as c FROM HO_KHAU WHERE trang_thai != 'TRONG'").fetchone()["c"]
    total_residents = conn.execute("SELECT COUNT(*) as c FROM NHAN_KHAU WHERE trang_thai != 'DA_CHUYEN_DI'").fetchone()["c"]
    total_vehicles = conn.execute("SELECT COUNT(*) as c FROM PHUONG_TIEN WHERE trang_thai = 'DANG_GUI'").fetchone()["c"]

    fin = conn.execute("""
        SELECT COALESCE(SUM(so_tien_phai_nop), 0) as tong_phai_thu,
               COALESCE(SUM(so_tien_da_nop), 0) as tong_da_thu
        FROM CHI_TIET_THU
    """).fetchone()

    tong_phai_thu = int(fin["tong_phai_thu"])
    tong_da_thu = int(fin["tong_da_thu"])
    tong_con_no = tong_phai_thu - tong_da_thu
    ty_le_thu = round((tong_da_thu / tong_phai_thu * 100), 1) if tong_phai_thu > 0 else 0.0

    by_fee = conn.execute("""
        SELECT kt.ten_khoan_thu, kt.loai,
               COALESCE(SUM(ct.so_tien_phai_nop), 0) as phai_thu,
               COALESCE(SUM(ct.so_tien_da_nop), 0) as da_thu
        FROM KHOAN_THU kt
        LEFT JOIN CHI_TIET_THU ct ON kt.ma_kt = ct.ma_kt
        GROUP BY kt.ma_kt
        ORDER BY kt.ma_kt ASC
    """).fetchall()

    top_debtors = conn.execute("""
        SELECT hk.so_can_ho, nk.ho_ten as ten_chu_ho, nk.so_dien_thoai,
               SUM(ct.so_tien_phai_nop - ct.so_tien_da_nop) as tong_no
        FROM CHI_TIET_THU ct
        JOIN HO_KHAU hk ON ct.ma_ho = hk.ma_ho
        LEFT JOIN NHAN_KHAU nk ON hk.ma_chu_ho = nk.ma_nk
        WHERE ct.trang_thai != 'DA_NOP_DU'
        GROUP BY hk.ma_ho
        HAVING tong_no > 0
        ORDER BY tong_no DESC
        LIMIT 10
    """).fetchall()
    conn.close()

    send_json(handler, {
        "success": True,
        "data": {
            "overview": {
                "total_apartments": total_apartments,
                "occupied_apartments": occupied_apartments,
                "total_residents": total_residents,
                "total_vehicles": total_vehicles,
                "tong_phai_thu": tong_phai_thu,
                "tong_da_thu": tong_da_thu,
                "tong_con_no": tong_con_no,
                "ty_le_thu": ty_le_thu
            },
            "by_fee": rows_to_list(by_fee),
            "top_debtors": rows_to_list(top_debtors)
        }
    })
