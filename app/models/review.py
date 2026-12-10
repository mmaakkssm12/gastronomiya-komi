from __future__ import annotations

from datetime import datetime, date
from typing import Optional

from sqlalchemy import String, Text, ForeignKey, DateTime, Enum, Integer, Date
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Review(Base):
    __tablename__ = "review"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-5
    review_date: Mapped[date] = mapped_column(Date, nullable=False)
    author_name: Mapped[str] = mapped_column(String(100), nullable=False)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("user.id"))
    establishment_id: Mapped[int] = mapped_column(ForeignKey("establishment.id"), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("pending", "approved", "rejected", name="review_status"),
        default="pending",
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, onupdate=datetime.utcnow)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    establishment: Mapped["Establishment"] = relationship(back_populates="reviews")
    user: Mapped[Optional["User"]] = relationship()

    def __repr__(self) -> str:
        return f"<Review {self.rating}★ by {self.author_name}>"
