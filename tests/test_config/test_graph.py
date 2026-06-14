# -*- coding: utf-8 -*-

import pytest
from unittest.mock import MagicMock

from sceptre.config.graph import StackGraph
from sceptre.exceptions import CircularDependenciesError
from sceptre.stack import Stack


def make_stack(name, dependencies=None):
    stack = Stack(
        name=name,
        project_code="test",
        template_handler_config={"path": f"{name}.yaml"},
        region="us-east-1",
    )
    stack.dependencies = dependencies or []
    return stack


class TestStackGraph:
    def test_init__creates_graph(self):
        stack_a = make_stack("a")
        graph = StackGraph({stack_a})
        assert stack_a in graph.graph

    def test_repr__returns_dict_representation(self):
        stack_a = make_stack("a")
        graph = StackGraph({stack_a})
        result = repr(graph)
        assert isinstance(result, str)

    def test_iter__iterates_over_stacks(self):
        stack_a = make_stack("a")
        stack_b = make_stack("b")
        graph = StackGraph({stack_a, stack_b})
        stacks = list(graph)
        assert stack_a in stacks
        assert stack_b in stacks

    def test_generate_edges__with_dependencies(self):
        stack_a = make_stack("a")
        stack_b = make_stack("b", dependencies=[stack_a])
        graph = StackGraph({stack_a, stack_b})
        # stack_a -> stack_b edge should exist
        assert graph.graph.has_edge(stack_a, stack_b)

    def test_generate_edges__no_dependencies__adds_node(self):
        stack_a = make_stack("a")
        graph = StackGraph({stack_a})
        assert stack_a in graph.graph

    def test_count_dependencies(self):
        stack_a = make_stack("a")
        stack_b = make_stack("b", dependencies=[stack_a])
        stack_c = make_stack("c", dependencies=[stack_a, stack_b])
        graph = StackGraph({stack_a, stack_b, stack_c})
        # c depends on a and b, so c has 2 incoming edges
        assert graph.count_dependencies(stack_c) == 2
        # b depends on a, so b has 1 incoming edge
        assert graph.count_dependencies(stack_b) == 1
        # a has no dependencies
        assert graph.count_dependencies(stack_a) == 0

    def test_remove_stack(self):
        stack_a = make_stack("a")
        stack_b = make_stack("b", dependencies=[stack_a])
        graph = StackGraph({stack_a, stack_b})
        graph.remove_stack(stack_a)
        assert stack_a not in graph.graph

    def test_filtered__includes_dependencies(self):
        stack_a = make_stack("a")
        stack_b = make_stack("b", dependencies=[stack_a])
        stack_c = make_stack("c")
        graph = StackGraph({stack_a, stack_b, stack_c})

        filtered = graph.filtered({stack_b})
        assert stack_a in filtered.graph
        assert stack_b in filtered.graph
        assert stack_c not in filtered.graph

    def test_filtered__reverse(self):
        stack_a = make_stack("a")
        stack_b = make_stack("b", dependencies=[stack_a])
        stack_c = make_stack("c")
        graph = StackGraph({stack_a, stack_b, stack_c})

        filtered = graph.filtered({stack_a}, reverse=True)
        assert stack_a in filtered.graph
        # In reverse, b depends on a, so b should be included
        assert stack_b in filtered.graph

    def test_circular_dependencies__raises_error(self):
        stack_a = make_stack("a")
        stack_b = make_stack("b")
        # Create circular dependency: a -> b -> a
        stack_a.dependencies = [stack_b]
        stack_b.dependencies = [stack_a]

        with pytest.raises(CircularDependenciesError):
            StackGraph({stack_a, stack_b})
