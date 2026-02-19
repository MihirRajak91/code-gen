import asyncio

from backend.agents.base import AgentContext
from backend.agents.design_conversation import DesignConversationAgent, merge_design_brief
from backend.agents.orchestrator import OrchestratorAgent
from backend.ir.models import DesignBriefModel


def test_design_brief_merge_and_deterministic_checklist() -> None:
    base = DesignBriefModel(goal="Build admin console")
    merged = merge_design_brief(
        base,
        {
            "screens": ["dashboard", "detail"],
            "data_entities": ["users"],
            "core_actions": ["create", "edit"],
        },
    )

    missing_without_schema = OrchestratorAgent._deterministic_missing_fields(merged, has_schema=False)
    assert missing_without_schema == ["ddl"]

    missing_with_schema = OrchestratorAgent._deterministic_missing_fields(merged, has_schema=True)
    assert missing_with_schema == []


def test_approval_detector_accepts_and_rejects_expected_phrases() -> None:
    assert OrchestratorAgent._detect_user_approval("yes", None) is True
    assert OrchestratorAgent._detect_user_approval("generate now", None) is True
    assert OrchestratorAgent._detect_user_approval("go ahead", None) is True

    assert OrchestratorAgent._detect_user_approval("not yet", None) is False
    assert OrchestratorAgent._detect_user_approval("wait", None) is False
    assert OrchestratorAgent._detect_user_approval("change layout first", None) is False


def test_design_conversation_agent_parses_valid_json_output() -> None:
    agent = DesignConversationAgent()

    async def fake_complete(_: str) -> str:
        return (
            '{"brief_delta":{"goal":"Build analytics UI","screens":["dashboard"],'
            '"data_entities":["users"],"core_actions":["view"],"style_direction":"clean",'
            '"constraints":["mobile first"],"notes":"MVP"},'
            '"assistant_message":"Captured.","next_question":null,'
            '"candidate_missing_fields":[],"conversation_summary_delta":"captured turn"}'
        )

    agent.llm.complete = fake_complete  # type: ignore[assignment]
    context = AgentContext(
        session_id="design-json",
        prompt="goal: Build analytics UI",
        metadata={"design_brief": DesignBriefModel().model_dump()},
    )
    message = asyncio.run(agent.execute(context))
    structured = message.metadata["structured_output"]

    assert structured["brief_delta"]["goal"] == "Build analytics UI"
    assert structured["assistant_message"] == "Captured."
    assert structured["design_capture_source"] == "llm_structured"


def test_design_conversation_agent_falls_back_on_invalid_json() -> None:
    agent = DesignConversationAgent()

    async def fake_complete(_: str) -> str:
        return "not-json"

    agent.llm.complete = fake_complete  # type: ignore[assignment]
    context = AgentContext(
        session_id="design-fallback",
        prompt="goal: Build analytics UI; screens: dashboard; entities: users; actions: view",
        metadata={"design_brief": DesignBriefModel().model_dump()},
    )
    message = asyncio.run(agent.execute(context))
    structured = message.metadata["structured_output"]

    assert structured["brief_delta"]["goal"] == "Build analytics UI"
    assert structured["brief_delta"]["screens"] == ["dashboard"]
    assert structured["brief_delta"]["data_entities"] == ["users"]
    assert structured["brief_delta"]["core_actions"] == ["view"]
    assert structured["design_capture_source"] == "deterministic_fallback"
