# -*- coding: utf-8 -*-

import os
import tempfile
import pytest

from sceptre.resolvers.file_contents import FileContents


class TestFileContentsResolver(object):
    def setup_method(self, test_method):
        self.file_contents_resolver = FileContents(argument=None)

    def test_resolving_with_existing_file(self):
        with tempfile.NamedTemporaryFile(mode="w+", delete=False, suffix=".txt") as f:
            f.write("file contents")
            f.flush()
            temp_path = f.name

        try:
            self.file_contents_resolver.argument = temp_path
            result = self.file_contents_resolver.resolve()
            assert result == "file contents"
        finally:
            os.unlink(temp_path)

    def test_resolving_with_non_existant_file(self):
        with pytest.raises(IOError):
            self.file_contents_resolver.argument = "/non_existant_file"
            self.file_contents_resolver.resolve()

    def test_resolving_with_file_path_non_string_type(self):
        with pytest.raises(TypeError):
            self.file_contents_resolver.argument = None
            self.file_contents_resolver.resolve()
