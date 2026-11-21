import pytest

from aek.core import Store
from aek.installation import init


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    init(root, key="sample")
    return root, Store(root)
