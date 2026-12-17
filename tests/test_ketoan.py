# -*- coding: utf-8 -*-
"""
BỘ KIỂM THỬ TỰ ĐỘNG PHÂN HỆ KẾ TOÁN (NGÔ CÔNG TUẤN ANH - MSSV: 20235645)
Dự án: Quản lý Thu phí Chung cư Blue Moon (BMFM) - Nhóm 12
Theo Ma trận truy vết RTM trong tài liệu SRS (Trang 32):
- TC-PER-01..06: Lập đợt thu phí định kỳ tự động, hiệu năng & 5 tình huống biên CR-003
- TC-UTL-01..04: Nhập/cập nhật hóa đơn điện nước, bất biến công nợ BR-09
- TC-COL-01..05: Thu tiền tại quầy, chống thu vượt nợ, chống gạch nợ kép BR-10
- TC-STA-01..03: Thống kê tài chính KPI, an toàn chia 0, Top nợ đọng
- TC-SEC-01..02: Kiểm soát vai trò RBAC (NFR-SEC-01)

Các test chạy trên CSDL SQLite TẠM (biến môi trường BMFM_DB_FILE), không đụng tới database.db thật.
Mỗi test được nạp lại dữ liệu mẫu sạch nên độc lập với nhau.
"""
import atexit
import os
import shutil
import sys
import tempfile
import threading
import time
import json
import unittest
from decimal import Decimal, ROUND_HALF_UP

# Đảm bảo root thư mục có trong PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Trỏ CSDL sang file tạm TRƯỚC khi import backend (config đọc biến môi trường lúc import)
_TMP_DIR = tempfile.mkdtemp(prefix="bmfm_test_")
os.environ["BMFM_DB_FILE"] = os.path.join(_TMP_DIR, "test.db")
atexit.register(shutil.rmtree, _TMP_DIR, ignore_errors=True)

from backend.config import DB_FILE  # noqa: E402
from backend.database import get_db, init_database  # noqa: E402
from backend.handlers import ketoan_handler  # noqa: E402


UTILITY_KT = 5  # Tiền điện (THU_HO) trong dữ liệu mẫu; 6 = nước


class MockHTTPHandler:
    """Mock HTTP Request Handler để nhận JSON phản hồi từ API handler"""
    def __init__(self, role='KE_TOAN'):
        self.status_code = 200
        self.response_data = None
        self.headers = {'X-User-Role': role} if role else {}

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


def call(fn, *args, role='KE_TOAN'):
    """Gọi 1 handler và trả về (mã HTTP, JSON phản hồi)"""
    h = MockHTTPHandler(role)
    fn(h, *args)
    return h.status_code, h.response_data


def expected_fee(dien_tich, don_gia, so_ngay=30):
    """Công thức RULE-01 viết độc lập bằng Decimal để đối chiếu"""
    amount = Decimal(str(dien_tich)) * Decimal(str(don_gia)) * so_ngay / 30
    return int((amount / 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP)) * 100


class KeToanTestBase(unittest.TestCase):
    def setUp(self):
        # CSDL sạch với dữ liệu mẫu chuẩn cho từng test (xóa file DB tạm rồi khởi tạo lại)
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)
        init_database()

    # ---- tiện ích dựng dữ liệu ----
    def db(self):
        return get_db()

    def first_apartment_id(self):
        conn = self.db()
        row = conn.execute("SELECT ma_ho FROM HO_KHAU WHERE trang_thai != 'TRONG' ORDER BY ma_ho LIMIT 1").fetchone()
        conn.close()
        return row['ma_ho']

    def make_period(self, thang_nam='2026-12', **extra):
        body = {"ten_dot": f"Đợt thu {thang_nam}", "thang_nam": thang_nam}
        body.update(extra)
        status, data = call(ketoan_handler.create_period, body)
        self.assertEqual(status, 201, data)
        return data["data"]["ma_dot"]

    def make_utility(self, ma_dot, ma_ho, so_tien, ma_kt=UTILITY_KT):
        status, data = call(ketoan_handler.update_utility_bills, {
            "ma_dot": ma_dot, "ma_ho": ma_ho, "ma_kt": ma_kt, "so_tien": so_tien})
        self.assertEqual(status, 200, data)
        conn = self.db()
        row = conn.execute("SELECT ma_ct FROM CHI_TIET_THU WHERE ma_dot=? AND ma_ho=? AND ma_kt=?",
                           (ma_dot, ma_ho, ma_kt)).fetchone()
        conn.close()
        return row['ma_ct']

    def ct_row(self, ma_ct):
        conn = self.db()
        row = conn.execute("SELECT * FROM CHI_TIET_THU WHERE ma_ct = ?", (ma_ct,)).fetchone()
        conn.close()
        return row

    def collect(self, ma_ct, so_tien, **extra):
        body = {"ma_ct": ma_ct, "so_tien": so_tien, "nguoi_nop": "Nguyễn Văn Test"}
        body.update(extra)
        return call(ketoan_handler.collect_fee, body)


