"""``companybrain demo``: a short terminal walk-through.

Builds the fictional demo company in a temporary data folder (every document goes through the real pipeline), then
asks the same questions as two different users to show cited answers and permission-aware retrieval. No language
model and no network are used.
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .answer.service import ask
from .config import Settings
from .insights.service import list_insights
from .runtime import Brain

ACCENT = "#7c6cff"
WALKTHROUGH = [
    ("emp_tom_becker", "What did management decide about the cloud migration?"),
    ("emp_tom_becker", "What is our current remote working policy?"),
    ("emp_sofia_ricci", "What were the main issues discussed in last month's finance meeting?"),
    ("emp_tom_becker", "What were the main issues discussed in last month's finance meeting?"),
    ("emp_stefan_novak", "Who has experience with SAP procurement implementation?"),
]


def run_demo(console: Console) -> None:
    with tempfile.TemporaryDirectory(prefix="companybrain-demo-") as tmp:
        started = time.perf_counter()
        brain = Brain(Settings.from_env(home=Path(tmp), retrieval="keyword", inline_pipeline=True))
        try:
            company_id = brain.demo_company_id() or ""
            engine = brain.engine_status()
            console.print(Panel.fit(
                "[bold]CompanyBrain demo[/bold]: the fictional company NovaTech Solutions\n"
                f"{engine['retrieval_label']}\n{engine['answer_label']}", border_style=ACCENT))
            store = brain.store
            table = Table(title="Seeded through the real pipeline", title_justify="left", show_lines=False)
            for column in ("Documents", "Passages", "Meetings", "Decisions", "Graph nodes", "Graph edges",
                           "Seconds"):
                table.add_column(column, justify="right")
            table.add_row(
                str(store.scalar("SELECT COUNT(*) FROM documents WHERE company_id = ? AND status = 'ready'",
                                 (company_id,))),
                str(store.scalar("SELECT COUNT(*) FROM chunks WHERE company_id = ?", (company_id,))),
                str(store.scalar("SELECT COUNT(*) FROM meetings WHERE company_id = ?", (company_id,))),
                str(store.scalar("SELECT COUNT(*) FROM decisions WHERE company_id = ?", (company_id,))),
                str(store.scalar("SELECT COUNT(*) FROM entities WHERE company_id = ?", (company_id,))),
                str(store.scalar("SELECT COUNT(DISTINCT source_id || type || target_id) FROM relations WHERE "
                                 "company_id = ?", (company_id,))),
                f"{time.perf_counter() - started:.1f}")
            console.print(table)
            console.print()
            for user_id, question in WALKTHROUGH:
                principal = brain.principal_for(company_id, user_id)
                if principal is None:
                    continue
                answer = ask(brain, principal, question, persist=False, channel="demo")
                who = f"{principal.name} ({principal.role.replace('_', ' ')}, {principal.department})"
                trace = answer["trace"]
                console.print(Panel(
                    answer["answer"], title=f"[bold]{question}[/bold]", title_align="left",
                    subtitle=f"asked as {who} · searched {trace['permission']['searchable_documents']} documents "
                             f"· {trace['timing_ms']} ms", subtitle_align="right", border_style=ACCENT))
                for citation in answer["citations"][:4]:
                    quote = " ".join((citation["quote"] or "").split())[:96]
                    console.print(f"  [bold {ACCENT}][{citation['n']}][/] {citation['title']}: [dim]{quote}[/dim]")
                console.print()
            admin = brain.principal_for(company_id, "emp_marco_bellini")
            if admin is not None:
                found = list_insights(brain, admin)["items"]
                listing = Table(title="Insights found by the detectors", title_justify="left")
                listing.add_column("Severity")
                listing.add_column("Insight")
                for insight in found[:7]:
                    listing.add_row(insight["severity"], insight["title"])
                console.print(listing)
        finally:
            brain.close()
