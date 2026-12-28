/* DeepDeep web client */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const state = {
    conversations: [],
    currentId: null,
    sending: false,
    files: [],
    status: null,
    renaming: false,
    pickerIndex: 0,
  };

  const el = {
    app: $(".app"),
    sidebar: $("#sidebar"),
    scrim: $("#scrim"),
    menuBtn: $("#menuBtn"),
    sidebarClose: $("#sidebarClose"),
    newChat: $("#newChat"),
    convList: $("#convList"),
    convCount: $("#convCount"),
    statusCard: $("#modelCard"),
    statusLabel: $("#statusLabel"),
    modelName: $("#modelName"),
    webChip: $("#webChip"),
    docsChip: $("#docsChip"),
    chatTitle: $("#chatTitle"),
    renameBtn: $("#renameBtn"),
    clearBtn: $("#clearBtn"),
    chat: $("#chat"),
    emptyState: $("#emptyState"),
    messages: $("#messages"),
    composer: $("#composer"),
    input: $("#input"),
    sendBtn: $("#sendBtn"),
    attachBtn: $("#attachBtn"),
    attachRow: $("#attachRow"),
    fileInput: $("#fileInput"),
    cmdPicker: $("#cmdPicker"),
    elapsed: $("#elapsed"),
    toasts: $("#toasts"),
    suggestions: $("#suggestions"),
  };

  const COMMANDS = [
    { cmd: "/clear", desc: "Clear every message in this conversation" },
    { cmd: "/remember key=value", desc: "Store a fact about you and reuse it in future chats" },
    { cmd: "/add path/to/file", desc: "Index a local text file for retrieval" },
    { cmd: "/sources", desc: "List the documents currently indexed" },
    { cmd: "/web question", desc: "Force an online lookup with cited sources" },
  ];

  const ACCEPTED = [".txt", ".md", ".py", ".json", ".csv"];
  const MAX_FILE_BYTES = 2 * 1024 * 1024;
  const MAX_FILES = 10;

  /* ---------------- helpers ---------------- */
  const escapeHtml = (value) =>
    String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");

  const icon = (id, cls = "") =>
    `<svg class="${cls}" aria-hidden="true"><use href="#i-${id}"/></svg>`;

  function relativeTime(iso) {
    if (!iso) return "";
    const then = new Date(iso).getTime();
    if (Number.isNaN(then)) return "";
    const diff = Math.max(0, Date.now() - then);
    const min = Math.floor(diff / 60000);
    if (min < 1) return "just now";
    if (min < 60) return `${min}m ago`;
    const hrs = Math.floor(min / 60);
    if (hrs < 24) return `${hrs}h ago`;
    const days = Math.floor(hrs / 24);
    if (days < 7) return `${days}d ago`;
    return new Date(then).toLocaleDateString();
  }

  function toast(message, type = "error") {
    const node = document.createElement("div");
    node.className = `toast ${type === "info" ? "info" : ""}`;
    node.setAttribute("role", "alert");
    node.innerHTML = `<span>${escapeHtml(message)}</span><button type="button" aria-label="Dismiss">×</button>`;
    node.querySelector("button").addEventListener("click", () => node.remove());
    el.toasts.appendChild(node);
    if (type === "info") setTimeout(() => node.remove(), 4000);
  }

  async function api(path, options = {}) {
    const response = await fetch(path, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || `Request failed (${response.status})`);
    }
    return data;
  }

  /* ---------------- markdown ---------------- */
  function renderInline(text) {
    let out = escapeHtml(text);
    out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
    out = out.replace(
      /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
      '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>'
    );
    out = out.replace(
      /(^|[\s(])(https?:\/\/[^\s<)]+)/g,
      '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>'
    );
    return out;
  }

  function renderMarkdown(source) {
    const blocks = [];
    let text = String(source || "").replace(/\r\n/g, "\n");
    text = text.replace(/```(\w+)?\n?([\s\S]*?)```/g, (_m, _lang, code) => {
      blocks.push(`<pre><code>${escapeHtml(code.replace(/\n$/, ""))}</code></pre>`);
      return `\u0000BLOCK${blocks.length - 1}\u0000`;
    });

    const lines = text.split("\n");
    const html = [];
    let list = null; // "ul" | "ol"
    let paragraph = [];
    let quote = [];

    const flushParagraph = () => {
      if (paragraph.length) {
        html.push(`<p>${renderInline(paragraph.join("\n")).replace(/\n/g, "<br>")}</p>`);
        paragraph = [];
      }
    };
    const flushQuote = () => {
      if (quote.length) {
        html.push(`<blockquote>${renderInline(quote.join(" "))}</blockquote>`);
        quote = [];
      }
    };
    const closeList = () => {
      if (list) {
        html.push(`</${list}>`);
        list = null;
      }
    };

    for (const raw of lines) {
      const line = raw;
      const trimmed = line.trim();
      if (/^\u0000BLOCK\d+\u0000$/.test(trimmed)) {
        flushParagraph(); flushQuote(); closeList();
        html.push(trimmed);
        continue;
      }
      if (!trimmed) {
        flushParagraph(); flushQuote(); closeList();
        continue;
      }
      const heading = trimmed.match(/^(#{1,3})\s+(.*)$/);
      if (heading) {
        flushParagraph(); flushQuote(); closeList();
        const level = heading[1].length;
        html.push(`<h${level}>${renderInline(heading[2])}</h${level}>`);
        continue;
      }
      if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
        flushParagraph(); flushQuote(); closeList();
        html.push("<hr>");
        continue;
      }
      const quoteMatch = trimmed.match(/^>\s?(.*)$/);
      if (quoteMatch) {
        flushParagraph(); closeList();
        quote.push(quoteMatch[1]);
        continue;
      }
      flushQuote();
      const bullet = trimmed.match(/^[-*•]\s+(.*)$/);
      const numbered = trimmed.match(/^\d+[.)]\s+(.*)$/);
      if (bullet || numbered) {
        flushParagraph();
        const wanted = bullet ? "ul" : "ol";
        if (list && list !== wanted) closeList();
        if (!list) {
          list = wanted;
          html.push(`<${wanted}>`);
        }
        html.push(`<li>${renderInline((bullet || numbered)[1])}</li>`);
        continue;
      }
      closeList();
      paragraph.push(trimmed);
    }
    flushParagraph(); flushQuote(); closeList();

    let result = html.join("");
    result = result.replace(/\u0000BLOCK(\d+)\u0000/g, (_m, index) => blocks[Number(index)]);
    return result;
  }

  /* Splits a trailing "Sources\n[1] Title - https://..." footer out of the reply. */
  function splitSources(content) {
    const match = String(content).match(/\n{1,2}Sources\n((?:\[\d+\][\s\S]*)?)$/);
    if (!match) return { body: content, sources: [] };
    const sources = [];
    for (const line of match[1].split("\n")) {
      const m = line.trim().match(/^\[(\d+)\]\s+(.*?)\s+-\s+(https?:\/\/\S+)\s*$/);
      if (m) {
        sources.push({ n: m[1], title: m[2], url: m[3] });
      } else if (line.trim() && !/^\[\d+\]/.test(line.trim())) {
        return { body: content, sources: [] };
      }
    }
    if (!sources.length) return { body: content, sources: [] };
    return { body: content.slice(0, match.index), sources };
  }

  function buildAssistantContent(content) {
    const { body, sources } = splitSources(content);
    const wrapper = document.createElement("div");
    wrapper.innerHTML = renderMarkdown(body.trim());
    if (sources.length) {
      const block = document.createElement("div");
      block.className = "sources";
      block.innerHTML = `<div class="sources-title">Sources</div>`;
      for (const src of sources) {
        const host = (() => {
          try { return new URL(src.url).hostname.replace(/^www\./, ""); } catch { return src.url; }
        })();
        const link = document.createElement("a");
        link.className = "source-link";
        link.href = src.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.innerHTML =
          `<span class="source-num">${escapeHtml(src.n)}</span>` +
          `<span class="source-text"><strong>${escapeHtml(src.title)}</strong>` +
          `<small>${escapeHtml(host)}</small></span>`;
        block.appendChild(link);
      }
      wrapper.appendChild(block);
    }
    return wrapper;
  }

  /* ---------------- messages ---------------- */
  function scrollToBottom(force = false) {
    const nearBottom =
      el.chat.scrollHeight - el.chat.scrollTop - el.chat.clientHeight < 160;
    if (force || nearBottom) {
      el.chat.scrollTop = el.chat.scrollHeight;
    }
  }

  function updateEmptyState() {
    const hasMessages = el.messages.childElementCount > 0;
    el.emptyState.hidden = hasMessages;
  }

  function appendUserMessage(content) {
    const node = document.createElement("article");
    node.className = "msg msg-user";
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.textContent = content;
    node.appendChild(bubble);
    el.messages.appendChild(node);
    updateEmptyState();
    scrollToBottom(true);
  }

  function appendAssistantMessage(content, animate = false) {
    const node = document.createElement("article");
    node.className = "msg msg-ai";
    node.innerHTML = `<div class="avatar">${icon("logo")}</div>`;
    const body = document.createElement("div");
    body.className = "msg-body";
    body.innerHTML = `<div class="msg-meta"><strong>DeepDeep</strong><span>local model</span></div>`;
    const contentEl = document.createElement("div");
    contentEl.className = "content";
    contentEl.appendChild(buildAssistantContent(content));
    if (animate) contentEl.classList.add("reveal");
    body.appendChild(contentEl);

    const actions = document.createElement("div");
    actions.className = "msg-actions";
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "mini-btn";
    copyBtn.innerHTML = `${icon("copy")}<span>Copy</span>`;
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(content);
        copyBtn.innerHTML = `${icon("check")}<span>Copied</span>`;
        setTimeout(() => {
          copyBtn.innerHTML = `${icon("copy")}<span>Copy</span>`;
        }, 1600);
      } catch {
        toast("Could not copy to the clipboard on this browser.");
      }
    });
    actions.appendChild(copyBtn);
    body.appendChild(actions);

    node.appendChild(body);
    el.messages.appendChild(node);
    updateEmptyState();
    scrollToBottom(true);
  }

  function renderMessages(messages) {
    el.messages.innerHTML = "";
    for (const message of messages) {
      if (message.role === "user") {
        appendUserMessage(message.content);
      } else {
        appendAssistantMessage(message.content);
      }
    }
    updateEmptyState();
  }

  function createThinking() {
    const node = document.createElement("article");
    node.className = "msg msg-ai";
    node.id = "thinkingMsg";
    node.innerHTML =
      `<div class="avatar">${icon("logo")}</div>` +
      `<div class="msg-body"><div class="thinking-panel" role="status">` +
      `<span class="spinner" aria-hidden="true"></span>` +
      `<span class="stage-text">Thinking locally…</span>` +
      `<span class="thinking-time">0.0s</span>` +
      `</div></div>`;
    el.messages.appendChild(node);
    updateEmptyState();
    scrollToBottom(true);

    const started = performance.now();
    const timer = setInterval(() => {
      const seconds = ((performance.now() - started) / 1000).toFixed(1);
      const timeEl = node.querySelector(".thinking-time");
      if (timeEl) timeEl.textContent = `${seconds}s`;
    }, 100);

    return {
      node,
      setStage(text) {
        const stageEl = node.querySelector(".stage-text");
        if (stageEl) stageEl.textContent = `${text}…`;
      },
      remove() {
        clearInterval(timer);
        node.remove();
        updateEmptyState();
      },
    };
  }

  /* ---------------- sidebar ---------------- */
  function renderConversations() {
    el.convList.innerHTML = "";
    el.convCount.textContent = String(state.conversations.length);
    if (!state.conversations.length) {
      const empty = document.createElement("div");
      empty.className = "conv-empty";
      empty.textContent = "No conversations yet. Start one above.";
      el.convList.appendChild(empty);
      return;
    }
    for (const conv of state.conversations) {
      const item = document.createElement("div");
      item.className = "conv-item" + (conv.conversation_id === state.currentId ? " active" : "");

      const open = document.createElement("button");
      open.type = "button";
      open.className = "conv-open";
      open.innerHTML =
        `<span class="conv-title"></span><span class="conv-time"></span>`;
      open.querySelector(".conv-title").textContent = conv.title || "New conversation";
      open.querySelector(".conv-time").textContent = relativeTime(conv.updated_at);
      open.addEventListener("click", () => {
        selectConversation(conv.conversation_id);
        closeNav();
      });

      const del = document.createElement("button");
      del.type = "button";
      del.className = "conv-del";
      del.title = "Delete conversation";
      del.setAttribute("aria-label", `Delete conversation ${conv.title || ""}`);
      del.innerHTML = icon("trash");
      del.addEventListener("click", (event) => {
        event.stopPropagation();
        deleteConversation(conv);
      });

      item.append(open, del);
      el.convList.appendChild(item);
    }
  }

  function currentConversation() {
    return state.conversations.find((c) => c.conversation_id === state.currentId) || null;
  }

  function renderTitle() {
    const conv = currentConversation();
    el.chatTitle.textContent = conv ? conv.title || "New conversation" : "New conversation";
  }

  async function refreshConversations() {
    const data = await api("/api/conversations");
    state.conversations = data.conversations || [];
    if (state.currentId && !state.conversations.some((c) => c.conversation_id === state.currentId)) {
      state.currentId = state.conversations.length ? state.conversations[0].conversation_id : null;
    } else if (!state.currentId && state.conversations.length) {
      state.currentId = state.conversations[0].conversation_id;
    }
    renderConversations();
    renderTitle();
  }

  async function selectConversation(id) {
    state.currentId = id;
    renderConversations();
    renderTitle();
    if (!id) {
      el.messages.innerHTML = "";
      updateEmptyState();
      return;
    }
    try {
      const data = await api(`/api/conversations/${id}/messages`);
      renderMessages(data.messages || []);
    } catch (error) {
      toast(error.message);
    }
  }

  async function newConversation() {
    try {
      const data = await api("/api/conversations", { method: "POST" });
      await refreshConversations();
      state.currentId = data.conversation_id;
      renderConversations();
      renderTitle();
      el.messages.innerHTML = "";
      updateEmptyState();
      closeNav();
      el.input.focus();
    } catch (error) {
      toast(error.message);
    }
  }

  async function deleteConversation(conv) {
    const ok = window.confirm(`Delete “${conv.title || "New conversation"}” and all its messages?`);
    if (!ok) return;
    try {
      await api(`/api/conversations/${conv.conversation_id}`, { method: "DELETE" });
      const wasActive = conv.conversation_id === state.currentId;
      await refreshConversations();
      if (wasActive) {
        const next = state.conversations[0];
        await selectConversation(next ? next.conversation_id : null);
      }
      toast("Conversation deleted.", "info");
    } catch (error) {
      toast(error.message);
    }
  }

  function startRename() {
    if (state.renaming) return;
    const conv = currentConversation();
    if (!conv) {
      toast("Start a conversation first, then rename it.", "info");
      return;
    }
    state.renaming = true;
    const inputEl = document.createElement("input");
    inputEl.className = "title-input";
    inputEl.value = conv.title || "New conversation";
    inputEl.setAttribute("aria-label", "Conversation title");
    el.chatTitle.replaceWith(inputEl);
    inputEl.focus();
    inputEl.select();

    let finished = false;
    const finish = async (save) => {
      if (finished) return;
      finished = true;
      state.renaming = false;
      const title = inputEl.value.trim();
      inputEl.replaceWith(el.chatTitle);
      if (save && title && title !== conv.title) {
        try {
          await api(`/api/conversations/${conv.conversation_id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title }),
          });
          await refreshConversations();
        } catch (error) {
          toast(error.message);
        }
      }
      renderTitle();
    };
    inputEl.addEventListener("keydown", (event) => {
      if (event.key === "Enter") { event.preventDefault(); finish(true); }
      if (event.key === "Escape") { event.preventDefault(); finish(false); }
    });
    inputEl.addEventListener("blur", () => finish(true));
  }

  /* ---------------- attachments ---------------- */
  function renderAttachments() {
    el.attachRow.hidden = state.files.length === 0;
    el.attachRow.innerHTML = "";
    state.files.forEach((file, index) => {
      const chip = document.createElement("span");
      chip.className = "attach-chip";
      const name = document.createElement("span");
      name.textContent = file.name;
      name.title = file.name;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.setAttribute("aria-label", `Remove ${file.name}`);
      remove.innerHTML = icon("x");
      remove.addEventListener("click", () => {
        state.files.splice(index, 1);
        renderAttachments();
      });
      chip.append(name, remove);
      el.attachRow.appendChild(chip);
    });
  }

  function addFiles(fileList) {
    for (const file of Array.from(fileList)) {
      const lower = file.name.toLowerCase();
      if (!ACCEPTED.some((ext) => lower.endsWith(ext))) {
        toast(`${file.name} is not a supported text file (.txt .md .py .json .csv).`);
        continue;
      }
      if (file.size > MAX_FILE_BYTES) {
        toast(`${file.name} is larger than 2 MB.`);
        continue;
      }
      if (state.files.length >= MAX_FILES) {
        toast(`You can attach up to ${MAX_FILES} files per message.`);
        break;
      }
      if (!state.files.some((f) => f.name === file.name && f.size === file.size)) {
        state.files.push(file);
      }
    }
    renderAttachments();
  }

  /* ---------------- command picker ---------------- */
  function renderCommandPicker() {
    const value = el.input.value;
    const show = value.startsWith("/") && !/\s/.test(value);
    if (!show) {
      el.cmdPicker.hidden = true;
      return;
    }
    const matches = COMMANDS.filter((item) => item.cmd.startsWith(value));
    if (!matches.length) {
      el.cmdPicker.hidden = true;
      return;
    }
    if (state.pickerIndex >= matches.length) state.pickerIndex = 0;
    el.cmdPicker.hidden = false;
    el.cmdPicker.innerHTML = "";
    matches.forEach((item, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "cmd-item" + (index === state.pickerIndex ? " active" : "");
      button.setAttribute("role", "option");
      button.innerHTML = `<code>${escapeHtml(item.cmd.split(" ")[0])}</code><span>${escapeHtml(item.desc)}</span>`;
      button.addEventListener("click", () => applyCommand(item.cmd));
      el.cmdPicker.appendChild(button);
    });
  }

  function applyCommand(cmd) {
    if (cmd === "/clear") {
      el.input.value = "/clear";
    } else {
      el.input.value = cmd.endsWith("=value") ? cmd.replace("=value", "=") : cmd + " ";
    }
    el.cmdPicker.hidden = true;
    autoGrow();
    el.input.focus();
    el.input.setSelectionRange(el.input.value.length, el.input.value.length);
  }

  /* ---------------- composer ---------------- */
  function autoGrow() {
    el.input.style.height = "auto";
    el.input.style.height = Math.min(el.input.scrollHeight, 190) + "px";
  }

  function setSending(sending) {
    state.sending = sending;
    el.sendBtn.disabled = sending;
    el.input.disabled = sending;
    if (!sending) el.input.focus();
  }

  async function sendMessage() {
    if (state.sending) return;
    const message = el.input.value.trim();
    const files = state.files.slice();
    if (!message && !files.length) return;

    let conversationId = state.currentId;
    if (!conversationId) {
      try {
        const data = await api("/api/conversations", { method: "POST" });
        conversationId = data.conversation_id;
        state.currentId = conversationId;
      } catch (error) {
        toast(error.message);
        return;
      }
    }

    setSending(true);
    el.cmdPicker.hidden = true;
    el.elapsed.textContent = "";
    if (message) appendUserMessage(message);
    const thinking = createThinking();

    const form = new FormData();
    form.append("message", message);
    for (const file of files) form.append("files", file, file.name);

    el.input.value = "";
    state.files = [];
    renderAttachments();
    autoGrow();

    try {
      const response = await fetch(`/api/conversations/${conversationId}/messages`, {
        method: "POST",
        body: form,
      });
      if (!response.ok || !response.body) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.error || `Request failed (${response.status})`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let finished = false;

      while (!finished) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let boundary;
        while ((boundary = buffer.indexOf("\n\n")) !== -1) {
          const chunk = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const line = chunk.split("\n").find((l) => l.startsWith("data: "));
          if (!line) continue;
          let event;
          try { event = JSON.parse(line.slice(6)); } catch { continue; }
          if (event.type === "stage") {
            thinking.setStage(event.stage);
          } else if (event.type === "done") {
            finished = true;
            thinking.remove();
            if (event.reply) {
              appendAssistantMessage(event.reply, true);
            } else {
              await selectConversation(conversationId);
            }
            if (event.conversations) {
              state.conversations = event.conversations;
              renderConversations();
              renderTitle();
            } else {
              await refreshConversations();
            }
          } else if (event.type === "error") {
            finished = true;
            thinking.remove();
            toast(event.message);
            await selectConversation(conversationId);
            await refreshConversations();
          }
        }
      }
      if (!finished) {
        thinking.remove();
        await selectConversation(conversationId);
      }
    } catch (error) {
      thinking.remove();
      toast(error.message);
      await refreshConversations().catch(() => {});
      await selectConversation(conversationId).catch(() => {});
    } finally {
      setSending(false);
    }
  }

  /* ---------------- status ---------------- */
  async function refreshStatus() {
    try {
      const data = await api("/api/status");
      state.status = data;
      el.statusCard.classList.toggle("ready", !!data.loaded);
      el.statusCard.classList.toggle("failed", !data.loaded && !!data.error);
      el.statusLabel.textContent = data.status;
      const modelShort = String(data.model || "Qwen").split("/").pop();
      el.modelName.textContent = `${modelShort} · ${data.device || "cpu"}`;

      el.webChip.classList.toggle("on", !!data.web_enabled);
      el.webChip.classList.toggle("off", !data.web_enabled);
      el.webChip.querySelector("span").textContent = data.web_enabled ? "web on" : "web off";
      el.webChip.title = data.web_enabled
        ? "Web research is available and used for fresh questions"
        : "Offline: web research is disabled";

      el.docsChip.querySelector("span").textContent = `${data.documents || 0} doc${data.documents === 1 ? "" : "s"}`;
      el.docsChip.title = "Documents in the local retrieval index";

      if (data.loaded && state.sending === false) {
        el.input.placeholder = "Message DeepDeep…";
      } else if (data.error) {
        el.input.placeholder = "Model failed to load — see sidebar";
      } else if (!data.loaded) {
        el.input.placeholder = "Warming up the local model…";
      }
    } catch {
      el.statusLabel.textContent = "DeepDeep server unreachable";
      el.statusCard.classList.remove("ready");
    }
  }

  /* ---------------- mobile nav ---------------- */
  function openNav() { el.app.classList.add("nav-open"); }
  function closeNav() { el.app.classList.remove("nav-open"); }

  /* ---------------- wiring ---------------- */
  function wire() {
    el.composer.addEventListener("submit", (event) => {
      event.preventDefault();
      sendMessage();
    });

    el.input.addEventListener("input", () => {
      autoGrow();
      state.pickerIndex = 0;
      renderCommandPicker();
    });

    el.input.addEventListener("keydown", (event) => {
      const pickerOpen = !el.cmdPicker.hidden;
      if (pickerOpen) {
        const items = $$(".cmd-item", el.cmdPicker);
        if (event.key === "ArrowDown") {
          event.preventDefault();
          state.pickerIndex = (state.pickerIndex + 1) % items.length;
          renderCommandPicker();
          return;
        }
        if (event.key === "ArrowUp") {
          event.preventDefault();
          state.pickerIndex = (state.pickerIndex - 1 + items.length) % items.length;
          renderCommandPicker();
          return;
        }
        if (event.key === "Escape") {
          event.preventDefault();
          el.cmdPicker.hidden = true;
          return;
        }
        if ((event.key === "Tab" || event.key === "Enter") && items[state.pickerIndex]) {
          event.preventDefault();
          applyCommand(COMMANDS.filter((c) => c.cmd.startsWith(el.input.value))[state.pickerIndex].cmd);
          return;
        }
      }
      if (event.key !== "Enter" || event.shiftKey || event.ctrlKey || event.metaKey || event.altKey) return;
      event.preventDefault();
      // Respect IME composition (Chinese/Japanese/Korean input confirms with Enter).
      if (event.isComposing || event.keyCode === 229 || event.repeat) return;
      sendMessage();
    });

    el.attachBtn.addEventListener("click", () => el.fileInput.click());
    el.fileInput.addEventListener("change", () => {
      addFiles(el.fileInput.files);
      el.fileInput.value = "";
    });

    el.newChat.addEventListener("click", newConversation);
    el.renameBtn.addEventListener("click", startRename);
    el.clearBtn.addEventListener("click", async () => {
      const conv = currentConversation();
      if (!conv) { toast("There is nothing to clear yet.", "info"); return; }
      const ok = window.confirm("Clear all messages in this conversation?");
      if (!ok) return;
      try {
        await api(`/api/conversations/${conv.conversation_id}/clear`, { method: "POST" });
        await refreshConversations();
        await selectConversation(conv.conversation_id);
        toast("Conversation cleared.", "info");
      } catch (error) {
        toast(error.message);
      }
    });

    el.chatTitle.addEventListener("dblclick", startRename);

    el.suggestions.addEventListener("click", (event) => {
      const button = event.target.closest(".sugg");
      if (!button) return;
      el.input.value = button.dataset.prompt || "";
      autoGrow();
      el.input.focus();
      el.input.setSelectionRange(el.input.value.length, el.input.value.length);
    });

    el.menuBtn.addEventListener("click", openNav);
    el.sidebarClose.addEventListener("click", closeNav);
    el.scrim.addEventListener("click", closeNav);

    document.addEventListener("keydown", (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        newConversation();
      }
      if (event.key === "Escape") closeNav();
    });

    el.input.addEventListener("paste", (event) => {
      const items = event.clipboardData && event.clipboardData.files;
      if (items && items.length) {
        addFiles(items);
      }
    });
  }

  async function init() {
    wire();
    await refreshStatus();
    setInterval(refreshStatus, 2500);
    try {
      await refreshConversations();
      if (state.currentId) {
        await selectConversation(state.currentId);
      } else {
        renderTitle();
        updateEmptyState();
      }
    } catch (error) {
      toast(error.message);
    }
    el.input.focus();
  }

  init();
})();