class TestUC07LapDotThu(KeToanTestBase):
    """UC07: TC-PER-01..06"""

    def set_apartment(self, ma_ho, ngay_chuyen_den, dien_tich=70.0):
        conn = self.db()
        conn.execute("UPDATE HO_KHAU SET ngay_chuyen_den=?, dien_tich=?, trang_thai='DANG_O' WHERE ma_ho=?",
                     (ngay_chuyen_den, dien_tich, ma_ho))
        conn.commit()
        conn.close()

    def fee_amount(self, ma_dot, ma_ho, ma_kt=1):
        conn = self.db()
        row = conn.execute("SELECT so_tien_phai_nop, ghi_chu FROM CHI_TIET_THU WHERE ma_dot=? AND ma_ho=? AND ma_kt=?",
                           (ma_dot, ma_ho, ma_kt)).fetchone()
        conn.close()
        return row

    def run_cr003_case(self, thang_nam, ngay_chuyen_den, expected_days):
        ma_ho = self.first_apartment_id()
        self.set_apartment(ma_ho, ngay_chuyen_den)
        ma_dot = self.make_period(thang_nam)
        row = self.fee_amount(ma_dot, ma_ho)
        self.assertEqual(row['so_tien_phai_nop'], expected_fee(70.0, 12000, expected_days))
        return row

    def test_tc_per_01_create_period_performance(self):
        """TC-PER-01: Thời gian lập đợt thu phí tự động phải < 2.0 giây"""
        start_time = time.time()
        status, data = call(ketoan_handler.create_period, {
            "ten_dot": "Thu phí thử nghiệm tháng 12/2026", "thang_nam": "2026-12",
            "ngay_bat_dau": "2026-12-01", "han_nop": "2026-12-25"})
        elapsed = time.time() - start_time
        self.assertEqual(status, 201)
        self.assertTrue(data.get('success'))
        self.assertLess(elapsed, 2.0, f"Thời gian thực thi {elapsed:.3f}s vượt quá 2.0s!")

    def test_tc_per_02_duplicate_period_rejected(self):
        """TC-PER-02: Chặn tạo trùng đợt thu trong cùng kỳ tháng/năm với HTTP 409 Conflict"""
        conn = self.db()
        thang_nam = conn.execute("SELECT thang_nam FROM DOT_THU LIMIT 1").fetchone()['thang_nam']
        conn.close()
        status, data = call(ketoan_handler.create_period, {"ten_dot": "Trùng kỳ", "thang_nam": thang_nam})
        self.assertEqual(status, 409)
        self.assertFalse(data.get('success'))

    def test_tc_per_03_cr003_before_period(self):
        """TC-PER-03: Chuyển đến trước kỳ thu -> 30/30 ngày, thu 100%"""
        row = self.run_cr003_case('2026-05', '2026-03-15', 30)
        self.assertEqual(row['so_tien_phai_nop'], 840000)

    def test_tc_per_03b_cr003_first_day(self):
        """TC-PER-03b: Chuyển đến đúng ngày 01 -> thu trọn tháng"""
        self.run_cr003_case('2026-05', '2026-05-01', 30)

    def test_tc_per_04_cr003_day_16(self):
        """TC-PER-04: Chuyển đến 16/05 -> 15 ngày = 50% (420.000 đ)"""
        row = self.run_cr003_case('2026-05', '2026-05-16', 15)
        self.assertEqual(row['so_tien_phai_nop'], 420000)
        self.assertIn("15/30", row['ghi_chu'])

    def test_tc_per_05_cr003_end_of_february(self):
        """TC-PER-05: Chuyển đến 28/02 -> 3 ngày = 10% (84.000 đ)"""
        row = self.run_cr003_case('2026-02', '2026-02-28', 3)
        self.assertEqual(row['so_tien_phai_nop'], 84000)
        self.assertIn("3/30", row['ghi_chu'])

    def test_tc_per_06_cr003_day_31(self):
        """TC-PER-06: Chuyển đến 31/05 -> max(1, ...) = 1 ngày (28.000 đ)"""
        row = self.run_cr003_case('2026-05', '2026-05-31', 1)
        self.assertEqual(row['so_tien_phai_nop'], 28000)
        self.assertIn("1/30", row['ghi_chu'])

    def test_rounding_half_up_with_decimal(self):
        """RULE-01: 80,55 m² × 7.000 đ = 563.850 -> làm tròn nửa lên 563.900 (float/banker's rounding sẽ ra 563.800)"""
        ma_ho = self.first_apartment_id()
        self.set_apartment(ma_ho, '2025-01-01', dien_tich=80.55)
        ma_dot = self.make_period('2026-09')
        self.assertEqual(self.fee_amount(ma_dot, ma_ho, ma_kt=2)['so_tien_phai_nop'], 563900)

    def test_vehicle_fee_counts_all_types(self):
        """RULE-03: Phí xe = số xe từng loại × đơn giá"""
        ma_ho = self.first_apartment_id()
        conn = self.db()
        conn.execute("DELETE FROM PHUONG_TIEN WHERE ma_ho=?", (ma_ho,))
        cols = [r['name'] for r in conn.execute("PRAGMA table_info(PHUONG_TIEN)").fetchall()]
        for i, loai in enumerate(['XE_MAY', 'XE_MAY', 'O_TO', 'XE_DAP_DIEN']):
            values = {"ma_ho": ma_ho, "loai_xe": loai, "bien_so": f"TEST-{i}", "ten_xe": "Xe thử", "ngay_dang_ky": "2026-01-01"}
            use = {k: v for k, v in values.items() if k in cols}
            conn.execute(f"INSERT INTO PHUONG_TIEN ({','.join(use)}) VALUES ({','.join('?' * len(use))})", list(use.values()))
        conn.commit()
        conn.close()
        ma_dot = self.make_period('2026-09')
        self.assertEqual(self.fee_amount(ma_dot, ma_ho, ma_kt=3)["so_tien_phai_nop"], 2 * 70000)
        self.assertEqual(self.fee_amount(ma_dot, ma_ho, ma_kt=4)['so_tien_phai_nop'], 1200000)
        self.assertEqual(self.fee_amount(ma_dot, ma_ho, ma_kt=8)["so_tien_phai_nop"], 40000)

    def test_invalid_period_format_rejected(self):
        """Kỳ thu sai định dạng YYYY-MM -> 400 (không văng lỗi 500)"""
        for bad in ('2026-13', '12/2026', 'abcd', '2026-1'):
            status, _ = call(ketoan_handler.create_period, {"ten_dot": "x", "thang_nam": bad})
            self.assertEqual(status, 400, bad)

    def test_deadline_before_start_rejected(self):
        """Hạn nộp trước ngày bắt đầu -> 400"""
        status, _ = call(ketoan_handler.create_period, {
            "ten_dot": "x", "thang_nam": "2026-12", "ngay_bat_dau": "2026-12-20", "han_nop": "2026-12-10"})
        self.assertEqual(status, 400)

    def test_invalid_period_creates_nothing(self):
        """Yêu cầu sai định dạng bị chặn 400 và không tạo DOT_THU nào"""
        conn = self.db()
        before = conn.execute("SELECT COUNT(*) AS c FROM DOT_THU").fetchone()['c']
        conn.close()
        status, _ = call(ketoan_handler.create_period, {"ten_dot": "x", "thang_nam": "2026-13"})
        self.assertEqual(status, 400)
        conn = self.db()
        after = conn.execute("SELECT COUNT(*) AS c FROM DOT_THU").fetchone()['c']
        conn.close()
        self.assertEqual(before, after)


