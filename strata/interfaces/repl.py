"""Interactive Strata Console REPL."""

from __future__ import annotations

import readline
import sys
from typing import Optional

from rich.console import Console
from rich.panel import Panel

from strata import __version__
from strata.graph.connectors import MockConnector
from strata.graph.dag import CloudStateGraph
from strata.graph.diff import GraphDiffEngine
from strata.graph.discovery import ResourceDiscovery

console = Console()

BANNER = f"""
[bold cyan]╔══════════════════════════════════════════════════╗[/bold cyan]
[bold cyan]║[/bold cyan]  [bold white]🌐 Rooth Strata Console[/bold white]  v{__version__}              [bold cyan]║[/bold cyan]
[bold cyan]║[/bold cyan]  Autonomous Cloud State Reconciliation Engine    [bold cyan]║[/bold cyan]
[bold cyan]╚══════════════════════════════════════════════════╝[/bold cyan]
Type [bold]/help[/bold] for commands, [bold]/exit[/bold] to quit.
"""

HELP_TEXT = """
[bold]Available Commands:[/bold]

  [cyan]/help[/cyan]                    Show this help
  [cyan]/exit[/cyan] or [cyan]/quit[/cyan]          Exit the console
  [cyan]/graph[/cyan]                   Build and show the state graph
  [cyan]/drift[/cyan]                   Detect drift vs IaC state
  [cyan]/finops[/cyan]                  Scan for orphaned resources
  [cyan]/security[/cyan]                Run CIS security scan
  [cyan]/reconcile[/cyan]               Generate reconciliation plan
  [cyan]/resources[/cyan]               List all discovered resources
  [cyan]/version[/cyan]                 Show version info
  [cyan]/clear[/cyan]                   Clear the screen

  Or type a natural language query:
    "show all EC2 in production"
    "find orphaned resources"
    "what has security violations"
"""

COMMANDS = [
    "/help",
    "/exit",
    "/quit",
    "/graph",
    "/drift",
    "/finops",
    "/security",
    "/reconcile",
    "/resources",
    "/version",
    "/clear",
]


def _completer(text: str, state: int) -> Optional[str]:
    options = [c for c in COMMANDS if c.startswith(text)]
    return options[state] if state < len(options) else None


