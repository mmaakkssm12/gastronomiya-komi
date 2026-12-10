from __future__ import annotations

from datetime import datetime
from typing import Optional, List

from sqlalchemy import String, Text, ForeignKey, DateTime, Enum, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Dish(Base):
    __tablename__ = "dish"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    national_cuisine: Mapped[Optional[str]] = mapped_column(String(80), default="коми")
    description: Mapped[Optional[str]] = mapped_column(Text)
    is_traditional: Mapped[bool] = mapped_column(Boolean, default=True)
    establishment_id: Mapped[int] = mapped_column(ForeignKey("establishment.id"), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("draft", "published", "archived", name="dish_status"),
        default="published",
    )
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("user.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, onupdate=datetime.utcnow)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    establishment: Mapped["Establishment"] = relationship(back_populates="dishes")
    recipes: Mapped[List["Recipe"]] = relationship(back_populates="dish")

    def __repr__(self) -> str:
        return f"<Dish {self.name}>"
