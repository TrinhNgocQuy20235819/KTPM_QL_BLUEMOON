# -*- coding: utf-8 -*-
"""
====================================================================
FILE: database.py
MÔ TẢ: Quản lý kết nối SQLite, Khởi tạo cấu trúc 10 bảng dữ liệu (DDL)
       chuẩn Đặc tả Yêu cầu Phần mềm (SRS) và Nạp dữ liệu mẫu.
====================================================================
"""

import os
import sqlite3
import hashlib
import secrets
from decimal import Decimal, ROUND_HALF_UP
from backend.config import DB_PATH


# ====================================================================
# MÃ HÓA VÀ XÁC THỰC MẬT KHẨU CÓ MUỐI (SALTED PASSWORD HASHING - NFR-SEC-01)
# ====================================================================
def hash_password(plain_password: str) -> str:
    """
    Băm mật khẩu một chiều có muối (Salted PBKDF2-HMAC-SHA256, 100.000 vòng lặp).
    Nếu chuỗi đầu vào đã ở định dạng băm ($pbkdf2-sha256$...), giữ nguyên.
    """
    if not plain_password:
        plain_password = ""
    plain_str = str(plain_password)
    if plain_str.startswith("$pbkdf2-sha256$"):
        return plain_str
    salt = secrets.token_hex(16)
    iterations = 100000
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_str.encode("utf-8"),
        salt.encode("utf-8"),
        iterations
    )
    return f"$pbkdf2-sha256${iterations}${salt}${dk.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """
    Đối sánh mật khẩu người dùng nhập với chuỗi băm trong CSDL.
    Hỗ trợ tương thích ngược nếu dữ liệu cũ chưa băm.
    """
    if not plain_password or not stored_hash:
        return False
    plain_str = str(plain_password)
    stored_str = str(stored_hash)
    if stored_str.startswith("$pbkdf2-sha256$"):
        parts = stored_str.split("$")
        if len(parts) != 5:
            return False
        try:
            iterations = int(parts[2])
            salt = parts[3]
            expected_hex = parts[4]
            dk = hashlib.pbkdf2_hmac(
                "sha256",
                plain_str.encode("utf-8"),
                salt.encode("utf-8"),
                iterations
            )
            return secrets.compare_digest(dk.hex(), expected_hex)
        except Exception:
            return False
    # Fallback cho mật khẩu cũ chưa băm (nếu có)
    return secrets.compare_digest(plain_str, stored_str)


def round_to_100_vnd(raw_amount: Decimal) -> int:
    """
    Làm tròn số tiền theo diện tích đến hàng trăm đồng gần nhất (ROUND_HALF_UP).
    """
    d = Decimal(str(raw_amount))
    return int((d / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 100)


def calc_prorated_area_fee(dien_tich, don_gia, thang_nam: str, ngay_chuyen_den: str):
    """
    Tính phí diện tích theo quy tắc CR-003 (tháng kế toán chuẩn 30 ngày, làm tròn 100 VNĐ):
    - Nếu hộ chuyển đến sau tháng thu phí: Hệ số = 0 (hoặc không tính).
    - Nếu hộ chuyển đến đúng tháng thu phí và ngày D > 1:
        Số ngày ở thực tế = min(30, max(1, 30 - D + 1))
        Hệ số = Số ngày ở thực tế / 30
    - Nếu hộ chuyển đến từ đầu tháng (D == 1) hoặc trước tháng thu phí:
        Hệ số = 1 (30/30 ngày).
    Trả về: (so_tien_phai_nop: int, ghi_chu: str)
    """
    area_dec = Decimal(str(dien_tich))
    price_dec = Decimal(str(don_gia))
    ratio = Decimal(1)
    note = f"Tính theo diện tích {area_dec}m² (Đủ tháng)"

    if ngay_chuyen_den and thang_nam:
        try:
            p_parts = str(thang_nam).split("-")
            m_parts = str(ngay_chuyen_den).split("-")
            if len(p_parts) >= 2 and len(m_parts) >= 3:
                p_year, p_month = int(p_parts[0]), int(p_parts[1])
                m_year, m_month, m_day = int(m_parts[0]), int(m_parts[1]), int(m_parts[2])
                if (m_year, m_month) == (p_year, p_month) and m_day > 1:
                    actual_days = min(30, max(1, 30 - m_day + 1))
                    ratio = Decimal(actual_days) / Decimal(30)
                    note = f"Chuyển đến {ngay_chuyen_den} (Tính {actual_days}/30 ngày theo CR-003)"
                elif (m_year, m_month) > (p_year, p_month):
                    ratio = Decimal(0)
                    note = f"Chưa chuyển đến trong kỳ {thang_nam} (Chuyển đến {ngay_chuyen_den})"
        except Exception:
            pass

    raw_fee = area_dec * price_dec * ratio
    return round_to_100_vnd(raw_fee), note


def get_db():
    """Khởi tạo và trả về kết nối SQLite với Row Factory dạng từ điển."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _needs_schema_upgrade(conn) -> bool:
    """
    Kiểm tra xem CSDL hiện tại đã cập nhật đủ cấu trúc SRS 10 bảng mới nhất chưa:
    - Bảng PHIEU_THU có cột ma_giao_dich
    - Bảng NGUOI_DUNG hỗ trợ trạng thái CHO_DUYET
    - Bảng KHOAN_THU hỗ trợ THEO_XE_DAP_DIEN
    - Bảng CHI_TIET_THU dùng ON DELETE RESTRICT
    """
    cur = conn.cursor()
    cur.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")
    tables = {row["name"]: (row["sql"] or "") for row in cur.fetchall()}
    if "NGUOI_DUNG" not in tables or "PHIEU_THU" not in tables:
        return False
    if "BAN_QUAN_LY" not in tables.get("NGUOI_DUNG", ""):
        return True
    if "CHO_DUYET" not in tables.get("NGUOI_DUNG", ""):
        return True
    if "THEO_XE_DAP_DIEN" not in tables.get("KHOAN_THU", ""):
        return True
    if "ma_giao_dich" not in tables.get("PHIEU_THU", ""):
        return True
    if "ON DELETE CASCADE" in tables.get("CHI_TIET_THU", ""):
        return True
    if "UNIQUE" not in tables.get("PHUONG_TIEN", ""):
        return True
    return False


