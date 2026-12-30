from datetime import date

from app.ai.extraction import ExtractionError, get_extractor
from app.main import app


def note(ref="AC-1003", number="DN-500", weight="1800", signature="Yes"):
    return (f"Delivery Note: {number}\nJob Reference: {ref}\nCustomer: Medway Foods Ltd\n"
            f"Delivery Address: 14 High Street, Maidstone\nDelivery Date: {date.today()}\n"
            f"Weight (kg): {weight}\nReceived By: J. Smith\nSignature: {signature}\n").encode()


def upload(client, headers, content, name="note.txt"):
    return client.post("/documents", headers=headers, files={"file": (name, content, "text/plain")})


def test_upload_needs_human_then_approve_completes_job(client, login, data):
    h = login()
    doc = upload(client, h, note()).json()
    assert doc["status"] == "NEEDS_REVIEW" and doc["issues"] == [], doc
    assert client.get(f"/jobs/{data['acme']['jobs'][2].id}", headers=h).json()["status"] == "IN_TRANSIT"
    r = client.post(f"/documents/{doc['id']}/approve", headers=h,
                    json={"data": doc["extracted"], "complete_job": True})
    assert r.status_code == 200, r.text
    assert client.get(f"/jobs/{data['acme']['jobs'][2].id}", headers=h).json()["status"] == "COMPLETED"
    assert client.post(f"/documents/{doc['id']}/approve", headers=h,
                       json={"data": doc["extracted"]}).status_code == 409


def test_errors_block_and_reviewer_can_correct(client, login):
    h = login()
    doc = upload(client, h, note(ref="AC-9999")).json()
    url = f"/documents/{doc['id']}/approve"
    assert client.post(url, headers=h, json={"data": doc["extracted"]}).status_code == 422
    fixed = doc["extracted"] | {"job_reference": "AC-1003"}
    ok = client.post(url, headers=h, json={"data": fixed}).json()
    assert ok["extracted"]["job_reference"] == "AC-9999"  # original kept for audit
    assert ok["final"]["job_reference"] == "AC-1003"


def test_warnings_must_be_accepted(client, login):
    h = login()
    doc = upload(client, h, note(signature="No")).json()
    url = f"/documents/{doc['id']}/approve"
    assert client.post(url, headers=h, json={"data": doc["extracted"]}).status_code == 409
    assert client.post(url, headers=h, json={"data": doc["extracted"], "accept_warnings": True}).status_code == 200


def test_duplicates_types_and_isolation(client, login):
    h, bolt = login(), login("bolt")
    first = upload(client, h, note()).json()
    assert upload(client, h, note()).status_code == 409
    assert upload(client, h, b"\x00\x01binary").status_code == 415
    client.post(f"/documents/{first['id']}/approve", headers=h, json={"data": first["extracted"]})
    second = upload(client, h, note(weight="1810")).json()
    assert any(i["field"] == "delivery_note_number" for i in second["issues"])
    assert client.get("/documents", headers=bolt).json() == []
    assert client.post(f"/documents/{second['id']}/reject", headers=bolt, json={"note": "x"}).status_code == 404
    # another company's job reference looks like it does not exist
    foreign = upload(client, bolt, note()).json()
    assert any(i["message"] == "No job with this reference" for i in foreign["issues"])


def test_llm_failure_is_recorded_for_manual_handling(client, login):
    class Broken:
        name = "broken"

        def extract(self, content, content_type):
            raise ExtractionError("LLM call failed: Timeout")

    app.dependency_overrides[get_extractor] = Broken
    try:
        doc = upload(client, login(), note()).json()
    finally:
        app.dependency_overrides.clear()
    assert doc["status"] == "FAILED" and doc["extracted"] is None
