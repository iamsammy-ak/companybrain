"""NovaTech Solutions: the fictional demo company (directory records).

Everything here is invented. Names, roles and facts follow one shared story so that documents, meetings, decisions
and the graph agree with each other. Dates elsewhere in the seed are offsets from the reference date.
"""

from __future__ import annotations

import unicodedata

COMPANY_ID = "novatech"
COMPANY_NAME = "NovaTech Solutions"
COMPANY_DESCRIPTION = ("NovaTech Solutions S.p.A. (fictional demo company): smart-building technology, IoT sensor "
                       "hardware and a SaaS energy and occupancy platform. HQ Turin, sales office Munich, opening "
                       "Lisbon. 120 employees.")

DEPARTMENTS = [
    # id, name, headcount, head, description
    ("dep_operations", "Operations", 20, "Daniel Weiss", "Executive office, logistics, facilities, IT and quality."),
    ("dep_finance", "Finance", 12, "Sofia Ricci", "Controlling, accounts payable, planning and reporting."),
    ("dep_hr", "HR", 10, "Hannah Vogel", "People policies, recruitment, onboarding and payroll."),
    ("dep_procurement", "Procurement", 10, "Luca Ferraro", "Sourcing, supplier quality and contracts."),
    ("dep_engineering", "Engineering", 46, "Priya Nair", "Hardware, platform, data and quality engineering."),
    ("dep_sales", "Sales", 22, "Javier Morales", "Key accounts, business development and customer success."),
]

