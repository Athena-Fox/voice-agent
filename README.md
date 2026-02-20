# Athena Voice Agent

Real-time bidirectional voice calls for Athena Fox.

## Architecture

```
Phone Call → Twilio → WebSocket → This Server
                                      ↓
                              Whisper (STT)
                                      ↓
                              OpenClaw/GPT (Brain)
                                      ↓
                              Chatterbox (TTS)
                                      ↓
                              Audio back to caller
```

## Setup

1. Start ngrok tunnel:
   ```bash
   ngrok http 5050
   ```

2. Update Twilio webhook to ngrok URL:
   - Go to https://console.twilio.com/us1/develop/phone-numbers
   - Click on +19165459033
   - Set Voice webhook to: `https://YOUR-NGROK-URL/voice/incoming`

3. Start the server:
   ```bash
   cd ~/voice-agent
   export OPENAI_API_KEY="your-key"
   export WEBHOOK_URL="https://YOUR-NGROK-URL"
   export WEBSOCKET_URL="wss://YOUR-NGROK-URL"
   ./start.sh
   ```

4. Call Athena at +1 (916) 545-9033!

## Making Outbound Calls

Athena can call John:
```bash
source .venv/bin/activate
python call_john.py "Hey John, just wanted to say hi!"
```

## Files

- `server.py` - Main Flask server with WebSocket handling
- `call_john.py` - Quick script for outbound calls
- `requirements.txt` - Python dependencies
- `start.sh` - Startup script

## Twilio Credentials

Stored in `~/.twilio/credentials.json`

## Voice

Athena's voice is cloned using Chatterbox TTS on TuesdeeMac.local
Reference audio: `/Users/athenafox/.openclaw/workspace/scarlett-voice-test.wav`
