"""Tests for the DAG builder."""

import json

import pytest

from strata.graph.dag import CloudStateGraph
from strata.models import Dependency


class TestCloudStateGraph:
    def test_build_creates_nodes(self, graph, resources):
        assert graph.node_count() == len(resources)

    def test_build_creates_edges(self, graph):
        assert graph.edge_count() >= 1

    def test_is_dag(self, graph):
        # Mock resources should form a DAG
        assert graph.is_dag() is True

    def test_find_cycles_empty(self, graph):
        cycles = graph.find_cycles()
        assert cycles == []

    def test_get_resource(self, graph, resources):
        rid = resources[0].id
        r = graph.get_resource(rid)
        assert r is not None
        assert r.id == rid

    def test_get_resource_not_found(self, graph):
        assert graph.get_resource("nonexistent") is None

    def test_get_dependents(self, graph, resources):
        # Lambda should have dependents (SQS, DynamoDB)
        lambda_res = next((r for r in resources if r.resource_type == "aws_lambda_function"), None)
        if lambda_res:
            deps = graph.get_dependents(lambda_res.id)
            assert isinstance(deps, list)

    def test_get_dependencies(self, graph, resources):
        sqs = next((r for r in resources if r.resource_type == "aws_sqs_queue"), None)
        if sqs:
            deps = graph.get_dependencies(sqs.id)
            assert isinstance(deps, list)

    def test_get_dependents_nonexistent(self, graph):
        assert graph.get_dependents("nonexistent") == []

    def test_get_dependencies_nonexistent(self, graph):
        assert graph.get_dependencies("nonexistent") == []

    def test_all_resources(self, graph, resources):
        all_r = graph.all_resources()
        assert len(all_r) == len(resources)

    def test_to_json(self, graph):
        j = graph.to_json()
        data = json.loads(j)
        assert "nodes" in data
        assert "edges" in data
        assert "stats" in data
        assert data["stats"]["node_count"] == graph.node_count()

    def test_to_dot(self, graph):
        dot = graph.to_dot()
        assert "digraph CloudStateGraph" in dot
        assert "rankdir" in dot

    def test_to_mermaid(self, graph):
        mermaid = graph.to_mermaid()
        assert "graph LR" in mermaid

    def test_to_ascii(self, graph):
        ascii_out = graph.to_ascii()
        assert "Cloud-Native State Graph" in ascii_out
        assert "=" in ascii_out

    def test_build_with_explicit_dependencies(self, resources):
        g = CloudStateGraph()
        deps = [
            Dependency(source_id=resources[0].id, target_id=resources[1].id, dependency_type="test")
        ]
        g.build(resources, dependencies=deps)
        assert g.edge_count() >= 1

    def test_rebuild_clears_previous(self, resources):
        g = CloudStateGraph()
        g.build(resources)
        count1 = g.node_count()
        g.build(resources[:3])
        assert g.node_count() == 3

    def test_empty_graph(self):
        g = CloudStateGraph()
        g.build([])
        assert g.node_count() == 0
        assert g.edge_count() == 0
        assert g.is_dag() is True
