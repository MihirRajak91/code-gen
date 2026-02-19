from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.schema.intelligence import infer_ui_hints
from backend.schema.normalizer import normalize_ast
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


def test_normalize_extracts_columns_pk_and_nullability() -> None:
    ddl = FIXTURE.read_text()
    ast_nodes = parse_ddl(ddl)
    normalized = normalize_ast(ast_nodes)

    assert len(normalized.tables) == 1
    users_table = normalized.tables[0]
    assert users_table.name == "users"

    column_map = {column.name: column for column in users_table.columns}
    assert {"id", "name", "height_cm", "weight_kg"} <= set(column_map)

    assert column_map["id"].is_primary_key is True
    assert column_map["id"].is_nullable is False
    assert column_map["name"].is_nullable is False
    assert column_map["height_cm"].data_type.upper() == "DECIMAL"
    assert users_table.primary_key == ["id"]


def test_normalize_extracts_fk_and_constraints() -> None:
    ddl = """
    CREATE TABLE users (
      id BIGINT PRIMARY KEY,
      name TEXT NOT NULL,
      height_cm NUMERIC,
      weight_kg NUMERIC
    );

    CREATE TABLE orders (
      id BIGINT PRIMARY KEY,
      user_id BIGINT NOT NULL REFERENCES users(id),
      status TEXT DEFAULT 'draft',
      amount NUMERIC CHECK (amount > 0),
      CHECK (status IN ('draft', 'paid'))
    );
    """
    ast_nodes = parse_ddl(ddl)
    normalized = normalize_ast(ast_nodes)
    tables = {table.name: table for table in normalized.tables}

    assert {"users", "orders"} <= set(tables)
    orders = tables["orders"]
    order_columns = {column.name: column for column in orders.columns}

    assert order_columns["user_id"].is_foreign_key is True
    assert order_columns["status"].default == "'draft'"
    assert any("amount > 0" in check for check in order_columns["amount"].checks)
    assert any("status IN" in check for check in orders.checks)

    assert len(orders.foreign_keys) == 1
    fk = orders.foreign_keys[0]
    assert fk.columns == ["user_id"]
    assert fk.referenced_table == "users"
    assert fk.referenced_columns == ["id"]


def test_infer_ui_hints_for_units_fk_and_bmi() -> None:
    ddl = """
    CREATE TABLE users (
      id BIGINT PRIMARY KEY,
      name TEXT NOT NULL,
      height_cm NUMERIC,
      weight_kg NUMERIC
    );

    CREATE TABLE orders (
      id BIGINT PRIMARY KEY,
      user_id BIGINT NOT NULL REFERENCES users(id)
    );
    """
    ast_nodes = parse_ddl(ddl)
    normalized = normalize_ast(ast_nodes)
    hints = infer_ui_hints(normalized)

    assert "users.height_cm" in hints.unit_fields
    assert "users.weight_kg" in hints.unit_fields
    assert "users.bmi" in hints.computed_candidates
    assert "bmi" in hints.computed_candidates
    assert "orders.user_id => users.name" in hints.fk_label_candidates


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
    assert body["normalized_schema"]["tables"][0]["columns"][0]["is_primary_key"] is True
    assert "users.bmi" in body["ui_hints"]["computed_candidates"]
