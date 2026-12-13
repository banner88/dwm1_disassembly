# EDITOR DESIGN v2 — Cross-Platform Desktop App (PySide6) + Romhack Architecture

> **Status: PLAN LOCKED (S13) · AMENDED S72 (cross-platform, macOS primary)
> · REVISED v2 S90, **v2.1 same session** (user workflow decisions:
> fork-don't-fiddle / clone-to-custom, canvas-first, capacity meters,
> Gates tab, Triggers-as-sentences, arena/shops promoted, AI ban-list
> optional, family icons + follower visualizer, bg defect logged).**
> This document is the single home for the editor architecture *and* the
> romhack it serves ("Milayou's Story"). The build sequence lives in
> ROADMAP.md Phase 3 (re-sequenced S90); the canonical bank allocation
> lives in PROJECT_STATE.md. When an item here is implemented, update the
> owning reference doc + PROJECT_STATE status row, not this file.
>
> **What v2 changed (S90):** (1) a full tabbed UI specification (§5) written
> from the author's workflow, not from the ROM's file layout — every proven
> subsystem now has a named surface; (2) the **Layer A-lite decision** (§6):
> vanilla *data-table* editing (monsters/skills/breeding/encounters) ships
> through same-size compiler-emitted patches long before full vanilla-room
> extraction; (3) the **simulator becomes an in-editor service** (§5.9
> Balance tab) — the S78–S89 arc is a product feature, not just a dev tool;
> (4) a **backend gap register** (§9): every backend item a UI surface
> forces, so UI sessions never discover missing plumbing mid-build;
> (5) milestones M4–M6 re-cut into one-session ROADMAP boxes (§10);
> (6) stale v1 content retired (§11 ledger): the v1 §8 bank-reservation
> table (superseded by PROJECT_STATE's real allocation) and the v1 §7
> sprite-pipeline sketch (superseded by the built GFX-1..4 stack).

---

## 0. What we are actually building (unchanged)

Two things, one informing the other:

1. **The romhack — "Milayou's Story."** DWM1's engine, a new story from a
   new POV, starting at the moment Milayou is dragged into the dresser.
2. **The editor** — a cross-platform PySide6 desktop app (primary target
   macOS) whose job is to make (1) buildable by someone with zero ASM
   knowledge, and debuggable by an LLM when it breaks. Native Qt widgets,
   NOT a web/HTML UI (user requirement, reaffirmed S72).

Scope (user-reconfirmed S90): the editor builds Milayou's Story. It is not
"edit everything in DWM1" — but vanilla *game data* (monsters, skills,
breeding, encounters, items, shops) IS in scope because the hack tunes it,
and vanilla *world* editing is in scope exactly as far as the bifurcation
requires (§6). "We want to make a game here."

**Design principle (user decision S90, v2.1): FORK, DON'T FIDDLE.** As
long as capacity lasts, adapted vanilla content is produced by **cloning
it into custom objects and repointing** (rooms via clone-to-custom §6;
data rows via Layer A-lite same-size emitters). In-place edits to vanilla
structures are a *capacity-pressure fallback*, not the default. Corollary
(§5.C): capacity must always be visible — no invisible ceilings.

**Interaction principle (user decision S90, v2.1): CANVAS-FIRST.** The
canvas is the primary interface; tabs are secondary views of the same
project.json objects. Click an NPC → its inspector. Click a shopkeeper →
stock/prices. Click an exit → connection picker. Click an encounter
badge → pool editor. Toggle a room state → click things to see what that
state changes. Every object is editable from where the author SEES it.

## 1. The romhack: bifurcation & "new world on the old one" (unchanged)

Unchanged from v1 — summary + pointers (full v1 reasoning preserved in git
history; operative facts live in the owning docs):

- **Bifurcation**: intro at mapID `$2F`; the dresser→GreatTree transition
  repoints to Milayou's first custom room; Terry recruitment stripped.
  (Milestone M2R — still open, deliberately re-slotted after the canvas
  exists, §10.)
- **Vanilla rooms KEPT as postgame** (user decision S55), lightly rewired.
- **Preserved islands** (must keep, flag-dependency audited): Arena
  (`$06/$07/$5D/$5E`), Starry Shrine (`$09`/`$08`), Library (`$12/$13`),
  Vault (`$0F`), Item Shop (`$50`), first-monster give (scripted `$29`).
  Orphaned-trigger detection (§8) is the safety net.
- **Cold Farm is the editor-era WRAM strategy** (built: CF2/CF3/CF4 —
  MONSTER_DATA, patches/wram.asm banner). The hand overlay's ≤14 rule is
  exploration scaffolding only; editor-emitted systems never inherit it.
- Capacity: ~30–80 rooms needed vs 149 free mapIDs (`$6B`+; ≥`$80`
  cleared S66) and 11 unallocated banks + reserves (PROJECT_STATE "Bank
  allocation" — the single source of truth).

## 2. Architectural keystone — table-driven dispatch (BUILT)

v1's "build it first" item is **built and proven** (S42 keystone: bank
`$71` `Custom26DDTable`/`RoomEncTable`, +BGM resolver S64; hardcoded
`cp` chains retired). Historical rationale in git history; as-built
reference: PROJECT_COMPILER §1, CROSSBANK_ROOMS.

## 3. project.json — four layers (v1 designed → largely built)

`project.json` is the source of truth; ASM/ROM is a build artifact.
As built (PROJECT_COMPILER §2, the canonical schema reference):

- **`custom`** — BUILT: `rooms[]` (screens/render/encounters/scripts/
  music), `dialogue[]`, `scripts[]`, `palettes[]`, `music`, `wram`,
  `flags[]`, `vanilla_exit_extensions`.
- **`progression`** — BUILT (E2, S70): `quests[]`, `enemies[]`.
- **`gamedata`** — STUB today. v2 defines its build-out (§6 Layer A-lite):
  `monsters`, `skills`, `breeding`, `encounters`, `families`, later
  `items`/`shops` (E8/E9).
- **`world`** — STUB today (Layer A). v2 re-scopes it (§6): transitions/
  strip/retarget arrive with the bifurcation milestone; full vanilla-room
  round-trip (`extract.py`) stays future.
- **`build`** — BUILT: bank map enforcement, validators, manifest.

Named flags auto-allocate from the audited safe pool (EVENT_FLAGS;
32 truly-safe flags S57 + E3 SRAM banks 1-3 for campaign-scale state once
a schema exists — E3 b2).

## 4. App platform — PySide6 (decision unchanged; S72 text carried)

Chosen: **PySide6 (Qt 6)** — all project logic is already Python and
imports in-process (zero IPC); QGraphicsScene is purpose-built for
tile/map editors; packaged per-OS. Rejected: Swift (rewrites the core),
Tauri/Electron (IPC + web UI ruled out), Tkinter (proven insufficient).

Three layers, GUI on top — as built S72:

```
editor2/app  (PySide6 GUI)          ← tabs of §5
editor2/core (pure Python, NO Qt)   ← project/compiler/validators/builder/
                                      emulator/render (+ future: gamedata
                                      emitters, extract)
existing assets                     ← dwm/, tools/, simulator/, randomizer/
```

Hard rules (unchanged): project.json is truth · `core/` never imports Qt
(headless build is CI-able and Claude-workable) · deterministic compiler
(same project → byte-identical ROM) · validators cite their KEY_LESSONS/
PROJECT_COMPILER rule.

Platform/packaging — carried from S72: RGBDS **v0.6.1 pinned permanently** (user decision
S72), bundled per-OS; `builder.check_toolchain()` preflight + File → "Set RGBDS folder…";
emulator launch via `core/emulator.py` (SameBoy on macOS, OS default fallback, user command
with `{rom}` override); app never bundles the ROM (File → Locate original ROM, MD5-gated
`1ca6579…`); QUndoStack ⌘Z, ⌘B build, ⌘R run, autosave, recent projects. The S72 plan's
"PyInstaller `--windowed`, codesigned / notarized" is SUPERSEDED by S171 below.

### 4.1 Packaging, as built S171 (ROADMAP P3.17)

User (S171): "I want to have the editor be a proper app I can run with everything included
inside" — M3 Max, macOS 15.7; "as long as I can download app from github"; no Apple Developer
ID ("No I dont have it nor want it"); SameBoy inside ("Sounds good"); no example project in
the menu; an icon drawn.

- **What the app is** (`tools/package_app.py`): `DWM1 Editor.app/Contents/` = `MacOS/DWM1 Editor`
  (sh: `PYTHONHOME=Resources/python`, exec the next) + `MacOS/dwm1-python` (python-build-standalone
  CPython 3.12.16 — statically linked, system libraries only; in MacOS/ so the Dock / menu bar
  show the app) + `Resources/python` (stdlib + site-packages: PySide6 6.9.1, PyBoy 2.9.0, numpy,
  Pillow) + `Resources/rgbds` (rgbasm / rgblink / rgbfix v0.6.1, version- and library-checked) +
  `Resources/SameBoy.app` (v1.0.5, its own signature kept) + `Resources/repo` (editor2, dwm, tools,
  simulator, randomizer, extracted, disassembly, patches, dwm.tbl — compiled to .pyc) +
  `launch.py` / `build_id.txt` / `AppIcon.icns`. PySide6 is cut to the bindings the editor imports
  (QtCore / QtGui / QtWidgets / QtMultimedia / QtTest), the plugin folders it needs, and every Qt
  library those load (a closure read from the binaries — otool / readelf; the bindings of every kept
  library too — QtMultimedia's Python module imports QtNetwork's): 654 → 184 MB on Linux.
  PyBoy's 64 MB of generated C sources go. No ROM, no documentation/, no examples/.
- **Why not PyInstaller:** the editor starts its own scripts as separate Python processes with
  `sys.executable` (the Playback / storyboard game `core/playback_server.py`, the ROM checker
  `tools/validate_custom_data.py`, the Balance anchor) and loads tools/*.py by path; in a
  PyInstaller app `sys.executable` is the app — each would open a second editor. A real Python
  inside keeps all of them unchanged.
- **Read-only app, writable workspace** (`editor2/packaging/launch.py`,
  `editor2/app/appmode.py`): the app's files never change (a signed bundle; macOS may run a
  downloaded app from a read-only translocated path). `launch.py` makes
  `~/Library/Application Support/DWM1 Editor/runtime/<build id>/` — a symbolic link for each
  entry of Resources/repo (re-pointed when the app moved) + `data` → `<data>/data`, a real folder
  — and runs `editor2.app` from there, so every `REPO` / `repo_root` computed from `__file__`
  is the workspace and `data/DWM-original.gbc` works as in a checkout (tools that `resolve()`
  `__file__` would leave it: `validate_custom_data.py` now uses `abspath`). Older builds'
  workspaces are removed (links only). The build writes nothing into the tree (PROJECT_COMPILER
  §3 S171). The Balance tab's anchor-build button is a checkout's tool (hidden in the app).
- **The ROM:** never in the app. First start: a message, then File → Locate original ROM (MD5
  `1ca6579…`); `appmode.adopt_rom` copies it to `<data>/data/`. A ROM a checkout was shown
  (QSettings `rom/path`, shared with the app) is taken by itself (`appmode.ensure_rom`).
- **Environment** (set by launch.py; absent in a checkout): `DWM_APP=1`, `DWM_APP_RESOURCES`,
  `DWM_APP_DATA`, `DWM_RGBDS_DIR` (searched after the "Set RGBDS folder" one), `DWM_SAMEBOY`
  (`emulator.default_command` starts it first: `open -a <SameBoy.app> <rom>`), `PYTHONPATH` = the
  workspace (the helper processes). Opened from the Finder, the app's output goes to
  `<data>/logs/editor.log` (the run before: `editor.log.1`).
- **Self-check** (`launch.py --selftest`, `editor2/packaging/selftest.py`): the app's RGBDS is the
  one found and is v0.6.1; the original ROM assembled from the app's own clean disassembly by
  that RGBDS = `1ca6579…`; the example project builds to `test_compiler`'s `REFERENCE_MD5`; nothing
  written into the app; QtMultimedia loads; MainWindow opens the example, every tab shown, no
  stray window; a playback-server process opens the ROM in PyBoy; Play = the app's SameBoy (macOS).
  Run in a temporary data folder. Measured S171 on the Linux build of the same layout, with no
  system Python / RGBDS on PATH and a failing `make` first on PATH: ALL PASSED in 12 s, make never
  called; then as a NON-ROOT user with the app read-only (root ignores file modes — the first
  such run FAILED: `shutil.copy` carried the app's read-only mode into the build's temporary
  folder and the overlay could not replace a file; now `copyfile` there, for File → New
  project's template and for Playback's ROM copy): ALL PASSED, no file of the app changed; the
  app started on the user's project and their ROM (taken from the shared settings) ran 25 s
  without an error in its log; the user's project built with the app's Python and RGBDS =
  `e0acf026…` (patched) — the checkout's build of it.
- **Getting it:** `.github/workflows/editor-app.yml` (macos-15, Apple Silicon — S171 r2: the first push hit "The configuration 'macos-14-arm64-us-default' is not supported": GitHub retired the macos-14 image 2026-11-02): RGBDS 0.6.1 built
  from source (brew bison; rgbasm / rgblink / rgbfix only, cached), `package_app.py --selftest`,
  the zip as an artifact and as the pre-release **editor-latest** (remade by every push to master;
  a tag `app-…` makes its own release). Or on the Mac: `python3 tools/package_app.py`.
- **Signing:** ad hoc (`codesign --sign -` on the interpreter and the bundle, not `--deep`). An app
  built on the Mac that runs it opens directly; a downloaded one needs, once,
  `xattr -cr "/Applications/DWM1 Editor.app"` (or Privacy & Security → Open Anyway) — help
  00_start "The app".
- **Not verified on a Mac by Claude** (no macOS in the session): the workflow's self-check is the
  first run on macOS; the Dock name / icon, the first-start ROM prompt and SameBoy from the app
  are the user's test.

---

## 5. THE UI — shell + tabs (NEW in v2; the product spec)

Design stance: the author thinks in **game objects** (this room, this
monster, this quest), not in banks. Every tab edits project.json objects;
the compiler owns the ROM mapping; the manifest (§8) closes the loop when
something breaks. Nothing in this section invents engine behavior — every
surface is backed by a decoded format or a built pipeline, cited inline.
Where a surface needs backend work that doesn't exist yet, it carries a
gap tag **[G-x]** resolved in §9.

### 5.0 Shell

*(As built S93: `editor2/app/main.py` — the tab strip below with Rooms
live and every other tab a stub naming its ROADMAP box; toolbar Open /
Save ⌘S / Undo / Redo / Build ⌘B (saves first) / Play ⌘R / Validate;
Build-log + History docks; `editor2/app/session.py` = one Session per
project: Document + live renderer + QUndoStack + change signals.)*

- **Project window**: top-level tab strip (Rooms · Gates · Monsters ·
  Skills · Breeding · Encounters · Music · Progression & Flags · World ·
  Balance · Build & Play). Global toolbar: Build (⌘B), Play (⌘R →
  SameBoy), Preview (embedded PyBoy [G-E]), Validate.
- **Build-log dock** (built S72) + **Validator panel**: every failure is a
  clickable item that navigates to the offending object/field (rule
  catalog: PROJECT_COMPILER §10 + S76 coherence sets + S77 validations +
  S74 skill invariants).
- **Manifest viewer**: symbol→addr, per-bank budget bars (used/free vs
  the PROJECT_STATE allocation), flag map, content hash (§8).
- **Search everywhere** (⌘K): rooms, NPCs, dialogue text, flags,
  monsters, skills, songs by name/id.
- Cross-navigation is a first-class rule: anywhere an id appears (a flag
  in a script, a monster in a pool, a song in a room) it is a link.
- **The window (S169; user: "clicking on a different tab resizes the window and I have to make it
  fullscreen again every time"):** the tab strip is `editor2/app/page_tabs.py` `PageTabs` — the tab
  row scrolls (`setUsesScrollButtons(True)`: the macOS style defaults to NO arrows, so 23 tabs asked
  for 1,669 px), and every page sits in its own `PageScroll` (a QScrollArea, NOT `widgetResizable`:
  the page is resized by hand to the viewport, never below its `minimumSizeHint` — a resizable area
  asks a word-wrapping page for its height-for-width, i.e. its PREFERRED height, and scrolled pages that
  fit). `widget(i)` / `currentWidget()` / `indexOf(page)` / `setCurrentWidget(page)` answer with the
  PAGE (`wrapper(i)` = the scroll area), so no caller changed. The window's minimum went from 1,530 ×
  911 (1,696 wide on macOS; 1,670 after the World tab was shown) to 412 × 273 on the user's project;
  measured offscreen: 23 tab switches at 1,440 × 800 leave the window at 1,440 × 800. The window's
  geometry (size, place, maximized / full screen) + the docks are saved at close and restored at start
  (QSettings `window/geometry` / `window/state`; the docks / tool bar have object names). Three long
  one-line labels (Music ×2, Services) wrap, the World tab's legend + count moved to their own row
  (World 1,666 → 991 px). KEY_LESSONS "S169 — a tab widget is as big as its biggest page".
- **Start-up and tabs made on first need (S171; user: "when I open editor its a bit slow at
  first"):** measured on the user's project, the window appeared only after all 23 tabs were
  built — `open_project` 6.6 s (Breeding 3.3 s: its analysis of 224 species; Skills 0.8, Text
  0.7, Arena 0.6, Monsters 0.6, Rooms 0.5 …). Now `main()` shows the window first and opens the
  last project 50 ms later (`MainWindow(defer_open=True)`, a wait cursor + "Opening …" in the
  status bar); every tab but Rooms / Build & Play / Help is added with `PageTabs.addLazyTab(factory)`
  and made the first time it is shown (`currentChanged`, connected before MainWindow's own slots)
  or named — `MainWindow.__getattr__` makes `self.monsters_tab` … on first access, so every
  caller (navigate_to, the tests) works unchanged; `built_tab(name)` answers without making it
  (shutdown / flush / mute paths); the factories carry the tabs' signal wiring (the Capacity tab
  connects the status-bar meter when it is made). `PageTabs.clear()` (a re-open) never makes a
  page while the tabs go (it did: the current index walked across them). `open_project` 6.6 s →
  0.28 s; a tab's first show costs what its construction cost before. Known, NOT changed: the
  Balance tab's first show still holds the window ≈ 2-4 s (its `story.populate` fingerprints
  every fight in the GUI thread after the background read; the same on S170). **FIXED S172:**
  `balance_tab.peek_ctx` — what the project's cache already knows (every timeline fight, the
  extras, the dives of their gates, the step kits) is worked out in the load task right after
  `load_ctx` (`Ctx.peek`); `_peek_cache` copies it once, the old GUI-thread walk stays as the
  fallback. Measured offscreen on the user's project (a 10 ms heartbeat): the longest GUI stall
  3.7 s → 0.16 s; a seeded cache gives the same rows both ways.
- **No stray windows (S171; user: "when I change tabs a random empty window pops up that never
  loads, and I have to close it", screenshot over the Arena tab):** measured offscreen on the
  user's project — `ClassArenaBox.show_class` twice in one event-loop turn (a quick change of
  class, the refresh after an edit) left the first "opens when" `FlagTerms` as a TOP-LEVEL
  window. `QLayout.addWidget` into a shown page queues `_q_showIfNotHidden` on the child;
  `setParent(None)` hides it but clears its "explicitly hidden" mark, so the queued call shows
  the now parentless widget — as a window. The Encounters room-battle list and the Skills tab's
  parameter rows did the same. Fix: `qt_safe.discard(w)` (hide FIRST, unparent, deleteLater) at
  the three sites; the app's `main()` installs `qt_safe.StrayWindowGuard` (a parentless plain
  widget about to be shown as a window is kept off screen — `WA_DontShowOnScreen` during its Show
  event, hidden next turn — and named in the Build log); test_app `s171_app_window` (the Arena
  race, negative: the old unparenting → 5 FlagTerms windows; a static check that every
  `setParent(None)` in editor2/app follows a `hide()`). KEY_LESSONS "S171 — setParent(None)
  without hide()".

**Game text (S127 r3, user: "Use game text box previews. … make that default for all text
entries in editor this is like the fifth time this comes up").** Every field whose words end up
in one of the game's text boxes is edited box by box BESIDE the game's own picture of that box
(ROM font, the speaker label, 16 / 18 cells, two lines a box), with Fit / Fit all and a refusal
while a box does not fit: `talk_editor.BoxList` (with the speaker / voice row) or
`GameTextField` (an optional text, no speaker row). Never a plain text edit; text shown in other
windows (library descriptions, SKIL texts, battle messages, a medal reward line) shows the
game's picture next to the field. test_app `s127r3_game_text_rule` lists the allowed
`QPlainTextEdit`s (logs, read-only views, the box editor's own field, the Services tab's line
editor that draws its boxes) and fails on any other.

### 5.C Capacity meters (v2.1 principle — user spec S90 #4)

**No invisible ceilings.** Every panel shows its meter, sourced from the
machine-readable **CAPACITIES reference** [G-M] (every known ceiling
with its evidence; every unknown one as a measurement box):
- Rooms: free mapIDs (~128 practical, `$6B..$EA`); per-room screens
  (engine 16 = 4×4; S145: custom rooms take 16 too — the S91 "custom schema 8" was never
  enforced, DOC_AUDIT S145); per
  screen-state NPCs (hard 8 + the distinct-sprite-sheet VRAM budget —
  measured S91; capacities.json).
- Palettes: 4 BG groups per room; the tile picker GREYS OUT tiles whose
  colours don't fit the remaining groups, and BADGES animated tiles
  (S99: the teal corner on metatiles using a slot the room's animation
  changes — per room, from the census; the old fixed 77/78 registry of
  build_combined_tileset is legacy).
- Banks: manifest budget bars per bank (built); bank-$60 spill state.
- Flags: safe-pool remaining; SRAM banks 1-3 once b2 lands.
- Species: custom slots used / 32. Quest EIDs used / tail. Songs / 95.
- Text/scripts: per-bank budget (numbers = E6, a G-M measurement box).

**As built S145 (ROADMAP ARC CAP4d — the Capacity page; USER-CONFIRMED 2026-10-12 17:16 ("Confirm everything works"); user: the tab +
two meters "Sounds good", rows in words with the fullest room by name and the banks only with
Show technical ids "Perfect").** One report (`editor2/core/capacity.py`, PROJECT_COMPILER §2.53)
measured off the UI thread after each edit:
- **The status bar: two meters** — *ROM space* (the bytes of banks $60 / $64 / $67 / $6C + the
  128 new banks your rooms, texts, screens, tilesets and animated tiles use, of 2.06 MB) and
  *rooms N / ≈M* (M = where bank $71's per-room tables are full, 15 B a room — ≈950), + ⚠ n
  (project-wide limits ≥ 80 %). A click opens the Capacity tab. The six per-bank bars of
  S96-S139 are gone: since the 4 MB arc a full $60 / $64 / $67 / $6C is normal (they spill).
- **The Capacity tab** (before Build & Play): the summary (ROM space, rooms, "about N more rooms
  like your average one" and what decides it); rows by group (Space · Rooms · Text and story ·
  Gates, battles and monsters · Music): *Used* (green / amber / red), *The fullest* (the room /
  screen by name for per-room limits: screens of 16, people of 8, exits of 17, a room's block of
  one place bank, its animations of one bank, animation groups of 32), *When it is full*;
  double-click → the room on the Rooms tab or the tab that edits the row; View → Show technical
  ids adds the Technical column + every bank's bytes. A room or screen using all of ITS OWN
  allowance shows "all used" in amber and is not a warning.
- **Found while counting** (measured): the per-region step-counter area — every screen of a
  custom room has a counter byte, 640 a region, five screens a room on average (CAP5).

### 5.1 Rooms tab (the centerpiece)

Left: room browser (custom rooms; vanilla rooms read-only until Layer A
items land — vanilla render already proven, `render_rooms.py`, all 107).
Center: **canvas**. Right: inspector sub-tabs.

**Canvas (user spec, S90):**
- Displays **one screen at native GBC size** (20×18 tiles, 160×144) at
  zoom 1-3× (zoom built S72). Multi-screen rooms scroll/page between
  screens, with **explicit screen boundaries** and a **mini-map strip**
  (the room's screen grid, current screen highlighted) so it is always
  obvious what constitutes THE room vs the screen in view. Backing:
  screens-per-room from project.json; scroll-boundary system decoded
  (ROOM_DATA_FORMAT "Scroll Boundary System"); custom multi-screen scroll
  proven in-game (v28).
- **Room-state switcher** (user spec: "room state switching"): a state
  dropdown/stepper bound to the room's **step counter** — the engine's
  primary room-variant mechanism (ROOM_DATA_FORMAT §"Room State System":
  per-state tile layout + NPC set + exit set, counter×6 indexing; script
  control via opcode $12 + WriteRAM; custom-room counters live in the
  compiler region, base `$DE74`). The canvas renders the SELECTED state;
  NPC/exit overlays follow it. Authoring: rooms gain a first-class
  `states[]` list in the schema [G-G]; state 0 is the default.
- **Layers/overlays** (toggleable): tiles · attrs/palette-slots · NPC
  markers (thumbnails once the sprite catalog lands [G-B]) · door/exit/
  examine/step markers (S98) · encounter badge · walkability (seeded from the decoded tile
  behavior classes, GATE_GENERATION §5.1).
- **Tile paint**: pick from the room's tileset strip; rectangle/fill;
  undo via QUndoStack. Requires layout emission behind project.json
  [G-A] (today bank $64 is tool-owned).

**As built S93 (P3.3, canvas v1):** everything in the canvas spec above
except NPC drag (P3.5) exists: `editor2/app/rooms/` = `tab.py` (browser +
mini-map | tools / state bar / banner / canvas / status | picker /
palettes / inspector), `canvas.py` (QGraphicsView, pixel-exact, tools
pencil/rect/fill/eyedrop/select, tile OR palette-slot brush, layers
grid/palette-slots/walkability/markers with the S91 sprite crops, one
QUndoCommand per stroke), `tile_picker.py` (flat 16/row, threshold =
wall boundary), `palette_panel.py` (idx1/idx3 locked), `minimap.py`
(4×2, thumbnails, add/remove screen), `inspector.py`, `commands.py`
(PaintCells / AddState / RemoveState / LocalizeLayout / SetStateLayout /
AddScreen / RemoveScreen / SetPaletteColor / SetRoomField). The canvas
renders from `editor2/core/render_project.py` (live, no build; validated
pixel-identical to `render.py` on the example project — the §7 Tier-1
rule) over `editor2/core/document.py` (byte-exact load/save + the
mutations). Zoom is 1-6×. Two engine facts the UI surfaces rather than
hides: palette-slot (attr) grids are per SCREEN, not per state
(CustomAttrCheck keys on mapID + screen; KEY_LESSONS S93), and screen>0
attrs come from the per-screen attr map (S94; the S93 `base_entry+2`
stride is gone) — the inspector names the grid in effect. Acceptance:
`editor2/tests/test_canvas.py --rom` (ROADMAP P3.3).

**As built S94 (canvas v2 — user direction "not POC, real romhacking"):**
the room model is now two columns — **Vanilla rooms** (98, named via
`dwm/map_names.py`, all 211 screens rendered live, read-only; **Make
editable** clones one into the project after a confirmation: extract_room +
every screen's layout localized, so it is paintable at once) and **Custom
rooms** (New = blank room on a vanilla tileset; Copy = own layout copies;
Rename (`name` field, `id` stable); Delete). File → New project starts from
`editor2/templates/blank-project`. The unit of editing is the **player-sized
cell**: a METATILE = 4 subtiles + palette slot; the picker offers the
metatiles *found in this room* plus the author's own (`custom._editor.
metatiles`, built in the metatile editor — the only subtile-level surface).
**Select (V) is the default tool** (cell or marker, yellow selection
outline); paint/rect/fill/eyedrop work on cells; **Walkability mode (W)**
shows red/green cells and a click flips one cell by swapping its
bottom-right subtile (the one the engine samples — ROOM_DATA_FORMAT S94) for
a cross-threshold twin, copying the vanilla tileset into the project first
(`assets/<id>.2bpp`, bank $67). Mini-map is the engine's 4×4 grid. Structural
edits are whole-document SnapshotCommands (exact undo incl. asset files).
Engine/compiler foundation for this (same session): per-(screen, STATE)
attr + palette tables in the vanilla format (`CustomAttrCheck`/`CustomPalCheck`
rewrite — clones render every screen's and every state's own attr and
palette), compiler-owned ROM0 `$26DD` rows for `$6B-$6F` (records for every
room), 4×4 schema.

**S94b additions (same session — user: "next logical step = functional gate
redirects so you can test a room by hooking into an existing entrance";
"rooms have multiple versions, e.g. the servant boss room on fire or clear —
the editor must display that"):**
- **Room states are first-class for vanilla rooms too.** The state bar
  browses every VALID vanilla step ("vanilla state i of n", valid = the S91
  prefix filter now in `editor2/core/vanilla.py`); a clone carries ALL of
  them as `states[]` with per-state layout / attr / palette items and the
  cloned scripts rewired to the room's own `wCustomStep_<rid>_S<k>` counters.
  A vanilla room's variants are one mapID with N steps (flag → script →
  counter), NOT duplicate rooms; the only by-name duplicates in the table
  are the five "Castle: Chest Room (variant)" ids. (S143: those five + `$20-$22` are the
  CASTLE's room data under unused ids — bank $0B `RoomSub_Castle_cont`; the editor names
  them "Castle (unused copy 1-8)", `core/place_names.py` VANILLA_OVERRIDES.)
- **Entrances.** Inspector group "Entrances — how the player gets here"
  lists the vanilla doors routed into the room and offers **"Route a vanilla
  door here…"** (`rooms/redirect_dialog.py`: room → screen → door with a
  preview of both ends, wall warning on the arrival cell). In the vanilla
  view, selecting an exit marker offers "Route this door into a custom
  room…". Data: `custom.entrance_redirects[]` (PROJECT_COMPILER §2.12); the
  compiler re-points that one door in every vanilla state and leaves the
  other doors of the screen alone. Markers: magenta `R` = redirected vanilla
  door, green `IN` = arrival cell. This is the in-game test route for any
  custom room: route the GreatTree 2F Library door (the dialog's default)
  to it, Build, walk through.
- User-reported fixes: palette double-click on a borrowed palette now
  offers to copy it into the project (or clone the vanilla room) and opens
  the colour picker; labels no longer grow the window off-screen; NPC
  thumbnails have the throne-room floor knocked out.

**S95 additions (user feedback on S94b):**
- **The picker's first section is the room's VOCABULARY, and it never
  shrinks**: every metatile on any screen/state of the room plus everything
  its vanilla source room uses. Painting over a tile does not remove it
  (user: "otherwise I cannot use them again"). The vocabulary's sheet slots
  are protected from reuse by twins/imports.
- **Borrow tiles from another room** ("Borrow tiles from:" combo): that
  room's vocabulary drawn with THIS room's palettes. Same tileset → click =
  brush; different tileset → click imports the 4 subtiles into the room's
  project-owned tileset (free slots; bottom-right subtile keeps its
  wall/walkable side) and the result joins "My metatiles". The import
  reports the free-slot budget when it cannot fit.
- Old projects (no `record` on `$6B-$6D`) migrate on open, logged.
- **Palettes per screen/state**: "palette here" combo in Screen & state
  (`states[n].palette` / new `screens[k].palette`); both palette combos
  offer "copy from vanilla $xx <room>" (the room's derived palette becomes
  an editable project palette). A new screen inherits the palette on
  display — the servant-clone "second screen went back to burning" bug.
- **Exits from custom rooms (minimal P3.7 seed)**: Select a cell → "Add
  exit at this cell…" (destination custom/vanilla room → screen → arrival
  cell, previews, wall warning; edge cells are push exits) / select an exit
  marker → "Delete this exit". PyBoy-verified. What is still missing for a
  real routing system: one door object showing BOTH ends (and generating
  the return exit), drag-to-place, and the world graph — P3.7.
- The borrowed-tiles section lives in its own "Borrow" tab.

**S96 additions (user: "finish out the rooms stuff" — group A, tiles &
tilesets; built S96, USER-CONFIRMED 2026-09-25 ("Everything works")):**
- **Tileset tab (P3.3c)** beside "This room" / "Borrow": the room sheet's 128
  slots with status colours (placed / my metatiles / vocabulary / released /
  animated / free), a red dot where the graphic differs from the sheet it was
  copied from, the collision threshold as a step line, hover = users, click =
  highlight on the canvas; per-side free counts in the tab title, the picker
  header and every import error; **"Release unused vocabulary"** (persisted,
  undoable) lets imports/twins take the source room's unplaced slots, and
  "This room" marks affected metatiles (orange = may change, red = changed).
  The vocabulary is now DERIVED (source room tiles when the room still draws
  with that room's sheet), not registered by the GUI.
- **Change tileset** (inspector "Change…"): another vanilla room's sheet, a
  project sheet, or a new blank sheet; New room can start with a blank
  sheet. Screens keep tile numbers.
- **Import art tab** (top level, user spec: "import PNG, move the grid until
  I am happy, block out what I don't want"): panels detected per rip with
  their own grid offsets, nudge / Auto-align, Mask, Wall (same tile
  everywhere), Panel and Key-colour tools, palette fit under the engine rule
  (4 slots × 2 free colours; "keep" per slot), "Show as GBC" overlay, budget
  line, Add to My metatiles / Stamp onto the room with spill onto new
  screens. A whole DWM2 town (Pei) = one import, 87 slots, 6 screens.
- **Metatile palettes per subtile** (`pal` int or list of 4): painting a
  vanilla cell that mixes slots no longer flattens it.
- **Space meters** for banks $60/$64/$67/$71 in the status bar (§5.C). (S145: ROM space + rooms,
  and the Capacity tab — §5.C "As built S145".)
- **Make editable works on every vanilla room** (98/98, all screens and
  states pixel-identical, clones compile) after fixing the extractor's script
  bank, the opcode arity table (BANK04_SCRIPT_ENGINE "Parameter counts"), the
  4×4 attr lookup and per-screen palettes.
- **Own colour 1 (user S96, second round: "can definitely feel the colour
  loss … extra colour would be good"):** `FreeColor1Hook` (engine, bank $17)
  lets a custom room's palette keep its own colour 1 in slots 0-3 — three
  colours of the author's own per slot (colour 3 stays black). Opt-in per
  palette (`free_color1`): the Import art tab ticks "Own colour 1" by default
  (Pei fits 1417/1440 subtiles exactly vs 632 with the cream fold); the
  palette panel has an "own colour 1" checkbox and unlocks colour 1.
  Round 4 (USER-CONFIRMED 2026-09-25 ("Everything works"), SameBoy): survives the field menu and battles
  (per-slot marker kept in the buffer; menu-open wipe forced cream in
  hardware by bank $73 `MenuOpenFreePal`).
- **Right panel QOL (user S96):** Metatiles / BG palettes / Room inspector
  are foldable sections (▼/▶, state remembered) in a vertical splitter;
  palettes show slots 0-3 unless "show system 4-7" is ticked.
- **Walkability is the author's (user S96 round 3: "let me do the
  walkability, there are many tricks to make a non-wall inaccessible to
  thin out budget"):** the import only binds cells marked with the Wall tool
  (bottom-right subtile below the threshold); every other graphic takes any
  free slot, walkable side first — no twins spent. "Unmarked cells must be
  walkable" restores the strict placement. "New room…" next to the target
  combo creates a blank-tileset room for the art when a room's sheet is full.
- **Editor revision** (`editor2.EDITOR_REVISION`) in the window title and the
  build log on open — a stale or half-applied checkout shows at a glance.
- **Import list:** every PNG opened stays in the project with its panels,
  masks and walls; "Open PNG…" adds another, the image combo switches,
  "Remove" drops one from the list (undoable).

**S97 additions (user: "all of group B" — P3.5a state rules + P3.5 NPC
inspector; USER-CONFIRMED 2026-09-26):**
- **State rules** (inspector group "State rules — which state shows when",
  `rooms/rules_panel.py`): an ordered room-level list "state n ← flag A set
  AND flag B clear […]" with Add / Edit / Remove / ▲▼, an **Otherwise**
  combo (keep what scripts set | force a state), and a rule dialog with a
  flag picker (project flags, well-known vanilla story flags, any number)
  and **New named flag…** (auto-allocated, pool meter). Engine-backed
  (bank $60 entry 8, run at every custom (re)load — PROJECT_COMPILER
  §2.13), so a custom room's version survives save/reload. The canvas shows
  "State shown when: …" under the state bar for the state on screen.
- **NPC inspector** (`rooms/npc_panel.py`; select an NPC marker): sprite
  picker over the S91 catalog (normal ids; "show all" for fragments/empty),
  facing, **behaviour** (the 13 measured routines, named, with the measured
  description; ROOM_DATA_FORMAT "NPC behaviour types"), **hidden** (type bit
  6), talk script (any script of the room, or **New talk text…** /
  **Edit text…** for plain talk scripts — pages auto-wrapped at 18 cells,
  charmap-checked preview; the WYSIWYG editor is P3.6), **in states**
  checkboxes (the same NPC across the screen's states), Delete. **Add NPC
  here…** on a selected cell (8-per-state cap enforced). **Drag an NPC** on
  the canvas to move it. The selected NPC's walk path is drawn (dots red on
  walls / off-screen — walkers never test tiles); every NPC shows a facing
  tick. Vanilla NPCs show the same form read-only (learn what a vanilla NPC
  does by clicking it). Cloned raw entries become typed entries with the
  same bytes on the first edit.
- Selection/NPC panels reset on every room/screen/state change (they used
  to keep a stale selection).

**S97 round 2 (user test of r1; USER-CONFIRMED 2026-09-26):**
- **Talk text per box** (`rooms/talk_editor.py`, replaces the r1 page box):
  one editor per text box (Enter = the box's second line), ▲▼ / ✕ / **Fit**
  per box, **+ Add box**, **Fit all**. Beside each box: the box exactly as
  the game draws it — frame, "*:" on box 1, the ROM font (bank $4F $4010) —
  with the word that crosses an edge in red, the lost cells / a scrolled
  third line in a red strip under the box, and "line n: used/max cells".
  OK is disabled until every box fits. Limits are the measured ones
  (TEXT_SYSTEM "Text boxes": 16 on box 1 line 1, 18 elsewhere, 2 lines).
  Saved as one `boxes` dialogue entry; older `text`/`lines` talk pages open
  converted into boxes.
- **Right panel**: NPC is its own foldable section under Room / screen /
  selection (hint text when nothing is selected). Every launch opens with
  **only Metatiles expanded** (BG palettes, Room / screen / selection and
  NPC folded — not remembered between launches); selecting an NPC marker
  opens the NPC section.
- **Rule dialog**: "New named flag…" puts the flag into the selected
  condition (or a new one) as a real list item in every flag list.
  (S97: nothing in the editor set a flag — S98 talk scripts do.)

**S98 additions (user: "Let's finish room work" = group C, P3.7; built
S98 — doors USER-CONFIRMED 2026-09-26 after rounds 2/3 below; talk / flags /
spots in game NOT yet user-tested):**
- **Doors — r1, SUPERSEDED by "S98 r2" below** (`rooms/door_dialog.py`, `rooms/object_panels.py`,
  `core/doors.py`): select a cell → **Add door here…** → pick the other
  room (any custom or vanilla room), screen and cell on a clickable preview
  (vanilla doors listed; warnings for edge-vs-scroll, occupied cells and
  unwalkable arrivals block OK). The editor writes BOTH ends (exit rows /
  an entrance redirect sharing a `door` id; vanilla double doors get
  `twin_of` rows) with the MEASURED arrivals — vanilla partner bytes, else
  on the cell (S98 r2: always on the door cell — the user's choice; r1 stepped
  out below interior doors) (ROOM_DATA_FORMAT
  "Arrival and edge rules"). Canvas: teal **D** markers, the arrival cell
  drawn as a dashed green box; drag either end to move it (the partner's
  arrival follows). Door panel: this end / leads to / arrive there / arrive
  here, **in states** checkboxes, **Go to the other end**, **Re-aim
  arrivals**, **Delete door (both ends)**. Deleting a room removes its
  doors.
- **One-way teleport** (rare, under **More ▾**): an exit row with no
  partner; red **→** marker, panel with destination, states, go, delete.
  The inspector's "Doors & entrances" group lists doors and one-way
  redirects (One-way from a vanilla door… / Show / Remove).
- **Examine spots / step-on triggers** (**Add examine spot here…**, More ▾
  → **Step-on trigger here…**): yellow **X** / pink **T** markers, spot
  panel with facing (any / down / left / up / right; examine only), script
  (New talk… / Edit talk…) and states. The legacy "spawn" shows as **X!**
  with a note (script 0 = the entry script). New rooms no longer get a
  spawn marker.
- **Talk editor with actions** (`rooms/talk_editor.py` TalkDialog): the
  per-box text, an **Ask YES/NO** checkbox, and tabs **Afterwards** or
  **If YES / If NO**, each with *Say something* (boxes), *Turn flags ON*,
  *Turn flags OFF* (project flags, vanilla story flags, New named flag…)
  and *Then move the player* (room / screen / x / y). Saved as a `talk`
  script (PROJECT_COMPILER §2.14). Used by NPCs and spots alike — this is
  how an NPC sets a flag for a state rule.
- **World tab** (§5.8 v0).
- Canvas letter markers have dark backgrounds for contrast.
- **S98 r2 — doors are OBJECTS (user: "click on a cell, then click 'add
  door', then obviously the door should appear on that cell. Then you
  doubleclick on the door to set its params … it should NOT need coordinate
  adjustment in the room you placed it … namable and connected to another
  door object"):** select a cell → **+ Door (D)** on the tool bar (next to
  Select) or "Add door here" → the door appears on the cell, **unconnected**
  (orange **D?**, its name drawn above it). **Double-click** it → door
  dialog: **Name**, **Connected to** = a searchable list of door objects —
  your doors in every room (with what each is connected to now) and every
  vanilla door by room (double doors folded) — with a preview of the chosen
  door and both arrivals; the door's own cell is never asked for (drag it
  to move). Links are two-way; connecting to a door that is already linked
  frees its old partner (the dialog says so); **Delete door** removes only
  this door (the partner stays, unconnected); **Disconnect**. In a vanilla
  room, double-clicking a vanilla door opens the same dialog (connect it
  to one of your doors). Rect / Fill are off the tool bar (R / F keys still
  work). The S98 r1 "Door tool" and pick-the-other-end-by-coordinates dialog
  are gone; `DoorDialog` remains only for one-way teleports.
- **S128 r3 — double-click ANY exit sets both ends** (user: "When I double click on an
  exit or entry, it should bring up a window that can set both ends"): a plain exit of
  your room (a copied game room's own exits, a one-way teleport) opens DoorPropsDialog
  as *Exit — connect both ends* (`exit:<room>:<screen>:<x>:<y>`,
  `Document.plain_exit_end`); its list adds **Your rooms' exits** (also when connecting a
  game door from a game-room view). OK → `Document.connect_ends`: a plain exit becomes a
  door object (`exit_to_door`), a double exit's second cell carries `twin_of` and follows
  link / unlink / move / delete; the canvas draws it as a door ("second cell of door …").
  test_app `s128_arena` (the lobby copy's bottom exit ↔ GreatTree's arena door).
- **S98 r2 — Walk button = walkability mode** (user: "Why can I no longer
  change walkability by clicking walk button and click on a tile?"): the
  tool-bar **Walk** toggle was only the overlay; it now switches to the
  Walkability tool (W) and back to Select, and the two stay in step. A
  refused flip (e.g. no free tileset slot for the twin subtile) now says
  why — it failed SILENTLY since S95 (the op's error is caught inside
  SnapshotCommand; `_flip_walk`'s `except RuntimeError` was dead code).
- **S98 r2 — tilesets are not shared by default** (user: "when I make a
  custom room it should STOP sharing tilesets by default, no?"): **Copy**
  of a room with a project tileset gives the copy its OWN sheet
  (`ts_<room>`, same bytes, metatiles carried). A room that still shares a
  project sheet (older projects, or "A tileset in this project" chosen on
  purpose) is flagged in the Tileset tab ("SHARED with: …") with **Give
  this room its own copy**; Change tileset gains **Own copy of the current
  tileset** (its metatiles filtered to the ones this room uses). Borrowing
  a VANILLA sheet shares nothing (read-only; copied on the first edit, one
  copy per room as before).
- **S98 r2 — walkable side full → "move the split down" (user: "make that
  an option")**: flipping a wall cell walkable when every walkable slot is
  used but the wall side has room asks first; Yes = slot thr−1 becomes the
  first walkable slot (its wall graphic, if placed, moves to a free wall
  slot; layouts and metatiles are remapped; the screen looks identical),
  every room on the sheet gets the new threshold; No = nothing changes. The
  refusal message names the rooms a shared sheet is shared with.
- **S98 r2 — Purge buttons** (user: "there needs to be a good way to purge
  unused tiles, like a button … purge unused own and purge unused
  borrowed"): Tileset tab **Purge unused borrowed (n) — frees x walkable /
  y wall** and **Purge unused own (n) — …**. A metatile is UNUSED when its
  four subtiles are placed in no cell of any screen/state of the rooms on
  the sheet; BORROWED = brought in through Borrow (`src: borrowed`, older
  ones recognised by their '<Room> [a, b, c, d]' name), OWN = everything
  else (made here, PNG imports). One undo step each. (User project: 15
  unplaced borrowed metatiles held 30 walkable + 13 wall slots of $6B's
  sheet — deleting tiles from the canvas never removed them.)
- **S98 r2 — dead edge doors refused** (user: "I walk onto door but nothing
  happens"): a door (or a dragged door / exit) on an x=0/9 or y=0 cell whose
  edge borders another screen of the room is REFUSED with the reason and the
  cell one step in (the r1 dialog refused these; the place-first flow had
  lost the check). Existing ones draw as a red **D!** ("NEVER FIRES"). The
  user's DoorToVillage at Cities_FOUNT (9,3) (screen 1 to the right) was one;
  moved to (8,3) it works both ways in PyBoy.
- **S98 r2 — arrive ON the door** (user: "arriving on the other side puts you
  half a tile down, instead of ON TOP OF the door"): custom doors arrive on
  the partner door cell; existing rows migrate on open. PyBoy on the user's
  project: Cities (8,3) → $6B on (7,2); step off, back on → Cities on (8,3).
  **S98 r3** (user: "I still arrive half a tile below the door … You arrive on
  tile fully always"): vanilla-door arrivals too (no vanilla $88 bytes);
  PyBoy now checks the PIXEL position (y mod 16 = 8), not only the cell —
  r2 only checked the cell, which hides a half-cell offset.
  `EDITOR_REVISION` = 'S98r3'.
- **S98 r2 — + Examine (X)** on the tool bar next to + Door (user: "Why is
  examine spot not a button?"); double-clicking an NPC or a spot opens its
  talk editor.

**S99 additions — animated tiles (P3.3e; user: "indicate currently animated
tiles (in vanilla)", "Can preview animation (maybe button or something so it
doesnt take up right hand side room unless used)", "Clones SHOULD get source
animation … Also yes migrate", borrowing "fine as long as it's clear whats
happening"; built S99, NOT yet user-tested):**
- **Canvas "Anim" layer** (tool-bar toggle, on by default): the border of
  every area of tiles the room's animation changes in game is drawn as a
  bright dashed line on a dark underlay (reads on water / lava / any art) —
  vanilla rooms show their OWN animation (the census; inert handlers such as
  Secret Passage show none), custom rooms their `animation` setting.
- **▶ Play** on the screen/state row (always visible; takes no panel space):
  replays the census schedule (`editor2/core/animation.py` `Player`) on the
  canvas at game speed (59.73 frames/s); ■ Stop restores the still screen.
  The schedule is the measured game behaviour — test_canvas v6 --rom asserts
  PyBoy VRAM == the schedule's prediction after 300 frames.
- **Inspector "animated tiles"** row: None / Same as source room ($XX name:
  what it does) / Borrow $XX name — effect (every vanilla room with a visible
  animation), plus one line saying which slots change, and — when the chosen
  room's sheet is not this room's — that whatever graphic sits in those slots
  HERE moves instead. Vanilla view: read-only "animates: …" + where the
  hidden second frames are. One undo step (SnapshotCommand).
- **Tileset tab**: animated slots teal (dashed = a hidden second frame: never
  place it), summary "animated here: N slot(s) — …" + slots protected for
  OTHER rooms sharing the sheet; the picker marks metatiles containing an
  animated slot with a teal corner ("ANIMATED in game" on hover).
- **Slot protection follows the animation**: imports, borrowed metatiles and
  walkability twins avoid exactly the slots animated by the rooms on that
  sheet (`Document.animated_slots`) — 77/78 are ordinary free slots in a room
  set to None (before S99 they were always reserved).
- **S99 r2 — borrowing an animated tile keeps it animated** (user: "I
  borrowed the moving water from castle and put it into my custom room but
  it doesnt move" — the S99 import copied the GRAPHIC into a free slot and
  the room animated nothing): Borrow-tab import of a metatile whose slots
  its source room animates (`Document.import_metatile(anim_src=)`) puts
  those subtiles into the SAME slot indices (+ a swap's hidden partner
  frame), moves tiles already in use there to a free slot on the same side
  (layouts remapped), and switches the room to that room's animation — if
  the room already plays a different animation with tiles of its own, a
  dialog asks: switch / import it still (static) / cancel. The status line
  says what happened, incl. the walkability of the fixed slot in THIS sheet
  (an animated slot cannot move to the other side of the threshold). The
  same-sheet brush from the Borrow tab offers the animation switch too.
- **S171 r3 — Borrow from your own rooms** (user: "Borrow should show my custom rooms …
  at least have 2 drop downs, 1 for custom 1 for vanilla"): the Borrow tab has **Your room**
  (`foreign_custom`: the project's rooms by `Places.room_label`, A-Z, the room shown left out,
  refilled on every show, data = the room id) and **Game room** (`foreign_box`: the game's
  rooms + the 16 gate themes, A-Z; it was grouped by area, then map id); a choice in one sets
  the other to (none). A project room's list = `_room_vocab` + `metatiles(its tileset)`; same
  tileset key = brush, else `_import_metatile` passes the WHOLE source sheet (page 2 too) to
  `import_metatile`. Animation: when the source room plays a game room's animation and the
  metatile uses its slots, that map is `anim_src` (the S99 r2 path); a tile of its own
  `tile_anims` is imported still, said in the status line.
- **S171 r4 — colour-true tiles (ROADMAP P3.3i)** (user: "the palette for a room is fixed …
  the colours are fairly random and there is no way to re-roll the colour allocation";
  "Draw … just give me the current valid colours"; "It does NOT work well if you are
  ADDING it to an existing room"). Found first: Borrow copied colour NUMBERS and the row
  number (`import_metatile` keeps `'pal'`), so a borrowed tile showed whatever this room has
  in that row; the PNG fit (`png_import.fit_palettes`) is a deterministic greedy pick in RGB
  distance; Draw offered the 4 colours of the quarter's row only.
  `editor2/core/recolour.py` (no Qt): colours compared in OKLab (×100); a `Quarter` = a
  piece's real colours + 64 indices; `best_row` / `quantize` = the closest row, pixels
  renumbered; `plan_rows` = weighted k-medoids per row over the pieces' real colours (black
  fixed, cream too when the palette is not `free_color1`; a fit never replaces a row by a
  worse one; an unused row is reseeded from the worst-drawn pieces); `propose` = seed 0 from
  the rows as they are, seeds ≡1/2 (mod 3) restart 1/2 rows from random pieces, ≡0 a fresh
  start; plans aligned to the old row order (fewer changes) and de-duplicated, earlier ones
  excluded on a re-roll. The TRUTH store `custom._editor.truth[tileset]["slot:row"]` (the
  real colours + the slot's graphic when recorded — stale entries ignored) is written by
  `import_true_metatile` (Borrow with *Match colours*, a picture) and by `apply_plan`; a
  piece without truth is planned from how it looks. `Scope` = the screens / states of ONE
  room whose effective palette is the shown one (+ the tileset's My metatiles, weight 0); it
  refuses when a layout / colour grid is shared with a screen outside it (the example's rooms
  share `island_s0`). `apply_plan` (one SnapshotCommand): own tileset / palette first
  (localize; a palette used elsewhere is copied for the scope), new rows (and `free_color1`),
  every unit (tile value, row) → its best row + renumbered graphic; per slot: one graphic in
  place when nothing outside draws it, every other colouring → a slot with the same graphic
  or a free slot on the same wall / walkable side (refused with the count when there are
  none); the font tiles and animated slots keep their numbers (only their row is chosen);
  cells, colour grids (`writable_attr_id`) and My metatiles repointed; truth re-recorded.
  UI: Borrow → *Match colours* (picker in the source's own colours via
  `MetatilePicker.set_foreign(pals=)`), Ctrl/Shift-click + *Import the selected (N)*,
  *A picture (PNG)…* (`png_source.cut_cells`: each panel on its own `best_offset` grid or a
  manual offset; identical cells once); Palettes → *Re-plan colours… (re-roll)*
  (`replan_dialog`: the rows as they are + 4 plans with pictures (`Scope.preview`), score,
  re-roll, keep a row, own colour 1); Draw → a 4×4 colour grid, `FramePad.pre_put` moves a
  quarter to the row of the colour painted (pixels → closest colours; *everywhere* refused
  once a row moved; the new metatile keeps the per-quarter rows). Colour convention: 5 bits
  × 8 (render_project / png_import), so a colour read back from the renderer is exact.
- **S171 r5 — parked metatiles: only placed tiles hold slots (ROADMAP P3.3j)** (user: "I
  added 38 metatiles and immediately get 'The tileset has no free walkable slot …' Does
  purging remove the tiles from a selection? Like there is a difference between having more
  than possible tiles AVAILABLE versus ACTUALLY HAVING THEM DOWN ON THE SCREEN"; "Yes please
  implement it"). Found first: every My metatiles entry kept its 4 slots (`tile_usage` status
  'mine') placed or not, so a batch import filled the sheet with tiles no screen showed, and
  Purge removed them for good. `editor2/core/parking.py` (no Qt): a PARKED metatile =
  `custom._editor.parked[tileset][]` `{name, src, pal, tiles (information), walk, q: [{g:
  the 16 bytes hex, row, true: recolour.Quarter json or None} ×4]}` — its own pictures, no
  slot. `parkable` = My metatiles placed on no screen / state of a room on the tileset, with
  no animated / statue / service slot and no common-sheet tile (those slots mean something by
  NUMBER); `park` reads the pictures from the sheet and the real colours from the metatile's
  `true`, the truth store, or how it looks in the shown rows; identical entries once.
  `evicting(doc, room, rows, fn)` = fn(), and on `NoFreeSlot` (new, document.py — raised by
  `import_metatile`, `_import_animated`, `tile_draw.apply_new`, `recolour.apply_plan`) park
  the unplaced and run fn() once more. Wired: Borrow (matched: `import_true_metatile`; raw:
  `Document.import_metatile`), the picture import, Draw → new metatile (its preview counts
  "Saving parks N" via `as_if_parked`), Re-plan colours. Still full (the PLACED tiles fill
  the sheet): a matched / still import is PARKED instead (`park_new`; the status line says
  so); an animated import is refused as before. `unpark` (the picker's Parked section,
  click): the entry leaves the list, each quarter keeps its picture and row unless its real
  colours are drawn better by another row now (`best_row` vs `fixed_error` — the palette
  changed since), then `apply_new` (identical pictures reused, else free slots, the
  bottom-right on its side), parking other unplaced ones first if needed; refused with the
  counts (`full_message`) when the placed tiles fill it. Picker: a 4th section *Parked*
  after My metatiles (dashed grey frame, drawn from the stored pictures, right-click =
  delete). Tileset tab: *Park unplaced (N) — frees …* and *Delete parked (N)* replace the
  two Purge buttons; the summary counts parked (0 slots). `localize_tileset` / the own copy
  carry the parked list. Found on the way: `tile_draw.plan_new` could REUSE a free slot an
  earlier quarter of the same metatile had just taken (it still showed a stale picture) —
  that quarter then got the other's graphic; a slot taken in the plan is never reused now.
- **S171 r6 — recolour without changing shapes (ROADMAP P3.3k)** (user: "Why cant I undo
  'draw' on cell? Also why does it just make a whole quarter a blank colour …"; "I may want
  some tiles to be 1 colour and some other tiles to be a different (palette-compatible)
  colour"; "I will never want to change the actual structure, only RECOLOR ALL PIXELS THAT ARE
  EXACTLY THE SAME COLOUR. Only me clicking individual pixels should change STRUCTURE").
  Found: ⌘Z was the project's undo only (the Draw tab had a button); the r4 row move
  renumbered a quarter's pixels to the closest colours of the new row, so 3 browns could all
  become one green — a flat quarter; `quantize` did the same per colour (two shades → one).
  Now: `recolour.quantize` assigns a quarter's distinct colours one-to-one to the row's 4
  colour numbers (all ≤ 24 assignments tried, least weighted OKLab error; > 4 colours = the
  old nearest-colour merge) — every caller (Borrow with *Match colours*, a picture,
  `apply_plan`, `parking.unpark`) keeps shapes. Draw: `_pre_put` moves the quarter's row only
  (numbers kept), then the pixel is painted; tools *row 0-3* and *swap a⇄b* act on the part;
  `_redo` stack + Redo; `historyChanged` → `MainWindow._sync_undo` ("Undo stroke (Draw)")
  and `_undo` / `_redo` route ⌘Z / ⌘⇧Z to the tab while `owns_undo()` (a drawing loaded,
  `isVisibleTo(window)`), else the project stack. Borrow: *colours* = into the closest row /
  into row N (`allowed_rows` of `import_true_metatile`); *show as they will look here* =
  `MetatilePicker.set_preview` / `PngCells.set_preview` (the quarters through `best_row`
  with the chosen rows). Right-click *Copy in row ▸ N* (`copyInRow` / `parkedCopyInRow`): a
  My metatile with the same tiles and `pal` N (0 slots), or a parked twin (`parking.
  copy_in_row`, truth dropped — a pure palette swap). `parking._fit` no longer moves a
  quarter to another row (a row may be chosen on purpose); it only re-matches within it.
- **S171 r7 — Draw: a quarter keeps its row unless you move it** (user: "why does clicking on
  some pixels change that pixel and clicking on other pixels change the entire regions? …
  some of the 1-3 and 2-3 and 1-2 etc buttons do NOT give all possible swaps … I click on
  black and it recolours other colours? Does it get identity from the original tile and not
  from current drawing window"; "Yes I want that"). Found: (1) painting with another row's
  colour moved the whole quarter (r4 / r6) — black and cream are in every row but counted
  as "another row"; (2) right-click picked colour number i of the LAST row used, not the
  clicked quarter's; (3) the drawing kept the rows of load time — palette edits never
  reached it; (4) the swaps worked on numbers of one row only. Now: `FramePad.pre_put(k,
  colour)` returns the colour number to paint (None = refused): `DrawTab._own_colour` maps a
  colour of another row onto the quarter's own row by RGB (black → its black) or refuses
  with a hint; `_paint_swatches` dims the colours the clicked quarter's row lacks;
  `_set_colour` (right-click) takes the row of the clicked quarter (`tileClicked` comes
  first); a row changes only by the *row 0-3* buttons; `RoomsTab._refresh_side` (palette
  edits, undo) calls `DrawTab.set_rows` with the drawn screen's rows from the renderer (the
  canvas reloads after that slot); `FramePad.click_hook` + *Recolour…* (click a colour in
  the drawing, then a swatch: every pixel of that RGB in the part → the swatch's colour,
  per quarter in its own row; quarters whose row lacks it are reported).
- **S99 r3 — "Make animated" tab** (user: "please make the 'make
  animatable' tab. Bonus points if you can make a little tab/edit doodad
  that lets me re-paint a second tile in a paint-like manner"; and "how do I
  change animation of e.g. the water? Double clicking on the tile doesnt
  bring up any animation info"): a 4th Metatiles tab
  (`rooms/animate_tab.py`). **Double-click a plain cell** (or "Use the
  brush" / "Use the selected cell") loads that metatile: the head says
  whether and how it animates now and how many cells of the room draw it
  (all change). **Slide sideways** or **Two-frame flip**; the **Animation**
  list = every vanilla animation that can host it (`Document.
  animate_candidates`): free slots / pairs (the room's CURRENT animation's
  slots already drawn by other tiles are taken; any other source's slots can
  be emptied), tiles it must move and whether the sheet has room for them
  ("no room to move tiles" otherwise), walkability kept or not, and how many
  animated subtiles a switch would stop — best first. **Frame A / frame B**
  16×16 paint pads in the tile's own palettes (left paint, Shift fill,
  right pick; colour swatches; Copy A→B, Flip ↔/↕, shift ◀▶▲▼, Clear) +
  a live preview at game timing. **Make animated** (one undo step,
  `Document.make_animated`): frames into the chosen slots (B into the
  partner slots), tiles in the way — and on a SWITCH every tile in use in
  any slot of the new animation — move to a free slot on the same side
  (unrelated tiles must never start moving), this room's cells of the
  metatile remapped, the new metatile added to My metatiles, the room's
  animation set, ▶ Play started. The Selection panel shows "animated: yes —
  slots … move with $XX's animation" per cell.
- **S99 r4 — unintended animation found + fixed; Make still** (user: "Why
  is the mirror in $6b moving? I never wanted it to move. It also didnt move
  in earlier editor versions."): the S99 migration gave clones their source
  animation, but pre-S99 imports had used the source's HIDDEN-FRAME slots
  as free slots (the user's Servant clone: an Arena-Rooms mirror in slots
  62-63 = the flames' second frames). On open the editor lists every tile a
  `source` room places in its animated slots that is NOT the source room's
  own art there (`Document.stray_report`) and offers the fix
  (`repair_animation`, one undo step): the tile moves to a free still slot
  on the same side (all placements follow) and the source's own art goes
  back into the animated slot, so the room's real animation keeps working.
  Make animated now always stores the explicit id (`0x3F`, never
  `source`), so deliberate art is never taken for a stray. **Make still**
  (Make animated tab, `Document.make_still`): copies the tile's current
  graphics into still slots and remaps this room's cells of it — other
  animated tiles keep moving.
- **S99 r5 — part tools on the frame pads** (user: "allow copy of
  quadrants separately not just a -> B. Make it easier to edit"): every
  tool acts on the EDITED frame (yellow border; click a pad to switch) and
  the selected PART — Whole tile or one 8×8 quarter (the ◤◥◣◢ buttons, or
  Ctrl+click a quarter; dashed outline on both pads). Copy / Paste (a
  copied quarter pasted on Whole fills all four; a copied whole pasted on a
  quarter gives that quarter; the status line says when the target quarter
  has a different palette, since pixels are colour numbers), A → B, B → A,
  A ⇄ B, Flip ↔/↕, Shift ◀▶▲▼ (wraps inside the part), Clear, and a local
  **Undo** (100 steps) / **Revert** (frames as loaded) — the room is
  untouched until Make animated, which stays one project undo step.
- **S99 r6 — take-over + the count** (user: "Make animated is greyed out
  … Surely it should allow me to shift animation to tile I'm editing??"
  + "Would be good to have a count"): a box at the top of the Make
  animated tab (and a line in the Selection panel) counts the room's
  animation — "slide **2 of 2** slots used — FULL", "flip 1 of 4 pairs
  (3 free)" — lists the tiles moving here, and states the rule (one
  animation per room; one slot/pair per different 8×8 quarter). When the
  room's animation is full the tile **takes over** a slot (listed first
  when it stops fewer moving cells than a switch; asked first): the tile
  moving there keeps its look — its quarters in the taken slot move to a
  still copy, its other quarters keep moving (Make still stops a tile
  completely). Slots the tile itself gives up (placed only by its cells
  here, not in My metatiles) count as free for tiles in the way. A grey
  button's note now names the limit: too small ("moves N in all, this
  tile needs M"), or the tileset lacks "N more free wall/walkable
  slot(s)". The tab drops a tile loaded from another room when the room
  changes, and "Use the brush / selected cell" work before a tile is
  loaded.
- **S99 r7 — the palm case** (user: "button is GREYED OUT … Not sure what
  'use the brush' or 'use the selected cell' does … no idea what selecting
  the animation drop down button does"): the tab is numbered — ① the tile
  ("Load the selected cell" / "Load the brush tile", or double-click),
  ② how it moves (with a one-line explanation), ③ paint the frames, ④
  borrow the motion from (the list, explained in its tooltip) — and a bold
  orange line above the button says why it is grey. Frame B starts as a
  copy of A; **quarters left the same in B do not move** (no pair, same
  slot, same walkability). When the tileset lacks free slots on one side
  but has them on the other, Make animated **moves the wall/walkable split**
  (`_shift_split`: tiles at it move to free slots on their own side; every
  room on the tileset gets the new threshold; nothing changes on screen or
  in walkability). The check counts every slot a switch sets moving (both
  kinds of the handler) and treats the old animation's slots as ordinary.
- **Defaults + migration**: clones get `source`; New room on a vanilla
  tileset `source`, on a blank sheet `none`; Copy keeps the original's value;
  projects without the field migrate on open (`source` when the room still
  draws with its source room's sheet, else `none`) — "MIGRATED … Save to keep
  it" in the build log.

**As built S102 — own animated tiles: the Animate tab (P3.3f; built S102,
NOT yet user-tested).** User S102: "This is NOT UI friendly. I dont …
understand the budget, how it works … I just want animated tiles and for
the UI to tell me wtf is happening … I have NO understanding why you built
in a drop down list for importing animations when I want to mostly make
them myself". Design rule taken from it: **fix the engine limit instead of
exposing it** — the S99 tab made the author pick a vanilla room's animation
(slots, pairs, take-overs, split moves) because the engine could only replay
those; S102's bank $6C engine animates any slot at any speed from authored
frames, so the UI can be about the art. The S99 "Make animated" tab (and its
take-over / split / candidate UI) is gone from the GUI; `core/animate.py`
stays (Borrow tab import of animated vanilla tiles, Make still, stray repair).
- **Animate tab** (Metatiles section, replaces "Make animated";
  `app/rooms/animate_tab.py`): a dark box of plain numbers — *This room: N
  animations, M tiles changing · Load: X % of what the game can change per
  frame (fine / busy but fine / TOO MUCH) · Free tiles on this tileset (only
  "only the selected cells" uses them; frames never do) · Frame storage
  (whole project): a KB of 15.7 KB · animation groups: g of 32* and, while
  editing, *With this new animation: load, free tiles used, + KB*; "How does
  this work?" expands one paragraph. **Animations in this room** list (name
  — motion, speed words, tiles, "(everywhere)") with **Edit** (switches to
  its screen/state, selects its cells, loads it) and **Remove**.
  **New animation / Editing:** *Use the selected cells* (or double-click a
  cell) → name → **How it moves** (Flip through frames / Drift right / Drift
  left / Sway (back and forth), one help line each; drift/sway: "the
  selection moves as one picture" = strip, sway: pixels each way 1-3; flip:
  loop / back and forth) → **Speed** (presets very fast 4 … very slow 128 +
  "exactly N game frames per step" + "One frame every N frames (≈ x per
  second)") → **Frames** (flip: every frame has its own painter `FramePad`,
  **side by side**, wrapping to the panel width — S102 r2, user: "I cant
  have frames side by side anymore?? How can I paint them?" — frame 1 = the
  map, dimmed and fixed; paint straight on any other (paint / Shift fill /
  right pick, each 8×8 tile in its own palette); the clicked frame turns
  yellow and is the one + Add (copies it) / − Remove / Shift ◀▶▲▼ / Mirror /
  Copy previous act on; Undo; Size − + zooms all frames; S102 r3, user: "Can
  I still copy or shift individual quadrants?" — the tools act on a PART:
  whole frame, one 8×8 tile (Ctrl+click) or one 16×16 cell
  (Ctrl+Shift+click), outlined dashed on every frame; Copy (any frame, the
  map included) / Paste (a smaller piece repeats to fill the part, a bigger
  one is cut from its top-left) / Clear) → live
  **Preview** at game speed → **What moves**
  ("only the selected cells (uses N free tiles)" / "every place in this room
  drawn with these tiles (M more places move)") → result line + a bold
  orange reason when Create is impossible → **Create animation** / **Save
  changes** (+ Cancel editing). Every action is one SnapshotCommand;
  Edit replaces the animation in place (same list position).
- **Copy a vanilla room's animation…** (bottom of the tab, collapsed): the
  S99 inspector combo + note, moved here (user: "Keep button"), plus **Make
  the selected cell still** for cells the copied vanilla animation moves.
  The inspector keeps one summary line ("2 animations (8 tiles), copied
  vanilla $47 — Animate tab").
- **Canvas**: Select tool drag / Shift+click selects a rectangle of cells
  (`sel_rect`, `cellsSelected`), drawn dashed; ▶ Play runs the vanilla
  `Player` and `tileanim.Player` together (own frames written over their
  slots); the Anim outline and the cell panel ("animated: yes — Cloud;
  moves with the copied vanilla animation $47") include own animations.
- Document ops (`core/tileanim_doc.py` `TileAnimMixin`): `anim_selection`
  (the facts shown before acting: which tiles change, own copies needed,
  other places that would move, free tiles, the problem text — the same
  code the operation runs), `add_tile_anim` (own copies for "only these
  cells" — the bottom-right quarter keeps its wall/walkable side; refuses a
  layout the room does not draw), `update_tile_anim`, `remove_tile_anim`,
  `tile_anim_budget`, `tile_anim_player`; `animated_slots` now includes own
  slots (imports / twins leave them alone).
- Help topic `editor2/help/15_animated_tiles.md` (step by step + the numbers).


Acceptance `editor2/tests/test_canvas.py --rom`: fresh project → Farm clone
at `$6B` → metatiles painted → a lone metatile painted over stays in the
picker → a Castle brick metatile imported (sheet bytes copied, threshold side
kept, exact undo/redo) and placed → one grass cell walled, one fence opened →
Library door routed to the clone → PyBoy: VRAM == canvas (incl. the imported
cell), the player is blocked / walks through accordingly, AND walks through
the Library door into the clone at the authored cell while the neighbouring
door is still vanilla.

**Inspector sub-tabs (per room):**
1. **Tileset & Graphics** — select an existing vanilla tileset, a
   combined mashup, or **upload PNG** → the proven
   `build_combined_tileset.py` pipeline (≤4-colour palette groups,
   forced-index rules, LZSS, animated-tile avoidance). [G-A folds
   emission behind project.json.]
2. **Palette** — user spec "select from existing or upload": pick a
   derived vanilla palette by source room (`derive_room_palette.py`,
   validated 30/30 vs SameBoy) or edit the 4 BG slots directly. The
   editor SHOWS the engine's forced rule (idx1=`$6BFF`, idx3=`$0000` —
   rendered as locked cells) instead of letting the author fight it.
   Backed: `custom.palettes[]` (built).
3. **NPCs** — placement (drag on canvas), facing, sprite picker
   (catalog [G-B]), per-state presence, step show/hide vs runtime
   show/hide (opcodes $48/$49) — the editor picks the right mechanism
   per ROOM_DATA_FORMAT §"which mechanism to use" — flag-gated
   visibility, script binding.
4. **Dialogue** — per NPC/script: page-accurate WYSIWYG with the real
   ROM font tiles, live 18-cell wrap, ~~auto-DTE~~ (S120: no DTE exists — one-cell
   contractions instead, TEXT_SYSTEM), auto page-split, YES/NO
   choice wiring with branch preview (built: `core/textenc.py` +
   `dwm/text.py`; preview rendering = Tier-1, §7).
   **As built S120 (ROADMAP P3.6; built, PyBoy-verified, NOT yet user-tested; help
   `20_npcs.md` "Text: speakers, voices, names"):** the shared box editor (`talk_editor.
   BoxList`, used by talks, conversations and cutscene texts) has a header **Speaker**
   ("*:" / a name… / the hero's name / nobody — line 1's cell limit follows it) and
   **Voice** (low $EA / high $EB / silent), and each box an **Insert ▾** (the hero's name
   `{hero}`, the lead monster's kind `{lead}`, `…`, `"`); every glyph of the font that
   dialogue uses is typed as itself and contractions are one cell, as in the game. The
   preview == the game, pixel for pixel (measured on 4 boxes; the hero's name previews
   as the new-game "TERRY" tiles). Nested questions are the conversation / cutscene trees
   (S101 / S119). Not offered: `$E8` positions, `$E9` sounds and `$F9` slots other than
   the lead monster (their contents are filled by game code).
5. **Triggers** — interact entries (examine spots / step-on triggers — the
   "spawn point" was a misnomer, S98), doors and exits (custom↔custom
   and custom↔vanilla incl. `vanilla_exit_extensions`), step-counter
   advance rules. Formats fully decoded (ROOM_DATA_FORMAT).
6. **Cutscenes** — user spec: authoring + playback, per room.
   *Authoring*: the **storyboard editor** — a symbolic stepper over
   script ops (all 100 opcodes; CUSTOM_CUTSCENES holds the verified
   movement/visibility/timing opcode reference): dialogue pages, choice
   branches, flag effects, gives, warps, BGM changes as a navigable
   flow; NPC blocking (moves/show/hide) animates on the canvas as
   positional keyframes, with a virtual flag/inventory panel to walk
   each branch. Strictly control-flow visualization over decoded
   semantics — never timing emulation (§7). [G-H]
   *Playback*: one click → embedded PyBoy [G-E] boots the cached
   savestate, warps to the room, arms the script — full engine fidelity.
7. **Encounters** — this room's pool + rate (per-room `RoomEncTable`
   row, built S42); pool CONTENTS need custom pools [G-C]. Threat
   preview inline from the Balance service (§5.9).
8. **Music** — room-default song (built S64: vanilla ids, DWM2 31-song
   catalog, imported MIDI), one-click audition [G-I].

**Room actions (v2.1):** **Clone room** (custom→custom AND
vanilla→custom via the §6.1 extractor [G-J]) with automatic mapID
allocation; **Delete/retire**; **New room** from blank or from a
template. Clicking a vanilla room in the browser offers "Clone to
custom to edit" — the fork-don't-fiddle principle made concrete.

**Shopkeeper NPCs (v2.1, [G-K]):** an NPC bound to a shop is clicked
like any other; its inspector adds the stock/price editor
(`gamedata.shops`). Requires the E8 decode (opcode `$04` sub 0 → bank
`$09`; user testimony S72: community hex editors already edit
stock/prices, so a shallow table is expected).

**Gate themes (S122 — ROADMAP P3.7b part 2; as built S122, NOT yet user-tested).** User:
"can I currently use gate themes for custom room build? … I would love to use them for
custom rooms as an option for tileset, properly coloured" + "with the option of starting
with gate tiles/palettes then borrowing additional tiles elsewhere". The 16 maze floor
types (bank $28 sheets 0-15) are tilesets like any other — no schema change (PROJECT_COMPILER
§2.35):
- **New room** dialog: *Or a gate theme* combo (`THEME_KEY` `0x100 + t` in the source list)
  → `Document.new_room(gate_theme=t)`: the theme sheet, a new project palette from
  `$17:$51F5[t]`, one screen of the theme's floor.
- **Change tileset** dialog: *A gate theme* radio + theme combo + *and the theme's colours*
  (ticked) → `set_room_tileset(rid, 'gate', t)` (+ `use_theme_palette`).
- **Metatiles picker**: a theme room lists the maze's own 15 metatiles + the stairs
  (`ProjectRenderer.maze_vocab`) before anything borrowed; the vanilla source vocab only
  when `room_sources_vocab` is non-empty.
- **Maze screen…** (screen / state row): `MazeScreenDialog` (`editor2/app/rooms/maze_dialog.py`)
  — theme combo (defaults to the room's), ↑ ↓ ← → toggles + *exactly these sides*, a
  *Pattern floors* group, a picture list of the 254 screens (`ProjectRenderer.render_maze_piece`)
  → `stamp_maze_screen` (tiles + attr, one undo step).
- **Borrow**: the foreign-room box lists *Gate theme N: …* (16) after the game rooms;
  borrowing INTO a theme room fills `$40-$7F`. When the needed side is full of unused
  vocabulary the import raises `VocabReleaseWouldHelp` and the tab asks "release unused
  vocabulary and borrow?" — yes = release + borrow in one undo step (a failed command is
  already off the undo stack; nothing to undo).
- **Stairs down here** in a theme room paints the theme's own stairs (`$3C-$3F`).
- Help `12_gate_themes.md`. Verified: test_app `s122_gate_themes`; PyBoy theme screens ==
  the preview (PROJECT_STATE S122).
Not built (by design): animated / damaging theme floors (the game does neither outside its
maze floors); a preview of a gate's random floors (the user: "are they not random?") — the
model (`editor2/core/maze.py`) backs validation instead.

**Worlds (S123 — ROADMAP NG3; as built S123, NOT yet user-tested).** User: "a world that
can have encounters, encounter-free rooms (where you can also save), mini-bosses,
endbosses, flags and triggers. Enter via swirling portal, portal stops when boss beaten,
OR portal is different colour" + "Entering should be JUST like entering a gate". Schema
PROJECT_COMPILER §2.36, engine GATE_GENERATION §7.11.
- **World tab → Worlds panel** (`world_tab.WorldsPanel`, left of the graph): list +
  New world… (`NewWorldDialog`: name, a NEW start room in a gate look or an existing room,
  the landing cell) / Rename… / Delete; *start* (Change… = `StartDialog`), *portals*,
  *after clearing, the swirl*, *saving (JOURNAL)*, *cleared*; *Its rooms* table (battles,
  save, bosses, doors to) with Add room… / New room… / Remove / Open / Music for every
  room…; *Still needs* (the report); *only this world* filters the graph (green frames).
- **Rooms tab:** More ▾ → *World entrance here…*; NPC panel *colour* (8 swatches, canvas
  preview via `SpriteCache.get_coloured`) and **Make boss…** (`boss_dialog.MakeBossDialog`
  → `Document.make_boss`); the section *Inside gates and worlds* (world-aware texts).
- **Conversation dialog:** the *Vanish (this NPC leaves)* step (flicker / at once).
- **Gates tab:** a world is listed as WORLD with its settings locked (edited on the World
  tab); every other gate gets *after clearing, the swirl* (stop / 8 colours).
- Help `65_worlds.md`. Verified: test_app `s123_worlds`; PyBoy, the Verdant Rift demo
  walked end to end (PROJECT_STATE S123).
- **S123 r3 (user: "SHOW VISUALLY"):** every world cell is picked on the room's picture
  (`cell_picker.CellPicker`: 2x screen, grid, click; LAND green / PORTAL blue; walls
  refused; doors / exits / portals drawn) — New world… (a NEW theme room previewed as its
  plain floor), *Change…* (the landing), **Add portal…** (`PortalDialog`). The Worlds
  panel opens with **The way in**: ① the portal's room picture (◀ ▶ through several, Add
  portal… / Go to / Remove) ➜ ② the landing picture (Change… / Go to). Rooms canvas: **P**
  (a world portal; tooltip = where it lands) and **W↓** (the landing; drag = move).
Not built: random floors inside a world, a Gates-tab graph, clearing by a battle alone.

**As built S132 — the Rooms tab made usable (user S132: "Why is placing tiles so
incredibly laggy"; "Need to be able to borrow palette from any other room without having
to recreate it"; "Allow editing tiles by pixel - maybe past the animate button on right
panel?"; "Really need a 'play this room' with either flags + monsters imported from a save
OR set manually or generated according to thresholds … Then you immediately enter room
from editor"; "UI was built from scratch and especially right panel is annoying as fuck to
scroll through" → "sideways tabs going up/down"; both ways of applying a drawing; the
romhack slider "follow gates naturally. Just like balance tab"; built S132, USER-CONFIRMED 2026-10-09 ("Rooms tab is fine") — was NOT yet
user-tested):**
- **Paint lag — measured, then removed** (cProfile, offscreen, the user's project): every
  mouse move recomposed the whole screen in PIL (320 small images, ~14 ms per cell, even
  when the cell did not change); the stroke's end refreshed hidden tabs (Dialogue,
  Services, Shops), re-rendered every picker picture, every minimap thumbnail and the
  tileset map (~350 ms); 0.7 s later the bank space meter re-emitted and RECOMPRESSED every
  layout and tileset on the UI thread (**2 s**). Now: the canvas skips cells that already
  show the brush; `ProjectRenderer.compose` builds one byte buffer from cached row strips
  (pixel-identical on 595 screens, 5× faster); layout changes are coalesced into one side
  refresh after the canvas repainted, with only the edited screens' thumbnails; the picker
  keeps its pictures while the sheet and colours are the same; hidden tabs refresh when
  shown; LZ compression is memoised and the meter measures only its four banks (0.14 s).
  Per cell 14 → 0.9 ms, stroke end 350 → 46 ms.
- **The side rail** (`editor2/app/side_rail.py`): the right side is ONE page at a time
  behind vertical tabs on the outer edge, painted by hand (the text reads top to bottom;
  QTabWidget's East tabs draw unrotated in the macOS style) — **Tiles** (This room /
  Borrow / Tileset / Animate / **Draw**), **Palettes** (the palette panel, Borrow
  palette…, the room / this-screen palette combos), **Object** (the selected cell and its
  Add … buttons, the NPC / door / teleport / spot forms), **Room** (name, tileset, size,
  encounters, music, animated tiles, doors in, state rules, *Technical* folded), **Screen**
  (screen, states, NPC slots, layout, *Technical* folded) and **Gates** (shown only when
  the room is a gate / world room). Paint / Rect / Fill / Eyedrop open Tiles; a marker
  opens Object; the last page is remembered. The inspector builds the pages
  (`room_page`, `screen_page`, `object_page`, `palette_row`); `PageHandle` keeps the old
  Section calls working. **+ NPC (N)** joined + Door / + Examine on the toolbar.
- **Borrow palette…** (`rooms/palette_borrow_dialog.py`, `core/palette_borrow.py`): any
  source — your rooms, the game's rooms per screen AND step (the step's attr-row palette,
  so the Servant room on fire), the 16 gate themes — its screen in its own colours beside
  YOUR screen re-coloured live; take the whole palette (the room / only this screen-state;
  a palette of your own can be shared) or rows into chosen slots ("only here" copies a
  shared palette first). One SnapshotCommand. The palette combos now name the rooms using
  each palette.
- **Draw tab** (**rebuilt S176 — see "As built S176" below; this entry is the S132 form**)
  (`rooms/draw_tab.py`, `core/tile_draw.py`): load the selected cell / the
  brush / a blank tile in a palette slot; a 2×2 `FramePad` (each quarter in its own
  palette), tools on the whole tile or a quarter (flip, shift, copy / paste, clear,
  undo, revert), a 3×3 tiling preview; **Redraw it everywhere it is drawn** (the slots'
  graphics; the line counts cells per room; refused for common tiles $80-$AF, animated
  slots, a slot drawn twice differently) or **Save as a new metatile** (identical graphics
  reused, else free slots, the bottom-right quarter on the walkable / wall side chosen;
  onto the selected cells, every cell of the room drawing the original, or only My
  metatiles). A room still on a game tileset gets its own copy first.
- **▶ Play here** (screen / state row, F5; ▾ Game state…; `rooms/play_dialog.py`,
  `core/play_setup.py`, `core/story_state.py`): saves + builds when the project changed
  since the last build, works out the game state in a background thread and opens the
  Playback window in the room at the selected cell (or the walkable cell nearest the
  middle). Sources: a new game; a .sav (CONTINUE); **a story point of the original game**
  — a slider over the Balance timeline's 41 steps; the flags + room states are what the
  game's own scripts write for every step before it (`story_state.state_at`, measured
  equal to PyBoy for all 39 playable steps — `tools/census_story_state.py`), the party
  the Balance tab's player kit at the level the step's hardest fight needs (l90) or a
  strong / casual roll, Reroll, a level by hand; **a story point of my project** — the
  same positions with the project's gates, new gates / worlds after the gate they copy,
  their own cleared flags, the project's data; **by hand** — up to 3 monsters (species,
  level, plus, skills as raised or picked). Flags ON / OFF on top of any source; the Milly
  hook's flags when it is on. Party records = `play_setup.party_record` (the engine's
  starter record with the species + every raising field), put in after the room loaded
  (`Engine.start(records=…, repoke=False)`). End to end on the user's project: click →
  walking in the room in ~5 s once the build's start state is cached.
  **S141 (ROADMAP CAP3b):** a .sav made in a place the build lacks CONTINUEs with the warp
  home still pending (bank $71 `ContinueCheck`); the Playback engine saved its cached start
  state before that warp ran, so every Play here from such a save stayed in the Castle
  ("the room did not finish loading"). `Engine._continue_save` now waits for a calm field (no
  transition / script / box, an arrival scene's boxes answered), start states are cached as
  `base2_…` (older ones are not reused), and "arrived" = the map id AND `wMapRegion` (a project
  mapID's high byte; region 0 for a place below `$100`). Measured: `tools/walk_regions.py`
  `playhere` — a new game / the user's save / a story point into `$276` / `$76` / `$279`, 9 / 9.
Not built: items / gold for a story point (the new game's); side quests the game leaves to
the player (farm, library, medals) are not in the story state — flags ON covers them.
- **Memorial statues (as built S154 — ROADMAP E10; built, USER-CONFIRMED 2026-11-02 22:11 ("S154 confirmed", on the r2 ROM);
  PROJECT_COMPILER §2.62, help 77):** a statue is an OBJECT of a screen state like an NPC or
  a spot (`npcs[]` `kind: statue`, marker **M**), not a sprite: Select tool → cell → **＋
  Statue (U)**. **S154 r2 (user: "Pedestal should be its own tile I can edit … Then monster
  sits on top"; "BACKGROUND should be transparent"): two cells** — the clicked cell gets the
  room's shared **Pedestal** metatile (ordinary tiles, editable in Draw), the cell above gets
  4 free tiles of the room's own sheet (the bottom-right on the wall side → solid) holding a
  copy of what was drawn there; both in the statue palette slot the editor sets up (the
  background's colours + grey in an index the background does not use; the status line and
  the panel say which). A full gate-theme sheet asks to release the unused vocabulary (one
  undo step). The sheet's Tileset view marks the monster tiles **statue** (never offered to
  anything else). In a state
  where the room's statues do not stand, ＋ Statue asks "a new statue or one of the room's"
  (the same monster in a later state). The *Memorial statue* panel: fill order (Earlier /
  Later), the 4 tiles, the words (Its words… / Memorial settings… — cap 8-120 and the
  words, `GameTextField` with the three inserts), in states (checkboxes), Remove from this
  state. Every statue edit is one `SnapshotCommand` (sheet assets included) and re-selects
  the statue afterwards (`_reselect_statue`: the push's re-show drops the selection).
  Capacity rows: statues in one room (8), monsters remembered (120).
- **Breeding hint monuments and archives (as built S158 — ROADMAP E15; built S158, USER-CONFIRMED 2026-10-28 13:09 ("Seems to work" / "Happy with results"); PROJECT_COMPILER §2.66, help 78):** both are OBJECTS of a screen state
  (`npcs[]` `kind: monument` / `archive`) on the author's own art — no tiles are drawn (user:
  "I will handle visual tile myself. It will be book case with family emblem on it"). Select
  tool → cell → **＋ Monument (O)** (marker **Mo**) or **＋ Archive (K)** (asks the family;
  marker **A** + the family's letters — **ASl**, **ADr** … — in the family's own colour,
  `canvas.ARCHIVE_COLOURS`). In a state where the room's objects do not stand, it asks "a new
  one or one of the room's". `HintObjectPanel`: a monument's families (every family / ticked
  ones), **skip children the player has owned** (default on), **shows** (the cross / the
  riddle, else the cross / the riddle, then the cross); an archive's family; both: **Its
  words…** (`HintWordsDialog`, game-text boxes with the inserts), **Hint settings…** (→ the
  Breeding tab's Hints page), in states, Remove from this state. One `SnapshotCommand` per
  edit, re-selected afterwards (`_reselect_hint`). Capacity rows: monuments in one room (8),
  hint numbers (2048), the bank $79 hint bytes.

**As built S168 — PAGE 2 (ROADMAP P3.3g; built, NOT yet user-tested):** a tileset holds 256 tiles
(page 1 + page 2 in VRAM bank 1, GBC only — PROJECT_COMPILER §2.76). There is NO page switch in the
UI (user: "having access to diverse tiles in a given room is the most important thing"): every
search for a free slot — Borrow / Import art / Draw "as a new metatile" / Walkability twins / own
animation copies — fills page 1 first and spills onto page 2 by itself; the Tileset tab's slot map
shows page 2 below a blue line (the wall | walkable line on both pages: page-2 tile n walks like
page-1 tile n), the metatile editor's sheet shows both pages (a page-2 tile reads *p2 $NN*), the
canvas / minimap / previews draw page-2 cells with their own art. Memorial statues keep their
tiles on page 1 (the editor moves ordinary tiles to page 2 when page 1 is full). In project.json a
page-2 cell is the tile value `$100 + n`; the compiler writes attribute bit 3 (the attr grid stays
palettes, so states sharing it stay right).
**S168 r2:** a room with a breeding NPC, a farm keeper or an egg appraiser keeps the page-1 slots
that screen draws into while the room shows (breeding `$38-$7F`, farm `$60-$6F`, eggs `$70-$78`)
EMPTY — brown on the Tileset tab, never offered to any search; making the NPC (Service…) or opening
an older project moves the tiles placed there to page 2 (same picture, same side of the split); the
status line / the open log say how many (user report: Grandpa's words over the gallery's floor).

**As built S173 (ROADMAP P3.3l — room-building aids; built, NOT yet user-tested).** The audit
measured the user's "put eyedrops and walkability as button" / "allow removal of grid" /
"allow zooming": at a 1,512 px window the ONE canvas tool bar (Select, + Door … + NPC, Paint,
Eyedrop, Walkability, brush, Grid … Anim, Zoom) showed up to + NPC — everything after it,
including the existing Grid toggle and the 1-6× zoom, sat behind the » overflow.
- **Two bars.** `RoomsTab.tools`: Select (V) · Paint (B) · Eyedrop (I) · Walkability (W) ·
  **Still (S)** | + Door · + Examine · + NPC · **+ More** (a menu: + Statue (U), + Monument (O),
  + Archive (K) — the user: "very situational"; the three QActions are also added to the tab so
  their keys work with the menu shut) | the brush label (the first thing to overflow).
  `RoomsTab.view_bar`: Grid · Palettes · Markers · Anim · **Clean** · ▶ Play (moved from the
  state row) · − zoom + · **Fit** · **Whole room** · **Reference**. The *Walk* layer button is no
  longer on a bar (S98 r2 made it the Walkability mode, now visible as the tool; it stays in
  `layer_buttons` for `_tool_changed`). The state row's labels are short (+ State, − State,
  Keep…, Maze…, "Screen n" — the long words in the tooltips). All shown at 1,512 px (test_app
  `s173_room_aids` checks every one).
- **Zoom** (`canvas.ZOOMS` 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12): `set_zoom` takes a float,
  `zoom_step(±1)` (the ± buttons, the + / − keys, ⌘/Ctrl + wheel, a macOS pinch through
  `viewportEvent` NativeGesture), `fit_zoom` = the largest step at which the 160 × 128 screen
  fits. Half steps are crisp on a Retina screen (1.5× = 3 device pixels a game pixel).
- **Clean view**: `RoomCanvas.set_clean` (the Clean button, sticky) or H held on the canvas
  (`_clean_hold`, cleared on focus-out) — `drawForeground` draws nothing; identical to every
  overlay off (checked).
- **The Still tool** (user: "stop entirely … Make a new un-animated tile I can use. Do NOT count
  the previous animated tile as used … [own animations] yes … I want to choose a frame"):
  click a moving cell (`cell_moves`: a subtile in `anim_slots` = the game handler's ∪ the room's
  own) → `animate.cell_frames` replays `animation.Player` (the measured 1,024-frame schedule)
  and `tileanim.Player` together over the sheet for 4,096 frames and lists the cell's distinct
  pictures (first = at rest; ≤ 64) → `room_view.StillFrameDialog` (pictures; the frame on
  screen preselected while ▶ Play runs) → `Document.make_still_tile`: each moving quarter's
  chosen graphic in a still slot on the same side of the split (a used slot that already holds
  it, else a free one — page 1, then page 2; never an animated / statue / service slot), a NEW
  metatile in My metatiles (or the same one if there), the brush; the moving tile is not
  touched. **S173 r2** (user: "I made the animation still but the play here button shows it
  still animating in-game"): r1 changed NO cell (an over-literal reading of "Make a new
  un-animated tile I can use"), so the clicked cell kept its moving tile — the user's build was
  byte-identical to a project where the still tile was only in My metatiles. Now
  `make_still_tile(..., place=(canvas.lid, cx, cy))` puts the new tile on the CLICKED cell
  (palettes unchanged; one undo step with the tile); other cells drawn with the moving tile
  keep moving. Measured on the user's r2 project: page-2 tiles never move (VRAM bank 1 `$40-$4F`
  1 picture over 600 idle frames + walking while bank 0's sway showed 8 — the game's handler
  never touches bank 1); `walk_still.py --place` 8 / 8, `--negative` (nothing placed = r1)
  the clicked cell 8 pictures (FAIL, as the user saw). The Animate tab's older *Make the selected cell still* (`make_still`: every cell of
  the room remapped, vanilla slots only, the resting picture) is kept. Measured in the game:
  `tools/walk_still.py` (the editor's own code on a copy of the project, a build, the user's
  save): 9 / 9 on GreatLog's sway; `--negative` (the moving tile painted) 2 FAIL.
- **Brush preview**: with Paint / Rect / Fill on an editable room, the brush's 16 × 16 picture
  (this room's sheet and colours, `_ghost_pixmap`, cached) at 80 % over the hovered cell.
- **Where used**: `MetatilePicker.hoverMetatile` → `RoomCanvas.set_used` outlines the screen's
  cells drawn with it (tiles + palettes, `metatile_key`) in magenta; the status line adds "used
  on N cells of this screen, M in the whole room" (`_cells_of`).
- **Whole room** (`room_view.WholeRoomView`, a window): every screen pasted at its 4 × 4 grid
  place (the bounding box), dashed screen edges, the canvas's screen outlined, labels; state =
  the canvas's (*Follow the canvas*) or a number; cell grid; zoom / Fit; refreshes on every
  layout / structure / palette signal; double-click a screen = `select_screen`.
- **Import frames from PNG (S173 r3**; user: "Allow the editor to import them then, please,
  rather than fiddling with my project" — the Animate tab only had frames painted by hand).
  Animate tab → *Import frames from PNG…* on the canvas selection → `editor2/core/anim_import`:
  `read_frames` (frames the selection's size, 16 px a cell, side by side or stacked, 1-8× zoom
  with uniform blocks; colours snapped to 5 bits; a see-through pixel refused — a BG tile has
  no transparency) → `plan` (per 8×8 piece the union of its colours over every frame: a row of
  the effective palette holding them all, the piece's own row first; else NEW rows on rows
  0-3 that no screen / state of any room using this palette draws (`_rows_drawn`), pieces
  packed into one row while ≤ 3 colours besides black; colour 1 = the cream when it fits, else
  the lightest colour and `free_color1` on — refused in the notes when a drawn row's colour 1
  is not $6BFF; else the nearest row, the pixels counted) → `AnimImportDialog` (the frames as
  the game draws them, the rows, own colour 1, the tiles, speed 32 by default = the game's
  torches, loop / back and forth, name) → `apply` in one `SnapshotCommand`: the rows; the
  tileset made the room's own when borrowed; frame 1 → a free slot per piece on the SAME
  wall / walkable side as the tile it replaces (a piece that never changes reuses an identical
  tile); the layout tiles + the colour grid's rows (`canvas.attr_lid`, as painting does); the
  cells' metatiles in My metatiles (painting them elsewhere animates for free — the animation
  is per slot); 2+ frames → `add_tile_anim('flip', private=True)`. Measured:
  `tools/walk_anim_import.py` on the user's save (two torches, 16×32 and 16×16) 9 / 9;
  `--negative` 4 FAIL. test_app `s173_anim_import`. **r4 see-through** (user: "because you drew
  OVER other tiles I am concerned the background wont fit together properly"): `read_frames`
  keeps alpha; `plan` composites every frame over `renderer.render_screen` of the screen —
  alpha 0 = the map's pixel, 0 < alpha < 255 = LIGHT (the PNG colour unless the map pixel is
  black), 255 = the PNG — so an overlay with no wall in it fits any wall (measured: the halo
  torch overlay at GreatLog screen 5 (0,0)-(2,1), bark it was never drawn on, 9 / 9, the grain
  continuous through the halo edge); the plan keeps the composited pixels (`'rgb'`).
- **Reference** (`room_view.ReferenceWindow`): any room (your rooms, then the game's; a search
  box), screen, state, Grid, Markers, ▶ Play, On top, zoom — the canvas is `ReferenceCanvas`
  (a `RoomCanvas` that never edits: no paint, drag, double-click; left click only marks a cell).
  Right-click → `brushOffered(mt, sheet)` → `RoomsTab._reference_brush`: the brush when the
  four quarters' graphics are the same in this room's sheet, else a line pointing to Borrow.

**As built S174 (ROADMAP P3.3m — stamps; built, NOT yet user-tested).** The user: "Allow me to
'stamp' these types of things … on top of any tiles … remove this stamp and put it elsewhere or
copy and paste etc. When I remove it put the tiles back as before and don't create a million
random crappy broken tiles"; conferred: nearest colours with a warning, 16-pixel cells, only the
screen it is put on, an unlit option, the halo colour settable.
- **The model (`editor2/core/stamps.py`, PROJECT_COMPILER §2.79):** a stamp is DATA —
  `custom.stamps[]` (the library) + `rooms[].stamps[]` (placements). Placing, moving, removing
  touch ONLY those lists; the layouts, colour grids, palettes, tile animations and tileset files
  are never written (test_app `s174_stamps` and `walk_stamps.py` compare them). The build bakes
  a copy (`stamps.baked_dir`, from `compiler.compile_project` / `measure_banks` /
  `capacity.measure`), so removing a stamp leaves exactly the tiles there were — the measured
  ROM md5 of the project with its stamps removed == the md5 before they were added.
- **What the canvas shows = what the bake draws.** `stamps.simulate(doc, renderer)` plans every
  stamp in build order (rooms, placements, states) with `anim_import.plan(taken=, attr=)` — the
  rows earlier stamps take on the same palette counted as drawn — and returns the frames as the
  game draws them (`anim_import.preview`). `RoomCanvas._update_stamps` caches it per document
  revision; `_render` pastes the frame of each stamp on this screen / state over the composed
  tiles (▶ Play: frame = anim clock // speed). Measured equal to the baked screen, every frame
  (walk_stamps, test_app). The Stamps page's *Show the stamps on the canvas* hides them (`layers['stamps']`; the tiles
  under them). **The tools row's labels lost their keys** ("Select", "Paint" … "Stamp" — the key
  in each tooltip): with the Stamp tool the row no longer fitted at 1,512 px (+ More behind »,
  test_app `s173_room_aids`); a Stamps toggle on the view row likewise pushed Reference off it.
- **The Stamp tool (T)** (`canvas.TOOLS` 'stamp'): the chosen library stamp follows the mouse
  (the PNG's frame 1 at 80 %, the cursor on its middle column, top row — `stamps.anchor`; a red
  outline when it would overlap); click → `RoomsTab._stamp_place` → `stamps.place` (refused on
  overlap — overlapping stamps would bake one over the other's first frame); click a stamp =
  select (yellow) + drag → `stamps.move`; Del → `stamps.remove`; ⌘C / ⌘V (`QKeySequence.Copy` /
  `Paste` on the canvas) copy the placement and paste it under the mouse — any screen, any of
  the user's rooms; right-click → Light (on / off) and Light colour (the swatches
  `stamps.LIGHTS` + Custom…). A stamp may hang off the screen edge (the part off it is
  dropped). Each action one `SnapshotCommand`. All stamps outlined while the tool is on; "!"
  on one the build draws partly in the nearest colours.
- **The Stamps rail page** (NEW `editor2/app/rooms/stamps_panel.py`): the library (frames over
  a checkerboard, size, frames, how often placed), **Import PNG…** → `StampImportDialog` (the
  frame size from "WxH" in the file name, else the picture; frames side by side / stacked, 1-8×
  zoom — `anim_import.read_frames`; speed, 32 by default) → `stamps.add_to_library` (the PNG
  copied to `assets/stamps/<id>.png`), Rename…, Remove… (and every placement), Speed; the
  selected placement: Light, Light colour, Copy, Remove, its warning text.
- **Light:** unlit drops the half-clear pixels; a light colour replaces them AND the stamp's
  own light colour among its solid pixels (`stamps.own_light`: the commonest half-clear
  colour — a torch's hot core), else the flame's pieces would need a 5th colour.
- **The bake (`stamps.bake`):** per placement, the screen's states grouped by (layout, colour
  grid, palette); each group gets a layout and a colour grid that only it uses — copied
  (appended, `<room>_s<k>_stamps`) only when another screen / room / state uses them
  (`_users`); `anim_import.plan` (the see-through composite over the screen as it is); the
  rows (existing / a new row on a row nothing on that palette draws / nearest, warned); the
  tiles: a still piece reuses an identical used tile, a moving piece reuses a slot the room
  already animates with the same frames (two torches on identical bark cost one), else a free
  slot — only a cell's BOTTOM-RIGHT tile must keep its wall / walkable side (S94: the engine
  reads that one), the others any slot (`page2.pick_order`; the first bake over a ladder ran out
  of walkable slots); one flip animation per placement (≤ 32 tiles an item, `tileanim.problems`
  checked). Over a moving tile a stamp's pieces keep its first frame.
- **r2 — the rows are explicit** (user: "populate the palette so that it reflects what the
  torches do then I can use that colour combination in specific tiles currently it just
  pretends its not there"): `stamps.claim(doc, repo, room, i)` runs inside the same
  SnapshotCommand as place / move / light (and once, from `RoomsTab._refresh_stamps`, for
  placements without `rows`): it plans the stamp against the project's palette with the rows
  other placements record counted as drawn (`_protected` → `plan(taken=)`), WRITES the new rows
  into the palette (a borrowed palette made the room's own, `free_color1` set when needed) and
  records `pl["rows"] = {pid: rows}` (the rows it uses that no tile draws). `simulate` and
  `bake` protect recorded rows the same way, so the build finds them as existing rows. The
  Palettes page shows `RoomsTab.pal_stamps` ("Rows stamps use … row 2: Wall torch …",
  `stamps.rows_report`); Re-plan colours opens with those rows' "keep" ticked and labelled.
  Removing a stamp leaves the colours (the user's to reuse).

**As built S175 (ROADMAP P3.3n — screen copy / paste, Shift objects, jumping points; built,
NOT yet user-tested).** The user: "On multi screen rooms I need the ability to copy-paste a
whole room into a different screen. That way I can keep backups … Jumping points. I want to be
able to set in ui a jumping point like in GreatTree … and set where it dumps you on the screen
below"; conferred: "Copying should ONLY work on the same screen of multi-screen rooms for now.
It's a way to bank a room somewhere else. Should copy sprites + tiles but nothing else. If you
paste you should keep underlying cutscenes, triggers, entries, doors, scripts, etc. It's just a
visual thing" ("sprites" = the stamps; "Also keeps walkability etc."), Shift objects agreed
("perfect"), no screen-grid insert / shift ("dont worry about inserting columns").
- **Copy / paste a screen** (`editor2/core/screen_tools.py`, PROJECT_COMPILER §2.80): the
  mini-map's right-click menu (Copy screen k / Paste over screen k / Shift objects ▸ / Remove
  screen k — `MiniMap.copyScreenRequested` / `pasteScreenRequested` / `shiftRequested`), the
  buttons **Copy screen** / **Paste here** under it, ⌘⇧C / ⌘⇧V on the tab
  (`RoomsTab._copy_screen` / `_paste_screen`). Copy = `Document.screen_visual` through the
  renderer (the state shown on the canvas, else 0) — a snapshot kept in `RoomsTab._screen_clip`;
  paste = one `SnapshotCommand` → `paste_screen_visual(…, repo=REPO)` (the pasted stamps' colour
  rows re-claimed, `stamps.claim`). Same room only (a message otherwise), an existing screen
  only. Walkability is the tiles' (the bottom-right subtile), so it travels with them.
- **Shift objects ◀ ▶ ▲ ▼** (the four buttons under the mini-map, the menu's submenu):
  `RoomsTab._shift_objects` → `shift_screen_objects` (+ `stamps.claim` for each moved stamp —
  the tiles under it changed) in one SnapshotCommand; the status line counts what moved
  ("1 × arrival, 2 × stamp …") and the notes (a jump above keeps its column; raw script walks
  not moved); a refusal is a message naming what is in the way, nothing changed.
- **Jumps** (`editor2/core/jumps.py`): **+ More ▸ + Jump (J)** (`act_add_jump`, on the selected
  cell) → `Document.add_jump` (every state of the screen; refused when there is no screen
  below — a message); the default landing = the first walkable row of the column on the screen
  below (`default_landing` with the renderer's walk test). Canvas: the jump marker **J↓** (orange,
  `MARKER['jump']`, draggable — `update_jump(x, y)`, the landing column moves with it) with a
  dotted fall line to the bottom edge; on the screen below the landing marker **↓J**
  (`_mark_jump_landings` ← `jumps_landing_on`, ref `('jump_land', src, (x, y))`) with a dotted
  line from the top edge — dragged up / down = `land_y`; double-click = back to the jump. The
  Object page's **JumpPanel** (`object_panels.py`): the screen below as a picture
  (`_LandingPicker`: the column yellow, walls red crosses, the landing cyan; a click picks the
  row), **row** spin, the fall in cells, **sound** ($55), warnings (`jumps.warnings_for`), **in
  states**, **Go to the screen below**, **Remove jump** (every state). The **Whole room** window
  draws every jump as an orange arrow (`_StitchView.jumps`).

**As built S175 r2 (ROADMAP P3.3o — a screen's own song; built, NOT yet user-tested).** User:
"is it possible to have different pieces of music playing on different screens of a multi
screen room" → "Yes make that now. Song only switches if a screen's song is new." The Screen
page (`RoomInspector` "Screen & state" group) has **music**: "(the room's song)" + the
project's songs + the game's songs (`story_widgets.song_choices`); a change =
`screenMusicChosen` → `RoomsTab._screen_music_chosen` → `Document.set_screen_music` (one
SnapshotCommand); disabled for the game's rooms. The compiler / engine side: PROJECT_COMPILER
§2.81, SOUND_SYSTEM §12.
**S175 r3 (built, NOT yet user-tested)** — user: "I can only select (on the screen tab) random
numerals for songs, no custom songs that I can see, also I cant preview it … where are the
DWM2 songs?" The music choice is now `editor2/app/song_pick.SongPicker` (combo + ▶/■): groups
*Your songs* / *DWM2 songs* / *MIDI library* / *The game's songs* (non-selectable bold headers
via item data); game songs labelled `song_pick.game_song_label` (the user's name, else the
Music tab's `MusicTab._auto` "where the game uses it"); a library song not yet in the project
has the value `lib:<id>` and `_screen_music_chosen` runs `song_pick.resolve_value`
(`doc.add_library_song`, or the project song already made from it) + `set_screen_music` in
ONE SnapshotCommand; ▶ = `music_tab.SongPlayer` + `music_preview.Renderer` (project /
library → `Renderer.song`, game → `Renderer.vanilla`); "(the room's song)" previews the
room's own `music` when it has one. The pick is emitted from `QTimer.singleShot(0)` (KEY_LESSONS
S119b). `story_widgets.song_choices` (cutscene / ending song lists) uses the same game-song
labels. test_app `s175_screen_music` + r3 (library pick = one undo step, shown back, no
longer offered as a library entry, both preview renderers render).

**As built S176 (ROADMAP P3.3p — a screen's own colours, the Draw panel, Replace picture;
built, NOT yet user-tested).** The user: "it shows palette rows but wont let me change the row?
But then I can 'recolor' and it randomly flips the colours? … make it fucking normal please
from a UI point of view … fully intuitive and I know what colours are available and how to use
them"; "Why is stamp of torch cut off at the top?"; conferred → "Please allow per-screen
palette! … Make it explicit visually"; the row-change question "I honestly dont understand the
question. It needs to be visually intuitive and clear"; Apply "Let me decide".
- **The audit (offscreen grabs of the user's project, their shelf cell (3,1) of GreatLog
  screen 15):** a colour of another row + a click painted nothing, said only in the status
  line under the canvas; the other rows' swatches were dimmed; the panel was 1,057 px tall in
  a 691-px page, the *row 0-3* buttons and *Recolour…* below the fold, behind "tools act on";
  "row 2" on the whole tile kept colour NUMBERS — brown → red, tan → amber, the frame too
  ("randomly flips"); *Recolour…* onto a colour the quarter's row lacks: "0 pixel(s) changed"
  in the status line; Shift-fill stopped at the 8×8 edge.
- **The Draw panel (`rooms/draw_tab.py`, rebuilt round the one hardware rule — a quarter
  draws with ONE row):**
  - `DrawPad(FramePad)`: + `preview` (px, pals drawn instead of the drawing — a mark hovered),
    `flash` (the quarters a prompt is about), `hovered(k)`, `cur_xy`; four `QuarterTag`s round
    it (mark, "row N", the row's four colours; click = the shape tools act on that quarter).
  - The colour grid: 16 swatches ALWAYS in their true colours (`_refresh_rows`); right of each
    row the marks `self.marks[(row, quarter)]` (lit = that quarter draws with the row) + *all*.
    `_mark_clicked(row, quarters)` → `_switch` → `recolour.move_row` per quarter (one-to-one:
    a colour the new row also has keeps it, the others take the closest left; never two
    colours into one) — one undo step. An event filter on the marks sets / clears
    `pad.preview` (`_preview`): the tile as it WOULD look, before the click. `('row', r)` of
    `_tool` routes there too.
  - Tools (`set_tool`): **Pencil** (`FramePad` paints through `_pre_put`), **Fill area**
    (`_area`: the pixels of one RGB joined to the click across the quarters → `_paint_area`),
    **Replace colour** (`_do_replace(src rgb, scope)`: every pixel of the clicked RGB → the
    picked colour, the whole tile or *only the quarter I click*), **Pick** (and right-click
    with any tool). All three go through `pad.click_hook`.
  - **A colour the quarter's row lacks** (`_own_colour` → None): `_prompt(pending)` — the bar
    under the pad turns brown, names the quarters and their row, shows the colour as a chip
    and offers *Put ◤ on row N* / *Whole tile on row N* / *Leave it*; `_answer` snapshots
    once, switches (Replace colour forces "this colour number becomes that one" through
    `move_row(force=)`), then does what was asked (the pixel / the stored fill area / the
    replace). Nothing is refused silently, nothing changes without a click (the S171 r7 rule
    "a quarter changes row only when the user says so" kept).
  - The line over the rows (`set_scope`, from `RoomsTab._draw_scope`): whose colours they are
    (the room's / screen N's own), ★ on rows the stamps draw with (`stamps.rows_report`);
    *Edit colours…* → the Palettes page.
  - **Apply** = one chooser `self.target` (*Only the selected cell(s)* / *Every cell of this
    room drawn with this tile* / *Everywhere this tile is drawn — the tile itself changes* /
    *Nowhere yet — keep it in My metatiles*) + **Apply**; `_show_report` writes what the choice
    will do (cells per room, pieces reused / free slots, parked) and disables Apply with the
    reason; the choice stays across loads while it is possible. `_everywhere` / `_new` and
    the two request signals are as before.
  - The panel's minimum is 326 × 690: it fits the page at 1,512 × 950 with no scroll bar.
- **A screen's own colours (`core/screen_palettes.py`, PROJECT_COMPILER §2.82):** the
  Palettes page opens with `pal_scope` — a strip that says WHOSE colours the rows are: blue
  **THE ROOM'S COLOURS** (n of m screens draw with them; which screens have their own) /
  orange **SCREEN N: ITS OWN COLOURS** (which rows are not the room's) / the same for a
  state's own palette — and the one button that switches: *Give screen N its own colours*
  (`RoomsTab._screen_colours(key, True)` → `SP.give`: a copy, so the screen looks the same
  until a row is edited) / *Use the room's colours on screen N again* (`SP.drop`, the stamps
  on the screen claim again). `PalettePanel.set_notes` writes "not the room's" beside the
  rows that differ; `pal_scroll_warn` shows `SP.report_text` (side-by-side screens that both
  draw with a differing row). `MiniMap.set_own_palettes`: a strip of the four rows' first
  colours in the corner of every screen with its own + the two commands in the right-click
  menu (`ownColoursRequested`). The old "this screen / state" combo stays under *Which
  palette* (borrowed palettes, a state's own). The game half: ROOM_DATA_FORMAT "A screen's
  own colours and the scroll".
- **Stamps → Replace picture…** (`stamps_panel.b_replace` → `RoomsTab._stamp_replace` →
  `stamps.replace_picture` + `claim` per placement, one SnapshotCommand): the import window
  with the name and speed fixed; every placement keeps its solid part's cell. The Stamp tool
  holds a stamp by its `hold` row (`stamps.anchor`).
- test_app `s176_colours_draw_stamps` (the three parts on the example, undone to the start);
  `s132_rooms_ui` / `s171_colour_true` / `s171_recolour` moved to the new controls.

**As built S177 (ROADMAP P3.3q — a podium, a menu's slots per screen, Repack; built, NOT yet
user-tested).** The user: "The 'podium' in the library below the librarian — can it proxy the
NPC exactly?"; "Why am I getting so few tiles? I thought a room could have 256 tiles";
conferred → "If grandpa or other services require tiles … push this into their own
subroutines on that screen only".
- **Spot page → talks for** (an examine spot): *nobody — its own script* or one of the
  screen state's NPCs. Chosen, the spot answers exactly as the NPC (its first lines, flags and
  menus — `editor2/core/podium.py`, the original Library counter's recipe) and the NPC turns
  to the player; *answers A* becomes the front (the player faces the NPC across the spot) when
  the NPC is next to it; the script row and New talk hide, the preview says whose talk it is,
  problems show in the note (no NPC there now / not next to it). The canvas tooltip: *podium →
  talks for the NPC at (x,y)*. Moving the NPC moves the reference; Shift objects moves both.
- **Tileset tab**: *kept free on their own screen only* lists which screens keep which slots
  for a breeding / farm / egg menu (the brown room-wide status is now only for a menu the
  room's entry script opens); the split line (*split at $50: 160 wall / 96 walkable … N
  walkable slots hold a deciding quarter, M hold other quarters*); **Repack (N)** (one undo
  step; nothing changes on screen).
- **The stamp's "no free slot" error** names the split, what holds that side and the fixes
  (Repack / Release / Park) — `tile_budget.explain`.
- New tiles put the quarters that do not decide walking on the roomier side; imports take a
  menu's slots last; the stamp bake avoids only its own screen's.

**As built S178 (ROADMAP P3.3r — move a group of cells; built, NOT yet user-tested).** The user:
"shift a group of tiles all at once, left right up and down — ideally rows, columns, but also custom
selected shapes of multiple tiles."
- **Selecting (Select tool):** drag = a rectangle (as before); **⌘/Ctrl+click** toggles a cell,
  **⌘/Ctrl+drag** keeps adding (removing when the first cell was selected) — `canvas.sel_cells`, drawn
  tinted with its outline; a shape that fills a rectangle is kept as `sel_rect`, so the Animate tab,
  + Door … see a rectangle; `selection()` is None for any other shape, `selected_cells()` has every
  cell. **⌘/Ctrl+A** the screen, **Esc** nothing (in the Select tool with cells selected).
- **Moving:** the **arrow keys** (no ⌘ / Ctrl / Alt) move the selected cells one cell —
  `RoomCanvas.move_selection` → `editor2/core/cell_shift.plan_shift` → `{destination: source | None}`;
  tiles AND the attr grid in ONE undo step (a macro of `PaintCells`; when the palettes shown are not a
  project grid, one `SnapshotCommand` that makes them one with `writable_attr_id` first). The
  selection (and the selected cell) follows. A refusal changes nothing and says why on the status line.
- **The tools bar's Move menu** (`RoomsTab._build_move_button`, after + More): Move left / right / up
  / down; Select the whole row(s) / column(s) (every row / column the selection touches, else the one
  under the mouse) / screen / nothing; **Wrap round at the screen edge** (off: a cell that would leave
  the screen refuses the move; on: it comes back on the other side — a whole row rotates); **Gap**:
  *the tiles pushed aside fill it* (default — a permutation: nothing lost, the opposite arrow undoes
  the move) or *fill it with the brush* (the cells moved onto are overwritten). Settings live on the
  canvas (`move_wrap`, `move_gap`) for the session.
- **Not moved:** NPCs, doors, spots, stamps (Shift objects, S175, moves a whole screen's); other
  screens (the move stays inside the screen shown).

### 5.1b Gates tab (v2.1 — user spec S90)

The gate system as an authorable object; every element decoded
(GATE_GENERATION; S41 insertion proven in-game):
- **Gate list** → per-gate config row (`GateFloorDataTable` `$16:$70A6`:
  floor count, floor-type weighting via the selection tables, encounter
  pool 0-127 binding), the world entrance that leads to it, unlock
  trigger (a Trigger, §5.1c).
- **Per-floor plan**: procedural floors as-is; **insert a custom room at
  depth N** (the built S41 gate-rotation insertion + descent) — the room
  itself is edited in the Rooms tab (cross-link).
- **Boss floor**: boss room template choice, boss EID (script-param
  authoring per the S67 53-site census; join/redirect pair kept coherent
  — Set 2), boss stats/skills → Monsters tab row (Layer A-lite).
- Editing a VANILLA gate's row = Layer A-lite same-size edit; new gate
  slots beyond 32 = a measured capacity question (G-M box).

**As built S100 (P3.7b part 1 — custom rooms on gate floors; built,
PyBoy-verified, NOT yet user-tested).** User decisions S100: most custom gate
rooms are special-function or boss rooms without battles (fully hand-authored
"pseudo-gates" are ordinary rooms + doors — not this feature); "at most once per
dive" wanted; saving replicates vanilla (can save in special rooms inside gates,
not on random floors, not in boss rooms); the first floor stays the gate's own;
music: the gate's OR the room's own; the example project serves `gate_rotation`
on Villager floors 2-3 at 50 %.
- **Gates tab** (`editor2/app/gates_tab.py`): left, the 32 gates with ROM names
  and floor counts (★n = rules); right, the gate line (floors, boss room, depth
  tier, floor-type rows), **Custom rooms in this gate — tried top-down** (room,
  floors, chance, once / flag conditions, "room ready?" with the readiness notes;
  Add… / Edit… / Remove / ▲ ▼ / Open room), and the **Floor plan**: every floor
  with what the game serves in ONE dive — each custom room's chance of being the
  one served, computed floor by floor through the dive (an exact walk over which
  once-per-dive rooms were already served, like the engine's mask), then the
  vanilla remainder ("maze", or on floors 3, 6, 9 … "maze, or a special room
  (~50 %)"; "boss floor"); a tick box switches between "flag conditions hold" and
  "do not hold" (flags changing mid-dive are not modelled). The rule dialog: room
  (with its readiness), any floor / floors a-b (range limited to 2 .. floors-1),
  chance 1-100 %, "at most once per dive" (ON for a new rule — S100 r2), flag conditions (+ New named flag…).
- **Rooms tab**: inspector group **"Inside gates — served as a gate floor"**
  (`rooms/gate_panel.py`): where the room is served, the **arrival** cell
  (Selected cell / Clear; the canvas shows a draggable teal **G**), the Stairs down
  count, **saving allowed here**, **battles** (off / follow the gate — the dive's
  own monsters / fixed pool, refused for gate rooms), **music** (no song = the
  gate's music keeps playing; a project song; or a raw id), readiness, and
  "Gates tab…" (opens the gate serving it). **Stairs down** is placed from
  Selection → More ▾ → "Stairs down here" (purple **S↓** marker, draggable; the
  object panel explains it); the World graph skips stairs rows.
- Every edit is one undo step (SnapshotCommand); `EDITOR_REVISION` 'S100' (r3: 'S100r3').

**As built S101 (P3.7b part 2, first half — custom boss floors; built,
PyBoy-verified, NOT yet user-tested):**
- **Gates tab → "Gate settings"** per gate: *floors* spin 2-99 (incl. the
  boss floor; "Vanilla" resets), *boss floor* combo = vanilla / another
  gate's vanilla boss room (`vanilla:$xx`) / any custom room (⚠ no arrival
  cell) + *Open room* + a readiness line (arrival, saving, song); *hand-made
  gate* checkbox (rules may take floor 1); *Project enemies…*. The list
  shows the project's floor count, ♛ (boss set) and ✎ (hand-made); floor
  plan and rule dialog use the project's floors / first floor.
- **Enemies dialog** (`app/enemies_dialog.py`): project enemies (EID 519+)
  added from a vanilla row (bosses first); name, species, level, exp, six
  stats, joins? = always / sometimes (tier 1-6) / never, join version,
  skills ×4, AI weights; *Make join version* (stats halved, always joins).
  Edits a scratch copy → one undo step on OK.
- **NPC sprite picker → Monsters tab**: every safe species with its
  captured thumbnail (filter by name); picks `('monster', species)` → NPC
  `monster` field ($F0). Canvas and NPC panel draw the species
  (`MonsterCache`, key $1000 + species).
- **Conversation dialog** (`app/rooms/conversation_dialog.py`): a tree of
  steps (Ask → If YES / If NO, If flags… → Then / Otherwise), + Add step ▾,
  ▲▼, Remove; per-kind editors — text boxes with the in-game preview, flag
  lists (+ New flag…), Battle (1-3 enemy pickers: your enemies ★, vanilla
  bosses, all vanilla rows; *Enemies…*), Helper (destination room: Castle
  throne or a custom room + screen / cell; landing cell; sprite, default
  $21 Watabou; optional text), Move, Stop; a problems line gates OK. Opened
  from the NPC panel (*New conversation…*, *Edit talk…* on a conversation)
  and the "Inside gates" group (*Arrival conversation…* = the room's entry
  script, all screens or one; warns that it runs on every arrival).
- "Inside gates" shows *Boss floor of: …*; boss rooms default to no saving
  and need a way out (a helper / move step or an exit), not Stairs down.
- `EDITOR_REVISION` 'S101'. Test: test_canvas v8 (`--only-v8 [--rom]`).
- **r3 ('S101r3') — Help tab** (`app/help_tab.py`, topics `editor2/help/NN_*.md`,
  first `# ` line = title, search filters by text, Help → Editor help = F1;
  `_revision.md` must equal `EDITOR_REVISION` — test_app enforces it;
  ROADMAP P3.H: build out + keep current, SESSION_PROTOCOL wrap-up item 7).
- **r2 ('S101r2'):** the helper editor's landing = "lands next to the player —
  on their left, turned to them" (default) or a fixed cell; default sprite
  $39 Warubou (the button says so; $21 = Watabou (vanilla)).
- **S100 r3 (user 15:11; built, NOT yet user-tested).** "Stairs down here" also
  PAINTS the cell with the vanilla next-floor well (`gates.WELL_SRC_MAP` $51,
  slots $2C-$2F; its plain surround replaced by the floor already on the cell,
  so it sits on any floor in the cell's palette), brought into the room's
  tileset once and listed in its metatiles as "Next floor down (well)"; if the
  tileset is full the stairs still work and the status line says why. The
  gate group moved OUT of Room / screen / selection into its own foldable
  section **"Inside gates (gate floor)"** (hidden for vanilla rooms; the
  splitter state key is now `ui/rooms_right_split5`). Every inspector combo is
  sized to a short minimum (`inspector.narrow_combo`, popups keep full texts):
  the animation combo alone had made the inspector ~1,500 px wide.
- Acceptance (machine half MET): test_canvas v7 `--rom` (GUI authoring on a
  fresh project → PyBoy from a scripted new game) + test_compiler S100 cases;
  the demo ROM on the user's save (GATE_GENERATION §7.6 "Measured end to end").
- Part 2 (open, ROADMAP P3.7b part 2): per-gate settings (floor count, floor
  weighting rows, depth tier, monster-pool binding), a custom boss floor
  (template + boss fight/join + no saving), gate entrances / unlock triggers.

**As built S115 (ARC NG / NG1 — new gates; built, PyBoy-verified, test ROM USER-CONFIRMED 2026-10-03 12:39 ("Excellent, confirm works");
help `60_gates.md` "New gates"):**
- Gates tab: the list = the 32 vanilla gates + the project's new gates (NEW, orange,
  tooltip "a copy of gate n"); **New gate…** (dialog: copy of [vanilla gate], name,
  floors — default the source's) → the next free number 32-95, selected; **Rename…** /
  **Delete** (new gates only; Delete confirms and removes the gate's custom-room rules and
  entrances; one undo step). The head line names the source; the sub line lists the
  entrances ("⚠ no entrance yet — Rooms tab: …" for a new gate without one). Gate
  settings work unchanged on new gates; the boss combo's "Vanilla — …" item is the
  source's boss room, marked "(⚠ runs that gate's story scripts)"; other gates' vanilla
  boss rooms stay offered.
- Rooms tab: Room / screen / selection → More ▾ → **"Gate entrance here…"** (pick a gate,
  new gates first) writes the vanilla portal exit row (`gate:N`, gate_flag 1) and paints
  the next-floor hole (`paint_well`, like Stairs down); the object panel shows **Gate
  entrance** ("gate N — name, floor 1"); the canvas tooltip says "gate entrance → gate N".
  The World graph does not draw gate entrances as map links.
- Encounters tab → Gates: new gates at the end of the list ("NEW (copy of gate n)"); their
  floors start on the source's rule. Rooms tab "Inside gates": served-in / boss-of names
  include new gates.
- Not yet: a new gate's own floor types / depth tier (the source's), entrance conditions
  (NG2), fully custom gates (NG3).

**As built S117 (ROADMAP NG2 — swirls / cleared; built, PyBoy-verified, NOT yet
user-tested; help `60_gates.md` "Swirls and cleared").** User: "Make is as simple and
straightforward in editor as possible. Boss cleared - no swirly. Boss cleared BUT we are
inputting new boss or redirecting to new gate - swirly."
- Nothing to set by hand: **"Gate entrance here…"** now also adds the spinning swirl
  object (an NPC entry with `swirl_of: N`, shown while gate N is not cleared) and paints
  the still swirl (`paint_swirl`, room $24's swirl metatile borrowed into the room — the
  S115 hole picture is gone); the status line says when the screen had no room for the
  object (8 NPCs) or the tileset no room for the picture. Delete either freely; removing
  the exit removes its swirl.
- A vanilla gate given a custom boss floor: its vanilla portals' swirls spin again until
  the new boss is beaten (automatic — `VanillaNPCExtTable`, PROJECT_COMPILER §2.32).
- **"Lead this portal to another gate…"** (Rooms tab, a vanilla room, a portal exit
  selected; inspector button) → pick a gate, or "(back to the gate the game gives it)"
  to undo; the swirl follows the new gate.
- Gates tab: the sub line names the gate's cleared flag ("cleared flag $0011 (the game's
  own) — its swirls stop when its boss is beaten" / "cleared flag $17C0 — its own (a new
  gate) …", and for a re-bossed gate that its vanilla flag is set too) and lists re-routed
  portals among the entrances.
- Flag pickers everywhere (state rules, talks, conversations, encounter variants) list
  **`gate:N cleared — name`** (`rules_panel.well_known(doc)`).
- NPC entries accept `shown_when` (flag terms) in project.json — S120: authored in the
  NPC panel (*shown when* → **Flags…**: lists of flags that must be ON / OFF,
  `ShownWhenDialog`, `Document.set_npc_shown_when`) — the swirl uses the same mechanism.

**As built S120 (ROADMAP P3.7b part 2 — maze floors; built, PyBoy-verified, NOT yet
user-tested; help `60_gates.md` "Maze floors").** Gates tab → **Maze floors** group:
*maze look* / *special rooms* / *contents* — 16 rows each, every row named by the gates
that use it and what it rolls (`gates.row_summary`), the maze look with the row's floor
types as the game draws them beside the picker (`extracted/gate_floor_types/ft_NN.png`,
measured); *item tier* 1-3; **Vanilla** = the gate's own rows. One undo step each
(`set_gate_setting` maze_row / special_row / contents_row / depth). The right-hand panel
now scrolls (the groups no longer squeeze each other on a laptop screen).
**Rooms tab (S120, ROADMAP P3.4):** More ▾ → **▶ Play the game here (last build)** opens
the cutscene Playback window on the selected cell of this room (`cutscenes.room_recipe` +
`RoomOnly`; a new game, or the save picked on the Cutscenes tab).

### 5.1c Triggers (v2.1 — first-class concept, user spec S90)

Authored as sentences: **"When [flag set / quest state / item owned] →
[NPC dialogue variant / room state advance / NPC appears/leaves /
encounter pool variant / exit opens]"** — created from the thing being
affected (click the NPC → "add triggered variant"), never by hand-
editing shared data. Compiles to proven mechanisms: flag-conditioned
script branches (built), step-counter state advances (decoded; states[]
[G-G]), NPC show/hide (both mechanisms decoded), auto-allocated named
flags (built) — plus ONE new backend piece: **flag-keyed encounter-pool
variants** [G-O], a small extension to our own bank-`$71`
`RoomEncTable` resolver (touches nothing vanilla). The Progression tab
lists all triggers globally; the room inspector lists the local ones.

### 5.1d Cutscenes tab (as built S118 — ROADMAP P3.8 part A; built, NOT yet user-tested)

User direction (S118): "Reading in, displaying and playing back all existing cutscenes
in all relevant rooms … the intro … Cutscene playback window, where you can playback
vanilla and custom cutscenes. Include skipping text boxes as an option" — then on the
audit: playback is the real game "if I don't have to navigate to cut-scene in-game";
start state "might depend on cut scene"; text auto with a manual toggle; sound yes;
vanilla cutscenes are edited by CLONING the room (no in-place override). The editor
half (authoring) is part B.

**Model (headless, `editor2/core/`):** `script_ops.py` — the 102 opcodes' names,
params, kinds, sentences and the measured movement programs (BANK04_SCRIPT_ENGINE
"Script opcodes as measured (S118)"); `cutscenes.py` — the vanilla scripts decoded
from the ROM (banks $0C-$0F; positions = the live script counter), the project's
scripts as the compiler lowers them (`ProjectCatalogue` runs `Project`'s own lowering:
talk / conversation / shop / quest scripts, cloned rooms' raw ops; RAM symbols from
the build's game.sym), SCENES (every branch that shows something; path conditions
from the script start; triggers from the room data: entry / NPC talk / examine /
step-on), the actor model (positions / facing / shown per step) and the RECIPE that
sets a scene up; `CHAINS` (the intro). `playback.py` — the game itself (PyBoy) from a
cached base state per ROM (new game, or the author's .sav via CONTINUE), the recipe
applied, auto text / YES-NO / naming screen / D-pad, the live script position.

**Tab (`editor2/app/cutscenes_tab.py`):** left — Chains / Your rooms / Game rooms,
"Only scenes where actors move", search (texts, names, steps); middle — the header
(room, script, trigger, Plays when, notes, chain), ▶ Play / Record frames / Play on
(your last build / the original game) / Start from (a new game / my save file), the
step list (colour = kind, tooltip = the opcode's meaning, double-click a branch = its
scene), the full text of a text step; right — the step's picture: recorded from the
game (a background QThread plays the scene silently and keeps the last frame of every
step; one recording at a time) or, without PyBoy, the room render + the model's actors.

**Playback window:** 480×432 game picture; Pause / Frame ▸ / Restart / Next scene /
speed 1× (sound, audio-clocked through music_tab.SongPlayer) 2× 4× 8× (no sound);
Auto text + read time (frames a printed box stays) + the YES/NO answer; Auto D-pad;
Sound; keys (arrows, Z/Space = A, X = B, Enter = Start, Backspace = Select) for manual
play; a set-up log; the storyboard follows the game's step. A chain plays its scenes
in order (2 s after a scene's script ends; a scene that changes room simply carries on).

**S118b (the user's first look: "the wrong NPC jumps down"; "some 'cutscenes' are just
text boxes … egg evaluator"; "playing some cutscenes doesnt do anything … old man room";
"are 'play' for per-script line or entire window? Unclear"; "can you edit any of
this?"):** the ROOM STATE is chosen from where the game writes it (BANK04_SCRIPT_ENGINE
"Room state (S118b)") and named in the header; "Only scenes where actors move" = a walk,
a movement program or an NPC shown / hidden (`cutscenes.moves` — turning and the player's
own "shown" no longer count: 218 of 519 game scenes); titles skip the housekeeping step;
a walk-to that moves nobody says so in the header (the Old Man Gate Room: he already
stands there); **▶ Play scene** (the whole scene) and **▶ From this step** (the steps
before the selected one run fast — 24 frames a tick, no sound, text skipped — then normal
play). Editing = part B (not built).

**S118c (user: "Yeah obviously" — the copied room must behave like the game; "I really
would like to step through animation step by step"):** copies of game rooms follow the
game's room state (PROJECT_COMPILER §2.6 "S118c"; Rooms → State rules → *Follow the game's
room state*); the Playback window's **Step ▸▸** runs until the scene's next step is
dispatched (the server registers the `$04:$5613` hook on the first Step; steps that take
no time share a frame and are logged together) and **◂ Step back** restores the state
before it (up to 400 kept in the game process); the recorder keeps ONE picture PER STEP
(the frame the game ran it in) so the storyboard steps picture by picture. PyBoy stays the
engine: the scenes are the game's own code (sprites, movement programs, text, palettes) —
a model can only approximate them (the census shows where it does).

**S118e:** View → **Mute game playback** (⌘⇧M; QSettings `playback/mute`; overrides
every Playback window's Sound box, applied live); the bedtime scene from a real new game,
gate arrivals, walk-in (BANK04 "Where the player starts").

**S118d:** entry scenes reached through another script's room change are set up the way
that script leaves the game (BANK04 "Entry scenes reached by another script's room
change"); a crash-RESET is reported in the Playback log; test_app clicks through the tree.

**The game runs in its own process** (`editor2/core/playback_server.py`): the Playback
window and the frame recorder talk to a child `python3 -m editor2.core.playback_server`
over pipes (one JSON command per line; answers = length + JSON header + payload: the
RGBA frame, int16 audio, or the recorded PNGs). Every call has a timeout (10 s for a
batch of frames); a game that stops answering is killed and reported in the window —
"the game stopped answering (it crashed in this scene) … the editor is fine" — and
Restart starts a new one. Measured S118: a scene set up from a synthetic state can
crash the game, and PyBoy then never returns from the frame (KEY_LESSONS S118). One
cached start state per ROM, save file and sound mode (a state saved without sound plays
back silent).

**Verification:** `tools/census_cutscenes.py` plays every vanilla scene through the
same recipe and checks the position model at every wait (`extracted/cutscene_census.json`;
S118b: 519 scenes, 516 reached, 0 hung, 1 step on an empty NPC slot, 3,989 / 3,998
model checks exact); test_app drives
the tab, plays the intro in the Playback window and kills a hung game.

**S121 — the Milly hook (ROADMAP P3.16 + E7; built, NOT yet user-tested).** Cutscenes tab
→ **Milly hook…** (`editor2/app/milly_dialog.py`): the tick "Apply the Milly patch",
where she arrives (one of the project's rooms, screen, tile on the screen's picture,
facing, "arrive spinning"); "Roots room (Milly)": **Create the roots room** (one undo
step; becomes the arrival when none is set), *Warubou leads her to* (the scene's last
`move` step: Castle, the project's rooms, every game room), **Edit the scene…** (opens it
in the cutscene editor — Warubou's four boxes, the walks). OK = one undo step; a problem
the build would stop on is said at once. The cutscene editor: **Name the hero** under
"Text and choices"; `move` offers every game room; `hook:milly` / `hook:milly_arrived` in
the flag lists. Text previews draw the default name as the build does (MILLY only with the
hook on — `textenc.use_hero_glyphs`, re-applied on every structural edit / undo). Help
`64_milly_hook.md`.

**S152 — New game… (ROADMAP E3 a2; built, PyBoy-verified by `tools/walk_opening.py`,
USER-CONFIRMED 2026-10-18 17:20 ("Great it all works", on r3)).** User: "editor probably SHOULD have that capability. New game -> where to start
-> etc." Cutscenes tab → **New game…** (`editor2/app/newgame_dialog.py`, model
`core/newgame_doc.py`, compiler `core/newgame.py`, PROJECT_COMPILER §2.60): *The game starts
in* the game's intro / one of your rooms (room, screen, tile on the screen's picture with
**S**, facing); *The original game's story* as it is / as after the original opening; the
intro + "as after" without the Milly hook is refused in the dialog (and by the build). OK = one
undo step; it re-opens on what was saved. Same session: the service dialog's farm keeper box
**hands over the first monster (once)** (species, level, words + speaker, the flag, "the player
names it") and the Give a monster step's **straight into the party** / **the player names it**
ticks (cutscene editor + conversation dialog). Help `75_opening.md` — every step of an opening
made in the editor, written from the S152 demo project (`examples/s152_opening_demo/`).

### 5.2 Monsters tab

Species list: 221 vanilla + custom (ids 221-239, S105 G3; Gorbunok proven end-to-end).
Per species — every knob is a decoded, proven surface:
- **Stats & growth** (info table `$03:$4461` 43 B rows; enemy-stats
  `$14:$4C1D` 25 B rows), family, joinability, exp — vanilla edits ship
  via Layer A-lite emitters [G-D]; the randomizer already reads AND
  rewrites these tables (`randomizer/romdata.py`, `randomize_rom.py`) —
  reuse, don't re-derive.
- **AI weights** (`ai_weights` → category bases through the creation
  roll, decoded exactly S87) — edited with a plain-language explainer
  and a live behavior preview from the simulator (§5.9), because a raw
  0-255 4-tuple is meaningless to an author.
- **Skills learnset** — learn level + stat reqs + prereq chain
  (`SkillLearnReqTable` decoded; natural-learn proven for custom ids).
- **Battle sprite** — select existing or **upload PNG** → `sprite_codec`
  (semantic round-trip proven on all 442 streams) + overflow banks +
  the 8-byte `MonsterBattlePalettes` editor (GFX-1/2, user-confirmed).
- **Follower sprite** — select one of the 155 layouts (reassignment =
  level-1 repoint) or custom art import; the 8 parallel gfx-ID tables
  repointed together by the built tool (GFX-3/4, user-confirmed).
- **Library/lineage/name** — name tables, library text, lineage chain
  (proven in the Gorbunok arc); coherence Set 3 enforced live.
- **Family assignment + family icons (v2.1)**: reassignment built (B6,
  user-confirmed); the **Spirit** 11th family exists with icon shipped
  (B9; tab wiring open). The family "name" IS an icon (B8 trace), so
  "new PNG for the Spirit family" = a **family-icon editor** (PNG →
  tile pipeline → the icon slot) [G-P].
- **Follower visualizer (v2.1)**: all-4-direction walk preview over the
  155-layout library (port of the existing follower_frame_picker tooling
  into Qt), used by both the picker and custom-art import.
- ~~**KNOWN DEFECT (v2.1, user-reported S90)**: custom sprite BACKGROUND
  renders pure white where vanilla's is slightly creamy~~ — **RESOLVED**: the
  S106 sheet import puts the cream ($6BFF, index 1) behind every pose; the user
  on the S106 r2 ROM (2026-10-01 13:17): "background colour is perfect"
  (the S90 sprite was most likely the S21 Clam POC, purged S105).
- Custom-species creation = the Phase N pipeline behind a "New species"
  wizard (ids 221-239). Capacity meter: slots used / 19, plus the
  bank-$41 name budget (292 B, `species.text_layout` says whether the
  names pack) and bank $7E (16,307 B of art streams).
- **Backend as built S105 (P3.9b):** `project.json custom.species`
  (PROJECT_COMPILER §2.21) — name, short name, info (`clone_from` + the
  `gamedata.monsters` fields), `description_from`, battle art + palette,
  follower art + `walks_like` (a bank-$11 layout donor 128-214; S107 2b: or a
  walk `layout`, any of the 155) + palette;
  the recipe display is derived from the breeding table; enemy rows are
  project enemies. The wizard writes this section. Capacity (S105 G3):
  **19**, ids 221-239 — the game's ceiling (followers never work past 239,
  240+ collide with the breeding family codes). The NPC
  Monsters picker / Enemies species list already include the project's
  species (no thumbnail yet: render it from the species' follower art).

- **As built S106 (ROADMAP P3.10 part 1; `editor2/app/monsters_tab.py`, model
  `editor2/core/monsters.py`).** Left: every species with its walking sprite —
  your new species (+ "New species from a sprite sheet…", meters: slots / 19,
  bank-$41 name bytes / 292, bank-$7E art bytes), the 215 originals, the 6
  combat-only. Right: battle pose + animated 4-direction walk, then three pages.
  **Species** = the 43-byte info row as forms (family via the same validation as
  the Families tab; exp curve with level-99 total + "used by N"; growth curves
  per stat with a 6-line chart; resistances labelled none / some / strong /
  immune; reset) — writes only differences (`gamedata.monsters`, or a new
  species' `info` against its `clone_from`). **Where you meet it** = the decision
  the audit made with the user: a species has no stats or AI, so the tab lists
  every ENEMY ROW of the species (effective pools from the project, bosses + join
  rows, arena, coliseum / random / mimic / script battles, starter, project
  references) with editable level / stats / exp / joins / AI weights / battle
  skills (`gamedata.enemies` sparse, project enemies in `progression.enemies`).
  **Name & art** (new species): name, nickname, description donor, walking
  palette, battle colours, re-cut, remove (refused while referenced).
  **Sprite-sheet import** (`app/sheet_import_dialog.py`, core
  `core/sheet_import.py`): the sheet zoomed with every monster outlined; click
  one → red pose box (move / resize), six cyan / blue frame squares (move),
  arrow-key nudge, "Add boxes here" for a missed monster; right side = what the
  game draws (48 × 48 pose standing 2 px above the floor on cream; 4 colours —
  black, the cream (backdrop AND light parts, as every original pose; S106 r2),
  2 fitted free colours — click to change; walking in the closest of
  the 8 OBJ palettes, pickable); stores art streams, copies the sheet into
  `assets/sheets/`, records `source` boxes so "Re-cut" reopens them. Previews
  come from `core/sprite_render.py` (original species from the extracted art —
  == the PyBoy census; new species from their streams), and the canvas / NPC
  picker thumbnails use the same renderer (one species source). **S106 r3:**
  "New enemy row for this monster" + "Put the selected row in a gate…" (one
  encounter list at a time: slots, chances with the real chance after the
  running-sum cut, exactly 100 %, max in a group for 2-3 monster lists) — the
  §5.5 Encounters tab remains the cross-view. Part 2 (art of the original
  species) and part 3 (renames) are ROADMAP boxes (both built: S107 / S108, below).

- **As built S107 (ROADMAP P3.10 part 2a — art of the ORIGINAL monsters;
  model `MonstersMixin.original_art / set_original_art / set_original_art_props /
  reset_original_art / art_capacity`, compiler `editor2/core/art.py`).** The
  **Name & art** page now opens for the 215 original monsters too (TERRY? and the
  summons have none — PROJECT_STATE Iron Rule 8): **New art from a sprite
  sheet…** = the S106 sheet dialog in mode `original` (same boxes / colours /
  walking palette; the cut is remembered in `gamedata.art.<id>.source` and
  reopened next time), **Battle colours** (c0 / c2) and **Walking palette** work
  on the original art too (colours-only edits), **Back to the original art and
  colours**. The name fields stayed hidden for originals until part 3 (S108, below). The
  species list, the battle / walking previews and the canvas thumbnails draw the
  project's art (`sprite_render.original_art`); the meter under the list shows
  the art banks' bytes (49,149 B, $7F/$7C/$7A). Writes only what differs from the
  original game; each action one undo step (the asset files are snapshotted).
  Walking art always uses layout 0 here (2a USER-CONFIRMED 2026-10-01, except
  the still library icon → 2b); the family-icon editor (G-P) is 2c.
- **As built S170 (the user: "expand the monster graphics"; PROJECT_COMPILER §2.77).** All 215
  original monsters can be re-arted: past the three art banks the art goes on in the ROM space
  (banks $80+, the last kind), stored compressed. The Monsters tab's meter: "New art for original
  monsters: N / 49,149 bytes (+ M in the ROM space)"; the Name & art note says all 215 can have new
  art and where the bytes went; the Capacity tab's row has no limit of its own ("the ROM space row:
  the ROM is full"). Built S170, NOT yet user-tested.
- **As built S107 2b (ROADMAP P3.10 part 2b — walk styles; core
  `editor2/core/walk_layouts.py`, PROJECT_COMPILER §2.23 "Walking layouts";
  USER-CONFIRMED 2026-10-01).** The sheet dialog (all three modes) packs the walking
  art for a **Walk style** = one of the game's 155 layouts instead of always
  layout 0: the list ranks all 155 by the pixels the game would draw differently
  from the sheet's six frames ("· 0 px off" = exactly the sheet's animation) and
  names who walks that way ("layout 2 — walks like Pteranod, MistyWing …");
  tags "its own" (the monster's original layout) and "copied into bank $10 / $11"
  (the follower bank lacks it — the compiler copies it, PROJECT_COMPILER §2.23).
  The best is preselected; a manual pick sticks while boxes are nudged (the
  ranking is redone 0.35 s after a drag rests; a new monster resets to best).
  Two walk previews: **In the game** (the packed art through the chosen layout,
  4 facings, A/B at ≈ 4 Hz) and **On the sheet** (the six cut frames, left =
  mirrored side) — the S24 "4-direction visualizer over the 155" is this pair.
  Result: `follower.layout` in `gamedata.art.<id>` / `custom.species[]` (a new
  species' `walks_like` is dropped; re-cut preselects the stored style). The
  model refuses (before writing) layout copies over a follower bank's free tail.
  The walk previews everywhere draw entry 0 on top (CGB OAM priority) with the
  entries' own Y-flip (`sprite_render.follower_frames`, S107 fix). Picking a
  layout for the ORIGINAL walking art is not offered: that art is packed for the
  monster's own layout, another layout would scramble it.
- **As built S108 (ROADMAP P3.10 part 3 — names / default nicknames /
  descriptions; model `MonstersMixin.monster_names_effective / monster_text /
  set_monster_text / reset_monster_text / text_capacity`, compiler
  `editor2/core/monster_text.py`, PROJECT_COMPILER §2.24; built S108 — the
  test ROM USER-CONFIRMED 2026-10-01, the tab itself test_app-verified, not yet run
  on the user's Mac).** The Name & art page's **Name and library text** group is shown
  for every monster with a page (originals 0-214 and new species; TERRY? / the
  summons still have none — Iron Rule 8): **Name** (≤ 9), **Default nickname** (≤ 4;
  what the join naming screen pre-fills), **Description 1-3**, **In the game** (the
  three lines in the ROM font, bank $4F; cells past 18 red), a note with what
  changed, the cell counts and the three byte meters (names / nicknames /
  descriptions — spill beyond a block is allowed, the build says when it is full),
  **Back to the original name and text** (originals), **Texts that name it… (N)**
  (opens the Dialogue tab filtered on this monster, old + new name; S150: the Text tab's
  Dialogue page). New species: the
  three lines are its OWN description; left empty, "Library text of" picks another
  monster's. Every species list in the editor reads `monster_names_effective()`
  (renames included). Each edit one undo step, validated by the compiler's model.
- **Dialogue tab (as built S108; `editor2/app/dialogue_tab.py`, model
  `editor2/core/dialogue_index.py` over `extracted/dialogue.json`)** — the read-only
  seed of P3.6 (§5.6): every text the game can show (2,560 text ids — the id → bank
  map measured in PyBoy, TEXT_SYSTEM "Text id resolution" — and the text tables:
  battle / field / item / spell messages, item / skill / monster descriptions).
  Search (words across line breaks, `$id`, `$bank:$addr`), a kind filter, **Names a
  monster** (word match incl. plural / possessive, case-sensitive, under the old and
  the new name; the hits highlighted), the full text with "also shown as" ids, and
  **Save as text file…** (the current list). Renames do not touch these texts; the
  tab is where the author finds them (user S108).
- **Text tab (as built S150 — ROADMAP P3.6 / Phase F T-author; built, PyBoy-verified,
  USER-CONFIRMED 2026-10-17 08:46 ("I confirm everything works"); `editor2/app/text_tab.py` replaces `dialogue_tab.py`; model
  `core/gametext.py` + `core/gametext_doc.py` + the codec `core/textmark.py`, the S108
  `core/dialogue_index.py` kept for the lists; help `56_text.md`)** — every text above is
  now EDITABLE, any length (user: "Everything but differentiate by tab within editor.
  Samesize NOT preferred"). Six pages (a `QTabWidget`, a `GroupPage` each): **Dialogue**
  (the 2,560 ids; + Names a monster), **Battle**, **Items**, **Menus & field**,
  **Credits**, **Other tabs** (the monster / skill descriptions, read only — the Monsters /
  Skills tabs own them). Each page: search (words; `$0123` / `#12` = an exact id / row), the
  kind combo, **Edited only** (✎), **Save as text file…**. Below the list: the markup field
  (`QPlainTextEdit`; a new line = the next box line / row, ▼ = the box break, `{tokens}` —
  TEXT_SYSTEM "Edited game text"), the picture in the ROM font beside it (`render`: dialogue
  as 2 × 18 boxes, a table's text as rows; cells past the box red), the warnings, **Apply**
  (Ctrl+Return; one `SnapshotCommand`), **Original**, **with its copies** (ticked: every id
  that showed the same string gets the edit — `set_game_text(…, only_this=False)`), **▼**.
  Capacity row `game_texts` (tab Text). The S108 search / Names a monster / export work as
  before on the Dialogue page.

### 5.2d Resistances tab (as built S159, ROADMAP E16)

User (S159): "a proper resistance table visualizer and setter … properly set out of all
possible options … Stat resistances need to be separated from elemental resistances …
Make sure that I can look up which skills fall where, especially once I start fiddling
with skill resistance belonging and move them around". Left: the GRID — every species
(0-219 + new; 220 is the empty slot) × the 27 resistances in six groups (column header =
group + name, tooltip = what it blocks); the name is the ROW HEADER (stays while the columns
scroll); cells coloured by level, `*` + bold = changed; select + 0-3 / Set selected /
Original / double-click +1 — one `SnapshotCommand` (`Document.set_species_resists`);
filters name / family / changed / new / TERRY? + summons / one group. Right: **This
resistance** (the clicked column: subtitle, blurb, the ladders its skills use as a table,
the level counts, the skills testing it) and **Skills by resistance** (the whole map by
group + "Tests no resistance"; right-click a movable skill → Test another resistance ▸ /
Back to its own / No resistance; double-click → the Skills tab). Model
`editor2/core/resistances.py` (PROJECT_COMPILER §2.67). Display names = the stored FAQ names
+ a subtitle ("Fire (Blaze line)", "Heat (Firebal line)", "Accuracy (blinding)"); renaming
the stored names was offered and not asked for.

### 5.2a Families tab (as built S104 r2, ROADMAP P3.10a)

A tab before Monsters (`editor2/app/families_tab.py`, model
`editor2/core/families.py`). Left: the 11 families with their font icons
(`extracted/family_icons.json`) and member counts. Middle: members of the
selected family ("moved here" marks a non-vanilla member); **Move selected
to** + **Add a monster to this family…** (lists every species with its
current family). Right: **Arena-lobby dialogue** — the four vanilla voices
(A Slime / Plant / Zombie, B Dragon / Bird / Material, C Beast / Bug / Devil,
D ???), per family; for Spirit, **8 default names** (4 letters max) with a
one-line explanation of what they are. Writes `gamedata.monsters.<id>.family`
and `gamedata.families.*` — only differences from the original game; each
edit is one undo step validated by the compiler's gamedata model. When the
Monsters tab (5.2) lands, the family combo there uses the same setters.

**As built S107 (ROADMAP P3.10 part 2c, G-P; USER-CONFIRMED 2026-10-01):**
an **Icon** group above Settings (the right column now scrolls): an 8 × 8
pixel canvas (left button paints the chosen shade, right button picks the
shade under the cursor; one stroke = one undo step), four shade buttons
(3 black, 0 dark, 2 light, 1 background) each showing the INFO-page and the
continue-box colour (PyBoy-measured), previews at 4× in both palettes and at
1×, **Import an 8 × 8 PNG…** (brightness order: darkest → 3, then 0, 2,
lightest → 1; transparent → 1; bigger pictures shrunk), **Back to the
original icon**. Writes `gamedata.families.<f>.icon` (model
`FamiliesMixin.family_icon / family_icon_grids / vanilla_family_icon /
set_family_icon`); the family list and the Move-to combo draw the project's
icons.

### 5.2b Arena tab (v2.1 — user spec S90; S109: its own tab)

Rosters are FORMULA-addressed enemy-stats rows (E1 decoded,
HW-verified: `EID = $E0 + 9*group + 3*match + slot`, rows 224-304 +
Monster Grandpa's match 481-483) — so the editor surface is a **tiers × matches × slots
grid** editing those rows directly (stats, skills, `ai_weights` per
enemy) through Layer A-lite [G-D], plus the victory cascade / `$CAB4`
tier flags surfaced read-only from the decoded Arena Lobby scr0.
Bracket SHAPE changes (more tiers/matches) = patching the formula
constants — an expert-mode knob, flagged, not v1 UI. [G-L wires the
authoring schema.]

**As built S109 (ROADMAP P3.10b; test ROM USER-CONFIRMED 2026-10-01 22:57).** Its OWN tab
(user S109: "Its own tab"), after Dialogue — `editor2/app/arena_tab.py`, model
`editor2/core/arena_doc.py` (`ArenaMixin` on `Document`), compiler
`editor2/core/arena.py` (PROJECT_COMPILER §2.25). Left: the ten groups (G-S with
their fee, Starry Night, Monster Grandpa's match; bold = edited, team sizes ≠ 3 listed after the
name). Right: **Entry fee** (classes; spin box 0-65535 + Original fee), **Winning it**
(the per-class victory cascade, read-only — `arena_doc.VICTORY`; flags are P3.14's)
and one card per match (three; Monster Grandpa's match one): **Master** (button with the sprite →
the room-NPC sprite picker: catalog persons + every monster; Original master),
**Monsters 1 / 2 / 3** (team size), the **team table** — one row per slot = its enemy
row (EID shown): species combo + level / HP / MP / ATK / DEF / AGL / INT / exp / AI
weights / battle skills, edited through `MonstersMixin.set_enemy_fields` (the same
rows the Monsters tab's "Where you meet it" lists); slots the team does not use are
grey "(not fought)"; **Back to the original match** (master, size and the three rows).
Every edit = one SnapshotCommand; the model validates with the compiler's own code
(a summon / TERRY? in a fighting slot refused — Iron Rule 8 — also from the Monsters
tab). Not in scope (user S109): bracket shape (fixed), prizes (none — "Only flags
progression"), the arena text (read-only on the Dialogue tab; S150: editable on the Text tab's
Dialogue page like any text id), the victory flags.
Help page `editor2/help/53_arena.md`.

**Your arena (S128, ROADMAP P3.14e3; test ROM USER-CONFIRMED 2026-10-07).** The list's
first row **★ Your arena**: Make your arena (copies of the Arena Lobby + the Arena Battle
room, every state — `your_arena_doc.make_your_arena`); then the two rooms (combos + Open +
Use these rooms), **Back in the lobby** (a CellPicker on the lobby, default screen 1 (4, 4)),
the receptionist's words for a lost match / backing out / a class not open yet (game text
box fields), Remove your arena. Each class page (and Starry Night; not Monster Grandpa's
match) gets the box **In your arena**: opens when (FlagTerms), the won flag (combo + New
flag…), the won words, after a win: lobby / a room (combo + CellPicker) / the hub (Starry:
+ the game's ending; offered or not; offer / YES / NO words). Apply / Clear = one
SnapshotCommand each, validated by the compiler's `resolve`. The Progression & Flags tab
links a lock / won flag to the class page. Help `69_your_arena.md`.

### 5.2c AI ban-list (v2.1 — OPTIONAL, user-flagged S90)

Goal: "this monster/boss knows HealAll but never casts it; never uses
map skills." The decision machine + option lists + rule chains are
decoded (S80/S81) and the per-skill AI lever at record +3 exists, but a
clean knows-it-won't-cast-it switch is NOT yet proven — most likely a
small option-list filter in the AI build path keyed on a per-actor or
per-skill ban table. Banked as an optional measurement+patch box
[G-N]; the UI (checkbox per skill per boss row) ships only behind it.
Field-only skills are already battle-rejected by the S73b mechanism —
that half is done.

### 5.3 Skills tab

The S74 "skill editing surface" (Appendix, kept verbatim) as forms:
name, SKIL description, announce/banner lines, MP cost (BOTH storage
locations edited as one field — the sync is a coherence validator),
learn requirements, damage/tier knobs, animation + SFX presentation ids
(from `battle_animations.json`), field-cast vs battle-only. Custom-skill
scaffolding covers the DATA knobs; net-new ASM handlers remain an expert
escape hatch (patches/), surfaced but not WYSIWYG. The S74 editor-safety
invariants are hard validators.

**S161 (ROADMAP E17; built S161, USER-CONFIRMED 2026-11-02 12:43 ("Test fine I guess", on `DWM-S161-mirror-test-2.gbc`)):** Monster AI → **Preference** for a NEW
skill only (-60 … +60, step 5, bold when not 0; the note: "Enemies judge X as they judge <base> …
then add this"), `Document.set_skill_ai_pref`; the AI judges a new skill as its base (BATTLE_SKILL_SYSTEM
§13.13, PROJECT_COMPILER §2.69).

**As built S110 (ROADMAP P3.11 — the 222 ORIGINAL skills; test ROM
USER-CONFIRMED 2026-10-02, the tab test_app-verified; the custom skills are P3.11c).** `editor2/app/skills_tab.py` over
`editor2/core/skills_doc.py` (`SkillsMixin`); compiler §2.26 + §2.20. Left: the
list (number + name, "(was X)" after a rename, bold = edited, items grey), a filter,
a kind combo (all / skills / battle actions + boss moves / battle items), the block
meters (name bytes incl. spill, SKIL text bytes + the 2,993-B spare). Right, in
collapsible sections (remembered open/closed):
- **Name and SKIL text** — name (1-9), three 18-cell lines with the game-font
  preview (`monsters_tab.text_pixmap`); ids sharing Blank / None say so.
- **MP and learning** — ONE MP field writing both copies (field `$07` u16 + battle
  record +4); Farewell / MegaMagic shown as "All MP" (fixed), StepGuard / MapMagic
  "field-only"; learn level + six stat minimums + "Evolves from" (names or ids, ≤ 5);
  ids $DA-$DD greyed (no learn row — the S100 hazard).
- **Power** — party / enemy min-to-max (typing a min above the max moves the max,
  and vice versa — no popup); a note names the skills sharing this handler.
- **Targets** — one foe / all foes / one ally / all allies / the user.
- **Monster AI** — plan (tag), weight, element (resistance names), damage class.
- **Behaviour** — one checkbox per READ bit of flags7/8/9 (`skills.FLAG_BITS`,
  each with its hover hint), the unread bits / fields greyed (`skills.DEAD`).
- **Looks and sounds** — "its own look" or any of the 222 (other-side donors
  labelled "(other side)", summons "(summon)", tooltips with the warning); **Announced as** = the
  battle line (bank $58 template → dialogue.json), read-only.
- **Who has it** — natural learners, enemy rows, the evolve chain (read-only).
- **Back to the original skill**.
Battle items (176-212) are shown read-only (an Items tab will edit them, user S110).
Every edit is one `SnapshotCommand`; a refused edit (bad name / text / number)
shows the compiler's message and leaves no undo step. Other tabs' skill pickers use
`doc.skill_names_effective()` (renames follow). Help: `54_skills.md`.

**As built S111 (ROADMAP P3.11c / P3.11d — the custom skills; test ROM USER-CONFIRMED
2026-10-02 15:08; the tab test_app-verified).** Compiler §2.27. The list adds the ten
built-in custom skills (224-233) and the project's NEW skills (234-254) after the 222
(kind combo: + "custom skills" / "new skills"; the meters include the custom name / text
regions). **New skill…** asks for a name and a base — only the stock skills the clone
census measured "same" (`custom_skills.clone_bases`) — and takes the lowest free id;
**Delete** removes a new skill (refused while a monster learns it, an enemy row has
it or another skill evolves from it — the message names them). A note at the top
names a new skill's base ("runs Zap's effect"); "Back to the base skill's values".
Per skill:
- **MP and learning** — a **Learnable** box (off = no learn row); MagicBurn / Anchor's MP
  box disabled with the reason (their code spends the MP); prereqs may name custom ids.
- **Power** — for built-ins the min-max boxes, Targets and Behaviour are disabled
  (their handlers set the damage and targets); an **Element** combo (own / none / the 27
  resistances) for every skill that reaches a damage ladder (the element census; others
  greyed with a hint), and the AI's element (record +5) follows it.
- **Looks and sounds** — **Sounds like** next to Looks like (a new skill's sounds follow
  its looks until set); **Announced as**: the stock line (read-only, as S110) for stock
  skills; for custom skills a mode combo (own line / a stock line that names the skill
  — `announce_choices`, the templates vanilla uses with the `{skill}` insert / none) and
  three line edits with `{name}`.
- **Its own numbers and lines** (built-ins only) — (S111b) the ratio fields ("1/3", a
  whole number; original shown beside, bold when changed; a refused value shows the
  compiler's message and leaves no undo step): MagicBurn MP share + damage per MP, Tame
  damage of ATK, Anchor MP charge, Quake own-side share, Mourn bonus per fallen ally;
  Tame / TameMore / TameMost meter, Tremor … QuakeMost power min-max, the Quake banners (allies / flyers, shared by the
  chain), Mourn's boost line, Anchor's four dialogs.
The Monsters tab's skill pickers rebuild when skills are added / deleted / renamed.
Help `54_skills.md` (custom skills, Element, Sounds like, Announce, Its own numbers and
lines, New skills, the limits: 21 slots, names share the bank $41 budget, which bases
are offered and why).

**As built S112 (ROADMAP P3.11e — skill ANIMATIONS; test ROM USER-CONFIRMED 2026-10-02 18:29 ("Fantastic, everything checks out"); the
tabs test_app-verified).** Compiler §2.28, engine BATTLE_SKILL_SYSTEM §11.9. User choices
(S112): new animation slots only (the stock 45 untouched), mashups of stock frames and
tiles (new tile art later), per skill an animation + motion / a screen effect / nothing,
sides as vanilla, the in-editor preview with sound as the test bench.
- **Animations tab** (`editor2/app/anims_tab.py` over `anims_doc.AnimsMixin`; after
  Skills): the list ($2D… + name; ⚠ when it does not compose) with **New…** (a copy of
  a stock animation's steps), **Duplicate**, **Delete** (refused while a skill shows it,
  naming them), **Rename…**, **Up / Down**; the meter line (length in frames and
  seconds, source animations x / 4, tiles x / 128, the skills showing it, warnings); the
  **preview** (`AnimPreview`: 60 fps QTimer over `BA.schedule`, the sprites drawn by
  `BA.draw_frame` at the renderer's X $50 / Y $60 on the battle cream, 2x; sounds via
  QSoundEffect from `extracted/anim_sounds/sfx_XX.wav` — the game's own engine recorded
  by `tools/render_anim_sounds.py`, 16-bit; Play / Stop, Sound, Loop; selecting a step
  shows its frame); the **steps table** (thumbnail + frame / sound / blank, a Frames spin
  1-256 = hold + 1, From); **Add frames…** (`AddFramesDialog`: any stock animation,
  playable, its steps as thumbnails, multi-select, inserted after the selection with
  their timing and sounds), **Add sound…** (the 35 cue ids, labelled by the animations
  using them; plays it), **Add blank**, **Remove**, **Up / Down**.
- **Skills tab → Animation** section: **Shows** = what its look shows / an animation
  (the 45 + the project's) with **Moves** (at the target / middle of the foes / each
  target in turn / flies across) / a screen effect (11 labelled) / nothing; a note says
  what the look shows per caster side and where the choice applies; a preview
  (`PreviewBox`) of the chosen or the look's animation.
Every edit is one `SnapshotCommand`; refused edits show the compiler's message. Help
`57_animations.md` (new) + `54_skills.md` "Animation". Residuals: new tile art; the
projectile "go back" loop is not authorable (copy frames instead).

**As built S164 (built, NOT yet user-tested):** under the skill list, **Enemy AI fixes…** — five
tick boxes (`editor2/core/ai_fixes.TEXT`: each the original rule's bug in words and the fix; off =
the original game), OK = one undo step (`Document.set_ai_fix`) writing `gamedata.ai_fixes`; the Balance
tab follows. The learn note says a custom / new skill with two to five "Evolves from" skills is a
combination (learned beside them); the name meter counts bank $41's region only (the names past it
come from the text banks, ROADMAP E14). The New skill dialog offers the 138 bases of the S164 census.

### 5.4 Breeding tab (edit + simulate — user spec "see randomizer")

- **Table editor**: special recipes (bank `$69` full authoring stack
  B1-B7: overrides + appends + shadow validator) + family defaults +
  family reassignment/rename (B6/B8/B9). Provably-dead vanilla slots
  surfaced as reusable.
- **Simulation panel**: the randomizer's breeding analytics as a live
  view (`randomizer/breeding.py` + `profile_check.py`): per-species
  breeding-tree explorer (what breeds into it / what it breeds into),
  **depth-from-base** per species + the depth-profile histogram vs
  vanilla's measured profile, reachability/orphan detection ("nothing
  can produce X"), and the matcher-specificity trap made visible
  (BREEDING_SYSTEM "Depth is a function of matcher SPECIFICITY"). Edits
  re-simulate live.
- Coherence Set 1 (recipes ↔ library text) enforced as you type.

**As built S113 (ROADMAP P3.12; test ROM USER-CONFIRMED 2026-10-03 00:19 ("Tested, works"); help `58_breeding.md`):**
`editor2/app/breeding_tab.py` over `editor2/core/breeding_doc.py` (`BreedingMixin`) and
the resolver model `editor2/core/breeding.py` (== the game for every pair, PyBoy census —
BREEDING_SYSTEM "The resolver as measured (S113)"). Top: a summary (how many monsters
you get without breeding, deepest depth, how many nobody can get, special rows, rows
that never fire) + **Generate a tree…**, **Work on the whole table** (→
`special.table`), **Original special recipes**. Pages:
- **By monster** — every collectible monster (0-214 + new species) with its depth and
  how you get it (wild / starter / boss join / story gift / project egg reward /
  breeding / nobody); for the selected one: **Made by** (its library recipe + every
  special row giving it, with the number of pedigree × mate pairs each really decides,
  "0 — never fires", hover = the pairs; Add a recipe for it… / Change… / Remove) and
  **Makes** (offspring as pedigree or mate, with whom; double-click navigates). Right:
  **Try a cross** (pedigree, mate, plus, levels → egg + plus + the deciding row), the
  **depth chart** (bars = project, dashed = the original recipes with this project's
  monsters), **Problems** (nobody can get X, rows that never fire, library recipes that
  never give their monster; double-click navigates).
- **Special recipes** — the whole table in scan order (#, pedigree, mate, needs +,
  makes, adds +, from, decides), filter, Add / Change / Remove, removed originals can be
  brought back; edited / added rows bold.
- **Family recipes** — 215 slots: pedigree, mate, "works for n of m", changed; Change /
  No family recipe / Original recipe.
The recipe dialog offers the 11 families (Spirit included) and every species; the
compiler sorts the special table (PROJECT_COMPILER §2.29), so the dialog needs no
position. The generator dialog: **Deepest** 2-40 (S113b, user: "Goes only to depth 6? What if I
want deeper..?" — no game limit; the ceiling is the number of monsters not obtainable
without breeding, shown in the dialog), one share box per depth (Default / Even shares),
seed, monsters to keep; Propose shows the depth chart + counts; Apply = one undo step. Not built: the
offspring's skills / stats in Try a cross (bank $16 entry 4), a gender rule (open
question), live coherence beyond the library text (the compiler regenerates it).

- **Hints page (as built S158 — ROADMAP E15; built S158, USER-CONFIRMED 2026-10-28 13:09 ("Seems to work" / "Happy with results")):** the pool of
  breeding hints = the special rows that can decide an egg (`hints.candidates`), one row per
  cross: number, pedigree, mate, min plus, child, family, riddle, state (gone = ticked but no
  longer in the table, grey). **Mode** Blacklist (default; untick to take out) / Whitelist
  (tick to put in) — both lists kept. Filters: family, find a monster, in / not in the pool;
  **Put the shown in the pool** / **Take the shown out**; **Riddle…** (double-click,
  `RiddleDialog`); **Words…** (every monument's / archive's default words); **Family words…**
  (a family parent's words, ≤ 12, and the (bred) mark, `FamilyWordsDialog`); **Renumber…**
  (numbers from 0 again — "once, before release"). Filled lazily when the page is first shown.
  Every pool edit pins the numbers (`pin_hint_numbers`). **S158r3:** the table's header is
  `Interactive`, filled with updates off and one `resizeColumnsToContents()` (a `ResizeToContents`
  header froze the editor for minutes on the whole pool — KEY_LESSONS S158r3).

**As built S169 (ROADMAP P3.12 residual (a); built S169, NOT yet user-tested; help `58_breeding.md`
"Try a cross: the baby" + NEW `58_raising.md` "Raising monsters"):** a fifth page **Try a cross**
(`editor2/app/cross_page.py` over Qt-free `editor2/core/cross.py`, which only ASKS the S130 raising
model `simulator/raising.py`). Parents: per parent **a typical one** (`cross.typical_parent`: the
species' lowest joinable enemy row of level > 0 — EID 0 is the all-zero empty row —, `raising.create`
then `grow_to` the level; > 8 skills keeps the first 8; no row → grown from level 1 with its curves) or
a monster of a battery save (**Monsters from a save (.sav)…**, `savefile.read_roster`, remembered in
QSettings `breeding/sav`; its species / plus / level fields then disabled). **Pedigree names that are
not yours** (k, 0-6) = `cross.names_not_yours` per save record (bank $16 `PedigreeForeignCount`:
master +$0C, and +$83 / +$8C when +$15 / +$16 ≠ $FF, 9 bytes each against the save's player name
SRAM $017C = `$CA42`), 0 for a typical parent; hand-settable ("(set by hand)" until a parent changes).
Shown: the egg (the resolver, which recipe decided), what each parent knows; the baby — max level
(cap + 2 × plus), P(female) and the resistances that can rise (counted over 2,000 runs of the game's
RNG, `cross.chances`), the six stats ((both) ÷ 4, + k × 2 %), the AI weights (a sum over 255 =
**wraps (game bug)**, the dropped carry of `BreedAIAverage`); the **learn queue** in the hatched
order (`raising.birth`) with each skill's source (`cross.queue_sources`: own kind / the pedigree's
kind / the mate's kind / the pedigree knew X / the mate knew Y) and the level it is learned, and
**Not passed on** (UnevolvedSkillMap $FF, past 25); **As it grows** = `cross.timeline`: the newborn
raised level by level with the model's own gains → learn scan → apply, every skill OFFERED
(`raising.learn_scan(max_known=255)` — the 9th+ known orange: the forget menu), with the end stats.
The By monster page's small box keeps its egg line + **The baby in detail →** (typical parents of its
kinds / plus / levels). Acceptance: NEW `tools/walk_cross.py` — the user's save's 11 monsters, every
ordered pair × 3 (as saved / the pedigree from another master / the mate bred by strangers): the
game's `BreedCreateOffspring` + `BreedBirthFinalize` stub-called on the staged records == the panel
(species, plus, max level, stats, AI, knows nothing, queue; resistances + gender == raising.breed on the
same pin), and the first 12 babies levelled IN the game with the panel's RNG trace: every skill offered
== the timeline until a 9th — 330 breeds, 384 level-ups, 2,694 OK / 0 FAIL; `--negative` (k forced 0)
166 FAIL.
**S169 r2 (the user: "can you have a picture of the resulting monster (egg) displayed? … Also show
the two parents please … if I modified monster graphics it should reflect that"; built S169 r2, NOT
yet user-tested):** under the parents, `MonPic` × 3 — pedigree × mate → the egg, each its BATTLE POSE
through `sprite_qt.species_art` (the Monsters tab's own source: `gamedata.art` streams / colours for
an original monster, `custom.species` art for a new one, else the original game's), scale 2 on the
battle cream, cached per document revision (an art / colour edit shows at the next update); captions
name / nickname / ♂ ♀ (a save's monster) / level / plus, the egg's max level; a parent's tooltip =
what it knows. The By monster page's small box: the three FIELD icons (`sprite_qt.species_icon`),
the baby button on their row. Layout: the baby's line under the egg's (left), Resistances under the
AI table (the six likeliest + "… and N more (hover)"); wrapped labels claim line-based minimum heights
(a word-wrapped QLabel's height is height-for-width, not part of a layout's minimum — KEY_LESSONS S169).
test_app `s169_window_and_cross`: each picture == `species_art` of its species, the icons ==
`species_icon`, a battle-palette edit of the pedigree redraws it (undo restores it).

### 5.5 Encounters tab

Cross-room/gate view of pools: which species at which levels where, per
gate/floor; per-row threat parity vs the author's stat edits
(`audit_threat.py` logic as a service); jump to any room's Encounters
sub-tab. Needs custom pools [G-C]; per-room enable/rate already built.

**As built S114 (ROADMAP P3.13a; test ROM USER-CONFIRMED 2026-10-03 09:52 ("Looks good. Give editor files"); help `59_encounters.md`;
model `editor2/core/encounters_doc.py`, compiler `encounters.py` / PROJECT_COMPILER §2.30).**
User decisions S114: per-gate per-floor lists as an option ("especially if I want to insert
custom rooms with its own encounters"); flag variants for gates too ("great idea"); a
separate rate per room; level ranges now, fight-length numbers later (Balance) — the model
exposes `enc_list_threat_rows` for it; the 'unused gate' does not matter; the new-gates arc
(ROADMAP NG1-NG3) builds on this. The tab, three pages:
- **Lists** — every list (the game's 128 + the project's 128+): "number · first use (+n) ·
  Lv a-b · monsters", bold = edited, grey = nothing uses it; "hide lists nothing uses";
  **New list (copy)** (a byte copy of the selected, named) / **Delete** (refused while
  used). Editor: name (own lists), battle rate (codes 0-7 named very rare … relentless,
  with "≈ N steps between battles outside gates" = the mean over the counter table of
  counter // drain + 1 — S130: was counter / drain, one step short; GATE_GENERATION §4.4),
  monsters per battle (1/2/3 codes + real %), maze size, five slots (Monster… picker over
  your enemies + the game's 486 rows, chance, real chance, most in one battle) — slot and
  size edits are STAGED and written by **Apply** as one undo step only when they add up
  (the compiler refuses a list under 100 %), **Revert**; "Battles it gives most often"
  (`group_odds`, the measured draw); "Used by"; a Balance placeholder line.
- **Gates** — the 32 gates (bold = own plan) with floor counts; per floor a list combo +
  where the list comes from (the game's rule / your plan / this variant); **Show** picks
  the default plan or a flag variant; + Flag variant… / Edit variant flags… / Remove
  variant / Back to the game's rule; a **Shared** warning when a list the gate uses is
  also used elsewhere (copy it to change only this gate).
- **Rooms** — every custom room: No battles / A gate floor's list (gate + floor, pinned) /
  The dive's own list / Its own list; own battle rate (+ steps estimate); flag variants
  table (own list). The Rooms tab's "Inside gates" combo gained "its own list" and the
  inspector line shows the list / variants / rate.
Monsters tab "where met" and the pool dialog read the same live usage (floor counts, plans,
rooms) instead of `extracted/encounters.json`.

### 5.6 Music tab

Song library manager: vanilla songs, the DWM2 31-subsong catalog, **MIDI
import** (`midi_to_song.py`, built S64) with conversion warnings; the
95-slot bank `$74` budget bar; the room-assignment matrix
(`music.room_defaults` + per-room overrides); audition in PyBoy [G-I].
Open engine boxes stay listed in ROADMAP (InitBGM channel-count ext).

**As built S116 (ROADMAP P3.13b; built, PyBoy-verified, NOT yet user-tested;
`app/music_tab.py`, `core/music_doc.py`; help `61_music.md`).** User decisions
(S116): names don't matter as long as every song can be previewed and named;
custom gates and custom rooms need music (random vanilla gates keep theirs);
battle music wanted ("Milayou starry tournament uses different battle music …
more variety"); include the channel-count extension; MIDI import automatic.
* **Audition = the game's own engine, no emulator** (user: "Can you not extract
  songs?"): the ROM0 sequencer runs on `dwm/sm83.py` (`core/sound_engine.py`),
  `core/apu_synth.py` synthesizes, `SongPlayer` streams through QAudioSink
  (push mode). **S116b rewrite** (user, macOS: "stopped early after a few
  seconds … replay froze completely"; built S116b, NOT yet user-tested): the
  sink runs at the device's OWN rate (32,768 Hz resampled in the editor — Qt
  6.10/6.11's CoreAudio sink switches the output device's hardware rate to the
  requested one, and a device reconfiguration stops the stream); the buffer
  (0.4 s) is topped up every 15 ms with exactly bytesFree() (partial writes
  kept) — the S116 player only wrote once a whole 0.25 s chunk fitted, which on
  a small buffer never happens again; stop / replay = `reset()` on ONE reused
  sink (Qt's `stop()` drains asynchronously and the S116 player deleted /
  recreated the sink meanwhile); a stream the system stops is restarted (state
  POLLED each tick — PySide cannot deliver `QAudioSink.stateChanged`, and Qt
  >= 6.10 returns `QtAudio` enums that never equal `QAudio`'s: compare by
  `.name`); audio errors print `[music] …` to the terminal. Census-proven == the game (SOUND_SYSTEM §9). This supersedes the
  "audition in PyBoy" plan above — still within §7's rule: the sequence is
  EMULATED (the game's code), only the analog synthesis is the editor's.
* **Songs page:** every vanilla start id (extracted/sound_catalog.json — kind,
  channels, where the game uses it, an automatic label), the 31 DWM2 songs, the
  MIDI library, the project's songs (bold); filter + search; ▶ / ■ / Save as
  WAV…; a name for any song (`music.names`); Add to the project / Remove from the
  project (clears its assignments); Import MIDI… (automatic; the song file goes
  to `assets/music/<id>.json`, `source.file`). Meters: 95 song ids, bank $74,
  bank $75 bytes. **S147 (ROADMAP ARC CAP5, PROJECT_COMPILER §2.55):** "your songs
  n / 95" (one id a song) + the song data in words (the part past the two song
  banks is in the ROM space the rooms share).
* **Rooms page:** every custom + vanilla room: the game's song, your song,
  "battles here". **Gates page:** every gate (vanilla + new): floors song,
  battle song. **Battles page:** normal / boss / arena / Starry final + a song
  per fight (the first enemy; pick from `enemy_choices`).
* Every edit is one SnapshotCommand; the plan is re-validated after the push
  (a refused edit is undone with the compiler's message).
* Residuals: the rooms table rebuilds ~200 combo boxes per refresh (fast
  enough, could be lazy); no per-channel mute / tempo view; the synth's tone is
  documentation-accurate, not SameBoy-exact.

### 5.6b Shops tab (as built S117 — ROADMAP P3.13c; built, PyBoy-verified, NOT yet user-tested)

`app/shops_tab.py`, model `core/shops_doc.py`; help `62_shops.md`. User (S117): "Do shops
as well while you're there."
* **Shops** (left): the game's five (Bazaar item shop, Starry Night shop, Bookstore, Rare
  item shop, gate-floor shop — edited ones orange) + the project's own ("— yours");
  **New shop… / Rename… / Delete** (project shops; Delete unbinds its shopkeepers, one
  undo step).
* **Items for sale** (right): the list (number, name, price, page when > 4) with an item
  combo (items 1-43), **Add** (after the selected row) / **Remove** / **▲ ▼**, **Original
  list** (a game shop back to vanilla); a line saying where it sells — the game's room rule
  for the five, "Sold by: room (x,y)" for NPC shopkeepers, or "⚠ nobody sells this shop
  yet". Limits enforced: 1-20 items.
* **Item prices** (below): every item 1-43 — editable Buy price (orange when changed),
  "Shops pay" (the game's sell rule), the original price, the shops that sell it.
* **Rooms tab → NPC → "Shopkeeper…"**: pick the shop + an optional greeting (two-line
  boxes; empty = the game's "Item shop. May I help you?") → a `shop` script on that NPC
  (`make_shopkeeper`; re-running it edits the same script).
* Every edit = one SnapshotCommand; the tab refreshes on undo.
* **S117b (built, NOT yet user-tested):** the shop menus in free-colour custom rooms are
  drawn in the menu palette (engine, bank $77 `ScreenPush`); the Rooms tab note above the
  canvas carries **"Sprite limit: …"** lines (`formats.sprite_budget`: a row with > 1 NPC,
  > 6 NPCs on screen — the hardware hides the rest while your party is around; user: "Just
  warning is fine for now, and Ill build around it"); help `20_npcs.md` "Sprite limits".

### 5.6d Items tab (as built S151 — ROADMAP E9; built, PyBoy-verified, USER-CONFIRMED 2026-10-18 11:32 ("Great. Everything works", on r3))

`app/items_tab.py`, model `core/items_doc.py` (`ItemsMixin`), compiler `core/items.py`
(PROJECT_COMPILER §2.59); help `74_items.md`. User (S151): "Lets do items. Lest also do it in 1
session". A tab before Shops.
* **The list** (left): the game's 43 (edited orange) then the project's (green, "— like
  <base>"); **New item…** (pick what it works like + a name; starts with the base's fields),
  **Copy** (a new item with the selected one's fields / lines), **Delete** (project items;
  warns with its uses), **Original** (a game item back: fields, words, battle record); "n of 84
  new items".
* **Words:** name / description as markup with the game-font picture beside them
  (`MarkupField`: the Text tab's codec + `render`, rows style, cells past 9 / 18 red) + Apply.
  A game item's words are the Text tab's Items rows (`set_game_text`).
* **What it does:** **Works like** (project items; the game's items keep their own code), the
  effect in words (`items.EFFECTS` with the power), **Power**, **Used up %**, **Can be used from
  the field menu**, **Asks which monster**.
* **Shops and battles lost:** Price (also the Shops tab's column), Shops pay (the base's rule),
  **Shops buy it**, **Kept when the party loses a battle**.
* **Lines:** the use / result line combos (the game's 48, as words with ‹hero› / ‹monster› /
  ‹item›); project items: an **own** use / result line (markup + picture; empty + Apply = back
  to a game line).
* **In battle:** the game's items 1-37: battle power, + random, can be used in battle (the item
  skill's record, `gamedata.skills.<176-212>.record`); 38-43 "does nothing in battle"; a project
  item: its base's, said in words.
* Where the project sells / gives / checks it (`item_uses`). Every edit one SnapshotCommand.
* The Shops tab's item box, the story widgets (`item_choices(doc)`), the cutscene editor and the
  flag index list the project's items.
* **r2:** the conversation dialog's and the cutscene editor's Give steps carry "No room: the
  conversation stops here / carry on with the steps below" (`on_full`, default stop); the
  step's line ends "— no room: stop here".

**S172 (Foods instead of meats; built, PyBoy-verified, USER-CONFIRMED 2026-11-08 13:17 (r2) and 19:19 (r3) — PROJECT_COMPILER
§2.78):** a tick at the top of the tab, the five pictures beside it as the game draws them (faded
when off) and a line naming each food, what it was and its sprite. `Document.set_foods` is one
SnapshotCommand each way; the names come from `gamedata.text` defaults (the list and the item's
words show them; a name typed on the item wins, `game_text(...)['preset']`). The NPC sprite
picker lists $58-$5C (+ $5F) as the foods when on (`SpriteCache.bind_doc` / `food`). **r2 (user: "allow me
to edit PNG using draw pixel tools same as tile (no flipping or anything necessary, just draw). Allow to apply
and restore default (yours)"):** the five pictures are buttons; a click opens `app/food_art_dialog.py
FoodArtDialog` — the Draw tab's `FramePad` (2 × 2 tiles, zoom 20; left paint, Shift+left fill inside a
quarter, right pick), swatches 0-3 in the food's OBJ palette (0 see-through shown as a dull floor), Undo
stroke (Ctrl+Z, local), previews ×2 / ×4, **Apply** / **Restore default** / Cancel. Apply = one
SnapshotCommand `Document.set_food_art(name, grid)` (a grid equal to the default removes the key: the
project stays clean), Restore default = `set_food_art(name, None)`. The pictures always draw from
`foods.picture(name, pal, doc.data)`; `SpriteCache` keys its food pixmaps on the drawing, so the rooms
redraw at once after an edit or its undo. Drawing works with the tick off too (stored, used when on).

**S157 (ROADMAP E9 — one-only items; built, PyBoy-verified, USER-CONFIRMED 2026-10-26 13:12 ("Great, it works")):** an item
used up 0 % shows a note under **Used up** — permanent = ONE-ONLY (at most one in the bag +
Vault, shops hide a held one and sell one at a time, a give of one held shows the "already
has" line, never in the random gates' tables, always kept after a lost battle) + where it left
the gates (`loot.notes`); **Kept when the party loses a battle** is ticked and locked for it; a
**One-only items** box at the bottom: the project's one-only items and the **"already has"
line** (`MarkupField` in box style, the game-font picture; `{ins 00}` = the item, `{hero}`;
empty / the default = `gamedata.item_rules` removed). PROJECT_COMPILER §2.65.

### 5.6c Services tab (as built S126 — ROADMAP P3.14e1; built, PyBoy-verified, NOT yet user-tested)

`app/services_tab.py`, model `core/services_doc.py` (`ServicesMixin`), compiler
`core/services.py` (PROJECT_COMPILER §2.39); help `67_services.md`. User (S126): the
menus' own lines "editable", the medal rewards "editable!!", "multiple of same instance
is fine. keep in mind ill have multiple different shops with different inventories",
"romhack postgame lines will be totally different anyways".
* **Rooms tab → NPC → "Service…"** (`app/rooms/service_dialog.py`): pick one of the seven
  (each with what it does), its **menu lines** (the game's / a line set / a new line
  set…), optional **first visit** text + the flag that remembers it (made when new); the
  NPC panel shows "Service: …". `make_service_npc` re-uses the NPC's service script.
* **Shopkeeper…** gains *Shop menu lines* (a `shop` line set).
* **Service NPCs** page: every service NPC + every shopkeeper with its own lines (room,
  where, NPC, service, lines / first visit); **Go to** / double-click →
  `navigate_to {'tab': 'rooms', …}`.
* **Menu lines** page: the line sets (New… asks the service and a name; Delete returns
  their NPCs to the game's lines); name, for (the game's NPC), **speaker**, **voice**,
  **every NPC of this kind**; who speaks it; the block's lines (# / the game's words /
  yours, orange = changed, "(re-flowed)" = the game's words wrapped for a longer
  speaker); a line editor with **Apply** / **The game's words**, the problems (red — a
  build error) and the box(es) as the game draws them (`talk_editor.render_box`, the
  game's box rule `services.text_boxes`, inserts drawn `xxxx`).
* **Medal Man** page: rewards table (medals, egg — your enemies first, then every vanilla
  row —, the line; ⏎ / ▸ for line / box breaks), **Add reward** / **Remove** / **The
  game's rewards**; refusals (not rising, > 999, > 8) come back as the model's message.
* Every edit = one SnapshotCommand; the tab refreshes on undo.

**S127 breeding (ROADMAP P3.14e2; built, PyBoy-verified, NOT yet user-tested;
PROJECT_COMPILER §2.40, help `68_breeding_npcs.md`).** User: "monster grandpa (NOT
PRIEST)", NPCs offering breeding with "the ability to randomize to a band (e.g. based on
player level or monsters unlocked)", all four scales selectable, "the band snaps to the
closest hit", the mate's level fixed, a re-roll "every time room appears", "once off
only", "I will place breeding NPCs in custom rooms, breed once, then new dialogue. Or …
they offer breeding only when flags set". Model `core/breeders_doc.py` (`BreedersMixin`).
* **Service… → Grandpa (breeding) / Breeder (my monster)** — the breeder group (r2): *a
  monster at a level you choose* (species + level → `mate_for`, the default), *an enemy row
  as it is* (the project's enemies first, then the game's rows 1-486) or *rolled from a
  breeding pool*; words typed freely (wrapped into boxes); *first words*; *offers only when* (flag names, `!name` =
  OFF) + *not yet* words; *done flag*; *only once* + *afterwards* words.
  `set_breeder_options` after `make_service_npc`.
* **Services tab → Breeding pools** page: pools (New / Delete — refused while a breeder
  uses it), name, the four **scales** (checkboxes), **story milestones** (flag names in
  story order), the **bands** table (name, level, arena, seen, story, mates as `306×3,
  305`), + band / − band / **Apply bands** (refusals come back as the compiler's own
  `check_pool` message), a mate picker **add mate**, **Try it** (spins for the four
  values → "band n "name"" + each mate's chance — `pool_preview` = the engine's choice).
* **Gates tab → rule dialog**: **every gate** and **the chance follows the party's average
  level** (from level / % to level / %); the rules list shows "every gate" and the
  by-level chance (`gates.chance_text`).

### 5.7 Progression & Flags tab

- **Flag manager**: named flags, auto-allocation from the safe pool (S117: 1,968; S124: 1,965 fixed numbers, §5.7 "As built S124" —
  the 16 vanilla spares + the extended `$1000-$179F`; EVENT_FLAGS "Extended flags"),
  usage cross-ref (who sets/reads — `all_scripts.json` branch
  following), vanilla flag map read-only with SIDEQUEST_MAP annotations.
- **Quest editor**: `progression.quests[]`/`enemies[]` (E2, built +
  user-confirmed S70) as forms: condition ladder, YES/NO offer, battle,
  on-win rewards, entry-cutscene gating; quest-EID capacity meter
  (S124: the "12-row tail" is stale — project enemies live in bank $6B since
  S101, cap EID 640). S124 decision: quests become first-class objects compiled
  to conversations / flags (ROADMAP P3.14c), not this legacy lowering.
- **Orphaned-trigger report** (§8) rendered as a checklist per preserved
  island.

**As built S124 (ROADMAP P3.14a; built, NOT yet user-tested)** — `app/flags_tab.py`
over `core/flag_index.py` (PROJECT_COMPILER §2.37). User direction (S124): "Make the
whole thing sensible to work with from the point of view of designing basically a new
game in same engine"; vanilla flags read-only ("most new flags in romhack will be
novel"); "visual clear explanatory flags". Three pages:
* **Flags** — groups: your flags (legacy quest flags marked), gates / worlds cleared,
  the Milly hook, the original game's flags your rooms check, and (on demand) every
  game flag. Counts = places in YOUR game (brackets = the game's own). The details:
  number, saved or not, Problems, *Turned ON by* / *Turned OFF by* / *Checked by — and
  what it changes* as sentences with the place and **open** (Rooms tab on the
  room / screen / state / cell with the NPC selected — `RoomsTab.open_node` takes a
  6th item = the state; the cutscene in the cutscene editor; Encounters
  `show_room_battles` / `show_gate_battles`; the gate on the Gates tab; a game room),
  *In the original game* with the game's own words around each check. Your flags:
  a note (`comment`, commits on Enter / focus-out), Rename… (every use, via the index's
  JSON paths; the number stays), Renumber… (a free number; old saves read it OFF),
  Delete (refused while used), New flag….
* **Triggers** — every "When … → …" grouped by place, filter by kind / words, copied
  game scripts optional; a double-click opens the place.
* **Problems** — grouped: undefined names (the build stops), checks never true,
  checks waiting for the ORIGINAL game's progress (the orphaned-trigger report:
  a copied game room's people branch on arena ranks / Durran / the post-game, which a
  new game never sets), flags on a game number (`$0158`), not saved, never read,
  unused.
**r2 (user: game flag `$0080` "Looks like it just randomly turns on by a million things"):**
every use = WHO (`Use.who`: "talking to Santi at (1, 6)" — the room data's triggers of the
script, named by its own lines only), WHERE (room · screen), WHEN (`Use.when`: the branch's
deciding rung; for checks the path conditions to reach them); the details show ONE entry per
`Use.group` (a script / a place) with its branches folded ("in 9 of its branches: when …"),
and an **In short** line (`FlagIndex.summary`).
**r3 (user: "this should open a SIDE WINDOW PANEL on the RIGHT to show the specific NPC in
the specific room … Rather than moving to a totally different tab. It should also allow
naming all NPCs … and carry that through, both vanilla and in romhack"; "You dont actually
show the correct NPC"):** `app/place_panel.py` `PlacePanel` on the right of the tab (a
splitter; hidden until used, ✕ hides it). **show** (the details), a double-click (Triggers,
Problems) → the place: the room screen rendered at 2× IN THE PLACE'S STATE with every NPC's
sprite (hidden ones faded) and your names as tags, the place's cell outlined yellow, the
picked NPC dotted cyan; ◀ ▶ through `Use.places` of the entry's branches; a Room-state box
(the same NPC stays picked when it stands there in the other state); the NPC list (game
order, spots greyed); **Name this NPC…** (click on the picture or the list; one
SnapshotCommand, `Document.name_npc`); **Open in the Rooms tab** / Open the cutscene /
battles / gate (`navigate`). Fixed with it: `MainWindow.navigate_to` 'game' passes screen /
state / cell, `RoomsTab.open_node` takes them for a game room and `_go_end` keeps the state
(it forced state 0), the NPC there is selected. Names everywhere: the Rooms tab canvas draws
a name tag over a named NPC (`RoomCanvas._npc_names`, `npc_tags`) and its NPC section has a
**name** row with **Name…** (game rooms too — read-only otherwise); the Cutscenes tab's
storyboard actors take your name before the speaker's (`_actors`; `ProjectCatalogue.npcs`
returns `actor`); the index's sentences (`_game_who`, `Place.event`).
Fixed numbers (S124): every named flag carries its number in project.json (migration
on open = the compiler's own numbers, so nothing moves); new flags never get `$0158`.
**Design target (user S124: "the current project is purely POC I will start a new one for
actual romhack … It wont have any copies of vanilla rooms or random custom rooms with no
exits"):** the real project has only its own rooms, all connected to its hub. In it the
"original game's flags" group and the `game_only` problem stay empty unless the author
picks a game flag by mistake — they are a guard, not a workflow; every P3.14 part is
designed and tested on such a project (no copied rooms, no vanilla destinations).

**Story (S129, ROADMAP P3.14b / c / d; built S129, NOT yet user-tested)** — user S129: locks
"make a new room state and switch to that", music by flag for "custom rooms and gates", shop
"flag should lead to new item sets which are settable in editor", "finish off all P3.14".
Model: `core/story.py` (kinds, records, quest lowering, descriptions), `core/story_doc.py`
(`StoryMixin` on `Document`: checks add / update / rename-everywhere / delete-refused-while-
used, milestones, quests add / `quest_for_npc` / update / delete, room and gate music rules,
shop sets, `lock_exit`); widgets `app/story_widgets.py` (`CheckDialog` — the kind's fields
and a "True when: …" sentence; `QuestDialog` — tabs What it asks / Reward / Words, every
word field a `GameTextField`; `LockDialog`; `MusicRulesDialog`; `ItemSetsDialog`; all
condition lists = the S127 `FlagTerms` with checks listed as "(story check)"). Where:
* **Progression & Flags** — Flags page: group *Story checks* (New story check…, Edit…,
  Rename…, Delete; Renumber hidden; the note = the check's comment; the details say "Asks:
  …"); Triggers page: kinds story checks / story spine / music by flag / shop item sets;
  Problems: `check_written`; a 4th page **Story** — the milestones (Add after the selected,
  Rename, Earlier / Later, Remove, Show flag) and the quests (Edit…, Show giver in the place
  panel, Delete).
* **Rooms** — NPC panel **Quest…** (replaces the NPC's words after a question; *Edit
  talk…* on a giver re-opens the quest); door / teleport panels **Lock until…** (the shut
  state is selected after).
* **Conversation window** — steps Give an item (× n) / Give a monster (got / full words),
  Take an item, Give / take gold, Refresh the room, **Says by progress** (branches "From
  “m” on" + "Before the story"); If / flag pickers list the checks; Turn ON / OFF lists do
  not (`FlagList(writes=True)`).
* **Cutscene editor** — Take an item, Give / take gold, Refresh the room; Give an item ×
  n; the If and trigger flag menus list the checks.
* **Music tab** — Rooms (your rooms) and Gates: **Music by flag… (n)**; **Shops tab** —
  **Item sets by flag… (n)** with the sets summed up under the list.
Help `71_story_quests.md` (+ 00 / 11 / 20 / 30 / 40 / 61 / 62 / 63 / 90).

### 5.8 World tab

**v0 as built S98 (`app/world_tab.py`, `core/world.py`; read-only):** nodes
= custom rooms (first-screen thumbnail) + the vanilla rooms they connect to;
edges = two-way doors (teal, both arrowheads), one-way exits (red), vanilla
doors re-pointed one-way (magenta), script warps from talk `move` /
`map_transition` ops (dashed yellow); **whole vanilla world** adds every
vanilla exit (98 rooms / 206 links, ~0.8 s). Deterministic spring layout
(seed 98), **Re-layout**, drag nodes (not saved), Ctrl+wheel zoom, hover =
what the link is, double-click = open the room in the Rooms tab. Rebuilt on
every structural change.

**Hub (S125, ROADMAP P3.14d1; user: "Make a single room be HUB but … transferrable upon
flag"; built S125, NOT yet user-tested):** the **Hub** box at the top of the World tab's
left panel (`world_tab.HubBox`): the rules as sentences ("while post_game is ON → the
Castle …", "otherwise → HUB HALL ($74), screen 0 (4,5)", a grey last line "otherwise →
the Castle" when nothing is unconditional), **Add rule… / Edit… / Remove / ▲ ▼**, **Open
room**, **Add the arrival scenes** (three entry scenes on the rule's screen: loss + heal,
WarpWing + heal, home; S138: + a fourth, *Back from an old save* + heal — reason `continue`,
a CONTINUE of a save whose place the build lacks, PROJECT_COMPILER §2.47), the problems in red (`Document.hub_problems`). `HubRuleDialog`:
the conditions (`encounters_tab.FlagTerms`, + New named flag…), the room (the Castle
first) and the arrival cell clicked on the room picture (`CellPicker`; walls refused).
A new conditional rule is inserted before a final unconditional one. Elsewhere: the
cutscene editor's **Arrival home… ▾** (entry scenes; the reasons, a note when the room
is not a hub), the **Heal the party** step, "home — the hub (World tab)" first in the
Warp destinations (the form then shows where home is now); the conversation dialog's
**Home — the hub** destination (screen / cell greyed) for Move and the helper (the "at
the Castle" event applies when home is the Castle) and the Heal step; the Rooms canvas
**H** marker (gold) at a rule's cell; the Progression & Flags tab's hub triggers open the
Hub box on that rule (`navigate_to {'tab': 'worlds', 'hub': n}`). Headless model:
`editor2/core/hub_doc.py` (`HubMixin`). Tests: test_compiler `test_hub_s125` (doc block),
test_app `s125_hub`.

*Target:* room/warp graph (custom + vanilla islands): nodes = rooms (thumbnail
renders), edges = exits/warps/`vanilla_exit_extensions`/script
teleports; the bifurcation edit (dresser repoint) is performed HERE
(M2R). Gate-network authoring (which gates exist, unlock order, hub topology)
lives in the **Gates tab** (§5.1b) once the E4 schema [G-F] lands —
until then World shows vanilla gates read-only and custom gate
entrances as ordinary exits.

### 5.9 Balance tab (NEW — the simulator as a product feature)

The S78-S89 simulator is exact where validated (damage 698/698, battle
loop 6614/0, AI 26/26 + rules 240/240, obedience 889/889, pacing
PIT-uniform). Surface it:
- **TTK/pacing sweeps** (`sweep_ttk.py`, `pacing.py`): expected
  rounds/TTK envelopes per encounter pool, per gate, against the
  author's current party assumptions; red/green vs target pacing bands
  (`profile_check --ttk`).
- **What-if preview**: select a monster/skill edit → re-run the affected
  sweeps before Build; show the delta.
- **Obedience curves**: WLD × tactic → obey% (the exact S87 model), so
  "why won't my monster listen" is a graph, not a mystery.
- **Guardrail**: every panel states its validation corpus; anything
  unvalidated (the §15.9 residuals) is greyed out, not guessed — the §7
  differential-validation rule applies to the UI too.

**As built S130 (ROADMAP P3.15a; built S130, NOT yet user-tested)** — the user's spec
(S130): a read-only anchor of the original game's difficulty curve for every key fight
(gate lists, bosses, arena matches, Starry Night, Grandpa) to compare custom content
against; recomputed from the project as skills / growth / exp curves / breeding change;
how a boss skillset change moves difficulty without trial runs; rolled teams "a player
might have organically assembled", for the original game too; view a team; set one by
hand or import it from a .sav. The service is PROJECT_COMPILER §2.43. The tab
(`editor2/app/balance_tab.py`, help `72_balance.md`), three pages:
- **Story curve** — a tree in story order (step rows show their hardest fight; postgame
  marked; a green row where breeding opens, original and project): columns — **S130 r2:
  the player profile first (bold, the main number: the step's optimised kit under the
  player's orders, best tactic in the arena), casual / strong secondary ("show casual /
  strong", on by default)** —, then original casual l90 / l50, original strong l90, project
  the same (Compute player optimises each step's kit first, "optimising kit for <step>…");
  every level cell coloured by band (1-10 green … 76-98 red, 99+ purple darkening with the
  share lost at 99; a legend strip); a kit panel (the step's 3 members: how obtained, plus,
  level, skills; the level it was optimised at; the arena tactic) with "Use this kit as the
  current team"; Change compares a chosen profile (player by default); the old columns:
  Change (much harder / harder / similar / easier, a band that widens with the level;
  beyond 99 on both sides it compares the win % at 99), Unmodelled, Notes (members short of
  the team level because of caps). "99+ (17 %)" = not won 90 % even at 99, with the win %
  at 99; the tooltip adds win / rounds / HP left / level reached / enemies' HP left. Two
  dive rows per gate (direct = lower bound, sweep = upper). Project fights outside the
  story get their own section with "lands like" (nearest original fights). Buttons
  Compute casual / Compute strong / Compute selected (+ "with gate dives"), progress +
  Cancel, results stream in, the cache saves after each fight. "Breeding opens after"
  combo (project setting, one undo step). A QPainter chart: each step's hardest l90,
  original vs project, with a band above 99 for unwon fights (higher = further).
  Missing / stale anchor → a banner, the rest works; S130 r2: **Build original-game numbers**
  runs `tools/build_balance_anchor.py` on the user's computer (every core, QProcess, progress
  from its output, Stop; resumable from `balance_vanilla.json.partial`).
  **S130 r3 — SIMPLE view by default** (user: "really crowded and I dont really understand all
  the numbers"): Fight | Original game | Your project | Change — the player l90 as "Lv 32" /
  "can't win (38 %)", Change in words ("much harder (+12)" … "much easier (−10)"), one
  plain-English line above the table, a sentence on hover, step rows = their hardest fight,
  "Compute your project", the chart (player curve), "Show the team" (kit panel collapsed);
  Team / Fight pages fixed to player with results in words ("wins 9 of 10", "about 6
  rounds"); **Show details** (saved setting `balance/details`) restores the full view.
- **Team** — data source (Original game / Your project), profile (player = the step's kit), step, level, team #
  (0-11 = the teams the numbers use), Roll / Reroll; each member: nickname, monster,
  level / cap, six stats, plus, skills, origin ("bred: X x Y"). Import party from .sav…,
  Pick member… (monster, level, plus, 8 skills pre-filled with what the game teaches),
  Remove member.
- **Fight** — any story or extra fight of either source, its battles (chance, each
  enemy's level / stats / skills); Evaluate current team (at its own levels; "under your
  orders (player)" or "on its own AI tactics", a "How it fought" row); Level
  needed (anchor / cache first); What-if: level, six stats, 4 skills per enemy on a
  separate copy of the data → As is / What-if / Change (win, rounds, HP left, enemy HP
  left); Reset this enemy / Reset what-if. Never writes the project.

**S131 (ROADMAP P3.15b; built, NOT yet user-tested)** — the level axis is grinding TIME
(user option B): a bred member's place pays its family's grinding to level 10, the kit
view names it ("parents ground: N exp"); gate dives walk the forest / maze / conveyor
special rooms as their own rooms (measured); "Unmodelled" no longer counts full-HP heals.
PROJECT_COMPILER §2.43, help `72_balance.md`.

### 5.10 Build & Play

Build (deterministic, budget bars, validator gate), Play in SameBoy
(`.sym` loaded), embedded PyBoy "play this room/cutscene" [G-E], and the
verify_integrity discipline surfaced (the clean-build check stays a
first-class button).

### 5.11 Help tab + help where you are (as built S167 — ROADMAP P3.H; NOT yet user-tested)

User (S167): "P3.H Help: a glossary, a '?' button per section, screenshots — I want this."

* **Help tab** (`app/help_tab.py`): topics = `editor2/help/NN_*.md` in file order; search;
  **links** between topics (`[x](11_doors.md)`, `[x](11_doors.md#The%20World%20tab)`,
  `[x](#Heading)`; http(s) opens the browser); **pictures** (`![…](img/x.png)`, search path
  `editor2/help/`); `open_topic(file or title part, heading)` scrolls to the heading block
  (equal, else containing); **◀ Back to <tab>** (the tab a "?" was pressed on), **◀ Previous
  topic** (a history), **Glossary**.
* **Context help** (`app/context_help.py`, installed by MainWindow after `_fill_tabs` and on
  every tab change — idempotent): a round "?" in the tab bar's corner (`TAB_TOPICS`), in the
  corner of every QTabWidget inside a tab (`SUBTAB_TOPICS`, else the tab's topic at the
  heading naming the sub-tab), at the bottom of every SideRail column (`RAIL_TOPICS`, the
  page shown), and on dialogs whose class is in `DIALOG_TOPICS` (an application event filter
  adds it on the first Show — in the button box when there is one — plus F1 there). F1 in the
  main window = the "?" of the tab shown (Help → "Help about this tab"); Help → "Editor help
  (all topics)", "Glossary". A "?" from a modal dialog makes it modeless so the help is
  reachable.
* **Topics added:** `51_families.md` (the Families tab had none), `95_glossary.md` (≈ 80
  terms A-Z, each linked). **Pictures:** `tools/help_screenshots.py` opens the real window
  offscreen on the example project at 1400 × 860 and saves every tab (scaled to 1000 px,
  8-bit palette) to `editor2/help/img/tab_*.png`; each tab's topic shows its picture under
  its title. Re-run after a UI change.
* **Checked by** test_app `s167_context_help`: every topic / heading the maps name exists,
  every link / picture in every topic resolves, every tab has a topic; the "?" / F1 / Back /
  Previous / a dialog's "?" work.

---

**As built S119 — the cutscene EDITOR (ROADMAP P3.8 parts B / c / d; built, NOT yet
user-tested).** User (S119): "Should be specific NPCs. Design should be visual, ie you
should indicate which NPC faces where, moves where, and operates by tile, etc. Custom
cutscenes should be previewable. Everything should be in tiles." + on the audit: step
list plus room picture "of course", appear / disappear for NPCs that come out of nowhere,
"always in tiles", triggers = entering the room / talking / entering + a flag ON …, vanilla
scenes will not be reused ("all romhack scenes will be custom") but all four parts asked.
Data: `custom.rooms[].cutscenes[]` + `actor` names / `cast` NPCs (PROJECT_COMPILER §2.33);
model + compiler `core/cutscene_build.py` (one pass: ops + the per-step state + a frame
timeline); edits `core/cutscene_doc.py`; GUI `app/cutscene_editor.py` in the Cutscenes tab
(a QStackedWidget page; "Your cutscenes (edit)" tops the tree, ＋ New cutscene… dialog:
name / room / screen / trigger).

* **Header:** name, room · screen · id, Duplicate / Delete; *Plays when* (entering the
  room — this screen / talking to <named NPC> / examining / stepping on a tile + Pick
  tile), *Only when flags… ▾* (ON / OFF lists, New flag…), *Plays once* (makes the flag
  `<id>_seen`); *Player starts at* (entry; prefilled from a door / redirect that leads
  to the screen — `cutscene_doc.default_player_start`).
* **Left:** the step tree (branches as *If YES / If NO / Then / Otherwise* rows, colour =
  kind, the model's notes), ＋ Add step ▾ (grouped: Actors / Text / Time / Screen / Sound
  / Story), ▲ ▼ ⧉ ✕, ＋ Cast member… (sprite picker → name → the clicked tile), Name an
  NPC….
* **Middle — the stage:** the screen rendered live ×3 with a tile grid; every named
  actor drawn with its real sprite in its facing (`extracted/npc_facing_sprites`, NEW
  S119: every sprite id in four facings + step frames captured from the game, transparent
  — tools/extract_npc_facings.py), a facing wedge, a name tag (*?* = place not known),
  faded = hidden; unnamed NPCs drawn grey ("NPC n"); the selected step's movement as
  arrows (the walk's L path, an arc for hops / flights, a ring for appear / vanish), a
  dashed box for a tile piece, its text in a box. Drag an actor onto a tile = a walk (or
  moves the selected walk / landing); right-click an actor = face (a direction / toward
  someone), appear / disappear (instant / flicker), every program of its kind, fly,
  rename, move / remove a cast member; right-click a tile = name the NPC there, new cast
  member here, "<selected> walks here", change the tiles here; *Room state shown*.
  **▶ Preview** = the model animated (walk 3 px / 4 frames, programs / flights with their
  measured frames and an arc, texts per box, shake / fade / flash), a slider scrubs,
  *answer YES / NO* picks the branch; **▶ Play in the game** = save + build (when the build
  is older than the project) then the S118 Playback window with the scene's recipe
  (`CutscenesTab.scene_ref`: the combined script's head for this scene — `<prefix>_go` or
  the previous scene's `_skip` label —, path flags, `player_start` as the arrival).
  Problems (red errors / orange warnings) from the same model, live.
* **Right — the step form:** per kind (actor pickers, tile x / y + *Pick on the picture*,
  path order, together / run / backwards, facing or toward, how, programs filtered for
  player / NPC, flight + landing + length / curve, frames, songs / sounds from
  `sound_catalog.json` with ▶ Hear it (the game's own engine), shake / fade / flash, items /
  enemies, the tile piece's size + "Look like screen k, state n", battle enemies, warp).
  Text boxes typed with an empty line between boxes, checked as you type
  (`textenc.check_boxes`).
* **Part c — copied rooms' game scripts:** under *Your rooms*, the storyboard of a copy's
  own op script gets **Edit step… / Insert step before… / Delete step** (`OpDialog`: any of
  the 102 opcodes with its doc, parameters as numbers / symbols / `@label`, a live
  sentence of what it does); `_op_target` maps a storyboard step (word position) to its op
  (checked over every step of the user's GreatTree copy: 506 / 506).
* **Part d — tile patches:** the *Change tiles* step + copies' own patches
  (PROJECT_COMPILER §2.33 "patch_data"; BANK04 "Tile patches").

**S119b — picking an NPC that has no name (user 2026-10-04 19:23: "Why cant I select
npc in a custom room when creating new cutscene?"):** the actor lists held only named
NPCs, so a screen whose NPCs nobody had named offered nothing to talk to. Every actor
list (talk trigger, New cutscene → *Talking to*, the step forms' *Who* / *toward*) now
ends with the screen's unnamed NPCs ("NPC 1 at (7, 3) — no name yet"); the item holds a
token `#<state>:<n>` and `commit()` resolves tokens inside the SAME SnapshotCommand that
writes the scene (`cutscene_doc.resolve_tokens` → `ensure_named`: *Shopkeeper* for a
`shop` script, else *NPC n*, unique on the screen). One undo step undoes both.
**S119b crash fix (user's Mac: "Segmentation fault: 11"):** `StepForm._emit` no longer
emits synchronously — the edit `(path, step)` is queued and flushed by
`QTimer.singleShot(0)`, because the commit's reload rebuilds the form and deletes the very
widget whose signal is running; `_trigger_changed` / `_player_start_changed` use
`_later_commit`, the form's *New flag…* button is deferred too. `_form_changed` writes to
the queued path (skipped when the step there changed kind).
**S119b typing (user: "Why is text box so slow to type in?" — 1.1 s per key on their
project, the cursor reset per key):** text boxes store after a 0.7 s pause / on focus-out
(`StepForm._text`; pending stores are flushed before the form shows another step); a
commit whose step equals the shown one keeps the form when its list context
(`_form_context`: actors, unnamed NPCs, flags, rooms) is unchanged; spin boxes use
`setKeyboardTracking(False)`; the Cutscenes tab refreshes only "Your cutscenes" while the
editor page is shown (`_refresh_mine`, the catalogue re-read on returning to the viewer —
`_page_changed`); the Import tab skips its palette re-fit unless the rooms (cutscenes
excluded) changed. Measured: 4 ms per key, one ~0.4 s commit per pause (the undo snapshot
and the Rooms tab's refill remain).
**S119b — the user's four (2026-10-04 21:15):** (1) "Why cant I copy paste build log?" —
the read-only log was mouse-selectable only: + keyboard selection (⌘A / ⌘C), right-click
*Copy all* / *Clear*, and a failed build opens a dialog with the error (*Copy error*,
the traceback as details). (2) "Why not preview message using in-game boxes … already
implemented in NPC conversations??" — every cutscene text field (say, ask, give
got / full) is `talk_editor.BoxList(vertical=True)`: one editor per box with the game's
font / frame / red overflow, Fit / Fit all / + Add box (stored after a pause; flushed
before preview, Play, Save — `StepForm.flush`); the form column ≥ 440 px. (3) "Your help
tab is cut off for cutscenes" — a raw `<selected actor>` (KEY_LESSONS S119b). (4) "Can you
not hover or explain what is e.g. 'wait until everyone stops'?" — `STEP_HELP` (every step
kind: under the form title, on the Add step menu, on the step list rows), `FIELD_HELP` /
`CHECK_HELP` (every form row), header hover text (`_header_tips`, the trigger items).

Verification: test_compiler `test_cutscenes_s119` (ops, wiring, errors, patch bytes,
the model); test_app `s119_cutscene_editor` (name / cast / new scene, steps incl. a drag,
stage arrows, preview, op mapping, undo); PyBoy on the user's save — the demo "Stage Hall"
(PROJECT_STATE S119): four scenes through the real door, every end position == the model.

## 6. Vanilla editability — CLONE-TO-CUSTOM + Layer A-lite (v2.1, user decision S90)

Two mechanisms, matched to the two kinds of vanilla content. In-place
vanilla editing shrinks to almost nothing.

### 6.1 Rooms & scripts: clone-to-custom (the fork mechanism)

"Edit the arena" means: **extract the vanilla room into a custom-room
clone** (new mapID ≥`$6B`; layouts/attrs/NPCs/exits decompiled into a
full project.json object; scripts decompiled via the proven
decompiler), **repoint the entrances** to the clone
(`vanilla_exit_extensions` / exit edits — built), and edit the clone
freely in the custom pipeline where EVERYTHING is already authorable —
add screens (custom multi-screen proven v28), add states, add NPCs.
Vanilla stays byte-untouched underneath (postgame-safe, and the clean
build stays trivially byte-perfect). Clone custom→custom is the same
operation = **copy-paste rooms for free** (user spec: "clone arena and
fuff about, original still there").

Disentangling is explicit, not accidental: the clone's decompiled
scripts carry their vanilla story-flag reads into the open, where the
**orphaned-trigger validator** lists each one for satisfy-or-strip.
Per-island caveat: mode-manager code may key on literal mapIDs (arena
battle flow is the suspect); the first clone session for an island runs
that audit (= the preserved-systems audit, one island at a time).
Backend: [G-J] the clone extractor (`extract_room.py` → project.json;
formats fully decoded, all 107 rooms render, all 732 scripts
decompile). **S148:** "decompile" was not "complete" — the extractor stopped a script at op
`$16` (a yield) and fell into the next block in 5 game scripts (the Castle's 0, the Starry
Shrine's 0 / 11, the Priest floor's 1 / 2); fixed, old copies repaired on open, and a copy is
now checked against its original IN THE GAME (the same arrival → the same script words,
`tools/walk_replicas.py`) — PROJECT_COMPILER §2.56.

### 6.2 Data tables: Layer A-lite (unchanged from v2)

Vanilla **data tables** (monsters, skills, breeding, encounters, arena
rows, items/shops once decoded) become editable via `gamedata.*` →
same-size compiler-emitted patches; readers ported from
`randomizer/romdata.py` (which already proves read+rewrite). Regression:
an unedited `gamedata` section emits ZERO byte diffs. [G-D]

**As built S103 (ROADMAP P3.9, backend only):** `gamedata` = sparse overrides
(`monsters`, `enemies`, `encounters`, `skills` (mp / learn / record),
`exp_curves`, `growth_curves`, `breeding.family` / `.special`, `boss_joins`) →
twelve same-size `@BUILD_PROJECT` regions (banks $01/$03/$06/$07/$12/$13/
$14/$16/$4D/$54/$69); vanilla rows from `extracted/gamedata_vanilla.json`, so
an empty section is the ROM (per-table regression in test_compiler, `--rom`
against the original ROM). Coherence handled by the compiler: library recipe
text (Set 1, rewritten in place) and library tabs follow the effective
family bytes; Set 2 / Set 3 are warnings. The GUI tabs (P3.10 Monsters, P3.11
Skills, P3.12 Breeding, P3.13 Encounters) sit on `Project.gamedata()` /
`editor2/core/gamedata.py`. PROJECT_COMPILER §2.20.

### 6.3 What remains of "Layer A proper" / full extraction

- In-place vanilla edits still needed: **exit repoints** (built) and the
  **M2R bifurcation** (dresser repoint + Terry-intro strip) — both tiny.
- **Full extraction** (`extract.py`, all-107-rooms byte-perfect
  round-trip) is DEMOTED to a contingency: clone-to-custom delivers
  editable vanilla content without it. Revisit only if a use case ever
  needs the whole vanilla world simultaneously editable in place.

### 6.4 Capacity at campaign scale — places, place banks, regions, 4 MB (S133; replaces the S90 note)

**The goal (user S133):** a romhack with **hundreds of distinct custom places** — each its
own look (tileset), music, encounters ("Reusing tileset is NOT ideal at all") — built
**outward, on top of** the game: every vanilla room stays as post-game content (edited NPCs /
scripts / flags; one stage per room is enough), and the arena, every service (Vault, farm,
library, shrine, shops, namer, Medal Man) and the farm are ESSENTIAL gameplay that must keep
working. The current project is proof of concept and will be thrown away: what must survive
is every capability (any place to any place, places served in gates, new + edited gates,
worlds, the hub, the arena copies, cutscenes, Play here), not any room's bytes.

The S90 note above this section said "fork-first is affordable"; it was written for ~30-80
rooms and its "11 unallocated banks" had been stale since S121 (every vanilla-empty bank has
an owner). Three walls stand between the editor and that goal; the S133 audit measured each.

**Wall 1 — the map id is one byte.** Custom rooms are `$6B-$EA` = **128** (hard max `$FE`):
four per-room readers double `mapID − $6B` in 8 bits (bank $60 `CustomPtrChase`,
`CustomStateRules`, `CustomMonsterCast`; bank $17 `CustomAttrCheck` + its two callers), so
`$EB` silently read room `$6B`'s data — the compiler did not refuse it until S133
(`CUSTOM_MID_MAX`). Packing several places into one map's 16 screens is how vanilla does it
(the Castle, GreatTree floors), but every screen of a map shares one tileset, song and
encounter table — ruled out by the user.

**Wall 2 — every custom data class lives in ONE bank.** Room scripts, text, NPC / exit lists,
screen tables, state rules, casts and patch data in **$60** (the readers RUN in bank $60 and
read the data in place — one script word per far call); layouts + attr maps in **$64**;
tilesets in **$67**; palettes and the per-(screen, state) render tables in **$17** (walked by
bank $17 code; `LoadPal_46a1` reads the palette from bank $17); per-room records / flags /
music in **$71**; own tile animations in **$6C**. The user's 11-room POC already filled $60
and $64 to 79 % each.

**Wall 3 — the ROM is full.** Every whole bank has an owner; ≈315 KB free remains inside the
custom banks (end-of-bank fill, user's build), ROM0 has 8 free bytes, bank $0B 1, bank $17
3,937, bank $16 732.

#### Measured cost of a place (S133, the user's 11-room / 33-screen project)

| Class | Measured | Per new place (estimate: 3 screens, 1-2 states) |
|---|---|---|
| Scripts | 9,130 B — **7,916 of it three copies of vanilla rooms** (Arena Lobby 3,352, Arena Battle 2,482, GreatTree 2,082); the rooms the user built 0-500 B each | 0.3-1 KB (more for story hubs) |
| Text | 741 B for 9 entries | 0.2-0.5 KB |
| NPC / exit / step / sub-tables | 606 + 345 + 372 + ≈150 B | ≈50 B per screen |
| Layouts + attr maps (bank $64) | 12,892 B for 42 + 37 entries | ≈300 B per entry → ≈1-1.5 KB |
| Tileset (bank $67) | 9,024 B for 7 | ≈1.3 KB (own) / ≈0.4 KB (shared by 3) |
| Palettes + render tables (bank $17) | 768 + 644 B | 64 B per palette + ≈20 B per screen-state |

≈ **3-4 KB per new place**. Copying a busy vanilla room costs 2-3.4 KB of scripts alone,
because "Make editable" copies every story stage — the user wants ONE stage of each vanilla
room, which the copy should offer (ARC CAP4; S144: built — the copy keeps the room states you
choose, "As built S144").

**Budget with a 4 MB ROM:** banks $80-$FF = 2 MB + the ≈315 KB already free ≈ 2.3 MB → about
**575-750 places** at 3-4 KB. "Hundreds" fits; a thousand would need tileset sharing to be
the norm. 8 MB (MBC5 ROMB1) would need 9-bit bank numbers through every far call — not planned.

#### The design (ROADMAP ARC CAP; every rule below is backed by a S133 measurement or a
read of the patched tree — CROSSBANK_ROOMS "S133 capacity audit", ARCHITECTURE "ROM banks
$80-$FF (S133)")

**A. 4 MB (CAP1) — BUILT S134 (NOT yet user-tested): every build is 4 MB, banks $80-$FF are
self-ID stubs from `patches/bank_ext.asm`, the bank rule is checked on every build
(ARCHITECTURE "ROM banks $80-$FF").** rgblink / rgbfix already handle `BANK[$80]`…`[$FF]` (`$0148` := `$07`
automatically); PyBoy boots the 4 MB ROM and RAN a `rst $10` into a bank $80 routine on every
room commit. No engine code tests bit 7 of a bank number (the 23 ROMB0 writes are all ROM0,
all 8 bits; nothing writes ROMB1). **One hard rule: every new bank starts with its own
number** (`db <bank>` at `$4000`) — `rst $10`, `AudioSaveBankState` and the text engine
(`$C824`) save the current bank by READING `[$4000]`, so a bank that runs code, holds text, or
is read with interrupts on returns to the wrong bank otherwise. The work is build plumbing:
`game.asm` includes for the new banks, `verify_integrity` / `builder` patch lists that are
not hard-coded, the bank meters, the tools that assume `< $80` banks (dump tools only).

**B. Place banks — the spill (CAP2; split S135 into CAP2a streams — BUILT S135, USER-CONFIRMED —, CAP2b place
banks — BUILT S136, USER-CONFIRMED —, CAP2c bank $17 — BUILT S137, USER-CONFIRMED —, CAP2d bank $6C (split from CAP2b S136) — BUILT S139, USER-CONFIRMED: animation banks (ARCHITECTURE "Animation banks (S139)", PROJECT_COMPILER §2.48) —, CAP2e stale saves + room songs past $7F — BUILT S138, USER-CONFIRMED (ARCHITECTURE "Stale places at CONTINUE"); ROADMAP).**
**As built S136 (CAP2b; ARCHITECTURE "Place banks (S136)", PROJECT_COMPILER §2.45):** the place
header / far copy is NOT part of it (CAP3); a home bank holds the place's blocks only (scripts,
patches, screens, lists, rules, cast) — the records / flags / music stay in bank $71 tables; bank
$60 is itself the first home bank (it keeps its own reader copy), the forwarders key on the map id,
the script type or the text section and write `wPlaceIdx` per call; text sections are placed like
places (one section = one bank; auto ids break sections at 12 KB). S135 changes to the plan below: (1) the place header /
`wPlaceAttr` far copy moves to CAP3 — below 128 places the per-room tables of $71 / $76 / ROM0
do not overflow ($71 ≈ 60 B a room); (2) CAP2b's forwarders look the home bank up in a bank $60
directory `[mapID − $6B]` on EVERY call instead of caching `wPlaceBank` (no refresh needed at the
five wMapID writers outside the commit); (3) layouts / attr maps / tilesets were compiler-only —
see the bullet below. A *place* is what the editor calls a room. Each place
has a **home bank** holding its own scripts, NPC / exit lists, screen tables, state rules,
monster casts, patch data and a **place header** (fixed-size attributes: the `$26DD`-style
record, encounter row, animation source / own-animation pointer + bank, save / sprite flags,
room + battle music, music-rule list, palette + render-table pointers). Home banks carry a
copy of the reader code (today's bank $60 entries 0/1/2/4/8/9/10 + helpers, ≈1.2 KB, one
pinned template). **Bank $60 stays the only address the engine calls** (`ld hl, $60xx / rst
$10` sites in banks $04/$06/$0B/$17/$01 are untouched): its entries become forwarders —
`ld a, [wPlaceBank] / ld h, a / ld l, k / rst $10` — and it keeps the global things (skill
scripts type `$FF`, `VanillaExitExtTable`, `VanillaNPCExtTable`, entry 11 `NpcColourDraw`,
entry 12). Forwarding is sound: every entry returns values (DE step / tileset, BC script
word) or fills a WRAM buffer, `rst $10` nests (the template already calls banks $77 / $05 /
$0F from bank $60), and **a running custom script is always the current place's** (measured:
the roots scene's last words — `goto` / `end` after its `$0F` — were read at frame 1090, the
commit to `$70` came at 1109, the next read was `$70`'s own entry script).
- **Place attributes by far copy:** at every place change the header's attributes are copied
  to a WRAM block (`wPlaceAttr`, the S42 "far-COPY contract"); bank $71 / $6C / $76 readers
  read WRAM instead of `mapID − $6B` tables, so they no longer care how many places exist.
- **Palettes + render walk (bank $17):** `CustomAttrCheck` (already the first custom hook of
  a load, after the state rules) far-copies the current screen-state's render row and its
  palette into WRAM and returns a WRAM pointer, so the unchanged bank $17 walk and
  `LoadPal_46a1` read WRAM (≈110 B; `wCustomPool` has ≈219 B free). Palettes leave bank $17.
  **BUILT S137 (CAP2c; ARCHITECTURE "Room colours in the place banks (S137)", PROJECT_COMPILER
  §2.46):** the rows + palettes are part of the PLACE BLOCK (not a separate palette bank), reached
  through bank $60 entry 13 → the home bank's `CustomRenderCopy` (it runs the state rules too);
  43 B of WRAM (a one-room fake table + 32 B palette); a palette is copied per room (32 B, slots
  0-3), a borrowed vanilla palette stays in bank $17 (pointer bit 15).
- **Text sections:** custom text ids `$0A00-$FFFF` (246 sections of 256) — section → bank
  table in bank $60; entry 5 forwards to that bank's copy of `ld de, LocalTextPtrTable / call
  CallTextEngine`. The text engine stores `[$4000]` in `$C824` and `ReadNextTextByte` reads
  from it (ROM0), so text may sit in any bank. Global text (skills, services, story) and
  places' text share the scheme.
- **Layouts / attr maps / tilesets** are already addressed by data fields (`{bank, entry}`,
  `gfx_bank`): spill = the compiler allocating more layout / tileset banks, each with its own
  pointer table. **BUILT S135 (CAP2a):** `Project.stream_plan()` — first fit from $64 / $67 into
  overflow banks $80+ shared by all three kinds (PROJECT_COMPILER §2.44; the one reader
  `DecompressTileLayout`: ARCHITECTURE "LZ stream banks (S135)"). Own tile animations: anim banks
  with the engine copy, chosen per place (CAP2b).
- **Step counters:** only screens with more than one state get one (a one-state screen reads
  a shared zero byte); allocated per region (C) and zeroed on a region change — the same
  "transient" contract the window has had since S65. **As built S146 (ROADMAP ARC CAP5; until
  S146 every screen took a byte):** `wCustomStepZero`, the first free byte from `$CD80`, below
  the regional area; a one-state screen whose counter a script names keeps its own byte; new rooms
  go to the next region once a region's counters are 90 % used (PROJECT_COMPILER §2.54).

**C. Regions — place identity beyond 128 (CAP3).** A place = (`wMapRegion`, `wMapID`) for
`wMapID ≥ $6B`; vanilla ids ignore the region. The compiler assigns both **automatically**
(the user never sees a region or a map id — places are names); per region: ids `$6B-$EF` are
places (133), **`$F0-$FE` are link slots** (15), and a few **global ids** are reserved in
every region for places the engine recognises by id (the arena lobby / battle copies —
`ArenaAlias` — and anything a vanilla script warps to, e.g. the Milly hook's arrival room).
The cache `wPlaceIdx` / `wPlaceBank` / `wPlaceHdr` is computed from a place directory
(region → per-id [bank, header]) at every place change.
- **The commit decides the region.** Bank $0B entry 0 writes `wMapID := wWarpGateId` and
  far-calls bank $73 entry 0 — the single commit hook (CF2, S57). There: a link id
  (`$F0-$FE`) → (region, real id) from `wExitLinks`; else a global id → its home; else a
  pending `wWarpRegion` (set by a source) → that region; else the region is UNCHANGED. Then
  `wWarpRegion := none`, refresh the cache, zero the counters if the region changed, drop the
  `wNpcColourMap` / `wTileAnimRoom` caches (they compare `wMapID` alone).
- **Exits carry their region through link slots.** The copy into `wCustomExitBuffer` is the
  editor's own code (`CopyExitListToBuffer`, both custom lists and `VanillaExitResolve`'s
  extension rows): a list row prefixed `$FD <region>` is copied with its destination replaced
  by the next free link id and (region, id) noted in `wExitLinks`. Measured S133: between an
  exit firing and the commit nothing re-copies the list and the buffer is byte-identical (a
  custom door $6E → $6B: fire frame 81, commit 100; a GreatTree redirect into $6E: 89 → 108).
  The pre-commit readers of the destination (bank $01 `SaveMapStateToHRAM`'s class, bank $0B
  `jr_00b_462c`'s `CheckGateWorldMapType` swap, bank $06's `or a` Castle test) only classify
  it — a link id classifies as a custom room, which it is; global ids are never links, so
  `ArenaAlias` still sees the arena's real id. Exit rows keep 7 bytes; `wWarpFlag` cannot
  carry a region (the commit copies it into `wInGateworld`, and four readers test it with
  `or a` before the commit).
- **Every other source sets `wWarpRegion` or the region directly:** script warps (`$0F` /
  `$3B`) are preceded by a compiler command (op `$24 $FFxx`, the S127 command path — whose
  one-byte command number is shared with the project's story commands, `STORY_CMD_MAX` 255:
  CAP3 widens it first, e.g. `$FFFF` + one more word);
  `HubTable` rows, `GateInsertTable` rows (entry 4 writes `wMapID` itself — and now the
  region + cache), the gate boss (bank $16 `jr_016_5be1` has 8 nop bytes after `call
  GateRowPtr`; a per-gate boss-region table), Play here (a poke). The breeding return point
  (`$C8FB`, ops `$42` / `$43`) needs nothing: the ceremony room `$08` is vanilla, so the region
  is unchanged on the way back. `GateBossWin` must compare the region too (a served room
  with the boss room's id in another region would count as the boss).
- **Saved:** `wMapRegion` joins the X1 image (SRAM bank 3, bank $73 entries 5 / 6, like
  `wExtFlags`); new game = region 0; the cache is recomputed after a load. The other saved
  map-id bytes (`wWarpGateId` — only meaningful mid-transition; `$C8FB`; `wBossMapType`;
  `wScriptMapType` — reassigned at every script start) need no companion under these rules
  except the boss region. `$C96A` / `$C96B` are write-only mirrors (S133, now labelled).

**As built S140 (CAP3a; USER-CONFIRMED 2026-10-10 — ARCHITECTURE "Regions (S140)", PROJECT_COMPILER
§2.49).** The S133 design above held, with these differences: per region the place ids stay
**`$6B-$EA` (128)** and the link ids are **`$EB-$FE` (20)** — an exit list holds at most 17
rows, so they never run out; there is **no place cache / header**: every per-place table stays
in its bank and is indexed by a 16-bit **place number** computed on each call (`PlaceNum<bank>`
from a per-bank `RegionTable` + `GlobalPlaceIds`; bank $71 pays 15 B a place); the **global ids
are the arena copies only** — the Milly hook's arrival and every other script warp set
`wWarpRegion` instead; script warps get an ordinary `write_ram wWarpRegion, region + 1` (op
`$12`) before them, so the one-byte story-command space is **not** touched; the save is SRAM bank
3 magic **"X2"** + `$A002`; a region change zeroes the shared step-counter area (every region's
counters share it). The compiler assigns regions automatically (region 0 first, then
`$16B`…); until CAP4 the editor still shows the project mapID (region in the high byte) in the
folded Technical box. Open (CAP3b): Play here into regions 1+ played in game, the story-state
model, and the in-game walks of the hub / gate insert / world / breeding return / WarpWing from
regions ≥ 1. **S141 (CAP3b built; USER-CONFIRMED 2026-10-11 10:18 ("Everything works", r3)):** walked in PyBoy (`tools/walk_regions.py`,
ARCHITECTURE "Regions (S140)" — the hub from regions 0 and 2, a gate's served room and boss floor,
the breeding return, the WarpWing, Play here into regions 0 / 2); the story-state item dropped (the
model holds no map id or region); not walked by agreement: an arena match from two regions, a world in
regions ≥ 1. Found: Play here from a save in a place the build lacks — fixed in
`playback._continue_save` (§5.1 "As built S132").

**D. The editor (CAP4).** Places by name everywhere (no map ids in the UI or in authored
destinations — `room:<name>`); "Make editable" copies ONE stage of a vanilla room (the
user's post-Starry Night GreatTree, Farm…) by default (S144: built as a choice of room states —
"As built S144" below); capacity meters per class and for the
whole ROM; help. The S133 POC project is not migrated by hand — the example project is
re-expressed once for the regression.

**Split S142 (ROADMAP CAP4a-d; user: "Ye sounds good").** The S142 audit measured the editor on
a 311-place project (the user's + 300 editor Copies): open 28 s, every structural edit 0.5-2 s,
undo 14 MB a step, the World tab 4-6 s — and found Copy room sharing the original's scripts,
texts and door ids. User decisions S142: copies never share talk; rooms get named **areas**
(folders, a World filter — CAP4b); vanilla rooms lose their map ids in the UI too; the stored
destinations stay `room:$XX` — the room's **permanent number** (what a save holds; never shown,
never renumbered by a rename), the `room:<name>` idea of D above is dropped; Make editable's one
stage = CAP4c. **As built S142 (CAP4a, NOT yet user-tested):**
- **Copy room** (`Document.copy_room`): the copy owns its scripts (every script of the room's
  table + every script id named in its JSON → `<new room>_…`), every text they or the room show
  (dialogue ids found anywhere in them, but never a name a flag / check / script / room also
  has; explicit `text_id`s dropped), its doors (new ids, unconnected — a link is two-way; twins
  follow) and its layout + attr items (the attr refs were shared since S94). Flags stay shared
  (a copied conversation sets the original's flags); the compiler's generated `quest:` /
  `entry:` scripts and `custom.quests` stay with the original giver.
- **One model per revision:** `Document.revision` (bumped by `touch()`, `bump()` and the GUI
  session on every undo-stack move / structure / layout / palette signal);
  `Document.model_project()` = one compiler Project of a `fast_copy` of the document, shared by
  the read-only views (monsters, families, breeding, skills, music, the art / text meters); a
  view that changes data builds its own.
- **Undo** (`SnapshotCommand`): `document.Snapshot` — each item of `custom.rooms / layouts /
  scripts / dialogue / palettes / tilesets` pickled alone, the rest as one piece, every piece
  interned (sha1) — a step holds only what its op changed; restore keeps project.json's key
  order; asset files kept only when the op changed them.
- **Views:** verified id → index maps (`_index_of`); hidden tabs (Cutscenes, Import art, Music)
  refresh on show; the bank meter measures off the UI thread; the World tab's spring layout is
  numpy and rooms keep their places between redraws (Re-layout resets).
USER-CONFIRMED 2026-10-11 14:24 ("Yeah seems ok").

**As built S143 (CAP4b — places by name; NOT yet user-tested; user: "view show in case I want
them", areas "One level", duplicates renamed "Yes", the game's odd rooms "keep so I know wtf it
is").**
- **One source of words** — `editor2/core/place_names.py`: `vanilla_name(mid)` (dwm/map_names.py
  except VANILLA_OVERRIDES: the eight unused ids holding the Castle's data = "Castle (unused copy
  1-8)", `$5F` = "Gate Floor: Item Shop (unused copy)"; never a hex fallback — dwm/map_names.py
  stays as it is, generated JSON carries its names); `Places(rooms).label(ref)` for every stored
  form (`room:$XX` / `room:$16B` / `vanilla:$XX` / `hub` / `gate:N` / `castle` / a room id / a map
  id / `('room', id)` / `('vanilla', mid)`); a game room shown as "X (game room)" when a project
  room has its name; `room_ref` / `mid_ref` (messages), `strip_ids` (extracted labels such as the
  service NPCs' "map $06"), `next_free_name`. `ProjectRenderer.vanilla_name` / `vanilla_rooms`
  and `cutscenes.Rooms.name` read it, so every older call site follows.
- **View → Show technical ids** (`place_names.SHOW_IDS`, QSettings `view/show_ids`): the id after
  every name — "[$6B]", "[region 1 $6B]", "[game $0B]" — and the inspector's id / mapID rows;
  `tools/build_project.py` turns it on (command-line messages carry ids).
- **One picker** — `app/place_picker.py` `PlacePicker` (a QComboBox you can type into: any part
  of a name or an area, a QCompleter in contains mode; grouped by header rows — Special, your
  areas, the game's 5 groups; a header is never current; a typed pick emits `activated`) and
  `ask_place` (the same list in a dialog with a search box). All 28 room choices use it.
- **Names unique** (case-insensitive): `Document.unique_room_name` in New / Copy / Make editable
  / New art room; `rename_room` raises on a taken name (the GUI says so and suggests one);
  `_migrate_unique_names` renames a duplicate on open ("name 2", a MIGRATED note).
- **Areas:** `custom.rooms[].area` (absent = no area) + `custom._editor.areas` (order, empty
  areas); `Document.areas / add_area / set_room_area / rename_area / delete_area / move_area`.
  Editor-only — the compiler never reads either (test: the same output files).
- **The Rooms tab:** one search box over both lists; `app/rooms/room_tree.py` `PlaceTree` — your
  rooms in area folders (counts; drag a room onto a folder), the game's in their groups; Area…,
  a right-click menu (put in / move to an area, new / rename / move / delete an area), the
  inspector's **area** box.
- **The World tab:** Find (yellow frames, Enter = next), Area (one area + the rooms it connects to,
  faded), "only the selected room and its neighbours" (1-6 connections). Script-warp edges keep
  a place's region (the high byte of a place word is its region, PROJECT_COMPILER §2.49).
- **Measured:** the 300-Copy scale project — 0 map-id texts in 20 tabs, 10 dialogs and 627
  validation warnings (the S142 code: 4,968); the picker fills 411 places in ~6 ms.

**As built S144 (CAP4c — kept room states; NOT yet user-tested; user: "Uhm do you mean room
states?", boss rooms "have boss beaten states", "I want to be able to select states and play with
states, vanilla and custom", a beaten state after a save "yes of course is should stay", talk at the
moment "Yes … MAYBE Ill even add 1 more new greattree state for postgame-postgame").** The S133 "one
stage" became a choice of ROOM STATES:
- **Make editable** opens `app/rooms/states_dialog.py` `KeepStatesDialog`: every screen's states as
  pictures with their people (the canvas `SpriteCache`) and exits outlined + "2 people, 1 exit";
  "keep state n" ticks and one "starts here" per screen; **Moment in the original story** (every
  `balance.VANILLA_STEPS` point, "the end of the post-game", or **Every state, following the original
  game's story** = the S118c copy) proposes them (`room_states.default_spec`: after Starry Night for a
  town room, "about to do its gate" for a gate's boss floor; + the states the room's own scripts reach
  from there; a screen whose counter the room uses as a variable keeps following the game);
  **People talk as they did at that moment** (story flags ON then → fixed answers). The defaults come
  from a scratch copy (`room_states.preview_copy`, 0.14 s; the project is untouched until OK).
- **Keep states…** (the state row; any room with states — a copy made earlier, a room you built):
  the same dialog; scripts and state rules renumbered; undo restores. A kept copy no longer offers
  *Follow the game's room state* (`states_kept`).
- **Remembered states:** a state the room's own scripts switch to → a project flag + a state rule
  (PROJECT_COMPILER §2.52).
- **▶ Play here** starts the screen in the state the canvas shows (a game room: its counter; your
  room: its counter label from the build's `game.sym`, a state rule's flags on / off; a room in
  another region is entered twice — `playback.Engine.start(state_ram=…)`).
- **− Remove state** now warns that it does not renumber scripts (Keep states… does).

**As built S145 (CAP4d — the Capacity page + the arc's acceptance; USER-CONFIRMED 2026-10-12 17:16 ("Confirm everything works"); user:
"Do a machine version. I dont have time to make a fake 150 room project").** The page: §5.C "As
built S145". The acceptance, machine half (`tools/walk_fresh_project.py`): the real editor window
(offscreen) made a FRESH project from File → New project — THE ATLAS HALLS, 160 rooms in the
16 gate looks, each with its own tileset copy, 2 × 2 rooms every 20th, two 4 × 4 rooms, guides,
stairs, the GreatTree's Well door linked to hall 1, four areas, songs — one undo step a room;
saved, re-opened, measured (225 KB of 2.06 MB, 160 of ≈959 rooms, about 799 more like the
average 1.4 KB), built by the window's Build (4 MB, rooms 129-160 in region 1). In PyBoy on the
user's save: every hall and every screen of the 4 × 4 halls == the editor preview, every guide's
words, the stairs across the 128-room boundary both ways, script warps across it and around, the
Well door both ways, room songs, a JOURNAL save in hall 140 + CONTINUE there — 405 checks, 0
failed (negative control: two halls' tileset pointers swapped in a new bank → exactly those
fail); `census_place_banks` 5,591 + `census_stale_places` 1,835 checks, 0 mismatched. Found on
the way: opening that project took 22 s (the first space measurement LZ-compressed every
distinct stream — S142's probe of 300 Copies never paid it) → a byte-identical fast match search,
4.1 s to a ready window; the per-region step-counter ceiling (CAP5); 16 screens work.

**E. Secondary ceilings at campaign scale (CAP5 — measure the need, lift what binds).** From
the compiler's own limits (S133 grep of `editor2/core/*_MAX` / `_CAP`): story checks **256**
(virtual flags `$1800-$18FF`, `story.STORY_CHECK_MAX`), story commands **255** (deduped),
named flags **1,965** (`wExtFlags` 256 B; more flags = more WRAM, ≈219 B left in
`wCustomPool`), the project's encounter lists **128** (numbers 128-255), project enemy rows
**640**, breeding pools **100**, new gates **64** (32-95), own-animation groups **32**,
custom songs 95 slots + bank $75 (S147: **95 SONGS**, one id each, their data in banks $74 / $75
then the 4 MB ROM's banks $80+ — the 11th DWM2-size song had stopped the user's project; PROJECT_COMPILER
§2.55), boss-join redirect rows **34**, custom species 19 (engine),
screens per room 16 (S145: the "8 in the schema" was never enforced — DOC_AUDIT S145), and
(S145, measured) **640 screens per region** — every screen's one-byte step counter, one-state
screens included, in the shared 640-byte area: 5 screens a room on average before 128 rooms.
(S146, ROADMAP ARC CAP5: **640 screens WITH STATES** — one-state screens share one zero byte, and
the editor starts the next region when one is 90 % used; PROJECT_COMPILER §2.54.) (S138: the room-song / battle-song tables
stopped at map id `$7F` — a project's 22nd room had no song of its own; lifted to every id with
ARC CAP2e, PROJECT_COMPILER §2.47.) None is hit by the POC; each is a
table width or a WRAM block and gets lifted when a real project nears it — the editor's
meters show all of them (CAP4; S145: the Capacity tab). **S147 audit** (every ceiling above
against a campaign of hundreds of places, "each its own music"): songs bound first (lifted S147);
next would come the project's battle lists 128 + enemy rows 640 (~128 places with battles of their
own), flags 1,965 (~500-650 rooms at 3-4 a room), story checks / steps, new gates + worlds 64 — the
user: "very reasonable in terms of current limits and unlikely to be an issue". **S149 (ROADMAP ARC
CAP5, PROJECT_COMPILER §2.57): battles lifted — enemy rows 3,321 (bank $6B, then battle banks $80+;
EIDs 519-3839) and battle lists 3,968 (numbers 128-4095; bank $76's first 256, then battle banks);
on the way, two original lookups of the monster constructor (the gender table, the rival tamers'
low-byte compare) gave project rows a fixed / junk gender, a rival's name or the egg flag from the
15th / 43rd / 88th row — fixed (MONSTER_DATA "Project enemy rows" S149). Next to bind: flags
1,965 (WRAM-bound; GBC WRAM banks 3-7 = 16 KB unused, known_RAM_map), story checks 256 / steps
255, new gates + worlds 64, the ROM space (≈660 more rooms at the user's average), bank $71
(≈965 rooms).**

**What stays exactly as it is:** vanilla rooms and their data; the arena (the lobby / battle
copies keep working through global ids — `ArenaAlias` unchanged); every service NPC kind
(they are scripts + bank $77 code, place-independent); gates 0-95, served rooms, worlds, the
hub (their tables gain a region column); the Milly hook.

## 7. In-editor preview — simulate vs emulate (carried; still binding)

**Principle (v1, amended S78, unchanged in v2):** the editor SIMULATES
only what is table-derived and validated; EMULATES everything else.
- **Tier 1 (static simulation, trustworthy)**: room canvas WYSIWYG
  (renderer built S72, emulator-validated), dialogue preview, NPC
  placement, script/cutscene storyboard (symbolic control-flow only).
  Every Tier-1 renderer is validated once against emulator captures
  before being trusted (the `derive_room_palette.py` 30/30 pattern).
- **Tier 2 (embedded emulation)**: the PyBoy widget — Build → cached
  post-boot savestate → warp → play, full fidelity [G-E]; SameBoy
  remains external ground truth + debugger.
- **Combat is the amended exception (S78)**: simulation is allowed ONLY
  under differential validation; a subsystem without a passing corpus is
  forbidden in the Balance tab (greyed out, §5.9).
- **Never simulate** (unchanged): gate generation, audio timing,
  camera/scroll, mode transitions, save/SRAM behavior.

## 8. LLM-debuggable builds — the manifest (carried; largely built)

`build/manifest.json` (symbol→bank:addr, mapID→row, text/script addrs,
per-bank budget vs allocation, flag map, content hash) + `.sym`
passthrough + deterministic builds + validation-as-errors pointing at
the offending project.json FIELD (catalog: PROJECT_COMPILER §10, S76
coherence sets, S77 randomizer-derived validations, S74 skill
invariants) + **orphaned-trigger detection** (a flag a preserved island
reads but nothing sets after stripping) + the SameBoy warp helper. The
UI obligation added in v2: every validator failure and every manifest
row is click-navigable (§5.0).

## 9. Backend gap register (NEW — what the UI forces; each is/maps to a ROADMAP box)

| Gap | What | Status / where |
|-----|------|----------------|
| G-A | Bank `$64` (layouts/attr) + `$67` (combined tilesets) emission folded behind project.json (today tool-owned, referenced by {bank,entry}) | ✅ CLOSED S92 (`custom.layouts[]` / `custom.tilesets[]`, PROJECT_COMPILER §2.10); painted by the S93 canvas |
| G-B | NPC sprite-id catalog | ✅ CLOSED S91: `extracted/npc_sprite_catalog.json` + sheet + per-id crops (`npc_field_sprites/`), tools/dump_npc_sprite_catalog.py; classes/names hand-curated in npc_names.json. No id crashes ($11-crash was custom-room context); $23 = boss-composite fragment; aliases $4E/$4F/$F0-$F3 → $00. ROOM_DATA_FORMAT S91 section owns the facts |
| G-C | Encounters #2 — custom monster pools in a free bank | ✅ CLOSED S114 (test ROM USER-CONFIRMED 2026-10-03 09:52 ("Looks good. Give editor files")): the project's own lists 128-255 in bank $76, chosen by `EncResolve` behind a same-size bank $01 fork (PROJECT_COMPILER §2.30; DATA_STRUCTURES "Encounter list choice (S114)") |
| G-D | Layer A-lite `gamedata` emitters + readers (monsters/skills/breeding/encounters; port randomizer `romdata.py`) | ROADMAP P3.9 — **CLOSED S103** (backend; GUI = P3.10-P3.13) |
| G-E | Embedded PyBoy preview widget (cached savestate → warp → Qt blit + input) | ✅ CLOSED S132 (ROADMAP P3.4: ▶ Play here from the Rooms tab, USER-CONFIRMED 2026-10-09); the cutscene Playback window (S118, §5.1d) is this widget for scenes |
| G-F | E4 gate-network / world-hub schema | ✅ CLOSED (ROADMAP E4 ticked S157): new gates 32-95 (NG1 S115), entrances + unlocks (NG2 S117), worlds (NG3 S123), the hub + world rules (P3.14d S125-S129), regions (CAP3 S140) |
| G-G | First-class `states[]` (step-counter variants) in the custom-room schema | ✅ CLOSED: schema/emitter S92 (PROJECT_COMPILER §2.10); GUI state switcher + add/duplicate/own-layout/remove S93 (ROADMAP P3.3) |
| G-H | Cutscene storyboard model over compile/decompile_script | 🟢 read + display + play BUILT S118 (§5.1d; `editor2/core/cutscenes.py` / `script_ops.py` / `playback.py`), NOT yet user-tested; authoring = ROADMAP P3.8 part B |
| G-I | Music audition harness (PyBoy play-song) | ✅ CLOSED S116 (built, NOT yet user-tested) — not PyBoy: the game's own sequencer on the editor's SM83 interpreter + a synth (SOUND_SYSTEM §9), streamed in the Music tab (§5.6 "As built S116") |
| G-J | Clone-to-custom room extractor (vanilla room → full project.json custom clone + entrance repoint; per-island literal-mapID audit) | ROADMAP P3.2b (v2.1) — the fork mechanism |
| G-K | E8 shops: stock/price table decode + `gamedata.shops` + shopkeeper NPC surface | ROADMAP P3.13c (v2.1; promoted from Phase E) |
| G-L | E1→E2 arena authoring wiring (tiers×matches×slots grid over rows 224-304) | ROADMAP P3.10b (v2.1; promoted from Phase E) |
| G-M | CAPACITIES reference | ✅ CLOSED S91 (core): `extracted/capacities.json` (hand-compiled, evidence per entry); NPCs/screen = 8 hard (9th corrupts script state, measured) + a distinct-sprite-sheet VRAM budget (order-filled, blanks on overflow); screens/room engine=16, vanilla max 12-declared/9-valid, custom schema=8. Residual boxes live in the file's `_deferred_measurement_boxes` (E6 text budget, gate slots, per-sheet tile counts, 4x4 schema extension) |
| G-N | AI ban-list mechanism (knows-it-never-casts-it option-list filter) — OPTIONAL | ROADMAP P3.11b (v2.1, optional) |
| G-O | Flag-keyed encounter-pool variants (bank-$71 RoomEncTable resolver extension) | ✅ CLOSED S114 (test ROM USER-CONFIRMED 2026-10-03 09:52 ("Looks good. Give editor files")) — in bank $76 rather than $71: rooms' and gates' variants (flag terms, first match wins) |
| G-P | Family-icon editor slot pipeline (+ the custom-sprite background white-vs-cream defect — RESOLVED, user S106 r2 "background colour is perfect") — **built S107** (§5.2a) | ROADMAP P3.10 part 2c |
| G-Q | Campaign-scale capacity: more than 128 places (one-byte map id), room data beyond banks $60 / $64 / $67 / $17, ROM beyond 2 MB (S133 audit, user: "Actual romhack will have HUNDREDS OF CUSTOM ROOMS") | ROADMAP ARC CAP (CAP1 4 MB · CAP2 place banks · CAP3 regions · CAP4 editor · CAP5 secondary ceilings); design §6.4 |

## 10. Milestones v2 (→ ROADMAP Phase 3, re-sequenced S90)

M0 keystone ✅ S42 · M1 headless backend ✅ S53+ · M3 walking skeleton ✅
S72 (out of order, deliberately) · **M2 (bifurcation) re-slotted as
M2R** after the canvas exists — repointing the dresser is a World-tab
edit authored IN the editor; with clone-to-custom (§6.1) it is one of
the only in-place vanilla edits left (§6.3).

The one-session boxes (acceptance tests live in ROADMAP Phase 3 — that
list is canonical; summary, v2.1 insertions starred): **P3.0* capacities
reference** → P3.1 sprite catalog → P3.2 $64/$67 fold → **P3.2b* clone-
to-custom extractor (arena first)** → P3.3 room canvas v1 (paint +
states + screen paging) → P3.4 embedded PyBoy → P3.5 NPC inspector →
P3.6 dialogue editor → P3.7 triggers/exits + World graph v0 →
**P3.7b* Gates tab** → P3.8 cutscene storyboard + playback → P3.9 Layer
A-lite gamedata backend → P3.10 Monsters tab (+ family icons, follower
visualizer, bg-defect fix) → **P3.10b* Arena editor** → P3.11 Skills
tab → **P3.11b* AI ban-list (optional)** → P3.12 Breeding edit+sim →
P3.13 Encounters (+ flag-keyed variants) + Music tabs → **P3.13c*
Shops (E8)** → P3.14 Progression/Flags tab (+ Triggers-as-sentences) →
P3.15 Balance tab → P3.16 M2R bifurcation → P3.17 packaging. Order is
dependency-driven, not sacred; a session may pick any box whose gap
tags are closed.

## 11. Superseded v1 content ledger (what's gone and why)

- **v1 §8 reserved-bank table** — superseded by reality: PROJECT_STATE
  "Bank allocation" is the single source ($6A=new-species info,
  $69=breeding, $71=dispatch, $72=skills, $73=farm, $74=songs,
  $7E/$7F+=sprites; 11 banks unallocated). The v1 table predated all of
  it. (DOC_AUDIT S90 addendum.)
- **v1 §7 DWM2 sprite-pipeline sketch** — superseded by the BUILT
  GFX-1..4 stack (codec, palettes, overflow banks, follower layouts,
  8-table repoint — MONSTER_DATA). Its two "flagged confirmations" were
  both answered (pointer table repointable ✅; dimensions = the layout
  library ✅).
- **v1 §5 extract-first gating of vanilla edits** — replaced by §6's
  Layer A-lite split.
- **v1 milestone numbering M4-M6** — replaced by §10 / ROADMAP P3.x.
- v1 module→primitive table — subsumed by §5's per-tab backing citations.

---

## Appendix — Skill editing surface (S74; carried verbatim)

Everything an editor needs to tune existing custom skills or scaffold new
ones, with the source-of-truth location for each knob. Two addressing
modes: **source labels** (edit `patches/*.asm`, rebuild — addresses
resolve via `game.sym`) and **built-ROM offsets** (for direct-poke
tooling; regenerate via the named dump tools after any rebuild, never
hardcode).

| Knob | Where (label, bank) | Format / notes |
|---|---|---|
| Damage per tier | `QuakePowerTable` (bank `$72`) | `(min, range)` byte pairs indexed `(id-$E5)*2`; damage = min + RNG mod (range+1); caster's own side takes 1/3 (phase-keyed in `SkillQuake`) |
| MP cost | `CustomMPCostTable` (bank `$07`) AND record byte +4 (`CustomRecord_*`, bank `$54`) | MUST stay in sync — menu shows one, battle spends the other |
| Learn level + prereq chain | `CustomLearnReqTable2` (bank `$06`) | 18 B rows: +0 level, +1..+12 six u16 stat reqs, +13..+17 prereq ids ($FF pad). Prereq = vanilla EVOLVE (old tier replaced on learn). The level ALSO gates cast-time validity per actor (msg `$1D` below it) |
| Skill name | `SkillNamePtrTable` → `SkillName_*` (bank `$41`) | pooled, pointer-repointable |
| SKIL-menu description | desc table rows + `SkillDescPtr_*` (bank `$56`) | 3 lines ≤18 chars, `$F1` breaks, `$F0` end; strings funded from the bank's trailing nop pad |
| Announce line | `CustomMsgPtrTable[id-$DE]` → `CustomMsg_*` (bank `$4c`) | 2 lines max (18 chars each) for gate/`$FD` renders |
| Ally-crossover banner | `CustomMsg_QuakeAllies` (bank `$4c`) | same 2-line cap |
| Fly-dodge line | `CustomMsg_QuakeFlew` (bank `$4c`) | `F9 00` = the beat's subject name; party-side only by design (`LoadB4c_MaybeFlew` condition) |
| Shake burst count | `(id-$E5)+1` in `QuakeAnimHold72` (bank `$72`) | burst length `$10` frames, gap `$0C` — both literals in `QuakeShakeSeq` |
| Rumble SFX | `$68` literal in `QuakeAnimHold72` | any looping SE works; SFX `$00` is the universal stopper |
| Cast animation | `GetAnimPresentId` (bank `$5f`): quiet id `$12`; other presentation via `CustomProxyTable[id-$DE]` | quiet = routine `$0D` in all three tables `$58dd/$59c3/$5aa9` (see `extracted/battle_animations.json` for every skill's indices) |
| Flying flag (per species) | ROM offsets in `extracted/flying_flags.json` (`tools/dump_flying_flags.py`) | battle-side mirror: `$db8b[slot]` bit 4 — what the sweep/handler/fork actually test |
| Skill charmap (all strings above) | a-z=`$3E`+, A-Z=`$24`+, space=`$62`, `!`=`$63`, newline=`$F1`, close/end=`$EC $F0` | page-ender `FC 10 EC F2` is ENGINE-driven messages only |

**Editor-safety invariants** (violating any of these bricks the battle
loop — each is a hard validator): keep the MP pair in sync; descriptions
within the 3×18 + terminator budget; announce/banner within 2×18; prereq
ids must exist; animation ids must exist in all three presentation
tables; custom ids stay within the de-aliased range wired through
DispatchBoundsStub ($E6+ AI-commit guard, S84).

**S110 corrections to the table above (kept verbatim otherwise):** the bank-$5F
resolver is `GetPresentId` (not "GetAnimPresentId"); since S110 it also reads a
per-skill `StockPresentTable` for ids < $DE, and the cast SFX of the bank-$55 tables
has its own door `SfxPresentId` ($55:$4061) — BATTLE_SKILL_SYSTEM §11.8. "MP cost …
menu shows one, battle spends the other": the BATTLE menu also checks the record +4
copy (afford check, bank $50); only the FIELD SKIL menu shows / charges the `$07` table
(BATTLE_SKILL_SYSTEM §7 census).
