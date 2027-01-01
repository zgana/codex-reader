(() => {
  const transcript = document.getElementById("transcript");
  const copyStatus = document.getElementById("copy-status");
  const jumpButton = document.getElementById("jump-to-latest");
  const order = document.getElementById("reader-order");
  const width = document.getElementById("reader-width");
  const settings = document.getElementById("reader-settings");
  const settingsToggle = document.querySelector('[popovertarget="reader-settings"]');
  const threadsButton = document.getElementById("show-thread-picker");
  const shortcutButton = document.getElementById("show-keyboard-reference");
  const shortcutDialog = document.getElementById("keyboard-reference");
  let copyStatusTimer;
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

  async function copyText(text, successMessage) {
    try {
      await navigator.clipboard.writeText(text);
      copyStatus.textContent = successMessage;
    } catch {
      copyStatus.textContent = "Could not copy to clipboard";
    }
    window.clearTimeout(copyStatusTimer);
    copyStatusTimer = window.setTimeout(() => { copyStatus.textContent = ""; }, 2500);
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

  function updateToolParts(current, incoming) {
    // Match the named sections so a completion can add details without closing
    // the user's folds or rebuilding an unchanged diff.
    const key = (part) => part.className || part.tagName;
    const previous = new Map(Array.from(current.children, (part) => [key(part), part]));
    let before = null;
    for (const part of Array.from(incoming.children).reverse()) {
      const existing = previous.get(key(part));
      previous.delete(key(part));
      if (!existing) {
        current.insertBefore(part, before);
        before = part;
      } else if (part.matches(".tool-raw, .tool-script")) {
        updateToolParts(existing, part);
        before = existing;
      } else {
        if (part.classList.contains("tool-commands")) {
          const folds = existing.querySelectorAll(".tool-command");
          part.querySelectorAll(".tool-command").forEach((fold, index) => {
            const oldFold = folds[index];
            if (oldFold?.firstElementChild.isEqualNode(fold.firstElementChild)) {
              fold.open = oldFold.open;
            }
          });
        }
        if (existing.isEqualNode(part)) {
          before = existing;
        } else if (part.tagName === "SUMMARY") {
          existing.replaceChildren(...part.childNodes);
          before = existing;
        } else {
          existing.replaceWith(part);
          before = part;
        }
      }
    }
    previous.forEach((part) => part.remove());
  }

  function applyEntry({turn_id, entry_id, html}) {
    fragment.innerHTML = html;
    const existing = document.getElementById(entry_id);
    if (existing) {
      updateToolParts(existing, fragment.content.firstElementChild);
      return;
    }

    let turn = document.getElementById(turn_id);
    if (!turn) {
      turn = document.createElement("div");
      turn.className = "turn";
      turn.id = turn_id;
      if (newestFirst()) transcript.prepend(turn);
      else transcript.append(turn);
    }
    if (fragment.content.firstElementChild.classList.contains("tool-call")) {
      let run = newestFirst() ? turn.firstElementChild : turn.lastElementChild;
      if (!run?.classList.contains("tool-run")) {
        run = toolRunTemplate.content.firstElementChild.cloneNode(true);
        if (newestFirst()) turn.prepend(run);
        else turn.append(run);
      }
      if (newestFirst()) run.firstElementChild.after(fragment.content);
      else run.append(fragment.content);
      const count = run.childElementCount - 1;
      const summary = run.firstElementChild;
      summary.textContent = `${count} tool calls`;
      summary.hidden = count < 3;
    } else if (newestFirst()) {
      turn.prepend(fragment.content);
    } else {
      turn.append(fragment.content);
    }
    document.getElementById("empty-transcript")?.remove();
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

  async function poll() {
    try {
      url.searchParams.set("after", cursor);
      url.searchParams.set("revision", revision);
      const response = await fetch(url);
      if (!response.ok) {
        throw new Error(`Update request failed (${response.status})`);
      }
      const {
        cursor: nextCursor, revision: nextRevision, replacement, entries, title,
        history_notice: notice, turn_status: state,
      } = await response.json();
      const replace = typeof replacement === "string";
      const titleChanged = typeof title === "string" && heading.textContent !== title;
      const noticeChanged = historyNotice.textContent !== (notice ?? "");
      if (replace || entries.length || titleChanged || noticeChanged) {
        const follow = (replace || entries.length) && isAtLatest();
        const update = () => {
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
            entries.forEach(applyEntry);
          }
        };
        if (follow) {
          update();
          jumpToLatest();
        } else if (replace) {
          if (preserveReadingPosition(update, replacementAnchor)) {
            updateJumpButton();
            updateReadingCursor();
          } else {
            jumpToLatest();
          }
        } else {
          if (!entries.length && page.scrollTop === 0) update();
          else preserveReadingPosition(update);
          updateJumpButton();
          updateReadingCursor();
        }
      }
      cursor = nextCursor;
      revision = nextRevision;
      updateStatus.hidden = true;
      updateTurnStatus(state);
    } catch {
      updateTurnStatus("idle");
      updateStatus.hidden = false;
    } finally {
      window.setTimeout(poll, 1000);
    }
  }

  jumpButton.addEventListener("click", jumpToLatest);
  window.addEventListener("scroll", updateJumpButton, {passive: true});
  window.addEventListener("resize", updateJumpButton);
  transcript.addEventListener("toggle", updateJumpButton, true);
  updateJumpButton();
  updateReadingCursor();
  window.setTimeout(poll, 1000);
})();
