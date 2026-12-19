# MEMORA AI — Classic Edition

This version keeps the original MEMORA AI visual identity: dark navy background, teal/violet accents, compact left navigation, dark cards and the same incident-intelligence language.

## Start (Windows)
1. Extract the ZIP.
2. Open this folder in VS Code.
3. Double-click `run.bat`, or open a terminal and run:
   ```
   python -m venv .venv
   .venv\\Scripts\\activate
   pip install -r requirements.txt
   copy .env.example .env
   python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
4. Open http://127.0.0.1:8000
5. API docs: http://127.0.0.1:8000/docs

## Hindsight
The backend calls Hindsight Retain after incident creation and verified solution updates, and Recall during chat, memory search and graph generation. Configure the endpoint, API key and bank ID from your Hindsight deployment in `.env`. The Hindsight SDK is installed by requirements. A successful API request is needed to prove the connection; the status page alone is not a connectivity guarantee.

## Chatbot
The UI is a ChatGPT-style conversational interface with message history in the active browser session, Enter-to-send, Shift+Enter for newline, new-chat control, suggested prompts and recalled-memory evidence. For real LLM responses configure an OpenAI-compatible chat-completions provider using `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`. Without this, safe demo guidance is returned and the UI reports demo mode. Never put keys in browser JavaScript.

## Memory graph
The graph creates nodes from actual local incident records, verified fixes and Hindsight recall results. Edges represent verified resolution relationships, possible duplicates and explicit incident references in recalled memory text. It does not fabricate Hindsight nodes. Refresh after retaining memories.

## Implemented
- Original theme and navigation retained
- Incident reporting, search and filtering
- Possible duplicate flagging
- Root cause and solution tracking with verification guard
- Hindsight Retain / Recall adapter
- Chat assistant with recalled memory context
- Connected-node memory graph
- Category recurrence insights
- Notifications, incident timeline and audit trail
- File upload; TXT/LOG/CSV contents retained to Hindsight
- Dashboard and transparent financial totals

## Important
- This is a fast hackathon/demo build, not production-secure. Authentication and enforced employee/IT/admin role permissions are not yet implemented.
- Hindsight SDK method signatures and constructor options can vary by deployed SDK release. If your environment's SDK version differs, use the current official Hindsight SDK docs and adapt the adapter. Do not claim it is live until Retain and Recall succeed.
- PDF/image/audio/video files are stored but not OCR/transcribed by this build. TXT/LOG/CSV are passed to Hindsight.
- Existing SQLite databases may need a backup and migration if their schema differs.
