"""Chạy từ resident_portal: py -m unittest discover -s tests -v."""

import http.client
import json
import shutil
import threading
import time
import unittest
import uuid
from http.cookies import SimpleCookie
from pathlib import Path

from backend.auth import AuthService, MAX_FAILED_ATTEMPTS
from backend.database import connect, initialize
from backend.http import COOKIE_NAME, ResidentServer
from backend.security import hash_password, token_digest, verify_password

ROOT = Path(__file__).resolve().parents[1]
TEST_TEMP = ROOT / "tests" / "artifacts"


class TemporaryWorkspace:
    """Thư mục test có tên duy nhất, kế thừa ACL Windows của workspace."""

    def __init__(self):
        self.path = TEST_TEMP / uuid.uuid4().hex
        self.path.mkdir(parents=True)
        self.name = str(self.path)

    def cleanup(self):
        # Chỉ dọn thư mục do test tạo, luôn nằm dưới tests/artifacts.
        if not self.path.resolve().is_relative_to(TEST_TEMP.resolve()):
            raise RuntimeError("Thư mục test nằm ngoài workspace cho phép")
        shutil.rmtree(self.path)


class ResidentAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        TEST_TEMP.mkdir(parents=True, exist_ok=True)
        cls.seed_directory = TemporaryWorkspace()
        cls.seed_path = Path(cls.seed_directory.name) / "seed.db"
        initialize(cls.seed_path, demo=True)
        conn = connect(cls.seed_path)
        try:
            password_hash = hash_password("123456")
            with conn:
                conn.executemany("""
                    INSERT INTO NGUOI_DUNG
                    (ten_dang_nhap, mat_khau_hash, ho_ten, vai_tro, ma_ho, trang_thai)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, [
                    ("locked", password_hash, "Cư dân bị khóa", "CU_DAN", 1, "KHOA"),
                    ("admin", password_hash, "Quản trị viên", "ADMIN", None, "HOAT_DONG"),
                    ("unlinked", password_hash, "Cư dân chưa liên kết", "CU_DAN", None, "HOAT_DONG"),
                ])
        finally:
            conn.close()

    @classmethod
    def tearDownClass(cls):
        cls.seed_directory.cleanup()

    def setUp(self):
        self.directory = TemporaryWorkspace()
        self.database = Path(self.directory.name) / "test.db"
        shutil.copyfile(self.seed_path, self.database)
        self.server = ResidentServer(("127.0.0.1", 0), self.database, ROOT / "frontend")
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        self.cookie = None

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.directory.cleanup()

    def request(self, method, path, body=None, headers=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        request_headers = {"Content-Type": "application/json"}
        if self.cookie:
            request_headers["Cookie"] = self.cookie
        request_headers.update(headers or {})
        payload = raw if raw is not None else (json.dumps(body) if body is not None else None)
        try:
            conn.request(method, path, body=payload, headers=request_headers)
            response = conn.getresponse()
            response_headers = dict(response.getheaders())
            data = response.read()
            if response_headers.get("Content-Type", "").startswith("application/json"):
                data = json.loads(data.decode("utf-8"))
            return response.status, data, response_headers
        finally:
            conn.close()

    def login(self, username="cudan_a1205", password="123456", **extra):
        status, data, headers = self.request("POST", "/api/auth/login", {"username": username, "password": password, **extra})
        if status == 200:
            self.cookie = headers["Set-Cookie"].split(";", 1)[0]
        return status, data, headers

    def execute(self, sql, params=()):
        conn = connect(self.database)
        try:
            with conn:
                return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def test_login_returns_only_linked_apartment(self):
        status, result, headers = self.login()
        self.assertEqual(status, 200)
        self.assertEqual(result["data"]["apartment"]["so_can_ho"], "A1205")
        self.assertNotIn("mat_khau_hash", result["data"]["user"])
        self.assertNotIn("token_hash", json.dumps(result))
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_second_resident_sees_second_apartment(self):
        self.assertEqual(self.login("cudan_b0402")[1]["data"]["apartment"]["so_can_ho"], "B0402")

    def test_forged_household_and_role_cannot_select_other_household(self):
        self.login(ma_ho=2, vai_tro="ADMIN")
        status, result, _ = self.request("GET", "/api/auth/me?ma_ho=2", headers={"X-User-Role": "ADMIN"})
        self.assertEqual(status, 200)
        self.assertEqual(result["data"]["user"]["vai_tro"], "CU_DAN")
        self.assertEqual(result["data"]["apartment"]["so_can_ho"], "A1205")

    def test_header_and_household_without_session_do_not_authenticate(self):
        status, _, _ = self.request("GET", "/api/auth/me?ma_ho=1", headers={"X-User-Role": "CU_DAN"})
        self.assertEqual(status, 401)

    def test_unknown_and_wrong_password_share_message(self):
        first = self.login("not_found")[1]
        second = self.login(password="incorrect")[1]
        self.assertEqual(first, second)
        self.assertEqual(first["code"], "INVALID_CREDENTIALS")

    def test_empty_and_invalid_fields_rejected(self):
        for body in [{}, {"username": [], "password": "123456"}, {"username": "x", "password": None}, {"username": "x", "password": ""}]:
            with self.subTest(body=body):
                self.assertEqual(self.request("POST", "/api/auth/login", body)[0], 400)

    def test_locked_account_rejected(self):
        status, data, _ = self.login("locked")
        self.assertEqual((status, data["code"]), (403, "ACCOUNT_LOCKED"))

    def test_staff_account_rejected(self):
        status, data, _ = self.login("admin")
        self.assertEqual((status, data["code"]), (403, "RESIDENT_ONLY"))

    def test_unlinked_account_has_no_default_apartment(self):
        status, result, _ = self.login("unlinked")
        self.assertEqual(status, 200)
        self.assertIsNone(result["data"]["apartment"])
        self.assertIsNone(result["data"]["user"]["ma_ho"])

    def test_session_restores_and_survives_service_restart(self):
        self.login()
        self.server.auth = AuthService(self.database)
        status, result, _ = self.request("GET", "/api/auth/me")
        self.assertEqual(status, 200)
        self.assertEqual(result["data"]["user"]["ten_dang_nhap"], "cudan_a1205")

    def test_session_token_is_hashed_in_database(self):
        self.login()
        cookie = SimpleCookie(self.cookie)
        raw_token = cookie[COOKIE_NAME].value
        stored = self.execute("SELECT token_hash FROM PHIEN_DANG_NHAP")[0][0]
        self.assertNotEqual(raw_token, stored)
        self.assertEqual(token_digest(raw_token), stored)

    def test_expired_session_rejected_and_cookie_cleared(self):
        self.login()
        self.execute("UPDATE PHIEN_DANG_NHAP SET het_han = ?", (int(time.time()) - 1,))
        status, data, headers = self.request("GET", "/api/auth/me")
        self.assertEqual((status, data["code"]), (401, "SESSION_EXPIRED"))
        self.assertIn("Max-Age=0", headers["Set-Cookie"])

    def test_locking_logged_in_user_revokes_access(self):
        self.login()
        self.execute("UPDATE NGUOI_DUNG SET trang_thai = 'KHOA' WHERE ten_dang_nhap = 'cudan_a1205'")
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 401)

    def test_role_change_revokes_resident_session(self):
        self.login()
        self.execute("UPDATE NGUOI_DUNG SET vai_tro = 'ADMIN' WHERE ten_dang_nhap = 'cudan_a1205'")
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 401)

    def test_new_login_rotates_current_session(self):
        self.login()
        old_cookie = self.cookie
        self.login()
        self.assertNotEqual(old_cookie, self.cookie)
        self.assertEqual(self.request("GET", "/api/auth/me", headers={"Cookie": old_cookie})[0], 401)
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 200)

    def test_logout_requires_csrf_and_revokes_session(self):
        _, data, _ = self.login()
        self.assertEqual(self.request("POST", "/api/auth/logout", {}, headers={"X-CSRF-Token": "wrong"})[0], 403)
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 200)
        status, _, headers = self.request("POST", "/api/auth/logout", {}, headers={"X-CSRF-Token": data["data"]["csrf_token"]})
        self.assertEqual(status, 200)
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 401)

    def test_cross_site_login_rejected(self):
        status, _, _ = self.request("POST", "/api/auth/login", {"username": "cudan_a1205", "password": "123456"}, headers={"Origin": "https://other.example"})
        self.assertEqual(status, 403)

    def test_same_origin_login_allowed(self):
        status, _, _ = self.request("POST", "/api/auth/login", {"username": "cudan_a1205", "password": "123456"}, headers={"Origin": f"http://127.0.0.1:{self.server.server_port}"})
        self.assertEqual(status, 200)

    def test_malformed_json_rejected(self):
        self.assertEqual(self.request("POST", "/api/auth/login", raw="{invalid")[0], 400)
        self.assertEqual(self.request("POST", "/api/auth/login", ["array"])[0], 400)

    def test_wrong_content_type_and_oversized_body_rejected(self):
        self.assertEqual(self.request("POST", "/api/auth/login", {}, headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.request("POST", "/api/auth/login", raw="x" * 17000)[0], 413)

    def test_rate_limit_and_attempt_expiry(self):
        for _ in range(MAX_FAILED_ATTEMPTS):
            self.assertEqual(self.login(password="wrong")[0], 401)
        self.assertEqual(self.login()[0], 429)
        self.execute("UPDATE LAN_DANG_NHAP_SAI SET thoi_diem = 0")
        self.assertEqual(self.login()[0], 200)

    def test_password_hash_preserves_whitespace(self):
        encoded = hash_password(" 123456 ")
        self.assertTrue(verify_password(" 123456 ", encoded))
        self.assertFalse(verify_password("123456", encoded))
        self.assertFalse(verify_password("123456", "invalid_hash"))

    def test_sql_injection_does_not_log_in(self):
        self.assertEqual(self.login("' OR 1=1 --")[0], 401)

    def test_static_files_and_traversal(self):
        for path in ["/", "/css/style.css", "/js/app.js", "/js/api.js", "/assets/mark.svg"]:
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 200)
        for path in ["/../server.py", "/%2e%2e/server.py", "/%5c../server.py", "/.git/config", "/data/resident.db"]:
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 404)

    def test_demo_initialization_never_resets_existing_data(self):
        self.execute("UPDATE HO_KHAU SET so_dien_thoai = '0900000000' WHERE ma_ho = 1")
        initialize(self.database, demo=True)
        self.assertEqual(self.execute("SELECT so_dien_thoai FROM HO_KHAU WHERE ma_ho = 1")[0][0], "0900000000")
        self.assertEqual(self.execute("SELECT COUNT(*) FROM NGUOI_DUNG")[0][0], 5)

    def test_contact_update_only_changes_linked_household(self):
        _, login, _ = self.login()
        csrf = {"X-CSRF-Token": login["data"]["csrf_token"]}
        status, result, _ = self.request("POST", "/api/resident/apartment?ma_ho=2",
                                        {"so_dien_thoai": " 0900000000 "}, headers=csrf)
        self.assertEqual(status, 200)
        self.assertEqual(result["data"]["so_can_ho"], "A1205")
        self.assertEqual(result["data"]["so_dien_thoai"], "0900000000")
        self.assertEqual(self.execute("SELECT so_dien_thoai FROM HO_KHAU WHERE ma_ho = 2")[0][0], "0977666555")
        _, restored, _ = self.request("GET", "/api/auth/me")
        self.assertEqual(restored["data"]["apartment"]["so_dien_thoai"], "0900000000")
        self.assertEqual(restored["data"]["apartment"]["ten_chu_ho"], "Nguyễn Văn An")
        self.assertEqual(restored["data"]["apartment"]["dien_tich"], 85.5)
        self.assertEqual(restored["data"]["user"]["so_dien_thoai"], "0911222333")

    def test_contact_rejects_invalid_phone_and_extra_fields(self):
        _, login, _ = self.login()
        csrf = {"X-CSRF-Token": login["data"]["csrf_token"]}
        bodies = [{"so_dien_thoai": value} for value in
                  (None, 900000000, "", "090123", "abcdefghij", "0911 222 333", "０９０１２３４５６７")]
        bodies += [{}, {"so_dien_thoai": "0900000000", "ma_ho": 2},
                   {"so_dien_thoai": "0900000000", "ten_chu_ho": "Tên khác", "dien_tich": 1}]
        for body in bodies:
            with self.subTest(body=body):
                self.assertEqual(self.request("POST", "/api/resident/apartment", body, headers=csrf)[0], 400)
        self.assertEqual(self.execute("SELECT so_dien_thoai FROM HO_KHAU WHERE ma_ho = 1")[0][0], "0911222333")

    def test_contact_requires_session_and_csrf(self):
        body = {"so_dien_thoai": "0900000000"}
        self.assertEqual(self.request("POST", "/api/resident/apartment", body)[0], 401)
        self.login()
        self.assertEqual(self.request("POST", "/api/resident/apartment", body)[0], 403)
        self.assertEqual(self.request("POST", "/api/resident/apartment", body,
                                      headers={"X-CSRF-Token": "wrong"})[0], 403)
        self.assertEqual(self.execute("SELECT so_dien_thoai FROM HO_KHAU WHERE ma_ho = 1")[0][0], "0911222333")

    def test_unlinked_contact_update_is_rejected(self):
        _, login, _ = self.login("unlinked")
        status, result, _ = self.request("POST", "/api/resident/apartment",
                                        {"so_dien_thoai": "0900000000"},
                                        headers={"X-CSRF-Token": login["data"]["csrf_token"]})
        self.assertEqual((status, result["code"]), (403, "APARTMENT_NOT_LINKED"))

    def member_body(self, **changes):
        return {"ho_ten": "Nguyễn Minh Quân", "ngay_sinh": "2012-11-10", "gioi_tinh": "NAM",
                "quan_he_chu_ho": "Con", "so_cccd": "", "so_dien_thoai": "", **changes}

    def test_members_are_scoped_and_registration_persists(self):
        _, login, _ = self.login()
        status, result, _ = self.request("GET", "/api/resident/members?ma_ho=2")
        self.assertEqual(status, 200)
        self.assertEqual([r["ho_ten"] for r in result["data"]], ["Nguyễn Văn An"])
        status, result, _ = self.request("POST", "/api/resident/members?ma_ho=2", self.member_body(),
                                        headers={"X-CSRF-Token": login["data"]["csrf_token"]})
        self.assertEqual(status, 201)
        self.assertEqual(result["data"]["ma_ho"], 1)
        initialize(self.database, demo=True)
        _, result, _ = self.request("GET", "/api/resident/members")
        self.assertEqual([r["ho_ten"] for r in result["data"]], ["Nguyễn Văn An", "Nguyễn Minh Quân"])
        self.assertIsNone(result["data"][1]["so_cccd"])
        self.login("cudan_b0402")
        self.assertEqual([r["ho_ten"] for r in self.request("GET", "/api/resident/members")[1]["data"]], ["Phạm Quỳnh Nga"])

    def test_member_cccd_is_unique_but_blank_is_optional(self):
        _, login, _ = self.login()
        headers = {"X-CSRF-Token": login["data"]["csrf_token"]}
        body = self.member_body(so_cccd="001212009876")
        self.assertEqual(self.request("POST", "/api/resident/members", body, headers=headers)[0], 201)
        _, login, _ = self.login("cudan_b0402")
        headers = {"X-CSRF-Token": login["data"]["csrf_token"]}
        status, result, _ = self.request("POST", "/api/resident/members", body, headers=headers)
        self.assertEqual((status, result["code"]), (409, "DUPLICATE_CCCD"))
        for name in ("Thành viên một", "Thành viên hai"):
            self.assertEqual(self.request("POST", "/api/resident/members", self.member_body(ho_ten=name), headers=headers)[0], 201)
        self.assertEqual(self.execute("SELECT COUNT(*) FROM NHAN_KHAU WHERE ma_ho = 2")[0][0], 3)

    def test_member_validation_rejects_invalid_data_and_owner_changes(self):
        _, login, _ = self.login()
        headers = {"X-CSRF-Token": login["data"]["csrf_token"]}
        changes = [{"ho_ten": "   "}, {"ho_ten": "a" * 101}, {"ngay_sinh": "2026-02-30"},
                   {"ngay_sinh": "9999-12-31"}, {"ngay_sinh": "20260101"}, {"gioi_tinh": "INVALID"},
                   {"quan_he_chu_ho": "Chủ hộ"}, {"so_cccd": "123"}, {"so_cccd": "abcdefgh1234"},
                   {"so_dien_thoai": "091123"}, {"ma_ho": 2}, {"ho_ten": None}]
        for change in changes:
            with self.subTest(change=change):
                self.assertEqual(self.request("POST", "/api/resident/members", self.member_body(**change), headers=headers)[0], 400)
        self.assertEqual(self.request("POST", "/api/resident/members", {}, headers=headers)[0], 400)
        self.assertEqual(self.execute("SELECT COUNT(*) FROM NHAN_KHAU")[0][0], 2)
        self.assertEqual(self.execute("SELECT ten_chu_ho FROM HO_KHAU WHERE ma_ho = 1")[0][0], "Nguyễn Văn An")

    def test_members_require_session_csrf_and_linked_apartment(self):
        self.assertEqual(self.request("GET", "/api/resident/members")[0], 401)
        self.assertEqual(self.request("POST", "/api/resident/members", self.member_body())[0], 401)
        self.login()
        self.assertEqual(self.request("POST", "/api/resident/members", self.member_body())[0], 403)
        _, login, _ = self.login("unlinked")
        self.assertEqual(self.request("GET", "/api/resident/members")[0], 403)
        self.assertEqual(self.request("POST", "/api/resident/members", self.member_body(),
                                      headers={"X-CSRF-Token": login["data"]["csrf_token"]})[0], 403)

    def test_member_table_upgrade_preserves_existing_data(self):
        self.execute("UPDATE HO_KHAU SET so_dien_thoai = '0900000000' WHERE ma_ho = 1")
        self.execute("DROP TABLE NHAN_KHAU")
        initialize(self.database, demo=True)
        initialize(self.database, demo=True)
        self.assertEqual(self.execute("SELECT COUNT(*) FROM NHAN_KHAU")[0][0], 2)
        self.assertEqual(self.execute("SELECT so_dien_thoai FROM HO_KHAU WHERE ma_ho = 1")[0][0], "0900000000")
        self.assertEqual(self.execute("SELECT COUNT(*) FROM NGUOI_DUNG")[0][0], 5)
        owner = self.execute("SELECT * FROM NHAN_KHAU WHERE ma_ho = 1")[0]
        self.assertEqual(owner["ho_ten"], "Nguyễn Văn An")
        self.assertIsNone(owner["ngay_sinh"])
        self.assertIsNone(owner["gioi_tinh"])

    def test_database_without_demo_contains_no_seed_accounts(self):
        path = Path(self.directory.name) / "empty.db"
        initialize(path)
        conn = connect(path)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM NGUOI_DUNG").fetchone()[0], 0)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
