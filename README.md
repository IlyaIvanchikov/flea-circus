# Flea Circus

[Русская версия](README.ru.md)

A live, funny view of your running Claude Code sessions, made for a spare monitor.
Every session is a flea living on a big cartoon dog:

- **working** (green) fleas dig in the dog's back with a shovel, dirt flies,
- **fresh** (blue) fleas just finished a turn and wait for your look: they queue on the dog's
  head with a `✓ 9m` sign (minutes waiting),
- **stuck** (yellow) fleas wait for your answer and jump up and down on the dog's back while the
  dog barks. The sign says what they wait for: `🔐 2m` a permission dialog ("allow this
  command?"), `? 2m` a question (`AskUserQuestion`), `! 2m` herdr says blocked,
- **idle** fleas lounge on the belly, legs and tail with coffee, a newspaper or a fishing rod
  (`z` after 30 min). herdr agents wear a yellow hard hat. Idle tags are small and faded so the
  fleas that need you stand out,
- **doghouse:** a flea idle for over an hour walks into the doghouse beside the dog, so the dog
  holds only the fleas worth watching. The sign counts them (`💤 22`); click the doghouse for the
  list, then a name for its usual panel. A flea that starts working again comes straight out.

Under every name tag a thin bar shows **how full that session's context is**: green, yellow from
60 %, red with the number from 85 %. A red flea will compact soon and start forgetting details:
wrap it up or start a fresh session.

The left panel is the useful part: **waiting for you** (how many, longest wait), **PRs today**,
**money spent** by the fleas on screen, **recent tool errors**, and a **Needs you** list sorted
stuck-first then longest-waiting. Click a row or a flea for details and its PR links.

What happens on events:

| Event | Animation |
|---|---|
| a session starts work | hop into the fur, "let's go!" |
| a turn finishes | backflip, sparkles, ding, the dog says "go have a look" |
| a question is asked | the dog barks WOOF |
| `gh pr create` opens a PR | confetti (fireworks in New Year mode), fanfare, the flea dances holding a bone, tail wags hard |
| a tool error | the flea flips upside down with dizzy stars, bonk |
| a new session | parachutes in; a closed one flies away |
| money spent grows | coins drop into the dog's bowl |

Ambient: the dog scratches with its back leg while fleas work, sneezes now and then (idle fleas
bounce), follows the speaker with its eye, and falls asleep at night colours when nothing has
worked for 10 minutes.

Every 40 seconds (at most) Haiku writes five lines of dialogue from the sessions' real recent activity:
business talk, banter, and grumbling from the idle ones. Lines play as speech bubbles and
collect in the log on the left. Click a flea for its details.

The talk **pauses** when there is nothing new to say (no flea changed state, activity, PRs or
errors since the last batch) and while the dog sleeps (no flea worked for 10 minutes); the line
under the title says why. Each batch is one `claude -p` call that counts against your Claude plan's
usage (about $0.003 at API prices), so a quiet evening costs nothing.

## New Year mode 🎄

From **December 20 to January 10** (your local date) the circus dresses up by itself; force it with
`FLEA_THEME=winter` or turn it off with `FLEA_THEME=none`.

- **Winter scene:** snow falls, drifts pile up on the grass, the dog wears a Santa hat and a striped
  scarf, a garland blinks on the doghouse roof, and every flea gets a tiny Santa hat (herdr agents
  keep their hard hat: they are on shift). The night colours turn into a starry winter night.
- **Countdown:** the left panel counts down to midnight of January 1. At 00:00 a fireworks show
  starts: rockets over the whole stage, every flea dances, the dog shouts "Happy New Year!". In
  January the panel greets the new year instead.
- **PRs get a salute:** while the theme is on, an opened PR launches fireworks instead of confetti.
- **Festive talk:** the dialogue prompt asks Haiku to joke about the holidays (the salad, the year's
  results, spending the last usage limits, a merged PR under the tree) while staying grounded in the
  sessions' real activity. It is the same single call per batch, no extra model calls.
- **Try it without waiting:** open `http://localhost:8737/?newyear=test` (midnight comes 10 seconds
  after the page loads), or press `N` for the fireworks show right now. `?theme=winter` or
  `?theme=none` previews a theme in one tab without restarting the server.

## Claude Wrapped 🎁

Press `W` (or the 🎁 button) for your year with Claude: prompts sent, sessions, active days, longest
daily streak, busiest day, peak hour and favourite weekday, top 5 projects, favourite slash commands
and a month-by-month strip, with captions written by a flea with a calculator.

- It counts `~/.claude/history.jsonl`, the one file Claude Code keeps for good (one line per prompt
  you sent). Transcripts are deleted after about 30 days, so they cannot give year totals.
- **Year:** the current one; until January 10 it still shows the year that just ended.
- **Privacy, it is meant to be screenshotted:** prompt texts are never shown or sent to the page.
  Only counts, the last folder name of each project (your home folder shows as `~`) and slash
  command names. Check those two lists before you share a screenshot if a folder or a custom
  command names your employer or a client.
- The server streams the file line by line (about 0.3 s for 24 000 lines) and caches the result
  for 5 minutes.

## Language 🇬🇧 🇷🇺

The whole page speaks **English or Russian**: the panel, the signs, the dog, the details panel,
the buttons and hints, the countdown, Wrapped and the error messages. The page picks:

1. `?lang=ru` or `?lang=en` in the URL,
2. else `FLEA_LANG` on the server,
3. else your browser's language (Russian if it starts with `ru`, English otherwise).

The Haiku dialogue comes out in `FLEA_LANG` when it is set, otherwise in the language of the page
that polls the server (the last one, if several tabs disagree). Lines already written stay in the
language they were written in.

## Cost on your machine

Measured with 28 fleas: the server uses about 2 % of one core including the `herdrm` calls (it
re-reads only transcripts that changed and asks `herdrm` every 15 s); each dialogue batch adds a
short `claude` process.

The page's cost is the browser repainting the full-screen canvas on every frame, not the drawing
code (about 1.3 ms of JavaScript per frame). So it draws 30 frames a second only while something
eventful moves (an event animation, confetti, coins, a flea walking to a new spot, a bark), 12 for
the calm wagging and 6 while the dog sleeps. Falling snow is ambient and never raises the rate (it
moves at whatever rate the scene already runs); fireworks count as eventful and run at 30 while they
last. The sky and grass sit on a separate canvas painted only when they change, and the dog's furry body is painted once and copied. To see the real cost, open
Chrome's Task Manager (`Shift+Esc`) and find the `localhost:8737` row.

## Act from the screen

Click a flea (or a row in **Needs you**) to open its panel:

- **🎯 Jump to pane** focuses that session's herdr pane (`herdr agent focus`). Double-click a
  flea, or the 🎯 on a Needs-you row, does the same.
- **Reply box** sends text as your next prompt (Ctrl+Enter). For a herdrm assignment it goes
  through `herdrm tell`, which confirms submission; for any other herdr pane through
  `herdr agent prompt`. Tick **interrupt current work** to stop a working agent first;
  otherwise the reply waits for its turn to end.
- **❓ Show its question** reads the open menu (`herdrm menu`) and shows each option as a
  button; clicking one answers it (`herdrm answer`, which checks the highlight before Enter).
  A stuck flea loads its question automatically.

Only sessions running in a herdr pane can be reached; others say so in their panel.

These actions type into agents that can run shell commands, so the server guards them: each
request needs a random token that only the page it served knows, the Host header must be
`localhost`, and no CORS headers are sent, so another website cannot drive your agents.
Restarting the server changes the token: reload the page if an action says "Refused".

## Demo mode (for screenshots and talks)

`FLEA_DEMO=1 python3 server.py` shows **invented fleas** instead of your sessions, so a screenshot or a
screen share reveals nothing about your work:

- **Fleas:** eight made-up sessions (`my-app`, `blog`, `dotfiles`, `api-server`, `landing-page`,
  `cli-tool`, `recipes`, `snake-game`) covering every state: working, waiting for you, stuck on a
  permission, a question and a block, idle, one in the doghouse, one herdr agent in a hard hat.
  Two of them cycle through phases every 45 s, so events (a finished turn, a PR to
  `https://github.com/example/my-app/pull/42`) keep happening. It never reads
  `~/.claude/projects`, never calls `herdr`/`herdrm`, and ignores hook events.
- **Dialogue:** a built-in set of invented lines in English and Russian (festive ones in New Year
  mode). No `claude -p` call is made.
- **Wrapped:** the yearly totals stay real (prompts, sessions, days, streak, busiest day, peak
  hour, months), but project names become `my-app`, `api-server`, … and only Claude Code's
  built-in slash commands are counted (`/resume`, `/model`, `/mcp`, `/clear`, …); plugin, project
  and personal commands are dropped.
- **Actions:** Jump, Reply and menu answers reply "Demo mode" and run nothing.
- The census line says **demo mode: invented fleas**, so nobody mistakes it for real data. It is a
  server setting only: no URL parameter can switch a running server into or out of it.

The invented data lives in `demo.py`.

## Screenshots

Taken in demo mode (in `screenshots/`):

| Winter scene | Midnight fireworks | Claude Wrapped |
|---|---|---|
| ![winter](screenshots/winter-en.png) | ![fireworks](screenshots/fireworks-en.png) | ![wrapped](screenshots/wrapped-en.png) |

## Run

```bash
cd flea-circus
python3 install-hooks.py   # once: lets the dog see permission prompts (see below)
python3 server.py
```

Open http://localhost:8737 on the monitor. Keys: `F` fullscreen, `S` sound on/off (off by
default; browsers allow audio only after a key press), `P` panel, `T` test show (plays every
animation once), `N` New Year fireworks, `W` Claude Wrapped, `Esc` closes a panel.
Needs Python 3.11+ and nothing else installed; it uses only the standard library. The page has no
build step: `index.html` is served as is.

