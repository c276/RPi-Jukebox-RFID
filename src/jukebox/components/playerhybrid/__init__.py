# -*- coding: utf-8 -*-
"""
Package for interfacing with the Hybrid Music Player Daemon
"""

import logging
import subprocess
import components.player
import jukebox.cfghandler
import jukebox.plugs as plugs
import jukebox.multitimer as multitimer
import jukebox.publishing as publishing
import misc


from .playcontentcallback import PlayContentCallbacks, PlayCardState

from components.playermpd import PlayerMPD
from components.playerspotify import PlayerSpotify
from components.playeryoutube import PlayerYoutube, PlayerYoutubeError, is_youtube_url
from components.playerspotifysoloist import (
    PlayerSpotifySoloist,
    PlayerSpotifySoloistError,
    spotify_uri,
)

logger = logging.getLogger('jb.PlayerHybrid')
cfg = jukebox.cfghandler.get_handler('jukebox')


class PlayerHybridError(RuntimeError):
    pass


class PlayerHybrid:
    """Interface to Hyprid Music Player Daemon"""

    def __init__(self):
        self._player_mpd = PlayerMPD(publish_status=False)
        self._player_spotify = PlayerSpotify()
        self._player_youtube = PlayerYoutube()
        self._player_spotify_soloist = PlayerSpotifySoloist()
        self._current_player = self._player_mpd
        if self._player_is_enabled(self._player_spotify_soloist):
            try:
                self._player_spotify_soloist.start()
            except PlayerSpotifySoloistError as error:
                logger.warning('Spotify Soloist could not be started: %s', error)
        self._status_timer = multitimer.GenericEndlessTimerClass(
            'playerhybrid.status', 1, self._publish_player_status)
        self._status_timer.start()

    @property
    def current_player(self):
        if not self._player_is_enabled(self._current_player):
            self._current_player = self._player_mpd
        return self._current_player

    def _player_is_enabled(self, player):
        if player is self._player_youtube:
            return cfg.setndefault('playerhybrid', 'youtube_enabled', value=True) is True
        if player is self._player_spotify_soloist:
            return cfg.setndefault(
                'playerhybrid', 'spotify_soloist_enabled', value=True) is True
        return True

    def _require_player_enabled(self, player, name):
        if not self._player_is_enabled(player):
            raise PlayerHybridError(f'{name} playback is disabled in Settings.')

    def exit(self):
        logger.debug("Exit routine of players started")
        self._status_timer.cancel()
        if self._player_is_enabled(self._player_youtube):
            self._player_youtube.exit()
        if self._player_is_enabled(self._player_spotify_soloist):
            self._player_spotify_soloist.exit()
        self._player_spotify.exit()
        return self._player_mpd.exit()

    def connect(self):
        self.player_mpd.connect()

    def decode_repeat_mode(self):
        self._player_mpd.decode_repeat_mode()

    def decode_2nd_swipe_option(self):
        self._player_mpd.decode_2nd_swipe_option()

    def set_current_player(self, player):
        """
        Set the current player based on the player type.
        :param player: One of the active player implementations
        """
        if not self._player_is_enabled(player):
            raise PlayerHybridError('The selected player is disabled in Settings.')
        current_player = self.current_player
        if current_player != player:
            logger.debug("Switching player")
            try:
                current_player.stop()
            except PlayerSpotifySoloistError as error:
                if current_player is not self._player_spotify_soloist:
                    raise
                logger.warning('Could not pause Soloist while switching players: %s', error)
            current_player.reset_current_playback()
            self._current_player = player

    def _play_spotify_uri(self, uri):
        self._require_player_enabled(self._player_spotify_soloist, 'Spotify Soloist')
        normalized_uri = spotify_uri(uri)
        self.set_current_player(self._player_spotify_soloist)
        self._player_spotify_soloist.play_single(normalized_uri)

    def _play_youtube_url(self, url):
        self._require_player_enabled(self._player_youtube, 'YouTube')
        self.set_current_player(self._player_youtube)
        self._player_youtube.play_single(url)

    def _publish_player_status(self):
        publishing.get_publisher().send('playerstatus', self.playerstatus())

    @plugs.tag
    def search_youtube(self, query):
        self._require_player_enabled(self._player_youtube, 'YouTube')
        return self._player_youtube.search(query)

    @plugs.tag
    def play_youtube(self, url, title=None, uploader=None, thumbnail=None):
        self._require_player_enabled(self._player_youtube, 'YouTube')
        if not is_youtube_url(url):
            raise PlayerYoutubeError('Please provide a valid HTTPS YouTube URL.')
        self.set_current_player(self._player_youtube)
        self._player_youtube.play_single(url, {
            'title': title,
            'uploader': uploader,
            'thumbnail': thumbnail,
        })

    @plugs.tag
    def set_spotify_soloist_api_key(self, api_key):
        self._require_player_enabled(self._player_spotify_soloist, 'Spotify Soloist')
        return self._player_spotify_soloist.set_api_key(api_key)

    @plugs.tag
    def get_player_type_and_version(self):
        return self._player_mpd.get_player_type_and_version()

    @plugs.tag
    def update(self):
        return self._player_mpd.update()

    @plugs.tag
    def update_wait(self):
        return self._player_mpd.update_wait()

    @plugs.tag
    def play(self):
        self.current_player.play()

    @plugs.tag
    def stop(self):
        self.current_player.stop()

    @plugs.tag
    def pause(self, state: int = 1):
        self.current_player.pause(state)

    @plugs.tag
    def prev(self):
        self.current_player.prev()

    @plugs.tag
    def next(self):
        self.current_player.next()

    @plugs.tag
    def seek(self, new_time):
        self.current_player.seek(new_time)

    @plugs.tag
    def rewind(self):
        self.current_player.rewind()

    @plugs.tag
    def replay(self):
        self.current_player.replay()

    @plugs.tag
    def toggle(self):
        self.current_player.toggle()

    @plugs.tag
    def replay_if_stopped(self):
        self.current_player.replay_if_stopped()

    @plugs.tag
    def shuffle(self, option='toggle'):
        self.current_player.shuffle(option)

    @plugs.tag
    def repeat(self, option='toggle'):
        self.current_player.repeat(option)

    @plugs.tag
    def get_current_song(self, param):
        return self.current_player.get_current_song(param)

    @plugs.tag
    def map_filename_to_playlist_pos(self, filename):
        self._player_mpd.map_filename_to_playlist_pos(filename)

    @plugs.tag
    def remove(self):
        self._player_mpd.remove()

    @plugs.tag
    def move(self):
        self._player_mpd.move()

    @plugs.tag
    def play_single(self, song_url):
        logger.debug(f"Playing single song: {song_url}")
        if song_url.startswith('spotify:') or 'open.spotify.com/' in song_url:
            self._play_spotify_uri(song_url)
        elif is_youtube_url(song_url):
            self._play_youtube_url(song_url)
        else:
            self.set_current_player(self._player_mpd)
            self.current_player.play_single(song_url)

    @plugs.tag
    def resume(self):
        self.current_player.resume()

    @plugs.tag
    def fast_forward(self, seconds: float = 1):
        self.current_player.fast_forward(seconds)

    @plugs.tag
    def play_hold_jingle(self, jingle_path: str):
        """
        Play a jingle while the card is held on the reader.
        This is used to indicate that the system is waiting for a second swipe or action.
        """
        # logger.debug('Playing jingle:', jingle_path)
        self.current_player.pause()
        subprocess.run(['aplay', jingle_path])

    @plugs.tag
    def play_card(self, folder: str, recursive: bool = False):
        logger.debug(f"Playing folder: {folder}")
        if folder.startswith('spotify:') or 'open.spotify.com/' in folder:
            self._play_spotify_uri(folder)
        elif is_youtube_url(folder):
            self._play_youtube_url(folder)
        else:
            self.set_current_player(self._player_mpd)
            self.current_player.play_card(folder, recursive)

    @plugs.tag
    def get_single_coverart(self, song_url):
        if self.current_player is not self._player_mpd:
            return None
        return self._player_mpd.get_single_coverart(song_url)

    @plugs.tag
    def get_album_coverart(self, albumartist: str, album: str):
        return self._player_mpd.get_album_coverart(albumartist, album)

    @plugs.tag
    def flush_coverart_cache(self):
        return self._player_mpd.flush_coverart_cache()

    @plugs.tag
    def get_folder_content(self, folder: str):
        return self._player_mpd.get_folder_content(folder)

    @plugs.tag
    def play_folder(self, folder: str, recursive: bool = False) -> None:
        logger.debug(f"Playing folder: {folder}")
        if folder.startswith('spotify:') or 'open.spotify.com/' in folder:
            self._play_spotify_uri(folder)
        elif is_youtube_url(folder):
            self._play_youtube_url(folder)
        else:
            self.set_current_player(self._player_mpd)
            self.current_player.play_folder(folder, recursive)

    @plugs.tag
    def play_album(self, albumartist: str, album: str):
        logger.debug(f"Playing album: {album}")
        if album.startswith('spotify:') or 'open.spotify.com/' in album:
            self._play_spotify_uri(album)
        else:
            self.set_current_player(self._player_mpd)
            self.current_player.play_album(albumartist, album)

    @plugs.tag
    def queue_load(self, folder):
        self._player_mpd.queue_load(folder)

    @plugs.tag
    def playerstatus(self):
        status = dict(self.current_player.playerstatus())
        status['source'] = getattr(self.current_player, 'source', status.get('source', 'mpd'))
        if self.current_player is self._player_mpd:
            status['source'] = 'mpd'
        return status

    @plugs.tag
    def get_spotify_auth_status(self):
        return self._player_spotify.get_spotify_auth_status()

    @plugs.tag
    def begin_spotify_authorization(self):
        return self._player_spotify.begin_spotify_authorization()

    @plugs.tag
    def complete_spotify_authorization(self, code, state):
        return self._player_spotify.complete_spotify_authorization(code, state)

    @plugs.tag
    def playlistinfo(self):
        return self._player_mpd.playlistinfo()

    @plugs.tag
    def list_all_dirs(self):
        return self._player_mpd.list_all_dirs()

    @plugs.tag
    def list_albums(self):
        return self._player_mpd.list_albums()

    @plugs.tag
    def list_songs_by_artist_and_album(self, albumartist, album):
        return self._player_mpd.list_songs_by_artist_and_album(albumartist, album)

    @plugs.tag
    def get_song_by_url(self, song_url):
        return self._player_mpd.get_song_by_url(song_url)


