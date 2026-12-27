import React, { useContext, useEffect, useState } from 'react';

import Grid from '@mui/material/Grid';

import Cover from './cover';
import Controls from './controls';
import Display from './display';
import SeekBar from './seekbar';
import Volume from './volume';
import MediaSearch from './media-search';

import AppSettingsContext from '../../context/appsettings/context';
import PlayerContext from '../../context/player/context';
import request from '../../utils/request';

const Player = () => {
  const { state: { playerstatus } } = useContext(PlayerContext);
  const { file, cover_url: coverUrl, source } = playerstatus || {};

  const [coverImage, setCoverImage] = useState(undefined);
  const [backgroundImage, setBackgroundImage] = useState('none');

  const {
    settings,
  } = useContext(AppSettingsContext);

  const { show_covers } = settings;

  useEffect(() => {
    let active = true;
    setCoverImage(undefined);
    setBackgroundImage('none');

    if (coverUrl && show_covers) {
      setCoverImage(coverUrl);
      return () => { active = false; };
    }

    const getCoverArt = async () => {
      const { result } = await request('getSingleCoverArt', { song_url: file });
      if (active && result) {
        setCoverImage(`/cover-cache/${result}`);
        setBackgroundImage([
          'linear-gradient(to bottom, rgba(18, 18, 18, 0.5), rgba(18, 18, 18, 1))',
          `url(/cover-cache/${result})`
        ].join(','));
      };
    }

    if (file && show_covers && (!source || source === 'mpd')) {
      getCoverArt();
    }
    return () => { active = false; };
  }, [file, coverUrl, show_covers, source]);

  return (
    <Grid
      container
      id="player"
      sx={{
        backgroundImage,
        backgroundPosition: 'center',
      }}
    >
      <Grid
        container
        sx={{
          paddingTop: '30px',
          paddingLeft: '30px',
          paddingRight: '30px',
          minHeight: 'calc(100vh - 64px - 10px)',
          backdropFilter: 'blur(25px)',
        }}
      >
        <Grid item xs={12} sm={5}>
          <Cover coverImage={coverImage} />
        </Grid>
        <Grid item xs={12} sm={7}>
          <Display />
          <SeekBar />
          <Controls />
          <Volume />
        </Grid>
        <Grid item xs={12}>
          <MediaSearch />
        </Grid>
      </Grid>
    </Grid>
  );
};

export default Player;
