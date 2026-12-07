# -*- coding: utf-8 -*-
"""
Khởi tạo cơ sở dữ liệu SQLite3 và nạp dữ liệu mẫu ban đầu cho dự án BMFM
"""
import sqlite3
import os
from backend.config import DB_FILE

def get_db():
    """Tạo kết nối đến cơ sở dữ liệu SQLite và trả về kết nối dạng row_factory"""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_database(force_reinit=False):
    """Khởi tạo bảng và nạp dữ liệu mẫu ban đầu nếu CSDL chưa tồn tại"""
    conn = get_db()
    cursor = conn.cursor()

    if force_reinit:
        for t in ['PHIEU_THU', 'CHI_TIET_THU', 'DOT_THU', 'KHOAN_THU', 'PHUONG_TIEN', 'TAM_TRU_TAM_VANG', 'NHAN_KHAU', 'NGUOI_DUNG', 'HO_KHAU', 'YEU_CAU_KIEN_NGHI']:
            cursor.execute(f"DROP TABLE IF EXISTS {t}")
        conn.commit()

    # 1. Bảng NGUOI_DUNG (Tài khoản cán bộ & Cư dân/Khách - RBAC)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS NGUOI_DUNG (
        ma_tk INTEGER PRIMARY KEY AUTOINCREMENT,
        ten_dang_nhap TEXT NOT NULL UNIQUE,
        mat_khau TEXT NOT NULL,
        ho_ten TEXT NOT NULL,
        vai_tro TEXT NOT NULL CHECK(vai_tro IN ('ADMIN', 'BAN_QUAN_TRI', 'KE_TOAN', 'CU_DAN')),
        ma_ho INTEGER,
        so_dien_thoai TEXT,
        trang_thai TEXT NOT NULL DEFAULT 'HOAT_DONG' CHECK(trang_thai IN ('HOAT_DONG', 'KHOA')),
        ngay_tao TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(ma_ho) REFERENCES HO_KHAU(ma_ho) ON DELETE SET NULL
    )
    """)

    # Đảm bảo cột ma_ho tồn tại nếu CSDL đã khởi tạo từ trước
    try:
        cursor.execute("ALTER TABLE NGUOI_DUNG ADD COLUMN ma_ho INTEGER")
    except Exception:
        pass

    # 2. Bảng HO_KHAU (Căn hộ)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS HO_KHAU (
        ma_ho INTEGER PRIMARY KEY AUTOINCREMENT,
        so_can_ho TEXT NOT NULL UNIQUE,
        dien_tich REAL NOT NULL,
        so_tang INTEGER NOT NULL DEFAULT 1,
        ma_chu_ho INTEGER,
        trang_thai TEXT NOT NULL DEFAULT 'DANG_O' CHECK(trang_thai IN ('DANG_O', 'TRONG', 'CHO_THUE')),
        ngay_chuyen_den TEXT DEFAULT '2026-01-01',
        ngay_tao TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 3. Bảng NHAN_KHAU (Cư dân)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS NHAN_KHAU (
        ma_nk INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_ho INTEGER NOT NULL,
        ho_ten TEXT NOT NULL,
        ngay_sinh TEXT NOT NULL,
        gioi_tinh TEXT NOT NULL DEFAULT 'NAM' CHECK(gioi_tinh IN ('NAM', 'NU', 'KHAC')),
        so_cccd TEXT UNIQUE,
        quan_he_chu_ho TEXT NOT NULL,
        so_dien_thoai TEXT,
        ngay_tao TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(ma_ho) REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE
    )
    """)

    # 4. Bảng TAM_TRU_TAM_VANG (Biến động cư trú)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS TAM_TRU_TAM_VANG (
        ma_ttv INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_nk INTEGER NOT NULL,
        loai TEXT NOT NULL CHECK(loai IN ('TAM_TRU', 'TAM_VANG')),
        tu_ngay TEXT NOT NULL,
        den_ngay TEXT NOT NULL,
        ly_do TEXT,
        ngay_tao TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(ma_nk) REFERENCES NHAN_KHAU(ma_nk) ON DELETE CASCADE
    )
    """)

    # 5. Bảng PHUONG_TIEN (Xe cộ đăng ký gửi)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS PHUONG_TIEN (
        ma_pt INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_ho INTEGER NOT NULL,
        loai_xe TEXT NOT NULL CHECK(loai_xe IN ('XE_MAY', 'O_TO', 'XE_DAP_DIEN')),
        bien_so TEXT NOT NULL,
        ten_xe TEXT,
        ngay_dang_ky TEXT DEFAULT CURRENT_DATE,
        FOREIGN KEY(ma_ho) REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE
    )
    """)

    # 6. Bảng KHOAN_THU (Danh mục các khoản thu & Đơn giá cấu hình linh hoạt)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS KHOAN_THU (
        ma_kt INTEGER PRIMARY KEY AUTOINCREMENT,
        ten_khoan_thu TEXT NOT NULL,
        loai TEXT NOT NULL CHECK(loai IN ('BAT_BUOC', 'TU_NGUYEN', 'THU_HO')),
        cach_tinh TEXT NOT NULL CHECK(cach_tinh IN ('THEO_DIEN_TICH', 'THEO_XE_MAY', 'THEO_O_TO', 'THEO_XE_DAP_DIEN', 'THEO_HO', 'NHAP_TAY')),
        don_gia REAL NOT NULL DEFAULT 0,
        ghi_chu TEXT,
        kich_hoat INTEGER NOT NULL DEFAULT 1
    )
    """)

    # 7. Bảng DOT_THU (Đợt thu phí theo kỳ tháng/năm)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS DOT_THU (
        ma_dot INTEGER PRIMARY KEY AUTOINCREMENT,
        ten_dot TEXT NOT NULL,
        thang_nam TEXT NOT NULL UNIQUE,
        ngay_bat_dau TEXT NOT NULL,
        han_nop TEXT NOT NULL,
        trang_thai TEXT NOT NULL DEFAULT 'DANG_THU' CHECK(trang_thai IN ('DANG_THU', 'DA_KHOA')),
        ngay_tao TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 8. Bảng CHI_TIET_THU (Chi tiết tiền từng hộ phải nộp theo từng khoản)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS CHI_TIET_THU (
        ma_ct INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_dot INTEGER NOT NULL,
        ma_ho INTEGER NOT NULL,
        ma_kt INTEGER NOT NULL,
        so_tien_phai_nop INTEGER NOT NULL DEFAULT 0,
        so_tien_da_nop INTEGER NOT NULL DEFAULT 0,
        trang_thai TEXT NOT NULL DEFAULT 'CHUA_NOP' CHECK(trang_thai IN ('CHUA_NOP', 'NOP_THIEU', 'DA_NOP_DU')),
        ghi_chu TEXT,
        FOREIGN KEY(ma_dot) REFERENCES DOT_THU(ma_dot) ON DELETE CASCADE,
        FOREIGN KEY(ma_ho) REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE,
        FOREIGN KEY(ma_kt) REFERENCES KHOAN_THU(ma_kt) ON DELETE CASCADE,
        UNIQUE(ma_dot, ma_ho, ma_kt)
    )
    """)

    # 9. Bảng PHIEU_THU (Biên lai thu tiền)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS PHIEU_THU (
        ma_phieu TEXT PRIMARY KEY,
        ma_ct INTEGER NOT NULL,
        ma_giao_dich TEXT,
        so_tien INTEGER NOT NULL,
        ngay_nop TEXT DEFAULT CURRENT_TIMESTAMP,
        nguoi_nop TEXT NOT NULL,
        phuong_thuc TEXT NOT NULL DEFAULT 'TIEN_MAT' CHECK(phuong_thuc IN ('TIEN_MAT', 'CHUYEN_KHOAN')),
        ma_tk_thu INTEGER,
        ghi_chu TEXT,
        FOREIGN KEY(ma_ct) REFERENCES CHI_TIET_THU(ma_ct) ON DELETE CASCADE,
        FOREIGN KEY(ma_tk_thu) REFERENCES NGUOI_DUNG(ma_tk) ON DELETE SET NULL
    )
    """)

    # Nâng cấp CSDL cũ: thêm cột ma_giao_dich và khóa UNIQUE(ma_giao_dich, ma_ct) (NFR-PAY-01)
    try:
        cursor.execute("ALTER TABLE PHIEU_THU ADD COLUMN ma_giao_dich TEXT")
    except Exception:
        pass
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_phieu_thu_giao_dich ON PHIEU_THU(ma_giao_dich, ma_ct)")

    # 10. Bảng YEU_CAU_KIEN_NGHI (Đề xuất & Kiến nghị của các phòng gửi tới Ban Quản Trị / Admin duyệt)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS YEU_CAU_KIEN_NGHI (
        ma_yc INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_ho INTEGER NOT NULL,
        tieu_de TEXT NOT NULL,
        loai_yeu_cau TEXT NOT NULL CHECK(loai_yeu_cau IN ('SUA_CHUA', 'AN_NINH', 'VE_SINH', 'THU_PHI', 'TIEN_ICH', 'KHAC')),
        noi_dung TEXT NOT NULL,
        ngay_gui TEXT DEFAULT CURRENT_TIMESTAMP,
        nguoi_gui TEXT,
        trang_thai TEXT NOT NULL DEFAULT 'CHO_DUYET' CHECK(trang_thai IN ('CHO_DUYET', 'DA_DUYET', 'DANG_XU_LY', 'DA_XU_LY', 'TU_CHOI')),
        phan_hoi TEXT,
        ngay_duyet TEXT,
        nguoi_duyet TEXT,
        FOREIGN KEY(ma_ho) REFERENCES HO_KHAU(ma_ho) ON DELETE CASCADE
    )
    """)

    # Kiểm tra xem đã có dữ liệu mẫu mở rộng chưa (nếu < 20 căn hộ thì nạp CSDL đầy đủ)
    cursor.execute("SELECT COUNT(*) as cnt FROM HO_KHAU")
    if force_reinit or cursor.fetchone()['cnt'] < 20:
        # Xóa sạch dữ liệu cũ theo thứ tự khóa ngoại
        for t in ['PHIEU_THU', 'CHI_TIET_THU', 'DOT_THU', 'KHOAN_THU', 'PHUONG_TIEN', 'TAM_TRU_TAM_VANG', 'NHAN_KHAU', 'NGUOI_DUNG', 'HO_KHAU']:
            cursor.execute(f"DELETE FROM {t}")
        try:
            cursor.execute("DELETE FROM sqlite_sequence")
        except Exception:
            pass

        # 1. BẢNG HO_KHAU (29 căn hộ phân bố 3 tháp A, B, C)
        apartments = [
            (1, 'A0201', 68.50, 2, 'DANG_O', '2025-05-10'),
            (2, 'A0402', 72.00, 4, 'DANG_O', '2025-06-15'),
            (3, 'A0603', 85.50, 6, 'CHO_THUE', '2026-03-01'),
            (4, 'A0801', 82.00, 8, 'DANG_O', '2025-08-20'),
            (5, 'A1002', 95.00, 10, 'DANG_O', '2025-09-01'),
            (6, 'A1205', 85.50, 12, 'DANG_O', '2026-01-10'),
            (7, 'A1206', 70.00, 12, 'DANG_O', '2026-02-15'),
            (8, 'A1403', 105.00, 14, 'DANG_O', '2025-11-12'),
            (9, 'A1602', 115.00, 16, 'DANG_O', '2025-12-05'),
            (10, 'A1801', 145.00, 18, 'DANG_O', '2025-04-01'),
            (11, 'B0202', 55.00, 2, 'TRONG', '2026-10-01'),
            (12, 'B0301', 65.00, 3, 'DANG_O', '2026-01-15'),
            (13, 'B0402', 95.00, 4, 'DANG_O', '2026-01-05'),
            (14, 'B0403', 65.50, 4, 'DANG_O', '2026-10-16'),
            (15, 'B0601', 78.00, 6, 'DANG_O', '2025-07-20'),
            (16, 'B0705', 88.00, 7, 'CHO_THUE', '2026-02-01'),
            (17, 'B0902', 92.50, 9, 'DANG_O', '2025-10-10'),
            (18, 'B1104', 102.00, 11, 'DANG_O', '2025-08-15'),
            (19, 'B1203', 86.00, 12, 'DANG_O', '2026-04-10'),
            (20, 'B1502', 130.00, 15, 'DANG_O', '2025-03-20'),
            (21, 'C0302', 58.00, 3, 'TRONG', '2026-10-01'),
            (22, 'C0501', 75.00, 5, 'DANG_O', '2025-09-18'),
            (23, 'C0604', 82.50, 6, 'DANG_O', '2026-02-28'),
            (24, 'C0802', 90.00, 8, 'DANG_O', '2025-11-05'),
            (25, 'C1005', 98.00, 10, 'DANG_O', '2025-06-30'),
            (26, 'C1201', 85.00, 12, 'CHO_THUE', '2026-05-15'),
            (27, 'C1501', 120.00, 15, 'DANG_O', '2026-03-01'),
            (28, 'C1502', 75.00, 15, 'DANG_O', '2026-04-20'),
            (29, 'C1703', 140.00, 17, 'DANG_O', '2025-01-10')
        ]
        cursor.executemany("INSERT INTO HO_KHAU (ma_ho, so_can_ho, dien_tich, so_tang, trang_thai, ngay_chuyen_den) VALUES (?, ?, ?, ?, ?, ?)", apartments)

        # 2. BẢNG NHAN_KHAU (80 cư dân)
        residents = [
            (1, 1, 'Trương Văn Hùng', '1978-04-12', 'NAM', '001078001122', 'Chủ hộ', '0912111222'),
            (2, 1, 'Nguyễn Thị Kim', '1982-09-18', 'NU', '001182003344', 'Vợ', '0912111333'),
            (3, 1, 'Trương Tuấn Anh', '2010-03-25', 'NAM', '001210005566', 'Con', None),
            (4, 2, 'Đoàn Quốc Toàn', '1983-11-05', 'NAM', '001083002233', 'Chủ hộ', '0983222333'),
            (5, 2, 'Ngô Thúy Hiền', '1986-07-22', 'NU', '001186004455', 'Vợ', '0983222444'),
            (6, 2, 'Đoàn Hải Đăng', '2014-08-14', 'NAM', '001214006677', 'Con', None),
            (7, 3, 'Kim Jin-woo', '1985-02-14', 'NAM', '079085001234', 'Chủ hộ', '0909123456'),
            (8, 3, 'Lee Seo-yeon', '1989-10-20', 'NU', '079189004321', 'Vợ', '0909654321'),
            (9, 4, 'Đỗ Văn Minh', '1972-06-30', 'NAM', '001072008899', 'Chủ hộ', '0913888999'),
            (10, 4, 'Lê Tuyết Mai', '1976-12-15', 'NU', '001176007788', 'Vợ', '0913888777'),
            (11, 4, 'Đỗ Thu Hương', '2004-05-19', 'NU', '001204009900', 'Con', '0913888666'),
            (12, 5, 'Bùi Công Tuấn', '1980-01-18', 'NAM', '001080003311', 'Chủ hộ', '0978333111'),
            (13, 5, 'Tạ Minh Tâm', '1984-04-26', 'NU', '001184005522', 'Vợ', '0978333222'),
            (14, 5, 'Bùi Tuấn Kiệt', '2013-12-08', 'NAM', '001213007733', 'Con', None),
            (15, 6, 'Nguyễn Văn An', '1980-05-12', 'NAM', '001080012345', 'Chủ hộ', '0911222333'),
            (16, 6, 'Trần Thị Mai', '1984-08-20', 'NU', '001184054321', 'Vợ', '0911222444'),
            (17, 6, 'Nguyễn Minh Quân', '2012-11-10', 'NAM', '001212009876', 'Con', None),
            (18, 7, 'Lê Hoàng Long', '1975-02-28', 'NAM', '001075034567', 'Chủ hộ', '0988777666'),
            (19, 7, 'Hoàng Thu Thảo', '1979-09-14', 'NU', '001179045678', 'Vợ', '0988777555'),
            (20, 7, 'Lê Gia Hưng', '2008-07-02', 'NAM', '001208056789', 'Con', '0988777444'),
            (21, 8, 'Phạm Văn Hải', '1976-08-19', 'NAM', '001076014422', 'Chủ hộ', '0914144222'),
            (22, 8, 'Đinh Ngọc Lan', '1981-03-24', 'NU', '001181015533', 'Vợ', '0914144333'),
            (23, 8, 'Phạm Hải Nam', '2009-10-15', 'NAM', '001209016644', 'Con', None),
            (24, 8, 'Phạm Thùy Chi', '2016-04-12', 'NU', '001216017755', 'Con', None),
            (25, 9, 'Mai Văn Thịnh', '1982-12-01', 'NAM', '001082016611', 'Chủ hộ', '0916166111'),
            (26, 9, 'Nguyễn Phương Oanh', '1987-05-18', 'NU', '001187017722', 'Vợ', '0916166222'),
            (27, 9, 'Mai Anh Thư', '2015-06-20', 'NU', '001215018833', 'Con', None),
            (28, 10, 'Vương Đình Quang', '1969-10-10', 'NAM', '001069018800', 'Chủ hộ', '0918188000'),
            (29, 10, 'Lâm Thúy Nga', '1974-02-14', 'NU', '001174019911', 'Vợ', '0918188111'),
            (30, 10, 'Vương Đình Khang', '2001-08-25', 'NAM', '001201020022', 'Con', '0918188222'),
            (31, 10, 'Vương Minh Châu', '2007-11-30', 'NU', '001207021133', 'Con', None),
            (32, 12, 'Cao Văn Bách', '1991-03-15', 'NAM', '001091003301', 'Chủ hộ', '0933033001'),
            (33, 12, 'Đào Yến Nhi', '1994-07-28', 'NU', '001194004402', 'Vợ', '0933033002'),
            (34, 13, 'Phạm Quỳnh Nga', '1990-09-15', 'NU', '001190087654', 'Chủ hộ', '0977666555'),
            (35, 13, 'Nguyễn Tiến Dũng', '1988-11-20', 'NAM', '001088098765', 'Chồng', '0977666444'),
            (36, 13, 'Nguyễn Bảo Ngọc', '2018-04-10', 'NU', '001218001122', 'Con', None),
            (37, 14, 'Vũ Đức Thành', '1992-12-05', 'NAM', '001092043210', 'Chủ hộ', '0966555444'),
            (38, 14, 'Bùi Phương Thảo', '1995-06-18', 'NU', '001195054321', 'Vợ', '0966555333'),
            (39, 15, 'Trần Trọng Nghĩa', '1981-08-11', 'NAM', '001081006601', 'Chủ hộ', '0961066001'),
            (40, 15, 'Nguyễn Thanh Hoa', '1985-01-29', 'NU', '001185007702', 'Vợ', '0961066002'),
            (41, 15, 'Trần Bảo Lâm', '2011-09-15', 'NAM', '001211008803', 'Con', None),
            (42, 16, 'John Smith', '1986-05-04', 'NAM', '079086007755', 'Chủ hộ', '0977112233'),
            (43, 16, 'Emily Smith', '1990-12-12', 'NU', '079190008866', 'Vợ', '0977445566'),
            (44, 17, 'Lương Đình Cường', '1979-04-05', 'NAM', '001079009901', 'Chủ hộ', '0992099001'),
            (45, 17, 'Phạm Bích Ngọc', '1983-10-17', 'NU', '001183010002', 'Vợ', '0992099002'),
            (46, 17, 'Lương Thái Sơn', '2012-02-22', 'NAM', '001212011103', 'Con', None),
            (47, 18, 'Trịnh Ngọc Quý', '1985-07-14', 'NAM', '001085011401', 'Chủ hộ', '0911011401'),
            (48, 18, 'Nguyễn Minh Trang', '1989-11-03', 'NU', '001189012502', 'Vợ', '0911011402'),
            (49, 18, 'Trịnh Quang Minh', '2017-06-25', 'NAM', '001217013603', 'Con', None),
            (50, 19, 'Chu Văn Đạt', '1987-03-21', 'NAM', '001087012301', 'Chủ hộ', '0923012301'),
            (51, 19, 'Vũ Thùy Linh', '1991-08-09', 'NU', '001191013402', 'Vợ', '0923012302'),
            (52, 19, 'Chu Hải Phong', '2019-11-14', 'NAM', '001219014503', 'Con', None),
            (53, 20, 'Tạ Hoàng Nam', '1973-09-08', 'NAM', '001073015201', 'Chủ hộ', '0952015201'),
            (54, 20, 'Trần Diệu Linh', '1978-04-16', 'NU', '001178016302', 'Vợ', '0952015202'),
            (55, 20, 'Tạ Gia Phúc', '2005-12-30', 'NAM', '001205017403', 'Con', '0952015203'),
            (56, 20, 'Vũ Thị Lợi', '1948-02-10', 'NU', '001148018504', 'Bố mẹ', None),
            (57, 22, 'Phan Hồng Nhung', '1986-10-11', 'NU', '001186005501', 'Chủ hộ', '0905005501'),
            (58, 22, 'Đỗ Trọng Tấn', '1983-05-17', 'NAM', '001083006602', 'Chồng', '0905005502'),
            (59, 22, 'Đỗ Quỳnh Chi', '2014-03-08', 'NU', '001214007703', 'Con', None),
            (60, 23, 'Nghiêm Xuân Thành', '1979-12-25', 'NAM', '001079006641', 'Chủ hộ', '0964006641'),
            (61, 23, 'Dương Kiều Trang', '1984-06-19', 'NU', '001184007752', 'Vợ', '0964006642'),
            (62, 23, 'Nghiêm Đức Anh', '2010-09-02', 'NAM', '001210008863', 'Con', None),
            (63, 24, 'Bạch Quốc Huy', '1982-01-30', 'NAM', '001082008821', 'Chủ hộ', '0982008821'),
            (64, 24, 'Triệu Thùy Dung', '1987-08-14', 'NU', '001187009932', 'Vợ', '0982008822'),
            (65, 24, 'Bạch Ngọc Hà', '2016-10-21', 'NU', '001216010043', 'Con', None),
            (66, 25, 'Hồ Anh Quân', '1980-07-07', 'NAM', '001080010051', 'Chủ hộ', '0910010051'),
            (67, 25, 'Lưu Thúy Quỳnh', '1985-02-18', 'NU', '001185011162', 'Vợ', '0910010052'),
            (68, 25, 'Hồ Minh Nhật', '2013-05-09', 'NAM', '001213012273', 'Con', None),
            (69, 26, 'Lý Gia Hưng', '1993-04-15', 'NAM', '001093012011', 'Chủ hộ', '0912012011'),
            (70, 26, 'Nguyễn Kiều My', '1996-09-22', 'NU', '001196013122', 'Vợ', '0912012012'),
            (71, 27, 'Hoàng Gia Bảo', '1968-07-22', 'NAM', '001068019283', 'Chủ hộ', '0944333222'),
            (72, 27, 'Đặng Hồng Vân', '1973-11-15', 'NU', '001173028394', 'Vợ', '0944333333'),
            (73, 27, 'Hoàng Minh Khôi', '2000-03-10', 'NAM', '001200037485', 'Con', '0944333444'),
            (74, 27, 'Hoàng Thảo Vy', '2006-08-25', 'NU', '001206046576', 'Con', None),
            (75, 28, 'Đặng Thu Trang', '1995-04-18', 'NU', '001195076543', 'Chủ hộ', '0933222111'),
            (76, 28, 'Trần Quang Hải', '1992-09-09', 'NAM', '001092065432', 'Chồng', '0933222000'),
            (77, 29, 'Dương Minh Tuấn', '1971-03-03', 'NAM', '001071017031', 'Chủ hộ', '0917017031'),
            (78, 29, 'Phạm Quỳnh Chi', '1976-08-20', 'NU', '001176018142', 'Vợ', '0917017032'),
            (79, 29, 'Dương Minh Đức', '2002-05-14', 'NAM', '001202019253', 'Con', '0917017033'),
            (80, 29, 'Dương Ngọc Diệp', '2009-12-01', 'NU', '001209020364', 'Con', None)
        ]
        cursor.executemany("INSERT INTO NHAN_KHAU (ma_nk, ma_ho, ho_ten, ngay_sinh, gioi_tinh, so_cccd, quan_he_chu_ho, so_dien_thoai) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", residents)

        # Cập nhật mã chủ hộ cho HO_KHAU
        chu_ho_map = {
            1: 1, 2: 4, 3: 7, 4: 9, 5: 12, 6: 15, 7: 18, 8: 21, 9: 25, 10: 28,
            12: 32, 13: 34, 14: 37, 15: 39, 16: 42, 17: 44, 18: 47, 19: 50, 20: 53,
            22: 57, 23: 60, 24: 63, 25: 66, 26: 69, 27: 71, 28: 75, 29: 77
        }
        for ma_ho, ma_chu_ho in chu_ho_map.items():
            cursor.execute("UPDATE HO_KHAU SET ma_chu_ho = ? WHERE ma_ho = ?", (ma_chu_ho, ma_ho))

        # 3. BẢNG NGUOI_DUNG (Cán bộ & Cư dân đại diện các tháp)
        users = [
            ('admin', 'admin123', 'Quản trị viên Hệ thống', 'ADMIN', None, '0901234567'),
            ('bqt_truongban', 'bqt123', 'Trưởng Ban Quản Trị (Hoàng Gia Bảo)', 'BAN_QUAN_TRI', None, '0944333222'),
            ('bqt_phoban', 'bqt123', 'Phó Ban Quản Trị (Lê Hoàng Long)', 'BAN_QUAN_TRI', None, '0988777666'),
            ('ketoan_minh', 'ketoan123', 'Kế toán trưởng Nguyễn Hồng Minh', 'KE_TOAN', None, '0987654321'),
            ('ketoan_thu', 'ketoan123', 'Thu ngân viên Trần Thị Mai', 'KE_TOAN', None, '0911222444'),
            ('cudan_a1205', '123456', 'Nguyễn Văn An (Chủ hộ A1205)', 'CU_DAN', 6, '0911222333'),
            ('cudan_a0801', '123456', 'Đỗ Văn Minh (Chủ hộ A0801)', 'CU_DAN', 4, '0913888999'),
            ('cudan_a1801', '123456', 'Vương Đình Quang (Chủ hộ A1801)', 'CU_DAN', 10, '0918188000'),
            ('cudan_b0402', '123456', 'Phạm Quỳnh Nga (Chủ hộ B0402)', 'CU_DAN', 13, '0977666555'),
            ('cudan_b0403', '123456', 'Vũ Đức Thành (Chủ hộ B0403)', 'CU_DAN', 14, '0966555444'),
            ('cudan_b1104', '123456', 'Trịnh Ngọc Quý (Chủ hộ B1104)', 'CU_DAN', 18, '0911011401'),
            ('cudan_c0501', '123456', 'Phan Hồng Nhung (Chủ hộ C0501)', 'CU_DAN', 22, '0905005501'),
            ('cudan_c1501', '123456', 'Hoàng Gia Bảo (Chủ hộ C1501)', 'CU_DAN', 27, '0944333222'),
            ('cudan_c1703', '123456', 'Dương Minh Tuấn (Chủ hộ C1703)', 'CU_DAN', 29, '0917017031')
        ]
        cursor.executemany("INSERT INTO NGUOI_DUNG (ten_dang_nhap, mat_khau, ho_ten, vai_tro, ma_ho, so_dien_thoai) VALUES (?, ?, ?, ?, ?, ?)", users)

        # 4. BẢNG PHUONG_TIEN (49 phương tiện)
        vehicles = [
            (1, 'XE_MAY', '29B1-123.45', 'Honda AirBlade'), (1, 'XE_MAY', '29B1-234.56', 'Honda Vision'),
            (2, 'XE_MAY', '29B2-345.67', 'Yamaha Grande'), (2, 'O_TO', '30G-112.23', 'Toyota Vios'),
            (3, 'XE_MAY', '29C1-456.78', 'Honda Lead'), (4, 'XE_MAY', '29C2-567.89', 'Honda SH 125i'),
            (4, 'O_TO', '30H-223.34', 'Hyundai Tucson'), (5, 'XE_MAY', '29D1-678.90', 'Yamaha NVX'),
            (5, 'O_TO', '30H-334.45', 'Kia Seltos'), (6, 'XE_MAY', '29B1-888.88', 'Honda SH 150i'),
            (6, 'XE_MAY', '29B1-678.90', 'Honda AirBlade'), (6, 'O_TO', '30F-123.45', 'Mazda CX-5'),
            (7, 'XE_MAY', '29C1-555.55', 'Yamaha Grande'), (7, 'XE_DAP_DIEN', '29MD-012.34', 'VinFast Feliz'),
            (8, 'XE_MAY', '29E1-111.22', 'Honda Vision'), (8, 'O_TO', '30G-445.56', 'Ford Everest'),
            (9, 'XE_MAY', '29E2-222.33', 'Vespa Primavera'), (9, 'O_TO', '30H-556.67', 'Honda CR-V'),
            (10, 'O_TO', '30K-999.99', 'Mercedes-Benz E300'), (10, 'O_TO', '30K-888.88', 'Porsche Macan'),
            (10, 'XE_MAY', '29E3-999.99', 'BMW R1250'), (12, 'XE_MAY', '29F1-333.44', 'Honda Winner X'),
            (13, 'O_TO', '30G-999.99', 'Mercedes C200'), (13, 'XE_MAY', '29F2-444.55', 'Honda SH Mode'),
            (14, 'XE_MAY', '29D1-333.33', 'Honda Wave Alpha'), (15, 'XE_MAY', '29G1-555.66', 'Yamaha Exciter'),
            (15, 'O_TO', '30F-667.78', 'Mazda 3'), (16, 'XE_MAY', '29G2-666.77', 'Honda AirBlade'),
            (17, 'XE_MAY', '29H1-777.88', 'Honda Lead'), (17, 'O_TO', '30E-778.89', 'VinFast VF8'),
            (18, 'XE_MAY', '29H2-888.99', 'Honda SH 150i'), (18, 'O_TO', '30G-889.90', 'Toyota Camry'),
            (19, 'XE_MAY', '29K1-111.00', 'Yamaha Janus'), (20, 'O_TO', '30F-990.01', 'Lexus RX350'),
            (20, 'XE_MAY', '29K2-222.11', 'Vespa Sprint'), (22, 'XE_MAY', '29L1-333.22', 'Honda Vision'),
            (22, 'O_TO', '30H-001.12', 'Kia Carnival'), (23, 'XE_MAY', '29L2-444.33', 'Honda Future'),
            (24, 'XE_MAY', '29M1-555.44', 'Honda SH 125i'), (24, 'O_TO', '30G-112.34', 'Hyundai SantaFe'),
            (25, 'XE_MAY', '29M2-666.55', 'Yamaha Grande'), (26, 'XE_MAY', '29N1-777.66', 'Honda AirBlade'),
            (27, 'O_TO', '30H-888.66', 'Toyota Camry'), (27, 'XE_MAY', '29E1-777.77', 'Vespa Sprint'),
            (27, 'XE_MAY', '29N2-888.77', 'Honda Lead'), (28, 'XE_MAY', '29P1-999.88', 'Honda Vision'),
            (29, 'O_TO', '30K-777.77', 'BMW X5'), (29, 'O_TO', '30K-666.66', 'Mercedes GLC 300'),
            (29, 'XE_MAY', '29P2-111.99', 'Honda SH 350i')
        ]
        cursor.executemany("INSERT INTO PHUONG_TIEN (ma_ho, loai_xe, bien_so, ten_xe) VALUES (?, ?, ?, ?)", vehicles)

        # 5. BẢNG TAM_TRU_TAM_VANG
        temporary = [
            (7, 'TAM_TRU', '2026-03-01', '2027-03-01', 'Chuyên gia Hàn Quốc làm việc tại Samsung R&D'),
            (8, 'TAM_TRU', '2026-03-01', '2027-03-01', 'Vợ đi cùng chuyên gia'),
            (42, 'TAM_TRU', '2026-02-01', '2027-02-01', 'Giảng viên tiếng Anh tại trường quốc tế'),
            (43, 'TAM_TRU', '2026-02-01', '2027-02-01', 'Vợ chuyên gia'),
            (69, 'TAM_TRU', '2026-05-15', '2027-05-15', 'Kỹ sư phần mềm thuê nhà ở dài hạn'),
            (70, 'TAM_TRU', '2026-05-15', '2027-05-15', 'Vợ người thuê'),
            (3, 'TAM_VANG', '2026-08-01', '2026-12-31', 'Tham gia khóa huấn luyện năng khiếu thể thao'),
            (11, 'TAM_VANG', '2026-09-01', '2027-06-30', 'Sinh viên du học trao đổi tại Nhật Bản'),
            (30, 'TAM_VANG', '2026-06-01', '2027-06-01', 'Du học thạc sĩ tại Anh Quốc'),
            (55, 'TAM_VANG', '2026-09-15', '2027-01-15', 'Học kỳ quân sự đại học tại Xuân Hòa'),
            (73, 'TAM_VANG', '2026-10-01', '2026-11-15', 'Công tác dự án kỹ thuật tại Đà Nẵng'),
            (79, 'TAM_VANG', '2026-08-15', '2027-05-30', 'Học đại học tại TP. Hồ Chí Minh')
        ]
        cursor.executemany("INSERT INTO TAM_TRU_TAM_VANG (ma_nk, loai, tu_ngay, den_ngay, ly_do) VALUES (?, ?, ?, ?, ?)", temporary)

        # 6. BẢNG KHOAN_THU
        fees = [
            (1, 'Phí dịch vụ chung cư', 'BAT_BUOC', 'THEO_DIEN_TICH', 12000, 'Khung quy định: 2.500 - 16.500 đ/m2/tháng', 1),
            (2, 'Phí quản lý vận hành', 'BAT_BUOC', 'THEO_DIEN_TICH', 7000, 'Mức áp dụng hiện hành: 7.000 đ/m2/tháng', 1),
            (3, 'Phí trông giữ xe máy', 'BAT_BUOC', 'THEO_XE_MAY', 70000, 'Đơn giá: 70.000 đ/xe máy/tháng', 1),
            (4, 'Phí trông giữ xe ô tô', 'BAT_BUOC', 'THEO_O_TO', 1200000, 'Đơn giá: 1.200.000 đ/xe ô tô/tháng', 1),
            (5, 'Phí trông giữ xe đạp điện', 'BAT_BUOC', 'THEO_XE_DAP_DIEN', 40000, 'Đơn giá: 40.000 đ/xe đạp điện/tháng', 1),
            (6, 'Tiền điện sinh hoạt (Thu hộ)', 'THU_HO', 'NHAP_TAY', 0, 'Nhập theo hóa đơn thực tế của Điện lực EVN', 1),
            (7, 'Tiền nước sinh hoạt (Thu hộ)', 'THU_HO', 'NHAP_TAY', 0, 'Nhập theo hóa đơn thực tế của Cty Nước sạch', 1),
            (8, 'Quỹ Vì người nghèo', 'TU_NGUYEN', 'THEO_HO', 50000, 'Vận động ủng hộ vì người nghèo năm 2026', 1),
            (9, 'Quỹ Đền ơn đáp nghĩa 27/7', 'TU_NGUYEN', 'THEO_HO', 50000, 'Ủng hộ tri ân ngày thương binh liệt sĩ', 1),
            (10, 'Quỹ Tết thiếu nhi 1/6', 'TU_NGUYEN', 'THEO_HO', 100000, 'Quỹ tổ chức sự kiện thiếu nhi chung cư Blue Moon', 1)
        ]
        cursor.executemany("INSERT INTO KHOAN_THU (ma_kt, ten_khoan_thu, loai, cach_tinh, don_gia, ghi_chu, kich_hoat) VALUES (?, ?, ?, ?, ?, ?, ?)", fees)

        # 7. BẢNG DOT_THU
        cursor.execute("INSERT INTO DOT_THU (ma_dot, ten_dot, thang_nam, ngay_bat_dau, han_nop, trang_thai) VALUES (1, 'Thu phí tháng 10/2026', '2026-10', '2026-10-01', '2026-10-25', 'DA_KHOA')")
        cursor.execute("INSERT INTO DOT_THU (ma_dot, ten_dot, thang_nam, ngay_bat_dau, han_nop, trang_thai) VALUES (2, 'Thu phí tháng 11/2026', '2026-11', '2026-11-01', '2026-11-25', 'DANG_THU')")

        # 8. BẢNG CHI_TIET_THU & PHIEU_THU
        active_apts = cursor.execute("SELECT * FROM HO_KHAU WHERE trang_thai != 'TRONG'").fetchall()
        veh_counts = {}
        for r in cursor.execute("SELECT ma_ho, loai_xe, COUNT(*) as c FROM PHUONG_TIEN GROUP BY ma_ho, loai_xe").fetchall():
            if r['ma_ho'] not in veh_counts:
                veh_counts[r['ma_ho']] = {'XE_MAY': 0, 'O_TO': 0, 'XE_DAP_DIEN': 0}
            veh_counts[r['ma_ho']][r['loai_xe']] = r['c']

        chi_tiet_records = []
        for apt in active_apts:
            ma_ho = apt['ma_ho']
            dien_tich = apt['dien_tich']
            xe = veh_counts.get(ma_ho, {'XE_MAY': 0, 'O_TO': 0, 'XE_DAP_DIEN': 0})

            ratio = 1.0
            if apt['so_can_ho'] == 'B0403':
                ratio = 16.0 / 31.0

            phi_dv = round(12000 * dien_tich * ratio)
            phi_ql = round(7000 * dien_tich * ratio)
            phi_xm = xe['XE_MAY'] * 70000
            phi_oto = xe['O_TO'] * 1200000
            tien_dien = int(350000 + (dien_tich * 4500))
            tien_nuoc = int(90000 + (dien_tich * 1200))

            is_paid_full = ma_ho in (1, 2, 4, 6, 8, 10, 18, 20, 27, 29)
            is_paid_partial = ma_ho in (5, 9, 14, 23)

            da_nop_dv = phi_dv if is_paid_full else (round(phi_dv * 0.5) if is_paid_partial else 0)
            st_dv = 'DA_NOP_DU' if da_nop_dv >= phi_dv else ('NOP_THIEU' if da_nop_dv > 0 else 'CHUA_NOP')
            chi_tiet_records.append((2, ma_ho, 1, phi_dv, da_nop_dv, st_dv, 'Phí dịch vụ T11'))

            da_nop_ql = phi_ql if is_paid_full else 0
            st_ql = 'DA_NOP_DU' if da_nop_ql >= phi_ql else 'CHUA_NOP'
            chi_tiet_records.append((2, ma_ho, 2, phi_ql, da_nop_ql, st_ql, 'Phí quản lý T11'))

            if phi_xm > 0:
                da_nop_xm = phi_xm if (is_paid_full or is_paid_partial) else 0
                st_xm = 'DA_NOP_DU' if da_nop_xm >= phi_xm else 'CHUA_NOP'
                chi_tiet_records.append((2, ma_ho, 3, phi_xm, da_nop_xm, st_xm, f'Phí gửi {xe["XE_MAY"]} xe máy'))

            if phi_oto > 0:
                da_nop_oto = phi_oto if is_paid_full else 0
                st_oto = 'DA_NOP_DU' if da_nop_oto >= phi_oto else 'CHUA_NOP'
                chi_tiet_records.append((2, ma_ho, 4, phi_oto, da_nop_oto, st_oto, f'Phí gửi {xe["O_TO"]} ô tô'))

            phi_xdd = xe['XE_DAP_DIEN'] * 40000
            if phi_xdd > 0:
                da_nop_xdd = phi_xdd if is_paid_full else 0
                st_xdd = 'DA_NOP_DU' if da_nop_xdd >= phi_xdd else 'CHUA_NOP'
                chi_tiet_records.append((2, ma_ho, 5, phi_xdd, da_nop_xdd, st_xdd, f'Phí gửi {xe["XE_DAP_DIEN"]} xe đạp điện'))

            da_nop_dien = tien_dien if is_paid_full else 0
            st_dien = 'DA_NOP_DU' if da_nop_dien >= tien_dien else 'CHUA_NOP'
            chi_tiet_records.append((2, ma_ho, 6, tien_dien, da_nop_dien, st_dien, 'Hóa đơn EVN T11'))

            da_nop_nuoc = tien_nuoc if is_paid_full else 0
            st_nuoc = 'DA_NOP_DU' if da_nop_nuoc >= tien_nuoc else 'CHUA_NOP'
            chi_tiet_records.append((2, ma_ho, 7, tien_nuoc, da_nop_nuoc, st_nuoc, 'Nước sạch T11'))

            if ma_ho % 2 == 0:
                chi_tiet_records.append((2, ma_ho, 8, 50000, 50000 if is_paid_full else 0, 'DA_NOP_DU' if is_paid_full else 'CHUA_NOP', 'Ủng hộ người nghèo'))

        cursor.executemany("INSERT INTO CHI_TIET_THU (ma_dot, ma_ho, ma_kt, so_tien_phai_nop, so_tien_da_nop, trang_thai, ghi_chu) VALUES (?, ?, ?, ?, ?, ?, ?)", chi_tiet_records)

        # Biên lai phiếu thu
        paid_details = cursor.execute("""
        SELECT ct.ma_ct, ct.so_tien_da_nop, ct.ghi_chu, h.so_can_ho, nk.ho_ten as ten_chu_ho
        FROM CHI_TIET_THU ct
        JOIN HO_KHAU h ON ct.ma_ho = h.ma_ho
        LEFT JOIN NHAN_KHAU nk ON h.ma_chu_ho = nk.ma_nk
        WHERE ct.so_tien_da_nop > 0
        """).fetchall()

        receipt_seq = 1
        receipt_records = []
        for p in paid_details:
            ma_phieu = f"PT-202611-{receipt_seq:04d}"
            receipt_seq += 1
            nguoi_nop = p['ten_chu_ho'] or f"Chủ hộ {p['so_can_ho']}"
            phuong_thuc = 'CHUYEN_KHOAN' if receipt_seq % 2 == 0 else 'TIEN_MAT'
            receipt_records.append((
                ma_phieu, p['ma_ct'], p['so_tien_da_nop'],
                f"2026-11-0{min(9, (receipt_seq % 7) + 2)} 09:{10 + (receipt_seq % 45)}:00",
                nguoi_nop, phuong_thuc, 4, p['ghi_chu'] or 'Thu phí kỳ tháng 11/2026'
            ))

        cursor.executemany("INSERT INTO PHIEU_THU (ma_phieu, ma_ct, so_tien, ngay_nop, nguoi_nop, phuong_thuc, ma_tk_thu, ghi_chu) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", receipt_records)

        # 10. Bảng YEU_CAU_KIEN_NGHI (Kiến nghị cư dân)
        cursor.execute("SELECT ma_ho, so_can_ho FROM HO_KHAU WHERE so_can_ho IN ('A1205', 'B1104', 'B0402', 'A1801', 'C0502')")
        ho_map = {r['so_can_ho']: r['ma_ho'] for r in cursor.fetchall()}
        
        sample_proposals = [
            (ho_map.get('A1205', 6), 'Đề nghị thay bóng đèn chiếu sáng hành lang tầng 12 tháp A', 'SUA_CHUA',
             'Bóng đèn hành lang ngay trước cửa phòng 1205 bị chớp tắt liên tục từ tối qua, đề nghị BQT cử kỹ thuật kiểm tra thay thế.',
             '2026-11-15 08:30:00', 'Nguyễn Văn An', 'DA_DUYET',
             'BQT đã tiếp nhận đề xuất và chuyển cho bộ phận kỹ thuật điện tòa nhà xử lý trong chiều nay.', '2026-11-15 09:15:00', 'Bùi Minh Tuấn (BQT)'),
            
            (ho_map.get('B1104', 18), 'Đăng ký cấp thêm 01 thẻ cư dân thang máy cho người thân', 'TIEN_ICH',
             'Gia đình tôi mới có em gái chuyển lên học đại học ở cùng, xin đăng ký cấp thêm 01 thẻ từ thang máy.',
             '2026-11-16 10:00:00', 'Trịnh Ngọc Quý', 'CHO_DUYET',
             None, None, None),

            (ho_map.get('B0402', 13), 'Kiểm tra áp lực nước sinh hoạt giờ cao điểm buổi tối', 'SUA_CHUA',
             'Khung giờ 18h30 - 20h hàng ngày nước xả vòi sen rất yếu, mong BQT và kỹ thuật kiểm tra lại máy bơm tăng áp tầng 4.',
             '2026-11-14 19:40:00', 'Phạm Quỳnh Nga', 'DANG_XU_LY',
             'Tổ kỹ thuật đang đo áp lực đường ống trục đứng và bảo trì van điều áp.', '2026-11-15 08:00:00', 'Admin Hệ Thống'),

            (ho_map.get('A1801', 10), 'Đề xuất bổ sung camera an ninh và ghế đá khu vực sân chơi trẻ em', 'AN_NINH',
             'Khu vực sân chơi chung tầng 1 góc tháp A vào buổi chiều rất đông các cháu nhỏ vui chơi, đề xuất BQT lắp thêm camera và ghế nghỉ.',
             '2026-11-10 14:20:00', 'Vương Đình Quang', 'DA_XU_LY',
             'BQT đã hoàn thành lắp đặt camera an ninh góc sân chơi và bổ sung 2 ghế đá vào ngày 12/11/2026.', '2026-11-12 16:30:00', 'Bùi Minh Tuấn (BQT)'),

            (ho_map.get('C0502', 24), 'Thắc mắc về chỉ số tiền điện thu hộ kỳ tháng 10/2026', 'THU_PHI',
             'Chỉ số điện gia đình dùng trong tháng 10 tăng so với tháng 9, đề nghị kiểm tra lại công tơ điện tử.',
             '2026-11-11 09:10:00', 'Lê Đức Minh', 'TU_CHOI',
             'BQT và Kế toán đã cùng cán bộ EVN đối soát niêm chì và chỉ số công tơ điện tử, kết quả hoàn toàn trùng khớp với hóa đơn.', '2026-11-12 10:00:00', 'Kế toán Nguyễn Hồng Minh')
        ]
        cursor.executemany("""
        INSERT INTO YEU_CAU_KIEN_NGHI (ma_ho, tieu_de, loai_yeu_cau, noi_dung, ngay_gui, nguoi_gui, trang_thai, phan_hoi, ngay_duyet, nguoi_duyet)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, sample_proposals)

        conn.commit()
        print("[OK] Đã tự động khởi tạo cơ sở dữ liệu mở rộng Blue Moon (29 căn hộ, 80 cư dân, 49 xe)!")

    conn.close()
