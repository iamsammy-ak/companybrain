"""Bundled sample items for the demo simulators (fictional, consistent with the NovaTech demo company).

"Sync" on a simulated connector renders these into real files and ingests them through the same pipeline as an
upload. They are stored with ``source = "simulated:<connector>"`` and shown with a *Simulated* badge everywhere;
nothing here comes from a live system. Date tokens (``[[d:-3]]``) are relative to the day of the sync.
"""

from __future__ import annotations

from typing import Any

# connector key -> list of items: filename, format, title, department, content (markup, rows or sheets)
FIXTURES: dict[str, list[dict[str, Any]]] = {
    "google_drive": [
        {"filename": "lisbon-office-fit-out-checklist.docx", "format": "docx", "department": "Sales",
         "title": "Lisbon Office Fit-Out Checklist", "content": """
# Lisbon Office Fit-Out Checklist

- Date: [[d:-4]]
- Owner: Sara Lindholm

## Before opening

The serviced office on Avenida da Liberdade is ready for ten people. The fit-out budget is EUR 20,000 and covers
desks, two meeting rooms and network equipment ordered from Vertex IT Distribution B.V.

- Network and badges: installed in the week before opening.
- Furniture: delivered by Aurum Office Supply S.p.A.
- Welcome day for the first three hires of the European Expansion: planned for the first Monday after opening.
"""},
        {"filename": "installer-partner-shortlist.csv", "format": "csv", "department": "Sales",
         "title": "Installer Partner Shortlist", "content": [
             ["Partner", "Country", "Certified installers", "Status"],
             ["Luz Instalacoes", "PT", 6, "Contract in review"],
             ["Tejo Building Services", "PT", 4, "Reference call planned"],
             ["Iberclima Montajes", "ES", 9, "First meeting held"]]},
    ],
    "onedrive": [
        {"filename": "data-platform-v2-migration-notes.txt", "format": "txt", "department": "Engineering",
         "title": "Data Platform v2 Migration Notes", "content": """
# Data Platform v2 Migration Notes

Date: [[d:-3]]

Author: Rahul Mehta

Historical telemetry older than three years will be migrated last. The lakehouse storage for Data Platform v2 sits
on Nordlicht Cloud, so the migration of history waits for wave 2 of the Cloud Migration. External support for the
migration is booked for four weeks.
"""},
        {"filename": "team-offsite-agenda.txt", "format": "txt", "department": "Engineering",
         "title": "Platform Team Offsite Agenda", "content": """
# Platform Team Offsite Agenda

Date: [[d:-2]]

Author: Alessandro Russo

Morning: review of wave 2 of the Cloud Migration and the cutover runbook owned by Yusuf Demir. Afternoon: how the
platform team shares two engineers with Data Platform v2 without slowing either project.
"""},
    ],
    "sharepoint": [
        {"filename": "travel-and-visitor-policy.docx", "format": "docx", "department": "Operations",
         "title": "Visitor and Site Access Policy", "content": """
# Visitor and Site Access Policy

- Date: [[d:-20]]
- Policy owner: Daniel Weiss
- Applies to all employees and visitors

## Visitors

Visitors are registered by their host at least one day before the visit and wear a visitor badge at all times.
Visitors are not left alone in the laboratory or the warehouse.

## Access cards

Lost access cards are reported to the IT service desk within one hour. Marco Bellini disables the card and issues
a replacement. Access to the server room is limited to the platform team.
"""},
        {"filename": "quality-audit-calendar.xlsx", "format": "xlsx", "department": "Operations",
         "title": "Quality Audit Calendar", "content": [("Audits", [
             ["Audit", "Auditor", "Planned date", "Scope"],
             ["ISO 27001 gap audit", "Sentinel Security Services GmbH", "[[iso:12]]", "SaaS platform, Turin HQ"],
             ["Supplier site audit", "Giulia Fontana", "[[iso:75]]", "Helvetia Components AG"],
             ["Warehouse process audit", "Paolo Conti", "[[iso:40]]", "Goods receipt and picking"]])]},
    ],
    "dropbox": [
        {"filename": "alpine-store-installation-photos-index.txt", "format": "txt", "department": "Sales",
         "title": "Alpine Store Installation Photo Index", "content": """
# Alpine Store Installation Photo Index

Date: [[d:-5]]

Author: Niklas Bauer

Photo sets exist for 86 live stores of the Alpine Retail Rollout. Each set shows sensor positions per aisle and the
gateway location. The sets for Klagenfurt, Bregenz and Villach are missing because the shipments have not arrived.
"""},
        {"filename": "trade-fair-booth-brief.txt", "format": "txt", "department": "Sales",
         "title": "Trade Fair Booth Brief", "content": """
# Trade Fair Booth Brief

Date: [[d:-9]]

Author: Federico Bianchi

The booth shows the energy dashboard and a working sensor hub. Javier Morales presents the customer story of a
retail group that cut energy use by 11% in stores live for a full year.
"""},
    ],
    "outlook": [
        {"filename": "mail-meridian-service-credits.txt", "format": "txt", "department": "Procurement",
         "title": "Mail thread: Meridian service credits", "content": """
# Mail thread: Meridian service credits

Mailbox: procurement shared mailbox

Subject: Service credits for late deliveries

Date: [[d:-8]]

From Giulia Fontana to Meridian Logistics S.r.l.: on-time delivery was below 95% for the second month in a row. Under
the framework agreement NovaTech claims a service credit of 3% of the freight charges for each of those months.

Reply from Meridian Logistics: the claim is acknowledged and a credit note will follow after internal review.
"""},
        {"filename": "mail-helvetia-rev-c-confirmation.txt", "format": "txt", "department": "Procurement",
         "title": "Mail thread: Helvetia Rev C order confirmation", "content": """
# Mail thread: Helvetia Rev C order confirmation

Mailbox: procurement shared mailbox

Subject: Order confirmation for 220 Rev C boards

Date: [[d:-5]]

From Helvetia Components AG to Nadia Haddad: the purchase order for 220 Rev C sensor PCB assemblies for Project
Alpha is confirmed. Delivery follows the standard lead time of 4 weeks.
"""},
    ],
    "gmail": [
        {"filename": "mail-castellan-capped-fee.txt", "format": "txt", "department": "HR",
         "title": "Mail thread: Castellan capped fee proposal", "content": """
# Mail thread: Castellan capped fee proposal

Mailbox: recruiting shared inbox

Subject: Capped fee for the remaining Lisbon positions

Date: [[d:-3]]

From Oliver Brandt to Castellan Talent Partners Lda: NovaTech proposes a capped fee of 17% of first-year salary for
the remaining three positions of the European Expansion.

Reply from Castellan Talent Partners: a counter-proposal of 18% with a volume discount will be sent this week.
"""},
        {"filename": "mail-candidate-day-logistics.txt", "format": "txt", "department": "HR",
         "title": "Mail thread: Candidate day logistics", "content": """
# Mail thread: Candidate day logistics

Mailbox: recruiting shared inbox

Subject: Candidate day in Lisbon

Date: [[d:-6]]

From Chiara Romano to Sara Lindholm: the candidate day for the solution engineer role takes place in the new office.
Interviews are held by Sara Lindholm and Federico Bianchi.
"""},
    ],
    "microsoft_teams": [
        {"filename": "teams-channel-cloud-migration.txt", "format": "txt", "department": "Engineering",
         "title": "Channel export: Cloud Migration", "content": """
# Channel export: Cloud Migration

Channel: cloud-migration

Date: [[d:-2]]

Yusuf Demir: The telemetry ingestion pipeline has run in parallel in both environments for ten days without errors.

Alessandro Russo: Good. The API latency from Austrian sites is still 18 milliseconds above target, so the wave 2
cutover of the Cloud Migration stays on its planned date and is not brought forward.

Tom Becker: I can profile the API gateway on Nordlicht Cloud tomorrow.
"""},
        {"filename": "teams-channel-project-alpha.txt", "format": "txt", "department": "Engineering",
         "title": "Channel export: Project Alpha", "content": """
# Channel export: Project Alpha

Channel: project-alpha

Date: [[d:-1]]

Katarzyna Nowak: Rev C layout is released to Helvetia Components AG.

Lea Fischer: The test laboratory is booked for the two weeks after the boards arrive. All radio test cases of
Project Alpha will be repeated.

Emma Lindqvist: Thanks. The firmware feature freeze stays in place until validation is complete.
"""},
    ],
    "slack": [
        {"filename": "slack-channel-logistics.txt", "format": "txt", "department": "Operations",
         "title": "Channel export: #logistics", "content": """
# Channel export: #logistics

Channel: #logistics

Date: [[d:-2]]

Ingrid Larsen: Express freight with the second carrier picked up the three overdue shipments for Alpine Retail
Group this morning.

Niklas Bauer: Thank you. I told the customer that Klagenfurt, Bregenz and Villach will be installed next week.

Paolo Conti: Goods receipt is still one person short, please keep deliveries inside the morning slot.
"""},
        {"filename": "slack-channel-it-help.txt", "format": "txt", "department": "Operations",
         "title": "Channel export: #it-help", "content": """
# Channel export: #it-help

Channel: #it-help

Date: [[d:-1]]

Marco Bellini: Reminder that the access review for the ISO 27001 Certification closes this week. Managers who have
not confirmed their team's access will be contacted directly.

Tom Becker: Engineering is done as of today.
"""},
    ],
    "sap": [
        {"filename": "sap-open-purchase-orders.csv", "format": "csv", "department": "Procurement",
         "title": "SAP export: open purchase orders", "content": [
             ["Purchase order", "Supplier", "Item", "Value EUR", "Ordered on", "Requested delivery", "Status"],
             ["4500012871", "Helvetia Components AG", "220 Rev C sensor PCB assemblies", 2816, "[[iso:-6]]",
              "[[iso:22]]", "Confirmed"],
             ["4500012866", "Vertex IT Distribution B.V.", "12 laptops", 15480, "[[iso:-12]]", "[[iso:4]]",
              "Confirmed"],
             ["4500012859", "Orbis Packaging Sp. z o.o.", "Packaging materials", 3920, "[[iso:-15]]", "[[iso:-2]]",
              "Delivered"],
             ["4500012851", "Meridian Logistics S.r.l.", "Freight, month to date", 11200, "[[iso:-18]]", "",
              "Blocked: invoice dispute"]]},
        {"filename": "sap-supplier-master-changes.csv", "format": "csv", "department": "Procurement",
         "title": "SAP export: supplier master data changes", "content": [
             ["Supplier", "Field", "Old value", "New value", "Changed by", "Changed on"],
             ["Castellan Talent Partners Lda", "Contact e-mail", "old address", "new address", "Stefan Novak",
              "[[iso:-7]]"],
             ["Orbis Packaging Sp. z o.o.", "Bank details", "verified", "verified again by call-back",
              "Amélie Laurent", "[[iso:-10]]"]]},
    ],
    "salesforce": [
        {"filename": "salesforce-open-opportunities.csv", "format": "csv", "department": "Sales",
         "title": "Salesforce export: open opportunities", "content": [
             ["Opportunity", "Account", "Owner", "Stage", "Amount EUR", "Close date"],
             ["Platform renewal, three years", "Alpine Retail Group", "Camille Dubois", "Negotiation", 3690000,
              "[[iso:120]]"],
             ["Energy reporting pilot", "Iberia Retail Partners", "Sara Lindholm", "Proposal", 96000, "[[iso:45]]"],
             ["Campus rollout", "Porto Urban Development", "Sara Lindholm", "Proposal", 142000, "[[iso:60]]"],
             ["Clinic expansion", "Lakeside Clinics Group", "Camille Dubois", "Qualification", 74000,
              "[[iso:90]]"]]},
        {"filename": "salesforce-account-notes-alpine.txt", "format": "txt", "department": "Sales",
         "title": "Salesforce export: account notes for Alpine Retail Group", "content": """
# Salesforce export: account notes for Alpine Retail Group

Date: [[d:-4]]

Account owner: Camille Dubois

Alpine Retail Group received the renewal offer: a 3% discount tied to a three-year renewal and settlement of the
overdue invoices. The finance director asked for one week to answer. The weekly delivery report is sent every
Friday by Niklas Bauer.
"""},
    ],
    "workday": [
        {"filename": "workday-headcount-by-department.csv", "format": "csv", "department": "HR",
         "title": "Workday export: headcount by department", "content": [
             ["Department", "Headcount", "Open positions"],
             ["Engineering", 46, 3], ["Sales", 22, 6], ["Operations", 20, 1], ["Finance", 12, 0], ["HR", 10, 0],
             ["Procurement", 10, 1]]},
        {"filename": "workday-open-positions.csv", "format": "csv", "department": "HR",
         "title": "Workday export: open positions", "content": [
             ["Position", "Department", "Location", "Hiring manager", "Opened on"],
             ["Account executive", "Sales", "Lisbon", "Sara Lindholm", "[[iso:-40]]"],
             ["Solution engineer", "Sales", "Lisbon", "Sara Lindholm", "[[iso:-40]]"],
             ["Embedded engineer", "Engineering", "Turin", "Katarzyna Nowak", "[[iso:-21]]"],
             ["Goods receipt operator", "Operations", "Turin", "Ingrid Larsen", "[[iso:-9]]"]]},
    ],
    "microsoft_dynamics": [
        {"filename": "dynamics-invoice-status.csv", "format": "csv", "department": "Finance",
         "title": "Dynamics export: supplier invoice status", "content": [
             ["Invoice", "Supplier", "Amount EUR", "Due date", "Status"],
             ["INV-88213", "Meridian Logistics S.r.l.", 11900, "[[iso:-12]]", "On hold: service credit pending"],
             ["INV-88240", "Meridian Logistics S.r.l.", 11500, "[[iso:-3]]", "On hold: service credit pending"],
             ["INV-88251", "Nordlicht Cloud GmbH", 30300, "[[iso:9]]", "Approved"],
             ["INV-88267", "Sentinel Security Services GmbH", 14800, "[[iso:18]]", "Approved"]]},
        {"filename": "dynamics-payment-run-summary.txt", "format": "txt", "department": "Finance",
         "title": "Dynamics export: payment run summary", "content": """
# Dynamics export: payment run summary

Date: [[d:-2]]

Prepared by: Amélie Laurent

The weekly payment run paid 41 supplier invoices. Two invoices of Meridian Logistics S.r.l. were excluded because
the service credits for late deliveries are still open. No payment was made without a matching goods receipt.
"""},
    ],
    "microsoft_excel": [
        {"filename": "rollout-store-tracker.xlsx", "format": "xlsx", "department": "Sales",
         "title": "Alpine Rollout Store Tracker", "content": [("Stores", [
             ["Store", "Region", "Planned go-live", "Status"],
             ["Innsbruck Mitte", "Tyrol", "[[iso:-30]]", "Live"],
             ["Klagenfurt Sued", "Carinthia", "[[iso:-10]]", "Waiting for sensors"],
             ["Bregenz Hafen", "Vorarlberg", "[[iso:-5]]", "Waiting for sensors"],
             ["Villach West", "Carinthia", "[[iso:3]]", "Waiting for sensors"],
             ["Graz Nord", "Styria", "[[iso:-20]]", "Live"]])]},
        {"filename": "validation-test-matrix.xlsx", "format": "xlsx", "department": "Engineering",
         "title": "Project Alpha Validation Test Matrix", "content": [("Test cases", [
             ["Test case", "Requirement", "Batch 1 result", "Owner"],
             ["Battery life", "5 years", "Passed", "Lea Fischer"],
             ["Radio range through one concrete wall", "16 metres", "Failed", "Katarzyna Nowak"],
             ["Mesh recovery after gateway loss", "10 of 10 runs", "Failed", "Lea Fischer"],
             ["Occupancy detection accuracy", "95%", "Passed", "Lea Fischer"]])]},
    ],
    "google_sheets": [
        {"filename": "lisbon-hiring-tracker.csv", "format": "csv", "department": "HR",
         "title": "Lisbon Hiring Tracker", "content": [
             ["Role", "Candidates in process", "Offer made", "Start date"],
             ["Account executive 1", 2, "yes", "[[iso:20]]"],
             ["Account executive 2", 3, "no", ""],
             ["Solution engineer 1", 2, "yes", "[[iso:34]]"]]},
        {"filename": "marketing-events-plan.csv", "format": "csv", "department": "Sales",
         "title": "Marketing Events Plan", "content": [
             ["Event", "City", "Date", "Owner", "Budget EUR"],
             ["Smart Building Days", "Munich", "[[iso:50]]", "Federico Bianchi", 18000],
             ["Iberia Energy Forum", "Lisbon", "[[iso:80]]", "Sara Lindholm", 12000]]},
    ],
    "postgresql": [
        {"filename": "reporting-view-platform-usage.csv", "format": "csv", "department": "Engineering",
         "title": "Reporting view: platform usage by customer", "content": [
             ["Customer", "Active sites", "Sensors online", "Energy saving %"],
             ["Alpine Retail Group", 86, 10320, 11],
             ["Rheinland Facilities GmbH", 41, 3980, 8],
             ["Ligure Hospitals Network", 12, 2140, 9],
             ["NordHaus Property AB", 27, 2650, 7]]},
        {"filename": "reporting-view-incidents.csv", "format": "csv", "department": "Engineering",
         "title": "Reporting view: platform incidents", "content": [
             ["Incident", "Date", "Service", "Duration minutes", "Root cause"],
             ["INC-204", "[[iso:-16]]", "Telemetry ingestion", 38, "Queue backlog during parallel running"],
             ["INC-207", "[[iso:-6]]", "Customer-facing API", 12, "Certificate renewal"]]},
    ],
    "mysql": [
        {"filename": "warehouse-db-pick-errors.csv", "format": "csv", "department": "Operations",
         "title": "Warehouse database: picking errors by week", "content": [
             ["Week starting", "Picks", "Errors", "Error rate %"],
             ["[[iso:-28]]", 4180, 31, 0.7], ["[[iso:-21]]", 4320, 29, 0.7], ["[[iso:-14]]", 3990, 30, 0.8],
             ["[[iso:-7]]", 4410, 33, 0.7]]},
        {"filename": "warehouse-db-goods-receipts.csv", "format": "csv", "department": "Operations",
         "title": "Warehouse database: duplicate goods receipts", "content": [
             ["Date", "Purchase order", "Posted twice", "Corrected by"],
             ["[[iso:-50]]", "4500012712", "yes", "Amélie Laurent"],
             ["[[iso:-48]]", "4500012719", "yes", "Amélie Laurent"],
             ["[[iso:-47]]", "4500012725", "yes", "Stefan Novak"]]},
    ],
}
