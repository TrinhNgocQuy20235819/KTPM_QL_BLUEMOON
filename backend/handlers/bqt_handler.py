# -*- coding: utf-8 -*-
"""
Handler: Ban Quản Trị (BAN_QUAN_TRI) & Quản lý chung cư
- UC02: Quản lý Căn hộ / Hộ khẩu
- UC03: Quản lý Nhân khẩu / Cư dân
- UC04: Quản lý Tạm trú, Tạm vắng
- UC05: Quản lý Phương tiện gửi xe
- UC06: Quản lý Danh mục Khoản thu & Đơn giá
- Duyệt & phản hồi Đề xuất / Kiến nghị của Cư dân
"""
import sqlite3
from datetime import date
from backend.database import get_db
from backend.helpers import send_json, get_caller_role

# ====================================================================
# UC02: QUẢN LÝ CĂN HỘ / HỘ KHẨU
# ====================================================================
def get_apartments(handler):
    """Lấy danh sách tất cả căn hộ kèm thông tin chủ hộ, nhân khẩu, xe (GET /api/apartments)"""
    conn = get_db()
    cursor = conn.cursor()
    query = """
    SELECT h.*, 
           nk.ho_ten AS ten_chu_ho, 
           nk.so_dien_thoai AS sdt_chu_ho,
           (SELECT COUNT(*) FROM NHAN_KHAU WHERE ma_ho = h.ma_ho) AS so_nhan_khau,
           (SELECT COUNT(*) FROM PHUONG_TIEN WHERE ma_ho = h.ma_ho AND loai_xe = 'XE_MAY') AS so_xe_may,
           (SELECT COUNT(*) FROM PHUONG_TIEN WHERE ma_ho = h.ma_ho AND loai_xe = 'O_TO') AS so_o_to
    FROM HO_KHAU h
    LEFT JOIN NHAN_KHAU nk ON h.ma_chu_ho = nk.ma_nk
    ORDER BY h.so_can_ho ASC
    """
    rows = cursor.execute(query).fetchall()
    apartments = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": apartments})

