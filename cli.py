"""Terminal interface for DeepDeep."""

from __future__ import annotations

from application import (
    AttachmentError,
    Attachment,
    ConversationService,
    ModelUnavailable,
)
from config import MODEL_ID

try:
    from colorama import Fore, Style, init as colorama_init

    colorama_init()
except Exception:  # pragma: no cover - colour is optional

    class _Plain:
        def __getattr__(self, _name):
            return ""

    Fore = Style = _Plain()


HELP = """
Commands
  /help              show this help
  /clear             clear the current conversation
  /remember key=val  remember a fact about you
  /add path          index a local text file for retrieval
  /sources           list indexed documents
  /web question      force a web search for this question
  /quit              exit
"""


class _InlineUpload:
    """File-like object accepted by read_attachments for /attach."""

    def __init__(self, path):
        self.filename = path.name
        self._data = path.read_bytes()
        self._pos = 0

    def read(self, size=-1):
        if size is None or size < 0:
            chunk = self._data[self._pos :]
        else:
            chunk = self._data[self._pos : self._pos + size]
        self._pos += len(chunk)
        return chunk


def run_cli(brain, user_id: str = "local_user") -> None:
    service = ConversationService(brain, user_id)
    conversation_id = service.ensure_conversation()
    print(Fore.CYAN + "\nDeepDeep" + Style.RESET_ALL + f"  ·  {MODEL_ID}")
    print(f"Web research: {'on' if brain.web_enabled else 'off'}  |  type /help for commands\n")
    try:
        while True:
            try:
                message = input(Fore.GREEN + "you › " + Style.RESET_ALL).strip()
            except EOFError:
                break
            if not message:
                continue
            if message in {"/quit", "/exit"}:
                break
            if message == "/help":
                print(HELP)
                continue
            try:
                service.handle_message(conversation_id, message)
                messages = service.conversation_messages(conversation_id)
                if messages and messages[-1]["role"] == "assistant":
                    print(Fore.CYAN + "\ndeepdeep › " + Style.RESET_ALL + messages[-1]["content"] + "\n")
            except (ValueError, ModelUnavailable, AttachmentError) as exc:
                print(Fore.RED + f"error: {exc}" + Style.RESET_ALL)
    except KeyboardInterrupt:
        print()
    finally:
        service.close()
