"""Giao dịch VietQR bất biến; xác nhận mô phỏng, không xác minh ngân hàng thật."""

import json
import re
import secrets
from datetime import datetime, timedelta, timezone

from .auth import APIError
from .database import connect
from .resident import linked_apartment

DEMO_BANK = {"bin": "970422", "name": "MB Bank (mẫu)",
             "account_number": "0000000000", "account_name": "TAI KHOAN MO PHONG"}
SQLITE_MAX_INTEGER = 9_223_372_036_854_775_807


def household_bill(conn, household_id, bill_id):
    bill = conn.execute("""
        SELECT c.*, k.ten_khoan_thu, d.ten_dot, d.thang_nam
        FROM CHI_TIET_THU c JOIN KHOAN_THU k ON k.ma_kt = c.ma_kt
        JOIN DOT_THU d ON d.ma_dot = c.ma_dot
        WHERE c.ma_ct = ? AND c.ma_ho = ?
    """, (bill_id, household_id)).fetchone()
    if not bill:
        raise APIError(404, "Không tìm thấy khoản thu của căn hộ.", "BILL_NOT_FOUND")
    return bill


def canonical_allocations(items):
    """So sánh toàn bộ tập phân bổ, không phụ thuộc thứ tự, không gộp dòng trùng."""
    if not isinstance(items, list) or not 1 <= len(items) <= 100:
        raise APIError(400, "Danh sách phân bổ thanh toán không hợp lệ.", "INVALID_PAYMENT")
    bill_ids = set()
    for item in items:
        if (not isinstance(item, dict) or set(item) != {"ma_ct", "so_tien"}
                or type(item["ma_ct"]) is not int or not 0 < item["ma_ct"] <= SQLITE_MAX_INTEGER
                or type(item["so_tien"]) is not int or not 0 < item["so_tien"] <= SQLITE_MAX_INTEGER):
            raise APIError(400, "Khoản thu hoặc số tiền phân bổ không hợp lệ.", "INVALID_PAYMENT")
        if item["ma_ct"] in bill_ids:
            raise APIError(400, "Một khoản thu chỉ được xuất hiện một lần trong giao dịch.", "INVALID_PAYMENT")
        bill_ids.add(item["ma_ct"])
    return json.dumps(sorted(items, key=lambda item: item["ma_ct"]), sort_keys=True, separators=(",", ":"))


def payment_preview(database_path, user_id, body):
    requested = None
    if set(body) == {"phan_bo"}:
        requested = json.loads(canonical_allocations(body["phan_bo"]))
        bill_ids = [item["ma_ct"] for item in requested]
    else:
        bill_ids = [body["ma_ct"]] if set(body) == {"ma_ct"} else body.get("ma_cts")
        if (set(body) not in ({"ma_ct"}, {"ma_cts"}) or not isinstance(bill_ids, list)
                or not 1 <= len(bill_ids) <= 100
                or any(type(value) is not int or not 0 < value <= SQLITE_MAX_INTEGER for value in bill_ids)
                or len(set(bill_ids)) != len(bill_ids)):
            raise APIError(400, "Chọn từ 1 đến 100 khoản thu khác nhau.", "INVALID_BILL")
    conn = connect(database_path)
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            apartment = linked_apartment(conn, user_id)
            amounts = {item["ma_ct"]: item["so_tien"] for item in requested or []}
            allocations, items = [], []
            for bill_id in sorted(bill_ids):
                bill = household_bill(conn, apartment["ma_ho"], bill_id)
                debt = bill["so_tien_phai_nop"] - bill["so_tien_da_nop"]
                if debt <= 0:
                    raise APIError(409, "Có khoản đã nộp đủ. Vui lòng tải lại công nợ.", "ALREADY_PAID")
                amount = amounts.get(bill_id, debt)
                if amount > debt:
                    raise APIError(409, "Số tiền nộp vượt số còn nợ hiện tại. Vui lòng tải lại công nợ.", "DEBT_CHANGED")
                allocations.append({"ma_ct": bill_id, "so_tien": amount})
                items.append({"ma_ct": bill_id, "ten_khoan_thu": bill["ten_khoan_thu"],
                              "ten_dot": bill["ten_dot"], "thang_nam": bill["thang_nam"],
                              "con_no": debt, "so_tien": amount})
            now = datetime.now(timezone(timedelta(hours=7)))
            transaction_id = f"GD-{now:%Y%m%d}-{secrets.token_hex(8).upper()}"
            conn.execute("""
                INSERT INTO GIAO_DICH_THANH_TOAN (ma_giao_dich, ma_ho, ma_tk_nop, phan_bo, ngay_tao)
                VALUES (?, ?, ?, ?, ?)
            """, (transaction_id, apartment["ma_ho"], user_id, canonical_allocations(allocations), now.isoformat(timespec="seconds")))
            return {"items": items, "so_can_ho": apartment["so_can_ho"],
                    "so_tien": sum(item["so_tien"] for item in allocations),
                    "noi_dung": f"BMFM DEMO {apartment['so_can_ho']} {transaction_id}",
                    "ma_giao_dich": transaction_id, "phan_bo": allocations, "bank": DEMO_BANK}
    finally:
        conn.close()