class TestUC08DienNuoc(KeToanTestBase):
    """UC08: TC-UTL-01..04"""

    def test_tc_utl_01_update_utility_success(self):
        """TC-UTL-01: Nhập hóa đơn tiền điện/nước hợp lệ (tạo mới rồi cập nhật)"""
        ma_dot, ma_ho = self.make_period(), self.first_apartment_id()
        ma_ct = self.make_utility(ma_dot, ma_ho, 450000)
        self.assertEqual(self.ct_row(ma_ct)['so_tien_phai_nop'], 450000)
        ma_ct2 = self.make_utility(ma_dot, ma_ho, 500000)
        self.assertEqual(ma_ct, ma_ct2)
        self.assertEqual(self.ct_row(ma_ct)['so_tien_phai_nop'], 500000)

    def test_tc_utl_02_cannot_reduce_below_paid(self):
        """TC-UTL-02: Chặn sửa số tiền phải nộp nhỏ hơn số đã đóng (HTTP 409)"""
        ma_dot, ma_ho = self.make_period(), self.first_apartment_id()
        ma_ct = self.make_utility(ma_dot, ma_ho, 500000)
        status, _ = self.collect(ma_ct, 300000)
        self.assertEqual(status, 200)

        status, data = call(ketoan_handler.update_utility_bills, {
            "ma_dot": ma_dot, "ma_ho": ma_ho, "ma_kt": UTILITY_KT, "so_tien": 200000})
        self.assertEqual(status, 409)
        self.assertEqual(data.get('error_code'), 'ERR_AMOUNT_BELOW_PAID')
        self.assertEqual(self.ct_row(ma_ct)['so_tien_phai_nop'], 500000)

        # Tăng lên vẫn được và trạng thái đồng bộ lại
        status, _ = call(ketoan_handler.update_utility_bills, {
            "ma_dot": ma_dot, "ma_ho": ma_ho, "ma_kt": UTILITY_KT, "so_tien": 300000})
        self.assertEqual(status, 200)
        self.assertEqual(self.ct_row(ma_ct)['trang_thai'], 'DA_NOP_DU')

    def test_tc_utl_03_locked_period_rejected(self):
        """TC-UTL-03: Đợt thu 'DA_KHOA' không được cập nhật hóa đơn (HTTP 400)"""
        ma_dot, ma_ho = self.make_period(), self.first_apartment_id()
        conn = self.db()
        conn.execute("UPDATE DOT_THU SET trang_thai='DA_KHOA' WHERE ma_dot=?", (ma_dot,))
        conn.commit()
        conn.close()
        status, data = call(ketoan_handler.update_utility_bills, {
            "ma_dot": ma_dot, "ma_ho": ma_ho, "ma_kt": UTILITY_KT, "so_tien": 300000})
        self.assertEqual(status, 400)
        self.assertFalse(data.get('success'))

    def test_tc_utl_04_negative_and_invalid_amount(self):
        """TC-UTL-04: Số tiền âm hoặc không phải số -> 400"""
        ma_dot, ma_ho = self.make_period(), self.first_apartment_id()
        for bad in (-1, "abc", "nan"):
            status, _ = call(ketoan_handler.update_utility_bills, {
                "ma_dot": ma_dot, "ma_ho": ma_ho, "ma_kt": UTILITY_KT, "so_tien": bad})
            self.assertEqual(status, 400, bad)

    def test_only_utility_fees_accepted(self):
        """Chỉ khoản THU_HO mới được nhập hóa đơn: khoản bắt buộc (ma_kt=1) bị chặn"""
        ma_dot, ma_ho = self.make_period(), self.first_apartment_id()
        status, _ = call(ketoan_handler.update_utility_bills, {
            "ma_dot": ma_dot, "ma_ho": ma_ho, "ma_kt": 1, "so_tien": 1000})
        self.assertEqual(status, 400)

    def test_unknown_references_404(self):
        ma_dot, ma_ho = self.make_period(), self.first_apartment_id()
        for body in ({"ma_dot": 9999, "ma_ho": ma_ho, "ma_kt": UTILITY_KT},
                     {"ma_dot": ma_dot, "ma_ho": 9999, "ma_kt": UTILITY_KT},
                     {"ma_dot": ma_dot, "ma_ho": ma_ho, "ma_kt": 9999}):
            body["so_tien"] = 1000
            status, _ = call(ketoan_handler.update_utility_bills, body)
            self.assertEqual(status, 404, body)


