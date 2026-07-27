"""Configuration management for Rooth Strata."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

from strata.exceptions import ConfigError

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "rooth-strata" / "config.yaml"
PROJECT_CONFIG_NAME = ".strata.yml"


@dataclass
class CloudProviderConfig:
    provider: str = "mock"
    profile: str = "default"
    region: str = "us-east-1"
    account_id: str = "123456789012"
    project_id: str = ""
    subscription_id: str = ""
    mock: bool = True


@dataclass
class DatabaseConfig:
    path: str = str(Path.home() / ".config" / "rooth-strata" / "strata.db")
    echo: bool = False


@dataclass
class GitConfig:
    repo_path: str = "."
    iac_path: str = "infrastructure"
    auto_pr: bool = False
    pr_branch_prefix: str = "strata/sync"
    github_token: str = ""
    github_repo: str = ""


@dataclass
class AutopilotConfig:
    auto_revert_security: bool = True
    auto_prune_orphans: bool = False
    orphan_days_threshold: int = 14
    require_approval_for_delete: bool = True
    traffic_window_hours: int = 72
    dry_run_default: bool = True


@dataclass
class WebConfig:
    host: str = "127.0.0.1"
    port: int = 8421
    open_browser: bool = True


@dataclass
class StrataConfig:
    providers: list[CloudProviderConfig] = field(default_factory=list)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    git: GitConfig = field(default_factory=GitConfig)
    autopilot: AutopilotConfig = field(default_factory=AutopilotConfig)
    web: WebConfig = field(default_factory=WebConfig)
    log_level: str = "INFO"
    no_telemetry: bool = True

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "StrataConfig":
        """Load config from YAML file, falling back to defaults."""
        config_path = path or _find_config()
        if config_path is None or not config_path.exists():
            return cls()
        try:
            with open(config_path) as f:
                data: dict[str, Any] = yaml.safe_load(f) or {}
            return cls._from_dict(data)
        except Exception as exc:
            raise ConfigError(f"Failed to load config from {config_path}: {exc}") from exc

    @classmethod
    def _from_dict(cls, data: dict[str, Any]) -> "StrataConfig":
        cfg = cls()
        if "providers" in data:
            cfg.providers = [CloudProviderConfig(**p) for p in data["providers"]]
        if "database" in data:
            cfg.database = DatabaseConfig(**data["database"])
        if "git" in data:
            cfg.git = GitConfig(**data["git"])
        if "autopilot" in data:
            cfg.autopilot = AutopilotConfig(**data["autopilot"])
        if "web" in data:
            cfg.web = WebConfig(**data["web"])
        cfg.log_level = data.get("log_level", "INFO")
        cfg.no_telemetry = data.get("no_telemetry", True)
        return cfg

    def save(self, path: Optional[Path] = None) -> None:
        config_path = path or DEFAULT_CONFIG_PATH
        config_path.parent.mkdir(parents=True, exist_ok=True)
        data: dict[str, Any] = {
            "log_level": self.log_level,
            "no_telemetry": self.no_telemetry,
        }
        with open(config_path, "w") as f:
            yaml.dump(data, f, default_flow_style=False)

    def active_provider(self) -> CloudProviderConfig:
        if self.providers:
            return self.providers[0]
        return CloudProviderConfig()


def _find_config() -> Optional[Path]:
    """Walk up directory tree looking for .strata.yml, then fall back to home config."""
    cwd = Path.cwd()
    for parent in [cwd, *cwd.parents]:
        candidate = parent / PROJECT_CONFIG_NAME
        if candidate.exists():
            return candidate
    if DEFAULT_CONFIG_PATH.exists():
        return DEFAULT_CONFIG_PATH
    return None


def get_config(path: Optional[str] = None) -> StrataConfig:
    """Get config, optionally overriding path via env var STRATA_CONFIG."""
    env_path = os.environ.get("STRATA_CONFIG")
    if path:
        return StrataConfig.load(Path(path))
    if env_path:
        return StrataConfig.load(Path(env_path))
    return StrataConfig.load()
