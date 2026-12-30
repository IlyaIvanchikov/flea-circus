#!/usr/bin/env python3
"""Flea circus: a live, funny view of your running Claude Code sessions.

Every Claude Code session active on this machine is a flea living on a big
cartoon dog. The fleas show what needs you: who just finished and waits for a
look, who asked a question, who opened a PR, who keeps hitting errors. Every so
often Haiku writes a few lines of dialogue from the sessions' real activity.

It reads transcripts under ~/.claude/projects, `herdrm fleet`, and the hook
events flea-hook.sh forwards (permission prompts, turn ends). It types into a
session only when you press Reply or answer a menu on the page.

Run:   python3 server.py            then open http://localhost:8737
Env:   see README.md (FLEA_PORT, FLEA_MODEL, FLEA_ACTIVE_HOURS, FLEA_BANTER_SECONDS,
       FLEA_NO_BANTER, FLEA_ONLY, FLEA_FRESH_MINUTES, FLEA_CONTEXT_TOKENS, FLEA_THEME, FLEA_LANG,
       FLEA_DEMO).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, field
from collections import Counter
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from typing import Callable, Literal, assert_never, get_args

import demo

port = int(os.environ.get("FLEA_PORT", "8737"))
banterModel = os.environ.get("FLEA_MODEL", "haiku")
activeWindowSeconds = float(os.environ.get("FLEA_ACTIVE_HOURS", "3")) * 3600
banterIntervalSeconds = float(os.environ.get("FLEA_BANTER_SECONDS", "40"))
isBanterEnabled = os.environ.get("FLEA_NO_BANTER") != "1"
# Invented fleas, dialogue and Wrapped names, for screenshots: nothing from your real sessions shows.
isDemoMode = os.environ.get("FLEA_DEMO") == "1"
freshResultSeconds = float(os.environ.get("FLEA_FRESH_MINUTES", "15")) * 60
projectFilter = re.compile(os.environ["FLEA_ONLY"]) if os.environ.get("FLEA_ONLY") else None
# Hooks and transcripts report tokens used, not the window size; current Opus and Fable sessions have 1M.
contextWindowTokens = int(os.environ.get("FLEA_CONTEXT_TOKENS", "1000000"))

Language = Literal["en", "ru"]
Theme = Literal["winter", "none"]
ThemeSetting = Literal["auto", "winter", "none"]
languages: tuple[Language, ...] = get_args(Language)
themeSettings: tuple[ThemeSetting, ...] = get_args(ThemeSetting)


def parseLanguage(text: str | None) -> Language | None:
    """Narrow a language from an env var or a query string; None when unset or unknown."""
    normalized = (text or "").strip().lower()[:2]
    return next((language for language in languages if language == normalized), None)


def parseThemeSetting(text: str | None) -> ThemeSetting:
    normalized = (text or "auto").strip().lower()
    if normalized not in themeSettings:
        raise SystemExit(f"FLEA_THEME must be one of {', '.join(themeSettings)}, got {text!r}")
    return next(setting for setting in themeSettings if setting == normalized)


# Set: the page and the dialogue use this language. Unset: the page follows the browser and the
# dialogue follows the language of the page that polls the server.
languageSetting = parseLanguage(os.environ.get("FLEA_LANG"))
themeSetting = parseThemeSetting(os.environ.get("FLEA_THEME"))
winterStart = (12, 20)  # (month, day), inclusive: the winter theme turns on by itself in this window
winterEnd = (1, 10)


def pickTheme(today: date) -> Theme:
    if themeSetting == "winter" or themeSetting == "none":
        return themeSetting
    if themeSetting == "auto":
        monthDay = (today.month, today.day)
        return "winter" if monthDay >= winterStart or monthDay <= winterEnd else "none"
    assert_never(themeSetting)


projectsDir = Path.home() / ".claude" / "projects"
historyFile = Path.home() / ".claude" / "history.jsonl"  # one line per prompt you sent, kept for good
pageFile = Path(__file__).with_name("index.html")
statePollSeconds = 3
herdrRefreshSeconds = 15  # herdrm costs ~0.8 s of processes per call; hooks already report changes instantly
dogSleepsAfterSeconds = 10 * 60  # no flea worked this long: the page shows the dog asleep, and the talk pauses
banterCheckSeconds = 5  # how often a paused talk looks for something new to talk about
workingRecencySeconds = 25  # a transcript written this recently means the session is mid-turn
transcriptTailBytes = 384 * 1024  # transcripts reach megabytes; the tail holds everything we show
firstReadTailBytes = 8 * 1024 * 1024  # once per session, when the normal tail holds no folder name
keptLineCount = 60
keptEventCount = 80
recentToolResultCount = 20  # errors are counted over this many latest tool results
ticketPattern = re.compile(r"\b([A-Z][A-Z0-9]+-\d+)\b", re.IGNORECASE)
pullRequestPattern = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
# flea-hook.sh reads this file to sign its events; it outlives restarts so the hooks keep working.
hookTokenFile = Path.home() / ".config" / "flea-circus" / "hook-token"

StuckReason = Literal["question", "permission", "blocked"]
BanterPause = Literal["noFleas", "dogAsleep", "nothingNew"]  # the page words each one in its language


@dataclass
class Flea:
    id: str
    name: str
    state: str  # working | fresh (finished, waits for your look) | stuck (waits for your answer) | idle
    stuckReason: StuckReason | None  # what a stuck flea waits for; None unless stuck
    activity: str
    summary: str
    project: str
    costUsd: float
    idleMinutes: int
    waitingMinutes: int  # how long a fresh or stuck flea has been waiting for you
    recentErrorCount: int
    pullRequests: list[str]
    isHerdrAgent: bool  # an assignment in `herdrm fleet`
    pane: str | None  # herdr pane running this session, if any: needed to jump or reply
    ticket: str | None  # herdrm assignment ticket, if any
    personality: Personality  # fixed per session; the dialogue speaks in it
    contextPercent: int | None  # share of the context window the latest turn used; None before the first reply


@dataclass
class CircusEvent:
    id: int
    kind: str  # arrived | left | started | finished | stuck | pr | error
    flea: str
    detail: str


@dataclass
class DialogueLine:
    id: int
    speaker: str
    to: str | None
    kind: str  # business | banter | idle
    text: str


@dataclass
class Circus:
    fleas: list[Flea] = field(default_factory=list)
    events: list[CircusEvent] = field(default_factory=list)
    lines: list[DialogueLine] = field(default_factory=list)
    nextEventId: int = 1
    nextLineId: int = 1
    pullRequestsToday: set[str] = field(default_factory=set)
    banterError: str = ""
    banterPause: BanterPause | None = None  # why the talk is paused right now, shown on the page; None while it talks
    pageLanguage: Language = "en"  # language of the page that polled last; the talk uses it unless FLEA_LANG is set
    lastWorkSeenAt: float = field(default_factory=time.time)
    lock: threading.Lock = field(default_factory=threading.Lock)


circus = Circus()
herdrSessionIds: dict[str, str] = {}


def readTranscriptTail(path: Path, tailBytes: int = transcriptTailBytes) -> list[dict]:
    size = path.stat().st_size
    with path.open("rb") as handle:
        handle.seek(max(0, size - tailBytes))
        chunk = handle.read().decode("utf-8", errors="replace")
    rawLines = chunk.splitlines()
    if size > tailBytes:
        rawLines = rawLines[1:]  # first line is cut in half by the seek
    entries = []
    for rawLine in rawLines:
        try:
            entries.append(json.loads(rawLine))
        except json.JSONDecodeError:
            continue
    return entries


def parseTimestamp(text: str | None) -> float | None:
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def describeToolUse(block: dict) -> str:
    toolInput = block.get("input") or {}
    detail = (
        toolInput.get("description")
        or toolInput.get("command")
        or toolInput.get("file_path")
        or toolInput.get("pattern")
        or toolInput.get("prompt")
        or toolInput.get("url")
        or ""
    )
    return f"{block.get('name', 'tool')}: {str(detail).strip()}"[:160]


def flattenToolResult(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(part.get("text", "") for part in content if isinstance(part, dict))
    return ""


# The prompt a turn sent, i.e. the context it filled: the same sum the status line's used_percentage uses.
contextUsageKeys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


transcriptSummaries: dict[Path, tuple[tuple[int, int], dict]] = {}  # path -> ((mtime ns, size), summary)


def summarizeTranscriptFile(transcriptPath: Path, fileStat: os.stat_result) -> dict:
    """Summarize a transcript, reusing the last summary while the file is unchanged.

    Most sessions sit idle for hours; re-parsing their 384 KB tails every 3 s was most of the poll's CPU.
    """
    fileVersion = (fileStat.st_mtime_ns, fileStat.st_size)
    cached = transcriptSummaries.get(transcriptPath)
    if cached and cached[0] == fileVersion:
        return cached[1]
    sessionSummary = summarizeTranscript(readTranscriptTail(transcriptPath))
    if not sessionSummary["cwd"] and transcriptPath.stem not in sessionIdentities:
        sessionSummary = summarizeTranscript(readTranscriptTail(transcriptPath, firstReadTailBytes))
    transcriptSummaries[transcriptPath] = (fileVersion, sessionSummary)
    return sessionSummary


def summarizeTranscript(entries: list[dict]) -> dict:
    """Read what a session is doing and whether it waits for the human."""
    sessionTitle = ""
    lastActivity = ""
    awaySummary = ""
    costUsd = 0.0
    cwd = ""
    gitBranch = ""
    lastTurnEndedAt: float | None = None  # set when the latest message is a finished assistant turn
    hasPendingQuestion = False
    pullRequestCommandIds: set[str] = set()
    pullRequests: list[str] = []
    toolResultErrors: list[bool] = []
    contextTokens: int | None = None
    for entry in entries:
        entryType = entry.get("type")
        if entryType == "custom-title" and entry.get("customTitle"):
            sessionTitle = entry["customTitle"]
        elif entryType == "agent-name" and entry.get("agentName") and not sessionTitle:
            sessionTitle = entry["agentName"]
        elif entryType == "cost-state":
            try:
                costUsd = float(entry.get("totalCostUSD") or 0)
            except (TypeError, ValueError):
                pass
        elif entryType == "system" and entry.get("subtype") == "away_summary":
            awaySummary = str(entry.get("content", ""))[:300]
        if entry.get("cwd"):
            cwd = entry["cwd"]
            gitBranch = entry.get("gitBranch") or gitBranch
        message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
        blocks = [block for block in (message.get("content") or []) if isinstance(block, dict)]
        if entryType == "user" and not entry.get("isMeta"):
            lastTurnEndedAt = None
            for block in blocks:
                if block.get("type") != "tool_result":
                    continue
                hasPendingQuestion = False
                toolResultErrors.append(bool(block.get("is_error")))
                if block.get("tool_use_id") in pullRequestCommandIds:
                    pullRequests += pullRequestPattern.findall(flattenToolResult(block))
        if entryType != "assistant":
            continue
        usage = message.get("usage") if isinstance(message.get("usage"), dict) else None
        if usage and message.get("model") != "<synthetic>":  # synthetic messages carry zero usage
            contextTokens = sum(int(usage.get(key) or 0) for key in contextUsageKeys)
        for block in blocks:
            if block.get("type") == "tool_use":
                lastActivity = describeToolUse(block)
                hasPendingQuestion = block.get("name") == "AskUserQuestion"
                command = str((block.get("input") or {}).get("command", ""))
                if "gh pr create" in command:
                    pullRequestCommandIds.add(block.get("id"))
            elif block.get("type") == "text" and block.get("text", "").strip():
                lastActivity = "said: " + " ".join(block["text"].split())[:200]
        if message.get("stop_reason") == "end_turn":
            lastTurnEndedAt = parseTimestamp(entry.get("timestamp"))
    return {
        "title": sessionTitle,
        "activity": lastActivity,
        "summary": awaySummary,
        "costUsd": costUsd,
        "cwd": cwd,
        "gitBranch": gitBranch,
        "lastTurnEndedAt": lastTurnEndedAt,
        "hasPendingQuestion": hasPendingQuestion,
        "pullRequests": list(dict.fromkeys(pullRequests)),
        "recentErrorCount": sum(toolResultErrors[-recentToolResultCount:]),
        "contextTokens": contextTokens,
    }


def readHerdrAgents() -> dict[str, dict]:
    """Map session id -> {ticket, agentState} for agents herdr manages; empty without herdr."""
    if not shutil.which("herdrm"):
        return {}
    try:
        fleetOutput = subprocess.run(
            ["herdrm", "fleet", "--json"], capture_output=True, text=True, timeout=15
        ).stdout
        assignments = json.loads(fleetOutput).get("assignments", [])
    except (subprocess.SubprocessError, json.JSONDecodeError):
        return {}
    agentsBySession = {}
    for assignment in assignments:
        sessionId = herdrSessionIds.get(assignment["id"])
        if sessionId is None:
            try:
                inspectOutput = subprocess.run(
                    ["herdrm", "inspect", assignment["id"], "--json"],
                    capture_output=True, text=True, timeout=15,
                ).stdout
                sessionId = json.loads(inspectOutput).get("record", {}).get("session")
            except (subprocess.SubprocessError, json.JSONDecodeError):
                sessionId = None
            if sessionId:
                herdrSessionIds[assignment["id"]] = sessionId
        if sessionId:
            agentsBySession[sessionId] = {"ticket": assignment["id"], "agentState": assignment.get("agent", "")}
    return agentsBySession


sessionIdentities: dict[str, dict] = {}
identityKeys = ("title", "cwd", "gitBranch", "costUsd", "summary")


def rememberSessionIdentity(sessionId: str, sessionSummary: dict) -> None:
    """Fill in name, folder and cost from earlier reads when the tail lacks them.

    A few big entries (pasted images, long tool output) can fill the whole tail, which would
    otherwise make a live session vanish and reappear as a new flea.
    """
    knownIdentity = sessionIdentities.setdefault(sessionId, {})
    for key in identityKeys:
        if sessionSummary[key]:
            knownIdentity[key] = sessionSummary[key]
        elif key in knownIdentity:
            sessionSummary[key] = knownIdentity[key]


@dataclass(frozen=True)
class Personality:
    en: str
    ru: str


# The dialogue prompt quotes the English text; the details panel shows the page's language.
fleaPersonalities = [
    Personality("grumpy senior who has seen every bug twice", "ворчливый сеньор, видевший каждый баг дважды"),
    Personality("over-eager junior who celebrates everything", "восторженный джун, празднующий всё подряд"),
    Personality("calm philosopher who turns bugs into life lessons", "спокойный философ, для которого баг — урок жизни"),
    Personality("drama queen who treats every error as a tragedy", "драма-квин: каждая ошибка — трагедия"),
    Personality("dry British understatement", "сухая британская сдержанность"),
    Personality("sports commentator narrating its own work", "спортивный комментатор собственной работы"),
    Personality("pirate who calls bugs 'scallywags'", "пират, который зовёт баги «салагами»"),
    Personality("anxious perfectionist double-checking everything", "тревожный перфекционист, всё перепроверяет"),
    Personality("laid-back surfer, nothing is a problem", "расслабленный сёрфер, проблем не бывает"),
    Personality("noir detective investigating root causes", "нуар-детектив, ищущий первопричину"),
    Personality("proud chef who 'cooks' code", "гордый шеф, который «готовит» код"),
    Personality("conspiracy theorist who blames the cache", "конспиролог, во всём винящий кэш"),
]


def pickPersonality(sessionId: str) -> Personality:
    return fleaPersonalities[int(sessionId[:8], 16) % len(fleaPersonalities)]


def readHerdrPanes() -> dict[str, dict]:
    """Map session id -> {pane, status} for every Claude session herdr runs; empty without herdr.

    Wider than `herdrm fleet`: it covers every Claude pane, not only manager assignments.
    """
    if not shutil.which("herdr"):
        return {}
    try:
        listOutput = subprocess.run(["herdr", "agent", "list"], capture_output=True, text=True, timeout=15).stdout
        agents = json.loads(listOutput).get("result", {}).get("agents", [])
    except (subprocess.SubprocessError, json.JSONDecodeError):
        return {}
    panesBySession = {}
    for agent in agents:
        session = agent.get("agent_session") or {}
        if agent.get("agent") == "claude" and session.get("value"):
            panesBySession[session["value"]] = {"pane": agent.get("pane_id"), "status": agent.get("agent_status", "")}
    return panesBySession


def pickFleaName(sessionSummary: dict, herdrAgent: dict | None, transcriptPath: Path) -> str:
    if herdrAgent:
        return herdrAgent["ticket"]
    if sessionSummary["title"]:
        return sessionSummary["title"][:24]
    for text in (sessionSummary["gitBranch"], sessionSummary["cwd"]):
        ticketMatch = ticketPattern.search(text or "")
        if ticketMatch:
            return ticketMatch.group(1).upper()
    return Path(sessionSummary["cwd"] or transcriptPath.parent.name).name[:24]


# ---------- hook events: permission prompts the transcript never shows ----------
@dataclass
class PermissionWait:
    request: str  # e.g. "Bash: git push", as describeToolUse writes it
    since: float


permissionWaits: dict[str, PermissionWait] = {}  # full session id -> the open permission dialog
permissionWaitsLock = threading.Lock()
hookEventCounter = {"received": 0}  # shown on the page, so you can tell the hooks are installed and firing
pollRequested = threading.Event()  # set by a hook event so the state refreshes now, not in 3 s
# Events that mean no permission dialog is open any more: the turn ended, the user typed, the session closed.
dialogClosingEvents = frozenset({"Stop", "StopFailure", "UserPromptSubmit", "SessionEnd", "PermissionDenied"})
toolFinishedEvents = frozenset({"PostToolUse", "PostToolUseFailure"})  # the approved tool ran


def readOrCreateHookToken() -> str:
    hookTokenFile.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        return hookTokenFile.read_text().strip()
    except FileNotFoundError:
        token = secrets.token_urlsafe(24)
        fileDescriptor = os.open(hookTokenFile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fileDescriptor, "w") as tokenFile:
            tokenFile.write(token)
        return token


def recordHookEvent(hookInput: dict) -> None:
    """Open or close a session's permission wait from one forwarded hook event, and wake the poll."""
    sessionId = str(hookInput.get("session_id") or "")
    eventName = str(hookInput.get("hook_event_name") or "")
    if not sessionId:
        return
    request = describeToolUse({"name": hookInput.get("tool_name") or "tool", "input": hookInput.get("tool_input") or {}})
    with permissionWaitsLock:
        openWait = permissionWaits.get(sessionId)
        if eventName == "PermissionRequest":
            permissionWaits[sessionId] = PermissionWait(request, time.time())
        elif eventName == "Notification" and hookInput.get("notification_type") == "permission_prompt":
            # fires ~6 s into a dialog: a backup for a PermissionRequest that a parallel tool's event cleared
            if openWait is None:
                permissionWaits[sessionId] = PermissionWait(str(hookInput.get("message") or "permission")[:160], time.time())
        elif eventName in dialogClosingEvents:
            permissionWaits.pop(sessionId, None)
        elif eventName in toolFinishedEvents:
            if openWait and openWait.request.split(":")[0] == str(hookInput.get("tool_name")):
                permissionWaits.pop(sessionId, None)
        else:
            return
    pollRequested.set()


