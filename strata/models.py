"""Core data models for Rooth Strata."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class Provider(str, Enum):
    AWS = "aws"
    GCP = "gcp"
    AZURE = "azure"
    MOCK = "mock"


class ResourceStatus(str, Enum):
    ACTIVE = "active"
    STOPPED = "stopped"
    TERMINATED = "terminated"
    UNKNOWN = "unknown"


class DriftType(str, Enum):
    NEW = "new"  # exists in cloud, not in IaC
    MODIFIED = "modified"  # exists in both, config differs
    DELETED = "deleted"  # exists in IaC, not in cloud
    COMPLIANT = "compliant"  # matches IaC exactly


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IaCFormat(str, Enum):
    TERRAFORM = "terraform"
    PULUMI_PYTHON = "pulumi_python"
    PULUMI_TYPESCRIPT = "pulumi_typescript"
    CLOUDFORMATION = "cloudformation"


class ReconciliationAction(str, Enum):
    UPDATE = "update"
    REVERT = "revert"
    PRUNE = "prune"
    CREATE_PR = "create_pr"
    ALERT = "alert"
    SKIP = "skip"


@dataclass
class Tag:
    key: str
    value: str


@dataclass
class Resource:
    """Represents a single cloud resource."""

    id: str
    name: str
    resource_type: str  # e.g. "aws_instance", "aws_s3_bucket"
    provider: Provider
    region: str
    account_id: str
    status: ResourceStatus = ResourceStatus.ACTIVE
    config: dict[str, Any] = field(default_factory=dict)
    tags: list[Tag] = field(default_factory=list)
    created_at: Optional[datetime] = None
    last_modified: Optional[datetime] = None
    last_traffic: Optional[datetime] = None
    cost_per_month: float = 0.0
    environment: str = "unknown"
    owner: str = "unknown"
    iac_managed: bool = False
    arn: str = ""

    def __post_init__(self) -> None:
        if not self.arn:
            self.arn = f"arn:{self.provider.value}:{self.resource_type}:{self.region}:{self.account_id}:{self.id}"

    def tag_value(self, key: str) -> Optional[str]:
        for t in self.tags:
            if t.key.lower() == key.lower():
                return t.value
        return None

    def is_orphaned(self, days: int = 14) -> bool:
        if self.last_traffic is None:
            return True
        delta = datetime.utcnow() - self.last_traffic
        return delta.days >= days

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "resource_type": self.resource_type,
            "provider": self.provider.value,
            "region": self.region,
            "account_id": self.account_id,
            "status": self.status.value,
            "config": self.config,
            "tags": [{"key": t.key, "value": t.value} for t in self.tags],
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_modified": self.last_modified.isoformat() if self.last_modified else None,
            "last_traffic": self.last_traffic.isoformat() if self.last_traffic else None,
            "cost_per_month": self.cost_per_month,
            "environment": self.environment,
            "owner": self.owner,
            "iac_managed": self.iac_managed,
            "arn": self.arn,
        }


@dataclass
class Dependency:
    """Directed dependency between two resources."""

    source_id: str
    target_id: str
    dependency_type: str  # e.g. "triggers", "reads", "writes", "routes_to"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class DriftItem:
    """Represents a single drift finding."""

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    resource_id: str = ""
    resource_name: str = ""
    resource_type: str = ""
    provider: Provider = Provider.MOCK
    drift_type: DriftType = DriftType.NEW
    live_config: dict[str, Any] = field(default_factory=dict)
    iac_config: dict[str, Any] = field(default_factory=dict)
    diff_fields: list[str] = field(default_factory=list)
    detected_at: datetime = field(default_factory=datetime.utcnow)
    changed_by: str = "unknown"
    risk_level: RiskLevel = RiskLevel.LOW
    auto_fixable: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "resource_id": self.resource_id,
            "resource_name": self.resource_name,
            "resource_type": self.resource_type,
            "provider": self.provider.value,
            "drift_type": self.drift_type.value,
            "live_config": self.live_config,
            "iac_config": self.iac_config,
            "diff_fields": self.diff_fields,
            "detected_at": self.detected_at.isoformat(),
            "changed_by": self.changed_by,
            "risk_level": self.risk_level.value,
            "auto_fixable": self.auto_fixable,
        }


@dataclass
class BlastRadiusResult:
    """Result of a blast-radius simulation."""

    target_resource_id: str
    action: str
    affected_resources: list[str] = field(default_factory=list)
    affected_count: int = 0
    risk_level: RiskLevel = RiskLevel.LOW
    safe_to_proceed: bool = True
    simulation_notes: list[str] = field(default_factory=list)
    estimated_downtime_seconds: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_resource_id": self.target_resource_id,
            "action": self.action,
            "affected_resources": self.affected_resources,
            "affected_count": self.affected_count,
            "risk_level": self.risk_level.value,
            "safe_to_proceed": self.safe_to_proceed,
            "simulation_notes": self.simulation_notes,
            "estimated_downtime_seconds": self.estimated_downtime_seconds,
        }


@dataclass
class ReconciliationStep:
    """A single step in a reconciliation plan."""

    step_number: int
    action: ReconciliationAction
    resource_id: str
    resource_name: str
    description: str
    risk_level: RiskLevel = RiskLevel.LOW
    requires_approval: bool = False
    estimated_duration_seconds: int = 5
    blast_radius: Optional[BlastRadiusResult] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_number": self.step_number,
            "action": self.action.value,
            "resource_id": self.resource_id,
            "resource_name": self.resource_name,
            "description": self.description,
            "risk_level": self.risk_level.value,
            "requires_approval": self.requires_approval,
            "estimated_duration_seconds": self.estimated_duration_seconds,
        }


@dataclass
class ReconciliationPlan:
    """Full reconciliation plan with risk assessment."""

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = field(default_factory=datetime.utcnow)
    steps: list[ReconciliationStep] = field(default_factory=list)
    total_risk: RiskLevel = RiskLevel.LOW
    requires_approval: bool = False
    estimated_savings_monthly: float = 0.0
    dry_run: bool = True
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat(),
            "steps": [s.to_dict() for s in self.steps],
            "total_risk": self.total_risk.value,
            "requires_approval": self.requires_approval,
            "estimated_savings_monthly": self.estimated_savings_monthly,
            "dry_run": self.dry_run,
            "summary": self.summary,
        }


@dataclass
class AuditEntry:
    """Immutable audit log entry."""

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.utcnow)
    action: str = ""
    resource_id: str = ""
    resource_name: str = ""
    actor: str = "strata-autopilot"
    outcome: str = "success"
    details: dict[str, Any] = field(default_factory=dict)
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "action": self.action,
            "resource_id": self.resource_id,
            "resource_name": self.resource_name,
            "actor": self.actor,
            "outcome": self.outcome,
            "details": self.details,
            "dry_run": self.dry_run,
        }


@dataclass
class SecurityViolation:
    """A detected security policy violation."""

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    resource_id: str = ""
    resource_name: str = ""
    resource_type: str = ""
    rule_id: str = ""
    rule_name: str = ""
    severity: RiskLevel = RiskLevel.HIGH
    description: str = ""
    detected_at: datetime = field(default_factory=datetime.utcnow)
    auto_reverted: bool = False
    revert_details: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "resource_id": self.resource_id,
            "resource_name": self.resource_name,
            "resource_type": self.resource_type,
            "rule_id": self.rule_id,
            "rule_name": self.rule_name,
            "severity": self.severity.value,
            "description": self.description,
            "detected_at": self.detected_at.isoformat(),
            "auto_reverted": self.auto_reverted,
            "revert_details": self.revert_details,
        }


@dataclass
class FinOpsReport:
    """FinOps cost savings report."""

    period: str = "monthly"
    generated_at: datetime = field(default_factory=datetime.utcnow)
    orphaned_resources: list[Resource] = field(default_factory=list)
    pruned_resources: list[Resource] = field(default_factory=list)
    total_monthly_savings: float = 0.0
    total_resources_scanned: int = 0
    zombie_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "period": self.period,
            "generated_at": self.generated_at.isoformat(),
            "orphaned_resources": [r.to_dict() for r in self.orphaned_resources],
            "pruned_resources": [r.to_dict() for r in self.pruned_resources],
            "total_monthly_savings": self.total_monthly_savings,
            "total_resources_scanned": self.total_resources_scanned,
            "zombie_count": self.zombie_count,
        }
