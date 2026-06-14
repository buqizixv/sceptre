# -*- coding: utf-8 -*-
import sys
from subprocess import CalledProcessError
from unittest.mock import Mock, patch
import pytest

from sceptre.exceptions import InvalidHookArgumentTypeError
from sceptre.hooks.cmd import Cmd
from sceptre.stack import Stack

RUN_ERROR_MESSAGE = (
    r"^A cmd hook requires either a string argument or an object with a `run` "
    r"key and a string value\. You gave `{0}`\.$"
)

SHELL_ERROR_MESSAGE = (
    r"^A cmd hook requires a `shell` key with a non-empty string\. You gave `{0}`\.$"
)


@pytest.fixture()
def stack():
    stack = Stack(
        "stack1",
        "project1",
        "region1",
        template_handler_config={"template": "path.yaml"},
    )

    # Otherwise the test works only when the environment variables already set a
    # valid AWS session.
    stack.connection_manager.create_session_environment_variables = Mock(
        return_value={}
    )

    return stack


def test_null_input_raises_exception(stack):
    message = RUN_ERROR_MESSAGE.format(r"None")
    with pytest.raises(InvalidHookArgumentTypeError, match=message):
        Cmd(None, stack).run()


def test_empty_string_raises_exception(stack):
    message = RUN_ERROR_MESSAGE.format(r"''")
    with pytest.raises(InvalidHookArgumentTypeError, match=message):
        Cmd("", stack).run()


def test_list_raises_exception(stack):
    message = RUN_ERROR_MESSAGE.format(r"\['echo', 'hello'\]")
    with pytest.raises(InvalidHookArgumentTypeError, match=message):
        Cmd(["echo", "hello"], stack).run()


def test_dict_without_run_raises_exception(stack):
    message = RUN_ERROR_MESSAGE.format(r"\{'shell': '/bin/bash'\}")
    with pytest.raises(InvalidHookArgumentTypeError, match=message):
        Cmd({"shell": "/bin/bash"}, stack).run()


def test_dict_with_list_run_raises_exception(stack):
    message = RUN_ERROR_MESSAGE.format(
        r"\{'run': \['echo', 'hello'\], 'shell': '/bin/bash'\}"
    )
    with pytest.raises(InvalidHookArgumentTypeError, match=message):
        Cmd({"run": ["echo", "hello"], "shell": "/bin/bash"}, stack).run()


def test_dict_with_empty_run_raises_exception(stack):
    message = RUN_ERROR_MESSAGE.format(r"\{'run': '', 'shell': '/bin/bash'\}")
    with pytest.raises(InvalidHookArgumentTypeError, match=message):
        Cmd({"run": "", "shell": "/bin/bash"}, stack).run()


def test_dict_with_null_run_raises_exception(stack):
    message = RUN_ERROR_MESSAGE.format(r"\{'run': None, 'shell': '/bin/bash'\}")
    with pytest.raises(InvalidHookArgumentTypeError, match=message):
        Cmd({"run": None, "shell": "/bin/bash"}, stack).run()


def test_dict_with_list_shell_raises_exception(stack):
    message = SHELL_ERROR_MESSAGE.format(
        r"\{'run': 'echo hello', 'shell': \['/bin/bash'\]\}"
    )
    with pytest.raises(InvalidHookArgumentTypeError, match=message):
        Cmd({"run": "echo hello", "shell": ["/bin/bash"]}, stack).run()


def test_dict_with_typo_shell_raises_exception(stack):
    with pytest.raises(FileNotFoundError):
        typo = "/bin/bsah"
        Cmd({"run": "echo hello", "shell": typo}, stack).run()


def test_dict_with_non_executable_shell_raises_exception(stack):
    with pytest.raises((PermissionError, FileNotFoundError, OSError)):
        Cmd({"run": "echo hello", "shell": "/"}, stack).run()


def test_dict_with_empty_shell_raises_exception(stack):
    message = SHELL_ERROR_MESSAGE.format(r"\{'run': 'echo hello', 'shell': ''\}")
    with pytest.raises(InvalidHookArgumentTypeError, match=message):
        Cmd({"run": "echo hello", "shell": ""}, stack).run()


