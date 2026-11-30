# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

import doc_exec


def test_setup_is_exported():
    assert callable(doc_exec.setup)