## Hooks: permission prompts and instant updates

A permission dialog ("allow `git push`?") is never written to the transcript, so without hooks a
flea waiting for your approval looks idle for hours. `install-hooks.py` adds `flea-hook.sh` to
`~/.claude/settings.json` for `PermissionRequest`, `Notification` (`permission_prompt`),
`PermissionDenied`, `PostToolUse`, `PostToolUseFailure`, `UserPromptSubmit`, `Stop`,
`StopFailure` and `SessionEnd`. Running sessions pick it up on their own.

- Every hook is `async`: Claude never waits for it, and it exits 0 even when the server is down.
- It sends only the session id, event name, tool name and a short tool input (command, file
  path, URL), never tool output or file contents.
- Each event is signed with the token in `~/.config/flea-circus/hook-token` (created by the
  server on first start, mode 600), so a web page cannot forge events.
- A hook event also makes the server refresh at once instead of within 3 seconds.
- Remove them with `python3 install-hooks.py --remove`. The installer leaves the previous file at
  `~/.claude/settings.json.flea-backup`.

The page's census line says **"no hook events yet"** until the first event arrives: if it stays,
the hooks are not installed, or `jq`/`curl` is missing (`sudo apt install jq curl`).

## Where the data comes from

- **Sessions:** every transcript under `~/.claude/projects/*/*.jsonl` written in the last
  3 hours, plus every agent `herdrm fleet` reports, however old.
