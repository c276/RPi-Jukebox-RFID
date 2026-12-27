from unittest.mock import Mock

import pytest

from components.playerhybrid import PlayerHybrid, PlayerHybridError


def _hybrid_with_disabled_players(monkeypatch):
    hybrid = PlayerHybrid.__new__(PlayerHybrid)
    hybrid._player_mpd = Mock()
    hybrid._player_youtube = Mock()
    hybrid._player_spotify_soloist = Mock()
    enabled_settings = {
        'youtube_enabled': False,
        'spotify_soloist_enabled': False,
    }
    monkeypatch.setattr(
        'components.playerhybrid.cfg.setndefault',
        lambda _section, key, value: enabled_settings.get(key, value),
    )
    return hybrid


def test_active_disabled_player_falls_back_to_mpd_for_status(monkeypatch):
    hybrid = _hybrid_with_disabled_players(monkeypatch)
    hybrid._current_player = hybrid._player_youtube
    hybrid._player_mpd.playerstatus.return_value = {'state': 'stop', 'source': 'mpd'}

    assert hybrid.playerstatus() == {'state': 'stop', 'source': 'mpd'}
    hybrid._player_youtube.playerstatus.assert_not_called()
    hybrid._player_spotify_soloist.playerstatus.assert_not_called()
    hybrid._player_mpd.playerstatus.assert_called_once()


@pytest.mark.parametrize(
    ('method_name', 'args', 'player_name'),
    [
        ('_play_youtube_url', ('https://www.youtube.com/watch?v=abc',), 'youtube'),
        ('_play_spotify_uri', ('spotify:track:abc',), 'spotify_soloist'),
    ],
)
def test_disabled_player_is_not_called_for_playback(
    monkeypatch, method_name, args, player_name,
):
    hybrid = _hybrid_with_disabled_players(monkeypatch)

    with pytest.raises(PlayerHybridError, match='disabled'):
        getattr(hybrid, method_name)(*args)

    player = (
        hybrid._player_youtube
        if player_name == 'youtube'
        else hybrid._player_spotify_soloist
    )
    player.play_single.assert_not_called()


@pytest.mark.parametrize(
    ('method_name', 'args', 'player_name', 'called_method'),
    [
        ('search_youtube', ('song',), 'youtube', 'search'),
        (
            'set_spotify_soloist_api_key',
            ('private-key',),
            'spotify_soloist',
            'set_api_key',
        ),
    ],
)
def test_disabled_player_is_not_called_for_search_or_configuration(
    monkeypatch, method_name, args, player_name, called_method,
):
    hybrid = _hybrid_with_disabled_players(monkeypatch)

    with pytest.raises(PlayerHybridError, match='disabled'):
        getattr(hybrid, method_name)(*args)

    player = (
        hybrid._player_youtube
        if player_name == 'youtube'
        else hybrid._player_spotify_soloist
    )
    getattr(player, called_method).assert_not_called()
