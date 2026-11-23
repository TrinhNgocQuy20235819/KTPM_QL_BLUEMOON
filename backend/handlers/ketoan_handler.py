# -*- coding: utf-8 -*-
"""
Handler: Kế Toán & Thu Ngân (KE_TOAN)
- UC07: Lập đợt thu phí định kỳ tự động, tính theo diện tích & xe, xử lý CR-003 theo ngày
- UC08: Nhập hóa đơn tiền điện, tiền nước thu hộ
- UC09: Ghi nhận nộp tiền, quản lý công nợ & xuất biên lai in Laser
- UC10: Báo cáo Thống kê tài chính, biểu đồ doanh thu và danh sách nợ đọng
"""
from datetime import datetime
from backend.database import get_db
from backend.helpers import send_json

# ====================================================================
# UC07: LẬP ĐỢT THU PHÍ ĐỊNH KỲ TỰ ĐỘNG & CR-003
# ====================================================================
def get_periods(handler):
    """Lấy danh sách các đợt thu phí (GET /api/periods)"""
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
    so_can_ho = query_params.get('so_can_ho', [None])[0]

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
        sql += " AND h.so_can_ho LIKE ?"
        params.append(f"%{so_can_ho}%")
    
    sql += " ORDER BY h.so_can_ho ASC, kt.ma_kt ASC"

    rows = cursor.execute(sql, params).fetchall()
    details = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": details})

