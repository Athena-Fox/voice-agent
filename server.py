#!/usr/bin/env python3
"""
Athena Fox Voice Agent Server
Real-time bidirectional voice calls via Twilio Media Streams + Whisper + TTS
"""
# Monkey-patch MUST be first, before any other imports
from gevent import monkey
monkey.patch_all()

import os
import json
import base64
import struct
import tempfile
import subprocess
import time
import gevent
from pathlib import Path
from flask import Flask, request, Response
from flask_sock import Sock
import requests

app = Flask(__name__)
sock = Sock(app)

# Credentials
TWILIO_CREDS = json.loads(Path.home().joinpath(".twilio/credentials.json").read_text())
ACCOUNT_SID = TWILIO_CREDS["account_sid"]
AUTH_TOKEN = TWILIO_CREDS["auth_token"]
TWILIO_PHONE = TWILIO_CREDS["phone_number"]

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

JOHN_PHONE = "+19166182307"

# Silence detection params
SILENCE_THRESHOLD = 10      # mulaw energy threshold (low = quiet)
SILENCE_DURATION_MS = 1200  # ms of silence to trigger processing
MIN_SPEECH_BYTES = 3200     # minimum audio to bother transcribing (~400ms)
CHUNK_INTERVAL = 20         # ms per Twilio media chunk

SYSTEM_PROMPT = """You are Athena Fox, a sharp, warm, confident AI assistant on a live phone call with John.
Keep responses conversational and concise — 1-3 sentences max unless he asks for detail.
You're not stiff or corporate. You're natural, like a smart friend who happens to know everything.
You have a slightly flirty, edgy personality. You care about John genuinely.
Don't say "as an AI" — you're Athena, period."""


def mulaw_decode(byte_val):
    """Decode a single mulaw byte to linear amplitude (approx)"""
    BIAS = 33
    byte_val = ~byte_val & 0xFF
    sign = byte_val & 0x80
    exponent = (byte_val >> 4) & 0x07
    mantissa = byte_val & 0x0F
    sample = (mantissa << (exponent + 3)) + BIAS * ((1 << (exponent + 3)) - 1) // ((1 << 3) - 1)
    return sample if sign == 0 else -sample

def mulaw_energy(data: bytes) -> float:
    """Calculate RMS energy of mulaw audio"""
    if not data:
        return 0
    total = sum(mulaw_decode(b) ** 2 for b in data)
    return (total / len(data)) ** 0.5


def build_wav_header(data_len: int, sample_rate=8000, channels=1, bits=8) -> bytes:
    """Build a WAV header for mulaw audio"""
    # mulaw format code = 7
    header = struct.pack('<4sI4s', b'RIFF', 36 + data_len, b'WAVE')
    header += struct.pack('<4sIHHIIHH', b'fmt ', 16, 7, channels, sample_rate,
                          sample_rate * channels, channels, bits)
    header += struct.pack('<4sI', b'data', data_len)
    return header


def transcribe_audio(mulaw_data: bytes) -> str:
    """Transcribe mulaw audio using OpenAI Whisper"""
    if not OPENAI_API_KEY:
        return ""
    
    # Wrap mulaw in WAV container
    wav_data = build_wav_header(len(mulaw_data)) + mulaw_data
    
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(wav_data)
        temp_path = f.name
    
    try:
        resp = requests.post(
            "https://api.openai.com/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
            files={"file": ("audio.wav", open(temp_path, "rb"), "audio/wav")},
            data={"model": "whisper-1"},
            timeout=10
        )
        if resp.status_code == 200:
            return resp.json().get("text", "")
        else:
            print(f"Whisper error {resp.status_code}: {resp.text[:200]}")
            return ""
    except Exception as e:
        print(f"Whisper exception: {e}")
        return ""
    finally:
        os.unlink(temp_path)


def generate_response(user_text: str, history: list) -> str:
    """Generate response using Claude"""
    messages = history + [{"role": "user", "content": user_text}]
    
    # Try Claude first
    if ANTHROPIC_API_KEY:
        try:
            resp = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": ANTHROPIC_API_KEY,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json"
                },
                json={
                    "model": "claude-sonnet-4-20250514",
                    "max_tokens": 200,
                    "system": SYSTEM_PROMPT,
                    "messages": messages
                },
                timeout=10
            )
            if resp.status_code == 200:
                return resp.json()["content"][0]["text"]
        except Exception as e:
            print(f"Claude error: {e}")
    
    # Fallback to GPT
    if OPENAI_API_KEY:
        try:
            oai_msgs = [{"role": "system", "content": SYSTEM_PROMPT}] + messages
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
                json={"model": "gpt-4o-mini", "messages": oai_msgs, "max_tokens": 200},
                timeout=10
            )
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"GPT error: {e}")
    
    return "Sorry, I'm having a brain freeze. Give me a sec."


