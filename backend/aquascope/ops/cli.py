"""Operator CLI: create users and print nothing sensitive.   python -m aquascope.ops.cli create-user NAME ROLE   (password from env AQUASCOPE_NEW_PASSWORD or a prompt)"""
import argparse
import getpass
import os
import sys

from . import security as S


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="aquascope.ops.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-user"); c.add_argument("username"); c.add_argument("role", choices=S.ROLES)
    a = p.parse_args(argv)
    pw = os.environ.get("AQUASCOPE_NEW_PASSWORD") or getpass.getpass("Password (min %d chars): " % S.MIN_PASSWORD)
    try:
        u = S.create_user(a.username, pw, a.role)
    except ValueError as e:
        print("error:", e, file=sys.stderr); return 2
    S.audit("cli", None, "user.create", a.username, "ok")
    print(f"created {u['role']} {u['username']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
