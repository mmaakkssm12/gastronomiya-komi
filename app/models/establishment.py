from __future__ import annotations

from datetime import datetime
from typing import Optional, List
from decimal import Decimal

from sqlalchemy import String, Text, ForeignKey, DateTime, Enum, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Establishment(Base):
    __tablename__ = "establishment"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(30))
    latitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    osm_id: Mapped[Optional[str]] = mapped_column(String(40))
    twogis_id: Mapped[Optional[str]] = mapped_column(String(40))
    description: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        Enum("draft", "published", "archived", name="est_status"),
        default="published",
    )
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("user.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, onupdate=datetime.utcnow)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    dishes: Mapped[List["Dish"]] = relationship(back_populates="establishment")
    reviews: Mapped[List["Review"]] = relationship(back_populates="establishment")
    master_classes: Mapped[List["MasterClass"]] = relationship(back_populates="establishment")

    def __repr__(self) -> str:
        return f"<Establishment {self.name}>"
