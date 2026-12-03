# Security Policy

## Reporting a vulnerability

Please report security problems privately through GitHub's
[private vulnerability reporting](https://github.com/hampshirecottage-ai/ootk-thoth-engine/security/advisories/new)
rather than opening a public issue.

Include what you found, how to reproduce it, and which commit or version you tested.
You should get a reply within a week.

## Supported versions

Only the latest commit on `main` is supported.

## Scope

This repository holds the engine, card tables, web app and tests. Readings, reports,
logs, personal seeds, database dumps and credentials are never committed; if you find
any of those in the repository or its history, please report it the same way.

## Backups and restore

The live database is a Neon PostgreSQL project (`ootk`, branch `production`) on Neon's free
plan. What it holds that can't be rebuilt from this repository: saved readings (their report
links), journals and contact messages. The card tables can always be reloaded from
`database/schema.sql`.

What the free plan gives:

- **Instant restore** to any moment in the last **6 hours** (the project's history window).
- **One manual snapshot**, kept until it is deleted. Automatic snapshot schedules need a paid
  plan, so the snapshot is refreshed by hand.

### Weekly: refresh the snapshot

Once a week, and before any migration:

1. In the Neon console, open project `ootk` → **Backup & restore**, branch `production`.
2. Delete the existing manual snapshot (the free plan keeps only one).
3. Press **Create snapshot**. It appears in the list as a manual snapshot with today's date.

Between snapshots, anything older than six hours and newer than the snapshot can't be
restored, so a week is the most that can be lost.

### Restore

1. **Something went wrong in the last 6 hours:** in **Backup & restore**, pick a time before
   it and press **Restore**. Neon keeps the current state as a branch named
   `production_old_<time>`, so the restore can itself be undone. **Preview data** shows the
   tables at that time first.
2. **Older than that:** use the snapshot. **Restore → One-step restore** replaces `production`
   with the snapshot and keeps the current state as `production (old)`; the connection string
   stays the same, so Render needs no new settings.
3. Either way, restart the web service on Render (**Manual Deploy → Restart service**): the app
   reads the card tables once at start.
4. Check the site: the front page, a share link, `/maps` and `/admin` (messages and saved
   readings). Once all is well, delete the `old` branch in **Branches**.

Readings, journal entries and messages saved after the restore point are lost, and their
links stop working.

### The journal key

Journal answers, notes, outcomes and names are encrypted with `JOURNAL_KEY` (set on Render).
A restored database is unreadable without it, so keep a second copy of the key somewhere safe
outside Render, and never in this repository.
