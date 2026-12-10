"""Regenerate the sample files in ``examples/``.

These files are not part of the demo company: they are there to be uploaded by hand (Documents, Meetings, or
Data Sources → CSV import) to watch the pipeline work. They use the same fictional company as the demo, so names in
them are linked to the people, suppliers and projects that are already in the knowledge graph.

Run from the repository root::

    python scripts/build_examples.py            # dated relative to today
    python scripts/build_examples.py 2026-11-26 # dated relative to a fixed day
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from companybrain.seed import render  # noqa: E402
from companybrain.timeutil import long_date  # noqa: E402


def build(today: date) -> dict[str, bytes]:
    def day(offset: int) -> str:
        return long_date(today + timedelta(days=offset))

    def iso(offset: int) -> str:
        return (today + timedelta(days=offset)).isoformat()

    contract = f"""
# Cloud Hosting Services Agreement

- Agreement number: HOST-118
- Date: {day(-4)}
- Parties: NovaTech Solutions S.p.A. and Nordlicht Cloud GmbH
- Owner: Giulia Fontana

## 1. Parties and purpose

This Cloud Hosting Services Agreement is made between NovaTech Solutions S.p.A., Turin, Italy (the Customer) and
Nordlicht Cloud GmbH, Frankfurt, Germany (the Provider). The Provider hosts the production platform, the telemetry
pipeline and the reporting database of the Customer as part of the Cloud Migration.

## 2. Term

This agreement is effective from {day(-4)} and expires on {day(1091)}. It renews for successive periods of twelve
months unless either of the parties gives written notice at least 120 days before the end of the term.

## 3. Services and data residency

All customer data is stored and processed in the Frankfurt region. The Provider does not move customer data outside
the European Union. A second availability zone in the same region is used for backups.

## 4. Service levels

The monthly availability target of the production platform is 99.9%. If availability falls below 99.5% in a
calendar month, the Customer receives a service credit of 10% of that month's hosting charges. Planned maintenance
is announced at least seven days in advance.

## 5. Prices and payment

The committed spend is EUR 14,500 per month for the first twelve months. Usage above the commitment is invoiced at
the list price less 12%. Payment terms are Net 30 days from the invoice date.

## 6. Security

The Provider keeps an ISO 27001 certificate for the Frankfurt region and reports security incidents that affect
the Customer within 24 hours. Alessandro Russo is the technical contact of the Customer and Priya Nair approves
changes to the architecture.

## 7. Termination

Either of the parties may terminate the agreement for material breach that is not remedied within 30 days of
written notice. On termination the Provider makes all customer data available for export for 60 days.

## 8. Signatures

Signed for and on behalf of NovaTech Solutions S.p.A. by Sofia Ricci, Chief Financial Officer. Signed for and on
behalf of Nordlicht Cloud GmbH by its managing director. Contract owner at NovaTech: Giulia Fontana.
"""

    notes = f"""# Facilities Sync

Date: {day(-2)}

Attendees: Paolo Conti (Operations), Marco Bellini (Operations), Ingrid Larsen (Operations), Renate Holzer (Bauwerk Service GmbH)

Paolo Conti: The meeting room booking system is replaced next month. We agreed to keep the old system running in parallel for two weeks.

Marco Bellini: I am worried about the risk that badge readers lose their connection during the switch.

Ingrid Larsen: The warehouse needs its own schedule. Ingrid Larsen will send the warehouse shift plan to Marco Bellini by {day(5)}.

Renate Holzer: Bauwerk Service GmbH can install the new readers in one weekend. We should follow up on the quotation next week.

Paolo Conti: Good. It was decided that Bauwerk Service GmbH installs the readers on the first weekend of next month. Is that fine for everyone?

Marco Bellini: Yes. Marco Bellini will test the badge readers in the Turin office before the switch.
"""

    policy = f"""
# Expense Policy v2

- Date: {day(-1)}
- Policy owner: Sofia Ricci
- Applies to all employees

## Purpose

This policy explains which business expenses NovaTech Solutions reimburses and who approves them. This version
supersedes the previous Expense Policy.

## What changed

The approval limit for the department manager rises from EUR 500 to EUR 750. The hotel limit in capital cities
rises to EUR 230 per night. Claims must now be submitted within 21 days instead of 30.

## Approval of expenses

Expenses above EUR 750 need the approval of the department manager before they are incurred. Expenses above
EUR 5,000 also need the approval of Finance. Nobody approves their own expense claim. Claims are submitted in the
expense tool within 21 days with a receipt for every item.

