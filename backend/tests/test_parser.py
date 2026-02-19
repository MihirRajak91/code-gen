from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.schema.parser import DDLParseException, parse_ddl


FIXTURE = Path(__file__).parent / "fixtures" / "users.sql"


def test_parse_valid_ddl() -> None:
    ddl = FIXTURE.read_text()
    ast_nodes = parse_ddl(ddl)
    assert len(ast_nodes) > 0


def test_parse_invalid_ddl() -> None:
    try:
        parse_ddl("CREATE TABL users id INT")
        assert False, "Expected parser to fail"
    except DDLParseException:
        assert True


def test_health_and_ingest() -> None:
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    ddl = FIXTURE.read_text()
    ingest = client.post("/api/v1/ingest-ddl", json={"session_id": "s1", "ddl": ddl})
    assert ingest.status_code == 200
    body = ingest.json()
    assert "normalized_schema" in body
    assert "ui_hints" in body