def create_period(handler, body):
    """
    Tự động lập đợt thu phí tháng mới (POST /api/periods)
    - Tự động tính phí m2 theo diện tích, phí xe theo số lượng xe đã đăng ký
    - Áp dụng Change Request CR-003: nếu căn hộ chuyển đến giữa tháng, tính theo tỷ lệ số ngày thực tế
    """
    ten_dot = body.get('ten_dot', '').strip()
    thang_nam = body.get('thang_nam', '').strip() # Định dạng 'YYYY-MM'
    ngay_bat_dau = body.get('ngay_bat_dau', f"{thang_nam}-01")
    han_nop = body.get('han_nop', f"{thang_nam}-25")
    selected_fee_ids = body.get('fees', [])

    if not ten_dot or not thang_nam:
        send_json(handler, {"success": False, "message": "Vui lòng nhập tên đợt thu và kỳ tháng/năm!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()

    # Kiểm tra xem kỳ thu đã tồn tại chưa
    existing = cursor.execute("SELECT ma_dot FROM DOT_THU WHERE thang_nam = ?", (thang_nam,)).fetchone()
    if existing:
        conn.close()
        send_json(handler, {"success": False, "message": f"Đợt thu cho kỳ {thang_nam} đã tồn tại! Vui lòng chọn kỳ khác."}, 409)
        return

    # Tạo đợt thu mới
    cursor.execute("""
    INSERT INTO DOT_THU (ten_dot, thang_nam, ngay_bat_dau, han_nop, trang_thai)
    VALUES (?, ?, ?, ?, 'DANG_THU')
    """, (ten_dot, thang_nam, ngay_bat_dau, han_nop))
    ma_dot = cursor.lastrowid

    # Lấy danh sách khoản thu áp dụng
    if selected_fee_ids and len(selected_fee_ids) > 0:
        fee_placeholders = ','.join('?' for _ in selected_fee_ids)
        fees = cursor.execute(f"SELECT * FROM KHOAN_THU WHERE ma_kt IN ({fee_placeholders})", selected_fee_ids).fetchall()
    else:
        fees = cursor.execute("SELECT * FROM KHOAN_THU WHERE kich_hoat = 1").fetchall()

    # Lấy danh sách các căn hộ đang ở hoặc cho thuê
    apartments = cursor.execute("SELECT * FROM HO_KHAU WHERE trang_thai IN ('DANG_O', 'CHO_THUE')").fetchall()

    count_records = 0
    year, month = map(int, thang_nam.split('-'))
    days_in_month = 30 # Quy chuẩn tính toán

    for apt in apartments:
        ma_ho = apt['ma_ho']
        dien_tich = apt['dien_tich']
        ngay_chuyen_den_str = apt['ngay_chuyen_den']

        # Tính hệ số số ngày ở trong tháng theo yêu cầu CR-003 (Quy ước Tháng tài chính 30 ngày)
        ratio_days = 1.0
        ratio_note = ""
        if ngay_chuyen_den_str:
            try:
                move_date = datetime.strptime(ngay_chuyen_den_str, "%Y-%m-%d").date()
                if move_date.year == year and move_date.month == month:
                    d = move_date.day
                    if d > 1:
                        # BR-08 / RULE-02: Số ngày = min(30, max(1, 30 - D + 1)), Hệ số = Số ngày / 30
                        actual_days = min(30, max(1, 30 - d + 1))
                        ratio_days = actual_days / 30.0
                        ratio_note = f" (Áp dụng CR-003: Ở {actual_days}/30 ngày)"
                    else:
                        ratio_days = 1.0
            except Exception:
                ratio_days = 1.0

        # Lấy số lượng xe của hộ
        so_xe_may = cursor.execute("SELECT COUNT(*) AS c FROM PHUONG_TIEN WHERE ma_ho = ? AND loai_xe = 'XE_MAY'", (ma_ho,)).fetchone()['c']
        so_o_to = cursor.execute("SELECT COUNT(*) AS c FROM PHUONG_TIEN WHERE ma_ho = ? AND loai_xe = 'O_TO'", (ma_ho,)).fetchone()['c']
        so_xe_dap_dien = cursor.execute("SELECT COUNT(*) AS c FROM PHUONG_TIEN WHERE ma_ho = ? AND loai_xe = 'XE_DAP_DIEN'", (ma_ho,)).fetchone()['c']

        for f in fees:
            cach_tinh = f['cach_tinh']
            don_gia = f['don_gia']
            so_tien = 0

            if cach_tinh == 'THEO_DIEN_TICH':
                # RULE-01: Làm tròn đến 100 VNĐ
                so_tien = int(round((dien_tich * don_gia * ratio_days) / 100.0) * 100)
            elif cach_tinh == 'THEO_XE_MAY':
                so_tien = int(don_gia * so_xe_may)
            elif cach_tinh == 'THEO_O_TO':
                so_tien = int(don_gia * so_o_to)
            elif cach_tinh == 'THEO_XE_DAP_DIEN':
                so_tien = int(don_gia * so_xe_dap_dien)
            elif cach_tinh == 'THEO_HO':
                so_tien = int(don_gia)
            elif cach_tinh == 'NHAP_TAY':
                # Tiền điện nước thu hộ sẽ nhập sau ở UC08
                so_tien = 0

            # Lưu chi tiết thu nếu phát sinh tiền hoặc là khoản bắt buộc/thu hộ
            if so_tien > 0 or f['loai'] in ('BAT_BUOC', 'THU_HO'):
                ghi_chu_ct = f"{f['ten_khoan_thu']}{ratio_note}" if ratio_note else None
                cursor.execute("""
                INSERT INTO CHI_TIET_THU (ma_dot, ma_ho, ma_kt, so_tien_phai_nop, so_tien_da_nop, trang_thai, ghi_chu)
                VALUES (?, ?, ?, ?, 0, 'CHUA_NOP', ?)
                """, (ma_dot, ma_ho, f['ma_kt'], so_tien, ghi_chu_ct))
                count_records += 1

    conn.commit()
    conn.close()
    send_json(handler, {
        "success": True, 
        "message": f"Khởi tạo thành công đợt thu '{ten_dot}' với {count_records} khoản thu tự động!",
        "ma_dot": ma_dot
    })


# ====================================================================
# UC08: NHẬP TIỀN ĐIỆN, NƯỚC THU HỘ
# ====================================================================
def update_utility_bills(handler, body):
    """Nhập số tiền điện, nước thực tế theo hóa đơn (POST, PUT /api/utility-bills)"""
    ma_dot = body.get('ma_dot')
    ma_ho = body.get('ma_ho')
    ma_kt = body.get('ma_kt')
    try:
        so_tien = float(body.get('so_tien', 0))
    except (ValueError, TypeError):
        send_json(handler, {"success": False, "message": "Số tiền hóa đơn không hợp lệ!"}, 400)
        return
    ghi_chu = body.get('ghi_chu', '')

    if not ma_dot or not ma_ho or not ma_kt:
        send_json(handler, {"success": False, "message": "Thiếu thông tin đợt thu, căn hộ hoặc loại tiền thu hộ!"}, 400)
        return

    if so_tien < 0:
        send_json(handler, {"success": False, "message": "Số tiền hóa đơn không được âm!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()

    # Kiểm tra trạng thái đợt thu
    dot = cursor.execute("SELECT trang_thai FROM DOT_THU WHERE ma_dot = ?", (ma_dot,)).fetchone()
    if not dot:
        conn.close()
        send_json(handler, {"success": False, "message": "Đợt thu không tồn tại!"}, 404)
        return
    if dot['trang_thai'] == 'DA_KHOA':
        conn.close()
        send_json(handler, {"success": False, "message": "Đợt thu đã khóa ('DA_KHOA'), không thể cập nhật hóa đơn!"}, 400)
        return

    existing = cursor.execute("""
    SELECT ma_ct, so_tien_da_nop FROM CHI_TIET_THU WHERE ma_dot = ? AND ma_ho = ? AND ma_kt = ?
    """, (ma_dot, ma_ho, ma_kt)).fetchone()

    so_tien_int = int(round(so_tien))

    if existing:
        da_nop = existing['so_tien_da_nop']
        # BR-09: Bất biến công nợ: so_tien_phai_nop_moi >= so_tien_da_nop
        if so_tien_int < da_nop:
            conn.close()
            send_json(handler, {
                "success": False,
                "error_code": "ERR_UTILITY_LESS_THAN_PAID",
                "message": f"Số tiền mới ({so_tien_int:,} đ) không được nhỏ hơn số tiền hộ dân đã thanh toán ({int(da_nop):,} đ)!"
            }, 409)
            return

        trang_thai = 'DA_NOP_DU' if da_nop >= so_tien_int else ('NOP_THIEU' if da_nop > 0 else 'CHUA_NOP')
        cursor.execute("""
        UPDATE CHI_TIET_THU 
        SET so_tien_phai_nop = ?, trang_thai = ?, ghi_chu = ?
        WHERE ma_ct = ?
        """, (so_tien_int, trang_thai, ghi_chu, existing['ma_ct']))
    else:
        cursor.execute("""
        INSERT INTO CHI_TIET_THU (ma_dot, ma_ho, ma_kt, so_tien_phai_nop, so_tien_da_nop, trang_thai, ghi_chu)
        VALUES (?, ?, ?, ?, 0, 'CHUA_NOP', ?)
        """, (ma_dot, ma_ho, ma_kt, so_tien_int, ghi_chu))

    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": "Đã cập nhật số tiền điện/nước thu hộ thành công!"})


# ====================================================================
# UC09: THU TIỀN, TRA CỨU CÔNG NỢ & XUẤT BIÊN LAI IN LASER
# ====================================================================
def get_household_debt(handler, query_params):
    """Tra cứu toàn bộ công nợ của 1 căn hộ (GET /api/household-debt)"""
    ma_dot = query_params.get('ma_dot', [None])[0]
    so_can_ho = query_params.get('so_can_ho', [None])[0]

    if not so_can_ho:
        send_json(handler, {"success": False, "message": "Vui lòng truyền số căn hộ"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()

    ho = cursor.execute("""
    SELECT h.*, nk.ho_ten as ten_chu_ho, nk.so_dien_thoai
    FROM HO_KHAU h
    LEFT JOIN NHAN_KHAU nk ON h.ma_chu_ho = nk.ma_nk
    WHERE h.so_can_ho = ?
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

    conn.close()
    send_json(handler, {"success": True, "household": ho_dict, "debts": debts})

def collect_fee(handler, body):
    """
    Ghi nhận nộp phí, trừ công nợ và sinh mã phiếu thu in laser (POST /api/collect-fee)
    """
    ma_ct = body.get('ma_ct')
    try:
        so_tien_nop = float(body.get('so_tien', 0))
    except (ValueError, TypeError):
        send_json(handler, {"success": False, "message": "Số tiền nộp không hợp lệ!"}, 400)
        return
    nguoi_nop = body.get('nguoi_nop', '').strip()
    phuong_thuc = body.get('phuong_thuc', 'TIEN_MAT')
    ma_tk_thu = body.get('ma_tk_thu', 1)
    ghi_chu = body.get('ghi_chu', '')

    if not ma_ct or so_tien_nop <= 0 or not nguoi_nop:
        send_json(handler, {"success": False, "message": "Vui lòng nhập đầy đủ khoản thu, người nộp và số tiền > 0!"}, 400)
        return

    so_tien_nop_int = int(round(so_tien_nop))

    conn = get_db()
    cursor = conn.cursor()

    ct = cursor.execute("SELECT * FROM CHI_TIET_THU WHERE ma_ct = ?", (ma_ct,)).fetchone()
    if not ct:
        conn.close()
        send_json(handler, {"success": False, "message": "Không tìm thấy khoản thu tương ứng!"}, 404)
        return

    phai_nop = ct['so_tien_phai_nop']
    da_nop_cu = ct['so_tien_da_nop']
    con_no = phai_nop - da_nop_cu

    # BR-10 / RULE-04:
    # 1. Chặn nếu khoản thu đã được thanh toán đủ
    if ct['trang_thai'] == 'DA_NOP_DU' or con_no <= 0:
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_ALREADY_PAID",
            "message": "Khoản thu này đã được nộp đủ trước đó!"
        }, 409)
        return

    # 2. Chặn thu vượt nợ
    if so_tien_nop_int > con_no:
        conn.close()
        send_json(handler, {
            "success": False,
            "error_code": "ERR_EXCEED_DEBT",
            "message": f"Số tiền nộp ({so_tien_nop_int:,} đ) vượt quá số tiền còn nợ ({int(con_no):,} đ)!"
        }, 400)
        return

    da_nop_moi = da_nop_cu + so_tien_nop_int
    if da_nop_moi >= phai_nop:
        trang_thai_moi = 'DA_NOP_DU'
    elif da_nop_moi > 0:
        trang_thai_moi = 'NOP_THIEU'
    else:
        trang_thai_moi = 'CHUA_NOP'

    today_str = datetime.now().strftime("%Y%m%d")
    random_seq = int(datetime.now().timestamp() * 1000) % 10000
    ma_phieu = f"PT-{today_str}-{random_seq:04d}"
    # Đảm bảo mã phiếu thu duy nhất
    while cursor.execute("SELECT 1 FROM PHIEU_THU WHERE ma_phieu = ?", (ma_phieu,)).fetchone():
        random_seq = (random_seq + 1) % 10000
        ma_phieu = f"PT-{today_str}-{random_seq:04d}"

    cursor.execute("""
    INSERT INTO PHIEU_THU (ma_phieu, ma_ct, so_tien, nguoi_nop, phuong_thuc, ma_tk_thu, ghi_chu)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (ma_phieu, ma_ct, so_tien_nop_int, nguoi_nop, phuong_thuc, ma_tk_thu, ghi_chu))

    cursor.execute("""
    UPDATE CHI_TIET_THU
    SET so_tien_da_nop = ?, trang_thai = ?
    WHERE ma_ct = ?
    """, (da_nop_moi, trang_thai_moi, ma_ct))

    conn.commit()

    receipt_detail = cursor.execute("""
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
    WHERE pt.ma_phieu = ?
    """, (ma_phieu,)).fetchone()

    conn.close()
    send_json(handler, {
        "success": True,
        "message": f"Đã ghi nhận nộp tiền thành công! Mã phiếu thu: {ma_phieu}",
        "receipt": dict(receipt_detail)
    })

def get_receipts(handler):
    """Lấy lịch sử phiếu thu phục vụ in ấn biên lai (GET /api/receipts)"""
    conn = get_db()
    cursor = conn.cursor()
    rows = cursor.execute("""
    SELECT pt.*, h.so_can_ho, kt.ten_khoan_thu, d.ten_dot, d.thang_nam, nd.ho_ten as ten_thu_ngan
    FROM PHIEU_THU pt
    JOIN CHI_TIET_THU ct ON pt.ma_ct = ct.ma_ct
    JOIN HO_KHAU h ON ct.ma_ho = h.ma_ho
    JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
    JOIN DOT_THU d ON ct.ma_dot = d.ma_dot
    LEFT JOIN NGUOI_DUNG nd ON pt.ma_tk_thu = nd.ma_tk
    ORDER BY pt.ngay_nop DESC
    LIMIT 100
    """).fetchall()
    receipts = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": receipts})


# ====================================================================
# UC10: THỐNG KÊ & BÁO CÁO TÀI CHÍNH
# ====================================================================
def get_statistics(handler):
    """Báo cáo Thống kê tổng quan KPI tài chính và nợ đọng (GET /api/statistics)"""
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
