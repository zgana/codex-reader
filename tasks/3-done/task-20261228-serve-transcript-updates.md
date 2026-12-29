# Serve transcript updates

Serve the initial page and identify its selected transcript in the page and update endpoint. Return changes since the page's last update, with rendered fragments for appended entries and updates to existing entries.

## Done when

- Starting from the initial page, a client can retrieve a new message and a later result for an existing tool call. A caught-up request returns no changes.
- Two clients can each fetch the updates needed from their own positions. Appending to a second rollout leaves the selected transcript's updates empty.
