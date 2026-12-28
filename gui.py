"""Flask web interface for DeepDeep."""

from __future__ import annotations

import json
import os
import queue
import threading

from flask import Flask, Response, jsonify, render_template, request

from application import (
    AttachmentError,
    ConversationNotFound,
    ConversationService,
    ModelUnavailable,
)
from config import HOST, PORT


def create_app(brain, user_id: str = "local_user") -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024
    service = ConversationService(brain, user_id)
    app.config["DEEPDEEP_SERVICE"] = service
    app.config["DEEPDEEP_BRAIN"] = brain
    service.start_model_loading()

    def error(message: str, status: int = 400):
        return jsonify({"error": message}), status

    @app.after_request
    def add_headers(response):
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/favicon.ico")
    def favicon():
        return app.send_static_file("favicon.svg")

    @app.get("/api/status")
    def status():
        docs = brain.rag.sources()
        return jsonify(
            {
                "loaded": service.loaded,
                "status": service.status,
                "error": service.state.get("error"),
                "model": brain.model_source,
                "device": brain.device,
                "web_enabled": bool(brain.web_enabled),
                "documents": len(docs),
                "user": user_id,
            }
        )

    @app.get("/api/conversations")
    def list_conversations():
        return jsonify({"conversations": service.list_conversations()})

    @app.post("/api/conversations")
    def create_conversation():
        conversation_id = service.create_conversation()
        return jsonify({"conversation_id": conversation_id}), 201

    @app.get("/api/conversations/<conversation_id>/messages")
    def get_messages(conversation_id: str):
        try:
            messages = service.conversation_messages(conversation_id)
        except ConversationNotFound:
            return error("Conversation not found", 404)
        return jsonify(
            {
                "messages": [
                    {
                        "id": item.get("id"),
                        "role": item["role"],
                        "content": item["content"],
                        "timestamp": item.get("timestamp"),
                    }
                    for item in messages
                ]
            }
        )

    @app.patch("/api/conversations/<conversation_id>")
    def rename_conversation(conversation_id: str):
        payload = request.get_json(silent=True) or {}
        title = (payload.get("title") or "").strip()
        if not title:
            return error("Give the conversation a title first.")
        try:
            service.rename_conversation(conversation_id, title)
        except ConversationNotFound:
            return error("Conversation not found", 404)
        return jsonify({"ok": True})

    @app.delete("/api/conversations/<conversation_id>")
    def delete_conversation(conversation_id: str):
        try:
            service.delete_conversation(conversation_id)
        except ConversationNotFound:
            return error("Conversation not found", 404)
        return jsonify({"ok": True})

    @app.post("/api/conversations/<conversation_id>/clear")
    def clear_conversation(conversation_id: str):
        try:
            service.handle_message(conversation_id, "/clear")
        except ConversationNotFound:
            return error("Conversation not found", 404)
        return jsonify({"ok": True})

    @app.post("/api/conversations/<conversation_id>/messages")
    def send_message(conversation_id: str):
        try:
            service.require_conversation(conversation_id)
        except ConversationNotFound:
            return error("Conversation not found", 404)

        message = (request.form.get("message") or "").strip()
        uploads = request.files.getlist("files")
        if not message and not uploads:
            return error("Type a message first.")

        def stream():
            events: queue.Queue = queue.Queue()

            def progress(stage: str) -> None:
                events.put({"type": "stage", "stage": stage})

            def worker() -> None:
                try:
                    service.handle_message(
                        conversation_id, message, uploads, progress=progress
                    )
                    messages = service.conversation_messages(conversation_id)
                    reply = None
                    if messages and messages[-1]["role"] == "assistant":
                        reply = messages[-1]["content"]
                    events.put(
                        {
                            "type": "done",
                            "reply": reply,
                            "conversations": service.list_conversations(),
                        }
                    )
                except (AttachmentError, ModelUnavailable, ValueError) as exc:
                    events.put({"type": "error", "message": str(exc)})
                except Exception as exc:  # pragma: no cover - defensive
                    events.put(
                        {
                            "type": "error",
                            "message": f"DeepDeep hit an unexpected problem: {exc}",
                        }
                    )
                finally:
                    events.put(None)

            threading.Thread(target=worker, daemon=True).start()
            yield ": connected\n\n"
            while True:
                item = events.get()
                if item is None:
                    break
                yield "data: " + json.dumps(item, ensure_ascii=False) + "\n\n"

        return Response(
            stream(),
            mimetype="text/event-stream",
            headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
        )

    return app


def run_gui(brain, user_id: str = "local_user") -> None:
    app = create_app(brain, user_id)
    print(f"DeepDeep web interface: http://{HOST}:{PORT}")
    app.run(host=HOST, port=PORT, threaded=True, debug=False, use_reloader=False)
