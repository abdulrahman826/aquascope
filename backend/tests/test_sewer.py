import base64
import io
import subprocess
import sys

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from aquascope import api
from aquascope.sewer.router import router


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AQUASCOPE_AUDIT_DIR", str(tmp_path))
    app = FastAPI()
    app.exception_handlers.update(api.app.exception_handlers)   # same structured errors as the real app
    app.include_router(router)
    return TestClient(app)


def _png(arr) -> str:
    buf = io.BytesIO()
    Image.fromarray(np.asarray(arr, dtype=np.uint8)).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def test_routes_absent_when_flag_off():
    assert TestClient(api.app).get("/api/sewer/health").status_code == 404


def test_sewer_imports_nothing_from_drinking_water_engine():
    import os
    from pathlib import Path
    code = ("import sys, aquascope.sewer.router, aquascope.sewer.quality, aquascope.sewer.aggregate;"
            "bad=[m for m in sys.modules if m.startswith(('aquascope.diagnosis','aquascope.investigation',"
            "'aquascope.remediation','aquascope.simulation','aquascope.physics','aquascope.models','aquascope.api'))];"
            "print(bad); sys.exit(1 if bad else 0)")
    # Pass the backend directory on PYTHONPATH so the subprocess finds aquascope
    # (needed when running outside a venv, e.g. on macOS without an installed package)
    backend_dir = str(Path(__file__).resolve().parents[1])
    env = {**os.environ, "PYTHONPATH": backend_dir + os.pathsep + os.environ.get("PYTHONPATH", "")}
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr


def test_health_and_classifier_unavailable(client):
    h = client.get("/api/sewer/health").json()
    assert h["mode"] == "MANUAL-ONLY" and h["classifier"] == "MODEL_UNAVAILABLE"
    assert client.post("/api/sewer/classify").json()["status"] == "MODEL_UNAVAILABLE"


def test_quality_gate(client):
    rng = np.random.default_rng(0)
    good = rng.integers(40, 220, (200, 200))
    q = lambda img: client.post("/api/sewer/quality", json={"image_base64": img})
    assert q(_png(good)).json()["status"] == "OK"
    dark = q(_png(np.full((200, 200), 5))).json()
    assert dark["status"] == "ABSTAIN_QUALITY" and "too dark" in dark["reasons"]
    assert "image too small (20x20 px)" in q(_png(good[:20, :20])).json()["reasons"]
    blurred = np.tile(np.linspace(60, 180, 200), (200, 1))
    assert "blurred" in q(_png(blurred)).json()["reasons"]
    assert q("not base64!").status_code == 422
    assert q(base64.b64encode(b"hello").decode()).json()["error"]["code"] == "invalid_request"


def _add(client, **kw):
    body = {"inspection_id": "INS-1", "asset_id": "SW-7", "observation": "seen"} | kw
    return client.post("/api/sewer/findings", json=body)


def test_consecutive_frames_merge_into_one_observation(client):
    for m in (10.0, 10.4, 10.8):
        assert _add(client, chainage_m=m, defect_code="crack").status_code == 200
    _add(client, chainage_m=30.0, defect_code="deposits")
    _add(client, chainage_m=31.0, defect_code="crack", image_quality="abstain_quality")
    r = client.get("/api/sewer/inspections/INS-1").json()
    assert r["status"] == "DEFECT_CLASSES_PRESENT" and r["defect_classes"] == ["crack", "deposits"]
    assert [o["n_findings"] for o in r["observations"]] == [3, 1]
    assert r["observations"][0]["start_m"] == 10.0 and r["observations"][0]["end_m"] == 10.8
    assert r["n_findings"] == 5 and r["n_quality_abstained"] == 1
    assert "Visible sewer defect." in r["labels"] and "Human review required." in r["labels"]
    assert "leak" not in str([r["reason"], r["labels"], r["observations"], r["defect_classes"]]).lower()


@pytest.mark.parametrize("codes,status", [(["none", "none"], "NO_DEFECT_FOUND"), (["none", "uncertain"], "AMBIGUOUS"),
                                          (["none", None], "AMBIGUOUS")])
def test_inspection_status(client, codes, status):
    for i, c in enumerate(codes):
        _add(client, inspection_id="INS-2", chainage_m=5.0 * i, defect_code=c)
    assert client.get("/api/sewer/inspections/INS-2").json()["status"] == status


def test_all_quality_abstained(client):
    _add(client, inspection_id="INS-3", defect_code="crack", image_quality="abstain_quality")
    assert client.get("/api/sewer/inspections/INS-3").json()["status"] == "ABSTAIN_QUALITY"


def test_invalid_input_and_unknown_inspection(client):
    assert _add(client, defect_code="leak").status_code == 422
    assert _add(client, chainage_m=-1).status_code == 422
    assert client.get("/api/sewer/inspections/nope").status_code == 404


def test_operator_is_pseudonymised(client, tmp_path):
    r = _add(client, inspection_id="INS-4", defect_code="none", operator_id="inspector-bob").json()
    assert r["evidence"]["operator_ref"] and "inspector-bob" not in (tmp_path / "evidence.jsonl").read_text()
