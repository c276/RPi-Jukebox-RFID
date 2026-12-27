import base64
import hashlib
import importlib.util
import json
import os
import stat
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from jukebox.plugs import redact_sensitive_data

auth_path = Path(__file__).resolve().parents[2] / "src/jukebox/components/playerspotify/auth.py"
auth_spec = importlib.util.spec_from_file_location("spotify_auth", auth_path)
auth = importlib.util.module_from_spec(auth_spec)
auth_spec.loader.exec_module(auth)


class TokenResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.ok = 200 <= status_code < 300

    def json(self):
        return self._payload


def make_authorization(tmp_path):
    client_id_path = tmp_path / "CLIENT_ID"
    client_id_path.write_text("test-client-id", encoding="utf-8")
    manager = auth.SpotifyAuthorization(
        client_id_path=client_id_path,
        cache_path=tmp_path / "cache" / "spotify.json",
        redirect_uri="http://127.0.0.1:8888/callback",
        scope="user-read-playback-state",
    )
    return manager


def authorization_state(manager):
    authorization_url = manager.begin_authorization()["authorization_url"]
    params = parse_qs(urlsplit(authorization_url).query)
    return params, params["state"][0]


def test_begin_authorization_creates_pkce_challenge(tmp_path):
    manager = make_authorization(tmp_path)

    params, _ = authorization_state(manager)

    assert params["client_id"] == ["test-client-id"]
    assert params["code_challenge_method"] == ["S256"]
    expected_challenge = base64.urlsafe_b64encode(
        hashlib.sha256(manager._pending_authorization["verifier"].encode("ascii")).digest()
    ).rstrip(b"=").decode("ascii")
    assert params["code_challenge"] == [expected_challenge]
    assert params["state"][0]
    assert "client_secret" not in params


def test_existing_non_pkce_cache_requires_reauthorization(tmp_path):
    manager = make_authorization(tmp_path)
    manager._cache_path.parent.mkdir()
    manager._cache_path.write_text(
        json.dumps({"access_token": "old", "refresh_token": "old-refresh"}),
        encoding="utf-8",
    )

    assert manager.status() == {"status": "reauthorization_required"}


def test_complete_authorization_saves_private_token_cache(tmp_path, monkeypatch):
    manager = make_authorization(tmp_path)
    params, state = authorization_state(manager)
    posted = {}

    def post(_url, data, timeout):
        posted.update(data)
        assert timeout > 0
        return TokenResponse({
            "access_token": "access",
            "refresh_token": "refresh",
            "expires_in": 3600,
            "scope": "user-read-playback-state",
        })

    monkeypatch.setattr(auth.requests, "post", post)

    assert manager.complete_authorization("test-code", state) == {"status": "connected"}
    assert posted["code"] == "test-code"
    assert posted["code_verifier"] != params["code_challenge"][0]
    assert "client_secret" not in posted

    token_path = tmp_path / "cache" / "spotify.json"
    token = json.loads(token_path.read_text(encoding="utf-8"))
    assert token["authorization_method"] == "pkce"
    assert token["refresh_token"] == "refresh"
    assert stat.S_IMODE(os.stat(token_path).st_mode) == 0o600


def test_callback_state_must_match_before_token_exchange(tmp_path, monkeypatch):
    manager = make_authorization(tmp_path)
    _, state = authorization_state(manager)
    monkeypatch.setattr(
        auth.requests,
        "post",
        lambda *_args, **_kwargs: pytest.fail("Token exchange must not start"),
    )

    with pytest.raises(auth.SpotifyAuthError, match="state did not match"):
        manager.complete_authorization("test-code", "wrong" + state)


def test_expired_refresh_token_is_cleared_and_requires_reauthorization(tmp_path, monkeypatch):
    manager = make_authorization(tmp_path)
    _, state = authorization_state(manager)
    monkeypatch.setattr(
        auth.requests,
        "post",
        lambda *_args, **_kwargs: TokenResponse({
            "access_token": "access",
            "refresh_token": "refresh",
            "expires_in": 3600,
        }),
    )
    manager.complete_authorization("test-code", state)
    token_path = tmp_path / "cache" / "spotify.json"
    token = json.loads(token_path.read_text(encoding="utf-8"))
    token["expires_at"] = 0
    token_path.write_text(json.dumps(token), encoding="utf-8")
    monkeypatch.setattr(
        auth.requests,
        "post",
        lambda *_args, **_kwargs: TokenResponse({"error": "invalid_grant"}, 400),
    )

    with pytest.raises(auth.SpotifyReauthorizationRequired, match="expired or was revoked"):
        manager.get_access_token()
    assert not token_path.exists()


