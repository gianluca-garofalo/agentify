import tempfile

from agentify.probes import (
    probe_cache_key,
    cached_result,
    write_cache,
    build_probe_prompt,
)


def test_cache_key_deterministic():
    k1 = probe_cache_key("desc", "body", ["s1"], {}, "prompt")
    k2 = probe_cache_key("desc", "body", ["s1"], {}, "prompt")
    assert k1 == k2


def test_cache_key_differs():
    k1 = probe_cache_key("desc-a", "body", [], {}, "prompt")
    k2 = probe_cache_key("desc-b", "body", [], {}, "prompt")
    assert k1 != k2


def test_write_and_read_cache():
    with tempfile.TemporaryDirectory() as d:
        key = probe_cache_key("desc", "body", [], {}, "prompt")
        write_cache(d, key, {"result": "fired"})
        cached = cached_result(d, key)
        assert cached is not None
        assert cached["result"] == "fired"


def test_cache_miss():
    with tempfile.TemporaryDirectory() as d:
        assert cached_result(d, "nonexistent") is None


def test_build_probe_prompt_tier3():
    prompt = build_probe_prompt(3, "test", "", user_phrasings=["help with test"])
    assert prompt == "help with test"


def test_build_probe_prompt_tier4():
    prompt = build_probe_prompt(4, "test", "body text")
    assert "test" in prompt


def test_build_probe_prompt_default():
    prompt = build_probe_prompt(1, "test", "")
    assert prompt == "I need test"
