import asyncio
import json
import logging
import os
import re
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import websockets
import jukebox.cfghandler

logger = logging.getLogger('jb.PlayerSpotifySoloist')
cfg = jukebox.cfghandler.get_handler('jukebox')


class PlayerSpotifySoloistError(RuntimeError):
    pass


def _configured_path(value: str) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return Path(__file__).resolve().parents[2] / path


def spotify_uri(value: str) -> str:
    if not isinstance(value, str):
        raise PlayerSpotifySoloistError('Enter a Spotify URI or HTTPS Spotify link.')
    value = value.strip()
    if value.startswith('spotify:'):
        uri_parts = value.split(':')
        if len(uri_parts) == 3 and uri_parts[1] in {
            'track', 'album', 'playlist', 'artist', 'episode', 'show',
        } and re.fullmatch(r'[A-Za-z0-9]+', uri_parts[2]):
            return value
        raise PlayerSpotifySoloistError('Invalid Spotify URI.')

    parsed = urlparse(value)
    if parsed.scheme != 'https' or parsed.hostname not in {
        'open.spotify.com', 'www.open.spotify.com',
    }:
        raise PlayerSpotifySoloistError('Enter a Spotify URI or HTTPS Spotify link.')
    parts = [part for part in parsed.path.split('/') if part]
    if parts and parts[0].startswith('intl-'):
        parts = parts[1:]
    if len(parts) != 2 or parts[0] not in {
        'track', 'album', 'playlist', 'artist', 'episode', 'show',
    } or not re.fullmatch(r'[A-Za-z0-9]+', parts[1]):
        raise PlayerSpotifySoloistError('Unsupported Spotify link.')
    return f'spotify:{parts[0]}:{parts[1]}'