def test_refresh_preserves_lifetime_and_rotates_refresh_token(tmp_path, monkeypatch):
    manager = make_authorization(tmp_path)
    _, state = authorization_state(manager)
    monkeypatch.setattr(
        auth.requests,
        "post",
        lambda *_args, **_kwargs: TokenResponse({
            "access_token": "initial-access",
            "refresh_token": "initial-refresh",
            "expires_in": 3600,
        }),
    )
    manager.complete_authorization("test-code", state)

    token_path = tmp_path / "cache" / "spotify.json"
    token = json.loads(token_path.read_text(encoding="utf-8"))
    authorized_at = token["authorized_at"]
    token["expires_at"] = 0
    token_path.write_text(json.dumps(token), encoding="utf-8")
    monkeypatch.setattr(
        auth.requests,
        "post",
        lambda *_args, **_kwargs: TokenResponse({
            "access_token": "refreshed-access",
            "refresh_token": "rotated-refresh",
            "expires_in": 3600,
        }),
    )

    assert manager.get_access_token() == "refreshed-access"
    refreshed = json.loads(token_path.read_text(encoding="utf-8"))
    assert refreshed["refresh_token"] == "rotated-refresh"
    assert refreshed["authorized_at"] == authorized_at


def test_refresh_without_new_refresh_token_keeps_current_one(tmp_path, monkeypatch):
    manager = make_authorization(tmp_path)
    _, state = authorization_state(manager)
    monkeypatch.setattr(
        auth.requests,
        "post",
        lambda *_args, **_kwargs: TokenResponse({
            "access_token": "initial-access",
            "refresh_token": "initial-refresh",
            "expires_in": 3600,
        }),
    )
    manager.complete_authorization("test-code", state)

    token_path = tmp_path / "cache" / "spotify.json"
    token = json.loads(token_path.read_text(encoding="utf-8"))
    token["expires_at"] = 0
    token_path.write_text(json.dumps(token), encoding="utf-8")
    monkeypatch.setattr(
        auth.requests,
        "post",
        lambda *_args, **_kwargs: TokenResponse({
            "access_token": "refreshed-access",
            "expires_in": 3600,
        }),
    )

    assert manager.get_access_token() == "refreshed-access"
    refreshed = json.loads(token_path.read_text(encoding="utf-8"))
    assert refreshed["refresh_token"] == "initial-refresh"


def test_temporary_refresh_failure_preserves_token_cache(tmp_path, monkeypatch):
    manager = make_authorization(tmp_path)
    _, state = authorization_state(manager)
    monkeypatch.setattr(
        auth.requests,
        "post",
        lambda *_args, **_kwargs: TokenResponse({
            "access_token": "access",
            "refresh_token": "refresh",
            "expires_in": 3600,
        }),
    )
    manager.complete_authorization("test-code", state)
    token_path = tmp_path / "cache" / "spotify.json"
    token = json.loads(token_path.read_text(encoding="utf-8"))
    token["expires_at"] = 0
    token_path.write_text(json.dumps(token), encoding="utf-8")

    def timeout(*_args, **_kwargs):
        raise auth.requests.Timeout()

    monkeypatch.setattr(
        auth.requests,
        "post",
        timeout,
    )

    with pytest.raises(auth.SpotifyAuthError, match="Could not reach Spotify"):
        manager.get_access_token()
    assert token_path.exists()


def test_sensitive_rpc_values_are_redacted_for_logs():
    values = {
        "method": "complete_spotify_authorization",
        "kwargs": {"code": "one-time-code", "state": "csrf-state"},
        "result": {"authorization_url": "https://accounts.spotify.com/authorize?code_challenge=secret"},
    }

    redacted = redact_sensitive_data(values)

    assert redacted["kwargs"] == {"code": "<redacted>", "state": "<redacted>"}
    assert redacted["result"]["authorization_url"] == "<redacted>"
    assert redacted["method"] == values["method"]
