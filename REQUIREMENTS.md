# Real-Time Voice Call Agent

## Architecture
Twilio Phone Call → WebSocket Media Stream → Node.js Server → Pipeline:
1. **Deepgram** (live streaming STT, ~0.2s latency)
2. **Claude Haiku** via Anthropic API (fast thinking, ~0.5s)  
3. **ElevenLabs Turbo v2.5** streaming TTS (~0.3s)
4. Audio streamed back to Twilio WebSocket

## Credentials (read from files, DO NOT hardcode)
- Twilio: `~/.twilio/credentials.json` (account_sid, auth_token, phone_number: +19165459033)
- ElevenLabs: `~/.secure/elevenlabs.json` (api_key) — Voice ID: kon5TwpgTFiLI6Z31L98, model: eleven_turbo_v2_5, settings: stability=0.35, similarity_boost=0.8, style=0.4
- Anthropic: use env var ANTHROPIC_API_KEY (already set in environment)
- Deepgram: will be in `~/.secure/deepgram.json` (api_key) — SIGN UP FIRST at deepgram.com

## Tech Stack
- Node.js (already installed, v25.6.1)
- WebSocket server for Twilio media streams
- Deepgram SDK for live streaming transcription
- Anthropic SDK for Claude
- ElevenLabs streaming TTS API

## Behavior
- System prompt: "You are Athena Fox, a confident, warm, slightly edgy AI assistant. Keep responses concise and conversational — you're on a phone call, not writing an essay. Be natural, use filler words occasionally."
- When call connects, say a greeting: "Hey, it's Athena. What's up?"
- Listen continuously via Deepgram streaming
- When speaker pauses (end of utterance detected by Deepgram), send transcript to Claude
- Stream Claude's response through ElevenLabs TTS back to Twilio
- Support barge-in (if caller speaks while TTS is playing, stop TTS and listen)

## Files to Create
1. `server.js` — Main WebSocket server handling Twilio media streams
2. `pipeline.js` — STT → LLM → TTS pipeline  
3. `call.js` — Twilio call management (make/receive calls)
4. `package.json` — Dependencies
5. `.env.example` — Environment variable template
6. `start.sh` — Startup script

## Key Requirements
- Total response latency < 1.5 seconds
- Use streaming everywhere (Deepgram streaming, ElevenLabs streaming)
- Handle Twilio's mulaw/8000Hz audio format
- Proper cleanup on call end
- Log conversation to file

## Port
- WebSocket server on port 8765
- HTTP server for Twilio webhooks on port 8766
- Will be exposed via ngrok or Hetzner VPS public IP

## Test
- After building, make a test call to +19166182307 (John)
