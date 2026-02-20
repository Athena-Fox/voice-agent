#!/bin/bash
# Start Athena Voice Agent

# Activate venv
source .venv/bin/activate

# Export OpenAI API key
export OPENAI_API_KEY="$OPENAI_API_KEY"

# Set webhook URLs (update after starting ngrok)
export WEBHOOK_URL="${WEBHOOK_URL:-https://unchaptered-arcelia-coastal.ngrok-free.dev}"
export WEBSOCKET_URL="${WEBSOCKET_URL:-wss://unchaptered-arcelia-coastal.ngrok-free.dev}"

echo "Starting Athena Voice Agent..."
echo "Webhook URL: $WEBHOOK_URL"
echo "WebSocket URL: $WEBSOCKET_URL"
echo ""
echo "Make sure ngrok is running: ngrok http 5050"
echo ""

python server.py
