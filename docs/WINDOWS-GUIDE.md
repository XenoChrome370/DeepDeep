# DeepDeep on Windows — Guide

DeepDeep is a private AI assistant that runs entirely on your own PC. It uses a
small local model (Qwen 2.5 1.5B Instruct), remembers your chats, can search
files you give it, and can look things up online when you ask. Nothing is sent
to a cloud AI service, and no account or API key is needed.

The USB package (`DeepDeep-Windows`) is fully self-contained: it includes a
portable Python, every required package, and the model. You do not need to
install Python or download anything.

## 1. Start it

1. Copy the whole `DeepDeep-Windows` folder to your computer (Desktop is fine).
   You can also run it straight from the USB drive — starting will be slower.
2. Double-click **`START DeepDeep.bat`**.
3. Wait about 10–30 seconds while the model warms up (the sidebar says
   "Warming up the model…", then turns green: "Local · ready").
4. Your browser opens `http://127.0.0.1:5000` automatically. If it does not,
   open that address yourself.
5. Type a message and press Enter.

Keep the black console window open while you use DeepDeep — that is the local
server. Close it (or press `Ctrl+C`) when you are done.

### Prefer the terminal version?

Double-click **`START DeepDeep (Terminal).bat`** and chat in the console.

### Check the setup

If something goes wrong, double-click **`CHECK setup.bat`**. It prints the
Python version, model path, device and whether Bing (web research) is reachable,
without loading the model.

## 2. What you need

- Windows 10 or 11, 64-bit.
- About 4 GB of free RAM (the model uses roughly 1.5–2.5 GB while running).
- About 3.5 GB of free disk space for the folder.
- No internet is required. If the internet is available, fresh questions
  (news, weather, prices, "latest…") can use Bing and show sources.

A CPU is enough. A dedicated graphics card is used automatically if PyTorch can
see one; otherwise DeepDeep runs on the CPU (answers take a few seconds each).

## 3. A tour of the interface

- **Sidebar** — every conversation is saved locally. Click one to continue it,
  hover and click the bin to delete it, or press **New conversation**.
  At the bottom you see the live model status, whether web research is on, and
  how many documents are indexed.
- **Chat** — answers render Markdown (lists, code blocks, tables). Web answers
  include numbered citations and a **Sources** list of clickable links.
  Each answer has a **Copy** button.
- **Composer** — type a message, press `Enter` to send, `Shift+Enter` for a new
  line. The paperclip attaches up to 10 `.txt/.md/.py/.json/.csv` files (max
  2 MB each) for that question only. Type `/` for the command picker.
- **Title bar** — the pencil (or double-clicking the title) renames the chat;
  the bin clears all messages in it.
- **Shortcuts** — `Cmd/Ctrl+K` = new conversation, `Esc` = close menus.

## 4. Commands

| Command | What it does |
|---|---|
| `/remember key=value` | Save a fact about you (e.g. `/remember favorite=blue`) |
| `/add path\to\file` | Index a text file so DeepDeep can retrieve it later |
| `/sources` | List indexed documents |
| `/web your question` | Force an online search with cited sources |
| `/clear` | Clear the current conversation |
| `/help`, `/quit` | Terminal only |

To add your own knowledge permanently: put text files (`.txt`, `.md`, `.py`,
`.json`, `.csv`) in `app\data\docs\`, then send `/add data/docs/yourfile.md`
once. Typing plain absolute paths also works, for example:
`/add C:\Users\You\Desktop\notes.md`.

## 5. Privacy and offline behaviour

- Conversations, remembered facts and the document index live in `app\data\`
  on this computer. Nothing is uploaded.
- The model files live in `app\model\`. Normal launches never contact the
  model hub; DeepDeep runs in offline mode.
- Web research only runs if Bing is reachable and you ask something
  time-sensitive (or use `/web`). If the PC is offline, DeepDeep simply answers
  from the local model and your documents.

## 6. Troubleshooting

| Problem | Fix |
|---|---|
| Page does not open | Wait for "Local · ready", then open `http://127.0.0.1:5000` manually. Make sure `DEEPDEEP_PORT` in `START DeepDeep.bat` is not used by another app. |
| "Port 5000 already in use" | Right-click `START DeepDeep.bat` → Edit, change `set "DEEPDEEP_PORT=5000"` to `5001` (in both places where it appears), save, restart. |
| Console window closes immediately | Run `CHECK setup.bat` and read the message; check that you extracted/copied the entire folder (not just some files). |
| First answer is very slow | The model is warming up; the first request also fills the CPU cache. Later answers are faster. Close other heavy apps. |
| Answers are cut off or too long | Set `DEEPDEEP_MAX_NEW_TOKENS=1024` in `START DeepDeep.bat` for longer replies (slower). |
| Web answers missing | No internet, or Bing blocked. Local chat still works. Use `/web question` to retry. |
| Antivirus warning about `.bat` | These are plain text launchers; open them in Notepad to verify. |
| Error about missing `c10.dll` / VCRUNTIME | Install Microsoft's free "Visual C++ Redistributable (x64)" once, then restart DeepDeep. Most Windows PCs already have it. |
| Start fresh | Close DeepDeep, delete `app\data\deepdeep.db*` and `app\data\index.json`. Next launch starts clean. |

## 7. What is in the folder

```
DeepDeep-Windows\
  START HERE.html            pretty guide (open in any browser)
  START DeepDeep.bat         one-click local server + browser UI
  START DeepDeep (Terminal).bat
  CHECK setup.bat            diagnostics without loading the model
  README.txt                 short text version of this guide
  app\
    main.py ... gui.py ...   DeepDeep source (Python)
    templates\, static\      the web interface
    docs\WINDOWS-GUIDE.md    this guide
    data\                    your chats, facts, indexed docs (empty at first)
    model\                   the local model (Qwen 2.5 1.5B Instruct)
    python\                  portable Python 3.11 + all packages
```

That's everything. Close the console window when finished, and enjoy having
your own little AI on your computer.

— Built with care. DeepDeep
