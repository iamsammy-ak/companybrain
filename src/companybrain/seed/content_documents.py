"""Demo business documents of NovaTech Solutions (fictional).

Each entry is rendered into a real file (PDF, DOCX, XLSX, CSV, TXT or PPTX) at seed time and then ingested through
the same pipeline as an upload. Date tokens are replaced relative to the reference date ``T``:

``[[d:-30]]``  a long date 30 days before T          ``[[iso:-30]]``  the same as ``YYYY-MM-DD``
``[[my:-30]]`` month and year                         ``[[q:0]]``      the quarter, e.g. ``Q1 2026``
``[[d:fin]]``  a named anchor (meeting dates, see ``seeder.anchors``)

``access`` is ``(visibility, departments, users)``; ``offset`` is the document date in days from T.
"""

from __future__ import annotations

from typing import Any

PF = ("department", ["Procurement", "Finance"], [])
FINANCE = ("department", ["Finance"], [])
COMPANY = ("company", [], [])

DOCUMENTS: list[dict[str, Any]] = [
    # ------------------------------------------------------------------------------------------- procurement
    {
        "slug": "helvetia_master_supply_agreement", "title": "Master Supply Agreement - Helvetia Components AG",
        "filename": "helvetia-master-supply-agreement.pdf", "format": "pdf", "owner": "Giulia Fontana",
        "access": PF, "offset": -140, "expect_type": "contract", "expect_department": "Procurement",
        "body": """
# Master Supply Agreement

- Agreement number: MSA-2041
- Date: [[d:-140]]
- Owner: Giulia Fontana
- Parties: NovaTech Solutions S.p.A. and Helvetia Components AG

## 1. Parties and purpose

This Master Supply Agreement is made between NovaTech Solutions S.p.A., Turin, Italy (the Buyer) and Helvetia
Components AG, Winterthur, Switzerland (the Supplier). The Supplier is appointed as the primary supplier of sensor
PCB assemblies for the Buyer's smart-building sensor products, including the next-generation sensor hub developed
under Project Alpha. The agreement sets the commercial and quality terms for all purchase orders placed by the
Buyer during its term.

## 2. Term

This agreement is effective from [[d:-140]] and expires on [[d:955]]. It renews for successive periods of twelve
months unless either of the parties gives written notice of at least 90 days before the end of the current period.

## 3. Prices and payment terms

Unit prices are fixed for the first twelve months as set out in Schedule A and are reviewed once a year against the
agreed component price index. Payment terms: Net 45 days from the date of a correct invoice. Invoices are issued on
delivery and sent to the Buyer's accounts payable team. Late payment interest is 4% above the European Central Bank
base rate. Volume rebates of 2% apply above 40,000 assemblies per calendar year.

## 4. Delivery and lead time

The standard lead time is 4 weeks from purchase order to delivery at the Buyer's Turin site, delivered DAP. The
Supplier holds a rolling safety stock of two weeks of forecast demand. If a delivery is more than five working days
late, the Buyer may claim a service credit of 1% of the order value per week of delay, capped at 5%.

## 5. Quality

The Supplier guarantees a defect rate of no more than 1.0% per delivered batch, measured at the Buyer's incoming
inspection. The pilot batch delivered during supplier evaluation showed a defect rate of 0.6%. Batches above the
guaranteed rate are reworked or replaced at the Supplier's cost within ten working days. The Buyer may audit the
Supplier's production site once per year with four weeks' notice.

## 6. Liability and termination

Liability of each of the parties is limited to the value of the orders placed in the preceding twelve months, except
for wilful misconduct. Either of the parties may terminate the agreement for material breach that is not remedied
within 30 days of written notice. Termination does not affect purchase orders already confirmed.

## 7. Governing law

This agreement is governed by Italian law. The courts of Turin have exclusive jurisdiction.

## 8. Signatures

Signed for and on behalf of NovaTech Solutions S.p.A. by Luca Ferraro, Head of Procurement, and Sofia Ricci, Chief
Financial Officer. Signed for and on behalf of Helvetia Components AG by its managing director. Contract owner at
NovaTech: Giulia Fontana, Supplier Quality & Contracts Manager.
""",
    },
    {
        "slug": "baltic_circuit_works_quotation", "title": "Quotation Q-2291 - Baltic Circuit Works",
        "filename": "baltic-circuit-works-quotation-q2291.pdf", "format": "pdf", "owner": "Nadia Haddad",
        "access": PF, "offset": -175, "expect_type": "quotation", "expect_department": "Procurement",
        "body": """
# Quotation Q-2291: Sensor PCB Assemblies

- Date: [[d:-175]]
- Prepared by: Nadia Haddad
- Supplier: Baltic Circuit Works OÜ, Tartu, Estonia

## 1. Summary of the offer

Baltic Circuit Works OÜ submitted this quotation in response to NovaTech's request for quotation for sensor PCB
assemblies. We are pleased to offer manufacturing and assembly of the four-layer sensor board in annual volumes of
30,000 to 50,000 units. The quotation was received by Nadia Haddad, Senior Buyer, and filed for the sensor PCB
sourcing evaluation.

## 2. Commercial terms

- Unit price: EUR 11.96 per assembly at 40,000 units per year, which is 8% below the reference offer.
- Tooling: one-off charge of EUR 14,500.
- Payment terms: Net 30 days from invoice date.
- Delivery: DAP Turin, lead time 6 weeks from purchase order.
- Validity of this offer: 90 days from the date of the quotation.

## 3. Quality statement

Baltic Circuit Works states a target defect rate below 1.5% and offers automated optical inspection on all boards.
A pilot batch of 500 units can be produced within five weeks of a pilot purchase order for incoming inspection by
the customer.

## 4. Notes from procurement

The unit price is the lowest received. The longer lead time and the absence of a local safety stock need to be
weighed against the price advantage. A pilot batch has been ordered so that the hardware team can measure the
defect rate before a recommendation is made.
""",
    },
    {
        "slug": "supplier_onboarding_sheet", "title": "Supplier Onboarding Sheet",
        "filename": "supplier-onboarding-sheet.xlsx", "format": "xlsx", "owner": "Stefan Novak",
        "access": PF, "offset": -30, "expect_type": "spreadsheet", "expect_department": "Procurement",
        "sheets": [
            ("Onboarded suppliers", [
                ["Supplier", "Country", "Category", "Payment terms", "Contract reference", "Onboarded on",
                 "Master data owner", "Status"],
                ["Helvetia Components AG", "CH", "Sensor PCB assemblies", "Net 30", "MSA-2041", "[[iso:-135]]",
                 "Stefan Novak", "Active"],
                ["Nordlicht Cloud GmbH", "DE", "Cloud hosting", "Net 30", "HOST-118", "[[iso:-98]]",
                 "Stefan Novak", "Active"],
                ["Meridian Logistics S.r.l.", "IT", "Freight and warehousing", "Net 30", "FA-0932", "[[iso:-320]]",
                 "Stefan Novak", "Active"],
                ["Vertex IT Distribution B.V.", "NL", "IT hardware", "Net 30", "PO terms", "[[iso:-410]]",
                 "Stefan Novak", "Active"],
                ["Aurum Office Supply S.p.A.", "IT", "Office equipment", "Net 30", "PO terms", "[[iso:-530]]",
                 "Stefan Novak", "Active"],
                ["Lumen Workspace Ltd", "IE", "Monitors and peripherals", "Net 30", "PO terms", "[[iso:-240]]",
                 "Stefan Novak", "Active"],
                ["Castellan Talent Partners Lda", "PT", "Recruitment agency", "Net 14", "RSA-07", "[[iso:-110]]",
                 "Stefan Novak", "Active"],
                ["Sentinel Security Services GmbH", "AT", "Security audits", "Net 30", "ENG-ISO-01", "[[iso:-55]]",
                 "Stefan Novak", "Active"],
                ["Orbis Packaging Sp. z o.o.", "PL", "Packaging materials", "Net 60", "PO terms", "[[iso:-600]]",
                 "Stefan Novak", "Active"],
            ]),
            ("Onboarding checklist", [
                ["Step", "Owner", "Requirement"],
                ["1", "Buyer", "Supplier questionnaire and company registration extract received"],
                ["2", "Giulia Fontana", "Quality assessment or audit report filed"],
                ["3", "Giulia Fontana", "Contract or purchase terms signed and filed"],
                ["4", "Stefan Novak", "Supplier master data created in SAP with payment terms from the contract"],
                ["5", "Amélie Laurent", "Bank details verified by call-back before the first payment"],
            ]),
        ],
    },
    {
        "slug": "supplier_evaluation_report_sensor_pcb", "title": "Supplier Evaluation Report - Sensor PCB Sourcing",
        "filename": "supplier-evaluation-report-sensor-pcb.docx", "format": "docx", "owner": "Luca Ferraro",
        "access": COMPANY, "offset": -150, "expect_type": "report", "expect_department": "Procurement",
        "body": """
# Supplier Evaluation Report: Sensor PCB Sourcing

- Date: [[d:-150]]
- Author: Luca Ferraro
- Test data: Katarzyna Nowak
- Approval: Sofia Ricci

## Purpose

This report evaluates two candidate suppliers for the sensor PCB assemblies used in current products and in the
next-generation hub of Project Alpha, and recommends one of them as primary supplier. The two candidates are
Supplier A (Helvetia Components AG, Switzerland) and Supplier B (Baltic Circuit Works OÜ, Estonia).

## Evaluation criteria

Procurement and Engineering agreed three criteria before the pilot batches were ordered: quality, measured as the
defect rate of a pilot batch at incoming inspection; lead time from purchase order to delivery in Turin; and unit
price at 40,000 assemblies per year. Quality and lead time were weighted above unit price because a sensor that
fails in a customer's building costs far more than the board itself.

## Results

| Criterion | Supplier A (Helvetia) | Supplier B (Baltic) |
| Defect rate in the pilot batch | 0.6% | 3.1% |
| Lead time to Turin | 4 weeks | 6 weeks |
| Unit price | reference price | 8% cheaper per unit |
| Safety stock | two weeks held locally | none |

Katarzyna Nowak tested a pilot batch of 500 boards from each supplier. Supplier B was 8% cheaper per unit, but its
pilot batch showed a 3.1% defect rate against 0.6% for Supplier A, mostly solder bridging on the fine-pitch
connector. Supplier B also quoted a 6-week lead time against 4 weeks for Supplier A.

## Cost of quality

At the expected field failure cost, a 3.1% defect rate would more than cancel the 8% price advantage: rework,
returns and site visits were estimated at EUR 61,000 per year for Supplier B against EUR 12,000 for Supplier A.
The shorter lead time of Supplier A also reduces the stock NovaTech has to hold for Project Alpha.

## Recommendation

Luca Ferraro recommends Helvetia Components AG as primary supplier of sensor PCB assemblies, based on quality and
lead time rather than unit price. Baltic Circuit Works OÜ is not selected and may be asked to quote again if its
defect rate improves.

## Approval

Decision: Helvetia Components AG has been selected over Baltic Circuit Works OÜ as primary supplier of sensor PCB
assemblies, because quality and lead time outweigh the lower unit price. The selection was recommended by Luca
Ferraro with test data from Katarzyna Nowak and approved by Sofia Ricci on [[d:-148]]. Giulia Fontana will
negotiate the master supply agreement.
""",
    },
    {
        "slug": "procurement_policy", "title": "Procurement Policy",
        "filename": "procurement-policy.pdf", "format": "pdf", "owner": "Luca Ferraro",
        "access": COMPANY, "offset": -280, "expect_type": "policy", "expect_department": "Procurement",
        "body": """
# Procurement Policy

- Date: [[d:-280]]
- Policy owner: Luca Ferraro
- Applies to all employees who request, approve or place orders

## 1. Purpose

This policy sets out how NovaTech Solutions buys goods and services so that spending is approved by the right
people, suppliers are treated fairly and every purchase can be traced from requisition to payment.

## 2. Purchase requisitions and purchase orders

Every purchase starts with a purchase requisition in SAP. Purchase requisitions up to EUR 1,000 are approved
automatically. Purchase orders always need the approval of the Procurement Manager. Purchase orders above
EUR 25,000 also need the Finance Manager, and purchase orders above EUR 100,000 also need an Executive. Nobody
approves their own request.

## 3. Quotations

For purchases above EUR 5,000 the buyer must obtain three quotations and record them with the requisition. As an
example, the monitor refresh was quoted by Aurum Office Supply S.p.A., Vertex IT Distribution B.V. and Lumen
Workspace Ltd before an order was placed. Vertex IT Distribution B.V. is the preferred supplier for IT hardware,
but preferred status does not remove the need for comparison above the threshold.

## 4. Supplier selection

Suppliers of production components are selected on quality, lead time and total cost, in that order of weight, and
the evaluation is recorded in a supplier evaluation report. A new supplier must complete supplier onboarding before
the first purchase order is released.

## 5. Contracts

Supply agreements and framework agreements are negotiated by Procurement and reviewed by Finance. The Supplier
Quality & Contracts Manager keeps the signed contract and its key terms, including payment terms, notice periods
and expiry dates. Payment terms in the supplier master data must be taken from the signed contract.

## 6. Receiving and payment

Goods are received against the purchase order. Accounts payable pays an invoice only when it matches the purchase
order and the goods receipt. Exceptions are escalated to the Head of Procurement.

## 7. Compliance

Splitting an order to stay below an approval threshold is not permitted. Breaches of this policy are reported to
the Head of Procurement and the Chief Financial Officer.
""",
    },
    {
        "slug": "meridian_logistics_framework_agreement",
        "title": "Framework Agreement - Meridian Logistics S.r.l.",
        "filename": "meridian-logistics-framework-agreement.pdf", "format": "pdf", "owner": "Giulia Fontana",
        "access": PF, "offset": -325, "expect_type": "contract", "expect_department": "Procurement",
        "body": """
# Framework Agreement for Freight and Warehousing Services

- Agreement number: FA-0932
- Date: [[d:-325]]
- Owner: Giulia Fontana
- Parties: NovaTech Solutions S.p.A. and Meridian Logistics S.r.l.

## 1. Scope

This framework agreement is made between NovaTech Solutions S.p.A. (the Customer) and Meridian Logistics S.r.l.,
Novara, Italy (the Carrier). The Carrier provides road freight from the Customer's Turin warehouse to customer
sites in Italy, Austria, Germany and Switzerland, and overflow warehousing of up to 300 pallet places.

## 2. Term and renewal

This agreement is effective from [[d:-325]] and expires on [[d:40]]. It does not renew automatically. The parties
will meet at least 60 days before the expiry date to agree a renewal or an orderly handover.

## 3. Service levels

The Carrier commits to on-time delivery of at least 95% of shipments per calendar month, where on time means
delivery on the confirmed delivery date. For every month below 95% the Customer receives a service credit of 3% of
that month's freight charges. Three consecutive months below 90% entitle the Customer to terminate the agreement
with 30 days' notice.

## 4. Prices and payment terms

Freight is charged per pallet and distance band as set out in the rate card. Payment terms: Net 30 days from the
date of invoice. The Customer may withhold disputed amounts until a service credit has been agreed.

## 5. Liability and insurance

The Carrier is liable for loss of or damage to goods in its custody up to EUR 250,000 per event and maintains
insurance for that amount.

## 6. Termination

Either of the parties may terminate the agreement for material breach not remedied within 30 days of written
notice. On termination the Carrier returns all goods held in overflow warehousing within ten working days.

## 7. Signatures

Signed for and on behalf of NovaTech Solutions S.p.A. by Luca Ferraro, Head of Procurement. Signed for and on
behalf of Meridian Logistics S.r.l. by its commercial director. Contract owner at NovaTech: Giulia Fontana.
""",
    },
    {
        "slug": "meridian_delivery_performance", "title": "Meridian Logistics Delivery Performance",
        "filename": "meridian-delivery-performance.csv", "format": "csv", "owner": "Ingrid Larsen",
        "access": COMPANY, "offset": -7, "expect_type": "spreadsheet", "expect_department": "Operations",
        "rows": [
            ["Shipment", "Carrier", "Customer", "Destination", "Confirmed delivery", "Actual delivery", "Days late",
             "Status"],
            ["SH-4411", "Meridian Logistics", "Alpine Retail Group", "Innsbruck", "[[iso:-52]]", "[[iso:-52]]", 0,
             "On time"],
            ["SH-4418", "Meridian Logistics", "Alpine Retail Group", "Salzburg", "[[iso:-45]]", "[[iso:-38]]", 7,
             "Delivered late"],
            ["SH-4423", "Meridian Logistics", "Rheinland Facilities GmbH", "Cologne", "[[iso:-41]]", "[[iso:-41]]",
             0, "On time"],
            ["SH-4427", "Meridian Logistics", "Alpine Retail Group", "Graz", "[[iso:-38]]", "[[iso:-29]]", 9,
             "Delivered late"],
            ["SH-4432", "Meridian Logistics", "Alpine Retail Group", "Linz", "[[iso:-33]]", "[[iso:-27]]", 6,
             "Delivered late"],
            ["SH-4436", "Meridian Logistics", "Ligure Hospitals Network", "Genoa", "[[iso:-30]]", "[[iso:-30]]", 0,
             "On time"],
            ["SH-4440", "Meridian Logistics", "Alpine Retail Group", "Innsbruck", "[[iso:-26]]", "[[iso:-15]]", 11,
             "Delivered late"],
            ["SH-4445", "Meridian Logistics", "Alpine Retail Group", "Klagenfurt", "[[iso:-21]]", "", 14,
             "Overdue, not yet delivered"],
            ["SH-4449", "Meridian Logistics", "Lakeside Clinics Group", "Zurich", "[[iso:-18]]", "[[iso:-17]]", 1,
             "Delivered late"],
            ["SH-4452", "Meridian Logistics", "Alpine Retail Group", "Bregenz", "[[iso:-14]]", "", 7,
             "Overdue, not yet delivered"],
            ["SH-4456", "Meridian Logistics", "Alpine Retail Group", "Villach", "[[iso:-10]]", "", 3,
             "Overdue, not yet delivered"],
            ["SH-4460", "Meridian Logistics", "Campus Verdi Foundation", "Parma", "[[iso:-8]]", "[[iso:-8]]", 0,
             "On time"],
        ],
    },
    {
        "slug": "sap_procurement_lessons_learned", "title": "SAP Procurement Implementation - Lessons Learned",
        "filename": "sap-procurement-implementation-lessons-learned.docx", "format": "docx",
        "owner": "Stefan Novak", "access": COMPANY, "offset": -300, "expect_type": "lessons_learned",
        "expect_department": "Procurement",
        "body": """
# SAP Procurement Implementation: Lessons Learned

- Date: [[d:-300]]
- Author: Stefan Novak
- Executive sponsor: Luca Ferraro

## Background

The SAP Procurement Implementation replaced e-mail approvals and spreadsheets with purchase requisitions, approval
workflows and supplier master data in SAP. Stefan Novak led the project as project lead, with Luca Ferraro as
executive sponsor, Nadia Haddad and Giulia Fontana representing buyers and contracts, Amélie Laurent for accounts
payable and Marco Bellini for IT. The system went live on [[d:-320]] and the project was closed on [[d:-300]].

## What went well

The pilot with the hardware buyers found most problems before go-live. Training in small groups, built around each
team's real requisitions, meant that adoption reached 90% of requisitions within four weeks. Running the old and
the new approval route in parallel for two weeks avoided blocked orders.

## What we would do differently

Supplier master-data cleansing took twice the plan. We had estimated five weeks and needed ten, because 38% of
supplier records had duplicate entries, missing tax numbers or outdated payment terms. Next time the cleansing
should start before the design phase, with a named owner per supplier category.

The approval workflow design was the critical path. Every change to the approval thresholds forced a new round of
testing, and the thresholds were still being discussed three weeks before go-live. The approval matrix should be
agreed and signed off by Finance before configuration starts.

Reporting was added late. Buyers asked for open-order and spend reports only after go-live, and the first versions
had to be built in a hurry.

## Recommendations for future system projects

- Start data cleansing first and give it an owner; treat it as a workstream, not a task.
- Freeze the approval matrix before configuration and change it only through a documented change request.
- Involve accounts payable from the start, because invoice matching depends on clean purchase orders.
- Keep a parallel run for at least two weeks.
- Plan reporting requirements together with the process design.

## Open points handed over

Stefan Novak remains the contact for approval workflows and supplier master data in SAP. Payment terms in the
master data are still being reconciled with the signed contracts by Giulia Fontana and Stefan Novak.
""",
    },
    {
        "slug": "sap_procurement_cutover_plan", "title": "SAP Procurement Cutover Plan",
        "filename": "sap-procurement-cutover-plan.xlsx", "format": "xlsx", "owner": "Stefan Novak",
        "access": COMPANY, "offset": -340, "expect_type": "plan", "expect_department": "Procurement",
        "sheets": [
            ("Cutover tasks", [
                ["Task", "Workstream", "Owner", "Planned date", "Status", "Comment"],
                ["Freeze supplier master data in the legacy list", "Master data", "Stefan Novak", "[[iso:-334]]",
                 "Done", "Freeze announced to all buyers"],
                ["Final supplier master-data load into SAP", "Master data", "Stefan Novak", "[[iso:-330]]", "Done",
                 "Second load after cleansing overran"],
                ["Approval workflow configuration sign-off", "Approval workflows", "Luca Ferraro", "[[iso:-329]]",
                 "Done", "Thresholds confirmed by Finance"],
                ["Open purchase orders migrated", "Purchase orders", "Nadia Haddad", "[[iso:-326]]", "Done",
                 "214 open orders"],
                ["Invoice matching test with accounts payable", "Accounts payable", "Amélie Laurent",
                 "[[iso:-325]]", "Done", "Three-way match tested"],
                ["User roles and authorisations created", "IT", "Marco Bellini", "[[iso:-324]]", "Done", ""],
                ["Contract references linked to suppliers", "Contracts", "Giulia Fontana", "[[iso:-323]]", "Done",
                 ""],
                ["Go-live of SAP procurement", "Project", "Stefan Novak", "[[iso:-320]]", "Done",
                 "Parallel run for two weeks"],
                ["Hypercare review and project closure", "Project", "Stefan Novak", "[[iso:-300]]", "Done",
                 "Lessons learned recorded"],
            ]),
        ],
    },
    # ------------------------------------------------------------------------------------------- HR
    {
        "slug": "remote_working_policy_v1", "title": "Remote Working Policy v1",
        "filename": "remote-working-policy-v1.docx", "format": "docx", "owner": "Hannah Vogel",
        "access": COMPANY, "offset": -500, "expect_type": "policy", "expect_department": "HR",
        "body": """
# Remote Working Policy v1

- Version: 1
- Date: [[d:-500]]
- Policy owner: Hannah Vogel
- Applies to all employees

## Purpose

This policy explains how employees of NovaTech Solutions may work remotely. It balances flexibility for employees
with the need for teams to meet in person.

## Remote days

Employees may work remotely for up to 2 remote days per week, agreed with their manager. There is no fixed day on
which teams must be in the office; each manager arranges presence for their own team.

## Working hours

Employees working remotely keep their normal working hours and must be reachable by phone and chat between 09:00
and 17:00 CET.

## Working from another country

Working remotely from another country is not covered by this policy and needs individual approval from HR and
Finance in every case.

## Equipment and security

Remote work is done on a company laptop. The Information Security Policy applies at home in the same way as in the
office.

## Review

HR reviews this policy once a year.
""",
    },
    {
        "slug": "remote_working_policy_v2", "title": "Remote Working Policy v2",
        "filename": "remote-working-policy-v2.docx", "format": "docx", "owner": "Hannah Vogel",
        "access": COMPANY, "offset": -124, "expect_type": "policy", "expect_department": "HR",
        "body": """
# Remote Working Policy v2

- Version: 2
- Date: [[d:-124]]
- Policy owner: Hannah Vogel
- Applies to all employees

## Purpose

This policy explains how employees of NovaTech Solutions may work remotely. Version 2 is effective from
[[d:-122]] and supersedes Remote Working Policy v1.

## Remote days

Employees may work remotely for up to 3 remote days per week, agreed with their manager. Tuesday is the team anchor
day: every team is in the office on Tuesdays so that planning, reviews and cross-team meetings can happen in
person.

## Core hours

Core hours are 10:00 to 16:00 CET. Employees working remotely are available for meetings and calls during core
hours and arrange the rest of their working time with their manager.

## Working from another country

Working remotely from another country is limited to 20 days per year and needs HR approval before travel, because
of tax, social security and data protection rules. Requests are sent to HR at least two weeks in advance.

## Equipment and security

Remote work is done on a company laptop with disk encryption and the company VPN. The Information Security Policy
applies at home in the same way as in the office. Confidential documents are not printed at home.

## Exceptions

Roles that need to be on site, such as warehouse and laboratory roles, follow the arrangements of their department.
Managers may agree a temporary exception for up to four weeks; longer exceptions need the approval of the Head of
People.

## What changed from version 1

Version 1 allowed 2 remote days per week and had no anchor day. Version 2 raises the limit to 3 remote days,
introduces Tuesday as the team anchor day, defines core hours and adds a clear rule for working from another
country.

## Review

HR reviews this policy once a year. Questions go to Hannah Vogel, Head of People.
""",
    },
    {
        "slug": "hr_onboarding_guide", "title": "HR Onboarding Guide",
        "filename": "hr-onboarding-guide.pdf", "format": "pdf", "owner": "Chiara Romano",
        "access": COMPANY, "offset": -13, "expect_type": "guide", "expect_department": "HR",
        "body": """
# HR Onboarding Guide

- Date: [[d:-13]]
- Owner: Chiara Romano
- Part of the Onboarding Revamp project

## 1. Welcome

Welcome to NovaTech Solutions. This guide describes your first 90 days. It was rewritten as part of the Onboarding
Revamp, led by Chiara Romano with Hannah Vogel as sponsor, so that every new joiner has the same structured start
whatever their department.

## 2. Before your first day

HR sends your contract, the payroll form and the list of documents to bring. Marta Silva sets you up in payroll
and benefits. IT prepares your laptop, your accounts and your building badge; Marco Bellini is the contact for
access problems.

## 3. Your first week

On your first day you meet your manager and your buddy, a colleague from another team who helps you find your way
for the first three months. During the first week you complete the information security training, read the
company policies and attend the product introduction given by Engineering.

## 4. Policies to read in your first week

Please read the Expense Policy, the Information Security Policy and the Remote Working Policy v1, which allows up
to 2 remote days per week. Your manager will explain how the team organises office days.

## 5. Your first 30, 60 and 90 days

After 30 days you agree your objectives with your manager. After 60 days you give feedback on your onboarding to
HR. After 90 days your manager confirms the end of the probation period in a short review meeting.

## 6. Who to ask

- Contract, payroll and benefits: Marta Silva
- Recruitment and referrals: Oliver Brandt
- Policies and anything else about working here: Chiara Romano or Hannah Vogel
""",
    },
    {
        "slug": "payroll_summary_and_salary_review", "title": "Payroll Summary and Salary Review",
        "filename": "payroll-summary-and-salary-review.docx", "format": "docx", "owner": "Marta Silva",
        "access": ("confidential", [], []), "offset": -12, "department": "HR", "expect_type": "hr_record",
        "expect_department": "HR",
        "body": """
# Payroll Summary and Salary Review

- Classification: Confidential - HR only
- Date: [[d:-12]]
- Prepared by: Marta Silva
- For: Hannah Vogel

## Payroll summary for [[my:-30]]

Total gross payroll for [[my:-30]] was EUR 612,400 for 120 employees, including employer contributions of
EUR 141,900. Overtime payments were EUR 8,300, almost entirely in Operations during the warehouse backlog.

| Department | Headcount | Gross payroll |
| Engineering | 46 | EUR 268,700 |
| Sales | 22 | EUR 118,200 |
| Operations | 20 | EUR 84,600 |
| Finance | 12 | EUR 58,900 |
| HR | 10 | EUR 41,300 |
| Procurement | 10 | EUR 40,700 |

## Salary review proposal

The proposed salary review budget for the coming cycle is 3.4% of base payroll, about EUR 216,000 on an annual
basis. HR proposes to hold 0.6% of that budget back for market adjustments in Engineering, where three resignations
in the last two quarters cited pay.

## Points for decision

The Head of People is asked to confirm the 3.4% salary review budget and the hold-back for market adjustments
before the proposal goes to the Chief Financial Officer. Individual proposals are kept in the HR system and are
not part of this summary.
""",
    },
    # ------------------------------------------------------------------------------------------- engineering
    {
        "slug": "cloud_migration_decision_memo", "title": "Cloud Migration Decision Memo",
        "filename": "cloud-migration-decision-memo.pdf", "format": "pdf", "owner": "Alessandro Russo",
        "access": COMPANY, "offset": -102, "expect_type": "memo", "expect_department": "Engineering",
        "body": """
# Cloud Migration Decision Memo

- Date: [[d:-102]]
- Author: Alessandro Russo
- To: all Engineering and Operations staff
- Subject: outcome of the management meeting on the Cloud Migration

## 1. Decision

At the management meeting on [[d:mgmt]] management decided that the Cloud Migration will proceed as a phased
migration to Nordlicht Cloud GmbH, in its Frankfurt region so that customer data stays in the European Union. The
migration runs in three waves over nine months with a budget of EUR 480,000. Alessandro Russo leads the project and
Priya Nair is the executive sponsor.

## 2. Options that were considered

Three options were presented to management. Option 1 was a phased migration in three waves. Option 2 was a
big-bang cutover of the whole platform in one weekend. Option 3 was to stay hybrid, keeping the current
on-premises data centre and adding cloud capacity only for peaks.

## 3. Why the phased migration was chosen

The big-bang cutover was rejected because a single failed weekend would take every customer offline and there
would be no partial rollback. Staying hybrid or on-premises was rejected because the data centre hardware reaches
end of support next year and the replacement would cost about EUR 390,000 without solving the scaling problem.
The phased migration limits the risk per wave, lets the team learn between waves and keeps a rollback path for
each service.

## 4. The three waves

- Wave 1: internal tools, the staging environment and the reporting database.
- Wave 2: the telemetry ingestion pipeline and the customer-facing API.
- Wave 3: the core occupancy and energy platform and the decommissioning of the data centre.

## 5. Budget

The budget of EUR 480,000 covers migration services, parallel running of both environments and training. Hosting
fees at Nordlicht Cloud are operating costs and are not part of the project budget. Finance will decide how the
project costs are classified.

## 6. Next steps

Yusuf Demir prepares the landing zone at Nordlicht Cloud. Wave 1 starts within four weeks of this memo. Progress is
reported monthly to the management meeting.
""",
    },
    {
        "slug": "cloud_migration_architecture_plan", "title": "Cloud Migration Architecture and Wave Plan",
        "filename": "cloud-migration-architecture-and-wave-plan.pptx", "format": "pptx",
        "owner": "Alessandro Russo", "access": COMPANY, "offset": -5, "expect_type": "plan",
        "expect_department": "Engineering",
        "body": """
# Cloud Migration: Architecture and Wave Plan

Status update of [[d:-5]], prepared by Alessandro Russo

## Target architecture

- Target platform: Nordlicht Cloud GmbH, Frankfurt region, with all customer data stored in the European Union.
- Managed Kubernetes for services, managed PostgreSQL for transactional data, object storage for telemetry.
- Two availability zones; backups replicated to a second Nordlicht region in Germany.
- Network: private link between the Turin office and the cloud landing zone during the migration.

Notes: The architecture was reviewed by Priya Nair and Yusuf Demir before wave 1.

## Wave plan

- Wave 1 (complete): internal tools, staging environment and reporting database moved on [[d:-34]].
- Wave 2 (in progress): telemetry ingestion pipeline and customer-facing API; cutover planned for [[d:38]].
- Wave 3 (planned): core occupancy and energy platform, then decommissioning of the data centre by [[d:170]].

## Status of wave 2

- Telemetry ingestion runs in parallel in both environments since [[d:-12]].
- Load tests reached 1.4 times the current peak without errors.
- Open point: latency of the customer-facing API from Austrian sites is 18 milliseconds above target.
- Owner of the cutover runbook: Yusuf Demir.

## Budget and risks

- Budget EUR 480,000; spent to date EUR 212,000, in line with the plan.
- Risk: parallel running of both environments costs EUR 9,500 per month until wave 3 is complete.
- Risk: two engineers with deep knowledge of the data centre are also assigned to Data Platform v2.

Notes: Classification of project costs as capital or operating expenditure follows the decision of Finance.
""",
    },
    {
        "slug": "project_alpha_charter", "title": "Project Alpha Charter",
        "filename": "project-alpha-charter.docx", "format": "docx", "owner": "Emma Lindqvist",
        "access": COMPANY, "offset": -205, "expect_type": "charter", "expect_department": "Engineering",
        "body": """
# Project Alpha Charter

- Date: [[d:-205]]
- Author: Emma Lindqvist
- Executive sponsor: Priya Nair

## Project objectives

Project Alpha delivers the next-generation sensor hub for NovaTech's smart-building platform. The hub combines
occupancy, temperature, air quality and energy sensing in one device, halves installation time per room and runs
for five years on one battery. Emma Lindqvist is the project manager and Priya Nair is the executive sponsor.

## In scope

The hub hardware, its firmware, the provisioning app for installers and the changes to the platform needed to
receive the new telemetry format. Out of scope are changes to pricing and the retirement of the current sensor
family, which Sales will plan separately.

## Team

Katarzyna Nowak leads hardware design. Lea Fischer owns the test strategy and release quality. Tom Becker builds
the platform services that receive the new telemetry. The sensor PCB assemblies are supplied by Helvetia
Components AG.

## Milestones

- Design freeze: [[d:-120]]
- Hardware validation complete: [[d:35]]
- Pilot installation with a customer: [[d:70]]
- Start of production: [[d:95]]

## Success criteria

Installation time per room below ten minutes, a field failure rate below 0.5% in the first year and a bill of
materials below EUR 39 per hub at 40,000 units per year.

## Budget and governance

The project budget is EUR 620,000. The project is reviewed every two weeks in the Project Alpha review, chaired by
Emma Lindqvist, and reported monthly to the management meeting.

## Main risks

Dependence on a single source for the sensor PCB assemblies, radio certification lead times and the availability
of the test laboratory during validation.
""",
    },
    {
        "slug": "project_alpha_status_report", "title": "Project Alpha Status Report",
        "filename": "project-alpha-status-report.pdf", "format": "pdf", "owner": "Emma Lindqvist",
        "access": COMPANY, "offset": -8, "expect_type": "report", "expect_department": "Engineering",
        "body": """
# Project Alpha Status Report

- Date: [[d:-8]]
- Author: Emma Lindqvist
- Reporting period: the four weeks to [[d:-8]]

## 1. Overall status

Project Alpha is on track. The project is in the hardware validation phase and the milestone "hardware validation
complete" remains planned for [[d:35]]. Budget spent to date is EUR 371,000 of EUR 620,000, in line with the plan.

## 2. Progress in this period

The first validation batch of 200 hubs was built with Rev B sensor PCB assemblies from Helvetia Components AG.
Battery life tests project 5.3 years at the reference duty cycle. Installation trials with two installers averaged
eight minutes per room. The provisioning app passed its first usability test.

## 3. Issues

The Rev B boards showed an antenna matching problem that reduces radio range by about 12% in concrete buildings.
Katarzyna Nowak corrected the matching network in Rev C. Helvetia Components AG confirmed delivery of Rev C boards
within its standard lead time of 4 weeks.

## 4. Decisions needed

The Project Alpha review is asked to confirm a second validation batch with Rev C boards and to set the firmware
feature freeze, so that validation results are not disturbed by late changes.

## 5. Next period

Build the second validation batch, repeat the radio range tests, start pre-compliance testing for radio
certification and prepare the pilot installation.

## 6. Risks

Radio certification lead time remains the main schedule risk. The test laboratory is booked by Lea Fischer for the
two weeks after the second batch arrives.
""",
    },
    {
        "slug": "project_alpha_validation_test_report", "title": "Project Alpha Hardware Validation Test Report",
        "filename": "project-alpha-validation-test-report.txt", "format": "txt", "owner": "Lea Fischer",
        "access": COMPANY, "offset": -20, "expect_type": "test_report", "expect_department": "Engineering",
        "body": """
# Project Alpha Hardware Validation Test Report

Date: [[d:-20]]

Author: Lea Fischer

Batch under test: first validation batch, 200 hubs with Rev B sensor PCB assemblies from Helvetia Components AG

## Summary

The first validation batch of Project Alpha passed 41 of 44 test cases. Three test cases failed, all related to
radio range. Katarzyna Nowak traced the failures to the antenna matching network on the Rev B board and prepared a
Rev C layout.

## Test results

- Battery life: passed. Projected life is 5.3 years against a requirement of 5 years.
- Occupancy detection accuracy: passed. 97.2% against a requirement of 95%.
- Temperature and air quality accuracy: passed within the specified tolerance.
- Drop and vibration: passed.
- Radio range in open office space: passed, 38 metres.
- Radio range through one concrete wall: failed, 14 metres against a requirement of 16 metres.
- Radio range through two concrete walls: failed.
- Mesh recovery after gateway loss: failed in 2 of 10 runs because of the reduced range.

## Incoming inspection

Incoming inspection of the 200 Rev B boards found one defective board, a defect rate of 0.5%, consistent with the
0.6% measured in the supplier pilot batch.

## Conclusion and recommendation

The hardware is ready for a second validation batch once Rev C boards are available. Lea Fischer recommends
repeating all radio test cases and the mesh recovery test on the second batch, and freezing firmware features
before those tests start so that results are comparable.
""",
    },
    {
        "slug": "data_platform_v2_budget_note", "title": "Data Platform v2 Budget Note",
        "filename": "data-platform-v2-budget-note.txt", "format": "txt", "owner": "Rahul Mehta",
        "access": COMPANY, "offset": -8, "expect_type": "financial_record", "expect_department": "Engineering",
        "body": """
# Data Platform v2 Budget Note

Date: [[d:-8]]

Author: Rahul Mehta

Executive sponsor: Priya Nair

## Status

Data Platform v2 rebuilds the telemetry data platform as a lakehouse so that analytics no longer run on the
production database. The project is in progress and the ingestion layer is live for three pilot customers.

## Budget report

The approved budget is EUR 260,000. The forecast at completion is EUR 276,000, which is slightly over budget, by
about 6%. The overrun comes from two sources: storage costs during the period in which the old and the new
platform run in parallel, and four weeks of external support for the migration of historical telemetry.

## Dependencies

Data Platform v2 depends on wave 2 of the Cloud Migration, because the lakehouse storage will live on Nordlicht
Cloud. Two engineers are shared between both projects, which limits how fast either can move.

## Request

Rahul Mehta asks the sponsor to accept the forecast of EUR 276,000 or to reduce scope by postponing the migration
of telemetry older than three years. Jonas Keller has included both variants in the quarterly forecast.
""",
    },
    {
        "slug": "information_security_policy", "title": "Information Security Policy",
        "filename": "information-security-policy.docx", "format": "docx", "owner": "Daniel Weiss",
        "access": COMPANY, "offset": -200, "expect_type": "policy", "expect_department": "Operations",
        "body": """
# Information Security Policy

- Date: [[d:-200]]
- Policy owner: Daniel Weiss
- Applies to all employees, contractors and suppliers with access to company systems

## Purpose

This policy protects the information of NovaTech Solutions and of its customers. It is the top-level document of
the information security management system that Operations is preparing for certification.

## Access to systems

Access is granted on a need-to-know basis and requested through the IT service desk. Marco Bellini, IT Systems
Administrator, grants and removes access. Managers review the access of their team every six months. Accounts of
leavers are disabled on their last working day.

## Passwords and devices

Multi-factor authentication is mandatory for e-mail, the VPN and all administrative accounts. Company laptops are
encrypted and locked after five minutes without use. Personal devices may be used for e-mail and chat only.

## Classification of information

Information is classified as public, internal, confidential or restricted. Confidential and restricted documents,
such as HR case files, payroll data and board papers, are shared only with the people named in their access list.

## Incidents

Suspected security incidents, including lost devices and phishing e-mails that were opened, are reported to the IT
service desk within one hour. The Facilities & Quality Lead, Paolo Conti, keeps the incident register.

## Suppliers

Suppliers that process customer data sign a data processing agreement and are reviewed once a year. Penetration
tests are carried out by an independent security firm.

## Compliance

Breaches of this policy may lead to disciplinary action. Exceptions need written approval from the Chief Operating
Officer.
""",
    },
    {
        "slug": "warehouse_automation_pilot_plan", "title": "Warehouse Automation Pilot Plan",
        "filename": "warehouse-automation-pilot-plan.pdf", "format": "pdf", "owner": "Ingrid Larsen",
        "access": COMPANY, "offset": -150, "expect_type": "plan", "expect_department": "Operations",
        "body": """
# Warehouse Automation Pilot Plan

- Date: [[d:-150]]
- Author: Ingrid Larsen
- Executive sponsor: Daniel Weiss

## 1. Objective

The Warehouse Automation Pilot tests pick-to-light shelving and handheld scanners in the Turin warehouse. The aim
is to cut picking errors from 1.8% to below 0.5% and to raise picks per hour by 25% before a decision on a full
rollout. Ingrid Larsen leads the pilot and Daniel Weiss is the executive sponsor.

## 2. Scope of the pilot

Phase 1 equips two aisles with pick-to-light modules and introduces scanners for goods receipt. Phase 2 extends
the system to the packing stations and connects it to the SAP warehouse module. Paolo Conti supports the pilot for
quality measurements.

## 3. Timeline and milestones

- Phase 1 installation complete: [[d:-95]]
- Phase 1 measurement period: eight weeks to [[d:-40]]
- Phase 2 start: [[d:-30]]
- Pilot report and rollout recommendation: [[d:30]]

## 4. Budget

The pilot budget is EUR 130,000, of which EUR 78,000 is hardware and EUR 52,000 is integration work.

## 5. Risks

The integration between the scanners and the SAP warehouse module has not been tested by the vendor at another
customer. Peak season in the fourth quarter leaves little room for experiments on the warehouse floor.
""",
    },
    # ------------------------------------------------------------------------------------------- sales
    {
        "slug": "european_expansion_business_case", "title": "European Expansion Business Case",
        "filename": "european-expansion-business-case.pdf", "format": "pdf", "owner": "Sara Lindholm",
        "access": COMPANY, "offset": -125, "expect_type": "business_case", "expect_department": "Sales",
        "body": """
# European Expansion Business Case

- Date: [[d:-125]]
- Author: Sara Lindholm
- Executive sponsor: Javier Morales

## 1. Summary

This business case proposes the European Expansion: opening an office in Lisbon, hiring six people there and using
it as the base for the Iberian market, followed by growth in the DACH region from the Munich sales office. The
requested budget is EUR 350,000 for the first twelve months.

## 2. Responsibilities

Project lead: Sara Lindholm, Business Development Manager, Iberia, who is responsible for the European Expansion
project from the business case to the opening of the Lisbon office. Executive sponsor: Javier Morales, VP Sales,
who reports progress to the management meeting. Oliver Brandt supports recruitment and Federico Bianchi sets up
the sales forecast for the new region.

## 3. Market opportunity

Spain and Portugal have about 2,300 commercial buildings in NovaTech's target segment that must report energy use
under the new efficiency rules. Two prospects, Iberia Retail Partners and Porto Urban Development, have asked for
proposals. Competitors serve the region from abroad and none has local installation partners.

## 4. Plan

- Open the Lisbon office and sign the lease.
- Hire six people: two account executives, two solution engineers, one customer success manager and one office
  coordinator.
- Sign two installation partners in Portugal and Spain.
- From month nine, add two account executives in Munich for DACH growth.

## 5. Investment and return on investment

The budget of EUR 350,000 covers salaries for the first year, the office, recruitment fees and marketing.
Recruitment in Lisbon uses the agency Castellan Talent Partners Lda. The plan expects EUR 1.1 million of new
annual recurring revenue by the end of year two and payback within 22 months.

## 6. Risks

Hiring may take longer than planned in a competitive Lisbon market. Recruitment agency fees are budgeted at 18% of
first-year salary and must be watched. Local partners need training before they can install without support.
""",
    },
    {
        "slug": "alpine_retail_group_account_plan", "title": "Alpine Retail Group Account Plan",
        "filename": "alpine-retail-group-account-plan.docx", "format": "docx", "owner": "Camille Dubois",
        "access": COMPANY, "offset": -45, "expect_type": "account_plan", "expect_department": "Sales",
        "body": """
# Alpine Retail Group Account Plan

- Date: [[d:-45]]
- Account manager: Camille Dubois
- Customer success: Niklas Bauer

## Account overview

Alpine Retail Group, Innsbruck, Austria, is NovaTech's biggest customer and accounts for about 18% of revenue. The
group operates 140 stores in Austria and southern Germany and uses the platform for energy and occupancy
management in all of them.

## Current business

The Alpine Retail Rollout equips all 140 stores of Alpine Retail Group with the current sensor family. Niklas Bauer delivers the rollout
and Camille Dubois sponsors it on the customer side of the relationship. 86 stores are live. The remaining stores
were planned to be complete this quarter.

## Rollout delay

The rollout is delayed by about three weeks. Late deliveries by Meridian Logistics S.r.l. meant that installation
teams arrived at several stores before the sensors did. The customer's operations director has complained twice
and expects a recovery plan.

## Renewal

The platform contract comes up for renewal in five months. Alpine Retail Group has asked for a 7% renewal discount,
pointing to the rollout delay and to an offer from a competitor. A discount of that size on this account would
reduce annual revenue by about EUR 265,000.

## Relationship map

The chief operating officer of Alpine Retail Group sponsors the programme. The operations director runs the
rollout day to day. The finance director decides on the renewal terms.

## Objectives for the next two quarters

- Complete the rollout and recover the three-week delay.
- Renew the platform contract for three years with the smallest possible discount.
- Propose Project Alpha hubs for the 20 new stores planned for next year.

## Risks

Further late deliveries would weaken NovaTech's position in the renewal. Open invoices are being followed up by
Finance and should be settled before the renewal is signed.
""",
    },
    {
        "slug": "alpine_retail_group_qbr_notes", "title": "Alpine Retail Group QBR Notes",
        "filename": "alpine-retail-group-qbr-notes.txt", "format": "txt", "owner": "Camille Dubois",
        "access": COMPANY, "offset": -33, "expect_type": "account_plan", "expect_department": "Sales",
        "body": """
# Alpine Retail Group QBR Notes

Date: [[d:-33]]

Account manager: Camille Dubois

Present for NovaTech: Camille Dubois, Niklas Bauer, Javier Morales. Present for Alpine Retail Group: the operations
director and the finance director.

## Summary of the quarterly business review

The quarterly business review with Alpine Retail Group covered platform usage, the store rollout and the coming
renewal. The customer confirmed that the platform reduced energy use by 11% in the stores that have been live for
a full year.

## Rollout

Alpine Retail Group was unhappy about the rollout delay. Niklas Bauer explained that the Alpine Retail Rollout is
about three weeks behind because sensor shipments from Meridian Logistics arrived late at six stores. The
operations director asked for a weekly delivery report and a firm date for the last store.

## Renewal and discount

The finance director repeated the request for a 7% renewal discount and said that a competitor had offered a lower
price. Javier Morales answered that NovaTech would come back with a proposal after reviewing the account
internally, and that a longer contract term would be part of any offer.

## Open invoices

The finance director acknowledged that several invoices are overdue and said that payments had been held back
because of the rollout delay. Camille Dubois agreed to send a statement of open invoices and to propose a payment
schedule.

## Next steps

Niklas Bauer sends a weekly delivery report every Friday. Camille Dubois prepares the renewal proposal for the
account review. The next quarterly business review takes place in three months.
""",
    },
    # ------------------------------------------------------------------------------------------- finance
    {
        "slug": "expense_policy", "title": "Expense Policy",
        "filename": "expense-policy.docx", "format": "docx", "owner": "Sofia Ricci",
        "access": COMPANY, "offset": -260, "expect_type": "policy", "expect_department": "Finance",
        "body": """
# Expense Policy

- Date: [[d:-260]]
- Policy owner: Sofia Ricci
- Applies to all employees

## Purpose

This policy explains which business expenses NovaTech Solutions reimburses and who approves them.

## Approval of expenses

Expenses above EUR 500 need the approval of the department manager before they are incurred. Expenses above
EUR 5,000 also need the approval of Finance. Nobody approves their own expense claim. Claims are submitted in the
expense tool within 30 days with a receipt for every item.

## Travel

Train travel is preferred for journeys of up to four hours. Flights are booked in economy class. Hotels are booked
through the travel tool up to EUR 160 per night, or EUR 210 in capital cities.

## Meals and entertainment

Meals while travelling are reimbursed up to EUR 45 per day. Customer entertainment needs the prior approval of the
department manager and the names of the guests on the claim.

## Equipment

IT equipment is not bought on expenses. Laptops, monitors and phones are ordered through Procurement under the
Procurement Policy.

## Reimbursement

Approved claims are paid with the next payroll run. Claims without receipts are not reimbursed.
""",
    },
    {
        "slug": "month_end_close_procedure", "title": "Month-End Close Procedure",
        "filename": "month-end-close-procedure.txt", "format": "txt", "owner": "Matteo Greco",
        "access": COMPANY, "offset": -90, "expect_type": "procedure", "expect_department": "Finance",
        "body": """
# Month-End Close Procedure

Date: [[d:-90]]

Owner: Matteo Greco

## Purpose

This procedure describes how Finance closes the books each month. The month-end close currently takes 9 working
days. The Finance Close Automation project aims to shorten it to 5 working days.

## Calendar

- Working day 1: cut-off of sales invoices; accounts payable closes the purchase ledger. Responsible: Amélie
  Laurent.
- Working day 2: bank reconciliations and intercompany balances.
- Working day 3: accruals for goods received but not invoiced, taken from open purchase orders.
- Working day 4: payroll journals from HR and revenue recognition for multi-year contracts.
- Working day 5: fixed assets and depreciation; review of capitalised project costs.
- Working day 6: first trial balance and variance analysis against budget. Responsible: Jonas Keller.
- Working day 7: review by the Financial Controller and correction of postings.
- Working day 8: management report and cash forecast.
- Working day 9: sign-off by the Chief Financial Officer and release of the management report.

## Where the time goes

Manual bank reconciliations and accruals take three of the nine days. Late purchase invoices and missing goods
receipts cause most corrections on working day 7.

## Checklist before sign-off

All balance sheet accounts reconciled, open items older than 60 days explained, variance comments complete and the
receivables ageing report reviewed with Sales for overdue customers.
""",
    },
    {
        "slug": "finance_close_automation_brief", "title": "Finance Close Automation Project Brief",
        "filename": "finance-close-automation-project-brief.docx", "format": "docx", "owner": "Matteo Greco",
        "access": COMPANY, "offset": -11, "expect_type": "report", "expect_department": "Finance",
        "body": """
# Finance Close Automation Project Brief

- Date: [[d:-11]]
- Author: Matteo Greco
- Executive sponsor: Sofia Ricci

## Goal

Finance Close Automation shortens the month-end close from 9 working days to 5. Matteo Greco leads the project and
Sofia Ricci is the executive sponsor.

## Scope

The project automates bank reconciliations, the accrual for goods received but not invoiced and the first variance
report. Amélie Laurent tests the reconciliation rules against three past months. Jonas Keller rebuilds the variance
report so that it is produced from the ledger without spreadsheets.

## Status report

Automatic matching of bank transactions reached 82% in the test on last month's data, against a target of 90%.
The accrual report from open purchase orders is ready for its first live run in the next close. The project has
spent EUR 31,000 of its EUR 70,000 budget.

## Next milestones

- First close with automated bank reconciliation: next month.
- Close in 7 working days: in two months.
- Close in 5 working days: by [[d:100]].

## Dependencies

Clean purchase orders and timely goods receipts from the SAP procurement module are needed for the accrual
automation.
""",
    },
    {
        "slug": "quarterly_budget_workbook", "title": "Quarterly Budget Workbook",
        "filename": "quarterly-budget-workbook.xlsx", "format": "xlsx", "owner": "Jonas Keller",
        "access": FINANCE, "offset": -15, "department": "Finance", "expect_type": "financial_record",
        "expect_department": "Finance",
        "sheets": [
            ("Budget vs actual", [
                ["Cost line", "Department", "Quarterly budget EUR", "Actual to date EUR", "Variance %", "Comment"],
                ["Salaries", "All", 1830000, 1812000, -1.0, "In line"],
                ["Recruitment", "HR", 96000, 107500, 12.0,
                 "Over budget: agency fees of Castellan Talent Partners for the Lisbon hires"],
                ["Freight and logistics", "Operations", 142000, 149000, 4.9, "Express shipments for delayed orders"],
                ["Cloud hosting", "Engineering", 88000, 91000, 3.4, "Parallel running during the Cloud Migration"],
                ["Travel", "Sales", 64000, 58500, -8.6, "Below budget"],
                ["Marketing", "Sales", 110000, 104000, -5.5, "Below budget"],
                ["Software licences", "Operations", 73000, 73500, 0.7, "In line"],
                ["Professional services", "Finance", 41000, 39000, -4.9, "In line"],
            ]),
            ("Project budgets", [
                ["Project", "Approved budget EUR", "Spent to date EUR", "Forecast at completion EUR", "Comment"],
                ["Cloud Migration", 480000, 212000, 480000, "On plan"],
                ["Project Alpha", 620000, 371000, 620000, "On plan"],
                ["European Expansion", 350000, 133000, 362000, "Recruitment fees above plan"],
                ["Data Platform v2", 260000, 171000, 276000, "Slightly over budget"],
                ["Finance Close Automation", 70000, 31000, 70000, "On plan"],
                ["ISO 27001 Certification", 95000, 22000, 95000, "On plan"],
                ["Warehouse Automation Pilot", 130000, 96000, 130000, "Phase 2 paused"],
            ]),
        ],
    },
    {
        "slug": "board_update_deck", "title": "Board Update Deck",
        "filename": "board-update-deck.pptx", "format": "pptx", "owner": "Sofia Ricci",
        "access": FINANCE, "offset": -10, "department": "Finance", "expect_type": "financial_record",
        "expect_department": "Finance",
        "body": """
# Board Update

Board pack for the quarter, prepared by Sofia Ricci on [[d:-10]]

## Financial summary

- Revenue run-rate about EUR 21 million a year; net margin roughly 8%.
- Operating costs are 1.2% above the quarterly budget, mainly recruitment and freight.
- Cash position is stable; overdue receivables are the main working-capital risk.

## Receivables

- Alpine Retail Group has EUR 184,000 of invoices more than 60 days overdue.
- A payment plan is being agreed; the renewal of the platform contract is linked to settlement.
- No other customer has material overdue balances.

## Major projects

- Cloud Migration: wave 1 complete, wave 2 in progress, budget EUR 480,000 on plan.
- Project Alpha: on track, hardware validation phase.
- European Expansion: Lisbon lease signed, hiring under way, recruitment fees above plan.
- Warehouse Automation Pilot: behind schedule, phase 2 paused.

## Decisions for the board

- Note the classification of Cloud Migration costs between capital and operating expenditure.
- Approve the forecast for the next quarter.

Notes: Prepared with Jonas Keller and Matteo Greco from the quarterly budget workbook.
""",
    },
    {
        "slug": "alpine_receivables_credit_risk_memo", "title": "Alpine Retail Group Receivables and Credit Risk Memo",
        "filename": "alpine-receivables-credit-risk-memo.pdf", "format": "pdf", "owner": "Matteo Greco",
        "access": ("confidential", [], ["Elena Marchetti"]), "offset": -9, "department": "Finance",
        "expect_type": "memo", "expect_department": "Finance",
        "body": """
# Receivables and Credit Risk Memo: Alpine Retail Group

- Classification: Confidential - Finance leadership only
- Date: [[d:-9]]
- Author: Matteo Greco
- To: Sofia Ricci, Elena Marchetti
- Subject: overdue receivables of Alpine Retail Group and proposed provision

## 1. Position

Alpine Retail Group has EUR 184,000 of invoices more than 60 days overdue, spread over seven invoices. The oldest
invoice is 97 days past its due date. The customer has linked payment to the delayed store rollout.

## 2. Proposed provision

Finance proposes a provision of EUR 46,000 against the overdue balance, which is 25% of the amount, to be booked
in the next month-end close unless a signed payment plan is in place by then.

## 3. Credit hold

If no payment plan is signed by [[d:21]], Finance proposes to place the account on credit hold for new orders. A
credit hold on the biggest customer would affect the renewal negotiation and needs the approval of the Chief
Executive Officer.

## 4. Recommendation

Agree a payment plan in three instalments before the renewal offer is sent, and keep the provision and the credit
hold as fallback measures. This memo is not to be shared with the account team.
""",
    },
]
