from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin


class Workspace(IdMixin, CreatedAtMixin, Base):
    """The tenant boundary: every document and conversation belongs to one workspace."""

    __tablename__ = "workspaces"

    name: Mapped[str] = mapped_column(String(120))
