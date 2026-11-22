import pytest

from aek.core import Store
from aek.installation import init


@pytest.fixture(scope="session", autouse=True)
def isolated_user_home(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        parent = tmp_path_factory.mktemp("aek-management")
        patch.setenv("AEK_HOME", str(parent / "home"))
        yield


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    init(root, key="sample")
    return root, Store(root)
