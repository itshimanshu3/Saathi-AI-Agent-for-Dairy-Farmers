"""Sandboxed, read-only text-to-SQL over the farmer's own herd data.

The LLM writes a single SELECT against the *virtual* tables described in ``SCHEMA_DOC``.
Before execution the query is parsed with sqlglot and rejected unless it:
  * is exactly one SELECT statement (no DDL/DML/PRAGMA/ATTACH),
  * references only the allowed virtual table names,
  * uses no forbidden functions.
It is then executed as ``WITH <farmer-scoped CTEs> <query>`` so every table name the query
can see is a CTE filtered to the current farmer (the CTEs shadow the real tables), with a
row limit, on a connection switched to read-only mode where the database supports it.
"""

from __future__ import annotations

import sqlglot
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlglot import exp

MAX_ROWS = 200

ALLOWED_TABLES = {
    "animals": "SELECT id, tag_id, name, name_hi, species, breed, sex, date_of_birth, lactation_number, "
               "last_calving_date, status, weight_kg, is_pregnant, last_heat_date FROM {s}animals WHERE farmer_id = :fid",
    "milk_records": "SELECT m.id, m.animal_id, m.date, m.session, m.litres, m.fat_pct, m.snf_pct FROM {s}milk_records m "
                    "JOIN {s}animals a ON a.id = m.animal_id WHERE a.farmer_id = :fid",
    "vaccinations": "SELECT v.id, v.animal_id, v.vaccine_code, v.kind, v.date_given FROM {s}vaccinations v "
                    "JOIN {s}animals a ON a.id = v.animal_id WHERE a.farmer_id = :fid",
    "inseminations": "SELECT i.id, i.animal_id, i.date, i.method, i.pregnancy_result, i.pregnancy_checked_on "
                     "FROM {s}inseminations i JOIN {s}animals a ON a.id = i.animal_id WHERE a.farmer_id = :fid",
    "treatments": "SELECT t.id, t.animal_id, t.date, t.condition, t.treated_by FROM {s}treatments t "
                  "JOIN {s}animals a ON a.id = t.animal_id WHERE a.farmer_id = :fid",
    "health_cases": "SELECT id, animal_id, urgency, status, created_at FROM {s}health_cases WHERE farmer_id = :fid",
}

SCHEMA_DOC = """Virtual tables (already filtered to this farmer):
animals(id, tag_id, name, name_hi, species['cow'|'buffalo'], breed, sex['F'|'M'], date_of_birth, lactation_number,
        last_calving_date, status['milking'|'dry'|'heifer'|'calf'|'sold'|'dead'], weight_kg, is_pregnant, last_heat_date)
milk_records(id, animal_id, date, session['morning'|'evening'], litres, fat_pct, snf_pct)
vaccinations(id, animal_id, vaccine_code['FMD'|'HS'|'BQ'|'LSD'|'BRU'|'DEWORM'], kind, date_given)
inseminations(id, animal_id, date, method['AI'|'natural'], pregnancy_result['pending'|'positive'|'negative'], pregnancy_checked_on)
treatments(id, animal_id, date, condition, treated_by)
health_cases(id, animal_id, urgency['emergency'|'vet_24h'|'monitor'], status, created_at)
Dates are ISO strings (YYYY-MM-DD). SQLite dialect: use date('now','-7 day') style date arithmetic."""

FORBIDDEN_FUNCS = {"load_extension", "readfile", "writefile", "sqlite_version", "randomblob", "zeroblob", "pg_sleep",
                   "pg_read_file", "lo_import", "dblink"}


class UnsafeQuery(ValueError):
    pass


def validate(sql: str, dialect: str = "sqlite") -> exp.Expression:
    sql = sql.strip().rstrip(";").strip()
    if not sql:
        raise UnsafeQuery("empty query")
    try:
        statements = sqlglot.parse(sql, read=dialect)
    except sqlglot.errors.ParseError as e:
        raise UnsafeQuery(f"could not parse SQL: {e}") from e
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise UnsafeQuery("exactly one statement is allowed")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise UnsafeQuery("only SELECT queries are allowed")
    for node in tree.walk():
        if isinstance(node, (exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter, exp.Command,
                             exp.Pragma, exp.Attach, exp.Detach)):
            raise UnsafeQuery(f"forbidden statement: {type(node).__name__}")
    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for t in tree.find_all(exp.Table):
        name = t.name.lower()
        if t.args.get("db") or t.args.get("catalog"):
            raise UnsafeQuery("schema-qualified tables are not allowed")
        if name not in ALLOWED_TABLES and name not in cte_names:
            raise UnsafeQuery(f"table not allowed: {t.name}")
        if name in cte_names and name in ALLOWED_TABLES:
            raise UnsafeQuery("redefining a protected table name is not allowed")
    for f in tree.find_all(exp.Func):
        fname = (f.sql_name() if hasattr(f, "sql_name") else type(f).__name__).lower()
        if isinstance(f, exp.Anonymous):
            fname = f.name.lower()
        if fname in FORBIDDEN_FUNCS:
            raise UnsafeQuery(f"function not allowed: {fname}")
    return tree


def run(db: Session, farmer_id: int, sql: str) -> dict:
    dialect = "postgres" if db.get_bind().dialect.name == "postgresql" else "sqlite"
    tree = validate(sql, dialect)
    inner = tree.sql(dialect=dialect)
    prefix = "public." if dialect == "postgres" else "main."
    ctes = ",\n".join(f"{name} AS ({body.format(s=prefix)})" for name, body in ALLOWED_TABLES.items())
    # User query may have its own WITH clause; nest it as a subquery to keep our CTEs outermost.
    wrapped = f"WITH {ctes}\nSELECT * FROM ({inner}) AS q LIMIT {MAX_ROWS}"
    conn = db.connection()
    is_sqlite = conn.dialect.name == "sqlite"
    if is_sqlite:
        conn.exec_driver_sql("PRAGMA query_only = ON")
    try:
        res = conn.execute(text(wrapped), {"fid": farmer_id})
        cols = list(res.keys())
        rows = [list(r) for r in res.fetchall()]
    finally:
        if is_sqlite:
            conn.exec_driver_sql("PRAGMA query_only = OFF")
    return {"columns": cols, "rows": [[str(v) if v is not None and not isinstance(v, (int, float)) else v for v in r] for r in rows],
            "row_count": len(rows), "truncated": len(rows) >= MAX_ROWS}
