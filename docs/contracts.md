# Jarvis contracts

Owner: build orchestrator. Ask before changing anything here. `R-nnn` beside a heading are the requirements that constrain it.
Python signatures are the contract; bodies are the builder's choice. Times stored or sent are UTC in whole seconds, `YYYY-MM-DDTHH:MM:SSZ`, so text order is time order.

## 1. Layout and owners
R-004 R-005 R-006 R-007 R-010 R-107 R-193

```text
core/            Python package: app.py main.py config.py context.py pipeline.py ws.py text.py
  models.py audio.py images.py
  db/ skills/ matcher/ personalities/        wave 1 "core" agent
  auth/          session check, PIN, face, voice profiles
  voice/         clips, speech to text, voice check run, synthesis, audio cache
  dashboard/     command editor API, history, stats, backup
integrations/    google/ homeassistant/      shared clients used by skills
skills/<name>/   skill.yaml handler.py [routes.py] [migrations/] tests/
personalities/<id>/  personality.yaml avatar.png [*.txt]
web/             React + Vite (section 12)
config/jarvis.yaml   the one config file
tests/<area>/    tests for core areas; tests/fakes/ holds every fake
scripts/         checks, timing, deploy
Dockerfile compose.yaml compose.test.yaml .env.example pyproject.toml
requirements.lock requirements-dev.lock requirements-speech.lock
```

`core/` never imports `skills` or `integrations` and never names a feature. Skills may import `core.context`,
`core.skills.api`, `core.text`, `core.dashboard.stats` and `integrations`, never another skill. Wave 1 also builds
`skills/notes` and `skills/clock`, and adds `skills/`, `personalities/`, `integrations/` to the Dockerfile.

| Wave 2 agent | Owns (nothing else) |
| --- | --- |
| dashboard (phase 2) | `core/dashboard/`, `tests/dashboard/`, `skills/server/`, `web/src/screens/{editor,history}/`, `web/src/panels/{stats,history}/`, `web/public/` |
| voice (phase 3) | `core/voice/`, `tests/voice/`, `web/src/audio/`, `web/src/panels/mic/` |
| unlock (phase 4) | `core/auth/`, `tests/auth/`, `web/src/screens/{unlock,setup}/` |
| google (phase 5) | `integrations/google/`, `skills/calendar/`, `skills/mail/`, `tests/google/` |
| smart home (phase 6) | `integrations/homeassistant/`, `skills/smarthome/`, `tests/smarthome/`, `web/src/screens/devices/`, `web/src/panels/devices/` |

Wave 1 creates `core/auth`, `core/voice` and `core/dashboard` with the stubs and empty routers named below, so wave 2
never edits a shared file. Shared files (the rest of `core/`, `config/`, root files, `web/src` outside the folders above)
and new dependencies are changed by request to the build orchestrator. Wave 1 writes `core/audio.py`; `av`, `psutil`,
`jellyfish`, `webrtcvad-wheels` and `opencv-python-headless` are runtime dependencies already, so wave 2 starts
without touching them. Section 14 adds to this table for wave 2.

## 2. Settings, config file, `.env`
R-014 R-027 R-074 R-085 R-087 R-128 R-132 R-153 R-162 R-200

```python
# core/config.py
def load_settings(env: Mapping[str, str] | None = None) -> Settings   # fails at start on an unknown or wrong-typed key
class Settings:
    config: Config          # pydantic model of config/jarvis.yaml, extra="forbid" except under `skills`
    data_dir: Path          # JARVIS_DATA_DIR, /data in the image
    skills_dir: Path; personalities_dir: Path; web_dir: Path
    site_origins: tuple[str, ...]
    version: str            # JARVIS_VERSION, else "dev"
    env: Mapping[str, str]  # read through secret()
    def secret(self, name: str) -> str | None
```

`config/jarvis.yaml`, every key with its default:

```yaml
timezone: Asia/Kolkata
session: {idle_minutes: 20, ask_face_on_reload: false}
pin: {min_digits: 6, max_attempts: 5, lock_minutes: 15}
limits: {text_chars: 2000, phrase_chars: 200, clip_seconds: 30, clip_bytes: 5242880, image_bytes: 2097152,
  connections: 96, header_seconds: 10, body_seconds: 60, send_seconds: 60, open_body_bytes: 33554432, sockets: 64, open_clips: 4,
  clip_open_seconds: 90, pending_commands: 256}   # what clients may hold at once (BS-25)
match: {cutoff: 85, margin: 5, suggest_cutoff: 60, run_cutoff: 70, run_lead: 10}
confirm: {expires_seconds: 60}
outbound_timeout_s: 10
personalities: {default: jarvis, name_similarity: 75}
models_dir: /models
stt: {model: base, compute_type: int8, cpu_threads: 4, beam_size: 1, language: en}
voice_check: {cutoff: 0.65, confirm_min_seconds: 1.0, timeout_s: 5}   # set from Archit's own voice (D-074)
face: {cutoff: 0.363, min_photos: 5, max_photos: 10}   # SFace cosine; provisional until R-084
voice_enrol: {min_clips: 10, max_clips: 20}
backup: {hour: 3, keep: 14}
stats: {interval_seconds: 5}
skills:                       # free section, one mapping per skill; core does not read it and its default is empty
  notes: {read_count: 5}
  calendar: {calendar_id: primary, event_minutes: 60}
  mail: {max_listed: 5}
  smarthome: {url: "http://homeassistant:8123"}
```

`.env` holds only these. `.env.example` lists the names with empty values:
`JARVIS_SITE_ORIGIN` (comma-separated; empty means `http://127.0.0.1:8000,http://localhost:8000`),
`JARVIS_GOOGLE_CLIENT_ID`, `JARVIS_GOOGLE_CLIENT_SECRET`, `JARVIS_HA_TOKEN`.

Set by the image or a test compose file only, never in `.env`: `JARVIS_DATA_DIR`, `JARVIS_CONFIG`, `JARVIS_VERSION`,
`JARVIS_GOOGLE_BASE_URL` (mock Google; only `compose.test.yaml`; when set it is logged at start and `test_services` is
true in `/api/auth/status`; D-041). No setting or variable selects a fake model.

Bounds, checked at start: every count, size and time is above zero; `pin.min_digits` >= 6, `pin.max_attempts` 1-10,
`pin.lock_minutes` >= 1; cutoffs stay inside their range, `limits.open_body_bytes` holds at least one body, and `match.suggest_cutoff` <= `match.cutoff`. A site origin is
`http(s)://host[:port]` only (no user, path, query or `*`), lowercased and without the default port. `backup.hour` is in
the config time zone.

## 3. Database
R-010 R-011 R-020 R-023 R-135 R-138 R-197

One file, `<data_dir>/jarvis.db`, WAL, `busy_timeout` 5000, foreign keys on. One `aiosqlite` connection behind one
`asyncio.Lock`, so writes never collide. Values are always bound as parameters. Inside a
transaction use only the `Transaction`: calling the `Database` there raises instead of hanging.

```python
class Database:
    async def execute(self, sql: str, params: Sequence = ()) -> int          # lastrowid; commits
    async def fetch_all(self, sql: str, params: Sequence = ()) -> list[Row]  # Row indexes by column name
    async def fetch_one(self, sql: str, params: Sequence = ()) -> Row | None
    def transaction(self) -> AsyncContextManager[Transaction]                # same three methods
```

**Migrations:** `core/db/migrations/NNNN_text.sql` and `skills/<name>/migrations/NNNN_text.sql`, applied in number order at
start, each in one transaction (explicit `BEGIN`, one `execute` per statement, never `executescript`), recorded in `schema_migrations(owner TEXT, version INTEGER, applied_at TEXT,
PRIMARY KEY(owner, version))` (`owner` is `core` or the skill name). A shipped file is never edited. A skill creates and
alters only its own tables. A file may not hold `BEGIN`, `COMMIT`, `END`, `ROLLBACK`, `SAVEPOINT` or `RELEASE`: it fails.
If the database holds a version that an installed owner's code does not have, that owner fails:
core refuses to start, a skill is skipped. A removed skill's tables stay. Health is 503 while an installed skill's
migration has failed, so a deploy rolls back; the app and the other skills still run.

