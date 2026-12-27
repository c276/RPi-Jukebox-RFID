import json
import logging
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import jukebox.cfghandler

logger = logging.getLogger('jb.PlayerYoutube')
cfg = jukebox.cfghandler.get_handler('jukebox')


class PlayerYoutubeError(RuntimeError):
    pass


def _configured_path(value: str) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return Path(__file__).resolve().parents[2] / path


def is_youtube_url(value: str) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme == 'https' and parsed.hostname in {
        'youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtu.be',
    }


def is_youtube_thumbnail(value: Optional[str]) -> bool:
    if not isinstance(value, str) or not value:
        return False
    parsed = urlparse(value)
    if parsed.scheme != 'https' or not parsed.hostname:
        return False
    return parsed.hostname == 'i.ytimg.com' or parsed.hostname.endswith(
        ('.ytimg.com', '.ggpht.com', '.googleusercontent.com'))


class PlayerYoutube:
    def __init__(self):
        self.mpv_bin = cfg.setndefault(
            'playeryoutube', 'mpv_bin', value='/usr/bin/mpv')
        self.ytdlp_bin = cfg.setndefault(
            'playeryoutube', 'yt_dlp_bin', value='/usr/bin/yt-dlp')
        socket_path = cfg.setndefault(
            'playeryoutube', 'mpv_socket',
            value='../../shared/settings/mpv-youtube.sock')
        self.socket_path = str(_configured_path(socket_path))
        self.process: Optional[subprocess.Popen] = None
        self._request_id = 0
        self._metadata: dict[str, Any] = {}
        self.current_url: Optional[str] = None

    def search(self, query: str, limit: int = 12) -> list[dict[str, Any]]:
        if not isinstance(query, str):
            raise PlayerYoutubeError('YouTube search query must be text.')
        query = query.strip()
        if not query or len(query) > 200:
            raise PlayerYoutubeError('YouTube search query must be between 1 and 200 characters.')
        binary = shutil.which(self.ytdlp_bin)
        if not binary and Path(self.ytdlp_bin).is_file():
            binary = self.ytdlp_bin
        if not binary:
            raise PlayerYoutubeError(f'yt-dlp executable not found: {self.ytdlp_bin}')

        bounded_limit = max(1, min(limit, 20))
        try:
            result = subprocess.run(
                [
                    binary, '--dump-single-json', '--flat-playlist', '--no-warnings',
                    f'ytsearch{bounded_limit}:{query}',
                ],
                capture_output=True,
                text=True,
                timeout=45,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise PlayerYoutubeError('YouTube search timed out.') from error
        except OSError as error:
            raise PlayerYoutubeError(f'Could not run yt-dlp: {error}') from error
        if result.returncode != 0:
            raise PlayerYoutubeError((result.stderr or 'yt-dlp search failed')[-1000:])
        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as error:
            raise PlayerYoutubeError('yt-dlp returned invalid search results.') from error

        items = []
        for entry in data.get('entries') or []:
            if not entry:
                continue
            video_id = entry.get('id')
            url = entry.get('webpage_url') or (
                f'https://www.youtube.com/watch?v={video_id}' if video_id else None
            )
            if not url or not is_youtube_url(url):
                continue
            items.append({
                'id': video_id or url,
                'title': entry.get('title') or 'Untitled video',
                'url': url,
                'thumbnail': entry.get('thumbnail'),
                'duration': entry.get('duration'),
                'uploader': entry.get('uploader') or entry.get('channel') or '',
            })
        return items

    def start(self) -> None:
        if self.process and self.process.poll() is None and Path(self.socket_path).exists():
            return
        Path(self.socket_path).parent.mkdir(parents=True, exist_ok=True)
        Path(self.socket_path).unlink(missing_ok=True)
        try:
            self.process = subprocess.Popen(
                [
                    self.mpv_bin, '--no-video', '--idle=yes', '--force-window=no',
                    '--terminal=no', '--ytdl-format=bestaudio/best',
                    '--ao=pulse', f'--input-ipc-server={self.socket_path}',
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError as error:
            raise PlayerYoutubeError(f'mpv executable not found: {self.mpv_bin}') from error

        for _ in range(80):
            if Path(self.socket_path).exists():
                return
            if self.process.poll() is not None:
                raise PlayerYoutubeError('mpv exited during startup; check its installation and audio output.')
            time.sleep(0.1)
        self._stop_process()
        raise PlayerYoutubeError('Timed out waiting for mpv IPC socket.')

    def _request(self, command: list[Any], timeout: float = 2.0) -> dict[str, Any]:
        self.start()
        self._request_id += 1
        request_id = self._request_id
        payload = json.dumps({
            'command': command,
            'request_id': request_id,
        }) + '\n'
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(timeout)
            connection.connect(self.socket_path)
            connection.sendall(payload.encode())
            stream = connection.makefile('r', encoding='utf-8')
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                line = stream.readline()
                if not line:
                    break
                try:
                    response = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if response.get('request_id') == request_id:
                    if response.get('error') != 'success':
                        raise PlayerYoutubeError(f"mpv command failed: {response.get('error')}")
                    return response
        raise PlayerYoutubeError('mpv did not respond to the command.')

    def command(self, *args: Any) -> dict[str, Any]:
        return self._request(list(args))

    def play_single(self, url: str, metadata: Optional[dict[str, Any]] = None) -> None:
        if not is_youtube_url(url):
            raise PlayerYoutubeError('Please provide a valid HTTPS YouTube URL.')
        metadata = metadata or {}
        thumbnail = metadata.get('thumbnail')
        self._metadata = {
            'title': str(metadata.get('title') or '')[:500],
            'uploader': str(metadata.get('uploader') or '')[:200],
            'thumbnail': thumbnail if is_youtube_thumbnail(thumbnail) else None,
        }
        self.current_url = url
        self.command('loadfile', url, 'replace')

    def play(self) -> None:
        self.command('set_property', 'pause', False)

    def resume(self) -> None:
        self.play()

    def replay_if_stopped(self) -> None:
        if self.playerstatus().get('state') == 'stop' and self.current_url:
            self.replay()
        else:
            self.play()

    def rewind(self) -> None:
        if self.current_url:
            if self.playerstatus().get('state') == 'stop':
                self.replay()
            else:
                self.command('seek', 0, 'absolute')

    def replay(self) -> None:
        if self.current_url:
            self.play_single(self.current_url, self._metadata)
        else:
            self.play()

    def pause(self, state: int = 1) -> None:
        self.command('set_property', 'pause', bool(state))

    def toggle(self) -> None:
        self.command('cycle', 'pause')

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.command('stop')

    def reset_current_playback(self) -> None:
        self._metadata = {}
        self.current_url = None

    def seek(self, seconds: float) -> None:
        self.command('seek', max(0, float(seconds)), 'absolute')

    def fast_forward(self, seconds: float = 1) -> None:
        current = float(self.playerstatus().get('elapsed') or 0)
        self.seek(current + seconds)

    def get_current_song(self, _param=None) -> dict[str, Any]:
        return self.playerstatus()

    def next(self) -> None:
        raise PlayerYoutubeError('YouTube playback currently supports one selected result at a time.')

    def prev(self) -> None:
        raise PlayerYoutubeError('YouTube playback currently supports one selected result at a time.')

    def shuffle(self, _option='toggle') -> None:
        raise PlayerYoutubeError('Shuffle is not supported for a single YouTube result.')

    def repeat(self, _option='toggle') -> None:
        raise PlayerYoutubeError('Repeat is not supported for a single YouTube result.')

    def playerstatus(self) -> dict[str, Any]:
        base = {
            'source': 'youtube',
            'songid': None,
            'title': None,
            'artist': None,
            'album': None,
            'file': None,
            'cover_url': None,
            'state': 'stop',
            'elapsed': '0',
            'duration': '0',
        }
        if not self.process or self.process.poll() is not None:
            return base
        try:
            properties = {
                name: self._request(['get_property', name]).get('data')
                for name in (
                    'media-title', 'path', 'pause', 'time-pos', 'duration', 'idle-active',
                )
            }
        except (OSError, PlayerYoutubeError, TimeoutError) as error:
            logger.warning('Could not read mpv status: %s', error)
            return base

        path = properties.get('path')
        if not path or properties.get('idle-active'):
            return base
        duration = properties.get('duration') or 0
        elapsed = properties.get('time-pos') or 0
        return {
            **base,
            'songid': path,
            'title': self._metadata.get('title') or properties.get('media-title') or path,
            'artist': self._metadata.get('uploader') or 'YouTube',
            'file': path,
            'cover_url': self._metadata.get('thumbnail'),
            'state': 'pause' if properties.get('pause') else 'play',
            'elapsed': str(elapsed),
            'duration': str(duration),
        }

    def exit(self) -> None:
        self._stop_process()
        Path(self.socket_path).unlink(missing_ok=True)

    def _stop_process(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
