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


def test_build_probe_prompt_tier1_vocabulary_wins():
    probe = build_probe_prompt(
        "commit-helper",
        "Run git commit with a generated message.",
        vocabulary=["can you save my work"],
        organic_openers=["please commit this"],
    )
    assert probe == {"prompt": "can you save my work", "tier": 1}


def test_build_probe_prompt_tier2_organic_openers():
    probe = build_probe_prompt(
        "commit-helper",
        "Run git commit with a generated message.",
        organic_openers=["please commit this"],
    )
    assert probe == {"prompt": "please commit this", "tier": 2}


def test_build_probe_prompt_tier3_body_derived():
    probe = build_probe_prompt("commit-helper", "Run git commit with a generated message.")
    assert probe["tier"] == 3
    assert probe["prompt"] == "Run git commit with a generated message"
    assert "commit-helper" not in probe["prompt"]


def test_build_probe_prompt_never_mirrors_name():
    probe = build_probe_prompt(
        "test",
        "Do the thing that test is for.",
        vocabulary=["I need help doing the thing"],
    )
    assert "test" not in probe["prompt"]


def test_build_probe_prompt_tier4_fallback_when_nothing_available():
    probe = build_probe_prompt("test", "")
    assert probe["tier"] == 4
    assert probe["prompt"]
    assert "test" not in probe["prompt"]