**Rollback (R-197):** `deploy.sh` backs up and records `schema_migrations` before updating. If the health check fails it
checks out the old version and, if the recorded rows changed, restores that backup before starting it. To restore: stop
the app, delete `jarvis.db-wal` and `jarvis.db-shm`, then copy the backup over `jarvis.db`.

| Table | Columns |
| --- | --- |
| `commands` | `id` INTEGER PK, `phrase` TEXT, `phrase_key` TEXT (normalised, keeping `{placeholders}`; unique among rows not deleted), `skill` TEXT, `action` TEXT, `args` TEXT JSON `'{}'`, `enabled` INTEGER 1, `seed_key` TEXT UNIQUE NULL (`skill.action:original phrase_key`), `deleted` INTEGER 0 |
| `profiles` | `id` INTEGER PK, `kind` TEXT `face`\|`voice`, `embedding` BLOB (float32 little-endian), `model` TEXT, `source` TEXT `phone`\|`laptop`\|NULL, `created_at` |
| `sessions` | `id` TEXT PK (SHA-256 of the cookie token), `device` TEXT, `created_at`, `expires_at` |
| `history` | `id` INTEGER PK, `heard_text` TEXT NULL, `action` TEXT NULL (`notes.add`), `result` TEXT, `status` TEXT (section 7), `source` TEXT `typed`\|`voice`\|`event`, `created_at` |
| `settings` | `key` TEXT PK, `value` TEXT. Keys: `active_personality`, `known_personalities`, `pin_hash`, `pin_failed`, `pin_locked_until`, `face_failed`, `face_locked_until`, `backup_last` |

Built-in phrases are inserted only when their `seed_key` is absent. If the user's own phrase already has the same
words with placeholders in the same places (whatever their names), the user's row wins and the built-in is skipped and
logged. A row of the same skill that no longer fits its action (placeholders changed, action renamed or removed) takes
no words from the replacement: the new built-in is inserted, and stays off if the old row was off (BL-43). Editing keeps `seed_key`; deleting a built-in sets
`deleted=1` (other rows are removed).

## 4. Skills
R-004 R-008 R-009 R-012 R-013 R-022 R-041 R-048 R-096 R-115 R-152

```yaml
# skills/notes/skill.yaml
name: notes                       # equals the folder name, ^[a-z][a-z0-9_]*$
requires: {env: [], config: []}   # optional; env names from .env, keys under skills.<name>
actions:
  add:                            # a function of the same name in handler.py
    params: [text]                # default []; every phrase has exactly these placeholders, once each
    phrases: ["note {text}", "write down {text}"]
    confirm: false                # default false
    private: false                # default false
    close_match: false            # default false; may run on a close match (section 6, D-075)
events:                           # default []
  - {name: tick, every_seconds: 30}     # or {name: brief, cron: "0 8 * * *"} (config time zone); private: false
```

Placeholders and the Python type passed: `text`, `name`, `event`, `account`, `number` are `str`; `day` is `datetime.date`; `time` is
`datetime.time`. A phrase needs at least one fixed word, and two placeholders need a fixed word between them.

```python
# core/skills/api.py
@dataclass(frozen=True)
class Reply:
    text: str
    summary: str | None = None    # what history keeps for a private action
    fixed: bool = False           # a set line: its audio may be cached on disk
    link: PageLink | None = None  # PageLink(url, label): an https page for the device that asked
@dataclass(frozen=True)
class Confirmation:
    question: str
    args: dict[str, Any]          # replaces the action's arguments on "yes"
class SkillError(Exception):
    def __init__(self, message: str, summary: str | None = None)   # message is shown and spoken as is

# skills/<name>/handler.py
async def add(ctx: Context, text: str) -> str | Reply
async def confirm_add(ctx: Context, text: str) -> str | Confirmation   # optional; default "Are you sure?"
async def tick(ctx: Context) -> str | Reply | None                     # an event
async def fixed_lines(ctx: Context) -> list[str]                       # optional; audio made ahead of time
async def hint_words(ctx: Context) -> list[str]                        # optional; names to listen for, e.g. devices
def check_config(config: Mapping[str, Any]) -> str | None              # optional, plain function; asked once at start
```

- **Errors:** raise `SkillError` for a plain-words failure (validation in `confirm_<action>` too: nothing is then pending).
  Any other exception becomes "Something went wrong with the <skill> skill." and status `error`.
- **Private (D-006):** for `private: true`, history stores the phrase template as `heard_text` and `summary` (or
  `"(private)"`) as `result`, including failures and confirmations. Its audio is never written to disk. The same holds
  for a `Suggestion` or `BadArgs` pointing at a private action, and for an event with `private: true` (`heard_text`
  NULL). Unclear input (`unknown`, or a suggestion) whose first word is the first word of a private action's phrase
  stores no heard words; other unclear input keeps them, because history shows it (R-108).
- **Not set up:** a missing `requires` entry keeps the skill loaded; its actions answer "<skill> is not set up yet:
  <names> missing." with status `error`. A reason returned by `check_config`, or an exception from it, does the same with
  "<skill> is not set up: <reason>" (a `SystemExit` there counts as an exception; `notes.read_count` is a whole number from 1 to 100).
- **Broken or removed:** a folder with bad YAML, a missing function, a failed import, a failed migration, a duplicate
  built-in phrase (same fixed words, placeholders in the same places), a phrase starting with an installed personality's
  name (section 10; logged by name, D-059), the folder name `core`, or a router with startup or shutdown hooks, a lifespan or an included router is
  skipped and logged by folder name. Its `commands` rows stay, run nothing and show as unavailable.
- **Events:** APScheduler `AsyncIOScheduler`. A returned text or a failure is written to history (`source=event`);
  nothing is pushed to the page (D-024).
- **Routes:** `routes.py` may export `router: fastapi.APIRouter`; core mounts it at `/api/skills/<name>`. The session and
  origin checks always apply. Handlers get the context with `ctx: Context = Depends(skill_context)` from
  `core.skills.api`. Errors are `SkillError` (400).
- Modules are imported as `jarvis_skills.<name>.<module>` from `settings.skills_dir`, so tests can point it elsewhere.

`google` has no actions, only the account routes. Calendar also has `today_on` `tomorrow_on` `add_on` `add_to`, mail
`unread_from` `unread_all` (D-077).

Starter skills and actions: `notes` (`add` `read_latest` `read_recent`), `clock` (`time` `date`), `calendar` (`today`
`tomorrow` `add`, all private, `add` confirms), `mail` (`unread`, private), `smarthome` (`turn_on` `turn_off` `status`),
`server` (`status`), `chat` (`how_are_you` `monologue`).

**Lock and briefing:** `lock.lock` (`lock`, `lock yourself`, `lock jarvis`, the last also spoken without a wake name) ends
the session once its reply is out: over the socket after the audio (at most 5 s), then `locked` and close 4401; over
`/api/command` at once. The page lets that audio finish on the locked screen. `briefing.give` (private) says the date,
today's event count with the first time still to come, and the unread count, from the default Google account.
After each unlock the page posts `/api/skills/briefing/due` → `{"text": "…" | null}`: text for the first ask of a day from
04:00 to 12:00 (table `briefing_days`), unless `skills.briefing.auto` is false; then `/api/skills/briefing/audio` →
`{"audio": [base64 WAV]}`. Blocked sound plays at the next tap; an input sent meanwhile drops it.

## 5. Handler context
R-009 R-027 R-048 R-128 R-129 R-151

