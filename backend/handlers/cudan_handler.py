# -*- coding: utf-8 -*-
"""
Handler: Cư Dân & Chủ Hộ (CU_DAN)
- UC13: Cổng thông tin Cư dân (tra cứu công nợ, hạn nộp deadline, thành viên, xe cộ)
- UC13: Thanh toán trực tuyến VietQR 24/7 và sinh biên lai điện tử tức thì
- Gửi yêu cầu / Đề xuất kiến nghị mới tới Ban Quản Trị
- Tự phục vụ: Đăng ký thành viên, đăng ký xe, cập nhật thông tin liên hệ căn hộ
"""
import sqlite3
from datetime import datetime
from backend.database import get_db
from backend.helpers import send_json

def get_portal(handler, query_params):
    """
    Cổng thông tin cư dân (GET /api/resident/portal?ma_ho=...)
    Lấy thông tin căn hộ, thành viên, phương tiện, danh sách hóa đơn hạn nộp, lịch sử nộp và kiến nghị
    """
    ma_ho = query_params.get('ma_ho', [1])[0]
    conn = get_db()
    cursor = conn.cursor()

    apartment = cursor.execute("""
    SELECT h.*, nk.ho_ten as ten_chu_ho, nk.so_dien_thoai as sdt_chu_ho
    FROM HO_KHAU h
    LEFT JOIN NHAN_KHAU nk ON h.ma_chu_ho = nk.ma_nk
    WHERE h.ma_ho = ?
    """, (ma_ho,)).fetchone()

    if not apartment:
        conn.close()
        send_json(handler, {"success": False, "message": "Không tìm thấy thông tin căn hộ"}, 404)
        return

    members = [dict(r) for r in cursor.execute("""
    SELECT * FROM NHAN_KHAU WHERE ma_ho = ? ORDER BY quan_he_chu_ho = 'Chủ hộ' DESC, ho_ten ASC
    """, (ma_ho,)).fetchall()]

    vehicles = [dict(r) for r in cursor.execute("""
    SELECT * FROM PHUONG_TIEN WHERE ma_ho = ? ORDER BY loai_xe DESC
    """, (ma_ho,)).fetchall()]

    bills = [dict(r) for r in cursor.execute("""
    SELECT c.*, kt.ten_khoan_thu, kt.loai, kt.don_gia,
           d.ten_dot, d.thang_nam, d.han_nop, d.ngay_bat_dau,
           (c.so_tien_phai_nop - c.so_tien_da_nop) AS con_no
    FROM CHI_TIET_THU c
    JOIN KHOAN_THU kt ON c.ma_kt = kt.ma_kt
    JOIN DOT_THU d ON c.ma_dot = d.ma_dot
    WHERE c.ma_ho = ?
    ORDER BY (c.so_tien_phai_nop - c.so_tien_da_nop) DESC, d.thang_nam DESC, kt.ma_kt ASC
    """, (ma_ho,)).fetchall()]

    receipts = [dict(r) for r in cursor.execute("""
    SELECT pt.*, kt.ten_khoan_thu, d.ten_dot, d.thang_nam
    FROM PHIEU_THU pt
    JOIN CHI_TIET_THU c ON pt.ma_ct = c.ma_ct
    JOIN KHOAN_THU kt ON c.ma_kt = kt.ma_kt
    JOIN DOT_THU d ON c.ma_dot = d.ma_dot
    WHERE c.ma_ho = ?
    ORDER BY pt.ngay_nop DESC
    """, (ma_ho,)).fetchall()]

    proposals = [dict(r) for r in cursor.execute("""
    SELECT yc.*, yc.ma_yc AS ma_kn, yc.phan_hoi AS phan_hoi_bqt 
    FROM YEU_CAU_KIEN_NGHI yc 
    WHERE yc.ma_ho = ? 
    ORDER BY yc.ma_yc DESC
    """, (ma_ho,)).fetchall()]

    conn.close()
    send_json(handler, {
        "success": True,
        "data": {
            "apartment": dict(apartment),
            "members": members,
            "vehicles": vehicles,
            "bills": bills,
            "receipts": receipts,
            "proposals": proposals
        }
    })

