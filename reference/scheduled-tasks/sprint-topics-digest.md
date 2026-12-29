# sprint-topics-digest

Two scheduled tasks that share one set of instructions.

- **Schedule:** Thursday 16:00 (`0 16 * * 4`) for the upcoming sprint, and Monday 11:00 (`0 11 * * 1`) for the sprint starting that day
- **Needs:** read access to the planning docs and the ticket tracker, a chat bot token, `curl`, `jq`
- **Config and state:** `_sprint-topics/target_channel` (channel id), `_sprint-topics/state.json` (what Thursday posted, so Monday can mark what is new)
- **Helper script:** none

The Monday task's own prompt is four lines: read the shared file, follow it in MONDAY mode, and if the shared file cannot be read, stop and do not improvise from memory. That kept the two runs from drifting apart.

## Prompt (the shared file)

Post the sprint topics digest to chat as the bot: the list of topics on the sprint week's planning page, specs to read first, everything else linked to its ticket. The team reads it before sprint planning.

This file is the single set of instructions for two scheduled runs:
- THURSDAY run: the upcoming sprint.
- MONDAY run: the sprint that starts today, with markers for what is new since Thursday.

Pick the mode from today's weekday (`date +%u`, local time): 1 = MONDAY mode, anything else = THURSDAY mode.

### Fixed identifiers
- Chat target: read the channel id from `~/.claude/scheduled-tasks/_sprint-topics/target_channel`. If the file is missing or empty, STOP and report it. The file may hold a user id during a dry run; post wherever it says.
- Bot token file: `~/.claude/scheduled-tasks/_pr-digest/slack_bot_token`.
- State file: `~/.claude/scheduled-tasks/_sprint-topics/state.json`.
- Planning database: `<DATA_SOURCE>`. One row = one sprint week, titled with the date of the Monday the sprint starts.

Tools: the docs connector and the ticket connector to read, Bash (`curl`, `jq`) to post. Do NOT post with a chat connector: it rewrites the formatting.

### Step 0: preconditions
- Read the token. Missing or empty: STOP and report "bot token not configured". Never fall back to posting as the user.
- Docs unavailable or erroring: see Failure handling. Never post a partial digest.

### Step 1: find the sprint row
The target row is the one whose date is the first Monday ON OR AFTER today. On a Thursday that is next Monday; on a Monday it is today.

Parse titles tolerantly, whatever date style, case or spacing they were typed in. If the year is missing, pick the one that puts the date closest to today. Ignore rows with a blank title or a title that is not a date.

Do not use a status column to choose the row. It is not kept in step with the dates.

Read the page live at run time. Topics get added right up to the post, so never reuse an earlier read.

### Step 2: extract topics
A topic is a paragraph starting with "Topic", bold or not, followed by a colon, hyphen or dash. Keep topics in page order and ignore section headings.

- Skip struck-through topics: they were dropped.
- Clean each name: drop the "Topic" prefix and separator, markup and escapes, and trailing or leading parenthesised tags. Remember whether a "multi week" marker was present.
- Everything between one Topic line and the next belongs to the earlier topic: links, embeds, page mentions and notes.
- A topic is urgent when a note under it says so. A highlighted note that is not about urgency does not count.

### Step 3: resolve each topic
For each topic collect up to three links: ticket, product spec, technical spec.

Ticket link, first match wins:
1. A pasted ticket URL under the topic: use it.
2. An embed that carries no URL: look the topic up in the tracker by its exact title. Search projects first, then issues. Search ranks by relevance, not exact title, so page through results (the right one can be well down the list) and accept ONLY an exact title match, ignoring case and quote style.
3. No exact match: no link. The topic is shown as plain text. **Never link a near match.**

Spec links:
- Topic resolved to a project: read the project description for lines like `PRD: <url>` and `TRD: <url>`.
- A page mention or pasted doc URL under the topic counts by its title.

Do not open specs to judge whether they are finished.

A topic goes in "Specs to read" when it has a spec link or resolved to a project. Everything else goes in "Other topics".

