import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';

import AppSettingsContext from '../../context/appsettings/context';
import request from '../../utils/request';
import MediaSearch from './media-search';

jest.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key) => key }),
}));

jest.mock('../../utils/request', () => jest.fn());

describe('media search', () => {
  beforeEach(() => {
    request.mockReset();
  });

  it('searches and starts a YouTube result', async () => {
    request
      .mockResolvedValueOnce({
        result: [{
          id: 'video-id',
          title: 'A song',
          url: 'https://www.youtube.com/watch?v=video-id',
          uploader: 'An artist',
          thumbnail: null,
        }],
      })
      .mockResolvedValueOnce({ result: null });
    render(<MediaSearch />);

    fireEvent.change(screen.getByRole('textbox', {
      name: 'player.media.youtube.query',
    }), { target: { value: 'A song' } });
    fireEvent.click(screen.getByRole('button', {
      name: 'player.media.youtube.search',
    }));

    fireEvent.click(await screen.findByRole('button', {
      name: 'player.media.youtube.play',
    }));
    expect(request).toHaveBeenNthCalledWith(1, 'searchYoutube', { query: 'A song' });
    expect(request).toHaveBeenNthCalledWith(2, 'playYoutube', {
      url: 'https://www.youtube.com/watch?v=video-id',
      title: 'A song',
      uploader: 'An artist',
      thumbnail: null,
    });
  });

  it('plays a pasted Spotify URI without a catalogue-search action', async () => {
    request.mockResolvedValueOnce({ result: null });
    render(<MediaSearch />);

    expect(screen.getByText('player.media.spotify.description')).toBeInTheDocument();
    fireEvent.change(screen.getByRole('textbox', {
      name: 'player.media.spotify.uri',
    }), { target: { value: 'spotify:track:abc123' } });
    fireEvent.click(screen.getByRole('button', {
      name: 'player.media.spotify.play',
    }));

    expect(request).toHaveBeenCalledWith(
      'play_single',
      { song_url: 'spotify:track:abc123' },
    );
  });

  it('hides the media controls when both online players are disabled', () => {
    render(
      <AppSettingsContext.Provider value={{
        settings: { youtube_enabled: false, spotify_soloist_enabled: false },
        setSettings: jest.fn(),
      }}>
        <MediaSearch />
      </AppSettingsContext.Provider>,
    );

    expect(screen.queryByText('player.media.title')).not.toBeInTheDocument();
    expect(screen.queryByRole('textbox', {
      name: 'player.media.youtube.query',
    })).not.toBeInTheDocument();
    expect(screen.queryByRole('textbox', {
      name: 'player.media.spotify.uri',
    })).not.toBeInTheDocument();
  });
});