def pay_online(handler, body):
    """
    Cư dân đóng tiền Online qua cổng VietQR 24/7 (POST /api/resident/pay-online)
    Sinh mã biên lai điện tử duy nhất PT-ONLINE-YYYYMMDD-XXXX và trừ công nợ ngay lập tức
    """
    ma_ct = body.get('ma_ct')
    so_tien = float(body.get('so_tien', 0))
    nguoi_nop = body.get('nguoi_nop', 'Chủ hộ').strip()
    phuong_thuc = body.get('phuong_thuc', 'CHUYEN_KHOAN')
    ghi_chu = body.get('ghi_chu', 'Thanh toán trực tuyến qua cổng VietQR/Ngân hàng')

    if not ma_ct or so_tien <= 0:
        send_json(handler, {"success": False, "message": "Số tiền thanh toán phải lớn hơn 0!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()

    ct = cursor.execute("SELECT * FROM CHI_TIET_THU WHERE ma_ct = ?", (ma_ct,)).fetchone()
    if not ct:
        conn.close()
        send_json(handler, {"success": False, "message": "Khoản thu không tồn tại!"}, 404)
        return

    phai_nop = ct['so_tien_phai_nop']
    da_nop_moi = ct['so_tien_da_nop'] + so_tien
    trang_thai_moi = 'DA_NOP_DU' if da_nop_moi >= phai_nop else 'NOP_THIEU'

    today_str = datetime.now().strftime("%Y%m%d")
    random_seq = int(datetime.now().timestamp() * 1000) % 10000
    ma_phieu = f"PT-ONLINE-{today_str}-{random_seq:04d}"

    cursor.execute("""
    INSERT INTO PHIEU_THU (ma_phieu, ma_ct, so_tien, nguoi_nop, phuong_thuc, ma_tk_thu, ghi_chu)
    VALUES (?, ?, ?, ?, ?, NULL, ?)
    """, (ma_phieu, ma_ct, so_tien, nguoi_nop, phuong_thuc, ghi_chu))

    cursor.execute("""
    UPDATE CHI_TIET_THU
    SET so_tien_da_nop = ?, trang_thai = ?
    WHERE ma_ct = ?
    """, (da_nop_moi, trang_thai_moi, ma_ct))

    conn.commit()

    receipt_detail = cursor.execute("""
    SELECT pt.*, h.so_can_ho, h.dien_tich, kt.ten_khoan_thu, d.ten_dot, d.thang_nam,
           ct.so_tien_phai_nop, ct.so_tien_da_nop,
           (ct.so_tien_phai_nop - ct.so_tien_da_nop) AS con_no
    FROM PHIEU_THU pt
    JOIN CHI_TIET_THU ct ON pt.ma_ct = ct.ma_ct
    JOIN HO_KHAU h ON ct.ma_ho = h.ma_ho
    JOIN KHOAN_THU kt ON ct.ma_kt = kt.ma_kt
    JOIN DOT_THU d ON ct.ma_dot = d.ma_dot
    WHERE pt.ma_phieu = ?
    """, (ma_phieu,)).fetchone()

    conn.close()
    send_json(handler, {
        "success": True,
        "message": f"Thanh toán trực tuyến thành công! Mã biên lai điện tử: {ma_phieu}",
        "receipt": dict(receipt_detail)
    })

def create_proposal(handler, body):
    """Cư dân gửi yêu cầu / kiến nghị mới tới Ban Quản Trị (POST /api/proposals)"""
    ma_ho = body.get('ma_ho') or 6
    tieu_de = body.get('tieu_de', '').strip()
    loai_yeu_cau = str(body.get('loai_yeu_cau', 'KHAC')).strip().upper()
    
    loai_map = {
        'SỬA CHỮA': 'SUA_CHUA', 'KỸ THUẬT': 'SUA_CHUA', 'AN NINH': 'AN_NINH',
        'VỆ SINH': 'VE_SINH', 'THU PHÍ': 'THU_PHI', 'TIỆN ÍCH': 'TIEN_ICH'
    }
    loai_yeu_cau = loai_map.get(loai_yeu_cau, loai_yeu_cau)
    if loai_yeu_cau not in ['SUA_CHUA', 'AN_NINH', 'VE_SINH', 'THU_PHI', 'TIEN_ICH', 'KHAC']:
        loai_yeu_cau = 'KHAC'

    noi_dung = body.get('noi_dung', '').strip()
    nguoi_gui = body.get('nguoi_gui', '').strip() or 'Cư dân'

    if not tieu_de or not noi_dung:
        send_json(handler, {"success": False, "message": "Vui lòng nhập đầy đủ tiêu đề và nội dung kiến nghị!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO YEU_CAU_KIEN_NGHI (ma_ho, tieu_de, loai_yeu_cau, noi_dung, nguoi_gui, trang_thai)
    VALUES (?, ?, ?, ?, ?, 'CHO_DUYET')
    """, (ma_ho, tieu_de, loai_yeu_cau, noi_dung, nguoi_gui))
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    send_json(handler, {
        "success": True, 
        "message": "Đã gửi đề xuất / kiến nghị tới Ban Quản Trị thành công!", 
        "ma_yc": new_id, 
        "ma_kn": new_id
    }, 201)

def add_member(handler, body):
    """Cư dân đăng ký thêm thành viên vào gia đình (POST /api/resident/members)"""
    ma_ho = body.get('ma_ho')
    ho_ten = body.get('ho_ten', '').strip()
    ngay_sinh = body.get('ngay_sinh', '').strip()
    gioi_tinh = body.get('gioi_tinh', 'NAM')
    so_cccd = body.get('so_cccd', '').strip() or None
    quan_he_chu_ho = body.get('quan_he_chu_ho', 'Thành viên')
    so_dien_thoai = body.get('so_dien_thoai', '').strip()

    if not ma_ho or not ho_ten or not ngay_sinh:
        send_json(handler, {"success": False, "message": "Vui lòng nhập đầy đủ họ tên và ngày sinh của thành viên!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO NHAN_KHAU (ma_ho, ho_ten, ngay_sinh, gioi_tinh, so_cccd, quan_he_chu_ho, so_dien_thoai)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (ma_ho, ho_ten, ngay_sinh, gioi_tinh, so_cccd, quan_he_chu_ho, so_dien_thoai))
        conn.commit()
        new_id = cursor.lastrowid
        conn.close()
        send_json(handler, {"success": True, "message": f"Đã đăng ký thành viên '{ho_ten}' vào hộ gia đình thành công!", "ma_nk": new_id}, 201)
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {"success": False, "message": f"Số CCCD '{so_cccd}' đã tồn tại trong hệ thống!"}, 400)

def add_vehicle(handler, body):
    """Cư dân đăng ký gửi phương tiện cho căn hộ (POST /api/resident/vehicles)"""
    ma_ho = body.get('ma_ho')
    loai_xe = body.get('loai_xe', 'XE_MAY')
    bien_so = body.get('bien_so', '').strip().upper()
    ten_xe = body.get('ten_xe', '').strip()

    if not ma_ho or not bien_so:
        send_json(handler, {"success": False, "message": "Vui lòng nhập biển số xe đăng ký!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO PHUONG_TIEN (ma_ho, loai_xe, bien_so, ten_xe, ngay_dang_ky)
        VALUES (?, ?, ?, ?, CURRENT_DATE)
        """, (ma_ho, loai_xe, bien_so, ten_xe))
        conn.commit()
        new_id = cursor.lastrowid
        conn.close()
        send_json(handler, {"success": True, "message": f"Đã đăng ký gửi xe {bien_so} cho căn hộ thành công!", "ma_pt": new_id}, 201)
    except sqlite3.IntegrityError:
        conn.close()
        send_json(handler, {"success": False, "message": f"Biển số {bien_so} đã được đăng ký trong hệ thống!"}, 400)

def update_apartment(handler, body):
    """Cư dân cập nhật thông tin liên hệ của căn hộ (POST /api/resident/apartment)"""
    ma_ho = body.get('ma_ho')
    sdt_chu_ho = body.get('sdt_chu_ho', '').strip()
    ten_chu_ho = body.get('ten_chu_ho', '').strip()

    if not ma_ho:
        send_json(handler, {"success": False, "message": "Thiếu mã căn hộ!"}, 400)
        return

    conn = get_db()
    cursor = conn.cursor()
    ho = cursor.execute("SELECT ma_chu_ho FROM HO_KHAU WHERE ma_ho = ?", (ma_ho,)).fetchone()
    if ho and ho['ma_chu_ho']:
        if sdt_chu_ho or ten_chu_ho:
            cursor.execute("""
            UPDATE NHAN_KHAU 
            SET so_dien_thoai = COALESCE(NULLIF(?, ''), so_dien_thoai),
                ho_ten = COALESCE(NULLIF(?, ''), ho_ten)
            WHERE ma_nk = ?
            """, (sdt_chu_ho, ten_chu_ho, ho['ma_chu_ho']))
    conn.commit()
    conn.close()
    send_json(handler, {"success": True, "message": "Đã cập nhật thông tin liên hệ của căn hộ thành công!"})