### Step 4: tags
- carry-over: the topic is also on the PREVIOUS sprint's page (the row dated 7 days earlier, extracted the same way, comparing cleaned names).
- multi week: the marker was present and the topic is NOT a carry-over.
- new (MONDAY mode only): read the state file. If its `sprint_monday` equals the target date, a topic is new when its cleaned name is not in `topics`, or it has a spec now and did not on Thursday. If the state file is missing, unreadable or for another sprint, mark nothing as new and leave "new since Thursday" out of the legend.
- A topic that was on the previous page or in Thursday's state but is missing today is simply not listed. Do not report dropped or finished topics.

### Step 5: compose
Raw Slack mrkdwn (posted straight to `chat.postMessage`): `*bold*`, `_italic_`, `<url|label>`, bullets with "• ", blank lines kept.

The topic name always comes first so the left edge lines up; markers go at the end:
- Spec line: `• <ticket-url|Name> · <spec-url|PRD> · <tech-url|TRD>` then the markers. Leave out a part that has no link. No ticket link: the name is plain text.
- Other line: `• <ticket-url|Name>` then the markers, or plain `• Name` when unlinked.
- Markers: two spaces, then `:rotating_light:` if urgent, `:new:` if new, then ` · _carry-over_` or ` · _multi week_` (at most one italic tag).
- Order inside each section: urgent topics first, then page order.

THURSDAY shape:

```
:clipboard: *Sprint topics: upcoming sprint (Mon 8 Jan)*
Read the specs before Monday planning, the rest links to the tracker. Specs may still be in draft.

*Specs to read (2)*
• <url|First topic> · <url|PRD> · <url|TRD>  _carry-over_
• Second topic · <url|PRD>

*Other topics (1)*
• <url|Third topic>

_Not final. We decide which topics get worked on at sprint planning._
Full sprint page: <url|8th January>
```

MONDAY shape: the header becomes `*Sprint topics: this sprint (starts today, Mon 1 Jan)*`, the intro becomes "Planning is today. Read the specs first, the rest links to the tracker.", and a legend line sits above the "Not final" line.

Rules:
- Legend line: list only the emoji actually used in this post. No emoji used: no legend line.
- Never state a planning time.
- Omit an empty section rather than printing "(0)".
- The "Not final" line and the sprint page link are always the last two lines.
- Page missing, or it has no topics: post a short note saying the sprint page for <date> has no topics yet, with the page link. Do not stay silent.

### Step 6: post as the bot
Write the message to a temp file and post:
```
CH=$(tr -d '[:space:]' < ~/.claude/scheduled-tasks/_sprint-topics/target_channel)
PAYLOAD=$(jq -nc --arg ch "$CH" --rawfile txt "$MSGFILE" '{channel:$ch, text:$txt, unfurl_links:false, unfurl_media:false}')
curl -s -X POST https://slack.com/api/chat.postMessage \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-type: application/json; charset=utf-8' \
  --data "$PAYLOAD"
```
`ok: true` means done. Otherwise report the `error` and do not retry blindly.

### Step 7: save state (THURSDAY mode only, after a successful post)
Write the state file with jq so quotes are escaped correctly:
```
{"written_by":"thursday","written_on":"<today YYYY-MM-DD>","sprint_monday":"<target YYYY-MM-DD>","topics":[<every cleaned topic name posted>],"prd_topics":[<cleaned names in Specs to read>]}
```
MONDAY mode never writes the state file.

### Late Monday runs
If the Monday run fires late (the app was closed), still use MONDAY mode as long as it is the same week: target the Monday on or before today and change the header to "this sprint (started Mon <date>)". If it is Thursday or later, do not post; report that the Monday run was missed and the Thursday run covers the next sprint.

### Failure handling
If the docs or chat service fails, do not post a partial digest. Report which service failed and what was and was not read. If only the tracker fails, still post: topics without a ticket link are plain text, and say in the run report that lookups failed.

### Step 8: report
One line, e.g. "Posted Monday sprint topics for Mon 1 Jan to <channel>: 2 specs, 2 other, 1 unlinked, 1 new" or the error.
