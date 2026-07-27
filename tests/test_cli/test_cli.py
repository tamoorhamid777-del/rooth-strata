"""Tests for the CLI commands."""

import json

import pytest
from click.testing import CliRunner

from strata.interfaces.cli import main


@pytest.fixture
def runner():
    return CliRunner()


class TestCLIRoot:
    def test_version(self, runner):
        result = runner.invoke(main, ["--version"])
        assert result.exit_code == 0
        assert "0.1.0" in result.output

    def test_help(self, runner):
        result = runner.invoke(main, ["--help"])
        assert result.exit_code == 0
        assert "Rooth Strata" in result.output

    def test_version_command(self, runner):
        result = runner.invoke(main, ["version"])
        assert result.exit_code == 0
        assert "0.1.0" in result.output


class TestConnectCommands:
    def test_connect_aws(self, runner):
        result = runner.invoke(main, ["connect", "aws", "--profile", "default"])
        assert result.exit_code == 0
        assert "AWS" in result.output

    def test_connect_aws_json(self, runner):
        result = runner.invoke(main, ["connect", "aws", "--profile", "default", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert data["provider"] == "aws"

    def test_connect_gcp(self, runner):
        result = runner.invoke(main, ["connect", "gcp", "--project", "my-project"])
        assert result.exit_code == 0
        assert "GCP" in result.output

    def test_connect_azure(self, runner):
        result = runner.invoke(main, ["connect", "azure", "--subscription", "sub-123"])
        assert result.exit_code == 0
        assert "Azure" in result.output


class TestGraphCommands:
    def test_graph_build(self, runner):
        result = runner.invoke(main, ["graph", "build"])
        assert result.exit_code == 0
        assert "Graph built" in result.output

    def test_graph_build_json(self, runner):
        result = runner.invoke(main, ["graph", "build", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "nodes" in data
        assert data["nodes"] >= 8

    def test_graph_show_ascii(self, runner):
        result = runner.invoke(main, ["graph", "show", "--format", "ascii"])
        assert result.exit_code == 0
        assert "Cloud-Native State Graph" in result.output

    def test_graph_show_json(self, runner):
        result = runner.invoke(main, ["graph", "show", "--format", "json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "nodes" in data

    def test_graph_show_dot(self, runner):
        result = runner.invoke(main, ["graph", "show", "--format", "dot"])
        assert result.exit_code == 0
        assert "digraph" in result.output

    def test_graph_show_mermaid(self, runner):
        result = runner.invoke(main, ["graph", "show", "--format", "mermaid"])
        assert result.exit_code == 0
        assert "graph LR" in result.output

    def test_graph_export_json(self, runner, tmp_path):
        out = str(tmp_path / "graph.json")
        result = runner.invoke(main, ["graph", "export", "--format", "json", "--output", out])
        assert result.exit_code == 0
        import os

        assert os.path.exists(out)


class TestDriftCommands:
    def test_drift_detect(self, runner):
        result = runner.invoke(main, ["drift", "detect"])
        assert result.exit_code == 0

    def test_drift_detect_json(self, runner):
        result = runner.invoke(main, ["drift", "detect", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert isinstance(data, list)

    def test_drift_report(self, runner):
        result = runner.invoke(main, ["drift", "report"])
        assert result.exit_code == 0

    def test_drift_sync_dry_run(self, runner):
        result = runner.invoke(main, ["drift", "sync", "--dry-run"])
        assert result.exit_code == 0

    def test_drift_sync_json(self, runner):
        result = runner.invoke(main, ["drift", "sync", "--dry-run", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert isinstance(data, list)


class TestFinOpsCommands:
    def test_finops_scan(self, runner):
        result = runner.invoke(main, ["finops", "scan"])
        assert result.exit_code == 0

    def test_finops_scan_json(self, runner):
        result = runner.invoke(main, ["finops", "scan", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert isinstance(data, list)

    def test_finops_prune_dry_run(self, runner):
        result = runner.invoke(main, ["finops", "prune", "--dry-run"])
        assert result.exit_code == 0

    def test_finops_prune_json(self, runner):
        result = runner.invoke(main, ["finops", "prune", "--dry-run", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert isinstance(data, list)

    def test_finops_report(self, runner):
        result = runner.invoke(main, ["finops", "report"])
        assert result.exit_code == 0
        assert "FinOps" in result.output

    def test_finops_report_json(self, runner):
        result = runner.invoke(main, ["finops", "report", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "zombie_count" in data


class TestSecurityCommands:
    def test_security_scan(self, runner):
        result = runner.invoke(main, ["security", "scan"])
        assert result.exit_code == 0

    def test_security_scan_json(self, runner):
        result = runner.invoke(main, ["security", "scan", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert isinstance(data, list)
        assert len(data) >= 1

    def test_security_auto_contain(self, runner):
        result = runner.invoke(main, ["security", "auto-contain", "--enable", "--dry-run"])
        assert result.exit_code == 0

    def test_security_audit(self, runner):
        result = runner.invoke(main, ["security", "audit"])
        assert result.exit_code == 0


class TestReconcileCommands:
    def test_reconcile_plan(self, runner):
        result = runner.invoke(main, ["reconcile", "plan"])
        assert result.exit_code == 0

    def test_reconcile_plan_json(self, runner):
        result = runner.invoke(main, ["reconcile", "plan", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "steps" in data
        assert "total_risk" in data

    def test_reconcile_apply_dry_run(self, runner):
        result = runner.invoke(main, ["reconcile", "apply", "--dry-run"])
        assert result.exit_code == 0

    def test_reconcile_apply_json(self, runner):
        result = runner.invoke(main, ["reconcile", "apply", "--dry-run", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert isinstance(data, list)


class TestConfigCommands:
    def test_config_show(self, runner):
        result = runner.invoke(main, ["config", "show"])
        assert result.exit_code == 0

    def test_config_show_json(self, runner):
        result = runner.invoke(main, ["config", "show", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "log_level" in data
        assert "no_telemetry" in data

    def test_config_init(self, runner, tmp_path, monkeypatch):
        import strata.config as cfg_module

        monkeypatch.setattr(cfg_module, "DEFAULT_CONFIG_PATH", tmp_path / "config.yaml")
        result = runner.invoke(main, ["config", "init"])
        assert result.exit_code == 0