# name, title, department, reports to, role, executive, demo sign-in, documented expertise, responsibilities
PEOPLE = [
    ("Elena Marchetti", "Chief Executive Officer", "Operations", None, "department_head", True, True,
     ["strategy", "board reporting"], "Leads the company and chairs the management meeting."),
    ("Daniel Weiss", "Chief Operating Officer", "Operations", "Elena Marchetti", "department_head", True, False,
     ["operations", "ISO 27001 sponsorship"], "Heads Operations; sponsors ISO 27001 and the warehouse pilot."),
    ("Marco Bellini", "IT Systems Administrator", "Operations", "Daniel Weiss", "administrator", False, True,
     ["platform administration", "identity and access"], "Administers the company's platforms and access."),
    ("Ingrid Larsen", "Operations Manager, Logistics & Fulfilment", "Operations", "Daniel Weiss", "manager", False,
     False, ["logistics", "warehouse automation"], "Runs logistics, fulfilment and the weekly operations review."),
    ("Paolo Conti", "Facilities & Quality Lead", "Operations", "Daniel Weiss", "employee", False, False,
     ["ISO 27001", "quality audits"], "Leads the ISO 27001 certification project and quality audits."),
    ("Sofia Ricci", "Chief Financial Officer", "Finance", "Elena Marchetti", "department_head", True, True,
     ["budgeting", "approvals"], "Heads Finance; chairs the monthly finance review."),
    ("Matteo Greco", "Financial Controller", "Finance", "Sofia Ricci", "manager", False, False,
     ["month-end close", "financial reporting"], "Owns the month-end close and management reporting."),
    ("Amélie Laurent", "Accounts Payable Specialist", "Finance", "Matteo Greco", "employee", False, False,
     ["supplier invoices"], "Processes supplier invoices and payment runs."),
    ("Jonas Keller", "FP&A Analyst", "Finance", "Sofia Ricci", "employee", False, False,
     ["forecasting", "budget versus actual analysis"], "Maintains the forecast and the quarterly budget workbook."),
    ("Hannah Vogel", "Head of People", "HR", "Elena Marchetti", "department_head", False, True,
     ["HR policy", "remote working policy"], "Heads HR; owner of the Remote Working Policy."),
    ("Chiara Romano", "HR Business Partner", "HR", "Hannah Vogel", "employee", False, False,
     ["onboarding"], "Leads the Onboarding Revamp project."),
    ("Oliver Brandt", "Talent Acquisition Lead", "HR", "Hannah Vogel", "employee", False, False,
     ["recruitment", "agency management"], "Runs recruitment and manages the recruitment agencies."),
    ("Marta Silva", "Payroll & Benefits Specialist", "HR", "Hannah Vogel", "employee", False, False,
     ["payroll"], "Runs payroll and benefits administration."),
    ("Luca Ferraro", "Head of Procurement", "Procurement", "Daniel Weiss", "department_head", False, True,
     ["sourcing strategy", "supplier selection"], "Heads Procurement; recommends supplier selections."),
    ("Nadia Haddad", "Senior Buyer, Hardware & Components", "Procurement", "Luca Ferraro", "employee", False, False,
     ["component sourcing"], "Buys hardware components and manages component suppliers."),
    ("Stefan Novak", "Procurement Analyst", "Procurement", "Luca Ferraro", "employee", False, True,
     ["SAP procurement implementation", "approval workflows", "supplier master data"],
     "Led the SAP Procurement Implementation; maintains approval workflows and supplier master data."),
    ("Giulia Fontana", "Supplier Quality & Contracts Manager", "Procurement", "Luca Ferraro", "manager", False,
     False, ["contracts", "supplier audits"], "Owns supplier contracts and supplier audits."),
    ("Priya Nair", "Chief Technology Officer", "Engineering", "Elena Marchetti", "department_head", True, False,
     ["architecture"], "Heads Engineering; sponsors Project Alpha, Cloud Migration and Data Platform v2."),
    ("Tom Becker", "Software Engineer", "Engineering", "Alessandro Russo", "employee", False, True,
     ["backend services"], "Builds backend services on the platform team."),
    ("Alessandro Russo", "Engineering Manager, Platform", "Engineering", "Priya Nair", "manager", False, True,
     ["cloud migration", "platform engineering"], "Leads the Cloud Migration project and the platform team."),
    ("Katarzyna Nowak", "Lead Hardware Engineer", "Engineering", "Priya Nair", "employee", False, False,
     ["PCB and sensor design", "supplier quality tests"], "Designs sensor hardware and runs supplier pilot tests."),
    ("Yusuf Demir", "DevOps / Cloud Engineer", "Engineering", "Alessandro Russo", "employee", False, False,
     ["infrastructure", "Nordlicht Cloud"], "Runs infrastructure and the Nordlicht Cloud environment."),
    ("Emma Lindqvist", "Product Manager", "Engineering", "Priya Nair", "employee", False, False,
     ["product management"], "Project manager of Project Alpha."),
    ("Rahul Mehta", "Data Engineer", "Engineering", "Alessandro Russo", "employee", False, False,
     ["data engineering"], "Leads Data Platform v2."),
    ("Lea Fischer", "QA Lead", "Engineering", "Priya Nair", "employee", False, False,
     ["test strategy"], "Owns test strategy and release quality."),
    ("Javier Morales", "VP Sales", "Sales", "Elena Marchetti", "department_head", False, True,
     ["sales leadership"], "Heads Sales; executive sponsor of the European Expansion."),
    ("Camille Dubois", "Key Account Manager", "Sales", "Javier Morales", "employee", False, False,
     ["key account management"], "Manages the Alpine Retail Group account."),
    ("Federico Bianchi", "Sales Operations Manager", "Sales", "Javier Morales", "manager", False, False,
     ["CRM", "sales forecasting"], "Runs the CRM and the sales forecast."),
    ("Sara Lindholm", "Business Development Manager, Iberia", "Sales", "Javier Morales", "employee", False, False,
     ["business development", "Iberian market"], "Project lead of the European Expansion."),
    ("Niklas Bauer", "Customer Success Manager", "Sales", "Javier Morales", "employee", False, False,
     ["customer rollouts"], "Delivers the Alpine Retail Rollout."),
]