def init_database():
    """Tạo 10 bảng CSDL theo thiết kế SRS Chương 4 và thêm dữ liệu mẫu ban đầu."""
    conn = get_db()
    if _needs_schema_upgrade(conn):
        conn.close()
        try:
            os.remove(DB_PATH)
        except OSError:
            pass
        conn = get_db()

    cursor = conn.cursor()

    cursor.executescript("""
    -- 1. Bảng Tài khoản người dùng & Phân quyền (RBAC)
    CREATE TABLE IF NOT EXISTS NGUOI_DUNG (
        ma_tk INTEGER PRIMARY KEY AUTOINCREMENT,
        ten_dang_nhap TEXT NOT NULL UNIQUE,
        mat_khau TEXT NOT NULL,
        ho_ten TEXT NOT NULL,
        vai_tro TEXT NOT NULL DEFAULT 'KE_TOAN' CHECK(vai_tro IN ('ADMIN', 'BAN_QUAN_LY', 'KE_TOAN', 'CU_DAN')),
        ma_ho INTEGER DEFAULT NULL REFERENCES HO_KHAU(ma_ho) ON DELETE SET NULL,
        so_dien_thoai TEXT,
        trang_thai TEXT NOT NULL DEFAULT 'HOAT_DONG' CHECK(trang_thai IN ('CHO_DUYET', 'HOAT_DONG', 'KHOA')),
        ngay_tao TEXT DEFAULT (datetime('now', 'localtime'))
    );

    -- 2. Bảng Hộ khẩu / Căn hộ chung cư
    CREATE TABLE IF NOT EXISTS HO_KHAU (
        ma_ho INTEGER PRIMARY KEY AUTOINCREMENT,
        so_can_ho TEXT NOT NULL UNIQUE,
        dien_tich DECIMAL(10,2) NOT NULL CHECK(dien_tich > 0),
        so_tang INTEGER NOT NULL,
        ma_chu_ho INTEGER REFERENCES NHAN_KHAU(ma_nk) ON DELETE SET NULL,
        ngay_chuyen_den TEXT NOT NULL,
        trang_thai TEXT NOT NULL DEFAULT 'DANG_O' CHECK(trang_thai IN ('DANG_O', 'TRONG', 'CHO_THUE')),
        ghi_chu TEXT
    );

    -- 3. Bảng Nhân khẩu / Cư dân sinh sống
    CREATE TABLE IF NOT EXISTS NHAN_KHAU (
        ma_nk INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_ho INTEGER NOT NULL REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE,
        ho_ten TEXT NOT NULL,
        so_cccd TEXT UNIQUE,
        ngay_sinh TEXT NOT NULL,
        gioi_tinh TEXT NOT NULL CHECK(gioi_tinh IN ('NAM', 'NU', 'KHAC')),
        quan_he_chu_ho TEXT NOT NULL,
        so_dien_thoai TEXT,
        trang_thai TEXT NOT NULL DEFAULT 'THUONG_TRU' CHECK(trang_thai IN ('THUONG_TRU', 'TAM_TRU', 'TAM_VANG', 'DA_CHUYEN_DI'))
    );

    -- 4. Bảng Đăng ký Tạm trú / Tạm vắng
    CREATE TABLE IF NOT EXISTS TAM_TRU_TAM_VANG (
        ma_ttv INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_nk INTEGER NOT NULL REFERENCES NHAN_KHAU(ma_nk) ON DELETE CASCADE,
        loai TEXT NOT NULL CHECK(loai IN ('TAM_TRU', 'TAM_VANG')),
        tu_ngay TEXT NOT NULL,
        den_ngay TEXT NOT NULL,
        ly_do TEXT,
        ngay_tao TEXT DEFAULT (datetime('now', 'localtime')),
        CHECK(den_ngay >= tu_ngay)
    );

    -- 5. Bảng Phương tiện gửi xe của căn hộ (Phục vụ tính phí gửi xe)
    CREATE TABLE IF NOT EXISTS PHUONG_TIEN (
        ma_pt INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_ho INTEGER NOT NULL REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE,
        bien_so TEXT NOT NULL UNIQUE,
        loai_xe TEXT NOT NULL CHECK(loai_xe IN ('XE_MAY', 'O_TO', 'XE_DAP_DIEN')),
        ten_xe TEXT,
        ngay_dang_ky TEXT NOT NULL,
        trang_thai TEXT NOT NULL DEFAULT 'DANG_GUI' CHECK(trang_thai IN ('DANG_GUI', 'DA_HUY'))
    );

    -- 6. Bảng Danh mục Khoản thu & Đơn giá động
    CREATE TABLE IF NOT EXISTS KHOAN_THU (
        ma_kt INTEGER PRIMARY KEY AUTOINCREMENT,
        ten_khoan_thu TEXT NOT NULL,
        loai TEXT NOT NULL CHECK(loai IN ('BAT_BUOC', 'TU_NGUYEN', 'THU_HO')),
        cach_tinh TEXT NOT NULL CHECK(cach_tinh IN ('THEO_DIEN_TICH', 'THEO_XE_MAY', 'THEO_O_TO', 'THEO_XE_DAP_DIEN', 'THEO_HO', 'NHAP_TAY')),
        don_gia INTEGER NOT NULL DEFAULT 0 CHECK(don_gia >= 0),
        ghi_chu TEXT,
        trang_thai TEXT NOT NULL DEFAULT 'DANG_AP_DUNG' CHECK(trang_thai IN ('DANG_AP_DUNG', 'NGUNG_AP_DUNG'))
    );

    -- 7. Bảng Đợt thu phí định kỳ theo tháng
    CREATE TABLE IF NOT EXISTS DOT_THU (
        ma_dot INTEGER PRIMARY KEY AUTOINCREMENT,
        ten_dot TEXT NOT NULL,
        thang_nam TEXT NOT NULL UNIQUE,
        ngay_bat_dau TEXT NOT NULL,
        han_nop TEXT NOT NULL,
        trang_thai TEXT NOT NULL DEFAULT 'DANG_MO' CHECK(trang_thai IN ('DANG_MO', 'DA_KHOA'))
    );

    -- 8. Bảng Chi tiết phải thu của từng căn hộ trong đợt thu (ON DELETE RESTRICT bảo vệ lịch sử tài chính)
    CREATE TABLE IF NOT EXISTS CHI_TIET_THU (
        ma_ct INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_dot INTEGER NOT NULL REFERENCES DOT_THU(ma_dot) ON DELETE RESTRICT,
        ma_ho INTEGER NOT NULL REFERENCES HO_KHAU(ma_ho) ON DELETE RESTRICT,
        ma_kt INTEGER NOT NULL REFERENCES KHOAN_THU(ma_kt) ON DELETE RESTRICT,
        so_tien_phai_nop INTEGER NOT NULL DEFAULT 0,
        so_tien_da_nop INTEGER NOT NULL DEFAULT 0,
        trang_thai TEXT NOT NULL DEFAULT 'CHUA_NOP' CHECK(trang_thai IN ('CHUA_NOP', 'NOP_THIEU', 'DA_NOP_DU')),
        ghi_chu TEXT,
        UNIQUE(ma_dot, ma_ho, ma_kt)
    );

    -- 9. Bảng Phiếu thu / Biên lai thanh toán (Hỗ trợ gộp lô ma_giao_dich & UNIQUE(ma_giao_dich, ma_ct))
    CREATE TABLE IF NOT EXISTS PHIEU_THU (
        ma_pt INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_phieu TEXT NOT NULL UNIQUE,
        ma_giao_dich TEXT,
        ma_ct INTEGER NOT NULL REFERENCES CHI_TIET_THU(ma_ct) ON DELETE RESTRICT,
        so_tien INTEGER NOT NULL CHECK(so_tien > 0),
        ngay_nop TEXT DEFAULT (datetime('now', 'localtime')),
        nguoi_nop TEXT NOT NULL,
        phuong_thuc TEXT NOT NULL DEFAULT 'TIEN_MAT' CHECK(phuong_thuc IN ('TIEN_MAT', 'CHUYEN_KHOAN')),
        ma_tk_thu INTEGER REFERENCES NGUOI_DUNG(ma_tk) ON DELETE SET NULL,
        ghi_chu TEXT,
        UNIQUE(ma_giao_dich, ma_ct)
    );

    -- 10. Bảng Yêu cầu & Kiến nghị của Cư dân gửi Ban Quản Lý (UC14)
    CREATE TABLE IF NOT EXISTS YEU_CAU_KIEN_NGHI (
        ma_yc INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_ho INTEGER NOT NULL REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE,
        loai_yeu_cau TEXT NOT NULL DEFAULT 'SUA_CHUA',
        tieu_de TEXT NOT NULL,
        noi_dung TEXT NOT NULL,
        nguoi_gui TEXT,
        sdt_nguoi_gui TEXT,
        trang_thai TEXT NOT NULL DEFAULT 'CHO_DUYET' CHECK(trang_thai IN ('CHO_DUYET', 'DA_DUYET', 'DANG_XU_LY', 'DA_XU_LY', 'TU_CHOI')),
        phan_hoi TEXT,
        nguoi_duyet TEXT,
        ngay_gui TEXT DEFAULT (datetime('now', 'localtime')),
        ngay_xu_ly TEXT
    );
    """)

    # Kiểm tra nếu chưa có dữ liệu thì nạp dữ liệu mẫu
    cursor.execute("SELECT COUNT(*) as cnt FROM NGUOI_DUNG")
    if cursor.fetchone()["cnt"] == 0:
        seed_sample_data(cursor)
    else:
        # Đảm bảo tất cả mật khẩu trong NGUOI_DUNG đều đã được băm có muối
        cursor.execute("SELECT ma_tk, mat_khau FROM NGUOI_DUNG")
        for row in cursor.fetchall():
            if not str(row["mat_khau"]).startswith("$pbkdf2-sha256$"):
                cursor.execute(
                    "UPDATE NGUOI_DUNG SET mat_khau = ? WHERE ma_tk = ?",
                    (hash_password(row["mat_khau"]), row["ma_tk"])
                )

    conn.commit()
    conn.close()


