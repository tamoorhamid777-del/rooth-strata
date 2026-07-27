"""Rooth Strata exception hierarchy."""


class StrataError(Exception):
    """Base exception for all Strata errors."""


class CloudConnectorError(StrataError):
    """Raised when a cloud provider connection fails."""


class ResourceDiscoveryError(StrataError):
    """Raised when resource enumeration fails."""


class GraphBuildError(StrataError):
    """Raised when DAG construction fails."""


class DriftDetectionError(StrataError):
    """Raised when drift detection fails."""


class CodeGenerationError(StrataError):
    """Raised when reverse-IaC code generation fails."""


class AutoPRError(StrataError):
    """Raised when auto-PR creation fails."""


class BlastRadiusError(StrataError):
    """Raised when blast-radius simulation fails."""


class ReconciliationError(StrataError):
    """Raised when reconciliation planning or execution fails."""


class SecurityViolationError(StrataError):
    """Raised when a security violation is detected."""


class ConfigError(StrataError):
    """Raised when configuration is invalid or missing."""


class AuditLogError(StrataError):
    """Raised when audit log operations fail."""
