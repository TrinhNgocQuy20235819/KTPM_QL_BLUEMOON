"""CSDL riêng của module; không đọc, sửa hoặc reset database.db của demo cũ."""

import sqlite3
from pathlib import Path

from .security import hash_password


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
    finally:
        conn.close()
