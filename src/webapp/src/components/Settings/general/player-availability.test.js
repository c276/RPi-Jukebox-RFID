import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';

import AppSettingsContext from '../../../context/appsettings/context';
import request from '../../../utils/request';
import PlayerAvailability from './player-availability';

jest.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key) => key }),
}));

jest.mock('../../../utils/request', () => jest.fn());

describe('player availability settings', () => {
  beforeEach(() => {
    request.mockReset();
  });

  it('persists a player toggle and merges it into the existing app settings', async () => {
    const setSettings = jest.fn();
    request.mockResolvedValue({ result: null });
    render(
      <AppSettingsContext.Provider value={{
        settings: { youtube_enabled: true, spotify_soloist_enabled: true },
        setSettings,
      }}>
        <PlayerAvailability />
      </AppSettingsContext.Provider>,
    );

    fireEvent.click(screen.getByRole('checkbox', {
      name: 'settings.general.player_availability.youtube',
    }));

    await waitFor(() => {
      expect(setSettings).toHaveBeenCalledWith(expect.any(Function));
    });
    expect(request).toHaveBeenCalledWith(
      'setAppSettings',
      { settings: { youtube_enabled: false } },
    );
    const updateSettings = setSettings.mock.calls[0][0];
    expect(updateSettings({
      show_covers: false,
      spotify_soloist_enabled: true,
    })).toEqual({
      show_covers: false,
      spotify_soloist_enabled: true,
      youtube_enabled: false,
    });
  });
});
