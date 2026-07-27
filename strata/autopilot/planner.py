"""Reconciliation Planner — generate step-by-step reconciliation plans with risk scores."""

from __future__ import annotations

import logging
from typing import Optional

from strata.autopilot.blast_radius import BlastRadiusCalculator, _risk_order
from strata.graph.dag import CloudStateGraph
from strata.models import (
    AuditEntry,
    DriftItem,
    DriftType,
    ReconciliationAction,
    ReconciliationPlan,
    ReconciliationStep,
    Resource,
    RiskLevel,
    SecurityViolation,
)

logger = logging.getLogger(__name__)


class ReconciliationPlanner:
    """
    Generates a prioritized, risk-scored reconciliation plan.

    Combines drift items, security violations, and orphaned resources
    into a single ordered plan with blast-radius checks on each step.
    """

    def __init__(self, graph: CloudStateGraph) -> None:
        self.graph = graph
        self._blast_calc = BlastRadiusCalculator(graph)
        self._audit_entries: list[AuditEntry] = []

    def build_plan(
        self,
        drift_items: Optional[list[DriftItem]] = None,
        violations: Optional[list[SecurityViolation]] = None,
        orphaned: Optional[list[Resource]] = None,
        dry_run: bool = True,
    ) -> ReconciliationPlan:
        """
        Build a full reconciliation plan from all available inputs.

        Priority order:
        1. Security violations (auto-revert) — highest priority
        2. Drift items (create PR or update)
        3. Orphaned resources (prune)
        """
        steps: list[ReconciliationStep] = []
        step_num = 1
        total_savings = 0.0

        # 1. Security violations → auto-revert
        for violation in violations or []:
            blast = self._blast_calc.calculate(violation.resource_id, action="revert")
            step = ReconciliationStep(
                step_number=step_num,
                action=ReconciliationAction.REVERT,
                resource_id=violation.resource_id,
                resource_name=violation.resource_name,
                description=f"Auto-revert security violation [{violation.rule_id}]: {violation.description}",
                risk_level=violation.severity,
                requires_approval=False,  # Security reverts never require approval
                estimated_duration_seconds=5,
                blast_radius=blast,
            )
            steps.append(step)
            step_num += 1

        # 2. Drift items → create PR or update
        for item in drift_items or []:
            if item.drift_type == DriftType.DELETED:
                action = ReconciliationAction.SKIP
                desc = f"Resource deleted from cloud — remove from IaC: {item.resource_name}"
                requires_approval = True
            elif item.drift_type == DriftType.NEW:
                action = ReconciliationAction.CREATE_PR
                desc = f"New unmanaged resource — generate IaC and open PR: {item.resource_name}"
                requires_approval = False
            else:
                action = ReconciliationAction.CREATE_PR
                desc = f"Modified resource — sync IaC with live config: {item.resource_name} (fields: {', '.join(item.diff_fields[:3])})"
                requires_approval = item.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)

            blast = self._blast_calc.calculate(item.resource_id, action="update")
            step = ReconciliationStep(
                step_number=step_num,
                action=action,
                resource_id=item.resource_id,
                resource_name=item.resource_name,
                description=desc,
                risk_level=item.risk_level,
                requires_approval=requires_approval,
                estimated_duration_seconds=10,
                blast_radius=blast,
            )
            steps.append(step)
            step_num += 1

        # 3. Orphaned resources → prune
        for resource in orphaned or []:
            blast = self._blast_calc.calculate(resource.id, action="prune")
            requires_approval = blast.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
            step = ReconciliationStep(
                step_number=step_num,
                action=ReconciliationAction.PRUNE,
                resource_id=resource.id,
                resource_name=resource.name,
                description=f"Prune orphaned resource (${resource.cost_per_month:.2f}/mo): {resource.name}",
                risk_level=blast.risk_level,
                requires_approval=requires_approval,
                estimated_duration_seconds=5,
                blast_radius=blast,
            )
            steps.append(step)
            total_savings += resource.cost_per_month
            step_num += 1

        # Calculate overall risk
        if steps:
            max_risk = max((s.risk_level for s in steps), key=_risk_order)
        else:
            max_risk = RiskLevel.LOW

        requires_approval = any(s.requires_approval for s in steps)

        plan = ReconciliationPlan(
            steps=steps,
            total_risk=max_risk,
            requires_approval=requires_approval,
            estimated_savings_monthly=total_savings,
            dry_run=dry_run,
            summary=self._make_summary(steps, total_savings),
        )
        logger.info(
            "Reconciliation plan built: %d steps, risk=%s, savings=$%.2f/mo",
            len(steps),
            max_risk.value,
            total_savings,
        )
        return plan

    def _make_summary(self, steps: list[ReconciliationStep], savings: float) -> str:
        reverts = sum(1 for s in steps if s.action == ReconciliationAction.REVERT)
        prs = sum(1 for s in steps if s.action == ReconciliationAction.CREATE_PR)
        prunes = sum(1 for s in steps if s.action == ReconciliationAction.PRUNE)
        parts = []
        if reverts:
            parts.append(f"{reverts} security revert(s)")
        if prs:
            parts.append(f"{prs} IaC PR(s)")
        if prunes:
            parts.append(f"{prunes} prune(s) saving ${savings:.2f}/mo")
        return ", ".join(parts) if parts else "No actions required"

    def render_plan(self, plan: ReconciliationPlan) -> str:
        """Render a human-readable reconciliation plan."""
        if not plan.steps:
            return "✅ Nothing to reconcile — cloud state matches IaC.\n"

        prefix = "[DRY RUN] " if plan.dry_run else ""
        lines = [
            f"{prefix}Reconciliation Plan — {len(plan.steps)} step(s)",
            f"Overall Risk: {plan.total_risk.value.upper()} | "
            f"Requires Approval: {'Yes' if plan.requires_approval else 'No'} | "
            f"Est. Savings: ${plan.estimated_savings_monthly:.2f}/mo",
            "=" * 70,
        ]
        for step in plan.steps:
            approval = " [APPROVAL REQUIRED]" if step.requires_approval else ""
            emoji = {
                ReconciliationAction.REVERT: "🔒",
                ReconciliationAction.CREATE_PR: "📝",
                ReconciliationAction.PRUNE: "🗑️",
                ReconciliationAction.UPDATE: "✏️",
                ReconciliationAction.ALERT: "🚨",
                ReconciliationAction.SKIP: "⏭️",
            }.get(step.action, "•")
            lines.append(
                f"\nStep {step.step_number}: {emoji} [{step.action.value.upper()}]{approval}"
            )
            lines.append(f"  Resource: {step.resource_name}")
            lines.append(f"  {step.description}")
            lines.append(
                f"  Risk: {step.risk_level.value.upper()} | ~{step.estimated_duration_seconds}s"
            )
            if step.blast_radius and step.blast_radius.affected_count > 0:
                lines.append(
                    f"  Blast Radius: {step.blast_radius.affected_count} downstream resource(s) affected"
                )
        lines.append(f"\nSummary: {plan.summary}")
        return "\n".join(lines)

    def execute_plan(
        self, plan: ReconciliationPlan, resources_by_id: dict[str, Resource]
    ) -> list[AuditEntry]:
        """
        Execute a reconciliation plan (dry-run or real).

        In dry-run mode, logs all actions without making changes.
        In real mode, would call the appropriate engine for each action.
        """
        entries: list[AuditEntry] = []
        for step in plan.steps:
            if step.requires_approval and not plan.dry_run:
                logger.warning("Step %d requires approval — skipping", step.step_number)
                entry = AuditEntry(
                    action=f"{step.action.value}_skipped_approval",
                    resource_id=step.resource_id,
                    resource_name=step.resource_name,
                    outcome="skipped",
                    details={"reason": "requires_approval"},
                    dry_run=plan.dry_run,
                )
            else:
                logger.info(
                    "%sExecuting step %d: %s on %s",
                    "[DRY RUN] " if plan.dry_run else "",
                    step.step_number,
                    step.action.value,
                    step.resource_name,
                )
                entry = AuditEntry(
                    action=step.action.value,
                    resource_id=step.resource_id,
                    resource_name=step.resource_name,
                    outcome="success",
                    details={"description": step.description, "risk": step.risk_level.value},
                    dry_run=plan.dry_run,
                )
            entries.append(entry)
            self._audit_entries.append(entry)
        return entries

    @property
    def audit_entries(self) -> list[AuditEntry]:
        return list(self._audit_entries)
