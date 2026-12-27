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
through Spotify Soloist. YouTube search and playback use `yt-dlp` and `mpv` on
the Raspberry Pi host. Spotify Soloist runs in a Debian Trixie Docker container
so its runtime does not depend on the Raspberry Pi OS version.

For an existing installation, set `modules.named.player: playerhybrid` in
`shared/settings/jukebox.yaml`; fresh installations use the hybrid player by
default. The jukebox installer installs the YouTube runtime dependencies on
the Raspberry Pi and installs the Python WebSocket client from the repository's
`requirements.txt`:

```bash
sudo apt update
sudo apt install -y mpv curl

sudo python3 -m pip install 'yt-dlp==2025.08.11'
```
check
```bash
yt-dlp --version
mpv --version
```

### Prepare the Soloist container on the Raspberry Pi

1. Install Docker Engine and the Docker Compose plugin for the Pi's OS and CPU
   architecture using Docker's [installation guide](https://docs.docker.com/engine/install/).
   Verify that `docker compose version` works. Do not install Docker on the
   development machine as part of this setup.

2. Make a directory outside the jukebox repository for the container, binary,
   and persistent Soloist data. Copy the checked-in container recipe there:

   ```bash
   mkdir -p "$HOME/soloist-container"
   cp /path/to/RPi-Jukebox-RFID/installation/soloist/Dockerfile \
      /path/to/RPi-Jukebox-RFID/installation/soloist/.dockerignore \
      /path/to/RPi-Jukebox-RFID/installation/soloist/docker-compose.yml \
      "$HOME/soloist-container/"
   cd "$HOME/soloist-container"
   ```

   Replace `/path/to/RPi-Jukebox-RFID` with the actual checkout path.

3. Download the official Soloist release for the Pi's CPU architecture from
   Spotify's [Soloist Getting Started guide](https://developer.spotify.com/personal/documentation/soloist/tutorials/getting-started).
   The following URL is for 32-bit ARM (`armv7l`); choose the matching official
   archive for a 64-bit ARM (`aarch64`) system:

   ```bash
   curl --fail --location -o soloist.tar.gz \
     https://soloist-builds.spotifycdn.com/soloist_release_arm32.tar.gz
   mkdir extracted
   tar -xzf soloist.tar.gz -C extracted
   install -m 0755 extracted/soloist ./soloist
   rm -r extracted soloist.tar.gz
   ```

   The Soloist executable is not redistributed by this project. The Docker
   build installs its Trixie runtime libraries and copies this local binary
   into the image; `.dockerignore` keeps the persistent data and other files
   out of the build context.

4. Configure PulseAudio paths using the same Linux account that runs the
   jukebox daemon. Confirm that PulseAudio is running and that its native
   socket and cookie exist:

   ```bash
   test -S "$XDG_RUNTIME_DIR/pulse/native"
   test -f "$HOME/.config/pulse/cookie"
   printf 'PULSE_RUNTIME_DIR=%s\nPULSE_COOKIE_PATH=%s\nHOST_UID=%s\nHOST_GID=%s\n' \
     "$XDG_RUNTIME_DIR/pulse" "$HOME/.config/pulse/cookie" \
     "$(id -u)" "$(id -g)" > .env
   chmod 600 .env
   mkdir -m 700 -p soloist-data/soloist soloist-data/cache
   ```

   The container mounts the PulseAudio socket and cookie, uses host networking,
   runs as the same UID/GID as the jukebox account, and binds Soloist's
   WebSocket to `127.0.0.1:8765`. It does not publish the WebSocket on the LAN.
   If the user-level PulseAudio service needs to be available at boot, enable
   linger for this account (see the optional `loginctl enable-linger` note
   above) or arrange for the container to start after PulseAudio.

5. Build and start Soloist:

   ```bash
   docker compose build
   docker compose up -d
   docker compose ps
   docker compose logs --tail=100 soloist
   ```

   The container uses `restart: unless-stopped`; its data and cache persist in
   `soloist-data/soloist/` and `soloist-data/cache/` alongside the Compose file.

6. Allow the jukebox daemon's Linux account to use Docker. Run this while
   logged in as that account, then log out and back in (or reboot) for the new
   group membership to apply:

   ```bash
   sudo usermod -aG docker "$USER"
   ```

   Membership in the `docker` group grants root-equivalent access to the Pi.
   The jukebox uses this access only to send the API key to the configured
   Soloist container and restart it. The defaults in
   `resources/default-settings/jukebox.default.yaml` expect container name
   `soloist`, data directory `/data/soloist`, and WebSocket
   `127.0.0.1:8765`; keep these aligned with the Compose file if you customize
   it. Restart the jukebox daemon after the new group membership has applied.

7. Open **Settings → Spotify Soloist** in the jukebox webapp and paste the API
   key created in the Spotify Developer Dashboard. The backend sends it on
   stdin to `docker exec ... soloist setup-api-key`, then restarts the
   container. The command runs as the same UID/GID configured for the Soloist
   process, so the API key remains owned by the jukebox account. The key is not
   included in command arguments, jukebox settings, or the response sent to the
   browser. Soloist's private state lives in `soloist-data/soloist/`.

The Soloist settings action requires the container to be running and the
jukebox daemon account to have Docker access. Keep the webapp on a trusted LAN:
the current RPC/UI has no separate administrator authentication, and
deployments without HTTPS do not encrypt the key while it is submitted. Do not
expose the jukebox webapp or Soloist WebSocket publicly.

If playback or setup fails, inspect `docker compose logs soloist`, confirm the
PulseAudio socket mount and cookie paths in `.env`, and verify that the
container's WebSocket is listening on `127.0.0.1:8765`.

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
