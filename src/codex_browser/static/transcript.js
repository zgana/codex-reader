(() => {
  const transcript = document.getElementById("transcript");
  const copyStatus = document.getElementById("copy-status");
  const jumpButton = document.getElementById("jump-to-latest");
  let copyStatusTimer;

  async function copyFromButton(button) {
    if (!button) return;

    const path = button.dataset.copyPath;
    try {
      await navigator.clipboard.writeText(path ?? JSON.parse(button.dataset.copyMessage));
      copyStatus.textContent = path === undefined ? "Message copied" : "Path copied";
    } catch {
      copyStatus.textContent = "Could not copy to clipboard";
    }
    window.clearTimeout(copyStatusTimer);
    copyStatusTimer = window.setTimeout(() => { copyStatus.textContent = ""; }, 2500);
  }

  transcript.addEventListener("click", (event) => {
    copyFromButton(event.target.closest("button[data-copy-message], button[data-copy-path]"));
  });

  const page = document.scrollingElement;
  let selectedMessage = null;
  let turnCursor = null;
  let lastScrollY = window.scrollY;
  let scrollDirection = 1;

  function messages() {
    return Array.from(transcript.querySelectorAll(".turn > article"));
  }

  function isVisible(entry) {
    const {top, bottom} = entry.getBoundingClientRect();
    return bottom > 0 && top < page.clientHeight;
  }

  function selectMessage(message) {
    selectedMessage?.classList.remove("reading-cursor");
    selectedMessage = message ?? null;
    selectedMessage?.classList.add("reading-cursor");
  }

  function updateReadingCursor() {
    if (window.scrollY !== lastScrollY) {
      scrollDirection = window.scrollY > lastScrollY ? 1 : -1;
      lastScrollY = window.scrollY;
      turnCursor = null;
    }
    if (turnCursor && !isVisible(turnCursor)) turnCursor = null;
    if (selectedMessage && isVisible(selectedMessage)) return;
    const entries = messages();
    selectMessage(scrollDirection > 0 ? entries.find(isVisible) : entries.findLast(isVisible));
  }

  function jumpMessage(direction) {
    const entries = messages();
    let target;
    if (selectedMessage) {
      target = entries[entries.indexOf(selectedMessage) + direction];
    } else if (direction > 0) {
      target = entries.find((entry) => entry.getBoundingClientRect().top >= page.clientHeight);
    } else {
      target = entries.findLast((entry) => entry.getBoundingClientRect().bottom <= 0);
    }
    if (!target) return;
    turnCursor = null;
    const {top, bottom} = target.getBoundingClientRect();
    if (top < 0 || bottom > page.clientHeight) window.scrollBy(0, top);
    selectMessage(target);
  }

  function jumpTurn(direction) {
    const turns = Array.from(transcript.querySelectorAll(":scope > .turn"));
    // In a stretch of tool activity, use the middle of the viewport to locate the turn.
    const current = turnCursor ?? selectedMessage?.parentElement ??
      turns.findLast((turn) => turn.getBoundingClientRect().top <= page.clientHeight / 2);
    const target = turns[turns.indexOf(current) + direction];
    if (!target) return;
    window.scrollBy(0, target.getBoundingClientRect().top);
    updateReadingCursor();
    // Several turn starts can share a scroll position near the bottom of the page.
    turnCursor = target;
  }

  document.addEventListener("keydown", (event) => {
    const {key} = event;
    if (event.defaultPrevented || event.isComposing || event.ctrlKey || event.metaKey ||
        event.altKey || (event.shiftKey && key !== "G") || event.target.isContentEditable ||
        event.target.closest?.("input, textarea, select")) return;

    if (!["j", "k", "n", "p", "u", "d", "g", "G", "c"].includes(key)) return;
    event.preventDefault();
    updateReadingCursor();
    if (key === "j" || key === "k") {
      jumpMessage(key === "j" ? 1 : -1);
    } else if (key === "n" || key === "p") {
      jumpTurn(key === "n" ? 1 : -1);
    } else if (key === "u" || key === "d") {
      window.scrollBy(0, page.clientHeight * (key === "d" ? 2 / 3 : -2 / 3));
    } else if (key === "g" || key === "G") {
      if (key === "g") window.scrollTo(0, 0);
      else jumpToLatest();
      turnCursor = null;
      const entries = messages();
      selectMessage(key === "g" ? entries.find(isVisible) : entries.findLast(isVisible));
    } else {
      copyFromButton(selectedMessage?.querySelector("button[data-copy-message]"));
    }
    updateReadingCursor();
  });

  window.addEventListener("scroll", updateReadingCursor, {passive: true});
  window.addEventListener("resize", updateReadingCursor);
  transcript.addEventListener("toggle", updateReadingCursor, true);
  new ResizeObserver(updateReadingCursor).observe(transcript.closest("main"));

  if (!transcript.dataset.updatesUrl) return;
  const updateStatus = document.getElementById("update-status");
  const url = new URL(transcript.dataset.updatesUrl, window.location.href);
  const fragment = document.createElement("template");
  const toolRunTemplate = document.getElementById("tool-run-template");
  let cursor = transcript.dataset.cursor;

  function isAtBottom() {
    return page.scrollHeight - page.clientHeight - page.scrollTop <= 24;
  }

  function updateJumpButton() {
    if (jumpButton) jumpButton.hidden = isAtBottom();
  }

  function jumpToLatest() {
    window.scrollTo(0, page.scrollHeight);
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
      transcript.append(turn);
    }
    if (fragment.content.firstElementChild.classList.contains("tool-call")) {
      let run = turn.lastElementChild;
      if (!run?.classList.contains("tool-run")) {
        run = toolRunTemplate.content.firstElementChild.cloneNode(true);
        turn.append(run);
      }
      run.append(fragment.content);
      const count = run.childElementCount - 1;
      const summary = run.firstElementChild;
      summary.textContent = `${count} tool calls`;
      summary.hidden = count < 3;
    } else {
      turn.append(fragment.content);
    }
    document.getElementById("empty-transcript")?.remove();
  }

  async function poll() {
    try {
      url.searchParams.set("after", cursor);
      const response = await fetch(url);
      if (!response.ok) {
        throw new Error(`Update request failed (${response.status})`);
      }
      const {cursor: nextCursor, entries} = await response.json();
      if (entries.length) {
        const follow = isAtBottom();
        entries.forEach(applyEntry);
        if (follow) {
          jumpToLatest();
        } else {
          updateJumpButton();
          updateReadingCursor();
        }
      }
      cursor = nextCursor;
      updateStatus.hidden = true;
    } catch {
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
