import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.config import settings


def test_api_cannot_see_or_touch_another_tenant(client, login, data):
    bolt = login("bolt")
    acme, acme_job = data["acme"], data["acme"]["jobs"][0]
    assert client.get(f"/jobs/{acme_job.id}", headers=bolt).status_code == 404
    assert client.patch(f"/jobs/{acme_job.id}/status", json={"status": "CANCELLED"}, headers=bolt).status_code == 404
    assert all(j["reference"].startswith("BL-") for j in client.get("/jobs", headers=bolt).json()["items"])
    assert all(a["job_reference"].startswith("BL-") for a in client.get("/allocations", headers=bolt).json())
    # own job, someone else's driver and vehicle
    r = client.post(f"/jobs/{data['bolt']['jobs'][0].id}/assign", headers=bolt, json={
        "driver_id": str(acme["drivers"][2].id), "vehicle_id": str(acme["vehicles"][2].id)})
    assert r.status_code == 404


def test_row_level_security_protects_an_unfiltered_query(data):
    """Simulates a developer forgetting the WHERE clause."""
    engine = create_engine(settings.database_url)
    with engine.begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM jobs")).scalar() == 0  # no tenant set
        conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(data["bolt"]["tenant"].id)})
        refs = conn.execute(text("SELECT reference FROM jobs")).scalars().all()
        assert refs and all(r.startswith("BL-") for r in refs)
    with engine.connect() as conn:  # setting must not survive on the pooled connection
        assert conn.execute(text("SELECT count(*) FROM jobs")).scalar() == 0
    engine.dispose()


def test_database_rejects_cross_tenant_foreign_key(data):
    engine = create_engine(settings.owner_database_url)
    acme, bolt = data["acme"], data["bolt"]
    with pytest.raises(DBAPIError, match="foreign key"), engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(bolt["tenant"].id)})
        conn.execute(text(
            "INSERT INTO job_allocations (tenant_id, job_id, driver_id, vehicle_id, allocated_by) "
            "VALUES (:t, :j, :d, :v, :u)"),
            {"t": bolt["tenant"].id, "j": bolt["jobs"][0].id, "d": acme["drivers"][2].id,
             "v": bolt["vehicles"][2].id, "u": bolt["users"]["ADMIN"].id})
    engine.dispose()
