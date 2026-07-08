from app import models  # noqa: F401
from app.db.base import Base
from app.db.session import engine


def init_db() -> None:
    """Import all models and create first-stage tables if they do not exist."""

    Base.metadata.create_all(bind=engine)
