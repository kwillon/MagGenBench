import pytest

from tests.fixtures import REPO_ROOT


@pytest.fixture
def analysis_script_path(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO_ROOT / "scripts/analysis"))