class TestUC09ThuTien(KeToanTestBase):
    """UC09: TC-COL-01..05"""

    def new_debt(self, so_tien=1000000):
        ma_dot, ma_ho = self.make_period(), self.first_apartment_id()
        return self.make_utility(ma_dot, ma_ho, so_tien), ma_ho

    def test_tc_col_01_collect_partial_and_full(self):
        """TC-COL-01: Thu một phần (NOP_THIEU) rồi thu nốt (DA_NOP_DU)"""
        ma_ct, _ = self.new_debt(1000000)

        status, data = self.collect(ma_ct, 400000, phuong_thuc="TIEN_MAT")
        self.assertEqual(status, 200, data)
        self.assertTrue(data['receipt']['ma_phieu'].startswith("PT-"))
        row = self.ct_row(ma_ct)
        self.assertEqual((row['trang_thai'], row['so_tien_da_nop']), ('NOP_THIEU', 400000))

        status, data = self.collect(ma_ct, 600000, phuong_thuc="CHUYEN_KHOAN")
        self.assertEqual(status, 200, data)
        row = self.ct_row(ma_ct)
        self.assertEqual((row['trang_thai'], row['so_tien_da_nop']), ('DA_NOP_DU', 1000000))
        self.assertEqual(data['receipt']['con_no'], 0)

    def test_tc_col_02_reject_exceed_debt(self):
        """TC-COL-02: Chặn thu vượt số dư nợ (HTTP 400)"""
        ma_ct, _ = self.new_debt(500000)
        status, data = self.collect(ma_ct, 500100)
        self.assertEqual(status, 400)
        self.assertEqual(data.get('error_code'), 'ERR_OVERPAYMENT')
        self.assertEqual(self.ct_row(ma_ct)['so_tien_da_nop'], 0)

    def test_tc_col_03_reject_already_paid(self):
        """TC-COL-03: Chặn thu khoản đã nộp đủ (HTTP 409)"""
        ma_ct, _ = self.new_debt(500000)
        self.assertEqual(self.collect(ma_ct, 500000)[0], 200)
        status, data = self.collect(ma_ct, 1000)
        self.assertEqual(status, 409)
        self.assertEqual(data.get('error_code'), 'ERR_ALREADY_PAID')

    def test_tc_col_04_invalid_inputs(self):
        """TC-COL-04: Thiếu người nộp, số tiền <= 0, hình thức sai, khoản không tồn tại"""
        ma_ct, _ = self.new_debt(500000)
        self.assertEqual(self.collect(ma_ct, 0)[0], 400)
        self.assertEqual(self.collect(ma_ct, -5)[0], 400)
        self.assertEqual(self.collect(ma_ct, "abc")[0], 400)
        self.assertEqual(self.collect(ma_ct, 1000, phuong_thuc="BITCOIN")[0], 400)
        self.assertEqual(self.collect(999999, 1000)[0], 404)
        self.assertEqual(self.ct_row(ma_ct)['so_tien_da_nop'], 0)

    def test_tc_col_05_concurrent_full_payments(self):
        """TC-COL-05 / NFR-PAY-01: 2 yêu cầu tất toán cùng 1 khoản nợ -> chỉ 1 thành công"""
        ma_ct, _ = self.new_debt(800000)
        barrier = threading.Barrier(2)
        results = []

        def worker():
            barrier.wait()
            results.append(self.collect(ma_ct, 800000))

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        codes = sorted(r[0] for r in results)
        self.assertEqual(codes, [200, 409], results)
        row = self.ct_row(ma_ct)
        self.assertEqual((row['so_tien_da_nop'], row['trang_thai']), (800000, 'DA_NOP_DU'))
        conn = self.db()
        n = conn.execute("SELECT COUNT(*) AS c FROM PHIEU_THU WHERE ma_ct=?", (ma_ct,)).fetchone()['c']
        conn.close()
        self.assertEqual(n, 1)

    def test_concurrent_partial_payments_all_recorded(self):
        """Các lần nộp một phần độc lập có tổng <= còn nợ đều được ghi nhận"""
        ma_ct, _ = self.new_debt(900000)
        barrier = threading.Barrier(3)
        results = []

        def worker():
            barrier.wait()
            results.append(self.collect(ma_ct, 300000))

        threads = [threading.Thread(target=worker) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(r[0] for r in results), [200, 200, 200], results)
        self.assertEqual(self.ct_row(ma_ct)['so_tien_da_nop'], 900000)
        codes = {r[1]['receipt']['ma_phieu'] for r in results}
        self.assertEqual(len(codes), 3, "Mã phiếu thu phải duy nhất")

    def test_idempotent_transaction_code(self):
        """NFR-PAY-01: Gửi lặp cùng ma_giao_dich -> trả biên lai cũ, không cộng tiền lần 2"""
        ma_ct, _ = self.new_debt(1000000)
        status1, d1 = self.collect(ma_ct, 300000, ma_giao_dich="GD-20261207-0001")
        status2, d2 = self.collect(ma_ct, 300000, ma_giao_dich="GD-20261207-0001")
        self.assertEqual((status1, status2), (200, 200))
        self.assertTrue(d2.get('idempotent'))
        self.assertEqual(d1['receipt']['ma_phieu'], d2['receipt']['ma_phieu'])
        self.assertEqual(self.ct_row(ma_ct)['so_tien_da_nop'], 300000)

    def test_transaction_code_is_immutable(self):
        """NFR-PAY-01: Dùng lại ma_giao_dich cho số tiền / khoản khác -> 409 ERR_TX_IMMUTABLE"""
        ma_ct, ma_ho = self.new_debt(1000000)
        ma_dot2 = self.make_period('2027-01')
        ma_ct2 = self.make_utility(ma_dot2, ma_ho, 1000000)
        self.assertEqual(self.collect(ma_ct, 300000, ma_giao_dich="GD-X")[0], 200)

        status, data = self.collect(ma_ct, 400000, ma_giao_dich="GD-X")
        self.assertEqual((status, data.get('error_code')), (409, 'ERR_TX_IMMUTABLE'))
        status, data = self.collect(ma_ct2, 300000, ma_giao_dich="GD-X")
        self.assertEqual((status, data.get('error_code')), (409, 'ERR_TX_IMMUTABLE'))
        self.assertEqual(self.ct_row(ma_ct)['so_tien_da_nop'], 300000)
        self.assertEqual(self.ct_row(ma_ct2)['so_tien_da_nop'], 0)

    def test_household_debt_lookup(self):
        """Tra cứu công nợ: thiếu tham số 400, không thấy 404, có công nợ và lịch sử phiếu thu"""
        ma_ct, ma_ho = self.new_debt(500000)
        self.collect(ma_ct, 100000)
        conn = self.db()
        so_can_ho = conn.execute("SELECT so_can_ho FROM HO_KHAU WHERE ma_ho=?", (ma_ho,)).fetchone()['so_can_ho']
        conn.close()

        self.assertEqual(call(ketoan_handler.get_household_debt, {})[0], 400)
        self.assertEqual(call(ketoan_handler.get_household_debt, {'so_can_ho': ['ZZZ999']})[0], 404)

        status, data = call(ketoan_handler.get_household_debt, {'so_can_ho': [so_can_ho.lower()]})
        self.assertEqual(status, 200)
        debt = [d for d in data['debts'] if d['ma_ct'] == ma_ct]
        self.assertEqual(debt[0]['con_no'], 400000)

    def test_receipts_history_lists_new_receipts(self):
        ma_ct, _ = self.new_debt(500000)
        ma_phieu = self.collect(ma_ct, 100000)[1]['receipt']['ma_phieu']
        status, data = call(ketoan_handler.get_receipts)
        self.assertEqual(status, 200)
        self.assertIn(ma_phieu, [r['ma_phieu'] for r in data['data']])

    def test_receipt_codes_are_unique_and_formatted(self):
        ma_ct, _ = self.new_debt(500000)
        codes = [self.collect(ma_ct, 1000)[1]['receipt']['ma_phieu'] for _ in range(5)]
        self.assertEqual(len(set(codes)), 5)
        for c in codes:
            self.assertRegex(c, r'^PT-\d{8}-\d{4}$')


