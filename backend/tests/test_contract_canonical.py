"""Producer/consumer agreement on the AquaScope Canonical JSON Profile.

AquaScope 3D's tests/fixtures/canonical-corpus.json (45k numbers incl. boundaries and rejections, 3,000 documents,
malformed inputs) is the cross-language corpus the 3D TypeScript parser is tested against. Main's producer must encode
and refuse exactly the same. Runs when the AquaScope 3D checkout is next to this one (or AQUASCOPE_3D_DIR points to it).
"""
import json
import os
from pathlib import Path

import pytest

from aquascope.contract.canonical import Rejected, encode, parse

D3 = Path(os.environ.get("AQUASCOPE_3D_DIR") or Path(__file__).resolve().parents[3] / "Aquascope-3D")
CORPUS = D3 / "tests" / "fixtures" / "canonical-corpus.json"
pytestmark = pytest.mark.skipif(not CORPUS.exists(), reason=f"AquaScope 3D corpus not found at {CORPUS}")


@pytest.fixture(scope="module")
def corpus():
    return json.loads(CORPUS.read_text(encoding="utf-8"))


def test_numbers_encode_like_the_consumer(corpus):
    rejected = 0
    for n, exp in zip(corpus["numbers"], corpus["expected"]):
        if exp is None:
            with pytest.raises(Rejected):
                encode(n)
            rejected += 1
        else:
            assert encode(n) == exp.encode(), n
    assert rejected > 1000 and len(corpus["numbers"]) > 40000


def test_documents_round_trip_byte_for_byte(corpus):
    for h in corpus["docs"]:
        b = bytes.fromhex(h)
        assert encode(parse(b)) == b


def test_malformed_inputs_are_refused(corpus):
    for name, h in corpus["reject"].items():
        with pytest.raises(Rejected):
            parse(bytes.fromhex(h))
