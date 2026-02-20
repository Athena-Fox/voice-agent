#!/usr/bin/env node
/**
 * Reverse proxy: routes /voice/* to voice server (5050), everything else to OpenClaw (18789)
 * Handles both HTTP and WebSocket upgrades
 */
const http = require('http');
const httpProxy = require('http-proxy');

const VOICE_PORT = 5050;
const OPENCLAW_PORT = 18789;
const LISTEN_PORT = 9090;

const voiceProxy = httpProxy.createProxyServer({ target: `http://127.0.0.1:${VOICE_PORT}`, ws: true });
const openclawProxy = httpProxy.createProxyServer({ target: `http://127.0.0.1:${OPENCLAW_PORT}`, ws: true });

voiceProxy.on('error', (err, req, res) => {
  console.error('Voice proxy error:', err.message);
  if (res.writeHead) res.writeHead(502).end('Voice server unavailable');
});

openclawProxy.on('error', (err, req, res) => {
  console.error('OpenClaw proxy error:', err.message);
  if (res.writeHead) res.writeHead(502).end('OpenClaw unavailable');
});

const server = http.createServer((req, res) => {
  if (req.url.startsWith('/voice/')) {
    voiceProxy.web(req, res);
  } else {
    openclawProxy.web(req, res);
  }
});

server.on('upgrade', (req, socket, head) => {
  if (req.url.startsWith('/voice/')) {
    voiceProxy.ws(req, socket, head);
  } else {
    openclawProxy.ws(req, socket, head);
  }
});

server.listen(LISTEN_PORT, '127.0.0.1', () => {
  console.log(`🔀 Proxy listening on :${LISTEN_PORT}`);
  console.log(`   /voice/* → :${VOICE_PORT}`);
  console.log(`   /* → :${OPENCLAW_PORT}`);
});
