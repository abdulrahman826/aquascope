"""AquaScope Canonical JSON Profile (based on RFC 8785, stricter) + package path rules. Standard library only.

The reference producer-side implementation of AquaScope Package Contract 2.0 §3 (docs/integration/AQUASCOPE_CONTRACT_2.0.md).
Byte-for-byte identical algorithm to AquaScope 3D's consumer (src/contract/canonical.ts); the joint test
(tests/test_contract_canonical.py + AquaScope 3D tests/unit/canonical.test.ts corpus) keeps them aligned.
"""
from __future__ import annotations

import hashlib
import json
import math
import re

MAX_SAFE = 2**53 - 1
KEY = re.compile(r"^[\x20-\x7e]+$")
NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}\.json$")
RESERVED = {"manifest.core.json", "manifest.json", "link.json"}
WINDOWS_DEVICES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
MAX_FILE_BYTES = 20 * 1024 * 1024


class Rejected(ValueError):
    pass


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _num(x) -> str:
    if isinstance(x, bool):
        raise Rejected("bool is not a number")
    if not (isinstance(x, int) or math.isfinite(x)):
        raise Rejected("NaN/Infinity not allowed")
    if abs(x) > MAX_SAFE:
        raise Rejected("magnitude above 2^53-1")
    if isinstance(x, int):
        return str(x)
    if x == 0:
        return "0"
    if x.is_integer():
        return str(int(x))
    m, _, e = repr(abs(x)).partition("e")            # shortest round-trip digits (same digits as ECMAScript)
    ip, _, fp = m.partition(".")
    digits = (ip + fp).lstrip("0")
    lead = len(ip.lstrip("0")) if ip.strip("0") else -(len(fp) - len(fp.lstrip("0")))
    n = lead + (int(e) if e else 0)                   # value = 0.d1d2... x 10^n
    digits = digits.rstrip("0")
    k = len(digits)
    if k <= n <= 21:
        s = digits + "0" * (n - k)
    elif 0 < n <= 21:
        s = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        s = "0." + "0" * (-n) + digits
    else:
        ex = n - 1
        s = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + ("+" if ex > 0 else "-") + str(abs(ex))
    return ("-" if x < 0 else "") + s


def _str(s: str) -> str:
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in s):
        raise Rejected("lone surrogate")
    return json.dumps(s, ensure_ascii=False)


def encode(o) -> bytes:
    def enc(v):
        if v is None:
            return "null"
        if v is True:
            return "true"
        if v is False:
            return "false"
        if isinstance(v, (int, float)):
            return _num(v)
        if isinstance(v, str):
            return _str(v)
        if isinstance(v, (list, tuple)):
            return "[" + ",".join(enc(x) for x in v) + "]"
        if isinstance(v, dict):
            for k in v:
                if not isinstance(k, str) or not KEY.match(k):
                    raise Rejected(f"bad key {k!r}")
            return "{" + ",".join(_str(k) + ":" + enc(v[k]) for k in sorted(v)) + "}"
        raise Rejected(f"unsupported type {type(v).__name__}")
    return enc(o).encode("utf-8")


def parse(b: bytes):
    """Parse bytes that must already be canonical. Rejects BOM, duplicate keys and any non-canonical form."""
    if b.startswith(b"\xef\xbb\xbf"):
        raise Rejected("BOM")

    def no_dupes(pairs):
        keys = [k for k, _ in pairs]
        if len(keys) != len(set(keys)):
            raise Rejected("duplicate key")
        return dict(pairs)

    def bad_constant(c):
        raise Rejected(f"{c} not allowed")

    try:
        o = json.loads(b.decode("utf-8"), object_pairs_hook=no_dupes, parse_constant=bad_constant)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise Rejected(f"invalid JSON: {e}") from None
    if encode(o) != b:
        raise Rejected("not canonical")
    return o


def check_section_names(entries) -> set[str]:
    seen = set()
    for e in entries:
        f = e["file"]
        if not isinstance(f, str) or not NAME.match(f) or f.split(".")[0] in WINDOWS_DEVICES:
            raise Rejected(f"illegal path {f!r}")
        if f in RESERVED:
            raise Rejected(f"reserved name {f!r}")
        if f in seen:
            raise Rejected(f"duplicate manifest entry {f!r}")
        seen.add(f)
    return seen


def check_file_set(entries, supplied: list[str], role: str) -> None:
    listed = check_section_names(entries)
    allowed = listed | {"manifest.core.json", "manifest.json"} | ({"link.json"} if role == "reveal" else set())
    if len(supplied) != len(set(supplied)):
        raise Rejected("duplicate supplied file")
    extra, missing = set(supplied) - allowed, allowed - set(supplied)
    if extra:
        raise Rejected(f"unexpected files {sorted(extra)}")
    if missing:
        raise Rejected(f"missing files {sorted(missing)}")
