"""Curated demo records that sit on top of what the pipeline extracts: decision context (rationale, alternatives),
memory records, contracts and the status of older action items. All fictional; all linked to source documents."""

from __future__ import annotations

from typing import Any

ALL_DEPARTMENTS = ["Operations", "Finance", "HR", "Procurement", "Engineering", "Sales"]

# Enrichment for decisions the pipeline extracted from transcripts: (transcript slug, position in the transcript).
DECISION_CONTEXT: dict[tuple[str, int], dict[str, Any]] = {
    ("management_meeting_cloud_migration", 1): {
        "title": "Phased Cloud Migration to Nordlicht Cloud",
        "rationale": "A phased migration limits the risk per wave and keeps a rollback path for each service, and "
                     "the on-premises data centre hardware reaches end of support next year.",
        "alternatives": [
            {"label": "Option 1", "name": "Phased migration to Nordlicht Cloud in three waves", "outcome": "chosen",
             "reason": "Smaller risk per step, a rollback path per wave and EU data residency in Frankfurt."},
            {"label": "Option 2", "name": "Big-bang cutover in one weekend", "outcome": "rejected",
             "reason": "A failed weekend would take every customer offline with no partial rollback."},
            {"label": "Option 3", "name": "Stay hybrid or on-premises", "outcome": "rejected",
             "reason": "The data centre hardware reaches end of support and replacing it would cost about "
                       "EUR 390,000 without solving scaling."},
        ],
        "project": "prj_cloud_migration", "affects": ["Engineering", "Operations", "Finance"],
        "decided_by": ["Elena Marchetti", "Daniel Weiss", "Sofia Ricci", "Priya Nair"],
    },
    ("management_meeting_cloud_migration", 2): {
        "title": "Laptop refresh cycle standardised to 4 years",
        "rationale": "A single refresh cycle makes ordering and the hardware budget predictable.",
        "affects": ALL_DEPARTMENTS, "decided_by": ["Elena Marchetti", "Sofia Ricci", "Luca Ferraro"],
    },
    ("hr_policy_review", 1): {
        "title": "Remote Working Policy v2 approved",
        "rationale": "The staff survey showed that most employees want a third remote day and most managers want "
                     "one fixed day with the whole team in the office.",
        "alternatives": [
            {"label": "Version 1", "name": "Keep 2 remote days per week without an anchor day",
             "outcome": "replaced", "reason": "No fixed team day and no rule for working from another country."},
            {"label": "Version 2", "name": "3 remote days, Tuesday anchor day, core hours 10:00 to 16:00 CET",
             "outcome": "chosen", "reason": "Matches the survey and gives teams one fixed day together."},
        ],
        "affects": ALL_DEPARTMENTS, "decided_by": ["Hannah Vogel", "Daniel Weiss", "Priya Nair"],
    },
    ("monthly_finance_review", 1): {
        "title": "Payment plan for Alpine Retail Group instead of a credit hold",
        "rationale": "Alpine Retail Group is the biggest customer; a payment plan protects the relationship during "
                     "the renewal while the overdue balance is reduced.",
        "alternatives": [
            {"label": "", "name": "Put the account on credit hold", "outcome": "rejected",
             "reason": "Stopping deliveries to the biggest customer during the renewal negotiation."},
            {"label": "", "name": "Payment plan in three instalments before the renewal offer", "outcome": "chosen",
             "reason": "Reduces the balance without stopping deliveries."},
        ],
        "affects": ["Finance", "Sales"], "decided_by": ["Sofia Ricci"],
    },
    ("monthly_finance_review", 2): {
        "title": "Agency searches need CFO approval; Castellan fee to be capped",
        "rationale": "Agency fees charged at 22% instead of the planned 18% put recruitment about 12% over the "
                     "quarterly budget.",
        "affects": ["HR", "Finance"], "decided_by": ["Sofia Ricci"],
    },
    ("monthly_finance_review", 3): {
        "title": "Cloud Migration costs: implementation capitalised, hosting expensed",
        "rationale": "Implementation work creates a lasting asset and can be capitalised; subscription and "
                     "parallel-running costs cannot.",
        "project": "prj_cloud_migration", "affects": ["Finance", "Engineering"], "decided_by": ["Sofia Ricci"],
    },
    ("procurement_supplier_review", 1): {
        "title": "Formal notice to Meridian Logistics and quotations from two other carriers",
        "rationale": "On-time delivery is far below the 95% service level and the framework agreement expires "
                     "soon, which gives leverage only if another carrier is ready.",
        "affects": ["Procurement", "Operations"], "decided_by": ["Luca Ferraro"],
    },
    ("weekly_operations_review", 1): {
        "title": "Express freight for the delayed Alpine Retail Group shipments",
        "rationale": "The rollout cannot wait for Meridian Logistics to recover; a second carrier moves the overdue "
                     "shipments for about EUR 9,000.",
        "project": "prj_alpine_rollout", "affects": ["Operations", "Sales"], "decided_by": ["Daniel Weiss"],
    },
    ("alpine_account_review", 1): {
        "title": "No 7% renewal discount for Alpine Retail Group; 3% for a three-year renewal",
        "rationale": "A 7% discount would cost roughly EUR 265,000 of annual revenue; a longer term is worth more "
                     "than the first-year price.",
        "alternatives": [
            {"label": "", "name": "Grant the requested 7% renewal discount", "outcome": "rejected",
             "reason": "Roughly EUR 265,000 of annual revenue for a one-year renewal."},
            {"label": "", "name": "3% discount tied to a three-year renewal and settled invoices",
             "outcome": "chosen", "reason": "Trades a smaller discount for a longer commitment."},
        ],
        "affects": ["Sales", "Finance"], "decided_by": ["Javier Morales"],
    },
    ("project_alpha_review", 1): {
        "title": "Second Project Alpha validation batch with Rev C boards",
        "rationale": "A second batch is the only way to confirm the antenna fix before certification testing.",
        "project": "prj_alpha", "affects": ["Engineering", "Procurement"], "decided_by": ["Priya Nair"],
    },
    ("project_alpha_review", 2): {
        "title": "Firmware feature freeze during hardware validation",
        "rationale": "Results from the two validation batches can only be compared on a fixed firmware version.",
        "project": "prj_alpha", "affects": ["Engineering"], "decided_by": ["Emma Lindqvist"],
    },
    ("european_expansion_steering", 1): {
        "title": "Lisbon office lease and first three hires approved",
        "rationale": "Without the office and the first three hires the open Iberian proposals cannot be answered "
                     "in time.",
        "project": "prj_european_expansion", "affects": ["Sales", "HR"], "decided_by": ["Javier Morales"],
    },
    ("iso27001_kickoff", 1): {
        "title": "ISO 27001 scope and gap audit by Sentinel Security Services",
        "rationale": "Certifying the SaaS platform and the Turin headquarters first keeps the scope manageable; a "
                     "gap audit before writing procedures saves work.",
        "project": "prj_iso27001", "affects": ["Operations", "Engineering"], "decided_by": ["Daniel Weiss"],
    },
    ("warehouse_pilot_review", 1): {
        "title": "Phase 2 of the Warehouse Automation Pilot paused",
        "rationale": "The scanner integration posts goods receipts twice or not at all; extending a system that "
                     "corrupts stock records is not acceptable.",
        "project": "prj_warehouse_pilot", "affects": ["Operations"], "decided_by": ["Daniel Weiss"],
    },
}

