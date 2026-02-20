import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from backend.agents.base import AgentContext
from backend.agents.critic import CriticAgent
from backend.agents.emitter import EmitterAgent
from backend.agents.ir_compiler import IRCompilerAgent
from backend.agents.orchestrator import OrchestratorAgent
from backend.agents.patch_classifier import PatchClassifier
from backend.agents.planner import PlannerAgent
from backend.agents.schema_analyst import SchemaAnalyst
from backend.main import app

FIXTURE = Path(__file__).parent / "fixtures" / "users.sql"


def test_agents_manifest_endpoint() -> None:
    client = TestClient(app)

    response = client.get("/api/v1/agents")
    assert response.status_code == 200

    body = response.json()
    assert "agents" in body
    agents = body["agents"]
    assert isinstance(agents, list)

    agent_ids = {entry["agent_id"] for entry in agents}
    assert {
        "orchestrator",
        "schema_analyst",
        "design_conversation",
        "planner",
        "critic",
        "ir_compiler",
        "emitter",
        "patch_classifier",
    } <= agent_ids

    for entry in agents:
        assert isinstance(entry["model"], str)
        assert entry["model"]
        assert isinstance(entry["prompt_preview"], str)
        assert entry["prompt_preview"]
        assert entry["supports_execute_stream"] is True


async def _collect_tokens(agent, context: AgentContext) -> list[str]:
    tokens: list[str] = []
    async for token in agent.stream(context):
        tokens.append(token)
    return tokens


def test_planner_execute_and_stream_return_structured_output() -> None:
    planner = PlannerAgent()
    context = AgentContext(
        session_id="agents-test",
        prompt="Build a simple form for users",
        metadata={"normalized_schema": {"tables": [{"name": "users"}]}},
    )

    message = asyncio.run(planner.execute(context))
    assert message.agent_id == "planner"
    assert "structured_output" in message.metadata
    assert "ui_plan" in message.metadata["structured_output"]

    streamed = asyncio.run(_collect_tokens(planner, context))
    assert "".join(streamed).strip()


def test_planner_execute_uses_llm_structured_json_when_valid() -> None:
    planner = PlannerAgent()

    async def fake_complete(_: str) -> str:
        return (
            '{"title":"Users Console","pages":["dashboard","detail"],'
            '"components":["Card","Table","Badge"],"notes":"schema-driven"}'
        )

    planner.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(
        session_id="planner-json",
        prompt="Build dashboard and detail views",
        metadata={"normalized_schema": {"tables": [{"name": "users"}]}},
    )
    message = asyncio.run(planner.execute(context))
    ui_plan = message.metadata["structured_output"]["ui_plan"]
    assert ui_plan["title"] == "Users Console"
    assert ui_plan["pages"] == ["dashboard", "detail"]
    assert ui_plan["components"] == ["Card", "Table", "Badge"]
    assert message.metadata["structured_output"]["plan_source"] == "llm_structured"


def test_planner_execute_falls_back_when_llm_output_invalid() -> None:
    planner = PlannerAgent()

    async def fake_complete(_: str) -> str:
        return "not json"

    planner.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(
        session_id="planner-fallback",
        prompt="Build a form for users",
        metadata={"normalized_schema": {"tables": [{"name": "users"}]}},
    )
    message = asyncio.run(planner.execute(context))
    ui_plan = message.metadata["structured_output"]["ui_plan"]
    assert ui_plan["pages"] == ["form"]
    assert ui_plan["components"] == ["Card", "Button"]
    assert message.metadata["structured_output"]["plan_source"] == "deterministic_fallback"


def test_planner_emits_clarification_request_for_ambiguous_prompt() -> None:
    planner = PlannerAgent()

    async def fake_complete(_: str) -> str:
        return '{"title":"Generated UI","pages":["dashboard"],"components":["Card"],"notes":"stub"}'

    planner.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(
        session_id="planner-clarification",
        prompt="something cool",
        metadata={"normalized_schema": {"tables": [{"name": "users"}]}},
    )
    message = asyncio.run(planner.execute(context))
    structured = message.metadata["structured_output"]
    assert structured["planner_output_type"] == "ClarificationRequest"
    assert isinstance(structured["clarification_request"], str)


