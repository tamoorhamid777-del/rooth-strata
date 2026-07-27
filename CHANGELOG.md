# Changelog

All notable changes to Rooth Strata are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [0.1.0] — 2026-07-28

### Added — Phase 1 MVP

#### Pillar A: Cloud-Native State Graph (CNSG)
- `MockConnector` with 11 realistic AWS resources (EC2, S3, RDS, Lambda, SQS, DynamoDB, SG, VPC, EIP)
- `AWSConnector`, `GCPConnector`, `AzureConnector` stubs with graceful ImportError handling
- `ResourceDiscovery` — classify resources by environment, owner, orphan status
- `CloudStateGraph` — NetworkX DAG with dependency inference rules (Lambda→SQS, EC2→RDS, etc.)
- Graph export: JSON, DOT (Graphviz), Mermaid, ASCII terminal view
- `GraphDiffEngine` — detect NEW / MODIFIED / DELETED drift vs IaC state
- Terraform state file reader (`terraform.tfstate` parser)

#### Pillar B: Reverse-IaC Synthesis Engine
- `ReverseIaCGenerator` — Jinja2 templates for 9 AWS resource types
- Formats: Terraform HCL, Pulumi Python, CloudFormation YAML
- `AutoPRPipeline` — dry-run PR generation with branch naming, PR title/body, GitPython integration

#### Pillar C: Reconciliation Autopilot
- `BlastRadiusCalculator` — DAG-based impact simulation before any autonomous action
- `AutoPruneEngine` — orphan detection, blast-radius check, dry-run/real prune
- `AutoRevertEngine` — 6 CIS AWS Foundations rules, sub-second auto-revert
- `ReconciliationPlanner` — prioritized plan (security → drift → prune) with risk scores

#### Developer Workflows
- **Workflow 1: Hotfix-to-Code Pipeline** — drift → reverse-IaC → auto-PR
- **Workflow 2: FinOps Zero-Touch Pruning** — zombie scan → blast-radius → prune → savings report
- **Workflow 3: Security Auto-Containment** — CIS scan → blast-radius → auto-revert → alert

#### Interfaces
- `rooth-strata` CLI — 25 commands across 7 groups (connect, graph, drift, finops, security, reconcile, config)
- Interactive REPL (`rooth-strata console`) — tab completion, readline history, NL queries
- FastAPI web server (`rooth-strata dashboard`) — D3.js force-directed graph, 5 live panels
- REST API — 6 endpoints (`/api/graph`, `/api/resources`, `/api/drift`, `/api/finops`, `/api/security`, `/api/reconcile/plan`)

#### Infrastructure
- SQLite store — resources, drift items, audit log with upsert semantics
- YAML config system with project-level `.strata.yml` and home `~/.config/rooth-strata/config.yaml`
- 155+ tests across 10 test files — all mocked, no cloud credentials needed
- GitHub Actions CI (lint/test/security) + Trusted Publishing release workflow
- Apache-2.0 license

### Security
- No telemetry, no analytics, no network calls except model download
- CIS AWS Foundations Benchmark rules: CIS-1.1, CIS-2.1, CIS-3.1, CIS-4.1, CIS-4.2, CIS-4.3
- Auto-revert for security group violations within 500ms of detection
- Blast-radius verification before every autonomous action
- Human approval required for high-risk deletes (resources with traffic in last 72h)
