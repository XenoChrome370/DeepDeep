DEEPDEEP — private AI on your own computer
==========================================

WHAT IT IS
  A small AI assistant that runs completely on this computer.
  No account, no API key, no cloud. Your chats stay in this folder.

HOW TO START
  1. Copy this whole folder onto your computer (or run it from the USB drive).
  2. Double-click  "START DeepDeep.bat".
  3. Wait ~10-30 seconds for "Local · ready" in the sidebar.
  4. Your browser opens http://127.0.0.1:5000 — start typing.
  Keep the black window open while you use it; close it to stop.

  For the pretty guide, open  "START HERE.html".
  Terminal version:  "START DeepDeep (Terminal).bat"
  Something wrong?   "CHECK setup.bat"

A FEW THINGS TO TRY
  - Type  /  in the message box to see all commands.
  - /remember favorite=blue      remember a fact about you
  - /add C:\path\to\notes.md     make a text file searchable
  - /web today's weather in Beijing   online answer with sources
  - Attach files with the paperclip (txt, md, py, json, csv; 2 MB max each)

WHAT YOU NEED
  Windows 10/11 64-bit, ~4 GB free RAM, ~3.5 GB disk.
  Works offline. Internet only helps for fresh questions (web research).

PRIVACY
  Everything lives in  app\data\  (chats, facts, indexed files).
  The model lives in  app\model\ and is never uploaded.
  To start fresh: delete  app\data\deepdeep.db*  and  app\data\index.json.

FULL GUIDE
  app\docs\WINDOWS-GUIDE.md
