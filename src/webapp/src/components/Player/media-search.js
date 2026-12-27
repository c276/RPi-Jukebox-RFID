import React, { useContext, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Button,
  Card,
  CardContent,
  CardHeader,
  Divider,
  Grid,
  TextField,
  Typography,
} from '@mui/material';

import AppSettingsContext from '../../context/appsettings/context';
import request from '../../utils/request';

const errorMessage = (error) => (
  typeof error === 'string' ? error : error?.message || String(error)
);

const MediaSearch = () => {
  const { t } = useTranslation();
  const { settings } = useContext(AppSettingsContext);
  const [query, setQuery] = useState('');
  const [spotifyUri, setSpotifyUri] = useState('');
  const [results, setResults] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const youtubeEnabled = settings.youtube_enabled !== false;
  const spotifySoloistEnabled = settings.spotify_soloist_enabled !== false;

  if (!youtubeEnabled && !spotifySoloistEnabled) return null;

  const searchYoutube = async (event) => {
    event.preventDefault();
    const searchTerm = query.trim();
    if (!searchTerm) return;
    setBusy(true);
    setError('');
    const { result, error: requestError } = await request(
      'searchYoutube',
      { query: searchTerm },
    );
    if (requestError) {
      setError(errorMessage(requestError));
      setResults([]);
    } else {
      setResults(result || []);
    }
    setBusy(false);
  };

  const playYoutube = async (item) => {
    setBusy(true);
    setError('');
    const { error: requestError } = await request('playYoutube', {
      url: item.url,
      title: item.title,
      uploader: item.uploader,
      thumbnail: item.thumbnail,
    });
    if (requestError) setError(errorMessage(requestError));
    setBusy(false);
  };

  const playSpotify = async (event) => {
    event.preventDefault();
    const value = spotifyUri.trim();
    if (!value) return;
    setBusy(true);
    setError('');
    const { error: requestError } = await request(
      'play_single',
      { song_url: value },
    );
    if (requestError) {
      setError(errorMessage(requestError));
    } else {
      setSpotifyUri('');
    }
    setBusy(false);
  };

  return (
    <Card>
      <CardHeader title={t('player.media.title')} />
      <Divider />
      <CardContent>
        <Grid container direction="column" spacing={2}>
          {youtubeEnabled && (
            <>
              <Grid item>
                <Typography variant="h6">{t('player.media.youtube.title')}</Typography>
              </Grid>
              <Grid item>
                <form onSubmit={searchYoutube}>
                  <Grid container spacing={1}>
                    <Grid item xs>
                      <TextField
                        fullWidth
                        label={t('player.media.youtube.query')}
                        value={query}
                        onChange={(event) => setQuery(event.target.value)}
                        inputProps={{ maxLength: 200 }}
                      />
                    </Grid>
                    <Grid item>
                      <Button
                        type="submit"
                        variant="contained"
                        disabled={busy || !query.trim()}
                      >
                        {t('player.media.youtube.search')}
                      </Button>
                    </Grid>
                  </Grid>
                </form>
              </Grid>
              {results.map((item) => (
                <Grid item key={item.id}>
                  <Grid container alignItems="center" spacing={2}>
                    {item.thumbnail && (
                      <Grid item>
                        <img
                          src={item.thumbnail}
                          alt=""
                          loading="lazy"
                          style={{ width: 96, maxHeight: 72, objectFit: 'cover' }}
                        />
                      </Grid>
                    )}
                    <Grid item xs>
                      <Typography>{item.title}</Typography>
                      <Typography variant="body2" color="textSecondary">
                        {item.uploader || 'YouTube'}
                      </Typography>
                    </Grid>
                    <Grid item>
                      <Button
                        variant="outlined"
                        disabled={busy}
                        onClick={() => playYoutube(item)}
                      >
                        {t('player.media.youtube.play')}
                      </Button>
                    </Grid>
                  </Grid>
                </Grid>
              ))}
            </>
          )}
          {youtubeEnabled && spotifySoloistEnabled && (
            <Grid item>
              <Divider />
            </Grid>
          )}
          {spotifySoloistEnabled && (
            <>
              <Grid item>
                <Typography variant="h6">{t('player.media.spotify.title')}</Typography>
                <Typography variant="body2" color="textSecondary">
                  {t('player.media.spotify.description')}
                </Typography>
              </Grid>
              <Grid item>
                <form onSubmit={playSpotify}>
                  <Grid container spacing={1}>
                    <Grid item xs>
                      <TextField
                        fullWidth
                        label={t('player.media.spotify.uri')}
                        value={spotifyUri}
                        onChange={(event) => setSpotifyUri(event.target.value)}
                        autoComplete="off"
                      />
                    </Grid>
                    <Grid item>
                      <Button
                        type="submit"
                        variant="contained"
                        disabled={busy || !spotifyUri.trim()}
                      >
                        {t('player.media.spotify.play')}
                      </Button>
                    </Grid>
                  </Grid>
                </form>
              </Grid>
            </>
          )}
          {error && (
            <Grid item>
              <Alert severity="error">{error}</Alert>
            </Grid>
          )}
        </Grid>
      </CardContent>
    </Card>
  );
};

export default MediaSearch;
