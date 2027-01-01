# Design the thread picker

Use the Codex agent list as a reference for how readers recognize and switch between conversations. Start with a single list ordered by recent activity, with the thread title, working directory, and last activity visible on each row. Compare that with a working-directory filter and with project groups.

## First pass

The Codex agent command center supports searching by name and working directory, which gives readers two ways to find a session when several projects are active. [Codex CLI 0.169.0 release notes](https://learn.chatgpt.com/docs/changelog?date=2026-10-15)

The local sample had 33 rollouts across five working directories. The busiest directory contained 24 threads and two titles that each appeared more than once. One thread in the full sample had no title. The sample had working directories for every thread, so use fixtures for missing directories and worktrees with similar paths.

Within one working directory, a flat list puts recent threads first, and activity time helps distinguish repeated titles. Across directories, the same order makes recent activity easy to scan, while filtering by path helps recover older threads from quieter projects. Exact-directory groups would split a project's worktrees and subdirectories. Grouping by repository would need rules for worktrees, nested repositories, and sessions outside Git.

The first version uses one list searchable by title or working-directory path. It shows full paths to distinguish worktrees with similar names, and an identifier when a title is missing or repeated. The Threads button opens a dialog, and ordinary selection opens the transcript in the current tab. Revisit dialog placement or directory grouping after using the picker. The list and open operations are available independently of the dialog.

Browser verification covered repeated titles, paths ending in the same directory name, and an untitled thread with no working directory at desktop and 320-pixel widths.

## Done when

- Compare the options on recent threads from one project and several projects. Check how readers distinguish duplicate titles, separate worktrees, and threads with no title or working directory.
- Decide whether working directories are enough for the first version and what a project group would mean if grouping is useful. Agree on where the picker opens and how selecting a thread affects the current tab.
- Record the chosen layout and the metadata it needs in the list and picker tasks.
