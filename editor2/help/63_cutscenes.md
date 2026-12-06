# Cutscenes

![The Cutscenes tab](img/tab_cutscenes.png)

The **Cutscenes** tab shows every scene the game plays with its scripts —
the King's speeches, the boss rooms' endings, the arena, the intro — and
the scenes of **your rooms** exactly as the editor builds them. It also
**plays** any of them in the real game, right in the editor.

**The list (left):**

- **Chains** — scenes the player walks between in the game, played one
  after the other. **The intro** = bedtime (the kids run in circles, go to
  bed, Terry wakes up), the east room (Warubou takes Milayou, Watabou
  arrives) and the dresser — which runs by itself through the tree tunnel,
  the Starry Shrine, the old man's walk up GreatTree and the Castle
  minister.
- **Your rooms** — your custom rooms and the game rooms you cloned (a
  clone carries the game's scripts; your talk / conversation / shop
  scripts are shown as the compiler lowers them).
- **Game rooms** — every game room with scenes.

**What a "scene" is:** a script runs from what starts it (entering the room,
talking to someone …) and branches on flags; every branch that shows
something is listed as its own scene. **Only scenes where actors move**
(on) keeps the ones where someone walks, hops, flies, appears or vanishes —
plain talks (the egg appraiser, shopkeepers) are hidden; untick it to see
every scene, talks included. **Search** finds words of a text, a room
name or a step.

**The storyboard (middle):** what starts the scene (entering the room,
talking to an NPC, examining a spot, stepping on one), **Plays when** (the
screen, event flags and story variables on the way to it) and the steps as
sentences — walks ("NPC 2 walks left 2 tiles"), jumps / hops / flights /
appearing / vanishing (the game's movement programs), turns, texts, flags,
music, sounds, room changes, battles. Colour = kind of step. Hover a step
for what the game does exactly; **double-click a branch step** to open the
scene it goes to. A text step shows its whole text below.
**Every step is in words:** a memory write such as `$D92B := 6` reads "Room state
of Castle screen 1 → state 6", a flag names what it marks ("flag $0030 (arena class
G won)", or where the game sets it), rooms / items / monsters / skills / music by
name; the raw step stays at the end in [brackets].
**Names you can trust vs labels:** an NPC is named only when its OWN talk text
names the speaker ("King:…", "Pulio:…"); most NPCs talk as "*" and show as
"NPC 3 (sprite $11)". Room names ("Arena Lobby", "Gate Hub" …) are the
editor's labels, typed by people — the header also says how the GAME enters
the room ("GreatTree screen 1 door (4, 3)"), from the game's own exit tables
and scripts.
A game variable no game code reads (only scripts) is shown with "(meaning
inferred from the scripts that use it)" — that name is our reading, not the game's.

**The picture (right):** the game's own frame for the selected step — the
frame in which the game ran it (a walk or a wait: the frame it finished) —
**recorded** from a silent run of the scene (automatic — or press
**Record frames**); the arrow keys in the step list step through the scene
picture by picture. Without PyBoy it shows the room with the actors where the
scene puts them (numbers = actors; 0 is Terry; faded = hidden; the dot shows
the facing).

**▶ Play scene** (or double-click a scene) opens the **Playback** window:
the game runs the WHOLE scene here, with sound — from what starts it to its
end (a chain: all its scenes). **▶ From this step** plays the scene from the
step selected in the list: the steps before it run fast (no sound, text
skipped) so everyone stands where they should, then it plays normally. It is **set up for you** — no walking
there: the editor starts a new game in the background (once per build,
cached), sets the flags the scene needs, keeps the room's own entry scene
quiet, puts Terry in the room and starts the scene the way the game does
(entering the room, talking to the NPC, examining the spot).

- **Sound:** **View → Mute game playback** (⌘⇧M / Ctrl+Shift+M) mutes
  EVERY Playback window and overrides the window's own Sound box; toggle
  it again for sound.
- **Auto text** (on) presses A on every text box once it has been on screen
  for the **read time**; turn it off to press A yourself. **YES/NO** says
  what auto text answers. **Auto D-pad** gets Terry out of bed (the script
  waits for a direction press there). The naming screen takes the default
  name.
