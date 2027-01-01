# Codex Reader

Codex Reader opens Codex conversations in your browser. Follow a live thread while you work in Codex, or open a saved transcript. The reader runs locally and leaves your transcripts untouched.

## Install

Install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/), then run this from any directory. The reader requires Python 3.14 or later, which uv can install if needed.

```sh
uv tool install git+https://github.com/zgana/codex-reader.git
codex-reader --help
```

If your shell can’t find `codex-reader`, run `uv tool update-shell` and open a new terminal. Start Codex from that terminal so it can find the command too.

To have Codex help with setup, give it the [GitHub repository URL](https://github.com/zgana/codex-reader) and ask it to follow this README.

## Follow the conversation you’re in

On macOS or Linux, type this in the Codex composer, including the leading `!`.

```text
!codex-reader
```

The reader opens the current conversation in your default browser and prints its local URL. You can keep chatting while the page updates. Use `!codex-reader --no-open` to get the URL without opening a tab.

Background launches share one server. Closing a tab leaves it running. Use `!codex-reader stop` from the composer or `codex-reader stop` from a terminal to stop live updates in all its tabs.

## Open a conversation from a terminal

Choose the most recently modified rollout, a thread ID, or a saved rollout file.

```sh
codex-reader --latest
codex-reader --thread THREAD_ID
codex-reader --file /path/to/rollout.jsonl
```

These commands run in the foreground by default. Keep the terminal open while you read and press Ctrl-C to stop it. Add `--background` to use the shared server or `--no-open` to open the printed URL yourself.

### Stream assistant replies from a shared App Server

To observe a CLI thread already loaded on a shared Codex App Server, run Reader in a separate terminal. Supply the same Unix socket the CLI is using and keep the same `CODEX_HOME` so Reader can find the rollout.

```sh
codex-reader --thread THREAD_ID --app-server-socket /path/to/app-server.sock
```

For a managed daemon in the default Codex home, use `~/.codex/app-server-control/app-server-control.sock`. A CLI started with `--no-daemon` has no shared endpoint for its thread. The browser grows each reply as plain text and renders Markdown when the complete item arrives. Reader keeps following the rollout while the socket reconnects. Continue entering prompts and handling approvals in the original CLI. Ctrl-C in Reader releases its subscription.

Reader checks whether the thread is loaded before it requests a subscription. Codex can unload the thread between that check and `thread/resume`, which can reopen it and initialize its configured services. A subscription can also keep a thread loaded after the original CLI leaves. [Codex App Server](https://learn.chatgpt.com/docs/app-server#start-or-resume-a-thread)

In the Codex CLI 0.180.0 fixture, joining and reconnecting mid-message returned the accumulated text in an `item/started` snapshot. If the prefix is missing, Reader waits for a snapshot or the completed item before showing more text. A visible draft stays marked Interrupted if its turn aborts. [Item lifecycle and deltas](https://learn.chatgpt.com/docs/app-server#item-deltas)

## Browse local threads

Choose **Threads** in the reader to see recent local conversations. Filter by title or working-directory path. Use the arrow keys to move through matches and Enter to open one in the current tab. Escape closes the picker.

Guardian reviews are hidden by default. Check **Show guardian reviews** to include them.

## Read with the keyboard

- `j` and `k` move to the next and previous message or code fence.
- `n` jumps to the next newer turn with user input. `p` jumps to the next older one.
- `u` and `d` scroll up and down by two-thirds of the viewport.
- `g` jumps to the top and `G` jumps to the bottom in either sort order.
- `o` sets the transcript to oldest first. `O` sets it to oldest last.
- `c` copies an outlined message as source Markdown or an outlined fence as plain code.
- `t` opens the thread picker.
- `;` opens Settings.
- `?` opens the keyboard reference, also available in Settings.

An outline marks the current message or fence. Click either one to select it. In oldest-first order, `j` visits a message and then its fences in the order they appear. In newest-first order, `j` visits the last fence first and the message last, so it can move upward within the message.

Each fence has a Copy code button in its upper-right corner.

Settings can show the whole transcript newest first, including messages and tool calls within each turn. Use **Jump to latest** to go to the newest entry and resume following.

The Width setting offers Default (48rem), Wide (72rem), and Full (the window width with side gutters). The reader saves your choice with its other settings.

## Update

Stop the shared server if it’s running, then update the installed tool from GitHub.

```sh
uv tool install --upgrade git+https://github.com/zgana/codex-reader.git
```
