# -*- coding: utf-8 -*-
"""Shared fixtures for sceptre tests."""

import pytest
from unittest.mock import Mock, MagicMock, create_autospec, sentinel

from sceptre.stack import Stack
from sceptre.template import Template
from sceptre.connection_manager import ConnectionManager


@pytest.fixture
def mock_connection_manager():
    """A mock ConnectionManager with standard attributes configured."""
    cm = Mock(spec=ConnectionManager)
    cm.region = "us-east-1"
    cm.profile = None
    cm.sceptre_role = None
    cm.stack_name = "test-stack"
    cm.create_bucket_lock = MagicMock()
    return cm


@pytest.fixture
def stack_factory():
    """Factory fixture to create Stack instances with sensible defaults."""
    def _make_stack(**kwargs):
        defaults = {
            "name": "dev/app/stack",
            "project_code": "test_project",
            "template_handler_config": {"path": "template.yaml"},
            "region": "us-east-1",
        }
        defaults.update(kwargs)
        return Stack(**defaults)
    return _make_stack


@pytest.fixture
def template_factory(mock_connection_manager):
    """Factory fixture to create Template instances."""
    def _make_template(**kwargs):
        defaults = {
            "name": "test_template",
            "handler_config": {"type": "file", "path": "template.yaml"},
            "sceptre_user_data": {},
            "stack_group_config": {},
            "connection_manager": mock_connection_manager,
        }
        defaults.update(kwargs)
        return Template(**defaults)
    return _make_template
