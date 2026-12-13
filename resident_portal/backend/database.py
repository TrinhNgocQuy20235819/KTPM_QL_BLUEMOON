"""CSDL riêng của module; không đọc, sửa hoặc reset database.db của demo cũ."""

import sqlite3
from pathlib import Path

from .security import hash_password

RECEIPT_SCHEMA = """
    ma_phieu TEXT PRIMARY KEY,
    ma_yeu_cau TEXT UNIQUE,
    ma_giao_dich TEXT REFERENCES GIAO_DICH_THANH_TOAN(ma_giao_dich) ON DELETE RESTRICT,
    ma_ct INTEGER NOT NULL REFERENCES CHI_TIET_THU(ma_ct) ON DELETE RESTRICT,
    ma_tk_nop INTEGER NOT NULL REFERENCES NGUOI_DUNG(ma_tk) ON DELETE RESTRICT,
    so_tien INTEGER NOT NULL CHECK (so_tien > 0),
    ngay_nop TEXT NOT NULL,
    nguoi_nop TEXT NOT NULL,
    phuong_thuc TEXT NOT NULL CHECK (phuong_thuc IN ('TIEN_MAT', 'CHUYEN_KHOAN', 'MO_PHONG')),
    ma_tk_thu INTEGER REFERENCES NGUOI_DUNG(ma_tk) ON DELETE RESTRICT,
    ghi_chu TEXT,
    CHECK (ma_giao_dich IS NOT NULL OR ma_yeu_cau IS NOT NULL)
"""