class StrataConsole:
    """Interactive REPL for Strata."""

    def __init__(self) -> None:
        self._connector = MockConnector()
        self._discovery = ResourceDiscovery(self._connector)
        self._resources = self._discovery.discover()
        self._graph = CloudStateGraph()
        self._graph.build(self._resources)
        self._diff_engine = GraphDiffEngine()

        # Set up readline completion
        readline.set_completer(_completer)
        readline.parse_and_bind("tab: complete")
        try:
            readline.read_history_file(".strata_history")
        except FileNotFoundError:
            pass

    def run(self) -> None:
        """Start the REPL loop."""
        console.print(BANNER)
        while True:
            try:
                line = input("strata> ").strip()
            except (EOFError, KeyboardInterrupt):
                console.print("\n[bold]Goodbye![/bold]")
                self._save_history()
                break

            if not line:
                continue

            try:
                readline.add_history(line)
                self._dispatch(line)
            except Exception as exc:
                console.print(f"[red]Error: {exc}[/red]")

    def _dispatch(self, line: str) -> None:
        cmd = line.lower().split()[0] if line.split() else ""

        if cmd in ("/exit", "/quit"):
            console.print("[bold]Goodbye![/bold]")
            self._save_history()
            sys.exit(0)
        elif cmd == "/help":
            console.print(HELP_TEXT)
        elif cmd == "/clear":
            console.clear()
        elif cmd == "/version":
            console.print(f"rooth-strata [cyan]{__version__}[/cyan]")
        elif cmd == "/graph":
            self._cmd_graph()
        elif cmd == "/drift":
            self._cmd_drift()
        elif cmd == "/finops":
            self._cmd_finops()
        elif cmd == "/security":
            self._cmd_security()
        elif cmd == "/reconcile":
            self._cmd_reconcile()
        elif cmd == "/resources":
            self._cmd_resources()
        else:
            # Natural language query
            self._nl_query(line)

    def _cmd_graph(self) -> None:
        console.print(self._graph.to_ascii())
        console.print(
            f"\n[bold]Stats:[/bold] {self._graph.node_count()} nodes, "
            f"{self._graph.edge_count()} edges, DAG={self._graph.is_dag()}"
        )

    def _cmd_drift(self) -> None:
        items = self._diff_engine.detect_drift(self._resources)
        console.print(self._diff_engine.generate_report(items))

    def _cmd_finops(self) -> None:
        orphaned = self._discovery.get_orphaned(14)
        if not orphaned:
            console.print("[green]✅ No orphaned resources found[/green]")
            return
        total = sum(r.cost_per_month for r in orphaned)
        console.print(
            f"[yellow]Found {len(orphaned)} orphaned resource(s) — ${total:.2f}/mo potential savings[/yellow]"
        )
        for r in orphaned:
            last = r.last_traffic.strftime("%Y-%m-%d") if r.last_traffic else "Never"
            console.print(
                f"  • {r.name} ({r.resource_type}) ${r.cost_per_month:.2f}/mo — last traffic: {last}"
            )

    def _cmd_security(self) -> None:
        from strata.autopilot.revert import AutoRevertEngine

        engine = AutoRevertEngine(dry_run=True)
        violations = engine.scan(self._resources)
        console.print(engine.generate_security_report(violations))

    def _cmd_reconcile(self) -> None:
        from strata.autopilot.planner import ReconciliationPlanner
        from strata.autopilot.revert import AutoRevertEngine

        items = self._diff_engine.detect_drift(self._resources)
        orphaned = self._discovery.get_orphaned(14)
        revert_engine = AutoRevertEngine(dry_run=True)
        violations = revert_engine.scan(self._resources)
        planner = ReconciliationPlanner(self._graph)
        plan = planner.build_plan(
            drift_items=items, violations=violations, orphaned=orphaned, dry_run=True
        )
        console.print(planner.render_plan(plan))

    def _cmd_resources(self) -> None:
        from rich.table import Table

        table = Table(title=f"Discovered Resources — {len(self._resources)}")
        table.add_column("Name", style="cyan")
        table.add_column("Type")
        table.add_column("Env")
        table.add_column("IaC", justify="center")
        table.add_column("Cost/mo", justify="right")
        for r in self._resources:
            managed = "✓" if r.iac_managed else "✗"
            table.add_row(
                r.name, r.resource_type, r.environment, managed, f"${r.cost_per_month:.2f}"
            )
        console.print(table)

    def _nl_query(self, query: str) -> None:
        """Handle natural language queries."""
        q = query.lower()
        if "ec2" in q or "instance" in q:
            results = self._discovery.get_by_type("aws_instance")
        elif "s3" in q or "bucket" in q:
            results = self._discovery.get_by_type("aws_s3_bucket")
        elif "orphan" in q or "zombie" in q:
            results = self._discovery.get_orphaned(14)
        elif "production" in q or "prod" in q:
            results = self._discovery.get_by_environment("production")
        elif "staging" in q:
            results = self._discovery.get_by_environment("staging")
        elif "unmanaged" in q or "not in iac" in q:
            results = self._discovery.get_unmanaged()
        elif "security" in q or "violation" in q:
            self._cmd_security()
            return
        else:
            console.print(f"[yellow]Query understood: '{query}'[/yellow]")
            console.print(
                "Try: 'show EC2', 'find orphaned', 'production resources', 'security violations'"
            )
            return

        if not results:
            console.print("[yellow]No matching resources found[/yellow]")
        else:
            console.print(f"[bold]Found {len(results)} resource(s):[/bold]")
            for r in results:
                console.print(
                    f"  • {r.name} ({r.resource_type}) env={r.environment} ${r.cost_per_month:.2f}/mo"
                )

    def _save_history(self) -> None:
        try:
            readline.write_history_file(".strata_history")
        except Exception:
            pass
