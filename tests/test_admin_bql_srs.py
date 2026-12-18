# -*- coding: utf-8 -*-
"""
Bộ kiểm thử tích hợp tự động cho Server entrypoint và phân hệ Admin / Ban Quản Lý
theo đặc tả SRS (Mục 6.3 Ma trận Truy vết RTM).
Chạy trên file SQLite tạm thời, hoàn toàn cô lập với database.db thật.
"""

import http.server
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

import backend.config as config
import backend.database as database
import backend.helpers as helpers
from backend.router import BlueMoonRequestHandler


class TestBMFMAdminAndBQL(unittest.TestCase):
    """Kiểm thử end-to-end qua HTTP Server thật trên CSDL SQLite tạm."""

    @classmethod
    def setUpClass(cls):
        cls._tmp_dir = tempfile.TemporaryDirectory()
        cls._orig_config_db = config.DB_PATH
        cls._orig_db_path = database.DB_PATH

        cls._test_db_path = os.path.join(cls._tmp_dir.name, "test_bmfm.db")
        config.DB_PATH = cls._test_db_path
        database.DB_PATH = cls._test_db_path

        helpers.ACTIVE_SESSIONS.clear()
        helpers.REVOKED_TOKENS.clear()
        helpers.REVOKED_USERS.clear()
        helpers.REQUIRE_ACTIVE_SESSION = False

        database.init_database()

        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), BlueMoonRequestHandler)
        cls.server.daemon_threads = True
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"

        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        config.DB_PATH = cls._orig_config_db
        database.DB_PATH = cls._orig_db_path
        cls._tmp_dir.cleanup()

    def request(self, method, path, body=None, token=None, extra_headers=None):
        """Gửi HTTP request tới server test và trả về (status_code, parsed_body_or_text)."""
        url = f"{self.base_url}{path}"
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if extra_headers:
            headers.update(extra_headers)

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req) as resp:
                raw = resp.read().decode("utf-8")
                try:
                    return resp.status, json.loads(raw)
                except json.JSONDecodeError:
                    return resp.status, raw
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8")
            try:
                return err.code, json.loads(raw)
            except json.JSONDecodeError:
                return err.code, raw

    def login(self, username, password):
        """Đăng nhập và trả về Bearer token."""
        status, res = self.request("POST", "/api/auth/login", {"username": username, "password": password})
        self.assertEqual(status, 200, f"Login failed for {username}: {res}")
        self.assertTrue(res.get("token"))
        return res["token"]

    def test_01_server_static_and_cors(self):
        """Kiểm tra server.py / BlueMoonRequestHandler phục vụ trang chủ & CORS."""
        status, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Blue Moon", body)

        status_opt, _ = self.request("OPTIONS", "/api/apartments")
        self.assertEqual(status_opt, 200)

    def test_02_rbac_token_spoofing_protection(self):
        """NFR-SEC-01: Token CU_DAN/KE_TOAN kèm header giả mạo X-User-Role vẫn bị chặn 403."""
        kt_token = self.login("ketoan_minh", "ketoan123")
        cd_token = self.login("cudan_a1205", "123456")

        for tok in (kt_token, cd_token):
            status, res = self.request(
                "POST",
                "/api/apartments",
                {"so_can_ho": "Z9999", "dien_tich": 80, "so_tang": 9},
                token=tok,
                extra_headers={"X-User-Role": "BAN_QUAN_LY"}
            )
            self.assertEqual(status, 403)
            self.assertEqual(res.get("error_code"), "ERR_FORBIDDEN")

            status_bk, _ = self.request(
                "GET",
                "/api/backup",
                token=tok,
                extra_headers={"X-User-Role": "ADMIN"}
            )
            self.assertEqual(status_bk, 403)

    def test_03_admin_user_lifecycle_and_session_revocation(self):
        """TC-USR-01..05: Tạo TK, check MK < 6, khóa/mở khóa thu hồi phiên, chặn khóa Admin gốc."""
        admin_token = self.login("admin", "admin123")

        # 1. Mật khẩu < 6 ký tự bị chặn 400
        st_short, _ = self.request("POST", "/api/users", {
            "ten_dang_nhap": "kt_short",
            "mat_khau": "123",
            "ho_ten": "Test Short",
            "vai_tro": "KE_TOAN"
        }, token=admin_token)
        self.assertEqual(st_short, 400)

        # 2. Tạo cán bộ hợp lệ -> 201
        st_ok, res_ok = self.request("POST", "/api/users", {
            "ten_dang_nhap": "kt_test_01",
            "mat_khau": "secret123",
            "ho_ten": "Kế toán Test",
            "vai_tro": "KE_TOAN",
            "ma_ho": ""
        }, token=admin_token)
        self.assertEqual(st_ok, 201)
        new_uid = res_ok["data"]["ma_tk"]

        # Login với tài khoản mới
        staff_token = self.login("kt_test_01", "secret123")
        st_apts, _ = self.request("GET", "/api/apartments", token=staff_token)
        self.assertEqual(st_apts, 200)

        # 3. Khóa tài khoản -> token cũ bị thu hồi, login bị chặn 403
        st_lock, res_lock = self.request("PUT", f"/api/users/{new_uid}/toggle", {}, token=admin_token)
        self.assertEqual(st_lock, 200)
        self.assertEqual(res_lock["data"]["trang_thai"], "KHOA")

        st_relog, _ = self.request("POST", "/api/auth/login", {"username": "kt_test_01", "password": "secret123"})
        self.assertEqual(st_relog, 403)

        # 4. Mở khóa lại -> token cũ đã bị thu hồi vẫn không được chấp nhận nếu gọi API bảo vệ vai trò
        st_unlock, res_unlock = self.request("PUT", f"/api/users/{new_uid}/toggle", {}, token=admin_token)
        self.assertEqual(st_unlock, 200)
        self.assertEqual(res_unlock["data"]["trang_thai"], "HOAT_DONG")

        st_old_tok, _ = self.request("GET", "/api/apartments", token=staff_token)
        self.assertEqual(st_old_tok, 403)

        # Login lại lấy token mới thì hoạt động bình thường
        new_staff_token = self.login("kt_test_01", "secret123")
        st_new_tok, _ = self.request("GET", "/api/apartments", token=new_staff_token)
        self.assertEqual(st_new_tok, 200)

        # 5. Không được khóa Admin gốc (ma_tk=1)
        st_root, res_root = self.request("PUT", "/api/users/1/toggle", {}, token=admin_token)
        self.assertEqual(st_root, 403)
        self.assertEqual(res_root.get("error_code"), "ERR_PROTECTED_ADMIN")

    def test_04_bql_apartments_residents_and_owner_approval(self):
        """TC-APT-01..04, TC-RES-01..04, BR-16: BQL độc quyền ghi, toàn vẹn ma_chu_ho & duyệt chủ hộ."""
        admin_token = self.login("admin", "admin123")
        bql_token = self.login("bql_truongban", "bql123")

        # 1. ADMIN không được thêm căn hộ (BR-03)
        st_admin_apt, _ = self.request("POST", "/api/apartments", {
            "so_can_ho": "Z101", "dien_tich": 70, "so_tang": 1
        }, token=admin_token)
        self.assertEqual(st_admin_apt, 403)

        # 2. BQL tạo 2 căn hộ mới
        st_a1, res_a1 = self.request("POST", "/api/apartments", {
            "so_can_ho": "T0101", "dien_tich": 75.5, "so_tang": 1, "trang_thai": "DANG_O"
        }, token=bql_token)
        self.assertEqual(st_a1, 201)
        ho_1 = res_a1["data"]["ma_ho"]

        st_a2, res_a2 = self.request("POST", "/api/apartments", {
            "so_can_ho": "T0102", "dien_tich": 80.0, "so_tang": 1, "trang_thai": "DANG_O"
        }, token=bql_token)
        self.assertEqual(st_a2, 201)
        ho_2 = res_a2["data"]["ma_ho"]

        # 3. Thêm Chủ hộ cho T0101 -> tự đồng bộ ma_chu_ho
        st_r1, res_r1 = self.request("POST", "/api/residents", {
            "ma_ho": ho_1,
            "ho_ten": "Nguyễn Test Chủ Hộ",
            "so_cccd": "001099887766",
            "ngay_sinh": "1990-05-05",
            "gioi_tinh": "NAM",
            "quan_he_chu_ho": "Chủ hộ",
            "so_dien_thoai": "0999888777"
        }, token=bql_token)
        self.assertEqual(st_r1, 201)
        nk_1 = res_r1["data"]["ma_nk"]

        # Không được gán nhân khẩu của T0101 làm ma_chu_ho của T0102
        st_bad_owner, res_bad_owner = self.request("PUT", f"/api/apartments/{ho_2}", {
            "ma_chu_ho": nk_1
        }, token=bql_token)
        self.assertEqual(st_bad_owner, 400)
        self.assertEqual(res_bad_owner.get("error_code"), "ERR_INVALID_OWNER_APARTMENT")

        # 4. Chủ hộ T0101 đăng ký tài khoản -> CHO_DUYET -> BQL duyệt -> Login OK
        st_reg, res_reg = self.request("POST", "/api/auth/register", {
            "username": "cudan_t0101",
            "password": "password123",
            "fullname": "Nguyễn Test Chủ Hộ",
            "phone": "0999888777",
            "so_can_ho": "T0101",
            "so_cccd": "001099887766"
        })
        self.assertEqual(st_reg, 201)
        self.assertEqual(res_reg["user"]["trang_thai"], "CHO_DUYET")
        reg_uid = res_reg["user"]["ma_tk"]

        st_login_wait, _ = self.request("POST", "/api/auth/login", {
            "username": "cudan_t0101", "password": "password123"
        })
        self.assertEqual(st_login_wait, 403)

        st_app, _ = self.request("PUT", f"/api/users/{reg_uid}/approve", {}, token=bql_token)
        self.assertEqual(st_app, 200)

        # Duyệt lần 2 phải báo 409
        st_app_dup, _ = self.request("PUT", f"/api/users/{reg_uid}/approve", {}, token=bql_token)
        self.assertEqual(st_app_dup, 409)

        self.login("cudan_t0101", "password123")

        # 5. Chuyển nhân khẩu nk_1 từ T0101 sang T0102 -> T0101 phải clear ma_chu_ho = NULL
        st_move, _ = self.request("PUT", f"/api/residents/{nk_1}", {
            "ma_ho": ho_2,
            "quan_he_chu_ho": "Chủ hộ"
        }, token=bql_token)
        self.assertEqual(st_move, 200)

        _, apts_after = self.request("GET", "/api/apartments", token=bql_token)
        t0101 = next(a for a in apts_after["data"] if a["ma_ho"] == ho_1)
        t0102 = next(a for a in apts_after["data"] if a["ma_ho"] == ho_2)
        self.assertIsNone(t0101["ma_chu_ho"])
        self.assertEqual(t0102["ma_chu_ho"], nk_1)

        # 6. Chặn xóa căn hộ đã có lịch sử công nợ (ma_ho=1 từ dữ liệu mẫu) -> 409
        st_del_restrict, res_del_restrict = self.request("DELETE", "/api/apartments/1", token=bql_token)
        self.assertEqual(st_del_restrict, 409)
        self.assertEqual(res_del_restrict.get("error_code"), "ERR_FINANCIAL_HISTORY_RESTRICT")

        # Xóa căn hộ T0101 chưa có công nợ -> 200
        st_del_ok, _ = self.request("DELETE", f"/api/apartments/{ho_1}", token=bql_token)
        self.assertEqual(st_del_ok, 200)

    def test_05_bql_temporary_vehicles_and_fees_validation(self):
        """TC-TMP-01..03, TC-VEH-01..04, TC-FEE-01..03: Validation & đồng bộ trạng thái."""
        bql_token = self.login("bql_truongban", "bql123")

        # 1. Tạm trú / Tạm vắng: Tạo, chặn ngày ngược, cập nhật, xóa đồng bộ trạng thái nhân khẩu
        st_bad_date, _ = self.request("POST", "/api/temporary-residence", {
            "ma_nk": 2, "loai": "TAM_TRU", "tu_ngay": "2026-12-10", "den_ngay": "2026-12-01"
        }, token=bql_token)
        self.assertEqual(st_bad_date, 400)

        st_tmp, res_tmp = self.request("POST", "/api/temporary-residence", {
            "ma_nk": 2, "loai": "TAM_TRU", "tu_ngay": "2026-12-01", "den_ngay": "2026-12-10", "ly_do": "Công tác"
        }, token=bql_token)
        self.assertEqual(st_tmp, 201)
        ttv_id = res_tmp["data"]["ma_ttv"]

        st_bad_loai, _ = self.request("PUT", f"/api/temporary-residence/{ttv_id}", {"loai": "SAI_LOAI"}, token=bql_token)
        self.assertEqual(st_bad_loai, 400)

        st_upd_tmp, _ = self.request("PUT", f"/api/temporary-residence/{ttv_id}", {"loai": "TAM_VANG"}, token=bql_token)
        self.assertEqual(st_upd_tmp, 200)

        st_del_tmp, _ = self.request("DELETE", f"/api/temporary-residence/{ttv_id}", token=bql_token)
        self.assertEqual(st_del_tmp, 200)

        # 2. Phương tiện: Đăng ký, chuẩn hóa viết hoa, update kiểm tra ma_ho & trang_thai
        st_veh, res_veh = self.request("POST", "/api/vehicles", {
            "ma_ho": 1, "bien_so": "29md-999.88", "loai_xe": "XE_DAP_DIEN", "ten_xe": "VinFast Evo"
        }, token=bql_token)
        self.assertEqual(st_veh, 201)
        self.assertEqual(res_veh["data"]["bien_so"], "29MD-999.88")
        pt_id = res_veh["data"]["ma_pt"]

        st_veh_bad_ho, _ = self.request("PUT", f"/api/vehicles/{pt_id}", {"ma_ho": 99999}, token=bql_token)
        self.assertEqual(st_veh_bad_ho, 404)

        st_veh_bad_st, _ = self.request("PUT", f"/api/vehicles/{pt_id}", {"trang_thai": "INVALID"}, token=bql_token)
        self.assertEqual(st_veh_bad_st, 400)

        # 3. Khoản thu: Validate loai/cach_tinh/trang_thai khi update & chặn xóa khoản thu đang dùng
        st_fee, res_fee = self.request("POST", "/api/fees", {
            "ten_khoan_thu": "Phí test", "loai": "TU_NGUYEN", "cach_tinh": "THEO_HO", "don_gia": 10000
        }, token=bql_token)
        self.assertEqual(st_fee, 201)
        kt_id = res_fee["data"]["ma_kt"]

        st_fee_bad, _ = self.request("PUT", f"/api/fees/{kt_id}", {"loai": "SAI_PHAN_LOAI"}, token=bql_token)
        self.assertEqual(st_fee_bad, 400)

        st_fee_del_used, res_fee_used = self.request("DELETE", "/api/fees/1", token=bql_token)
        self.assertEqual(st_fee_del_used, 409)
        self.assertEqual(res_fee_used.get("error_code"), "ERR_FEE_IN_USE")

        st_fee_del_ok, _ = self.request("DELETE", f"/api/fees/{kt_id}", token=bql_token)
        self.assertEqual(st_fee_del_ok, 200)

    def test_06_proposals_admin_vs_bql_separation(self):
        """TC-PRO-01..04 (BR-15): Admin chỉ duyệt trạng thái, BQL mới được trả lời phan_hoi."""
        cd_token = self.login("cudan_a1205", "123456")
        admin_token = self.login("admin", "admin123")
        bql_token = self.login("bql_truongban", "bql123")
        kt_token = self.login("ketoan_minh", "ketoan123")

        st_create, res_create = self.request("POST", "/api/proposals", {
            "loai_yeu_cau": "SUA_CHUA",
            "tieu_de": "Kiểm tra đèn hành lang",
            "noi_dung": "Đèn tầng 12 nhấp nháy"
        }, token=cd_token)
        self.assertEqual(st_create, 201)
        yc_id = res_create["data"]["ma_yc"]

        # Kế toán bị chặn 403
        st_kt, _ = self.request("POST", "/api/proposals/review", {
            "ma_yc": yc_id, "trang_thai": "DA_DUYET"
        }, token=kt_token)
        self.assertEqual(st_kt, 403)

        # Admin cố gửi phan_hoi -> bị chặn 403 ERR_BQL_REPLY_ONLY
        st_admin_reply, res_admin_reply = self.request("POST", "/api/proposals/review", {
            "ma_yc": yc_id, "trang_thai": "DA_DUYET", "phan_hoi": "Admin trả lời thay BQL"
        }, token=admin_token)
        self.assertEqual(st_admin_reply, 403)
        self.assertEqual(res_admin_reply.get("error_code"), "ERR_BQL_REPLY_ONLY")

        # Admin chỉ duyệt trạng thái -> 200
        st_admin_ok, _ = self.request("POST", "/api/proposals/review", {
            "ma_yc": yc_id, "trang_thai": "DA_DUYET"
        }, token=admin_token)
        self.assertEqual(st_admin_ok, 200)

        # BQL trả lời chính thức -> 200
        st_bql_ok, res_bql_ok = self.request("POST", "/api/proposals/review", {
            "ma_yc": yc_id, "trang_thai": "DA_XU_LY", "phan_hoi": "BQL đã thay bóng đèn mới"
        }, token=bql_token)
        self.assertEqual(st_bql_ok, 200)
        self.assertEqual(res_bql_ok["data"]["phan_hoi"], "BQL đã thay bóng đèn mới")

        # Admin cố ghi đè phan_hoi bằng chuỗi rỗng -> vẫn bị chặn 403 ERR_BQL_REPLY_ONLY
        st_admin_clear, _ = self.request("POST", "/api/proposals/review", {
            "ma_yc": yc_id, "trang_thai": "DA_XU_LY", "phan_hoi": ""
        }, token=admin_token)
        self.assertEqual(st_admin_clear, 403)

    def test_07_backup_and_two_phase_atomic_restore(self):
        """TC-BAK-01..04 (BR-13, NFR-REL-01): Backup 10 bảng, Restore 2 pha và Rollback khi JSON lỗi."""
        admin_token = self.login("admin", "admin123")
        bql_token = self.login("bql_truongban", "bql123")

        # 1. Sao lưu đầy đủ 10 bảng
        st_bk, res_bk = self.request("GET", "/api/backup", token=admin_token)
        self.assertEqual(st_bk, 200)
        backup_data = res_bk["data"]
        self.assertEqual(len(backup_data.keys()), 10)
        orig_apt_count = len(backup_data["HO_KHAU"])

        # 2. Thử Restore với cột rác -> bị chặn 400 ERR_INVALID_COLUMN_SCHEMA
        bad_col_backup = json.loads(json.dumps(res_bk))
        bad_col_backup["data"]["HO_KHAU"][0]["cot_khong_ton_tai"] = 123
        st_bad_col, res_bad_col = self.request("POST", "/api/restore", bad_col_backup, token=admin_token)
        self.assertEqual(st_bad_col, 400)
        self.assertEqual(res_bad_col.get("error_code"), "ERR_INVALID_COLUMN_SCHEMA")

        # 3. Thử Restore với lỗi FK ở bảng thứ 8 (CHI_TIET_THU) -> Rollback toàn vẹn dữ liệu cũ
        bad_fk_backup = json.loads(json.dumps(res_bk))
        bad_fk_backup["data"]["CHI_TIET_THU"][0]["ma_ho"] = 999999
        st_bad_fk, res_bad_fk = self.request("POST", "/api/restore", bad_fk_backup, token=admin_token)
        self.assertEqual(st_bad_fk, 400)
        self.assertEqual(res_bad_fk.get("error_code"), "ERR_RESTORE_ROLLBACK")

        # Dữ liệu hiện tại vẫn nguyên vẹn
        _, apts_check = self.request("GET", "/api/apartments", token=bql_token)
        self.assertEqual(len(apts_check["data"]), orig_apt_count)

        # 4. Tạo thêm 1 căn hộ tạm, rồi Restore lại bản backup chuẩn -> phải quay về số căn hộ ban đầu
        st_extra, _ = self.request("POST", "/api/apartments", {
            "so_can_ho": "TEMP_DEL", "dien_tich": 50, "so_tang": 1
        }, token=bql_token)
        self.assertEqual(st_extra, 201)

        st_restore_ok, _ = self.request("POST", "/api/restore", res_bk, token=admin_token)
        self.assertEqual(st_restore_ok, 200)

        # Sau khi Restore thành công, phiên cũ phải bị thu hồi -> cần login lại
        st_old_bql, _ = self.request("GET", "/api/apartments", token=bql_token)
        self.assertEqual(st_old_bql, 403)

        bql_token_new = self.login("bql_truongban", "bql123")
        _, apts_restored = self.request("GET", "/api/apartments", token=bql_token_new)
        self.assertEqual(len(apts_restored["data"]), orig_apt_count)


if __name__ == "__main__":
    unittest.main()