class TestUC10ThongKe(KeToanTestBase):
    """UC10: TC-STA-01..03"""

    def test_tc_sta_01_statistics_kpi(self):
        """TC-STA-01: KPI tài chính, tỷ lệ thu nộp"""
        status, resp = call(ketoan_handler.get_statistics)
        self.assertEqual(status, 200)
        overview = resp['data']['overview']
        self.assertGreater(overview['total_apartments'], 0)
        self.assertGreaterEqual(overview['tong_phai_thu'], overview['tong_da_thu'])
        self.assertEqual(overview['tong_con_no'], overview['tong_phai_thu'] - overview['tong_da_thu'])
        self.assertEqual(overview['ty_le_thu'],
                         round(overview['tong_da_thu'] / overview['tong_phai_thu'] * 100, 1))

    def test_tc_sta_02_zero_total_is_safe(self):
        """TC-STA-02: Tổng phải thu = 0 -> tỷ lệ 0%, không lỗi chia cho 0"""
        conn = self.db()
        conn.execute("DELETE FROM PHIEU_THU")
        conn.execute("DELETE FROM CHI_TIET_THU")
        conn.commit()
        conn.close()
        status, resp = call(ketoan_handler.get_statistics)
        self.assertEqual(status, 200)
        self.assertEqual(resp['data']['overview']['ty_le_thu'], 0)
        self.assertEqual(resp['data']['top_debtors'], [])

    def test_tc_sta_03_top_debtors_sorted_max_10(self):
        """TC-STA-03: Top nợ đọng tối đa 10 hộ, giảm dần theo số nợ"""
        status, resp = call(ketoan_handler.get_statistics)
        top = resp['data']['top_debtors']
        self.assertLessEqual(len(top), 10)
        debts = [t['tong_no'] for t in top]
        self.assertEqual(debts, sorted(debts, reverse=True))
        self.assertTrue(all(d > 0 for d in debts))


