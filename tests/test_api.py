"""Pure helpers of the API client (no network)."""

from __future__ import annotations

import pytest

from custom_components.opengym_to_ha.api import missing_scopes, normalize_url, url_host


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://gym.example.com/", "https://gym.example.com"),
        ("  https://gym.example.com  ", "https://gym.example.com"),
        ("https://example.com/gym/", "https://example.com/gym"),
        ("https://example.com/gym?x=1#y", "https://example.com/gym"),
        ("gym.example.com", "https://gym.example.com"),
        ("http://192.168.1.10:8080/", "http://192.168.1.10:8080"),
    ],
)
def test_normalize_url(raw: str, expected: str) -> None:
    assert normalize_url(raw) == expected


@pytest.mark.parametrize("raw", ["", "ftp://example.com", "https://"])
def test_normalize_url_rejects(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_url(raw)


def test_url_host() -> None:
    assert url_host("https://gym.example.com/base") == "gym.example.com"
    assert url_host("http://10.0.0.2:8080") == "10.0.0.2:8080"
    assert url_host("https://gym.example.com:443") == "gym.example.com"


def test_missing_scopes() -> None:
    full = {"workouts": "view", "plans": "apply", "bodyweight": "view", "measurements": "view"}
    assert missing_scopes(full) == []
    assert missing_scopes({**full, "bodyweight": "off"}) == ["bodyweight"]
    assert missing_scopes({"workouts": "view"}) == ["plans", "bodyweight", "measurements"]
    assert missing_scopes(None) == ["workouts", "plans", "bodyweight", "measurements"]
