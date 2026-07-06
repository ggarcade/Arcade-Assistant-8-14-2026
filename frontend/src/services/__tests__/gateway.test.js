import assert from 'node:assert/strict';
import { getGatewayHost, getGatewayUrl, getGatewayWsUrl } from '../gateway.js';

const originalWindow = globalThis.window;

function installWindowLocation(location) {
  Object.defineProperty(globalThis, 'window', {
    value: { location },
    configurable: true,
  });
}

afterEach(() => {
  if (typeof originalWindow === 'undefined') {
    delete globalThis.window;
    return;
  }
  Object.defineProperty(globalThis, 'window', {
    value: originalWindow,
    configurable: true,
  });
});

test('local preview shells resolve API and voice traffic through the gateway port', () => {
  installWindowLocation({
    protocol: 'http:',
    hostname: '127.0.0.1',
    port: '4173',
    host: '127.0.0.1:4173',
    origin: 'http://127.0.0.1:4173',
  });

  assert.equal(getGatewayUrl(), 'http://127.0.0.1:8787');
  assert.equal(getGatewayHost(), '127.0.0.1:8787');
  assert.equal(getGatewayWsUrl('/ws/audio'), 'ws://127.0.0.1:8787/ws/audio');
});

test('gateway-served production shell keeps same-origin routing', () => {
  installWindowLocation({
    protocol: 'http:',
    hostname: '127.0.0.1',
    port: '8787',
    host: '127.0.0.1:8787',
    origin: 'http://127.0.0.1:8787',
  });

  assert.equal(getGatewayUrl(), 'http://127.0.0.1:8787');
  assert.equal(getGatewayHost(), '127.0.0.1:8787');
  assert.equal(getGatewayWsUrl('/ws/audio'), 'ws://127.0.0.1:8787/ws/audio');
});

test('vite dev shell resolves voice traffic through the gateway port', () => {
  installWindowLocation({
    protocol: 'http:',
    hostname: 'localhost',
    port: '5173',
    host: 'localhost:5173',
    origin: 'http://localhost:5173',
  });

  assert.equal(getGatewayUrl(), 'http://localhost:8787');
  assert.equal(getGatewayHost(), 'localhost:8787');
  assert.equal(getGatewayWsUrl('/ws/audio'), 'ws://localhost:8787/ws/audio');
});
