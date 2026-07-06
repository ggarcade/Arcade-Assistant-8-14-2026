# blinky vs blinky_service — two services, two purposes

This is the most confusing pair of files in the LED stack. Both are real
and both are reachable from the running app. They do different things.

## `backend/services/blinky_service.py` (flat module)

The flat `blinky_service.py` wraps **LEDBlinky.exe**, the third-party Windows
CLI that owns game-lifecycle lighting (FE Start, Game Stop, Set Game). It
exists because LEDBlinky.exe is the authority during the in-game window — game
start, attract, idle, game stop — and the rest of the cabinet must drive it
through the CLI.

Use the flat module when:

- Wiring game lifecycle hooks (LaunchBox `IGameEventsPlugin`, `GAME-START`
  cascade).
- Driving the per-game animation that LEDBlinky.exe ships with.
- Talking to `LEDBlinky.exe 1/2/4/5/14/15`.

Importers: `backend/app.py`, `backend/routers/led.py`,
`backend/routers/game_lifecycle.py`.

## `backend/services/blinky/` (package)

The `blinky/` package is Arcade Assistant's own per-game pattern resolver and
sequencer. It loads the `patterns/` JSON, builds tutor sequences, streams
preview events, and provides the streaming `BlinkyService` used by the
`/api/blinky/...` router.

Use the package when:

- Resolving a Blinky-native pattern by ROM.
- Running a tutor sequence with streamed updates.
- Driving any endpoint under `/api/blinky/` (game-lights, test-pattern,
  tutor-sequence, patterns).

Importers: `backend/routers/blinky.py`, `backend/services/game_lifecycle.py`
(via the package's lazy `__init__.py` exports).

## V1 boundary

V1 keeps both files in place. LEDBlinky.exe stays the in-game authority via
`blinky_service.py`; Arcade Assistant's own preview, tutor, and editor flows
go through the `blinky/` package. The Blinky constitution's writable lane
(`led.profile.apply`, `led.channel.apply`, `led.game_profile.apply`) writes
the profile that LEDBlinky.exe will read on the next game start — it does not
race LEDBlinky.exe during a live game.