- **State:** "stuck" if a `PermissionRequest` hook opened a dialog that no later event closed,
  herdr says blocked, or the last tool call is an unanswered `AskUserQuestion`; "working" if herdr says so or the transcript was written in the last
  25 seconds; "fresh" if the last turn ended (`stop_reason: end_turn`) less than
  `FLEA_FRESH_MINUTES` ago and you have not replied; else "idle".
- **Context:** the prompt size of the session's latest reply (`input_tokens` +
  `cache_creation_input_tokens` + `cache_read_input_tokens` from the transcript, the same sum the
  status line uses), divided by `FLEA_CONTEXT_TOKENS`. Hooks and transcripts do not report the
  window size, hence the setting.
- **PRs:** URLs printed by a `gh pr create` call. **Errors:** tool results marked `is_error`
  among the last 20.
- **Name:** the herdr ticket, else the session's title, else a ticket key in the branch or
  folder, else the folder name.
- **Wrapped:** `~/.claude/history.jsonl` (see Claude Wrapped above).
- **Demo mode:** `demo.py` instead of all of the above, except the Wrapped totals.
- **Dialogue:** `claude -p --model haiku` with no tools, no settings, no MCP and
  `--no-session-persistence`, run in an empty folder, so the call never appears as a flea.

It writes to a session only when you press Reply or answer a menu on the page. It does send each session's last
action and summary to Haiku through your own `claude` login, the same as any Claude call.

## Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `FLEA_PORT` | `8737` | Port of the page |
| `FLEA_ACTIVE_HOURS` | `3` | How recent a session must be to appear |
| `FLEA_BANTER_SECONDS` | `40` | Pause between dialogue batches |
| `FLEA_MODEL` | `haiku` | Model that writes the dialogue |
| `FLEA_NO_BANTER` | unset | `1` turns the dialogue off (no model calls) |
| `FLEA_ONLY` | unset | Regex on the session's folder, e.g. `FLEA_ONLY=/work/` hides personal sessions |
| `FLEA_FRESH_MINUTES` | `15` | How long a finished session counts as "waiting for you" before it turns idle |
| `FLEA_CONTEXT_TOKENS` | `1000000` | Context window used for the bar; set `200000` if you run 200k-context models |
| `FLEA_THEME` | `auto` | `auto` = winter from Dec 20 to Jan 10; `winter` always; `none` never. Anything else stops the server with a message |
| `FLEA_LANG` | unset | `en` or `ru`: the page's default language and the dialogue's language. Unset: the page follows the browser, the dialogue follows the page |
| `FLEA_DEMO` | unset | `1` shows invented fleas and dialogue and anonymizes Wrapped (see Demo mode) |

## When it goes wrong

- **"server unreachable"** on the page: `server.py` is not running, or runs on another port.
- **"talk: …" in red** under the log: the `claude` call failed. The text says why; most
  often `claude` is not logged in (`claude` then `/login`) or hit a usage limit. The fleas keep
  moving without dialogue.
- **A flea stays 🔐 after you answered:** the closing event was lost (the server was down at that
  moment). The next `Stop` or prompt clears it; restarting the server clears all.
- **A session is missing:** it was last active more than `FLEA_ACTIVE_HOURS` ago.
- **herdr agents show as plain idle:** `herdrm` is not on `PATH` for the shell that started
  the server. herdr is optional; if you use it, install its `herdrm` command as herdr's own docs
  describe and check that `command -v herdrm` prints a path in that shell. Without herdr every
  session still shows up, it just cannot be reached with Jump, Reply or menu answers.
- **Wrapped says there is no history:** `~/.claude/history.jsonl` does not exist yet (Claude Code
  writes it after your first prompt) or is not readable by the user running the server.
- **The countdown is missing:** the winter theme is off (outside Dec 20 to Jan 10, or
  `FLEA_THEME=none`). Use `?theme=winter` to see it.
- **The dialogue is English on a Russian page:** `FLEA_LANG=en` is set on the server, which wins
  over the page; unset it or set `FLEA_LANG=ru`.

## License

MIT, see [LICENSE](LICENSE). A Russian version of this README is in [README.ru.md](README.ru.md).
