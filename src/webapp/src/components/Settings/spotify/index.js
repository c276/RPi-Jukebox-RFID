import React, { useCallback, useEffect, useState } from 'react';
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

import request from '../../../utils/request';

const errorMessage = (error) => (
  typeof error === 'string' ? error : error?.message || String(error)
);

const SpotifySettings = () => {
  const { t } = useTranslation();
  const [status, setStatus] = useState('loading');
  const [authorizationUrl, setAuthorizationUrl] = useState('');
  const [expectedRedirectUri, setExpectedRedirectUri] = useState('');
  const [redirectUrl, setRedirectUrl] = useState('');
  const [soloistApiKey, setSoloistApiKey] = useState('');
  const [soloistSuccess, setSoloistSuccess] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const loadStatus = useCallback(async () => {
    const { result, error: requestError } = await request('getSpotifyAuthStatus');
    if (requestError) {
      setStatus('unavailable');
      setError(errorMessage(requestError));
      return;
    }
    setStatus(result?.status || 'unavailable');
    setError('');
  }, []);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const beginAuthorization = async () => {
    setBusy(true);
    setError('');
    const { result, error: requestError } = await request('beginSpotifyAuthorization');
    if (requestError) {
      setError(errorMessage(requestError));
    } else if (result?.authorization_url) {
      setAuthorizationUrl(result.authorization_url);
      setExpectedRedirectUri(result.redirect_uri);
      setRedirectUrl('');
    } else {
      setError(t('settings.spotify.errors.start'));
    }
    setBusy(false);
  };

  const completeAuthorization = async (event) => {
    event.preventDefault();
    let callback;
    let expectedRedirect;
    try {
      callback = new URL(redirectUrl.trim());
      expectedRedirect = new URL(expectedRedirectUri);
    } catch {
      setError(t('settings.spotify.errors.invalidRedirect'));
      return;
    }
    if (
      callback.origin !== expectedRedirect.origin
      || callback.pathname !== expectedRedirect.pathname
    ) {
      setError(t('settings.spotify.errors.invalidRedirect'));
      return;
    }
    if (callback.searchParams.get('error')) {
      setError(t('settings.spotify.errors.denied'));
      return;
    }
    const code = callback.searchParams.get('code');
    const state = callback.searchParams.get('state');
    if (!code || !state) {
      setError(t('settings.spotify.errors.invalidRedirect'));
      return;
    }

    setBusy(true);
    setError('');
    const { error: requestError } = await request(
      'completeSpotifyAuthorization',
      { code, state },
    );
    if (requestError) {
      setError(errorMessage(requestError));
    } else {
      setAuthorizationUrl('');
      setExpectedRedirectUri('');
      setRedirectUrl('');
      await loadStatus();
    }
    setBusy(false);
  };

  const updateSoloistApiKey = async (event) => {
    event.preventDefault();
    const apiKey = soloistApiKey.trim();
    if (!apiKey) return;
    setBusy(true);
    setError('');
    setSoloistSuccess('');
    const { error: requestError } = await request(
      'setSpotifySoloistApiKey',
      { api_key: apiKey },
    );
    setSoloistApiKey('');
    if (requestError) {
      setError(errorMessage(requestError));
    } else {
      setSoloistSuccess(t('settings.spotify.soloist.keyUpdated'));
    }
    setBusy(false);
  };

  return (
    <Card>
      <CardHeader title={t('settings.spotify.title')} />
      <Divider />
      <CardContent>
        <Grid container direction="column" spacing={2}>
          <Grid item>
            <Typography>
              {t(`settings.spotify.status.${status}`)}
            </Typography>
          </Grid>
          {error && (
            <Grid item>
              <Alert severity="error">{error}</Alert>
            </Grid>
          )}
          <Grid item>
            <Typography>{t('settings.spotify.description')}</Typography>
          </Grid>
          <Grid item>
            <Button
              variant="contained"
              onClick={beginAuthorization}
              disabled={busy}
            >
              {t('settings.spotify.connect')}
            </Button>
          </Grid>
          {authorizationUrl && (
            <Grid item>
              <Grid container direction="column" spacing={2}>
                <Grid item>
                  <Button
                    component="a"
                    href={authorizationUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    variant="outlined"
                  >
                    {t('settings.spotify.openAuthorization')}
                  </Button>
                </Grid>
                <Grid item>
                  <Typography>{t('settings.spotify.pasteInstructions')}</Typography>
                </Grid>
                <Grid item>
                  <form onSubmit={completeAuthorization}>
                    <Grid container direction="column" spacing={2}>
                      <Grid item>
                        <TextField
                          fullWidth
                          label={t('settings.spotify.redirectLabel')}
                          value={redirectUrl}
                          onChange={(event) => setRedirectUrl(event.target.value)}
                          autoComplete="off"
                        />
                      </Grid>
                      <Grid item>
                        <Button
                          type="submit"
                          variant="contained"
                          disabled={busy || !redirectUrl.trim()}
                        >
                          {t('settings.spotify.finish')}
                        </Button>
                      </Grid>
                    </Grid>
                  </form>
                </Grid>
              </Grid>
            </Grid>
          )}
          <Grid item>
            <Divider />
          </Grid>
          <Grid item>
            <Typography variant="h6">
              {t('settings.spotify.soloist.title')}
            </Typography>
            <Typography>{t('settings.spotify.soloist.description')}</Typography>
          </Grid>
          <Grid item>
            <Alert severity="warning">
              {t('settings.spotify.soloist.trustedNetwork')}
            </Alert>
          </Grid>
          {soloistSuccess && (
            <Grid item>
              <Alert severity="success">{soloistSuccess}</Alert>
            </Grid>
          )}
          <Grid item>
            <form onSubmit={updateSoloistApiKey}>
              <Grid container direction="column" spacing={2}>
                <Grid item>
                  <TextField
                    fullWidth
                    type="password"
                    label={t('settings.spotify.soloist.apiKeyLabel')}
                    value={soloistApiKey}
                    onChange={(event) => setSoloistApiKey(event.target.value)}
                    autoComplete="new-password"
                    inputProps={{ maxLength: 4096 }}
                  />
                </Grid>
                <Grid item>
                  <Button
                    type="submit"
                    variant="contained"
                    disabled={busy || !soloistApiKey.trim()}
                  >
                    {t('settings.spotify.soloist.updateKey')}
                  </Button>
                </Grid>
              </Grid>
            </form>
          </Grid>
        </Grid>
      </CardContent>
    </Card>
  );
};

export default SpotifySettings;
