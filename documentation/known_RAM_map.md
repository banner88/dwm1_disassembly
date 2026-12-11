{{rammap|game=Dragon Warrior Monsters}}

==WRAM==
 Address Size    Description
 ------- ----    -----------
   C200   256    Attr decompression staging (S55): every attr stream declares
                 a 256-B decompressed length to $C200 (loader reads 2-byte
                 declen from the stream head; users in banks
                 $00/$06/$07/$0B/$17). Save-copied to SRAM $BEC8 x$100.
   C300   512    Screen staging block (S55): tile-id shadow + pair, treated
                 as ONE $200 unit (bank $06 bulk copy $C500->$C300 x$0200;
                 save-copied to SRAM $BCC8 x$200). The old "256 B" extent
                 was too small. Tile under player read from here ($00:$1E96).
   C88A     4    wGameMode + sub-modes $C88B-$C88D (S68): top-level mode,
                 ROM0 dispatch $00:$030F (init) / $00:$050F (per-frame).
                 1=field (bank $01), 2=battle (bank $50); full table in
                 ARCHITECTURE "Top-level game mode".
   C88E     1    Mode-change latch (inc'd on every wGameMode write; main
                 loop re-runs the mode INIT table when set) [S68]
   C8AD     4    Saved wGameMode block for overlay modes 7/$0C (restored on
                 overlay exit) [S68]
   C899     2    Pseudo-Random Number (wRNG1/wRNG2) — stays the LIVE RNG
                 pair during battle: MainWaitLoop ($00:$0457) steps it on
                 EVERY idle iteration while $C86C==0 (frame-timing-
                 dependent count between waypoints — KEY_LESSONS S85; HW-
                 pinned S68: two adjacent examines differ). BattleRNG
                 ($52:$556D) uses it directly in non-link play; in LINK mode
                 it uses the private deterministic chain $C1ED/EE instead
                 (S85 correction of the "phase-6 save/restore" reading).
                 LoadBtl_5d29's &$1F==$1F checks on it = the 1/32-per-side
                 random battle-intro event roll [S68]
   C1ED     2    LINK-mode battle RNG chain (BattleRNG loads it, steps once,
                 stores back) — keeps both GBs' rolls in sync [S85]
   C8A9     1    Encounter RATE code = the current pool's +0 byte (bank $01
                 LoadNextDungeonFloor); indexes EncounterRateModifierTable
                 in the per-step encounter drain [S103]
   C8B5     1    wCurrPlayingBGM — the sound id InitBGM last started (LoadNewBGMIdIntoA's caller compares
                 with it; the editor's sound engine reads it — its one WRAM read outside audio RAM) [S116]
                 S148: script op $41 set_bgm copies it to $C8B6 before the new song; op $4B
                 restore_bgm plays [$C8B6] (handler bytes; tools/walk_replicas.py reads $C8B5 for
                 "the room's song is back" — $C8B7 wBGM is a request byte, $FF once consumed)
                 0x02 - No music
                 0x06 - Title Screen
                 0x09 - BigTree
                 0x0C - Gate music 1
                 0x0F - Gate music 2
                 0x12 - Gate music 3
                 0x15 - Gate music 4
                 0x18 - Gate music 5
                 0x1B - Gate music 6
                 0x1E - Arena
                 0x21 - Ending
                 0x24 - Main Menu
                 0x27 - Battle
                 0x2B - Battle against Mireille
                 0x2E - Gate music 7
                 0x31 - Starry Shrine
                 0x34 - Gate music 8
                 0x37 - Fanfare 1
                 0x3A - Fanfare 2
                 0x3C - Fanfare 3
                 0x3F - 
                 0x41 - Prayer / Heal
                 0x44 - Fanfare 4
                 0x47 - Level Up!
                 0x49 - 
                 0x4B - Monster Encounter 
                 0x4D - Monster Encounter 2
                 0x4F - Game Over
                 0x5D - Test Stereo BGM 1 (also used for intro)
                 0x9D - Test Stereo BGM 2
                 0x9F - 
   C8B7     1    wBGM — the BGM request queue (SetBGM writes; ProcessBGMQueue -> InitBGM in VBlank;
                 $FF = empty, $9D = ignored). SOUND_SYSTEM once said $C8B4 — wrong (DOC_AUDIT S116)
   C8B8     1    wSoundEffect — the sound-effect request queue (PlaySoundEffect; -> LoadSE) [S116]
   C8B9     1    ? (related to BGM)
   C8A6     1    Frame counter used as the NPC behaviour clock (bank $06:
                 `and $01` = every 2nd frame, `and $07/$0F` = 8/16) [S97]
                 Low byte of the 16-bit FIELD frame counter $C8A6/$C8A7
                 (IncrementVisualStep, +1 per MainFieldLoop pass) — also the
                 room tile-animation clock (ROOM_DATA_FORMAT "Animated
                 tiles"; the GreatTree sway flips on $C8A7 bit 1) [S99]
   C925     1    wScreenIndex — current screen of the room (0-15, row*4+col)
   C926     1    Gate wanderer's screen: bank $16 floor generation sets it
                 to the screen holding the wandering NPC, $FF outside gates;
                 NPC behaviours E/F act only when it == wScreenIndex [S97]
   D7CA     8    Arena Battle room display list: [draw id, is_monster] x 4
                 for the room's NPCs $F0-$F3 — entry 0 = the master, entry 1
                 = slot 1, entry 2 = slot 0 (middle), entry 3 = slot 2;
                 monster draw id = species + $10; $FF = not drawn. Written by
                 ArenaBattleSetup ($04) / LoadArenaEnemyStats ($50) and, in
                 the patched build, bank $6E ArenaTeamFixup (team size)
                 [S109, PyBoy]
   D7D2   257    NPC slots: 8 x 32 B + terminator cell $D8D2 (field map:
                 ROOM_DATA_FORMAT "NPC RAM slot") [S91/S97]
   C935     1    Current Gate (wGateID): 0-31 vanilla, 32-95 the project's NEW
                 gates (S115; GATE_GENERATION §7.8)
   C936     3    Floor type 1/2/3 (maze biome / special-room / contents rolls)
   C939     1    Current Floor
   C93A     1    Last floor (floors before boss)
   C93B     1    Boss room map type
   C93C     1    Boss/floor tileset = DEPTH TIER 1/2/3 (also item-tier select)
   C93D     1    Maze size = the current pool's +25 byte (bank $01
                 LoadFloorAndEncounterData); the bank $16 maze carve count
                 (vanilla 3 / 8 / 15) [S103, static]
                 S122: 3-15 only — 1-2 can carve an empty floor (freeze,
                 measured), 0 / 16+ overrun the grid (GATE_GENERATION §4.2)
   C93E     1    bit 1 = the Repellant is active: bank $16 EncounterStep
                 (label16_6f05) returns at once (no encounter roll); cleared at
                 the next gate floor (bank $16 label16_5b4e) and by
                 ClearAnimationState. [S155] the field skill Repel $DE sets it
                 too (bank $72 RepelField72; outside a gate floor bank $72
                 RepelCommit72 clears it on arrival in another place).
   C93F     1    Floor shape mode ([$16:$6056 + RNG%5]; 0 carved, 1 plain, 2 pattern)
   C940    16    Floor screen GRID (4×4): byte = (piece<<4)|variant; $Fx = empty
                 (piece = MazePieceTable row, variant 0-11, 12 = plain) [S122]
   C950    16    Floor grid paired per-cell state buffer (explored, map overview)
   C960     1    Staircase screen index (down-stairs cell)
   C962     2    Stairs tile offset in the 32-wide screen map [S122]
   C964     4    Stairs absolute pixel X / Y [S122]
   C926     5    Wandering maze NPC: screen ($FF = none) + pixels [S122]
   C92B     3    Maze NPC kind / sub-kind / explored state ($C92D) [S122]
   C0A0     9    Maze builder scratch: class counts (carve), then arrival screen +
                 pixels ($C0A0-$C0A4), stairs pixels ($C0A5-$C0A8) [S122]
   C0A9     1    Placement try counter (64 per pass, 16 per item) [S122]
   C0B0     9    MazePassableTest 3×3 blocked map [S122]
   C500    ~40   MazePickPiece candidate list [piece, running share], $FF $FF [S122]
   D793    ~49   Maze floor item list [kind, sub-kind, X, Y] (absolute metatiles),
                 $FF after the last (GATE_GENERATION §5) [S122, PyBoy census]
   C100    16    Per-screen content state (item/master placement)
                 [S97 r2] ALSO the field dialog box's tile backup: the 5 box
                 rows x 20 at $C100/$C114/$C128/$C13C/$C150 (bank $06 dialog
                 state 0 saves, states 12/15/19 restore) — 100 B, while a
                 box is open. $C915 = dialog state, $C919/$C91A = box base
                 BG-map address (rows 13-17 or 0-4). The YES/NO box backs
                 the 18 visible BG rows (32 each, 576 B) up to $C500
                 (bank $56 SetB56_4855; bank $00 ClearTextBitsRedraw).
   C82D     2    Text print pointer: advances while a text box prints, stands
                 still when the box waits for A (the Playback window's auto
                 text presses A then) [S118, PyBoy]
   C825     1    Text engine flags [S120, bank $56 TextCodeTable read]: bit 1 = no
                 per-letter delay ($F5), bit 2 / 5 = clear / wait states ($F7 / $FA),
                 bit 3 = custom delay $C833 ($F8), bit 4 = printing an INSERT ($F6 /
                 $F9; $F0 returns to $C831/$C832), bits 6 / 7 = $FB / $FC params
   C826     1    Text engine flags 2 [S120]: bit 0 = VOICE on (the per-letter blip;
                 $EA / $EB / $FD set it, $FE clears it), bit 7 = print at once ($ED,
                 or a held button)
   C827     2    The text's destination [S166, PyBoy]: a menu's TEXT CANVAS = a VRAM tile
                 address ($8800-$97FF, e.g. $8A40 the Vault's PUT TAKEEXIT, $8B00 the
                 menus' 2 x 18 message window) the engine draws the glyphs INTO;
                 set by `ld hl, <addr>` + the bank's helper (bank $09 LoadFld9_412f,
                 bank $51 LoadBtlS_73a3 …: saves / restores $C827-$C82A around a
                 bank $41 entry 2 call). TEXT_SYSTEM "Text canvases (S166)"
   C829     1    The canvas's rows (E of the helper's DE) [S166]
   C82A     1    The canvas's cells a row (D of the helper's DE) [S166]
   C831     2    Saved text pointer while an insert prints ($F6 / $F9) [S120]
   C840     1    The voice blip's sound id: $5B after $EA, $5A after $EB — bank $00
                 HandleTextCharacter plays it per printed cell [S120, PyBoy-measured]
   C0C8     9    Name buffer: $F6 copies the 8-byte hero name $CA42 here (+ $F0) and
                 prints it [S120]; the naming screen's edit buffer too (bank $09)
   C850     1    Field busy (fade / room load / box): a tool must wait for 0
                 before interacting after a warp [S118, PyBoy]
   C968     1    [[Dragon_Warrior_Monsters/Notes#Map_Type_IDs|Map type]] (wMapID)
   C969     1    flag_in_gate (wInGateworld)
   C96A     1    wMapIDMirror — WRITE-ONLY copy of wMapID (bank $01 InitFieldState, bank $15
                 new game / link seed); never read by literal or pointer in either tree (S133
                 census). Saved ($A0A4) but dead. Labelled S133.
   C96B     1    wInGateworldMirror — the same for wInGateworld (S133). Saved ($A0A5), dead.
                 00 - Not in a Gate (or fixed special-room template)
                 01 - In a Gate (procedural maze mode)
   C8EA     1    Field-live/battle-resume flag (S68): field init sets 1;
                 BattleExitHandler sets bit 7; nonzero -> bank $01
                 ClearAnimationState SKIPS its reset, so script state
                 $D8D5-7 survives and the NPC script RESUMES after a won
                 battle. Cleared (res 7) on loss/arena warps -> full re-entry.
                 S152: 0 on a NEW GAME's first field load -> ClearAnimationState
                 zeroes $D92A-$D9E9 (step counters, room-state bytes, flags
                 $0000-$0277) and LoadFieldTilesDMA takes DefaultSpawnTable
                 (no warp) — DATA_STRUCTURES "New game start (S152)"
   C8EB     1    wGameState flags, routed per field frame by bank $06
                 FieldStateDispatch (entry 6) in priority order bit 5 (map change
                 in progress -> MapTransitionMachine), 7, 4, 0, 1 (field menu ->
                 bank $07 entry 0), 3 (bank $19 entry 0), 6, 2 [S100].
                 Bit 6 = battle REQUEST latch (set by wild
                 encounters + script battle opcodes; the ROM's only res 6 is
                 $13:$73F5 in the $C905 battle-transition machine) [S68]
   C8EF     1    GameAction sub-command (script opcode $04 param; bank $0A
                 dispatches 5 = arena-lobby party list, 6 = Starry Shrine
                 breeding list, 7 = egg evaluator, 11 = shrine entry) [S104]
                 S109: indexes bank $09 ScreenEffectTable09 first; type 4 =
                 the arena class-registration menu (ArenaClassMenu)
                 S127 (code + PyBoy): bank $0A type 5 = a breeding MASTER's own
                 monster (map $09 screen 1; base $0600, the mate in $C8F7/8),
                 6 = Grandpa's BREED / HATCH / EXIT (base $06F0), 11 = "Take …
                 with you now?" after the naming — DOC_AUDIT S127
   C8F7     2    The breeding mate's enemy row (op $42 param 1; bank $0A
                 LoadFldA_4ba2 builds it and names its species into $C180) [S127]
   C8FB     7    The return point of op $4E / $42: $C8FB map, $C8FC gate flag,
                 $C8FD-$C900 pixel X / Y, $C901 the player's facing; ops $43 /
                 $4F go back there (the breeding ceremony) [S127]
   C902     1    The actor op $42 saved; op $44 turns it to the player [S127]
   C89B     1    BG shade map: $D2 normal; the vanilla fade steps $E7 / $FB / $FF
                 (black); $00 = every pixel its palette's colour 0 (BANK04 "Writing
                 scenes") [S119, PyBoy]
   C89C     1    OBJ shade map 0 (normal $D2) [S119]
   C89D     1    OBJ shade map 1 (normal $E2) [S119]
   C8B1     1    Screen shake up-down: frames left (ROM0 ScreenShakeTick, rSCY -4..+3)
                 [S119, code + PyBoy]
   C8B2     1    Screen shake left-right: frames left (rSCX) [S119]
   C8EC     1    All field sprites hidden (non-zero: player, followers, NPCs, the
                 gate object not drawn); set 1 by room transitions, cleared by
                 the engine only when $D92B is not 1-5 [S118f, code]. S125: the
                 WarpWing's exit (bank $07, after the warp mailbox) sets it 1 itself
                 and leaves the clearing to the Castle's arrival — a warp anywhere
                 else kept every sprite hidden (PyBoy); a hub room's arrival script
                 clears it for that reason (PROJECT_COMPILER §2.38)
   C8F2     2    The name buffer the naming screen edits ($CA42 = the HERO's name,
                 printed by text code $F6 [HERO]) [S118f]
   CA42     8    The hero's name ($F0-terminated; new game: placeholder $D3-$D6) [S118f]
                 S153 (measured, the original ROM too): NEW GAME leaves $D3 $D4 $D5 $D6
                 $00 $00 $00 $00 — the four TERRY glyphs, four digit-0 glyphs and NO $F0;
                 printed before the King's naming screen ($F6 copies 8 bytes) = "TERRY0000"
                 (a project's room start that skips the naming)
   C8F4     1    Naming screen: species + $10 of the monster being named
                 (0 = placeholder name); set by the recruit (bank $51) and
                 script (bank $04) paths; read by bank $09 LoadFld9_688e [S104]
   C8F6     1    Naming screen: struct byte +$0B of that monster; bit 0 (the
                 gender bit, cf. bank $0A `and $01 / add $a7` sex glyph)
                 picks the second half of the family's 16-name pool [S104]
   C8ED     1    Follower-render suppression mask (bits 1-3 = the 3
                 followers); boss win ($DA09==3) sets $0E, kept by bank $01
                 only while $D92B==7 — cosmetic [S68]
   C905     1    Transition sub-state. Map changes: set 0 with wGameState bit 5 by every
                 exit/warp/staircase path; bank $06 MapTransitionMachine picks
                 0 = normal fade or $10 = in-gate/special-room style for the room
                 being LEFT (24-entry MapTransStateTable) [S100]. Battles:
                 Battle-transition machine state (bank $13 label13_7366:
                 BGM $4B/$4D, random wipe $C906, sets wGameMode=2) [S68]
                 Arena class menu (bank $09 screen effect type 4,
                 ArenaClassMenu): $C905 = outer state 0-4 (window / run /
                 close), $C906 = inner state 0-8 (ArenaClassMenuStateTable);
                 cursor $C8E2 (row; the group formula masks bit 7) / $C8E3 (column); won marks
                 per class written to $C0D8.. ($90 open / $AC star) while the
                 menu is up [S109]
   C96D     1    Gate to warp to
                 S133: = wWarpGateId, the transition mailbox's DESTINATION MAP (or a gate
                 number when wWarpFlag = 1); committed to wMapID by bank $0B entry 0, then bank
                 $73 entry 0 (the single commit hook). Every writer + reader: CROSSBANK_ROOMS
                 "S133 capacity audit".
                 S152: a custom new game's room start writes it (bank $79 entry 2
                 NewGameStart, with $C96C := 1, wWarpFlag := 0, $C96F-$C972 the
                 cell): left 0 the first load went to the Castle (map 0, measured).
   CA38     1    Encounter pool index (gate + floor → pool via $01:Call_69e1)
