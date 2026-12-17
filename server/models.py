from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("file_sha256", name="uq_invoices_file_sha256"),
        UniqueConstraint("business_key", name="uq_invoices_business_key"),
        Index("ix_invoices_date_status", "invoice_date", "status"),
        Index("ix_invoices_vendor_name", "vendor_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    invoice_number: Mapped[str | None] = mapped_column(String(191))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    invoice_date_text: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    vendor_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    vendor_address: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    vendor_tax_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    customer_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    customer_address: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    customer_tax_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    subtotal: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    tax_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="Needs Review", nullable=False)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    review_reasons: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    validation: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    raw_ocr_text: Mapped[str] = mapped_column(
        Text().with_variant(mysql.LONGTEXT(), "mysql"), default="", nullable=False
    )
    extraction_method: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    file_sha256: Mapped[str | None] = mapped_column(String(64))
    business_key: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    items: Mapped[list["InvoiceItem"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="InvoiceItem.position"
    )
    jobs: Mapped[list["ProcessingJob"]] = relationship(back_populates="invoice")


class InvoiceItem(Base):
    __tablename__ = "invoice_items"
    __table_args__ = (Index("ix_invoice_items_invoice_position", "invoice_id", "position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    item_name: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(15, 3))
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))

    invoice: Mapped[Invoice] = relationship(back_populates="items")


class InvoiceValidation(Base):
    __tablename__ = "invoice_validations"

    invoice_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("invoices.id", ondelete="CASCADE"), primary_key=True
    )
    missing_or_uncertain_fields: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    amounts_consistent: Mapped[bool | None] = mapped_column(Boolean)
    item_totals_consistent: Mapped[bool | None] = mapped_column(Boolean)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    invoice: Mapped[Invoice] = relationship()


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        Index("ix_processing_jobs_status_created", "status", "created_at"),
        UniqueConstraint("source_sha256", name="uq_processing_jobs_source_sha256"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    invoice_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("invoices.id", ondelete="SET NULL")
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    process_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    invoice: Mapped[Invoice | None] = relationship(back_populates="jobs")
