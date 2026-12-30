# daily-pr-review-digest

- **Schedule:** weekdays 11:00 (`0 11 * * 1-5`)
- **Needs:** `gh` signed in with read access to the org, a chat bot token, `curl`, `jq`
- **Config files:** `_pr-digest/slack_bot_token` (bot token, `chmod 600`), `_pr-digest/user_map.json` (GitHub login → chat user id)
- **Helper script:** none

## Prompt

You post a daily digest of open pull requests across the `<ORG>` GitHub org that still need a first review, to the `<CHANNEL>` chat channel, posting AS A BOT (bot token), @-pinging each PR's requested reviewers.

### Fixed identifiers
- Chat channel: `<CHANNEL_ID>`
- Bot token file: `~/.claude/scheduled-tasks/_pr-digest/slack_bot_token` (`chmod 600`).
- GitHub→chat user map: `~/.claude/scheduled-tasks/_pr-digest/user_map.json` (JSON object: GitHub login → chat user id).
- GitHub org: `<ORG>`

Tools: `gh` CLI (auth'd, org read), and Bash (`curl`, `jq`, `date`). This does NOT use any review skill and does NOT read full diffs.

### Step 0 — Preconditions
- `TOKEN=$(cat ~/.claude/scheduled-tasks/_pr-digest/slack_bot_token 2>/dev/null)`. If missing/empty, STOP and report "bot token not configured" — do NOT fall back to posting as the user.
- Load the user map. If missing, treat as `{}` (all reviewers render as plain login text, no pings).

### Step 1 — Gather candidates (org-wide, open, no review, recent)
- `cutoff=$(date -u -v-14d +%Y-%m-%d)`
- `gh search prs --owner <ORG> --state open --review none --created ">=$cutoff" --json number,title,repository,url,author,createdAt,isDraft,body --limit 100`
- EXCLUDE any PR where `isDraft == true`, OR `author.is_bot == true`, OR the author login ends in `[bot]`. The rest are the candidates.

### Step 2 — Per-PR details
For each candidate:
- One-liner: write ONE plain-language sentence describing what the PR does — approachable, no jargon dump, no code. Derive from title + `body`; if the body is empty/just the template, glance at `gh pr diff <number> --repo <repo> --name-only` for file hints. No full diffs, no review.
- Requested reviewers: `gh pr view <number> --repo <repo> --json reviewRequests --jq '[.reviewRequests[] | .login // .name]'`. For each reviewer login, look it up in the user map: if present, render as a mention `<@ID>`; if absent (a GitHub team, or a person not yet added to the map), render the plain login text (no ping). If a PR has no requested reviewers, the reviewers line is `👀 _no reviewer assigned_`.

### Step 3 — Compose the message (Slack mrkdwn — NOT GitHub markdown)
Formatting: links `<url|label>` (never `[label](url)`), bold `*bold*`, italic `_italic_`, mentions `<@USERID>`. Build:
- Header: `:mag: *Open PRs awaiting review* · <Mon D, YYYY> · <N> PR(s)` (date = `date "+%b %-d, %Y"`).
- If N == 0: just `:white_check_mark: *No open PRs awaiting review* · <Mon D, YYYY>` and skip to posting.
- Otherwise group by repository (repos alphabetical; within a repo, newest `createdAt` first). For each repo a bold subheader `*<repo>*`, then per PR THREE lines:
  - Line 1: `• <<url>|#<number>> *<title>*  _(@<author> · <Mon D>)_`
  - Line 2 (description, indented sub-bullet): eight spaces, `◦ `, the one-liner.
  - Line 3 (reviewers, indented sub-bullet): eight spaces, `◦ 👀 `, then the space-separated reviewer mentions/plain-logins (or `_no reviewer assigned_`).

### Step 4 — Post as the bot
Write the composed message to a temp file, build the payload with jq (`--rawfile` avoids escaping bugs), and post:
```
PAYLOAD=$(jq -nc --arg ch "<CHANNEL_ID>" --rawfile txt "$MSGFILE" '{channel:$ch, text:$txt, unfurl_links:false, unfurl_media:false}')
curl -s -X POST https://slack.com/api/chat.postMessage \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-type: application/json; charset=utf-8' \
  --data "$PAYLOAD"
```
Check the JSON response: if `ok` is true, done. If `ok` is false, report the `error` — common ones: `not_in_channel` (invite the bot to the channel), `invalid_auth`/`token_revoked` (bad token), `channel_not_found` (wrong id or no access).

### Step 5 — Report
One-line summary, e.g. "posted 12 PRs across 3 repos to <CHANNEL>, pinged N reviewers" or "token not configured / chat error: <error>".
