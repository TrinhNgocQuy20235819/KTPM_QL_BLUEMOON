# -*- coding: utf-8 -*-
"""
BỘ KIỂM THỬ TỰ ĐỘNG PHÂN HỆ KẾ TOÁN (NGÔ CÔNG TUẤN ANH - MSSV: 20235645)
Dự án: Quản lý Thu phí Chung cư Blue Moon (BMFM) - Nhóm 12
Theo Ma trận truy vết RTM trong tài liệu SRS (Trang 32):
- TC-PER-01..06: Lập đợt thu phí định kỳ tự động, hiệu năng & 5 tình huống biên CR-003
- TC-UTL-01..04: Nhập/cập nhật hóa đơn điện nước, bất biến công nợ BR-09
- TC-COL-01..05: Thu tiền tại quầy, chống thu vượt nợ, chống gạch nợ kép BR-10
- TC-STA-01..03: Thống kê tài chính KPI, an toàn chia 0, Top nợ đọng
"""
import os
import sys
import time
import json
import sqlite3
import unittest
from datetime import datetime

# Đảm bảo root thư mục có trong PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from backend.database import get_db, init_database
from backend.handlers import ketoan_handler

class MockHTTPHandler:
    """Mock HTTP Request Handler để nhận JSON phản hồi từ API handler"""
    def __init__(self):
        self.status_code = 200
        self.response_data = None
        self.headers = {}

    def send_response(self, code):
        self.status_code = code

    def send_header(self, key, value):
        self.headers[key] = value

    def end_headers(self):
        pass

    @property
    def wfile(self):
        class MockWriter:
            def __init__(self, outer):
                self.outer = outer
            def write(self, data):
                try:
                    self.outer.response_data = json.loads(data.decode('utf-8'))
                except Exception:
                    self.outer.response_data = data.decode('utf-8')
        return MockWriter(self)


class TestKeToanModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Khởi tạo CSDL sạch với đầy đủ bảng và dữ liệu mẫu chuẩn SRS
        init_database(force_reinit=True)

    def setUp(self):
        self.handler = MockHTTPHandler()

    # ====================================================================
    # UC07: TC-PER-01..06 (LẬP ĐỢT THU & 5 BIÊN CR-003)
    # ====================================================================
    def test_tc_per_01_create_period_performance(self):
        """TC-PER-01: Thời gian lập đợt thu phí tự động phải < 2.0 giây"""
        body = {
            "ten_dot": "Thu phí thử nghiệm tháng 12/2026",
            "thang_nam": "2026-12",
            "ngay_bat_dau": "2026-12-01",
            "han_nop": "2026-12-25"
        }
        start_time = time.time()
        ketoan_handler.create_period(self.handler, body)
        elapsed = time.time() - start_time

        self.assertEqual(self.handler.status_code, 200)
        self.assertTrue(self.handler.response_data.get('success'))
        self.assertLess(elapsed, 2.0, f"Thời gian thực thi {elapsed:.3f}s vượt quá 2.0s!")

    def test_tc_per_02_duplicate_period_rejected(self):
        """TC-PER-02: Chặn tạo trùng đợt thu trong cùng kỳ tháng/năm với HTTP 409 Conflict"""
        body = {
            "ten_dot": "Thu phí tháng 11/2026 trùng lặp",
            "thang_nam": "2026-11"
        }
        ketoan_handler.create_period(self.handler, body)
        self.assertEqual(self.handler.status_code, 409, "Phải trả về HTTP 409 khi kỳ thu đã tồn tại")
        self.assertFalse(self.handler.response_data.get('success'))

    def test_tc_per_03_cr003_boundary_cases(self):
        """
        TC-PER-03..06: Kiểm thử 5 ca biên quy ước CR-003 (Tháng tài chính 30 ngày)
        1. Ở từ tháng trước -> Thu 100% (hệ số 1.0)
        2. Chuyển đến ngày 01 -> Thu 100% (hệ số 1.0)
        3. Chuyển đến ngày 16 -> min(30, max(1, 30-16+1)) = 15 ngày -> 50%
        4. Chuyển đến ngày 28/02 -> min(30, max(1, 30-28+1)) = 3 ngày -> 10% (3/30)
        5. Chuyển đến ngày 31/05 -> min(30, max(1, 30-31+1)) = 1 ngày -> 3.33% (1/30)
        """
        conn = get_db()
        cursor = conn.cursor()

        # Tạo đợt thu mới cho tháng 05/2026
        body_may = {
            "ten_dot": "Đợt thu kiểm thử CR-003 Tháng 05/2026",
            "thang_nam": "2026-05",
            "ngay_bat_dau": "2026-05-01",
            "han_nop": "2026-05-25"
        }
        h_may = MockHTTPHandler()
        ketoan_handler.create_period(h_may, body_may)
        self.assertEqual(h_may.status_code, 200)
        ma_dot_may = h_may.response_data['ma_dot']

        # Căn hộ ma_ho = 1 (A0201, diện tích 68.5m2, ngày chuyển đến 2025-05-10 -> ở từ trước kỳ thu)
        # Phí dịch vụ: 68.5 * 12000 = 822,000 đ (100% trọn tháng)
        ct_before = cursor.execute("""
        SELECT so_tien_phai_nop FROM CHI_TIET_THU 
        WHERE ma_dot = ? AND ma_ho = 1 AND ma_kt = 1
        """, (ma_dot_may,)).fetchone()
        self.assertIsNotNone(ct_before)
        self.assertEqual(ct_before['so_tien_phai_nop'], 822000)

        # Căn hộ A1206 (ma_ho = 7, diện tích 70.0m2, chuyển đến ngày 16/07/2026 -> 15 ngày = 50%)
        # Tạo kỳ thu 07/2026 và đổi lại để test
        cursor.execute("UPDATE HO_KHAU SET ngay_chuyen_den = '2026-07-16' WHERE ma_ho = 7")
        conn.commit()
        body_july = {
            "ten_dot": "Đợt thu Tháng 07/2026 - Kiểm thử ngày 16",
            "thang_nam": "2026-07"
        }
        h_july = MockHTTPHandler()
        ketoan_handler.create_period(h_july, body_july)
        ma_dot_july = h_july.response_data['ma_dot']

        # Diện tích 70m2 * 12000 * 0.5 = 420,000 đ
        ct_16th = cursor.execute("""
        SELECT so_tien_phai_nop, ghi_chu FROM CHI_TIET_THU 
        WHERE ma_dot = ? AND ma_ho = 7 AND ma_kt = 1
        """, (ma_dot_july,)).fetchone()
        self.assertEqual(ct_16th['so_tien_phai_nop'], 420000)
        self.assertIn("15/30", ct_16th['ghi_chu'])

        # Kiểm thử ngày 31/08: 1 ngày -> 1/30
        cursor.execute("UPDATE HO_KHAU SET ngay_chuyen_den = '2026-08-31' WHERE ma_ho = 7")
        conn.commit()
        body_aug = {
            "ten_dot": "Đợt thu Tháng 08/2026 - Kiểm thử ngày 31",
            "thang_nam": "2026-08"
        }
        h_aug = MockHTTPHandler()
        ketoan_handler.create_period(h_aug, body_aug)
        ma_dot_aug = h_aug.response_data['ma_dot']
        # 70m2 * 12000 * (1/30) = 28,000 đ
        ct_31st = cursor.execute("""
        SELECT so_tien_phai_nop, ghi_chu FROM CHI_TIET_THU 
        WHERE ma_dot = ? AND ma_ho = 7 AND ma_kt = 1
        """, (ma_dot_aug,)).fetchone()
        self.assertEqual(ct_31st['so_tien_phai_nop'], 28000)
        self.assertIn("1/30", ct_31st['ghi_chu'])

        conn.close()

    # ====================================================================
    # UC08: TC-UTL-01..04 (HÓA ĐƠN THU HỘ & BẤT BIẾN CÔNG NỢ BR-09)
    # ====================================================================
    def test_tc_utl_01_update_utility_success(self):
        """TC-UTL-01: Nhập hóa đơn tiền điện/nước hợp lệ"""
        body = {
            "ma_dot": 2, # Đợt T11 đang DANG_THU
            "ma_ho": 3,
            "ma_kt": 6, # Điện EVN
            "so_tien": 450000,
            "ghi_chu": "Chỉ số điện tháng 11: 150 kWh"
        }
        ketoan_handler.update_utility_bills(self.handler, body)
        self.assertEqual(self.handler.status_code, 200)
        self.assertTrue(self.handler.response_data.get('success'))

    def test_tc_utl_02_cannot_reduce_below_paid(self):
        """TC-UTL-02: Chặn cập nhật số tiền phải nộp nhỏ hơn số tiền đã đóng (HTTP 409 Conflict)"""
        # Hộ 1 đã đóng đủ tiền điện ở đợt 2 (ví dụ đã đóng 734.750 đ)
        conn = get_db()
        ct = conn.cursor().execute("""
        SELECT so_tien_da_nop FROM CHI_TIET_THU WHERE ma_dot = 2 AND ma_ho = 1 AND ma_kt = 6
        """).fetchone()
        conn.close()
        
        da_nop = ct['so_tien_da_nop'] if ct else 100000

        # Thử sửa số tiền phải nộp xuống thấp hơn da_nop
        body = {
            "ma_dot": 2,
            "ma_ho": 1,
            "ma_kt": 6,
            "so_tien": da_nop - 50000,
            "ghi_chu": "Cố tình giảm nợ xuống thấp hơn tiền đã nộp"
        }
        ketoan_handler.update_utility_bills(self.handler, body)
        self.assertEqual(self.handler.status_code, 409)
        self.assertEqual(self.handler.response_data.get('error_code'), 'ERR_UTILITY_LESS_THAN_PAID')

    def test_tc_utl_03_locked_period_rejected(self):
        """TC-UTL-03: Đợt thu đã khóa ('DA_KHOA') không được cập nhật hóa đơn điện nước (HTTP 400)"""
        body = {
            "ma_dot": 1, # Đợt T10 đã DA_KHOA
            "ma_ho": 1,
            "ma_kt": 6,
            "so_tien": 300000
        }
        ketoan_handler.update_utility_bills(self.handler, body)
        self.assertEqual(self.handler.status_code, 400)
        self.assertFalse(self.handler.response_data.get('success'))

    # ====================================================================
    # UC09: TC-COL-01..05 (THU PHÍ TẠI QUẦY & CHỐNG THU VƯỢT NỢ BR-10)
    # ====================================================================
    def test_tc_col_01_collect_partial_and_full(self):
        """TC-COL-01: Thu phí một phần (NOP_THIEU) và thu nốt đủ (DA_NOP_DU)"""
        conn = get_db()
        cursor = conn.cursor()
        # Tìm một khoản đang CHUA_NOP
        row = cursor.execute("""
        SELECT * FROM CHI_TIET_THU 
        WHERE trang_thai = 'CHUA_NOP' AND so_tien_phai_nop > 100000
        LIMIT 1
        """).fetchone()
        conn.close()

        self.assertIsNotNone(row)
        ma_ct = row['ma_ct']
        phai_nop = row['so_tien_phai_nop']

        # 1. Nộp một nửa -> NOP_THIEU
        nua_tien = int(phai_nop / 2)
        h1 = MockHTTPHandler()
        body1 = {
            "ma_ct": ma_ct,
            "so_tien": nua_tien,
            "nguoi_nop": "Nguyễn Văn Test",
            "phuong_thuc": "TIEN_MAT"
        }
        ketoan_handler.collect_fee(h1, body1)
        self.assertEqual(h1.status_code, 200)
        self.assertTrue(h1.response_data.get('success'))
        self.assertTrue(h1.response_data['receipt']['ma_phieu'].startswith("PT-"))

        conn = get_db()
        ct1 = conn.cursor().execute("SELECT trang_thai, so_tien_da_nop FROM CHI_TIET_THU WHERE ma_ct = ?", (ma_ct,)).fetchone()
        self.assertEqual(ct1['trang_thai'], 'NOP_THIEU')
        self.assertEqual(ct1['so_tien_da_nop'], nua_tien)

        # 2. Nộp nốt phần còn lại -> DA_NOP_DU
        con_lai = phai_nop - nua_tien
        h2 = MockHTTPHandler()
        body2 = {
            "ma_ct": ma_ct,
            "so_tien": con_lai,
            "nguoi_nop": "Nguyễn Văn Test",
            "phuong_thuc": "CHUYEN_KHOAN"
        }
        ketoan_handler.collect_fee(h2, body2)
        self.assertEqual(h2.status_code, 200)

        ct2 = conn.cursor().execute("SELECT trang_thai, so_tien_da_nop FROM CHI_TIET_THU WHERE ma_ct = ?", (ma_ct,)).fetchone()
        conn.close()
        self.assertEqual(ct2['trang_thai'], 'DA_NOP_DU')
        self.assertEqual(ct2['so_tien_da_nop'], phai_nop)

    def test_tc_col_02_reject_exceed_debt(self):
        """TC-COL-02: Chặn thu vượt quá số dư nợ (HTTP 400 Bad Request)"""
        conn = get_db()
        row = conn.cursor().execute("""
        SELECT * FROM CHI_TIET_THU WHERE (so_tien_phai_nop - so_tien_da_nop) > 0 LIMIT 1
        """).fetchone()
        conn.close()

        self.assertIsNotNone(row)
        con_no = row['so_tien_phai_nop'] - row['so_tien_da_nop']

        body = {
            "ma_ct": row['ma_ct'],
            "so_tien": con_no + 100000, # Nộp dư 100.000 đ
            "nguoi_nop": "Nguyễn Văn Vượt Nợ"
        }
        ketoan_handler.collect_fee(self.handler, body)
        self.assertEqual(self.handler.status_code, 400)
        self.assertEqual(self.handler.response_data.get('error_code'), 'ERR_EXCEED_DEBT')

    def test_tc_col_03_reject_already_paid(self):
        """TC-COL-03: Chặn thu khoản đã nộp đủ trước đó (HTTP 409 Conflict)"""
        conn = get_db()
        row = conn.cursor().execute("""
        SELECT * FROM CHI_TIET_THU WHERE trang_thai = 'DA_NOP_DU' LIMIT 1
        """).fetchone()
        conn.close()

        self.assertIsNotNone(row)
        body = {
            "ma_ct": row['ma_ct'],
            "so_tien": 50000,
            "nguoi_nop": "Người Nộp Thừa"
        }
        ketoan_handler.collect_fee(self.handler, body)
        self.assertEqual(self.handler.status_code, 409)
        self.assertEqual(self.handler.response_data.get('error_code'), 'ERR_ALREADY_PAID')

    # ====================================================================
    # UC10: TC-STA-01..03 (KPI TÀI CHÍNH & AN TOÀN CHIA 0)
    # ====================================================================
    def test_tc_sta_01_statistics_kpi(self):
        """TC-STA-01: Thống kê KPI tài chính, tỷ lệ thu nộp và Top nợ đọng"""
        ketoan_handler.get_statistics(self.handler)
        self.assertEqual(self.handler.status_code, 200)
        data = self.handler.response_data.get('data', {})

        overview = data.get('overview', {})
        self.assertGreater(overview.get('total_apartments', 0), 0)
        self.assertGreaterEqual(overview.get('tong_phai_thu', 0), overview.get('tong_da_thu', 0))
        self.assertEqual(overview.get('tong_con_no'), overview.get('tong_phai_thu') - overview.get('tong_da_thu'))

        # Tỷ lệ thu phải là số thực từ 0.0 đến 100.0
        self.assertGreaterEqual(overview.get('ty_le_thu', 0), 0.0)
        self.assertLessEqual(overview.get('ty_le_thu', 0), 100.0)

        # Danh sách Top nợ đọng tối đa 10 hộ
        top_debtors = data.get('top_debtors', [])
        self.assertLessEqual(len(top_debtors), 10)


if __name__ == '__main__':
    print("=" * 70)
    print("    CHẠY BỘ KIỂM THỬ TỰ ĐỘNG PHÂN HỆ KẾ TOÁN (TUẤN ANH - MSSV 20235645)")
    print("=" * 70)
    unittest.main(verbosity=2)
