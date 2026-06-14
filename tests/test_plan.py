import pytest
from unittest.mock import MagicMock, patch, sentinel

from sceptre.context import SceptreContext
from sceptre.stack import Stack
from sceptre.config.reader import ConfigReader
from sceptre.config.graph import StackGraph
from sceptre.exceptions import ConfigFileNotFoundError
from sceptre.plan.plan import SceptrePlan, require_resolved


def make_stack(name, dependencies=None):
    """Helper to create a minimal Stack for testing."""
    stack = Stack(
        name=name,
        project_code="test",
        template_handler_config={"path": f"{name}.yaml"},
        region="us-east-1",
    )
    stack.dependencies = dependencies or []
    return stack


class TestRequireResolved:
    def test_require_resolved__raises_runtime_error_when_not_resolved(self):
        plan = MagicMock(spec=SceptrePlan)
        plan.launch_order = None

        @require_resolved
        def my_method(self):
            return "success"

        with pytest.raises(RuntimeError, match="resolve"):
            my_method(plan)

    def test_require_resolved__calls_function_when_resolved(self):
        plan = MagicMock(spec=SceptrePlan)
        plan.launch_order = [{make_stack("a")}]

        @require_resolved
        def my_method(self):
            return "success"

        assert my_method(plan) == "success"


