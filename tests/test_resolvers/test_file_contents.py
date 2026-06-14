# -*- coding: utf-8 -*-

import os
import tempfile
import pytest

from sceptre.resolvers.file_contents import FileContents


class TestFileContentsResolver(object):
    def setup_method(self, test_method):
        self.file_contents_resolver = FileContents(argument=None)

    def test_resolving_with_existing_file(self):
        # NOTE: We close the file before re-opening it by name so this test is
        # portable to Windows, where a NamedTemporaryFile cannot be opened a
        # second time while the original handle is still open.
        tmp = tempfile.NamedTemporaryFile(mode="w+", delete=False)
        try:
            tmp.write("file contents")
            tmp.close()
            self.file_contents_resolver.argument = tmp.name
            result = self.file_contents_resolver.resolve()
        finally:
            os.remove(tmp.name)

        assert result == "file contents"

    def test_resolving_with_non_existant_file(self):
        with pytest.raises(IOError):
            self.file_contents_resolver.argument = "/non_existant_file"
            self.file_contents_resolver.resolve()

    def test_resolving_with_file_path_non_string_type(self):
        with pytest.raises(TypeError):
            self.file_contents_resolver.argument = None
            self.file_contents_resolver.resolve()
