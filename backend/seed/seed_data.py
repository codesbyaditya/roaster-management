from datetime import date, datetime, timedelta, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.base import Base
from app.database.session import SessionLocal, engine
from app.models import (
    Assignment,
    AuditLog,
    Brand,
    BrandProcess,
    Employee,
    EmployeeAvailability,
    Leave,
    Pod,
    Process,
    PublicHoliday,
    User,
    WorkingRule,
)
from app.scheduling.engine import generate_monthly_roster
from app.utils.audit import record_audit
from app.utils.security import hash_password

WEEKDAY_NUM = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def _make_rule(bp_id: int, mode: str, min_staff: int = 1, max_staff: int = 2, hours: float = 8.0) -> WorkingRule:
    if mode == "365_days":
        return WorkingRule(
            brand_process_id=bp_id,
            operating_mode="365_days",
            works_mon=True,
            works_tue=True,
            works_wed=True,
            works_thu=True,
            works_fri=True,
            works_sat=True,
            works_sun=True,
            sunday_policy="working",
            public_holiday_policy="working",
            min_staffing=min_staff,
            max_staffing=max_staff,
            required_working_hours=hours,
            shift_window="09:00-18:00",
        )
    if mode == "daily_except_holidays":
        return WorkingRule(
            brand_process_id=bp_id,
            operating_mode="daily_except_holidays",
            works_mon=True,
            works_tue=True,
            works_wed=True,
            works_thu=True,
            works_fri=True,
            works_sat=True,
            works_sun=True,
            sunday_policy="working",
            public_holiday_policy="off",
            min_staffing=min_staff,
            max_staffing=max_staff,
            required_working_hours=hours,
            shift_window="09:00-18:00",
        )
    if mode == "mon_fri_no_holidays":
        return WorkingRule(
            brand_process_id=bp_id,
            operating_mode="mon_fri_no_holidays",
            works_mon=True,
            works_tue=True,
            works_wed=True,
            works_thu=True,
            works_fri=True,
            works_sat=False,
            works_sun=False,
            sunday_policy="off",
            public_holiday_policy="off",
            min_staffing=min_staff,
            max_staffing=max_staff,
            required_working_hours=hours,
            shift_window="10:00-19:00",
        )
    # Default: mon_sat_no_holidays (Sundays and public holidays off)
    return WorkingRule(
        brand_process_id=bp_id,
        operating_mode="mon_sat_no_holidays",
        works_mon=True,
        works_tue=True,
        works_wed=True,
        works_thu=True,
        works_fri=True,
        works_sat=True,
        works_sun=False,
        sunday_policy="off",
        public_holiday_policy="off",
        min_staffing=min_staff,
        max_staffing=max_staff,
        required_working_hours=hours,
        shift_window="09:30-18:30",
    )


