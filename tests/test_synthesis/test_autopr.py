"""Tests for the Auto-PR Pipeline."""

import pytest

from strata.models import DriftType, IaCFormat
from strata.synthesis.autopr import AutoPRPipeline


class TestAutoPRPipeline:
    def test_dry_run_generates_pr_metadata(self, resources, sample_drift_item):
        pipeline = AutoPRPipeline(dry_run=True)
        resources_by_id = {r.id: r for r in resources}
        # Use a drift item whose resource exists
        sample_drift_item.resource_id = resources[0].id
        sample_drift_item.resource_name = resources[0].name
        sample_drift_item.resource_type = resources[0].resource_type
        results = pipeline.process_drift([sample_drift_item], resources_by_id)
        assert len(results) == 1
        assert results[0].dry_run is True
        assert results[0].success is True
        assert "[dry-run" in results[0].pr_url

    def test_skips_deleted_drift(self, resources):
        from strata.models import DriftItem, DriftType, Provider, RiskLevel

        pipeline = AutoPRPipeline(dry_run=True)
        resources_by_id = {r.id: r for r in resources}
        deleted_item = DriftItem(
            resource_id="ghost-id",
            resource_name="ghost",
            resource_type="aws_instance",
            provider=Provider.MOCK,
            drift_type=DriftType.DELETED,
        )
        results = pipeline.process_drift([deleted_item], resources_by_id)
        assert len(results) == 0

    def test_skips_missing_resource(self, sample_drift_item):
        pipeline = AutoPRPipeline(dry_run=True)
        results = pipeline.process_drift([sample_drift_item], {})
        assert len(results) == 0

    def test_pr_title_new_resource(self, resources, sample_drift_item):
        pipeline = AutoPRPipeline(dry_run=True)
        sample_drift_item.resource_id = resources[0].id
        sample_drift_item.resource_name = resources[0].name
        sample_drift_item.resource_type = resources[0].resource_type
        sample_drift_item.drift_type = DriftType.NEW
        title = pipeline._make_pr_title(sample_drift_item)
        assert "Add" in title or "Strata" in title

    def test_pr_title_modified_resource(self, sample_drift_item):
        from strata.models import DriftType

        pipeline = AutoPRPipeline(dry_run=True)
        sample_drift_item.drift_type = DriftType.MODIFIED
        title = pipeline._make_pr_title(sample_drift_item)
        assert "Sync" in title

    def test_branch_name_format(self, sample_drift_item):
        pipeline = AutoPRPipeline(dry_run=True)
        branch = pipeline._make_branch_name(sample_drift_item)
        assert branch.startswith("strata/sync/")

    def test_generate_report_empty(self):
        pipeline = AutoPRPipeline(dry_run=True)
        report = pipeline.generate_report([])
        assert "No PRs" in report

    def test_generate_report_with_results(self, resources, sample_drift_item):
        pipeline = AutoPRPipeline(dry_run=True)
        resources_by_id = {r.id: r for r in resources}
        sample_drift_item.resource_id = resources[0].id
        sample_drift_item.resource_name = resources[0].name
        sample_drift_item.resource_type = resources[0].resource_type
        results = pipeline.process_drift([sample_drift_item], resources_by_id)
        report = pipeline.generate_report(results)
        assert "DRY RUN" in report or "Strata" in report

    def test_iac_code_in_result(self, resources, sample_drift_item):
        pipeline = AutoPRPipeline(dry_run=True, fmt=IaCFormat.TERRAFORM)
        resources_by_id = {r.id: r for r in resources}
        sample_drift_item.resource_id = resources[0].id
        sample_drift_item.resource_name = resources[0].name
        sample_drift_item.resource_type = resources[0].resource_type
        results = pipeline.process_drift([sample_drift_item], resources_by_id)
        assert len(results) == 1
        assert len(results[0].iac_code) > 0
