# -*- coding: utf-8 -*-
"""
Handler: Kế Toán & Thu Ngân (KE_TOAN)
- UC07: Lập đợt thu phí định kỳ tự động, tính theo diện tích & xe, xử lý CR-003 theo ngày
- UC08: Nhập hóa đơn tiền điện, tiền nước thu hộ
- UC09: Ghi nhận nộp tiền, quản lý công nợ & xuất biên lai in Laser
- UC10: Báo cáo Thống kê tài chính, biểu đồ doanh thu và danh sách nợ đọng

Quy ước chung:
- Mọi API đều kiểm tra vai trò người gọi (NFR-SEC-01, BR-02) trước khi xử lý.
- Tiền tệ tính bằng số nguyên VNĐ; phép tính phí dùng decimal.Decimal (RULE-01).
- Các thao tác ghi nhiều bước chạy trong 1 transaction `BEGIN IMMEDIATE` để chống
  tranh chấp khi nhiều yêu cầu đến đồng thời (BR-10, NFR-PAY-01).
"""
import re
import sqlite3
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

from backend.database import get_db
from backend.helpers import send_json, get_caller_role

# Vai trò được phép theo SRS
ROLES_KE_TOAN = ('KE_TOAN',)                      # UC08, UC09
ROLES_KE_TOAN_BQT = ('KE_TOAN', 'BAN_QUAN_TRI')   # UC07, UC10

PERIOD_RE = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')
PAYMENT_METHODS = ('TIEN_MAT', 'CHUYEN_KHOAN')
DAYS_IN_FINANCE_MONTH = 30  # Quy ước tháng tài chính 30 ngày (CR-003)


# ====================================================================
# TIỆN ÍCH DÙNG CHUNG
# ====================================================================
def _require_role(handler, allowed, body=None):
    """Chặn HTTP 403 nếu vai trò người gọi không nằm trong danh sách cho phép"""
    role = get_caller_role(handler, body)
    if role not in allowed:
        send_json(handler, {
            "success": False,
            "error_code": "ERR_FORBIDDEN",
            "message": "Bạn không có quyền thực hiện chức năng này!"
        }, 403)
        return False
    return True


def _to_decimal(value):
    """Chuyển giá trị bất kỳ sang Decimal hữu hạn, trả None nếu không hợp lệ"""
    try:
        d = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        return None
    return d if d.is_finite() else None