# id, name, country, supplies, status, notes, aliases
SUPPLIERS = [
    ("sup_helvetia", "Helvetia Components AG", "CH", "sensor PCB assemblies", "active",
     "Primary PCB supplier. Master supply agreement in force.", ["Helvetia Components", "Helvetia"]),
    ("sup_baltic", "Baltic Circuit Works OÜ", "EE", "PCB manufacturing", "not_selected",
     "Evaluated as an alternative PCB supplier; not selected.", ["Baltic Circuit Works", "Baltic Circuit", "Baltic"]),
    ("sup_nordlicht", "Nordlicht Cloud GmbH", "DE", "cloud hosting (Frankfurt region)", "active",
     "Target platform of the Cloud Migration.", ["Nordlicht Cloud", "Nordlicht"]),
    ("sup_meridian", "Meridian Logistics S.r.l.", "IT", "freight and warehousing", "active",
     "Freight and warehousing under a framework agreement.", ["Meridian Logistics", "Meridian"]),
    ("sup_aurum", "Aurum Office Supply S.p.A.", "IT", "office equipment, monitors, furniture", "active",
     "Office equipment supplier.", ["Aurum Office Supply", "Aurum"]),
    ("sup_vertex", "Vertex IT Distribution B.V.", "NL", "laptops, monitors, IT hardware", "active",
     "Preferred IT hardware supplier.", ["Vertex IT Distribution", "Vertex IT", "Vertex"]),
    ("sup_lumen", "Lumen Workspace Ltd", "IE", "monitors and peripherals", "active",
     "Peripherals supplier.", ["Lumen Workspace", "Lumen"]),
    ("sup_castellan", "Castellan Talent Partners Lda", "PT", "recruitment agency", "active",
     "Recruitment agency used for the Lisbon hiring.", ["Castellan Talent Partners", "Castellan"]),
    ("sup_sentinel", "Sentinel Security Services GmbH", "AT", "security audits, penetration tests", "active",
     "Security auditor for the ISO 27001 project.", ["Sentinel Security Services", "Sentinel Security", "Sentinel"]),
    ("sup_orbis", "Orbis Packaging Sp. z o.o.", "PL", "packaging materials", "active",
     "Packaging supplier.", ["Orbis Packaging", "Orbis"]),
]

# id, name, city, country, segment, revenue share, account manager, notes, aliases
CUSTOMERS = [
    ("cus_alpine", "Alpine Retail Group", "Innsbruck", "AT", "Retail", 0.18, "Camille Dubois",
     "Largest customer; 140-store sensor rollout.", ["Alpine Retail", "Alpine"]),
    ("cus_rheinland", "Rheinland Facilities GmbH", "Cologne", "DE", "Facility management", 0.09, "Camille Dubois",
     "", ["Rheinland Facilities"]),
    ("cus_porto", "Porto Urban Development", "Porto", "PT", "Real estate", 0.03, "Sara Lindholm", "",
     ["Porto Urban"]),
    ("cus_ligure", "Ligure Hospitals Network", "Genoa", "IT", "Healthcare", 0.08, "Niklas Bauer", "",
     ["Ligure Hospitals"]),
    ("cus_nordhaus", "NordHaus Property AB", "Malmö", "SE", "Real estate", 0.07, "Federico Bianchi", "",
     ["NordHaus Property", "NordHaus"]),
    ("cus_campus_verdi", "Campus Verdi Foundation", "Parma", "IT", "Education", 0.04, "Niklas Bauer", "",
     ["Campus Verdi"]),
    ("cus_trident", "Trident Logistics Parks", "Rotterdam", "NL", "Logistics", 0.06, "Federico Bianchi", "",
     ["Trident Logistics"]),
    ("cus_solara", "Solara Hotels", "Valencia", "ES", "Hospitality", 0.05, "Sara Lindholm", "", ["Solara"]),
    ("cus_emilia", "Emilia Food Cooperative", "Bologna", "IT", "Food retail", 0.05, "Niklas Bauer", "",
     ["Emilia Food"]),
    ("cus_baltic_harbor", "Baltic Harbor Offices", "Tallinn", "EE", "Offices", 0.03, "Federico Bianchi", "",
     ["Baltic Harbor"]),
    ("cus_danube", "Danube Science Park", "Vienna", "AT", "Research campus", 0.04, "Camille Dubois", "",
     ["Danube Science"]),
    ("cus_iberia", "Iberia Retail Partners", "Lisbon", "PT", "Retail", 0.02, "Sara Lindholm", "",
     ["Iberia Retail"]),
    ("cus_lakeside", "Lakeside Clinics Group", "Zurich", "CH", "Healthcare", 0.05, "Camille Dubois", "",
     ["Lakeside Clinics"]),
    ("cus_atlas", "Atlas Coworking", "Milan", "IT", "Offices", 0.03, "Federico Bianchi", "", ["Atlas"]),
]

