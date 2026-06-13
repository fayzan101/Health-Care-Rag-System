import logging
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_migrations() -> None:
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parent.parent
    alembic_cfg = Config(str(root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(root / "migrations"))

    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    if "alembic_version" not in table_names and "users" in table_names:
        logger.info("Existing schema detected without Alembic version; stamping head")
        command.stamp(alembic_cfg, "head")
        return

    command.upgrade(alembic_cfg, "head")
    logger.info("Alembic migrations applied")


def create_tables():
    from app.models import Base as ModelsBase

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    tables = [
        table
        for table in ModelsBase.metadata.sorted_tables
        if table.name not in existing_tables
    ]
    if not tables:
        return
    try:
        ModelsBase.metadata.create_all(bind=engine, tables=tables, checkfirst=True)
    except ProgrammingError as exc:
        if "already exists" not in str(exc):
            raise


def init_database() -> None:
    if settings.auto_migrate:
        run_migrations()
        return
    create_tables()


def check_database_connection() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
