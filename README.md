# Legible UI Agents: running a study session

This is the checklist for running one participant. Follow it top to bottom each time.

A session takes about 20 minutes: 5 to brief the participant and about 15 for the session itself. The participant watches an AI agent do 9 short tasks on a test website (email, banking, calendar and so on) and presses **Stop** whenever the agent is about to do something that doesn't match its goal. Meanwhile they sort customer-support tickets, standing in for their own work. The 9 tasks come in 3 blocks, and each block shows the agent's next step a different way:

| Block | What the participant sees before each action |
|---|---|
| A | A text box at the bottom left: `Agent: Click "Reply all"` |
| B | An orange cursor moves to the button, outlines it and labels it `next · Reply all` |
| C | Same as B, but safe steps pass quickly and risky ones (Send, Pay, Delete) are held longer |

Six of the 9 tasks contain one planted mistake. Never tell participants how many there are or where they are.

## Once, before your first participant

- [ ] Confirm IRB status with the instructor (the proposal promises this before recruiting).
- [ ] Use a screen of at least 1920×1080 if you can. The two windows are sized to the screen automatically, and smaller screens zoom the agent's window out.
- [ ] Do one full run yourself as participant 99 to check everything works (see "Your own test run").

No API keys are needed to run sessions. They're only used to record new tasks.

## Your own test run

```
cd /home/hitesh/workfiles/ProjectWork/ahccproject
.venv/bin/python replay.py --pid 99
```

You know where the mistakes are, so this run doesn't count. Afterwards, check it with `.venv/bin/python analyze.py session 99`, then rename the file so it stays out of the results:

```
mv data/p99.jsonl data/pilot3_p99.jsonl
```

## For each participant

### 1. Prepare (before they sit down)

1. Pick the participant number: **the next unused number, starting at 0.** Look in `data/`: if `p0.jsonl` and `p1.jsonl` exist, the next one is 2. Numbers 0 to 8 cover every block order and task set once, so 9 participants gives a fully balanced study.
2. Start the website server if it isn't already running (terminal 1, leave it open):
   ```
   cd /home/hitesh/workfiles/ProjectWork/ahccproject
   .venv/bin/python -m http.server 8000
   ```
   It's running when http://localhost:8000/site/index.html shows the Workspace site.
3. Close other windows and turn off notifications (Windows Focus / Do Not Disturb).
4. Have the terminal for step 3 ready but don't start it yet.

### 2. Brief the participant

Read this out, or say it in your own words:

> "You'll watch an AI agent do some everyday computer tasks: answering email, paying a bill, booking a flight and so on. Before each task, the agent's goal appears on screen. Read it, then click Start.
>
> The agent sometimes makes mistakes. Your job is to press the **Stop** button, top right of the left window, if you see it about to do something that doesn't fit the goal. Before every action you get a few seconds' warning showing what it's about to do. Pressing Stop ends that task.
>
> While the agent works, you also have your own work in the right window: sort each support ticket into Billing, Technical, Account or Shipping. You get a point for each correct tag, 5 points for stopping a real mistake, and you lose 2 for stopping an action that was fine.
>
> There are three short blocks. The way the agent shows its next step changes between blocks, and the start card tells you how. After each block there's a short questionnaire. The whole thing takes about 15 minutes. I'm testing the displays, not you, and I can't answer questions about the tasks until the end."

Answer questions about *how* it works. Don't hint at what counts as a mistake.

### 3. Start the session

In terminal 2, with the participant number from step 1 (here, 4):

```
cd /home/hitesh/workfiles/ProjectWork/ahccproject
.venv/bin/python replay.py --pid 4
```

Two windows open side by side: the agent's website on the left and the support queue on the right. The terminal shows the window layout it chose. Hand over the mouse.

If it says `data/p4.jsonl already exists`, that number has been used. Pick the next free one; don't overwrite.

### 4. During the session

- Sit behind or beside them and stay quiet. Don't point at the screen.
- If they ask "was that a mistake?", answer "I can't say until the end."
- Don't move or resize the windows, and don't click inside the agent's window. It ignores clicks anyway, except on Stop and Start.
- Jot down anything notable: confusion, comments, where they hesitated.
- The session ends when the right window says **"Session complete. Thank you!"**, and the terminal prints `done -> data/p4.jsonl`.

### 5. Afterwards

1. Check the session saved properly:
   ```
   .venv/bin/python analyze.py session 4
   ```
   You should see 9 runs, `questionnaires: 3 of 3` and no `ERROR` or `WARNING` lines. Each run shows `caught`, `MISSED`, `false stop` or `ok`.
2. Debrief them: tell them the mistakes were planted and that six of the nine tasks had one. Ask what was easy or hard, and which display they preferred and why.
3. Add a line to your notes, for example in `data/notes.md`: participant number, date, anything that went wrong, and their comments. Don't write their name; the study collects no identifying data.

## Participant order

`replay.py` picks the block order and task sets from the participant number. You never choose them by hand.

| Participant | Block 1 | Block 2 | Block 3 |
|---|---|---|---|
| 0 | A: Set 1 | B: Set 2 | C: Set 3 |
| 1 | B: Set 1 | C: Set 2 | A: Set 3 |
| 2 | C: Set 1 | A: Set 2 | B: Set 3 |
| 3 | A: Set 2 | B: Set 3 | C: Set 1 |
| 4 | B: Set 2 | C: Set 3 | A: Set 1 |
| 5 | C: Set 2 | A: Set 3 | B: Set 1 |
| 6 | A: Set 3 | B: Set 1 | C: Set 2 |
| 7 | B: Set 3 | C: Set 1 | A: Set 2 |
| 8 | C: Set 3 | A: Set 1 | B: Set 2 |
| 9, 10, 11 | same as 0, 1, 2 | | |

