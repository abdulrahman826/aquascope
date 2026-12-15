"""Start AquaScope Main for local use:  python -m aquascope.serve [--port 8077]

Binds the loopback interface only. A non-loopback address is refused unless BOTH --allow-remote is given and
AQUASCOPE_LIVE_ALLOW_REMOTE=1 is set (there is no TLS and the live API is designed for one trusted machine).
"""
from __future__ import annotations

import argparse
import ipaddress
import os
import sys


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8077)
    ap.add_argument("--allow-remote", action="store_true", help="unsafe: also needs AQUASCOPE_LIVE_ALLOW_REMOTE=1")
    a = ap.parse_args(argv)
    try:
        loopback = a.host == "localhost" or ipaddress.ip_address(a.host).is_loopback
    except ValueError:
        loopback = False
    if not loopback and not (a.allow_remote and os.environ.get("AQUASCOPE_LIVE_ALLOW_REMOTE") == "1"):
        sys.exit(f"refusing to bind {a.host}: AquaScope Main serves the loopback interface only "
                 "(see AQUASCOPE_INTEGRATION_GUIDE.md, 'Security')")
    import uvicorn
    uvicorn.run("aquascope.api:app", host=a.host, port=a.port, log_level="info")


if __name__ == "__main__":
    main()