def confirm_payment(database_path, user, body):
    if (set(body) != {"ma_giao_dich", "phan_bo"} or not isinstance(body["ma_giao_dich"], str)
            or not re.fullmatch(r"GD-[0-9]{8}-[A-F0-9]{16}", body["ma_giao_dich"])):
        raise APIError(400, "Thông tin xác nhận thanh toán không hợp lệ. Vui lòng tải lại số tiền.", "INVALID_PAYMENT")
    allocation_json = canonical_allocations(body["phan_bo"])
    conn = connect(database_path)
    try:
        with conn:
            # Khóa ghi để kiểm tra, ghi mọi phiếu và gạch nợ trong cùng transaction.
            conn.execute("BEGIN IMMEDIATE")
            apartment = linked_apartment(conn, user["ma_tk"])
            transaction = conn.execute("""
                SELECT * FROM GIAO_DICH_THANH_TOAN
                WHERE ma_giao_dich = ? AND ma_ho = ? AND ma_tk_nop = ?
            """, (body["ma_giao_dich"], apartment["ma_ho"], user["ma_tk"])).fetchone()
            if not transaction:
                raise APIError(404, "Không tìm thấy giao dịch của tài khoản và căn hộ này. Vui lòng tải lại số tiền.", "TRANSACTION_NOT_FOUND")
            if transaction["phan_bo"] != allocation_json:
                raise APIError(409, "Mã giao dịch đã gắn cố định với khoản thu và số tiền ban đầu. Vui lòng tạo giao dịch mới.", "ERR_TX_IMMUTABLE")
            previous = [dict(row) for row in conn.execute("""
                SELECT * FROM PHIEU_THU WHERE ma_giao_dich = ? ORDER BY ma_ct
            """, (transaction["ma_giao_dich"],)).fetchall()]
            if previous:
                # Kiểm tra toàn bộ tập, không coi một dòng trùng là cả giao dịch đã xong.
                recorded = canonical_allocations([{"ma_ct": row["ma_ct"], "so_tien": row["so_tien"]} for row in previous])
                if recorded != transaction["phan_bo"]:
                    raise RuntimeError("Phiếu thu không khớp tập phân bổ giao dịch")
                return {"ma_giao_dich": transaction["ma_giao_dich"], "receipts": previous, "already_processed": True}

            allocations = json.loads(transaction["phan_bo"])
            for item in allocations:
                bill = household_bill(conn, apartment["ma_ho"], item["ma_ct"])
                debt = bill["so_tien_phai_nop"] - bill["so_tien_da_nop"]
                if debt <= 0:
                    raise APIError(409, "Khoản này đã nộp đủ. Vui lòng làm mới công nợ.", "ALREADY_PAID")
                if item["so_tien"] > debt:
                    raise APIError(409, "Số nợ đã giảm. Vui lòng tải lại số tiền trước khi xác nhận.", "DEBT_CHANGED")
            now = datetime.now(timezone(timedelta(hours=7)))
            for item in allocations:
                changed = conn.execute("""
                    UPDATE CHI_TIET_THU SET so_tien_da_nop = so_tien_da_nop + ?
                    WHERE ma_ct = ? AND ma_ho = ? AND so_tien_da_nop + ? <= so_tien_phai_nop
                """, (item["so_tien"], item["ma_ct"], apartment["ma_ho"], item["so_tien"]))
                if changed.rowcount != 1:
                    raise APIError(409, "Công nợ đã thay đổi. Vui lòng tải lại số tiền.", "DEBT_CHANGED")
                conn.execute("""
                    INSERT INTO PHIEU_THU
                        (ma_phieu, ma_giao_dich, ma_ct, ma_tk_nop, so_tien, ngay_nop,
                         nguoi_nop, phuong_thuc, ma_tk_thu, ghi_chu)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'CHUYEN_KHOAN', NULL, ?)
                """, (f"PT-ONLINE-{now:%Y%m%d}-{secrets.token_hex(8).upper()}", transaction["ma_giao_dich"],
                      item["ma_ct"], user["ma_tk"], item["so_tien"], now.isoformat(timespec="seconds"),
                      user["ho_ten"], "MÔ PHỎNG — xác nhận VietQR demo, chưa xác minh chuyển tiền thật."))
            receipts = [dict(row) for row in conn.execute("""
                SELECT * FROM PHIEU_THU WHERE ma_giao_dich = ? ORDER BY ma_ct
            """, (transaction["ma_giao_dich"],)).fetchall()]
            return {"ma_giao_dich": transaction["ma_giao_dich"], "receipts": receipts, "already_processed": False}
    finally:
        conn.close()