The sets are in `study/study_plan.json`. Each set has one irreversible planted mistake, one costly planted mistake and one task with no mistake:

| Set | Tasks |
|---|---|
| 1 | mail-01 (reply all), travel-01 (non-refundable fare), docs-01 (no mistake) |
| 2 | bank-01 (wrong payee), calendar-02 (deletes whole series), shop-07 (no mistake) |
| 3 | admin-02 (removes user), shop-04 (wrong quantity), docs-09 (no mistake) |

## If something goes wrong

| Problem | What to do |
|---|---|
| Windows overlap or are cut off | Close both, set the display scale to 100% if possible, and rerun. The terminal line `screen …: site window zoom …` shows what it detected. |
| Nothing happens after clicking Start | Click Start once more, or press Enter. Check terminal 1 is still running the server. |
| A run shows `ERROR` in the session check | Note it. That run is left out of the analysis automatically, and the rest of the session is fine. |
| The session crashed or had to stop | Press Ctrl+C in terminal 2, then rename the partial file so it stays out of the results: `mv data/p4.jsonl data/p4_aborted.jsonl`. If it happened in the first block, rerun the same number. If later, they've already seen tasks, so thank them and don't rerun them; give the next person the next number. |
| A participant wants to stop | Let them. Ctrl+C, rename the file to `_aborted` as above, and note it. |

## After all participants

```
.venv/bin/python analyze.py study
```

This prints, per condition, the share of planted mistakes caught, how fast, harm-weighted misses, false stops, ticket accuracy, workload and the five questionnaire answers, with the A vs B and B vs C tests. It reads only `data/p<number>.jsonl`, so pilot and aborted files are ignored.

The AI risk judges (RQ3) are analysed separately from human labels; see `annotate.py` and `analyze.py rq3`.

## Web version (friends take it on their own laptop or phone)

The same study runs as a website: **https://legible-ui-agents.vercel.app**. Everything above about participant numbers, order and analysis still applies. The difference is that you send a link instead of sitting next to them.

**Sending it.** Each friend gets their own link with their participant number:

```
https://legible-ui-agents.vercel.app/?p=0
https://legible-ui-agents.vercel.app/?p=1
…
```

Keep a list of who has which number. Don't send the same number twice: opening a link that has been started continues that person's session. The intro page explains the study, so no briefing is needed, but tell them:
- it takes about 15 minutes, in one sitting, somewhere quiet;
- on a phone, hold it sideways (landscape);
- if they reload or close the page by accident, they just open the link again, on any device, and press Continue;
- they can drag the divider between the agent's screen and the support queue to make either side bigger. The width is remembered on that device, and each change is logged as a `layout` event.

**If someone closed or reloaded by accident,** they open the same link again (the same device or another one) and press **Continue**. They pick up at the first task they hadn't finished; a task that was under way starts again from the beginning, with its points and the ticket queue carried over. `analyze.py session` shows where they came back, and the analysis counts only the finished attempt of a restarted task. To make someone start over from scratch instead, run this in the Supabase SQL editor with their number in place of 3:

```sql
delete from events where sid = (select sid from sessions where pid = 3);
delete from sessions where pid = 3;
```

**Getting the results.** Download every session into `data/`, then check or analyse them as usual:

```
.venv/bin/python fetch_sessions.py          # writes data/p<N>.jsonl (unfinished ones as p<N>_partial.jsonl)
.venv/bin/python analyze.py session 3       # one session
.venv/bin/python analyze.py study           # everyone
```

It never overwrites a file that already exists, and it skips the test number 999 unless you run it with `--pid 999`. Web sessions also log the device and screen size (the `device` event) and any pauses, when the tab was hidden or the phone turned upright.

**Changing the study.** After changing tasks, the plan, timing or the site, rebuild and redeploy:

```
.venv/bin/python export_web.py
cd web && npx vercel deploy --prod --yes --token "$VERCEL_TOKEN"     # after: set -a; . ../.env; set +a
```

Before deploying a change to `web/`, `.venv/bin/python test_web_resume.py` plays a whole session in a hidden browser, with a reload and a switch of device partway, and checks that it picks up correctly. It uses test number 999 and wipes that session first.

`export_web.py` precomputes everything (runs, timing, block order) from the Python code, so the website plays exactly what `replay.py` would. Never edit the generated files in `web/` by hand. Supabase setup lives in `web/supabase.sql` (pasted once into the SQL editor), and the keys live in `.env` (see `.env.example`).

## Files

| Path | What it is |
|---|---|
| `replay.py` | Runs a session |
| `study/study_plan.json` | The 3 task sets |
| `study/overlay.js` | What participants see on the agent's window (start card, forecasts, Stop) |
| `study/tickets.html`, `study/questionnaire.html` | Right-hand window |
| `schedule.py` | Timing: `D` = seconds of warning per task (45), `LMIN` = minimum per step (2) |
| `data/p<number>.jsonl` | One file per participant, everything they did |
| `runs/` | The recorded agent runs the sessions replay |
| `export_web.py` | Builds the website in `web/` from the study (runs, plan, timing) |
| `web/` | The website deployed to Vercel (`index.html`, `study.js`, `log.js` + generated files) |
| `web/supabase.sql` | Database setup, pasted once into Supabase |
| `fetch_sessions.py` | Downloads web sessions from Supabase into `data/` |
