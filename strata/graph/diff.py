"""Graph Diff Engine — compare live cloud state against IaC-defined state."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

from strata.models import DriftItem, DriftType, Resource, RiskLevel

logger = logging.getLogger(__name__)

# Fields that, if changed, indicate a high-risk drift
HIGH_RISK_FIELDS = {
    "instance_class",
    "instance_type",
    "engine_version",
    "multi_az",
    "publicly_accessible",
    "ingress",
    "egress",
    "cidr_blocks",
    "encryption",
    "public_access_block",
}

# Fields to ignore in drift comparison (metadata, not config)
IGNORE_FIELDS = {"last_modified", "created_at", "snapshot_at", "arn"}


class IaCStateReader:
    """Reads IaC state from a local Terraform state file or directory."""

    def __init__(self, iac_path: str = ".") -> None:
        self.iac_path = Path(iac_path)

    def read_terraform_state(self) -> dict[str, dict[str, Any]]:
        """Parse terraform.tfstate and return {resource_id: config}."""
        state_file = self.iac_path / "terraform.tfstate"
        if not state_file.exists():
            logger.debug("No terraform.tfstate found at %s", state_file)
            return {}
        try:
            with open(state_file) as f:
                state = json.load(f)
            resources: dict[str, dict[str, Any]] = {}
            for res in state.get("resources", []):
                for instance in res.get("instances", []):
                    attrs = instance.get("attributes", {})
                    rid = attrs.get("id", "")
                    if rid:
                        resources[rid] = {
                            "resource_type": f"{res.get('provider', 'aws')}_{res.get('type', '')}",
                            "name": res.get("name", ""),
                            **attrs,
                        }
            return resources
        except Exception as exc:
            logger.warning("Failed to parse terraform.tfstate: %s", exc)
            return {}

    def read_mock_iac_state(self, resources: list[Resource]) -> dict[str, dict[str, Any]]:
        """Build a mock IaC state from a subset of resources (those marked iac_managed=True)."""
        return {
            r.id: {"resource_type": r.resource_type, "name": r.name, **r.config}
            for r in resources
            if r.iac_managed
        }


class GraphDiffEngine:
    """Compares live cloud state against IaC state to detect drift."""

    def __init__(self, iac_reader: Optional[IaCStateReader] = None) -> None:
        self.iac_reader = iac_reader or IaCStateReader()

    def detect_drift(
        self,
        live_resources: list[Resource],
        iac_state: Optional[dict[str, dict[str, Any]]] = None,
    ) -> list[DriftItem]:
        """
        Compare live resources against IaC state.
        If iac_state is None, uses mock IaC state (iac_managed=True resources).
        """
        if iac_state is None:
            iac_state = self.iac_reader.read_mock_iac_state(live_resources)

        drift_items: list[DriftItem] = []
        live_ids = {r.id for r in live_resources}
        iac_ids = set(iac_state.keys())

        # NEW: in live cloud but not in IaC
        for resource in live_resources:
            if resource.id not in iac_ids:
                item = DriftItem(
                    resource_id=resource.id,
                    resource_name=resource.name,
                    resource_type=resource.resource_type,
                    provider=resource.provider,
                    drift_type=DriftType.NEW,
                    live_config=resource.config,
                    iac_config={},
                    diff_fields=list(resource.config.keys()),
                    changed_by=resource.owner,
                    risk_level=self._assess_risk(
                        resource.resource_type, list(resource.config.keys())
                    ),
                    auto_fixable=True,
                )
                drift_items.append(item)

        # DELETED: in IaC but not in live cloud
        for iac_id in iac_ids:
            if iac_id not in live_ids:
                iac_cfg = iac_state[iac_id]
                item = DriftItem(
                    resource_id=iac_id,
                    resource_name=iac_cfg.get("name", iac_id),
                    resource_type=iac_cfg.get("resource_type", "unknown"),
                    provider=live_resources[0].provider if live_resources else None,  # type: ignore[arg-type]
                    drift_type=DriftType.DELETED,
                    live_config={},
                    iac_config=iac_cfg,
                    diff_fields=[],
                    risk_level=RiskLevel.MEDIUM,
                    auto_fixable=False,
                )
                drift_items.append(item)

        # MODIFIED: in both, but config differs
        for resource in live_resources:
            if resource.id in iac_ids:
                iac_cfg = iac_state[resource.id]
                diff_fields = self._diff_configs(resource.config, iac_cfg)
                if diff_fields:
                    item = DriftItem(
                        resource_id=resource.id,
                        resource_name=resource.name,
                        resource_type=resource.resource_type,
                        provider=resource.provider,
                        drift_type=DriftType.MODIFIED,
                        live_config=resource.config,
                        iac_config=iac_cfg,
                        diff_fields=diff_fields,
                        changed_by=resource.owner,
                        risk_level=self._assess_risk(resource.resource_type, diff_fields),
                        auto_fixable=True,
                    )
                    drift_items.append(item)

        logger.info("Drift detection complete: %d drift items found", len(drift_items))
        return drift_items

    def _diff_configs(self, live: dict[str, Any], iac: dict[str, Any]) -> list[str]:
        """Return list of field names that differ between live and IaC configs."""
        diff: list[str] = []
        all_keys = set(live.keys()) | set(iac.keys())
        for key in all_keys:
            if key in IGNORE_FIELDS:
                continue
            if live.get(key) != iac.get(key):
                diff.append(key)
        return diff

    def _assess_risk(self, resource_type: str, diff_fields: list[str]) -> RiskLevel:
        """Assess risk level based on resource type and changed fields."""
        if resource_type in {"aws_db_instance", "aws_dynamodb_table", "aws_eks_cluster"}:
            return RiskLevel.HIGH
        if any(f in HIGH_RISK_FIELDS for f in diff_fields):
            return RiskLevel.HIGH
        if resource_type in {"aws_security_group", "aws_iam_role", "aws_iam_policy"}:
            return RiskLevel.CRITICAL
        if resource_type in {"aws_instance", "aws_lambda_function"}:
            return RiskLevel.MEDIUM
        return RiskLevel.LOW

    def generate_report(self, drift_items: list[DriftItem]) -> str:
        """Generate a human-readable drift report."""
        if not drift_items:
            return "✅ No drift detected — live cloud matches IaC state.\n"

        lines = [
            f"🔍 Drift Report — {len(drift_items)} item(s) detected",
            "=" * 60,
        ]
        by_type: dict[str, list[DriftItem]] = {}
        for item in drift_items:
            by_type.setdefault(item.drift_type.value, []).append(item)

        for dtype, items in sorted(by_type.items()):
            emoji = {"new": "🆕", "modified": "✏️", "deleted": "🗑️"}.get(dtype, "❓")
            lines.append(f"\n{emoji} {dtype.upper()} ({len(items)})")
            lines.append("-" * 40)
            for item in items:
                lines.append(f"  • {item.resource_name} ({item.resource_type})")
                lines.append(
                    f"    Risk: {item.risk_level.value.upper()} | Auto-fixable: {item.auto_fixable}"
                )
                if item.diff_fields:
                    lines.append(f"    Changed fields: {', '.join(item.diff_fields)}")
                lines.append(f"    Detected: {item.detected_at.strftime('%Y-%m-%d %H:%M UTC')}")

        total_high = sum(
            1 for i in drift_items if i.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
        )
        lines.append(f"\nSummary: {len(drift_items)} drift items, {total_high} high/critical risk")
        return "\n".join(lines)
