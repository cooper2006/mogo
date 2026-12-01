import asyncio
from types import SimpleNamespace

import pytest

from app.dsh_runtime.plugin_management import installer
from app.dsh_runtime.plugin_management.install_failure import install_error_text








def test_install_failure_preserves_package_manager_diagnostic():
    failure = {"error": {"code": "operation-error", "diagnostic": "No matching version found for sqlite@0.2.1"}}
    assert install_error_text(failure) == "operation-error: No matching version found for sqlite@0.2.1"
