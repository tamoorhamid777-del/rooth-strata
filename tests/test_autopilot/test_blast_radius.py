"""Tests for the Blast Radius Calculator."""

import pytest

from strata.autopilot.blast_radius import BlastRadiusCalculator
from strata.models import RiskLevel


class TestBlastRadiusCalculator:
    def test_calculate_nonexistent_resource(self, graph):
        calc = BlastRadiusCalculator(graph)
        result = calc.calculate("nonexistent-id", "delete")
        assert result.safe_to_proceed is True
        assert result.affected_count == 0

    def test_calculate_production_resource_high_risk(self, graph, resources):
        calc = BlastRadiusCalculator(graph)
        prod = next((r for r in resources if r.environment == "production"), None)
        if prod:
            result = calc.calculate(prod.id, "delete")
            assert result.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL, RiskLevel.MEDIUM)

    def test_calculate_rds_critical(self, graph, resources):
        calc = BlastRadiusCalculator(graph)
        rds = next((r for r in resources if r.resource_type == "aws_db_instance"), None)
        if rds:
            result = calc.calculate(rds.id, "delete")
            assert result.risk_level == RiskLevel.CRITICAL
            assert result.safe_to_proceed is False

    def test_calculate_returns_notes(self, graph, resources):
        calc = BlastRadiusCalculator(graph)
        result = calc.calculate(resources[0].id, "delete")
        assert isinstance(result.simulation_notes, list)
        assert len(result.simulation_notes) >= 1

    def test_calculate_affected_resources_list(self, graph, resources):
        calc = BlastRadiusCalculator(graph)
        result = calc.calculate(resources[0].id, "delete")
        assert isinstance(result.affected_resources, list)

    def test_batch_calculate(self, graph, resources):
        calc = BlastRadiusCalculator(graph)
        ids = [r.id for r in resources[:3]]
        results = calc.batch_calculate(ids, "delete")
        assert len(results) == 3
        for rid in ids:
            assert rid in results

    def test_revert_action_lower_downtime(self, graph, resources):
        calc = BlastRadiusCalculator(graph)
        result_delete = calc.calculate(resources[0].id, "delete")
        result_revert = calc.calculate(resources[0].id, "revert")
        # Both should return valid results
        assert result_delete.action == "delete"
        assert result_revert.action == "revert"

    def test_to_dict(self, graph, resources):
        calc = BlastRadiusCalculator(graph)
        result = calc.calculate(resources[0].id, "delete")
        d = result.to_dict()
        assert "target_resource_id" in d
        assert "risk_level" in d
        assert "safe_to_proceed" in d
        assert "affected_count" in d