;  Gate floor generation pipeline (these vars): see GATE_GENERATION.md
   CA39     2    Counter before random encounter
   CA40     1    Breeding/hatch offspring slot (S56): first-empty index chosen
                 by $16:jr_016_402d, persisted for the script-side finalizer
                 $04:ScriptCmd3A_ToBreedingScene ($CAC0 := [$CA40] then bank $16 entry 4)
   CA41     1    bit7 = farm SLEEP pool active (SRAM $B124; see sleep row
                 below / ARCHITECTURE SRAM map). Other bits unknown.
   CA42     9    Monster-name text scratch (S56): nickname (+$0C, 8-9 B) of
                 the current/new monster copied here for the text engine
                 (writers: $14 builder, $12 farm detail, $01 placeholder
                 codes $D3/$D4/$D5)
   CA4B     3    Gold
   CA51    20    Items
   CAB9     1    Starry Night cutscene selector. Set by engine (bank $2D).
                 Castle script 0 branches on values 1/2 to choose post-
                 tournament path. Value determines which variant of the
                 Starry Night victory cutscene plays (sets flag $00F1).
   CA94    30    Library species bit array (bit N = species N) — "SEEN" in the
                 old docs, but S158 (code-read, every writer; PyBoy: a bred egg set
                 FangSlime's bit) shows it means EVER OWNED: the only writers are
                 SetBitInArray at bank $14 label14_40b4 (a monster CREATED into the
                 roster — a join, a gift; not the staging slot $15), bank $16
                 BreedCreateOffspring (the EGG's species, at the ceremony) and bank
                 $51 SetBtlS_6928 (a monster that joins after a battle); nothing
                 clears it. Read by the library, the breeding preview, story check
                 `seen`, the S158 hints' "skip owned".
                 (was: "Set via SetBitInArray on add-to-storage ($14:label14_40b4);")
                 bank $07 completion counters scan bits 0-$EF (240 bits →
                 $CA94-$CAB1). Bit order MSB-first: byte $CA94+id/8, mask
                 $80>>(id&7) (ROM0 $26D5 table; PyBoy S105: species 4 =
                 $CA94 $08). New species 221-239 (S105 G3) = $CAAF bits 2-0,
                 $CAB0, $CAB1 — inside the scanned extent (benign) but they
                 COUNT toward the 100-monster library reward checks (S54).
   CA8D     1    PARTY COUNT (0-3) (S56). Recounted by the canonicalizer
                 ReadPartySlotInfo ($01:$46F6, bank $01 entry 5).
   CA8E     3    PARTY SLOT LIST (S56): three indices into the 20-slot
                 monster array ($FF = empty entry). Party membership is
                 list+flag, NOT positional — see MONSTER_DATA "Party/farm
                 boundary semantics". Battle copies it to $DA15-$DA17.
   CA91     3    Per-party-member follower sprite-type cache
                 (species+$10, positions 0/1/2; loader $01:LoadPartySpriteVRAM)
   CAC0     1    Current monster slot index (used by Call_000_223b/
                 GetMonsterDataPtr; 0-19 real, $14/$15 staging; one bank $12
                 site reuses it as a flat family index scratch)
   CAC1   149    Party monster slot 0 (base address; see Party Monster
                 Structure below). In-use flag +$00 is TRI-STATE (S56):
                 $00 empty / $01 farm / $02 party.
   CB56   149    Party monster slot 1 ($CAC1 + $95 × 1)
   CBEB   149    Party monster slot 2 ($CAC1 + $95 × 2)
                 ... 20 slots total, each $95 (149) bytes.
                 Slots hold party + farm + eggs under ONE 20-slot limit.
                 Access is INDEXED ONLY (GetMonsterDataPtr: HL = field + A×$95)
                 — there are ZERO literal refs to slot 3-19 addresses. Do not
                 place anything at $CAC4-$D664 (see audit_wram.py, S54).
                 **S60 (CF3): SUPERSEDED for $CC80-$D664** — farm slots 3-19
                 moved to SRAM $A3BA-$AD9E (live in the save image); the WRAM
                 window is FREED. (An earlier "link+arena still time-share it
                 as scratch" clause here was UNSOURCED and is refuted by the
                 S56 access map — no non-array writer into the window exists;
                 link/trade uses staging $D665/$D6FA, outside it. S65 /
                 DOC_AUDIT.) **S65 layout of the window**: wCustomNPCBuffer
                 $CC80 (128 B) / wCustomExitBuffer $CD00 (127 B) /
                 step-counter region $CD80-$CFFF (compiler-owned, 640 B; S140: with
                 more than one region, wCustomStepRegional .. $CFFF is shared by every
                 region's counters and zeroed by bank $73 RegionEnter on a region change;
                 S146: its first free byte (normally $CD80) is wCustomStepZero — the
                 one shared, always-0 counter every one-state custom screen reads,
                 below wCustomStepRegional so RegionEnter never touches it) /
                 wMonList $D001-$D040 (64 B, FX1/S71: roster display
                 lists + canonicalizer compaction map, relocated from $C0D8
                 whose safe extent ~36 B overflows at 40 slots) /
                 wBoxAttrSave $D041-$D0A4 / wBoxAttrMask $D0A5 / wBoxAttrRow
                 $D0A6 / wChoiceAttrSave $D0A7-$D0C4 (S97 r2: GBC attrs under
                 the dialog / YES-NO box in free-colour custom rooms, bank
                 $73 entries 14-18) /
                 [S102] wTileAnimRoom $D0C5 / wTileAnimLeft $D0C6 /
                 wTileAnimVBK $D0C7 / wTileAnimSrc $D0C8-$D0C9 /
                 wTileAnimState $D0CA-$D109 (32 groups x timer, step) — the
                 bank $6C own-tile-animation state (PROJECT_COMPILER §2.19) /
                 [S105 G3] wNewSpeciesGid $D10A-$D10B — the follower
                 gfx-ID a new species' FollowerArtResolveXX fork computes
                 ($7E00+(id-221)*2, written right before the caller reads it) /
                 [S111] wLearnRowBuf $D10C-$D11D — one custom-skill learn
                 row (18 B), copied by bank $72 CustomLearnRow72 right
                 before bank $06 LearnLoopFork's scanner reads it /
                 [S114] wEncListBuf $D11E-$D137 — the 26-byte encounter
                 list in use (bank $01 LoadNextDungeonFloor copies it) /
                 [S115] wGateRowBuf $D138-$D13F — a NEW gate's 8-byte
                 GateFloorDataTable-format row (bank $76 NewGateRowCopy,
                 written right before bank $16 entry 5 reads it) /
                 [S117] wExtFlags $D140-$D23F — the extended event flags
                 $1000-$17FF (ROM0 ComputeFlagAddress -> bank $73 entry 21
                 FlagAddr). A non-transient carve of this window (S140: with
                 wMapRegion $D536, below): bank
                 $73 ExtFlagsCommit / ExtFlagsRestore carry it through the
                 explicit save via SRAM bank 3 "X1" (EVENT_FLAGS "Extended
                 flags (S117)", ARCHITECTURE "SRAM bank 3 (S117)") /
                 [S117] wShopID $D240 — the shop list a shopkeeper sells
                 (list index + 1, written by a `shop` script right before
                 opcode $04; read by bank $77 ShopFill at every BUY, cleared
                 by ShopClose; 0 = the vanilla room rule) /
                 [S117b] wPushAttrOn $D241 / wPushAttrRow $D242 — bank $77
                 ScreenPush scratch (attributes of the bank $09 screen push in
                 free-colour custom rooms; transient) /
                 [S121] wMillyLayout $D243-$D2E2 (160 B) — the Milly hook's
                 frame tables for the player shape (bank $79 entry 1 copies
                 them at every field load while flag $179F is set; entry 0
                 hands them to bank $04; transient, rebuilt per load) /
                 [S123] wNpcColour $D2E3-$D2EA (per NPC slot: $80|OBJ palette, 0 =
                 own colours; written by bank $60 CopyNPCListToBuffer from the $A2
                 prefix, read by bank $60 entry 11 NpcColourDraw) / wNpcColourMap
                 $D2EB / wNpcColourScr $D2EC (the wMapID / wScreenIndex the colours
                 belong to — a stale list never colours another room) /
                 wNpcColourNext $D2ED / wNpcColourK $D2EE (copy scratch); transient,
                 rebuilt at every list copy /
                 [S125] wHubReason $D2EF (why the player was just sent to the
                 project's hub: 1 lost / 2 wiped / 3 WarpWing / 4 final lost / 5 a
                 script / 6 arena won / 7 a CONTINUE of a save whose place the build
                 lacks [S138, bank $71 entry 10 ContinueCheck] — HUB_* EQUs; written by bank $71 entry 9
                 HubWarp and the "home" script ladders, read and cleared by the
                 hub room's arrival script; 0 after a Castle warp) /
                 [S126] wServiceTileSave $D2F0-$D4EF (512 B: the room's tile
                 slots $60-$7F, VRAM $9600-$97FF, saved by bank $77 entry 6
                 ServiceOpenTiles when the farm / egg appraiser opens in a
                 custom room — they draw their icons there and the game never
                 restores them; entries 4 / 5 put them back at the close) /
                 wServiceTileSaved $D4F0 (1 = the save holds this screen's
                 tiles; cleared at the restore) / wServiceLines $D4F1 (the
                 active service line set, 0 = none: a service / shop script
                 writes n before its op $04 and 0 after; read by bank $77
                 entry 3 SayText) /
                 [S127] wBreedLast $D4F2 (the breeding NPC number 1-255 the player
                 last talked to; the room's return script turns that NPC at
                 $D951 $F0/$F1/$F2) / wBreedSlots $D4F3-$D502 (4 random-breeder
                 slots x [state 0 roll / 1 rolled / 2 done, pool, enemy row lo,
                 hi]; bank $77 entry 8 BreedSlotEID rolls a slot at its first
                 mate load; bank $73 entry 0 clears the states at every
                 committed map change except into map $08 / with $D951 >= $F0)
                 / wBreedVals $D503-$D506 (the last roll's level, arena x12,
                 seen/2, story points) / wBreedMask $D507 / wBreedStep $D508
                 (BreedRoll scratch) /
                 wStoryFlag $D509 (S129: bank $77 StoryCheck's answer, $FF / $00 —
                 the byte bank $73 FlagAddr returns for a virtual flag $18xx;
                 EVENT_FLAGS "Story checks") /
                 wPlaceIdx $D50A (S136, ARC CAP2b: the place's index inside its home bank —
                 bank $60 PlaceOf writes it before EVERY forwarded call, the home bank's
                 reader block indexes its tables with it; one call's scratch, never a cache) /
                 the RENDER WALK block $D50B-$D535 (S137, ARC CAP2c; 43 B, rebuilt by the
                 home bank's CustomRenderCopy (bank $60 entry 13) at the start of EVERY bank
                 $17 entry 0 / 1 walk of a custom room — never a cache): wRenderTable $D50B
                 (= wRenderScr - 2 * wScreenIndex; the walk adds it back), wRenderScr $D50D
                 (= wRenderRow), wRenderRow $D50F-$D514 (dw wRenderZero, db attr entry, attr
                 bank, dw palette pointer), wRenderZero $D515 (always 0: the "step counter"
                 the walk reads), wRenderPal $D516-$D535 (slots 0-3 of the state's project
                 palette; a borrowed vanilla palette is read in bank $17 instead) /
                 [S140, ARC CAP3a — regions] wMapRegion $D536 — the current custom
                 place's REGION (a place = (wMapRegion, wMapID); 0 = the ids written
                 $6B-$EA); SAVED: SRAM bank 3 magic "X2" + $A002 (bank $73 ExtFlagsCommit /
                 ExtFlagsRestore; an "X1" save loads as region 0); changed only by bank $73
                 RegionCommit / RegionEnterE and a load; zeroed by a new game (CF3NewGameClear)
                 and by a stale CONTINUE (bank $71 ContinueCheck) /
                 wWarpRegion $D537 — the next room commit's region + 1 (0 = keep): bank $71
                 HubWarp, a script warp's compiler-inserted `write_ram`, Play here; cleared by
                 RegionCommit /
                 wExitLinks $D538-$D55F — 20 × [region, real map id], one per exit LINK id
                 $EB + k in the current exit list (place_readers CopyExitListToBuffer; read by
                 RegionCommit) (ARCHITECTURE "Regions (S140)") /
                 [S141 r3] wNpcSheetIdx $D560 — the NPC sheet cache index c being DMA'd: bank
                 $0B CmpRoom_4839 / bank $06 ReloadNPCSheets write it, bank $77 entries 12 / 13
                 NpcSheetLoad read it (a custom room's sheets 3-5 also go to VRAM bank 1;
                 PROJECT_COMPILER §2.40 "S141") /
                 [S150] wTextOvrMode $D561 — 1 = the current text lookup is a COPY (ROM0
                 SaveBankAndSwitchCopy, RunTextHandler's call), 0 = show; zeroed by every
                 lookup (bank $60 TextOverride / the text home bank's TextOvrFind) /
                 [S150] wTextOvrPtr $D562-$D563 — an edited text's address (show) or the
                 copy buffer [$C837] (copy); SaveBankAndSwitch's level 2 reads it through
                 DE = wTextOvrPtr - 2 * id (TEXT_SYSTEM "Edited game text (S150)") /
                 [S151] wItemBase $D564 — the BEHAVIOUR id of the item whose record was copied
                 last (bank $77 entry 16 ItemRecordCopy): itself for 0-43, the base for a
                 project item 44-127; banks $03 / $07 / $09 dispatch on it /
                 [S151] wItemInUse $D565 — the item the hero picked in battle (bank $77 entry
                 18); banks $52 / $54 name the item from it (DATA_STRUCTURES "Items (S151)") /
                 [S153] wCreditsAfter $D566-$D56C — where the field goes on after a project's
                 "Roll the credits" (bank $77 story command 6 writes it, bank $79 entry 4
                 CreditsAfter reads + clears it at CreditsDone): +0 set, +1 map, +2 region + 1
                 (0 = region 0), +3/+4 X px, +5/+6 Y px; 0 = the game's bedroom (PROJECT_COMPILER
                 §2.61) /
                 [S154] the memorial $D56D-$D597 (bank $79 entries 6-9; DATA_STRUCTURES
                 "The memorial (S154)"): wMemCount $D56D / wMemHead $D56E — the live entries
                 of the list in SRAM bank 3 ($A110 + 8 × ring index): zeroed by every load and
                 a new game like the rest of this window, so they ride the EXPLICIT save
                 (bank $73 MemorialCommit → bank 3 $A003 "M1" / $A005 / $A006,
                 MemorialRestore at the load); transient: wMemPartyN $D56F (the party count
                 at the battle's start), wMemPlace $D570-$D571 (region, map of the last full
                 room load — a different place re-rolls), wMemPicks $D572-$D579 (per statue
                 the ring entry shown, $FF none), wMemGone $D57A-$D589 (128-bit roll bitmap),
                 wMemDraw $D58A-$D58F (species + 4 tile ids + the shade map, S154 r2, for the
                 picture bank), wMemCur $D590-$D596 (one entry), wMemTmp $D597-$D598 /
                 [S158] the breeding hints $D599-$D5BB (bank $79 entries 10-12; DATA_STRUCTURES
                 "Breeding hints (S158)"), all transient — what the player KNOWS is in SRAM bank
                 3 ($B000 / $B100, written at once): wHintPlace $D599-$D59C (region, map,
                 wGateID, wCurrentFloor of the last room load — another one = a new visit) and
                 wHintLatch $D59D-$D5AC right after it (per monument slot the hint shown this
                 visit + 1; HintRoomNote clears both in one run), wHintCur $D5AD-$D5AE (the
                 hint in the inserts), wHintSay $D5AF (1 = the next SHOWN text is its riddle,
                 bank $60 TextOverride), wHintRow $D5B0-$D5B1 (the special-table row bank $69's
                 scan matched, $FFFF none — every breeding, every build), wHintCursor
                 $D5B2-$D5B3 (an archive's next position), wHintN / wHintK $D5B4-$D5B7,
                 wHintTmp $D5B8-$D5BB (the monument's slot / families / scratch) /
                 S168 (page 2, ROADMAP P3.3g): wPage2On $D5BC (1 = the room on screen draws
                 page-2 tiles: set at every room-sheet load by the page-2 home bank's Page2Room,
                 read by bank $73 BoxAttrActive / bank $77 PushAttrActive) / wTileAnimDstVBK $D5BD
                 (the own-animation player's destination VRAM bank) /
                 S177 r2: wPushRunRow / wPushRunEnd / wPushRunMenu $D5BE-$D5C0 (bank $77
                 PushRunIsMenu: the row / end column / verdict of the run of tiles < $80 analysed
                 last — a menu letter whose slot number equals the room tile under it) /
                 wCustomPool $D5C1-$D5E4 (transient reserve; $D5BE before S177 r2, $D5BC before S168, $D599 before S158, $D598 in S154 r1, $D56D before S154, $D566 before S153, $D564 before S151, $D561 before S150, $D560 before S141, $D536 before S140, $D50B before S137, $D50A before S136, $D509 before S129, $D4F2 before S127,
                 $D2F0 before S126, $D2EF before S125, $D2E3 before S123, $D243
                 before S121) /
                 wPoolBounce $D5E5-$D664 (128 B, FX1: sleep-pool swap
                 scratch; the v1 drain halved-pending use died with the
                 S71v2 exp-scale veto).
                 TRANSIENT permanently: the window's SRAM image is the live
                 farm, so the CF3 copy skips it BOTH ways; init guaranteed
                 zeroed at power-on/new-game/restore (bank $73 entry 6
                 tail-clear, S65). Vanilla literal refs inside the window are
                 data-as-code artifacts ($CD = the CALL opcode minting fake
                 $CDxx operands) — structural proof: the vanilla array lived
                 here. Party 0-2 ($CAC1-$CC7F) + staging $14/$15
                 ($D665-$D78E) remain live WRAM. See MONSTER_DATA "CF3 as
                 built (S60)"; patches/wram.asm banner.
   1:D664        TRUE end of party/storage monster data (slot 19 = $D5D0 +
                 $95 - 1). The old "D6B0" figure here was wrong (S54).
                 History: custom state $D378/$D478-$D48B (S53) → refuted S54
                 (inside slots 14-16; egg-give crash) → scratch/counters to
                 $DE74 (S55) → buffers stayed $D379-$D477 as accepted hazard
                 (phantom spawns, S58) → hazard structurally retired by CF3
                 (S60) → buffers/counters migrated INTO the freed window at
                 $CC80/$CD00/$CD80 (S65; see row above).
                 STAGING PSEUDO-SLOTS (S56): GetMonsterDataPtr masks $7F, and
                 indices $14/$15 address two more 149-B slots at $D665-$D6F9
                 and $D6FA-$D78E (inside the save image): breeding parents
                 (both parents copied+deleted there before bank $16 runs;
                 parent fields read as +$0BA4/+$0BA4+$95), link-trade
                 transit, and bank $15 menu scratch. Do not place anything
                 at $D665-$D78E either.
                 SLEEP POOL (S55): a SECOND 20-slot x $95 monster array lives
                 in SRAM at $B124-$BCC7 (never WRAM-resident): the farm
                 "sleep" batch. Gated by $CA41 bit 7; scanned in-place by
                 bank $07 (EnableSRAM per access) e.g. for library counting.
                 One-way archival (no wake path known; FAQ + user).
; Party Monster Structure ($95 = 149 bytes per slot, 20 slots):
;   Base = $CAC1 + slot_index × $95
;   Call_000_223b: HL = field_addr + index × $95
;
;   Offset  Size  Field
;   $00     1     In-use flag: $00 empty / $01 farm / $02 party (S56)
;   $09     1     Species ID
;   $0A     1     Family
;   $0C     9     Nickname (S56; the old "$14 Name data 1 B" row was the
;                 last byte of this field)
;   $29     8     $FF-terminated ID list A (semantics unverified; sanitized
;                 by $01:ScanPartySlotTable) (S56)
;   $31     25    $FF-terminated ID list B (same sanitizer) (S56)
;   $4A     1     Battle status; bit7 = KO/incapacitated (no exp, not
;                 counted for the party share; bulk-cleared by
;                 $01:IteratePartySlots20) (S56)
;   $29     8     Skill array (8 slots; the SKIL menu caches this to $CAEA) [S73]
;   $4B     1     Level
;   $4C     1     Level cap
;   $4D     3     Experience (24-bit)
;   $50     2     Current HP (16-bit)
;   $52     2     Max HP        [S73 CORRECTION — the old "+$52 MP" row was
;   $54     2     Current MP     wrong: the field afford check reads +$54,
;   $56     2     Max MP         Heal validates +$50 vs +$52, and the harness
;   $58     2     ATK            record shows cur/max pairs 001B/001B,
;   $5A     2     DEF            0062/0062. ATK/DEF/AGL/INT shift +4.]
;   $5C     2     AGL
;   $5E     2     INT
;   $62     1     Plus value (0-99)
;   $68     27    Resistances

   1:D7B8   1    Main character sprite being displayed
                 00 - Front, still
                 01 - Side, still
                 02 - Back, still
                 03 - Front, walking
                 04 - Side, walking
                 05 - Back, walking
   1:D8D3   1    Copy of current map_type (selects script data bank)
                 See wC968
   1:D8D4   1    NPC script_id (selects per-NPC script in banks $0C-$0F)
                 Used by ScriptDataLookup: $41BA[map_type×2] → per_map_table[script_id×2] → data
   1:D8D5   2    Script counter (16-bit position in NPC script data)
   1:D8D7   1    Script state flags (S118, handler code + PyBoy): bit0 active,
                 bit1 text queued, bit2 delay ($09), bit3 a WAITED walk
                 ($0A/$0B/$10/$11: actor $D8DC, deltas $D8DD/$D8DF), bit4
                 movement programs queued (buffers $D8E9), bit5 lock facing
                 ($1D/$1E), bit6 walk_fast ($22: programs run twice a frame).
                 BANK04_SCRIPT_ENGINE "Script State Flags".
   1:D8D8   1    Script flags 2 (S118): bit0 next text box at the BOTTOM ($3C),
                 bit1 at the TOP ($3D) — read + cleared by bank $06's box
                 placer; bit2 long delay ($4D: $D8DB counts every tick)
   1:D8D9   2    Queued text ID (16-bit) for ROM0 dispatch
   1:D8DB   1    Delay frame counter (decremented by entry 4)
   1:D8DC   1    NPC number for pending walk-toward (1-based)
   1:D8DD   2    NPC X movement delta (signed 16-bit)
   1:D8DF   2    NPC Y movement delta (signed 16-bit)
   1:D8E3   2    Movement-program parameters for programs $15-$18 (length /
                 curve set, curve) — written with write_ram2 before $1C [S101/S118]
   1:D8E9  64    Movement buffers, 8 × 8 B (buffer n = actor n; 0 = player):
                 [active, step, program, actor, dx lo/hi, dy lo/hi]; written by
                 $1A/$1B/$1C, run by MoveProgramsAll ($04:$43EC) [S118]
   1:D92A ~113   Room step counters ($D92A–$D99A). One byte per screen, value
                 selects which step entry (NPC set + exit set + tile layout) is
                 active. Set by script opcode $12 (WriteRAM). Full mapping in
                 StepBlk_* labels in patches/bank_00b.asm. Key addresses:
                   $D92A-$D92C  Castle screens 0/1/5
                   $D92D-$D934  GreatTree (8 screens)
                   $D935-$D93A  Bazaar (6 screens)
                   $D93F-$D944  Farm (6 screens)
                   $D977-$D97A  Boss rooms (Villager/Talisman/Memories/Bewilder)
                   $D951        Map $08 (the breeding ceremony): its stage 0-7 and
                                the return codes $F0 (Grandpa: ask HATCH) / $F1
                                (Grandpa: the naming) / $F2 (a master: "I hope…")
                                that the room's entry script reads [S127]
                   $D998        Shared by 65 single-step screens (rooms $50/$51/$5F,
                                Coliseum, forest / maze / conveyor …); nothing
                                writes it — always 0 (S146 ROM scan)
                   $D99A        Last used (Room_5E)
                 Custom rooms: $D95E (room $6B, shares with MedalManRoom),
                 $D9A0-$D9A2 (room $6C, unique). See ROOM_DATA_FORMAT.md.
   1:D99B  ~32   Event flag bitfield. Flag BC → byte $D99B+(BC/8), bit (BC&7).
                 182 unique flags used. Set by cmd $03, cleared by $02, checked by $00/$01.
   1:D9C8   3    [CF2, S57] wPendingFarmExp — pending farm exp, 24-bit LE,
                 clamp $98967F. Fed per battle by bank $50 CF2FarmShareDivert
                 (total/16); drained by bank $73 entry 0 at the bank-$0B
                 map-change commit when the destination is non-gate. Carved
                 from the clean event-flag block (flags $0168-$017F RETIRED —
                 EVENT_FLAGS.md); inside the save image ON PURPOSE (in-gate
                 save rooms exist). Vanilla never touches these bytes.
   1:D988   1    Current step in Labyrinth (part of step counter range above)
                 From the initial room:
                   RIGHT (north one): Mimic
                   DOWN DOWN DOWN RIGHT (south one): Watabou doll
                   UP UP LEFT (south one): Empty spot
                   UP UP UP LEFT DOWN DOWN LEFT (north one): Boss
   1:D997   1    Current step (?) in Unused Gate
   1:D999   1    wArenaStarryBattle — step counter of map $5D (Arena Battle
                 room; zero literal code refs, accessed via the step system).
                 Written by Arena Lobby scr6: 0 = normal arena, 1 = Starry
                 Night, 4 = Monster Grandpa's match. Bank $50 post-battle advances the
                 Starry phase 1→2→3 ($50:Jump_050_640a). [S67]
                 S128: as the $5D room's step counter it picks the state: 0 = the
                 classes (layout $2314, day), 1-4 = the night arena ($2315) — a
                 copy of $5D needs all 5 states (PROJECT_COMPILER §2.41).
                 S116 (code-read, bank $50 ~$6470): 1 for the Starry Night's three
                 matches (wColiseumBattle 0-2); winning the third sets 2 = the FINAL
                 battle — the one bank $51 LoadBattle gives battle song $2B (vanilla;
                 project: music.battle.starry); after it 3.
   1:D9CD   1    wColiseumBattle — match index 0-2 within an arena class OR
                 within the in-gate Coliseum trio; also used during Starry
                 Night. Sentinels: $FE = class complete (Arena Lobby scr0
                 victory processing), $FF = lost. Feeds the $1F/$50 arena
                 formula EID = $E0 + 9*group + 3*battle + slot. [S67]
                 CAUTION: shares byte with event flag indices $0190-$0197
   1:D9CE   1    wArenaGroup — arena GROUP: 0-7 = classes G F E D C B A S
                 (bank $09 menu: 4*[$C8E3]+([$C8E2]&$7F)), 8 = Starry Night,
                 9 = King (both written by Arena Lobby scr6). Arena Lobby
                 scr0 branches 0-7 for the per-class victory cascade.
                 (Old "round counter / 254" description was S-era guesswork;
                 the $FE sentinel lives in $D9CD.) [S67]
                 CAUTION: shares byte with event flag indices $0198-$019F
   1:D9CF  ~8    Multi-use block $D9CF-$D9DE. Gate-room context: reset
                 counters written 0 on entry. In-gate COLISEUM context (map
                 $52): $D9CF = lifetime visit counter (bit7 = cap; ≥9 →
                 better prize table), $D9D0 = rolled prize item id,
                 $D9D1-$D9D6 / $D9D9-$D9DE = pending foreign-master parties
                 2 and 3 (3 × 16-bit EIDs each), chained by $50:SetBtl_67ae.
                 [S67] Shares bytes with flag indices $01A0-$01DF.
   1:D9E3   1    [S101 r3 CORRECTION: read ONLY by the castle-arrival King's-speech
                 chain $0C:$4804 (with $D92B = 7) and one castle NPC at $0C:$5066
                 (ROM scan of every op-$15 read); the priest path writes $FF.
                 GATE_GENERATION §7.7. The text below is the older reading.]
                 Story progression counter. Boss-defeat scripts set this to
                 increasing values:
                   48 after first boss (Beginning/Healer)
                   50 after second boss (Villager/Dragon)
                   ... increasing with each boss defeated ...
                   77+ late-game
                 Room-entry scripts (script_id=0) for Castle, GreatTree, etc.
                 branch on this value (via opcode $15 / cond_branch) to decide
                 which cutscene to play and which step counters to advance.
                 CAUTION: shares byte with event flag indices $0240-$0247.
                 Editor must never allocate custom flags at those indices.
   1:D9E2   1    Arriving at the Farm by the Shrine warp (script) [S118f]
   1:D9E4   1    The Well boss's tile event seen (script) [S118f]
   1:D9E5   1    The party is falling through a hole (script; the next room's
                 entry scene shows the fall and clears it) [S118f]
   1:D9E7   1    Gate-save CONTINUE count (S138, code-read): cleared by every CONTINUE
                 (bank $15 jr_015_44ee); set to 1 + re-saved by the DEAD block
                 ContinueGateSaveFirst — its twin ContinueGateSaveRelocate (a gate save
                 continued twice -> the Castle) is unreachable in the original game
                 (bank $15 `jr` over it). Patched builds reuse those bytes for the bank
                 $71 entry 10 call (stale saves, ARCHITECTURE "Stale places at CONTINUE")
   1:D9E8   1    Player input locked during a scripted scroll (non-zero skips free
                 walking, bank_006:3697; cleared by the scroll handler) [S118f]
                 S175: cleared ONLY by bank $06 ScrollEndCommit (the end of a screen
                 scroll); set by the GreatTree jump scripts — a jump landing on its own
                 screen never scrolls = a soft lock (ROOM_DATA_FORMAT "Jumping points")
   1:D9E6   1    Breeding "rare breed" flag — only the UNREFERENCED mutation $16:$44DA sets it; never set (S113)
                 CAUTION: shares byte with event flag indices $0258-$025F
   1:D9E9   1    Current step in multi-step screens
                 CAUTION: shares byte with event flag indices $0270-$0277.
                 Last byte included in SRAM save range ($C8EA-$D9E9).
   1:D9EC   1    Battle PHASE machine index — 18 states (S68; not 15), the
                 whole battle: intro 0-3, main 4-8, sequencer 9, post-battle
                 $0A-$0D, exit $0E-$11. Dispatch BattlePhaseTable $50:$5F3A,
                 gated by $DB73. Renamed refs: Jump_050_640a is now
                 BattleExitHandler; Jump_050_6aac is BattlePhase09_TurnSequencer.
   1:D9ED   1    Battle phase-9 sub-state (6 states, BattlePhase09SubTable
                 $50:$6AB0) [S68]
   1:D9F4   1    NESTED battle sub-machine index (11 states 0-10; ticked from
                 battle phase $04 via LoadBtl_4017 — battle-scoped, NOT the
                 main game state; wEventStateMachineIndex label is historical)
                 [S68]
   1:DA02   1    Enemy COUNT − 1 (0/1/2 → 1-3 enemies). [S67, code-derived]
   1:DA33   1    Battle frame-delay counter (phases $00/$07/$08/$0A) [S68]
   1:DA03   2    Enemy 1 stats EID, 16-bit LE (wTempEnemyId1 = low byte)
   1:DA05   2    Enemy 2 stats EID, 16-bit LE
   1:DA07   2    Enemy 3 stats EID, 16-bit LE
   1:DA09   1    Battle mode: 0 = field-touch (bank $06), 1 = scripted preset
                 (opcodes $05/$20/$36), 2 = party-scaled random ($52),
                 3 = boss ($5A/$5B). [S67; mode 1 + $DA02 semantics USER-VERIFIED
                 on HW (arena, SameBoy watchpoints); modes 0/2/3 code-derived]
   1:DA12   2    Enemy stats ID (16-bit, input for bank $14 loader;
                 = wTempEnemyStatsId)
   1:DA14   1    Give/creation target slot (S56): first-empty scan result;
                 consumed by the bank $14 record builder ($1402)
   1:DA15   3    Battle position -> array slot cache (S56): validated copy
                 of $CA8E-$CA90 made at battle setup ($51:LoadBtlS_40d1)
   1:DA18  25    Enemy stats copy (loaded by Call_014_4849)
   1:DA31   1    Species ID (input for bank $03 monster info loader)
   1:DA33  43    Monster info copy (loaded by Call_003_4446)
                 +$00=family, +$09=HP_growth, +$0F=resistances(27), etc.
   1:DA6F   1    Breeding: parent 1 (pedigree) species ID
   1:DA70   1    Breeding: parent 2 (mate) species or family code ($F0-$F9)
   1:DA71   1    Breeding: result species ($FF = not found)
   1:DA72   1    Breeding: parent 1 family code (family table)
   1:DA73   1    Breeding: parent 1 family code (special table)
   1:DA74   1    Breeding: parent 2 family code (special table)
   1:DA75   1    Breeding: parent 1 party slot index
   1:DA76   1    Breeding: parent 2 party slot index
   1:DA77   1    Breeding: offspring plus value (0-99)
   1:DB55   1    wBattlePostFlag = battle OUTCOME: 0=win, 1=loss, 2=neutral
                 (S68; set by bank $52 KO scans ~$76E0/$7727, XOR'd for link
                 peer at $52:$774F; loss skips exp+join and triggers the
                 Castle warp + gold/item penalty in BattleExitHandler).
                 HW-pinned S68: FLEE ends at 2 (resolver $50:$5808 — jumps
                 phase $0A, masks exp targets $DD1F-22 = $FF; $DB73-armed
                 edge -> 1); CAUGHT monster = plain win 0 ($52:$7729 via
                 phase-7 turn engine, backtrace-verified). Also briefly the
                 1/32 random intro-event marker at battle phase 2
                 (LoadBtl_5d29 rolls live RNG $C899/$C89A &$1F==$1F).
   1:DB73   1    BATTLE TYPE, set at init by LoadBtlS_43c9 ($51): arena
                 ($C86C!=0)->2; wild ($DA09==0)->0; scripted w/
                 wScriptMapType $5D->2; else (boss/scripted)->1. Gate
                 LoadBtlC_51aa ($53 entry $10): death/paralysis-class
                 skills ($12,$13,$14,$3E,$69,$6B,$71) auto-fail vs enemies
                 when ==1 (boss protection). Kamikaze forks on it (wild:
                 targetHP-1; boss: (casterHP-1)/2). $FF = loss freeze (set
                 for defeat jingle/fade; released at BattlePhaseFreezeWait
                 $50:$5F5E when [$DD80]&[$DD9A]==$FF) [S68, retyped S78]
   1:DB8B   8    Per-combatant METAL flag array (bit0; MetalCut ×1.5+1
                 keys on it) [S78]
   1:DB9B   8    Per-combatant LEVEL array (MegaMagic/WindBeast/Vacuum
                 damage read it) [S78]
   1:DB85   1    Joinability: $07=non-joinable, other=recruitable via RNG
                 [S130: a PER-ENEMY table $DB85+c, c = 0-2 (SaveBtlS_47e0;
                 read by bank $54 JoinDecision with $DD61&3) — $DB86/$DB87
                 are enemies 2/3's bytes]
   1:DD62   1    Battle-running latch (S68): nonzero -> bank $50 entry 1 runs
                 bank $02 entry 0 per-frame; ==0 -> the $D9EC phase machine
                 dispatches. Cleared by BattleInit.
   1:DBAB   2    Enemy 1 HP
   1:DBAD   2    Enemy 2 HP
   1:DBAF   2    Enemy 3 HP
   1:DBBB   2    Enemy 1 Max HP
   1:DBBD   2    Enemy 2 Max HP
   1:DBBF   2    Enemy 3 Max HP
   1:DD28  56    Packed battle resistances: 7 bytes/combatant (8 slots),
                 2-bit MSB-first, type t at packed position t+1 (byte
                 (t+1)//4, pair 3-((t+1)%4)); levels 0-3 from species info
                 +$0F..+$29; read via BattleFunc_67bb..67d9 [S78].
                 Index 26: position 0 in the original game (always 0);
                 patched builds = EARTH at position 27, position 0 = 0
                 (bank $51 SaveBtlS_4404, S159; BATTLE_SKILL_SYSTEM §15.3)
   1:DD23   3    Battle exp total, 24-bit (SOLVED S56; was "? related to
                 random battles or exp"): party share = total / eligible
                 party count; farm share = total/16 each (exp walker
                 $50:$61E2; see MONSTER_DATA)
   1:DD61   1    Join candidate species ($FF = none)

; ===================================================================
; Battle skill-cast vars (Session S45 — see BATTLE_SKILL_SYSTEM.md).
; CONFIDENCE VARIES — items marked (INFERRED) were deduced from behaviour
; or literal base addresses, NOT from fully decoding the index math.
; The hard lesson: a literal-reference "free RAM" scan is BLIND to arrays
; accessed via base+offset. $DD80-$DE4F and $DBA3-$DC33 below are such
; arrays — DO NOT use any byte in them as scratch.
; ===================================================================
   1:DB56   2    Computed damage number (handler writes here; consumer applies)
   1:DB86   1    *** OUR custom-skill stash (real id, single). Was an unused ds
                 gap between $DB85 and wBattleAttackerIdx $DB88. VERIFIED free
                 by in-game test. Only writer = AliasCommit (patches/bank_050).
                 *** CORRECTED S130: NOT free — it is wJoinability+1 (enemy 2's
                 joinability, = 3 from battle init in 2-3 enemy battles), so the
                 FarSkillFork alias path ($DB8A==0 -> [$DB86]) runs the handler
                 of skill [$DB86] for every Blaze cast there (patch defect, not
                 fixed; BATTLE_SKILL_SYSTEM §3, KEY_LESSONS S130). The S45 test
                 was a 1-enemy battle.
   1:DB61  16    Turn-order KEY array (8 x u16, AGL-derived; S79) — filled
                 by TurnOrderBuild $58:$54D1, destructively sorted at $55C2
                 (the sort's first pass touches $DB71/$DB72 out of range).
                 Re-used as scratch by other battle code outside phase 5.
   1:DB4C   9    (during phase 5 only) turn-order ID array parallel to
                 $DB61; compacted into $DB79. Outside phase 5 this is the
                 record-lookup index / text-param area (see below).
   1:DB50   3    (AI state-0/1 window) tactic category-score adjusts
                 (cat1/cat2/cat3), consumed by AICategoryScoreCalc_71b9 for
                 PLAYER/link slots only. Zeroed in the preamble; $6F8C
                 writes $db50+tactic := 20 (45 under plan $81). HEAVILY
                 OVERLOADED elsewhere: bank $50 text-param ($c180 buffers),
                 bank $58 24-bit accumulator scratch. §15.10.7a. [S84]
   1:DB53   1    Act/loaf threshold from the 4x27 tactics table $57:$7997
                 (values 5..25); consumption point unpinned. [S84]
   1:DB61  10    (AI state-5 lightweight picker overload of the turn-order
                 KEY array above) per-option RNG weights (RNG&7)+1;
                 $db69/$db6a = implicit cat1-attack / other extra
                 candidates. [S84]
   1:DB77   1    Pending-action ACTOR (bank $53 entry 0 -> $52 announce
                 flow; $FF = consumed). [S79]
   1:DB78   1    Pending-action CODE: skill id, or >= ~$BA = META action
                 (items/flee/shift; $E9 = flee-class). [S79]
   1:DB79   9    ROUND ORDER list (combatant indices, $FF-filled), built
                 by the $58 sort each round; terminator/link sentinel $10.
                 [S79, measured]
   1:DB82   1    Round-order CURSOR into $DB79 (actors processed count;
                 ==9 -> round done -> phase advance). [S79]
   1:DD13   9    Per-combatant round-readiness: 2 = command queued (may
                 act), 1 = alive/no-action, $FF = invalid slot. Rebuilt by
                 phase 9; promoted to 2 by the command committers. [S79]
   1:DD1B   8    Per-combatant life validity: 0 = alive/targetable, 1 =
                 processed-dead (engine-handled KO; a silent HP=0 poke
                 does NOT set it), $FF = invalid slot. Read by ROM0 helper
                 $2FA5 (alive→NC/NZ, dead→C/NZ, invalid→C/Z); keys the AI
                 rule-chain target scans and $67B1 revive gate. Init $FF
                 (bank $51 $4257), populated at battle setup. [S81]
   1:DB8B   8    Per-combatant trait byte = species info+5 | swap(info+4):
                 bit0 metal body (species 16/17/18 only), bit4 flying.
                 Built by bank $51 init loop $4358 via MonsterInfoLoad.
                 Read by MetalCut AI rule ($57:$6873) and bank $53 flying
                 checks. [S74 flying bit / S81 full byte]
   1:DB00  64    Battle STATUS blocks, 8 B/combatant (0-2 party, 4-6
                 enemy). Byte map MEASURED S79 (BATTLE_SKILL_SYSTEM §15.8):
                 +2 = poison(0)/heavyDoT(1)/sleepctr(3:2)/confusion(4)/
                 curse(5)/paralyze(6)/asleep(7); +3 = StopSpell(0)/
                 Surround(1)/transformed(4,5)/DanceShut(6)/MouthShut(7);
                 +5 = one-shot compulsions(0-5) + guard(6)/amplify(7)
                 ladder rows; +7 = bits7:6 IRON counter (Ironize $2A/$DC,
                 3 rounds, phase-9 tick; forced $11 + full incoming
                 immunity) / bits3:2 SideStep dodge / bits1:0 surround
                 ctr / bits5:4 attacker-evade leg $53:$4BD3 (setter
                 open) [S89]; [S130 corrections, BATTLE_SKILL_SYSTEM §15.11:
                 +7 bits1:0 = the SandStorm/Radiant attacker-side 37.5 % miss
                 MARK (|= 3, never decremented); +7 bit5 = LifeSong's charge
                 (phase 9 moves it to bit4; the command loop skips an actor
                 with +7 bit4); +3 bit5 = Transform, bit4 = dragon form (the
                 "4,5" above is that pair); ANY forced action clears all +5
                 bits 0-5; +4 = bit0 TakeMagic, bit1 Bounce, bit2 Barrier,
                 bit5 MagicBack, bit6 TailWind, bit7 crit pending; +6 = $03
                 ChargeUP, $0C HighJump airborne, $30 SuckAir, bit7 Focus ->
                 bit6 follow-up; a KO zeroes +2..+9]; +0/+1 = the GUARD/DEFENSIVE pair read ONE
                 SLOT SHIFTED (slot t's record at $DB08/09+8t = slot
                 t+1's +0/+1): +8 bit4 protected + $DB09 hi-nibble
                 protector (Cover $88/Guardian $89, one round, act-time
                 redirect); +8 also Imitate $7F($08)/Dodge $8C($20)/
                 SuckAll $8F($02)/Defence $1D($80); +9 LOW nibble =
                 defense level $8D/$8E/$90 -> 1/2/4 [S89 measured].
                 [S130: +8 bit7 = stat LOWERED marker, bit6 = RAISED marker
                 (F7; "Defence $1D($80)" above is that marker), bit2 =
                 Beserker's own mark (consumer $53:$5A44), bit0 = CALLEVIL /
                 CallHelp flag; +9 bit2 = BladeD (the counter gate); slot 7's
                 shifted pair is $DB40/$DB41; all ONE round (phase 9).]
   1:DB88   1    wBattleAttackerIdx — attacker combatant index (re-derived;
                 NOTE: repurposed during target processing, unreliable at
                 effect-dispatch time)
   1:DB89   1    wBattleTargetIdx — target combatant index
   1:DB8A   1    Working skill id (re-derived from $DCEC each cast; ~35 writers)
   1:DB4C   1    Record-lookup index (re-derived FROM $DB8A during the cast)
   1:DB4F   1    "Selected skill" (targeting helper)
   1:DBA3  96    Battle stat tables, 16 bytes each (2 B/combatant), indexed by
                 combatant 0-2 party / 4-6 enemy: HP $DBA3, MaxHP $DBB3,
                 MP $DBC3, MaxMP $DBD3, ATK $DBE3, DEF $DBF3, AGL $DC03,
                 INT $DC13, LVL $DC23. (S52: NO conflict with "$DBAB Enemy 1
                 HP" — $DBA3 + 2*4 = $DBAB, enemy 1 = combatant 4. HW-confirmed:
                 the $DBAB watchpoint fired on enemy damage; writer $51:$4a61,
                 damage-apply $51:$47e0.)
   1:DA34   1    Battle-animation frame DIVIDER for bank $5f entry 5 (tick runs
                 its phase every 5th frame). [S52, HW + static]
   1:DA81   1    Layer-2 presentation command (sound+flash channel; §11.4).
   1:DA82   1    Animation done-flag (1 = phase machine finished). [S52]
   1:DA83   1    Animation PHASE for $5f entry 5 (rst $00 dispatch, ptr table
                 $5f:$4b28; one phase = the per-enemy hit-blink). [S52, HW]
   1:DA84   1    Phase STEP counter / blink toggle (sub-dispatch $5f:$4b99:
                 0=blank frame $4ba5, 1=enemy frame $4bcb). [S52, HW]
   1:DA85   1    Phase frame counter (blink uses 6). [S52, HW]
   1:C500 $240   Battle enemy TILE buffer — the enemy is BG-DRAWN from here to
                 the $98xx map by LoadBtl_7627 ($50:$7627; slots at BG cols
                 $25/$2b/$31); $E0 = blank. NOT OBJ (§11.7). [S52]
   1:DD60   1    Player-hit reaction ACTIVE flag (screen shake; ticked by banks
                 $5c/$5d/$5e entry 0 with $DD62/$DD65/$DD66/$DD68 + hFFC3).
                 [S52, partial]
   1:DCEC  ~16   Action queue: 2 bytes/combatant {skill id, target}, indexed by
                 combatant*2. The single source the cast re-derives $DB8A from.
                 S80: the AI commit writes the SKILL byte only; target stays
                 $FF at commit (resolved later, site untraced).
   1:DC44   8    AI category-1 (damage) base weight per combatant slot, filled
                 at battle init from enemy_stats ai_weights byte +17. [S80]
   1:DC4C   8    AI category-2 (status) base weight ← ai_weights +19. [S80]
   1:DC54   8    AI category-3 (heal) base weight ← ai_weights +18. [S80]
   1:DC5C   8    AI 4th weight ← ai_weights +20 (w[3]); consumed by the
                 state-0 act/flee preamble as $db4d = w3/10 (AIPreambleW3_7905),
                 not by the category machine. [S80]
   1:DC64  128   AI OPTION LISTS, 16 B/slot: up to 4 pairs {tag, skill}; tag =
                 record effect_category hi-nibble; skill bytes (odd offsets)
                 $FF-terminated, even offsets $00 after the last pair. The
                 player-hero slot's list holds meta-actions (e.g. $E9) tagged
                 1. BATTLE_SKILL_SYSTEM §15.10.1. [S80]
   1:DCE4   8    AI per-skill scores: record_ai_weight + rand%16, then the
                 tag filter zeroes non-chosen categories and the evaluator
                 adds rule bumps. Argmax → commit. §15.10.4-6. [S80]
   1:DCFC   3    AI category score CELLS (cat1/2/3; cat1 can carry the +$1E
                 not-rank1 bonus). [S80]
   1:DCFF   3    AI ranked category ids (rank1/2/3), seeded 1,2,3, quirky
                 partial sort AICategoryRank_7322. §15.10.3. [S80]
   1:DD02   1    AI rank cursor: 3 = rank1; $76A9 retry increments WITHOUT
                 BOUND — the S79 stall root cause. [S80]
   1:DD03   8    Per-combatant TACTIC + flags: low bits = tactic (0 Charge /
                 1 Mixed / 2 Cautious / 3 Command), from the record byte's
                 high nibble at battle init (bank $51 ~$47E0; low nibble ->
                 $DB93). bit6 set when the state-0 preamble commits to
                 running the machine. ==3 diverts plan $81 "Command" to the
                 direct path. Link exchanges quads DD03[0-3]/DD07[0-3] via
                 $C1DA/$C1EA. §15.10.7a. [S80/S84] Enemy slots hold $FF;
                 SetupSub_4692's act-time re-resolve test is a FULL-byte
                 `cp $03` (so enemies always pass it) [S85].
   1:DD0B   8    Per-combatant AI mode: 0 lightweight direct picker ($76DF),
                 1 full weighted machine, 2 finisher-augmented (MaxHP/6 scan).
                 Assigned at battle init from INT: party 16-bit <$14/<$B3
                 ladder (SaveBtlS_47a5), enemy INT LOW BYTE <$15/<$B5
                 (~$51:$48B6; boundary-measured S84). §15.10.10. [S80/S84]
   1:DD26   2    AI evaluator suitability accumulator (16-bit, +$0A rule
                 bumps; high byte $FF = veto). Also carries the bank $58
                 entry 11 plain-attack score in the cat-1 epilogue. [S80]
   1:DD6A   1    AI chosen category id for the current attempt
                 (= [$DCFC + $DD02]). [S80]
   1:DD6B   1    AI candidate skill record flags7 (fetched via bank $54
                 entry 0 during the filter). [S80]
   1:DD72   1    AI: stashed plan byte (state-0) / stashed base weight inside
                 AICategoryScoreStore_72ce (transient, dual-use). [S80]
   1:DD6F   1    (INFERRED) Damage descriptor bitfield (bit5 = apply $DB56/57)
   1:DD70   2    (INFERRED) Animation pointer (Blaze = $B882)
   1:DD80  172   AUDIO ENGINE channel state + scalars (S55 correction — the
                 old "(INFERRED) battle struct array, ~8 slots to $DE4F" label
                 was WRONG): ClearAudioChannels (bank $00, ~$3343 region)
                 inits 6 channels x 26 B ($1A stride) from $DD80 = $DD80-$DE1B;
                 engine scalars continue to $DE2B ($DE1C-$DE2B: state, frame,
                 $DE22/$DE23/$DE29 counters). Still *** OFF-LIMITS as scratch
                 (S45's corruption when writing $DDF0/$DDFE stands — those are
                 audio channel bytes). Per channel (SOUND_SYSTEM §4): +0/+$19
                 position, +2/+3 stream, +4 = the channel's DATA BANK (mapped by
                 the frame driver before every tick; S147: bank $74 SongStart
                 writes a project song's own bank here — $74/$75/$80+). $DE24 =
                 the sound-id cursor AudioProcess reads and increments (S147:
                 SongStart sets it to each channel's dummy id).
   1:DE74  106   CUSTOM SCRATCH BLOCK (S55 relocation; counters MIGRATED OUT
                 S65): $DE74 wCustomY7Cmp, $DE75 wExitPushScan (push-only
                 exits: $01 while bank $0B Entry 9's list is copied, built,
                 NOT yet user-tested), $DE76-$DE7A static pad (step counters now at $CD80
                 region, see the $CC80 window row), wRoomRecScratch $DE7B,
                 wRoomEncFlag $DE83, Tame vars $DE84-$DE87, wCustomRoomFlag
                 $DE88, CF3 mailbox $DE89-$DE8A, E3 banked-copy mailbox
                 $DE8B-$DE91 (S69: wSRAMXferBank db, wSRAMXferSrc/Dst/Len dw
                 — params for CF3SRAMBankedCopy, bank $73 entry 9, the ONLY
                 path to SRAM banks 1-3 under the RAMB pin; see ARCHITECTURE
                 "SRAM banking as built S69"), wSnapBounce $DE92-$DEB1 (S69v2: 32-B
                 bounce for CF3SnapXfer — roster snapshot staging, banks
                 can't see each other); $DEB2-$DEBB anchor/quake/mourn (S73-S75);
                 $DEBC-$DEBD wGateDiveGate/wGateDiveMask (S100: gate dive state
                 for once-per-dive custom gate rooms — transient here, saved via
                 SRAM $BFCA/$BFCB by bank $73 entries 5/6); $DEBE-$DEC8 the S155
                 custom skills (wCustomJump … wQuakeHitLate, rows below); $DECB wBlunted (S155 r5); $DECC-$DED1
                 wSteal (S156 Plunder); $DED2-$DEDD reserved.
                 Vetted: no real claimant above the audio ceiling $DE2B
                 (full-corpus scan; $DE30-$DEFF literals are all data-as-code
                 junk); SVBK windows touch $DB00+ only; NOT in save range.
                 INIT (S55v2): vanilla ClearAllWRAM stops at $DDFF — the
                 patched build extends it to $DEDF so this block is boot-
                 zeroed (STILL REQUIRED post-S65: the scratch vars remain);
                 wCustomRoomFlag is derived from wMapID per movement
                 frame (never restored from saves). See KEY_LESSONS S55.

   0:FFA3        HRAM shadow of the MBC5 RAM-bank register ($4100 writes are
                 paired with it: bank_040 multi-bank SRAM wipe, bank_020 ×4,
                 boot init). Dead-store convention on the 8 KB cart; LIVE
                 under a 32 KB expansion — see ARCHITECTURE "SRAM banking"
                 (S65 audit) before touching.

 ; GBC WRAM BANKING (S55): $D000-$DFFF is switchable via SVBK ($FF70), banks
 ; 1-7 (32 KB total WRAM). The ENTIRE ROM contains only five SVBK writes:
 ; boot init (bank 1; SVBK=0 maps bank 1) and four battle windows in banks
 ; $51/$52 that briefly select bank 2 to park per-combatant bytes at $DB00+
 ; and switch straight back. Banks 3-7 = 16 KB VIRGIN RAM — unusable for
 ; anything vanilla code reads (vanilla runs SVBK=1; per-frame audio ticks
 ; $DD80+ in bank 1, so foreign-bank access needs di/ei wrapping), but
 ; available to future editor-era systems whose accessors we emit ourselves.

==HRAM==
 Address Size    Description
 ------- ----    -----------
   FFD5     1    Current Column; or Next step / next room id
   FFD6     1    Current Row
   FFDB     1    High nibble: Current Column
                 Low nibble: ?
   FFDD     1    High nibble: Current Row
                 Low nibble: ?
   FFAA     1    Tile id under the player (from $C300 buffer; $00:$1E96).
                 Behavior class = $AA>>2: $0E (ids $38-$3B)=damage tile,
                 $0F ($3C-$3F)=staircase. See GATE_GENERATION.md §5.1.
   FFC7     1    Sprite-draw type index. Written before EVERY object draw
                 (dozens of writers); a party follower = species+$10
                 (GetActiveMonsterStatus -> $CA91-3). bank $04
                 NPCInteractDispatch routes $10-$8F -> bank $10, >= $90 ->
                 bank $11 and rewrites it to the table index (-$10 / -$90 =
                 species-$80); species >= 240 wrap below $10 (never a
                 follower). Bank $11 indexes FollowerLayoutL1Table11 ($407F,
                 87 dw) and FollowerAttrTable11 ($412D, 87 db) with it.
                 S105: the patched NewAttrHandler rewrote it to the layout
                 DONOR's index for a new species (ids 221-239; S105 G3,
                 was 224 only). S107 2b: no longer rewritten — the patched
                 FollowerLayoutBase11 picks the level-1 table instead
                 (NewFollowerL1Table - 2*$5D for $C7 >= $5D), so the new
                 species' own row is read. [S105/S107]
   FF8E     1    Player facing (0 down, 1 left, 2 up, 3 right); script ops
                 $0C / $47-$4A write it for actor 0 ($FF8D / $FF8F derived) [S118]
   FF90     1    Player sprite flags: bit 6 = hidden (script $0D 0,$FF90,$40)
                 [S118]
   FF92     4    Player X ($FF92/$FF93) and Y ($FF95/$FF96) in room pixels;
                 $FF97/$FF98 the screen-relative copy. NEVER poke these from a
                 tool to "move" the player — a stray write wedged the game
                 (KEY_LESSONS S118); warp or walk instead [S118]
   FFC8     1    Sprite frame/facing index (level-2 layout table). [S24]
   FFCA     1    Base OAM attribute for the draw (per-species attr OR-ed in;
                 bit5 set by the engine for LEFT facing). [S24/S34]

{{Internal Data|game=Dragon Warrior Monsters}}

; ---- S73 additions (Anchor + field-menu findings) ---------------------------
;   C8DA    1    Field main-menu 2x2 grid cursor: 0 INFO / 1 ITEM / 2 SKIL /
;                3 OPTN; bit7 = selection latched. [S73]
;   C90D    1    Field menu SHELL state (dispatcher $07:$4009): 0 closed /
;                1 (re)draw-main transition / 2 main menu / 3 sub-page /
;                4 FULL teardown-to-field (label7_6b04). Code-close = write 4;
;                writing 1 only returns to the main menu. [S73]
;   DA5E    1    Field menu: SELECTED skill id (SKIL flow) or item id (ITEM
;                flow); bank $14 entry 4 sets $FF = "fizzle". [S73]
;                S151: the item in use for every item routine (bank $03 entries
;                2-8: $FF = refused / used up); $DA5F = its bag slot; $DA60 =
;                the target's party slot; $DA62-$DA6D = its 12-byte record
;                (+9 power = $DA6B, +3 used-up % = $DA65). DATA_STRUCTURES
;                "Items (S151)".
;   D665  128    S151: bank $09's item COUNT scratch ($D665 + id) for the SELL /
;                Vault lists — 48 B in the game, 128 B patched (ids 0-127); it is
;                staging slot 20's first bytes, free while a list is built.
;   D9D7    1    wAnchorGate  — persistent (save image): anchored gate 0-31
;   D9D8    1    wAnchorFloor — persistent: anchored floor, 1-BASED
;                (wCurrentFloor is 0-based); 0 = no anchor. Flags $01E0-$01EF
;                retired in exchange (EVENT_FLAGS). [S73]
;   DEB2    1    wAnchorArm — transient protocol: 1 store / 2 install+charge /
;                3 force-standard (GateDecisionFork consumes). [S73]
;   DEB3    1    wAnchorCaster — caster party slot 0-2, captured at cast. [S73]
;   DEBC    1    wGateDiveGate — wGateID+1 of the dive in progress, 0 = none;
;                reset by bank $71 entry 4 on floor 0 / another gate. [S100]
;   DEBD    1    wGateDiveMask — once-per-dive rule bits served this dive
;                (GATE_GENERATION §7.6). Both ride the save via SRAM $BFCA/B. [S100]
;   DEBE    2    wCustomJump — the bank-$52 address the dispatcher jumps to for an
;                S155 battle skill (FarSkillFork returns HL = this cell). [S155]
;   DEC0    1    wCustomLine — the S155 extra battle line pending (bank $4C
;                CustomLinePtrs, 1-based; 0 = none). [S155]
;   DEC1    1    wCustomLineSkill — the id that set wCustomLine (guard). [S155]
;   DEC2    1    wRepelArmed — 1 = Repel set $C93E bit 1 outside a gate floor;
;                bank $72 RepelCommit72 (from bank $73's commit) clears both on
;                arrival in another place. [S155]
;   DEC3    2    wRepelPlace — (wMapRegion, wMapID) Repel was cast in. [S155]
;   DEC5    4    wCustomTmp — MulPct72 scratch. All transient (not saved). [S155]
;   DEC9    1    wLineShown — 1 = this action's S155 bonus line was decided in its
;                announce slot (bank $72 LineSlot72). [S155 r2]
;   DECA    1    wQuakeHitLate — 1 = the Quake crossover's ally hit has its damage
;                sound + hit reaction held for the banner (bank $53). [S155 r2]
;   DECB    1    wBlunted — bit s = battle slot s is blunted (Blunt does not stack):
;                zeroed by bank $50 BattleInit, set by bank $72 SkillRust, cleared
;                per slot by bank $53 RestoreATK53 (DeMagic / Surge). [S155 r5]
;   DECC    6    wSteal — bank $72 SkillPlunder / ScoreSteal72: +0 the caster, +1 the
;                target (the slot tested), +2 1 = only the buffs the caster lacks, +3 the
;                pick (counts down), +4 the StealTable row, +5 the name's skill id.
;                Transient. BATTLE_SKILL_SYSTEM §13.11. [S156]
;   DED2-DED4    wOneOnlyItem / wOneOnlyRes / wOneOnlySay (one-only items). [S157]
;   DED5    1    wAIViewId — the AI's view of a NEW skill: its own id while the bank $57
;                rule chain walks its option (0 = off); bank $72 AIViewArm72 / AIViewOff72,
;                read by bank $54 Fork54_RecordIndex. Transient. BATTLE_SKILL_SYSTEM §13.13. [S161]
;   DED6    1    wAIViewBase — its base's id (what $DB8A holds while the view is on). [S161]
;   DED7    1    wScreenPalLate — a screen's own colours on a scroll: the palette rows 0-3
;                (bits 0-3) pushed to the hardware only when the scroll ENDS (the screen
;                leaving draws with them, the screen arriving does not); bank $73
;                ScrollScreenBuild / ScrollScreenDone. Transient. ROOM_DATA_FORMAT "A screen's
;                own colours and the scroll". [S176] (The old rows are kept in wSnapBounce
;                $DE92-$DEB1 during ScrollScreenBuild.)

## [S87] Obedience / WLD / party personality

| Addr | Role |
|------|------|
| $DB42+slot | Per-combatant battle flags. **bit6 = ×1.5 DAMAGE BOOST on this slot's outgoing hits** [S89, measured 8/8]: consumer `$53:$59CD` recomputes the already-stored damage as `dmg + (dmg>>1)` (half truncated; 16-bit `srl h / rr l / add hl,bc`), AFTER CalcSkillDefense and AFTER DamageSlot2AdjustFloor_61ec, so it stacks on the slot-2 ×0.8 and the zero floor. Gated ONLY on the attacker's bit — no skill/element condition. Lifecycle: set in the command/order phase ($D9EC==5), cleared in phase 9 = a ONE-ROUND actor mark. Model: `battle.db42_boost()`. **Setter not yet located** — not a plain `set 6,[hl]` / `or $40` / `ld [hl],$40` on a $DB42 pointer in banks $50-$5F. **CLOSED S130 (F4)**: the setter is the bank $58 command-phase "tension" roll — `TensionRollA_5a40` / `TensionRollB_5ba1` → `SetBtlFX_5b17` (`ld a,[hl] / or d / ld [hl],a`), after each PARTY actor's commit in a non-link battle, one GenerateRNG step each, ladders on the actor's AI bases. **All eight bits** (BATTLE_SKILL_SYSTEM §15.11.F4): bit0 sure CRIT (msg $67), bit1 defence class (msg $68; a second halving in the defence-level stage), bit2 status/drain SURE HIT (`SureHitCheck_6adc`), bit3 BladeD counter forced (RNG1 &= $FE), bit4 NO MP SPEND, bit5 shield grab / the dodge machine (no consumer exercised), bit6 ×1.5 (above), bit7 target "easily dodges" (`$53:$563C`, before the MISS machine). Phase 9 clears `$DB42..$DB49`. This was the cause of BOTH long-standing "low-stat calcdef" anomalies (s89_fresh + S88 rider). Confusion also zeroes `$DB42+slot` (bank $53 ~$969). |
| $DC23+2i (wBattleLVL) | MISNOMER: per-combatant **WLD** word (record slot+$60), NOT level; enemies forced $00FF at init; the obedience gate input (bank $57 $7a03/$7a5d). Display level = $db9b. |
| $DB4C | obedience seed: tactic-category base /10 (CmpBtlAI_78d4; tactic 3 → 0) — state-0 scope; reused elsewhere |
| $DB4D | obedience: w3 ($DC5C weight) /10 (AIPreambleW3_7905) |
| $DB4E | obedience: WLD/4 (LoadBtlAI_7a03) |
| $DB4F | obedience: banded RNG (LoadBtlAI_7a16; band 5..15 by WLD; RNG1&$3F mod b, nonzero multiples → b) |
| $DB53 | ObedienceThreshTable_7997 value (AIPreambleLadder_791a) — direct addend in the 7a5d inequality |
| $CB25/26/27/28 (slot+$64..$67) | party record AI-weight/personality bytes cat1/cat3/w3/cat2 → battle $DC44/$DC54/$DC5C/$DC4C (party fill jr_051_45f8; swap re-sync $53:$6236) |
| $CB21 (slot+$60) | record WLD; INFO-screen stat; init 5×level−10×$CAB4; breeding zeroes; Add/SubMonsterWLD item adjusters |

## [S130] Battle skill families — RAM facts (BATTLE_SKILL_SYSTEM §15.11)

| Addr | Role |
|------|------|
| $DB00 / $DB01 (side bytes, party / enemy) | bit2 = TatsuCall-family summon used (survives phase 9; cleared when the helper is KO'd, flees, or a dispel's s7 masks the side byte `&= $10`); bit3 = SPELL SEAL (DeMagic/ThickFog/FILTHZONE s7: ThickFog/FILTHZONE set it on both sides, a later dispel clears it; survives phase 9; a flags7-bit6 spell from a sealed side is vetoed with $1F and still PAYS its MP); bit5 = StormWind (only the message picker `WindMsgCheck_7d7c` reads it; survives phase 9); bit6 = SuckAll active (phase 9 clears bits 4/6) [F6, F9, F10] |
| $DB18-$DB1F / $DB38-$DB3F (blocks of slots 3 / 7) | a live summoned HELPER (TatsuCall $84 … BazooCall $87): status `$DB02+8s..+9` zeroed at the summon, `$DD1B := 0`, `$DD13` stays $FF until the next command phase; `$DC3C[s]` = id + $54 (species 216-219); its base / Transform source = enemy_stats row `$0100 | $DC3C` (472-475). Every single-target picker and the side-wipe test scan only 3 slots; the group loop and the quake sweep include the helper. A dismissed / KO'd helper: `$DD1B := $FF` (not revivable) [F9, F10] |
| $DB40 / $DB41 | slot 7's shifted +8 / +9 pair (`$DB08+8·7`), cleared by phase 9 like the others [F6, F7] |
| $DB4A / $DB4B (per side) | SuckAll: `\|= (user slot & 3) << 2` — the absorbing user; phase 9 `&= 3`; bits 1:0 are read by `LoadBtlC_5ea0` (TailWind reflect) but no writer was found [F6] |
| $DB56 / $DB5A | damage word / TwinSlash recoil (max(dmg>>2, 1)) [F23] |
| $DB89 | at every act-state-0 fetch `$DB89 := $DCED + 2a` (the remembered queue target) [F8] |
| $DCED + 2a (queue target byte) | the multi-hit continuations step it (RainSlash `+= 1` to a live slot; the `$714C` walk; re-picks write it); `$32/$96/$95/$AD` keep it even when dead [F5, F8] |
| $DD69 | multi-hit PASS counter (`+= 1` per fetch; > 1 skips act states 1-6); the `$714C` walk counts visited + skipped slots and jumps sides at 4, ends at 8; CallHelp/YellHelp: `$FF` = failed summon, `$0F` (+1 non-link enemy caster, +1 more YellHelp) on success, then counting helper passes up to $13 / $17; an iron target at pass 1 sets `$10` (msg $C2, the summon fails); Chance resolves its outcome's target with `$DD69 = 0` [F1, F8, F9] |
| $DD6C | reflect / re-cast code at act state 7: 0 normal, 1 TailWind reflection, 2 SuckAll absorb, 4 MagicBack/Bounce reflection, 8 Imitate re-cast, $40 SuckAll breath-back [F6] |
| $DD6E | redirect code: 0 none, 2 Dodge machine, 4 Cover/Guardian — non-zero blocks the BladeD counter and Imitate [F6] |
| $DD72 / $DD73 | (also) the bank $57 entries 4-8 base-stat result `GetBase*` [F7] — overloaded with the AI plan byte (§15.10) |
| $DD74 | the TARGET slot `StatCapMul_6af5` keys the ×4 / ×2 stat cap on [F7] |
| $DD13 (values) | 3 = the slot's turn this round is LOST (sleep snap-out, NumbOff / DeChaos cure, Surge on a sleeper, DeMagic on an iron / transformed target); a revived slot keeps $FF until the next command phase [F1, F5, F7, F10] |
| $D9F2 | TakeMagic's MP gain for the current target, cleared only in phase 9 (a later MISS route on the same target can re-run `TakeMagicApply_5ffa` — open) [F6] |
| $C1C8 | Sacrifice's per-target guard redirect: the original target is restored from here after a protector took the hit [F23] |
| $C1CA[a & 3] / $C1CD[t] | Transform bookkeeping: a non-link enemy caster stores its Transform target in `$C1CA`; a DeMagic revert sets `$C1CA[t&3] := $FF` and `$C1CD[t] &= $80` [F9, F10] |
| $DB8B (battle start) | bits 0/4 = monsters_full `is_metal` / `can_fly` (512/512); summoned helpers get 0 [F23, F9] |