- **Pause**, **Frame ▸** (one frame), **Step ▸▸** (run until the scene's
  next step starts, then stop — the log names the step; turns, flags and
  other steps that take no time run in the same frame as their neighbours
  and are listed together), **◂ Step back** (to before the last Step),
  **⟲ Restart**, **Next scene ⏭** (chains), speed 1× (with sound) / 2× /
  4× / 8×.
- **Keys** (click the picture first): arrows, **Z** or **Space** = A,
  **X** = B, **Enter** = Start, **Backspace** = Select. When a scene is over
  the game keeps running — you can walk around.
- The storyboard highlights the step the game is on.
- The game runs **beside** the editor (its own process): if a scene makes
  the game crash, the window says "the game stopped answering" and stops
  it — the editor is fine; press **⟲ Restart**. If the game **resets** (back
  to the title) the log says so in red — that scene's set-up is wrong:
  please report it.

**Room state:** what stands in a room depends on the story (GreatTree's
first screen has the old man in one state and the man by the cliff in
another). The set-up picks the state the game is in when the scene plays —
from the scene's own conditions, else from the flags (the state the game
leaves the room in when it sets them), and always one that holds the NPCs
the scene moves. The header says which state and why. Where the player
starts: the opening bedtime scene plays from a real new game; a scene the
game starts on entering a room puts the player where the game does (the
door / warp / gate arrival, or — for a screen you only reach by walking
across from the next screen, like Warubou's east room — walking in from
that screen). A scene the game
reaches through ANOTHER script's room change (falling through the Farm's
hole, a boss room's warp back) is set up the way that script leaves the
game: the same arrival spot and screen, the same values it writes. A walk that sends
someone where he already stands moves nobody — the header says so (the
Old Man Gate Room's step-on scenes: he only moves when he is not in the
way already).

**A scene that switches the game mode goes on afterwards (S148).** The night sky over
GreatTree, the night Farm, the naming screen: the game hands the screen to another mode
and, when it comes back, the scene CONTINUES with its next step. Before S148 the editor
ended such a scene there — GreatTree's arrival scene now shows its 25 steps after the
sky ("Oh, GreatTree is shaking! It's welcoming you!", then NPC 1 leads you up and on),
the Castle's two and the night Farm's scene theirs,
and the night Farm's flag `$00E5` is no longer "never set" in Progression & Flags. Only
a room change (Go to / Warp / the breeding scene / the gate floor kick / the two return
warps) ends a scene — the game stops the script there.