# Decisions whose source is a document rather than a meeting transcript.
DOCUMENT_DECISIONS: list[dict[str, Any]] = [
    {
        "id": "dec_supplier_selection_sensor_pcb", "document": "supplier_evaluation_report_sensor_pcb",
        "quote": "Helvetia Components AG has been selected over Baltic Circuit Works OÜ as primary supplier of "
                 "sensor PCB assemblies, because quality and lead time outweigh the lower unit price.",
        "title": "Helvetia Components selected over Baltic Circuit Works for sensor PCBs",
        "date_offset": -148, "department": "Procurement", "owner": "Luca Ferraro",
        "decided_by": ["Sofia Ricci"], "affects": ["Procurement", "Engineering"], "project": "prj_alpha",
        "rationale": "Quality and lead time were weighted above unit price: a 3.1% defect rate would more than "
                     "cancel an 8% price advantage, and a 4-week lead time reduces the stock held for Project "
                     "Alpha. Recommended by Luca Ferraro with test data from Katarzyna Nowak; approved by Sofia "
                     "Ricci.",
        "alternatives": [
            {"label": "Supplier A", "name": "Helvetia Components AG", "entity_id": "supplier:sup_helvetia",
             "outcome": "chosen",
             "reason": "0.6% defect rate in the pilot batch and a 4-week lead time."},
            {"label": "Supplier B", "name": "Baltic Circuit Works OÜ", "entity_id": "supplier:sup_baltic",
             "outcome": "rejected",
             "reason": "8% cheaper per unit, but a 3.1% defect rate in the pilot batch and a 6-week lead time."},
        ],
    },
]