def create_apartment(handler, body):
    """Thêm căn hộ mới (POST /api/apartments)"""
    caller_role = get_caller_role(handler, body)
    if caller_role in ('KE_TOAN', 'CU_DAN'):
        send_json(handler, {"success": False, "message": "Thu ngân / Kế toán chỉ có quyền xem dữ liệu, không được thêm hoặc xóa căn hộ!"}, 403)
        return

    so_can_ho = body.get('so_can_ho', '').strip().upper()
    dien_tich = float(body.get('dien_tich', 0))
    so_tang = int(body.get('so_tang', 1))
    trang_thai = body.get('trang_thai', 'DANG_O')
    ngay_chuyen_den = body.get('ngay_chuyen_den', date.today().isoformat())

    if not so_can_ho or dien_tich <= 0:
        send_json(handler, {"success": False, "message": "Số căn hộ và diện tích > 0 là bắt buộc!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO HO_KHAU (so_can_ho, dien_tich, so_tang, trang_thai, ngay_chuyen_den)
        VALUES (?, ?, ?, ?, ?)
        """, (so_can_ho, dien_tich, so_tang, trang_thai, ngay_chuyen_den))
        conn.commit()
        new_id = cursor.lastrowid
        conn.close()
        send_json(handler, {"success": True, "message": f"Đã thêm căn hộ {so_can_ho} thành công!", "ma_ho": new_id})
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {"success": False, "message": f"Số căn hộ {so_can_ho} đã tồn tại!"}, 400)

def delete_apartment(handler, ma_ho):
    """Xóa căn hộ (DELETE /api/apartments/<id>)"""
    caller_role = get_caller_role(handler)
    if caller_role in ('KE_TOAN', 'CU_DAN'):
        send_json(handler, {"success": False, "message": "Thu ngân / Cư dân không có thẩm quyền xóa căn hộ!"}, 403)
        return

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": "Đã xóa căn hộ thành công!"})


# ====================================================================
# UC03: QUẢN LÝ NHÂN KHẨU / CƯ DÂN
# ====================================================================
def get_residents(handler, query_params):
    """Lấy danh sách nhân khẩu (GET /api/residents?ma_ho=...)"""
    conn = get_db()
    cursor = conn.cursor()
    ma_ho = query_params.get('ma_ho', [None])[0]
    if ma_ho:
        rows = cursor.execute("""
        SELECT nk.*, h.so_can_ho 
        FROM NHAN_KHAU nk 
        JOIN HO_KHAU h ON nk.ma_ho = h.ma_ho 
        WHERE nk.ma_ho = ?
        ORDER BY nk.quan_he_chu_ho = 'Chủ hộ' DESC, nk.ho_ten ASC
        """, (ma_ho,)).fetchall()
    else:
        rows = cursor.execute("""
        SELECT nk.*, h.so_can_ho 
        FROM NHAN_KHAU nk 
        JOIN HO_KHAU h ON nk.ma_ho = h.ma_ho 
        ORDER BY h.so_can_ho ASC, nk.quan_he_chu_ho = 'Chủ hộ' DESC
        """).fetchall()
    residents = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": residents})

def create_resident(handler, body):
    """Khai báo thêm nhân khẩu mới (POST /api/residents)"""
    caller_role = get_caller_role(handler, body)
    if caller_role in ('KE_TOAN', 'CU_DAN'):
        send_json(handler, {"success": False, "message": "Thu ngân / Kế toán chỉ có quyền xem dữ liệu, không được thêm cư dân!"}, 403)
        return

    ma_ho = body.get('ma_ho')
    ho_ten = body.get('ho_ten', '').strip()
    ngay_sinh = body.get('ngay_sinh')
    gioi_tinh = body.get('gioi_tinh', 'NAM')
    so_cccd = body.get('so_cccd', '').strip() or None
    quan_he_chu_ho = body.get('quan_he_chu_ho', 'Thành viên')
    so_dien_thoai = body.get('so_dien_thoai', '').strip()

    if not ma_ho or not ho_ten or not ngay_sinh:
        send_json(handler, {"success": False, "message": "Vui lòng nhập đầy đủ họ tên, căn hộ và ngày sinh!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO NHAN_KHAU (ma_ho, ho_ten, ngay_sinh, gioi_tinh, so_cccd, quan_he_chu_ho, so_dien_thoai)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (ma_ho, ho_ten, ngay_sinh, gioi_tinh, so_cccd, quan_he_chu_ho, so_dien_thoai))
        new_id = cursor.lastrowid

        # Nếu quan hệ là 'Chủ hộ', tự động cập nhật làm chủ hộ cho HO_KHAU
        if quan_he_chu_ho == 'Chủ hộ':
            cursor.execute("UPDATE HO_KHAU SET ma_chu_ho = ? WHERE ma_ho = ?", (new_id, ma_ho))

        conn.commit()
        conn.close()
        send_json(handler, {"success": True, "message": f"Đã khai báo cư dân {ho_ten} thành công!", "ma_nk": new_id})
    except sqlite3.IntegrityError as e:
        conn.close()
        send_json(handler, {"success": False, "message": f"Lỗi dữ liệu: Số CCCD có thể đã bị trùng ({str(e)})"}, 400)

def delete_resident(handler, ma_nk):
    """Xóa nhân khẩu (DELETE /api/residents/<id>)"""
    caller_role = get_caller_role(handler)
    if caller_role in ('KE_TOAN', 'CU_DAN'):
        send_json(handler, {"success": False, "message": "Thu ngân / Cư dân không có thẩm quyền xóa nhân khẩu!"}, 403)
        return

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM NHAN_KHAU WHERE ma_nk = ?", (ma_nk,))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": "Đã xóa nhân khẩu thành công!"})


# ====================================================================
# UC04: QUẢN LÝ TẠM TRÚ, TẠM VẮNG
# ====================================================================
def get_temporary(handler):
    """Lấy danh sách đăng ký tạm trú, tạm vắng (GET /api/temporary-residence)"""
    conn = get_db()
    cursor = conn.cursor()
    rows = cursor.execute("""
    SELECT ttv.*, nk.ho_ten, nk.so_cccd, h.so_can_ho 
    FROM TAM_TRU_TAM_VANG ttv
    JOIN NHAN_KHAU nk ON ttv.ma_nk = nk.ma_nk
    JOIN HO_KHAU h ON nk.ma_ho = h.ma_ho
    ORDER BY ttv.ma_ttv DESC
    """).fetchall()
    records = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": records})

def create_temporary(handler, body):
    """Đăng ký tạm trú / tạm vắng (POST /api/temporary-residence)"""
    caller_role = get_caller_role(handler, body)
    if caller_role == 'ADMIN':
        send_json(handler, {"success": False, "message": "Quản trị viên (Admin) không có thẩm quyền đăng ký tạm trú / tạm vắng. Nghiệp vụ này do Ban Quản Trị trực tiếp phụ trách!"}, 403)
        return
    if caller_role in ('KE_TOAN', 'CU_DAN'):
        send_json(handler, {"success": False, "message": "Bạn không có thẩm quyền đăng ký biến động tạm trú / tạm vắng!"}, 403)
        return

    ma_nk = body.get('ma_nk')
    loai = body.get('loai', 'TAM_TRU')
    tu_ngay = body.get('tu_ngay')
    den_ngay = body.get('den_ngay')
    ly_do = body.get('ly_do', '')

    if not ma_nk or not tu_ngay or not den_ngay:
        send_json(handler, {"success": False, "message": "Vui lòng chọn nhân khẩu và khoảng thời gian!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO TAM_TRU_TAM_VANG (ma_nk, loai, tu_ngay, den_ngay, ly_do)
    VALUES (?, ?, ?, ?, ?)
    """, (ma_nk, loai, tu_ngay, den_ngay, ly_do))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": f"Đã ghi nhận đăng ký {loai} thành công!"})

def delete_temporary(handler, ma_ttv):
    """Xóa bản ghi tạm trú / tạm vắng (DELETE /api/temporary-residence/<id>)"""
    caller_role = get_caller_role(handler)
    if caller_role in ('ADMIN', 'KE_TOAN', 'CU_DAN'):
        send_json(handler, {"success": False, "message": "Nghiệp vụ tạm trú / tạm vắng do Ban Quản Trị trực tiếp phụ trách!"}, 403)
        return

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM TAM_TRU_TAM_VANG WHERE ma_ttv = ?", (ma_ttv,))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": "Đã xóa bản ghi tạm trú/tạm vắng!"})