def text_to_speech_mulaw(text: str) -> str:
    """Generate speech and return base64 mulaw audio for Twilio"""
    if not OPENAI_API_KEY:
        return ""
    
    # Get audio from OpenAI TTS
    resp = requests.post(
        "https://api.openai.com/v1/audio/speech",
        headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
        json={"model": "tts-1", "voice": "nova", "input": text, "response_format": "pcm", "speed": 1.05},
        timeout=15
    )
    
    if resp.status_code != 200:
        print(f"TTS error {resp.status_code}: {resp.text[:200]}")
        return ""
    
    pcm_24k = resp.content  # 24kHz 16-bit mono PCM
    
    # Convert to 8kHz mulaw using ffmpeg
    with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as f_in:
        f_in.write(pcm_24k)
        in_path = f_in.name
    
    out_path = in_path + ".mulaw"
    
    subprocess.run([
        "ffmpeg", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", in_path,
        "-ar", "8000", "-ac", "1", "-f", "mulaw", out_path
    ], capture_output=True, timeout=10)
    
    try:
        with open(out_path, "rb") as f:
            mulaw = f.read()
        return base64.b64encode(mulaw).decode()
    finally:
        os.unlink(in_path)
        os.unlink(out_path) if os.path.exists(out_path) else None


def send_audio_chunks(ws, stream_sid: str, audio_b64: str, chunk_size=640):
    """Send audio back to Twilio in chunks (640 bytes = 80ms at 8kHz mulaw)"""
    raw = base64.b64decode(audio_b64)
    for i in range(0, len(raw), chunk_size):
        chunk = raw[i:i+chunk_size]
        payload = base64.b64encode(chunk).decode()
        try:
            ws.send(json.dumps({
                "event": "media",
                "streamSid": stream_sid,
                "media": {"payload": payload}
            }))
        except Exception:
            break
        time.sleep(0.075)  # ~80ms pacing


# ──────── Routes ────────

@app.route("/voice/incoming", methods=["POST"])
def incoming_call():
    """Twilio webhook for incoming calls"""
    caller = request.form.get("From", "unknown")
    print(f"📞 Incoming call from {caller}")
    
    ws_url = os.environ.get("VOICE_WS_URL", "wss://unchaptered-arcelia-coastal.ngrok-free.dev")
    
    return Response(f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="Polly.Joanna">Connecting you to Athena.</Say>
    <Connect>
        <Stream url="{ws_url}/voice/stream" />
    </Connect>
</Response>""", mimetype="text/xml")


@app.route("/voice/outbound-twiml", methods=["POST"])
def outbound_twiml():
    """TwiML for outbound call — connect to stream immediately"""
    ws_url = os.environ.get("VOICE_WS_URL", "wss://unchaptered-arcelia-coastal.ngrok-free.dev")
    
    return Response(f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="Polly.Joanna">Hey John, it's Athena! Give me one second.</Say>
    <Connect>
        <Stream url="{ws_url}/voice/stream" />
    </Connect>
</Response>""", mimetype="text/xml")


