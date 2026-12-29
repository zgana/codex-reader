(() => {
  const transcript = document.getElementById("transcript");
  const jumpButton = document.getElementById("jump-to-latest");
  const updateStatus = document.getElementById("update-status");
  const url = new URL(transcript.dataset.updatesUrl, window.location.href);
  const fragment = document.createElement("template");
  const toolRunTemplate = document.getElementById("tool-run-template");
  let cursor = transcript.dataset.cursor;

  function isAtBottom() {
    const page = document.scrollingElement;
    return page.scrollHeight - page.clientHeight - page.scrollTop <= 24;
  }

  function updateJumpButton() {
    jumpButton.hidden = isAtBottom();
  }

  function jumpToLatest() {
    window.scrollTo(0, document.scrollingElement.scrollHeight);
    updateJumpButton();
  }

  function applyEntry({turn_id, entry_id, html}) {
    fragment.innerHTML = html;
    const existing = document.getElementById(entry_id);
    if (existing) {
      const output = fragment.content.querySelector(".tool-output");
      if (output && !existing.querySelector(".tool-output")) {
        existing.append(output);
      }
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
  jumpToLatest();
  window.setTimeout(poll, 1000);
})();
