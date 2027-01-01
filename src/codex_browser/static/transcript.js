(() => {
  const transcript = document.getElementById("transcript");
  const actionStatus = document.getElementById("action-status");
  const jumpButton = document.getElementById("jump-to-latest");
  const order = document.getElementById("reader-order");
  const width = document.getElementById("reader-width");
  const streaming = document.getElementById("reader-streaming");
  const settings = document.getElementById("reader-settings");
  const settingsToggle = document.querySelector('[popovertarget="reader-settings"]');
  const threadsButton = document.getElementById("show-thread-picker");
  const shortcutButton = document.getElementById("show-keyboard-reference");
  const shortcutDialog = document.getElementById("keyboard-reference");
  let actionStatusTimer;
  let shortcutOpener;

  function showShortcuts(opener = document.activeElement) {
    shortcutOpener = opener;
    shortcutDialog.showModal();
  }

  shortcutButton.addEventListener("click", () => showShortcuts(shortcutButton));
  shortcutDialog.addEventListener("close", () => {
    if (settings.contains(shortcutOpener) && !settings.matches(":popover-open")) {
      settings.showPopover();
    }
    shortcutOpener?.focus({preventScroll: true});
  });

  function showActionStatus(message) {
    actionStatus.textContent = message;
    window.clearTimeout(actionStatusTimer);
    actionStatusTimer = window.setTimeout(() => { actionStatus.textContent = ""; }, 2500);
  }

  document.addEventListener("reader-status", (event) => showActionStatus(event.detail));

  async function copyText(text, successMessage) {
    try {
      await navigator.clipboard.writeText(text);
      showActionStatus(successMessage);
    } catch {
      showActionStatus("Could not copy to clipboard");
    }
  }

  function copyFromButton(button) {
    if (!button) return;
    const {copyPath, copyMessage} = button.dataset;
    if (copyPath !== undefined) copyText(copyPath, "Path copied");
    else if (copyMessage !== undefined) copyText(JSON.parse(copyMessage), "Message copied");
    else copyCode(button.closest(fenceSelector));
  }

  function copyCode(fence) {
    copyText(fence.querySelector("pre > code").textContent, "Code copied");
  }

  const page = document.scrollingElement;
  const messageSelector = ".turn > article";
  const fenceSelector = ".code-block";
  let selectedTarget = null;
  let lastScrollY = window.scrollY;
  let scrollDirection = 1;

  function messages() {
    return Array.from(transcript.querySelectorAll(messageSelector));
  }

  function readingStops() {
    const newest = newestFirst();
    return messages().flatMap((message) => {
      const stops = [message, ...message.querySelectorAll(fenceSelector)];
      // Reverse the stops within each message without reordering its contents.
      return newest ? stops.reverse() : stops;
    });
  }

  function isVisible(entry) {
    const {top, bottom} = entry.getBoundingClientRect();
    return bottom > 0 && top < page.clientHeight;
  }

  function readingAnchor() {
    if (selectedTarget && isVisible(selectedTarget)) return selectedTarget;
    return Array.from(transcript.querySelectorAll(`${messageSelector}, .tool-call`)).find(isVisible) ??
      Array.from(transcript.children).find(isVisible);
  }

  function preserveReadingPosition(update, locate = (anchor) => anchor) {
    const previous = readingAnchor();
    const top = previous?.getBoundingClientRect().top;
    update();
    const anchor = locate(previous);
    if (!anchor?.isConnected) return false;
    const rect = anchor.getBoundingClientRect();
    // Reflow can make a partly visible message shorter than its old offset.
    window.scrollBy(0, rect.top - Math.max(top, 1 - rect.height));
    return true;
  }

  function applyOrder() {
    if (transcript.dataset.order === order.value) return;
    for (const turn of Array.from(transcript.querySelectorAll(":scope > .turn")).reverse()) {
      for (const entry of Array.from(turn.children).reverse()) {
        if (entry.classList.contains("tool-run")) {
          // Keep the disclosure summary first, with the calls following it in display order.
          Array.from(entry.children).slice(1).reverse().forEach((call) => entry.append(call));
        }
        turn.append(entry);
      }
      transcript.append(turn);
    }
    transcript.dataset.order = order.value;
  }

  order.addEventListener("change", () => {
    preserveReadingPosition(applyOrder);
    updateJumpButton();
    updateReadingCursor();
  });
  width.addEventListener("change", () => {
    // Apply the layout before the shared settings listener saves the choice.
    const applyWidth = () => { document.documentElement.dataset.width = width.value; };
    if (jumpButton && isAtLatest()) {
      applyWidth();
      jumpToLatest();
    } else {
      preserveReadingPosition(applyWidth);
      updateJumpButton();
      updateReadingCursor();
    }
  });
  document.addEventListener("DOMContentLoaded", () => {
    applyOrder();
    updateJumpButton();
    updateReadingCursor();
  });

  function selectTarget(target) {
    selectedTarget?.classList.remove("reading-cursor");
    selectedTarget = target ?? null;
    selectedTarget?.classList.add("reading-cursor");
  }

  transcript.addEventListener("click", (event) => {
    const target = event.target;
    const copyButton = target.closest(
      "button:is([data-copy-message], [data-copy-path], [data-copy-code])"
    );
    if (copyButton) {
      copyFromButton(copyButton);
      return;
    }
    if (event.defaultPrevented || event.shiftKey || event.ctrlKey || event.metaKey || event.altKey ||
        target.closest("a, button, summary, .file-reference") ||
        window.getSelection()?.isCollapsed === false) return;

    const message = target.closest(messageSelector);
    if (message) selectTarget(target.closest(fenceSelector) ?? message);
  });

  function updateReadingCursor() {
    if (window.scrollY !== lastScrollY) {
      scrollDirection = window.scrollY > lastScrollY ? 1 : -1;
      lastScrollY = window.scrollY;
    }
    if (selectedTarget && isVisible(selectedTarget)) return;
    const entries = messages();
    selectTarget(scrollDirection > 0 ? entries.find(isVisible) : entries.findLast(isVisible));
  }

  function jumpTarget(entries, current, direction) {
    let target;
    if (current) {
      target = entries[entries.indexOf(current) + direction];
    } else if (direction > 0) {
      target = entries.find((entry) => entry.getBoundingClientRect().top >= page.clientHeight);
    } else {
      target = entries.findLast((entry) => entry.getBoundingClientRect().bottom <= 0);
    }
    if (!target) return;
    const {top, bottom} = target.getBoundingClientRect();
    if (top < 0 || bottom > page.clientHeight) window.scrollBy(0, top);
    selectTarget(target);
  }

  function jumpTurn(chronologicalDirection) {
    const turns = Array.from(transcript.querySelectorAll(":scope > .turn"));
    const newest = newestFirst();
    const step = newest ? -chronologicalDirection : chronologicalDirection;
    // In a stretch of tool activity, use the middle of the viewport to locate the turn.
    const current = selectedTarget?.closest(".turn") ??
      turns.findLast((turn) => turn.getBoundingClientRect().top <= page.clientHeight / 2);
    for (let index = turns.indexOf(current) + step; turns[index]; index += step) {
      const prompts = turns[index].querySelectorAll(":scope > article.user");
      const prompt = prompts.item(newest ? prompts.length - 1 : 0);
      if (!prompt) continue;
      prompt.scrollIntoView({block: newest ? "end" : "start", inline: "nearest"});
      selectTarget(prompt);
      return;
    }
  }

  document.addEventListener("keydown", (event) => {
    const {key} = event;
    if (document.querySelector("dialog[open]") || event.defaultPrevented || event.isComposing ||
        event.ctrlKey || event.metaKey ||
        event.altKey || event.target.isContentEditable ||
        event.target.closest?.("input, textarea, select")) return;
    if (key === "?") {
      event.preventDefault();
      showShortcuts();
      return;
    }
    if (key === ";") {
      event.preventDefault();
      if (!settings.matches(":popover-open")) {
        settingsToggle.focus({preventScroll: true});
        settingsToggle.click();
      }
      return;
    }
    if (event.shiftKey && key !== "G" && key !== "O") return;
    if (key === "s" && !streaming.disabled) {
      event.preventDefault();
      if (!event.repeat) streaming.click();
      return;
    }
    if (key === "t" && threadsButton) {
      event.preventDefault();
      threadsButton.click();
      return;
    }
    if (key === "o" || key === "O") {
      event.preventDefault();
      const value = key === "o" ? "oldest" : "newest";
      if (order.value !== value) {
        order.value = value;
        order.dispatchEvent(new Event("change", {bubbles: true}));
      }
      return;
    }

    if (!["j", "k", "n", "p", "u", "d", "g", "G", "c"].includes(key)) return;
    event.preventDefault();
    updateReadingCursor();
    if (key === "j" || key === "k") {
      jumpTarget(readingStops(), selectedTarget, key === "j" ? 1 : -1);
    } else if (key === "n" || key === "p") {
      jumpTurn(key === "n" ? 1 : -1);
    } else if (key === "u" || key === "d") {
      const direction = key === "d" ? 1 : -1;
      const before = window.scrollY;
      window.scrollBy(0, direction * page.clientHeight * 2 / 3);
      if (window.scrollY === before) {
        jumpTarget(messages(), selectedTarget?.closest(messageSelector), direction);
      }
    } else if (key === "g" || key === "G") {
      window.scrollTo(0, key === "g" ? 0 : page.scrollHeight);
      const entries = messages();
      selectTarget(key === "g" ? entries.find(isVisible) : entries.findLast(isVisible));
    } else if (selectedTarget?.matches(fenceSelector)) {
      copyCode(selectedTarget);
    } else {
      copyFromButton(selectedTarget?.querySelector("button[data-copy-message]"));
    }
    updateReadingCursor();
  });

  window.addEventListener("scroll", updateReadingCursor, {passive: true});
  window.addEventListener("resize", updateReadingCursor);
  transcript.addEventListener("toggle", updateReadingCursor, true);
  new ResizeObserver(updateReadingCursor).observe(transcript.closest("main"));

  if (!transcript.dataset.updatesUrl) return;
  const updateStatus = document.getElementById("update-status");
  const turnStatus = document.getElementById("turn-status");
  const turnLabels = {active: turnStatus.dataset.activeLabel, unknown: turnStatus.dataset.unknownLabel};
  const heading = document.getElementById("transcript-title");
  const historyNotice = document.getElementById("history-notice");
  const url = new URL(transcript.dataset.updatesUrl, window.location.href);
  const fragment = document.createElement("template");
  const toolRunTemplate = document.getElementById("tool-run-template");
  let cursor = transcript.dataset.cursor;
  let revision = transcript.dataset.revision;

  function newestFirst() {
    return transcript.dataset.order === "newest";
  }

  function isAtLatest() {
    return newestFirst() ? page.scrollTop <= 24 :
      page.scrollHeight - page.clientHeight - page.scrollTop <= 24;
  }

  function updateJumpButton() {
    if (jumpButton) jumpButton.hidden = isAtLatest();
  }

  function jumpToLatest() {
    window.scrollTo(0, newestFirst() ? 0 : page.scrollHeight);
    updateJumpButton();
    updateReadingCursor();
  }

  function toolPartKey(container, part, index) {
    // A command can acquire a status in its summary. Match the full command
    // at its original position so the disclosure survives that change.
    if (part.classList.contains("tool-command")) {
      return `command-${index}:${part.querySelector("pre > code").textContent}`;
    }
    // Each command body renders its headings and code blocks in fixed slots.
    if (container.matches(".tool-command, .tool-commands")) return index;
    return part.className || part.tagName;
  }

  function patchToolSummary(current, incoming) {
    const previous = Array.from(current.childNodes);
    const parts = Array.from(incoming.childNodes);
    parts.forEach((part, index) => {
      const existing = previous[index];
      if (!existing) current.append(part);
      else if (!existing.isEqualNode(part)) existing.replaceWith(part);
    });
    previous.slice(parts.length).forEach((part) => part.remove());
  }

  function patchToolPart(current, incoming) {
    if (current.isEqualNode(incoming)) return current;
    if (incoming.matches(".tool-raw, .tool-script, .tool-commands, .tool-command")) {
      patchToolParts(current, incoming);
      return current;
    }
    if (incoming.tagName === "SUMMARY") {
      patchToolSummary(current, incoming);
      return current;
    }
    current.replaceWith(incoming);
    return incoming;
  }

  function patchToolParts(current, incoming) {
    // Match the named sections so a completion can add details without closing
    // the user's folds or rebuilding an unchanged diff.
    const previous = new Map(Array.from(current.children, (part, index) => [
      toolPartKey(current, part, index), part,
    ]));
    const parts = Array.from(incoming.children);
    let before = null;
    for (let index = parts.length - 1; index >= 0; index--) {
      const part = parts[index];
      const key = toolPartKey(incoming, part, index);
      const existing = previous.get(key);
      previous.delete(key);
      before = existing ? patchToolPart(existing, part) : current.insertBefore(part, before);
    }
    previous.forEach((part) => part.remove());
  }

  function insertAtNewestEdge(container, entry, newest, after = null) {
    if (!newest) container.append(entry);
    else if (after) after.after(entry);
    else container.prepend(entry);
  }

  function insertEntry(turnId, entry, newest) {
    let turn = document.getElementById(turnId);
    if (!turn) {
      turn = document.createElement("div");
      turn.className = "turn";
      turn.id = turnId;
      insertAtNewestEdge(transcript, turn, newest);
    }
    if (!entry.classList.contains("tool-call")) {
      insertAtNewestEdge(turn, entry, newest);
      return;
    }
    let run = newest ? turn.firstElementChild : turn.lastElementChild;
    if (!run?.classList.contains("tool-run")) {
      run = toolRunTemplate.content.firstElementChild.cloneNode(true);
      insertAtNewestEdge(turn, run, newest);
    }
    const summary = run.firstElementChild;
    insertAtNewestEdge(run, entry, newest, summary);
    const count = run.childElementCount - 1;
    summary.textContent = `${count} tool calls`;
    summary.hidden = count < 3;
  }

  function patchAssistantMessage(current, incoming) {
    const body = current.querySelector(".message");
    const incomingBody = incoming.querySelector(".message");
    const previous = body.firstChild;
    const state = incoming.getAttribute("data-message-state");
    if (!body.isEqualNode(incomingBody)) {
      if (state === "draft" && current.dataset.messageState === "draft" &&
          previous?.nodeType === Node.TEXT_NODE && incomingBody.textContent.startsWith(previous.data)) {
        previous.appendData(incomingBody.textContent.slice(previous.data.length));
      } else {
        body.replaceChildren(...incomingBody.childNodes);
      }
    }
    const label = current.querySelector(".role");
    const incomingLabel = incoming.querySelector(".role");
    if (!label.isEqualNode(incomingLabel)) label.replaceChildren(...incomingLabel.childNodes);
    current.querySelector(".message-copy").dataset.copyMessage =
      incoming.querySelector(".message-copy").dataset.copyMessage;
    if (state === null) current.removeAttribute("data-message-state");
    else current.setAttribute("data-message-state", state);
  }

  function applyEntry({turn_id, entry_id, html}, newest) {
    fragment.innerHTML = html;
    const incoming = fragment.content.firstElementChild;
    const existing = document.getElementById(entry_id);
    if (!existing) {
      insertEntry(turn_id, incoming, newest);
      document.getElementById("empty-transcript")?.remove();
    } else if (existing.matches(".tool-call") && incoming.matches(".tool-call")) {
      patchToolParts(existing, incoming);
    } else if (existing.matches("article.assistant") && incoming.matches("article.assistant")) {
      patchAssistantMessage(existing, incoming);
    }
  }

  function replacementAnchor(previous) {
    if (!previous) return null;
    const message = previous.closest(messageSelector);
    const entry = document.getElementById((message ?? previous).id);
    if (!entry) return null;
    let target = entry;
    if (previous.matches(fenceSelector)) {
      const index = Array.from(message.querySelectorAll(fenceSelector)).indexOf(previous);
      target = entry.querySelectorAll(fenceSelector)[index] ?? entry;
    } else if (previous.matches(".tool-call")) {
      entry.closest(".tool-run").open = true;
      entry.open = previous.open;
    }
    if (previous === selectedTarget) selectTarget(target);
    return target;
  }

  function updateTurnStatus(state) {
    if (turnStatus.dataset.state === state) return;
    turnStatus.dataset.state = state;
    turnStatus.textContent = turnLabels[state] ?? "";
  }

  function updateReadingView(update, entriesChanged, replace) {
    if (entriesChanged && isAtLatest()) {
      update();
      jumpToLatest();
      return;
    }
    if (!entriesChanged && page.scrollTop === 0) {
      update();
    } else if (!preserveReadingPosition(update, replace ? replacementAnchor : undefined) && replace) {
      jumpToLatest();
      return;
    }
    updateJumpButton();
    updateReadingCursor();
  }

  function applyTranscriptUpdate({replacement, entries, title, history_notice: notice}) {
    const replace = typeof replacement === "string";
    const entriesChanged = replace || entries.length > 0;
    const titleChanged = typeof title === "string" && heading.textContent !== title;
    const noticeChanged = historyNotice.textContent !== (notice ?? "");
    if (!entriesChanged && !titleChanged && !noticeChanged) return;

    updateReadingView(() => {
      if (titleChanged) {
        heading.textContent = title;
        document.title = title;
      }
      if (noticeChanged) {
        historyNotice.textContent = notice ?? "";
        historyNotice.hidden = !notice;
      }
      if (replace) {
        fragment.innerHTML = replacement;
        transcript.replaceChildren(fragment.content);
        transcript.dataset.order = "oldest";
        applyOrder();
      } else {
        const newest = newestFirst();
        entries.forEach((entry) => applyEntry(entry, newest));
      }
    }, entriesChanged, replace);
  }

  const root = document.documentElement;
  let streamingEdits = 0;
  streaming.addEventListener("change", () => { streamingEdits += 1; });

  async function poll() {
    const edits = streamingEdits;
    const savingStreaming = Object.hasOwn(root.dataset, "savingStreaming");
    try {
      url.searchParams.set("after", cursor);
      url.searchParams.set("revision", revision);
      const response = await fetch(url);
      if (!response.ok) {
        throw new Error(`Update request failed (${response.status})`);
      }
      const update = await response.json();
      applyTranscriptUpdate(update);
      cursor = update.cursor;
      revision = update.revision;
      updateStatus.hidden = true;
      updateTurnStatus(update.turn_status);
      if (!streaming.disabled && !savingStreaming && edits === streamingEdits &&
          !Object.hasOwn(root.dataset, "savingStreaming")) {
        streaming.checked = update.streaming_enabled;
        root.dataset.streaming = streaming.checked ? "on" : "off";
      }
      transcript.toggleAttribute("data-streaming", update.streaming === true);
    } catch {
      updateTurnStatus("idle");
      updateStatus.hidden = false;
    } finally {
      schedulePoll();
    }
  }

  function schedulePoll() {
    const streamingTurn = transcript.hasAttribute("data-streaming") &&
      turnStatus.dataset.state === "active";
    window.setTimeout(poll, streamingTurn ? 250 : 1000);
  }

  jumpButton.addEventListener("click", jumpToLatest);
  window.addEventListener("scroll", updateJumpButton, {passive: true});
  window.addEventListener("resize", updateJumpButton);
  transcript.addEventListener("toggle", updateJumpButton, true);
  updateJumpButton();
  updateReadingCursor();
  schedulePoll();
})();
