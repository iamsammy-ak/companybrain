"""Demo meeting transcripts of NovaTech Solutions (fictional).

Each transcript is rendered to a file and ingested like any upload; the meeting record, its participants, topics,
decisions, action items and risks are extracted from the text by the pipeline, not written by hand. ``anchor`` is
the name of the meeting date token (``[[d:fin]]``), ``offset`` its day offset from the reference date (the finance
review is always placed in the previous calendar month).
"""

from __future__ import annotations

from typing import Any

COMPANY = ("company", [], [])

MEETINGS: list[dict[str, Any]] = [
    {
        "slug": "monthly_finance_review", "anchor": "fin", "offset": None, "format": "txt",
        "title": "Monthly Finance Review - [[my:fin]]", "filename": "monthly-finance-review.txt",
        "owner": "Sofia Ricci",
        "access": ("department", ["Finance"], ["Camille Dubois", "Hannah Vogel", "Alessandro Russo"]),
        "department": "Finance",
        "body": """
# Monthly Finance Review - [[my:fin]]

Date: [[d:fin]]

Chair: Sofia Ricci

Attendees: Sofia Ricci (Finance, chair), Matteo Greco (Finance), Jonas Keller (Finance), Amélie Laurent (Finance), Camille Dubois (Sales), Hannah Vogel (HR), Alessandro Russo (Engineering)

Agenda:

- Alpine Retail Group overdue receivables
- Recruitment costs over budget
- Month-end close duration
- Classification of Cloud Migration costs (capex vs opex)

## 1. Alpine Retail Group overdue receivables

Matteo Greco: Alpine Retail Group has EUR 184,000 of invoices more than 60 days overdue. That is seven invoices, and the oldest is more than three months past its due date.

Camille Dubois: The customer is holding payment back because the store rollout is late. Their finance director said so openly in the last business review. I do not think they dispute the invoices themselves.

Sofia Ricci: Alpine Retail Group is our biggest customer, so I do not want to stop deliveries, but we cannot let the balance grow while we negotiate the renewal.

Decision: Finance and Sales will agree a payment plan in three instalments with Alpine Retail Group before the renewal offer is sent, and the account will not be put on credit hold for now. Owner: Camille Dubois.

Action: Camille Dubois to agree the payment plan with the finance director of Alpine Retail Group by [[d:-3]].

Risk: If the overdue receivables are not settled before the renewal, NovaTech negotiates the discount from a weak position.

## 2. Recruitment costs over budget

Jonas Keller: Recruitment costs are about 12% over the quarterly budget. The cause is agency fees from Castellan Talent Partners for the Lisbon hires, which were charged at 22% of first-year salary instead of the 18% in the business case.

Hannah Vogel: Castellan filled the first roles quickly, but the fee was never renegotiated when the volume went up. Oliver Brandt is preparing a capped fee proposal.

Decision: No new agency search will be started this quarter without approval by the Chief Financial Officer, and the Castellan fee will be renegotiated to a capped rate. Owner: Hannah Vogel.

Action: Hannah Vogel to bring a renegotiated fee agreement with Castellan Talent Partners by [[d:8]].

## 3. Month-end close duration

Matteo Greco: The month-end close still takes 9 working days. Three of those days are manual bank reconciliations and accruals. Finance Close Automation should bring it down to 5 working days, and the first automated reconciliation runs in the next close.

Amélie Laurent: Late purchase invoices are the other problem. When goods receipts are missing I cannot match the invoice, and we correct the postings on day seven.

Action: Matteo Greco to run the automated bank reconciliation in the next month-end close and report the matching rate by [[d:12]].

## 4. Classification of Cloud Migration costs (capex vs opex)

Alessandro Russo: The Cloud Migration budget is EUR 480,000. About two thirds is migration services and parallel running, and we need to know how to book it before wave 2 goes live.

Sofia Ricci: The question is how to classify Cloud Migration costs, capex versus opex. Implementation work that creates a lasting asset can be capitalised; subscription fees cannot.

Decision: Migration services and internal implementation work for the Cloud Migration are capitalised as capex, while Nordlicht Cloud hosting fees and the cost of parallel running are booked as opex. Owner: Matteo Greco.

Action: Jonas Keller to update the forecast and the quarterly budget workbook with the capex and opex split by [[d:-1]].

Follow-up: The payment plan and the Castellan fee are reviewed again at the next monthly finance review.
""",
    },
    {
        "slug": "procurement_supplier_review", "anchor": "proc", "offset": -19, "format": "txt",
        "title": "Procurement Supplier Review", "filename": "procurement-supplier-review.txt",
        "owner": "Luca Ferraro", "access": COMPANY,
        "body": """
# Procurement Supplier Review

Date: [[d:proc]]

Chair: Luca Ferraro

Attendees: Luca Ferraro (Procurement, chair), Giulia Fontana (Procurement), Nadia Haddad (Procurement), Stefan Novak (Procurement), Ingrid Larsen (Operations), Amélie Laurent (Finance)

Agenda:

- Meridian Logistics delivery performance
- Helvetia Components quarterly review
- Supplier master data

## 1. Meridian Logistics delivery performance

Ingrid Larsen: Meridian Logistics delivered seven of its last twelve shipments late, and three shipments for Alpine Retail Group are still overdue. The on-time rate is far below the 95% in the framework agreement.

Giulia Fontana: We have faced this problem before. In the fourth quarter of last year Meridian Logistics missed eleven deliveries during the peak season. What solved it then was booking a second carrier for six weeks and holding one week of buffer stock near the customer sites.

Amélie Laurent: Two Meridian Logistics invoices, EUR 23,400 in total, are unpaid. I am holding them until the service credits for the late deliveries are agreed.

Luca Ferraro: The framework agreement with Meridian Logistics expires on [[d:40]] and does not renew automatically. That gives us leverage, but only if another carrier is ready.

Decision: Procurement will send Meridian Logistics a formal notice of breach of the service levels and will invite two other carriers to quote before the framework agreement expires. Owner: Giulia Fontana.

Action: Giulia Fontana to send the formal notice to Meridian Logistics by [[d:-12]].

Action: Nadia Haddad to request quotations from two alternative carriers by [[d:-5]].

Risk: If no alternative carrier is contracted before the framework agreement expires, NovaTech has to extend with Meridian Logistics on its current terms.

## 2. Helvetia Components quarterly review

Nadia Haddad: Helvetia Components delivered every order on time this quarter. The defect rate at incoming inspection was 0.7%, inside the 1.0% guaranteed in the master supply agreement.

Giulia Fontana: Helvetia Components confirmed the Rev C boards for Project Alpha within its standard lead time of 4 weeks. The annual site audit is planned for next quarter.

## 3. Supplier master data

Stefan Novak: I am reconciling the payment terms in the SAP supplier master data with the signed contracts. About a third of the supplier records are checked. Where the master data and the contract differ, the contract wins and I correct the record.

Action: Stefan Novak to finish the reconciliation of payment terms in the supplier master data by [[d:14]].

Follow-up: Meridian Logistics performance is reviewed again in two weeks together with Operations.
""",
    },
    {
        "slug": "management_meeting_cloud_migration", "anchor": "mgmt", "offset": -104, "format": "docx",
        "title": "Management Meeting - Cloud Migration Decision",
        "filename": "management-meeting-cloud-migration-decision.docx", "owner": "Elena Marchetti",
        "access": COMPANY,
        "body": """
# Management Meeting - Cloud Migration Decision

Date: [[d:mgmt]]

Chair: Elena Marchetti

Attendees: Elena Marchetti (CEO, chair), Daniel Weiss (Operations), Sofia Ricci (Finance), Priya Nair (Engineering), Javier Morales (Sales), Hannah Vogel (HR), Luca Ferraro (Procurement), Alessandro Russo (Engineering)

Agenda:

- Cloud Migration options
- Customer impact and data residency
- Any other business: laptop refresh cycle

## 1. Cloud Migration options

Alessandro Russo: We prepared three options for the Cloud Migration. The first is a phased migration to Nordlicht Cloud in three waves over nine months. The second is a big-bang cutover of the whole platform in one weekend. The third is to stay hybrid and keep the on-premises data centre.

Priya Nair: The data centre hardware reaches end of support next year. Replacing it would cost about EUR 390,000 and we would still not be able to scale for the telemetry volume of Project Alpha.

Daniel Weiss: A big-bang cutover worries me. If the weekend fails, every customer is offline on Monday and there is no partial rollback.

Sofia Ricci: The phased plan costs EUR 480,000 including parallel running. That is more than the big-bang estimate, but the risk per step is much smaller and I can plan the cash over three quarters.

## 2. Customer impact and data residency

Javier Morales: Several customers, Alpine Retail Group among them, ask in every tender where their data is stored. A European provider with a German region is an argument in our favour.

Alessandro Russo: Nordlicht Cloud GmbH hosts in its Frankfurt region, so customer data stays in the European Union. Each wave has its own rollback path.

Decision: The Cloud Migration will proceed as a phased migration to Nordlicht Cloud in the Frankfurt region, with EU data residency, in three waves over nine months and with a budget of EUR 480,000; the big-bang cutover and the option to stay hybrid or on-premises were rejected. Owner: Alessandro Russo.

Action: Alessandro Russo to publish the decision memo and the wave plan by [[d:-100]].

Action: Priya Nair to confirm the project team for wave 1 by [[d:-95]].

Risk: Two engineers who know the data centre best are also needed for Data Platform v2.

## 3. Any other business: laptop refresh cycle

Luca Ferraro: Departments replace laptops at different intervals, between three and five years, which makes ordering from Vertex IT Distribution unpredictable.

Sofia Ricci: A single cycle makes the budget easier to plan.

Decision: The laptop refresh cycle is standardised to 4 years for all employees. No owner was assigned.

Follow-up: Progress of the Cloud Migration is reported monthly to the management meeting.
""",
    },
    {
        "slug": "weekly_operations_review", "anchor": "ops", "offset": -6, "format": "txt",
        "title": "Weekly Operations Review", "filename": "weekly-operations-review.txt",
        "owner": "Ingrid Larsen", "access": COMPANY,
        "body": """
# Weekly Operations Review

Date: [[d:ops]]

Chair: Ingrid Larsen

Attendees: Ingrid Larsen (Operations, chair), Daniel Weiss (Operations), Paolo Conti (Operations), Marco Bellini (Operations), Niklas Bauer (Sales)

Agenda:

- Late Meridian Logistics deliveries
- ISO 27001 audit preparation
- Staffing of the goods receipt team

## 1. Late Meridian Logistics deliveries

Ingrid Larsen: Late deliveries by Meridian Logistics are still our biggest operational problem. Three shipments for Alpine Retail Group are overdue, to Klagenfurt, Bregenz and Villach, and the oldest is two weeks late.

Niklas Bauer: Installation teams have been sent to stores where the sensors had not arrived. The Alpine Retail Rollout is about three weeks behind and the customer asks me for dates every day.

Daniel Weiss: We cannot wait for Meridian Logistics to recover. What does it cost to move the overdue shipments with someone else?

Ingrid Larsen: Express freight with a second carrier costs about EUR 9,000 for the three shipments and the next four on the plan.

Decision: The delayed Alpine Retail Group shipments will be sent by express freight with a second carrier, up to a cost of EUR 9,000. Owner: Ingrid Larsen.

Action: Ingrid Larsen to book express freight for the overdue Alpine Retail Group shipments by [[d:-4]].

Risk: If the late deliveries continue, the Alpine Retail Rollout slips beyond the end of the quarter.

## 2. ISO 27001 audit preparation

Paolo Conti: The gap audit for the ISO 27001 Certification with Sentinel Security Services is scheduled for [[d:12]]. The auditors asked for the asset register, the access review and the incident register in advance.

Marco Bellini: The access review is two thirds done. Finance and HR are complete; Engineering is open.

Action: Paolo Conti to send the audit document list to Sentinel Security Services by [[d:5]].

Action: Marco Bellini to complete the access review for all departments by [[d:9]].

## 3. Staffing of the goods receipt team

Ingrid Larsen: Goods receipt is one person short until the end of the month. Overtime covers it for now, but it shows in the payroll.

Daniel Weiss: Keep the overtime for two more weeks and review it then.

Follow-up: Delivery performance is reviewed again next week with Procurement.
""",
    },
    {
        "slug": "alpine_account_review", "anchor": "alpine", "offset": -12, "format": "txt",
        "title": "Alpine Retail Group Account Review", "filename": "alpine-retail-group-account-review.txt",
        "owner": "Camille Dubois", "access": COMPANY,
        "body": """
# Alpine Retail Group Account Review

Date: [[d:alpine]]

Chair: Camille Dubois

Attendees: Camille Dubois (Sales, chair), Javier Morales (Sales), Niklas Bauer (Sales), Federico Bianchi (Sales), Matteo Greco (Finance)

Agenda:

- Rollout delay and late deliveries
- Renewal and discount request
- Open invoices

## 1. Rollout delay and late deliveries

Niklas Bauer: The Alpine Retail Rollout is about three weeks behind plan. The cause is late deliveries by Meridian Logistics: sensors reached six stores after the installation teams did. 86 of 140 stores are live.

Camille Dubois: Alpine Retail Group is our biggest customer and this is the first time they have complained in writing. Their operations director wants a weekly delivery report.

Javier Morales: Operations and Procurement are both working on the carrier. From our side the customer needs a recovery plan with a date for every remaining store.

Action: Niklas Bauer to send the recovery plan with store dates to Alpine Retail Group by [[d:-6]].

## 2. Renewal and discount request

Camille Dubois: Alpine Retail Group asked for a 7% renewal discount. They point to the rollout delay and to a competitor offer. On this account 7% is roughly EUR 265,000 of annual revenue.

Federico Bianchi: The forecast assumes renewal at the current price. A three-year term would be worth more to us than the price level of the first year.

Javier Morales: I am not willing to give 7% for a one-year renewal. We can give something if they commit for longer and clear what they owe.

Decision: NovaTech will not grant the 7% renewal discount; the offer to Alpine Retail Group is a 3% discount tied to a three-year renewal and to settlement of the overdue invoices. Owner: Camille Dubois.

Action: Camille Dubois to send the renewal offer to Alpine Retail Group by [[d:2]].

Risk: A competitor offer at a lower price could win the renewal if the rollout delay is not recovered first.

## 3. Open invoices

Matteo Greco: Several invoices of Alpine Retail Group are overdue. Finance wants a payment plan agreed before the renewal offer goes out, and the plan has to be signed by their finance director.

Camille Dubois: I will take the payment plan to their finance director together with the renewal offer.

Action: Federico Bianchi to update the sales forecast with the three-year renewal scenario by [[d:6]].

Follow-up: The account is reviewed again after the customer has answered the renewal offer.
""",
    },
    {
        "slug": "project_alpha_review", "anchor": "alpha", "offset": -9, "format": "txt",
        "title": "Project Alpha Review", "filename": "project-alpha-review.txt",
        "owner": "Emma Lindqvist", "access": COMPANY,
        "body": """
# Project Alpha Review

Date: [[d:alpha]]

Chair: Emma Lindqvist

Attendees: Emma Lindqvist (Engineering, chair), Priya Nair (Engineering), Katarzyna Nowak (Engineering), Lea Fischer (Engineering), Tom Becker (Engineering), Nadia Haddad (Procurement)

Agenda:

- Results of the first validation batch
- Second validation batch
- Firmware feature freeze
- Schedule and risks

## 1. Results of the first validation batch

Lea Fischer: The first validation batch passed 41 of 44 test cases. The three failures are all radio range through concrete walls, 14 metres against a requirement of 16.

Katarzyna Nowak: The cause is the antenna matching network on the Rev B board. I corrected it in Rev C and simulation shows the range back above the requirement.

## 2. Second validation batch

Nadia Haddad: Helvetia Components can deliver Rev C sensor PCB assemblies within its standard lead time of 4 weeks if the purchase order is placed this week.

Priya Nair: Then we should not wait. A second batch is the only way to confirm the fix before certification testing.

Decision: A second validation batch of 200 hubs will be built with Rev C sensor PCB assemblies from Helvetia Components AG. Owner: Katarzyna Nowak.

Action: Nadia Haddad to place the purchase order for 220 Rev C boards with Helvetia Components by [[d:-6]].

## 3. Firmware feature freeze

Tom Becker: Two firmware features are still open, the new telemetry batching and the installer diagnostics. If they change during validation, test results from the two batches cannot be compared.

Lea Fischer: I need a fixed firmware version before the radio tests are repeated.

Decision: Firmware features are frozen from [[d:5]] until hardware validation is complete; only fixes for failed test cases are allowed. Owner: Tom Becker.

Action: Lea Fischer to book the test laboratory for the two weeks after the Rev C boards arrive by [[d:3]].

## 4. Schedule and risks

Emma Lindqvist: Project Alpha stays on track. Hardware validation complete remains planned for [[d:35]], provided the Rev C boards arrive on time.

Risk: Radio certification lead time is the main schedule risk for the start of production.

Action: Emma Lindqvist to update the status report and send it to the management meeting by [[d:-7]].

Follow-up: The next Project Alpha review takes place in two weeks.
""",
    },
    {
        "slug": "european_expansion_steering", "anchor": "steer", "offset": -16, "format": "txt",
        "title": "European Expansion Steering Committee", "filename": "european-expansion-steering-committee.txt",
        "owner": "Javier Morales", "access": COMPANY,
        "body": """
# European Expansion Steering Committee

Date: [[d:steer]]

Chair: Javier Morales

Attendees: Javier Morales (Sales, chair), Sara Lindholm (Sales), Oliver Brandt (HR), Federico Bianchi (Sales), Sofia Ricci (Finance)

Agenda:

- Lisbon office lease
- Hiring plan
- Budget

## 1. Lisbon office lease

Sara Lindholm: As project lead of the European Expansion I visited three offices in Lisbon. The best fit is a serviced office on Avenida da Liberdade with room for ten people, available from next month on a three-year lease with a break option after eighteen months.

Sofia Ricci: The rent is inside the budget of EUR 350,000 as long as the fit-out stays below EUR 20,000.

## 2. Hiring plan

Oliver Brandt: Castellan Talent Partners presented candidates for the two account executives and one solution engineer. Three of the six positions can be filled within six weeks. The agency fee is the open point.

Sara Lindholm: Without the first three hires we cannot answer the proposals for Iberia Retail Partners and Porto Urban Development in time.

Decision: The lease for the Lisbon office on Avenida da Liberdade will be signed for three years, and the first three of the six positions will be hired through Castellan Talent Partners. Owner: Sara Lindholm.

Action: Sara Lindholm to sign the lease for the Lisbon office by [[d:-9]].

Action: Oliver Brandt to agree a capped fee with Castellan Talent Partners for the remaining positions by [[d:4]].

## 3. Budget

Federico Bianchi: The European Expansion has spent EUR 133,000 of EUR 350,000. With the agency fees as charged so far, the forecast at completion is EUR 362,000.

Javier Morales: I will report the forecast to the management meeting as executive sponsor, together with the plan to bring the fees down.

Risk: Recruitment agency fees above the planned 18% would push the European Expansion over its budget.

Action: Federico Bianchi to add the Iberian pipeline to the sales forecast by [[d:10]].

Follow-up: The steering committee meets again when the first three hires have signed.
""",
    },
    {
        "slug": "hr_policy_review", "anchor": "hrpol", "offset": -132, "format": "docx",
        "title": "HR Policy Review - Remote Working", "filename": "hr-policy-review-remote-working.docx",
        "owner": "Hannah Vogel", "access": COMPANY,
        "body": """
# HR Policy Review - Remote Working

Date: [[d:hrpol]]

Chair: Hannah Vogel

Attendees: Hannah Vogel (HR, chair), Chiara Romano (HR), Oliver Brandt (HR), Marta Silva (HR), Daniel Weiss (Operations), Priya Nair (Engineering)

Agenda:

- Results of the remote working survey
- Remote Working Policy v2
- Working from another country

## 1. Results of the remote working survey

Chiara Romano: 84 of 120 employees answered the survey. Most want a third remote day, and most managers ask for one fixed day on which the whole team is in the office.

Priya Nair: Engineering supports both. Planning and design reviews work better in person, but two days are not enough for people who commute from outside Turin.

## 2. Remote Working Policy v2

Hannah Vogel: The draft raises the limit from 2 to 3 remote days per week, makes Tuesday the team anchor day and sets core hours from 10:00 to 16:00 CET.

Daniel Weiss: Warehouse and laboratory roles cannot work remotely. The policy has to say that on-site roles follow the arrangements of their department.

Oliver Brandt: Candidates ask about remote work in the first interview. A clear rule of three days helps recruitment.

## 3. Working from another country

Marta Silva: Working from another country creates tax and social security obligations after a short time. Payroll can handle up to 20 days per year without registering abroad, if HR knows in advance.

Decision: Remote Working Policy v2 is approved: up to 3 remote days per week, Tuesday as the team anchor day, core hours from 10:00 to 16:00 CET, and working from another country limited to 20 days per year with HR approval. It takes effect on [[d:-122]] and supersedes version 1. Owner: Hannah Vogel.

Action: Hannah Vogel to publish Remote Working Policy v2 and inform all employees by [[d:-124]].

Action: Chiara Romano to update the onboarding material to the new policy by [[d:-110]].

Follow-up: The policy is reviewed after twelve months with a new survey.
""",
    },
    {
        "slug": "iso27001_kickoff", "anchor": "iso", "offset": -58, "format": "txt",
        "title": "ISO 27001 Certification Kickoff", "filename": "iso-27001-certification-kickoff.txt",
        "owner": "Paolo Conti", "access": COMPANY,
        "body": """
# ISO 27001 Certification Kickoff

Date: [[d:iso]]

Chair: Paolo Conti

Attendees: Paolo Conti (Operations, chair), Daniel Weiss (Operations), Marco Bellini (Operations), Yusuf Demir (Engineering), Giulia Fontana (Procurement)

Agenda:

- Certification scope
- Gap audit
- Roles and timeline

## 1. Certification scope

Daniel Weiss: As executive sponsor I want the ISO 27001 Certification finished before the large tenders of next year. Customers ask for the certificate in almost every security questionnaire.

Paolo Conti: As project lead I propose to certify the SaaS platform and the Turin headquarters first. The Munich sales office and the new Lisbon office can be added at the first surveillance audit.

Yusuf Demir: The platform is moving to Nordlicht Cloud during the certification. The scope statement should name the target environment so that we are not audited on a data centre we are leaving.

## 2. Gap audit

Giulia Fontana: Three security firms quoted for the gap audit. Sentinel Security Services GmbH offers the audit and one penetration test for a fixed fee and can start within eight weeks.

Marco Bellini: A gap audit before we write new procedures saves work. We already know the access reviews and the asset register are the weak points.

Decision: The certification scope is the SaaS platform and the Turin headquarters, and Sentinel Security Services GmbH will carry out the gap audit. Owner: Paolo Conti.

Action: Giulia Fontana to sign the engagement letter with Sentinel Security Services by [[d:-50]].

## 3. Roles and timeline

Paolo Conti: Marco Bellini owns access management and the asset register, Yusuf Demir the cloud controls, and I keep the risk register and the incident register. The certification audit is planned for [[d:120]].

Action: Marco Bellini to complete the asset register by [[d:-20]].

Risk: The Cloud Migration changes the environment while controls are being documented, so evidence may have to be collected twice.

Follow-up: Progress is reported in the weekly operations review.
""",
    },
    {
        "slug": "warehouse_pilot_review", "anchor": "wh", "offset": -47, "format": "txt",
        "title": "Warehouse Automation Pilot Review", "filename": "warehouse-automation-pilot-review.txt",
        "owner": "Ingrid Larsen", "access": COMPANY,
        "body": """
# Warehouse Automation Pilot Review

Date: [[d:wh]]

Chair: Ingrid Larsen

Attendees: Ingrid Larsen (Operations, chair), Daniel Weiss (Operations), Paolo Conti (Operations), Marco Bellini (Operations), Stefan Novak (Procurement)

Agenda:

- Phase 1 results
- Scanner integration with SAP
- Phase 2

## 1. Phase 1 results

Ingrid Larsen: Phase 1 of the Warehouse Automation Pilot ran for eight weeks in two aisles. Picking errors fell from 1.8% to 0.7%, which is close to the target of 0.5%. Picks per hour rose by 14%, below the 25% we planned.

Paolo Conti: The measurements are reliable for errors. The productivity figure is distorted because pickers still confirm each pick twice, once on the light and once on the scanner.

## 2. Scanner integration with SAP

Marco Bellini: The handheld scanners lose the connection to the SAP warehouse module several times a day. Goods receipts are then posted twice or not at all. The vendor has not delivered a fix.

Stefan Novak: Duplicate goods receipts block invoice matching in SAP. Accounts payable already had to correct eleven postings by hand.

Daniel Weiss: I will not extend a system that corrupts the stock records. The pilot is behind schedule, but a clean phase 1 matters more than the date.

## 3. Phase 2

Decision: Phase 2 of the Warehouse Automation Pilot is paused until the scanner integration with the SAP warehouse module works reliably. Owner: Ingrid Larsen.

Action: Ingrid Larsen to obtain a committed fix date from the scanner vendor by [[d:-33]].

Action: Marco Bellini to set up a test system for the scanner integration by [[d:-26]].

Action: Paolo Conti to complete the phase 1 measurement report by [[d:-19]].

Risk: Without a fix from the vendor the pilot cannot deliver a rollout recommendation on the planned date.

Follow-up: The pilot is reviewed again when the vendor has confirmed a fix date.
""",
    },
]
