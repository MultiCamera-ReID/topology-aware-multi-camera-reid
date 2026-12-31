"""Verify tables defined by explicit SQL migrations alongside ORM metadata."""

from difflib import unified_diff
from pathlib import Path

from sqlalchemy import text

CONTRACT = Path(__file__).with_name("migration_tables.txt")

# PostgreSQL 16 catalog definitions, independent of object IDs and row contents.
DEFINITIONS = text("""
WITH owned AS (
    SELECT oid, relname FROM pg_class
    WHERE relnamespace = current_schema()::regnamespace
      AND relkind IN ('r', 'p') AND relname = ANY(:names)
)
SELECT relname, 'table', 'present' FROM owned
UNION ALL
SELECT t.relname, 'column', concat_ws(' ', a.attname,
       format_type(a.atttypid, a.atttypmod),
       CASE WHEN a.attnotnull THEN 'NOT NULL' END,
       CASE WHEN a.attidentity <> '' THEN 'IDENTITY ' || a.attidentity::text END,
       pg_get_expr(d.adbin, d.adrelid))
FROM owned t JOIN pg_attribute a ON a.attrelid=t.oid
LEFT JOIN pg_attrdef d ON d.adrelid=t.oid AND d.adnum=a.attnum
WHERE a.attnum>0 AND NOT a.attisdropped
UNION ALL
SELECT t.relname, 'constraint', c.conname || ' ' || pg_get_constraintdef(c.oid)
FROM owned t JOIN pg_constraint c ON c.conrelid=t.oid
UNION ALL
SELECT t.relname, 'index', pg_get_indexdef(i.indexrelid)
FROM owned t JOIN pg_index i ON i.indrelid=t.oid
""")


def canonical(line):
    # pg_restore distributes this varchar[] cast across the three literals.
    # Accept only the two observed renderings of this specific constraint.
    prefix = "archive_sites | constraint | archive_sites_site_kind_check "
    restored = (
        "CHECK (((site_kind)::text = ANY (ARRAY[('standard'::character varying)::text, "
        "('demo'::character varying)::text, ('qa'::character varying)::text])))"
    )
    if line == prefix + restored:
        return prefix + (
            "CHECK (((site_kind)::text = ANY ((ARRAY['standard'::character varying, "
            "'demo'::character varying, 'qa'::character varying])::text[])))"
        )
    return line


def definitions(connection, names):
    rows = connection.execute(DEFINITIONS, {"names": sorted(names)})
    return sorted(canonical(" | ".join(row).replace("\n", " ")) for row in rows)


def migration_checks(connection, metadata):
    """Leave unknown tables visible to Alembic. Compare SQL tables separately."""
    expected = CONTRACT.read_text(encoding="utf-8").splitlines()
    names = {line.split(" | ")[0] for line in expected}
    if names.intersection(metadata.tables):
        raise ValueError("Remove newly mapped tables from the SQL-only contract")

    def include(obj, name, type_, reflected, compare_to):
        return not (reflected and type_ == "table" and name in names)

    def validate(context, revision, directives):
        actual = definitions(connection, names)
        if actual != expected:
            diff = unified_diff(
                expected, actual, "migration contract", "database", lineterm="", n=1
            )
            raise ValueError("SQL migration schema drift\n" + "\n".join(diff))

    return include, validate
