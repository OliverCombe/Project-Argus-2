# Project-Argus
Teutonnia

Backend manual run:
python -m uvicorn api:app --reload

Bot manual run:
python bot.py

I use Ruff for static analysis. Bash code test:
python -m ruff check . --select F821

Regression suite:
python -m pytest --tb=short

My bash copy-pastes^

Implemented capabilities:

- Persistent infrastructure object registry
- Validated containment relationships
- Automatic ontology synchronization
- Authorization-aware object discovery
- Hierarchical object exploration
- Historical observation resolution
- Collection-quality-aware statistical analysis
- Historical observation visualization
- Paginated hierarchy visualization
- Bounded asynchronous chart rendering
- Centralized Discord operator interface
- Automated authorization and execution testing

## Discord activity timestamps

For `POST /discord/activity/batch`, send `created_at` and each event's `hour`
as strings with a date, uppercase T, time through seconds, and either Z or
a numeric offset such as `+05:30`. Fractional seconds may contain 1–6 digits.

ARGUS converts both fields to UTC. Each event must start exactly on a UTC
hour and cannot follow batch creation or the server's current hour.
For example, `2026-01-01T05:30:00+05:30` represents midnight UTC and is
valid for a batch created at `2026-01-01T00:15:00Z` within the retention window.

Batch creation may lead the server clock by up to five minutes. The server
returns 410 for batches older than `MAX_BATCH_AGE_DAYS` or events before
the UTC hour containing that cutoff. Invalid formats, misaligned hours,
and inconsistent or future times return 422. A rejected batch records
neither activity nor a processed batch ID.

## Retrying Discord activity batches

Reuse the same batch UUID, creation time and events when retrying a submission.
Event order and equivalent timezone offsets can vary. Each guild, channel and
UTC hour combination may appear only once per batch. Send later increments
for the same hour under a new UUID.

Within the retention window, a valid retry returns `already_processed`.
Changing the payload for a recorded UUID returns HTTP 409 and leaves totals
unchanged. The bot retains conflicting batches for investigation. Check the
original submission before assigning a new ID to avoid double counting.

The first valid submission upgrades older databases automatically. ARGUS
stores a SHA-256 digest of the normalized payload with each new batch ID.
IDs recorded before the upgrade still prevent duplicate writes, but their
original contents cannot be compared.
