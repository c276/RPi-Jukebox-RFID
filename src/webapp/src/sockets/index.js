import { v4 as uuidv4 } from 'uuid';
import * as zmq from 'jszmq';

import {
  PUBSUB_ENDPOINT,
  REQRES_ENDPOINT,
  SUBSCRIPTIONS,
} from '../config';
import {
  decodeMessage,
  decodePubSubMessage,
  encodeMessage,
  preparePayload
} from './utils';

const socket_sub = new zmq.Sub();

SUBSCRIPTIONS.forEach(
  (topic) => socket_sub.subscribe(topic)
);

socket_sub.connect(PUBSUB_ENDPOINT);

const socketEvents = ({ setState, events = [] }) => {
  socket_sub.on('message', (_topic, _payload) => {
    const { topic, data, error } = decodePubSubMessage(_topic, _payload);

    if (events.includes(topic) && data) {
      setState(state => ({ ...state, [topic]: data }));
      if (topic !== 'playerstatus') {
        console.log(topic, data, events);
      }
    }

    if (error) {
      // TODO: Better error handling
      console.error(`[PubSub][${topic}]: ${error}`);
    }
  });
};

const initSockets = ({ setState, events }) => {
  socketEvents({ setState, events });
};

const socketRequest = (_package, plugin, method, kwargs) => (
  new Promise((resolve, reject) => {
    const requestId = uuidv4();
    const server = new zmq.Req();

    const closeServer = () => {
      server.close();
    };

    server.on('message', (msg) => {
      const { id, error, result } = decodeMessage(msg);
      closeServer();

      if (error && error.message) {
        return reject(error.message);
      }

      if (id && id === requestId) {
        return resolve(result);
      }
      else {
        return reject('Received socket message ID does not match sender ID.');
      }
    });

    server.onerror = function (err) {
      closeServer();
      reject(err);
    };

    try {
      server.connect(REQRES_ENDPOINT);
    }
    catch (error) {
      closeServer();
      console.error(`WebSocket connection to '${REQRES_ENDPOINT} failed: `, error);
      reject(error);
      return;
    }

    const payload = preparePayload(
      requestId,
      _package,
      plugin,
      method,
      kwargs,
    );
    server.send(encodeMessage(payload));
  })
);

export {
  initSockets,
  socketRequest,
};