```python
# core/context.py
@dataclass(frozen=True)
class Context:
    db: Database
    config: Mapping[str, Any]        # this skill's section of `skills`
    settings: Settings               # secret() is used only for names in requires.env
    clock: Clock                     # now() -> aware datetime in config.timezone; utcnow()
    http: HttpClient
    log: SafeLogger
    personality: Personality         # the one answering
class HttpClient:                    # one shared httpx.AsyncClient, no redirects, no retries
    async def request(self, method: str, url: str, **httpx_kwargs) -> httpx.Response
    # whole call limited to outbound_timeout_s; raises ServiceTimeout or ServiceOffline (both ServiceError)
class SafeLogger:
    def info|warning|error(self, event: str, **fields) -> None
    def exception(self, event: str, exc: BaseException, **fields) -> None
```

`SafeLogger` writes one line per call. `event` is a constant in code. Numbers, booleans and None are written; a string is
written only for the keys `skill action folder personality status code error_type` and only if it matches
`^[A-Za-z_][A-Za-z0-9_.-]{0,63}$`, else `<redacted>`. `exception` writes the type and `file:line` frames, never the message.
Nothing else in the app logs through `print` or `logging` directly; third-party loggers are set to WARNING and the uvicorn
access log is off. Records from uvicorn, asyncio, APScheduler and other libraries keep only logger, `module:line` and
error type, never a message or exception text.

**Registries**, built at start by wave 1 and handed to routes on `app.state`:

```python
# core/personalities
@dataclass(frozen=True)
class Personality:
    id: str; name: str; also_heard_as: tuple[str, ...]; theme: str; voice_engine: Literal["piper","kokoro"]
    voice: str; pitch: float; greetings: tuple[str, ...]; filler: tuple[str, ...]
    replies: Mapping[str, tuple[str, ...]]          # `file:` entries already read
class Personalities:
    def all(self) -> list[Personality]; def get(self, id: str) -> Personality | None
    async def active(self) -> Personality; async def set_active(self, id: str) -> None
# core/skills
@dataclass(frozen=True)
class ActionInfo: skill: str; action: str; params: tuple[str, ...]; private: bool; available: bool; reason: str | None
class Skills:
    def actions(self) -> list[ActionInfo]
    async def fixed_lines(self) -> list[str]
# core/dashboard/stats (dashboard agent)
def read(data_dir: Path) -> Stats                  # cpu_percent, memory and disk as used_bytes, total_bytes
```

`app.state` holds `settings`, `db`, `clock`, `models`, `personalities`, `skills`, `matcher`, `pipeline`.

## 6. Names, matching and confirmation
R-014 R-015 R-016 R-017 R-018 R-021 R-039 R-043 R-044 R-045 R-046 R-047 R-051 R-052 R-056 R-057 R-058 R-059 R-060 R-061 R-062 R-185 R-186 R-187 R-188 R-189 R-190 R-199

**Normalising** (`core.text.normalize(s) -> str`): casefold, `’` to `'`, `what is` to `what's`, punctuation other than `'`
inside a word separates words (`Jarvis,note` is two), collapse spaces. Used for fixed words and names only. Punctuation
attached to a fixed word is not part of free text (`{text}`, `{event}`); marks with a space on both sides are (D-054).
Free text is cut from the original: typed input loses
outer spaces; speech also loses one final full stop (D-017).

**Wake name:** the input starts with the whole words of a personality's `name` or `also_heard_as` entry, equal after
normalising (no fuzzy match); the longest entry wins. The name and the punctuation after it are removed. Spoken input without one runs nothing and asks for a name
(except yes or no to a pending question). Typed input without one goes to the active personality. A name switches and stays
(voice: only after the voice check passes), also when the rest is unclear; a name alone replies with a greeting. If
the switch cannot be saved it is logged, and the command goes on with the named personality (BL-41).

**Matcher:**

```python
# core/matcher
@dataclass(frozen=True)
class Match:      skill: str; action: str; args: dict[str, Any]; phrase: str; score: float
@dataclass(frozen=True)
class Suggestion: phrase: str; score: float
@dataclass(frozen=True)
class BadArgs:    skill: str; action: str; phrase: str; message: str    # unclear or past day or time
def match(text: str, now: datetime) -> Match | Suggestion | BadArgs | None
def similar(phrase: str, *, ignore: str | None = None) -> str | None   # at or above match.cutoff; ignore = the one edited
def validate(phrase: str, params: Sequence[str]) -> str | None   # why the phrase is refused, or None
async def reload() -> None                    # call after writing `commands`
```

The score (0-100, `rapidfuzz.fuzz.ratio`) compares a phrase's fixed words with the input words in the same places;
placeholders take the rest. A fixed word of three letters or fewer must match exactly, and so must the only fixed word
of a phrase with placeholders. Every fixed word of a phrase with `{text}` or `{event}` must be exact; otherwise it is
only suggested (D-053). One exception (D-067): spoken input that is no `Match` and starts with "ad", "at" or "Ed" is
read as "add" for actions with `confirm: true`; "at" and "Ed" not before an article, pronoun or the like.
Input with words that no fixed word or placeholder takes is never a `Match`. All fixed
words exact beats any fuzzy score; then more fixed words wins. `Match` needs score >= `cutoff` and, unless it is exact, a
lead of `margin` over the best other action or arguments; otherwise `Suggestion` if >= `suggest_cutoff`, else None.

**Accounts and "all" (D-077).** A phrase with `{account}`, and a phrase holding the word `all` when the input lacks it,
counts only when its fixed words are exact: it is never suggested, never run on a close match and never stands in the
way of another command. A reading whose day or time cannot be read does not contest one that can.

**Close match (D-075).** Where that would be a `Suggestion`, the closest command is a `Match` when its action has
`close_match: true`, its score is >= `run_cutoff` and leads every other action by `run_lead`. A phrase with placeholders
also needs `confirm: true` (it asks first) and every fixed word of three letters or fewer heard. Without the flag the
suggestion stays. Spoken and typed input alike. "yes" and "no" are never matched this way.

**Day and time** (`core/matcher/daytime.py`), split at the last valid `on {day} at {time}`; `on` may be left out before
`today` or `tomorrow`. Days: today, tomorrow, a weekday (next one; today only if the time is ahead), `5 March`, `March 5`,
`5th March`, `March 5th` (today if the time is still ahead, else next year; `29 February` only in leap years). Times: `5 pm`, `5:30 pm`, `5.30 pm`, `17:00`,
`noon`, `12 noon`, `midnight`, with `p.m.` and number words (`five thirty pm`).
No am or pm asks for it; `next friday` is refused with a question (D-055); an impossible date or a past time is refused
(D-015).

**Pipeline** (`core/pipeline.py`), used by every input path:

```python
async def run_text(text: str, *, source: Literal["typed","voice"], session: Session,
                   speech_seconds: float | None = None, recorded_at: datetime | None = None,
                   link: Link | None = None, order: int | None = None, shown: str | None = None) -> CommandResult
def stamp(session: Session) -> int   # the place of an input given now (D-068); taking it changes nothing
# order: from stamp(), taken when the input was given (None: now). shown: the question the page showed (D-069).
# speech_seconds: duration of detected speech, without silence. recorded_at: when recording began (clip.start).
async def short_reply(speech_seconds: float, *, session: Session, link: Link | None = None,
                      order: int | None = None, shown: str | None = None) -> CommandResult | None
# The tap-or-say-more reply while the pending question is the one this connection's page shows, is not newer than the
# clip and the speech is too short, else None.
async def answer(confirm_id: str, yes: bool, *, session: Session, order: int | None = None) -> CommandResult    # the Yes and No buttons
async def refuse(session: Session, *, order: int | None = None) -> None    # a refused text or tap
async def disconnected(link: Link) -> None    # its question can no longer be answered; `Link()` is one socket
async def record_rejected(session: Session) -> CommandResult    # history: heard_text NULL, result "rejected" (D-007)

@dataclass(frozen=True)
class CommandResult:                 # JSON in section 7; `fixed` is not sent
    status: str; reply: str; personality: str; action: str | None = None; heard: str | None = None
    suggestion: str | None = None; confirm: PendingConfirm | None = None   # id, expires_at
    fixed: bool = False              # audio may be cached; always False for a private action
```

