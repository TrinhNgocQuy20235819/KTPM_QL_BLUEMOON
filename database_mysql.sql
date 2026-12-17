-- =================================================================================
-- HỆ THỐNG QUẢN LÝ THU PHÍ CHUNG CƯ BLUE MOON (BMFM)
-- Kịch bản Cơ sở dữ liệu chuẩn MySQL / MariaDB (10 Bảng thực thể chuẩn 3NF - SRS Chương 4)
-- Dùng để import trực tiếp vào MySQL Workbench / phpMyAdmin / DBeaver
-- =================================================================================

CREATE DATABASE IF NOT EXISTS bluemoon_fee_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE bluemoon_fee_db;

SET FOREIGN_KEY_CHECKS = 0;

-- 1. Bảng Tài khoản người dùng & Phân quyền (RBAC)
DROP TABLE IF EXISTS NGUOI_DUNG;
CREATE TABLE NGUOI_DUNG (
    ma_tk INT AUTO_INCREMENT PRIMARY KEY,
    ten_dang_nhap VARCHAR(50) NOT NULL UNIQUE,
    mat_khau VARCHAR(255) NOT NULL,
    ho_ten VARCHAR(100) NOT NULL,
    vai_tro ENUM('ADMIN', 'BAN_QUAN_TRI', 'KE_TOAN', 'CU_DAN') NOT NULL DEFAULT 'KE_TOAN',
    ma_ho INT NULL,
    so_dien_thoai VARCHAR(15),
    trang_thai ENUM('CHO_DUYET', 'HOAT_DONG', 'KHOA') NOT NULL DEFAULT 'HOAT_DONG',
    ngay_tao DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Bảng Hộ khẩu / Căn hộ chung cư
DROP TABLE IF EXISTS HO_KHAU;
CREATE TABLE HO_KHAU (
    ma_ho INT AUTO_INCREMENT PRIMARY KEY,
    so_can_ho VARCHAR(20) NOT NULL UNIQUE,
    dien_tich DECIMAL(10, 2) NOT NULL CHECK (dien_tich > 0),
    so_tang INT NOT NULL,
    ma_chu_ho INT NULL,
    ngay_chuyen_den DATE NOT NULL,
    trang_thai ENUM('DANG_O', 'TRONG', 'CHO_THUE') NOT NULL DEFAULT 'DANG_O',
    ghi_chu TEXT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Bảng Nhân khẩu / Cư dân sinh sống
DROP TABLE IF EXISTS NHAN_KHAU;
CREATE TABLE NHAN_KHAU (
    ma_nk INT AUTO_INCREMENT PRIMARY KEY,
    ma_ho INT NOT NULL,
    ho_ten VARCHAR(100) NOT NULL,
    so_cccd VARCHAR(20) UNIQUE,
    ngay_sinh DATE NOT NULL,
    gioi_tinh ENUM('NAM', 'NU', 'KHAC') NOT NULL,
    quan_he_chu_ho VARCHAR(50) NOT NULL,
    so_dien_thoai VARCHAR(15),
    trang_thai ENUM('THUONG_TRU', 'TAM_TRU', 'TAM_VANG', 'DA_CHUYEN_DI') NOT NULL DEFAULT 'THUONG_TRU',
    CONSTRAINT fk_nk_hokhau FOREIGN KEY (ma_ho) REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Thêm khóa ngoại tham chiếu chủ hộ và tài khoản cư dân sau khi đã có bảng HO_KHAU và NHAN_KHAU
ALTER TABLE HO_KHAU
ADD CONSTRAINT fk_hk_chuho FOREIGN KEY (ma_chu_ho) REFERENCES NHAN_KHAU(ma_nk) ON DELETE SET NULL;

ALTER TABLE NGUOI_DUNG
ADD CONSTRAINT fk_nd_hokhau FOREIGN KEY (ma_ho) REFERENCES HO_KHAU(ma_ho) ON DELETE SET NULL;

-- 4. Bảng Đăng ký Tạm trú / Tạm vắng
DROP TABLE IF EXISTS TAM_TRU_TAM_VANG;
CREATE TABLE TAM_TRU_TAM_VANG (
    ma_ttv INT AUTO_INCREMENT PRIMARY KEY,
    ma_nk INT NOT NULL,
    loai ENUM('TAM_TRU', 'TAM_VANG') NOT NULL,
    tu_ngay DATE NOT NULL,
    den_ngay DATE NOT NULL,
    ly_do TEXT,
    ngay_tao DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_ttv_ngay CHECK (den_ngay >= tu_ngay),
    CONSTRAINT fk_ttv_nhankhau FOREIGN KEY (ma_nk) REFERENCES NHAN_KHAU(ma_nk) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Bảng Phương tiện gửi xe căn hộ
DROP TABLE IF EXISTS PHUONG_TIEN;
CREATE TABLE PHUONG_TIEN (
    ma_pt INT AUTO_INCREMENT PRIMARY KEY,
    ma_ho INT NOT NULL,
    bien_so VARCHAR(20) NOT NULL UNIQUE,
    loai_xe ENUM('XE_MAY', 'O_TO', 'XE_DAP_DIEN') NOT NULL,
    ten_xe VARCHAR(100),
    ngay_dang_ky DATE NOT NULL,
    trang_thai ENUM('DANG_GUI', 'DA_HUY') NOT NULL DEFAULT 'DANG_GUI',
    CONSTRAINT fk_pt_hokhau FOREIGN KEY (ma_ho) REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Bảng Danh mục Khoản thu & Đơn giá động (Đơn giá nguyên VNĐ)
DROP TABLE IF EXISTS KHOAN_THU;
CREATE TABLE KHOAN_THU (
    ma_kt INT AUTO_INCREMENT PRIMARY KEY,
    ten_khoan_thu VARCHAR(150) NOT NULL,
    loai ENUM('BAT_BUOC', 'TU_NGUYEN', 'THU_HO') NOT NULL,
    cach_tinh ENUM('THEO_DIEN_TICH', 'THEO_XE_MAY', 'THEO_O_TO', 'THEO_XE_DAP_DIEN', 'THEO_HO', 'NHAP_TAY') NOT NULL,
    don_gia DECIMAL(18, 0) NOT NULL DEFAULT 0 CHECK (don_gia >= 0),
    ghi_chu TEXT,
    trang_thai ENUM('DANG_AP_DUNG', 'NGUNG_AP_DUNG') NOT NULL DEFAULT 'DANG_AP_DUNG'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. Bảng Đợt thu phí định kỳ theo tháng
DROP TABLE IF EXISTS DOT_THU;
CREATE TABLE DOT_THU (
    ma_dot INT AUTO_INCREMENT PRIMARY KEY,
    ten_dot VARCHAR(150) NOT NULL,
    thang_nam VARCHAR(7) NOT NULL UNIQUE,
    ngay_bat_dau DATE NOT NULL,
    han_nop DATE NOT NULL,
    trang_thai ENUM('DANG_MO', 'DA_KHOA') NOT NULL DEFAULT 'DANG_MO'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 8. Bảng Chi tiết phải thu của từng hộ trong đợt thu (ON DELETE RESTRICT bảo vệ lịch sử tài chính)
DROP TABLE IF EXISTS CHI_TIET_THU;
CREATE TABLE CHI_TIET_THU (
    ma_ct INT AUTO_INCREMENT PRIMARY KEY,
    ma_dot INT NOT NULL,
    ma_ho INT NOT NULL,
    ma_kt INT NOT NULL,
    so_tien_phai_nop DECIMAL(18, 0) NOT NULL DEFAULT 0,
    so_tien_da_nop DECIMAL(18, 0) NOT NULL DEFAULT 0,
    trang_thai ENUM('CHUA_NOP', 'NOP_THIEU', 'DA_NOP_DU') NOT NULL DEFAULT 'CHUA_NOP',
    ghi_chu TEXT,
    UNIQUE KEY uk_dot_ho_kt (ma_dot, ma_ho, ma_kt),
    CONSTRAINT fk_ct_dot FOREIGN KEY (ma_dot) REFERENCES DOT_THU(ma_dot) ON DELETE RESTRICT,
    CONSTRAINT fk_ct_ho FOREIGN KEY (ma_ho) REFERENCES HO_KHAU(ma_ho) ON DELETE RESTRICT,
    CONSTRAINT fk_ct_kt FOREIGN KEY (ma_kt) REFERENCES KHOAN_THU(ma_kt) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 9. Bảng Phiếu thu / Biên lai thanh toán (Hỗ trợ gộp lô ma_giao_dich & UNIQUE(ma_giao_dich, ma_ct))
DROP TABLE IF EXISTS PHIEU_THU;
CREATE TABLE PHIEU_THU (
    ma_pt INT AUTO_INCREMENT PRIMARY KEY,
    ma_phieu VARCHAR(30) NOT NULL UNIQUE,
    ma_giao_dich VARCHAR(50) NULL,
    ma_ct INT NOT NULL,
    so_tien DECIMAL(18, 0) NOT NULL CHECK (so_tien > 0),
    ngay_nop DATETIME DEFAULT CURRENT_TIMESTAMP,
    nguoi_nop VARCHAR(100) NOT NULL,
    phuong_thuc ENUM('TIEN_MAT', 'CHUYEN_KHOAN') NOT NULL DEFAULT 'TIEN_MAT',
    ma_tk_thu INT NULL,
    ghi_chu TEXT,
    UNIQUE KEY uk_giaodich_ct (ma_giao_dich, ma_ct),
    CONSTRAINT fk_phieu_ct FOREIGN KEY (ma_ct) REFERENCES CHI_TIET_THU(ma_ct) ON DELETE RESTRICT,
    CONSTRAINT fk_phieu_tk FOREIGN KEY (ma_tk_thu) REFERENCES NGUOI_DUNG(ma_tk) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 10. Bảng Yêu cầu & Kiến nghị của Cư dân gửi Ban Quản Trị (UC14)
DROP TABLE IF EXISTS YEU_CAU_KIEN_NGHI;
CREATE TABLE YEU_CAU_KIEN_NGHI (
    ma_yc INT AUTO_INCREMENT PRIMARY KEY,
    ma_ho INT NOT NULL,
    loai_yeu_cau VARCHAR(50) NOT NULL DEFAULT 'SUA_CHUA',
    tieu_de VARCHAR(200) NOT NULL,
    noi_dung TEXT NOT NULL,
    nguoi_gui VARCHAR(100),
    sdt_nguoi_gui VARCHAR(15),
    trang_thai ENUM('CHO_DUYET', 'DA_DUYET', 'DANG_XU_LY', 'DA_XU_LY', 'TU_CHOI') NOT NULL DEFAULT 'CHO_DUYET',
    phan_hoi TEXT,
    nguoi_duyet VARCHAR(100),
    ngay_gui DATETIME DEFAULT CURRENT_TIMESTAMP,
    ngay_xu_ly DATETIME NULL,
    CONSTRAINT fk_yc_hokhau FOREIGN KEY (ma_ho) REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;
