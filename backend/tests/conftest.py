import os
import tempfile

# Keep test runs out of the real audit log (backend/data/audit/).
os.environ.setdefault("AQUASCOPE_AUDIT_DIR", tempfile.mkdtemp(prefix="aquascope-audit-"))
