import json
from types import SimpleNamespace

import pytest

from components.playerspotifysoloist import (
    PlayerSpotifySoloist,
    PlayerSpotifySoloistError,
    spotify_uri,
)
from components.playeryoutube import PlayerYoutube, is_youtube_url
from jukebox.plugs import redact_sensitive_data


def test_spotify_uri_accepts_uris_and_links():
    assert spotify_uri('spotify:track:abc123') == 'spotify:track:abc123'
    assert spotify_uri(
        'https://open.spotify.com/intl-de/playlist/abc123?si=example'
    ) == 'spotify:playlist:abc123'


@pytest.mark.parametrize('value', [
    'http://open.spotify.com/track/abc123',
    'https://example.com/track/abc123',
    'https://open.spotify.com/invalid/abc123',
    'https://open.spotify.com/track/not-valid!',
    'spotify:track:',
])
def test_spotify_uri_rejects_unsupported_values(value):
    with pytest.raises(PlayerSpotifySoloistError):
        spotify_uri(value)


def test_youtube_url_validator_rejects_non_youtube_hosts():
    assert is_youtube_url('https://youtu.be/video-id')
    assert is_youtube_url('https://www.youtube.com/watch?v=video-id')
    assert not is_youtube_url('https://youtube.example/watch?v=video-id')
    assert not is_youtube_url('http://youtube.com/watch?v=video-id')


def test_youtube_search_parses_flat_results(monkeypatch):
    player = PlayerYoutube.__new__(PlayerYoutube)
    player.ytdlp_bin = 'yt-dlp'
    monkeypatch.setattr('components.playeryoutube.shutil.which', lambda _binary: '/usr/bin/yt-dlp')
    monkeypatch.setattr(
        'components.playeryoutube.subprocess.run',
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                'entries': [{
                    'id': 'video-id',
                    'title': 'A song',
                    'uploader': 'An artist',
                    'duration': 120,
                    'thumbnail': 'https://i.ytimg.com/vi/video-id/default.jpg',
                }],
            }),
            stderr='',
        ),
    )

    items = player.search('a song')

    assert items == [{
        'id': 'video-id',
        'title': 'A song',
        'url': 'https://www.youtube.com/watch?v=video-id',
        'thumbnail': 'https://i.ytimg.com/vi/video-id/default.jpg',
        'duration': 120,
        'uploader': 'An artist',
    }]


def test_soloist_key_is_piped_and_not_returned(monkeypatch):
    player = PlayerSpotifySoloist.__new__(PlayerSpotifySoloist)
    player.docker_bin = '/usr/bin/docker'
    player.container_name = 'soloist'
    player.container_data_dir = '/data/soloist'
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    monkeypatch.setattr(player, 'start', lambda: None)
    monkeypatch.setattr(player, '_wait_for_service', lambda **_kwargs: None)
    monkeypatch.setattr('components.playerspotifysoloist.subprocess.run', run)

    result = player.set_api_key('private-test-key')

    assert result == {'ok': True, 'restarted': True}
    assert calls[0][1]['input'] == 'private-test-key\n'
    assert calls[0][0] == [
        '/usr/bin/docker', 'exec', '-i', 'soloist', 'soloist',
        'setup-api-key', '--data-dir', '/data/soloist',
    ]
    assert calls[1][0] == ['/usr/bin/docker', 'restart', 'soloist']
    assert all('private-test-key' not in args for args, _kwargs in calls)


def test_soloist_key_errors_do_not_echo_secret(monkeypatch):
    player = PlayerSpotifySoloist.__new__(PlayerSpotifySoloist)
    player.docker_bin = '/usr/bin/docker'
    player.container_name = 'soloist'
    player.container_data_dir = '/data/soloist'
    monkeypatch.setattr(player, 'start', lambda: None)
    secret = 'private-test-key'
    monkeypatch.setattr(
        'components.playerspotifysoloist.subprocess.run',
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=1, stdout='', stderr=secret,
        ),
    )

    with pytest.raises(PlayerSpotifySoloistError) as error:
        player.set_api_key(secret)

    assert secret not in str(error.value)


def test_soloist_key_rejects_multiline_input():
    player = PlayerSpotifySoloist.__new__(PlayerSpotifySoloist)

    with pytest.raises(PlayerSpotifySoloistError):
        player.set_api_key('line one\nline two')


def test_soloist_status_maps_current_track_and_position():
    player = PlayerSpotifySoloist.__new__(PlayerSpotifySoloist)
    player.command = lambda _command: {
        'initial': [{'type': 'auth_state', 'logged_in': True}],
        'response': {
            'item': {
                'uri': 'spotify:track:abc123',
                'decorations': {
                    'identity': {'name': 'A song'},
                    'creators': [{
                        'entity': {'decorations': {'identity': {'name': 'An artist'}}},
                    }],
                    'visual_identity': {
                        'cover': [{'url': 'https://i.scdn.co/image/cover'}],
                    },
                    'playback': {'duration_ms': 180000},
                },
            },
            'position': {'position_ms': 12000},
            'status': 'playing',
            'context': {'decorations': {'identity': {'name': 'A playlist'}}},
        },
    }

    status = player.playerstatus()

    assert status['source'] == 'spotify_soloist'
    assert status['uri'] == 'spotify:track:abc123'
    assert status['title'] == 'A song'
    assert status['artist'] == 'An artist'
    assert status['elapsed'] == '12.0'
    assert status['duration'] == '180.0'
    assert status['cover_url'] == 'https://i.scdn.co/image/cover'


def test_soloist_api_key_is_redacted_from_rpc_logs():
    assert redact_sensitive_data({'api_key': 'private-test-key'}) == {
        'api_key': '<redacted>',
    }
