# -*- coding: utf-8 -*-
"""Điểm khởi động module cư dân: py server.py --demo."""

import argparse
from pathlib import Path

from backend.database import initialize
from backend.http import ResidentServer

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="Cổng cư dân Blue Moon — Python + SQLite")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--database", type=Path, default=ROOT / "data" / "resident.db")
    parser.add_argument("--demo", action="store_true", help="Bổ sung tài khoản và khoản thu minh họa khi chưa có dữ liệu tương ứng")
    args = parser.parse_args()
    initialize(args.database, demo=args.demo)
    with ResidentServer(("127.0.0.1", args.port), args.database, ROOT / "frontend") as server:
        print(f"Blue Moon Resident: http://127.0.0.1:{server.server_port}", flush=True)
        print("Press Ctrl+C to stop. Original demo database is not used.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Server stopped.")


if __name__ == "__main__":
    main()
