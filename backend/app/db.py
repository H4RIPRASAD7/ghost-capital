from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

_connect_args = {"check_same_thread": False, "timeout": 15} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=_connect_args, pool_pre_ping=True)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):  # pragma: no cover - driver hook
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def add_missing_columns(log=None) -> list[str]:
    """Light schema migration: add columns that exist in the models but not yet in the database.

    Only ever ADDs nullable columns, so it is safe to run on every start. Anything more involved
    (renames, type changes) should get a proper Alembic migration.
    """
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    added = []
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(engine.dialect)}'
                conn.execute(text(ddl))
                added.append(f"{table.name}.{col.name}")
    if added and log:
        log.info("schema: added columns %s", ", ".join(added))
    return added


def backup_if_schema_changes(log=None) -> str | None:
    """Before any schema change on a SQLite database, write a consistent copy next to it."""
    if not settings.database_url.startswith("sqlite"):
        return None
    from datetime import datetime
    from sqlalchemy import inspect
    insp = inspect(engine)
    existing = set(insp.get_table_names())
    if not existing:
        return None  # brand-new database, nothing to protect
    changes = [t.name for t in Base.metadata.sorted_tables if t.name not in existing]
    for t in Base.metadata.sorted_tables:
        if t.name in existing:
            have = {c["name"] for c in insp.get_columns(t.name)}
            changes += [f"{t.name}.{c.name}" for c in t.columns if c.name not in have]
    if not changes:
        return None
    import sqlite3
    src_path = engine.url.database
    dst_path = f"{src_path}.bak-{datetime.now():%Y%m%d-%H%M%S}"
    src, dst = sqlite3.connect(src_path), sqlite3.connect(dst_path)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    if log:
        log.info("schema change (%s): backed up database to %s", ", ".join(changes), dst_path)
    return dst_path


def daily_backup(keep: int = 14, log=None) -> str | None:
    """Once a day, copy the SQLite database to backend/backups/ (consistent copy via the backup API) and keep
    only the newest `keep` copies. Returns the new file, or None if today's copy already exists."""
    if not settings.database_url.startswith("sqlite"):
        return None
    import sqlite3
    from datetime import datetime
    from pathlib import Path
    src_path = Path(engine.url.database).resolve()
    folder = src_path.parent / "backups"
    folder.mkdir(exist_ok=True)
    dst = folder / f"{src_path.stem}-{datetime.now():%Y-%m-%d}.db"
    if dst.exists():
        return None
    src, out = sqlite3.connect(str(src_path)), sqlite3.connect(str(dst))
    with out:
        src.backup(out)
    src.close()
    out.close()
    for old in sorted(folder.glob(f"{src_path.stem}-*.db"))[:-keep]:
        old.unlink(missing_ok=True)
    if log:
        log.info("daily backup written to %s", dst)
    return str(dst)
