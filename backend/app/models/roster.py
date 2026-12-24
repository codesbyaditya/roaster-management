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
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class EmployeeAvailability(Base):
    __tablename__ = "employee_availability"
    __table_args__ = (
        Index("ix_emp_avail_emp_type", "employee_id", "entry_type"),
        Index("ix_emp_avail_date", "specific_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entry_type: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # weekly_off, comp_off, temporary_unavailability
    day_of_week: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )  # 0=Monday .. 6=Sunday
    specific_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    employee: Mapped["Employee"] = relationship(
        "Employee", back_populates="availability_entries"
    )


class Leave(Base):
    __tablename__ = "leaves"
    __table_args__ = (
        Index("ix_leaves_emp_dates", "employee_id", "start_date", "end_date"),
        Index("ix_leaves_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    leave_type: Mapped[str] = mapped_column(
        String(40), default="planned", nullable=False
    )  # planned, sick, casual, comp_off, temporary_unavailability
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False
    )  # pending, approved, rejected, cancelled
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    employee: Mapped["Employee"] = relationship("Employee", back_populates="leaves")


class PublicHoliday(Base):
    __tablename__ = "public_holidays"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    holiday_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    holiday_type: Mapped[str] = mapped_column(
        String(32), default="national", nullable=False
    )  # national, regional, company
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class RosterRun(Base):
    __tablename__ = "roster_runs"
    __table_args__ = (Index("ix_roster_runs_month_year", "year", "month"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    scope_type: Mapped[str] = mapped_column(
        String(24), default="company", nullable=False
    )  # company, pod
    pod_id: Mapped[int | None] = mapped_column(
        ForeignKey("pods.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default="generated", nullable=False
    )  # draft, generated, validated, pending_approval, approved, published, rejected, archived
    strategy: Mapped[str] = mapped_column(
        String(40), default="max_coverage", nullable=False
    )  # max_coverage, weekly_off_fairness, balanced_preferences
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    total_required_slots: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_covered_slots: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    coverage_percentage: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    conflict_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    gap_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    engine_used: Mapped[str] = mapped_column(
        String(64), default="ortools_cpsat", nullable=False
    )
    generated_by: Mapped[str] = mapped_column(String(120), default="Operations Manager", nullable=False)
    submitted_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    pod: Mapped["Pod | None"] = relationship("Pod")
    assignments: Mapped[list["RosterAssignment"]] = relationship(
        "RosterAssignment", back_populates="roster_run", cascade="all, delete-orphan"
    )
    conflicts: Mapped[list["RosterConflict"]] = relationship(
        "RosterConflict", back_populates="roster_run", cascade="all, delete-orphan"
    )


class RosterAssignment(Base):
    __tablename__ = "roster_assignments"
    __table_args__ = (
        Index("ix_roster_assign_run_date", "roster_run_id", "assignment_date"),
        Index("ix_roster_assign_run_emp", "roster_run_id", "employee_id"),
        Index("ix_roster_assign_run_brand", "roster_run_id", "brand_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    roster_run_id: Mapped[int] = mapped_column(
        ForeignKey("roster_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assignment_date: Mapped[date] = mapped_column(Date, nullable=False)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    brand_id: Mapped[int | None] = mapped_column(
        ForeignKey("brands.id", ondelete="SET NULL"), nullable=True
    )
    process_id: Mapped[int | None] = mapped_column(
        ForeignKey("processes.id", ondelete="SET NULL"), nullable=True
    )
    brand_process_id: Mapped[int | None] = mapped_column(
        ForeignKey("brand_processes.id", ondelete="SET NULL"), nullable=True
    )
    shift_status: Mapped[str] = mapped_column(
        String(32), default="working", nullable=False
    )  # working, weekly_off, leave, comp_off, holiday_off, unavailable
    hours: Mapped[float] = mapped_column(Float, default=8.0, nullable=False)
    is_manual_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    roster_run: Mapped["RosterRun"] = relationship("RosterRun", back_populates="assignments")
    employee: Mapped["Employee"] = relationship("Employee")
    brand: Mapped["Brand | None"] = relationship("Brand")
    process: Mapped["Process | None"] = relationship("Process")
    brand_process: Mapped["BrandProcess | None"] = relationship("BrandProcess")


class RosterConflict(Base):
    __tablename__ = "roster_conflicts"
    __table_args__ = (
        Index("ix_roster_conflicts_run_date", "roster_run_id", "conflict_date"),
        Index("ix_roster_conflicts_resolved", "is_resolved"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    roster_run_id: Mapped[int] = mapped_column(
        ForeignKey("roster_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conflict_date: Mapped[date] = mapped_column(Date, nullable=False)
    brand_id: Mapped[int | None] = mapped_column(
        ForeignKey("brands.id", ondelete="SET NULL"), nullable=True
    )
    process_id: Mapped[int | None] = mapped_column(
        ForeignKey("processes.id", ondelete="SET NULL"), nullable=True
    )
    brand_process_id: Mapped[int | None] = mapped_column(
        ForeignKey("brand_processes.id", ondelete="SET NULL"), nullable=True
    )
    employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id", ondelete="SET NULL"), nullable=True
    )
    conflict_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # coverage_gap, no_available_employee, understaffed, leave_conflict, weekly_off_conflict, comp_off_conflict, overlapping_responsibility, cross_brand_ripple, ineligible_assignment, preference_violation, no_backup_available, manual_edit_conflict, working_rule_change_impact
    category: Mapped[str] = mapped_column(
        String(40), default="coverage_gap", nullable=False
    )  # critical_conflict, coverage_gap, employee_conflict, preference_violation, warning
    severity: Mapped[str] = mapped_column(
        String(20), default="high", nullable=False
    )  # critical, high, medium, low
    blocks_publishing: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    required_staff: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    assigned_staff: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    ai_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    roster_run: Mapped["RosterRun"] = relationship("RosterRun", back_populates="conflicts")
    brand: Mapped["Brand | None"] = relationship("Brand")
    process: Mapped["Process | None"] = relationship("Process")
    employee: Mapped["Employee | None"] = relationship("Employee")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_entity", "entity_type", "entity_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(120), default="Operations Manager", nullable=False)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    previous_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(32), default="employee", nullable=False, index=True
    )  # operations_manager, pod_lead, employee
    employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    employee = relationship("Employee")


class AppNotification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_read", "is_read"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(
        String(40), default="roster", nullable=False
    )  # coverage_gap, conflict, leave, approval, published_change, availability
    severity: Mapped[str] = mapped_column(
        String(20), default="info", nullable=False
    )  # critical, warning, info, success
    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
