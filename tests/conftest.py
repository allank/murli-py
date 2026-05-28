import pytest
from io import StringIO
from murli._core.writer import Writer, OutputFormat


@pytest.fixture
def text_writer():
    out, err = StringIO(), StringIO()
    return Writer(stdout=out, stderr=err, output_format=OutputFormat.TEXT), out, err


@pytest.fixture
def agent_writer():
    out, err = StringIO(), StringIO()
    return Writer(stdout=out, stderr=err, agent_mode=True), out, err


@pytest.fixture
def tmp_profile_dir(tmp_path, monkeypatch):
    import platformdirs
    monkeypatch.setattr(platformdirs, "user_config_dir", lambda name, *a, **kw: str(tmp_path / name))
    return tmp_path
