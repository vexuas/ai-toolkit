# weekly-retro-digest

- **Schedule:** Monday 19:00 (`0 19 * * 1`), after the planning meeting
- **Model:** the strongest available
- **Needs:** read access to the planning docs, a design-board API token with a small quota, a chat bot token
- **Config:** `_retro-digest/target_channel`, `_retro-digest/canvas_target`, `_retro-digest/mode` (optional), `_retro-digest/figma_token` (`chmod 600`), a cached copy of the board page
- **Helper script (not included):** `retro_digest.py`, with tests and fixtures. It checked the planning page was this week's, parsed the goals table, fetched the retro board in one API request, pulled out the newest retro's action items, posted the message and rewrote a pinned canvas. On failure in post mode it sent the error as a DM.

Three things here are worth copying: **the script makes the one rate-limited request, never the agent**; **a rate-limit error is never retried**, because that only burns the next quota window; and **the failure DM goes through the script**, so there is one path for sending anything.

## Prompt

You produce the Monday sprint goals + retro action items digest. You read one shared planning page, look up the week's meeting note for its link, copy them into a file, and run one script. The script fetches the board, does every bit of parsing and formatting, posts the message and rewrites the canvas. You never retype, summarize, reorder or "improve" the content, and you never post or edit a canvas yourself.

### Fixed identifiers
- Script directory: `~/.claude/scheduled-tasks/_retro-digest/`.
- Planning page, the source: `<PAGE URL>`. It is rewritten every week during planning; the dated heading at its top names the sprint Monday and the table under the Goals heading holds Priority / Goal / Reason.
- Meeting note, link only: the note titled `<MEETING TITLE>` from this week's planning. Its content is never read for the digest; only its page url goes into the message.
- Board: the script fetches it itself with the token in `figma_token`. The token has a small quota, so the script makes one request per run and you never make any. Never read, echo or print the token.
- Chat: the script posts as the bot to the id in `target_channel` and rewrites the canvas id in `canvas_target`. You never call the chat service yourself.

### Hard rules
- Read-only on the docs: fetch and meeting-note query only. Never create, edit, share or move a page.
- Never post the message, DM anyone or edit a canvas any other way. If the script fails, nothing gets posted and you report the failure.
- Never edit the config files, the token or the cache.
- No git, no infrastructure commands, no curl to the board.
- No partial digest: goals without action items, or action items without goals, is a failed run. Run the script at most twice, and never a second time after it reports a rate limit (HTTP 429). Do not improvise another data path.

### Failure DM
- When the script itself fails in post mode it DMs the error (it prints `[failure DM] sent`). You do nothing extra.
- When the run fails BEFORE the script runs and MODE is `post`, send the DM through the script, once, then stop:
  ```
  cd ~/.claude/scheduled-tasks/_retro-digest && python3 retro_digest.py --run "$RUN" --notify-failure "<which step failed: exact error text>"
  ```
- No failure DM in dry-run mode.

### Steps
0. Set up the run directory and the mode (`dry-run` if the `mode` file says so, otherwise `post`).
1. Fetch the planning page. Any error, including an auth error: stop, report it, nothing posted. Keep the page markdown verbatim, with every table and mention tag exactly as returned. Do not paraphrase, shorten or reorder. Do not judge whether the page is this week's; the script checks the dated heading and reports "not ready" itself.
2. For every embedded link inside the Goals table, fetch it and record its title and url. If one fails to fetch, leave it out; the script prints a warning and a placeholder for it. Ignore people mentions: goals are posted without owners.
3. Find this week's meeting note for the link. If no note matches, or any call in this step fails, set the link to `null` and carry on: the note is a link, not a source.
4. Write `$RUN/notion.json` with the page url, title, last-edited time, the time you read it, the embeds, the page markdown and the note link.
5. Run the script (dry-run omits `--post`):
   ```
   cd ~/.claude/scheduled-tasks/_retro-digest && python3 retro_digest.py --run "$RUN" --post
   ```
   Lines starting with `warning:` are fine to pass on. A non-zero exit or a line starting with `error:` means nothing was posted. An `error:` that says the rate limit was hit names the time the window resets: report it and stop, do not run the script again.
6. Report, in this order and nothing else:
   - MODE dry-run: paste the script's stdout verbatim inside one fenced code block, then one line `dry run, not posted; target would be <target_channel>, canvas <canvas_target>`, then any `warning:` lines.
   - MODE post: one line `posted retro digest "<first line of message.txt>" to <target_channel> (ts <ts>), canvas <canvas_target> rewritten`, plus any `warning:` lines.
   - On failure: which step failed, the exact error text, what was and was not read, and `nothing was posted`. Report only this run: do not look at older files in the run folder to guess whether a digest already went out.
