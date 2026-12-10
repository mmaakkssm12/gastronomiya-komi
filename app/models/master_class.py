from __future__ import annotations

from datetime import datetime
from typing import Optional, List

from sqlalchemy import String, ForeignKey, DateTime, Enum, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class MasterClass(Base):
    __tablename__ = "master_class"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    event_datetime: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=90)
    host: Mapped[str] = mapped_column(String(100), nullable=False)
    youtube_url: Mapped[Optional[str]] = mapped_column(String(255))
    youtube_video_id: Mapped[Optional[str]] = mapped_column(String(20))
    establishment_id: Mapped[int] = mapped_column(ForeignKey("establishment.id"), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("new", "in_progress", "completed", "cancelled", name="mc_status"),
        default="new",
    )
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("user.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, onupdate=datetime.utcnow)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    establishment: Mapped["Establishment"] = relationship(back_populates="master_classes")
    recipes_link: Mapped[List["MasterClassRecipe"]] = relationship(back_populates="master_class")

    def __repr__(self) -> str:
        return f"<MasterClass {self.name}>"


class MasterClassRecipe(Base):
    __tablename__ = "master_class_recipe"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    master_class_id: Mapped[int] = mapped_column(ForeignKey("master_class.id"), nullable=False)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    master_class: Mapped["MasterClass"] = relationship(back_populates="recipes_link")
    recipe: Mapped["Recipe"] = relationship()
