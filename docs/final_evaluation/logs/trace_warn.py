import warnings, traceback, sys, pytest
orig = warnings.warn
seen = []
def w(msg, *a, **k):
    if "sklearn.utils.parallel.delayed" in str(msg) and not seen:
        seen.append(1); sys.__stderr__.write("".join(traceback.format_stack(limit=14))[-2800:])
    return orig(msg, *a, **k)
warnings.warn = w
sys.exit(pytest.main(["tests/test_remediation_rank.py", "-q", "-x", "-p", "no:cacheprovider", "--cov=aquascope", "--cov-report="]))