## Travel

Train travel is preferred for journeys of up to four hours. Flights are booked in economy class. Hotels are booked
through the travel tool up to EUR 160 per night, or EUR 230 in capital cities.

## Meals and entertainment

Meals while travelling are reimbursed up to EUR 45 per day. Customer entertainment needs the prior approval of the
department manager and the names of the guests on the claim.

## Reimbursement

Approved claims are paid with the next payroll run. Claims without receipts are not reimbursed.
"""

    deck = f"""
# Sales Kickoff Update

Prepared by Javier Morales for the sales kickoff on {day(3)}

## Where we stand

- Alpine Retail Group remains the largest customer; the Alpine Retail Rollout has 86 of 140 stores live.
- The European Expansion opens the Lisbon office this quarter with Sara Lindholm as project lead.
- Renewals due in the next two quarters cover about a third of recurring revenue.

## Priorities for the quarter

- Close the Alpine Retail Group renewal before the rollout is complete.
- Build the Iberian pipeline from the Lisbon office with Iberia Retail Partners as the first reference customer.
- Keep discounts on multi-year renewals within the limits agreed with Finance.

## Risks

- Late deliveries by Meridian Logistics put the Alpine Retail Rollout dates at risk.
- Recruitment for the Lisbon office is slower and more expensive than planned.

Notes: Camille Dubois presents the Alpine account; Niklas Bauer presents the rollout recovery plan.

## Next steps

- Camille Dubois sends the renewal proposal to Alpine Retail Group by {day(10)}.
- Sara Lindholm shares the Lisbon hiring plan with HR by {day(7)}.
"""

    budget = [
        ("Training budget", [
            ["Department", "Course", "Provider", "Participants", "Cost EUR", "Planned for", "Approved by"],
            ["Engineering", "Embedded security for sensor hubs", "Sentinel Security Services GmbH", 6, 7200,
             iso(21), "Priya Nair"],
            ["Engineering", "Cloud architecture on Nordlicht Cloud", "Nordlicht Cloud GmbH", 8, 5600, iso(35),
             "Alessandro Russo"],
            ["Procurement", "SAP purchasing workflows refresher", "In-house: Stefan Novak", 5, 0, iso(14),
             "Luca Ferraro"],
            ["Finance", "Month-end close automation", "In-house: Matteo Greco", 4, 0, iso(28), "Sofia Ricci"],
            ["HR", "Interviewing for hiring managers", "Castellan Talent Partners Lda", 12, 3900, iso(42),
             "Hannah Vogel"],
            ["Sales", "Negotiating multi-year renewals", "External trainer", 9, 6300, iso(49), "Javier Morales"],
        ]),
        ("Summary", [
            ["Item", "Value"],
            ["Total planned cost EUR", 23000],
            ["Budget for the half-year EUR", 30000],
            ["Budget owner", "Hannah Vogel"],
        ]),
    ]

    suppliers = [
        ["Vendor", "Country code", "Category", "Status", "Comment"],
        ["Tessera Displays S.r.l.", "IT", "Display panels", "active", "Second source for hub displays"],
        ["Kestrel Robotics GmbH", "DE", "Warehouse robots", "active", "Candidate for the warehouse pilot"],
        ["Bauwerk Service GmbH", "DE", "Building services", "active", "Badge readers and meeting room systems"],
        ["Fjordlink Telecom AS", "NO", "Connectivity", "active", "SIM cards for sensor gateways"],
        ["Helvetia Components AG", "CH", "Sensor PCB assemblies and test fixtures", "active", "Existing supplier"],
    ]

    return {
        "nordlicht-cloud-hosting-agreement.pdf": render.render("pdf", contract, "Cloud Hosting Services Agreement"),
        "facilities-sync-notes.txt": notes.encode("utf-8"),
        "expense-policy-v2.docx": render.render("docx", policy, "Expense Policy v2", "Sofia Ricci"),
        "sales-kickoff-update.pptx": render.render("pptx", deck, "Sales Kickoff Update"),
        "training-budget.xlsx": render.render("xlsx", budget),
        "new-suppliers.csv": render.render("csv", suppliers),
    }


def main() -> None:
    today = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()
    target = ROOT / "examples"
    target.mkdir(exist_ok=True)
    for name, data in build(today).items():
        (target / name).write_bytes(data)
        print(f"wrote examples/{name} ({len(data):,} bytes)")


if __name__ == "__main__":
    main()
