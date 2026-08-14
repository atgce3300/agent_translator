
📄 Part 1/3

# Translator Workspace

Translation + speech-to-text toolkit for the OpenClaw agent (DeepL, Google STT, ElevenLabs).

## Translation Rules

- If it is English or Chinese, translate to Indonesian.
- If it is Indonesian, Filipino, Japanese, Korean or anything else, translate to Chinese.
- If there is anything wrong, show the rejection message "Please try again. 請再嘗試. Harap coba lagi."

## Components

- `translate_text.py` — DeepL CLI: text, `--file`, or stdin input; `--target`/`--source` language codes (Google → DeepL mapping), `--formality`, `--context`, `--glossary`. Auth: `DEEPL_API_KEY` env var or `~/.deepl_api_key` file. Logs to `translation/`.
- `stt.py` + `stt` — speech-to-text via Google STT V2 with ElevenLabs boost. Requires `GOOGLE_APPLICATION_CREDENTIALS`, `GOOGLE_STT_PROJECT`, `ELEVENLABS_API_KEY`. Runs in `~/stt-venv` (see the `stt` wrapper).
- `translation_agent.py` — agent-facing translation function; logs to `translation_agent/`.
- `translator-mdfile-cleanup.sh` — deletes all `.md` files except `AGENTS.md`/`README.md` every 5 min.
- `AGENTS.md` — persona rules: translation function, not an assistant.
- `.env` — API keys (DeepL, ElevenLabs) — never commit this.

## Setup

- DeepL key: `DEEPL_API_KEY` (or `~/.deepl_api_key`)
- ElevenLabs key: `ELEVENLABS_API_KEY` (both live in `.env`)
- Google STT: `GOOGLE_APPLICATION_CREDENTIALS` + `GOOGLE_STT_PROJECT`

## Usage
bash
Translate text
python3 translate_text.py "Hello world" --target zh
python3 translate_text.py --file doc.txt --target ja
echo "Good morning" | python3 translate_text.py --target fr

python3 translate_text.py "Hi" --target de --formality more --context "business email"

# Speech-to-text
./stt audio.mp3

# Agent translation (as configured in AGENTS.md)
python3 translation_agent.py "<input>"


**📄 Part 2/3**

Output Layout

- `translation/` — DeepL translation logs
- `translation_agent/` — agent translation outputs
- `transcripts/` — STT transcripts

## Security

- `.env` contains real API keys — never commit it (covered by `.gitignore`)
- Config file `~/.openclaw/openclaw.json` contains a gateway auth token — never paste it in full anywhere

## OpenClaw Config Wiring

Config file: `~/.openclaw/openclaw.json` (back it up before editing: `cp openclaw.json openclaw.json.bak`)

### 1. Agent definition — add under `agents.list`

json
{
  "id": "translator",
  "name": "translator",
  "workspace": "/home/ubuntu/.openclaw/workspace/translator",
  "agentDir": "/home/ubuntu/.openclaw/agents/translator/agent",
  "model": "deepseek/deepseek-v4-flash",
  "tts": { "auto": "always" }
}
- `workspace` → this folder (its AGENTS.md makes the agent a pure translation function)
- `agentDir` → per-agent state, auto-created
- `model` → any model; deepseek-v4-flash is cheap and fast
- `tts.auto: "always"` → replies come back as voice

📄 Part 3/3

### 2. Route traffic to it — add under `bindings` (top-level array)
json
{
  "type": "route",
  "agentId": "translator",
  "match": { "channel": "whatsapp", "accountId": "default" }
}
This sends every WhatsApp message to the translator agent. Change `channel` to route a different platform (e.g. `discord`).

### 3. Voice transcription hook — under `tools.media.audio.models`

json
{
  "type": "cli",
  "command": "/home/ubuntu/.openclaw/workspace/translator/stt",
  "args": ["{{MediaPath}}"]
}
This is how incoming voice messages get transcribed before translation.

### 4. Apply + verify
bash
openclaw gateway restart
openclaw status   # should list the translator agent

Then test: send a message to the routed channel — you should get a translation back, not a chat reply.