**Copied rooms** ("Make editable") follow the game's room state like the
original (Rooms → *Follow the game's room state*, on by default), so their
scenes play with the same people as the game's. Before S118c a copy kept
its own state and stayed in state 0 (the copied GreatTree moved the old man
instead of the man by the cliff); opening the project switches existing
copies over.

**Play on:** your last build (your changes included) or the original game.
Your own rooms always play from your **build** — build first (⌘B).
**Start from:** a new game, or **your save file** (a .sav) — use it for
scenes that need a real party (the save must be from a build of this
editor; the original game cannot read it).

**Needs:** `pip install pyboy` (Playback and the recorded pictures). The
first Play of a new build takes a few seconds (the start state is made
once and kept in your project's build/playback folder).

**Limits (this version):** see also *Your own cutscenes* below. A few game scenes need things
the set-up cannot fake (a monster of a given species in the party, a full
bag …): the window says so and starts the scene at its own first step. The
set-up does not fight: a scene that plays **after a battle is won** (a boss
room's exit, what follows Durran's fights) starts at its own first step, and a scene
that **starts** a battle hands it to you (the battle is real — fight it with
the keys, or press Restart). Names the game fills in before a text (the egg
appraiser's baby) show as "Slime" when the set-up has none.
Game scenes that draw tile patches (opcode $24 — treasure chests, doors
opening in the Castle and Bazaar) play right in the game but are not yet
safe inside a CLONED room (see Limits).


## Your own cutscenes (the editor)

**＋ New cutscene…** (top left) makes a scene in one of your rooms (a copy of a
game room works too): its name, the room, the **screen** it plays on and what
starts it. Your scenes are listed under **Your cutscenes (edit)**; click one to
edit it. Everything is in **tiles** of that screen (0-9 across, 0-7 down) and
every actor is a **named** NPC — the game moves NPCs by their number in the
room's list, the editor does that for you.

**What starts it (Plays when):**

- **Entering the room (this screen)** — when the player arrives on the screen
  (a door, a warp, or walking across from the next screen). **Player starts
  at** = where he arrives (filled from the door that leads here); his walks
  are counted from there. Afterwards the room's own arrival script still runs.
- **Talking to an NPC** — pick the NPC (in **＋ New cutscene…** too). Every NPC
  of the screen is in the list; one that has no name yet ("NPC 1 at (7, 3) — no
  name yet") gets one when you pick it — *Shopkeeper* for a shopkeeper, else
  *NPC 1* … (rename it any time: right-click it). After the scene (or when it
  does not play) the NPC does what it always does — says its text, opens its
  shop.
- **Examining a tile** / **Stepping on a tile** — pick the tile (**Pick tile**,
  then click it on the picture); the spot is made for you. Remember: a test ROM
  for other people should put such spots on art that looks like something.
- **Arrival home… ▾** (entry scenes in a hub room) — the scene plays only
  when the game has just sent the player home for one of the ticked reasons:
  a lost battle, the party fell on damage floors, the WarpWing / Anchor, a
  lost Starry / arena final, sent home by a script. Such scenes play before
  the room's other entry scenes; give a scene after a loss a **Heal** step.
  See *The hub*.
- **Only when flags… ▾** — the scene plays only when these flags are ON (and
  those OFF). **Plays once** — a flag of its own is turned on when it starts,
  so it never plays again (saved with the game).

**A walk over several screens (S152 r2) — the game's way.** Step by step with
pictures: *A walk over several screens, step by step* (below). A scene plays on one
screen, and the player cannot walk off it in a scene (the screen would scroll while
the walk still runs and leave him out of sight — the build says so). Do what the game
does: walk everyone to the edge — or, to leave the screen as the roots room does with
Terry, let a **stand-in** walk off in his place (**＋ Add step ▾ → Leave the screen /
warp → Walk the player off the screen**, drag the player into the off-screen border, or
right-click him) — then **Warp the player** to the next screen's edge tile; that
screen's own entry scene (Plays once) goes on. **The warp ends the scene**: a *Turn
flags ON* for the next scene goes ABOVE it (below it is red, with **Fix it**). The helper who walks along is an ordinary NPC of each screen,
shown only while the walk is on (NPC panel: **shown when → Flags…** — the first scene's flag ON, the next one's OFF), so he
is already standing there when the screen fades in. Into a door: walk into the hole,
*Sound effect* `$51` (the door), *Disappear* — and keep the door itself out of the room
state the scene plays in (a door fires the moment the player steps on it, even in a
scene: GreatTree's door is not there in the state the old man's walk plays in; the build
refuses it otherwise). A player who disappeared before a warp
is shown again when he arrives (the editor adds that to the room he arrives in; a
game room cannot do it — the build asks you to make him *Appear* first).

**What does a step do?** Every step's form starts with a line saying what it does;
hover a step in the list, a step in **＋ Add step ▾**, or any field of the form for
more (e.g. *Wait until everyone stops* = wait for the walks / hops / flights that were
started with "the next step starts at once").

**The picture (the stage)** is the room screen with every actor drawn as the
game draws them (the player as Milly with the Milly hook on), with a hatched border for
**off the screen** (whoever stands there is out of view in the game — drag an NPC
there to walk him off; drag the player there for a stand-in walk), **facing** the way the scene has turned them (the yellow wedge
shows it too), after the step selected in the list. The selected step's
movement is drawn as an **arrow** (walks: the path tile by tile; hops / flights:
an arc; appearing: a ring). Faded = hidden at that moment; *?* after a name =
the editor does not know where he stands there (see below). NPCs nobody has
named are drawn grey ("NPC 2").

- **Drag an actor onto a tile** = he walks there (a new step after the
  selected one — or, when the selected step is that actor's walk / flight, it
  changes where it goes).
- **Right-click an actor**: faces (a direction, or toward someone), appears /
  disappears (instantly or flickering), hops / jumps / leaps…, flies in / off,
  rename; on a cast member: move it, remove it.
- **Right-click an empty tile**: name the NPC standing there, **new cast
  member here**, "(the selected actor) walks here", change the tiles here.
- **Room state shown** — which state of the screen the picture shows (rooms
  with states).

**Actors.** *Player* is always there. An NPC takes part once it has a name:
**Name an NPC…** (or right-click it), or simply pick it in any "Who" list — the
NPCs without a name are listed at the end and named when picked. The name goes on that NPC in every room
state of the screen. A **cast member** (＋ Cast member…) is an NPC that is
hidden until a scene shows it — it "comes out of nowhere": pick its look, name
it, put it on a tile (it appears there, or with *Appear … somewhere else* /
*Fly in … lands on* anywhere). It gets the same NPC number in every state of the
screen (shorter states get invisible pads — the game has 8 NPC slots per
screen). After the room is loaded again it is hidden again (for a lasting
change use the room's state rules).

**Steps** (＋ Add step ▾ adds after the selected step — or into a selected *If
YES / If NO / Then / Otherwise* row; ▲ ▼ ⧉ ✕ move, duplicate, remove):

| Step | What the game does |
|---|---|
| Walk to a tile | the actor walks there (left/right first or up/down first); *the next step starts at once* = he walks while the next steps run (several actors walking together); *run* = double speed; *keep facing* = walks backwards |
| Turn to face | a direction, or toward another actor |
| Appear / Disappear | instantly, flickering (about 4 seconds — the game's own effect) or spinning; *Appear somewhere else* puts a cast member on another tile first |
| Hop / jump / leap… | the game's movement programs (hop, jump, spin jump, jump up, leaps, drops, floating …; some are NPC-only, some player-only) |
| Fly in / fly off | the helper's flight: in = lands on a tile coming from the upper left / right; off = up and away; length and curve |
| Say / Ask YES-NO | the same box editor as NPC conversations: one editor per box, each drawn as the game draws it (red = does not fit; **Fit** / **Fit all** wraps it into boxes; **+ Add box**); top / bottom; YES / NO branches. What you type is kept when you pause (one undo step per pause) |
| If flags… | the steps under *Then* / *Otherwise* |
| Wait / Wait until everyone stops | frames (60 = 1 second) |
| Music / Sound effect | a song — the game's, or one of yours by name (S147: the build finds its number) — or back to the room's song / a sound (▶ Hear it) |
| Shake / Fade / Flash | the screen shakes up-down / left-right; fades to black and back; flashes |
| Hide / show the monsters | the player's following monsters (they come back by themselves after the scene) |
| Change tiles of the room | a piece of the screen takes the look it has in another screen / room state of this room (paint the open door there) — until the room is loaded again |
| Name the hero | opens the game's naming screen (the King's "What is your name?"): the player types a name of up to 4 letters or takes the one offered (MILLY with the Milly hook, else TERRY); the scene goes on after "… okay?" YES. Texts after it can use the name (Insert ▾ → the hero's name) |
| Heal the party | every monster's HP and MP back, ailments cured (the game's own heal; silent) |
| Take an item, Give / take gold, Refresh the room (S129) | as in conversations — *Give an item* can give several (all or none); *Refresh the room* ends the scene (the room loads again, its states and music pick again) |
| Give a monster (S152) | into the **farm** (the default — the player picks it up from a farm keeper's menu, as the game's first monster) or, ticked, **straight into the party** when it has room; **the player names it** opens the naming screen for it (otherwise it gets its species' name) |
| Story point (S153) | the ORIGINAL game's story jumps to a point of its own story (e.g. "everything done"): every game flag and room state its scripts would have left, at once — your own flags stay. See *Your title screen and your ending* |
| Roll the credits (S153) | the credits (Title & ending… sets the pages), then the game goes on in the room and tile you pick — its entry scenes play. The scene ends here |
| TO BE CONTINUED (S153) | the game's "…TO BE CONTINUED", "save?" → YES saves; then the player switches off. CONTINUE comes back to this room, **without** its entry scenes — start the post-game from a talk / step-on scene or a door. The scene ends here |
| Walk the player off the screen | under **Leave the screen / warp**: the player disappears, a look-alike stand-in (a cast member made for you: *Milly (stand-in)*, or Terry's look-alike) appears on her tile and walks off that edge — vanilla's roots room does it with Terry. End the scene with *Warp the player* to one of your rooms (she is shown again there) |
| Turn flags ON / OFF, Give an item / a monster, Battle, Warp the player, Stop here | *Warp the player*, *Refresh the room* and *Stop here* are under **Leave the screen / warp**; with a warp selected the picture shows where it lands (click a tile to change it); each ENDS the scene — steps after them never run (a flag step there is red, with **Fix it**). The rest as in conversations (S151 r2: a Give with no room ends the scene after its "full" words, unless *When there is no room* says carry on); *Warp the player* can go **home — the hub** (see *The hub*), to any of your rooms or any game room — only to a screen that room has (a missing screen would crash the game; the build stops) |

**Where the player stands.** In an entry scene the walks of the player are
counted from *Player starts at*; on a step-on spot he stands on it. When the
editor cannot know (a talk: he can stand on any side; after a branch that
moved him differently), his walk goes to the tile **exactly** wherever he is —
the scene then waits for that walk (it cannot run together with others), and
the picture marks him *?*.

**Previews.** **▶ Preview** plays the scene on the picture from the editor's
model (instantly, no build; walking speed, jumps, flights and waits are the
game's measured times; the slider scrubs; *answer YES / NO* picks the way at
questions and flag tests). **▶ Play in the game** saves, builds and plays the
scene in the real game (the Playback window, set up for you: flags, the room,
the trigger) — the exact thing.

**Problems** are listed under the picture (red = it cannot be built: an
unknown actor, an NPC with different numbers in different states, a piece of
tiles past the screen edge, a flag step after the warp, the player walked off the
screen …; orange = worth knowing). A problem the editor can mend has a **Fix it**
link on its line.

## A walk over several screens, step by step

How to make a helper lead the player across screens with no control, as the old man walks
Terry out of the roots room and up GreatTree. The example is the Milayou intro: Warubou
meets Milly in the roots room, they walk off the bottom together, and on GreatLog
screen 10 they walk up together. Every picture here is the real editor or the real game.

![The two scenes and what joins them](img/walk_chain.png)

### The four rules

1. **One scene plays on one screen.** To go on, the scene ends with **Warp the
   player** to the next screen, and that screen has its own scene (*Plays when: entering
   the room*).
2. **A warp ENDS the scene.** Any step after it never runs. So *Turn flags ON* (the flag
   the next scene waits for) goes **above** the warp. The editor shows a red problem with a
   **Fix it** link when a flag step sits after the warp.
3. **The player cannot walk off a screen in a scene** (the screen would scroll). The
   game's way: the player disappears and a look-alike **stand-in** walks off in her place.
   The editor does it for you (below). Other NPCs may walk off freely.
4. **The helper on the next screen is an ordinary NPC**, *shown when* the walk's flag is
   **ON**, so he is already standing there when the screen fades in.

### Part 1: the first screen (the roots room)

Open the scene (Cutscenes → **Your cutscenes** → *Warubou meets Milly*, or Milly hook…
→ **Edit the scene…**).

1. After his words: **Warubou walks to** (5, 9), below the screen. Tick **the next step
   starts at once (walk together with it)**, so the next walk starts in the same frame.
2. **Make Milly walk off the screen.** Any one of these:
   - drag the player on the picture into the hatched **off the screen** border, or
   - **＋ Add step ▾ → Leave the screen / warp → Walk the player off the screen
     (stand-in) → off the bottom edge**, or
   - right-click the player → **Walk off the screen (the game's way: a stand-in)**.

   ![The Leave the screen / warp menu](img/walk_add_step_menu.png)

   The editor adds four steps and a cast member *Milly (stand-in)* (Terry's look-alike
   without the Milly hook): *the player disappears*, *Milly (stand-in) appears* on her
   tile, *faces down*, *walks to* (5, 8). In the picture the stand-in is drawn in the
   off-screen border (veiled: the game does not show her there).

   ![The stand-in's walk off the bottom](img/walk_roots_standin.png)

3. **＋ Add step ▾ → Story → Turn flags ON**: the flag of the walk (here
   *firstentry_walk1*; **New flag…** makes one).
4. **＋ Add step ▾ → Leave the screen / warp → Warp the player**: the room, the screen
   and the tile she arrives on (GreatLog, screen 10, (7, 7)). It must be the LAST step.
   With the warp selected, the picture shows the screen she lands on, with her on the
   landing tile: **click a tile there (or drag her)** to set x / y; the banner says
   *NOT WALKABLE* when the tile is a wall. She is shown again when she arrives (the build
   adds that for you).

   ![The warp, the last step](img/walk_warp.png)

If the flag step is below the warp, the scene says so in red. Click **Fix it: move it
above the warp**:

![A flag step after the warp never runs](img/walk_flag_after_warp.png)

### Part 2: the next screen (GreatLog screen 10)

1. **The helper (Rooms tab).** Screen 10 → select the tile → **+ NPC** (Warubou's
   sprite, facing up) → name him (here *WaroubouHelper*). In the NPC panel, **shown when →
   Flags…** → *These flags are ON:* the walk's flag. (Not OFF: OFF would hide him exactly
   while the walk plays.)

   ![The helper NPC, shown when the walk's flag is ON](img/walk_shown_when.png)

   ![The Shown when dialog](img/walk_shown_when_dialog.png)

2. **The scene (Cutscenes → ＋ New cutscene…).** The room, **screen 10**, *Plays when:
   entering the room*, **Plays once**, **Only when flags… ▾** → the walk's flag ON.
   **Player starts at** = the warp's tile (7, 7), facing up.
3. Steps: *Say* … ; *WaroubouHelper walks to* (7, −1) with **the next step starts at
   once** ticked; *the player walks to* (7, 0); *Wait until everyone stops*; *Turn flags
   OFF* the walk's flag (the helper is gone at the next load).

   ![Walking together: the first walk starts the next step at once](img/walk_together.png)

4. To go on to the screen above, do Part 1 again on this screen: the stand-in walks off
   the top edge, *Turn flags ON* the next flag, *Warp the player* to screen 6, and a scene
   there. To give control back instead, end the scene with the player on the screen (no
   stand-in): she walks on by herself.

### Part 3: check it

- **▶ Preview** plays the scene on the picture; the slider scrubs. People in the
  off-screen border are out of view in the game.
- **▶ Play in the game** builds and plays it in the real game. For the whole chain,
  **Build** and start a NEW GAME in the emulator.

![The intro in the game](img/walk_in_game.png)

### My next scene does not play: checklist

- Is the *Turn flags ON* step **above** the warp? (A red problem with **Fix it** says
  so.)
- Does the warp go to the screen and tile the next scene is on (its **Player starts
  at**)?
- Does the next scene wait for the same flag (**Only when flags… ▾** ON) and play on
  *entering the room*?
- Is the helper *shown when* the flag is **ON**?
- **Plays once** flags are saved: in a test save where the scene already played, it does
  not play again. Test from a NEW GAME (or ▶ Play in the game, which sets the flags for
  you).

### Do I need more room states for a walk?

**No**, not for the walk itself. The helper comes and goes with **shown when** flags, and
scenes start on flags. A screen needs a second room state only when the walk takes the
player **onto a door or exit**: a door fires the moment she steps on it, even in a scene.
Then keep the door out of the state the scene plays in (+ Add state → Duplicate this
state, the door in the new state only, a state rule on the walk's flag); the build
refuses the scene otherwise. See *Your own opening*, part 5.

## Changing a game scene in a copied room

A copied room ("Make editable") carries the game's own scripts. Pick one of its
scenes under **Your rooms**, select a step and use **Edit step… / Insert step
before… / Delete step**: any of the game's opcodes (named and explained), its
parameters (numbers like `$0020`, RAM / flag names, `@LABEL` of the script for
a branch); the line under it says what the step will do. The copy's chests and
doors that open by a tile patch (opcode $24 / $61) now draw in the copy too
(the patch is copied into your room; before S119 a copy drew nothing there).


**Texts (S120):** Say / Ask steps use the same box editor as the NPC talks —
**Speaker**, **Voice**, **Insert ▾** (the hero's name, the lead monster's kind);
see *NPCs*, "Text: speakers, voices, names".
