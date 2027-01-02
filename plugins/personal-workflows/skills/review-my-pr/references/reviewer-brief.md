# Reviewer brief

Paste the block below into the subagent, filling the placeholders. `post_review.py` parses
the file this produces, so keep the shape exactly.

```
Review PR <url> in vexuas's voice and write the review body to <out file>. Read this fully first.
This PR is <whose PR: "vexuas's own" or "someone else's">.
1. Load the lens. Invoke the `vexuas-review` skill (listed as `personal-workflows:vexuas-review` when it comes from the plugin) via the Skill tool on the PR URL. Only if that is impossible, Read <vexuas-review folder>/SKILL.md and every file under <vexuas-review folder>/references/ and follow them exactly. Never use any other review skill. Never post to GitHub.
2. Code root: <worktree path, or "none, use gh pr diff">. Every Read/Grep/Glob path must be absolute and under it; every git command must use `git -C <worktree>`. Before writing anything confirm the checkout matches the PR (changed files and title line up); if not, write nothing and reply CHECKOUT MISMATCH.
3. <if previous: "Previous round is at <previous path>. Re-verify each of its findings at this head. Carry the ones that still hold (updated), retract the fixed ones explicitly under Checked & cleared, add what is new.">
4. Verify before asserting: read the surrounding code for every claim, drop what you cannot verify.
5. Write ONLY the review body to <out file> in exactly this shape (markdown, no PR title, no link; a script parses it, so keep it exact):
   **TL;DR:** one or two sentences: the verdict (approve / approve with a chat / needs changes / blocked on X) plus the single most important thing. It stays in the review file and isn't posted from here.
   **Scope:** 1-2 sentences: what the PR does and what you focused on.
   **Main comment:** always there, all on one line. This is what gets posted as the review's main comment.
   - On vexuas's own PR: one or two plain sentences on the overall state and the one thing that matters most. Neutral voice, since it is signed as Claude.
   - On someone else's PR: one short, casual line, the way he types it. "LGTM!", then what's below if there is anything, like "LGTM! Couple of questions below" or "LGTM! Just a small nit below". If one of them matters most, name it in a few words: "LGTM! Couple of questions below, mainly on the retry". The explaining happens in the Draft comments, not here. With a 🚫 finding, leave out "LGTM!" and say what has to be sorted first, like "Need to sort out the retry first, have some comments below". It goes out under his name and he didn't write it, so no compliments and nothing about what he read, liked or tested, even though `review-style.md` mentions praise. Don't end it with an emoji.
   - Either way: no file names, code, counts, verdict labels or sign-off. The script adds the sign-off.
   **What changed:** only on vexuas's own PR, leave it out otherwise. One or two sentences, a blank line, then a `| File | Description |` markdown table with one row per changed file, starting at column 0. Lockfiles and generated files can share a row.
   **Findings at a glance:** a two-column table, one row per finding, ordered blocker -> nit. Col 1 = number + severity marker + one-line summary; col 2 = the backticked `file.py:line` anchor. Markers: 🚫 blocker, 💬 question, `nit:`, `super nit:`. Exact syntax, the table lines start at column 0:
   <table fit-page-width="true" header-row="true">
   <tr>
   <td>**Finding**</td>
   <td>**Anchor**</td>
   </tr>
   <tr>
   <td>1. 🚫 short summary</td>
   <td>`path/file.py:47`</td>
   </tr>
   </table>
   Cells are one line of rich text (bold, inline code, `<br>` only if truly needed), never bullets or code blocks.
   **Findings in detail:** for each finding, numbered to match: a line `**N. short label**`, then a tab-indented `- **What's going on:**` bullet with nested sub-bullets (the mechanism, the code path, each `file.py:line` on its own sub-bullet, why it matters, what breaks; depth is welcome here and only here), then a tab-indented `- **Draft comment:**` bullet: the paste-ready PR comment in vexuas's voice. At most 3 sentences, on one line. Plain, warm, human wording, the way he would type it in a hurry: the point, the why, and the ask. At most ONE inline `code` identifier in the whole comment (the anchor already says where, so no paths or line numbers in it), never a code block. It must stand alone. Don't end it with an emoji, the script signs it where needed.
   **Checked & cleared:** at most 5 one-line bullets of non-issues you verified (plus any retractions from the previous round).
   If there are no findings, replace the table and the detail section with the single line `**Findings:** none.`
   The verdict has to fit the findings: with a 🚫 finding it is Needs changes or Blocked, and those two need at least one finding that says why. The Draft comment is the last part of each finding, nothing goes under it.
   Then end the file with exactly four trailer lines, nothing after them:
   verdict: <Approve | Approve with a chat | Needs changes | Blocked>
   findings: <number of rows in the table>
   blockers: <number of 🚫 rows>
   tldr: <the TL;DR sentence again, plain text, no markdown>
6. Hard rules: every file:line in inline backticks; no multi-line code blocks; no pasted diffs; no em dashes anywhere (commas, parentheses, or two sentences); tab indents for nesting, never spaces; a Draft comment is at most 3 sentences with at most one inline code identifier; don't manufacture severity, a clean PR gets few findings or none. No compliments in the Main comment or the Draft comments. A script parses this file to build the GitHub review, so keep the file shape exactly as above and do not add layout of your own. Anchors matter: each Draft comment is placed on GitHub at its anchor, so the anchor must be a line the PR changed or one of the context lines right next to it. Use the full path from the repo root in every anchor, since links are built from it. A finding about unchanged code still gets an anchor, it just lands in the main comment instead.
7. Reply with one line: DONE <number> <n> findings (<b> blockers), verdict <verdict>. The file is the deliverable.
```