class TestRBAC(KeToanTestBase):
    """NFR-SEC-01 / BR-02: Mọi API kế toán phải kiểm tra vai trò"""

    def test_residents_and_anonymous_are_blocked_everywhere(self):
        ma_ct = self.make_utility(self.make_period(), self.first_apartment_id(), 500000)
        calls = [
            (ketoan_handler.get_periods, ()),
            (ketoan_handler.get_period_details, (1,)),
            (ketoan_handler.create_period, ({"ten_dot": "x", "thang_nam": "2027-02"},)),
            (ketoan_handler.update_utility_bills, ({"ma_dot": 1, "ma_ho": 1, "ma_kt": UTILITY_KT, "so_tien": 1},)),
            (ketoan_handler.get_household_debt, ({'so_can_ho': ['A0201']},)),
            (ketoan_handler.collect_fee, ({"ma_ct": ma_ct, "so_tien": 1000, "nguoi_nop": "x"},)),
            (ketoan_handler.get_receipts, ()),
            (ketoan_handler.get_statistics, ()),
        ]
        for role in ('CU_DAN', '', 'GIA_MAO'):
            for fn, args in calls:
                status, data = call(fn, *args, role=role)
                self.assertEqual(status, 403, f"{fn.__name__} với vai trò '{role}'")
                self.assertFalse(data['success'])
        # Không có khoản nào bị gạch nợ
        self.assertEqual(self.ct_row(ma_ct)['so_tien_da_nop'], 0)

    def test_role_matrix_follows_srs(self):
        """BQT: được lập đợt thu (UC07) và xem thống kê (UC10) nhưng không được thu tiền, nhập điện nước, tra cứu công nợ"""
        status, _ = call(ketoan_handler.get_statistics, role='BAN_QUAN_TRI')
        self.assertEqual(status, 200)
        status, _ = call(ketoan_handler.create_period, {"ten_dot": "BQT lập", "thang_nam": "2027-03"},
                         role='BAN_QUAN_TRI')
        self.assertEqual(status, 201)
        status, _ = call(ketoan_handler.collect_fee, {"ma_ct": 1, "so_tien": 1000, "nguoi_nop": "x"},
                         role='BAN_QUAN_TRI')
        self.assertEqual(status, 403)
        status, _ = call(ketoan_handler.update_utility_bills,
                         {"ma_dot": 1, "ma_ho": 1, "ma_kt": UTILITY_KT, "so_tien": 1}, role='BAN_QUAN_TRI')
        self.assertEqual(status, 403)
        status, _ = call(ketoan_handler.get_household_debt, {"so_can_ho": ["A0201"]}, role="BAN_QUAN_TRI")
        self.assertEqual(status, 403)
        status, _ = call(ketoan_handler.get_receipts, role="BAN_QUAN_TRI")
        self.assertEqual(status, 403)


if __name__ == '__main__':
    print("=" * 70)
    print("    CHẠY BỘ KIỂM THỬ TỰ ĐỘNG PHÂN HỆ KẾ TOÁN (TUẤN ANH - MSSV 20235645)")
    print("=" * 70)
    unittest.main(verbosity=2)
