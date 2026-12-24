from datetime import date, datetime
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

# Relational many-to-many table for employee eligible processes
employee_eligible_processes = Table(
    "employee_eligible_processes",
    Base.metadata,
    Column("employee_id", ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True),
    Column("process_id", ForeignKey("processes.id", ondelete="CASCADE"), primary_key=True),
    Index("ix_emp_eligible_proc_emp", "employee_id"),
    Index("ix_emp_eligible_proc_proc", "process_id"),
)


class Pod(Base):
    __tablename__ = "pods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    lead_employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id", ondelete="SET NULL", use_alter=True, name="fk_pods_lead_employee"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    employees: Mapped[list["Employee"]] = relationship(
        "Employee",
        back_populates="pod",
        foreign_keys="Employee.pod_id",
    )
    lead_employee: Mapped["Employee | None"] = relationship(
        "Employee",
        foreign_keys=[lead_employee_id],
        post_update=True,
    )
    brands: Mapped[list["Brand"]] = relationship("Brand", back_populates="pod")


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    employee_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    designation: Mapped[str] = mapped_column(String(100), nullable=False)
    pod_id: Mapped[int | None] = mapped_column(
        ForeignKey("pods.id", ondelete="SET NULL"), nullable=True, index=True
    )
    joining_date: Mapped[date] = mapped_column(Date, nullable=False)
    employment_status: Mapped[str] = mapped_column(
        String(32), default="active", nullable=False, index=True
    )  # active, inactive, on_notice
    workload_limit: Mapped[int] = mapped_column(
        Integer, default=48, nullable=False
    )  # max weekly working hours
    max_consecutive_days: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    weekly_off_preference: Mapped[str] = mapped_column(
        String(20), default="sunday", nullable=False
    )  # monday..sunday
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    pod: Mapped["Pod | None"] = relationship(
        "Pod", back_populates="employees", foreign_keys=[pod_id]
    )
    eligible_processes: Mapped[list["Process"]] = relationship(
        "Process",
        secondary=employee_eligible_processes,
        back_populates="eligible_employees",
    )
    assignments: Mapped[list["Assignment"]] = relationship(
        "Assignment", back_populates="employee", cascade="all, delete-orphan"
    )
    availability_entries: Mapped[list["EmployeeAvailability"]] = relationship(
        "EmployeeAvailability", back_populates="employee", cascade="all, delete-orphan"
    )
    leaves: Mapped[list["Leave"]] = relationship(
        "Leave", back_populates="employee", cascade="all, delete-orphan"
    )
