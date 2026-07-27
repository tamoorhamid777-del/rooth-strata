"""Rooth Strata CLI — all 25 commands via Click + Rich."""

from __future__ import annotations

import json
import sys
from typing import Optional

import click
from rich import print as rprint
from rich.console import Console
from rich.table import Table

from strata import __version__
from strata.graph.connectors import MockConnector, get_connector
from strata.graph.dag import CloudStateGraph
from strata.graph.diff import GraphDiffEngine
from strata.graph.discovery import ResourceDiscovery
from strata.models import IaCFormat, Provider
from strata.synthesis.codegen import ReverseIaCGenerator

console = Console()


def _get_mock_connector() -> MockConnector:
    return MockConnector()


def _get_discovery(connector: Optional[MockConnector] = None) -> ResourceDiscovery:
    return ResourceDiscovery(connector or _get_mock_connector())


# ── Root ───────────────────────────────────────────────────────────────────


@click.group()
@click.version_option(__version__, prog_name="rooth-strata")
def main() -> None:
    """🌐 Rooth Strata — Autonomous Cloud State Reconciliation Engine.

    Eliminate cloud drift with bi-directional self-healing IaC sync.
    """


# ── connect ────────────────────────────────────────────────────────────────


@main.group()
def connect() -> None:
    """Connect to a cloud provider account."""


@connect.command("aws")
@click.option("--profile", default="default", help="AWS profile name")
@click.option("--region", default="us-east-1", help="AWS region")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def connect_aws(profile: str, region: str, as_json: bool) -> None:
    """Connect to AWS account."""
    result = {"provider": "aws", "profile": profile, "region": region, "status": "connected (mock)"}
    if as_json:
        click.echo(json.dumps(result))
    else:
        console.print(
            f"[green]✅ Connected to AWS[/green] profile={profile} region={region} (mock mode)"
        )


@connect.command("gcp")
@click.option("--project", required=True, help="GCP project ID")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def connect_gcp(project: str, as_json: bool) -> None:
    """Connect to GCP project."""
    result = {"provider": "gcp", "project": project, "status": "connected (mock)"}
    if as_json:
        click.echo(json.dumps(result))
    else:
        console.print(f"[green]✅ Connected to GCP[/green] project={project} (mock mode)")


@connect.command("azure")
@click.option("--subscription", required=True, help="Azure subscription ID")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def connect_azure(subscription: str, as_json: bool) -> None:
    """Connect to Azure subscription."""
    result = {"provider": "azure", "subscription": subscription, "status": "connected (mock)"}
    if as_json:
        click.echo(json.dumps(result))
    else:
        console.print(
            f"[green]✅ Connected to Azure[/green] subscription={subscription} (mock mode)"
        )


# ── graph ──────────────────────────────────────────────────────────────────


@main.group()
def graph() -> None:
    """Build and explore the Cloud-Native State Graph."""


@graph.command("build")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def graph_build(as_json: bool) -> None:
    """Build/refresh the Cloud-Native State Graph."""
    discovery = _get_discovery()
    resources = discovery.discover()
    g = CloudStateGraph()
    g.build(resources)
    result = {
        "nodes": g.node_count(),
        "edges": g.edge_count(),
        "is_dag": g.is_dag(),
        "resources": len(resources),
    }
    if as_json:
        click.echo(json.dumps(result))
    else:
        console.print(
            f"[green]✅ Graph built:[/green] {g.node_count()} nodes, {g.edge_count()} edges, DAG={g.is_dag()}"
        )


@graph.command("show")
@click.option(
    "--format", "fmt", type=click.Choice(["ascii", "json", "dot", "mermaid"]), default="ascii"
)
def graph_show(fmt: str) -> None:
    """Display the Cloud-Native State Graph."""
    discovery = _get_discovery()
    resources = discovery.discover()
    g = CloudStateGraph()
    g.build(resources)
    if fmt == "ascii":
        click.echo(g.to_ascii())
    elif fmt == "json":
        click.echo(g.to_json())
    elif fmt == "dot":
        click.echo(g.to_dot())
    elif fmt == "mermaid":
        click.echo(g.to_mermaid())