def test_schema_analyst_execute_uses_llm_structured_json_when_valid() -> None:
    analyst = SchemaAnalyst()

    async def fake_complete(_: str) -> str:
        return (
            '{"normalized_schema":{"tables":[]},'
            '"ui_hints":{"unit_fields":[],"fk_label_candidates":[],"computed_candidates":[]}}'
        )

    analyst.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(session_id="schema-json", prompt="this is not ddl but should parse llm JSON")
    message = asyncio.run(analyst.execute(context))
    structured = message.metadata["structured_output"]
    assert structured["normalized_schema"]["tables"] == []
    assert structured["ui_hints"]["computed_candidates"] == []
    assert structured["analysis_source"] == "llm_structured"


def test_schema_analyst_execute_falls_back_when_llm_output_invalid() -> None:
    analyst = SchemaAnalyst()

    async def fake_complete(_: str) -> str:
        return "invalid output"

    analyst.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(session_id="schema-fallback", prompt=FIXTURE.read_text())
    message = asyncio.run(analyst.execute(context))
    structured = message.metadata["structured_output"]
    assert structured["normalized_schema"]["tables"][0]["name"] == "users"
    assert structured["analysis_source"] == "deterministic_fallback"


def test_critic_execute_uses_llm_structured_json_when_valid() -> None:
    critic = CriticAgent()

    async def fake_complete(_: str) -> str:
        return '{"critic_report":{"valid":true,"issues":[],"notes":["looks good"]}}'

    critic.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(
        session_id="critic-json",
        metadata={"ui_plan": {"title": "Users", "pages": ["dashboard"], "components": ["Card"], "notes": "ok"}},
    )
    message = asyncio.run(critic.execute(context))
    structured = message.metadata["structured_output"]
    assert structured["critic_report"]["valid"] is True
    assert structured["critic_report"]["notes"] == ["looks good"]
    assert structured["critic_source"] == "llm_structured"


def test_critic_execute_falls_back_when_llm_output_invalid() -> None:
    critic = CriticAgent()

    async def fake_complete(_: str) -> str:
        return "not-json"

    critic.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(session_id="critic-fallback", metadata={"ui_plan": {}})
    message = asyncio.run(critic.execute(context))
    structured = message.metadata["structured_output"]
    assert structured["critic_report"]["valid"] is False
    assert "Plan has no pages." in structured["critic_report"]["issues"]
    assert structured["critic_source"] == "deterministic_fallback"


def test_ir_compiler_execute_uses_llm_structured_json_when_valid() -> None:
    compiler = IRCompilerAgent()

    async def fake_complete(_: str) -> str:
        return (
            '{"component_tree":{"root":"page","nodes":[{"id":"page","type":"Page","children":[]}]},'
            '"layout":{"regions":[],"design_tokens":{},"theme_override":{}},'
            '"data":{"entities":[],"queries":[],"bindings":[],"computed_values":[]},'
            '"behavior":{"state":[],"events":[],"actions":[],"computed_state":[],"validations":[],"applied_ops":[]}}'
        )

    compiler.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(
        session_id="compile-json",
        metadata={"ui_plan": {"title": "Users", "pages": ["dashboard"], "components": ["Card"], "notes": "ok"}},
    )
    message = asyncio.run(compiler.execute(context))
    structured = message.metadata["structured_output"]
    assert structured["ir_payload"]["component_tree"]["root"] == "page"
    assert structured["ir_payload"]["data"]["entities"] == []
    assert structured["ir_source"] == "llm_structured"


def test_ir_compiler_execute_falls_back_when_llm_output_invalid() -> None:
    compiler = IRCompilerAgent()

    async def fake_complete(_: str) -> str:
        return "not-json"

    compiler.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(
        session_id="compile-fallback",
        metadata={"ui_plan": {"title": "Users", "pages": ["dashboard"], "components": ["Card"], "notes": "ok"}},
    )
    message = asyncio.run(compiler.execute(context))
    structured = message.metadata["structured_output"]
    assert {"component_tree", "layout", "data", "behavior"} <= set(structured["ir_payload"].keys())
    assert structured["ir_source"] == "deterministic_fallback"