A command runs in its own task, so a dropped connection neither cancels nor repeats it. A failed history write is logged
and does not change the result. A lone surrogate in a reply is replaced before it is stored or sent.

**Confirmation:** one per session, in memory only: `id` (random), skill, action, args, expires after
`confirm.expires_seconds`. A question belongs to the connection (`/api/ws` socket) it was asked on (D-064): when that
connection drops it is cancelled, also while it is still being made. Input `yes` or `no` (name optional), typed or
spoken, answers it only on that same connection; anywhere else, and always over `/api/command`, it runs nothing, drops
the question and says so. A typed or spoken `yes` also has to name the pending question as the one on the page's
screen (`shown`, D-069); without the right id it runs nothing, drops the question and says so. `no` needs no id. Over plain HTTP only `/api/confirm`, which names the id, answers (also a question asked over
`/api/command`, which has no connection). Any other input, with or without a name, cancels it and is handled normally. A newer input also voids a question that an older, slower command has yet to ask.
Inputs are ordered by when they were given, a clip at `clip.end`, not by when they are transcribed (D-068). An input
never cancels, replaces or answers a question asked by one given after it: an older clip's `yes` or `no` runs nothing
(it says it was not asked yet), and its own question answers "Cancelled". A clip that is rejected or empty still changes
nothing.
A typed input or a tap that the server refuses (too long or large, unreadable, busy) does both too, so nothing the person
believes cancelled can run; a clip that is refused or rejected does neither (TF-04, BL-45).
"Yes" removes the pending question before the action runs, so it runs once. On yes the day and time as matched are checked
again; a past one is refused (status `error`) and nothing runs. A spoken `yes` counts only for a question
created before `recorded_at`; for a later one the question stays and is said again in the reply. A spoken `yes` with `speech_seconds` under `voice_check.confirm_min_seconds` saves nothing,
keeps the question and asks for a tap or a longer answer (D-008); while a question is pending, a too-short clip gets that
reply whatever the voice check says (`short_reply`), if the page was showing the question. With nothing pending, `yes` says there is nothing to confirm.

## 7. HTTP API
R-068 R-069 R-074 R-075 R-079 R-108 R-109 R-132 R-170 R-191 R-192 R-194

All under `/api`; JSON in and out unless stated. Everything else under `/` serves `web_dir`.

