from sqlglot import parse
from sqlglot.errors import ParseError


class DDLParseException(ValueError):
    pass


def parse_ddl(ddl: str):
    try:
        nodes = parse(ddl, read="postgres")
    except ParseError as exc:
        raise DDLParseException(str(exc)) from exc

    if not any(node.__class__.__name__.lower() == "create" for node in nodes):
        raise DDLParseException("DDL must contain at least one CREATE statement")

    return nodes
