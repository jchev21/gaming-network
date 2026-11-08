"""Unit checks for Batch 6 stores.

Run from the repo root:
  python discord-bot/test_batch6.py
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

os.environ["CODE_CLIPBOARD_ENABLED"] = "true"
os.environ["CODE_CLIPBOARD_KEY"] = "test-key-at-least-thirty-two-characters"
os.environ["AGENT_ORCH_ENABLED"] = "true"
os.environ["CHANGE_BRIDGE_OWNER_API_TOKEN"] = "owner-secret"

from code_clipboard import CodeClipboard, seal_code, open_code
from feedback_store import FeedbackStore
from agent_jobs import AgentJobStore, sign_event
from owner_ops import owner_authorized

assert open_code(seal_code("ABC-123")) == "ABC-123"

root = Path(tempfile.mkdtemp())
clip = CodeClipboard(root / "codes.json", now=lambda: 1_000.0)
item = clip.enqueue(label="friday", code="DROP-9", audience="42", created_by="1")
try:
    clip.claim(item.id, "7")
    raise SystemExit("wrong audience should fail")
except PermissionError:
    pass
assert clip.claim(item.id, "42") == "DROP-9"
try:
    clip.claim(item.id, "42")
    raise SystemExit("second claim should fail")
except ValueError:
    pass

fb = FeedbackStore(root / "fb.json", now=lambda: 2_000.0)
row = fb.submit(
    category="bug",
    body="Join button does nothing on mobile.",
    source="discord",
    user_id="42",
)
assert row["status"] == "open"
fb.set_status(row["id"], "triaged", note="repro on android")
assert fb.counts()["triaged"] == 1

jobs = AgentJobStore(root / "jobs.json", now=lambda: 3_000.0)
a = jobs.submit(
    scope="feedback.triage",
    agent="grok",
    payload={"id": row["id"]},
    idempotency_key="fb-42-1",
)
b = jobs.submit(
    scope="feedback.triage",
    agent="grok",
    payload={"id": row["id"]},
    idempotency_key="fb-42-1",
)
assert a["id"] == b["id"]
claimed = jobs.claim(worker="worker-1", scopes=["feedback.triage"])
assert claimed and claimed["id"] == a["id"]
done = jobs.finish(claimed["id"], claimed["lease_token"], ok=True, summary="triaged")
assert done["status"] == "done"

assert owner_authorized("Bearer owner-secret")
assert not owner_authorized("Bearer nope")
assert len(sign_event("s", {"a": 1})) == 64
print("batch6 tests ok")
