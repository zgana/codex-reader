(() => {
  const button = document.getElementById("show-thread-picker");
  const dialog = document.getElementById("thread-picker");
  const search = document.getElementById("thread-search");
  const guardianReviews = document.getElementById("show-guardian-reviews");
  const results = document.getElementById("thread-picker-results");
  const status = document.getElementById("thread-picker-status");
  const dateFormat = new Intl.DateTimeFormat(undefined, {dateStyle: "medium", timeStyle: "short"});
  let request;
  let rows = [];
  let opening = false;

  function showStatus(message = "") {
    status.textContent = message;
    status.hidden = !message;
  }

  function renderRows(threads) {
    const titles = new Map();
    const identifiers = new Map();
    for (const thread of threads) {
      const title = thread.title?.toLowerCase();
      const id = thread.thread_id?.slice(-8);
      titles.set(title, (titles.get(title) ?? 0) + 1);
      identifiers.set(id, (identifiers.get(id) ?? 0) + 1);
    }

    rows = threads.map((thread) => {
      const item = document.createElement("li");
      const link = document.createElement("a");
      const title = document.createElement("strong");
      const directory = document.createElement("span");
      const time = document.createElement("time");
      const date = new Date(thread.activity_ms);
      const id = thread.thread_id?.slice(-8);

      link.href = thread.url;
      title.textContent = thread.title ?? "Untitled thread";
      directory.className = "thread-directory";
      directory.textContent = thread.cwd ?? "Working directory unavailable";
      time.dateTime = date.toISOString();
      time.title = date.toLocaleString();
      time.textContent = dateFormat.format(date);
      link.append(title, time, directory);
      if (!thread.title || titles.get(thread.title.toLowerCase()) > 1) {
        const identifier = document.createElement("span");
        identifier.className = "thread-identifier";
        identifier.title = thread.thread_id ?? thread.rollout;
        identifier.textContent = id && identifiers.get(id) === 1 ? id : thread.rollout;
        link.append(identifier);
      }
      item.append(link);
      return {
        item,
        link,
        guardianReview: thread.guardian_review,
        searchText: [thread.title ?? "untitled thread", thread.cwd, thread.thread_id]
          .join(" ").toLowerCase(),
      };
    });
    const fragment = document.createDocumentFragment();
    for (const row of rows) fragment.append(row.item);
    results.replaceChildren(fragment);
    filterRows();
  }

  function filterRows() {
    const terms = search.value.trim().toLowerCase().split(/\s+/);
    const includeReviews = guardianReviews.checked;
    let hasEligibleThread = false;
    let hasMatch = false;
    for (const row of rows) {
      const eligible = includeReviews || !row.guardianReview;
      const matches = eligible && terms.every((term) => row.searchText.includes(term));
      row.item.hidden = !matches;
      hasEligibleThread ||= eligible;
      hasMatch ||= matches;
    }
    results.scrollTop = 0;
    if (opening) return;
    if (hasMatch) showStatus();
    else if (!rows.length) showStatus("No local threads found.");
    else if (!hasEligibleThread) showStatus("Only guardian reviews are available.");
    else showStatus("No matching threads.");
  }

  button.addEventListener("click", async () => {
    request?.abort();
    request = new AbortController();
    const {signal} = request;
    opening = false;
    rows = [];
    search.value = "";
    results.replaceChildren();
    showStatus("Loading threads…");
    dialog.showModal();

    try {
      const response = await fetch(dialog.dataset.threadsUrl, {signal});
      if (!response.ok) throw new Error();
      const {threads} = await response.json();
      if (!signal.aborted) renderRows(threads);
    } catch {
      if (!signal.aborted) showStatus("Could not load threads. Close the picker and try again.");
    }
  });

  dialog.addEventListener("close", () => {
    if (dialog.open) return;
    request?.abort();
    button.focus({preventScroll: true});
  });

  function updateFilters() {
    if (rows.length) filterRows();
  }

  search.addEventListener("input", updateFilters);
  guardianReviews.addEventListener("change", updateFilters);

  dialog.addEventListener("keydown", (event) => {
    if (event.isComposing || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    if (!["ArrowDown", "ArrowUp", "Enter"].includes(event.key)) return;
    const visible = rows.filter((row) => !row.item.hidden);
    const index = visible.findIndex((row) => row.link === event.target);
    if (event.target === search) {
      if (visible.length && event.key === "ArrowDown") visible[0].link.focus();
      else if (visible.length && event.key === "Enter") visible[0].link.click();
      else return;
    } else if (index >= 0 && event.key !== "Enter") {
      const next = index + (event.key === "ArrowUp" ? -1 : 1);
      if (next < 0) search.focus();
      else visible[next]?.link.focus();
    } else return;
    event.preventDefault();
  });

  results.addEventListener("click", async (event) => {
    const link = event.target.closest("a");
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey ||
        event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (opening) return;
    opening = true;
    const {signal} = request;
    showStatus("Opening thread…");
    try {
      const response = await fetch(link.href, {headers: {Accept: "application/json"}, signal});
      if (signal.aborted) return;
      if (response.status === 404) {
        const {detail} = await response.json();
        if (!signal.aborted) showStatus(detail);
      } else if (response.ok) {
        const {url} = await response.json();
        if (!signal.aborted) window.location.assign(url);
      } else throw new Error();
    } catch {
      if (!signal.aborted) showStatus("Could not open this thread. Try again or select another.");
    } finally {
      if (!signal.aborted) opening = false;
    }
  });
})();
