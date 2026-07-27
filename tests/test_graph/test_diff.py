"""Tests for the Graph Diff Engine."""

import pytest

from strata.graph.diff import GraphDiffEngine, IaCStateReader
from strata.models import DriftType, RiskLevel


class TestGraphDiffEngine:
    def test_detect_drift_new_resources(self, resources):
        engine = GraphDiffEngine()
        # Pass empty IaC state → all resources are "new"
        items = engine.detect_drift(resources, iac_state={})
        assert len(items) == len(resources)
        assert all(i.drift_type == DriftType.NEW for i in items)

    def test_detect_drift_no_drift(self, resources):
        engine = GraphDiffEngine()
        reader = IaCStateReader()
        iac_state = reader.read_mock_iac_state(resources)
        items = engine.detect_drift(resources, iac_state=iac_state)
        # Only unmanaged resources should show as NEW
        unmanaged = [r for r in resources if not r.iac_managed]
        new_items = [i for i in items if i.drift_type == DriftType.NEW]
        assert len(new_items) == len(unmanaged)

    def test_detect_drift_modified(self, resources):
        engine = GraphDiffEngine()
        reader = IaCStateReader()
        iac_state = reader.read_mock_iac_state(resources)
        # Modify one resource's IaC state
        first_managed = next(r for r in resources if r.iac_managed)
        iac_state[first_managed.id]["instance_type"] = "t3.large"  # Different from live
        items = engine.detect_drift(resources, iac_state=iac_state)
        modified = [i for i in items if i.drift_type == DriftType.MODIFIED]
        assert len(modified) >= 1

    def test_detect_drift_deleted(self, resources):
        engine = GraphDiffEngine()
        reader = IaCStateReader()
        iac_state = reader.read_mock_iac_state(resources)
        # Add a resource to IaC that doesn't exist in live
        iac_state["ghost-resource-999"] = {"resource_type": "aws_instance", "name": "ghost"}
        items = engine.detect_drift(resources, iac_state=iac_state)
        deleted = [i for i in items if i.drift_type == DriftType.DELETED]
        assert len(deleted) >= 1

    def test_risk_assessment_security_group(self, resources):
        engine = GraphDiffEngine()
        risk = engine._assess_risk("aws_security_group", ["ingress"])
        # SG with ingress change is HIGH (CRITICAL is reserved for IAM/policy types)
        assert risk in (RiskLevel.HIGH, RiskLevel.CRITICAL)

    def test_risk_assessment_rds(self, resources):
        engine = GraphDiffEngine()
        risk = engine._assess_risk("aws_db_instance", ["instance_class"])
        assert risk == RiskLevel.HIGH

    def test_risk_assessment_low(self):
        engine = GraphDiffEngine()
        risk = engine._assess_risk("aws_eip", ["tags"])
        assert risk == RiskLevel.LOW

    def test_diff_configs_identical(self):
        engine = GraphDiffEngine()
        diff = engine._diff_configs({"a": 1, "b": 2}, {"a": 1, "b": 2})
        assert diff == []

    def test_diff_configs_different(self):
        engine = GraphDiffEngine()
        diff = engine._diff_configs({"a": 1, "b": 2}, {"a": 1, "b": 3})
        assert "b" in diff

    def test_diff_configs_missing_key(self):
        engine = GraphDiffEngine()
        diff = engine._diff_configs({"a": 1, "b": 2}, {"a": 1})
        assert "b" in diff

    def test_generate_report_no_drift(self):
        engine = GraphDiffEngine()
        report = engine.generate_report([])
        assert "No drift detected" in report

    def test_generate_report_with_drift(self, resources):
        engine = GraphDiffEngine()
        items = engine.detect_drift(resources, iac_state={})
        report = engine.generate_report(items)
        assert "Drift Report" in report
        assert "NEW" in report

    def test_default_iac_state_uses_managed(self, resources):
        engine = GraphDiffEngine()
        items = engine.detect_drift(resources)
        # Should only flag unmanaged resources as NEW
        new_items = [i for i in items if i.drift_type == DriftType.NEW]
        unmanaged_count = sum(1 for r in resources if not r.iac_managed)
        assert len(new_items) == unmanaged_count


class TestIaCStateReader:
    def test_read_mock_iac_state(self, resources):
        reader = IaCStateReader()
        state = reader.read_mock_iac_state(resources)
        managed = [r for r in resources if r.iac_managed]
        assert len(state) == len(managed)

    def test_read_terraform_state_missing(self, tmp_path):
        reader = IaCStateReader(str(tmp_path))
        state = reader.read_terraform_state()
        assert state == {}

    def test_read_terraform_state_valid(self, tmp_path):
        import json

        state_data = {
            "resources": [
                {
                    "provider": "aws",
                    "type": "instance",
                    "name": "web",
                    "instances": [{"attributes": {"id": "i-abc123", "instance_type": "t3.micro"}}],
                }
            ]
        }
        (tmp_path / "terraform.tfstate").write_text(json.dumps(state_data))
        reader = IaCStateReader(str(tmp_path))
        state = reader.read_terraform_state()
        assert "i-abc123" in state