def seed_sample_data(cursor):
    """Nạp dữ liệu mẫu phong phú mô phỏng Chung cư cao cấp Blue Moon (30 căn hộ, 85 cư dân)."""
    print("[DB] Đang khởi tạo dữ liệu mẫu toàn diện cho Chung cư Blue Moon (30 Căn hộ - 2 Tòa Tháp A & B)...")

    # ================================================================
    # 1. NẠP DANH SÁCH 30 CĂN HỘ (THÁP A & THÁP B - TỪ TẦNG 3 ĐẾN TẦNG 18)
    # ================================================================
    apartments = [
        # (ma_ho, so_can_ho, dien_tich, so_tang, ngay_chuyen_den, trang_thai, ghi_chu)
        (1, 'A0301', 68.5, 3, '2026-01-10', 'DANG_O', 'Căn hộ 2PN hướng Đông Nam'),
        (2, 'A0302', 75.0, 3, '2026-02-15', 'DANG_O', 'Căn hộ 2PN ban công rộng'),
        (3, 'A0501', 82.0, 5, '2026-01-20', 'DANG_O', 'Căn góc 2 mặt thoáng'),
        (4, 'A0504', 64.0, 5, '2026-03-01', 'CHO_THUE', 'Chuyên gia Nhật Bản thuê dài hạn'),
        (5, 'A0802', 95.5, 8, '2026-01-05', 'DANG_O', 'Căn hộ 3PN gia đình 3 thế hệ'),
        (6, 'A1205', 85.5, 12, '2026-01-15', 'DANG_O', 'Căn góc 2 phòng ngủ - Tổ trưởng tầng 12'),
        (7, 'A1206', 72.0, 12, '2026-03-10', 'DANG_O', 'Căn hộ 2 phòng ngủ tiêu chuẩn'),
        (8, 'A1501', 110.0, 15, '2026-02-01', 'DANG_O', 'Căn hộ 3PN cao cấp view hồ'),
        (9, 'A1503', 88.0, 15, '2026-04-12', 'DANG_O', 'Căn hộ 2PN+1 hiện đại'),
        (10, 'A1508', 65.0, 15, '2026-10-01', 'TRONG', 'Chủ hộ đi định cư nước ngoài, để trống'),
        (11, 'A1602', 78.5, 16, '2026-05-01', 'DANG_O', 'Căn hộ 2PN hướng mát'),
        (12, 'A1605', 92.0, 16, '2026-01-18', 'DANG_O', 'Căn hộ 3PN'),
        (13, 'A1701', 120.0, 17, '2026-01-10', 'DANG_O', 'Căn hộ Dual-Key cao cấp'),
        (14, 'A1704', 70.0, 17, '2026-06-15', 'CHO_THUE', 'Vợ chồng trẻ thuê ở'),
        (15, 'A1801', 145.0, 18, '2026-01-01', 'DANG_O', 'Penthouse sân vườn tầng thượng Tháp A'),
        (16, 'A1802', 138.0, 18, '2026-02-20', 'DANG_O', 'Penthouse Duplex thông tầng'),

        # Tòa Tháp B
        (17, 'B0301', 66.0, 3, '2026-01-12', 'DANG_O', 'Căn hộ 2PN tầng thấp thuận tiện'),
        (18, 'B0305', 74.5, 3, '2026-03-22', 'DANG_O', 'Căn hộ 2PN view nội khu'),
        (19, 'B0402', 95.0, 4, '2026-02-01', 'DANG_O', 'Căn hộ 3 phòng ngủ rộng'),
        (20, 'B0403', 68.0, 4, '2026-10-16', 'DANG_O', 'Hộ mới chuyển đến giữa tháng 10/2026 (CR-003)'),
        (21, 'B0601', 84.0, 6, '2026-01-25', 'DANG_O', 'Căn góc hướng Nam'),
        (22, 'B0604', 71.0, 6, '2026-04-01', 'DANG_O', 'Căn hộ 2PN'),
        (23, 'B0801', 110.0, 8, '2026-01-01', 'DANG_O', 'Penthouse mini tầng trung'),
        (24, 'B0806', 76.0, 8, '2026-05-10', 'CHO_THUE', 'Hộ gia đình thuê kinh doanh online'),
        (25, 'B1002', 89.0, 10, '2026-02-14', 'DANG_O', 'Căn hộ 3PN view công viên'),
        (26, 'B1005', 63.5, 10, '2026-10-21', 'DANG_O', 'Mới nhận bàn giao ngày 21/10/2026 (CR-003)'),
        (27, 'B1104', 64.0, 11, '2026-05-20', 'CHO_THUE', 'Căn hộ 1PN+1 đang cho thuê'),
        (28, 'B1401', 105.0, 14, '2026-01-08', 'DANG_O', 'Căn góc 3PN thoáng mát'),
        (29, 'B1403', 79.0, 14, '2026-03-19', 'DANG_O', 'Căn hộ 2PN'),
        (30, 'B1601', 150.0, 16, '2026-01-01', 'DANG_O', 'Sky Villa Tháp B view toàn cảnh thành phố')
    ]
    cursor.executemany("""
        INSERT INTO HO_KHAU (ma_ho, so_can_ho, dien_tich, so_tang, ngay_chuyen_den, trang_thai, ghi_chu)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, apartments)

    # ================================================================
    # 2. NẠP DANH SÁCH NHÂN KHẨU CƯ DÂN (85 CƯ DÂN ĐẦY ĐỦ GIA ĐÌNH)
    # ================================================================
    residents = [
        # Căn 1: A0301
        (1, 'Hoàng Văn Thái', '001082011101', '1982-04-12', 'NAM', 'Chủ hộ', '0901112201', 'THUONG_TRU'),
        (1, 'Lê Thị Bích Ngọc', '001185011102', '1985-08-23', 'NU', 'Vợ', '0901112202', 'THUONG_TRU'),
        (1, 'Hoàng Minh Khôi', None, '2014-05-10', 'NAM', 'Con', None, 'THUONG_TRU'),

        # Căn 2: A0302
        (2, 'Đỗ Quang Huy', '001079011103', '1979-11-05', 'NAM', 'Chủ hộ', '0902223301', 'THUONG_TRU'),
        (2, 'Nguyễn Thu Thủy', '001181011104', '1981-02-19', 'NU', 'Vợ', '0902223302', 'THUONG_TRU'),
        (2, 'Đỗ Hà My', '001305011105', '2005-09-15', 'NU', 'Con', '0902223303', 'THUONG_TRU'),

        # Căn 3: A0501
        (3, 'Vũ Đình Trọng', '001075011106', '1975-06-30', 'NAM', 'Chủ hộ', '0903334401', 'THUONG_TRU'),
        (3, 'Phạm Thị Hương', '001178011107', '1978-12-01', 'NU', 'Vợ', '0903334402', 'THUONG_TRU'),
        (3, 'Vũ Tuấn Kiệt', '001203011108', '2003-03-21', 'NAM', 'Con', '0903334403', 'THUONG_TRU'),
        (3, 'Vũ Ngọc Diệp', None, '2011-07-14', 'NU', 'Con', None, 'THUONG_TRU'),

        # Căn 4: A0504
        (4, 'Bùi Xuân Phúc', '001090011109', '1990-01-17', 'NAM', 'Chủ hộ', '0904445501', 'TAM_TRU'),
        (4, 'Trần Thanh Thảo', '001192011110', '1992-05-28', 'NU', 'Vợ', '0904445502', 'TAM_TRU'),

        # Căn 5: A0802
        (5, 'Đặng Quốc Khánh', '001068011111', '1968-09-02', 'NAM', 'Chủ hộ', '0905556601', 'THUONG_TRU'),
        (5, 'Ngô Thị Tuyết', '001170011112', '1970-10-15', 'NU', 'Vợ', '0905556602', 'THUONG_TRU'),
        (5, 'Đặng Hoàng Long', '001095011113', '1995-04-08', 'NAM', 'Con', '0905556603', 'THUONG_TRU'),
        (5, 'Lý Mỹ Linh', '001197011114', '1997-11-20', 'NU', 'Con dâu', '0905556604', 'THUONG_TRU'),
        (5, 'Đặng Bảo An', None, '2022-01-10', 'NAM', 'Cháu', None, 'THUONG_TRU'),

        # Căn 6: A1205 (Căn mẫu Nguyễn Văn An)
        (6, 'Nguyễn Văn An', '001085012345', '1985-04-12', 'NAM', 'Chủ hộ', '0911222333', 'THUONG_TRU'),
        (6, 'Trần Thị Bích', '001188054321', '1988-09-20', 'NU', 'Vợ', '0911222334', 'THUONG_TRU'),
        (6, 'Nguyễn Minh Khang', None, '2015-06-01', 'NAM', 'Con', None, 'THUONG_TRU'),
        (6, 'Nguyễn Ngọc Bảo Châu', None, '2019-11-12', 'NU', 'Con', None, 'THUONG_TRU'),

        # Căn 7: A1206
        (7, 'Lê Hoàng Nam', '038090001122', '1990-11-05', 'NAM', 'Chủ hộ', '0933444555', 'THUONG_TRU'),
        (7, 'Vũ Ngọc Mai', '038192003344', '1992-02-14', 'NU', 'Vợ', '0933444556', 'THUONG_TRU'),
        (7, 'Lê Bảo Trâm', None, '2018-08-08', 'NU', 'Con', None, 'THUONG_TRU'),

        # Căn 8: A1501
        (8, 'Trương Minh Tuấn', '001076011115', '1976-03-15', 'NAM', 'Chủ hộ', '0908889901', 'THUONG_TRU'),
        (8, 'Hoàng Lan Anh', '001180011116', '1980-07-22', 'NU', 'Vợ', '0908889902', 'THUONG_TRU'),
        (8, 'Trương Gia Huy', '001204011117', '2004-12-05', 'NAM', 'Con', '0908889903', 'THUONG_TRU'),
        (8, 'Trương Gia Hân', None, '2010-04-18', 'NU', 'Con', None, 'THUONG_TRU'),

        # Căn 9: A1503
        (9, 'Phan Thanh Bình', '001083011118', '1983-08-09', 'NAM', 'Chủ hộ', '0912345101', 'THUONG_TRU'),
        (9, 'Đinh Thị Cẩm Vân', '001186011119', '1986-01-25', 'NU', 'Vợ', '0912345102', 'THUONG_TRU'),
        (9, 'Phan Tuấn Anh', None, '2013-10-30', 'NAM', 'Con', None, 'THUONG_TRU'),

        # Căn 11: A1602
        (11, 'Trịnh Công Sơn', '001087011120', '1987-02-28', 'NAM', 'Chủ hộ', '0913456201', 'THUONG_TRU'),
        (11, 'Mai Phương Thúy', '001189011121', '1989-06-14', 'NU', 'Vợ', '0913456202', 'THUONG_TRU'),
        (11, 'Trịnh Khánh Ngân', None, '2016-09-01', 'NU', 'Con', None, 'THUONG_TRU'),

        # Căn 12: A1605
        (12, 'Lương Thế Thành', '001081011122', '1981-05-19', 'NAM', 'Chủ hộ', '0914567301', 'THUONG_TRU'),
        (12, 'Thúy Diễm', '001184011123', '1984-11-11', 'NU', 'Vợ', '0914567302', 'THUONG_TRU'),
        (12, 'Lương Bảo Bảo', None, '2017-03-03', 'NAM', 'Con', None, 'THUONG_TRU'),

        # Căn 13: A1701
        (13, 'Nguyễn Đức Hải', '001072011124', '1972-12-24', 'NAM', 'Chủ hộ', '0915678401', 'THUONG_TRU'),
        (13, 'Trần Thu Hà', '001175011125', '1975-04-04', 'NU', 'Vợ', '0915678402', 'THUONG_TRU'),
        (13, 'Nguyễn Hải Đăng', '001200011126', '2000-08-16', 'NAM', 'Con', '0915678403', 'THUONG_TRU'),
        (13, 'Nguyễn Hải Yến', '001302011127', '2002-10-29', 'NU', 'Con', '0915678404', 'THUONG_TRU'),

        # Căn 14: A1704
        (14, 'Lâm Vinh Hải', '001093011128', '1993-07-07', 'NAM', 'Chủ hộ', '0916789501', 'TAM_TRU'),
        (14, 'Linh Kỳ', '001195011129', '1995-12-12', 'NU', 'Vợ', '0916789502', 'TAM_TRU'),

        # Căn 15: A1801 (Penthouse)
        (15, 'Vương Đình Quang', '001065011130', '1965-01-01', 'NAM', 'Chủ hộ', '0917890601', 'THUONG_TRU'),
        (15, 'Lê phu nhân Minh Nguyệt', '001169011131', '1969-05-05', 'NU', 'Vợ', '0917890602', 'THUONG_TRU'),
        (15, 'Vương Khang Thịnh', '001092011132', '1992-09-09', 'NAM', 'Con', '0917890603', 'THUONG_TRU'),
        (15, 'Đỗ Mỹ Linh', '001196011133', '1996-10-13', 'NU', 'Con dâu', '0917890604', 'THUONG_TRU'),

        # Căn 16: A1802 (Penthouse)
        (16, 'Hồ Hùng Anh', '001070011134', '1970-06-08', 'NAM', 'Chủ hộ', '0918901701', 'THUONG_TRU'),
        (16, 'Nguyễn Thị Thanh Thủy', '001173011135', '1973-03-27', 'NU', 'Vợ', '0918901702', 'THUONG_TRU'),
        (16, 'Hồ Anh Minh', '001201011136', '2001-11-18', 'NAM', 'Con', '0918901703', 'TAM_VANG'),

        # Căn 17: B0301
        (17, 'Cao Thái Sơn', '001084011137', '1984-09-22', 'NAM', 'Chủ hộ', '0921112201', 'THUONG_TRU'),
        (17, 'Bùi Bích Phương', '001189011138', '1989-09-30', 'NU', 'Vợ', '0921112202', 'THUONG_TRU'),

        # Căn 18: B0305
        (18, 'Hà Anh Tuấn', '001084011139', '1984-12-17', 'NAM', 'Chủ hộ', '0922223301', 'THUONG_TRU'),
        (18, 'Nguyễn Thanh hằng', '001183011140', '1983-07-22', 'NU', 'Vợ', '0922223302', 'THUONG_TRU'),
        (18, 'Hà Minh Quân', None, '2015-04-02', 'NAM', 'Con', None, 'THUONG_TRU'),

        # Căn 19: B0402
        (19, 'Phạm Quỳnh Nga', '001178009988', '1978-07-22', 'NU', 'Chủ hộ', '0944555666', 'THUONG_TRU'),
        (19, 'Đặng Tuấn Kiệt', '001076007766', '1976-03-19', 'NAM', 'Chồng', '0944555667', 'THUONG_TRU'),
        (19, 'Đặng Thảo Tiên', '001301002211', '2001-12-10', 'NU', 'Con', '0944555668', 'TAM_VANG'),

        # Căn 20: B0403 (Hộ chuyển đến giữa tháng 10/2026 - Test CR-003)
        (20, 'Hoàng Bách', '079092005544', '1992-05-30', 'NAM', 'Chủ hộ', '0977888999', 'THUONG_TRU'),
        (20, 'Thanh Thảo', '079194005545', '1994-08-12', 'NU', 'Vợ', '0977888998', 'THUONG_TRU'),

        # Căn 21: B0601
        (21, 'Trần Trọng Nghĩa', '001080011141', '1980-10-10', 'NAM', 'Chủ hộ', '0923334401', 'THUONG_TRU'),
        (21, 'Lê Khánh Huyền', '001182011142', '1982-06-06', 'NU', 'Vợ', '0923334402', 'THUONG_TRU'),
        (21, 'Trần Trọng Nhân', None, '2012-02-20', 'NAM', 'Con', None, 'THUONG_TRU'),

        # Căn 22: B0604
        (22, 'Ngô Kiến Huy', '001088011143', '1988-06-29', 'NAM', 'Chủ hộ', '0924445501', 'THUONG_TRU'),
        (22, 'Khổng Tú Quỳnh', '001191011144', '1991-11-22', 'NU', 'Vợ', '0924445502', 'THUONG_TRU'),

        # Căn 23: B0801
        (23, 'Đoàn Nguyên Đức', '024075008899', '1975-01-01', 'NAM', 'Chủ hộ', '0988777666', 'THUONG_TRU'),
        (23, 'Ngô Phương Lan', '024179008811', '1979-08-18', 'NU', 'Vợ', '0988777665', 'THUONG_TRU'),
        (23, 'Đoàn Hoàng Nam', '024202008822', '2002-05-15', 'NAM', 'Con', '0988777664', 'THUONG_TRU'),

        # Căn 24: B0806
        (24, 'Huỳnh Minh Hưng', '001086011145', '1986-10-02', 'NAM', 'Chủ hộ', '0925556601', 'TAM_TRU'),
        (24, 'Võ Hoàng Yến', '001188011146', '1988-10-29', 'NU', 'Vợ', '0925556602', 'TAM_TRU'),

        # Căn 25: B1002
        (25, 'Nguyễn Công Phượng', '001095011147', '1995-01-21', 'NAM', 'Chủ hộ', '0926667701', 'THUONG_TRU'),
        (25, 'Tô Ngọc Viên Minh', '001195011148', '1995-08-19', 'NU', 'Vợ', '0926667702', 'THUONG_TRU'),
        (25, 'Nguyễn Công Minh', None, '2021-08-15', 'NAM', 'Con', None, 'THUONG_TRU'),

        # Căn 26: B1005 (Chuyển đến 21/10/2026 - CR-003)
        (26, 'Nguyễn Quang Hải', '001097011149', '1997-04-12', 'NAM', 'Chủ hộ', '0927778801', 'THUONG_TRU'),
        (26, 'Chu Thanh Huyền', '001199011150', '1999-12-01', 'NU', 'Vợ', '0927778802', 'THUONG_TRU'),

        # Căn 27: B1104
        (27, 'Trịnh Ngọc Quý', '040095003322', '1995-10-10', 'NAM', 'Chủ hộ', '0966111222', 'TAM_TRU'),

        # Căn 28: B1401
        (28, 'Đỗ Hùng Dũng', '001093011151', '1993-09-08', 'NAM', 'Chủ hộ', '0928889901', 'THUONG_TRU'),
        (28, 'Triệu Mộc Trinh', '001196011152', '1996-03-14', 'NU', 'Vợ', '0928889902', 'THUONG_TRU'),
        (28, 'Đỗ Gia Bảo', None, '2019-10-20', 'NAM', 'Con', None, 'THUONG_TRU'),

        # Căn 29: B1403
        (29, 'Quế Ngọc Hải', '001093011153', '1993-05-15', 'NAM', 'Chủ hộ', '0929990001', 'THUONG_TRU'),
        (29, 'Dương Thùy Phương', '001195011154', '1995-11-08', 'NU', 'Vợ', '0929990002', 'THUONG_TRU'),
        (29, 'Quế Ngọc Kim Ngân', None, '2018-07-25', 'NU', 'Con', None, 'THUONG_TRU'),

        # Căn 30: B1601 (Sky Villa)
        (30, 'Phạm Nhật Minh', '001068011155', '1968-08-08', 'NAM', 'Chủ hộ', '0989999888', 'THUONG_TRU'),
        (30, 'Phạm Thu Hương', '001171011156', '1971-02-02', 'NU', 'Vợ', '0989999887', 'THUONG_TRU'),
        (30, 'Phạm Nhật Quân', '001098011157', '1998-06-18', 'NAM', 'Con', '0989999886', 'THUONG_TRU')
    ]
    cursor.executemany("""
        INSERT INTO NHAN_KHAU (ma_ho, ho_ten, so_cccd, ngay_sinh, gioi_tinh, quan_he_chu_ho, so_dien_thoai, trang_thai)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, residents)

    # Cập nhật tự động ma_chu_ho cho tất cả các hộ khẩu có nhân khẩu là 'Chủ hộ'
    cursor.execute("""
        UPDATE HO_KHAU
        SET ma_chu_ho = (
            SELECT ma_nk FROM NHAN_KHAU
            WHERE NHAN_KHAU.ma_ho = HO_KHAU.ma_ho AND NHAN_KHAU.quan_he_chu_ho = 'Chủ hộ'
            LIMIT 1
        )
    """)

    # ================================================================
    # 3. NẠP TÀI KHOẢN NGƯỜI DÙNG & CƯ DÂN (MẬT KHẨU ĐÃ BĂM CÓ MUỐI)
    # ================================================================
    users = [
        ('admin', hash_password('admin123'), 'Quản lý viên Hệ thống', 'ADMIN', None, '0901000111', 'HOAT_DONG'),
        ('bql_truongban', hash_password('bql123'), 'Ông Trần Quốc Tuấn (Trưởng BQL)', 'BAN_QUAN_LY', None, '0902000222', 'HOAT_DONG'),
        ('bql_phoban', hash_password('bql123'), 'Bà Lê Thu Hà (Phó BQL)', 'BAN_QUAN_LY', None, '0902000229', 'HOAT_DONG'),
        ('ketoan_minh', hash_password('ketoan123'), 'Kế toán Nguyễn Hồng Minh', 'KE_TOAN', None, '0903000333', 'HOAT_DONG'),
        ('ketoan_lan', hash_password('ketoan123'), 'Thu ngân Vũ Thị Lan', 'KE_TOAN', None, '0904000444', 'HOAT_DONG'),
        ('cudan_a1205', hash_password('123456'), 'Chủ hộ Nguyễn Văn An (A1205)', 'CU_DAN', 6, '0911222333', 'HOAT_DONG'),
        ('cudan_a0301', hash_password('123456'), 'Chủ hộ Hoàng Văn Thái (A0301)', 'CU_DAN', 1, '0901112201', 'HOAT_DONG'),
        ('cudan_a1801', hash_password('123456'), 'Chủ hộ Vương Đình Quang (A1801)', 'CU_DAN', 15, '0917890601', 'HOAT_DONG'),
        ('cudan_b0402', hash_password('123456'), 'Chủ hộ Phạm Quỳnh Nga (B0402)', 'CU_DAN', 19, '0944555666', 'HOAT_DONG'),
        ('cudan_b0801', hash_password('123456'), 'Chủ hộ Đoàn Nguyên Đức (B0801)', 'CU_DAN', 23, '0988777666', 'HOAT_DONG'),
        ('cudan_b1104', hash_password('123456'), 'Cư dân Trịnh Ngọc Quý (B1104)', 'CU_DAN', 27, '0966111222', 'HOAT_DONG'),
        ('cudan_b1601', hash_password('123456'), 'Chủ hộ Phạm Nhật Minh (B1601)', 'CU_DAN', 30, '0989999888', 'HOAT_DONG')
    ]
    cursor.executemany("""
        INSERT INTO NGUOI_DUNG (ten_dang_nhap, mat_khau, ho_ten, vai_tro, ma_ho, so_dien_thoai, trang_thai)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, users)

    # ================================================================
    # 4. NẠP HỒ SƠ TẠM TRÚ / TẠM VẮNG
    # ================================================================
    cursor.execute("SELECT ma_nk, ho_ten FROM NHAN_KHAU")
    nk_map = {row["ho_ten"]: row["ma_nk"] for row in cursor.fetchall()}

    temp_records = [
        (nk_map.get('Đặng Thảo Tiên', 55), 'TAM_VANG', '2026-09-01', '2026-12-30', 'Đi du học trao đổi ngắn hạn tại Singapore'),
        (nk_map.get('Trịnh Ngọc Quý', 72), 'TAM_TRU', '2026-05-20', '2027-05-20', 'Kỹ sư CNTT thuê căn hộ B1104 làm việc tại Hà Nội'),
        (nk_map.get('Bùi Xuân Phúc', 11), 'TAM_TRU', '2026-03-01', '2027-03-01', 'Gia đình chuyên gia thuê căn hộ A0504'),
        (nk_map.get('Hồ Anh Minh', 49), 'TAM_VANG', '2026-08-15', '2027-06-15', 'Du học Thạc sĩ Tài chính tại Vương Quốc Anh'),
        (nk_map.get('Lâm Vinh Hải', 40), 'TAM_TRU', '2026-06-15', '2027-06-15', 'Đăng ký tạm trú dài hạn tại căn hộ A1704'),
        (nk_map.get('Huỳnh Minh Hưng', 65), 'TAM_TRU', '2026-05-10', '2027-05-10', 'Thuê căn hộ B0806 sinh sống và làm việc')
    ]
    cursor.executemany("""
        INSERT INTO TAM_TRU_TAM_VANG (ma_nk, loai, tu_ngay, den_ngay, ly_do)
        VALUES (?, ?, ?, ?, ?)
    """, temp_records)

    # ================================================================
    # 5. NẠP DANH SÁCH 52 PHƯƠNG TIỆN GỬI XE (XE MÁY, Ô TÔ, XE ĐẠP ĐIỆN)
    # ================================================================
    vehicles = [
        (1, '29B1-112.01', 'XE_MAY', 'Honda AirBlade Đen', '2026-01-12', 'DANG_GUI'),
        (1, '29B1-112.02', 'XE_MAY', 'Yamaha Grande Trắng', '2026-01-12', 'DANG_GUI'),
        (2, '30H-451.22', 'O_TO', 'Mazda CX-5 Đỏ', '2026-02-16', 'DANG_GUI'),
        (2, '29C1-334.11', 'XE_MAY', 'Honda Lead Bạc', '2026-02-16', 'DANG_GUI'),
        (3, '30K-118.99', 'O_TO', 'Toyota Cross Đen', '2026-01-22', 'DANG_GUI'),
        (3, '29D2-551.09', 'XE_MAY', 'Honda SH Mode Xám', '2026-01-22', 'DANG_GUI'),
        (3, '29D2-551.10', 'XE_MAY', 'Honda Wave Alpha', '2026-01-22', 'DANG_GUI'),
        (4, '29E1-778.12', 'XE_MAY', 'Piaggio Vespa Sprint', '2026-03-02', 'DANG_GUI'),
        (5, '30G-882.15', 'O_TO', 'Hyundai SantaFe Trắng', '2026-01-06', 'DANG_GUI'),
        (5, '29F1-901.23', 'XE_MAY', 'Honda SH 150i Đen', '2026-01-06', 'DANG_GUI'),
        (5, '29F1-901.24', 'XE_MAY', 'Honda Vision Xanh', '2026-01-06', 'DANG_GUI'),
        (6, '29A-888.99', 'O_TO', 'Mazda 3 Trắng', '2026-01-16', 'DANG_GUI'),
        (6, '29B1-123.45', 'XE_MAY', 'Honda SH 150i Đen', '2026-01-16', 'DANG_GUI'),
        (6, '29B1-678.90', 'XE_MAY', 'Honda Vision Đỏ', '2026-01-16', 'DANG_GUI'),
        (7, '36B1-456.78', 'XE_MAY', 'Yamaha Exciter Xanh', '2026-03-11', 'DANG_GUI'),
        (7, '36B1-999.11', 'XE_MAY', 'Honda Lead Bạc', '2026-03-11', 'DANG_GUI'),
        (8, '30K-567.89', 'O_TO', 'Mercedes-Benz GLC 200', '2026-02-02', 'DANG_GUI'),
        (8, '29G1-223.44', 'XE_MAY', 'Honda SH 160i Trắng', '2026-02-02', 'DANG_GUI'),
        (9, '30E-332.10', 'O_TO', 'Kia Seltos Vàng Đen', '2026-04-15', 'DANG_GUI'),
        (9, '29H1-665.21', 'XE_MAY', 'Yamaha Janus Hồng', '2026-04-15', 'DANG_GUI'),
        (11, '29K1-119.88', 'XE_MAY', 'Honda AirBlade Xanh', '2026-05-03', 'DANG_GUI'),
        (11, '29K1-119.89', 'XE_MAY', 'Honda Vision Trắng', '2026-05-03', 'DANG_GUI'),
        (12, '30F-774.55', 'O_TO', 'Ford Territory Đen', '2026-01-20', 'DANG_GUI'),
        (12, '29L1-443.22', 'XE_MAY', 'Honda Lead Đỏ', '2026-01-20', 'DANG_GUI'),
        (13, '30H-990.01', 'O_TO', 'BMW 320i Sportline', '2026-01-12', 'DANG_GUI'),
        (13, '29M1-887.11', 'XE_MAY', 'Honda SH 150i Xám', '2026-01-12', 'DANG_GUI'),
        (13, '29M1-887.12', 'XE_MAY', 'Piaggio Liberty Trắng', '2026-01-12', 'DANG_GUI'),
        (14, '29N1-332.09', 'XE_MAY', 'Honda Vario 160', '2026-06-16', 'DANG_GUI'),
        (15, '30K-999.99', 'O_TO', 'Lexus RX350 Luxury', '2026-01-02', 'DANG_GUI'),
        (15, '30H-888.66', 'O_TO', 'VinFast VF8 Plus', '2026-01-02', 'DANG_GUI'),
        (15, '29P1-999.01', 'XE_MAY', ' Vespa GTS Super 300', '2026-01-02', 'DANG_GUI'),
        (16, '30G-777.88', 'O_TO', 'Audi Q5 Trắng', '2026-02-22', 'DANG_GUI'),
        (16, '29S1-554.33', 'XE_MAY', 'Honda SH Mode Bạc', '2026-02-22', 'DANG_GUI'),
        (17, '29T1-102.34', 'XE_MAY', 'Honda Future Xanh', '2026-01-14', 'DANG_GUI'),
        (18, '30A-654.32', 'O_TO', 'Honda CR-V Trắng', '2026-03-25', 'DANG_GUI'),
        (18, '29U1-765.43', 'XE_MAY', 'Honda Vision Đen', '2026-03-25', 'DANG_GUI'),
        (19, '30E-555.66', 'O_TO', 'Toyota Camry 2.5Q Đen', '2026-02-02', 'DANG_GUI'),
        (19, '29C1-777.88', 'XE_MAY', 'Piaggio Vespa Trắng', '2026-02-02', 'DANG_GUI'),
        (20, '59P2-333.44', 'XE_MAY', 'Honda AirBlade Đen', '2026-10-16', 'DANG_GUI'),
        (21, '30F-123.89', 'O_TO', 'Mitsubishi Xpander Bạc', '2026-01-26', 'DANG_GUI'),
        (21, '29V1-234.56', 'XE_MAY', 'Honda Lead Xanh', '2026-01-26', 'DANG_GUI'),
        (22, '29X1-876.54', 'XE_MAY', 'Yamaha NVX Đen', '2026-04-02', 'DANG_GUI'),
        (23, '30H-999.99', 'O_TO', 'Mercedes-Benz GLC 300', '2026-01-05', 'DANG_GUI'),
        (23, '30G-123.45', 'O_TO', 'VinFast VF8 Eco Xanh', '2026-01-05', 'DANG_GUI'),
        (23, '29D1-111.22', 'XE_MAY', 'Honda Vision Xanh', '2026-01-05', 'DANG_GUI'),
        (24, '29Y1-345.67', 'XE_MAY', 'Honda Winner X', '2026-05-12', 'DANG_GUI'),
        (25, '30K-321.65', 'O_TO', 'Peugeot 3008 Cam', '2026-02-15', 'DANG_GUI'),
        (25, '29Z1-654.98', 'XE_MAY', 'Honda SH 150i Trắng', '2026-02-15', 'DANG_GUI'),
        (26, '30K-668.86', 'O_TO', 'Range Rover Evoque', '2026-10-21', 'DANG_GUI'),
        (27, '37B2-654.32', 'XE_MAY', 'Honda Wave Alpha', '2026-05-21', 'DANG_GUI'),
        (28, '30H-445.66', 'O_TO', 'Subaru Forester Xanh', '2026-01-10', 'DANG_GUI'),
        (29, '29B2-998.77', 'XE_MAY', 'Honda SH Mode Đỏ', '2026-03-20', 'DANG_GUI'),
        (30, '30K-888.88', 'O_TO', 'Porsche Cayenne Coupe', '2026-01-02', 'DANG_GUI'),
        (30, '30K-666.66', 'O_TO', 'VinFast VF9 Plus', '2026-01-02', 'DANG_GUI')
    ]
    cursor.executemany("""
        INSERT INTO PHUONG_TIEN (ma_ho, bien_so, loai_xe, ten_xe, ngay_dang_ky, trang_thai)
        VALUES (?, ?, ?, ?, ?, ?)
    """, vehicles)

    # ================================================================
    # 6. NẠP DANH MỤC 8 KHOẢN THU CHUẨN SRS CHƯƠNG 4 (ĐƠN GIÁ SỐ NGUYÊN VNĐ)
    # ================================================================
    fees = [
        (1, 'Phí dịch vụ chung cư', 'BAT_BUOC', 'THEO_DIEN_TICH', 12000, 'Thu hàng tháng theo diện tích thông thủy (12.000đ/m²)', 'DANG_AP_DUNG'),
        (2, 'Phí quản lý vận hành tòa nhà', 'BAT_BUOC', 'THEO_DIEN_TICH', 7000, 'Chi phí bảo trì thang máy, an ninh, lễ tân (7.000đ/m²)', 'DANG_AP_DUNG'),
        (3, 'Phí trông giữ xe máy', 'BAT_BUOC', 'THEO_XE_MAY', 70000, 'Thu theo số lượng xe máy thực tế đang gửi (70.000đ/xe/tháng)', 'DANG_AP_DUNG'),
        (4, 'Phí trông giữ xe ô tô', 'BAT_BUOC', 'THEO_O_TO', 1200000, 'Thu theo số lượng ô tô gửi hầm B1-B2 (1.200.000đ/xe/tháng)', 'DANG_AP_DUNG'),
        (5, 'Tiền điện sinh hoạt (Thu hộ)', 'THU_HO', 'NHAP_TAY', 0, 'Thu hộ Điện lực EVN theo hóa đơn thực tế từng hộ', 'DANG_AP_DUNG'),
        (6, 'Tiền nước sinh hoạt (Thu hộ)', 'THU_HO', 'NHAP_TAY', 0, 'Thu hộ Công ty Nước sạch theo đồng hồ đo thực tế', 'DANG_AP_DUNG'),
        (7, 'Quỹ vì người nghèo & Từ thiện', 'TU_NGUYEN', 'THEO_HO', 100000, 'Đóng góp tự nguyện khuyến nghị theo từng hộ gia đình', 'DANG_AP_DUNG'),
        (8, 'Phí trông giữ xe đạp điện', 'BAT_BUOC', 'THEO_XE_DAP_DIEN', 40000, 'Thu theo số lượng xe đạp điện đang gửi (40.000đ/xe/tháng)', 'DANG_AP_DUNG')
    ]
    cursor.executemany("""
        INSERT INTO KHOAN_THU (ma_kt, ten_khoan_thu, loai, cach_tinh, don_gia, ghi_chu, trang_thai)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, fees)

    # ================================================================
    # 7. NẠP 2 ĐỢT THU PHÍ: THÁNG 10/2026 & THÁNG 11/2026
    # ================================================================
    periods = [
        (1, 'Thu phí định kỳ Tháng 10/2026', '2026-10', '2026-10-01', '2026-10-25', 'DANG_MO'),
        (2, 'Thu phí định kỳ Tháng 11/2026', '2026-11', '2026-11-01', '2026-11-25', 'DANG_MO')
    ]
    cursor.executemany("""
        INSERT INTO DOT_THU (ma_dot, ten_dot, thang_nam, ngay_bat_dau, han_nop, trang_thai)
        VALUES (?, ?, ?, ?, ?, ?)
    """, periods)

    # ================================================================
    # 8. SINH CHI TIẾT PHẢI THU & PHIẾU THU CHO 29 CĂN HỘ ĐANG Ở / CHO THUÊ
    # ================================================================
    veh_counts = {}
    for v in vehicles:
        m_ho, _, l_xe, _, _, _ = v
        if m_ho not in veh_counts:
            veh_counts[m_ho] = {'XE_MAY': 0, 'O_TO': 0, 'XE_DAP_DIEN': 0}
        veh_counts[m_ho][l_xe] = veh_counts[m_ho].get(l_xe, 0) + 1

    owner_names = {}
    for r in residents:
        if r[4] == 'Chủ hộ':
            owner_names[r[0]] = r[1]

    ct_id = 1
    pt_seq = 1
    chi_tiet_rows = []
    phieu_thu_rows = []

    for apt in apartments:
        ma_ho, so_can_ho, dien_tich, so_tang, ngay_chuyen_den, trang_thai, _ = apt
        if trang_thai == 'TRONG':
            continue

        xm_cnt = veh_counts.get(ma_ho, {}).get('XE_MAY', 0)
        oto_cnt = veh_counts.get(ma_ho, {}).get('O_TO', 0)
        xdd_cnt = veh_counts.get(ma_ho, {}).get('XE_DAP_DIEN', 0)
        chu_ho = owner_names.get(ma_ho, f'Cư dân {so_can_ho}')

        # ------------------------------------------------------------
        # A. ĐỢT 1: THÁNG 10/2026 (Chuẩn quy tắc CR-003 30 ngày & làm tròn 100đ)
        # ------------------------------------------------------------
        phi_dv_10, note_dv_10 = calc_prorated_area_fee(dien_tich, 12000, '2026-10', ngay_chuyen_den)
        phi_ql_10, note_ql_10 = calc_prorated_area_fee(dien_tich, 7000, '2026-10', ngay_chuyen_den)
        phi_xm_10 = int(xm_cnt * 70000)
        phi_oto_10 = int(oto_cnt * 1200000)
        phi_xdd_10 = int(xdd_cnt * 40000)
        phi_dien_10 = int(380000 + (ma_ho % 7) * 95000 + int(dien_tich * 4500))
        phi_nuoc_10 = int(95000 + (ma_ho % 5) * 28000)

        items_oct = [
            (1, phi_dv_10, note_dv_10),
            (2, phi_ql_10, note_ql_10),
        ]
        if phi_xm_10 > 0:
            items_oct.append((3, phi_xm_10, f"{xm_cnt} xe máy x 70.000đ"))
        if phi_oto_10 > 0:
            items_oct.append((4, phi_oto_10, f"{oto_cnt} ô tô x 1.200.000đ"))
        if phi_xdd_10 > 0:
            items_oct.append((8, phi_xdd_10, f"{xdd_cnt} xe đạp điện x 40.000đ"))
        items_oct.append((5, phi_dien_10, f"Hóa đơn EVN T10/2026 - Căn {so_can_ho}"))
        items_oct.append((6, phi_nuoc_10, f"Hóa đơn Nước sạch T10/2026 - Căn {so_can_ho}"))

        is_debtor_oct = ma_ho in (19, 24, 27)
        for ma_kt, phai_nop, note in items_oct:
            if not is_debtor_oct or ma_kt in (1, 2):
                da_nop = phai_nop
                tt = 'DA_NOP_DU'
            elif ma_ho == 19 and ma_kt == 4:
                da_nop = 600000
                tt = 'NOP_THIEU'
            else:
                da_nop = 0
                tt = 'CHUA_NOP'

            chi_tiet_rows.append((ct_id, 1, ma_ho, ma_kt, phai_nop, da_nop, tt, note))
            if da_nop > 0:
                ma_phieu = f"PT-202610-{pt_seq:04d}"
                ma_gd = f"GD-202610-{pt_seq:04d}"
                pt_method = 'CHUYEN_KHOAN' if (ma_ho + ma_kt) % 2 == 0 else 'TIEN_MAT'
                day_paid = 10 + (ma_ho % 14)
                phieu_thu_rows.append((
                    ma_phieu, ma_gd, ct_id, da_nop, f"2026-10-{day_paid:02d} 09:30:00",
                    chu_ho, pt_method, 4 if pt_seq % 2 == 0 else 5,
                    f"Thu phí Tháng 10/2026 căn {so_can_ho}"
                ))
                pt_seq += 1
            ct_id += 1

        # ------------------------------------------------------------
        # B. ĐỢT 2: THÁNG 11/2026
        # ------------------------------------------------------------
        phi_dv_11, note_dv_11 = calc_prorated_area_fee(dien_tich, 12000, '2026-11', ngay_chuyen_den)
        phi_ql_11, note_ql_11 = calc_prorated_area_fee(dien_tich, 7000, '2026-11', ngay_chuyen_den)
        phi_xm_11 = int(xm_cnt * 70000)
        phi_oto_11 = int(oto_cnt * 1200000)
        phi_xdd_11 = int(xdd_cnt * 40000)
        phi_dien_11 = int(350000 + (ma_ho % 6) * 85000 + int(dien_tich * 4200))
        phi_nuoc_11 = int(90000 + (ma_ho % 4) * 25000)

        items_nov = [
            (1, phi_dv_11, note_dv_11),
            (2, phi_ql_11, note_ql_11),
        ]
        if phi_xm_11 > 0:
            items_nov.append((3, phi_xm_11, f"{xm_cnt} xe máy x 70.000đ"))
        if phi_oto_11 > 0:
            items_nov.append((4, phi_oto_11, f"{oto_cnt} ô tô x 1.200.000đ"))
        if phi_xdd_11 > 0:
            items_nov.append((8, phi_xdd_11, f"{xdd_cnt} xe đạp điện x 40.000đ"))
        items_nov.append((5, phi_dien_11, f"Hóa đơn EVN T11/2026 - Căn {so_can_ho}"))
        items_nov.append((6, phi_nuoc_11, f"Hóa đơn Nước sạch T11/2026 - Căn {so_can_ho}"))

        for ma_kt, phai_nop, note in items_nov:
            if ma_ho == 6:
                if ma_kt in (1, 3):
                    da_nop = phai_nop
                    tt = 'DA_NOP_DU'
                else:
                    da_nop = 0
                    tt = 'CHUA_NOP'
            elif ma_ho in (1, 2, 3, 5, 8, 12, 13, 15, 16, 17, 21, 23, 25, 28, 30):
                if ma_kt in (1, 2, 3, 4, 8):
                    da_nop = phai_nop
                    tt = 'DA_NOP_DU'
                else:
                    da_nop = 0
                    tt = 'CHUA_NOP'
            else:
                da_nop = 0
                tt = 'CHUA_NOP'

            chi_tiet_rows.append((ct_id, 2, ma_ho, ma_kt, phai_nop, da_nop, tt, note))
            if da_nop > 0:
                ma_phieu = f"PT-202611-{pt_seq:04d}"
                ma_gd = f"GD-202611-{pt_seq:04d}"
                phieu_thu_rows.append((
                    ma_phieu, ma_gd, ct_id, da_nop, f"2026-11-0{(ma_ho % 8) + 1} 14:15:00",
                    chu_ho, 'CHUYEN_KHOAN', 4,
                    f"Thanh toán VietQR 24/7 kỳ T11/2026 căn {so_can_ho}"
                ))
                pt_seq += 1
            ct_id += 1

    cursor.executemany("""
        INSERT INTO CHI_TIET_THU (ma_ct, ma_dot, ma_ho, ma_kt, so_tien_phai_nop, so_tien_da_nop, trang_thai, ghi_chu)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, chi_tiet_rows)

    cursor.executemany("""
        INSERT INTO PHIEU_THU (ma_phieu, ma_giao_dich, ma_ct, so_tien, ngay_nop, nguoi_nop, phuong_thuc, ma_tk_thu, ghi_chu)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, phieu_thu_rows)

    # ================================================================
    # 9. NẠP DỮ LIỆU ĐỀ XUẤT & KIẾN NGHỊ CỦA CƯ DÂN TỚI BAN QUẢN LÝ
    # ================================================================
    proposals = [
        (6, 'SUA_CHUA', 'Đề nghị kiểm tra đèn chiếu sáng hành lang tầng 12 Tháp A',
         'Bóng đèn LED trước cửa căn hộ A1205 và A1206 bị nhấp nháy từ tối qua, nhờ kỹ thuật tòa nhà kiểm tra thay mới.',
         'Nguyễn Văn An', '0911222333', 'DA_XU_LY',
         'Ban Quản Lý đã cử kỹ thuật điện lên thay mới bóng LED 18W lúc 10h00 sáng. Cảm ơn cư dân đã phản ánh!',
         'Ông Trần Quốc Tuấn (Trưởng BQL)', '2026-11-02 08:30:00', '2026-11-02 10:45:00'),
        (6, 'AN_NINH', 'Đăng ký thi công lắp đặt rèm cửa & tủ bếp căn A1205',
         'Gia đình tôi xin phép đăng ký cho thợ vào lắp tủ bếp từ 09h00 đến 16h00 ngày thứ Bảy cuối tuần này.',
         'Nguyễn Văn An', '0911222333', 'DA_DUYET',
         'Ban Quản Lý phê duyệt đăng ký thi công. Đề nghị thợ xuất trình CCCD tại quầy bảo vệ sảnh A và giữ vệ sinh chung.',
         'Ông Trần Quốc Tuấn (Trưởng BQL)', '2026-11-05 14:10:00', '2026-11-05 15:00:00'),
        (19, 'THU_PHI', 'Thắc mắc về phí gửi xe ô tô tháng 11/2026',
         'Gia đình muốn hỏi thủ tục đăng ký chuyển từ vé tháng sang vé quý cho xe Camry 30E-555.66 có được giảm giá không?',
         'Phạm Quỳnh Nga', '0944555666', 'CHO_DUYET', None, None, '2026-11-07 09:20:00', None),
        (23, 'VE_SINH', 'Góp ý tăng cường cây xanh tại sảnh chờ tầng 1 Tháp B',
         'Đề xuất BQL bổ sung thêm chậu cây cảnh và ghế chờ cho khách tại khu vực lễ tân Tháp B.',
         'Đoàn Nguyên Đức', '0988777666', 'DANG_XU_LY',
         'Ban Quản Lý đã tiếp nhận ý kiến và đang làm việc với đơn vị cây xanh cảnh quan để bố trí trong tuần tới.',
         'Bà Lê Thu Hà (Phó BQL)', '2026-11-06 16:40:00', '2026-11-07 08:15:00'),
        (15, 'TIEN_ICH', 'Đề nghị bảo dưỡng hệ thống thang máy VIP Tháp A',
         'Thang máy số 03 đi lên tầng 18 thỉnh thoảng có tiếng kêu nhẹ khi đóng cửa, đề nghị đội bảo trì kiểm tra định kỳ.',
         'Vương Đình Quang', '0917890601', 'CHO_DUYET', None, None, '2026-11-08 11:00:00', None),
        (27, 'TIEN_ICH', 'Xin cấp thêm 01 thẻ từ thang máy cho căn hộ B1104',
         'Do mới có thêm người thân đến ở cùng, tôi xin đăng ký làm thêm 01 thẻ từ cư dân tầng 11.',
         'Trịnh Ngọc Quý', '0966111222', 'CHO_DUYET', None, None, '2026-11-08 15:20:00', None)
    ]
    cursor.executemany("""
        INSERT INTO YEU_CAU_KIEN_NGHI
        (ma_ho, loai_yeu_cau, tieu_de, noi_dung, nguoi_gui, sdt_nguoi_gui, trang_thai, phan_hoi, nguoi_duyet, ngay_gui, ngay_xu_ly)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, proposals)

    print(f"[DB] Đã khởi tạo thành công: {len(apartments)} căn hộ, {len(residents)} cư dân, {len(vehicles)} phương tiện, {len(chi_tiet_rows)} bản ghi phí!")
