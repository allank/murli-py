import pytest
from murli._core.profiles import Profile, ProfileStore, load_profile_store, profile_path


def test_profile_store_set_and_get():
    store = ProfileStore()
    store.set("prod", Profile(flags={"env": "production", "region": "us-east-1"}))
    p = store.get("prod")
    assert p is not None
    assert p.flags["env"] == "production"


def test_profile_store_get_missing_returns_none():
    store = ProfileStore()
    assert store.get("missing") is None


def test_profile_store_delete():
    store = ProfileStore()
    store.set("prod", Profile(flags={"env": "production"}))
    store.delete("prod")
    assert store.get("prod") is None


def test_profile_store_set_default():
    store = ProfileStore()
    store.set("prod", Profile(flags={}))
    store.set_default("prod")
    assert store.default == "prod"


def test_profile_store_set_default_raises_if_missing():
    store = ProfileStore()
    with pytest.raises(KeyError):
        store.set_default("nonexistent")


def test_profile_store_delete_clears_default():
    store = ProfileStore()
    store.set("prod", Profile(flags={}))
    store.set_default("prod")
    store.delete("prod")
    assert store.default == ""


def test_profile_store_names():
    store = ProfileStore()
    store.set("prod", Profile(flags={}))
    store.set("staging", Profile(flags={}))
    assert set(store.names()) == {"prod", "staging"}


def test_profile_store_save_and_load(tmp_profile_dir):
    store = ProfileStore()
    store.set("prod", Profile(flags={"env": "production"}))
    store.set_default("prod")
    store.save("mytool")

    loaded = load_profile_store("mytool")
    assert loaded.default == "prod"
    p = loaded.get("prod")
    assert p is not None
    assert p.flags["env"] == "production"


def test_load_profile_store_nonexistent_returns_empty(tmp_profile_dir):
    store = load_profile_store("no-such-tool")
    assert store.names() == []
    assert store.default == ""


def test_profile_path_uses_tool_name(tmp_profile_dir):
    path = profile_path("mytool")
    assert "mytool" in str(path)
    assert path.name == "profiles.json"