def test_emitter_execute_uses_llm_structured_json_when_valid() -> None:
    emitter = EmitterAgent()

    async def fake_complete(_: str) -> str:
        return (
            '{"files":{"Page.tsx":"import React from \\"react\\";import { Card, CardContent } from \\"./components/ui/card\\";import { Button } from \\"./components/ui/button\\";import { Badge } from \\"./components/ui/badge\\";export default function Page(){return <main className=\\"p-4\\"><Card><CardContent><Badge>ok</Badge><Button className=\\"px-2\\">Go</Button></CardContent></Card></main>;}","types.ts":"export type X = {};",'
            '"api.ts":"export async function fetchData(){return [];}"},"theme":{"font":"mono"}}'
        )

    emitter.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(
        session_id="emit-json",
        metadata={"ui_plan": {"title": "Users"}, "ir_payload": {"component_tree": {"root": "Page", "nodes": []}}},
    )
    message = asyncio.run(emitter.execute(context))
    structured = message.metadata["structured_output"]
    assert "className=" in structured["emitted"]["files"]["Page.tsx"]
    assert "<Card" in structured["emitted"]["files"]["Page.tsx"]
    assert "/components/ui/card.tsx" in structured["emitted"]["support_files"]
    assert structured["emitted"]["theme"]["font"] == "mono"
    assert structured["emit_source"] == "llm_structured"


def test_emitter_execute_falls_back_when_llm_output_invalid() -> None:
    emitter = EmitterAgent()

    async def fake_complete(_: str) -> str:
        return "not-json"

    emitter.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(
        session_id="emit-fallback",
        metadata={"ui_plan": {"title": "Users"}, "ir_payload": {"component_tree": {"root": "Page", "nodes": []}}},
    )
    message = asyncio.run(emitter.execute(context))
    structured = message.metadata["structured_output"]
    assert set(structured["emitted"]["files"].keys()) == {"Page.tsx", "types.ts", "api.ts"}
    assert "/components/ui/button.tsx" in structured["emitted"]["support_files"]
    assert structured["emit_source"] == "deterministic_fallback"


def test_emitter_guardrail_overrides_non_tailwind_non_shadcn_llm_output() -> None:
    emitter = EmitterAgent()

    async def fake_complete(_: str) -> str:
        return (
            '{"files":{"Page.tsx":"export default function Page(){return <div>Hello</div>;}","types.ts":"export type X = {};",'
            '"api.ts":"export async function fetchData(){return [];}"},"theme":{"font":"mono"}}'
        )

    emitter.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(
        session_id="emit-guardrail",
        metadata={"ui_plan": {"title": "Users"}, "ir_payload": {"component_tree": {"root": "Page", "nodes": []}}},
    )
    message = asyncio.run(emitter.execute(context))
    structured = message.metadata["structured_output"]

    assert structured["emit_source"] == "deterministic_guardrail_override"
    assert structured["guardrail_violations"] == [
        "Page.tsx missing Tailwind utility classes.",
        "Page.tsx missing strict shadcn imports from ./components/ui/*.",
    ]
    assert "<Card" in structured["emitted"]["files"]["Page.tsx"]


def test_patch_classifier_execute_uses_llm_structured_json_when_valid() -> None:
    classifier = PatchClassifier()

    async def fake_complete(_: str) -> str:
        return (
            '{"patch_op":{"op_type":"update_prop","target":"component_tree",'
            '"payload":{"prop":"title","source_instruction":"update title"}}}'
        )

    classifier.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(session_id="patch-json", prompt="update title")
    message = asyncio.run(classifier.execute(context))
    structured = message.metadata["structured_output"]
    assert structured["patch_op"]["op_type"] == "update_prop"
    assert structured["patch_source"] == "llm_structured"