@graph.command("export")
@click.option("--format", "fmt", type=click.Choice(["json", "dot", "mermaid"]), default="json")
@click.option("--output", "-o", default="-", help="Output file (default: stdout)")
def graph_export(fmt: str, output: str) -> None:
    """Export the Cloud-Native State Graph."""
    discovery = _get_discovery()
    resources = discovery.discover()
    g = CloudStateGraph()
    g.build(resources)
    if fmt == "json":
        content = g.to_json()
    elif fmt == "dot":
        content = g.to_dot()
    else:
        content = g.to_mermaid()
    if output == "-":
        click.echo(content)
    else:
        with open(output, "w") as f:
            f.write(content)
        console.print(f"[green]✅ Graph exported to {output}[/green]")


# ── drift ──────────────────────────────────────────────────────────────────


@main.group()
def drift() -> None:
    """Detect and sync infrastructure drift."""


@drift.command("detect")
@click.option("--repo", default=".", help="Path to IaC repository")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def drift_detect(repo: str, as_json: bool) -> None:
    """Detect drift between live cloud and IaC repo."""
    discovery = _get_discovery()
    resources = discovery.discover()
    engine = GraphDiffEngine()
    items = engine.detect_drift(resources)
    if as_json:
        click.echo(json.dumps([i.to_dict() for i in items]))
    else:
        if not items:
            console.print("[green]✅ No drift detected[/green]")
            return
        table = Table(title=f"Drift Report — {len(items)} item(s)")
        table.add_column("Resource", style="cyan")
        table.add_column("Type")
        table.add_column("Drift")
        table.add_column("Risk", style="bold")
        table.add_column("Fields")
        for item in items:
            risk_color = {
                "critical": "red",
                "high": "orange3",
                "medium": "yellow",
                "low": "green",
            }.get(item.risk_level.value, "white")
            table.add_row(
                item.resource_name,
                item.resource_type,
                item.drift_type.value,
                f"[{risk_color}]{item.risk_level.value.upper()}[/{risk_color}]",
                ", ".join(item.diff_fields[:3]),
            )
        console.print(table)


@drift.command("report")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def drift_report(as_json: bool) -> None:
    """Generate human-readable drift report."""
    discovery = _get_discovery()
    resources = discovery.discover()
    engine = GraphDiffEngine()
    items = engine.detect_drift(resources)
    if as_json:
        click.echo(json.dumps([i.to_dict() for i in items]))
    else:
        click.echo(engine.generate_report(items))


@drift.command("sync")
@click.option("--auto-pr", is_flag=True, help="Open GitHub PRs for drifted resources")
@click.option("--dry-run", is_flag=True, default=True, help="Simulate without creating PRs")
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["terraform", "pulumi_python", "cloudformation"]),
    default="terraform",
)
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def drift_sync(auto_pr: bool, dry_run: bool, fmt: str, as_json: bool) -> None:
    """Generate IaC code and optionally open PRs for drifted resources."""
    from strata.synthesis.autopr import AutoPRPipeline

    discovery = _get_discovery()
    resources = discovery.discover()
    resources_by_id = {r.id: r for r in resources}
    engine = GraphDiffEngine()
    items = engine.detect_drift(resources)

    iac_fmt = IaCFormat(fmt)
    pipeline = AutoPRPipeline(fmt=iac_fmt, dry_run=dry_run)
    results = pipeline.process_drift(items, resources_by_id)

    if as_json:
        click.echo(json.dumps([r.to_dict() for r in results]))
    else:
        click.echo(pipeline.generate_report(results))


# ── finops ─────────────────────────────────────────────────────────────────


@main.group()
def finops() -> None:
    """FinOps cost optimization and zombie resource pruning."""