**Checks**, in one ASGI middleware, so no route can forget them:
- `Host` must be the host of an allowed origin, `127.0.0.1` or `localhost`; else 403.
- Methods other than GET and HEAD, and the WebSocket handshake, need an `Origin` in `site_origins`; else 403 `bad_origin`.
- Every `/api` path needs a session except the **exempt** list: `GET /api/health`, `GET /api/auth/status`,
  `POST /api/auth/face`, `POST /api/auth/pin` (all but health are unlock routes) and `GET /api/skills/google/callback`
  (Google's redirect, below). Static files are exempt. No session:
  401 `locked`.
- Bodies over their limit: 413, counted while streaming, also without `Content-Length`, before parsing. The limit is `clip_bytes` for `audio/*`, `image_bytes` for `image/*`, else 64 KiB.
  Text over `text_chars` is also 413; text with a lone surrogate is 400 `bad_request`.
- All declared bodies together are at most `open_body_bytes` (503 `unavailable`) and each arrives within `body_seconds`
  (400 `bad_request`); both close the connection. Over `connections` open (8 more for loopback) a new one is closed, as is
  one whose headers take over `header_seconds`, and one whose client leaves a reply unread for `send_seconds` (cut, not
  closed, so unsent bytes cannot keep it open; a slow reader that keeps taking data is not cut, BS-33).
- The unlock routes need no session, so their bodies are counted apart (section 14).
- Responses refuse framing; `Cache-Control` is `no-store` under `/api`, else `no-cache`.
- An unhandled error, HTTP or WebSocket, is caught by the middleware, logged by `SafeLogger`, not raised again, and
  answered 500 `error`. A route reads audio or image bytes from the raw body, never multipart (no temp files).

Error body: `{"error": {"code": "locked", "message": "Unlock first."}}`. Codes: `bad_request` 400, `locked` and `no_match`
401, `bad_origin` 403, `not_found` 404, `conflict` 409, `too_large` 413, `pin_locked` 429, `error` 500, `unavailable`
503.

```python
# core/auth (section 14 says what wave 2 changes)
class Session: id: str; expires_at: datetime | None
async def authenticate(token: str | None) -> Session | None    # never extends the session
async def touch(session: Session) -> None      # restarts the idle time
def init(state) -> None                        # state is app.state; called once at start (wave 1 stub: nothing)
async def verify_speaker(audio: Audio) -> bool # wave 1 stub and no voice profile: False
router: APIRouter                              # under /api: the auth and enroll routes (stub: GET /auth/status only)
def load_models(settings) -> tuple[SpeakerModel, FaceModel]    # wave 1 stub returns (None, None)
```

Cookie `jarvis_session`: HttpOnly, SameSite=Strict, Path=/, Secure when the request's origin is https. The middleware calls
`touch` after a POST, PUT, PATCH or DELETE that succeeded; the WebSocket calls it for text, confirm and accepted clips.
GETs, pings and rejected clips never do (D-010). The session lives across reloads until it expires (D-039).

`CommandResult`:

```json
{"status": "ok", "reply": "Noted.", "personality": "jarvis", "action": "notes.add",
 "heard": "Jarvis, note buy milk", "suggestion": null, "confirm": null}
```

`status`: `ok`, `error`, `confirm`, `suggestion`, `unknown`, `cancelled`, `rejected`. `confirm` is
`{"id": "…", "expires_at": "…Z"}`. History records each with the same status. A reply with a page also has
`"link": {"url": "https://…", "label": "…"}`: the page tries to open it once and shows a button for it.

| Route (S = session) | Request | 200 response |
| --- | --- | --- |
| `GET /api/health` | | `{"status":"ok","version":"<git sha or dev>"}`; 503 `{"status":"error","version":…}` unless the database reads and skills have loaded |
| `GET /api/auth/status` | | `{"unlocked":true,"methods":["face","pin"],"test_services":false,"clip_seconds":30}` |
| `POST /api/auth/pin` | `{"pin":"123456"}` | `{"unlocked":true}` + cookie; 401 `no_match`; 429 `pin_locked` |
| `POST /api/auth/face` | body `image/jpeg` | the same; 401 `no_match`; 429 `pin_locked` |
| S `POST /api/auth/lock` | | `{"unlocked":false}` |
| S `POST /api/command` | `{"text":"note x"}` | `CommandResult` |
| S `POST /api/confirm` | `{"id":"…","answer":"yes"}` | `CommandResult`; 404 if expired, another session's or its connection is gone |
| S `GET /api/history?limit=50` | 1-200 | `{"items":[{"id":1,"heard_text":"…","action":null,"result":"…","status":"ok","source":"typed","created_at":"…Z"}]}` newest first |
| S `GET /api/actions` | | `{"items":[{"skill":"notes","action":"add","params":["text"],"available":true,"reason":null}]}` |
| S `GET /api/commands` | | `{"items":[{"id":1,"phrase":"note {text}","skill":"notes","action":"add","enabled":true,"builtin":true,"available":true}]}` |
| S `POST /api/commands` | `{"phrase":"jot {text}","skill":"notes","action":"add"}` | `{"item":{…},"warning":null\|"Close to \"…\""}`; 400 invalid; 409 duplicate |
| S `PATCH /api/commands/{id}` | `{"phrase":"…"}` and/or `{"enabled":false}` | same as POST |
| S `DELETE /api/commands/{id}` | | `{"deleted":true}` |
| S `GET /api/stats` | | `{"cpu_percent":12.5,"memory":{"used_bytes":1,"total_bytes":2},"disk":{"used_bytes":1,"total_bytes":2},"backup":{"at":"…Z","ok":true}}` (`backup` null before the first) host CPU and memory, disk of `data_dir` |
| S `GET /api/personalities` | | `{"active":"jarvis","items":[{"id":"jarvis","name":"Jarvis","theme":"blue","voice_engine":"piper"}]}` |
| S `PUT /api/personalities/active` | `{"id":"yuki"}` | `{"active":"yuki"}` |
| S `GET /api/personalities/{id}/avatar` | | `image/png` |
| S `POST /api/enroll` | `{"kind":"face","pin":"123456"}` or `"voice"` | `{"id":"…","min":5,"max":10}`; 401 `no_match`; 429 `pin_locked` |
| S `POST /api/enroll/{id}/sample` | body `image/jpeg` or audio; header `X-Source: phone\|laptop` | `{"count":1}`; 400 no face, two faces, unusable clip |
| S `POST /api/enroll/{id}/finish` | | `{"saved":7}`; 400 below `min` (nothing saved). Face replaces all face profiles; voice replaces only those of the sources sampled |
| S `DELETE /api/enroll/{id}` | | `{"deleted":true}` |
| S `GET /api/enroll/voice/prompts` | | `{"prompts":["Jarvis, what time is it"],"saved":{"phone":0,"laptop":0}}` |

Enrolment keeps only embeddings, in memory until `finish`; each sample's bytes are dropped once embedded. Starting one
needs the PIN as well as a session, and it belongs to that session (D-046). The PIN is set from the terminal:
`python -m core.auth.set_pin` (typed at a prompt), which also deletes all sessions; `python -m core.auth.clear_lock`
clears both locks (D-009, D-012). `POST /api/auth/lock` ends the session now (D-049).

**Secrets and limits:** the PIN hash is scrypt `n=2^15, r=8, p=1`, `maxmem` 64 MB, 16-byte random salt, compared in
constant time; a session token is 32 random bytes. A PIN or face try is counted and the lock tested in one transaction
before the hashing or matching, one PIN check and one face request at a time, and success resets the count. Failed face
tries lock like PIN tries, with their own counter, so the PIN still works (D-047).

**Who builds which route:** wave 1 builds health, the stub's auth status, command, confirm and the three personality
routes. History, actions, commands and stats are on `core.dashboard.router` (under `/api`, empty in wave 1) and enroll,
pin, face and lock on `core.auth.router`. `core.dashboard` also exports `schedule(scheduler, state) -> None` (wave 1:
nothing), called at start, for the backup job.

Notes routes (skill router): `GET /api/skills/notes/items` returns
`{"items":[{"id":1,"text":"…","created_at":"…Z"}]}`, all notes, newest first; the web screen `notes` lists them (R-026).

Google account routes (skill router `google`, D-079), under `/api/skills/google`. No answer ever holds a client id, a
secret, a token or an address. An item is `{"id","name","also":[],"default","signed_in","from_env"}`; `id` is a random
slot, or `env` for the account whose client is in `.env`.

| Route | Request | 200 response |
| --- | --- | --- |
| `GET /accounts` | | `{"items":[item]}`, the default first |
| `POST /accounts` | `{"name","also":[],"client_id","client_secret"}` | item; 400 a name in use, a command word, a day, a personality name, or a client id already used |
| `PATCH /accounts/{id}` | `{"name"?,"also"?,"default"?:true}` | item |
| `DELETE /accounts/{id}` | | `{"removed":true}`: Jarvis's sign-in and client only; `env` stays listed |
| `POST /accounts/{id}/signin` | page open at `http://127.0.0.1` or `localhost` | `{"url"}` at Google |
| `GET /callback` | `?state=…&code=…`, **no session** | an HTML page. The state comes from an unlocked session, works once, for 10 minutes, with PKCE |

Smart home routes (skill router): `GET /api/skills/smarthome/devices` returns
`{"items":[{"id":1,"name":"desk light","entity_id":"light.x","state":"on|off|offline"}]}`; `GET …/entities` returns
`{"items":[{"entity_id":"light.x","friendly_name":"…"}]}`; `POST …/devices` `{"name","entity_id"}` (409 duplicate);
`DELETE …/devices/{id}`. Its table: `devices(id INTEGER PK, name TEXT, name_key TEXT UNIQUE, home_assistant_id TEXT)`.

## 8. WebSocket
R-086 R-094 R-095 R-097 R-098 R-100 R-132 R-134 R-137 R-191

`/api/ws`, checked like HTTP at the handshake (refused: accept, then close 4401 locked or 4403 origin, reading and
sending nothing else; a close before accept reaches a browser only as HTTP 403). Text frames are JSON with `type`;
audio is binary. `id` is chosen by the client (at most 64 characters) and echoed.

| Client sends | |
| --- | --- |
| `{"type":"text","id":"c1","text":"…","confirm_id":"…"}` | typed command. `confirm_id`: the question on the screen, left out if none (D-069) |
| `{"type":"clip.start","id":"c2","mime":"audio/mp4","source":"phone"}`, binary frames, `{"type":"clip.end","id":"c2"}` | spoken command; `mime` is `audio/webm` or `audio/mp4`, codec suffix allowed. One clip at a time. `clip.start` may carry `confirm_id`: the question on the screen when recording began |
| `{"type":"clip.cancel","id":"c2"}` | drop it |
| `{"type":"confirm","id":"c3","confirm_id":"…","answer":"no"}` | a tap on Yes or No |
| `{"type":"ping"}` | every 25 s |

| Server sends | |
| --- | --- |
| `{"type":"result","id":"c1", …CommandResult}` | always before any audio |
| `{"type":"audio","id":"c1","seq":0,"filler":false,"mime":"audio/wav"}` then one binary frame | one per sentence, in order; `filler` is the "Let me check" line. Header and frame go under one send lock |
| `{"type":"audio.end","id":"c1","ok":true}` | `ok:false`: synthesis failed, the text stands |
| `{"type":"error","id":"c2","code":"too_large","message":"…"}` | `bad_request` or `too_large`; the socket stays open. A lone surrogate is `bad_request` |
| `{"type":"locked"}` then close 4401 | sent at `expires_at`; after it nothing else is sent |
| `{"type":"pong"}` | |

A message over 1 MiB closes the socket (1009), so the page sends audio in smaller frames. Over `sockets` open: accepted,
then closed 1013. Over `open_clips` or `pending_commands`, or a clip open past `clip_open_seconds`: `error` `bad_request`.

On close 1013 or 1011 the page waits 10 s before reconnecting (BS-34). On 1013 it says Jarvis is busy; on 1011 (the
server is not working) that it can't reach Jarvis.

For the wave 2 voice agent: the page must add a clip's entry, in send order, when it sends `clip.start`. A result for an
id it does not know counts as the newest input, so a late older clip could clear a newer question.

The page hides Yes and No when it sends an input. It names the question it was showing: with a typed input, when it is
sent; with a clip, at `clip.start`, because that is what the speaker saw (the buttons are hidden while recording, and a
spoken `yes` already counts only for a question older than the recording). A clip takes its place among the inputs at
`clip.end`, after anything typed while it was recording (D-068). While the socket is not open the page says what the
connection is doing, whatever else it had to say; "ask again" returns after reconnecting, until the next input. When the connection is lost it removes them, and once connected again
says the question was dropped and to ask again (D-064): the server cancelled it with the connection.

The page derives its states: listening while recording, thinking from `clip.end` to `result`, speaking while audio plays.
The server checks the session again when a message arrives and before each send, and at `expires_at` asks
`authenticate` again (the time may have moved on).

```python
# core/voice (wave 1 stub: clip messages answer error "bad_request", speak does nothing)
router: APIRouter
def load_models(settings) -> tuple[SpeechToText, Mapping[str, Synthesiser]]   # wave 1 stub returns (None, {})
def create_gateway(state) -> VoiceGateway     # state is app.state
class ClipError(Exception): code: str         # "bad_request" | "too_large"
class VoiceGateway:
    async def clip(self, data: bytes, mime: str, session: Session, recorded_at: datetime, *, link: Link | None = None,
                   order: int | None = None, shown: str | None = None) -> CommandResult
    async def speak(self, result: CommandResult, send: SendAudio) -> None
SendAudio = Callable[[int, bool, bytes], Awaitable[None]]     # seq, filler, wav
```

`core/ws.py` owns framing and limits. `core/audio.py` has `decode(data: bytes, mime: str) -> Audio` (in memory, 16 kHz
mono), used by voice and enrolment; a sample rate outside 8000-192000 Hz is refused, and rate and length are tested
before resampling. `clip` decodes, stops decoding and rejects past `limits.clip_seconds`, runs `core.auth.verify_speaker`
and speech to text at the same time, and calls the pipeline only after the check passed. A check that fails, errors
or passes `timeout_s` runs nothing ("Sorry, I only listen to Archit."); with no voice profile spoken commands run nothing.
An empty or silent clip asks for a repeat. `clip` passes the duration of detected
speech as `speech_seconds` and calls `short_reply` before acting on a failed check. No transcript of a rejected clip is kept or sent.

**Due notices (D-078, D-080), `core/notices.py`:** a second socket, `/api/notices/ws`, on which the page sends
nothing, so it cannot touch a question. Exempt from the session check (the origin is still checked): it serves a
session, or else the `jarvis_notice` cookie while locked pages are on; otherwise it closes 4401. The cookie is set at
every unlock (HttpOnly, SameSite=Strict, Path=/api, one year, stored hashed in `settings`, removed by `set_pin`) and no
route reads it. Server frames: `{"type":"notice","id":…,"text":…}`, then for each sentence
`{"type":"audio","id":…,"mime":"audio/wav"}` and a binary frame, then `notice.end`; `ping` every 25 s. A locked
connection gets only what fell due within the last minute; an unlocked one also what no page had in the last 24 hours.
A skill takes part with `notices(ctx) -> list[Notice]` (the due ones) and `noticed(ctx, id)`.
`GET|PUT /api/notices/locked` (session) is the switch `{"on":true}`. Placeholder `{number}` is a string the skill reads.

The `reminders` skill: `GET /api/skills/reminders/items` gives the coming ones
`{"items":[{"id":1,"text":"…","due_at":"…Z"}]}`; `DELETE …/items/{id}` answers `{"message":"…"}`, 404 once due.

## 9. Model interfaces
R-059 R-077 R-078 R-087 R-088 R-089 R-149 R-161 R-184 R-193

```python
# core/models.py, with `async def run(kind: str, fn, *args)` for the per-model executors
Audio = np.ndarray                      # float32 mono 16 kHz
class SpeechToText(Protocol):
    def transcribe(self, audio, hints: list[str], commands: Sequence[str] = (), things=()) -> str  # hints: every installed name, said as a sentence (AC-17); commands: the enabled phrases without {slots}, hinted after the names; things: the skills' hint_words, hinted last
class SpeakerModel(Protocol):
    model_id: str
    def embed(self, audio: Audio) -> np.ndarray                            # L2-normalised
class FaceModel(Protocol):
    model_id: str
    def embed(self, image: bytes) -> np.ndarray                            # L2-normalised; FaceError(0 or 2+ faces)
class Synthesiser(Protocol):
    def synthesize(self, text: str, voice: str, pitch: float) -> bytes     # WAV
@dataclass(frozen=True)
class Models: stt: SpeechToText; speaker: SpeakerModel; face: FaceModel; synth: Mapping[str, Synthesiser]  # "piper","kokoro"
```

`create_app(settings, models=None, clock=None)`: `core/main.py` always builds the real models with the two `load_models`; only tests pass fakes, which
live in `tests/fakes/` and are not in the image. All methods block, so they are called only through one single-thread
executor per model (speech to text and the voice check can overlap). Voice score is cosine against the mean of the stored
voice embeddings; face score is the highest cosine against any stored face; pass at the config cutoff. Profiles whose
`model` differs from `model_id` are ignored (enrol again). Model files live in `models_dir` (a volume), fetched by
`python -m core.voice.fetch` and `python -m core.auth.fetch` from pinned URLs and checked by SHA-256; after that, voice and unlock need no network. No audio or image is written
to disk at any point. Before a photo is decoded, call `core.images.jpeg_size(bytes)`: it walks the file's markers and refuses anything that is not
a JPEG, over 12 megapixels, over 20 scans or 200 segments, a second frame, more than 3 colour components, and coding other than 8-bit baseline,
extended or progressive Huffman (BS-38). Data after the first image's end (an iPhone's further pictures) is not decoded or checked.