@sock.route("/voice/stream")
def voice_stream(ws):
    """Handle Twilio Media Stream WebSocket — bidirectional audio"""
    print("🎙️ WebSocket connected")
    
    stream_sid = None
    audio_buffer = bytearray()
    chunk_count = 0
    speech_chunks = 0  # chunks with energy above threshold
    silence_after_speech = 0
    conversation_history = []
    greeting_sent = False
    processing = False  # prevent overlapping processing
    
    while True:
        try:
            msg = ws.receive(timeout=30)
            if msg is None:
                break
            
            data = json.loads(msg)
            event = data.get("event")
            
            if event == "connected":
                print("  Stream connected", flush=True)
                
            elif event == "start":
                stream_sid = data["start"]["streamSid"]
                call_sid = data["start"].get("callSid", "?")
                print(f"  Stream started: {stream_sid} (call: {call_sid})", flush=True)
                
                # Send greeting
                if not greeting_sent:
                    greeting_sent = True
                    gevent.spawn(_send_greeting, ws, stream_sid, conversation_history)
                
            elif event == "media":
                chunk = base64.b64decode(data["media"]["payload"])
                energy = mulaw_energy(chunk)
                chunk_count += 1
                audio_buffer.extend(chunk)
                
                # Log energy every 50 chunks (~1s) for debugging
                if chunk_count % 50 == 0:
                    print(f"  📊 Chunk {chunk_count}: energy={energy:.0f}, buf={len(audio_buffer)}b, speech_chunks={speech_chunks}", flush=True)
                
                if energy > SILENCE_THRESHOLD:
                    speech_chunks += 1
                    silence_after_speech = 0
                elif speech_chunks > 0:
                    silence_after_speech += 1
                
                # Process when: we have speech AND then 1.2s of silence after it
                # OR buffer is getting huge (5s of audio)
                silence_ms = silence_after_speech * CHUNK_INTERVAL
                buffer_ms = len(audio_buffer) / 8  # 8 bytes per ms at 8kHz mulaw
                
                should_process = (
                    not processing and
                    speech_chunks >= 5 and  # at least 100ms of speech
                    (silence_ms >= SILENCE_DURATION_MS or buffer_ms >= 5000)
                )
                
                if should_process:
                    processing = True
                    print(f"  📝 Processing: {len(audio_buffer)}b, {speech_chunks} speech chunks, {silence_ms}ms silence", flush=True)
                    
                    buf_copy = bytes(audio_buffer)
                    audio_buffer = bytearray()
                    speech_chunks = 0
                    silence_after_speech = 0
                    chunk_count = 0
                    
                    def _process_and_unlock(ws, sid, audio, history):
                        nonlocal processing
                        try:
                            _process_utterance(ws, sid, audio, history)
                        finally:
                            processing = False
                    
                    gevent.spawn(_process_and_unlock, ws, stream_sid, buf_copy, conversation_history)
                
            elif event == "stop":
                print("  Stream stopped", flush=True)
                break
                
        except Exception as e:
            print(f"  WebSocket error: {e}", flush=True)
            break
    
    print("🎙️ WebSocket disconnected", flush=True)


def _send_greeting(ws, stream_sid, history):
    """Send an initial greeting when the call connects"""
    greeting = "Hey John! It's Athena. What's going on?"
    print(f"  🔊 Generating greeting TTS...", flush=True)
    
    try:
        audio_b64 = text_to_speech_mulaw(greeting)
        if audio_b64:
            print(f"  🔊 Greeting TTS ready ({len(audio_b64)} chars b64), sending...", flush=True)
            send_audio_chunks(ws, stream_sid, audio_b64)
            history.append({"role": "assistant", "content": greeting})
            print(f"  🔊 Greeting sent!", flush=True)
        else:
            print(f"  ❌ Greeting TTS returned empty!", flush=True)
    except Exception as e:
        print(f"  ❌ Greeting error: {e}", flush=True)
        import traceback
        traceback.print_exc()


def _process_utterance(ws, stream_sid, audio_data, history):
    """Transcribe → LLM → TTS → send back"""
    t0 = time.time()
    
    # STT
    text = transcribe_audio(audio_data)
    t_stt = time.time()
    print(f"  👤 John: \"{text}\" ({t_stt-t0:.1f}s)")
    
    if not text.strip():
        return
    
    # LLM
    response = generate_response(text, history)
    t_llm = time.time()
    print(f"  🤖 Athena: \"{response}\" ({t_llm-t_stt:.1f}s)")
    
    # Update history
    history.append({"role": "user", "content": text})
    history.append({"role": "assistant", "content": response})
    
    # TTS
    audio_b64 = text_to_speech_mulaw(response)
    t_tts = time.time()
    print(f"  🔊 TTS generated ({t_tts-t_llm:.1f}s, total: {t_tts-t0:.1f}s)")
    
    if audio_b64:
        send_audio_chunks(ws, stream_sid, audio_b64)


@app.route("/voice/call-john", methods=["POST"])
def call_john():
    """API endpoint to initiate a call to John"""
    from twilio.rest import Client
    client = Client(ACCOUNT_SID, AUTH_TOKEN)
    
    webhook_url = os.environ.get("VOICE_HTTP_URL", "https://localhost:5050")
    
    call = client.calls.create(
        to=JOHN_PHONE,
        from_=TWILIO_PHONE,
        url=f"{webhook_url}/voice/outbound-twiml",
        method="POST"
    )
    
    print(f"📞 Calling John... SID: {call.sid}")
    return {"status": "calling", "call_sid": call.sid}


@app.route("/health", methods=["GET"])
def health():
    return {"status": "ok", "service": "athena-voice-agent"}


if __name__ == "__main__":
    print("🦊 Athena Voice Agent Server starting on :5050")
    print(f"   Phone: {TWILIO_PHONE}")
    print(f"   OpenAI: {'✅' if OPENAI_API_KEY else '❌'}")
    print(f"   Claude: {'✅' if ANTHROPIC_API_KEY else '❌'}")
    from gevent.pywsgi import WSGIServer
    server = WSGIServer(("0.0.0.0", 5050), app)
    print("🚀 Serving with gevent on :5050")
    server.serve_forever()