# ====================================================================
# UC05: QUẢN LÝ PHƯƠNG TIỆN GỬI XE
# ====================================================================
def get_vehicles(handler):
    """Lấy danh sách phương tiện gửi xe (GET /api/vehicles)"""
    conn = get_db()
    cursor = conn.cursor()
    rows = cursor.execute("""
    SELECT pt.*, h.so_can_ho, nk.ho_ten as ten_chu_ho
    FROM PHUONG_TIEN pt
    JOIN HO_KHAU h ON pt.ma_ho = h.ma_ho
    LEFT JOIN NHAN_KHAU nk ON h.ma_chu_ho = nk.ma_nk
    ORDER BY h.so_can_ho ASC, pt.loai_xe DESC
    """).fetchall()
    vehicles = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": vehicles})

def create_vehicle(handler, body):
    """Đăng ký phương tiện gửi xe (POST /api/vehicles)"""
    caller_role = get_caller_role(handler, body)
    if caller_role in ('KE_TOAN', 'CU_DAN'):
        send_json(handler, {"success": False, "message": "Thu ngân chỉ có quyền xem dữ liệu phương tiện do BQT quản lý!"}, 403)
        return

    ma_ho = body.get('ma_ho')
    loai_xe = body.get('loai_xe', 'XE_MAY')
    bien_so = body.get('bien_so', '').strip().upper()
    ten_xe = body.get('ten_xe', '').strip()

    if not ma_ho or not bien_so:
        send_json(handler, {"success": False, "message": "Vui lòng chọn căn hộ và nhập biển số xe!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO PHUONG_TIEN (ma_ho, loai_xe, bien_so, ten_xe)
        VALUES (?, ?, ?, ?)
        """, (ma_ho, loai_xe, bien_so, ten_xe))
        conn.commit()
        conn.close()
        send_json(handler, {"success": True, "message": f"Đã đăng ký phương tiện biển số {bien_so} thành công!"})
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {"success": False, "message": f"Biển số {bien_so} đã được đăng ký trong hệ thống!"}, 400)

def delete_vehicle(handler, ma_pt):
    """Xóa phương tiện gửi xe (DELETE /api/vehicles/<id>)"""
    caller_role = get_caller_role(handler)
    if caller_role in ('KE_TOAN', 'CU_DAN'):
        send_json(handler, {"success": False, "message": "Thu ngân không có thẩm quyền hủy gửi xe của BQT!"}, 403)
        return

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM PHUONG_TIEN WHERE ma_pt = ?", (ma_pt,))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": "Đã xóa phương tiện gửi xe!"})


# ====================================================================
# UC06: QUẢN LÝ DANH MỤC KHOẢN THU & ĐƠN GIÁ
# ====================================================================
def get_fees(handler):
    """Lấy danh mục khoản thu và đơn giá (GET /api/fees)"""
    conn = get_db()
    cursor = conn.cursor()
    rows = cursor.execute("SELECT * FROM KHOAN_THU ORDER BY loai ASC, ma_kt ASC").fetchall()
    fees = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": fees})

def create_fee(handler, body):
    """Thêm mới khoản thu và định mức đơn giá (POST /api/fees)"""
    caller_role = get_caller_role(handler, body)
    if caller_role in ('CU_DAN', 'KE_TOAN'):
        send_json(handler, {"success": False, "message": "Chỉ Ban Quản Trị và Admin mới có quyền cấu hình danh mục khoản thu!"}, 403)
        return

    ten_khoan_thu = body.get('ten_khoan_thu', '').strip()
    loai = body.get('loai', 'BAT_BUOC')
    cach_tinh = body.get('cach_tinh', 'THEO_DIEN_TICH')
    don_gia = float(body.get('don_gia', 0))
    ghi_chu = body.get('ghi_chu', '')

    if not ten_khoan_thu:
        send_json(handler, {"success": False, "message": "Tên khoản thu không được để trống!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO KHOAN_THU (ten_khoan_thu, loai, cach_tinh, don_gia, ghi_chu)
    VALUES (?, ?, ?, ?, ?)
    """, (ten_khoan_thu, loai, cach_tinh, don_gia, ghi_chu))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": f"Đã thêm khoản thu '{ten_khoan_thu}' thành công!"})


# ====================================================================
# DUYỆT & XỬ LÝ ĐỀ XUẤT KIẾN NGHỊ CƯ DÂN
# ====================================================================
def get_proposals(handler, query_params):
    """Lấy danh sách đề xuất kiến nghị (GET /api/proposals)"""
    conn = get_db()
    cursor = conn.cursor()
    ma_ho = query_params.get('ma_ho', [None])[0]
    if ma_ho:
        rows = cursor.execute("""
        SELECT yc.*, yc.ma_yc AS ma_kn, yc.phan_hoi AS phan_hoi_bqt, h.so_can_ho, nk.ho_ten as ten_chu_ho
        FROM YEU_CAU_KIEN_NGHI yc
        JOIN HO_KHAU h ON yc.ma_ho = h.ma_ho
        LEFT JOIN NHAN_KHAU nk ON h.ma_chu_ho = nk.ma_nk
        WHERE yc.ma_ho = ?
        ORDER BY yc.ma_yc DESC
        """, (ma_ho,)).fetchall()
    else:
        rows = cursor.execute("""
        SELECT yc.*, yc.ma_yc AS ma_kn, yc.phan_hoi AS phan_hoi_bqt, h.so_can_ho, nk.ho_ten as ten_chu_ho
        FROM YEU_CAU_KIEN_NGHI yc
        JOIN HO_KHAU h ON yc.ma_ho = h.ma_ho
        LEFT JOIN NHAN_KHAU nk ON h.ma_chu_ho = nk.ma_nk
        ORDER BY CASE yc.trang_thai WHEN 'CHO_DUYET' THEN 1 WHEN 'DANG_XU_LY' THEN 2 WHEN 'DA_DUYET' THEN 3 ELSE 4 END, yc.ma_yc DESC
        """).fetchall()
    proposals = [dict(r) for r in rows]
    conn.close()
    send_json(handler, {"success": True, "data": proposals})

def review_proposal(handler, body):
    """Ban Quản Trị / Admin duyệt & phản hồi kiến nghị (POST /api/proposals/review)"""
    ma_yc = body.get('ma_yc') or body.get('ma_kn')
    trang_thai = body.get('trang_thai')
    if trang_thai == 'HOAN_THANH':
        trang_thai = 'DA_XU_LY'
    phan_hoi = (body.get('phan_hoi') or body.get('phan_hoi_bqt') or '').strip()
    nguoi_duyet = (body.get('nguoi_duyet') or 'Admin Quản Trị').strip()

    if not ma_yc or not trang_thai:
        send_json(handler, {"success": False, "message": "Thiếu mã yêu cầu hoặc trạng thái duyệt!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    UPDATE YEU_CAU_KIEN_NGHI
    SET trang_thai = ?, phan_hoi = ?, nguoi_duyet = ?, ngay_duyet = CURRENT_TIMESTAMP
    WHERE ma_yc = ?
    """, (trang_thai, phan_hoi, nguoi_duyet, ma_yc))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": f"Đã cập nhật trạng thái đề xuất #{ma_yc} thành công!"})