class TestSceptrePlan(object):
    def setup_method(self, test_method):
        self.stack_a = make_stack("a")
        self.stack_b = make_stack("b", dependencies=[self.stack_a])
        self.stack_c = make_stack("c")

        self.all_stacks = {self.stack_a, self.stack_b, self.stack_c}
        self.command_stacks = {self.stack_b}

        self.mock_context = MagicMock(spec=SceptreContext)
        self.mock_context.project_path = sentinel.project_path
        self.mock_context.command_path = "b.yaml"
        self.mock_context.config_path = "config"
        self.mock_context.config_file = "config.yaml"
        self.mock_context.full_config_path.return_value = sentinel.full_config_path
        self.mock_context.user_variables = {}
        self.mock_context.options = {}
        self.mock_context.no_colour = True
        self.mock_context.ignore_dependencies = False
        self.mock_context.max_concurrency = None

    def _create_plan(self, all_stacks=None, command_stacks=None):
        """Create a SceptrePlan with mocked ConfigReader."""
        all_stacks = all_stacks or self.all_stacks
        command_stacks = command_stacks or self.command_stacks

        with patch("sceptre.plan.plan.ConfigReader") as MockConfigReader:
            mock_reader = MockConfigReader.return_value
            mock_reader.construct_stacks.return_value = (all_stacks, command_stacks)
            plan = SceptrePlan(self.mock_context)
        return plan

    def test_init__creates_graph_and_stores_stacks(self):
        plan = self._create_plan()
        assert isinstance(plan.graph, StackGraph)
        assert plan.command_stacks == self.command_stacks
        assert plan.launch_order is None

    def test_resolve__generates_launch_order(self):
        plan = self._create_plan()
        plan.resolve(command="create")
        assert plan.launch_order is not None
        assert len(plan.launch_order) > 0

    def test_resolve__idempotent_for_same_command(self):
        plan = self._create_plan()
        plan.resolve(command="create")
        launch_order_1 = plan.launch_order

        plan.resolve(command="create")
        assert plan.launch_order is launch_order_1

    def test_resolve__regenerates_for_different_command(self):
        plan = self._create_plan()
        plan.resolve(command="create")
        launch_order_1 = plan.launch_order

        plan.resolve(command="update")
        assert plan.launch_order is not launch_order_1

    def test_resolve__regenerates_for_different_reverse(self):
        plan = self._create_plan()
        plan.resolve(command="create", reverse=False)
        launch_order_1 = plan.launch_order

        plan.resolve(command="create", reverse=True)
        assert plan.launch_order is not launch_order_1

    def test_generate_launch_order__with_dependencies(self):
        plan = self._create_plan()
        plan.resolve(command="create")

        # stack_b depends on stack_a, so stack_a should be in an earlier batch
        all_stacks_in_order = []
        for batch in plan.launch_order:
            all_stacks_in_order.extend(batch)

        assert self.stack_a in all_stacks_in_order
        assert self.stack_b in all_stacks_in_order

        # stack_a should come before stack_b
        a_index = all_stacks_in_order.index(self.stack_a)
        b_index = all_stacks_in_order.index(self.stack_b)
        assert a_index < b_index

    def test_generate_launch_order__reverse_order(self):
        plan = self._create_plan()
        plan.resolve(command="delete", reverse=True)

        all_stacks_in_order = []
        for batch in plan.launch_order:
            all_stacks_in_order.extend(batch)

        # In reverse, stack_b should come before stack_a
        if self.stack_a in all_stacks_in_order and self.stack_b in all_stacks_in_order:
            a_index = all_stacks_in_order.index(self.stack_a)
            b_index = all_stacks_in_order.index(self.stack_b)
            assert b_index < a_index

    def test_generate_launch_order__ignore_dependencies(self):
        self.mock_context.ignore_dependencies = True
        plan = self._create_plan()
        plan.resolve(command="create")

        # When ignoring dependencies, launch order should be just the command stacks
        assert len(plan.launch_order) == 1
        assert plan.launch_order[0] == self.command_stacks

    def test_generate_launch_order__no_command_stacks__raises_error(self):
        # When command_stacks is empty but all_stacks has entries,
        # the graph filter will produce no nodes, leading to empty launch_order
        plan = self._create_plan(
            all_stacks={self.stack_a},
            command_stacks=set(),
        )

        with pytest.raises((ConfigFileNotFoundError, Exception)):
            plan.resolve(command="create")

    def test_iter__yields_all_stacks_in_order(self):
        plan = self._create_plan()
        plan.resolve(command="create")

        iterated_stacks = list(plan)
        assert self.stack_a in iterated_stacks
        assert self.stack_b in iterated_stacks

    def test_iter__raises_error_when_not_resolved(self):
        plan = self._create_plan()
        with pytest.raises(RuntimeError):
            list(plan)

    def test_remove_stack_from_plan__removes_stack(self):
        plan = self._create_plan()
        plan.resolve(command="create")

        assert self.stack_b in list(plan)
        plan.remove_stack_from_plan(self.stack_b)
        assert self.stack_b not in list(plan)

    def test_filter__removes_stacks_not_matching_predicate(self):
        plan = self._create_plan()
        plan.resolve(command="create")

        plan.filter(lambda s: s.name != "b")
        remaining = list(plan)
        assert self.stack_b not in remaining
        assert self.stack_a in remaining

    def test_plan_commands__resolve_and_execute(self):
        """Test that plan commands resolve and call _execute."""
        plan = self._create_plan()

        with patch.object(plan, "_execute", return_value={}) as mock_execute:
            plan.create()
            mock_execute.assert_called_once()
            assert plan.command == "create"

    def test_plan_command_delete__sets_reverse_true(self):
        plan = self._create_plan()

        with patch.object(plan, "_execute", return_value={}):
            plan.delete()
            assert plan.reverse is True

    def test_plan_command_create__sets_reverse_false(self):
        plan = self._create_plan()

        with patch.object(plan, "_execute", return_value={}):
            plan.create()
            assert plan.reverse is False

    @pytest.mark.parametrize(
        "command",
        [
            "create",
            "update",
            "launch",
            "delete",
            "lock",
            "unlock",
            "describe",
            "describe_events",
            "describe_resources",
            "describe_outputs",
            "continue_update_rollback",
            "set_policy",
            "get_policy",
            "create_change_set",
            "delete_change_set",
            "describe_change_set",
            "execute_change_set",
            "list_change_sets",
            "get_status",
            "wait_for_cs_completion",
            "validate",
            "estimate_cost",
            "generate",
            "template",
            "cancel_stack_update",
            "fetch_remote_template",
            "diff",
            "drift_detect",
            "drift_show",
            "dump_config",
            "dump_template",
        ],
    )
    def test_all_plan_commands_are_callable(self, command):
        """Verify all plan commands resolve without error."""
        plan = self._create_plan()
        with patch.object(plan, "_execute", return_value={}):
            method = getattr(plan, command)
            result = method()
            assert result == {}
            assert plan.command == command
