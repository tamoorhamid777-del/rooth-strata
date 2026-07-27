"""Tests for the Auto-Revert Engine."""

import pytest

from strata.autopilot.revert import AutoRevertEngine, _has_open_all_ports, _has_open_port
from strata.models import RiskLevel


class TestAutoRevertEngine:
    def test_scan_finds_violations(self, resources):
        engine = AutoRevertEngine(dry_run=True)
        violations = engine.scan(resources)
        assert len(violations) >= 1  # Security group with 0.0.0.0/0 on port 5432

    def test_scan_detects_port_5432(self, resources):
        engine = AutoRevertEngine(dry_run=True)
        violations = engine.scan(resources)
        port_violations = [
            v for v in violations if "5432" in v.description or "database" in v.description.lower()
        ]
        assert len(port_violations) >= 1

    def test_scan_returns_security_violations(self, resources):
        engine = AutoRevertEngine(dry_run=True)
        violations = engine.scan(resources)
        for v in violations:
            assert v.rule_id.startswith("CIS-")
            assert v.severity in (
                RiskLevel.CRITICAL,
                RiskLevel.HIGH,
                RiskLevel.MEDIUM,
                RiskLevel.LOW,
            )

    def test_revert_dry_run(self, resources):
        engine = AutoRevertEngine(dry_run=True, auto_revert=True)
        violations = engine.scan(resources)
        resources_by_id = {r.id: r for r in resources}
        results = engine.revert(violations, resources_by_id)
        assert len(results) == len(violations)
        for r in results:
            assert r.dry_run is True
            assert r.reverted is True

    def test_revert_disabled(self, resources):
        engine = AutoRevertEngine(dry_run=True, auto_revert=False)
        violations = engine.scan(resources)
        resources_by_id = {r.id: r for r in resources}
        results = engine.revert(violations, resources_by_id)
        for r in results:
            assert r.reverted is False

    def test_violations_marked_auto_reverted(self, resources):
        engine = AutoRevertEngine(dry_run=True, auto_revert=True)
        violations = engine.scan(resources)
        resources_by_id = {r.id: r for r in resources}
        engine.revert(violations, resources_by_id)
        for v in violations:
            assert v.auto_reverted is True

    def test_generate_security_report_no_violations(self):
        engine = AutoRevertEngine(dry_run=True)
        report = engine.generate_security_report([])
        assert "No security violations" in report

    def test_generate_security_report_with_violations(self, resources):
        engine = AutoRevertEngine(dry_run=True)
        violations = engine.scan(resources)
        report = engine.generate_security_report(violations)
        assert "Security Scan Report" in report
        assert "CIS-" in report

    def test_audit_entries_created(self, resources):
        engine = AutoRevertEngine(dry_run=True, auto_revert=True)
        violations = engine.scan(resources)
        resources_by_id = {r.id: r for r in resources}
        engine.revert(violations, resources_by_id)
        assert len(engine.audit_entries) >= 1

    def test_violations_property(self, resources):
        engine = AutoRevertEngine(dry_run=True)
        engine.scan(resources)
        assert len(engine.violations) >= 1


class TestHelperFunctions:
    def test_has_open_port_true(self):
        config = {
            "ingress": [
                {
                    "from_port": 5432,
                    "to_port": 5432,
                    "protocol": "tcp",
                    "cidr_blocks": ["0.0.0.0/0"],
                }
            ]
        }
        assert _has_open_port(config, 5432) is True

    def test_has_open_port_false(self):
        config = {
            "ingress": [
                {
                    "from_port": 5432,
                    "to_port": 5432,
                    "protocol": "tcp",
                    "cidr_blocks": ["10.0.0.0/8"],
                }
            ]
        }
        assert _has_open_port(config, 5432) is False

    def test_has_open_port_range(self):
        config = {
            "ingress": [
                {"from_port": 0, "to_port": 65535, "protocol": "tcp", "cidr_blocks": ["0.0.0.0/0"]}
            ]
        }
        assert _has_open_port(config, 22) is True
        assert _has_open_port(config, 3389) is True

    def test_has_open_port_empty(self):
        assert _has_open_port({}, 22) is False

    def test_has_open_all_ports_true(self):
        config = {
            "ingress": [
                {"from_port": 0, "to_port": 0, "protocol": "-1", "cidr_blocks": ["0.0.0.0/0"]}
            ]
        }
        assert _has_open_all_ports(config) is True

    def test_has_open_all_ports_false(self):
        config = {
            "ingress": [
                {"from_port": 80, "to_port": 80, "protocol": "tcp", "cidr_blocks": ["0.0.0.0/0"]}
            ]
        }
        assert _has_open_all_ports(config) is False