@finops.command("scan")
@click.option("--days", default=14, help="Days without traffic to consider orphaned")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def finops_scan(days: int, as_json: bool) -> None:
    """Scan for orphaned/zombie resources."""
    discovery = _get_discovery()
    discovery.discover()
    orphaned = discovery.get_orphaned(days)
    if as_json:
        click.echo(json.dumps([r.to_dict() for r in orphaned]))
    else:
        if not orphaned:
            console.print(f"[green]✅ No orphaned resources found (>{days} days)[/green]")
            return
        table = Table(title=f"Orphaned Resources — {len(orphaned)} found")
        table.add_column("Name", style="cyan")
        table.add_column("Type")
        table.add_column("Environment")
        table.add_column("Cost/mo", justify="right")
        table.add_column("Last Traffic")
        for r in orphaned:
            last = r.last_traffic.strftime("%Y-%m-%d") if r.last_traffic else "Never"
            table.add_row(r.name, r.resource_type, r.environment, f"${r.cost_per_month:.2f}", last)
        console.print(table)
        total = sum(r.cost_per_month for r in orphaned)
        console.print(
            f"\n[bold]Total potential savings: ${total:.2f}/mo (${total * 12:.2f}/yr)[/bold]"
        )


@finops.command("prune")
@click.option("--dry-run", is_flag=True, default=True, help="Simulate without deleting")
@click.option("--confirm", is_flag=True, help="Execute pruning (disables dry-run)")
@click.option("--days", default=14, help="Days without traffic to consider orphaned")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def finops_prune(dry_run: bool, confirm: bool, days: int, as_json: bool) -> None:
    """Prune orphaned resources after blast-radius verification."""
    from strata.autopilot.prune import AutoPruneEngine

    actual_dry_run = not confirm
    discovery = _get_discovery()
    resources = discovery.discover()
    g = CloudStateGraph()
    g.build(resources)
    engine = AutoPruneEngine(discovery=discovery, graph=g, orphan_days=days, dry_run=actual_dry_run)
    results = engine.prune()

    if as_json:
        click.echo(json.dumps([r.to_dict() for r in results]))
    else:
        prefix = "[DRY RUN] " if actual_dry_run else ""
        table = Table(title=f"{prefix}Prune Results — {len(results)} evaluated")
        table.add_column("Resource", style="cyan")
        table.add_column("Type")
        table.add_column("Action")
        table.add_column("Cost/mo", justify="right")
        for r in results:
            action_color = {
                "pruned": "green",
                "dry_run": "blue",
                "skipped": "yellow",
                "requires_approval": "red",
            }.get(r.action_taken, "white")
            table.add_row(
                r.resource_name,
                r.resource_type,
                f"[{action_color}]{r.action_taken}[/{action_color}]",
                f"${r.cost_per_month:.2f}",
            )
        console.print(table)


@finops.command("report")
@click.option("--period", default="monthly", type=click.Choice(["monthly", "weekly", "daily"]))
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def finops_report_cmd(period: str, as_json: bool) -> None:
    """Generate FinOps cost savings report."""
    from strata.workflows.finops import FinOpsPipeline

    pipeline = FinOpsPipeline(connector=_get_mock_connector(), dry_run=True)
    result = pipeline.run()
    if as_json:
        click.echo(json.dumps(result.finops_report.to_dict()))
    else:
        click.echo(pipeline.render_report(result))


# ── security ───────────────────────────────────────────────────────────────


@main.group()
def security() -> None:
    """Security scanning and auto-containment."""


@security.command("scan")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def security_scan(as_json: bool) -> None:
    """Run CIS baseline security scan."""
    from strata.autopilot.revert import AutoRevertEngine

    discovery = _get_discovery()
    resources = discovery.discover()
    engine = AutoRevertEngine(dry_run=True)
    violations = engine.scan(resources)

    if as_json:
        click.echo(json.dumps([v.to_dict() for v in violations]))
    else:
        click.echo(engine.generate_security_report(violations))