**Face models (D-051, replaces D-035):** OpenCV `FaceDetectorYN` (YuNet, MIT) finds the face and `FaceRecognizerSF`
(SFace, Apache-2.0) aligns it and gives 128 numbers, which the adapter L2-normalises. Package
`opencv-python-headless==5.1.0.95`. Files, fetched by `python -m core.auth.fetch` into `models_dir`, from
`https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/`:

| File (under its folder) | Bytes | SHA-256 |
| --- | --- | --- |
| `face_detection_yunet/face_detection_yunet_2023mar.onnx` | 232589 | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| `face_recognition_sface/face_recognition_sface_2021dec.onnx` | 38696353 | `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` |

`face.cutoff` 0.363 is the cosine threshold in OpenCV's own sample
([face_detect.py](https://github.com/opencv/opencv/blob/5.x/samples/dnn/face_detect.py), read 2026-12-26). It is
provisional until tested with real people (R-084). `model_id` is `sface_2021dec`.

## 10. Personalities and audio cache
R-047 R-048 R-049 R-050 R-053 R-054 R-060 R-062 R-064 R-096 R-097

```yaml
# personalities/yuki/personality.yaml   (folder name = id)
name: Yuki                      # the wake phrase
also_heard_as: []
avatar: avatar.png              # in the folder, under 200 KB
theme: pink                     # a word the web maps to colours
voice_engine: kokoro            # piper | kokoro
voice: jf_alpha
pitch: 1.05                     # default 1.0
greetings: ["Hi, I'm here."]
filler: ["Let me check."]
replies:
  how are you: ["…"]
  tell me a monologue: ["file: monologue-1.txt"]
```

All keys except `also_heard_as` and `pitch` are required; a bad folder is skipped with a log line.

**Too alike (D-044):** every `name` and `also_heard_as` entry of one personality is compared with every one of another's.
The newcomer is refused if, for any pair, the spelling is too alike (`rapidfuzz.fuzz.ratio` of the normalised texts is at
or above `name_similarity`) or the sound is: equal, non-empty `jellyfish.metaphone` codes of the letters with spaces
removed. A name or mishearing is also refused if it equals the first word of a phrase, `yes` or `no`. Tests keep the
pairs that must be refused (Jarvis/Jervis, Yuki/Yuuki, Yuki/Yookey) and allowed (Jarvis/Friday, Jarvis/Yuki).
The default and the known personalities (if neither is installed, the first) are
never refused for a command word. Any other is refused when its name is the first word of a phrase that an earlier
start already stored (R-062). An installed personality that is not refused wins over a skill (D-059), so on a fresh
database the personality wins: a skill whose phrase starts with one of its names or mishearings is skipped.
Personalities already in `known_personalities` win, then folder order. Loaded at start. If the stored active one is gone,
`personalities.default` or the first installed is used. The log line names both folders.

**Audio cache:** `<data_dir>/audio/<sha256(engine|voice|pitch|sentence)>.wav`. Written only for greetings, fillers, replies,
monologues, `fixed_lines` and `Reply(fixed=True)`, and made at start where known. Changed text gives a new name. Anything
else is synthesised live and kept in memory only. A filler is sent first when the engine is `kokoro` and the first sentence
is not cached.

## 11. Outside services
R-112 R-113 R-114 R-115 R-120 R-123 R-129 R-130 R-131 R-133 R-136 R-204 R-205

**Google** (REST through `ctx.http`, no client library). Scopes exactly
`https://www.googleapis.com/auth/calendar.events` and `…/gmail.metadata`. Sign-in:
the Accounts page, or `python -m integrations.google.signin [name]` (desktop client, loopback redirect on
`127.0.0.1:8765`, PKCE). Both refuse a Google account already signed in under another name, or another one than the name
had. Files, mode 0600, never in backups: `<data_dir>/google_token.json` and `google_token_<id>.json`,
`google_client_<id>.json`. Names are in the table `google_accounts(slot, name, also, is_default)`.

**Accounts for a skill** (`integrations/google/accounts.py`): `await load(ctx.db, ctx.settings)` gives them, the default
first, or none; `find(found, said)` the one meant by a spoken name, or None; `Google(ctx.http, ctx.settings, ctx.clock,
account)` acts for it. `Google(...)` with no account is the default one. `invalid_grant` gives "Sign in to Google again: run …". An
expired access token is refreshed and the call retried once; `invalid_client`, or a 401 from Home Assistant, says sign-in
failed. In the container: `docker compose run --rm -p 127.0.0.1:8765:8765 jarvis python -m integrations.google.signin`;
the listener binds `0.0.0.0` inside the container and only there.
`JARVIS_GOOGLE_BASE_URL` replaces the scheme and host of every Google URL.

- Mail: total from `GET /gmail/v1/users/me/labels/INBOX` (`messagesUnread`); ids from `GET …/messages?labelIds=INBOX&labelIds=UNREAD&maxResults=5`
  (never `q`); each with `format=metadata&metadataHeaders=From&metadataHeaders=Subject`; newest first by `internalDate`.
- Calendar: `GET /calendar/v3/calendars/{id}/events` (`singleEvents=true`, `orderBy=startTime`, local day bounds) and
  `POST` to the same path only. "Today" and "tomorrow" keep only events that start on that day (all-day: that cover it).
  The event `id` is the hex SHA-256 of `title|start` (so a retry cannot duplicate it, D-030). On 409 read that event: it
  counts as saved only if not `cancelled` and title and start are equal; otherwise insert with the SHA-256 of
  `title|start|n`, n = 1, 2, …, under the same rule. A lost reply says it could not confirm. The confirmation question
  states the title, date, time, the 60-minute length and the main calendar (D-016). A local time that the clocks skip
  (spring forward) is refused before the question; one that occurs twice (fall back) means the first of the two.

**Home Assistant:** REST at `skills.smarthome.url` with `JARVIS_HA_TOKEN`: `GET /api/states`,
`POST /api/services/{light|switch|fan}/{turn_on|turn_off}`; after a call, read the state back before saying it is done;
`unavailable` is offline. Device names match after normalising and dropping a leading "the" (D-037), else
by closeness (D-075): "this", "that" or "my" before the last word or words of exactly one name; else the better of `fuzz.ratio` with and without spaces >= 75, 10 ahead of every other device, and the
same numbers. Otherwise nothing runs and the reply names the closest linked name. Bridge
network, port `127.0.0.1:8123`, devices added by IP, tested with push on and off (D-033).

Outside text (titles, subjects, senders) is only ever data: it never goes back into the pipeline.

## 12. Web
R-094 R-102 R-103 R-104 R-106 R-107 R-110

Node 22, React, TypeScript strict, plain CSS. `src/api/` (fetch, WebSocket, types) and `src/audio/` import no styles.
Screens and panels register themselves, so no agent edits a list:

```ts
// src/screens/<id>/index.ts(x)  and  src/panels/<id>/index.ts(x)
export default { id: "editor", title: "Commands", order: 20, component: Editor } satisfies ScreenDef; // PanelDef: same shape
// src/registry.ts collects them with import.meta.glob(..., { eager: true })
```

Panels stack on the home screen; screens are reached from its menu. The text box, reply area and Yes and No buttons are
the panel `command`. Wave 1 writes `src/api/client.ts` (fetch),
`src/api/socket.ts` (the WebSocket, with audio frame callbacks) and `src/api/types.ts`; a feature keeps its own calls and
types in `api.ts` inside its folder. On 401 or `locked` the client shows the screen with id `unlock`.

## 13. Process, resources, health, tests
R-078 R-144 R-145 R-147 R-148 R-161 R-164 R-170 R-171 R-174 R-196 R-205

- One container `jarvis`: one uvicorn process (no extra workers, no access log), port 8000 published as `127.0.0.1:8000`,
  non-root, volumes `jarvis-data:/data` and `jarvis-models:/models`, and `./config`, `./skills`, `./personalities` mounted
  read-only, so a change there needs only a restart. `mem_limit: 3g`, `cpuset: "0-3"`, restart `unless-stopped`,
  `cap_drop: [ALL]`, `no-new-privileges`, a `pids_limit`, rotated logs and `memswap_limit: 3g` (no swap). uvicorn runs with
  `--http core.main:Connections --ws-max-size 1048576 --ws-ping-timeout 120 --no-proxy-headers` (a pong waits behind the audio frame being sent, so a slow link needs more than the default 20 s). `.dockerignore` and `.gitignore` keep keys,
  tokens, `.env` files, databases, photos, audio and `.npy` files out; avatars, `web/public/` and `docs/images/` are kept.
- Deployment requires Docker Engine 28 or later (older ones let LAN hosts reach ports published on 127.0.0.1);
  `deploy.sh` checks it.
- `homeassistant` (added in wave 2 under compose profile `smarthome`): `mem_limit: 1g`, `cpuset: "0-3"`. Together 4 cores
  and 4 GiB (D-032). Test simulators and mocks live only in `compose.test.yaml` and do not count.
- Only CPU packages (torch from the CPU index); `ORT_DISABLE_TELEMETRY=1`. Blocking work never runs on the event loop.
- Compose health check calls `GET /api/health`.
- Daily backup: an APScheduler job at `backup.hour` uses SQLite's backup API into `<data_dir>/backups/`, keeps `backup.keep`,
  logs failures and stores the last result in `backup_last` for the dashboard. `python -m core.dashboard.backup` runs it
  by hand. A backup file is mode 0600 and has no `sessions` rows; the copy that leaves the machine is encrypted (built in
  wave 4, D-048). Pre-deploy backups rotate apart from the daily ones.
- Python 3.13, every version pinned (`requirements.lock`); image tags fixed.
- pytest markers: `models` (loads real models), `docker` (needs Docker) and `browser` (uses the running site in a real
  browser). All are excluded by default; `models` and `docker` run alone.
  `python scripts/check.py` runs lint, types, tests and web checks in parallel; `--docker` builds the image beside them,
  then runs the two speech checks together and checks health; `--browser` also runs the browser tests, after the web build,
  on its page. Run it with the `.venv` Python.
  `python scripts/check_secrets.py` before every push.

## 14. Wave 2
R-067 to R-081 R-085 R-094 R-099 R-109 R-124 R-171 R-193 R-196

### Who may change what, beyond section 1
| Agent | Also owns in wave 2 |
| --- | --- |
| unlock | `core/middleware.py`; `tests/core/` and `skills/*/tests/` only where removing the stub breaks them; `tests/fakes/app.py`, `tests/fakes/faces.py`; `tests/browser/{site,serve,conftest}.py` |
| voice | `web/src/panels/command/`, `tests/fakes/speech.py` |
| dashboard | `web/index.html` |
| google | `tests/fakes/google*.py`, `compose.test.yaml` (service `mock-google`), `docs/google-setup.md` |
| smart home | `compose.yaml`, `compose.test.yaml` (simulators), `tests/fakes/wiz*.py`, `docs/home-assistant-setup.md`, `docs/research/wave-2-wiz.md` |

Each screen or panel keeps its CSS in its own folder. `tests/integration/` belongs to the quality team. Anything else
is asked of the build orchestrator. `order`: command 10, mic 15, devices 30, history 40, stats 50 (panels); notes as
now, editor 20, history 25, devices 30, setup 60 (screens).

### Models (section 9)
- `core.models.ModelUnavailable`: a package or a model file is missing. `load_models` never raises for that: each
  adapter loads on its first use, `load_models` tries it at start (so that the first command is not slow) and logs what
  is unavailable. `state.models` may be None (tests): treat it as unavailable. Packages are imported inside the adapter.
- `core.auth.load_models` makes the speaker model (Resemblyzer, weights from its wheel) and the face model;
  `core.voice.load_models` the speech-to-text and `{"piper": …}`. Files live under `models_dir` in
  `faster-whisper-base/`, `piper/` and `face/`. torch is held to 1 thread.
- `models` tests are `tests/<area>/test_models_*.py`. They run in the app's image (`scripts/test_models.py`), which has
  fetched the models into `/models`. Downloads for tests (face images, with SHA-256) go to `JARVIS_TEST_CACHE`.

### Unlock
- `authenticate` hashes the token, and returns the session only while `expires_at` is after `state.clock.utcnow()`.
  Before `init` it returns None. `touch` sets `expires_at` to now + `session.idle_minutes` with one UPDATE that matches
  only a live row, so it cannot revive an ended session. `init` keeps `state`.
- Cookie `Max-Age` 86400: it outlives a closed Home Screen app; the server alone decides how long the session lives.
- The stub, `IS_STUB`, its start-up refusal and its peer gate are removed. `core/peers.py` stays (spare connections).
  While the app is not ready, `/api` answers 503 before any session check.
- `GET /api/auth/status`: `{"unlocked":…,"methods":[…],"test_services":…,"clip_seconds":…}`. `unlocked` is about this
  request's cookie. `methods` lists what can unlock now: `pin` once a PIN is set, `face` when a face of the current
  model is stored and the model is available. It never waits behind a photo or a model job: a first load runs on a thread of its own. With `session.ask_face_on_reload` true the reply also has
  `"reauth_on_load": true`, and the page locks itself when it is opened.
- `python -m core.auth.set_pin` asks twice (from stdin when it is not a terminal), refuses anything but
  `pin.min_digits` to 32 digits, creates or migrates the database, ends all sessions. No argument carries the PIN.
- A PIN that is not digits or too long is 400 and not counted. With no PIN set: 401 `no_match`, "No PIN is set yet…".
  A try is counted in the transaction that tests the lock; the one that reaches `max_attempts` sets the lock and is
  still checked. A lock that has passed starts the count again.
- `POST /api/auth/face` with no face stored is 401 `no_match` and not counted; an unavailable model is 503; no face, two
  faces or an unreadable image are 401 `no_match` (counted). The page sends one photo per tap, never a stream.
- Unlock bodies: `/api/auth/face` takes `image/jpeg` up to `image_bytes`; all face bodies held together are at most
  2 × `image_bytes`, counted apart from `open_body_bytes`. `/api/auth/pin` takes at most 1 KiB and is not counted.
  So headers alone can never take the room of other requests; while face room is full, the PIN still works.
- Enrolment: in memory, one per session (a new one replaces it), dropped when its session ends or after 10 minutes.
  Every sample needs `X-Source: phone|laptop`. Over the maximum: 400. `finish` below the minimum: 400, nothing saved,
  the samples are kept. A voice clip is usable with at least 1 s of speech (`core.audio.speech_seconds`). Face finish
  replaces all face rows; voice finish replaces the voice rows of the sources sampled.
- `verify_speaker` is False with no voice profile of the current `model_id` and raises `ModelUnavailable` or the model's
  error otherwise; the caller treats any error as a failed check.

### Voice
- Missing models: `clip` raises `ClipError("bad_request", "Voice is not set up yet.")`; `speak` sends nothing.
- A clip may run to `limits.clip_seconds` + 1 (the page stops at `clip_seconds`); longer is `too_large`.
- No speech at all, or an empty transcript after a passed check: a result with status `rejected` and a reply asking to
  say it again, no history row, the session not extended, a pending question kept (the status the page already treats
  that way). No speech runs neither model.
- Personality with an engine that is not installed (`kokoro` until wave 3): nothing is spoken. No audio cache until
  wave 3 (R-096).
- Page: `web/src/audio/recorder.ts` (`record(onPart)` to `{mime, stop()}`, `clipSource()`) is used by the mic panel and
  by voice set-up; its interface stays. A clip adds its conversation entry at `clip.start`; a clip that ends in an
  error or `rejected` puts Yes and No back. Playback stops when a new input is sent.

### Google (section 11)
- Calendar and mail require nothing in `.env`. With no account: "Google is not set up yet: …". No token file:
  "Google is not signed in yet: run …".
- The mock is `tests/fakes/`, Python standard library only, so that `compose.test.yaml` can run it in a plain
  `python:3.13.18-slim-trixie` container. The test set-up signs in without a browser against the mock only.

### Home Assistant (section 11)
- Besides the calls of section 11: `POST /api/services/homeassistant/update_entity` to refresh a state. After a turn on
  or off the state is read back for up to 3 s before "done" is said.
- `POST /api/template` reads the live `last_reported` of the WiZ entities: a WiZ state counts as fresh only once it has
  been reported again after the refresh, because Home Assistant otherwise shows what it last knew (R-123). The one in
  `GET /api/states` does not move while the state is unchanged. The refresh itself reports once, so two new report
  times are needed. Where the only new one was read more than 0.35 s after the refresh was sent, the device is asked
  once more; unproven counts as not responding.
- Skill routes answer 404 and 409 with `core.skills.api.ApiError("not_found" | "conflict", message)`.
- `GET …/devices` state is within 10 s of the device (R-122).

### Dashboard
```python
# core/dashboard/stats.py
@dataclass(frozen=True)
class Usage: used_bytes: int; total_bytes: int
@dataclass(frozen=True)
class Stats: cpu_percent: float; memory: Usage; disk: Usage
def read(data_dir: Path) -> Stats       # blocks for a short sample: call it off the event loop
```
- The editor refuses (400) what `matcher.validate` refuses, an unknown action, a phrase starting with an installed
  personality's name or mishearing, and `yes` or `no`; a live row with the same words and placeholder places is 409
  (the rule of `core/commands.py`). After every write it calls `matcher.reload()`.
- Daily backups are `<data_dir>/backups/daily-YYYYMMDD-HHMMSS.db` (UTC), vacuumed after the sessions rows are removed;
  only `daily-` files are counted and removed. A missed run is made up when the app can (`misfire_grace_time`,
  `coalesce`).
- The page asks for stats every 5 s and keeps the last minutes in the browser. Icons in `web/public/` are named
  `icon-<size>.png` or `apple-touch-icon.png` (the secrets check refuses other PNGs there).

### Sharing this laptop
`python scripts/machine_lock.py --name <agent> -- <command>` is held for anything that loads a model, runs Docker or
takes port 8000. It waits its turn, and the lock ends with its holder. A command under it may run `scripts/test_models.py`
or take it again.
