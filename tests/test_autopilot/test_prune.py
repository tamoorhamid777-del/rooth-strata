"""Tests for the Auto-Prune Engine."""

import pytest

from strata.autopilot.prune import AutoPruneEngine


class TestAutoPruneEngine:
    def test_scan_finds_orphaned(self, discovery, graph):
        engine = AutoPruneEngine(discovery=discovery, graph=graph, orphan_days=14, dry_run=True)
        orphaned = engine.scan()
        assert len(orphaned) >= 2

    def test_prune_dry_run(self, discovery, graph):
        engine = AutoPruneEngine(discovery=discovery, graph=graph, orphan_days=14, dry_run=True)
        results = engine.prune()
        assert len(results) >= 1
        dry_run_results = [r for r in results if r.action_taken == "dry_run"]
        approval_results = [r for r in results if r.action_taken == "requires_approval"]
        assert len(dry_run_results) + len(approval_results) == len(results)

    def test_prune_all_dry_run(self, discovery, graph):
        engine = AutoPruneEngine(discovery=discovery, graph=graph, orphan_days=14, dry_run=True)
        results = engine.prune()
        for r in results:
            assert r.dry_run is True or r.action_taken in ("requires_approval", "skipped")

    def test_prune_specific_resources(self, discovery, graph, sample_resource):
        engine = AutoPruneEngine(discovery=discovery, graph=graph, dry_run=True)
        results = engine.prune([sample_resource])
        assert len(results) == 1

    def test_prune_generates_audit_entries(self, discovery, graph):
        engine = AutoPruneEngine(discovery=discovery, graph=graph, dry_run=True)
        engine.prune()
        assert len(engine.audit_entries) >= 1

    def test_generate_finops_report(self, discovery, graph):
        engine = AutoPruneEngine(discovery=discovery, graph=graph, dry_run=True)
        results = engine.prune()
        report = engine.generate_finops_report(results)
        assert report.total_resources_scanned >= 8
        assert report.zombie_count >= 2

    def test_prune_result_to_dict(self, discovery, graph):
        engine = AutoPruneEngine(discovery=discovery, graph=graph, dry_run=True)
        results = engine.prune()
        for r in results:
            d = r.to_dict()
            assert "resource_id" in d
            assert "action_taken" in d
            assert "cost_per_month" in d

    def test_high_risk_requires_approval(self, discovery, graph, resources):
        engine = AutoPruneEngine(
            discovery=discovery, graph=graph, dry_run=True, require_approval_for_delete=True
        )
        # RDS is critical — should require approval
        rds = next((r for r in resources if r.resource_type == "aws_db_instance"), None)
        if rds:
            results = engine.prune([rds])
            assert results[0].action_taken == "requires_approval"