@security.command("auto-contain")
@click.option("--enable", is_flag=True, help="Enable auto-containment")
@click.option("--dry-run", is_flag=True, default=True, help="Simulate without reverting")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def security_auto_contain(enable: bool, dry_run: bool, as_json: bool) -> None:
    """Enable auto-containment for security violations."""
    from strata.workflows.security import SecurityPipeline

    pipeline = SecurityPipeline(
        connector=_get_mock_connector(), dry_run=dry_run, auto_revert=enable
    )
    result = pipeline.run()

    if as_json:
        click.echo(
            json.dumps(
                {
                    "violations": [v.to_dict() for v in result.violations],
                    "reverts": [r.to_dict() for r in result.revert_results],
                }
            )
        )
    else:
        click.echo(result.security_report)
        console.print(f"\n[bold]{result.summary()}[/bold]")


@security.command("audit")
@click.option("--limit", default=50, help="Number of audit entries to show")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def security_audit(limit: int, as_json: bool) -> None:
    """Show security audit log."""
    from strata.store import StrataStore

    store = StrataStore()
    entries = store.get_audit_log(limit)
    if as_json:
        click.echo(json.dumps(entries))
    else:
        if not entries:
            console.print("[yellow]No audit entries found[/yellow]")
            return
        table = Table(title=f"Audit Log — last {len(entries)} entries")
        table.add_column("Timestamp")
        table.add_column("Action", style="cyan")
        table.add_column("Resource")
        table.add_column("Actor")
        table.add_column("Outcome")
        for e in entries:
            table.add_row(
                e["timestamp"][:19], e["action"], e["resource_name"], e["actor"], e["outcome"]
            )
        console.print(table)


# ── reconcile ──────────────────────────────────────────────────────────────


@main.group()
def reconcile() -> None:
    """Plan and execute full cloud reconciliation."""


@reconcile.command("plan")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def reconcile_plan(as_json: bool) -> None:
    """Generate full reconciliation plan with risk scores."""
    from strata.autopilot.planner import ReconciliationPlanner
    from strata.autopilot.revert import AutoRevertEngine

    discovery = _get_discovery()
    resources = discovery.discover()
    g = CloudStateGraph()
    g.build(resources)

    engine = GraphDiffEngine()
    drift_items = engine.detect_drift(resources)
    orphaned = discovery.get_orphaned(14)

    revert_engine = AutoRevertEngine(dry_run=True)
    violations = revert_engine.scan(resources)

    planner = ReconciliationPlanner(g)
    plan = planner.build_plan(
        drift_items=drift_items, violations=violations, orphaned=orphaned, dry_run=True
    )

    if as_json:
        click.echo(json.dumps(plan.to_dict()))
    else:
        click.echo(planner.render_plan(plan))


@reconcile.command("apply")
@click.option("--dry-run", is_flag=True, default=True, help="Simulate without applying")
@click.option("--confirm", is_flag=True, help="Execute reconciliation (disables dry-run)")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def reconcile_apply(dry_run: bool, confirm: bool, as_json: bool) -> None:
    """Apply the reconciliation plan."""
    from strata.autopilot.planner import ReconciliationPlanner
    from strata.autopilot.revert import AutoRevertEngine

    actual_dry_run = not confirm
    discovery = _get_discovery()
    resources = discovery.discover()
    resources_by_id = {r.id: r for r in resources}
    g = CloudStateGraph()
    g.build(resources)

    engine = GraphDiffEngine()
    drift_items = engine.detect_drift(resources)
    orphaned = discovery.get_orphaned(14)
    revert_engine = AutoRevertEngine(dry_run=actual_dry_run)
    violations = revert_engine.scan(resources)

    planner = ReconciliationPlanner(g)
    plan = planner.build_plan(
        drift_items=drift_items, violations=violations, orphaned=orphaned, dry_run=actual_dry_run
    )
    entries = planner.execute_plan(plan, resources_by_id)

    if as_json:
        click.echo(json.dumps([e.to_dict() for e in entries]))
    else:
        prefix = "[DRY RUN] " if actual_dry_run else ""
        console.print(
            f"[green]{prefix}Reconciliation applied: {len(entries)} step(s) executed[/green]"
        )