# id, name, department, lead, sponsor, status, health, summary, description, budget, start, target, last update,
# aliases   (dates are day offsets from the reference date)
PROJECTS = [
    ("prj_alpha", "Project Alpha", "Engineering", "Emma Lindqvist", "Priya Nair", "in_progress", "on_track",
     "Next-generation sensor hub; hardware validation phase.",
     "Next-generation sensor hub for the smart-building platform. On track and in the hardware validation phase. "
     "The hub depends on sensor PCB assemblies from Helvetia Components AG.", 620000, -210, 95, -9,
     ["Alpha project", "Alpha hub", "Alpha"]),
    ("prj_cloud_migration", "Cloud Migration", "Engineering", "Alessandro Russo", "Priya Nair", "in_progress",
     "on_track", "Phased migration to Nordlicht Cloud; wave 1 done, wave 2 in progress.",
     "Phased migration of the SaaS platform to Nordlicht Cloud (Frankfurt region, EU data residency) in three "
     "waves over nine months with a budget of EUR 480,000. Wave 1 is complete and wave 2 is in progress.",
     480000, -100, 170, -5, ["cloud migration project", "migration to Nordlicht"]),
    ("prj_european_expansion", "European Expansion", "Sales", "Sara Lindholm", "Javier Morales", "in_progress",
     "on_track", "Open the Lisbon office, hire six people, then grow in DACH.",
     "Open the Lisbon office, hire six people with a budget of EUR 350,000, then grow the DACH business.",
     350000, -120, 150, -7, ["European expansion project", "Lisbon expansion", "Iberia expansion"]),
    ("prj_sap_procurement", "SAP Procurement Implementation", "Procurement", "Stefan Novak", "Luca Ferraro",
     "completed", "completed", "SAP procurement module implemented last year.",
     "Implementation of the SAP procurement module: purchase requisitions, approval workflows and supplier "
     "master data. Completed last year. Supplier master-data cleansing took twice the plan and the approval "
     "workflow design was the critical path.", 290000, -610, -320, -300,
     ["SAP procurement project", "SAP Procurement", "SAP implementation"]),
    ("prj_alpine_rollout", "Alpine Retail Rollout", "Sales", "Niklas Bauer", "Camille Dubois", "in_progress",
     "delayed", "140-store sensor rollout for Alpine Retail Group; about three weeks late.",
     "Sensor rollout across 140 stores of Alpine Retail Group. Delayed by about three weeks because of late "
     "deliveries by Meridian Logistics.", 410000, -160, 60, -12, ["Alpine rollout", "140-store rollout"]),
    ("prj_iso27001", "ISO 27001 Certification", "Operations", "Paolo Conti", "Daniel Weiss", "in_progress",
     "on_track", "Certification of the information security management system.",
     "Certification of the information security management system. The gap audit with Sentinel Security "
     "Services is scheduled.", 95000, -60, 120, -6, ["ISO 27001 project", "ISO 27001", "ISO certification"]),
    ("prj_onboarding_revamp", "Onboarding Revamp", "HR", "Chiara Romano", "Hannah Vogel", "in_progress",
     "on_track", "A new first-90-days programme for new joiners.",
     "Redesign of onboarding into a structured first-90-days programme with a buddy system and a new guide.",
     40000, -90, 45, -13, ["onboarding revamp project", "onboarding programme"]),
    ("prj_warehouse_pilot", "Warehouse Automation Pilot", "Operations", "Ingrid Larsen", "Daniel Weiss",
     "in_progress", "behind", "Pick-to-light and scanner pilot in the Turin warehouse; behind schedule.",
     "Pilot of pick-to-light shelving and handheld scanners in the Turin warehouse. Behind schedule.",
     130000, -150, 30, -47, ["warehouse pilot", "Warehouse Automation", "automation pilot"]),
    ("prj_data_platform", "Data Platform v2", "Engineering", "Rahul Mehta", "Priya Nair", "in_progress",
     "over_budget", "New telemetry lakehouse; slightly over budget.",
     "Rebuild of the telemetry data platform as a lakehouse. In progress and slightly over budget.",
     260000, -140, 110, -8, ["Data Platform", "data platform project"]),
    ("prj_finance_close", "Finance Close Automation", "Finance", "Matteo Greco", "Sofia Ricci", "in_progress",
     "on_track", "Shorten the month-end close from nine working days to five.",
     "Automation of reconciliations and accruals to shorten the month-end close from nine working days to five.",
     70000, -75, 100, -11, ["Close Automation", "close automation project"]),
]

