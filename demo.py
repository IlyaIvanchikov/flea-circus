"""Invented data for demo mode (FLEA_DEMO=1): fleas, dialogue and Wrapped labels that name no real work.

Demo mode exists for screenshots and talks: the page then shows nothing from ~/.claude/projects,
herdr or the hooks, and the dialogue never calls a model. Only plain data lives here; server.py
turns it into fleas, so this module imports nothing from the server.
"""

from __future__ import annotations

# One phase of a demo flea's life: what it shows while that phase lasts.
# state: working | fresh | stuck | idle; stuckReason only for stuck; prs are the PRs it has by then.
demoPhaseSeconds = 45  # a cycling flea moves to its next phase this often, so the scene stays alive

# Each flea: a fixed id (8 hex digits, like a session id), a name and folder, and its phases.
# A flea with one phase never changes; minutes keep growing from the server's start.
demoFleas = [
    {
        "id": "a1c3e5f7", "name": "my-app", "project": "my-app", "costUsd": 1.84, "contextPercent": 38,
        "phases": [
            {"state": "working", "activity": "Bash: npm test -- --watch=false", "prs": []},
            {"state": "working", "activity": "Edit: src/components/CartButton.tsx", "prs": []},
            {"state": "fresh", "activity": "said: Cart button fixed, tests green, PR is open for review.",
             "prs": ["https://github.com/example/my-app/pull/42"]},
            {"state": "idle", "activity": "said: Cart button fixed, tests green, PR is open for review.",
             "prs": ["https://github.com/example/my-app/pull/42"]},
        ],
        "summary": "Fixing the cart button that double-charges on a double click.",
    },
    {
        "id": "b2d4f6a8", "name": "blog", "project": "blog", "costUsd": 0.62, "contextPercent": 21, "waitingMinutes": 6,
        "phases": [{"state": "fresh", "activity": "said: The draft of the year-in-review post is ready for your read."}],
        "summary": "Writing a year-in-review post from the changelog.",
    },
    {
        "id": "c3e5a7b9", "name": "dotfiles", "project": "dotfiles", "costUsd": 0.15, "contextPercent": 9, "waitingMinutes": 2,
        "phases": [{"state": "stuck", "stuckReason": "permission", "activity": "wants permission: Bash: rm -rf ~/.cache/old-nvim"}],
        "summary": "Cleaning up the editor config.",
    },
    {
        "id": "d4f6b8c0", "name": "api-server", "project": "api-server", "costUsd": 2.37, "contextPercent": 87,
        "waitingMinutes": 4, "recentErrorCount": 3,
        "phases": [{"state": "stuck", "stuckReason": "question", "activity": "AskUserQuestion: SQLite or Postgres for the test database?"}],
        "summary": "Adding rate limits to the public API; three flaky tests on the way.",
    },
    {
        "id": "e5a7c9d1", "name": "WEB-17", "project": "landing-page", "costUsd": 0.91, "contextPercent": 44, "waitingMinutes": 3,
        "isHerdrAgent": True, "ticket": "WEB-17", "pane": "w1:p2",
        "phases": [{"state": "stuck", "stuckReason": "blocked", "activity": "Bash: npm run build (waiting for the design tokens)"}],
        "summary": "New pricing section on the landing page.",
    },
    {
        "id": "f6b8d0e2", "name": "cli-tool", "project": "cli-tool", "costUsd": 0.33, "contextPercent": 15, "idleMinutes": 25,
        "phases": [{"state": "idle", "activity": "said: Released v0.4.1 with the --json flag."}],
        "summary": "Added a --json flag to every command.",
    },
    {
        "id": "a7c9e1f3", "name": "recipes", "project": "recipes", "costUsd": 0.08, "contextPercent": 5, "idleMinutes": 140,
        "phases": [{"state": "idle", "activity": "said: Shopping list export works."}],
        "summary": "Exporting the shopping list as a checklist.",
    },
    {
        "id": "b8d0f2a4", "name": "snake-game", "project": "snake-game", "costUsd": 0.47, "contextPercent": 63,
        "phases": [
            {"state": "idle", "activity": "said: High scores are saved now."},
            {"state": "working", "activity": "Write: src/levels/winter.ts"},
            {"state": "working", "activity": "Bash: npm run dev"},
            {"state": "fresh", "activity": "said: Added a winter level with falling snow."},
        ],
        "summary": "A winter level for the holidays.",
    },
]

