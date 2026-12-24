# RosterIQ — Architecture & Approach Note

## Core Philosophy
RosterIQ separates **organizational configuration** (Pods, Employees, Brands, Processes, Working Rules, Assignments) from **monthly execution snapshots** (`RosterRun`, `RosterAssignment`, `RosterConflict`). This allows managers to test alternative scheduling strategies, edit individual cells, approve leaves mid-month, and run targeted revalidation or partial repairs without losing unaffected schedule data.

## Key Architectural Decisions
1. **Relational Normalization:** Avoided JSON/CSV arrays for assignments and skills. `employee_eligible_processes` and `assignments` enforce referential integrity and allow fast querying across Employee, Brand, Process, and Pod dimensions.
2. **Per-Brand-Process Calendars:** Instead of a single brand-level calendar, `WorkingRule` attaches 1:1 to `BrandProcess`, allowing CS (`365_days`), ACC (`daily_except_holidays`), and Retention (`mon_fri_no_holidays`) to operate independently within the same brand.
3. **Dual-Engine Scheduler (`ortools_cpsat` + `deterministic_constraint_solver`):** Uses OR-Tools CP-SAT when native binaries are supported and falls back seamlessly to a Minimum-Remaining-Values (MRV) + fairness constraint solver so the scheduling engine stays 100% deterministic and portable across Windows and Linux hosts.
4. **Non-Destructive Revalidation & Targeted Repair:** Approving a leave or editing a working rule triggers `revalidate_roster` rather than wiping the entire month. Managers can review exact conflicts, preview backup candidate impacts, and repair only impacted slots.
5. **Strict Publish Gate:** Any unresolved `blocks_publishing=True` conflict blocks submission, approval, and publishing at both the FastAPI layer and the React UI layer.