def connect(database_path):
    conn = sqlite3.connect(str(database_path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize(database_path, *, demo=False):
    Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(database_path)
    try:
        with conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS HO_KHAU (
                    ma_ho INTEGER PRIMARY KEY,
                    so_can_ho TEXT NOT NULL UNIQUE,
                    dien_tich REAL NOT NULL CHECK (dien_tich > 0),
                    so_tang INTEGER NOT NULL,
                    ten_chu_ho TEXT NOT NULL,
                    so_dien_thoai TEXT,
                    trang_thai TEXT NOT NULL DEFAULT 'DANG_O',
                    ngay_chuyen_den TEXT
                );
                CREATE TABLE IF NOT EXISTS NHAN_KHAU (
                    ma_nk INTEGER PRIMARY KEY,
                    ma_ho INTEGER NOT NULL REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE,
                    ho_ten TEXT NOT NULL,
                    ngay_sinh TEXT,
                    gioi_tinh TEXT CHECK (gioi_tinh IN ('NAM', 'NU', 'KHAC')),
                    so_cccd TEXT UNIQUE,
                    quan_he_chu_ho TEXT NOT NULL,
                    so_dien_thoai TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_nhan_khau_ma_ho ON NHAN_KHAU(ma_ho);
                CREATE TABLE IF NOT EXISTS PHUONG_TIEN (
                    ma_pt INTEGER PRIMARY KEY,
                    ma_ho INTEGER NOT NULL REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE,
                    loai_xe TEXT NOT NULL CHECK (loai_xe IN ('XE_MAY', 'O_TO', 'XE_DAP_DIEN')),
                    bien_so TEXT NOT NULL,
                    bien_so_chuan TEXT NOT NULL UNIQUE,
                    ten_xe TEXT,
                    ngay_dang_ky TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_phuong_tien_ma_ho ON PHUONG_TIEN(ma_ho);
                CREATE TABLE IF NOT EXISTS YEU_CAU_KIEN_NGHI (
                    ma_yc INTEGER PRIMARY KEY AUTOINCREMENT,
                    ma_ho INTEGER NOT NULL REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE,
                    tieu_de TEXT NOT NULL,
                    loai_yeu_cau TEXT NOT NULL CHECK (loai_yeu_cau IN
                        ('SUA_CHUA', 'AN_NINH', 'VE_SINH', 'THU_PHI', 'TIEN_ICH', 'KHAC')),
                    noi_dung TEXT NOT NULL,
                    ngay_gui TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    nguoi_gui TEXT,
                    trang_thai TEXT NOT NULL DEFAULT 'CHO_DUYET' CHECK (trang_thai IN
                        ('CHO_DUYET', 'DA_DUYET', 'DANG_XU_LY', 'DA_XU_LY', 'TU_CHOI')),
                    phan_hoi TEXT,
                    ngay_duyet TEXT,
                    nguoi_duyet TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_yeu_cau_ma_ho ON YEU_CAU_KIEN_NGHI(ma_ho, ma_yc);
                CREATE TABLE IF NOT EXISTS KHOAN_THU (
                    ma_kt INTEGER PRIMARY KEY,
                    ten_khoan_thu TEXT NOT NULL,
                    loai TEXT NOT NULL CHECK (loai IN ('BAT_BUOC', 'THU_HO', 'TU_NGUYEN')),
                    cach_tinh TEXT NOT NULL,
                    don_gia INTEGER NOT NULL DEFAULT 0 CHECK (don_gia >= 0),
                    kich_hoat INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS DOT_THU (
                    ma_dot INTEGER PRIMARY KEY,
                    ten_dot TEXT NOT NULL,
                    thang_nam TEXT NOT NULL UNIQUE,
                    ngay_bat_dau TEXT NOT NULL,
                    han_nop TEXT NOT NULL,
                    trang_thai TEXT NOT NULL DEFAULT 'DANG_THU' CHECK (trang_thai IN ('DANG_THU', 'DA_KHOA')),
                    du_lieu_mau INTEGER NOT NULL DEFAULT 0 CHECK (du_lieu_mau IN (0, 1))
                );
                CREATE TABLE IF NOT EXISTS CHI_TIET_THU (
                    ma_ct INTEGER PRIMARY KEY,
                    ma_dot INTEGER NOT NULL REFERENCES DOT_THU(ma_dot),
                    ma_ho INTEGER NOT NULL REFERENCES HO_KHAU(ma_ho),
                    ma_kt INTEGER NOT NULL REFERENCES KHOAN_THU(ma_kt),
                    so_tien_phai_nop INTEGER NOT NULL CHECK (so_tien_phai_nop >= 0),
                    so_tien_da_nop INTEGER NOT NULL DEFAULT 0
                        CHECK (so_tien_da_nop >= 0 AND so_tien_da_nop <= so_tien_phai_nop),
                    ghi_chu TEXT,
                    UNIQUE(ma_dot, ma_ho, ma_kt)
                );
                CREATE INDEX IF NOT EXISTS idx_chi_tiet_thu_ho_dot ON CHI_TIET_THU(ma_ho, ma_dot);
                CREATE TABLE IF NOT EXISTS NGUOI_DUNG (
                    ma_tk INTEGER PRIMARY KEY,
                    ten_dang_nhap TEXT NOT NULL UNIQUE,
                    mat_khau_hash TEXT NOT NULL,
                    ho_ten TEXT NOT NULL,
                    vai_tro TEXT NOT NULL CHECK (
                        vai_tro IN ('CU_DAN', 'ADMIN', 'BAN_QUAN_TRI', 'KE_TOAN')
                    ),
                    ma_ho INTEGER REFERENCES HO_KHAU(ma_ho) ON DELETE SET NULL,
                    so_dien_thoai TEXT,
                    trang_thai TEXT NOT NULL DEFAULT 'HOAT_DONG'
                        CHECK (trang_thai IN ('HOAT_DONG', 'KHOA'))
                );
                CREATE TABLE IF NOT EXISTS PHIEN_DANG_NHAP (
                    token_hash TEXT PRIMARY KEY,
                    ma_tk INTEGER NOT NULL REFERENCES NGUOI_DUNG(ma_tk) ON DELETE CASCADE,
                    csrf_token TEXT NOT NULL,
                    het_han INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS LAN_DANG_NHAP_SAI (
                    ma_lan INTEGER PRIMARY KEY,
                    dia_chi_ip TEXT NOT NULL,
                    thoi_diem INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_login_ip_time
                    ON LAN_DANG_NHAP_SAI(dia_chi_ip, thoi_diem);
            """)
            initialize_payments(conn)
            # Chỉ seed khi được yêu cầu và CSDL chưa có tài khoản, không ghi đè dữ liệu.
            if demo and conn.execute("SELECT COUNT(*) FROM NGUOI_DUNG").fetchone()[0] == 0:
                conn.executemany("""
                    INSERT INTO HO_KHAU
                    (ma_ho, so_can_ho, dien_tich, so_tang, ten_chu_ho,
                     so_dien_thoai, trang_thai, ngay_chuyen_den)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, [
                    (1, "A1205", 85.5, 12, "Nguyễn Văn An", "0911222333", "DANG_O", "2026-01-10"),
                    (2, "B0402", 95, 4, "Phạm Quỳnh Nga", "0977666555", "DANG_O", "2026-01-05"),
                ])
                conn.executemany("""
                    INSERT INTO NGUOI_DUNG
                    (ten_dang_nhap, mat_khau_hash, ho_ten, vai_tro, ma_ho, so_dien_thoai)
                    VALUES (?, ?, ?, 'CU_DAN', ?, ?)
                """, [
                    ("cudan_a1205", hash_password("123456"), "Nguyễn Văn An", 1, "0911222333"),
                    ("cudan_b0402", hash_password("123456"), "Phạm Quỳnh Nga", 2, "0977666555"),
                ])
            # Bổ sung chủ hộ từ dữ liệu đã có, không đoán ngày sinh/giới tính/CCCD.
            # Không cập nhật hay tạo lại bản ghi đã tồn tại khi khởi động lại.
            conn.execute("""
                INSERT INTO NHAN_KHAU (ma_ho, ho_ten, quan_he_chu_ho)
                SELECT h.ma_ho, h.ten_chu_ho, 'Chủ hộ' FROM HO_KHAU h
                WHERE TRIM(h.ten_chu_ho) <> '' AND NOT EXISTS (
                    SELECT 1 FROM NHAN_KHAU n
                    WHERE n.ma_ho = h.ma_ho AND n.quan_he_chu_ho = 'Chủ hộ'
                )
            """)
            if demo:
                seed_billing_demo(conn)
    finally:
        conn.close()


def initialize_payments(conn):
    """Nâng schema thanh toán nguyên tử, giữ nguyên nội dung phiếu thu cũ."""
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS GIAO_DICH_THANH_TOAN (
            ma_giao_dich TEXT PRIMARY KEY,
            ma_ho INTEGER NOT NULL REFERENCES HO_KHAU(ma_ho) ON DELETE RESTRICT,
            ma_tk_nop INTEGER NOT NULL REFERENCES NGUOI_DUNG(ma_tk) ON DELETE RESTRICT,
            phan_bo TEXT NOT NULL,
            ngay_tao TEXT NOT NULL
        )
    """)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(PHIEU_THU)")}
    if not columns:
        conn.execute(f"CREATE TABLE PHIEU_THU ({RECEIPT_SCHEMA})")
    elif "ma_giao_dich" not in columns:
        conn.execute(f"CREATE TABLE PHIEU_THU_MIGRATION ({RECEIPT_SCHEMA})")
        conn.execute("""
            INSERT INTO PHIEU_THU_MIGRATION
                (ma_phieu, ma_yeu_cau, ma_ct, ma_tk_nop, so_tien, ngay_nop, nguoi_nop, phuong_thuc)
            SELECT ma_phieu, ma_yeu_cau, ma_ct, ma_tk_nop, so_tien, ngay_nop, nguoi_nop, phuong_thuc
            FROM PHIEU_THU
        """)
        conn.execute("DROP TABLE PHIEU_THU")
        conn.execute("ALTER TABLE PHIEU_THU_MIGRATION RENAME TO PHIEU_THU")
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_phieu_thu_giao_dich_ct
        ON PHIEU_THU(ma_giao_dich, ma_ct)
    """)


def seed_billing_demo(conn):
    """Số liệu minh họa cố định, không phải thuật toán lập kỳ hoặc tính phí."""
    if (conn.execute("SELECT 1 FROM DOT_THU LIMIT 1").fetchone()
            or conn.execute("SELECT 1 FROM KHOAN_THU LIMIT 1").fetchone()):
        return
    apartments = conn.execute("SELECT ma_ho, so_can_ho FROM HO_KHAU WHERE so_can_ho IN ('A1205', 'B0402')").fetchall()
    if not apartments:
        return
    conn.executemany("""
        INSERT INTO KHOAN_THU (ma_kt, ten_khoan_thu, loai, cach_tinh, don_gia)
        VALUES (?, ?, ?, ?, ?)
    """, [
        (1, "Phí dịch vụ chung cư", "BAT_BUOC", "THEO_DIEN_TICH", 12000),
        (2, "Phí quản lý vận hành", "BAT_BUOC", "THEO_DIEN_TICH", 7000),
        (3, "Tiền điện sinh hoạt", "THU_HO", "NHAP_TAY", 0),
        (4, "Tiền nước sinh hoạt", "THU_HO", "NHAP_TAY", 0),
        (5, "Quỹ Vì người nghèo", "TU_NGUYEN", "THEO_HO", 50000),
    ])
    conn.executemany("""
        INSERT INTO DOT_THU (ma_dot, ten_dot, thang_nam, ngay_bat_dau, han_nop, du_lieu_mau)
        VALUES (?, ?, ?, ?, ?, 1)
    """, [
        (1, "Thu phí tháng 10/2026", "2026-10", "2026-10-01", "2026-10-25"),
        (2, "Thu phí tháng 11/2026", "2026-11", "2026-11-01", "2026-11-16"),
    ])
    # (Khoản thu, phải nộp, đã nộp kỳ 10); kỳ 11 minh họa chưa nộp.
    samples = {
        "A1205": [(1, 1026000, 1026000), (2, 598500, 300000), (3, 650000, 650000), (4, 180000, 0), (5, 50000, 0)],
        "B0402": [(1, 1140000, 0), (2, 665000, 665000), (3, 720000, 250000), (4, 210000, 210000), (5, 50000, 50000)],
    }
    for apartment in apartments:
        for period_id in (1, 2):
            conn.executemany("""
                INSERT INTO CHI_TIET_THU (ma_dot, ma_ho, ma_kt, so_tien_phai_nop, so_tien_da_nop)
                VALUES (?, ?, ?, ?, ?)
            """, [(period_id, apartment["ma_ho"], fee_id, due, paid if period_id == 1 else 0)
                  for fee_id, due, paid in samples[apartment["so_can_ho"]]])
