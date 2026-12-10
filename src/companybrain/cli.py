"""Command line: ``companybrain serve | reset-demo | demo | ask | eval retrieval | version``."""

from __future__ import annotations

import json
import re
import tempfile
import webbrowser
from datetime import date
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel

from . import __version__
from .config import DEFAULT_PORT, Settings

app = typer.Typer(help="CompanyBrain: an enterprise knowledge and intelligence platform.", no_args_is_help=True,
                  add_completion=False)
eval_app = typer.Typer(help="Evaluation on a question set.", no_args_is_help=True)
app.add_typer(eval_app, name="eval")
console = Console()

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="Interface to bind. Keep the default unless you know why."),
    port: int = typer.Option(DEFAULT_PORT, help="Port for the web app and the API."),
    home: Path | None = typer.Option(None, help="Data folder (default: $COMPANYBRAIN_HOME or ~/.companybrain)."),
    open_browser: bool = typer.Option(False, "--open/--no-open", help="Open the web app in a browser."),
    allow_host: list[str] = typer.Option([], help="Extra Host header names to accept (when not on loopback)."),
) -> None:
    """Start the web app and the API (http://127.0.0.1:8810 by default). First start builds the demo company."""
    import uvicorn

    from .app import create_app

    settings = Settings.from_env(host=host, port=port, home=home)
    extra = list(allow_host)
    if host not in LOOPBACK:
        console.print(
            "[bold red]WARNING:[/bold red] binding to [bold]" + host + "[/bold]. Demo sign-in has no passwords: "
            "anyone who can reach this address can sign in as any demo user. Use 127.0.0.1 unless this machine is "
            "on a network you fully trust.")
        if host not in ("0.0.0.0", "::"):
            extra.append(host)
    first = not settings.db_path.exists()
    if first:
        console.print("First start: building the demo company (every document goes through the pipeline)...")
    application = create_app(settings, extra_hosts=extra)
    console.print(f"CompanyBrain {__version__}: open [bold]http://127.0.0.1:{port}[/bold]  (data: {settings.home})")
    if open_browser:
        webbrowser.open(f"http://127.0.0.1:{port}")
    uvicorn.run(application, host=host, port=port, log_level="info")


@app.command("reset-demo")
def reset_demo(
    home: Path | None = typer.Option(None, help="Data folder (default: $COMPANYBRAIN_HOME or ~/.companybrain)."),
) -> None:
    """Rebuild the demo company as of today (the audit log is kept). Stop the server first."""
    from .runtime import Brain
    from .seed.seeder import reset_demo as run_reset

    brain = Brain(Settings.from_env(home=home, inline_pipeline=True))
    try:
        report = run_reset(brain)
    finally:
        brain.close()
    console.print(f"Demo company rebuilt: {report['documents']} documents, reference date "
                  f"{report['reference_date']}.")
    if report["not_ready"]:
        console.print(f"[red]Not ready:[/red] {report['not_ready']}")
        raise typer.Exit(1)


@app.command()
def demo(
    record: Path | None = typer.Option(None, help="Also save the output as an SVG terminal recording."),
) -> None:
    """A short walk-through in the terminal: seed, cited answers as two users, insights. No model, no network."""
    from .demo import run_demo

    out = Console(record=True, width=110) if record else console
    run_demo(out)
    if record:
        svg = re.sub(r"\s*<!--\s*Generated\s+with Rich[^>]*-->", "", out.export_svg(title="companybrain demo"))
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(svg, encoding="utf-8")
        console.print(f"Saved {record}")


