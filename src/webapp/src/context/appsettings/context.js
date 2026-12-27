import { createContext } from 'react';

const AppSettingsContext = createContext({
  settings: {
    show_covers: true,
    youtube_enabled: true,
    spotify_soloist_enabled: true,
  },
  setSettings: () => {},
});

export default AppSettingsContext;
