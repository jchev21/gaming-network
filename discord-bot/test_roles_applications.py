"""Minimal tests for Batch 2 ApplicationStore."""
import tempfile
import time
from pathlib import Path

from roles_applications import ApplicationRecord, ApplicationStore


def test_application_store_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "apps.json"
        store = ApplicationStore(path)
        rec = ApplicationRecord(
            id="affiliate-1",
            type="affiliate",
            applicant_id="123456789012345678",
            applicant_tag="Tester",
            status="pending",
            answers={"company_or_handle": "Acme", "offering": "Promo", "contact_email": ""},
            created_at=time.time(),
            updated_at=time.time(),
        )
        store.create(rec)
        loaded = store.get("affiliate-1")
        assert loaded is not None
        assert loaded.status == "pending"
        assert loaded.applicant_id == "123456789012345678"

        updated = store.update_status("affiliate-1", "approved", staff_id="999", note="ok")
        assert updated is not None
        assert updated.status == "approved"
        assert updated.reviewed_by == "999"

        listed = store.list_for_user("123456789012345678")
        assert len(listed) == 1
        assert listed[0].status == "approved"


def test_application_store_missing():
    with tempfile.TemporaryDirectory() as tmp:
        store = ApplicationStore(Path(tmp) / "empty.json")
        assert store.get("nope") is None
        assert store.list_for_user("1") == []


if __name__ == "__main__":
    test_application_store_roundtrip()
    test_application_store_missing()
    print("test_roles_applications: ok")