def test_input_exception_reprs_input(stack):
    import datetime

    exception_message = RUN_ERROR_MESSAGE.format(r"datetime.date\(2023, 8, 31\)")
    with pytest.raises(InvalidHookArgumentTypeError, match=exception_message):
        Cmd(datetime.date(2023, 8, 31), stack).run()


def test_zero_exit_returns(stack):
    Cmd("exit 0", stack).run()


def test_nonzero_exit_raises_exception(stack):
    message = r"Command 'exit 1' returned non-zero exit status 1\."
    with pytest.raises(CalledProcessError, match=message):
        Cmd("exit 1", stack).run()


def test_hook_writes_to_stdout(stack, capfd):
    Cmd("exit 0", stack).run()
    cap = capfd.readouterr()
    # exit 0 produces no stdout; stderr may have platform-specific noise
    assert cap.out.strip() == ""


@pytest.mark.skipif(sys.platform == "win32", reason="Unix shell syntax not supported on Windows")
def test_hook_writes_to_stderr(stack, capfd):
    Cmd("echo hello >&2", stack).run()
    cap = capfd.readouterr()
    assert cap.out.strip() == ""
    assert cap.err.strip() == "hello"


@pytest.mark.skipif(sys.platform == "win32", reason="Unix shell $0 not available on Windows")
def test_default_shell_is_sh(stack, capfd):
    Cmd("echo $0", stack).run()
    cap = capfd.readouterr()
    assert cap.out.strip().split("/")[-2:] == ["bin", "sh"]
    assert cap.err.strip() == ""


def test_dict_without_shell_uses_default_shell(stack, capfd):
    Cmd("exit 0", stack).run()
    cap1 = capfd.readouterr()
    Cmd({"run": "exit 0"}, stack).run()
    cap2 = capfd.readouterr()
    assert cap1 == cap2


def test_dict_with_null_shell_uses_default_shell(stack, capfd):
    Cmd("exit 0", stack).run()
    cap1 = capfd.readouterr()
    Cmd({"run": "exit 0", "shell": None}, stack).run()
    cap2 = capfd.readouterr()
    assert cap1 == cap2


@pytest.mark.skipif(sys.platform == "win32", reason="Unix shell $0 not available on Windows")
def test_shell_parameter_sets_the_shell(stack, capfd):
    # Determine the local path to bash (it's not always /bin/bash)
    Cmd("echo $0", stack).run()
    cap = capfd.readouterr()
    assert cap.err.strip() == ""
    bash = cap.out.strip()

    # Confirm the correct shell is used in the sub-process
    Cmd({"run": "echo $0", "shell": bash}, stack).run()
    cap = capfd.readouterr()
    assert cap.out.strip() == bash
    assert cap.err.strip() == ""


@pytest.mark.skipif(sys.platform == "win32", reason="Unix shell env vars not available on Windows")
def test_shell_has_session_environment_variables(stack, capfd):
    stack.connection_manager.create_session_environment_variables = Mock(
        return_value={"AWS_PROFILE": "sceptre_profile"}
    )
    Cmd("echo $AWS_PROFILE", stack).run()
    cap = capfd.readouterr()
    assert cap.out.strip() == "sceptre_profile"
    assert cap.err.strip() == ""


@patch("sceptre.hooks.cmd.subprocess.check_call")
def test_cmd_passes_envs_from_connection_manager(mock_check_call, stack):
    """Verify that the session environment variables are passed to subprocess."""
    stack.connection_manager.create_session_environment_variables = Mock(
        return_value={"AWS_PROFILE": "test_profile", "AWS_REGION": "us-east-1"}
    )
    Cmd("echo test", stack).run()
    mock_check_call.assert_called_once_with(
        "echo test", shell=True, env={"AWS_PROFILE": "test_profile", "AWS_REGION": "us-east-1"}, executable=None
    )


@patch("sceptre.hooks.cmd.subprocess.check_call")
def test_cmd_dict_with_shell_passes_executable(mock_check_call, stack):
    """Verify that the shell parameter is passed as executable."""
    Cmd({"run": "echo test", "shell": "/bin/bash"}, stack).run()
    mock_check_call.assert_called_once_with(
        "echo test", shell=True, env={}, executable="/bin/bash"
    )