# ── watch ──────────────────────────────────────────────────────────────────


@main.command()
@click.option("--interval", default=60, help="Polling interval in seconds (fallback if no events)")
def watch(interval: int) -> None:
    """Start continuous monitoring mode (event-driven)."""
    console.print(f"[bold blue]👁  Strata Watch Mode[/bold blue] — polling every {interval}s")
    console.print("Press Ctrl+C to stop.\n")
    import time

    try:
        while True:
            discovery = _get_discovery()
            resources = discovery.discover()
            engine = GraphDiffEngine()
            items = engine.detect_drift(resources)
            if items:
                console.print(f"[yellow]⚠️  {len(items)} drift item(s) detected[/yellow]")
            else:
                console.print("[green]✅ No drift[/green]")
            time.sleep(interval)
    except KeyboardInterrupt:
        console.print("\n[bold]Watch stopped.[/bold]")


# ── dashboard ──────────────────────────────────────────────────────────────


@main.command()
@click.option("--host", default="127.0.0.1", help="Host to bind")
@click.option("--port", default=8421, help="Port to bind")
@click.option("--no-browser", is_flag=True, help="Don't open browser automatically")
def dashboard(host: str, port: int, no_browser: bool) -> None:
    """Launch the web dashboard."""
    try:
        import uvicorn  # type: ignore

        from strata.interfaces.server import app

        if not no_browser:
            import threading
            import webbrowser

            threading.Timer(1.5, lambda: webbrowser.open(f"http://{host}:{port}")).start()

        console.print(f"[bold green]🌐 Strata Dashboard[/bold green] → http://{host}:{port}")
        uvicorn.run(app, host=host, port=port, log_level="warning")
    except ImportError:
        console.print("[red]uvicorn not installed. Run: pip install uvicorn[/red]")
        sys.exit(1)


# ── config ─────────────────────────────────────────────────────────────────


@main.group()
def config() -> None:
    """Configuration management."""


@config.command("show")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def config_show(as_json: bool) -> None:
    """Show current configuration."""
    from strata.config import get_config

    cfg = get_config()
    data = {
        "log_level": cfg.log_level,
        "no_telemetry": cfg.no_telemetry,
        "autopilot": {
            "dry_run_default": cfg.autopilot.dry_run_default,
            "orphan_days_threshold": cfg.autopilot.orphan_days_threshold,
            "auto_revert_security": cfg.autopilot.auto_revert_security,
        },
        "web": {"host": cfg.web.host, "port": cfg.web.port},
    }
    if as_json:
        click.echo(json.dumps(data))
    else:
        console.print_json(json.dumps(data))


@config.command("init")
def config_init() -> None:
    """Initialize a default config file."""
    from strata.config import DEFAULT_CONFIG_PATH, StrataConfig

    cfg = StrataConfig()
    cfg.save()
    console.print(f"[green]✅ Config initialized at {DEFAULT_CONFIG_PATH}[/green]")


# ── version ────────────────────────────────────────────────────────────────


@main.command()
def version() -> None:
    """Show version information."""
    console.print(f"[bold]rooth-strata[/bold] version [cyan]{__version__}[/cyan]")


# ── console ────────────────────────────────────────────────────────────────


@main.command()
def console_cmd() -> None:
    """Launch the interactive Strata console REPL."""
    from strata.interfaces.repl import StrataConsole

    repl = StrataConsole()
    repl.run()


# Rename to avoid shadowing built-in
main.add_command(console_cmd, name="console")