def test_patch_classifier_execute_falls_back_when_llm_output_invalid() -> None:
    classifier = PatchClassifier()

    async def fake_complete(_: str) -> str:
        return "not-json"

    classifier.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(session_id="patch-fallback", prompt="move table left 10")
    message = asyncio.run(classifier.execute(context))
    structured = message.metadata["structured_output"]
    assert structured["patch_op"]["op_type"] == "move_component"
    assert structured["patch_source"] == "deterministic_fallback"


def test_patch_classifier_guardrail_overrides_llm_mismatch() -> None:
    classifier = PatchClassifier()

    async def fake_complete(_: str) -> str:
        return (
            '{"patch_op":{"op_type":"update_prop","target":"component_tree",'
            '"payload":{"prop":"title","source_instruction":"move table left 10"}}}'
        )

    classifier.llm.complete = fake_complete  # type: ignore[assignment]

    context = AgentContext(session_id="patch-guardrail", prompt="move table left 10")
    message = asyncio.run(classifier.execute(context))
    structured = message.metadata["structured_output"]
    assert structured["patch_op"]["op_type"] == "move_component"
    assert structured["patch_source"] == "deterministic_guardrail_override"


def test_orchestrator_run_turn_returns_traceable_generation_flow() -> None:
    orchestrator = OrchestratorAgent()
    ddl = FIXTURE.read_text()
    session = {
        "ir": None,
        "generated_files": {"Page.tsx": "", "types.ts": "", "api.ts": ""},
        "design_brief": {
            "goal": "",
            "screens": [],
            "data_entities": [],
            "core_actions": [],
            "style_direction": "",
            "constraints": [],
            "notes": "",
        },
        "conversation_summary": "",
        "recent_turns": [],
        "user_approved": False,
        "ready_to_generate": False,
        "planning_status": "collecting",
        "missing_fields": ["goal", "screens", "data_entities", "core_actions", "ddl"],
    }

    first = asyncio.run(
        orchestrator.run_turn(
            session_id="trace-test",
            message="goal: Build a users dashboard",
            session=session,
            ddl=ddl,
        )
    )
    assert first["mode"] == "planning"
    assert first["planning"]["ready_to_generate"] is False

    session.update(
        {
            "design_brief": first["planning"]["design_brief"],
            "conversation_summary": first["conversation_summary"],
            "recent_turns": first["recent_turns"],
            "normalized_schema": first["normalized_schema"],
            "ui_hints": first["ui_hints"],
            "planning_status": first["planning"]["status"],
            "missing_fields": first["planning"]["missing_fields"],
            "ready_to_generate": first["planning"]["ready_to_generate"],
            "user_approved": first["planning"]["user_approved"],
        }
    )

    second = asyncio.run(
        orchestrator.run_turn(
            session_id="trace-test",
            message="screens: dashboard; entities: users; actions: edit",
            session=session,
            ddl=ddl,
        )
    )
    assert second["mode"] == "ready_for_approval"

    session.update(
        {
            "design_brief": second["planning"]["design_brief"],
            "conversation_summary": second["conversation_summary"],
            "recent_turns": second["recent_turns"],
            "normalized_schema": second["normalized_schema"],
            "ui_hints": second["ui_hints"],
            "planning_status": second["planning"]["status"],
            "missing_fields": second["planning"]["missing_fields"],
            "ready_to_generate": second["planning"]["ready_to_generate"],
            "user_approved": second["planning"]["user_approved"],
        }
    )

    third = asyncio.run(
        orchestrator.run_turn(
            session_id="trace-test",
            message="generate now",
            session=session,
            ddl=ddl,
        )
    )

    assert third["mode"] == "generated"
    assert "files" in third
    assert "ir" in third
    trace = third.get("trace", [])
    steps = {entry.get("step") for entry in trace}
    assert {"intent_routing", "design_capture", "readiness_check", "approval_gate", "generation_start", "generation_complete"} <= steps


def test_orchestrator_uses_langgraph_compiled_turn_graph() -> None:
    orchestrator = OrchestratorAgent()
    assert orchestrator.turn_graph is not None
    assert orchestrator.schema_graph is not None
    assert orchestrator.planning_graph is not None
    assert orchestrator.compile_graph is not None
    assert orchestrator.emit_graph is not None
    assert orchestrator.patch_graph is not None