@app.command()
def ask(
    question: str = typer.Argument(..., help="The question, in quotes."),
    as_user: str = typer.Option("emp_tom_becker", "--as", help="Demo user: id, e-mail or full name."),
    home: Path | None = typer.Option(None, help="Data folder (default: $COMPANYBRAIN_HOME or ~/.companybrain)."),
    as_json: bool = typer.Option(False, "--json", help="Print the full answer payload as JSON."),
) -> None:
    """Ask a question as a demo user and print the cited answer."""
    from .answer.service import ask as ask_service
    from .evalkit.runner import _principal
    from .runtime import Brain

    brain = Brain(Settings.from_env(home=home, inline_pipeline=True))
    try:
        company_id = brain.demo_company_id() or ""
        try:
            principal = _principal(brain, company_id, as_user)
        except ValueError as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(2) from exc
        answer = ask_service(brain, principal, question, persist=False, channel="cli")
    finally:
        brain.close()
    if as_json:
        console.print_json(json.dumps(answer))
        return
    who = f"{principal.name} ({principal.role.replace('_', ' ')}, {principal.department})"
    console.print(Panel(answer["answer"], title=question, title_align="left", subtitle=f"asked as {who}",
                        subtitle_align="right"))
    for citation in answer["citations"]:
        quote = " ".join((citation["quote"] or "").split())[:110]
        console.print(f"  [bold][{citation['n']}][/bold] {citation['title']}: [dim]{quote}[/dim]")
    console.print(f"[dim]{answer['engine']['answer_label']} · {answer['engine']['retrieval_label']} · "
                  f"confidence {answer['confidence']['label']}[/dim]")


@app.command()
def version() -> None:
    """Print the version."""
    console.print(__version__)


@eval_app.command("retrieval")
def eval_retrieval(
    file: Path = typer.Option(Path("evals/questions_dev.jsonl"), help="Question set (JSON lines)."),
    out: Path = typer.Option(Path("evals/results"), help="Where to write the JSON and Markdown results."),
    engine: str = typer.Option("keyword", help="keyword, or hybrid (needs the semantic extra and the model)."),
    today: str | None = typer.Option(None, help="Pin the reference date (YYYY-MM-DD) for a reproducible run."),
    home: Path | None = typer.Option(None, help="Evaluate an existing data folder instead of a fresh demo seed."),
    kind: str | None = typer.Option(None, help="development or held-out (default: from the file name)."),
    label: str | None = typer.Option(None, help="Suffix for the result files, for example 'after'."),
) -> None:
    """Recall of the gold document and answer-fact match on a question set, over a freshly seeded demo company."""
    from .evalkit.runner import KINDS, evaluate, kind_of, load_questions, write_results
    from .runtime import Brain

    if not file.is_file():
        console.print(f"[red]Question set not found:[/red] {file}")
        raise typer.Exit(2)
    questions = load_questions(file)
    kind = kind or kind_of(file)
    if kind not in KINDS:
        console.print(f"[red]Unknown kind:[/red] {kind} (use development or held-out)")
        raise typer.Exit(2)
    with tempfile.TemporaryDirectory(prefix="companybrain-eval-") as tmp:
        settings = Settings(home=home or Path(tmp), retrieval="keyword" if engine == "keyword" else "hybrid",
                            inline_pipeline=True, today=date.fromisoformat(today) if today else None)
        brain = Brain(settings)
        try:
            active = brain.engine_status()["retrieval"]
            if engine != "keyword" and active != "hybrid":
                console.print(f"[red]Hybrid retrieval is not available:[/red] {brain.semantic.reason}")
                raise typer.Exit(2)
            result = evaluate(brain, questions, kind=kind)
        finally:
            brain.close()
    name = f"{file.stem}_{active}" + (f"_{label}" if label else "")
    json_path, md_path = write_results(result, out, name)
    summary = result["summary"]
    console.print(f"{summary['questions']} questions · engine {active} · {kind} set")
    console.print(f"recall@1 {summary['recall_at']['1']:.1%} · recall@3 {summary['recall_at']['3']:.1%} · "
                  f"recall@5 {summary['recall_at']['5']:.1%}")
    console.print(f"answer has the expected fact {summary['answer_fact_match']:.1%} "
                  f"({summary['direct_with_fact']} direct, {summary['closest_with_fact']} in the closest-passages "
                  f"tier) · answered without the fact {summary['answered_without_fact']} · wrongly refused "
                  f"{summary['wrongly_refused']}")
    console.print(f"must-refuse refused {summary['must_refuse_refused']} of {summary['should_abstain']} · "
                  f"permission probes clean {summary['permission_probes_clean']} of "
                  f"{summary['permission_probes']} · restricted facts leaked {summary['restricted_facts_leaked']}")
    console.print(f"Wrote {json_path} and {md_path}")
