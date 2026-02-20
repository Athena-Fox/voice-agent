#!/usr/bin/env python3
"""
Quick script for Athena to call John
Usage: python call_john.py "Hey John, just checking in!"
"""

import sys
import json
from pathlib import Path
from twilio.rest import Client

# Load credentials
creds = json.loads(Path.home().joinpath(".twilio/credentials.json").read_text())

client = Client(creds["account_sid"], creds["auth_token"])

message = sys.argv[1] if len(sys.argv) > 1 else "Hey John, this is Athena calling!"

# For now, use simple TTS call (before full bidirectional is set up)
call = client.calls.create(
    to="+19166182307",
    from_=creds["phone_number"],
    twiml=f'<Response><Say voice="Polly.Joanna">{message}</Say></Response>'
)

print(f"Calling John... Call SID: {call.sid}")
