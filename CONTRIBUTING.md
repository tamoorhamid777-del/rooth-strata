# Contributing to Rooth Strata

Thank you for your interest in contributing! This guide covers everything you need to get started.

## Development Setup

```bash
git clone https://github.com/tamoorhamid777-del/rooth-strata.git
cd rooth-strata
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Running Tests

```bash
pytest                          # All tests
pytest -v                       # Verbose
pytest --cov=strata             # With coverage
pytest tests/test_graph/        # Specific module
```

## Code Quality

```bash
black strata/ tests/            # Format
isort strata/ tests/            # Sort imports
mypy strata/                    # Type check
bandit -r strata/ -ll           # Security scan
```

## Adding a New Cloud Resource Type

1. Add mock data to `strata/graph/connectors.py` → `MockConnector._build_mock_resources()`
2. Add Terraform template to `strata/synthesis/codegen.py` → `TERRAFORM_TEMPLATES`
3. Add Pulumi template to `PULUMI_PYTHON_TEMPLATES`
4. Add CloudFormation template to `CLOUDFORMATION_TEMPLATES`
5. Add dependency inference rules to `strata/graph/dag.py` → `DEPENDENCY_RULES`
6. Add CIS security rules if applicable to `strata/autopilot/revert.py` → `CIS_RULES`
7. Write tests in `tests/`

## Adding a New Cloud Provider

1. Create a new connector class in `strata/graph/connectors.py` extending `BaseConnector`
2. Implement `test_connection()`, `list_resources()`, `get_resource()`, `get_account_id()`
3. Register in `_CONNECTOR_MAP`
4. Add CLI option in `strata/interfaces/cli.py` → `connect` group
5. Write tests

## Pull Request Guidelines

- All tests must pass: `pytest`
- Code must be formatted: `black --check strata/ tests/`
- No new bandit Medium/High findings
- Add tests for new functionality
- Update CHANGELOG.md

## Architecture Overview

```
strata/
├── models.py          # Core data models (Resource, DriftItem, etc.)
├── config.py          # YAML configuration
├── store.py           # SQLite persistence
├── exceptions.py      # Exception hierarchy
├── graph/             # Pillar A: Cloud-Native State Graph
│   ├── connectors.py  # AWS/GCP/Azure/Mock connectors
│   ├── discovery.py   # Resource enumeration & classification
│   ├── dag.py         # NetworkX DAG builder & exporter
│   └── diff.py        # Drift detection engine
├── synthesis/         # Pillar B: Reverse-IaC Synthesis
│   ├── codegen.py     # Jinja2 IaC code generator
│   └── autopr.py      # Auto-PR pipeline
├── autopilot/         # Pillar C: Reconciliation Autopilot
│   ├── blast_radius.py # Impact simulation
│   ├── prune.py       # Orphan pruning engine
│   ├── revert.py      # Security auto-revert
│   └── planner.py     # Reconciliation planner
├── workflows/         # Developer workflows
│   ├── hotfix.py      # Hotfix-to-Code pipeline
│   ├── finops.py      # FinOps pruning pipeline
│   └── security.py    # Security containment pipeline
└── interfaces/        # User interfaces
    ├── cli.py         # Click CLI (25 commands)
    ├── repl.py        # Interactive console REPL
    └── server.py      # FastAPI + D3.js dashboard
```
