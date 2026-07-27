"""Tests for the Reconciliation Planner."""

import pytest

from strata.autopilot.planner import ReconciliationPlanner
from strata.autopilot.revert import AutoRevertEngine
from strata.graph.diff import GraphDiffEngine
from strata.models import ReconciliationAction, RiskLevel


class TestReconciliationPlanner:
    def test_build_plan_empty(self, graph):
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan()
        assert len(plan.steps) == 0
        assert plan.total_risk == RiskLevel.LOW

    def test_build_plan_with_drift(self, graph, resources):
        engine = GraphDiffEngine()
        drift_items = engine.detect_drift(resources, iac_state={})
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan(drift_items=drift_items, dry_run=True)
        assert len(plan.steps) >= 1
        assert plan.dry_run is True

    def test_build_plan_with_violations(self, graph, resources):
        revert_engine = AutoRevertEngine(dry_run=True)
        violations = revert_engine.scan(resources)
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan(violations=violations, dry_run=True)
        revert_steps = [s for s in plan.steps if s.action == ReconciliationAction.REVERT]
        assert len(revert_steps) == len(violations)

    def test_build_plan_with_orphaned(self, graph, discovery):
        orphaned = discovery.get_orphaned(14)
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan(orphaned=orphaned, dry_run=True)
        prune_steps = [s for s in plan.steps if s.action == ReconciliationAction.PRUNE]
        assert len(prune_steps) == len(orphaned)

    def test_security_steps_first(self, graph, resources, discovery):
        engine = GraphDiffEngine()
        drift_items = engine.detect_drift(resources, iac_state={})
        revert_engine = AutoRevertEngine(dry_run=True)
        violations = revert_engine.scan(resources)
        orphaned = discovery.get_orphaned(14)
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan(drift_items=drift_items, violations=violations, orphaned=orphaned)
        if violations and len(plan.steps) > 0:
            assert plan.steps[0].action == ReconciliationAction.REVERT

    def test_render_plan_empty(self, graph):
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan()
        rendered = planner.render_plan(plan)
        assert "Nothing to reconcile" in rendered

    def test_render_plan_with_steps(self, graph, resources):
        engine = GraphDiffEngine()
        drift_items = engine.detect_drift(resources, iac_state={})
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan(drift_items=drift_items, dry_run=True)
        rendered = planner.render_plan(plan)
        assert "DRY RUN" in rendered
        assert "Step 1" in rendered

    def test_execute_plan_dry_run(self, graph, resources):
        engine = GraphDiffEngine()
        drift_items = engine.detect_drift(resources, iac_state={})
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan(drift_items=drift_items, dry_run=True)
        resources_by_id = {r.id: r for r in resources}
        entries = planner.execute_plan(plan, resources_by_id)
        assert len(entries) == len(plan.steps)

    def test_plan_to_dict(self, graph, resources):
        engine = GraphDiffEngine()
        drift_items = engine.detect_drift(resources, iac_state={})
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan(drift_items=drift_items, dry_run=True)
        d = plan.to_dict()
        assert "id" in d
        assert "steps" in d
        assert "total_risk" in d
        assert "dry_run" in d

    def test_savings_calculated(self, graph, discovery):
        orphaned = discovery.get_orphaned(14)
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan(orphaned=orphaned, dry_run=True)
        expected_savings = sum(r.cost_per_month for r in orphaned)
        assert abs(plan.estimated_savings_monthly - expected_savings) < 0.01

    def test_audit_entries_after_execute(self, graph, resources):
        engine = GraphDiffEngine()
        drift_items = engine.detect_drift(resources, iac_state={})
        planner = ReconciliationPlanner(graph)
        plan = planner.build_plan(drift_items=drift_items, dry_run=True)
        resources_by_id = {r.id: r for r in resources}
        planner.execute_plan(plan, resources_by_id)
        assert len(planner.audit_entries) >= 1
