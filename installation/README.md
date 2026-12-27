# Jukebox Installation Routines

## Logging - Bash Script output rules

```bash
run_and_print_lc "Run a command and log its output to both console and logfile"
print_lc         "This message will be logged to both console and logfile"
print_c          "This message will only be logged to the console"
log              "This message will only be logged to the logfile"
clear_c          "Clears the console screen"
```

[Learn more about bash script outputs](https://stackoverflow.com/questions/18460186/writing-outputs-to-log-file-and-console)

## Installation

[Install Phoniebox software](../documentation/builders/installation.md#install-phoniebox-software)

[Install Spotify]
For now, just manual installation.

Download binary

```bash
sudo apt install curl unzip -y
curl -LO https://github.com/Spotifyd/spotifyd/releases/latest/download/spotifyd-linux-armv7-slim.tar.gz
tar -xzf spotifyd-linux-armv7-slim.tar.gz
sudo mv spotifyd /usr/local/bin/
```

Configure

```bash
cp ~/RPi-Jukebox-RFID/resources/default-settings/spotifyd.conf ~/RPi-Jukebox-RFID/shared/settings/spotifyd.conf
mkdir -p ~/.config/spotifyd
 echo "spotify-user" > ~/.config/spotifyd/spotify_username # NOTE: leading space to remove command from command history!
 echo "spotify-password" > ~/.config/spotifyd/spotify_password # NOTE: leading space to remove command from command history!
printf '%s\n' 'YOUR_SPOTIFY_DEVELOPER_APP_CLIENT_ID' > ~/.config/spotifyd/CLIENT_ID
chmod 600 ~/.config/spotifyd/CLIENT_ID
sudo cp ~/RPi-Jukebox-RFID/resources/default-services/spotifyd.service usr/lib/systemd/user/spotifyd.service
sudo nano usr/lib/systemd/user/spotifyd.service # check if the config path is correct!
```

The Spotify Web API integration uses Authorization Code with PKCE. Do not create or copy a Client Secret to the jukebox. In the Spotify Developer Dashboard, register the exact redirect URI `http://127.0.0.1:8888/callback` for the app. The app owner is automatically allowed and does not need to be added under User Management; the owner must meet Spotify's current Development Mode requirements, including Premium. Then open the jukebox Web UI's **Settings → Spotify**, authorize using the Spotify account that owns the developer app, and paste the complete redirect URL back into the form. Access tokens refresh automatically; Spotify may require a new authorization after six months.

The Spotify Web API account and the `spotifyd` account must match so the Web API can control the jukebox's Spotify Connect device. Keep the existing `spotifyd` username/password files separate from the Web API Client ID and token cache.

Enable and start user service

```bash
systemctl --user daemon-reexec
systemctl --user daemon-reload
systemctl --user enable spotifyd
systemctl --user start spotifyd
```

Optional: enable linger for current user

```bash
sudo loginctl enable-linger $USER
```

NOTE: may cause shutdown issues as user services are not stopped properly with linger enabled.
Disable with

```bash
sudo loginctl disable-linger $USER
```

Check with

```bash
journalctl -u spotifyd -f
```

or

```bash
systemctl --user status spotifyd
```

## YouTube and Spotify Soloist players

The jukebox hybrid player can play local MPD tracks, YouTube audio, and Spotify
through Spotify Soloist. YouTube search and playback use `yt-dlp` and `mpv`;
Soloist is started and restarted by the jukebox daemon as a native child
process. No media-player containers are used.

For an existing installation, set `modules.named.player: playerhybrid` in
`shared/settings/jukebox.yaml`; fresh installations use the hybrid player by
default. The jukebox installer installs the YouTube runtime dependencies on
the Raspberry Pi and installs the Python WebSocket client from the repository's
`requirements.txt`:

```bash
sudo apt update
sudo apt install -y mpv yt-dlp
```

Install the Soloist binary separately because Spotify does not permit this
project to redistribute it:

1. Download the Linux build for the Pi's architecture from Spotify's official
   [Soloist Getting Started guide](https://developer.spotify.com/personal/documentation/soloist/tutorials/getting-started).
2. Install the executable at `/usr/local/bin/soloist` and make it executable:

   ```bash
   sudo install -m 0755 /path/to/downloaded/soloist /usr/local/bin/soloist
   ```

3. Open **Settings → Spotify Soloist** in the jukebox webapp and paste the API
   key created in the Spotify Developer Dashboard. The backend pipes the key
   to `soloist setup-api-key` on stdin; it is not saved in jukebox settings or
   returned to the browser. Soloist's private state is stored in
   `shared/settings/spotify-soloist/`.

The Soloist settings action restarts the player automatically. Keep the
webapp on a trusted LAN: the current RPC/UI has no separate administrator
authentication, and deployments without HTTPS do not encrypt the key while it
is submitted. Do not expose the jukebox webapp or Soloist WebSocket publicly.

[Enable logfile for jukebox]
Copy service and timer files

```bash
sudo cp resources/default-services/jukebox-log-export.service ~/.config/systemd/user/.
sudo cp resources/default-services/jukebox-log-export.timer ~/.config/systemd/user/.
```

Enable deamon & start timer

```bash
systemctl --user daemon-reload
systemctl --user enable --now jukebox-log-export.timer
```

[Battery monitor]
with ina219

```bash
sudo cp /home/pi/RPi-Jukebox-RFID/resources/default-services/battery-monitor.service /etc/systemd/system/battery-monitor.service

sudo systemctl enable battery-monitor.service
sudo systemctl start battery-monitor.service
```
