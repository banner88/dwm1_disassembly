# Walks over several screens (an intro walk), step by step

How to make a helper lead the player across screens with no control, as the old man walks
Terry out of the roots room and up GreatTree. The example is the Milayou intro: Warubou
meets Milly in the roots room, they walk off the bottom together, and on GreatLog
screen 10 they walk up together. Every picture here is the real editor or the real game.

![The two scenes and what joins them](img/walk_chain.png)

## The four rules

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

## Part 1: the first screen (the roots room)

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
   She is shown again when she arrives (the build adds that for you).

   ![The warp, the last step](img/walk_warp.png)

If the flag step is below the warp, the scene says so in red. Click **Fix it: move it
above the warp**:

![A flag step after the warp never runs](img/walk_flag_after_warp.png)

## Part 2: the next screen (GreatLog screen 10)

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

## Part 3: check it

- **▶ Preview** plays the scene on the picture; the slider scrubs. People in the
  off-screen border are out of view in the game.
- **▶ Play in the game** builds and plays it in the real game. For the whole chain,
  **Build** and start a NEW GAME in the emulator.

![The intro in the game](img/walk_in_game.png)

## My next scene does not play: checklist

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

## Do I need more room states for a walk?

**No**, not for the walk itself. The helper comes and goes with **shown when** flags, and
scenes start on flags. A screen needs a second room state only when the walk takes the
player **onto a door or exit**: a door fires the moment she steps on it, even in a scene.
Then keep the door out of the state the scene plays in (+ Add state → Duplicate this
state, the door in the new state only, a state rule on the walk's flag); the build
refuses the scene otherwise. See *Your own opening*, part 5.
