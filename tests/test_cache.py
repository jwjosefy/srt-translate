from srt_translate.cache import Cache, make_key

BASE = dict(schema=1, system="abc", model="claude-haiku-5-5", source="en", target="pt-BR",
            cues=[[0, "Hi"]], before=[], after=["Bye"], glossary={}, context="")


def test_key_is_stable_and_order_independent():
    assert make_key(**BASE) == make_key(**dict(reversed(list(BASE.items()))))


def test_key_changes_with_every_component():
    changes = dict(schema=2, system="xyz", model="haiku", source="es", target="fr",
                   cues=[[0, "Hello"]], before=["x"], after=[], glossary={"A": "B"}, context="film")
    base = make_key(**BASE)
    for k, v in changes.items():
        assert make_key(**{**BASE, k: v}) != base, k


def test_put_get_roundtrip(tmp_path):
    c = Cache(tmp_path / "c")
    key = make_key(**BASE)
    assert c.get(key) == {}
    c.put(key, {3: "Olá ♪", 1: "Tchau"})
    assert c.get(key) == {1: "Tchau", 3: "Olá ♪"}
    assert Cache(tmp_path / "c").get(key) == {1: "Tchau", 3: "Olá ♪"}  # persiste (resume)


def test_disabled_cache(tmp_path):
    c = Cache(None)
    c.put("k", {0: "x"})
    assert c.get("k") == {} and not c.enabled


def test_corrupt_entry_is_ignored(tmp_path):
    c = Cache(tmp_path)
    key = make_key(**BASE)
    c.put(key, {0: "x"})
    c._path(key).write_text("{not json", encoding="utf-8")
    assert c.get(key) == {}


def test_clear(tmp_path):
    c = Cache(tmp_path / "c")
    key = make_key(**BASE)
    c.put(key, {0: "x"})
    c.clear()
    assert c.get(key) == {}
