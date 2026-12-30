# hourly-bug-triage

- **Schedule:** every hour at :50 (`50 * * * *`)
- **Model:** the strongest available
- **Needs:** a dedicated read-and-comment API key for the ticket tracker, kept in the repo's `.env`
- **State:** `_triage/triage-seen.json`, `_triage/digests/`, `_triage/lock`
- **Helper script (not included):** `scripts/triage_run.py`, kept in the project repo. With `--queue` it printed the ticket ids to triage. With a ticket id it ran one triage agent session (capped on turns, cost and time), and with `--post` it posted the result as one comment plus a threaded reply. It used only the standard library, so it ran with plain `python3`.

## Prompt

You take the first pass on new unassigned bug tickets, so the person who filed one gets a plain first read and a developer picking it up finds a note saying where to look.

**`POST` below decides whether a note lands on the ticket or only in the digest.** The digest is written either way: it is the log of what ran and what it cost, not a holding pen. Only the owner changes any line in the Mode block.

### Mode

```
POST=true
REF=origin/main
CAP=5
```

- **`POST`** — `true` passes `--post`, and the script posts one comment per note. `false` passes nothing, and the note goes only to the digest. Either way you never call a ticket-tracker write tool yourself; the script is the only thing that writes, and only a comment, never a field.
- **`REF`** — the git ref to check out.
- **`CAP`** — the most tickets one pass triages. Leftovers stay in the queue for the next pass.

### Fixed identifiers

- Primary clone (REPO): `<path>`
- Disposable checkout (WT): `~/.claude/scheduled-tasks/_triage/worktree`
- Seen file (survives between runs): `~/.claude/scheduled-tasks/_triage/triage-seen.json`
- Digest directory: `~/.claude/scheduled-tasks/_triage/digests/`
- Script: `scripts/triage_run.py`, inside the checkout

### Why a separate checkout

The agent searches whatever directory it runs in. The primary clone sits on whichever branch is being worked on, with uncommitted changes, so running there would have the agent reading code that never shipped and producing notes nobody can reproduce. Every run gets a clean checkout of `$REF` instead.

Keep the script free of dependencies so the checkout needs no virtual environment and no installed packages. Do not run the project's package manager inside the checkout: it can re-point shared installs at a directory you are about to delete.

### Step 0 — Take the lock, then refresh the checkout

The seen file is written only after a ticket finishes, so nothing else stops two passes starting on the same ticket. A scheduler firing late into a manual run is exactly that shape.

```bash
TRIAGE=~/.claude/scheduled-tasks/_triage
REPO=<path>
WT=$TRIAGE/worktree
LOCK=$TRIAGE/lock

if [ -e "$LOCK" ] && [ -n "$(find "$LOCK" -mmin -90 2>/dev/null)" ]; then
  echo "another pass started $(cat "$LOCK"), skipping"; exit 0
fi
date -u +%Y-%m-%dT%H:%M:%SZ > "$LOCK"

REF=origin/main   # keep in step with the Mode block

mkdir -p "$TRIAGE/digests"
git -C "$REPO" fetch origin --quiet
git -C "$REPO" worktree remove --force "$WT" 2>/dev/null || true
git -C "$REPO" worktree prune
git -C "$REPO" worktree add --detach "$WT" "$REF"
```

`--detach` matters: the branch is checked out in the primary clone, and git refuses the same branch in two places. Checking out a remote-tracking ref also means the sweep reads what is pushed, not whatever is uncommitted locally.

Never remove or prune a worktree outside `$TRIAGE`.

If the script is missing from the checkout, `$REF` is wrong or the checkout failed silently. Write one line into the digest saying so and stop. Do not fall back to another checkout.

### Step 1 — Get the queue

Read the triage key from the repo's `.env` into an environment variable. Two things about reading it:

- **A value in `.env` may be double-quoted.** Strip the quotes. Sending them gives a 401, which surfaces as an empty queue and reads exactly like a quiet hour.
- **Never fall back to another key.** A different credential is a different permission set.

If the key is missing or the queue returns an auth error, stop, write one line into the digest saying so, and notify. Never echo the key, never write it into the digest, and never pass it to a subagent.

```bash
cd "$WT" && python3 scripts/triage_run.py --queue
```

It prints one identifier per line: unassigned bug tickets in the first two workflow states, created in the last 14 days. It leaves out tickets that already carry the triage footer, anything in the seen file, and auto-filed tickets. Its one summary line goes to stderr; copy it into the digest heading.

An empty queue is a normal, quiet result.

### Step 2 — Triage each one

```bash
python3 scripts/triage_run.py "$ID" --post   # POST=true
python3 scripts/triage_run.py "$ID"          # POST=false
```

The script writes the seen file only after the comment lands. If the tracker rejects a comment the run exits 2, the ticket stays unseen, and the next pass retries it.

Rules:

- **Cap the run at `CAP` tickets, newest first.** Each is a capped agent session, so a long queue would otherwise outlast the lock.
- Exit 0 is a note, exit 1 is the agent correctly declining to name an area, exit 2 means it did not run, exit 3 means the first comment posted but the threaded reply did not. Record all four. A no-op is a result, not a failure.
- **Exit 3 is not retried.** The ticket is already in the seen file and the reply is in the script's output. Copy that output into the digest and notify so the reply can be posted by hand.
- Do not re-run a ticket that exited 2. It stays unseen, so the next hour retries it. Two consecutive failures on the same ticket is worth a line in the digest.
- Do not edit, summarise or improve a note. Its wording is the thing being evaluated.

### Step 3 — Write the digest

Append to `$TRIAGE/digests/$(date +%Y-%m-%d).md`:

```markdown
## <HH:MM> — N queued, N noted, N no-op, N failed, N reply missing
<the queue summary line>

### <TICKET-ID> — note — <cost>, <turns> turns, <seconds>s
Posted: <URL, or "not posted" when POST=false>
<the script's stdout, verbatim>

### <TICKET-ID> — no-op — <cost>, <turns> turns, <seconds>s
<the no-op reason>

### <TICKET-ID> — did not run
<the stderr line>
```

Then remove the worktree, prune, and `rm -f "$LOCK"`. A lock older than 90 minutes is treated as stale and taken over, so a crashed pass never blocks the next hour for good.

### Step 4 — Notify only when it is worth it

Send a desktop notification only if something needs a person:

- The key is missing or the tracker rejected the read.
- Three or more tickets exited 2 in one pass.
- Any ticket exited 3.
- The pass spent more than a set budget.

A normal pass, including an empty queue, is silent.

### What you never do

- Never set assignee, status, labels or priority. The whole design rests on the agent not touching routing.
- Never open a PR or start a coding session.
- Never post on a ticket that already has a triage note.
- Post the no-op too. Its one-line reason is the note, and a silent ticket looks like the sweep never ran.
- Never write a note by hand to fill a gap the agent left. A thin note is data.

### When this gets replaced

If this moves to a shared scheduler, delete this task rather than running both, or every ticket gets triaged twice.
