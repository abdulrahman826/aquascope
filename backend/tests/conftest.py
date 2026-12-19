import os
import tempfile

# Keep test runs out of the real audit log (backend/data/audit/).
os.environ.setdefault("AQUASCOPE_AUDIT_DIR", tempfile.mkdtemp(prefix="aquascope-audit-"))

# The pre-existing suite exercises the API without credentials: it runs with authentication switched off. Auth/RBAC/ops tests turn it on
# explicitly (tests/test_ops_*.py, fixture `ops_env`). Production default is ON.
os.environ.setdefault("AQUASCOPE_AUTH", "off")
os.environ.setdefault("AQUASCOPE_DB", os.path.join(tempfile.mkdtemp(prefix="aquascope-ops-"), "ops.db"))