PROJECT_MEMBERS = {
    "prj_alpha": ["Katarzyna Nowak", "Lea Fischer", "Tom Becker"],
    "prj_cloud_migration": ["Yusuf Demir", "Tom Becker", "Rahul Mehta"],
    "prj_european_expansion": ["Oliver Brandt", "Federico Bianchi"],
    "prj_sap_procurement": ["Nadia Haddad", "Giulia Fontana", "Amélie Laurent", "Marco Bellini"],
    "prj_alpine_rollout": ["Ingrid Larsen"],
    "prj_iso27001": ["Marco Bellini", "Yusuf Demir"],
    "prj_onboarding_revamp": ["Oliver Brandt", "Marta Silva"],
    "prj_warehouse_pilot": ["Paolo Conti"],
    "prj_data_platform": ["Jonas Keller"],
    "prj_finance_close": ["Amélie Laurent", "Jonas Keller"],
}
PROJECT_SUPPLIERS = [("prj_alpha", "sup_helvetia"), ("prj_cloud_migration", "sup_nordlicht"),
                     ("prj_european_expansion", "sup_castellan"), ("prj_alpine_rollout", "sup_meridian"),
                     ("prj_iso27001", "sup_sentinel")]
PROJECT_CUSTOMERS = [("prj_alpine_rollout", "cus_alpine"), ("prj_european_expansion", "cus_iberia")]

# id, name, department, owner, description, defining document (slug)
PROCESSES = [
    ("prc_procure_to_pay", "Procure-to-pay", "Procurement", "Luca Ferraro",
     "From purchase requisition to supplier payment, with approval thresholds.", "procurement_policy"),
    ("prc_supplier_onboarding", "Supplier onboarding", "Procurement", "Giulia Fontana",
     "Qualification, contract and master-data setup of a new supplier.", "supplier_onboarding_sheet"),
    ("prc_month_end_close", "Month-end close", "Finance", "Matteo Greco",
     "Closing the books each month and issuing management reports.", "month_end_close_procedure"),
    ("prc_expense_approval", "Expense approval", "Finance", "Sofia Ricci",
     "Submitting, approving and reimbursing employee expenses.", "expense_policy"),
    ("prc_employee_onboarding", "Employee onboarding", "HR", "Chiara Romano",
     "The first 90 days of a new joiner.", "hr_onboarding_guide"),
    ("prc_remote_work", "Remote working requests", "HR", "Hannah Vogel",
     "Remote days, anchor day and working from another country.", "remote_working_policy_v2"),
    ("prc_access_management", "Access and incident management", "Operations", "Marco Bellini",
     "Granting access, reviewing it and reporting security incidents.", "information_security_policy"),
]

DEMO_USERS = ["Marco Bellini", "Elena Marchetti", "Sofia Ricci", "Hannah Vogel", "Luca Ferraro", "Javier Morales",
              "Alessandro Russo", "Tom Becker", "Stefan Novak"]


def ascii_fold(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))


def employee_id(name: str) -> str:
    return "emp_" + "_".join(ascii_fold(name).lower().replace("-", " ").split())


def email_of(name: str) -> str:
    return ".".join(ascii_fold(name).lower().split()) + "@novatech.example"
