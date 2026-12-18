"""Print a password hash for the "password_hash" field of a user in users.json.

Usage (from access-control-be/):
    python scripts/hash_password.py            # asks for the password without echoing it
    python scripts/hash_password.py --stdin    # reads one line from standard input

A user with a password_hash can only sign in with POST /auth/login (user_id + password);
demo login is refused for that user.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.passwords import hash_password  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stdin", action="store_true", help="read the password from standard input")
    args = parser.parse_args(argv)
    if args.stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("Mật khẩu: ")
        if password != getpass.getpass("Nhập lại: "):
            print("Hai lần nhập không khớp.", file=sys.stderr)
            return 1
    if len(password) < 12:
        print("Mật khẩu cần ít nhất 12 ký tự.", file=sys.stderr)
        return 1
    print(hash_password(password))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