# Five lines per batch are taken from these in turn. speaker/to are names from demoFleas.
demoLines = {
    "en": {
        "everyday": [
            ("my-app", None, "business", "Tests are running. If the cart button double-charges again, I am moving to a cat."),
            ("api-server", "my-app", "banter", "Three flaky tests and I'm at 87% context. Remember me fondly."),
            ("dotfiles", None, "idle", "Two minutes waiting for permission to delete one cache folder. Bureaucracy."),
            ("blog", None, "idle", "The draft is ready. The human is reading other fleas first. I see how it is."),
            ("WEB-17", "api-server", "business", "Blocked until the design tokens land. Hard hat on, coffee in hand."),
            ("cli-tool", None, "banter", "v0.4.1 shipped. I am now a lounge flea, please address me as such."),
            ("snake-game", "recipes", "banter", "Wake up, the snake ate the high score table again."),
            ("recipes", None, "idle", "Two hours in the doghouse. Best nap of my career."),
            ("api-server", None, "business", "SQLite or Postgres? I asked four minutes ago. The question is still a question."),
            ("my-app", "blog", "banter", "Mention my PR in your post, I'll share my bone."),
        ],
        "festive": [
            ("blog", None, "business", "Year-in-review post: 42 PRs, one cart bug, zero tests written first. Again."),
            ("my-app", None, "banter", "My New Year present: a merged PR under the tree. Hint, hint."),
            ("snake-game", None, "business", "The winter level has snow. Very on-theme, says the dog's fur."),
            ("api-server", "cli-tool", "banter", "Resolution for next year: tests first. Same as last year."),
            ("cli-tool", None, "idle", "Spending the last usage limits of the year? Bold. I'm saving mine for the salad."),
            ("dotfiles", None, "idle", "Still waiting for permission. At this rate I'll delete that cache next year."),
        ],
    },
    "ru": {
        "everyday": [
            ("my-app", None, "business", "Гоняю тесты. Если кнопка корзины снова спишет деньги дважды — переезжаю на кота."),
            ("api-server", "my-app", "banter", "Три флейки-теста и 87% контекста. Помните меня хорошим."),
            ("dotfiles", None, "idle", "Две минуты жду разрешения удалить одну папку кэша. Бюрократия."),
            ("blog", None, "idle", "Черновик готов. Человек сначала читает других блох. Понятно всё с вами."),
            ("WEB-17", "api-server", "business", "Стою, пока не приедут дизайн-токены. Каска на месте, кофе в лапе."),
            ("cli-tool", None, "banter", "v0.4.1 выпущена. Теперь я блоха-отдыхающая, прошу так и обращаться."),
            ("snake-game", "recipes", "banter", "Просыпайся, змейка опять съела таблицу рекордов."),
            ("recipes", None, "idle", "Два часа в будке. Лучший сон в моей карьере."),
            ("api-server", None, "business", "SQLite или Postgres? Спросила четыре минуты назад. Вопрос всё ещё вопрос."),
            ("my-app", "blog", "banter", "Упомяни мой PR в посте — поделюсь косточкой."),
        ],
        "festive": [
            ("blog", None, "business", "Итоги года: 42 PR, один баг корзины и ни одного теста, написанного первым. Опять."),
            ("my-app", None, "banter", "Мой подарок на Новый год — смёрженный PR под ёлкой. Намёк понятен?"),
            ("snake-game", None, "business", "В зимнем уровне идёт снег. Очень в тему, говорит шерсть пса."),
            ("api-server", "cli-tool", "banter", "Обещание на следующий год: сначала тесты. Как и в прошлом."),
            ("cli-tool", None, "idle", "Тратишь последние лимиты года? Смело. Я свои берегу на оливье."),
            ("dotfiles", None, "idle", "Всё ещё жду разрешения. Так я этот кэш в следующем году удалю."),
        ],
    },
}

# Wrapped keeps the real yearly totals; only the names that could identify your work are replaced.
demoProjectNames = ["my-app", "api-server", "blog", "dotfiles", "landing-page"]

# Commands that ship with Claude Code itself. Plugin (`/plugin:skill`), project and personal commands
# could name your employer or a client, so Wrapped in demo mode shows only these.
builtInSlashCommands = frozenset({
    "/add-dir", "/agents", "/bug", "/clear", "/compact", "/config", "/context", "/cost", "/doctor", "/exit",
    "/export", "/help", "/hooks", "/ide", "/init", "/login", "/logout", "/mcp", "/memory", "/model",
    "/permissions", "/plugin", "/pr-comments", "/release-notes", "/resume", "/review", "/rewind",
    "/status", "/statusline", "/terminal-setup", "/todos", "/upgrade", "/usage", "/vim",
})
