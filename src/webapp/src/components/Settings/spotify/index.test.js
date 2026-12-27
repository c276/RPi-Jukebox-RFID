import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';

import request from '../../../utils/request';
import SpotifySettings from './index';

jest.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key) => key }),
}));

jest.mock('../../../utils/request', () => jest.fn());

describe('Spotify settings', () => {
  beforeEach(() => {
    request.mockReset();
  });

  it('starts authorization and submits the pasted callback URL', async () => {
    request
      .mockResolvedValueOnce({ result: { status: 'not_connected' } })
      .mockResolvedValueOnce({
        result: {
          authorization_url: 'https://accounts.spotify.com/authorize?state=test',
          redirect_uri: 'http://127.0.0.1:8888/callback',
        },
      })
      .mockResolvedValueOnce({ result: { status: 'connected' } })
      .mockResolvedValueOnce({ result: { status: 'connected' } });

    render(<SpotifySettings />);

    await screen.findByText('settings.spotify.status.not_connected');
    fireEvent.click(screen.getByRole('button', { name: 'settings.spotify.connect' }));

    const authorizationLink = await screen.findByRole(
      'link',
      { name: 'settings.spotify.openAuthorization' },
    );
    expect(authorizationLink).toHaveAttribute(
      'href',
      'https://accounts.spotify.com/authorize?state=test',
    );

    fireEvent.change(screen.getByRole('textbox', { name: 'settings.spotify.redirectLabel' }), {
      target: { value: 'http://127.0.0.1:8888/callback?code=abc&state=test' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'settings.spotify.finish' }));

    await screen.findByText('settings.spotify.status.connected');
    expect(request).toHaveBeenCalledWith(
      'completeSpotifyAuthorization',
      { code: 'abc', state: 'test' },
    );
  });

  it('submits the Soloist API key without retaining it in the form', async () => {
    request
      .mockResolvedValueOnce({ result: { status: 'not_connected' } })
      .mockResolvedValueOnce({ result: { ok: true, restarted: true } });

    render(<SpotifySettings />);
    const keyField = screen.getByLabelText('settings.spotify.soloist.apiKeyLabel');
    fireEvent.change(keyField, { target: { value: 'soloist-test-key' } });
    fireEvent.click(screen.getByRole(
      'button',
      { name: 'settings.spotify.soloist.updateKey' },
    ));

    expect(await screen.findByText('settings.spotify.soloist.keyUpdated')).toBeInTheDocument();
    expect(request).toHaveBeenCalledWith(
      'setSpotifySoloistApiKey',
      { api_key: 'soloist-test-key' },
    );
    expect(keyField).toHaveValue('');
  });
});
