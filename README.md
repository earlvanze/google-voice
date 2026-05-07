# Google Voice Agent Skill

OpenClaw/AgentSkill for Google Voice web-client automation.

## What it supports

- Read/list/export Google Voice SMS threads and records
- Send Google Voice SMS/text messages with explicit approval
- Start outbound Google Voice calls with explicit approval
- Optional TTS/local-audio injection into calls
- Optional call recording output
- HAR endpoint analysis helpers

## Install from ClawHub

```bash
clawhub install google-voice
```

## Safety model

This skill intentionally does **not** store or ship cookies, API keys, bearer tokens, HAR secrets, recaptcha tokens, phone numbers, or message contents.

External actions require approval first:

- SMS send: confirm exact recipient(s) and exact message text
- Calls: confirm exact phone number and call intent/message/audio

Prefer browser/CDP auth so credentials remain inside the logged-in browser session.

## Browser/CDP setup

The scripts default to Brave/Chrome DevTools Protocol at:

```bash
GV_CDP_URL=http://127.0.0.1:19222
```

Launch a visible Brave/Chrome session with remote debugging enabled and logged into Google Voice.

## SMS record export

From a Google Voice messages URL:

```bash
GV_API_KEY='<local-web-api-key>' \
GV_AUTH_MODE=browser \
GV_CDP_URL=http://127.0.0.1:19222 \
node scripts/google-voice-sms-records.js \
  --url 'https://voice.google.com/u/2/messages?itemId=t.%2B17025038136' \
  --limit 500 \
  --out /tmp/gv-sms-records.json
```

Raw itemId form:

```bash
node scripts/google-voice-sms-records.js --itemId 't.+17025038136' --authuser 1 --format md
```

## Start a call via logged-in browser

Dry run first:

```bash
GV_CDP_URL=http://127.0.0.1:19222 \
node scripts/google-voice-start-call.js --number '+1234567890' --authuser 0 --dry-run
```

After explicit approval, remove `--dry-run`.

## Optional audio-injection call mode

Requires a private cookie export outside the repo, plus `puppeteer-core`, Chromium, `ffmpeg`, and `edge-tts` for text-to-speech.

```bash
GV_COOKIE_PATH=/private/google_voice_cookies.json \
scripts/google-voice-call-audio.sh \
  --number '+1234567890' \
  --text 'approved message' \
  --duration 60 \
  --authuser 0 \
  --dry-run
```

After explicit approval, remove `--dry-run`.

Use local audio instead of TTS:

```bash
GV_COOKIE_PATH=/private/google_voice_cookies.json \
scripts/google-voice-call-audio.sh \
  --number '+1234567890' \
  --audio /path/to/audio.wav \
  --duration 60 \
  --authuser 0
```

## MCP server

```bash
GV_API_KEY='<local-web-api-key>' \
GV_AUTH_MODE=browser \
GV_CDP_URL=http://127.0.0.1:19222 \
node scripts/google-voice-mcp.js
```

Exposed tools:

- `gv_list_threads`
- `gv_get_thread`
- `gv_send_sms`
- `gv_raw_call`

## HAR analysis

```bash
python3 scripts/analyze_voice_har.py ~/Downloads/har/voice.google.com.har
```

Reference notes:

- `references/har-endpoints.md`
- `references/call-har-endpoints.md`

## License

MIT-0, free to use, modify, and redistribute.
