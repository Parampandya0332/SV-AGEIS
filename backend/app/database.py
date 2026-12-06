import logging
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from .config import settings

logger = logging.getLogger(__name__)

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _migrate_sqlite_columns():
    """Add any columns defined in ORM models that are missing from SQLite tables."""
    if not settings.DATABASE_URL.startswith("sqlite"):
        return

    type_sql_map = {
        "INTEGER": "INTEGER",
        "FLOAT": "FLOAT",
        "BOOLEAN": "BOOLEAN",
        "VARCHAR": "VARCHAR",
        "TEXT": "TEXT",
        "DATETIME": "DATETIME",
        "JSON": "JSON",
    }

    with engine.begin() as conn:
        for table_name, table in Base.metadata.tables.items():
            existing_rows = conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            if not existing_rows:
                continue
            existing_cols = {row[1] for row in existing_rows}

            for col in table.columns:
                if col.name in existing_cols:
                    continue

                col_type_str = str(col.type).upper().split("(")[0]
                sql_type = type_sql_map.get(col_type_str, "TEXT")
                default_clause = ""
                if col.default is not None and not callable(col.default.arg):
                    val = col.default.arg
                    if isinstance(val, bool):
                        default_clause = f" DEFAULT {1 if val else 0}"
                    elif isinstance(val, (int, float)):
                        default_clause = f" DEFAULT {val}"
                    elif isinstance(val, str):
                        default_clause = f" DEFAULT '{val}'"
                elif not col.nullable:
                    if sql_type in ("INTEGER", "FLOAT", "BOOLEAN"):
                        default_clause = " DEFAULT 0"
                    else:
                        default_clause = " DEFAULT ''"

                stmt = f"ALTER TABLE {table_name} ADD COLUMN {col.name} {sql_type}{default_clause}"
                logger.info("Migrating SQLite schema: %s", stmt)
                conn.execute(text(stmt))


def init_db():
    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_columns()
