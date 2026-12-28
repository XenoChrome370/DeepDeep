# DeepDeep

DeepDeep is a private local AI assistant: a small model that runs on your own
computer, remembers your conversations, searches your documents, and can look
things up online when you ask.

- local **Qwen 2.5 1.5B Instruct** model (no API keys, no accounts)
- SQLite conversation memory plus lightweight facts (`/remember key=value`)
- local document retrieval over `.txt`, `.md`, `.py`, `.json`, `.csv` files
- a dark, keyboard-friendly web interface and a terminal interface
- multiple saved conversations, attachments and rename/delete controls
- offline-by-default runtime; web research only when available
- optional web research that cites source URLs

## Quick start (macOS / Linux)

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

python main.py --download-model   # one-time download, needs internet
python main.py                    # terminal chat
python main.py --gui              # browser UI at http://127.0.0.1:5000
python main.py --check            # verify setup without loading the model
```

If `huggingface.co` is slow or blocked, download through a mirror:

```bash
export HF_ENDPOINT=https://hf-mirror.com
python main.py --download-model
```

After the one-time download, normal launches use `local_files_only` and do not
contact the model hub.

## Quick start (Windows)

See `docs/WINDOWS-GUIDE.md` and the ready-to-use folder described there: it
bundles a portable Python, all packages and the model, so no installation is
needed — unzip and double-click `START DeepDeep.bat`.

## Web interface

`python main.py --gui` serves a single-page app:

- sidebar of saved conversations, live model status chip, web/doc indicators;
- streaming progress (processing stages + elapsed time) while the local model works;
- Markdown rendering, code blocks, and clickable source cards for web answers;
- composer with a `/` command picker, file attachments and IME-safe Enter handling;
- rename (pencil or double-click title), clear and delete conversations;
- responsive layout with a slide-in sidebar on small screens.

Keyboard: `Enter` sends, `Shift+Enter` inserts a newline, `Cmd/Ctrl+K` starts a
new conversation, `Esc` closes menus.

## Web research

At startup DeepDeep checks whether Bing is reachable and sets
`DEEPDEEP_ALLOW_WEB` accordingly. Questions that look time-sensitive (news,
weather, prices, "latest", recommendations, comparisons…) search Bing and fetch
readable page text before answering, adding inline `[1]`, `[2]` citations and a
`Sources` section with the original URLs. `/web your question` forces a lookup.
If Bing is unreachable, automatic web search is disabled and local chat keeps
working. Results that don't share any meaningful term with the question are
discarded, and when Bing returns nothing usable DeepDeep falls back to
DuckDuckGo's instant answers and the Wikipedia search API.

## Add your own knowledge

Put files in `data/docs/`, then use `/add path/to/file` once. For example:

```text
/add data/docs/my-project-notes.md
```

The index is stored locally in `data/index.json` (plain JSON, no embeddings API).

## Attachments

The web composer can attach up to ten UTF-8 text, Markdown, Python, JSON or CSV
files (2 MB each, 80,000 total characters). Attachments are read for that
request only; use `/add` to keep a file in the persistent retrieval index.

## Commands

`/help`, `/clear`, `/remember key=value`, `/add path`, `/sources`, `/web question`
and `/quit` (terminal). In the GUI, type `/` in the composer for the picker.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DEEPDEEP_MODEL` | `Qwen/Qwen2.5-1.5B-Instruct` | model id |
| `DEEPDEEP_HOST` / `DEEPDEEP_PORT` | `127.0.0.1` / `5000` | Flask binding |
| `DEEPDEEP_DEVICE` | auto (`cuda`/`mps`/`cpu`) | inference device |
| `DEEPDEEP_ALLOW_WEB` | auto-detect | force web research on/off |
| `DEEPDEEP_ALLOW_DOWNLOAD` | `1` | allow model hub access |
| `DEEPDEEP_AUTO_RENAME_CHATS` | `1` | title chats from first message |
| `DEEPDEEP_MAX_NEW_TOKENS` | `512` | reply length cap |
| `DEEPDEEP_DATA_DIR` | `./data` | memory, index and docs location |
| `HF_ENDPOINT` | huggingface.co | set to `https://hf-mirror.com` if needed |

## Docker

```bash
docker compose up --build
```

The `data/` folder and Hugging Face cache are mounted as volumes.

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests run offline and use a stub model.

## Important limits

DeepDeep is a local model runner with memory and retrieval, not a custom-trained
foundation model. A 1.5B model is fast on modest hardware but has the knowledge
limits of its size — give it `/add`ed documents or use web research for fresh or
specific facts.
