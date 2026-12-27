import base64
import hashlib
import hmac
import json
import os
import secrets
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

import requests

AUTHORIZATION_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
TOKEN_EXPIRY_MARGIN = 60
REFRESH_TOKEN_LIFETIME = 180 * 24 * 60 * 60
AUTHORIZATION_TIMEOUT = 10 * 60


class SpotifyAuthError(Exception):
    """Base exception for Spotify authorization failures."""


class SpotifyReauthorizationRequired(SpotifyAuthError):
    """Raised when Spotify requires the user to authorize again."""


class SpotifyAuthConfigurationError(SpotifyAuthError):
    """Raised when Spotify app configuration prevents authorization."""


class SpotifyAuthorization:
    def __init__(self, client_id_path, cache_path, redirect_uri, scope):
        self._client_id_path = Path(client_id_path)
        self._cache_path = Path(cache_path)
        self._redirect_uri = redirect_uri
        self._scope = scope
        self._lock = threading.RLock()
        self._pending_authorization = None

    def _client_id(self):
        try:
            client_id = self._client_id_path.read_text(encoding="utf-8").strip()
        except OSError as error:
            raise SpotifyAuthConfigurationError(
                f"Spotify Client ID is not readable at {self._client_id_path}."
            ) from error
        if not client_id:
            raise SpotifyAuthConfigurationError("Spotify Client ID is empty.")
        return client_id

    def begin_authorization(self):
        client_id = self._client_id()
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode("ascii")).digest()
        ).rstrip(b"=").decode("ascii")
        state = secrets.token_urlsafe(32)
        created_at = time.time()
        with self._lock:
            self._pending_authorization = {
                "verifier": verifier,
                "state": state,
                "created_at": created_at,
            }

        params = {
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": self._redirect_uri,
            "scope": self._scope,
            "state": state,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
        }
        return {
            "authorization_url": f"{AUTHORIZATION_URL}?{urlencode(params)}",
            "redirect_uri": self._redirect_uri,
        }

    def complete_authorization(self, code, returned_state):
        with self._lock:
            pending = self._pending_authorization
            if not pending:
                raise SpotifyReauthorizationRequired(
                    "Start a new Spotify authorization from Settings and try again."
                )
            if time.time() - pending["created_at"] > AUTHORIZATION_TIMEOUT:
                self._pending_authorization = None
                raise SpotifyReauthorizationRequired(
                    "The Spotify authorization request expired. Start again from Settings."
                )
            if (
                not isinstance(returned_state, str)
                or not hmac.compare_digest(returned_state, pending["state"])
            ):
                raise SpotifyAuthError(
                    "Spotify authorization state did not match. Start authorization again."
                )
            if not isinstance(code, str) or not code.strip():
                raise SpotifyAuthError("The Spotify redirect URL does not contain an authorization code.")

            self._pending_authorization = None
            verifier = pending["verifier"]

        token_response = self._post_token({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self._redirect_uri,
            "client_id": self._client_id(),
            "code_verifier": verifier,
        })
        if not token_response.get("refresh_token"):
            raise SpotifyAuthError("Spotify did not return a refresh token. Please authorize again.")

        now = time.time()
        token_info = {
            "authorization_method": "pkce",
            "access_token": token_response["access_token"],
            "refresh_token": token_response["refresh_token"],
            "expires_at": now + token_response["expires_in"],
            "authorized_at": now,
            "scope": token_response.get("scope", ""),
            "token_type": token_response.get("token_type", "Bearer"),
        }
        self._save_tokens(token_info)
        return {"status": "connected"}

    def get_access_token(self, force_refresh=False):
        with self._lock:
            token_info = self._load_tokens()
            if not token_info or token_info.get("authorization_method") != "pkce":
                raise SpotifyReauthorizationRequired(
                    "Connect Spotify from Settings to authorize this jukebox."
                )

            authorized_at = token_info.get("authorized_at")
            if authorized_at is not None and time.time() >= authorized_at + REFRESH_TOKEN_LIFETIME:
                self._clear_tokens()
                raise SpotifyReauthorizationRequired(
                    "Spotify authorization expired. Reconnect Spotify from Settings."
                )

            if (
                not force_refresh
                and token_info.get("expires_at", 0) > time.time() + TOKEN_EXPIRY_MARGIN
            ):
                return token_info["access_token"]

            refresh_token = token_info.get("refresh_token")
            if not refresh_token:
                self._clear_tokens()
                raise SpotifyReauthorizationRequired(
                    "Spotify authorization is incomplete. Reconnect Spotify from Settings."
                )

            try:
                refreshed = self._post_token({
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                    "client_id": self._client_id(),
                })
            except SpotifyReauthorizationRequired:
                self._clear_tokens()
                raise

            now = time.time()
            token_info.update({
                "access_token": refreshed["access_token"],
                "expires_at": now + refreshed["expires_in"],
                "scope": refreshed.get("scope", token_info.get("scope", "")),
                "token_type": refreshed.get("token_type", "Bearer"),
            })
            if refreshed.get("refresh_token"):
                token_info["refresh_token"] = refreshed["refresh_token"]
            self._save_tokens(token_info)
            return token_info["access_token"]

    def status(self):
        token_info = self._load_tokens()
        if not token_info:
            return {"status": "not_connected"}
        if token_info.get("authorization_method") != "pkce":
            return {"status": "reauthorization_required"}
        try:
            self.get_access_token()
        except SpotifyReauthorizationRequired:
            return {"status": "reauthorization_required"}
        return {
            "status": "connected",
            "refresh_expires_at": token_info.get("authorized_at", 0) + REFRESH_TOKEN_LIFETIME,
        }

    def has_authorization(self):
        token_info = self._load_tokens()
        return bool(
            token_info
            and token_info.get("authorization_method") == "pkce"
            and token_info.get("refresh_token")
        )

    def _post_token(self, data):
        try:
            response = requests.post(TOKEN_URL, data=data, timeout=15)
        except requests.RequestException as error:
            raise SpotifyAuthError("Could not reach Spotify's token service. Try again later.") from error

        try:
            payload = response.json()
        except ValueError as error:
            raise SpotifyAuthError("Spotify returned an unreadable token response.") from error

        if not response.ok:
            error_code = payload.get("error") if isinstance(payload, dict) else None
            if error_code == "invalid_grant":
                raise SpotifyReauthorizationRequired(
                    "Spotify authorization expired or was revoked. Reconnect Spotify from Settings."
                )
            if error_code == "invalid_client":
                raise SpotifyAuthConfigurationError(
                    "Spotify rejected the Client ID. Check the configured developer app."
                )
            raise SpotifyAuthError(f"Spotify token request failed with HTTP {response.status_code}.")

        if not isinstance(payload, dict):
            raise SpotifyAuthError("Spotify returned an invalid token response.")
        expires_in = payload.get("expires_in")
        if (
            not payload.get("access_token")
            or isinstance(expires_in, bool)
            or not isinstance(expires_in, (int, float))
            or expires_in <= 0
        ):
            raise SpotifyAuthError("Spotify returned an incomplete token response.")
        return payload

    def _load_tokens(self):
        try:
            with self._cache_path.open(encoding="utf-8") as token_file:
                token_info = json.load(token_file)
            os.chmod(self._cache_path, 0o600)
        except FileNotFoundError:
            return None
        except (OSError, json.JSONDecodeError) as error:
            raise SpotifyAuthConfigurationError(
                f"Could not read Spotify token cache at {self._cache_path}."
            ) from error
        if not isinstance(token_info, dict):
            raise SpotifyAuthConfigurationError("Spotify token cache has an invalid format.")
        if token_info.get("authorization_method") == "pkce" and (
            not isinstance(token_info.get("access_token"), str)
            or not isinstance(token_info.get("refresh_token"), str)
            or not isinstance(token_info.get("expires_at"), (int, float))
            or not isinstance(token_info.get("authorized_at"), (int, float))
        ):
            raise SpotifyAuthConfigurationError("Spotify token cache has an invalid format.")
        return token_info

    def _save_tokens(self, token_info):
        self._cache_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        descriptor, temporary_path = tempfile.mkstemp(
            prefix=f".{self._cache_path.name}.",
            dir=self._cache_path.parent,
        )
        try:
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as token_file:
                json.dump(token_info, token_file)
                token_file.flush()
                os.fsync(token_file.fileno())
            os.replace(temporary_path, self._cache_path)
        finally:
            try:
                os.unlink(temporary_path)
            except FileNotFoundError:
                pass

    def _clear_tokens(self):
        try:
            self._cache_path.unlink()
        except FileNotFoundError:
            pass
