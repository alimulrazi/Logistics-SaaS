def new_job(data, **overrides):
    return {
        "customer_id": str(data["acme"]["customers"][0].id), "reference": "AC-2000",
        "pickup_address": "Gillingham", "delivery_address": "Dover",
        "weight_kg": 1000, "scheduled_date": "2027-01-15", **overrides,
    }


def test_create_get_and_search(client, login, data):
    h = login()
    created = client.post("/jobs", json=new_job(data), headers=h)
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "PENDING"
    assert client.get(f"/jobs/{created.json()['id']}", headers=h).json()["reference"] == "AC-2000"
    pending = client.get("/jobs", params={"status": "PENDING"}, headers=h).json()
    assert pending["total"] == 3
    assert {j["status"] for j in pending["items"]} == {"PENDING"}
    assert client.get("/jobs", params={"q": "dover"}, headers=h).json()["total"] == 1
    assert client.get("/jobs", params={"q": "%"}, headers=h).json()["total"] == 0


def test_validation_and_duplicates(client, login, data):
    h = login()
    assert client.post("/jobs", json=new_job(data, weight_kg=-1), headers=h).status_code == 422
    assert client.post("/jobs", json=new_job(data, tenant_id="x"), headers=h).status_code == 422
    assert client.post("/jobs", json=new_job(data, reference="AC-1001"), headers=h).status_code == 409


def test_assign_then_complete_frees_driver(client, login, data):
    h, acme = login(), data["acme"]
    job, driver, vehicle = acme["jobs"][0].id, str(acme["drivers"][2].id), str(acme["vehicles"][2].id)
    r = client.post(f"/jobs/{job}/assign", json={"driver_id": driver, "vehicle_id": vehicle}, headers=h)
    assert r.json()["status"] == "ASSIGNED", r.text
    # same driver cannot take a second job
    again = client.post(f"/jobs/{acme['jobs'][1].id}/assign",
                        json={"driver_id": driver, "vehicle_id": vehicle}, headers=h)
    assert again.status_code == 409
    for status in ("IN_TRANSIT", "COMPLETED"):
        assert client.patch(f"/jobs/{job}/status", json={"status": status}, headers=h).status_code == 200
    drivers = {d["id"]: d["status"] for d in client.get("/drivers", headers=h).json()}
    assert drivers[driver] == "AVAILABLE"


def test_illegal_transitions(client, login, data):
    h, job = login(), data["acme"]["jobs"][0].id
    for status in ("COMPLETED", "ASSIGNED"):
        assert client.patch(f"/jobs/{job}/status", json={"status": status}, headers=h).status_code == 409


def test_vehicle_capacity(client, login, data):
    h, acme = login(), data["acme"]
    job = client.post("/jobs", json=new_job(data, weight_kg=5000), headers=h).json()["id"]
    r = client.post(f"/jobs/{job}/assign", headers=h, json={
        "driver_id": str(acme["drivers"][2].id), "vehicle_id": str(acme["vehicles"][0].id)})
    assert r.status_code == 409


def test_auth_and_roles(client, login, data):
    assert client.get("/jobs").status_code == 401
    assert client.get("/jobs", headers={"Authorization": "Bearer junk"}).status_code == 401
    bad = client.post("/auth/login", json={"tenant": "bolt", "email": "admin@acme.test", "password": "Password123!"})
    assert bad.status_code == 401
    viewer = login(role="viewer")
    assert client.get("/jobs", headers=viewer).status_code == 200
    assert client.post("/jobs", json=new_job(data), headers=viewer).status_code == 403


def test_dashboard(client, login):
    s = client.get("/dashboard/summary", headers=login()).json()
    assert (s["total_jobs"], s["pending_jobs"], s["completed_jobs"]) == (5, 2, 1)
    assert s["drivers_by_status"] == {"AVAILABLE": 1, "ON_JOB": 2, "OFF_DUTY": 1}
    assert len(client.get("/allocations", headers=login()).json()) == 3
