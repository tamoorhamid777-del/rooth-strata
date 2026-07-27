"""Auto-PR Pipeline — open GitHub PRs for drifted resources."""

from __future__ import annotations

import logging
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from strata.exceptions import AutoPRError
from strata.models import DriftItem, DriftType, IaCFormat, Resource
from strata.synthesis.codegen import ReverseIaCGenerator

logger = logging.getLogger(__name__)


@dataclass
class PRResult:
    """Result of an auto-PR creation attempt."""

    drift_item_id: str
    resource_name: str
    pr_title: str
    pr_url: str = ""
    branch_name: str = ""
    iac_code: str = ""
    success: bool = False
    error: str = ""
    dry_run: bool = True
    created_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "drift_item_id": self.drift_item_id,
            "resource_name": self.resource_name,
            "pr_title": self.pr_title,
            "pr_url": self.pr_url,
            "branch_name": self.branch_name,
            "success": self.success,
            "error": self.error,
            "dry_run": self.dry_run,
            "created_at": self.created_at.isoformat(),
        }


class AutoPRPipeline:
    """
    Automatically opens GitHub PRs for drifted resources.

    In dry-run mode (default), generates the IaC code and PR metadata
    without actually creating a branch or PR.
    """

    def __init__(
        self,
        repo_path: str = ".",
        iac_subdir: str = "infrastructure",
        github_token: str = "",
        github_repo: str = "",
        branch_prefix: str = "strata/sync",
        fmt: IaCFormat = IaCFormat.TERRAFORM,
        dry_run: bool = True,
    ) -> None:
        self.repo_path = Path(repo_path)
        self.iac_subdir = iac_subdir
        self.github_token = github_token or os.environ.get("GITHUB_TOKEN", "")
        self.github_repo = github_repo
        self.branch_prefix = branch_prefix
        self.fmt = fmt
        self.dry_run = dry_run
        self._codegen = ReverseIaCGenerator()

    def process_drift(
        self,
        drift_items: list[DriftItem],
        resources_by_id: dict[str, Resource],
    ) -> list[PRResult]:
        """Process a list of drift items and create PRs (or simulate in dry-run)."""
        results: list[PRResult] = []
        for item in drift_items:
            if item.drift_type == DriftType.DELETED:
                # Deleted resources don't need new IaC code
                continue
            resource = resources_by_id.get(item.resource_id)
            if resource is None:
                logger.warning("Resource %s not found for drift item %s", item.resource_id, item.id)
                continue
            result = self._process_single(item, resource)
            results.append(result)
        return results

    def _process_single(self, drift_item: DriftItem, resource: Resource) -> PRResult:
        """Process a single drift item."""
        branch_name = self._make_branch_name(drift_item)
        pr_title = self._make_pr_title(drift_item)

        try:
            iac_code = self._codegen.generate_from_drift(drift_item, resource, self.fmt)
        except Exception as exc:
            return PRResult(
                drift_item_id=drift_item.id,
                resource_name=drift_item.resource_name,
                pr_title=pr_title,
                branch_name=branch_name,
                success=False,
                error=str(exc),
                dry_run=self.dry_run,
            )

        if self.dry_run:
            logger.info("[DRY RUN] Would create PR: %s", pr_title)
            return PRResult(
                drift_item_id=drift_item.id,
                resource_name=drift_item.resource_name,
                pr_title=pr_title,
                pr_url="[dry-run — no PR created]",
                branch_name=branch_name,
                iac_code=iac_code,
                success=True,
                dry_run=True,
            )

        # Real PR creation via GitPython + GitHub API
        return self._create_real_pr(drift_item, resource, branch_name, pr_title, iac_code)

    def _create_real_pr(
        self,
        drift_item: DriftItem,
        resource: Resource,
        branch_name: str,
        pr_title: str,
        iac_code: str,
    ) -> PRResult:
        """Create a real Git branch and GitHub PR."""
        try:
            import git  # type: ignore

            repo = git.Repo(self.repo_path)
            # Create branch from main/master
            base = repo.active_branch.name
            new_branch = repo.create_head(branch_name)
            new_branch.checkout()

            # Write IaC file
            iac_dir = self.repo_path / self.iac_subdir
            iac_dir.mkdir(parents=True, exist_ok=True)
            ext = ".tf" if self.fmt == IaCFormat.TERRAFORM else ".py"
            iac_file = iac_dir / f"{resource.name.replace('-', '_')}{ext}"
            iac_file.write_text(iac_code)

            # Commit and push
            repo.index.add([str(iac_file)])
            repo.index.commit(f"feat(strata): {pr_title}")
            origin = repo.remote("origin")
            origin.push(branch_name)

            # Create PR via GitHub API
            pr_url = self._create_github_pr(branch_name, base, pr_title, drift_item)

            # Return to original branch
            repo.heads[base].checkout()

            return PRResult(
                drift_item_id=drift_item.id,
                resource_name=drift_item.resource_name,
                pr_title=pr_title,
                pr_url=pr_url,
                branch_name=branch_name,
                iac_code=iac_code,
                success=True,
                dry_run=False,
            )
        except ImportError:
            return PRResult(
                drift_item_id=drift_item.id,
                resource_name=drift_item.resource_name,
                pr_title=pr_title,
                branch_name=branch_name,
                iac_code=iac_code,
                success=False,
                error="gitpython not installed. Run: pip install gitpython",
                dry_run=False,
            )
        except Exception as exc:
            raise AutoPRError(f"Failed to create PR for {drift_item.resource_name}: {exc}") from exc

    def _create_github_pr(self, head: str, base: str, title: str, drift_item: DriftItem) -> str:
        """Create a GitHub PR via the REST API."""
        try:
            import httpx  # type: ignore

            body = self._make_pr_body(drift_item)
            resp = httpx.post(
                f"https://api.github.com/repos/{self.github_repo}/pulls",
                headers={
                    "Authorization": f"token {self.github_token}",
                    "Accept": "application/vnd.github.v3+json",
                },
                json={"title": title, "head": head, "base": base, "body": body},
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json().get("html_url", "")
        except Exception as exc:
            logger.warning("GitHub PR creation failed: %s", exc)
            return f"[PR creation failed: {exc}]"

    def _make_branch_name(self, drift_item: DriftItem) -> str:
        ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        safe_name = drift_item.resource_name.replace("/", "-").replace("_", "-")
        return f"{self.branch_prefix}/{drift_item.drift_type.value}/{safe_name}-{ts}"

    def _make_pr_title(self, drift_item: DriftItem) -> str:
        action = {
            "new": "Add",
            "modified": "Sync",
            "deleted": "Remove",
        }.get(drift_item.drift_type.value, "Update")
        rtype = drift_item.resource_type.replace("aws_", "").replace("_", " ").title()
        return f"Strata: {action} {rtype} — {drift_item.resource_name}"

    def _make_pr_body(self, drift_item: DriftItem) -> str:
        lines = [
            "## 🤖 Auto-generated by Rooth Strata",
            "",
            f"**Drift Type:** {drift_item.drift_type.value.upper()}",
            f"**Resource:** `{drift_item.resource_name}` (`{drift_item.resource_type}`)",
            f"**Risk Level:** {drift_item.risk_level.value.upper()}",
            f"**Detected:** {drift_item.detected_at.strftime('%Y-%m-%d %H:%M UTC')}",
            f"**Changed By:** {drift_item.changed_by}",
            "",
        ]
        if drift_item.diff_fields:
            lines += ["**Changed Fields:**", "```", *drift_item.diff_fields, "```", ""]
        lines += [
            "---",
            "_This PR was automatically created by Rooth Strata to keep your IaC repo in sync with live cloud state._",
            "_Review the generated code carefully before merging._",
        ]
        return "\n".join(lines)

    def generate_report(self, results: list[PRResult]) -> str:
        """Generate a human-readable PR pipeline report."""
        if not results:
            return "No PRs generated.\n"
        lines = [
            f"{'[DRY RUN] ' if self.dry_run else ''}Auto-PR Pipeline Report",
            "=" * 50,
        ]
        for r in results:
            status = "✅" if r.success else "❌"
            lines.append(f"{status} {r.pr_title}")
            lines.append(f"   Branch: {r.branch_name}")
            if r.pr_url:
                lines.append(f"   PR: {r.pr_url}")
            if r.error:
                lines.append(f"   Error: {r.error}")
        return "\n".join(lines)
