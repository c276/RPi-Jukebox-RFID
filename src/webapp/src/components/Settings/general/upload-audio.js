import React, { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import UploadFileIcon from '@mui/icons-material/UploadFile';
import {
  Box,
  Button,
  FormControl,
  InputLabel,
  LinearProgress,
  MenuItem,
  Select,
  Stack,
  TextField,
  Typography,
} from '@mui/material';

import request from '../../../utils/request';

const CHUNK_SIZE = 128 * 1024;
const MAX_FILE_SIZE = 500 * 1024 * 1024;
const ACCEPTED_TYPES = '.aac,.flac,.m4a,.mp3,.ogg,.opus,.wav,.wma';
const CREATE_FOLDER_OPTION = '__create_new_folder__';

const encodeBase64 = (bytes) => {
  let binary = '';
  for (let index = 0; index < bytes.length; index += 1) {
    binary += String.fromCharCode(bytes[index]);
  }
  return window.btoa(binary);
};

const UploadAudio = () => {
  const { t } = useTranslation();
  const inputRef = useRef(null);
  const [files, setFiles] = useState([]);
  const [uploadFolders, setUploadFolders] = useState([]);
  const [selectedFolder, setSelectedFolder] = useState('');
  const [newFolderName, setNewFolderName] = useState('');
  const [isLoadingFolders, setIsLoadingFolders] = useState(true);
  const [folderLoadError, setFolderLoadError] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [message, setMessage] = useState(null);
  const isCreatingFolder = selectedFolder === CREATE_FOLDER_OPTION;

  useEffect(() => {
    let isMounted = true;
    const loadFolders = async () => {
      const { result, error } = await request('audioUploadFolders');
      if (!isMounted) return;
      if (error) {
        setFolderLoadError(t('settings.general.upload.folder-load-failed'));
      } else {
        setUploadFolders(Array.isArray(result) ? result : []);
      }
      setIsLoadingFolders(false);
    };

    loadFolders();
    return () => { isMounted = false; };
  }, [t]);

  const handleFilesSelected = (event) => {
    setFiles(Array.from(event.target.files || []));
    setMessage(null);
    setProgress(0);
  };

  const callUploadRequest = async (command, kwargs) => {
    const { result, error } = await request(command, kwargs);
    if (error) {
      throw new Error(typeof error === 'string' ? error : error.message || String(error));
    }
    return result;
  };

  const handleUpload = async () => {
    if (!files.length || isUploading) return;

    const folderPath = isCreatingFolder ? newFolderName.trim() : selectedFolder;
    if (isCreatingFolder && (!folderPath || /[/\\]/.test(folderPath) || folderPath === '.' || folderPath === '..')) {
      setMessage({
        type: 'error',
        text: t('settings.general.upload.invalid-folder-name'),
      });
      return;
    }

    const oversizedFile = files.find((file) => file.size > MAX_FILE_SIZE);
    if (oversizedFile) {
      setMessage({
        type: 'error',
        text: t('settings.general.upload.file-too-large', { fileName: oversizedFile.name }),
      });
      return;
    }

    const totalBytes = files.reduce((total, file) => total + file.size, 0);
    let completedBytes = 0;
    let activeUploadId;
    setIsUploading(true);
    setMessage({ type: 'info', text: t('settings.general.upload.uploading') });
    setProgress(0);

    try {
      for (const file of files) {
        activeUploadId = await callUploadRequest('beginAudioUpload', {
          file_name: file.name,
          folder_path: folderPath,
          create_folder: isCreatingFolder,
        });
        for (let offset = 0; offset < file.size; offset += CHUNK_SIZE) {
          const end = Math.min(offset + CHUNK_SIZE, file.size);
          const bytes = new Uint8Array(await file.slice(offset, end).arrayBuffer());
          await callUploadRequest('writeAudioUploadChunk', {
            upload_id: activeUploadId,
            offset,
            chunk_base64: encodeBase64(bytes),
          });
          completedBytes += bytes.length;
          setProgress(totalBytes ? Math.round((completedBytes / totalBytes) * 100) : 0);
        }

        const result = await callUploadRequest('finishAudioUpload', { upload_id: activeUploadId });
        activeUploadId = null;
        if (!result.library_updated) {
          throw new Error(t('settings.general.upload.library-update-failed', {
            fileName: result.file_name,
            error: result.update_error || '',
          }));
        }
      }

      setMessage({
        type: 'success',
        text: t('settings.general.upload.success', { count: files.length }),
      });
      setFiles([]);
      if (inputRef.current) inputRef.current.value = '';
    } catch (error) {
      if (activeUploadId) {
        await callUploadRequest('abortAudioUpload', { upload_id: activeUploadId }).catch(() => {});
      }
      setMessage({
        type: 'error',
        text: t('settings.general.upload.failed', { error: error.message }),
      });
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <Stack spacing={1.5}>
      <Typography variant="subtitle1">
        {t('settings.general.upload.title')}
      </Typography>
      <Typography variant="body2" color="text.secondary">
        {t('settings.general.upload.description')}
      </Typography>
      <FormControl fullWidth size="small">
        <InputLabel id="audio-upload-folder-label">
          {t('settings.general.upload.destination')}
        </InputLabel>
        <Select
          disabled={isUploading || isLoadingFolders}
          label={t('settings.general.upload.destination')}
          labelId="audio-upload-folder-label"
          onChange={(event) => setSelectedFolder(event.target.value)}
          value={selectedFolder}
        >
          <MenuItem value="">{t('settings.general.upload.library-root')}</MenuItem>
          {uploadFolders.map((folder) => (
            <MenuItem key={folder} value={folder}>{folder}</MenuItem>
          ))}
          <MenuItem value={CREATE_FOLDER_OPTION}>
            {t('settings.general.upload.create-folder')}
          </MenuItem>
        </Select>
      </FormControl>
      {folderLoadError && (
        <Typography color="error" variant="body2" role="status">
          {folderLoadError}
        </Typography>
      )}
      {isCreatingFolder && (
        <TextField
          disabled={isUploading}
          fullWidth
          label={t('settings.general.upload.new-folder-name')}
          onChange={(event) => setNewFolderName(event.target.value)}
          size="small"
          value={newFolderName}
        />
      )}
      <Box sx={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
        <input
          ref={inputRef}
          accept={ACCEPTED_TYPES}
          disabled={isUploading}
          hidden
          multiple
          onChange={handleFilesSelected}
          type="file"
        />
        <Button
          disabled={isUploading}
          onClick={() => inputRef.current?.click()}
          startIcon={<UploadFileIcon />}
          variant="outlined"
        >
          {t('settings.general.upload.choose-files')}
        </Button>
        <Typography variant="body2" color="text.secondary">
          {files.length
            ? t('settings.general.upload.selected-count', { count: files.length })
            : t('settings.general.upload.no-files')}
        </Typography>
      </Box>
      {isUploading && <LinearProgress variant="determinate" value={progress} />}
      {message && (
        <Typography
          aria-live="polite"
          color={message.type === 'error' ? 'error' : message.type === 'success' ? 'success.main' : 'text.secondary'}
          role="status"
          variant="body2"
        >
          {message.text}
        </Typography>
      )}
      <Box>
        <Button
          disabled={!files.length || isUploading || (isCreatingFolder && !newFolderName.trim())}
          onClick={handleUpload}
          variant="contained"
        >
          {isUploading
            ? t('settings.general.upload.uploading')
            : t('settings.general.upload.upload-button')}
        </Button>
      </Box>
    </Stack>
  );
};

export default UploadAudio;
