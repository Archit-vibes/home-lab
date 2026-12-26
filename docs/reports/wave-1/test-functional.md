# test-functional (wave 1): retest of fix round 1

**Task:** retest TF-01, TF-02, TF-03, BL-31, the notes screen and the icon at e677e60, at 390x844 touch and 1366x768.
**Result:** all closed. Four new bugs, TF-04 to TF-07; TF-05 and TF-06 come with the new scrolling list.
Passed with a test service (real app and page, two test skills, installed Edge); TF-03 used the README's own command.

| Row | Verdict | Evidence (both sizes unless said) |
| --- | --- | --- |
| TF-01 | closed | After 14 and 55 entries, then a question: newest reply, Yes, No and box all on screen. Same after 1,900-character replies (words, unbroken, emoji), after visiting Notes, and after turning the phone and back. An older reply arriving moves nothing, at the bottom or scrolled up. |
| TF-02 | closed | 12 lengths from 2,000 to 260,000 characters, in 6 kinds (letters, quotes, backslashes, Hindi, emoji, joined emoji): one entry each, "That is too long.", and the next command works. 1,040,000 too. Over 1 MiB on the README server: "The connection was lost before a reply...", then it reconnects. |
| BL-31 | closed | Late reply to an older command: Yes and No stay; tap Yes, tap No and typed yes each do the right thing, once. Also with three late replies and a second question. A newer command still removes them. |
| TF-03 | closed | README command: 0 of 40 stops hung, each within 0.2 s. Control without `--loop`: 6 of 40 hung (over 15 s), so the test can show the fault. Three open pages or ten reset sockets per stop; stopped with Ctrl+Break. |
| Notes screen | works | Server killed and restarted twice with the screen open: the error goes and the note returns by itself. |
| Icon | works | `favicon.svg` loads and decodes; no failed request or console error on load. |

## New bugs
- **TF-05, medium** (`web/src/styles.css:54`, `CommandView.tsx:25`). Scroll the replies up, then send a command: the list stays where it was,
  so its reply is out of sight. If it asks, Yes and No appear without the question. Repro: 25 notes, wheel or swipe up, `launch the rocket`.
  Suggest: go to the end when the person sends. Shots: `test_scrolled_by_hand_then_ask-laptop-*`, `test_swipe-iphone-*`.
- **TF-04, low** (`web/src/panels/command/conversation.ts:111`, `core/ws.py:181`). With a question open, send 2,001 characters: "That is too long."
  and Yes and No vanish, but the server keeps the question, and typing `yes` then runs it ("Launched.", count 1). Older than this
  round; fix1-web listed it as a risk. Suggest: a refused input also cancels the question, or the buttons stay. Shots: `test_refused_input_*`.
- **TF-06, low** (`web/src/styles.css:54`). From the 10th entry the list numbers are cut off at the left ("10." shows as "0." with a sliver):
  the scrolling box clips them. Seen at both sizes. Shots: `test_tf01_original-*-14-notes`.
- **TF-07, low** (`web/src/styles.css:58`). Phone on its side with a question open: the text box starts 342 px down, so at 844x390 it is cut by
  2 px, at 667x375 by 17 px, and at 750x342 it is fully below. Yes and No stay visible; scrolling the page reaches it. 390x450 and 1366x400 are fine.

## Commands run
- `python -m pytest -m browser`: 120 passed, 0 failed (111 s, beside other agents).
- `logs/fix1rt-func/probe_ui.py`: 66 passed, 4 failed. Two were my wrong expected text for "No" and passed once corrected. The other
  two sent over 1 MiB to the test server, which lacks `--ws-max-size`: the entry stays "..." there. On the README server it is answered.
- `probe_more.py` and `probe_swipe.py`: pass, after I replaced a swipe simulation that did not scroll. `tf03.py 40 flag`, `tf03.py 40 default`.
- Probes, `seen.jsonl` (measurements), logs and screenshots (`shots/`) are in `logs/fix1rt-func/`, not in git. No test added, nothing committed.

## Not tested
- Safari, a real iPhone, the on-screen keyboard (it may cover the box), enlarged text, Linux, the Docker image.
- Ctrl+C itself (Ctrl+Break takes the same path in uvicorn). Whether a question survives a dropped connection: my probe did not prove a drop.
