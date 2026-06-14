# -*- coding: utf-8 -*-

import pytest
from copy import deepcopy

from sceptre.config.strategies import (
    list_join,
    dict_merge,
    child_wins,
    child_or_parent,
    LIST_STRATEGIES,
    DICT_STRATEGIES,
)


class TestListJoin:
    def test_both_lists(self):
        assert list_join([1, 2], [3, 4]) == [1, 2, 3, 4]

    def test_a_is_none(self):
        assert list_join(None, [1, 2]) == [1, 2]

    def test_b_is_none(self):
        assert list_join([1, 2], None) == [1, 2]

    def test_both_none(self):
        assert list_join(None, None) is None

    def test_a_is_not_list_raises_type_error(self):
        with pytest.raises(TypeError):
            list_join("not a list", [1, 2])

    def test_b_is_not_list_raises_type_error(self):
        with pytest.raises(TypeError):
            list_join([1, 2], "not a list")

    def test_empty_lists(self):
        assert list_join([], []) == []

    def test_result_is_deep_copy(self):
        a = [1, 2]
        b = [3, 4]
        result = list_join(a, b)
        result.append(5)
        assert a == [1, 2]
        assert b == [3, 4]


class TestDictMerge:
    def test_both_dicts(self):
        assert dict_merge({"a": 1}, {"b": 2}) == {"a": 1, "b": 2}

    def test_overlapping_keys__b_wins(self):
        assert dict_merge({"a": 1}, {"a": 2}) == {"a": 2}

    def test_a_is_none(self):
        assert dict_merge(None, {"a": 1}) == {"a": 1}

    def test_b_is_none(self):
        assert dict_merge({"a": 1}, None) == {"a": 1}

    def test_both_none(self):
        assert dict_merge(None, None) is None

    def test_a_is_not_dict_raises_type_error(self):
        with pytest.raises(TypeError):
            dict_merge("not a dict", {"a": 1})

    def test_b_is_not_dict_raises_type_error(self):
        with pytest.raises(TypeError):
            dict_merge({"a": 1}, "not a dict")

    def test_empty_dicts(self):
        assert dict_merge({}, {}) == {}

    def test_result_is_deep_copy(self):
        a = {"key": [1, 2]}
        b = {"other": 3}
        result = dict_merge(a, b)
        result["key"].append(3)
        assert a["key"] == [1, 2]


class TestChildWins:
    def test_returns_b(self):
        assert child_wins("a", "b") == "b"

    def test_b_is_none(self):
        assert child_wins("a", None) is None


class TestChildOrParent:
    def test_b_is_truthy__returns_b(self):
        assert child_or_parent("a", "b") == "b"

    def test_b_is_falsy__returns_a(self):
        assert child_or_parent("a", None) == "a"

    def test_both_falsy(self):
        assert child_or_parent(None, None) is None


class TestStrategyDictionaries:
    def test_list_strategies_has_merge_and_override(self):
        assert "merge" in LIST_STRATEGIES
        assert "override" in LIST_STRATEGIES

    def test_dict_strategies_has_merge_and_override(self):
        assert "merge" in DICT_STRATEGIES
        assert "override" in DICT_STRATEGIES