def pickFleaState(
    sessionSummary: dict, herdrState: str, secondsSinceWrite: float, now: float, permissionWait: PermissionWait | None
) -> tuple[str, StuckReason | None]:
    if permissionWait:
        return "stuck", "permission"
    if sessionSummary["hasPendingQuestion"] and secondsSinceWrite >= workingRecencySeconds:
        return "stuck", "question"
    if herdrState == "blocked":
        return "stuck", "blocked"
    return pickUnstuckState(sessionSummary, herdrState, secondsSinceWrite, now), None


def pickUnstuckState(sessionSummary: dict, herdrState: str, secondsSinceWrite: float, now: float) -> str:
    if herdrState == "working" or secondsSinceWrite < workingRecencySeconds:
        return "working"
    turnEndedAt = sessionSummary["lastTurnEndedAt"]
    if turnEndedAt and now - turnEndedAt < freshResultSeconds:
        return "fresh"
    return "idle"


herdrAgentsCache: dict = {"agents": {}, "readAt": 0.0}


def readHerdrAgentsAtMostEvery(seconds: float) -> dict[str, dict]:
    if time.time() - herdrAgentsCache["readAt"] >= seconds:
        herdrAgentsCache["agents"] = readHerdrAgents()
        herdrAgentsCache["readAt"] = time.time()
    return herdrAgentsCache["agents"]


