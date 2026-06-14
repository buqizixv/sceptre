# -*- coding: utf-8 -*-

from sceptre.resolvers import Resolver
from sceptre.resolvers.no_value import NoValue


class TestNoValueResolver(object):
    def test_no_value_is_a_resolver(self):
        assert isinstance(NoValue(), Resolver)

    def test_resolve_returns_none(self):
        assert NoValue().resolve() is None
