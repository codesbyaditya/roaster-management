import pytest
from fastapi.testclient import TestClient

from app.main import app
from seed.seed_data import reset_and_seed


@pytest.fixture(scope="module")
def client():
    reset_and_seed(generate_initial_roster=True)
    with TestClient(app) as c:
        login_res = c.post(
            "/api/auth/login",
            json={"email": "manager@rosteriq.io", "password": "RosterIQ@2026"},
        )
        assert login_res.status_code == 200
        token = login_res.json()["access_token"]
        c.headers.update({"Authorization": f"Bearer {token}"})
        yield c


def test_auth_and_rbac_permissions():
    with TestClient(app) as anon:
        # Protected route requires auth
        assert anon.get("/api/employees").status_code == 401
        assert anon.post("/api/auth/login", json={"email": "manager@rosteriq.io", "password": "wrong"}).status_code == 401

        # Employee login
        emp_login = anon.post(
            "/api/auth/login",
            json={"email": "sneha.iyer@rosteriq.io", "password": "Employee@2026"},
        )
        assert emp_login.status_code == 200
        emp_data = emp_login.json()
        assert emp_data["user"]["role"] == "employee"
        emp_headers = {"Authorization": f"Bearer {emp_data['access_token']}"}

        # Employee can view roster & submit own pending leave, cannot approve leaves or generate roster
        assert anon.get("/api/roster", headers=emp_headers).status_code == 200
        assert (
            anon.post(
                "/api/leaves",
                headers=emp_headers,
                json={
                    "employee_id": emp_data["user"]["employee_id"],
                    "leave_type": "casual",
                    "start_date": "2027-03-10",
                    "end_date": "2027-03-10",
                    "status": "pending",
                    "reason": "Personal",
                },
            ).status_code
            == 201
        )
        assert (
            anon.post(
                "/api/roster/generate",
                headers=emp_headers,
                json={"month": 3, "year": 2027, "scope_type": "company"},
            ).status_code
            == 403
        )
        assert anon.put("/api/leaves/1", headers=emp_headers, json={"status": "approved"}).status_code == 403

        # Pod Lead login (Aditya Pulipati)
        lead_login = anon.post(
            "/api/auth/login",
            json={"email": "aditya.pulipati@rosteriq.io", "password": "PodLead@2026"},
        )
        assert lead_login.status_code == 200
        lead_data = lead_login.json()
        assert lead_data["user"]["role"] == "pod_lead"
        lead_headers = {"Authorization": f"Bearer {lead_data['access_token']}"}

        # Pod Lead can inspect audit logs & reject rosters, cannot reset database
        assert anon.get("/api/audit-logs", headers=lead_headers).status_code == 200
        assert anon.post("/api/system/reset-seed", headers=lead_headers).status_code == 403