def reset_and_seed(db: Session | None = None, generate_initial_roster: bool = True) -> dict:
    owns_session = db is None
    Base.metadata.create_all(bind=engine)
    if db is None:
        db = SessionLocal()

    try:
        # Clear all rows in safe reverse dependency order without dropping Alembic-managed tables/constraints
        db.query(Pod).update({Pod.lead_employee_id: None})
        db.flush()
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()

        # 1. Processes
        proc_specs = [
            ("Customer Support", "CS", "Omnichannel customer queries, tickets, and order assistance"),
            ("Abandoned Cart Conversion", "ACC", "Proactive outreach to recover abandoned checkouts"),
            ("Retention", "RET", "Repeat purchase campaigns, VIP care, and churn prevention"),
            ("Non-Delivery Report", "NDR", "Logistics exception handling and re-attempt coordination"),
        ]
        processes: dict[str, Process] = {}
        for name, code, desc in proc_specs:
            p = Process(name=name, code=code, description=desc, is_active=True)
            db.add(p)
            processes[code] = p
        db.flush()

        # 2. Pods
        pod_specs = [
            ("Pod Alpha", "POD-A", "Apparel, Lifestyle & D2C Fashion Brands"),
            ("Pod Beta", "POD-B", "Beauty, Skincare & Wellness Brands"),
            ("Pod Gamma", "POD-C", "Electronics, Gadgets & Home Living"),
            ("Pod Delta", "POD-D", "Food, Nutrition & Specialty Commerce"),
        ]
        pods: dict[str, Pod] = {}
        for name, code, desc in pod_specs:
            pod = Pod(name=name, code=code, description=desc, is_active=True)
            db.add(pod)
            pods[code] = pod
        db.flush()

        # 3. Employees (32 employees across 4 pods, 4 pod leads)
        emp_specs = [
            # Pod Alpha (8 employees)
            ("EMP-001", "Aditya Pulipati", "aditya.pulipati@rosteriq.io", "+91-98201-11001", "Pod Lead - CX", "POD-A", "sunday", ["CS", "ACC", "RET", "NDR"]),
            ("EMP-002", "Priya Nair", "priya.nair@rosteriq.io", "+91-98201-11002", "Senior Brand Specialist", "POD-A", "sunday", ["CS", "ACC", "NDR"]),
            ("EMP-003", "Rohan Kulkarni", "rohan.kulkarni@rosteriq.io", "+91-98201-11003", "Brand Specialist", "POD-A", "monday", ["CS", "ACC", "RET"]),
            ("EMP-004", "Sneha Iyer", "sneha.iyer@rosteriq.io", "+91-98201-11004", "Brand Specialist", "POD-A", "sunday", ["CS", "NDR"]),
            ("EMP-005", "Vikram Joshi", "vikram.joshi@rosteriq.io", "+91-98201-11005", "CX Associate", "POD-A", "wednesday", ["CS", "ACC", "NDR"]),
            ("EMP-006", "Ananya Deshmukh", "ananya.deshmukh@rosteriq.io", "+91-98201-11006", "Retention Specialist", "POD-A", "sunday", ["CS", "RET", "ACC"]),
            ("EMP-007", "Karan Malhotra", "karan.malhotra@rosteriq.io", "+91-98201-11007", "Operations Backup Specialist", "POD-A", "thursday", ["CS", "ACC", "RET", "NDR"]),
            ("EMP-008", "Meera Krishnan", "meera.krishnan@rosteriq.io", "+91-98201-11008", "CX Associate", "POD-A", "wednesday", ["CS", "NDR"]),
            # Pod Beta (8 employees)
            ("EMP-009", "Devika Rao", "devika.rao@rosteriq.io", "+91-98201-11009", "Pod Lead - CX", "POD-B", "monday", ["CS", "ACC", "RET", "NDR"]),
            ("EMP-010", "Siddharth Verma", "siddharth.verma@rosteriq.io", "+91-98201-11010", "Senior Brand Specialist", "POD-B", "friday", ["CS", "ACC", "RET"]),
            ("EMP-011", "Neha Gupta", "neha.gupta@rosteriq.io", "+91-98201-11011", "Brand Specialist", "POD-B", "sunday", ["CS", "NDR", "ACC"]),
            ("EMP-012", "Arjun Bansal", "arjun.bansal@rosteriq.io", "+91-98201-11012", "CX Associate", "POD-B", "sunday", ["CS", "ACC", "NDR"]),
            ("EMP-013", "Ritika Sharma", "ritika.sharma@rosteriq.io", "+91-98201-11013", "Conversion Specialist", "POD-B", "sunday", ["ACC", "RET", "CS"]),
            ("EMP-014", "Kabir Saxena", "kabir.saxena@rosteriq.io", "+91-98201-11014", "Logistics & NDR Specialist", "POD-B", "sunday", ["NDR", "CS"]),
            ("EMP-015", "Pooja Menon", "pooja.menon@rosteriq.io", "+91-98201-11015", "Brand Specialist", "POD-B", "sunday", ["CS", "RET"]),
            ("EMP-016", "Aditya Kapoor", "aditya.kapoor@rosteriq.io", "+91-98201-11016", "Float CX Associate", "POD-B", "wednesday", ["CS", "ACC", "RET", "NDR"]),
            # Pod Gamma (8 employees)
            ("EMP-017", "Nikhil Chatterjee", "nikhil.chatterjee@rosteriq.io", "+91-98201-11017", "Pod Lead - CX", "POD-C", "sunday", ["CS", "ACC", "RET", "NDR"]),
            ("EMP-018", "Tanvi Kulkarni", "tanvi.kulkarni@rosteriq.io", "+91-98201-11018", "Senior Brand Specialist", "POD-C", "sunday", ["CS", "ACC", "NDR"]),
            ("EMP-019", "Harshvardhan Patel", "harsh.patel@rosteriq.io", "+91-98201-11019", "Brand Specialist", "POD-C", "sunday", ["CS", "ACC", "NDR"]),
            ("EMP-020", "Ishita Sen", "ishita.sen@rosteriq.io", "+91-98201-11020", "CX Associate", "POD-C", "sunday", ["CS", "ACC", "RET"]),
            ("EMP-021", "Manish Tiwari", "manish.tiwari@rosteriq.io", "+91-98201-11021", "CX Associate", "POD-C", "friday", ["CS", "NDR"]),
            ("EMP-022", "Shruti Hegde", "shruti.hegde@rosteriq.io", "+91-98201-11022", "Retention Specialist", "POD-C", "sunday", ["RET", "CS"]),
            ("EMP-023", "Yashwant Reddy", "yashwant.reddy@rosteriq.io", "+91-98201-11023", "Brand Specialist", "POD-C", "saturday", ["CS", "ACC", "NDR"]),
            ("EMP-024", "Divya Pillai", "divya.pillai@rosteriq.io", "+91-98201-11024", "Operations Backup Specialist", "POD-C", "tuesday", ["CS", "ACC", "RET", "NDR"]),
            # Pod Delta (8 employees)
            ("EMP-025", "Raghavendra Rao", "raghav.rao@rosteriq.io", "+91-98201-11025", "Pod Lead - CX", "POD-D", "sunday", ["CS", "ACC", "RET", "NDR"]),
            ("EMP-026", "Simran Kaur", "simran.kaur@rosteriq.io", "+91-98201-11026", "Senior Brand Specialist", "POD-D", "sunday", ["CS", "ACC", "RET"]),
            ("EMP-027", "Pranav Gokhale", "pranav.gokhale@rosteriq.io", "+91-98201-11027", "CX Associate", "POD-D", "sunday", ["CS", "NDR"]),
            ("EMP-028", "Nandini Bose", "nandini.bose@rosteriq.io", "+91-98201-11028", "CX Associate", "POD-D", "wednesday", ["CS", "ACC"]),
            ("EMP-029", "Kunal Bhardwaj", "kunal.bhardwaj@rosteriq.io", "+91-98201-11029", "Retention Specialist", "POD-D", "thursday", ["RET", "ACC", "CS"]),
            ("EMP-030", "Aishwarya Sood", "aishwarya.sood@rosteriq.io", "+91-98201-11030", "NDR Specialist", "POD-D", "friday", ["NDR", "CS"]),
            ("EMP-031", "Varun Nambiar", "varun.nambiar@rosteriq.io", "+91-98201-11031", "Brand Specialist", "POD-D", "sunday", ["CS", "ACC", "NDR"]),
            ("EMP-032", "Zoya Merchant", "zoya.merchant@rosteriq.io", "+91-98201-11032", "Float CX Associate", "POD-D", "saturday", ["CS", "ACC", "RET", "NDR"]),
        ]

        employees: dict[str, Employee] = {}
        for idx, (code, name, email, phone, desig, pod_code, pref_off, elig_codes) in enumerate(emp_specs):
            emp = Employee(
                employee_code=code,
                full_name=name,
                email=email,
                phone=phone,
                designation=desig,
                pod_id=pods[pod_code].id,
                joining_date=date(2025, 1 + (idx % 10), 1 + (idx % 20)),
                employment_status="active",
                workload_limit=48,
                max_consecutive_days=6,
                weekly_off_preference=pref_off,
                eligible_processes=[processes[c] for c in elig_codes],
            )
            db.add(emp)
            employees[code] = emp
        db.flush()

        # Assign pod leads
        pods["POD-A"].lead_employee_id = employees["EMP-001"].id
        pods["POD-B"].lead_employee_id = employees["EMP-009"].id
        pods["POD-C"].lead_employee_id = employees["EMP-017"].id
        pods["POD-D"].lead_employee_id = employees["EMP-025"].id

        # Configure explicit weekly-off availability rows for employees with fixed weekly offs
        # (So weekly offs are modeled both as hard rules for fixed-off staff and preferences)
        for code, emp in employees.items():
            # Give every employee except dedicated 365-day single-owner experiments or give all a configured weekly off?
            # Setting fixed weekly off for all employees means single-resource 365-day brands WITHOUT backup
            # will cleanly show coverage gaps on that weekly off day, while single-resource brands WITH a pod backup
            # or Mon-Sat schedules achieve 100% coverage!
            dow = WEEKDAY_NUM[emp.weekly_off_preference]
            db.add(
                EmployeeAvailability(
                    employee_id=emp.id,
                    entry_type="weekly_off",
                    day_of_week=dow,
                    is_available=False,
                    reason=f"Configured weekly off ({emp.weekly_off_preference.title()})",
                    is_active=True,
                )
            )

        # 4. Brands (16 brands: 13 single-resource ~81%, 3 multi-resource ~19%)
        # Format: (code, name, client_name, pod_code, desc, [(proc_code, mode, min_staff, max_staff)])
        brand_specs = [
            # 13 Single-Resource Brands
            ("BRD-01", "Kora Wear", "Kora Apparel Pvt Ltd", "POD-A", "D2C sustainable fashion & streetwear", [
                ("CS", "mon_sat_no_holidays", 1, 1),
                ("ACC", "mon_sat_no_holidays", 1, 1),
                ("NDR", "mon_fri_no_holidays", 1, 1),
            ]),
            ("BRD-02", "Loom & Thread", "LoomCraft Retail", "POD-A", "Handloom ethnic wear D2C storefront", [
                ("CS", "365_days", 1, 1),
                ("ACC", "daily_except_holidays", 1, 1),
            ]),
            ("BRD-03", "StrideX Footwear", "StrideX Athleisure", "POD-A", "Performance running & lifestyle sneakers", [
                ("CS", "mon_sat_no_holidays", 1, 1),
                ("NDR", "mon_sat_no_holidays", 1, 1),
            ]),
            ("BRD-04", "Solstice Eyewear", "Solstice Optics", "POD-A", "Prescription & polarized eyewear", [
                ("CS", "mon_sat_no_holidays", 1, 1),
                ("RET", "mon_fri_no_holidays", 1, 1),
            ]),
            ("BRD-05", "GlowAlchemy", "Alchemy Botanics", "POD-B", "Clean skincare & serums", [
                ("CS", "365_days", 1, 1),
                ("ACC", "mon_sat_no_holidays", 1, 1),
            ]),
            ("BRD-06", "PureVeda Herbs", "Veda Wellness Co", "POD-B", "Ayurvedic personal care", [
                ("CS", "mon_sat_no_holidays", 1, 1),
                ("NDR", "mon_sat_no_holidays", 1, 1),
            ]),
            ("BRD-07", "SilkPetal Cosmetics", "SilkPetal Labs", "POD-B", "Color cosmetics & lip care", [
                ("CS", "mon_sat_no_holidays", 1, 1),
                ("RET", "mon_fri_no_holidays", 1, 1),
            ]),
            ("BRD-08", "VoltEdge Audio", "VoltEdge Acoustics", "POD-C", "Wireless earbuds & gaming audio", [
                ("CS", "mon_sat_no_holidays", 1, 1),
                ("NDR", "mon_sat_no_holidays", 1, 1),
            ]),
            ("BRD-09", "PixelNest SmartHome", "PixelNest IoT", "POD-C", "Smart lighting & home security", [
                ("CS", "365_days", 1, 1),
                ("ACC", "daily_except_holidays", 1, 1),
            ]),
            ("BRD-10", "GearCraft Carry", "GearCraft Bags", "POD-C", "Tech backpacks & travel organizers", [
                ("CS", "mon_sat_no_holidays", 1, 1),
                ("RET", "mon_fri_no_holidays", 1, 1),
            ]),
            ("BRD-11", "BeanTheory Coffee", "BeanTheory Roasters", "POD-D", "Specialty single-origin coffee", [
                ("CS", "mon_sat_no_holidays", 1, 1),
                ("ACC", "mon_sat_no_holidays", 1, 1),
            ]),
            ("BRD-12", "NutriBite Snacks", "NutriBite Foods", "POD-D", "High-protein clean snack bars", [
                ("CS", "mon_sat_no_holidays", 1, 1),
                ("NDR", "mon_sat_no_holidays", 1, 1),
            ]),
            ("BRD-13", "TerraBrew Tea", "TerraLeaf Estates", "POD-D", "Artisanal loose-leaf teas", [
                ("CS", "mon_sat_no_holidays", 1, 1),
                ("RET", "mon_fri_no_holidays", 1, 1),
            ]),
            # 3 Multi-Resource Brands
            ("BRD-14", "VelvetAura Beauty", "VelvetAura Luxury", "POD-B", "Flagship luxury beauty brand with process specialists", [
                ("CS", "365_days", 1, 2),
                ("ACC", "daily_except_holidays", 1, 2),
                ("NDR", "mon_sat_no_holidays", 1, 1),
            ]),
            ("BRD-15", "ApexFit Nutrition", "ApexFit Health", "POD-D", "High-volume sports supplements (shared CS queue)", [
                ("CS", "365_days", 2, 3),
                ("ACC", "daily_except_holidays", 1, 2),
                ("RET", "mon_fri_no_holidays", 1, 1),
            ]),
            ("BRD-16", "UrbanCrate Living", "UrbanCrate Home", "POD-C", "Modern home decor & furniture", [
                ("CS", "365_days", 1, 2),
                ("ACC", "mon_sat_no_holidays", 1, 1),
                ("NDR", "mon_sat_no_holidays", 1, 1),
            ]),
        ]

        bp_lookup: dict[tuple[str, str], BrandProcess] = {}
        brands: dict[str, Brand] = {}
        for b_code, b_name, client_name, pod_code, desc, proc_list in brand_specs:
            b = Brand(
                code=b_code,
                name=b_name,
                client_name=client_name,
                description=desc,
                pod_id=pods[pod_code].id,
                operational_status="active",
            )
            db.add(b)
            db.flush()
            brands[b_code] = b

            for p_code, mode, min_s, max_s in proc_list:
                bp = BrandProcess(
                    brand_id=b.id,
                    process_id=processes[p_code].id,
                    is_active=True,
                )
                db.add(bp)
                db.flush()
                db.add(_make_rule(bp.id, mode, min_staff=min_s, max_staff=max_s))
                bp_lookup[(b_code, p_code)] = bp
        db.flush()

        # 5. Assignments
        # Single-resource brands (BRD-01 .. BRD-13):
        single_assignments = [
            ("EMP-002", "BRD-01", ["CS", "ACC", "NDR"], "primary", 100),
            # BRD-02 (Loom & Thread, 365-day CS) has EMP-003 primary + EMP-007 backup so Sunday/Monday off is covered!
            ("EMP-003", "BRD-02", ["CS", "ACC"], "primary", 100),
            ("EMP-007", "BRD-02", ["CS", "ACC"], "backup", 100),
            # BRD-03 (StrideX) has EMP-004 primary (no backup on purpose -> demonstrates gap on Tuesday off / leave!)
            ("EMP-004", "BRD-03", ["CS", "NDR"], "primary", 100),
            # Multi-brand employee EMP-006 handles BRD-04 (50%) + BRD-01 RET backup? Let's give EMP-006 BRD-04 (50%) and EMP-005 BRD-01? No, EMP-006 covers BRD-04 (100%)
            ("EMP-006", "BRD-04", ["CS", "RET"], "primary", 100),
            # BRD-05 (GlowAlchemy, 365-day CS) has EMP-011 primary + EMP-016 backup
            ("EMP-011", "BRD-05", ["CS", "ACC"], "primary", 100),
            ("EMP-016", "BRD-05", ["CS", "ACC"], "backup", 100),
            ("EMP-012", "BRD-06", ["CS", "NDR"], "primary", 100),
            ("EMP-015", "BRD-07", ["CS", "RET"], "primary", 100),
            ("EMP-018", "BRD-08", ["CS", "NDR"], "primary", 100),
            # BRD-09 (PixelNest 365-day) has EMP-019 primary (no backup -> demonstrates Sunday/Monday gap!)
            ("EMP-019", "BRD-09", ["CS", "ACC"], "primary", 100),
            ("EMP-020", "BRD-10", ["CS", "RET"], "primary", 100),
            # Multi-brand employee EMP-026 handles BRD-11 (50%) and BRD-13 (50%)!
            ("EMP-026", "BRD-11", ["CS", "ACC"], "primary", 50),
            ("EMP-026", "BRD-13", ["CS", "RET"], "primary", 50),
            ("EMP-027", "BRD-12", ["CS", "NDR"], "primary", 100),
        ]

        for emp_code, b_code, p_codes, role, alloc in single_assignments:
            emp = employees[emp_code]
            b = brands[b_code]
            for p_code in p_codes:
                bp = bp_lookup[(b_code, p_code)]
                db.add(
                    Assignment(
                        employee_id=emp.id,
                        brand_id=b.id,
                        process_id=processes[p_code].id,
                        brand_process_id=bp.id,
                        assignment_role=role,
                        allocation_percentage=alloc,
                        is_active=True,
                    )
                )

        # Multi-resource Brand 14: VelvetAura Beauty (different employees handle different processes + backup)
        multi_assignments = [
            ("EMP-010", "BRD-14", "CS", "primary", 100),
            ("EMP-009", "BRD-14", "CS", "backup", 50),
            ("EMP-013", "BRD-14", "ACC", "primary", 100),
            ("EMP-014", "BRD-14", "NDR", "primary", 100),
            # Multi-resource Brand 15: ApexFit Nutrition (multiple employees share CS min_staffing=2)
            ("EMP-028", "BRD-15", "CS", "shared", 100),
            ("EMP-031", "BRD-15", "CS", "shared", 100),
            ("EMP-032", "BRD-15", "CS", "backup", 100),
            ("EMP-029", "BRD-15", "ACC", "primary", 50),
            ("EMP-029", "BRD-15", "RET", "primary", 50),
            ("EMP-030", "BRD-15", "CS", "backup", 50),
            # Multi-resource Brand 16: UrbanCrate Living (2-3 employees)
            ("EMP-021", "BRD-16", "CS", "shared", 100),
            ("EMP-023", "BRD-16", "CS", "shared", 100),
            ("EMP-024", "BRD-16", "ACC", "primary", 50),
            ("EMP-024", "BRD-16", "NDR", "primary", 50),
            # Additional float/cross-coverage assignments in Pod A
            ("EMP-005", "BRD-01", "CS", "backup", 100),
            # Note: BRD-03 (StrideX) intentionally has ONLY EMP-004 so sole-employee-unavailable scenario is clearly demonstrable!
        ]
        for emp_code, b_code, p_code, role, alloc in multi_assignments:
            emp = employees[emp_code]
            b = brands[b_code]
            bp = bp_lookup[(b_code, p_code)]
            db.add(
                Assignment(
                    employee_id=emp.id,
                    brand_id=b.id,
                    process_id=processes[p_code].id,
                    brand_process_id=bp.id,
                    assignment_role=role,
                    allocation_percentage=alloc,
                    is_active=True,
                )
            )
        db.flush()

        # 6. Public Holidays (Dec 2026 & Jan 2027)
        today = date.today()
        cur_year, cur_month = today.year, today.month
        holidays_data = [
            ("Christmas Day", date(2026, 12, 25), "national", "National public holiday"),
            ("Year-End Company Holiday", date(2026, 12, 31), "company", "Optional/company year-end holiday"),
            ("New Year's Day", date(2027, 1, 1), "national", "New Year's Day holiday"),
            ("Republic Day", date(2027, 1, 26), "national", "National holiday"),
        ]
        for h_name, h_date, h_type, h_desc in holidays_data:
            db.add(
                PublicHoliday(
                    name=h_name,
                    holiday_date=h_date,
                    holiday_type=h_type,
                    description=h_desc,
                    is_active=True,
                )
            )

        # 7. Leaves & Comp-Offs / Temp Unavailability
        leaves_data = [
            ("EMP-002", "planned", date(cur_year, cur_month, 23), date(cur_year, cur_month, 24), "approved", "Family wedding travel"),
            ("EMP-004", "sick", date(cur_year, cur_month, 26), date(cur_year, cur_month, 27), "approved", "Medical rest"),
            ("EMP-013", "planned", date(cur_year, cur_month, 28), date(cur_year, cur_month, 30), "approved", "Year-end vacation"),
            ("EMP-018", "casual", date(cur_year, cur_month, 24), date(cur_year, cur_month, 24), "pending", "Personal appointment"),
            ("EMP-026", "planned", date(cur_year, cur_month, 29), date(cur_year, cur_month, 30), "pending", "Year-end break request"),
            ("EMP-031", "comp_off", date(cur_year, cur_month, 26), date(cur_year, cur_month, 26), "approved", "Comp-off for extra weekend coverage"),
            ("EMP-012", "casual", date(cur_year, cur_month, 18), date(cur_year, cur_month, 19), "rejected", "Peak sale event - declined"),
        ]
        for emp_code, l_type, s_date, e_date, l_status, reason in leaves_data:
            db.add(
                Leave(
                    employee_id=employees[emp_code].id,
                    leave_type=l_type,
                    start_date=s_date,
                    end_date=e_date,
                    status=l_status,
                    reason=reason,
                    reviewed_by="Aditya Pulipati" if l_status in ("approved", "rejected") else None,
                    reviewed_at=datetime.now(timezone.utc) if l_status in ("approved", "rejected") else None,
                )
            )

        db.add(
            EmployeeAvailability(
                employee_id=employees["EMP-022"].id,
                entry_type="temporary_unavailability",
                specific_date=date(cur_year, cur_month, 27),
                is_available=False,
                reason="Training workshop",
                is_active=True,
            )
        )

        # 8. Seed User Accounts (Operations Manager, 4 Pod Leads, 28 Employees)
        db.add(
            User(
                email="manager@rosteriq.io",
                full_name="Operations Manager",
                password_hash=hash_password("RosterIQ@2026"),
                role="operations_manager",
                employee_id=None,
                is_active=True,
            )
        )
        lead_codes = {"EMP-001", "EMP-009", "EMP-017", "EMP-025"}
        for code, emp in employees.items():
            is_lead = code in lead_codes
            db.add(
                User(
                    email=emp.email.lower(),
                    full_name=emp.full_name,
                    password_hash=hash_password("PodLead@2026" if is_lead else "Employee@2026"),
                    role="pod_lead" if is_lead else "employee",
                    employee_id=emp.id,
                    is_active=True,
                )
            )

        record_audit(
            db=db,
            entity_type="system",
            action="seed",
            actor="Seed Script",
            summary="Seeded 32 employees, 4 pods, 16 brands, 4 processes, holidays, and leaves",
        )
        db.commit()

        roster_run = None
        if generate_initial_roster:
            roster_run = generate_monthly_roster(
                db=db,
                month=cur_month,
                year=cur_year,
                scope_type="company",
                name=f"Initial {date(cur_year, cur_month, 1).strftime('%B %Y')} Roster",
                actor="System Seed",
            )

        return {
            "employees": len(employees),
            "pods": len(pods),
            "brands": len(brands),
            "processes": len(processes),
            "roster_run_id": roster_run.id if roster_run else None,
        }
    finally:
        if owns_session:
            db.close()


if __name__ == "__main__":
    summary = reset_and_seed()
    print("Seed completed:", summary)