def _to_vnd(value):
    """Làm tròn nửa lên về số nguyên VNĐ, trả None nếu không hợp lệ"""
    d = _to_decimal(value)
    if d is None:
        return None
    return int(d.quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def _round_100(amount):
    """RULE-01: làm tròn (nửa lên) đến 100 VNĐ bằng số học thập phân"""
    return int((amount / Decimal(100)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)) * 100


def _to_int(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def _valid_date(text):
    try:
        datetime.strptime(text, "%Y-%m-%d")
        return True
    except (ValueError, TypeError):
        return False


def _status_for(da_nop, phai_nop):
    """BR-10: Trạng thái công nợ theo số đã nộp / số phải nộp"""
    if da_nop >= phai_nop:
        return 'DA_NOP_DU'
    if da_nop > 0:
        return 'NOP_THIEU'
    return 'CHUA_NOP'


# ====================================================================
# UC07: LẬP ĐỢT THU PHÍ ĐỊNH KỲ TỰ ĐỘNG & CR-003
# ====================================================================
def get_periods(handler):
    """Lấy danh sách các đợt thu phí (GET /api/periods)"""
    if not _require_role(handler, ROLES_KE_TOAN_BQT):
        return
    conn = get_db()
    cursor = conn.cursor()
    query = """
    SELECT d.*,
           COUNT(DISTINCT c.ma_ho) AS tong_so_ho,
           IFNULL(SUM(c.so_tien_phai_nop), 0) AS tong_phai_thu,
           IFNULL(SUM(c.so_tien_da_nop), 0) AS tong_da_thu
    FROM DOT_THU d
    LEFT JOIN CHI_TIET_THU c ON d.ma_dot = c.ma_dot
    GROUP BY d.ma_dot
    ORDER BY d.thang_nam DESC
    """
    rows = cursor.execute(query).fetchall()
    periods = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": periods})


def get_period_details(handler, ma_dot, query_params):
    """Lấy chi tiết tiền phải thu của từng căn hộ trong 1 đợt (GET /api/periods/<id>/details)"""
    if not _require_role(handler, ROLES_KE_TOAN_BQT):
        return
    so_can_ho = (query_params.get('so_can_ho', [None])[0] or '').strip()

    conn = get_db()
    cursor = conn.cursor()

    sql = """
    SELECT c.*, h.so_can_ho, h.dien_tich, nk.ho_ten AS ten_chu_ho, kt.ten_khoan_thu, kt.loai, kt.don_gia,
           (c.so_tien_phai_nop - c.so_tien_da_nop) AS con_no
    FROM CHI_TIET_THU c
    JOIN HO_KHAU h ON c.ma_ho = h.ma_ho
    LEFT JOIN NHAN_KHAU nk ON h.ma_chu_ho = nk.ma_nk
    JOIN KHOAN_THU kt ON c.ma_kt = kt.ma_kt
    WHERE c.ma_dot = ?
    """
    params = [ma_dot]
    if so_can_ho:
        # So khớp chính xác số căn hộ (không phân biệt hoa/thường), tránh A12 khớp cả A120, A1205
        sql += " AND UPPER(h.so_can_ho) = UPPER(?)"
        params.append(so_can_ho)

    sql += " ORDER BY h.so_can_ho ASC, kt.ma_kt ASC"

    rows = cursor.execute(sql, params).fetchall()
    details = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": details})


def _cr003_ratio(ngay_chuyen_den_str, year, month):
    """
    BR-08 / RULE-02: Tính số ngày tính phí và ghi chú theo quy ước tháng tài chính 30 ngày.
    Trả về (số_ngày, ghi_chú). Chuyển đến trước kỳ thu hoặc ngày 01 => trọn tháng.
    """
    if not ngay_chuyen_den_str:
        return DAYS_IN_FINANCE_MONTH, ""
    try:
        move_date = datetime.strptime(ngay_chuyen_den_str, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return DAYS_IN_FINANCE_MONTH, ""
    if move_date.year == year and move_date.month == month and move_date.day > 1:
        d = move_date.day
        actual_days = min(DAYS_IN_FINANCE_MONTH, max(1, DAYS_IN_FINANCE_MONTH - d + 1))
        return actual_days, f" (Áp dụng CR-003: Ở {actual_days}/{DAYS_IN_FINANCE_MONTH} ngày)"
    return DAYS_IN_FINANCE_MONTH, ""


def create_period(handler, body):
    """
    Tự động lập đợt thu phí tháng mới (POST /api/periods)
    - Tự động tính phí m2 theo diện tích, phí xe theo số lượng xe đã đăng ký
    - Áp dụng Change Request CR-003: nếu căn hộ chuyển đến giữa tháng, tính theo tỷ lệ số ngày thực tế
    - Toàn bộ thao tác nằm trong 1 transaction: lỗi giữa chừng sẽ ROLLBACK, không để đợt thu dở dang
    """
    if not _require_role(handler, ROLES_KE_TOAN_BQT, body):
        return

    ten_dot = (body.get('ten_dot') or '').strip()
    thang_nam = (body.get('thang_nam') or '').strip()  # Định dạng 'YYYY-MM'

    if not ten_dot or not thang_nam:
        send_json(handler, {"success": False, "message": "Vui lòng nhập tên đợt thu và kỳ tháng/năm!"}, 400)
        return
    if not PERIOD_RE.match(thang_nam):
        send_json(handler, {"success": False, "message": "Kỳ thu phải có định dạng YYYY-MM (ví dụ 2026-11)!"}, 400)
        return

    ngay_bat_dau = (body.get('ngay_bat_dau') or f"{thang_nam}-01").strip()
    han_nop = (body.get('han_nop') or f"{thang_nam}-25").strip()
    if not _valid_date(ngay_bat_dau) or not _valid_date(han_nop):
        send_json(handler, {"success": False, "message": "Ngày bắt đầu / hạn nộp phải có định dạng YYYY-MM-DD!"}, 400)
        return
    if han_nop < ngay_bat_dau:
        send_json(handler, {"success": False, "message": "Hạn nộp không được trước ngày bắt đầu!"}, 400)
        return

    raw_fees = body.get('fees') or []
    try:
        selected_fee_ids = [int(x) for x in raw_fees]
    except (ValueError, TypeError):
        send_json(handler, {"success": False, "message": "Danh sách khoản thu không hợp lệ!"}, 400)
        return

    year, month = map(int, thang_nam.split('-'))

    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()

        # Kiểm tra xem kỳ thu đã tồn tại chưa
        existing = cursor.execute("SELECT ma_dot FROM DOT_THU WHERE thang_nam = ?", (thang_nam,)).fetchone()
        if existing:
            conn.rollback()
            send_json(handler, {
                "success": False,
                "message": f"Đợt thu cho kỳ {thang_nam} đã tồn tại! Vui lòng chọn kỳ khác."
            }, 409)
            return

        cursor.execute("""
        INSERT INTO DOT_THU (ten_dot, thang_nam, ngay_bat_dau, han_nop, trang_thai)
        VALUES (?, ?, ?, ?, 'DANG_THU')
        """, (ten_dot, thang_nam, ngay_bat_dau, han_nop))
        ma_dot = cursor.lastrowid

        # Lấy danh sách khoản thu áp dụng
        if selected_fee_ids:
            placeholders = ','.join('?' for _ in selected_fee_ids)
            fees = cursor.execute(f"SELECT * FROM KHOAN_THU WHERE ma_kt IN ({placeholders})", selected_fee_ids).fetchall()
        else:
            fees = cursor.execute("SELECT * FROM KHOAN_THU WHERE kich_hoat = 1").fetchall()

        # Các căn hộ đang sử dụng (khác 'TRONG')
        apartments = cursor.execute("SELECT * FROM HO_KHAU WHERE trang_thai != 'TRONG'").fetchall()

        # Đếm xe theo từng hộ chỉ bằng 1 truy vấn
        vehicle_count = {}
        for r in cursor.execute("SELECT ma_ho, loai_xe, COUNT(*) AS c FROM PHUONG_TIEN GROUP BY ma_ho, loai_xe").fetchall():
            vehicle_count[(r['ma_ho'], r['loai_xe'])] = r['c']

        records = []
        for apt in apartments:
            ma_ho = apt['ma_ho']
            dien_tich = Decimal(str(apt['dien_tich']))
            so_ngay, ratio_note = _cr003_ratio(apt['ngay_chuyen_den'], year, month)

            so_xe = {
                'THEO_XE_MAY': vehicle_count.get((ma_ho, 'XE_MAY'), 0),
                'THEO_O_TO': vehicle_count.get((ma_ho, 'O_TO'), 0),
                'THEO_XE_DAP_DIEN': vehicle_count.get((ma_ho, 'XE_DAP_DIEN'), 0),
            }

            for f in fees:
                cach_tinh = f['cach_tinh']
                don_gia = Decimal(str(f['don_gia']))
                so_tien = 0

                if cach_tinh == 'THEO_DIEN_TICH':
                    # RULE-01: Diện tích × Đơn giá × (số ngày / 30), làm tròn nửa lên đến 100 VNĐ
                    so_tien = _round_100(dien_tich * don_gia * Decimal(so_ngay) / Decimal(DAYS_IN_FINANCE_MONTH))
                elif cach_tinh in so_xe:
                    so_tien = int(don_gia * so_xe[cach_tinh])
                elif cach_tinh == 'THEO_HO':
                    so_tien = int(don_gia)
                # NHAP_TAY: tiền điện nước thu hộ nhập sau ở UC08 => 0

                # Lưu chi tiết thu nếu phát sinh tiền hoặc là khoản bắt buộc/thu hộ
                if so_tien > 0 or f['loai'] in ('BAT_BUOC', 'THU_HO'):
                    ghi_chu_ct = f"{f['ten_khoan_thu']}{ratio_note}" if (ratio_note and cach_tinh == 'THEO_DIEN_TICH') else None
                    records.append((ma_dot, ma_ho, f['ma_kt'], so_tien, ghi_chu_ct))

        cursor.executemany("""
        INSERT INTO CHI_TIET_THU (ma_dot, ma_ho, ma_kt, so_tien_phai_nop, so_tien_da_nop, trang_thai, ghi_chu)
        VALUES (?, ?, ?, ?, 0, 'CHUA_NOP', ?)
        """, records)

        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        send_json(handler, {"success": False, "message": f"Đợt thu cho kỳ {thang_nam} đã tồn tại!"}, 409)
        return
    except Exception as e:
        conn.rollback()
        send_json(handler, {"success": False, "message": f"Lỗi lập đợt thu, đã hoàn tác toàn bộ: {e}"}, 500)
        return
    finally:
        conn.close()

    send_json(handler, {
        "success": True,
        "message": f"Khởi tạo thành công đợt thu '{ten_dot}' với {len(records)} khoản thu tự động!",
        "ma_dot": ma_dot
    })


# ====================================================================
# UC08: NHẬP TIỀN ĐIỆN, NƯỚC THU HỘ
# ====================================================================
def update_utility_bills(handler, body):
    """Nhập số tiền điện, nước thực tế theo hóa đơn (POST, PUT /api/utility-bills)"""
    if not _require_role(handler, ROLES_KE_TOAN, body):
        return

    ma_dot = _to_int(body.get('ma_dot'))
    ma_ho = _to_int(body.get('ma_ho'))
    ma_kt = _to_int(body.get('ma_kt'))
    ghi_chu = body.get('ghi_chu')  # None => giữ nguyên ghi chú cũ

    if not ma_dot or not ma_ho or not ma_kt:
        send_json(handler, {"success": False, "message": "Thiếu thông tin đợt thu, căn hộ hoặc loại tiền thu hộ!"}, 400)
        return

    so_tien_int = _to_vnd(body.get('so_tien', 0))
    if so_tien_int is None:
        send_json(handler, {"success": False, "message": "Số tiền hóa đơn không hợp lệ!"}, 400)
        return
    if so_tien_int < 0:
        send_json(handler, {"success": False, "message": "Số tiền hóa đơn không được âm!"}, 400)
        return

    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()

        dot = cursor.execute("SELECT trang_thai FROM DOT_THU WHERE ma_dot = ?", (ma_dot,)).fetchone()
        if not dot:
            conn.rollback()
            send_json(handler, {"success": False, "message": "Đợt thu không tồn tại!"}, 404)
            return
        if dot['trang_thai'] == 'DA_KHOA':
            conn.rollback()
            send_json(handler, {"success": False, "message": "Đợt thu đã khóa ('DA_KHOA'), không thể cập nhật hóa đơn!"}, 400)
            return

        khoan = cursor.execute("SELECT loai FROM KHOAN_THU WHERE ma_kt = ?", (ma_kt,)).fetchone()
        if not khoan:
            conn.rollback()
            send_json(handler, {"success": False, "message": "Khoản thu không tồn tại!"}, 404)
            return
        if khoan['loai'] != 'THU_HO':
            conn.rollback()
            send_json(handler, {"success": False, "message": "Chỉ được nhập hóa đơn cho khoản thu hộ (điện, nước)!"}, 400)
            return

        if not cursor.execute("SELECT 1 FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone():
            conn.rollback()
            send_json(handler, {"success": False, "message": "Căn hộ không tồn tại!"}, 404)
            return

        existing = cursor.execute("""
        SELECT ma_ct, so_tien_da_nop FROM CHI_TIET_THU WHERE ma_dot = ? AND ma_ho = ? AND ma_kt = ?
        """, (ma_dot, ma_ho, ma_kt)).fetchone()

        if existing:
            da_nop = existing['so_tien_da_nop']
            # BR-09: Bất biến công nợ: so_tien_phai_nop_moi >= so_tien_da_nop
            if so_tien_int < da_nop:
                conn.rollback()
                send_json(handler, {
                    "success": False,
                    "error_code": "ERR_UTILITY_LESS_THAN_PAID",
                    "message": f"Số tiền mới ({so_tien_int:,} đ) không được nhỏ hơn số tiền hộ dân đã thanh toán ({int(da_nop):,} đ)!"
                }, 409)
                return

            cursor.execute("""
            UPDATE CHI_TIET_THU
            SET so_tien_phai_nop = ?, trang_thai = ?, ghi_chu = COALESCE(?, ghi_chu)
            WHERE ma_ct = ?
            """, (so_tien_int, _status_for(da_nop, so_tien_int), ghi_chu, existing['ma_ct']))
        else:
            cursor.execute("""
            INSERT INTO CHI_TIET_THU (ma_dot, ma_ho, ma_kt, so_tien_phai_nop, so_tien_da_nop, trang_thai, ghi_chu)
            VALUES (?, ?, ?, ?, 0, ?, ?)
            """, (ma_dot, ma_ho, ma_kt, so_tien_int, _status_for(0, so_tien_int), ghi_chu))

        conn.commit()
    except Exception as e:
        conn.rollback()
        send_json(handler, {"success": False, "message": f"Lỗi cập nhật hóa đơn: {e}"}, 500)
        return
    finally:
        conn.close()

    send_json(handler, {"success": True, "message": "Đã cập nhật số tiền điện/nước thu hộ thành công!"})


# ====================================================================
# UC09: THU TIỀN, TRA CỨU CÔNG NỢ & XUẤT BIÊN LAI IN LASER
# ====================================================================
def get_household_debt(handler, query_params):
    """Tra cứu toàn bộ công nợ và lịch sử phiếu thu của 1 căn hộ (GET /api/household-debt)"""
    if not _require_role(handler, ROLES_KE_TOAN):
        return
    ma_dot = query_params.get('ma_dot', [None])[0]
    so_can_ho = (query_params.get('so_can_ho', [None])[0] or '').strip()

    if not so_can_ho:
        send_json(handler, {"success": False, "message": "Vui lòng truyền số căn hộ"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()

    ho = cursor.execute("""
    SELECT h.*, nk.ho_ten as ten_chu_ho, nk.so_dien_thoai
    FROM HO_KHAU h
    LEFT JOIN NHAN_KHAU nk ON h.ma_chu_ho = nk.ma_nk
    WHERE UPPER(h.so_can_ho) = UPPER(?)
    """, (so_can_ho,)).fetchone()

    if not ho:
        conn.close()
        send_json(handler, {"success": False, "message": f"Không tìm thấy căn hộ {so_can_ho}"}, 404)
        return

    ho_dict = dict(ho)

    sql_debts = """
    SELECT c.*, kt.ten_khoan_thu, kt.loai, d.ten_dot, d.thang_nam,
           (c.so_tien_phai_nop - c.so_tien_da_nop) AS con_no
    FROM CHI_TIET_THU c
    JOIN KHOAN_THU kt ON c.ma_kt = kt.ma_kt
    JOIN DOT_THU d ON c.ma_dot = d.ma_dot
    WHERE c.ma_ho = ? AND (c.so_tien_phai_nop - c.so_tien_da_nop) > 0
    """
    params_debts = [ho_dict['ma_ho']]
    if ma_dot:
        sql_debts += " AND c.ma_dot = ?"
        params_debts.append(ma_dot)

    sql_debts += " ORDER BY c.ma_dot DESC, kt.ma_kt ASC"
    debts = [dict(r) for r in cursor.execute(sql_debts, params_debts).fetchall()]

    # Lịch sử phiếu thu gần nhất của căn hộ (bước 1 của UC09)
    receipts = [dict(r) for r in cursor.execute("""
    SELECT pt.ma_phieu, pt.so_tien, pt.ngay_nop, pt.nguoi_nop, pt.phuong_thuc,
           kt.ten_khoan_thu, d.thang_nam
    FROM PHIEU_THU pt
    JOIN CHI_TIET_THU ct ON pt.ma_ct = ct.ma_ct
    JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
    JOIN DOT_THU d ON ct.ma_dot = d.ma_dot
    WHERE ct.ma_ho = ?
    ORDER BY pt.ngay_nop DESC, pt.ma_phieu DESC
    LIMIT 50
    """, (ho_dict['ma_ho'],)).fetchall()]

    conn.close()
    send_json(handler, {"success": True, "household": ho_dict, "debts": debts, "receipts": receipts})


_RECEIPT_SELECT = """
SELECT pt.*, h.so_can_ho, h.dien_tich, kt.ten_khoan_thu, d.ten_dot, d.thang_nam,
       nd.ho_ten AS ten_thu_ngan,
       ct.so_tien_phai_nop, ct.so_tien_da_nop,
       (ct.so_tien_phai_nop - ct.so_tien_da_nop) AS con_no
FROM PHIEU_THU pt
JOIN CHI_TIET_THU ct ON pt.ma_ct = ct.ma_ct
JOIN HO_KHAU h ON ct.ma_ho = h.ma_ho
JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
JOIN DOT_THU d ON ct.ma_dot = d.ma_dot
LEFT JOIN NGUOI_DUNG nd ON pt.ma_tk_thu = nd.ma_tk
"""


def _next_receipt_code(cursor):
    """Sinh mã phiếu thu duy nhất PT-{YYYYMMDD}-{XXXX} (gọi trong transaction đã khóa ghi)"""
    today_str = datetime.now().strftime("%Y%m%d")
    prefix = f"PT-{today_str}-"
    row = cursor.execute(
        "SELECT COUNT(*) AS c FROM PHIEU_THU WHERE ma_phieu LIKE ?", (prefix + '%',)
    ).fetchone()
    seq = row['c'] + 1
    ma_phieu = f"{prefix}{seq:04d}"
    while cursor.execute("SELECT 1 FROM PHIEU_THU WHERE ma_phieu = ?", (ma_phieu,)).fetchone():
        seq += 1
        ma_phieu = f"{prefix}{seq:04d}"
    return ma_phieu


def collect_fee(handler, body):
    """
    Ghi nhận nộp phí, trừ công nợ và sinh mã phiếu thu in laser (POST /api/collect-fee)
    - Chạy trong 1 transaction nguyên tử, chống thu vượt nợ / gạch nợ kép kể cả khi gọi đồng thời
    - Nếu truyền `ma_giao_dich`: gửi lặp cùng (ma_giao_dich, ma_ct, so_tien) => trả lại biên lai cũ (idempotent),
      dùng lại ma_giao_dich cho khoản khác / số tiền khác => 409 ERR_TX_IMMUTABLE
    """
    if not _require_role(handler, ROLES_KE_TOAN, body):
        return

    ma_ct = _to_int(body.get('ma_ct'))
    so_tien_nop_int = _to_vnd(body.get('so_tien', 0))
    if so_tien_nop_int is None:
        send_json(handler, {"success": False, "message": "Số tiền nộp không hợp lệ!"}, 400)
        return
    nguoi_nop = (body.get('nguoi_nop') or '').strip()
    phuong_thuc = body.get('phuong_thuc') or 'TIEN_MAT'
    ghi_chu = body.get('ghi_chu', '')
    ma_giao_dich = (body.get('ma_giao_dich') or '').strip() or None

    if not ma_ct or so_tien_nop_int <= 0 or not nguoi_nop:
        send_json(handler, {"success": False, "message": "Vui lòng nhập đầy đủ khoản thu, người nộp và số tiền > 0!"}, 400)
        return
    if phuong_thuc not in PAYMENT_METHODS:
        send_json(handler, {"success": False, "message": "Hình thức thanh toán phải là TIEN_MAT hoặc CHUYEN_KHOAN!"}, 400)
        return
    if ma_giao_dich and len(ma_giao_dich) > 64:
        send_json(handler, {"success": False, "message": "Mã giao dịch quá dài (tối đa 64 ký tự)!"}, 400)
        return

    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()

        # Idempotent / bất biến theo mã giao dịch (NFR-PAY-01)
        if ma_giao_dich:
            old = cursor.execute("SELECT ma_phieu, ma_ct, so_tien FROM PHIEU_THU WHERE ma_giao_dich = ?",
                                 (ma_giao_dich,)).fetchall()
            if old:
                same = len(old) == 1 and old[0]['ma_ct'] == ma_ct and old[0]['so_tien'] == so_tien_nop_int
                if not same:
                    conn.rollback()
                    send_json(handler, {
                        "success": False,
                        "error_code": "ERR_TX_IMMUTABLE",
                        "message": "Mã giao dịch đã được xác nhận với nội dung khác, không thể thay đổi!"
                    }, 409)
                    return
                receipt = cursor.execute(_RECEIPT_SELECT + " WHERE pt.ma_phieu = ?", (old[0]['ma_phieu'],)).fetchone()
                conn.rollback()
                send_json(handler, {
                    "success": True,
                    "idempotent": True,
                    "message": f"Giao dịch đã được ghi nhận trước đó. Mã phiếu thu: {old[0]['ma_phieu']}",
                    "receipt": dict(receipt)
                })
                return

        ct = cursor.execute("SELECT * FROM CHI_TIET_THU WHERE ma_ct = ?", (ma_ct,)).fetchone()
        if not ct:
            conn.rollback()
            send_json(handler, {"success": False, "message": "Không tìm thấy khoản thu tương ứng!"}, 404)
            return

        phai_nop = ct['so_tien_phai_nop']
        con_no = phai_nop - ct['so_tien_da_nop']

        # BR-10 / RULE-04: Chặn nếu khoản thu đã được thanh toán đủ
        if ct['trang_thai'] == 'DA_NOP_DU' or con_no <= 0:
            conn.rollback()
            send_json(handler, {
                "success": False,
                "error_code": "ERR_ALREADY_PAID",
                "message": "Khoản thu này đã được nộp đủ trước đó!"
            }, 409)
            return

        # Chặn thu vượt nợ
        if so_tien_nop_int > con_no:
            conn.rollback()
            send_json(handler, {
                "success": False,
                "error_code": "ERR_EXCEED_DEBT",
                "message": f"Số tiền nộp ({so_tien_nop_int:,} đ) vượt quá số tiền còn nợ ({int(con_no):,} đ)!"
            }, 400)
            return

        # Cộng dồn có điều kiện: chỉ thành công khi tổng đã nộp vẫn <= phải nộp
        cursor.execute("""
        UPDATE CHI_TIET_THU
        SET so_tien_da_nop = so_tien_da_nop + ?,
            trang_thai = CASE WHEN so_tien_da_nop + ? >= so_tien_phai_nop THEN 'DA_NOP_DU' ELSE 'NOP_THIEU' END
        WHERE ma_ct = ? AND so_tien_da_nop + ? <= so_tien_phai_nop
        """, (so_tien_nop_int, so_tien_nop_int, ma_ct, so_tien_nop_int))
        if cursor.rowcount != 1:
            conn.rollback()
            send_json(handler, {
                "success": False,
                "error_code": "ERR_CONCURRENT_PAYMENT",
                "message": "Công nợ vừa được cập nhật bởi giao dịch khác. Vui lòng tra cứu lại!"
            }, 409)
            return

        # Cán bộ thu: chỉ ghi nhận nếu tài khoản tồn tại
        ma_tk_thu = _to_int(body.get('ma_tk_thu'))
        if ma_tk_thu is not None and not cursor.execute(
                "SELECT 1 FROM NGUOI_DUNG WHERE ma_tk = ?", (ma_tk_thu,)).fetchone():
            ma_tk_thu = None

        ma_phieu = _next_receipt_code(cursor)
        cursor.execute("""
        INSERT INTO PHIEU_THU (ma_phieu, ma_ct, ma_giao_dich, so_tien, nguoi_nop, phuong_thuc, ma_tk_thu, ghi_chu)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (ma_phieu, ma_ct, ma_giao_dich, so_tien_nop_int, nguoi_nop, phuong_thuc, ma_tk_thu, ghi_chu))

        receipt_detail = cursor.execute(_RECEIPT_SELECT + " WHERE pt.ma_phieu = ?", (ma_phieu,)).fetchone()
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_TX_IMMUTABLE",
            "message": "Mã giao dịch đã tồn tại cho khoản thu này!"
        }, 409)
        return
    except Exception as e:
        conn.rollback()
        send_json(handler, {"success": False, "message": f"Lỗi ghi nhận nộp tiền, đã hoàn tác: {e}"}, 500)
        return
    finally:
        conn.close()

    send_json(handler, {
        "success": True,
        "message": f"Đã ghi nhận nộp tiền thành công! Mã phiếu thu: {ma_phieu}",
        "receipt": dict(receipt_detail)
    })


def get_receipts(handler, query_params=None):
    """
    Lấy lịch sử phiếu thu phục vụ in ấn biên lai (GET /api/receipts)
    Tham số tùy chọn: so_can_ho, limit (mặc định 100, tối đa 500), offset
    """
    if not _require_role(handler, ROLES_KE_TOAN):
        return
    query_params = query_params or {}
    so_can_ho = (query_params.get('so_can_ho', [None])[0] or '').strip()
    limit = _to_int(query_params.get('limit', [100])[0])
    offset = _to_int(query_params.get('offset', [0])[0])
    limit = 100 if limit is None or limit <= 0 else min(limit, 500)
    offset = 0 if offset is None or offset < 0 else offset

    sql = """
    SELECT pt.*, h.so_can_ho, kt.ten_khoan_thu, d.ten_dot, d.thang_nam, nd.ho_ten as ten_thu_ngan
    FROM PHIEU_THU pt
    JOIN CHI_TIET_THU ct ON pt.ma_ct = ct.ma_ct
    JOIN HO_KHAU h ON ct.ma_ho = h.ma_ho
    JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
    JOIN DOT_THU d ON ct.ma_dot = d.ma_dot
    LEFT JOIN NGUOI_DUNG nd ON pt.ma_tk_thu = nd.ma_tk
    """
    params = []
    if so_can_ho:
        sql += " WHERE UPPER(h.so_can_ho) = UPPER(?)"
        params.append(so_can_ho)
    sql += " ORDER BY pt.ngay_nop DESC, pt.ma_phieu DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    conn = get_db()
    receipts = [dict(r) for r in conn.cursor().execute(sql, params).fetchall()]
    conn.close()
    send_json(handler, {"success": True, "data": receipts, "limit": limit, "offset": offset})


# ====================================================================
# UC10: THỐNG KÊ & BÁO CÁO TÀI CHÍNH
# ====================================================================
def get_statistics(handler):
    """Báo cáo Thống kê tổng quan KPI tài chính và nợ đọng (GET /api/statistics)"""
    if not _require_role(handler, ROLES_KE_TOAN_BQT):
        return
    conn = get_db()
    cursor = conn.cursor()

    total_apartments = cursor.execute("SELECT COUNT(*) AS c FROM HO_KHAU").fetchone()['c']
    occupied_apartments = cursor.execute("SELECT COUNT(*) AS c FROM HO_KHAU WHERE trang_thai = 'DANG_O'").fetchone()['c']
    total_residents = cursor.execute("SELECT COUNT(*) AS c FROM NHAN_KHAU").fetchone()['c']
    total_vehicles = cursor.execute("SELECT COUNT(*) AS c FROM PHUONG_TIEN").fetchone()['c']

    finance = cursor.execute("""
    SELECT IFNULL(SUM(so_tien_phai_nop), 0) AS tong_phai_thu,
           IFNULL(SUM(so_tien_da_nop), 0) AS tong_da_thu
    FROM CHI_TIET_THU
    """).fetchone()

    tong_phai_thu = finance['tong_phai_thu']
    tong_da_thu = finance['tong_da_thu']
    tong_con_no = tong_phai_thu - tong_da_thu
    # BR-11: round((đã thu / phải thu) * 100, 1); an toàn khi phải thu = 0
    ty_le_thu = round((tong_da_thu / tong_phai_thu * 100), 1) if tong_phai_thu > 0 else 0

    by_fee_rows = cursor.execute("""
    SELECT kt.ten_khoan_thu, kt.loai,
           IFNULL(SUM(c.so_tien_phai_nop), 0) AS phai_thu,
           IFNULL(SUM(c.so_tien_da_nop), 0) AS da_thu
    FROM KHOAN_THU kt
    LEFT JOIN CHI_TIET_THU c ON kt.ma_kt = c.ma_kt
    GROUP BY kt.ma_kt
    ORDER BY phai_thu DESC
    """).fetchall()
    by_fee = [dict(r) for r in by_fee_rows]

    debtors_rows = cursor.execute("""
    SELECT h.so_can_ho, nk.ho_ten AS ten_chu_ho,
           SUM(c.so_tien_phai_nop - c.so_tien_da_nop) AS tong_no
    FROM CHI_TIET_THU c
    JOIN HO_KHAU h ON c.ma_ho = h.ma_ho
    LEFT JOIN NHAN_KHAU nk ON h.ma_chu_ho = nk.ma_nk
    WHERE (c.so_tien_phai_nop - c.so_tien_da_nop) > 0
    GROUP BY h.ma_ho
    ORDER BY tong_no DESC
    LIMIT 10
    """).fetchall()
    debtors = [dict(r) for r in debtors_rows]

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
            "by_fee": by_fee,
            "top_debtors": debtors
        }
    })
