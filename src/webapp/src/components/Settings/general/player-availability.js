import React, { useContext, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Box,
  Grid,
  Switch,
  Typography,
} from '@mui/material';

import AppSettingsContext from '../../../context/appsettings/context';
import request from '../../../utils/request';

const errorMessage = (error) => (
  typeof error === 'string' ? error : error?.message || String(error)
);

const PlayerAvailability = () => {
  const { t } = useTranslation();
  const { settings, setSettings } = useContext(AppSettingsContext);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const updatePlayerSetting = async (key, enabled) => {
    setSaving(true);
    setError('');
    const { error: requestError } = await request(
      'setAppSettings',
      { settings: { [key]: enabled } },
    );
    if (requestError) {
      setError(errorMessage(requestError));
    } else {
      setSettings((current) => ({ ...current, [key]: enabled }));
    }
    setSaving(false);
  };

  const players = [
    { key: 'youtube_enabled', label: 'youtube' },
    { key: 'spotify_soloist_enabled', label: 'spotify_soloist' },
  ];

  return (
    <Grid container direction="column" spacing={1}>
      <Grid item>
        <Typography variant="h6">
          {t('settings.general.player_availability.title')}
        </Typography>
      </Grid>
      <Grid item>
        <Typography variant="body2" color="textSecondary">
          {t('settings.general.player_availability.description')}
        </Typography>
      </Grid>
      {players.map(({ key, label }) => (
        <Grid item key={key}>
          <Grid container direction="row" justifyContent="space-between" alignItems="center">
            <Typography>
              {t(`settings.general.player_availability.${label}`)}
            </Typography>
            <Box sx={{ display: 'flex', alignItems: 'center' }}>
              <Switch
                checked={settings[key] !== false}
                disabled={saving}
                inputProps={{
                  'aria-label': t(`settings.general.player_availability.${label}`),
                }}
                onChange={(event) => updatePlayerSetting(key, event.target.checked)}
              />
            </Box>
          </Grid>
        </Grid>
      ))}
      {error && (
        <Grid item>
          <Alert severity="error">{error}</Alert>
        </Grid>
      )}
    </Grid>
  );
};

export default PlayerAvailability;
