from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import app


FIXTURE = Path(__file__).parent / "fixtures" / "users.sql"


def test_full_api_flow_ingest_plan_compile_emit_patch_emit() -> None:
    client = TestClient(app)
    session_id = f"e2e-{uuid4().hex}"
    ddl = FIXTURE.read_text()

    ingest = client.post("/api/v1/ingest-ddl", json={"session_id": session_id, "ddl": ddl})
    assert ingest.status_code == 200
    ingest_body = ingest.json()
    assert ingest_body["normalized_schema"]["tables"][0]["name"] == "users"

    classify_generation = client.post(
        "/api/v1/classify-intent",
        json={"session_id": session_id, "message": "Build a users dashboard with BMI metrics"},
    )
    assert classify_generation.status_code == 200
    assert classify_generation.json()["intent"] == "NEW_GENERATION"

    plan = client.post(
        "/api/v1/plan",
        json={"session_id": session_id, "prompt": "Build a users dashboard with BMI metrics"},
    )
    assert plan.status_code == 200
    plan_body = plan.json()
    assert "ui_plan" in plan_body
    assert plan_body["critic"]["valid"] is True

    compile_res = client.post("/api/v1/compile", json={"session_id": session_id})
    assert compile_res.status_code == 200
    compile_body = compile_res.json()
    assert {"component_tree", "layout", "data", "behavior"} <= set(compile_body.keys())
    assert compile_body["ir_version"] == 1

    emit_first = client.post("/api/v1/emit", json={"session_id": session_id})
    assert emit_first.status_code == 200
    emit_first_body = emit_first.json()
    first_files = emit_first_body["files"]
    assert set(first_files.keys()) == {"Page.tsx", "types.ts", "api.ts"}
    assert "/components/ui/card.tsx" in emit_first_body["support_files"]
    assert emit_first_body["ir_version"] == 1

    classify_patch = client.post(
        "/api/v1/classify-intent",
        json={"session_id": session_id, "message": "move table left 10"},
    )
    assert classify_patch.status_code == 200
    assert classify_patch.json()["intent"] == "PATCH"

    patch = client.post(
        "/api/v1/patch",
        json={"session_id": session_id, "instruction": "move table left 10"},
    )
    assert patch.status_code == 200
    patch_body = patch.json()
    assert patch_body["patch_op"]["op_type"] == "move_component"
    assert patch_body["applied"] is True
    assert "successfully" in patch_body["message"].lower()
    assert patch_body["ir_version"] == 2
    assert "applied_ops" in patch_body["updated_ir"]["behavior"]
    assert len(patch_body["updated_ir"]["behavior"]["applied_ops"]) == 1

    emit_second = client.post("/api/v1/emit", json={"session_id": session_id})
    assert emit_second.status_code == 200
    emit_second_body = emit_second.json()
    second_files = emit_second_body["files"]
    assert set(second_files.keys()) == {"Page.tsx", "types.ts", "api.ts"}
    assert "/components/ui/button.tsx" in emit_second_body["support_files"]
    assert emit_second_body["ir_version"] == 2

    # Re-emitted page should reflect patched IR.
    assert second_files["Page.tsx"] != first_files["Page.tsx"]
    assert "applied_ops" in second_files["Page.tsx"]


def test_patch_invalid_instruction_returns_clear_feedback() -> None:
    client = TestClient(app)
    session_id = f"e2e-invalid-{uuid4().hex}"
    ddl = FIXTURE.read_text()

    assert client.post("/api/v1/ingest-ddl", json={"session_id": session_id, "ddl": ddl}).status_code == 200
    assert (
        client.post(
            "/api/v1/plan",
            json={"session_id": session_id, "prompt": "Build a users dashboard"},
        ).status_code
        == 200
    )
    assert client.post("/api/v1/compile", json={"session_id": session_id}).status_code == 200

    classify = client.post(
        "/api/v1/classify-intent",
        json={"session_id": session_id, "message": "sing me a song"},
    )
    assert classify.status_code == 200
    assert classify.json()["intent"] == "NEW_GENERATION"

    patch = client.post(
        "/api/v1/patch",
        json={"session_id": session_id, "instruction": "sing me a song"},
    )
    assert patch.status_code == 200
    body = patch.json()
    assert body["applied"] is False
    assert body["patch_op"]["op_type"] == "invalid"
    assert "invalid patch instruction" in body["message"].lower()
    assert body["patch_op"]["payload"]["reason"] == "unsupported instruction"
    assert body["ir_version"] == 1


def test_run_turn_endpoint_approval_gated_and_traceable() -> None:
    client = TestClient(app)
    session_id = f"e2e-run-turn-{uuid4().hex}"
    ddl = FIXTURE.read_text()

    first = client.post(
        "/api/v1/run-turn",
        json={
            "session_id": session_id,
            "message": "Goal: Build a users management experience",
            "ddl": ddl,
        },
    )
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["mode"] == "planning"
    assert first_body["planning"]["ready_to_generate"] is False
    assert "screens" in first_body["planning"]["missing_fields"]

    second = client.post(
        "/api/v1/run-turn",
        json={
            "session_id": session_id,
            "message": "screens: dashboard, detail; entities: users; actions: create, edit",
            "ddl": ddl,
        },
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["mode"] == "ready_for_approval"
    assert second_body["planning"]["ready_to_generate"] is True
    assert second_body["planning"]["user_approved"] is False

    third = client.post(
        "/api/v1/run-turn",
        json={
            "session_id": session_id,
            "message": "generate now",
            "ddl": ddl,
        },
    )
    assert third.status_code == 200
    third_body = third.json()
    assert third_body["mode"] == "generated"
    assert third_body["generation"]["ir_version"] == 1
    assert set(third_body["generation"]["files"].keys()) == {"Page.tsx", "types.ts", "api.ts"}
    assert "/components/ui/badge.tsx" in third_body["generation"]["support_files"]

    steps = {entry["step"] for entry in third_body["trace"]}
    assert {"design_capture", "readiness_check", "approval_gate", "generation_start", "generation_complete"} <= steps

    patch_turn = client.post(
        "/api/v1/run-turn",
        json={
            "session_id": session_id,
            "message": "move table right 10",
        },
    )
    assert patch_turn.status_code == 200
    patch_body = patch_turn.json()
    assert patch_body["mode"] == "patch_applied"
    assert patch_body["patch"]["applied"] is True
    assert patch_body["patch"]["patch_op"]["op_type"] == "move_component"
    assert patch_body["patch"]["ir_version"] == 2

    redesign_turn = client.post(
        "/api/v1/run-turn",
        json={
            "session_id": session_id,
            "message": "redesign from scratch for admin console",
            "ddl": ddl,
        },
    )
    assert redesign_turn.status_code == 200
    redesign_body = redesign_turn.json()
    assert redesign_body["mode"] == "planning"
    assert redesign_body["planning"]["user_approved"] is False

    runs = client.get(f"/api/v1/session/{session_id}/agent-runs")
    assert runs.status_code == 200
    runs_body = runs.json()
    assert runs_body["session_id"] == session_id
    assert len(runs_body["agent_runs"]) >= len(third_body["trace"])
