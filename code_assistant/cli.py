from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table

from code_assistant import tracking
from code_assistant.errors import CodeAssistantError
from code_assistant.scanners.models import SEVERITY_ORDER, Finding, severity_at_least

app = typer.Typer(help="Assistant RAG pour comprendre et auditer un dépôt de code.", no_args_is_help=True)
console = Console()

RepoOption = Annotated[Path, typer.Option(
    "--repo", "-r", help="Chemin du dépôt.", exists=True, file_okay=False, resolve_path=True,
)]
SEVERITY_STYLE = {"critical": "bold red", "high": "red", "medium": "yellow", "low": "cyan"}


@app.callback()
def main(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    logging.basicConfig(level=logging.INFO if verbose else logging.WARNING, format="%(levelname)s %(message)s")


@contextmanager
def handle_errors() -> Iterator[None]:
    try:
        yield
    except CodeAssistantError as exc:
        console.print(f"[bold red]Erreur :[/] {exc}")
        raise typer.Exit(code=1) from exc
    except KeyboardInterrupt:
        console.print("[yellow]Interrompu.[/]")
        raise typer.Exit(code=130) from None


def _settings():
    from code_assistant.config import get_settings

    return get_settings()


def _print_answer(answer) -> None:
    console.print(Markdown(answer.text))
    if answer.sources:
        console.print("\n[dim]Sources : " + ", ".join(answer.sources) + "[/]")


def _print_findings(findings: list[Finding]) -> None:
    table = Table(show_lines=False)
    for col in ("Sévérité", "Catégorie", "Règle", "Emplacement", "Message"):
        table.add_column(col, overflow="fold")
    for f in findings:
        style = SEVERITY_STYLE.get(f.severity, "")
        table.add_row(f"[{style}]{f.severity}[/]", f.category, f.rule_id, f"{f.file}:{f.line}", f.message)
    console.print(table)


@app.command()
def ingest(repo: RepoOption = Path(".")) -> None:
    """Indexe le dépôt dans la base vectorielle."""
    from code_assistant.indexer import ingest_repository

    with handle_errors():
        settings = _settings()
        with console.status("Indexation en cours…"), tracking.run("ingest", settings, {"repo": repo.name}) as run:
            stats = ingest_repository(repo, settings)
            run.log_metrics({"files": stats.files, "chunks": stats.chunks,
                             "chunks_per_file": stats.chunks / stats.files})
    console.print(f"[green]✔[/] {stats.files} fichiers, {stats.chunks} chunks indexés ({stats.collection}).")


@app.command()
def ask(question: str, repo: RepoOption = Path(".")) -> None:
    """Pose une question sur le code (réponse sourcée)."""
    from code_assistant import chains

    with handle_errors():
        settings = _settings()
        with console.status("Recherche et génération…"), \
                tracking.run("ask", settings, {"repo": repo.name}, prompt="qa") as run:
            answer = chains.ask(repo, question, settings)
            tracking.log_answer(run, question, answer.text, answer.sources)
    _print_answer(answer)


@app.command()
def explain(feature: str, repo: RepoOption = Path(".")) -> None:
    """Explique une fonctionnalité de bout en bout."""
    from code_assistant import chains

    with handle_errors():
        settings = _settings()
        with console.status("Analyse de la fonctionnalité…"), \
                tracking.run("explain", settings, {"repo": repo.name}, prompt="explain") as run:
            answer = chains.explain_feature(repo, feature, settings)
            tracking.log_answer(run, feature, answer.text, answer.sources)
    _print_answer(answer)


@app.command()
def overview(repo: RepoOption = Path(".")) -> None:
    """Vue d'ensemble : architecture, fonctionnalités, points d'entrée."""
    from code_assistant import chains

    with handle_errors():
        settings = _settings()
        with console.status("Cartographie du dépôt…"), \
                tracking.run("overview", settings, {"repo": repo.name}, prompt="overview") as run:
            answer = chains.overview(repo, settings)
            run.log_metrics({"answer_chars": len(answer.text)})
            run.log_text(answer.text, "overview.md")
    _print_answer(answer)


@app.command()
def scan(
    repo: RepoOption = Path("."),
    as_json: Annotated[bool, typer.Option("--json", help="Sortie JSON.")] = False,
    fail_on: Annotated[str | None, typer.Option(help="Code retour 1 si alerte >= ce niveau (CI).")] = None,
) -> None:
    """Analyse statique sans LLM : secrets, fuites de ressources/mémoire, failles."""
    from code_assistant.scanners import scan_repository

    if fail_on and fail_on not in SEVERITY_ORDER:
        raise typer.BadParameter(f"Valeurs possibles : {', '.join(SEVERITY_ORDER)}", param_hint="--fail-on")

    with handle_errors():
        settings = _settings()
        with tracking.run("scan", settings, {"repo": repo.name}) as run:
            findings = scan_repository(repo, settings.max_file_bytes)
            tracking.log_findings(run, findings)

    if as_json:
        typer.echo(json.dumps([f.to_dict() for f in findings], ensure_ascii=False, indent=2))
    elif findings:
        _print_findings(findings)
        console.print(f"\n{len(findings)} alerte(s).")
    else:
        console.print("[green]✔ Aucune alerte.[/]")

    if fail_on and any(severity_at_least(f.severity, fail_on) for f in findings):
        raise typer.Exit(code=1)


@app.command()
def audit(
    repo: RepoOption = Path("."),
    max_findings: Annotated[int, typer.Option(min=1, max=200)] = 40,
) -> None:
    """Analyse statique + triage par le LLM (verdict, impact, correctif)."""
    from code_assistant import chains

    with handle_errors():
        settings = _settings()
        with console.status("Audit en cours…"), \
                tracking.run("audit", settings, {"repo": repo.name}, prompt="audit") as run:
            answer, findings = chains.audit(repo, settings, max_findings)
            tracking.log_findings(run, findings)
            run.log_text(answer.text, "audit.md")
    if findings:
        _print_findings(findings[:max_findings])
    _print_answer(answer)


@app.command("prompts")
def register_prompts() -> None:
    """Publie les prompts modifiés dans le Prompt Registry MLflow (une version par changement)."""
    from code_assistant.prompts import register_all

    with handle_errors():
        settings = _settings()
        try:
            results = register_all(settings)
        except RuntimeError as exc:
            console.print(f"[bold red]Erreur :[/] {exc}")
            raise typer.Exit(code=1) from exc
    for name, status in results.items():
        console.print(f"  [bold]{name}[/] : {status}")
    if any(status.startswith("échec") for status in results.values()):
        raise typer.Exit(code=1)


DatasetOption = Annotated[Path, typer.Option(
    "--dataset", "-d", help="Jeu de questions JSON.", exists=True, dir_okay=False, resolve_path=True,
)]


def _print_eval(report) -> None:
    table = Table()
    for col in ("Question", "Hit", "RR", "Top fichiers"):
        table.add_column(col, overflow="fold")
    for row in report.rows:
        table.add_row(row["question"], "✔" if row["hit"] else "[red]✘[/]",
                      f"{row['reciprocal_rank']:.2f}", ", ".join(row["retrieved"][:3]))
    console.print(table)
    console.print("  ".join(f"[bold]{k}[/]={v:.3f}" for k, v in report.metrics.items()))


@app.command()
def evaluate(
    dataset: DatasetOption = Path("eval/questions.json"),
    repo: RepoOption = Path("."),
    judge: Annotated[bool, typer.Option("--judge", help="Note aussi les réponses (appels LLM payants).")] = False,
    min_hit_rate: Annotated[float | None, typer.Option(min=0, max=1, help="Seuil de quality gate.")] = None,
    min_mrr: Annotated[float | None, typer.Option(min=0, max=1, help="Seuil de quality gate.")] = None,
    min_faithfulness: Annotated[float | None, typer.Option(min=1, max=5, help="Seuil (avec --judge).")] = None,
) -> None:
    """Évalue le RAG, journalise dans MLflow et échoue (code 1) si un seuil n'est pas atteint."""
    from code_assistant.evaluation import check_gate, evaluate_retrieval, judge_cases, load_cases

    if min_faithfulness is not None and not judge:
        raise typer.BadParameter("--min-faithfulness nécessite --judge.", param_hint="--min-faithfulness")

    with handle_errors():
        settings = _settings()
        cases = load_cases(dataset)
        tags = {"repo": repo.name, "dataset": dataset.name, "judge": judge}
        with console.status(f"Évaluation de {len(cases)} questions…"), \
                tracking.run("evaluate", settings, tags, prompt="judge" if judge else None) as run:
            report = evaluate_retrieval(repo, cases, settings)
            metrics = dict(report.metrics)
            run.log_dict(report.rows, "eval_results.json")
            if judge:
                judged = judge_cases(repo, cases, settings)
                metrics.update(judged.metrics)
                run.log_dict(judged.rows, "judge_results.json")
            failures = check_gate(metrics, {"hit_rate": min_hit_rate, "mrr": min_mrr,
                                            "faithfulness_avg": min_faithfulness})
            run.log_metrics({**metrics, "gate_passed": float(not failures)})

    _print_eval(report)
    if judge:
        console.print("  ".join(f"[bold]{k}[/]={v:.2f}" for k, v in judged.metrics.items()))
    if failures:
        console.print("[bold red]Quality gate échouée :[/]\n  " + "\n  ".join(failures))
        raise typer.Exit(code=1)
    if any(v is not None for v in (min_hit_rate, min_mrr, min_faithfulness)):
        console.print("[green]✔ Quality gate passée.[/]")


def _parse_ints(raw: str, option: str) -> list[int]:
    try:
        values = sorted({int(v) for v in raw.split(",") if v.strip()})
    except ValueError as exc:
        raise typer.BadParameter("Liste d'entiers séparés par des virgules attendue.", param_hint=option) from exc
    if not values or values[0] < 1:
        raise typer.BadParameter("Valeurs strictement positives attendues.", param_hint=option)
    return values


@app.command()
def sweep(
    dataset: DatasetOption = Path("eval/questions.json"),
    repo: RepoOption = Path("."),
    chunk_sizes: Annotated[str, typer.Option(help="Ex. 800,1500,2500")] = "800,1500,2500",
    top_ks: Annotated[str, typer.Option(help="Ex. 4,8")] = "4,8",
) -> None:
    """Compare chunk_size × top_k : un run MLflow parent, un run enfant par configuration."""
    sizes, ks = _parse_ints(chunk_sizes, "--chunk-sizes"), _parse_ints(top_ks, "--top-ks")
    if sizes[0] < 200:
        raise typer.BadParameter("chunk_size minimal : 200.", param_hint="--chunk-sizes")

    from dataclasses import replace

    from code_assistant.evaluation import evaluate_retrieval, load_cases
    from code_assistant.indexer import ingest_repository

    results: list[dict] = []
    with handle_errors():
        base = _settings()
        cases = load_cases(dataset)
        tags = {"repo": repo.name, "dataset": dataset.name}
        with tracking.run("sweep", base, tags) as parent:
            for size in sizes:
                config = replace(base, chunk_size=size, chunk_overlap=min(base.chunk_overlap, size // 4))
                with console.status(f"Indexation chunk_size={size}…"):
                    stats = ingest_repository(repo, config)
                for k in ks:
                    run_config = replace(config, top_k=k)
                    with console.status(f"Évaluation chunk_size={size}, top_k={k}…"), \
                            tracking.run(f"chunk{size}-k{k}", run_config, tags, nested=True) as child:
                        report = evaluate_retrieval(repo, cases, run_config)
                        child.log_metrics({**report.metrics, "chunks": stats.chunks})
                        child.log_dict(report.rows, "eval_results.json")
                    results.append({"chunk_size": size, "top_k": k, "chunks": stats.chunks, **report.metrics})

            best = max(results, key=lambda r: (r["mrr"], r["hit_rate"], -r["latency_avg_s"]))
            parent.log_params({"best_chunk_size": best["chunk_size"], "best_top_k": best["top_k"]})
            parent.log_metrics({"best_mrr": best["mrr"], "best_hit_rate": best["hit_rate"]})
            parent.log_dict(results, "sweep_results.json")

    table = Table(title="Comparaison des configurations")
    for col in ("chunk_size", "top_k", "chunks", "hit_rate", "mrr", "recall", "latence (s)"):
        table.add_column(col, justify="right")
    for r in results:
        style = "bold green" if r is best else ""
        table.add_row(*(str(r[c]) for c in ("chunk_size", "top_k", "chunks")),
                      *(f"{r[m]:.3f}" for m in ("hit_rate", "mrr", "recall", "latency_avg_s")), style=style)
    console.print(table)
    console.print(f"[green]Meilleure configuration :[/] chunk_size={best['chunk_size']}, top_k={best['top_k']}")


if __name__ == "__main__":
    app()
