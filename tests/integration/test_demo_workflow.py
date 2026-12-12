"""End-to-end backend workflow on PostgreSQL: dataset -> model -> recommendations -> live events
-> re-evaluation -> policy what-if -> simulated migration -> experiment -> exports -> reset.

Jobs are executed by a real `Worker` with the production handler registry (no mocks).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.jobs.handlers import HANDLERS
from app.main import create_app
from app.worker.runner import Worker
from tests.conftest import ADMIN_EMAIL, create_user, login

pytestmark = pytest.mark.integration


@pytest.fixture
def env(make_settings, test_database_url, session_factory, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    app = create_app(make_settings(database_url=test_database_url))
    worker = Worker(
        session_factory, handlers=HANDLERS, heartbeat_interval=1, poll_interval=0.01, lock_timeout_seconds=900
    )
    create_user(session_factory, ADMIN_EMAIL, "administrator")
    with TestClient(app) as client:
        login(client)
        yield client, worker, tmp_path


def drain(worker: Worker, limit: int = 50) -> int:
    n = 0
    while worker.run_once() and n < limit:
        n += 1
    return n


def job_ok(client, job_id):
    job = client.get(f"/api/v1/jobs/{job_id}").json()
    assert job["status"] == "succeeded", job
    return job


def find(client, role):
    items = client.get("/api/v1/objects", params={"page_size": 200}).json()["items"]
    return next(o for o in items if o["demo_role"] == role)


def test_full_demo_workflow(env):
    client, worker, _artifacts = env

    # 1. Generate the synthetic dataset (worker job), train, generate recommendations.
    r = client.post("/api/v1/datasets/demo", json={"seed": 11, "num_objects": 60, "days": 150})
    assert r.status_code == 202
    drain(worker)
    result = job_ok(client, r.json()["job_id"])["result"]
    assert result["objects"] == 60 and result["events"] > 0
    assert result["model"]["version"].startswith("fc-")
    assert client.post("/api/v1/datasets/demo", json={"seed": 11, "num_objects": 60, "days": 150}).status_code == 409

    ds = client.get("/api/v1/datasets").json()["items"][0]
    assert ds["provenance"] == "SYNTHETIC" and ds["manifest"]["random_seed"] == 11

    dash = client.get("/api/v1/dashboard/summary").json()
    assert dash["objects"] == 60 and dash["events"]["total"] == result["events"]
    assert dash["model"]["version"] == result["model"]["version"]
    assert "SIMULATED" in dash["labels"]["costs"]

    # 2. Explorer filters, details, history.
    assert client.get("/api/v1/objects", params={"storage_class": "GLACIER"}).json()["total"] >= 1
    assert client.get("/api/v1/objects", params={"q": "payment-gateway"}).json()["total"] == 1
    assert client.get("/api/v1/objects", params={"sort": "drop table"}).status_code == 422
    burst_obj = find(client, "burst_candidate")
    detail = client.get(f"/api/v1/objects/{burst_obj['id']}").json()
    assert detail["forecast"]["p30"] < 0.5
    hist = client.get(f"/api/v1/objects/{burst_obj['id']}/history", params={"days": 30}).json()
    assert len(hist["counts"]) == 30

    # 3. Recommendations: dormant log -> archival transition; protected record -> blocked.
    assert burst_obj["recommendation"]["outcome"] == "TRANSITION"
    protected = find(client, "protected_record")
    assert protected["recommendation"]["outcome"] == "BLOCKED"
    sla = find(client, "sla_limited_report")
    rec_sla = client.get(f"/api/v1/recommendations/{sla['recommendation']['id']}").json()
    assert rec_sla["proposed_class"] != "GLACIER" or rec_sla["outcome"] == "BLOCKED"
    rec = client.get(f"/api/v1/recommendations/{burst_obj['recommendation']['id']}").json()
    assert {"candidates", "rejected_alternatives", "forecast", "pricing", "policy"} <= set(rec["receipt"])

    # 4. Live burst -> ingestion -> re-evaluation job -> recommendation changes.
    b = client.post("/api/v1/simulator/burst", json={"object_id": burst_obj["id"], "count": 60}).json()
    assert b["inserted"] == 60 and b["reevaluation_triggered"]
    drain(worker)
    after = find(client, "burst_candidate")
    assert after["recommendation"]["outcome"] != "TRANSITION" or after["recommendation"]["proposed_class"] == "STANDARD"
    live = client.get("/api/v1/events", params={"object_id": burst_obj["id"]}).json()["items"]
    assert live and all(e["source"] == "live_simulator" for e in live)
    stats = client.get("/api/v1/events/stats").json()
    assert stats["by_source"]["live_simulator"] == 60
    assert client.post("/api/v1/simulator/burst", json={"object_id": burst_obj["id"], "count": 0}).status_code == 422

    # 4b. Guest demo: read-only access to demo data; what-if sandbox never persists.
    with TestClient(client.app) as guest:
        guest.headers["X-Requested-With"] = "ArchivalIQ"
        assert guest.post("/api/v1/auth/demo").json()["role"] == "viewer"
        assert guest.get("/api/v1/objects").json()["total"] == 60
        before_recs = client.get("/api/v1/recommendations", params={"page_size": 1}).json()["total"]
        before_events = client.get("/api/v1/events/stats").json()["by_source"]
        w = guest.post(f"/api/v1/objects/{burst_obj['id']}/what-if", json={"extra_accesses": 50})
        assert w.status_code == 200, w.text
        assert w.json()["before"]["p30"] <= w.json()["after"]["p30"]
        assert client.get("/api/v1/recommendations", params={"page_size": 1}).json()["total"] == before_recs
        assert client.get("/api/v1/events/stats").json()["by_source"] == before_events
        assert guest.post(f"/api/v1/objects/{burst_obj['id']}/what-if", json={"extra_accesses": 0}).status_code == 422
        assert guest.post("/api/v1/simulator/burst", json={"object_id": burst_obj["id"], "count": 5}).status_code == 403
        assert guest.post("/api/v1/models/train").status_code == 403
        assert guest.get("/api/v1/audit-logs").status_code == 403
        assert (
            guest.post(
                "/api/v1/auth/change-password", json={"current_password": "x", "new_password": "abcdefgh12"}
            ).status_code
            == 403
        )

    # 5. Policy what-if (nothing saved), then save -> new version.
    pols = {p["key"]: p for p in client.get("/api/v1/policies").json()["items"]}
    fin = pols["finance-records"]
    relaxed = {**fin["rules"], "max_retrieval_delay_hours": 12}
    prev = client.post(f"/api/v1/policies/{fin['id']}/preview", json={"rules": relaxed}).json()
    assert prev["objects"] > 0 and set(prev["before"]) == set(prev["after"])
    assert client.get("/api/v1/policies").json()["items"][1]["version"] == fin["version"]
    bad = client.put(f"/api/v1/policies/{fin['id']}", json={"rules": {**fin["rules"], "min_savings_usd": -5}})
    assert bad.status_code == 422
    saved = client.put(f"/api/v1/policies/{fin['id']}", json={"rules": relaxed}).json()
    assert saved["version"] == fin["version"] + 1
    drain(worker)

    # 6. Approve a pending transition -> simulated migration, audit, anti-thrashing follow-up.
    pending = client.get("/api/v1/recommendations", params={"status": "pending", "page_size": 5}).json()["items"]
    assert pending
    target = pending[0]
    ok = client.post(f"/api/v1/recommendations/{target['id']}/approve").json()
    assert ok["executed"] is True, ok
    obj = client.get(f"/api/v1/objects/{target['object_id']}").json()
    assert obj["object"]["storage_class"] == target["proposed_class"]
    assert obj["operations"][0]["simulated"] is True
    assert any(a["action"] == "migration.simulated" for a in obj["audit"])
    follow = obj["recommendations"][0]
    assert follow["outcome"] in ("KEEP", "DEFER")  # cooldown / residency prevents immediate re-migration
    assert client.post(f"/api/v1/recommendations/{target['id']}/approve").status_code == 409

    # 7. Cost simulator.
    cs = client.post(
        "/api/v1/cost/simulate",
        json={
            "size_bytes": 50 * 2**30,
            "expected_accesses_per_30_days": 0.1,
            "horizon_days": 90,
            "max_retrieval_delay_hours": 1,
        },
    ).json()
    assert {c["storage_class"] for c in cs["candidates"]} == {"STANDARD", "STANDARD_IA", "GLACIER"}
    assert cs["best_feasible_class"] != "GLACIER"
    assert cs["pricing"]["verified"] is False

    # 8. Research experiment -> persisted results and exported files.
    e = client.post("/api/v1/experiments", json={"name": "t", "seeds": [5], "num_objects": 50, "days": 150}).json()
    drain(worker)
    exp = client.get(f"/api/v1/experiments/{e['id']}").json()
    assert exp["status"] == "succeeded", exp
    summary = exp["results"]["summary"]
    assert {"B1", "B2", "B3", "B4", "B5", "A1", "A2", "A3"} <= set(summary)
    assert summary["B5"]["metrics"]["policy_violations"]["mean"] == 0
    for name in ("runs.csv", "summary.csv", "results.json", "total_cost_comparison.png", "ablation_results.png"):
        assert client.get(f"/api/v1/experiments/{e['id']}/files/{name}").status_code == 200, name
    assert client.get(f"/api/v1/experiments/{e['id']}/files/..%2F..%2Fsecret.png").status_code == 404

    # 9. Reset only removes demo data; audit history remains.
    assert client.post("/api/v1/datasets/reset-demo", json={"confirm": "no"}).status_code == 422
    assert client.post("/api/v1/datasets/reset-demo", json={"confirm": "RESET"}).json()["datasets_deleted"] == 1
    assert client.get("/api/v1/objects").json()["total"] == 0
    assert client.get("/api/v1/audit-logs").json()["total"] > 0


def test_csv_import_validation(env):
    client, _, _ = env
    good = (
        "object_key,size_bytes,storage_class,object_created_at,event_time\n"
        "docs/a.pdf,1000,STANDARD,2026-01-01T00:00:00+00:00,2026-06-01T10:00:00+00:00\n"
        "docs/a.pdf,1000,STANDARD,2026-01-01T00:00:00+00:00,2026-06-02T10:00:00+00:00\n"
    )
    r = client.post(
        "/api/v1/datasets/import",
        params={"name": "sample", "provenance": "SAMPLE"},
        content=good,
        headers={"Content-Type": "text/csv"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["objects"] == 1 and r.json()["events"] == 2
    assert [d["name"] for d in client.get("/api/v1/datasets").json()["items"]] == ["sample"]
    with TestClient(client.app) as viewer:
        viewer.headers["X-Requested-With"] = "ArchivalIQ"
        assert viewer.post("/api/v1/auth/demo").status_code == 200
        assert viewer.get("/api/v1/datasets").json()["items"] == []
        assert viewer.get("/api/v1/objects").json()["total"] == 0
        assert viewer.get("/api/v1/dashboard/summary").status_code == 200
    bad = client.post("/api/v1/datasets/import", params={"name": "x", "provenance": "SAMPLE"}, content="a,b\n1,2\n")
    assert bad.status_code == 422
    hist = client.post("/api/v1/datasets/import", params={"name": "x", "provenance": "HISTORICAL"}, content=good)
    assert hist.status_code == 422  # HISTORICAL not allowed in local mode
