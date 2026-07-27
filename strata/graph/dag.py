"""DAG Builder — construct and export the Cloud-Native State Graph."""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

try:
    import networkx as nx  # type: ignore

    HAS_NETWORKX = True
except ImportError:
    HAS_NETWORKX = False

from strata.exceptions import GraphBuildError
from strata.models import Dependency, Resource

logger = logging.getLogger(__name__)

# Dependency inference rules: (source_type, target_type) -> dependency_type
DEPENDENCY_RULES: list[tuple[str, str, str]] = [
    ("aws_lambda_function", "aws_sqs_queue", "triggers"),
    ("aws_lambda_function", "aws_dynamodb_table", "writes"),
    ("aws_lambda_function", "aws_s3_bucket", "reads"),
    ("aws_instance", "aws_db_instance", "connects_to"),
    ("aws_instance", "aws_security_group", "uses"),
    ("aws_instance", "aws_vpc", "belongs_to"),
    ("aws_db_instance", "aws_vpc", "belongs_to"),
    ("aws_s3_bucket", "aws_cloudfront_distribution", "origin_for"),
    ("aws_ecs_service", "aws_db_instance", "connects_to"),
    ("aws_ecs_service", "aws_sqs_queue", "reads"),
]


class CloudStateGraph:
    """Directed Acyclic Graph of the live cloud environment."""

    def __init__(self) -> None:
        if not HAS_NETWORKX:
            raise GraphBuildError("networkx not installed. Run: pip install networkx")
        self._graph: Any = nx.DiGraph()
        self._resources: dict[str, Resource] = {}

    def build(
        self, resources: list[Resource], dependencies: Optional[list[Dependency]] = None
    ) -> None:
        """Build the graph from a list of resources and optional explicit dependencies."""
        self._graph.clear()
        self._resources.clear()

        # Add nodes
        for resource in resources:
            self._resources[resource.id] = resource
            self._graph.add_node(
                resource.id,
                name=resource.name,
                resource_type=resource.resource_type,
                provider=resource.provider.value,
                region=resource.region,
                environment=resource.environment,
                cost_per_month=resource.cost_per_month,
                iac_managed=resource.iac_managed,
                status=resource.status.value,
            )

        # Add explicit dependencies
        if dependencies:
            for dep in dependencies:
                if dep.source_id in self._resources and dep.target_id in self._resources:
                    self._graph.add_edge(
                        dep.source_id,
                        dep.target_id,
                        dependency_type=dep.dependency_type,
                        **dep.metadata,
                    )

        # Infer implicit dependencies from resource types
        self._infer_dependencies()
        logger.info(
            "Graph built: %d nodes, %d edges",
            self._graph.number_of_nodes(),
            self._graph.number_of_edges(),
        )

    def _infer_dependencies(self) -> None:
        """Infer dependencies based on resource type pairs."""
        type_to_ids: dict[str, list[str]] = {}
        for rid, resource in self._resources.items():
            type_to_ids.setdefault(resource.resource_type, []).append(rid)

        for src_type, tgt_type, dep_type in DEPENDENCY_RULES:
            src_ids = type_to_ids.get(src_type, [])
            tgt_ids = type_to_ids.get(tgt_type, [])
            for src_id in src_ids:
                for tgt_id in tgt_ids:
                    if not self._graph.has_edge(src_id, tgt_id):
                        self._graph.add_edge(src_id, tgt_id, dependency_type=dep_type)

    def get_dependents(self, resource_id: str) -> list[str]:
        """Return all resources that depend ON this resource (downstream)."""
        if resource_id not in self._graph:
            return []
        return list(nx.descendants(self._graph, resource_id))

    def get_dependencies(self, resource_id: str) -> list[str]:
        """Return all resources this resource depends ON (upstream)."""
        if resource_id not in self._graph:
            return []
        return list(nx.ancestors(self._graph, resource_id))

    def get_resource(self, resource_id: str) -> Optional[Resource]:
        return self._resources.get(resource_id)

    def all_resources(self) -> list[Resource]:
        return list(self._resources.values())

    def node_count(self) -> int:
        return self._graph.number_of_nodes()

    def edge_count(self) -> int:
        return self._graph.number_of_edges()

    def is_dag(self) -> bool:
        return nx.is_directed_acyclic_graph(self._graph)

    def find_cycles(self) -> list[list[str]]:
        """Return any cycles in the graph (should be empty for a true DAG)."""
        try:
            return list(nx.simple_cycles(self._graph))
        except Exception:
            return []

    # ── Export ──────────────────────────────────────────────────────────────

    def to_json(self) -> str:
        """Export graph as JSON (nodes + edges)."""
        data: dict[str, Any] = {
            "nodes": [],
            "edges": [],
            "stats": {
                "node_count": self.node_count(),
                "edge_count": self.edge_count(),
                "is_dag": self.is_dag(),
            },
        }
        for node_id, attrs in self._graph.nodes(data=True):
            data["nodes"].append({"id": node_id, **attrs})
        for src, tgt, attrs in self._graph.edges(data=True):
            data["edges"].append({"source": src, "target": tgt, **attrs})
        return json.dumps(data, indent=2)

    def to_dot(self) -> str:
        """Export graph as DOT format for Graphviz."""
        lines = ["digraph CloudStateGraph {", '  rankdir="LR";', "  node [shape=box];"]
        for node_id, attrs in self._graph.nodes(data=True):
            label = f"{attrs.get('name', node_id)}\\n{attrs.get('resource_type', '')}"
            color = _env_color(attrs.get("environment", "unknown"))
            lines.append(f'  "{node_id}" [label="{label}" fillcolor="{color}" style=filled];')
        for src, tgt, attrs in self._graph.edges(data=True):
            dep_type = attrs.get("dependency_type", "")
            lines.append(f'  "{src}" -> "{tgt}" [label="{dep_type}"];')
        lines.append("}")
        return "\n".join(lines)

    def to_mermaid(self) -> str:
        """Export graph as Mermaid diagram."""
        lines = ["graph LR"]
        for node_id, attrs in self._graph.nodes(data=True):
            name = attrs.get("name", node_id).replace("-", "_")
            rtype = attrs.get("resource_type", "").replace("aws_", "")
            lines.append(f'  {node_id.replace("-", "_")}["{name}<br/>{rtype}"]')
        for src, tgt, attrs in self._graph.edges(data=True):
            dep_type = attrs.get("dependency_type", "")
            src_safe = src.replace("-", "_")
            tgt_safe = tgt.replace("-", "_")
            lines.append(f"  {src_safe} -->|{dep_type}| {tgt_safe}")
        return "\n".join(lines)

    def to_ascii(self, max_nodes: int = 20) -> str:
        """Render a simple ASCII representation for terminal display."""
        lines = ["Cloud-Native State Graph", "=" * 40]
        nodes = list(self._graph.nodes(data=True))[:max_nodes]
        for node_id, attrs in nodes:
            name = attrs.get("name", node_id)
            rtype = attrs.get("resource_type", "")
            env = attrs.get("environment", "?")
            cost = attrs.get("cost_per_month", 0.0)
            managed = "✓" if attrs.get("iac_managed") else "✗"
            lines.append(f"  [{managed}] {name} ({rtype}) env={env} ${cost:.2f}/mo")
            # Show outgoing edges
            for _, tgt, edata in self._graph.out_edges(node_id, data=True):
                tgt_name = self._graph.nodes[tgt].get("name", tgt)
                dep_type = edata.get("dependency_type", "→")
                lines.append(f"       └─{dep_type}→ {tgt_name}")
        if len(self._graph.nodes) > max_nodes:
            lines.append(f"  ... and {len(self._graph.nodes) - max_nodes} more nodes")
        return "\n".join(lines)


def _env_color(env: str) -> str:
    return {
        "production": "#ff9999",
        "staging": "#ffcc99",
        "dev": "#99ff99",
        "development": "#99ff99",
    }.get(env, "#cccccc")
