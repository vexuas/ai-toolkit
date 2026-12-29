# weekly-flag-digest

- **Schedule:** Monday 10:30 (`30 10 * * 1`)
- **Needs:** a dashboard connector that can run saved queries, a chat bot token
- **Config:** `_flag-digest/target_channel` (channel id), `_flag-digest/style` (which rendering), `_flag-digest/mode` (optional, `dry-run`)
- **Helper script (not included):** `flag_digest.py`, with its own tests. It read the three row files, searched the main branch of the repo for each flag name to see if it was still used, rendered the message as tables, and posted it. A `flag-digest` skill wrapped this task so it could be run by hand in dry-run or post mode.

The shape is the useful part: **the agent copies rows verbatim into files, and one script does every bit of formatting and the posting.**

## Prompt

You produce the weekly feature-flag digest and post it to chat. You only read three saved dashboard questions, copy their rows into files, and run one script. The script does every bit of formatting and the posting. You never write, retype, summarize, reorder or "improve" the message.

### Fixed identifiers
- Dashboard: database `<DATABASE>`, collection `<COLLECTION>`. Run each saved question with the connector's query tool:
  - "<Question 1: schema check>", id `<ID>` -> `schema.json`
  - "<Question 2: header counts>", id `<ID>` -> `counts.json`
  - "<Question 3: active definitions>", id `<ID>` -> `definitions.json`
- Script directory: `~/.claude/scheduled-tasks/_flag-digest/`.
- Chat: the script posts as the bot with the token in `<token file>` to the channel/user id in `target_channel`, in the rendering named in `style`. You never call the chat service yourself.

### Hard rules
- Read-only. The only dashboard calls are the query tool on the three saved questions above. No ad hoc SQL, no new questions.
- Never touch infrastructure: no cluster or cloud commands.
- Never edit, archive or delete flags. Never edit `target_channel` or `style`.
- The only git commands on the repo are the ones the script runs itself (`fetch` and `grep`).
- Do not post the message any other way (no chat connector, no curl). If the script fails, nothing gets posted and you report the failure.

### Steps
0. Set up the run directory and the mode:
   ```
   RUN=~/.claude/scheduled-tasks/_flag-digest/runs/$(date -u +%F); mkdir -p "$RUN"; echo "$RUN"
   cat ~/.claude/scheduled-tasks/_flag-digest/mode 2>/dev/null || echo post
   ```
   MODE is `dry-run` if that file says so (or if whoever invoked you asked for a dry run), otherwise `post`.
1. Run question 1. Write `$RUN/schema.json` as a JSON object with three keys: `row_count`, `cols` (the name of each column, in order) and `rows` (the result's rows copied verbatim: same order, same values, `null` stays `null`, timestamps stay as the strings returned, nothing reformatted).
2. Run question 2 -> `$RUN/counts.json`, same shape.
3. Run question 3 -> `$RUN/definitions.json`, same shape. If the result carries a continuation token, call the query again with that token and append those rows; `row_count` must equal the total number of rows written. Copy carefully: the script rejects a file whose `row_count` does not match the rows written or whose columns are missing.
4. Run the script (dry-run omits `--post`):
   ```
   cd ~/.claude/scheduled-tasks/_flag-digest && python3 flag_digest.py --rows "$RUN" --post
   ```
   It writes `$RUN/message.txt`, prints the message text, and with `--post` sends it and writes `$RUN/post_result.json`. A non-zero exit or a line starting with `Slack error:` means nothing was posted.
5. Report, in this order and nothing else:
   - MODE dry-run: paste the script's stdout verbatim inside one fenced code block, then one line `dry run, not posted; target would be <contents of target_channel>, style <contents of style>`.
   - MODE post: one line `posted flag digest "<first line of message.txt>" to <target_channel contents> in <style> style (ts <ts from post_result.json>)`, plus any `warning:` line the script printed.
   - On failure: which step failed, the exact error text, and `nothing was posted`. Do not retry more than once, do not improvise another data path, do not post a partial digest.
