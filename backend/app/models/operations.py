from datetime import date, datetime
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.organization import employee_eligible_processes


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    client_name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    pod_id: Mapped[int | None] = mapped_column(
        ForeignKey("pods.id", ondelete="SET NULL"), nullable=True, index=True
    )
    operational_status: Mapped[str] = mapped_column(
        String(32), default="active", nullable=False, index=True
    )  # active, paused, onboarding, inactive
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    pod: Mapped["Pod | None"] = relationship("Pod", back_populates="brands")
    brand_processes: Mapped[list["BrandProcess"]] = relationship(
        "BrandProcess", back_populates="brand", cascade="all, delete-orphan"
    )
    assignments: Mapped[list["Assignment"]] = relationship(
        "Assignment", back_populates="brand", cascade="all, delete-orphan"
    )


class Process(Base):
    __tablename__ = "processes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    brand_processes: Mapped[list["BrandProcess"]] = relationship(
        "BrandProcess", back_populates="process", cascade="all, delete-orphan"
    )
    eligible_employees: Mapped[list["Employee"]] = relationship(
        "Employee",
        secondary=employee_eligible_processes,
        back_populates="eligible_processes",
    )


class BrandProcess(Base):
    __tablename__ = "brand_processes"
    __table_args__ = (
        UniqueConstraint("brand_id", "process_id", name="uq_brand_process"),
        Index("ix_brand_processes_brand_proc", "brand_id", "process_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    process_id: Mapped[int] = mapped_column(
        ForeignKey("processes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    brand: Mapped["Brand"] = relationship("Brand", back_populates="brand_processes")
    process: Mapped["Process"] = relationship("Process", back_populates="brand_processes")
    working_rule: Mapped["WorkingRule | None"] = relationship(
        "WorkingRule", back_populates="brand_process", uselist=False, cascade="all, delete-orphan"
    )
    assignments: Mapped[list["Assignment"]] = relationship(
        "Assignment", back_populates="brand_process", cascade="all, delete-orphan"
    )


class WorkingRule(Base):
    __tablename__ = "working_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    brand_process_id: Mapped[int] = mapped_column(
        ForeignKey("brand_processes.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    operating_mode: Mapped[str] = mapped_column(
        String(40), default="daily_except_holidays", nullable=False
    )  # 365_days, daily_except_holidays, mon_sat_no_holidays, mon_fri_no_holidays, custom
    works_mon: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    works_tue: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    works_wed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    works_thu: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    works_fri: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    works_sat: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    works_sun: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sunday_policy: Mapped[str] = mapped_column(
        String(32), default="working", nullable=False
    )  # working, off, reduced
    public_holiday_policy: Mapped[str] = mapped_column(
        String(32), default="off", nullable=False
    )  # working, off, optional
    min_staffing: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_staffing: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    sunday_min_staffing: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weekday_staffing_overrides: Mapped[str | None] = mapped_column(Text, nullable=True)
    required_working_hours: Mapped[float] = mapped_column(Float, default=8.0, nullable=False)
    shift_window: Mapped[str] = mapped_column(String(50), default="09:00-18:00", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    brand_process: Mapped["BrandProcess"] = relationship(
        "BrandProcess", back_populates="working_rule"
    )


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        UniqueConstraint("employee_id", "brand_process_id", name="uq_employee_brand_process"),
        Index("ix_assignments_emp_brand_proc", "employee_id", "brand_id", "process_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    process_id: Mapped[int] = mapped_column(
        ForeignKey("processes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    brand_process_id: Mapped[int] = mapped_column(
        ForeignKey("brand_processes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assignment_role: Mapped[str] = mapped_column(
        String(32), default="primary", nullable=False
    )  # primary, backup, shared
    allocation_percentage: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    employee: Mapped["Employee"] = relationship("Employee", back_populates="assignments")
    brand: Mapped["Brand"] = relationship("Brand", back_populates="assignments")
    process: Mapped["Process"] = relationship("Process")
    brand_process: Mapped["BrandProcess"] = relationship(
        "BrandProcess", back_populates="assignments"
    )