# (id, title, type, supplier, document slug, owner, start offset, end offset, payment terms, notice days)
CONTRACTS = [
    ("ctr_helvetia_msa", "Master Supply Agreement MSA-2041 (Helvetia Components AG)", "supply_agreement",
     "sup_helvetia", "helvetia_master_supply_agreement", "Giulia Fontana", -140, 955, "Net 45", 90),
    ("ctr_meridian_framework", "Framework Agreement FA-0932 (Meridian Logistics S.r.l.)", "framework_agreement",
     "sup_meridian", "meridian_logistics_framework_agreement", "Giulia Fontana", -325, 40, "Net 30", 60),
]

# Action items of older meetings that have been completed: (transcript slug, position in the transcript).
ACTIONS_DONE = [
    ("management_meeting_cloud_migration", 1), ("management_meeting_cloud_migration", 2),
    ("hr_policy_review", 1), ("hr_policy_review", 2),
    ("iso27001_kickoff", 1), ("iso27001_kickoff", 2),
    ("european_expansion_steering", 1),
    ("procurement_supplier_review", 1),
    ("monthly_finance_review", 4),
    ("project_alpha_review", 1), ("project_alpha_review", 3),
    ("weekly_operations_review", 1),
]

# title, description, category, date offset, department, people, projects, source document slugs, confidence
MEMORIES: list[tuple[str, str, str, int, str, list[str], list[str], list[str], str]] = [
    ("Why Helvetia was chosen over Baltic for sensor PCBs",
     "Helvetia Components AG was selected as primary sensor PCB supplier over Baltic Circuit Works OÜ. Baltic was "
     "8% cheaper per unit, but its pilot batch had a 3.1% defect rate against 0.6% for Helvetia and a 6-week lead "
     "time against 4 weeks. Quality and lead time were weighted above unit price.",
     "decision", -148, "Procurement", ["Luca Ferraro", "Katarzyna Nowak", "Sofia Ricci"], ["prj_alpha"],
     ["supplier_evaluation_report_sensor_pcb"], "high"),
    ("Cloud Migration: phased migration chosen over big-bang and hybrid",
     "Management chose a phased migration to Nordlicht Cloud (Frankfurt, EU data residency) in three waves over "
     "nine months with a budget of EUR 480,000. A big-bang cutover and staying hybrid or on-premises were rejected.",
     "decision", -104, "Engineering", ["Alessandro Russo", "Priya Nair", "Elena Marchetti"],
     ["prj_cloud_migration"], ["management_meeting_cloud_migration", "cloud_migration_decision_memo"], "high"),
    ("Remote working: three days and a Tuesday anchor day",
     "Remote Working Policy v2 replaced v1. It allows up to 3 remote days per week, makes Tuesday the team anchor "
     "day, sets core hours from 10:00 to 16:00 CET and limits working from another country to 20 days per year "
     "with HR approval.",
     "policy", -122, "HR", ["Hannah Vogel"], [], ["remote_working_policy_v2", "hr_policy_review"], "high"),
    ("SAP rollout: supplier master-data cleansing took twice the plan",
     "In the SAP Procurement Implementation the cleansing of supplier master data was planned for five weeks and "
     "took ten, because 38% of supplier records had duplicates, missing tax numbers or outdated payment terms. "
     "Lesson: start data cleansing before the design phase and give it a named owner.",
     "lesson_learned", -300, "Procurement", ["Stefan Novak", "Luca Ferraro"], ["prj_sap_procurement"],
     ["sap_procurement_lessons_learned"], "high"),
    ("SAP rollout: approval workflow design was the critical path",
     "Every change to the approval thresholds forced a new round of testing, and thresholds were still open three "
     "weeks before go-live. Lesson: have Finance sign off the approval matrix before configuration starts.",
     "lesson_learned", -300, "Procurement", ["Stefan Novak"], ["prj_sap_procurement"],
     ["sap_procurement_lessons_learned"], "high"),
    ("Late Meridian Logistics deliveries have happened before",
     "Meridian Logistics also delivered late in the peak season of last year's fourth quarter, when it missed "
     "eleven deliveries. The problem was solved by booking a second carrier for six weeks and holding one week of "
     "buffer stock near the customer sites. The same pattern has returned this quarter.",
     "lesson_learned", -19, "Operations", ["Giulia Fontana", "Ingrid Larsen"], ["prj_alpine_rollout"],
     ["procurement_supplier_review", "meridian_delivery_performance"], "high"),
    ("Finance review: payment plan for Alpine Retail Group",
     "The monthly finance review agreed a payment plan in three instalments for the overdue receivables of Alpine "
     "Retail Group instead of a credit hold, to be agreed before the renewal offer is sent.",
     "meeting_outcome", 0, "Finance", ["Sofia Ricci", "Camille Dubois", "Matteo Greco"], [],
     ["monthly_finance_review"], "high"),
    ("Project Alpha review: second validation batch and firmware freeze",
     "The Project Alpha review decided to build a second validation batch with Rev C boards from Helvetia "
     "Components AG and to freeze firmware features until hardware validation is complete.",
     "meeting_outcome", -9, "Engineering", ["Emma Lindqvist", "Katarzyna Nowak", "Tom Becker"], ["prj_alpha"],
     ["project_alpha_review"], "high"),
    ("Project Alpha: antenna issue on Rev B boards fixed in Rev C",
     "The first validation batch failed three radio range test cases through concrete walls. The cause was the "
     "antenna matching network on the Rev B board; Katarzyna Nowak corrected it in Rev C.",
     "project_history", -20, "Engineering", ["Katarzyna Nowak", "Lea Fischer"], ["prj_alpha"],
     ["project_alpha_validation_test_report", "project_alpha_status_report"], "high"),
    ("Cloud Migration: wave 1 complete, wave 2 in progress",
     "Wave 1 (internal tools, staging and the reporting database) is complete. Wave 2 (telemetry ingestion and the "
     "customer-facing API) runs in parallel in both environments.",
     "project_history", -5, "Engineering", ["Alessandro Russo", "Yusuf Demir"], ["prj_cloud_migration"],
     ["cloud_migration_architecture_plan"], "medium"),
    ("Warehouse Automation Pilot paused after scanner integration problems",
     "Phase 1 cut picking errors from 1.8% to 0.7%, but the handheld scanners lose the connection to the SAP "
     "warehouse module and post goods receipts twice or not at all. Phase 2 was paused until the vendor delivers "
     "a fix.",
     "project_history", -47, "Operations", ["Ingrid Larsen", "Marco Bellini"], ["prj_warehouse_pilot"],
     ["warehouse_pilot_review"], "high"),
    ("Purchase approval thresholds",
     "Purchase requisitions up to EUR 1,000 are approved automatically. Purchase orders always need the "
     "Procurement Manager, above EUR 25,000 also the Finance Manager and above EUR 100,000 also an Executive. "
     "Nobody approves their own request.",
     "process", -280, "Procurement", ["Luca Ferraro"], [], ["procurement_policy"], "high"),
    ("Month-end close: nine working days today, five is the target",
     "The month-end close takes 9 working days, three of them for manual bank reconciliations and accruals. The "
     "Finance Close Automation project aims for 5 working days.",
     "process", -90, "Finance", ["Matteo Greco"], ["prj_finance_close"],
     ["month_end_close_procedure", "finance_close_automation_brief"], "high"),
    ("Expense approvals",
     "Expenses above EUR 500 need the department manager before they are incurred; above EUR 5,000 they also need "
     "Finance. Nobody approves their own claim.",
     "policy", -260, "Finance", ["Sofia Ricci"], [], ["expense_policy"], "high"),
    ("Lisbon office lease approved for the European Expansion",
     "The steering committee approved a three-year lease for a serviced office on Avenida da Liberdade in Lisbon "
     "and the first three of six hires through Castellan Talent Partners.",
     "event", -16, "Sales", ["Sara Lindholm", "Javier Morales"], ["prj_european_expansion"],
     ["european_expansion_steering"], "high"),
    ("ISO 27001: scope and gap audit",
     "The certification covers the SaaS platform and the Turin headquarters first. Sentinel Security Services "
     "GmbH carries out the gap audit; the certification audit is planned later in the year.",
     "event", -58, "Operations", ["Paolo Conti", "Daniel Weiss"], ["prj_iso27001"],
     ["iso27001_kickoff", "weekly_operations_review"], "medium"),
    ("Alpine Retail Group is the biggest customer",
     "Alpine Retail Group in Innsbruck accounts for about 18% of revenue and runs a 140-store sensor rollout. The "
     "account is managed by Camille Dubois; Niklas Bauer delivers the rollout.",
     "institutional_knowledge", -45, "Sales", ["Camille Dubois", "Niklas Bauer"], ["prj_alpine_rollout"],
     ["alpine_retail_group_account_plan"], "high"),
    ("Who to ask about SAP approval workflows and supplier master data",
     "Stefan Novak led the SAP Procurement Implementation and remains the contact for approval workflows and "
     "supplier master data in SAP.",
     "institutional_knowledge", -300, "Procurement", ["Stefan Novak"], ["prj_sap_procurement"],
     ["sap_procurement_lessons_learned"], "high"),
    ("Customers ask where their data is stored",
     "Several customers ask in every tender where their data is stored. Hosting at a European provider with a "
     "German region was an argument for choosing Nordlicht Cloud.",
     "institutional_knowledge", -104, "Sales", ["Javier Morales"], ["prj_cloud_migration"],
     ["management_meeting_cloud_migration"], "medium"),
    ("Alpine renewal: 3% for three years instead of the requested 7%",
     "Alpine Retail Group asked for a 7% renewal discount. The account review decided to offer 3% tied to a "
     "three-year renewal and to settlement of the overdue invoices.",
     "decision", -12, "Sales", ["Camille Dubois", "Javier Morales"], [], ["alpine_account_review"], "high"),
    ("Recruitment agency fees should be capped in the contract",
     "For the Lisbon hires the agency fee was budgeted at 18% of first-year salary but never capped when the "
     "volume went up, which pushed the European Expansion above its budget. Lesson: agree a capped fee before the "
     "first search.",
     "lesson_learned", -16, "HR", ["Oliver Brandt", "Sara Lindholm"], ["prj_european_expansion"],
     ["european_expansion_steering", "european_expansion_business_case"], "medium"),
]

DEFAULT_ACCESS_POLICIES = {
    "contract": {"visibility": "department", "departments": ["Procurement", "Finance"]},
    "quotation": {"visibility": "department", "departments": ["Procurement", "Finance"]},
    "hr_record": {"visibility": "confidential", "departments": []},
    "financial_record": {"visibility": "department", "departments": ["Finance"]},
}