def test_health_and_seeded_counts(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    emps = client.get("/api/employees").json()
    assert len(emps) >= 30

    pods = client.get("/api/pods").json()
    assert len(pods) == 4
    assert all(p["lead_employee_id"] is not None for p in pods)

    brands = client.get("/api/brands").json()
    assert len(brands) >= 15

    procs = client.get("/api/processes").json()
    codes = {p["code"] for p in procs}
    assert {"CS", "ACC", "RET", "NDR"}.issubset(codes)


def test_employee_pod_process_crud(client: TestClient):
    procs = client.get("/api/processes").json()
    pods = client.get("/api/pods").json()
    create_res = client.post(
        "/api/employees",
        json={
            "employee_code": "EMP-999",
            "full_name": "Test Specialist",
            "email": "test.specialist@rosteriq.io",
            "phone": "+91-99999-00000",
            "designation": "CX Specialist",
            "pod_id": pods[0]["id"],
            "joining_date": "2026-01-15",
            "employment_status": "active",
            "workload_limit": 48,
            "max_consecutive_days": 6,
            "weekly_off_preference": "sunday",
            "eligible_process_ids": [procs[0]["id"]],
        },
    )
    assert create_res.status_code == 201
    emp = create_res.json()

    upd = client.put(f"/api/employees/{emp['id']}", json={"designation": "Senior CX Specialist"})
    assert upd.status_code == 200
    assert upd.json()["designation"] == "Senior CX Specialist"

    del_res = client.delete(f"/api/employees/{emp['id']}")
    assert del_res.status_code == 200
    assert client.get(f"/api/employees/{emp['id']}").json()["employment_status"] == "inactive"


def test_brand_working_rule_and_compare_plans(client: TestClient):
    cmp_res = client.post(
        "/api/roster/compare",
        json={"month": 1, "year": 2027, "scope_type": "company"},
    )
    assert cmp_res.status_code == 200
    plans = cmp_res.json()
    assert len(plans) == 3
    assert {p["strategy"] for p in plans} == {
        "max_coverage",
        "weekly_off_fairness",
        "balanced_preferences",
    }
    assert all(p["coverage_percentage"] > 0 for p in plans)


def test_sole_employee_unavailable_and_backup_resolution_workflow(client: TestClient):
    emps = client.get("/api/employees").json()
    brands = client.get("/api/brands").json()
    stridex = next(b for b in brands if b["code"] == "BRD-03")
    stridex_cs = next(bp for bp in stridex["brand_processes"] if bp["process_code"] == "CS")
    sole_emp = next(e for e in emps if e["employee_code"] == "EMP-004")

    # 1. Generate clean Jan 2027 roster
    gen_res = client.post(
        "/api/roster/generate",
        json={"month": 1, "year": 2027, "scope_type": "company", "strategy": "max_coverage"},
    )
    assert gen_res.status_code == 201
    roster = gen_res.json()
    roster_id = roster["id"]

    # Confirm EMP-004 is working on 2027-01-08 (Friday) for StrideX Footwear
    day_shifts = [
        a
        for a in roster["assignments"]
        if a["employee_id"] == sole_emp["id"]
        and a["assignment_date"] == "2027-01-08"
        and a["shift_status"] == "working"
    ]
    assert len(day_shifts) >= 1

    # 2. Approve leave for sole employee EMP-004 on 2027-01-08 -> triggers automatic conflict & revalidation
    lv = client.post(
        "/api/leaves",
        json={
            "employee_id": sole_emp["id"],
            "leave_type": "sick",
            "start_date": "2027-01-08",
            "end_date": "2027-01-08",
            "status": "pending",
            "reason": "Medical appointment",
        },
    ).json()
    app_res = client.put(f"/api/leaves/{lv['id']}", json={"status": "approved"})
    assert app_res.status_code == 200

    # 3. Verify blocking conflict detected & publishing is blocked
    conflicts = client.get(
        f"/api/conflicts?roster_run_id={roster_id}&brand_id={stridex['id']}&resolved=false"
    ).json()
    assert any(c["conflict_date"] == "2027-01-08" and c["blocks_publishing"] for c in conflicts)

    pub_fail = client.put(f"/api/roster/{roster_id}/publish")
    assert pub_fail.status_code == 400

    # 4. Explain conflict
    target_conflict = next(
        c for c in conflicts if c["conflict_date"] == "2027-01-08" and c["brand_process_id"] == stridex_cs["id"]
    )
    exp = client.get(f"/api/conflicts/{target_conflict['id']}/explain")
    assert exp.status_code == 200
    assert "StrideX" in exp.json()["explanation"]

    # 5. Get backup recommendations and apply best available candidate
    cands = client.get(
        f"/api/roster/{roster_id}/backup-recommendations?target_date=2027-01-08&brand_process_id={stridex_cs['id']}"
    ).json()
    assert len(cands) > 0
    best = next(c for c in cands if c["is_available"] and not c["would_cause_conflict"])

    apply_res = client.post(
        f"/api/roster/{roster_id}/apply-backup",
        json={
            "conflict_id": target_conflict["id"],
            "assignment_date": "2027-01-08",
            "brand_process_id": stridex_cs["id"],
            "employee_id": best["employee_id"],
            "reason": "E2E backup coverage test",
        },
    )
    assert apply_res.status_code == 200
    updated_roster = apply_res.json()

    # Verify StrideX CS gap on 2027-01-08 is now gone
    rem = [
        c
        for c in updated_roster["conflicts"]
        if c["brand_process_id"] == stridex_cs["id"]
        and c["conflict_date"] == "2027-01-08"
        and not c["is_resolved"]
        and c["blocks_publishing"]
    ]
    assert len(rem) == 0


def test_multi_employee_brand_resilience_and_workflow_and_exports(client: TestClient):
    # Multi-employee brand BRD-15 (ApexFit Nutrition) has 3 employees capable of CS (min_staffing=2)
    emps = client.get("/api/employees").json()
    emp_28 = next(e for e in emps if e["employee_code"] == "EMP-028")
    client.post(
        "/api/leaves",
        json={
            "employee_id": emp_28["id"],
            "leave_type": "planned",
            "start_date": "2027-02-10",
            "end_date": "2027-02-10",
            "status": "approved",
            "reason": "Planned off",
        },
    )
    feb = client.post(
        "/api/roster/generate",
        json={"month": 2, "year": 2027, "scope_type": "company", "strategy": "max_coverage"},
    )
    assert feb.status_code == 201
    feb_data = feb.json()
    brands = client.get("/api/brands").json()
    apex = next(b for b in brands if b["code"] == "BRD-15")
    apex_cs_gaps_feb10 = [
        c
        for c in feb_data["conflicts"]
        if c["brand_id"] == apex["id"]
        and c["conflict_date"] == "2027-02-10"
        and c["blocks_publishing"]
    ]
    # Remaining 2 CS staff cover min_staffing=2 cleanly!
    assert len(apex_cs_gaps_feb10) == 0

    # Targeted repair + approval lifecycle
    rep_res = client.post(f"/api/roster/{feb_data['id']}/repair")
    assert rep_res.status_code == 200

    rej_res = client.post(
        f"/api/roster/{feb_data['id']}/reject",
        json={"reason": "Test rejection flow", "actor": "Demo Pod Lead"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["status"] == "rejected"

    # Exports (CSV & Excel)
    csv_res = client.get(f"/api/exports/roster/{feb_data['id']}?format=csv&view=company")
    assert csv_res.status_code == 200
    assert "Employee Code" in csv_res.text

    proc_csv = client.get(f"/api/exports/roster/{feb_data['id']}?format=csv&view=process")
    assert proc_csv.status_code == 200
    assert "Required Staffing Slots" in proc_csv.text

    xlsx_res = client.get(f"/api/exports/roster/{feb_data['id']}?format=xlsx&view=company")
    assert xlsx_res.status_code == 200
    assert len(xlsx_res.content) > 500

    conf_csv = client.get(f"/api/exports/conflicts/{feb_data['id']}?format=csv")
    assert conf_csv.status_code == 200

    # Notifications & Dashboard
    notifs = client.get("/api/notifications")
    assert notifs.status_code == 200
    assert len(notifs.json()) > 0

    dash = client.get("/api/dashboard/summary")
    assert dash.status_code == 200
    assert dash.json()["total_employees"] >= 30


def test_production_url_normalization_and_not_required_status(client: TestClient):
    from app.config import normalize_db_url

    assert (
        normalize_db_url("postgres://user:pass@host:5432/db")
        == "postgresql+psycopg2://user:pass@host:5432/db"
    )
    assert (
        normalize_db_url("postgresql://user:pass@host:5432/db")
        == "postgresql+psycopg2://user:pass@host:5432/db"
    )
    assert normalize_db_url("sqlite:///./rosteriq.db") == "sqlite:///./rosteriq.db"

    # Unassigned employee EMP-008 should show weekly_off on their configured off day and not_required on other days
    emps = client.get("/api/employees").json()
    emp8 = next(e for e in emps if e["employee_code"] == "EMP-008")
    roster = client.get("/api/roster/1").json()
    emp8_statuses = {
        a["shift_status"] for a in roster["assignments"] if a["employee_id"] == emp8["id"]
    }
    assert "weekly_off" in emp8_statuses
    assert "not_required" in emp8_statuses