def collectFleas() -> list[Flea]:
    herdrAgents = readHerdrAgentsAtMostEvery(herdrRefreshSeconds)
    herdrPanes = readHerdrPanes()
    now = time.time()
    fleas = []
    for transcriptPath in projectsDir.glob("*/*.jsonl"):
        sessionId = transcriptPath.stem
        herdrAgent = herdrAgents.get(sessionId)
        herdrPane = herdrPanes.get(sessionId)
        try:
            fileStat = transcriptPath.stat()
        except OSError:
            continue
        secondsSinceWrite = now - fileStat.st_mtime
        if herdrAgent is None and secondsSinceWrite > activeWindowSeconds:
            continue
        sessionSummary = summarizeTranscriptFile(transcriptPath, fileStat)
        rememberSessionIdentity(sessionId, sessionSummary)
        if not sessionSummary["cwd"]:
            continue  # a stub with no conversation yet
        if projectFilter and not projectFilter.search(sessionSummary["cwd"]):
            continue
        herdrState = (herdrAgent or {}).get("agentState") or (herdrPane or {}).get("status", "")
        with permissionWaitsLock:
            permissionWait = permissionWaits.get(sessionId)
        state, stuckReason = pickFleaState(sessionSummary, herdrState, secondsSinceWrite, now, permissionWait)
        waitingSince = (
            permissionWait.since if permissionWait else sessionSummary["lastTurnEndedAt"] or (now - secondsSinceWrite)
        )
        contextTokens = sessionSummary["contextTokens"]
        fleas.append(
            Flea(
                id=sessionId[:8],
                name=pickFleaName(sessionSummary, herdrAgent, transcriptPath),
                state=state,
                stuckReason=stuckReason,
                activity=f"wants permission: {permissionWait.request}" if permissionWait else sessionSummary["activity"],
                summary=sessionSummary["summary"],
                project=Path(sessionSummary["cwd"]).name,
                costUsd=round(sessionSummary["costUsd"], 2),
                idleMinutes=int(secondsSinceWrite // 60),
                waitingMinutes=int((now - waitingSince) // 60) if state in ("fresh", "stuck") else 0,
                recentErrorCount=sessionSummary["recentErrorCount"],
                pullRequests=sessionSummary["pullRequests"],
                isHerdrAgent=herdrAgent is not None,
                pane=(herdrPane or {}).get("pane"),
                ticket=herdrAgent["ticket"] if herdrAgent else None,
                personality=pickPersonality(sessionId),
                contextPercent=None if contextTokens is None else round(100 * contextTokens / contextWindowTokens),
            )
        )
    fleas.sort(key=lambda flea: flea.name)
    return fleas


def detectEvents(previousFleas: dict[str, Flea], currentFleas: dict[str, Flea]) -> list[tuple[str, str, str]]:
    """Compare two snapshots and name what happened: (kind, flea id, detail)."""
    events = []
    for fleaId, flea in currentFleas.items():
        before = previousFleas.get(fleaId)
        if before is None:
            events.append(("arrived", fleaId, flea.project))
            continue
        if before.state != "working" and flea.state == "working":
            events.append(("started", fleaId, flea.activity))
        if before.state == "working" and flea.state == "fresh":
            events.append(("finished", fleaId, flea.activity))
        if before.state != "stuck" and flea.state == "stuck":
            events.append(("stuck", fleaId, flea.activity))
        for pullRequest in flea.pullRequests:
            if pullRequest not in before.pullRequests:
                events.append(("pr", fleaId, pullRequest))
        if flea.recentErrorCount > before.recentErrorCount:
            events.append(("error", fleaId, flea.activity))
    for fleaId in previousFleas.keys() - currentFleas.keys():
        events.append(("left", fleaId, previousFleas[fleaId].name))
    return events


def pollStateForever() -> None:
    previousFleas: dict[str, Flea] | None = None
    while True:
        try:
            fleas = dataSource.collectFleas()
            currentFleas = {flea.id: flea for flea in fleas}
            newEvents = detectEvents(previousFleas, currentFleas) if previousFleas is not None else []
            with circus.lock:
                circus.fleas = fleas
                if any(flea.state == "working" for flea in fleas):
                    circus.lastWorkSeenAt = time.time()
                for flea in fleas:
                    circus.pullRequestsToday.update(flea.pullRequests)
                for kind, fleaId, detail in newEvents:
                    circus.events.append(CircusEvent(circus.nextEventId, kind, fleaId, detail[:200]))
                    circus.nextEventId += 1
                circus.events = circus.events[-keptEventCount:]
            previousFleas = currentFleas
        except Exception as error:  # keep the page alive; the reason goes to the server log
            print(f"state poll failed: {error}")
        pollRequested.wait(statePollSeconds)
        pollRequested.clear()


languageNames: dict[Language, str] = {"en": "plain English", "ru": "natural, colloquial Russian (keep flea names and repo names as they are)"}


def buildBanterPrompt(
    fleas: list[Flea], recentEvents: list[CircusEvent], recentLines: list[DialogueLine], language: Language, theme: Theme
) -> str:
    fleaFacts = [
        {
            "id": flea.id,
            "name": flea.name,
            "personality": flea.personality.en,
            "state": flea.state,
            "waiting_for_human_minutes": flea.waitingMinutes,
            "idle_minutes": flea.idleMinutes if flea.state == "idle" else 0,
            "doing_now": flea.activity,
            "summary": flea.summary,
            "repo": flea.project,
            "spent_usd": flea.costUsd,
            "recent_errors": flea.recentErrorCount,
            "context_used_percent": flea.contextPercent,
            "prs": flea.pullRequests,
        }
        for flea in fleas
    ]
    eventFacts = [f"{event.kind}: {event.flea} {event.detail}" for event in recentEvents[-8:]]
    recentDialogue = [f"{line.speaker}: {line.text}" for line in recentLines[-8:]]
    return (
        "You write dialogue for a cartoon. Each flea living on a big dog is an AI coding agent "
        "(a Claude Code session) named after its ticket or project. States: working = busy; "
        "fresh = just finished, waiting for the human to look; stuck = waits for the human to answer a question or allow a tool; "
        "idle = nothing to do. REAL facts:\n"
        f"{json.dumps(fleaFacts, ensure_ascii=False, indent=1)}\n\n"
        f"What just happened (react to these FIRST, celebrate PRs, tease errors kindly):\n"
        f"{json.dumps(eventFacts, ensure_ascii=False)}\n\n"
        f"Recent dialogue (do not repeat it, continue it):\n{json.dumps(recentDialogue, ensure_ascii=False)}\n\n"
        "Write the next 5 lines. Mix: business talk grounded in the real facts (what they found, "
        "what they run, what they wait for), banter between fleas, and grumbling from fresh/stuck/idle "
        "fleas about waiting for the human (say how many minutes). Refer to fleas by name. Funny, warm, "
        "dog and flea puns welcome, no insults. Each flea speaks in its own personality. "
        f"Each line at most 110 characters, in {languageNames[language]}.\n"
        + (festivePromptParagraph if theme == "winter" else "")
        + 'Output ONLY a JSON array: [{"speaker":"<flea id>","to":"<flea id or null>",'
        '"kind":"business|banter|idle","text":"..."}]'
    )


# Added while the winter theme is on. The real facts still come first, so the jokes stay about real work.
festivePromptParagraph = (
    "It is the New Year holiday season. About two of the five lines may joke about New Year, still tied to "
    "the real facts above: the holiday salad (Olivier), summing up the year's results, spending the last usage "
    "limits before the year ends, gifts (a merged PR as a present, a green build under the tree), snow in the "
    "dog's fur, resolutions like 'next year I will write tests first'. Never invent work that is not in the facts.\n"
)


def writeBanter(prompt: str) -> list[dict]:
    with tempfile.TemporaryDirectory() as emptyDir:  # an empty cwd, so no CLAUDE.md is loaded
        completed = subprocess.run(
            [
                "claude", "-p",
                "--model", banterModel,
                "--no-session-persistence",  # otherwise each call would appear as a new flea
                "--setting-sources", "",
                "--strict-mcp-config",
                "--tools", "",
                "--system-prompt", "You write short cartoon dialogue and output JSON only.",
            ],
            input=prompt, capture_output=True, text=True, timeout=90, cwd=emptyDir,
        )
    output = completed.stdout
    start, end = output.find("["), output.rfind("]")
    if start < 0 or end < start:
        raise ValueError(f"no JSON array in reply: {output[:200]!r} {completed.stderr[:200]!r}")
    return json.loads(output[start : end + 1])


def fingerprintFleas(fleas: list[Flea]) -> tuple:
    """What the talk is about. Waiting minutes are left out: a clock ticking is not news."""
    return tuple((flea.id, flea.state, flea.activity, len(flea.pullRequests), flea.recentErrorCount) for flea in fleas)


def explainBanterPause(fleas: list[Flea], lastTalkedAbout: tuple | None, lastWorkSeenAt: float) -> BanterPause | None:
    """Why the next dialogue call should be skipped, or None to make it. Each call spends plan usage."""
    if not fleas:
        return "noFleas"
    if time.time() - lastWorkSeenAt > dogSleepsAfterSeconds:
        return "dogAsleep"
    if fingerprintFleas(fleas) == lastTalkedAbout:
        return "nothingNew"
    return None


def writeBanterForever() -> None:
    lastTalkedAbout: tuple | None = None
    lastTalkAt = 0.0
    while isBanterEnabled:
        time.sleep(banterCheckSeconds)
        if time.time() - lastTalkAt < banterIntervalSeconds:
            continue
        with circus.lock:
            fleas = list(circus.fleas)
            recentEvents = list(circus.events)
            recentLines = list(circus.lines)
            pauseReason = dataSource.explainBanterPause(fleas, lastTalkedAbout, circus.lastWorkSeenAt)
            circus.banterPause = pauseReason
            banterLanguage = languageSetting or circus.pageLanguage
        if pauseReason is None:
            lastTalkedAbout = fingerprintFleas(fleas)
            lastTalkAt = time.time()
            fleaIds = {flea.id for flea in fleas}
            try:
                for rawLine in dataSource.writeLines(fleas, recentEvents, recentLines, banterLanguage, pickTheme(date.today())):
                    if rawLine.get("speaker") not in fleaIds or not rawLine.get("text"):
                        continue
                    with circus.lock:
                        circus.lines.append(
                            DialogueLine(
                                id=circus.nextLineId,
                                speaker=rawLine["speaker"],
                                to=rawLine.get("to") if rawLine.get("to") in fleaIds else None,
                                kind=rawLine.get("kind", "banter"),
                                text=str(rawLine["text"])[:140],
                            )
                        )
                        circus.nextLineId += 1
                        circus.lines = circus.lines[-keptLineCount:]
                        circus.banterError = ""
            except Exception as error:
                with circus.lock:
                    circus.banterError = str(error)[:300]
                print(f"banter failed: {error}")


# ---------- Claude Wrapped: the year in review, from the prompt history ----------
# Transcripts are deleted after about 30 days, so year totals come from ~/.claude/history.jsonl, which
# keeps one line per prompt for good. It grows by thousands of lines a month, so it is streamed line by
# line, and the result is cached: the overlay is opened rarely and the numbers move slowly.
wrappedRefreshSeconds = 5 * 60
wrappedTopCount = 5
previousYearUntilDay = 10  # in early January the review still shows the year that just ended
slashCommandPattern = re.compile(r"^/[A-Za-z][\w:.-]*$")  # "/review", "/plugin:skill"; not a pasted "/home/..." path


def pickWrappedYear(today: date) -> int:
    return today.year - 1 if today.month == 1 and today.day < previousYearUntilDay else today.year


def nameProjectFolder(folder: str) -> str:
    """The folder's last segment, or "~" for the home folder: a screenshot should not show your user name."""
    return "~" if Path(folder) == Path.home() else (Path(folder).name or folder)


def findLongestStreak(activeDays: list[date]) -> dict:
    """The longest run of consecutive active days in a sorted list: its length and first and last day."""
    best = {"days": 0, "from": None, "to": None}
    runStart = previousDay = None
    for day in activeDays:
        if previousDay is None or day - previousDay != timedelta(days=1):
            runStart = day
        previousDay = day
        runLength = (day - runStart).days + 1
        if runLength > best["days"]:
            best = {"days": runLength, "from": runStart.isoformat(), "to": day.isoformat()}
    return best


def summarizeYear(year: int, path: Path, isCommandListed: Callable[[str], bool]) -> dict:
    """Count one calendar year (local time) of prompts in history.jsonl. Prompt texts never leave this function.

    isCommandListed decides which slash commands may be ranked; the rest are not counted at all.
    """
    promptsByDay: Counter[date] = Counter()
    promptsByHour = [0] * 24
    promptsByWeekday = [0] * 7  # Monday first
    promptsByMonth = [0] * 12
    promptsByProject: Counter[str] = Counter()
    usesByCommand: Counter[str] = Counter()
    sessionIds: set[str] = set()
    with path.open(encoding="utf-8", errors="replace") as historyLines:
        for rawLine in historyLines:
            try:
                entry = json.loads(rawLine)
                sentAt = datetime.fromtimestamp(int(entry["timestamp"]) / 1000)
            except (ValueError, TypeError, KeyError, OverflowError, OSError):
                continue  # a half-written last line, or an entry from an older format
            if sentAt.year != year:
                continue
            promptsByDay[sentAt.date()] += 1
            promptsByHour[sentAt.hour] += 1
            promptsByWeekday[sentAt.weekday()] += 1
            promptsByMonth[sentAt.month - 1] += 1
            if entry.get("project"):
                promptsByProject[nameProjectFolder(str(entry["project"]))] += 1
            if entry.get("sessionId"):
                sessionIds.add(str(entry["sessionId"]))
            firstWord = str(entry.get("display") or "").split(maxsplit=1)[:1]
            if firstWord and slashCommandPattern.match(firstWord[0]) and isCommandListed(firstWord[0]):
                usesByCommand[firstWord[0]] += 1
    promptCount = sum(promptsByDay.values())
    busiestDay = min(promptsByDay.items(), key=lambda dayCount: (-dayCount[1], dayCount[0]), default=None)
    busiestHour = max(range(24), key=lambda hour: promptsByHour[hour])
    busiestWeekday = max(range(7), key=lambda weekday: promptsByWeekday[weekday])
    return {
        "year": year,
        "prompts": promptCount,
        "sessions": len(sessionIds),
        "activeDays": len(promptsByDay),
        "longestStreak": findLongestStreak(sorted(promptsByDay)),
        "busiestDay": {"date": busiestDay[0].isoformat(), "prompts": busiestDay[1]} if busiestDay else None,
        "busiestHour": {"hour": busiestHour, "prompts": promptsByHour[busiestHour]} if promptCount else None,
        "busiestWeekday": {"weekday": busiestWeekday, "prompts": promptsByWeekday[busiestWeekday]} if promptCount else None,
        "topProjects": [{"name": name, "prompts": count} for name, count in promptsByProject.most_common(wrappedTopCount)],
        "topCommands": [{"command": name, "uses": count} for name, count in usesByCommand.most_common(wrappedTopCount)],
        "months": promptsByMonth,
    }


wrappedCache: dict = {"year": None, "computedAt": 0.0, "review": None}
wrappedLock = threading.Lock()  # two tabs opening the overlay at once must not stream the file twice


def readWrapped() -> dict:
    year = pickWrappedYear(date.today())
    with wrappedLock:
        isFresh = wrappedCache["year"] == year and time.time() - wrappedCache["computedAt"] < wrappedRefreshSeconds
        if isFresh:
            return wrappedCache["review"]
        if not historyFile.exists():
            return {"year": year, "error": "noHistory"}
        review = dataSource.renameProjects(summarizeYear(year, historyFile, dataSource.isCommandListed))
        wrappedCache.update(year=year, computedAt=time.time(), review=review)
        return review


# ---------- acting on a session: jump to its pane, reply, answer its question ----------
# These type into agents that can run shell commands, so every call needs the page's token
# (only the page this server served knows it) and a localhost Host header (blocks DNS rebinding).
# No CORS headers are sent, so another website cannot even send the token-bearing request.
actionToken = secrets.token_urlsafe(24)
hookToken = readOrCreateHookToken()
allowedHosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
maxReplyCharacters = 4000
menuOptionPattern = re.compile(r"^\s*(?:❯\s*)?(\d+)\.\s+(.+?)\s*$")


# What an action reports back. The page words each key in its own language; `toolSaid` carries a
# herdr/herdrm message verbatim, since only the tool knows what went wrong.
NoticeKey = Literal[
    "fleaGone", "notInHerdr", "toolTimeout", "toolMissing", "toolExit", "toolSaid",
    "replyEmpty", "replyTooLong", "noMenu", "badRequest", "focused", "sent", "demoMode",
]


@dataclass(frozen=True)
class Notice:
    key: NoticeKey
    params: dict[str, str | int] = field(default_factory=dict)


class ActionRefused(Exception):
    """The action cannot run; the page shows the notice to the user."""

    def __init__(self, notice: Notice) -> None:
        super().__init__(notice.key)
        self.notice = notice


def findReachableFlea(fleaId: str) -> Flea:
    with circus.lock:
        flea = next((candidate for candidate in circus.fleas if candidate.id == fleaId), None)
    if flea is None:
        raise ActionRefused(Notice("fleaGone"))
    if not flea.pane:
        raise ActionRefused(Notice("notInHerdr", {"name": flea.name}))
    return flea


def runTool(command: list[str], timeoutSeconds: int = 60) -> str:
    """Run herdr/herdrm and return its message; a non-zero exit becomes ActionRefused."""
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=timeoutSeconds)
    except subprocess.TimeoutExpired:
        raise ActionRefused(Notice("toolTimeout", {"tool": command[0], "seconds": timeoutSeconds}))
    except FileNotFoundError:
        raise ActionRefused(Notice("toolMissing", {"tool": command[0]}))
    message = (completed.stdout + completed.stderr).strip()
    if completed.returncode != 0:
        raise ActionRefused(
            Notice("toolSaid", {"message": message[:600]}) if message
            else Notice("toolExit", {"tool": command[0], "code": completed.returncode})
        )
    return message


def jumpToFlea(fleaId: str) -> Notice:
    flea = findReachableFlea(fleaId)
    runTool(["herdr", "agent", "focus", flea.pane], timeoutSeconds=15)
    return Notice("focused", {"name": flea.name, "pane": flea.pane})


def replyToFlea(fleaId: str, text: str, shouldInterrupt: bool) -> Notice:
    flea = findReachableFlea(fleaId)
    text = text.strip()
    if not text:
        raise ActionRefused(Notice("replyEmpty"))
    if len(text) > maxReplyCharacters:
        raise ActionRefused(Notice("replyTooLong", {"limit": maxReplyCharacters}))
    if flea.ticket:
        # herdrm's own delivery: confirms the prompt was submitted and recovers a swallowed Enter.
        command = ["herdrm", "tell", flea.ticket, text] + ([] if shouldInterrupt else ["--queue"])
        runTool(command, timeoutSeconds=90)
    else:
        runTool(["herdr", "agent", "prompt", flea.pane, text], timeoutSeconds=30)
    return Notice("sent", {"name": flea.name})


def readFleaMenu(fleaId: str) -> list[dict]:
    flea = findReachableFlea(fleaId)
    menuText = runTool(["herdrm", "menu", flea.pane], timeoutSeconds=20)
    options = []
    for menuLine in menuText.splitlines():
        optionMatch = menuOptionPattern.match(menuLine)
        if optionMatch:
            options.append({"number": int(optionMatch.group(1)), "label": optionMatch.group(2)})
    if not options:
        raise ActionRefused(Notice("toolSaid", {"message": menuText[:600]}) if menuText else Notice("noMenu"))
    return options


def answerFleaMenu(fleaId: str, optionNumber: int) -> Notice:
    flea = findReachableFlea(fleaId)
    # herdrm re-reads the menu, walks from the real cursor and echoes the option it committed.
    return Notice("toolSaid", {"message": runTool(["herdrm", "answer", flea.pane, str(optionNumber)], timeoutSeconds=60)})


# ---------- where the scene comes from: your real sessions, or invented ones (FLEA_DEMO=1) ----------
demoStartedAt = time.time()


def collectDemoFleas() -> list[Flea]:
    """The invented fleas of demo.py, their minutes ticking from the server's start; cycling ones change phase."""
    secondsRunning = time.time() - demoStartedAt
    minutesRunning = int(secondsRunning // 60)
    fleas = []
    for index, spec in enumerate(demo.demoFleas):
        phases = spec["phases"]
        phaseClock = secondsRunning / demo.demoPhaseSeconds + index  # offset per flea, so they do not all change at once
        phase = phases[int(phaseClock) % len(phases)]
        isCycling = len(phases) > 1
        minutesInPhase = int((phaseClock % 1) * demo.demoPhaseSeconds // 60)
        state = phase["state"]
        fleas.append(
            Flea(
                id=spec["id"],
                name=spec["name"],
                state=state,
                stuckReason=phase.get("stuckReason"),
                activity=phase["activity"],
                summary=spec["summary"],
                project=spec["project"],
                costUsd=round(spec["costUsd"] + (secondsRunning / 3600 * 0.3 if isCycling else 0), 2),
                idleMinutes=spec.get("idleMinutes", 0) + minutesRunning if state == "idle" and not isCycling else minutesInPhase,
                waitingMinutes=(minutesInPhase if isCycling else spec.get("waitingMinutes", 0) + minutesRunning)
                if state in ("fresh", "stuck") else 0,
                recentErrorCount=spec.get("recentErrorCount", 0),
                pullRequests=list(phase.get("prs", [])),
                isHerdrAgent=spec.get("isHerdrAgent", False),
                pane=spec.get("pane"),
                ticket=spec.get("ticket"),
                personality=pickPersonality(spec["id"]),
                contextPercent=spec["contextPercent"],
            )
        )
    fleas.sort(key=lambda flea: flea.name)
    return fleas


demoLineCursor = {"next": 0}


def writeDemoLines(fleas: list[Flea], recentEvents: list[CircusEvent], recentLines: list[DialogueLine],
                   language: Language, theme: Theme) -> list[dict]:
    """Five invented lines in the page's language, festive ones mixed in during the winter theme. No model call."""
    lineSets = demo.demoLines[language]
    pool = lineSets["everyday"] + (lineSets["festive"] if theme == "winter" else [])
    fleaIdsByName = {flea.name: flea.id for flea in fleas}
    batch = []
    for _ in range(5):
        speaker, listener, kind, text = pool[demoLineCursor["next"] % len(pool)]
        demoLineCursor["next"] += 1
        batch.append({"speaker": fleaIdsByName.get(speaker), "to": fleaIdsByName.get(listener or ""), "kind": kind, "text": text})
    return batch


def explainDemoBanterPause(fleas: list[Flea], lastTalkedAbout: tuple | None, lastWorkSeenAt: float) -> BanterPause | None:
    return "noFleas" if not fleas else None  # invented lines cost nothing, so the demo keeps talking


def renameProjectsForDemo(review: dict) -> dict:
    """Keep the real yearly totals; swap each top project's folder name for an invented one."""
    for project, demoName in zip(review.get("topProjects", []), demo.demoProjectNames):
        project["name"] = demoName
    return review


def answerInDemoMode(*_arguments) -> Notice:
    return Notice("demoMode")


def refuseInDemoMode(*_arguments) -> list[dict]:
    raise ActionRefused(Notice("demoMode"))


@dataclass(frozen=True)
class DataSource:
    """Everything that differs between real and demo mode, chosen once at start, so the rest never asks."""
    collectFleas: Callable[[], list[Flea]]
    writeLines: Callable[[list[Flea], list[CircusEvent], list[DialogueLine], Language, Theme], list[dict]]
    explainBanterPause: Callable[[list[Flea], tuple | None, float], BanterPause | None]
    isCommandListed: Callable[[str], bool]  # which slash commands Wrapped may rank
    renameProjects: Callable[[dict], dict]  # applied to a Wrapped review before it is cached
    jumpToFlea: Callable[[str], Notice]
    replyToFlea: Callable[[str, str, bool], Notice]
    readFleaMenu: Callable[[str], list[dict]]
    answerFleaMenu: Callable[[str, int], Notice]


realDataSource = DataSource(
    collectFleas=collectFleas,
    writeLines=lambda fleas, events, lines, language, theme: writeBanter(buildBanterPrompt(fleas, events, lines, language, theme)),
    explainBanterPause=explainBanterPause,
    isCommandListed=lambda command: True,
    renameProjects=lambda review: review,
    jumpToFlea=jumpToFlea,
    replyToFlea=replyToFlea,
    readFleaMenu=readFleaMenu,
    answerFleaMenu=answerFleaMenu,
)
demoDataSource = DataSource(
    collectFleas=collectDemoFleas,
    writeLines=writeDemoLines,
    explainBanterPause=explainDemoBanterPause,
    isCommandListed=lambda command: command in demo.builtInSlashCommands,
    renameProjects=renameProjectsForDemo,
    jumpToFlea=answerInDemoMode,
    replyToFlea=answerInDemoMode,
    readFleaMenu=refuseInDemoMode,
    answerFleaMenu=answerInDemoMode,
)
dataSource = demoDataSource if isDemoMode else realDataSource


class CircusHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.headers.get("Host") not in allowedHosts:
            self.send_error(403)
            return
        requestUrl = urlsplit(self.path)
        if requestUrl.path == "/state":
            pageLanguage = parseLanguage((parse_qs(requestUrl.query).get("lang") or [""])[0])
            with circus.lock:
                if pageLanguage:
                    circus.pageLanguage = pageLanguage
                body = json.dumps(
                    {
                        "fleas": [asdict(flea) for flea in circus.fleas],
                        "events": [asdict(event) for event in circus.events],
                        "lines": [asdict(line) for line in circus.lines],
                        "pullRequestsToday": sorted(circus.pullRequestsToday),
                        "banterError": circus.banterError,
                        "isBanterEnabled": isBanterEnabled,
                        "hookEventCount": hookEventCounter["received"],
                        "banterPause": circus.banterPause,
                        "theme": pickTheme(date.today()),
                        "isDemo": isDemoMode,
                    }
                ).encode()
            self.sendBody(body, "application/json")
            return
        if requestUrl.path == "/wrapped":
            try:
                review = readWrapped()
            except OSError as error:
                review = {"year": pickWrappedYear(date.today()), "error": "unreadable", "detail": str(error)[:200]}
            self.sendBody(json.dumps(review).encode(), "application/json")
            return
        if requestUrl.path in ("/", "/index.html"):
            pageConfig = json.dumps({"language": languageSetting, "theme": pickTheme(date.today())})
            page = (
                pageFile.read_text(encoding="utf-8")
                .replace("__FLEA_ACTION_TOKEN__", actionToken)
                .replace("__FLEA_PAGE_CONFIG__", pageConfig)
            )
            self.sendBody(page.encode(), "text/html; charset=utf-8")
            return
        self.send_error(404)

    def do_POST(self) -> None:
        if self.path == "/api/hook":
            self.receiveHookEvent()
            return
        if self.headers.get("Host") not in allowedHosts or not secrets.compare_digest(
            self.headers.get("X-Flea-Token", ""), actionToken
        ):
            self.send_error(403)
            return
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 64 * 1024)
            request = json.loads(self.rfile.read(length) or b"{}")
            fleaId = str(request.get("flea", ""))
            if self.path == "/api/jump":
                reply = {"message": asdict(dataSource.jumpToFlea(fleaId))}
            elif self.path == "/api/reply":
                notice = dataSource.replyToFlea(fleaId, str(request.get("text", "")), bool(request.get("interrupt")))
                reply = {"message": asdict(notice)}
            elif self.path == "/api/menu":
                reply = {"options": dataSource.readFleaMenu(fleaId)}
            elif self.path == "/api/answer":
                reply = {"message": asdict(dataSource.answerFleaMenu(fleaId, int(request.get("option", 0))))}
            else:
                self.send_error(404)
                return
        except ActionRefused as refusal:
            reply = {"error": asdict(refusal.notice)}
        except (ValueError, TypeError) as badRequest:
            reply = {"error": asdict(Notice("badRequest", {"detail": str(badRequest)[:300]}))}
        self.sendBody(json.dumps(reply).encode(), "application/json")

    def receiveHookEvent(self) -> None:
        # The token stops any web page from forging events: a browser can POST to localhost without CORS.
        if self.headers.get("Host") not in allowedHosts or not secrets.compare_digest(
            self.headers.get("X-Flea-Hook-Token", ""), hookToken
        ):
            self.send_error(403)
            return
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 64 * 1024)
            hookInput = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            self.send_error(400)
            return
        if isinstance(hookInput, dict):
            hookEventCounter["received"] += 1
            recordHookEvent(hookInput)
        self.sendBody(b"{}", "application/json")

    def sendBody(self, body: bytes, contentType: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", contentType)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # silence per-request logging
        pass


if __name__ == "__main__":
    threading.Thread(target=pollStateForever, daemon=True).start()
    threading.Thread(target=writeBanterForever, daemon=True).start()
    print(
        f"Flea circus on http://localhost:{port}  (banter: {'on, ' + banterModel if isBanterEnabled else 'off'}; "
        f"theme: {pickTheme(date.today())}; language: {languageSetting or 'follows the browser'}"
        f"{'; DEMO MODE: invented fleas and dialogue' if isDemoMode else ''})"
    )
    ThreadingHTTPServer(("127.0.0.1", port), CircusHandler).serve_forever()