# ---------------------------------------------------------------------------
# Plugin Initializer / Finalizer
# ---------------------------------------------------------------------------
player_ctrl: PlayerHybrid
#: Callback handler instance for play_card events.
#: - is executed when play_card function is called
#: States:
#: - See :class:`PlayCardState`
#: See :class:`PlayContentCallbacks`
play_card_callbacks: PlayContentCallbacks[PlayCardState]

selected = cfg.getn('modules', 'named', 'player')
if selected == 'playerhybrid':
    @plugs.initialize
    def initialize():
        """Initialize hybrid controller when ``modules.named.player`` selects it.

        The daemon configuration uses ``modules.named.player`` to pick the active
        player implementation.  If the value is anything other than
        ``playerhybrid`` we simply return without instantiating the controller.
        This prevents the hybrid module from activating when, for example, the
        plain MPD or Spotify player is desired, even though those modules may be
        imported indirectly.
        """
        global player_ctrl
        player_ctrl = PlayerHybrid()
        plugs.register(player_ctrl, name='ctrl')

        global play_card_callbacks
        play_card_callbacks = PlayContentCallbacks[PlayCardState]('play_card_callbacks', logger, context=None)

        # Update mpc library
        library_update = cfg.setndefault('playerhybrid', 'library', 'update_on_startup', value=True)
        if library_update:
            player_ctrl.update()

        # Check user rights on music library
        library_check_user_rights = cfg.setndefault('playerhybrid', 'library', 'check_user_rights', value=True)
        if library_check_user_rights is True:
            music_library_path = components.player.get_music_library_path()
            if music_library_path is not None:
                logger.info(f"Change user rights for {music_library_path}")
                misc.recursive_chmod(music_library_path, mode_files=0o666, mode_dirs=0o777)


    @plugs.atexit
    def atexit(**ignored_kwargs):
        global player_ctrl
        return player_ctrl.exit()