class PlayerSpotifySoloist:
    def __init__(self):
        self.binary = str(_configured_path(cfg.setndefault(
            'playerspotifysoloist', 'binary', value='/usr/local/bin/soloist')))
        self.data_dir = _configured_path(cfg.setndefault(
            'playerspotifysoloist', 'data_dir',
            value='../../shared/settings/spotify-soloist'))
        self.cache_dir = _configured_path(cfg.setndefault(
            'playerspotifysoloist', 'cache_dir',
            value='../../shared/settings/spotify-soloist-cache'))
        self.device_name = cfg.setndefault(
            'playerspotifysoloist', 'device_name', value='RPi-Jukebox')
        self.ws_host = cfg.setndefault(
            'playerspotifysoloist', 'websocket_host', value='127.0.0.1')
        self.ws_port = int(cfg.setndefault(
            'playerspotifysoloist', 'websocket_port', value=8765))
        self.endpoint = f'ws://{self.ws_host}:{self.ws_port}'
        self.process: Optional[subprocess.Popen] = None
        self.current_uri: Optional[str] = None
        self._state: dict[str, Any] = {}

    def start(self) -> None:
        if self.process and self.process.poll() is None:
            return
        self.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.data_dir, 0o700)
        os.chmod(self.cache_dir, 0o700)
        try:
            self.process = subprocess.Popen(
                [
                    self.binary,
                    '--device-name', self.device_name,
                    '--data-dir', str(self.data_dir),
                    '--cache-dir', str(self.cache_dir),
                    '--ws', self.endpoint.removeprefix('ws://'),
                    '--volume-normalization', 'normal',
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError as error:
            raise PlayerSpotifySoloistError(
                f'Spotify Soloist executable not found: {self.binary}'
            ) from error
        self._wait_for_service()

    def _wait_for_service(self) -> None:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise PlayerSpotifySoloistError(
                    f'Spotify Soloist exited during startup with status {self.process.returncode}.')
            try:
                with socket.create_connection((self.ws_host, self.ws_port), timeout=0.1):
                    return
            except OSError:
                time.sleep(0.1)
        self._stop_process()
        raise PlayerSpotifySoloistError('Timed out waiting for Spotify Soloist WebSocket.')

    async def _command_async(self, command: str, **fields: Any) -> dict[str, Any]:
        try:
            async with websockets.connect(
                self.endpoint, open_timeout=3, close_timeout=2,
            ) as websocket:
                initial = []
                first = json.loads(await asyncio.wait_for(websocket.recv(), timeout=3))
                initial.append(first)
                if first.get('type') == 'auth_state' and first.get('logged_in'):
                    try:
                        initial.append(json.loads(await asyncio.wait_for(
                            websocket.recv(), timeout=0.5)))
                    except asyncio.TimeoutError:
                        pass
                await websocket.send(json.dumps({
                    'type': 'command', 'command': command, **fields,
                }))
                query_events = {
                    'get_state': 'playback_state',
                    'get_auth_state': 'auth_state',
                    'get_queue': 'queue_changed',
                }
                expected = query_events.get(command, 'command_result')
                deadline = time.monotonic() + 4
                response = {}
                while time.monotonic() < deadline:
                    try:
                        event = json.loads(await asyncio.wait_for(
                            websocket.recv(), timeout=max(0.1, deadline - time.monotonic())))
                    except asyncio.TimeoutError:
                        break
                    if event.get('type') == 'error':
                        raise PlayerSpotifySoloistError(
                            event.get('message', 'Spotify Soloist returned an error.'))
                    if event.get('type') == expected:
                        response = event
                        break
                    if event.get('type') in {
                        'playback_state', 'playback_changed', 'position_sync',
                        'volume_changed', 'track_changed', 'device_changed',
                    }:
                        response = event
                if command in query_events and not response:
                    raise PlayerSpotifySoloistError(
                        f'Soloist did not respond to {command}.')
                return {'initial': initial, 'response': response}
        except PlayerSpotifySoloistError:
            raise
        except Exception as error:
            raise PlayerSpotifySoloistError(
                f'Spotify Soloist is not reachable at {self.endpoint}: {error}'
            ) from error

    def command(self, command: str, **fields: Any) -> dict[str, Any]:
        self.start()
        try:
            return asyncio.run(self._command_async(command, **fields))
        except RuntimeError as error:
            raise PlayerSpotifySoloistError(
                'Cannot run the Soloist request inside an active asyncio event loop.'
            ) from error

    def play_single(self, value: str) -> None:
        uri = spotify_uri(value)
        self.command('play', uri=uri)
        self.current_uri = uri

    def play(self) -> None:
        self.command('play')

    def resume(self) -> None:
        self.play()

    def replay_if_stopped(self) -> None:
        self.play()

    def rewind(self) -> None:
        if self.current_uri:
            self.play_single(self.current_uri)
        else:
            self.play()

    def replay(self) -> None:
        self.rewind()

    def pause(self, state: int = 1) -> None:
        self.command('pause' if state else 'play')

    def toggle(self) -> None:
        self.pause(1 if self.playerstatus().get('state') == 'play' else 0)

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.command('pause')
        self.current_uri = None
        self._state = {}

    def reset_current_playback(self) -> None:
        self.current_uri = None
        self._state = {}

    def next(self) -> None:
        self.command('skip_next')

    def prev(self) -> None:
        self.command('skip_prev')

    def seek(self, _seconds: float) -> None:
        raise PlayerSpotifySoloistError('Seeking is not supported by the Soloist integration.')

    def fast_forward(self, _seconds: float = 1) -> None:
        raise PlayerSpotifySoloistError('Seeking is not supported by the Soloist integration.')

    def get_current_song(self, _param=None) -> dict[str, Any]:
        return self.playerstatus()

    def shuffle(self, _option='toggle') -> None:
        raise PlayerSpotifySoloistError('Shuffle is not supported by the Soloist integration.')

    def repeat(self, _option='toggle') -> None:
        raise PlayerSpotifySoloistError('Repeat is not supported by the Soloist integration.')

    def set_api_key(self, api_key: str) -> dict[str, Any]:
        if not isinstance(api_key, str):
            raise PlayerSpotifySoloistError('Enter a valid Spotify Soloist API key.')
        api_key = api_key.strip()
        if not api_key or len(api_key) > 4096 or '\n' in api_key or '\r' in api_key:
            raise PlayerSpotifySoloistError('Enter a valid Spotify Soloist API key.')
        was_running = bool(self.process and self.process.poll() is None)
        if was_running:
            self._stop_process()

        self.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.data_dir, 0o700)
        try:
            result = subprocess.run(
                [self.binary, 'setup-api-key', '--data-dir', str(self.data_dir)],
                input=api_key + '\n',
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            if was_running:
                self.start()
            raise PlayerSpotifySoloistError(
                'Could not save the Soloist API key; check the binary and try again.'
            ) from error
        if result.returncode != 0:
            if was_running:
                self.start()
            raise PlayerSpotifySoloistError(
                'Soloist rejected the API key. Check the key and try again.')

        try:
            self.start()
        except PlayerSpotifySoloistError as error:
            raise PlayerSpotifySoloistError(
                'The API key was saved, but Spotify Soloist could not be restarted.'
            ) from error
        return {'ok': True, 'restarted': True}

    def _stop_process(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

    def playerstatus(self) -> dict[str, Any]:
        if not self.process:
            return {
                'source': 'spotify_soloist',
                'songid': None,
                'uri': None,
                'title': None,
                'artist': None,
                'album': None,
                'file': None,
                'cover_url': None,
                'state': 'stop',
                'elapsed': '0',
                'duration': '0',
                'logged_in': False,
            }
        process_status = self.process.poll()
        if process_status is not None:
            return {
                'source': 'spotify_soloist',
                'songid': None,
                'uri': None,
                'title': None,
                'artist': None,
                'album': None,
                'file': None,
                'cover_url': None,
                'state': 'stop',
                'elapsed': '0',
                'duration': '0',
                'logged_in': False,
                'error': f'Spotify Soloist exited with status {process_status}.',
            }
        try:
            result = self.command('get_state')
            events = result.get('initial', [])
            state = result.get('response') or next(
                (event for event in reversed(events)
                 if event.get('type') == 'playback_state'), {})
            auth = next(
                (event for event in events if event.get('type') == 'auth_state'), {})
            item = state.get('item') or {}
            decorations = item.get('decorations') or {}
            identity = decorations.get('identity') or {}
            artists = []
            for creator in decorations.get('creators') or []:
                entity_decorations = (creator.get('entity') or {}).get('decorations') or {}
                artist_identity = entity_decorations.get('identity') or {}
                if artist_identity.get('name'):
                    artists.append(artist_identity['name'])
            covers = (decorations.get('visual_identity') or {}).get('cover') or []
            cover_url = covers[0].get('url') if covers else None
            if not isinstance(cover_url, str) or urlparse(cover_url).scheme != 'https':
                cover_url = None
            position = state.get('position') or {}
            playback = decorations.get('playback') or {}
            context_decorations = (state.get('context') or {}).get('decorations') or {}
            context_identity = context_decorations.get('identity') or {}
            status = state.get('status', 'idle')
            duration = (playback.get('duration_ms') or 0) / 1000
            elapsed = (position.get('position_ms') or 0) / 1000
            track_uri = item.get('uri')
            return {
                'source': 'spotify_soloist',
                'songid': track_uri,
                'uri': track_uri,
                'title': identity.get('name'),
                'artist': ', '.join(artists),
                'album': context_identity.get('name'),
                'file': track_uri,
                'cover_url': cover_url,
                'state': 'play' if status == 'playing' else (
                    'pause' if status == 'paused' else 'stop'),
                'elapsed': str(elapsed),
                'duration': str(duration),
                'logged_in': auth.get('logged_in', bool(state)),
            }
        except PlayerSpotifySoloistError as error:
            try:
                auth_result = self.command('get_auth_state')
                auth_events = auth_result.get('initial', [])
                auth = auth_result.get('response') or next(
                    (event for event in reversed(auth_events)
                     if event.get('type') == 'auth_state'), {})
                return {
                    'source': 'spotify_soloist',
                    'songid': None,
                    'uri': None,
                    'title': None,
                    'artist': None,
                    'album': None,
                    'file': None,
                    'cover_url': None,
                    'state': 'stop',
                    'elapsed': '0',
                    'duration': '0',
                    'logged_in': auth.get('logged_in', False),
                }
            except PlayerSpotifySoloistError:
                logger.warning('Could not read Spotify Soloist status: %s', error)
            return {
                'source': 'spotify_soloist',
                'songid': None,
                'uri': None,
                'title': None,
                'artist': None,
                'album': None,
                'file': None,
                'cover_url': None,
                'state': 'stop',
                'elapsed': '0',
                'duration': '0',
                'logged_in': False,
                'error': str(error),
            }

    def exit(self) -> None:
        self._stop_process()
