# ROADMAP — Verified DONE / NEEDS DOING

Two sections. Section 1 lists what is DONE, each row with the **evidence**
(how it was verified — most re-verified 2026-06-13, in-game items at ROM
v23). If you can't point at evidence, it doesn't go in Section 1.
Section 2 is what NEEDS doing, phased, each item with an acceptance test.
A session picks ONE item. Status legend: [ ] open · [~] partial · [!] blocked.

---

## 1. VERIFIED DONE

### Infrastructure
| Item | Evidence |
|------|----------|
| Byte-perfect clean build | `make` → MD5 `1ca6579…` == original ROM (re-verified after restoring bank_00b from the drift) |
| Patch system (clean repo + patches/ overlay) | `verify_integrity.py` check 2: patched build assembles, bank $60 populated |
| Integrity guardrail + doc-MD5 police | `tools/verify_integrity.py`, 4 checks, PASSING |
| RGBDS 0.6.1 build chain documented | README quick start, exercised this session from scratch |

### Reverse engineering (formats fully decoded, ROM-verified)
| Item | Evidence |
|------|----------|
| FIELD-cast skill pipeline (menu shell $c90d 0-4, usability whitelist, $da5e, bank $14 entries 4/5, menu-armed script protocol ctr=$FFFF) — S73 | BATTLE_SKILL_SYSTEM §14; skill $E4 Anchor round trip verified in PyBoy + USER-CONFIRMED in SameBoy |
| Monster info table $03:$4461, 221×43 B | family bytes 0–9 across all entries (DOC_AUDIT B) |
| Enemy stats $14:$4C1D, 487×25 B | 487/487 $FF delimiters at +$18 |
| Boss table $14:$4897 (32×4 B) + redirect $4893 | ROM bytes + bank_014 header (DOC_AUDIT A.5) |
| Breeding tables $16:$4B30 (825×5) + $4974 | terminator at base+4125; extracted JSON |
| Room system: ptr table $0B:$4B43, 107 rooms; step/interact/exit formats | 106 valid ptrs + $FFFF hole; interact/exit semantics SameBoy-confirmed (ROOM_DATA_FORMAT) |
| NPC RAM: $D7D2, 32 B/slot | parser `add $20` at $0B:~$4820 (DOC_AUDIT A.3) |
| Script engine: 100 opcodes; 518 `*_ScriptNN:` labels in $0C–$0F (census 129+168+130+91) = 551 unique script bodies = 732 (map_type, script_id) pointer-table entries in all_scripts.json (map types share banks/scripts — all three counts correct on different bases, verified S51) | compile/decompile roundtrip; branch-following work-queue (810/866 WriteRAM = 93.5%) |
| Text system: charmap, DTE, control codes, 2,067 IDs, routing cascade | text_id_map.json count; control codes proven in-game (v23) |
| Event flags: fns $26A0/$26A6/$26AE; 328 referenced, 298 with sets (branch-following) | EVENT_FLAGS.md statistics; analyze_event_flags.py |
| Encounter pool format: 32 gates → pools 0–127 | encounters.json structure audit |
| Gate floor GENERATION: procedural maze grid `$C940`, per-gate `GateFloorDataTable` `$16:$70A6`, `SelectFloorType`/`FloorTypeSelectionTable`1/2/3, special-room `rst $00` dispatch `$16:$5C1C`, damage tiles (class `$0E`/`FloorDamageTable` `$01:$5E7D`) | S37: pipeline traced end-to-end + damage tiles SameBoy-watchpoint-confirmed; **GATE_GENERATION.md** |
| Vanilla-empty banks: 23 = 368 KB | full-ROM scan; CURRENT allocation lives in PROJECT_STATE "Bank allocation" (8 banks now patch-owned) |
| ~~Custom WRAM $D378–$D477 unclaimed by original code~~ **REFUTED S54**: that range sits INSIDE the party/storage monster array `$CAC1-$D664` (20 slots × $95, `GetMonsterDataPtr` — indexed access, zero literal refs, which is why the grep missed it). Every custom WRAM var ($D378-$D48B) collides — root cause of the S53 egg-give room corruption. See `tools/audit_wram.py` + `extracted/wram_usage.json`; relocation is a Phase 0 item | audit_wram.py --selftest; slot math $CAC1+20×$95=$D665 |

### Custom content primitives (proven in-game, v23)
| Item | Evidence |
|------|----------|
| Custom rooms (mapID ≥ $6B) in bank $60: multi-screen, scroll, exits (vanilla↔custom AND custom↔custom via exit entries) | v23 test rooms $6B/$6C reachable from GreatTree; $6B exits to $6C and back |
| Custom NPCs + scripts (bank $60 entry 4 dispatch) | BeefJerky NPC, room $6B |
| Custom text IDs $0A00+, two-level table, multi-page | v23 dialogue |
| YES/NO branching ($E7 $F0 + opcode $15 / $C83C) | room $6C NPC |
| Item give + inventory-full ($2A wrapped, $2C) | v23 |
| Event flag ops from custom scripts ($00/$01/$03) | v23 |
| All mapID-table intercepts (11 sites, 4 banks) | CROSSBANK_ROOMS table; 19 debug iterations documented in KEY_LESSONS |
| Custom breeding recipes (special table, same-size edit) | v31/Session 12: Anteater×BattleRex→GoldSlime via two provably-dead entries (803 dup, 693 shadowed); focused build diffs original at exactly the intended bytes; confirmed in-game. Tool `patch_breeding_recipe.py`, `patches/bank_016.asm`. |

### Tooling (re-verified this session)
| Item | Evidence |
|------|----------|
| LZSS compressor/decompressor | roundtrip: 512→141 B, decompress == original |
| Script compiler + decompiler (all 100 opcodes) | `compile_script.py --test` passes |
| Dumpers: bosses, encounters, monsters, NPCs, text, exits, rooms | smoke-tested dump_boss_table, decompile_script, analyze_event_flags |
| Room renderer | ALL_ROOMS_FINAL.png exists (not re-run) |

---

## 2. NEEDS DOING

### Phase 0 — Foundation (finish before feature work)
- [x] **SRAM save audit** — SRAM layout fully traced and documented in
      ARCHITECTURE.md + known_RAM_map.md. Custom flags $0158-$0277 in save
      range. Flag byte collisions mapped (D9CB/D9CD/D9CF-D9D6/D9E3/D9E6/D9E9).
      Safe contiguous block: $0158-$017F (40 flags).
      *Verified Session 8*: flag $0158 (byte $D9C6, bit 0) set via NPC script,
      persisted through save+reload in SameBoy. PASS.
- [x] **Fix `dump_all_scripts.py` branch-following** — linear decoder missed
      ~45% of WriteRAM operations. Fixed: work-queue follows 9 branch opcodes
      ($00/$01/$0E/$14/$15/$27/$28/$2C/$37). 810 unique WriteRAM found (was
      482; ROM ground truth 866 = 93.5% coverage). 56 remaining are in
      alternate dispatch paths (entry 1/2 tables). Canonical room names from
      editor/editor.py (96 entries). New `branch_targets` field per script.
      Castle script_id=0 now shows 69 branch targets, WriteRAM for D92B/D92C/
      D92D/D92F/D93C. all_scripts.json regenerated.
- [x] **Fix `dump_map_table.py` swapped interact/exit labels**, regenerate
      map_table.json. *Accept*: JSON field names match ROOM_DATA_FORMAT;
      spot-check 3 rooms against bank_00b labels.
- [x] **Commit CI workflow** (`.github/workflows/verify.yml`, provided).
      *Accept*: green run on GitHub on next push.
- [x] **Reconcile dump_enemy_stats.py with its richer committed JSON**
      (port exp_reward/ai_weights/skills/joinability decode back into the
      tool). *Accept*: regen == committed byte-identical → Tier A.
- [x] **Recover/write generators for frozen-source JSONs** — dump_skills.py,
      dump_text_id_map.py, dump_all_scripts.py written and verified.
      breeding_complete, resistance_*, tile_registry reclassified as
      hand-authored reference (not frozen-source). See TOOLS_AND_DATA.md.
- [~] Move one-off investigation tools to tools/archive/ and delete
      superseded data (monsters.json, event_flags.json, edits.json) per
      TOOLS_AND_DATA.md. *(Postponed — low priority.)*
- [~] Housekeeping deletions/moves per PROJECT_STATE. *(Postponed.)*
- [x] **Custom-WRAM relocation — DONE S55 IN DELIBERATELY REDUCED FORM** (user
      decision: the hand overlay is exploration scaffolding; the editor system
      gets the structural fix — see "Cold Farm" arc below). What moved: step
      counters (compiler region, base $D478→**$DE74**), wRoomRecScratch
      (→$DE7B), wRoomEncFlag, Tame vars, wCustomRoomFlag (→$DE88) — the S53/S54
      CRASH VECTOR (a slot-16 give landed on the counters/scratch) is gone.
      What stayed: the NPC/exit buffers ($D379-$D477, inside monster slots
      14-15) — ACCEPTED legacy hazard: forward corruption is transient
      (buffers self-heal per read), reverse corruption of stored monsters
      #15-16 remains → **(RETIRED S60 — window freed by CF3)** keep the array ≤14 occupied around custom rooms on
      the exploration overlay** (saves there are disposable, user decision).
      S55 vetting findings that forced the reduction (details in
      wram_usage.json + KEY_LESSONS S55): the S54 gap candidates were FALSE —
      $C200-$C2FF is the attr decompression staging buffer (declen 256 in
      every stream), $C300-$C4FF is a 512-B screen staging unit (bank $06 bulk
      copy; both save-copied to SRAM); $DD80-$DE2B is the AUDIO engine (6
      chan × 26 B + scalars — known_RAM_map's "battle structs" was wrong);
      stack tops $DFFF. $DE74-$DEDD was the ONLY vetted block (junk-only refs
      above the $DE2B audio ceiling; SVBK windows are $DB00-only) — 21 B used,
      $DE89-$DEDD reserved. **Retired alternative — cap monster slots 20→18**
      (reclaim $D53B-$D664, 298 B proven, with $00 in-use pads defusing all 44
      read-walkers): fully vetted and viable, but retired because it spends
      surgery on the throwaway overlay; do NOT re-derive it — Cold Farm
      supersedes. Cascade done: project.py STEP_COUNTER_BASE, example project
      (reserved hole 0xDE78), regression md5 re-pinned
      (patched-build reference `cc62b50119368eb24a40564e23d66779`), 18/18 tests, audit_wram selftest
      re-pinned (buffers still flagged; relocated labels clean). Template
      sha256 pins UNCHANGED (label-only refs). *Accepted — USER-CONFIRMED
      2026-07-10 on both S55v2 ROMs:* well entry, egg-give → exit +
      scroll-up, and save-in-room → reload → scroll all work; stored
      monsters #15-16 still corrupt on transitions (expected, ≤14 rule).
      The fixed-table run also cleared S53's master-table test debt.
- [x] **Fold tool selftests into `verify_integrity.py` — DONE S59.** (promoted S51
      from *Open* notes buried in the B3/B7/S1 completed stubs): the byte-identity
      selftests of `build_breeding.py`, `build_library_table.py`, and
      `build_skill_tables.py` only ran when someone remembered to invoke them — the
      verifier didn't, so a table edit could silently diverge from its JSON.
      **As built:** `check_tool_selftests()` + `SELFTEST_TOOLS` list; labels
      renumbered `/4`→`/5`. **ROM-tolerant by design** (the load-bearing decision):
      `data/DWM-original.gbc` is gitignored/user-provided and `.github/workflows/
      verify.yml` runs with no ROM ("MD5 compare needs only the expected hash"), so
      an absent ROM **SKIPs** check 5 instead of failing — otherwise every CI push
      would break. A present-but-non-canonical ROM still FAILs.
      *Accept — MET, all four branches proven S59:* PASS 5/5 on the clean tree;
      FAIL on a deliberately mutated `skill_records.json` `mp_cost` (pinpointed
      `SkillMPCostTable mismatch at offset 0 (got 0x09 want 0x02, skill id ~0)`,
      restored → PASS); SKIP with the ROM absent; FAIL on a 1-byte-corrupted ROM.
      Owning doc: TOOLS_AND_DATA "Guardrail".
- [x] **Retire `extracted/skills.json` — DONE S59.** Superseded by
      `skill_records.json` (S44). **This box's stated scope was WRONG** (DOC_AUDIT
      S59): "only `gen_name_tables_db.py` still reads it" was inverted — that tool
      declared `SKILLS_PATH` and never opened it (dead constant, removed; output
      byte-identical), while THREE unmentioned tools actually read it:
      `gen_skill_table_db.py`, `gen_enemy_stats_db.py`, `gen_monster_db.py`. All
      three ported to `skill_records.json` (`json.load(f)['records']`); they consume
      only `id`→`name`, never `function_addr`, so the port is a one-line change each.
      Output diffs: `gen_enemy_stats_db` + `gen_monster_db` **byte-identical**;
      `gen_skill_table_db` comments-only (34 garbage ids gained `?NNN` in place of
      blanks) with emitted code identical.
      **Root cause found + fixed (the real prize):** `skills.json`'s 34 junk records
      (ids 222–255, not "33") came from reading the 222-entry skill function table
      as 256. The table is `$52:$4011..$41CC` (222 × 2 = 444 B) and is UNTERMINATED —
      it ends where `SkillBlaze` begins at `$52:$41CD` (`CD FF 5B` = `call $5BFF`),
      so the phantom entries were handler CODE read as pointers. `gen_skill_table_db.py`
      still emitted 256/"512 bytes" and a bogus `$4211` xref (real site: `$6CD5`, the
      only `21 11 40` in bank $52, inside `jr_052_6cc7`) — corrected to 222 + `$6CC7`;
      it now emits zero `?` fallbacks, proving `skill_records.json` covers the table's
      id space exactly. `disassembly/` + `patches/bank_052.asm` header `$41BC`→`$41CC`
      (comment-only, build re-verified `1ca6579…`). `dump_skills.py` is now an inert
      documented tombstone (exits non-zero) rather than a live tool that would
      silently recreate the deleted file — the `dump_monsters.py` hazard class.
      *Accept — MET:* repo-wide grep shows zero readers (only tombstone/historical
      mentions); TOOLS_AND_DATA updated. Owning docs: BATTLE_SKILL_SYSTEM (table
      extent), KEY_LESSONS S59, DOC_AUDIT S59.
- [x] **Housekeeping deletions — EXECUTED S51 (user OK'd):** actually deleted:
      `__pycache__/`, 8× `.DS_Store`, `breeding_extra_recipes.json` — all three
      were TRACKED at HEAD, so recoverable from git history if ever needed
      (breeding_extra_recipes was a self-described B3 capacity TEST fixture; its
      facts are in SESSION_HISTORY's archived B3 narrative). THREE queue rows
      were stale: `monsters.json`, `event_flags.json`, `edits.json` were all
      already absent (untracked at HEAD — a fresh clone never contained them;
      verified S51 during the no-loss audit). `build_breeding.py
      --emit-relocation` help marked LEGACY (absence-tolerant). Verifier PASS 4/4.
      NEW defect found: `dump_monsters.py` WRITES the legacy `monsters.json`
      schema and READS `monsters_full.json` — the Tier-A generator attribution for
      `monsters_full.json` is suspect (see PROJECT_STATE Open defects). **CLOSED S120:**
      no tool writes `monsters_full.json` (first import); it == the ROM's
      MonsterInfoTable (TOOLS_AND_DATA S120).
- [x] **S51 — Doc consolidation + audit** (2026-07-02): PROJECT_STATE 1,071→~280 and
      ROADMAP 1,176→~640 lines with ZERO deletion (everything cut moved verbatim to
      the new cold archive `documentation/SESSION_HISTORY.md`); contradictions fixed
      in place (bank counts, script/flag counts, stale paths/headers);
      TOOLS_AND_DATA refreshed to 103 tools / 56 JSONs; `TilesetLookupTable` →
      `SkillMPCostTable` + `LoadFld_56e8` → `GetSkillMPCost` renamed (byte-perfect).
      → PROJECT_STATE "S51" block; SESSION_HISTORY.md.

### Phase 1 — Remaining primitives (1 session each; ordered by editor impact)
- [x] **Script-driven teleport** — exit-based room transitions already
      work in all directions (vanilla↔custom, custom↔custom — proven in
      v23). Opcode **$0F** (MapTransitionFull) **confirmed working** from
      custom scripts — tested vanilla (Castle) and custom ($6B) destinations.
      Note: $0E is BranchByScreen, NOT teleport (bank $04 inline comment
      at $59D2 was wrong, fixed). $0F writes gate_id → $C96D, flag → $C96E,
      spawn XY → $C96F-$C972, sets wIsPlayerChangingMaps=1.
      Format: `$FF0F <gate_id:flag> <spawnX> <spawnY>` (3 word params).
- [x] **NPC show/hide by flag/step** — mechanism is the step system (multiple step
      entries per screen; opcode $12 advances the counter; custom counters moved to
      safe $D478+, not SRAM-persistent). Confirmed in-game v25.
      → ROOM_DATA_FORMAT "Room State System"; archive: SESSION_HISTORY Part 3.
- [x] **BGM change** — opcode $41 (SetBGM) **confirmed working**.
      Saves current BGM to $C8B6, plays new track from param.
      Track IDs in known_RAM_map ($C8B5). Tested: Arena ($1E) in
      custom room; reverts on room exit.
- [x] **Monster/egg give** — opcode $29 (AddMonster, wrapped in bank $04 padding) +
      $28 storage-full. Egg path proven (SkyDragon EID 350) and is the practical
      choice; direct give needs the `$FF04 $000F` preamble.
      → DATA_STRUCTURES; KEY_LESSONS S3; archive: SESSION_HISTORY Part 3.
- [x] **Custom tile LAYOUTS** — tile_layout_compiler.py → bank $64 (ptr table +
      LZSS); a nowhere-in-ROM layout renders in-game; palette-attr fix v28
      (CustomAttrCheck, bank $17); collision thresholds ROM0 $26E3 ×8 stride.
      → ROOM_DATA_FORMAT "Tile Layout System"; KEY_LESSONS S4–S5; archive: SESSION_HISTORY.
- [x] **Custom tile GRAPHICS (multi-tileset mashup)** — full pipeline: editor JSON →
      build_combined_tileset.py → bank $67/$17 patches → playable room (4-palette-group
      budget; gate-detection fixes in $06/$07; --build automation; runtime-correct
      tileset PNGs S9). Confirmed in-game.
      → KEY_LESSONS S6–S9; TOOLS_AND_DATA; archive: SESSION_HISTORY Part 3.
- [x] **Multi-screen room editing** (CLOSED S157, clean-up: the Rooms canvas pages screens
      and adds / removes them, any grid up to 16 screens — P3.3 / P3.3b S93-S94, a room kept a
      full rectangle S149) — ROM-side patches complete (v28):
      2-screen vertical room proven (Room $6B, screens 0+4). Key changes:
      room height in $26DD table ($2A39: $80→$00,$01 = 256px = 2 rows),
      sub-table indices 0+4, bank $64 entries 0-3 (per-screen layout+attr),
      CustomAttrCheck screen-aware (bank $17), wCustomStep_Room6B_S1 added.
      **Remaining**: editor UI for multi-screen (canvas, screen selector,
      per-screen NPC/exit placement); `build_combined_tileset.py` multi-screen
      export; extend to horizontal and larger grids.
      *Accept*: editor exports a 2+ screen room; `--build` produces a ROM
      where the player can scroll between screens.
- [x] **Random encounters in custom rooms** — PROVEN S11 (Strategy A: mapID whitelist
      in $0B:Jump_00b_4674 + pin wGateID/wCurrentFloor + arm wEncounterCounter);
      generalized per-room S42 (RoomEncTable, bank $71 — see Encounters #1).
      → CROSSBANK_ROOMS "Random Encounters"; KEY_LESSONS S11; archive: SESSION_HISTORY.
- [x] Custom music — ~~parked; sound engine unexplored~~ DONE: Arc 3 M1-M3c
      (S61-S64) + the Music tab (P3.13b, S116 — built, NOT yet user-tested).

### Arc COLD FARM — farm slots → SRAM, exp via chokepoint (editor-era WRAM strategy; scoped S55)
The structural fix for ALL custom-WRAM scarcity, replacing the retired cap-18
plan. User-designed (S55): party stays hot (slots 0-2 WRAM — S56: vanilla
party is NOT positional; CF3 must add a party-first sort, see CF1); farm/eggs become
SRAM-resident like the existing sleep pool ($B124 — vanilla's own precedent:
bank $07 already scans it in place with EnableSRAM per access). Per-battle exp
loops re-bound to party-only + a pending-exp accumulator; the accumulator
DRAINS EAGERLY at the gate-exit chokepoint — user-confirmed (S55): EVERY gate
exit funnels through the castle return warp (boss/warpwing/death/revisit),
GreatTree is battle-free except the Arena which awards NO exp, and in-gate
colosseum battles exit through the same funnel. Eager-drain-at-chokepoint means
farm SRAM data is CURRENT whenever any reader can run → the "proxy all 44
walkers" problem collapses to: (1) re-bound the post-battle exp-add +
level-scan loops (level-scan found S55: bank $50 `jr_050_6318`, b=0..$13 over
`CmpBtl_6383`) to party + accumulator, (2) one chokepoint hook, (3) redirect
the genuine farm read/write paths (farm UI drop/pick, give `ScriptCmd18_GiveMonster`,
full-check `ScriptCmd28_IfStorageFull`, breeding parent fetch, trades) to SRAM addressing.
In-gate farm touches (give/full-check) read occupancy only — exp staleness
invisible. Farm level-ups apply at the chokepoint ("grew while you were away").
Prize: ~2.5 KB contiguous WRAM freed ($CBEB-$D664) + the S54 collision class
dies structurally. Est. 2-3 sessions after the boundary-semantics RE.
- [x] **CF1 — RE: party/farm boundary semantics.** DONE S56 (byte-neutral).
      Party is NOT positional: dual representation = in-use flag +$00
      ($00/$01 farm/$02 party) + party list $CA8D/$CA8E-$CA90, synced by the
      canonicalizer ReadPartySlotInfo ($01 entry 5, 22 call sites) which
      also COMPACTS the array (records move). Exp: party = total/eligible,
      farm = total/16 each — the fork is ONE `cp $02` site in the exp
      walker $50:$61E2. Egg flag +$63; KO bit +$4A.7; staging pseudo-slots
      $14/$15 @ $D665/$D6FA (breeding/trade/menus). All 44 $CAC0 writers +
      60 register walkers classified: MONSTER_DATA "Party/farm boundary
      semantics" + extracted/monster_walkers.json (self-checking generator).
      ⚠ DESIGN NOTE for CF3: the arc premise "party stays hot in slots 0-2"
      needs a party-first sort added to the canonicalizer (or index
      remapping) — vanilla does not keep party at 0-2. The "$15-special"
      (S55) turned out to be trade/breeding STAGING, not a release variant.
- [x] **CF2 — exp accumulator + chokepoint drain — DONE S57,
      USER-CONFIRMED 2026-07-13.** Accept test passed: farm exp/levels
      correct at the farm UI after a multi-battle gate run; save in an
      in-gate save room → reload → exit gives the FULL run's exp (pending is
      PERSISTENT: $D9C8-$D9CA inside the save image, because in-gate save
      rooms exist — FAQ); party level-ups + town behavior unchanged.
      As built (owning section MONSTER_DATA "CF2 as built"): bank $50
      `CF2FarmShareDivert` (same-size 14-B window at the exp-walker head)
      zeroes the per-monster farm share and banks total/16 into
      `wPendingFarmExp` — walker + post-battle level scan become farm-inert
      with zero loop edits; NEW bank $73 entry 0 `CF2WarpCommitDrain`, hooked
      at the bank-$0B RoomEntry0 map-change commit (same-size 6-B window),
      pays + silently levels eligible farm monsters when the destination is
      non-gate, using the vanilla $1300/$1302/$510d pair. Semantic deltas
      accepted-pending-veto: payout at first non-gate transition (not per
      battle; invisible — farm UI is town-only, vanilla farm level-ups are
      silent); mid-run storage recruits get the full run's pending; drain
      also fires entering in-gate special rooms (early, safe). Flag indices
      $0168-$017F retired to the accumulator (EVENT_FLAGS).
- [x] **CF4 — freed-window layout + custom-state migration — DONE S65,
      USER-CONFIRMED S66 (test ROM v7 `de0c5a672e7e7e1fb834dd7afe70b9e7`,
      patched: "custom rooms work fine after WRAM move, no issues").** The S58 layout-rule remainder, executed with one
      correction: **the S58 "EXPLOIT" persistence decision is dead as-built
      and unrevivable** — the freed window's SRAM image ($A3BA-$AD9E) is
      CF3's live farm, so the S60 copy skips the window BOTH ways; nothing
      in it can persist via the vanilla block copy (DOC_AUDIT S65).
      Persistent state stays flags (32) + entry scripts; larger persistent
      state = SRAM expansion (E3). As built: wCustomNPCBuffer→$CC80,
      wCustomExitBuffer→$CD00 (label-only relink; bank $60 template TEXT
      unchanged, sha256 pins untouched); step-counter region $DE74→$CD80,
      default/max 640 B (region cap = the $D000 wram0 section boundary,
      validated); static `ds 7` keeps wRoomRecScratch at $DE7B; wCustomPool
      $D001-$D664 (1,636 B transient reserve); **init guarantee** — bank
      $73 entry 6 tail zeroes the window after the main-image restore copy
      (unique src end $B124), joining ClearAllWRAM (power-on) and
      CF3NewGameClear (new game): gameplay always starts window-zeroed,
      immunizing against data-as-code boot residue and making reload step
      state deterministic. audit_wram.py learned freed windows (F-class,
      S54 detection power kept via probe; arg guard added) + regenerated
      wram_usage.json. *Accept*: v7 smoke on the historical crash vectors —
      enter $6B/$6C/$70, NPC interact, exits both ways, step advance,
      save-in-room → reload → scroll (expect step-0), egg give in-room.

- [x] **FX1 — active farm expansion 17 → 37 slots — DONE S71,
      USER-CONFIRMED 2026-07-26 (farm menus >17, sleep whole-swap,
      save/reload, breeding + 21-hatch session: "everything works").
      Exp-scale VETOED same session → S71v2 restores the vanilla
      per-monster rate (drain pays full pending; pin `46ba6991…`,
      patched; v2 delta = payout only, PyBoy-verified both regions).** User decisions (S71): 37 active farm; whole-swap sleep
      (pool scaled to a FULL 40-slot non-party mirror); exp "scale" =
      payout halved at drain (each eligible farm monster gets pending/2 →
      aggregate 37/32 of total ≈ vanilla 17/16; per-monster growth is HALF
      vanilla's — flagged for veto); built incrementally. As built (owning
      section MONSTER_DATA "FX1 as built (S71)"): array = 40 slots (0-2
      party WRAM, 3-19 farm $A1FB+s*$95, 20-39 farm $B124+(s-20)*$95 = the
      EVICTED sleep pool's bank-0 home); sleep pool → SRAM BANK 2 ($A010+
      c*$95 ×40, "P1" magic) via bank $73 entries 10/11/12 (record swap /
      zero-init / census); staging pseudo-slot INDICES 20/21 → 40/41
      (computed-window remap in the rebase; ADDRESSES unchanged $D665/$D6FA
      so every address-based staging path is untouched); one-time "F2"
      reformat gate at $BFC8-9 inside entry 4 (ORDER LOAD-BEARING — see
      KEY_LESSONS S71); checksum v3 (3 segments, excludes $B124-$BCC7 too;
      heals vanilla/S60v1/S60v2); snapshot v4 "R4" dual-region ($A1BF ×95 +
      $B124 ×94 chunks, R3 auto-upgrade); roster display lists + the
      canonicalizer compaction map relocated $C0D8 → wMonList $D001 (40
      entries overflow $C0D8's ~36-byte safe extent). PyBoy-verified on the
      user's real .sav: reformat preserves the save; R3→R4 upgrade;
      canonicalize/compaction with 25 farm across the slot-19 boundary;
      farm list builds 28 entries incl. slots 20-27; reset-no-save rewind
      over BOTH regions; dual-region snapshot commit+restore across a power
      cycle; drain pays extended slots pending/2 and levels them; full
      battle round-trip clean. *User accept (visual/UI, not yet run)*: farm
      menu deposit/withdraw beyond 17 + browse/pages; sleep/wake whole-swap;
      explicit save → reload; trade receive; breeding; battle join with
      farm > 17; link viewer nav.

- [x] **CF3 — farm storage → SRAM + path redirects — DONE S60,
      USER-CONFIRMED 2026-07-17 (sleep/unsleep, breeding + reload,
      in-gate saves; "all tests normal").** Farm slots 3-19 live at
      SRAM $A1FB+s*$95; WRAM $CC80-$D664 freed; buffers legal in
      place; ≤14 rule RETIRED. Roster uniformly EAGER (checksum v2
      excludes $A1C7-$AD9E; canonicalizer-tail mirror). Pre-CF3 AND
      S60v1 saves self-heal at boot verify. See MONSTER_DATA "CF3 as
      built (S60)". ⚠ save states from pre-CF3 builds are invalid
      under CF3 (two-timeline splice — documented, unfixable).
      *Original accept:* full
      drop/pick/breed/give/library loop in SameBoy; WRAM $CBEB-$D664 free per
      audit_wram; custom buffers relocated into it; ≤14 rule deleted from docs.
      **STEP 1 DONE S58, USER-CONFIRMED 2026-07-14 (v2: farm multi pick/drop,
      breeding, full gate run + boss, party shuffles, save/reset; battle
      JOIN not explicitly exercised): party-first sort in the
      canonicalizer** — 2-byte operand hook at $01:$4809 ($0106→$7301) + bank
      $73 entry 1 CF3PartyFirstSort; invariant "party at slots 0-2 in list
      order, farm contiguous after" now holds after every canonicalize.
      **v2 (S58):** fixups = party list + $DA15-$DA17 cache only; the v1
      $CA40 fixup REMOVED ($CA40 is dual-role — also the farm drop/pick
      candidate register; rewriting it fed unguarded flag-marking paths).
      $CAC0, $CA40, $DA14 deliberately not remapped (analysis + watch items:
      MONSTER_DATA "CF3 step 1 as built"). Compiler regression re-pinned (v2)
      `d31c9300e13b98f516c6bee8b446069d` (patched; v1 `79dd32c5…` (patched)
      historical).
      **USER DECISIONS SETTLED 2026-07-13 (this conversation):**
      (1) party-first SORT chosen over index remapping;
      (2) save semantics of the freed range = **EXPLOIT** (keep the vanilla
      block copy; the range persists across save/load). **[REFUTED AS-BUILT,
      S65: S60's copy-skip excludes the window from save AND restore — its
      SRAM image is the live farm; unrevivable. See CF4 + DOC_AUDIT S65.]**
      Layout rule for the
      arc: transient scratch stays at $DE74; the relocated legacy NPC/exit
      buffers take a small corner of the freed range; the BULK is reserved
      as the editor's persistent-state pool (flag-allocator expansion of
      FLAG_SAFE_RANGES comes AFTER the redirects land — the space is not
      usable before then, see (b)).
      Remaining (order):
      (a) ~~party-first sort FIRST~~ DONE S58 (pending user test).
      (a2) NEW (S58): pre-sort save migration — loading an old save restores
      a vanilla-layout roster; force a canonicalize (or sort) on the load
      path before any walker redirect assumes slots 3-19 == farm.
      (b) THE REDIRECTS ARE THE GATE, the space is NOT incrementally usable:
      every all-slot walker reads the +$00 flags of slots 3-19 (first-empty
      scans, $C0D8 list builders, exp/level walkers, occupancy counts); one
      unredirected first-empty scan reading custom bytes as flags = a 149-B
      record written into custom state (the S54 crash class). Two shared
      idioms → two redirected helpers cover most sites (see
      monster_walkers.json).
      (c) Trade-receive inserts at HARDCODED slot 19 ($D5D0, $18:~$4CB0
      copy loop) — inside the freed range; redirect with the trade flow.
      (d) NEW (S58, confirmed by user repro + byte trace): the buffer overlay
      ALSO phantom-spawns monsters in EMPTY slots 15/16 (flags $D37C/$D411 =
      NPC buffer byte 3 / exit buffer byte 24 — well-room repro: 2 Drakslimes
      "0095" per visit; the S57 gate save's 4 fossils were this + the CF2
      drain leveling them). USER RULING S58: hazard re-accepted as-is on the
      exploration overlay (no interim flag-zeroing patch); the CF3 buffer
      relocation must retire BOTH facets (real-monster corruption AND
      phantom spawning). Stale $D478/$D479 step-counter comments in the
      bank_060 emitter output noted for the next compiler-touching session
      (labels resolve correctly to $DE74+; comments only).

### Arc LAYER A′ — vanilla-room coexistence (revised S55: vanilla rooms KEPT as postgame)
User decision (S55): the romhack occupies a NEW world (custom rooms); most
VANILLA rooms remain as postgame content, lightly edited (rewired
entries/exits, e.g. around the castle chokepoint). Consequences, replacing the
earlier "Layer A = replace vanilla" sketch: (a) the vanilla step-counter pool
$D92A-$D99A stays vanilla-owned — NOT harvestable; custom counters keep $DE74
(+ Cold-Farm-freed space later); (b) the **mapID ≥$80 audit is IN scope**: 75
custom rooms on top of $00-$6A cross $7F at custom room #22 — audit the engine
for sign-bit tests (`bit 7` / `add a` / `jp m`-class patterns) on wMapID/
wScriptMapType before content crosses $7F; (c) Layer A shrinks to "edit
vanilla room data in place" (bank $0B emitter per PROJECT_COMPILER §6
pattern) rather than wholesale replacement. Parallel-architecture rule
(user, S55): the hand patch overlay stays AS-IS for exploration (known ≤14
limitation); editor-era systems (Cold Farm, Layer A′) land in the compiler
pipeline — never retrofit the overlay.
- [x] **A′1 — mapID ≥$80 audit (DONE S66): engine is ≥$80-READY as patched.**
      No sign tests on mapID exist anywhere (SM83 has no sign flag; every
      comparison is unsigned `cp` — ≥$80 takes the branch already proven by
      $6B-$70). Real hazard classes were 8-bit `add a` carry-loss walks
      (RST_00 is $7F-capped by construction) and fixed tables — every
      instance is diverted ≥$6B / clamped / gate-context in the patched
      tree. Ceilings: hard $FE, practical $EA (sub-$6B 8-bit idiom); 75-room
      plan (max $B5) fits with margin. Census tool:
      `tools/audit_mapid_range.py` (SELFTEST-pinned, re-run before shipping
      rooms ≥$80). Full adjudication: CROSSBANK_ROOMS "mapID ≥$80 readiness
      audit". Follow-up (compiler-owned, do when first room ≥$80 ships —
      recipe in that section): extend CustomRoomBGMTable 128→256 + bank $71
      `cp $80` guard + music.py validator + template re-pin (S120: the same for
      bank $71 entry 7's `CustomRoomBattleBGMTable`, CROSSBANK_ROOMS "S120
      burn-down") — **DONE S138 (ARC CAP2e: 256-row tables, no `cp $80`)**; the two exit validators (custom-dest exits gate_flag=0;
      trigger_x≠$FF) exist (`validators.py`, S120 re-check).
- [x] **A′2 — bank $0B in-place room emitter** (Layer A of project.json). **CLOSED S166 (clean-up): superseded** by the S90 decision "clone-to-custom + Layer A-lite" (EDITOR_DESIGN §6.1 / §6.3: a vanilla room is edited as a custom-room copy — Make editable, S96 / S144 — and only exit repoints stay in place); `world` (Layer A) remains a hard error in the compiler (PROJECT_COMPILER §2.1).
- [x] **A′3 — bank $60 multi-bank spill** (CLOSED S157, clean-up: superseded by ARC CAP2b, the place banks) (bank_map; 16 KB won't hold 75
      rooms of scripts+dialogue; 13 banks / 208 KB free). **S133: superseded by ARC CAP
      CAP2 (place banks — every custom data class, not only $60; the "13 banks free" was
      stale: every bank is owned since S121).**

### Phase 2 — Content format & compiler (the editor backend)
- [x] **Architectural keystone — table-driven custom-room dispatch (DONE S42, user-confirmed).**
      All remaining hardcoded per-room intercepts are now table-driven and the old `$6F` room
      ceiling is lifted to editor scale. Dispatch *logic* lives in the previously-empty bank
      `$71` (reached via `rst $10`) so every in-bank edit is byte-neutral. `$70+` rooms get
      their `$26DD` tileset/dims/threshold record from `Custom26DDTable` (bank `$71`,
      far-copied to `wRoomRecScratch`), sidestepping the in-ROM0 `$70`↔`$2A5D` gate-table
      collision. Encounters folded in (see Encounters #1). Proven by room `$70` (amber) added
      *past* the ceiling by table rows alone — renders, encounters, exits all confirmed.
      Owning doc: **EDITOR_DESIGN.md §2** (as-built map). This is the green light for
      `build_project.py`.
- [x] **`project.json` schema (DONE S53; fix-build NOT yet user-tested).**
      Layer B (custom) + Layer D (build): rooms/screens/NPCs/exits (dense
      mapIDs, records ≥`$70`, per-room render + encounters), scripts (op
      model, `@label` branches, symbol pass-through), dialogue (explicit
      `lines`, `auto` 18-cell wrap, `raw` escape; two-level table emitted;
      DTE deferred, matches proven hand text), palettes (placement a/b),
      wram step counters (auto-alloc reproduces hand addresses), named
      flags from the EVENT_FLAGS safe pool. Layers A/C + music/skills
      HARD-ERROR (never silently ignored). → **PROJECT_COMPILER.md §2**.
- [x] **`tools/build_project.py` (DONE S53).** project → generated
      `bank_060.asm`/`bank_071.asm` (sha256-pinned engine template heads)
      + `@BUILD_PROJECT` regions in `bank_017.asm`/`wram.asm` → stage →
      `make` → ROM + `manifest.json` + `game.sym`. Deterministic (emit ×2
      compared); bank accounting BEFORE rgbasm (pinned template sizes);
      KEY_LESSONS rules are validations (spawn script 0, screen_byte
      required, terminators, dense tables, flag pool, palette shape).
      Layouts/tilesets stay tool-owned ($64/$67 referenced, not compiled) —
      multi-bank spill deferred until content needs it (bank_map declared).
      18/18 tests. → **PROJECT_COMPILER.md §3–5, §10**.
- [x] **Regression baseline (DONE S53 — exceeded: byte-identity, not just
      behavior).** `editor2/example-project/project.json` re-expresses ALL
      current user-confirmed content (6 rooms, 21 texts, 10 scripts, 4
      palettes, enc/record rows, step counters); generated patched ROM ==
      S53 reference patched build, md5-equal (`--expect-md5`). The
      `build.compat.master_table_rooms` key pins legacy bytes; removing it
      emits the FIXED full-width script master table (+ shared no-op) —
      built S53, NOT yet user-tested; delta measured = bank `$60` + header
      checksums only. → **PROJECT_COMPILER.md §1, §7**.
- [x] **Encounters #1 — per-room toggle** (DONE S42, user-confirmed). `RoomEncTable`
      (bank `$71`, 3 B/room `[enabled, gateID, floor]`, indexed `mapID−$6B`) scanned by
      `CustomEncResolve` (bank `$71` entry 1) via the bank-`$0B` whitelist hook, replacing
      the hardcoded `cp $6B`. `$6B` reproduces its old gate-0/floor-1 behavior exactly;
      `$6C-$6F` silent; `$70` enabled (proof). Project fields per room: `encounters`,
      `gate_id` (0-31), `floor`. Spec in CROSSBANK_ROOMS.md.
- [x] **Encounters #2 — custom monster pools** — **DONE S114 (P3.13a; test ROM
      USER-CONFIRMED 2026-10-03 09:52 ("Looks good. Give editor files")):** bank $76 + the same-size bank $01 fork; see P3.13a. Original box:
      26-byte pool in a free bank +
      intercept of `EncounterMonsterSelect`'s pool fetch for custom mapIDs (or
      reuse a verified-unreferenced pool slot). Project fields: up to 5
      `{enemy_stats_id, weight}` + header template. Spec in CROSSBANK_ROOMS.md.
- [x] **Preserved-systems flag-dependency audit + orphaned-trigger validator
      (ADDED S72 — EDITOR_DESIGN §1/§6 cite this box, but it had never been
      created). CLOSED S166 (byte-neutral):** (a) the table per island in SIDEQUEST_MAP
      "Preserved islands: the flags they read (S166)" (NEW `tools/audit_island_flags.py`, the ROM's
      own scripts: Arena 51 flags (7 original-story-only), Starry Shrine 13 (4), Library 11 (3),
      Vault 5 (2), the gate Item Shop 0); (b) the validator = the Progression & Flags tab's Problems
      "checks waiting for the original game's progress" (problem `game_only`, S124) — the failing
      fixture is test_compiler `test_s166` (the example's copied rooms test `$0025` / `$001D`). The romhack keeps six vanilla islands (Arena, Shrine,
      Library, Vault, shops — EDITOR_DESIGN §1 table); any island that READS
      a vanilla story flag the new campaign stops SETTING will misbehave.
      Two halves: (a) one-time audit — for each preserved island, list every
      flag it reads (from `all_scripts.json` branch data + EVENT_FLAGS) and
      classify satisfy/strip/re-author; (b) the compiler's orphaned-trigger
      validator (EDITOR_DESIGN §6, spec'd since S13, never implemented) —
      when Layer A lands, error on any flag read by a kept script that
      nothing sets in the project. *Accept:* (a) a table per island in
      SIDEQUEST_MAP; (b) a failing fixture in test_compiler.py.

### Phase 2C — Gate generation (system mapped S37; see GATE_GENERATION.md)
- [x] **Custom room into the gate rotation** — BOTH halves done, user-confirmed:
      render (S39 gate-tileset room; S40 Pillar A — fully table-driven by mapID−$6B,
      no hardcoded cp $6B) + insertion (S41 Pillar B — GateDecisionFork at $16:$5BA9
      routes gate 1 → custom $6D; descent feel via transient wInGateworld=$01 during
      transition only). → GATE_GENERATION §7.1–7.5; archive: SESSION_HISTORY Part 3.
      **S100: the hard-coded gate-1 POC became data-driven (P3.7b part 1,
      GATE_GENERATION §7.6).**
- [x] **Room-palette derivation from ROM** (S39) — derive_room_palette.py, validated
      30/30 SameBoy dumps + gate floor. → GATE_GENERATION §7.1.
- [x] **`piece_id → screen layout` map** — decode the table turning a grid cell's
      high nibble into the rendered screen layout (needed to author NEW maze
      pieces vs. only reweighting existing ones). (GATE_GENERATION.md §12.2.)
      **DONE S122 (byte-neutral):** cell = piece·16 + variant → `MazeScreenTable`
      `$16:$7896` (modes 0/1) / `MazeScreenTableB` `$16:$7A96` (mode 2) = 256 × [layout id,
      bank]; 254 distinct screens; attributes `GateAttrTable_A/B` `$17:$5215/$5415`
      (GATE_GENERATION §7; `editor2/core/maze.py`, `extracted/maze_pieces.json`).
- [x] **Full `rst $00` dispatch enumeration** — list every special-floor handler
      slot so reusable slots are known precisely. (§12.3.) (S100: no longer
      needed for custom rooms — they insert before the vanilla gating.)
      **DONE S120 (byte-neutral):** `SpecialRoomTable` `$16:$5C32` = 8 picks (treasure ×2,
      forest, priest, shop, Coliseum, mazes, conveyors), labelled in both trees;
      GATE_GENERATION §2 / §12.3.
- [x] **`SetBrd_6744`/`SetBrd_6800` carve algorithm** — step-trace the maze
      connectivity guarantee. (§12.4.) **DONE S122 (byte-neutral, the labels renamed
      `MazeCellConstraints` / `MazePickPiece` …):** first piece, then up to *maze size*
      cells chosen by required / forbidden openings, a refit pass, variants; the placements
      (stairs, NPC, arrival, items). Modelled bit-exact in `editor2/core/maze.py`:
      `tools/census_maze.py` 4,000 game floors (sizes 3-15) == the model, 0 mismatches
      (GATE_GENERATION §4 / §5). Found: maze size 1-2 can carve an empty floor that freezes
      the game, 0 / 16+ overrun the grid → the build refuses them (§4.2).

### Phase 2B — Breeding overhaul & extension (specced Session 12; see BREEDING_SYSTEM.md)
Keep 10 families. Defaults rewritten; special recipes extended to 1×–2× (→~1650).
Mechanism ROM-verified: relocate special table + scanner to free bank `$69`,
call via `rst $10`; rewrite family table in place (result = slot index, so the
compiler inverts `A×B→C` to slot order and rejects positional conflicts); bank
$16 edits same-size only (leave vanilla tables dead-in-place).
- [x] **B1 — Round-trip encoder (keystone)** — DONE S13: build_breeding.py --selftest
      re-emits BOTH vanilla tables byte-identical ($4B30 4126 B; $4974 444 B);
      reconciled 825/825 + 197/197 vs the hand-authored JSON.
      → BREEDING_SYSTEM; TOOLS_AND_DATA; archive: SESSION_HISTORY Part 3.
- [x] **B2 — Relocation harness** — DONE S13: bank $16 special scan replaced in place
      with `ld hl,$6900`+`rst $10` (zero shift); faithful scanner + table in
      patches/bank_069.asm sourced from the PATCHED bank_016 (rev-1 lesson: sourcing
      vanilla silently reverted S12's recipe). User-confirmed; saving OK.
      → BREEDING_SYSTEM; archive: SESSION_HISTORY Part 3.
- [x] **B3 — Capacity 1×–2×** — DONE S15: scanner walks to the $FF terminator, so
      appends past index 824 work (cap 1650); unshadowed proof recipe user-confirmed.
      SUPERSEDED as the bank-$69 emitter by B5. *Open follow-up:* fold the
      "base 825 == patched bank_016" assert into verify_integrity.py (tool
      self-asserts; the verifier does not run it — same note on B7).
      → BREEDING_SYSTEM; KEY_LESSONS S15; archive: SESSION_HISTORY Part 3.

### Breeding romhack plan (user goal — Session 15 signpost; test each part separately)
Target: rename the **??? family ($F9) → "Spirit"**, shuffle monsters out of ???
and Spirit-looking monsters in, and **fundamentally rewrite all recipes**. Monster
count stays 221 (shuffle + rename only → same-size byte edits, NO table expansion;
expansion would shift every species-ID-indexed table and is not needed). DWM2
sprite swaps are an independent same-size graphics job (does not touch this logic).
Verified mechanics (Session 15, grepped — do not re-trust): resolver is
special → family → **fallback = parent 1** (`$16` Step 4: `ld a,[$da6f]; ld
[$da71],a`). **??? has ZERO family-table defaults** and appears as a matcher in
only 2 of 825 specials (both as the *mate*: Slime×Boss→KingSlime,
Dragon×Boss→sp$29). So "??? × anything → itself" is the **universal fallback**
showing through, NOT a ???-specific rule — nothing special to dismantle; Spirit
recipes are pure authoring.

- [x] **B4 — Family-defaults rewrite** — DONE S16, user-confirmed: --emit-family
      authors the positional family table in place (1:1 + 444-byte zero-shift + shadow
      validation); 5-changed-byte proof set incl. Dragon×Dragon→GreatDrak.
      → BREEDING_SYSTEM; KEY_LESSONS S16; archive: SESSION_HISTORY Part 3.
- [x] **B5 — Full special-table authoring** — DONE S17, user-confirmed: --emit-special
      OWNS the whole special table (825 ROM base + in-place overrides + appends +
      whole-table first-match-wins shadow validator) → bank $69; bank $16 stays
      vanilla. Supersedes B3's emitter. Delivers the machinery; the recipe REWRITE is
      editor-authored content later.
      → BREEDING_SYSTEM; KEY_LESSONS S17; archive: SESSION_HISTORY Part 3.
- [x] **B6 — Family reassignment** (CLOSED S157, clean-up: its remainder was B8 / B9) — reassignment DONE S18, user-confirmed
      (build_family_reassign.py: same-size family-byte edits, ANY family incl. ???;
      reader gate cleared — eligibility is joinability + boss table, NOT family; three
      family representations documented). Dynamic-library POC superseded by B7.
      *Remaining, split out:* the rename / 11th-family work = B8/B9 below.
      → BREEDING_SYSTEM "B6"; KEY_LESSONS S18; archive: SESSION_HISTORY Part 3.
- [x] **B7 — Production library grouping** — DONE S19, user-confirmed zero-lag:
      build_library_table.py emits a build-time family→members table into bank $12
      free space + a zero-shift walker (zero far-loads/scratch RAM; vanilla blank-slot
      semantics; NUM_FAMILIES/256-id aware; specials 215–220 protected). *Open:* tool
      selftest not run by verify_integrity.py (see B3 note).
      → BREEDING_SYSTEM "B7"; KEY_LESSONS S19; archive: SESSION_HISTORY Part 3.
- [x] **B8 — ??? → "Spirit" rename** (CLOSED S157, clean-up: not taken — Spirit was ADDED, B9 / P3.10a) — trace SOLVED S20: the family "name" is an ICON
      font tile ($4F:$4110–$41A0, text bytes $10–$19, addr=$4010+byte*16), not a
      string. NOT taken — user decision: Spirit is ADDED (B9). Kept as the
      solved-trace record. → BREEDING_SYSTEM "Family icons"; archive: SESSION_HISTORY.
- [x] **B9 — Add an 11th family (Spirit)** (CLOSED S157, clean-up: done under P3.10a, S104) — VRAM corruption FIXED (ClampFamIdx,
      ROM0) + Spirit whip icon SHIPPED on byte $19 / $4F:$41A0 (user-confirmed; the
      "free" $1A slot is runtime-blanked — not usable). *Open:* wire Spirit as family
      11 — $4D detail line, tab-strip 11th cell, $FA wildcard question,
      NUM_FAMILIES→11 in build_library_table.py, family reshuffle; tab-strip layout is
      the one UI nicety. → BREEDING_SYSTEM "Future — 11th family"; KEY_LESSONS
      "Spirit B9"; archive: SESSION_HISTORY Part 3.
      **S104:** the open items are done under P3.10a (Spirit on $1A, ??? restored,
      $FA = Spirit, bank $6D family systems) — see P3.10a.
- [x] **BUG — breeding-cutscene parent sprites** — FIXED S14: incomplete bank $0B
      labelization (3 raw pointer refs into the shift region) + one ref mislabeled to
      RoomScreenPtrTable; re-sectioned + repointed, user-confirmed.
      → KEY_LESSONS "Session 14 — Bank $0B repointing"; archive: SESSION_HISTORY.

### Phase 3 — Editor app (see EDITOR_DESIGN.md — PySide6, cross-platform, primary target macOS; S72)
- [x] **Walking skeleton + visual room display — BUILT S72, NOT yet
      user-tested** (`editor2/app/`: open project, toolbar + room list,
      **rendered room view** — real tileset/attr/palette from the last
      built ROM via `editor2/core/render.py` (symbol-driven, reuses the
      proven render_screen/decompress_lz/derive pipeline; EDITOR_DESIGN
      §11 Tier-1 as-built), NPC/spawn/exit marker overlay, zoom 1-3×,
      Fields tab, Build ⌘B off the GUI thread over the UNCHANGED core
      pipeline, Run ⌘R via the new cross-platform
      `editor2/core/emulator.py`, build-log dock, ROM-MD5 gate + emulator
      command in preferences; S72 late addition after the user's first
      run: RGBDS v0.6.1 preflight in builder + File → Set RGBDS folder —
      EDITOR_DESIGN "Toolchain preflight"). *Accept (machine half MET):*
      `editor2/tests/test_app.py --rom` opens the example project (7
      rooms), the room view renders pixels from an existing build
      (placeholders correctly skipped), and the GUI-path build is
      byte-identical to test_compiler's `REFERENCE_MD5` pin (GUI == CLI ==
      hand overlay); renderer emulator-validated (room `$6B` color set ==
      PyBoy in-game capture off the user's real .sav). *User half:* runs on
      the user's Mac (`pip install PySide6 Pillow; python3 -m editor2.app`), opens
      example-project, rooms display with correct tilesets, builds,
      launches SameBoy.
> **RE-SEQUENCED S90** per EDITOR_DESIGN v2 (§5 UI spec, §9 gap register,
> §10 milestones). One box = one session. Order is dependency-driven, not
> sacred: any box whose gap tags are closed may be picked. The old coarse
> boxes ("room canvas → … → world map", "game-data editors after Phase D")
> are replaced by P3.3-P3.15 below.

- [x] **P3.0 — CAPACITIES reference** [G-M] — **DONE S91, NOT yet
      user-tested.** `extracted/capacities.json` (ceilings + evidence +
      measured/documented status); owning-doc section = ROOM_DATA_FORMAT
      "NPC capacity & sprite-sheet budget (S91)". Measured: NPCs/screen-
      state = 8 HARD ($D7D2 fill $101; vanilla census max 8; 9th entry
      silently corrupts $D8D9+ script state vs control — no crash) + a
      SECOND ceiling found: per-screen distinct-sprite-sheet VRAM budget
      (order-filled; 8 light sheets fit, ~2-3 heavy exhaust; blanks on
      overflow, no crash — S163: wrong for custom rooms; a 6-sheet cache, the 7th+ different
      sprite drawn with the first one's picture, ROOM_DATA_FORMAT "S163 correction"). Screens/room: engine 16 (4×4 scroll math),
      vanilla max 12-declared/9-valid (mt $54-$59), screen_idx 8 render
      PyBoy-verified; custom schema currently 8 (S145: wrong — custom rooms take 16, measured in the game; DOC_AUDIT S145). Residuals named in
      capacities.json `_deferred_measurement_boxes` (E6 text budget,
      gate slots, per-sheet tile counts, 4×4 schema extension).
- [x] **P3.1 — NPC sprite-id catalog** [G-B] — **DONE S91, NOT yet
      user-tested** (sheet itself user-classified in-session).
      `extracted/npc_sprite_catalog.json` + sheet + 137 per-id crops
      (`npc_field_sprites/`) via tools/dump_npc_sprite_catalog.py (solo
      render per id — mandatory, sprite-sheet budget). ZERO ids crash
      ($11 renders the King; the S70 crash was custom-room context,
      DOC_AUDIT S91). Categories (user, S91): 72 normal / 17
      boss_composite_fragment / 6 alias_of_00 ($4E,$4F,$F0-$F3) / 37
      empty / 5 glitch_invalid. Guardian cosmetic RESOLVED by catalog:
      $23 = boss-composite fragment (the "draconic" tile); NO GoldSlime
      field icon exists — closest intended look = blue slime $3A. The
      project.json sprite byte + stale `_sprite_note` are deliberately
      untouched (byte-neutral session); swap to $3A in the next
      project.json-touching session. npc_catalog.json phantom-step
      contamination found (DOC_AUDIT S91); ~~dumper regen = residual~~ (DONE S120:
      `dump_all_npcs.py` valid-step rule, 772 → 716 entries, TOOLS_AND_DATA).
- [x] **P3.2 — Bank $64/$67 emission behind project.json** [G-A] (S92, built, NOT yet user-tested) (the
      canvas prerequisite): layouts/attr ($64) + combined tilesets ($67)
      become compiler emitters driven by `custom.rooms[].layout` /
      `custom.tilesets[]` (wrapping tile_layout_compiler /
      build_combined_tileset is acceptable v1). *Accept:* the example
      project expresses its current $64/$67 content in project.json; the
      build is byte-identical to the pinned regression (or the pin is
      re-set in the same session with the example project updated —
      PROJECT_COMPILER rule); test_compiler green.
- [x] **P3.2b — Clone-to-custom room extractor** [G-J] (S92, built, NOT yet user-tested; single-version clone per user decision S92 — state variants are authored on top via states[]; rank-arming via custom.script_preludes because state selection reads the counter at destination LOAD, before its entry script — PyBoy-measured) (the fork
      mechanism, user decision S90): `extract_room.py` — vanilla room →
      full project.json custom clone (layouts/attrs/NPCs/exits/scripts
      decompiled), mapID auto-allocated, entrances repointed; per-island
      literal-mapID audit for the first clone of each preserved island.
      *Accept:* ARENA LOBBY cloned; clone reachable in-game via a
      repointed entrance, renders identical to vanilla, vanilla room
      untouched (clean MD5 unchanged); orphaned-flag list emitted;
      custom→custom clone of an example room also proven.
- [x] **P3.3 — Room canvas v1: paint + states + screen paging** [G-G
      CLOSED] — **DONE S93, built, NOT yet user-tested** (schema/emitter
      half landed S92; the GUI half + the §5.0 shell landed S93 — the
      first "editor as a product" session, user-directed). As built:
      live project.json renderer (pixel-identical to the ROM-built one on
      all 12 example screens), one-screen native canvas zoom 1-6×, 4×2
      mini-map with thumbnails + add/remove screen (record dims synced),
      state switcher (add / duplicate / duplicate-with-own-layout /
      remove; automatic states[] conversion), pencil/rect/fill/eyedrop
      for tiles AND palette slots with QUndoStack, tile picker with the
      collision threshold as the wall boundary, palette panel (idx1/idx3
      locked), layers (grid / palette slots / walkability / markers with
      the S91 sprite crops), "Make editable" for vanilla layout refs,
      inspector (room / screen & state / selection / layout users),
      byte-exact save, shell tabs + Build/Play/Validate/History.
      *Accept MET (machine half):* `editor2/tests/test_canvas.py --rom` —
      paint + 2-state room authored through the GUI code path on a copy
      of the example project; Build; PyBoy VRAM tilemap == canvas grid
      320/320 in BOTH states (step-counter poke), also re-run on the
      user's .sav for the delivered test ROM. *User half:* open
      example-project on the Mac, paint, add a state, Build, see it.
      Residuals (named boxes, none block P3.4+): (a) palette-slot grids
      are per SCREEN, not per state (engine CustomAttrCheck base/base+2;
      KEY_LESSONS S93) — per-state attrs = an engine change (table-driven
      attr per step entry in bank $17/$71) if ever wanted; (b) the
      base+2 attr stride means a multi-screen room's attr items must sit
      exactly 2 entries apart in custom.layouts — the inspector shows the
      grid in effect and warns, the editor does not yet auto-arrange it
      (an "attr set" abstraction or the same engine change fixes it);
      (c) new-room / clone-room / delete-room actions (EDITOR_DESIGN §5.1
      "Room actions") not yet in the GUI — extract_room.py is the backend;
      (d) NPC/exit editing = P3.5/P3.7 (markers are click-to-inspect,
      read-only); (e) rooms $6B-$6F keep hand-patched bank_000 records, so
      their tileset/threshold/size are read-only in the editor (migrate
      them to records = a byte-changing session with a re-pin); (f) 4×4
      screen grid stays a schema residual (capacities.json).
- [x] **P3.3b — Room canvas v2: the room model done right** — **DONE S94,
      built, NOT yet user-tested** (user direction: the editor must not
      be built around the POC content; vanilla vs custom room columns;
      player-sized 4-subtile cells; Select as the basic tool; walkability
      mode; the 4×2 grid was a schema leftover). Landed: vanilla column
      (98 rooms live, read-only) + "Make editable" clone-with-confirm
      (paintable at once) + custom column with New / Copy / Rename /
      Delete + File → New project (blank template); metatiles (found-in-
      room + my metatiles + editor) as the unit; Select-first with real
      selection outlines; Walkability mode (bottom-right-subtile twin swap
      — engine measurement in ROOM_DATA_FORMAT; vanilla tileset copied into
      the project); 4×4 grid + schema; ENGINE: vanilla-format per-(screen,
      state) attr + palette tables (CustomAttrCheck/CustomPalCheck rewrite)
      and compiler-owned ROM0 records for $6B-$6F (`record` required
      everywhere). **S94b (same session): ENTRANCE REDIRECTS** — "Route a
      vanilla door here…" (inspector Entrances group / vanilla-view exit
      marker) writes `custom.entrance_redirects[]`; the compiler rebuilds
      that (room, screen)'s exit list per valid vanilla step with only
      that door re-pointed (per-(map, screen) `VanillaExitExtTable` rows,
      bank $0B Entry 9 diverted too, template re-pinned; pin `fc1caa98…`).
      Vanilla rooms browse EVERY valid step; clones carry all of them as
      states[] (per-state layout/attr/palette). *Accept MET (machine
      half):* `test_canvas.py --rom` — fresh project → Farm clone → paint →
      wall/open cells → Library door routed to the clone → PyBoy: VRAM ==
      canvas, player blocked / walks through, walks through the GreatTree
      Library door into the clone at the authored cell, the neighbouring
      door still vanilla. *User half:* open the editor on the Mac, clone a
      room, paint, flip walkability, route the Library door to it, Build,
      walk through that door in SameBoy.
      Residuals: (a) ~~no in-game route~~ closed S94b (redirects); the
      exits editor proper (custom-room exit rows, return doors, world
      graph) stays P3.7; (b) ~~S92 Library-door POC repoint in the hand
      overlay~~ closed S94b (vanilla bytes restored; the repoint is example
      data); (c) bank $64 capacity: clones localize every screen's
      layout (~200-500 B each compressed; a clone with N states adds N-1
      more) — the capacity meter landed S96 (status bar); still needed eventually: layout spill into
      a second bank (the step entry has a bank byte, so it is compiler
      work only); (d) NPC editing = P3.5; (e) walkability fallback when
      the wall side of a tileset is full moves the threshold (remaps
      layouts) — works, but a per-tileset "free slots" meter belongs in
      the picker — S95 added the import-time free-slot report; (f) ~~vanilla rooms show step 0 only~~ closed S94b
      (valid-step filter in `editor2/core/vanilla.py`); (h) S95: the
      metatile picker keeps the room's whole VOCABULARY (never shrinks) and
      borrows tiles from any vanilla room under this room's palettes
      (same tileset = brush, other tileset = import into free slots);
      old projects migrate their missing $6B-$6D records on open; S95 round
      2: `screens[k].palette` + "palette here" selector + copy-from-vanilla
      palettes, GUI exits (see P3.7), Borrow tab;
      (g) NPC thumbnails
      are the S91 throne-room crops with the floor knocked out in the
      editor — a transparent-background census (OBJ-only capture) and
      whole-boss composites belong to P3.5's sprite picker.
- [x] **P3.3c — Tileset slot map + vocabulary release** — **DONE S96,
      built, NOT yet user-tested** (acceptance MET in test_canvas v3: the map's
      free count == `Document.used_tiles`; a GreatTree-sheet import fails with 8
      free and succeeds after release (125); re-protect restores 8; overwritten
      vocabulary flagged red in "This room"). Original spec (user direction S95): the 128-tile-per-room budget is a hard engine limit
      (one 2 KB sheet per room, ids ≥ 128 are font/HUD), and today the
      only feedback is the import error text. Build a slot-map panel for
      the room's tileset: 128 cells with the collision threshold drawn
      (wall half below, walkable half above), coloured PLACED (on any
      screen/state) / VOCABULARY-ONLY (protected source tiles not placed)
      / MY METATILES / ANIMATED 77-78 / FREE, hover = which screens use
      it, click = highlight every cell on the canvas using that tile. Add
      "Release unused vocabulary" (un-protect vocabulary-only tiles so
      imports/twins may take their slots — the picker then marks such a
      metatile as "graphic may change") and its inverse. Show free counts
      per side ("12 wall / 40 walkable free") in the picker header and in
      the import error. *Accept:* on a Servant clone the map reports the
      same numbers as `Document.used_tiles`; releasing the vocabulary lets
      an import succeed that failed before; re-protecting restores the
      count; a released tile that an import overwrote is visibly flagged
      in "This room's tiles". Files: new `rooms/tileset_map.py`,
      `Document.release_tiles/protect_tiles/tile_usage`, picker flag.
- [x] **P3.3d — Rooms group A: tilesets + PNG art import + space meters**
      — **DONE S96, USER-CONFIRMED 2026-09-25 ("Everything works")** (user: "finish out the rooms
      stuff … do all of A"; EDITOR_DESIGN §5.1 "S96 additions"): Change
      tileset (vanilla / project / blank) + New room with a blank sheet;
      **Import art tab** (per-panel grids with nudge/auto-align, mask, walls,
      key colours, palette fit with keep, GBC preview, stamp with spill onto
      new screens — a whole DWM2 town in one import); metatile palettes per
      subtile; bank $60/$64/$67/$71 space meters (closes P3.3b residual c's
      "capacity meter"); **"Make editable" fixed for all 98 vanilla rooms**
      (extract_room script bank, handler-derived opcode arity for all 102
      opcodes, 4×4 attr lookup, per-screen palettes; test_canvas all-clones).
      *Accept (machine half MET):* test_canvas v3 + `--rom` (imported screen
      VRAM == canvas, BG palette RAM == project palette, WALL cell blocks) and
      the all-clones sweep. *User half:* import a DWM2 panel on the Mac, mark
      walls, stamp, route a door, walk it in SameBoy (test ROM
      `DWM-S96-pei-import-test.gbc` = Pei behind the Library door).
      Residuals: (a) ~~forced colour 1~~ **DONE S96 round 2** (user: "extra
      colour would be good"): `FreeColor1Hook` + `free_color1` palettes
      (three own colours per slot in custom rooms; PyBoy: palette RAM ==
      project incl. colour 1, system slots 4-6 still cream, holds across
      scrolls; menus/battles re-enter the same load path — user SameBoy
      check still wanted); pin `07a71f20…` (patched);
      round 4 (USER-CONFIRMED 2026-09-25 ("Everything works")): user SameBoy found the menu
      washing the room out + colour-1 squares in the menu wipe → per-slot
      markers kept in the buffer + bank $73 `MenuOpenFreePal` (menu, INFO,
      scrolls, battle PyBoy-verified); pin `5db25d15…` (patched);
      round 3 (USER-CONFIRMED 2026-09-25 ("Everything works")): walkability left to the author
      (only Wall-marked cells bind a side; strict mode optional), import-tab
      "New room…", `EDITOR_REVISION` in the title bar;
      (b) import allocates tiles only, it never removes stale ones (the slot
      map shows them); (c) flipped/mirrored duplicates in a rip cost separate
      slots (DWM1 attrs carry no flip bits — vanilla census values 0-3 only).
- [x] **P3.3e — Animated tiles** — **DONE S99, built, NOT yet user-tested**
      (signposted S98 at the user's request; user S99: "indicate currently
      animated tiles (in vanilla)", "preview … a button … so it doesnt take up
      right hand side room", "Clones SHOULD get source animation … Also yes
      migrate", borrowing "fine as long as it's clear whats happening", "Gate
      floors do NOT have animation"). As built (ROOM_DATA_FORMAT "Animated
      tiles", PROJECT_COMPILER §2.15, EDITOR_DESIGN §5.1 "S99 additions"):
      (a) **census MEASURED** — `tools/census_room_animation.py` →
      `extracted/room_animations.json`: the bank-$01 table has **112** entries
      (not 107), 65 handlers, 33 animated map ids (roll / GreatTree sway /
      swap with hidden second frames; Secret Passage + Goopy 1/2 INERT; map $08
      = DMG palette pulse only); `--check` in verify check 5; bank_001
      annotated (65 `RoomAnim*` labels + helpers). (b) **the "bare ret corrupts
      the palette" premise was FALSE** (measured) — none is free, 77/78 are
      ordinary slots in a room without animation. (c) **engine**: same-size
      bank-$01 `PerRoomVRAMDispatch` rewrite (guards collapsed, exhaustively
      equivalent) → custom rooms ask bank $71 entry 3 `CustomAnimSource`
      (`CustomAnimSrcTable`, `custom.rooms[].animation` = none / source /
      borrow); template 164 B re-pinned; pin `d072eb51…` (patched). (d)
      **editor**: canvas Anim outline (vanilla + custom), ▶ Play preview on
      the state row (replays the measured schedule), inspector "animated
      tiles" (None / Same as source / Borrow + a plain-language line),
      slot map + picker marks, slot protection per the room's animation,
      clones = source, on-open migration. *Accept MET (machine half):* census
      in ROOM_DATA_FORMAT; the slot map marks the room's handler's slots;
      test_canvas v6 --rom — Castle clone (fountain water) animates exactly
      as the census schedule predicts, a `none` clone stays static, a borrow
      rolls Digster's slots, vanilla Castle unchanged; demo on the user's
      save: Room of Beginning + Digster clones animate, walked in through the
      Library door. *User half:* `DWM-S99-anim-test.gbc` (see PROJECT_STATE
      S99) + open your own project (migration log), toggle Anim / ▶ Play.
      Residuals: (1) gate-floor animation (user: "would be interesting to add.
      but not necessary") — needs a gate-side dispatch (the handler returns
      while wInGateworld != 0); (2) the preview re-phases the Coliseum's
      25-frame swap at its 1024-frame loop; (3) "borrow a single animated
      tile into this sheet" — **DONE S99 r2 for vanilla art** (user: "I
      borrowed the moving water from castle … but it doesnt move"): the
      Borrow tab keeps an animated tile animated (same slots + partner
      frames, tiles in the way relocated, room animation switched, asked
      when it would replace another animation; PyBoy: Farm-sheet room +
      Castle water moves). Still open: YOUR OWN art made animated ("Make
      animated…": pick slide / 2-frame flip, the editor picks a source with
      free slots and writes both frames) — **DONE S99 r3**: the "Make
      animated" tab (double-click a cell; slide or two-frame flip; candidate
      animations ranked by free slots / walkability / what a switch stops;
      frame-B paint pads with the tile's palettes + preview; tiles in the
      way moved; PyBoy: the flipped tile shows exactly frames A/B, only the
      source's slots change). Limits that stay (engine): one animation per
      room, 2-16 slots per animation, fixed rhythms (32 frames mostly) —
      **lifted S102 by P3.3f** (own animations, any slot, any speed);
      S99 r4: unintended animation (pre-S99 imports in a source room's
      hidden-frame slots — the user's mirror) found on open + one-click fix,
      and **Make still**; S99 r5: per-quarter copy / paste / A⇄B / flip /
      shift + local undo on the frame pads; S99 r6: take-over of a full
      room animation, freed slots counted, the count box; S99 r7: unchanged
      quarters stay still, automatic wall/walkable split move, numbered tab
      with the grey reason; (4) the legacy
      build_combined_tileset.py mashup path still reserves 77/78 on its own.
- [x] **P3.3f — Own animated tiles, from scratch** — **built S102 (+ r2
      frames side by side, r3 per-tile / per-cell tools); session signed off
      2026-09-29 (user: "Good work"); in-game test of the ROMs not separately
      reported** (user S102: "This is NOT UI friendly. I dont … understand
      the budget … I just want animated tiles and for the UI to tell me wtf is
      happening … I want to mostly make them myself"; "offer both" drift and
      flip; "Keep button" for vanilla; "if I can set speed that would be
      great"; "CAN animation slots be expanded?"). Lifts P3.3e's engine limits
      (one vanilla animation per room, its fixed 2-16 slots, fixed rhythms).
      As built (PROJECT_COMPILER §2.19, ROOM_DATA_FORMAT "Own tile animations
      (S102)", EDITOR_DESIGN §5.1 "As built S102"): new compiler-owned bank
      **$6C** `CustomTileAnimate` (called by bank $71 entry 3 first) copies
      authored frames into any slot with GDMA at HBlank, ≤ 8 tiles per frame,
      per-animation speed 1-255 frames; motions flip (2-8 drawn frames, loop /
      back-and-forth), drift right / left (pixels flow across a ≤ 4-tile strip
      or per tile), sway (1-3 px); `custom.rooms[].tile_anims`; wCustomPool
      carve $D0C5-$D109. Editor: the **Animate** tab (replaces "Make
      animated"): select cells (drag / Shift+click / double-click) → motion →
      speed → frames (painter + tools) → "only these cells" (own copies) or
      "everywhere these tiles are drawn" → Create; list with Edit / Remove;
      plain budget box (load %, free tiles, frame storage, groups); the
      vanilla source combo moved behind "Copy a vanilla room's animation…";
      canvas rectangle selection, preview plays own + vanilla. *Accept MET
      (machine half):* PyBoy AND SameBoy on the user's save — every animated
      tile shows only its authored frames on every frame at the set speeds
      (600 frames, 13 tiles, 4 motions), no dropped frame, ≤ 8 scanlines;
      negative control (HBlank wait removed) caught by both; leave-and-return
      heals; test_canvas v6 (GUI create / edit / remove, exact undo, --rom
      own flip). *User half:* `DWM_S102_tile_anim_engine_test.gbc` and
      `DWM_S102_animate_tab_test.gbc` (room $6C of the user's project) + the
      Animate tab on your own rooms. Residuals: (1) frames live in one bank
      (~15.7 KB for the project; a second frame bank needs the copy routine
      per bank); (2) own animations do not run on gate maze floors (same
      dispatch guard as vanilla); (3) per-frame durations (a long frame 1, a
      short blink) are not offered — one speed per animation.
- [x] **P3.3g — 128 more tiles per room from VRAM bank 1** — **BUILT S168 (census +
      engine + compiler + editor in one session), NOT yet user-tested** (user S168: "This
      session I want: more tiles per room item"; "Different rooms will have mostly different
      tilesets … having access to diverse tiles in a given room is the most important
      thing"; "Walkability per room is completely fine"; "GBC only yes absolutely"; "Include
      animation"; "I just want it to work"). As built (PROJECT_COMPILER §2.76,
      ROOM_DATA_FORMAT "Page 2: the second 128 tiles (S168)", editor2/core/page2.py): a
      tileset = 256 tiles, PAGE 2 = 128 more in VRAM bank 1 drawn by attribute bit 3; the
      census (`tools/census_vram_bank1.py`): the original game never writes bank 1's tile
      area nor sets bit 3 (title, 8 gates' battles + the field menu, 519 cutscenes); page 2
      stored raw in page-2 banks ($80+, the last kind), copied by GDMA at every room-sheet
      load (bank $0B regions → `Page2Room`), tiles $E0-$FF mirrored; text boxes / windows
      take the free-colour attribute path in page-2 rooms (`wPage2On`), ScreenPush writes
      attribute + tile per cell there; own animations on page-2 slots; the page is a
      property of the tile value ($100-$17F) and the compiler derives bit 3 per (attr grid,
      tile grid); walkability = the map byte (page-2 n walks like page-1 n). Editor: every
      slot search fills page 1 then page 2 (imports, borrow, Draw, twins, own animations),
      statues keep page 1 (`page1_room`), the Tileset tab / metatile editor show both pages.
      *Accept MET (machine half):* `tools/walk_page2.py` on the user's save — THE NUMBERED
      GALLERY (examples/s168_page2_demo): 208 different tiles on one screen, VRAM bank 1 ==
      page 2, every cell's byte + bank, the page-2 blink, the curator's YES / NO, the shop,
      Grandpa, the field menu, the Vault, the library, a won battle — no letter read from
      bank 1 while open, the room whole after; 55 / 55, `--negative` 6 FAIL. *User half:*
      `DWM-S168-page2-test.gbc` (the gallery via the GALLERY CURATOR in Cities_FOUNT) + the
      editor on your own rooms. SameBoy not run (PyBoy only) — the GDMA timing is the S102
      player's, which SameBoy matched frame for frame in S102.
      **S168 r2** (user: "Breed/hatch/exit menu (talk with breeding NPC) creates visual
      glitches of words on the screen"): the breeding / farm / egg screens draw into page-1
      slots while the room shows — rooms with them keep those slots free (moved to page 2 on
      NPC creation / open; PROJECT_COMPILER §2.76 "S168 r2"); test ROM
      `DWM-S168r2-page2-test.gbc`. Built S168 r2; the ROM USER-CONFIRMED 2026-11-05 18:10 ("Great that fixed it"); the editor half NOT
      yet user-tested.
      Was: **BANKED S103
      (user 2026-09-29: "Bank and come back later if tiles become a problem,
      I dont want to burn three sessions on an expansion")** — reopen only
      when the 128-tile sheet actually blocks a room. S103 static audit
      (read-only, nothing built): every attribute writer (bank $0B full-screen
      load `jr_00b_4165`, bank $06 row/column staging → ROM0
      `CopyRowAttrGBCLoop`/`CopyColAttrGBCLoop`) writes the $C200 nibble
      straight into the GBC attr byte (`swap a / and $0f`), so nibble 8-11 =
      bank-1 tile + palette 0-3 with NO attr-path change; the ~75 `rVBK`
      sites are attr-map writers ($9800/$9C00) or data decoded as code (banks
      $05/$08/$14/$32-$36/$55/$5A/$5B/$78) — none targets $8000-$97FF;
      walkability stays tile-id based (bank-1 slot N = slot N's side). Main
      risk found: the dialog / YES-NO boxes never set attrs (TEXT_SYSTEM "Text
      boxes"), so font tiles over a bank-1 cell would read empty bank 1 —
      reuse the bank $73 entries 14-18 attr save/restore for such rooms and
      census every other overlay. Estimate when reopened: census 1 session,
      engine POC 1, editor 1. Original suggested first session: the full-game VRAM-bank-1
      census (below) before any engine change: in the field VRAM bank 1's tile area is EMPTY and no BG cell
      uses attribute bit 3 (6 rooms + the menu checked; battles / cutscenes /
      the monster screens NOT yet). A room could load a second 128-tile sheet
      there and pick it per cell with attr bit 3 — every tileset twice as big
      (imports, animations, fewer "tileset full"). Needs: a full-game census
      of VRAM bank 1 use (battle, menus, library, cutscenes, link), the sheet
      loader for bank 1, attr bit 3 through the attr emitters and the editor
      (renderer, slot map, import). *Accept:* a custom room drawing 200+
      distinct tiles, PyBoy + SameBoy, battles and menus from it intact.
- [x] **P3.3h — Borrow from your own rooms; two A-Z lists** — **built S171 r3, NOT yet
      user-tested** (user, starting a project — GreatLog = GreatTree + tiles of 3 imported
      tilesets: "Can I not borrow a custom room's tileset? … finding the whole process really
      cumbersome"; then "Borrow should show my custom rooms. Currently I dont see it. Also its an
      enormous giant unalphabetized list at least have 2 drop downs, 1 for custom 1 for
      vanilla"). Rooms tab → Tiles → Borrow: **Your room** (the project's rooms, A-Z, the room
      shown left out; a room's vocabulary + its tileset's My metatiles, page 2 included) and
      **Game room** (the game's rooms + the 16 gate themes, A-Z); one clears the other. Other
      tileset: click imports through `Document.import_metatile` (the whole source sheet, both
      pages); a tile your room animates with a game room's animation keeps moving; one of its
      own animated tiles comes in still (the status line says so). EDITOR_DESIGN §5.1 "S171 r3".
      Measured on the user's project: GreatTree ← Cities_FOUNT, 4 imports, graphics identical,
      the last ones spilled onto page 2. test_app `s171_borrow_custom`.
- [x] **P3.3i — Colour-true tiles: matched borrowing, PNG straight in, re-plan colours
      (re-roll), Draw with every row** — **built S171 r4, NOT yet user-tested** (user: "the
      palette for a room is fixed and if you import a sort of similar looking tileset the
      colours are fairly random and there is no way to re-roll the colour allocation or
      change it. Nor can you edit an individual tile … It's when I started pulling together
      diverse tilesets for the master room"; "Draw … doesnt allow all colours … just give me
      the current valid colours and I can work within that universe"; "It does NOT work well
      if you are ADDING it to an existing room … first make a new custom room, add a new
      tileset png, then import tiles from the secondary room"; "Now please … Do the whole
      thing"). NEW `editor2/core/recolour.py` (OKLab matching, the k-medoids row planner with
      locked rows and seeded re-rolls, the truth store `custom._editor.truth`, `Scope` +
      `apply_plan`, `import_true_metatile`), `editor2/app/rooms/replan_dialog.py`,
      `editor2/app/rooms/png_source.py`; Borrow → *Match colours* (default) / several at once /
      *A picture (PNG)…*; Palettes → *Re-plan colours… (re-roll)*; Draw → 16 colours, a
      quarter moves to the row of its colour. Measured on the user's project: GreatTree +
      8 Cities_FOUNT + 8 Mermaids Cave cells (all "rough" against GreatTree's rows) → plan 1
      92 % exact, error 0.36, applied, built (`047962c6…`, patched test build), the room in
      PyBoy = the editor's picture. EDITOR_DESIGN §5.1 "S171 r4"; test_app `s171_colour_true`.
- [x] **P3.3j — Parked metatiles: only tiles placed on screens hold slots** — **built S171
      r5, NOT yet user-tested** (user: "I added 38 metatiles and immediately get 'The tileset
      has no free walkable slot …' Does purging remove the tiles from a selection? Like there
      is a difference between having more than possible tiles AVAILABLE versus ACTUALLY HAVING
      THEM DOWN ON THE SCREEN"; "Yes please implement it"). NEW `editor2/core/parking.py`
      (`custom._editor.parked`): a parked metatile keeps its pictures, rows, walkable side and
      real colours but no slot; imports / Draw → new / Re-plan park the unplaced My metatiles
      when the sheet is full (`Document.NoFreeSlot` + `parking.evicting`); still full = the
      import itself is parked; the picker's *Parked* section (click = back into the tileset
      and the brush; right-click = delete); Tileset tab *Park unplaced (N)* / *Delete parked
      (N)* (were the two Purge buttons). Fixed on the way: `tile_draw.plan_new` reused a slot
      an earlier quarter had just taken. EDITOR_DESIGN §5.1 "S171 r5"; test_app `s171_parking`.
- [x] **P3.3k — Recolour without changing shapes; Draw undo; tiles in a row of your choice**
      — **built S171 r6, NOT yet user-tested** (user: "Why cant I undo 'draw' on cell? Also why
      does it just make a whole quarter a blank colour instead of filling in or doing pixel by
      pixel?"; "Where can I import a png into current tileset and fiddle with colours? I may
      want some tiles to be 1 colour and some other tiles to be a different (palette-compatible)
      colour"; "Yes I want everything … I will never want to change the actual structure, only
      RECOLOR ALL PIXELS THAT ARE EXACTLY THE SAME COLOUR. Only me clicking individual pixels
      should change STRUCTURE"). `recolour.quantize` one-to-one (a quarter's distinct colours
      onto distinct colour numbers, least error; merges only past 4 colours) — Borrow,
      pictures, Re-plan, unpark; Draw: a row change keeps colour numbers (r4 renumbered to the
      closest colours and could flatten a quarter), *row 0-3* / *swap a⇄b* tools, Redo, ⌘Z / ⌘⇧Z
      = strokes while a drawing is shown (`MainWindow._undo` asks `DrawTab.owns_undo`); Borrow
      → *colours: into the closest row / into row N* + *show as they will look here* (picker +
      picture cells); right-click → *Copy in row ▸ N* (same tiles, no slot; parked too); unpark
      keeps a quarter's row. EDITOR_DESIGN §5.1 "S171 r6"; test_app `s171_recolour`.
      **S171 r7** (user: "why does clicking on some pixels change that pixel and clicking on
      other pixels change the entire regions? … I click on black and it recolours other
      colours? Does it get identity from the original tile and not from current drawing
      window"; "Yes I want that"): painting never moves a quarter (own row only; a shared
      colour like black paints as its own; others refused + dimmed), right-click picks the
      pixel's own row, row changes only by the row buttons, palette edits reach the drawing
      (`DrawTab.set_rows`), *Recolour…* (a colour in the drawing → a swatch) replaces the six
      swap buttons. EDITOR_DESIGN §5.1 "S171 r7".
- [x] **P3.3l — Room-building aids: two bars, zoom, clean view, the Still tool, brush preview,
      where-used, Whole room, Reference** — **built S173, NOT yet user-tested** (user: "What is
      statue vs monument? … Move archive button and something else button to the side arrow
      and put eyedrops and walkability as button … Allow removal of grid (toggle) … 'De-animate'
      button … Allow zooming in … 1.5x and 2x. Maybe even 3x. Anything else you can suggest";
      after the audit: "No stop entirely … Make a new un-animated tile I can use. Do NOT count
      the previous animated tile as used … [own animations] yes … I want to choose a frame …
      Brush preview … Show where tile is used … Whole room view … Reference window - YES").
      The audit measured the cause: at 1,512 px the one tool bar hid everything after + NPC
      (Paint, Eyedrop, Walkability, the Grid toggle and the 1-6× zoom all existed behind »).
      Built: a tools row (Select / Paint / Eyedrop / Walkability / **Still** / + Door /
      + Examine / + NPC / **+ More** ▸ Statue · Monument · Archive, keys kept) and a view row
      (Grid / Palettes / Markers / Anim / **Clean** (or hold H) / ▶ Play / zoom − box + **Fit**,
      1-12× with 1.5× / 2.5× / pinch / **Whole room** / **Reference**), short state-row labels;
      the Still tool = `animate.cell_frames` (the game's handler + the room's own animations
      replayed together) → a frame chooser → `Document.make_still_tile` (a NEW metatile in still
      slots, the brush; no cell changes; the moving tile untouched); the brush drawn under the
      mouse; a picker metatile's cells outlined (+ counts); NEW `editor2/app/rooms/room_view.py`.
      Measured: `tools/walk_still.py` on the user's save (GreatLog screen 5, the sway, frame 4)
      9 / 9 — the still cell 1 picture over 1,200 frames, the moving one 8, every game picture
      one the editor offered; `--negative` 2 FAIL. test_app `s173_room_aids`.
      **S173 r2** (user: "I made the animation still but the play here button shows it still
      animating in-game"): r1 made the tile but changed no cell — the clicked cell now gets
      it (`place`); `walk_still.py --place` 8 / 8 on the user's project (the clicked cell 1
      picture, the tile it came from 8), `--negative` (r1: nothing placed) FAILS like the
      user's build.
      **S173 r3** (user: "Allow the editor to import them then, please, rather than fiddling
      with my project"): Animate → **Import frames from PNG…** (NEW `editor2/core/anim_import.py`
      + `anim_import_dialog.py`): a PNG strip onto the selected cells — palette rows planned
      (existing / new on free rows / own colour 1 only when needed), frame 1 as tiles (same wall
      side), the cells in My metatiles, the flip animation (speed 32 = the game's torches);
      `tools/walk_anim_import.py` 9 / 9 on the user's save, `--negative` 4 FAIL; test_app
      `s173_anim_import`. **r4:** see-through pixels (clear = the map, half-clear = light over it)
      — an overlay fits any wall (9 / 9 on bark it was never drawn on). EDITOR_DESIGN §5.1
      "As built S173", help 10_rooms / 15_animated_tiles / glossary. Byte-neutral for the ROM.
- [x] **P3.3m — Stamps: pictures on top of the tiles, baked by the build** — **built S174, NOT
      yet user-tested** (user, after the S173 torch art: "Allow me to 'stamp' these types of
      things (torches but there might be more in the future so we need this TYPE of image) on
      top of any tiles. This should automatically use the tiles behind to deal with
      transparency etc. I should be able to remove this stamp and put it elsewhere or copy and
      paste etc. When I remove it put the tiles back as before and don't create a million
      random crappy broken tiles … please allow me to set the colour of the halo"; conferred:
      "The palette budget needs to be respected and worked within … Nearest should be fine but
      warn … 16 pixel is fine … only that screen … Unlit option is fine"). A stamp is DATA,
      not paint: `custom.stamps[]` (the library: a project PNG, the frame size in cells, the
      speed) + `rooms[].stamps[]` (stamp, screen, top-left cell, lit, light colour); the room's
      tiles, layouts, colour grids, palettes and tileset files are never touched by placing,
      moving or removing one. The compiler bakes a COPY (`editor2/core/stamps.py`; per screen
      state a layout + colour grid of its own — copied only when shared; the S173 r4 see-through
      plan; rows existing / new free / nearest, warned; identical pieces reuse tiles and
      animated slots; one flip per placement). Editor: the Stamp tool (T: ghost under the mouse,
      click, drag, Del, ⌘C / ⌘V, right-click light on / off + colour), the Stamps rail page
      (Import PNG… / Rename / Remove / Speed / Show / the selected stamp's light + warnings);
      the canvas draws exactly what the bake will (`stamps.simulate`).
      Measured: `tools/walk_stamps.py` 12 / 12 on the user's project + save (the project
      unchanged by placing; editor picture == bake every frame; rows, tiles, frames, 32-frame
      steps, walls; removed = the very same ROM md5), `--negative` 6 FAIL; test_app
      `s174_stamps`. PROJECT_COMPILER §2.79, EDITOR_DESIGN §5.1 "As built S174". Byte-neutral
      for a project without stamps. **r2:** the colour rows a stamp needs are WRITTEN into the
      project's palette when it is placed (`stamps.claim`; recorded on the placement, named on
      the Palettes page, kept by Re-plan, protected from other stamps, usable by tiles, left
      when the stamp goes) — user: "populate the palette so that it reflects what the torches
      do".
- [x] **P3.3n — Screens: copy / paste a screen's art, Shift objects; JUMPING POINTS** — **built
      S175, NOT yet user-tested** (user: "On multi screen rooms I need the ability to copy-paste
      a whole room into a different screen. That way I can keep backups of the rooms I have …
      Jumping points. I want to be able to set in ui a jumping point like in GreatTree (where
      you step on the jumping steps) and set where it dumps you on the screen below";
      conferred: copy ONLY within the same multi-screen room, tiles + stamps ("sprites"),
      walkability with them, the target keeps its cutscenes / triggers / entries / doors /
      scripts; Shift objects ◀▶▲▼ "perfect"; no screen-grid insert / shift ("dont worry about
      inserting columns")). Audit (PyBoy, original ROM): a GreatTree jump = a STEP-ON trigger
      + the script `$D9E8 := 1, sound $55, walk_fast, npc_walk_y player +N px, wait_movement`
      (bank $0C GreatTree_Script18-20); the scroll starts only after the script ends and is the
      only clear of `$D9E8` (bank $06 `ScrollEndCommit`, re-sectioned + annotated this session)
      — a landing on the same screen = a soft lock, two screens down = odd controls, one
      screen down any row = works (ROOM_DATA_FORMAT "Jumping points"). Built:
      `editor2/core/jumps.py` (the Jump object `{"kind": "jump", x, y, land_y}`, lowered to
      exactly that trigger + script; errors / warnings), `editor2/core/screen_tools.py`
      (screen_visual / paste_screen_visual / shift_screen_objects with every arrival into the
      screen), the Rooms tab (+ More ▸ + Jump (J), J↓ / ↓J markers, JumpPanel with the screen
      below as a picker, Whole-room arrows; the mini-map menu + Copy screen / Paste here /
      Objects ◀▶▲▼, ⌘⇧C / ⌘⇧V). PROJECT_COMPILER §2.80, EDITOR_DESIGN §5.1 "As built S175",
      help 10 / 11 / glossary. *Accept (machine):* `tools/walk_jumps.py` on the user's
      project + save (GreatLog screen 1 (3,7) → screen 5 row 3, screen 5 (3,7) → screen 9 row 1):
      16 / 16; `--negative` FAILs; test_compiler `test_s175`; test_app `s175_jumps_screens`.
      *User accept:* place jumps in the editor and play them; bank a screen and paste it back;
      Shift objects after moving art. Not done (not asked): recognising the game's own jumps in
      Make editable copies of GreatTree as Jump objects (they stay raw step-on spots + scripts,
      which work).
- [x] **P3.3o — A screen's own song in a multi-screen room** — **built S175 r2 (+ r3: the picker's names, DWM2 / MIDI library songs, ▶ preview — built S175 r3, NOT yet user-tested), NOT yet
      user-tested** (user: "is it possible to have different pieces of music playing on
      different screens of a multi screen room" → "Yes make that now. Song only switches if a
      screen's song is new"). Measured first (PyBoy): the room's script 0 runs on room entry
      (the room's song still a pending request) and at every scroll (bank $06 sub-state [2]),
      NOT on CONTINUE (a script-only version CONTINUEd to the room's song). Built: bank $71
      `CustomRoomBGMResolve` asks the screen first (a `MusicRuleTable` row of kind $10 +
      screen; template re-pinned, `TEMPLATE_SIZE[$71]` 1367, example pin `72801bf5…`, patched)
      + `editor2/core/screen_music.py` (script 0's check at a scroll: the pending / playing
      song equal → nothing, else the request byte) + the Screen page's **music**. SOUND_SYSTEM
      §12, PROJECT_COMPILER §2.81, help 10 / 61 / glossary. *Accept (machine):*
      `tools/walk_screen_music.py` 25 / 25 on the user's project + save, `--negative` 12 FAIL;
      `census_music_resolve.py` 3,000 / 3,000 with screen songs; test_compiler
      `test_s175_music`; test_app `s175_screen_music`. *User accept:* give screens their own
      songs and walk between them (same song: no restart).
- [x] **P3.3p — A screen's own colours; the Draw panel rebuilt; the torch's round glow** —
      **built S176, NOT yet user-tested** (user: "it shows palette rows but wont let me change the
      row? But then I can 'recolor' and it randomly flips the colours? … make it fucking normal
      … fully intuitive"; "Why is stamp of torch cut off at the top?"; then "I WAS UNDER THE
      IMPRESSION PALETTE WAS FIRMLY FIXED FOR ALL ROOMS OF A MULTISTAGE ROOM! Please allow
      per-screen palette! … Make it explicit visually"; Apply: "Let me decide"). Measured first:
      a screen's own palette (`screens[k].palette`, in the schema since S94) was never SHOWN
      when the screen was walked onto — the scroll loads it into the buffer and pushes nothing.
      Built: the engine push (bank $06's five scroll call sites → bank $73 entries 23 / 24; a row
      at the scroll's start, or at its end when only the screen leaving draws with it; example
      pin `c8e2aede…`, patched); `editor2/core/screen_palettes.py`; the Palettes page's strip +
      *Give screen N its own colours* / *Use the room's colours again*, "not the room's" row
      marks, the clash warning, the mini-map strip + menu; `draw_tab.py` rebuilt (true-colour
      rows, quarter marks with hover preview, row tags, Pencil / Fill area / Replace colour /
      Pick, the one-click switch bar, `recolour.move_row`, one "Apply to" chooser, no scrolling);
      Stamps → *Replace picture…* (`stamps.replace_picture`, `hold_row`), the two torches as
      3×3 PNGs with the glow's cap. ROOM_DATA_FORMAT "A screen's own colours and the scroll",
      PROJECT_COMPILER §2.82, EDITOR_DESIGN "As built S176", help 10 / 13 / glossary. *Accept
      (machine):* `tools/walk_screen_palette.py` 15 / 15 on the user's project + save,
      `--negative` 5 FAIL; `walk_stamps.py` 13 / 13 with the 3×3 torch (on a screen and off its
      top edge); test_compiler `test_s176`; test_app `s176_colours_draw_stamps`. *User accept:*
      give a screen its own colours, change a row, draw a tile with it, walk in and out; the
      Draw panel on a real tile; Replace picture… with the two torches.
      *Not done (not asked):* a screen whose STATES differ in palette is shown per state as
      before (the strip names the state); a state change while standing on a screen is not
      part of this push (room entry and scrolls are).
- [x] **P3.3q — The Library's colours, a PODIUM that talks for an NPC, the tile budget of a
      big room** — **built S177 + r2, USER-VERIFIED 2026-11-13** ("Yep everything works") (user: "Visual glitches in library room.
      Why is monster palette wrong? Why does description have part of a tile in it?"; "The
      'podium' in the library below the librarian — can it proxy the NPC exactly?"; "Why project
      could not be built? … no free walkable tile left on room GreatLog's tileset … I thought a
      room could have 256 tiles at this point wtf?"; conferred → "1) yes 2) Yes that sounds
      great. 3) Yes please. If grandpa or other services require tiles … can we not have this
      drag down multi screen rooms but push this into their own subroutines on that screen
      only"). Measured first (PyBoy, the user's build + save, the original ROM's map $12):
      bank $77 `ScreenPush` re-wrote the attributes of the library's FULL screen on every push
      in a free-colour / page-2 room — the picture on palette 7 (the original: palette 4 =
      the monster's), and a letter whose slot number equalled the room tile under it ($C300)
      given the room's attribute back (VRAM bank 1: a page-2 floor tile in the description);
      the original's counter = an `$82` examine spot running `face_down 1` + the librarian's
      own script; GreatLog's 256 slots: split $50 (96 walkable), Grandpa's $38-$7F kept off
      all 16 screens (= every page-1 walkable slot), 31 of 42 walkable slots holding quarters
      that never decide walking, 85 unreleased GreatTree slots. Built: bank $77 template (the
      Library pushes tiles only; re-pinned, `TEMPLATE_SIZE[$77]` 3095, example pin `bdd3fb23…`,
      patched); NEW `editor2/core/podium.py` (`talks_for`, lowered last: the NPC's face op +
      a copy of its final script) + the Spot page's *talks for*; `services.screen_reservations`
      (a menu's slots kept on its own screen only; the entry script's room-wide; measured:
      Grandpa's menu writes 35 slots of $38-$7F and every one is back after it);
      `page2.pick_order` (the roomy side for the non-deciding quarters, `last`); NEW
      `editor2/core/tile_budget.py` (the breakdown in the "no free slot" words, **Repack**).
      Bank $12 `LibraryScreen`'s two state tables re-sectioned (both trees). ROOM_DATA_FORMAT
      "The game's menus draw into the room's tile slots" + "Interact entries", PROJECT_COMPILER
      §2.83, EDITOR_DESIGN "As built S177", help 13 / 20 / 67 / glossary. *Accept (machine):*
      `tools/walk_library.py --podium` 19 / 19 on the user's project + save (`--negative` FAILs
      the picture; the user's own 16:19 build FAILs 37 cells), `tools/walk_service_screens.py`
      6 / 6 (`--negative` FAILs the damage check), `walk_stamps.py` 13 / 13; test_compiler
      `test_s177`. *User accept:* the library's monster page in GreatLog (the picture in its
      colours, every letter clean); talk to the podium and to the librarian (the same first
      lines); the project builds with its torches; Tileset tab → Repack.
      **S177 r2** (the user on the S177 ROM: "glitch on screen when opening [the library] menu";
      "Monster grandpa … visual glitches when selecting monsters"; "The rest seems to work"):
      bank $77 entry 35 `LibraryOpenAttrs` + `PushRunIsMenu` (PROJECT_COMPILER §2.83 r2,
      ROOM_DATA_FORMAT "The Library's attributes" / "A menu letter with the room tile's
      number"); built S177 r2, user-verified 2026-11-13 — `walk_library.py` 19 / 19,
      `walk_service_screens.py` 7 / 7, both negatives FAIL.
- [x] **P3.3r — Move a group of cells ← → ↑ ↓ (rows, columns, any shape)** — **built S178, NOT yet
      user-tested** (user, importing DWM2 rips: "why does importing DWM2 pngs offset into half a room?" →
      "Could you add to the editor the ability to shift a group of tiles all at once, left right up and
      down? ideally rows, columns, but also custom selected shapes of multiple tiles."). Audited first: the
      rips are built of 10×9-cell DWM2 screens (every panel a multiple of 160×144), a DWM1 screen is 10×8;
      the Import art *spill* starts a DWM1 screen every 8 rows, so each DWM2 screen lands one row higher
      (KEY_LESSONS S178). Built: NEW `editor2/core/cell_shift.py` (`plan_shift`); the canvas's ⌘/Ctrl+click /
      drag free shapes, ⌘/Ctrl+A, Esc, the arrow keys (tiles + palettes, one undo step a press, the
      selection follows); the tools bar's **Move** menu (rows / columns / screen, *Wrap round*, the gap =
      the tiles pushed aside or the brush). Objects stay (Shift objects, P3.3n, moves them). Editor only,
      byte-neutral. EDITOR_DESIGN "As built S178", help `10_rooms.md`. *Accept (machine):*
      `editor2/tests/test_cell_shift.py` (2,048 random moves; the real canvas offscreen, exact undo).
      *User accept:* select a shape / a row / a column / the screen and move it with the arrows and the
      Move menu, both gap choices, wrap on and off, ⌘Z after each. *Not built:* a room-wide move that
      carries rows across screen edges (the DWM2 10×9 drift) — on request.
- [x] **P3.4 — Embedded PyBoy preview panel** [G-E] — **S132: ▶ Play here built, USER-CONFIRMED 2026-10-09 ("Rooms tab is fine") — was: NOT yet
      user-tested** (user: "Really need a 'play this room' with either flags + monsters
      imported from a save OR set manually or generated according to thresholds … Then you
      immediately enter room from editor"): the Rooms tab's ▶ Play here (F5) builds when
      needed and plays the room from the selected cell with a game state — new game, .sav,
      a story point of the game / of the project (sliders over the Balance timeline; the
      story state run by the game's own scripts, `editor2/core/story_state.py`, 39 / 39
      steps == PyBoy), or by hand — EDITOR_DESIGN §5.1 "As built S132". *Accept:* one
      click plays the room, ~5 s from the click to walking once the build's start state is
      cached (the user's project, this workspace; the Mac timing unmeasured). (EDITOR_DESIGN §7
      Tier 2): Build → cached post-boot savestate → warp to the room under
      edit → frames in a Qt widget with input. *Accept:* one click plays
      the room being edited, < 10 s from Build-done to walkable. **S118:** the
      cutscene Playback window IS this machinery for scenes (cached base state per
      build, warp, Qt blit, sound, keys, the game in a child process —
      `editor2/core/playback.py` / `playback_server.py`); "play this room" from the
      Rooms tab = a recipe with action `entry` and no scene — small once wanted.
      **S120 (mop-up, built, NOT yet user-tested):** Rooms inspector More ▾ → "▶ Play the
      game here (last build)" = `cutscenes.room_recipe` + `RoomOnly` in the Playback
      window (walkable at the clicked cell; the cached base state is reused). The < 10 s
      timing on the user's machine is unmeasured — the box stays open until they try it.
- [x] **P3.5a — Declarative room-state rules** — **DONE S97, USER-CONFIRMED
      2026-09-26** (user: "all of group B"; terms are AND-ed flag set/clear
      conditions — "Flag A set and Flag B set but C NOT set"). As built
      (PROJECT_COMPILER §2.13): ROOM-level ordered `state_rules` (first match
      wins, optional `screens`, trailing unconditional rule = "Otherwise"),
      bank $60 entry 8 `CustomStateRules` called from bank $17
      `CustomAttrCheck` FIRST (the attr/palette walk reads the counter before
      Entry 0 — measured; A/B proven) and from `CustomReadStep`; inspector
      rules group + "State shown when" line. Also the persistence fix: custom
      counters are transient, flags are saved. *Accept MET (machine half):*
      test_canvas v4 --rom — servant clone, flag clear/set selects layout +
      palette + NPC set, wiped counter re-selected, flag cleared + otherwise
      → state 0; example project's rank demo moved from the prelude to a rule
      (pin `6e97fd37…`, patched). *User half:* test ROM
      `DWM-S97-npc-rules-test.gbc` (fire out → save → reload → still out).
      **Split out (user OK'd S97): "a redirected door arrives in the chosen
      state" → P3.7** (exit rows have no spare byte; needs exit-path code).
- [x] **P3.5 — NPC inspector** — **DONE S97, USER-CONFIRMED 2026-09-26**:
      Add NPC here / drag to move / delete, sprite picker (S91 catalog),
      facing, the 13 MEASURED behaviours (bank $06 NPCBehaviourTable decoded +
      re-sectioned S97; ROOM_DATA_FORMAT "NPC behaviour types"), hidden bit,
      script binding + plain talk text, per-state presence checkboxes, walk
      path overlay, vanilla NPCs read-only in the same form. "Flag gating" =
      states + state rules (P3.5a). *Accept MET (machine half):* test_canvas
      v4 --rom — an NPC authored through the panel code path has the chosen
      sprite/type byte in RAM, the pace_x1 walker visits exactly x−1..x+1, the
      talker shows its GUI-authored text and turns to the player.
      Residuals: (a) how vanilla REVEALS a hidden (bit-6) entry — candidate
      `$0D` WriteNPCByte on field 0, unmeasured; (b) the named-flag pool is
      16 flags (EVENT_FLAGS safe range) — campaign scale needs the E3 SRAM
      flag schema; (c) walkers ignore walls (engine fact) — the editor warns
      but cannot prevent; (d) per-screen sprite-sheet VRAM budget is still a
      warning count, not a measured per-sheet meter (capacities residual);
      (e) scripts beyond plain talk are edited in P3.6/P3.8.
      **S97 round 2 (user test of r1; USER-CONFIRMED 2026-09-26):** text
      boxes stay cream in free-colour rooms (dialog + YES/NO box attrs, bank
      $73 entries 14-18, pin `ce24de8b…` patched); talk text authored per box
      with the ROM-font preview (the measured 16/18-cell, 2-line rules; the
      `boxes` form waits per box) — this delivers P3.6's preview/wrap/page
      core for PLAIN talk text; NPC section of its own, panels start folded;
      new-flag selection fixed. The NPC "sets flag X when talked to" option
      → built S98 (P3.7: talk scripts). *User half:* `DWM-S97-r2-textbox-test.gbc`.
- [x] **P3.6 — Dialogue editor**: WYSIWYG pages with ROM font tiles, live
      wrap/DTE/page-split, YES/NO branch wiring. (S97 r2 built the per-box
      editor + ROM-font preview for plain talk text — `talk_editor.py`;
      S98 added the YES/NO question + per-answer reply/flags/move for talk
      scripts (TalkDialog tabs); remaining: nested choices, DTE, $EB indented
      opener, names.) *Accept:* GUI-authored
      multi-page + choice dialogue renders in-game byte-exact to preview.
      **DONE S120 — built, PyBoy-verified on the user's save, NOT yet user-tested.**
      Measured first (TEXT_SYSTEM "Glyphs, speakers and voices (S120)"): the game has NO
      DTE — `$66-$71` are one-cell contractions ('s 't 'll …), now typed as `'s` etc.;
      `$EA`/`$EB` are the low / high VOICE (blip sound), not an indent; `$F6` = the hero's
      name, `$F9 00` after op `$3F` = the lead monster's name. As built: per-text Speaker
      (hero / a typed name / nobody) + Voice (low / high / silent) in every box editor
      (talk, YES/NO replies, conversations, cutscenes), Insert ▾ for {hero} / {lead} and the
      extra glyphs ([ ] - ~ / * ( ) + : … &), the speaker label counted in line 1's width;
      nested choices = conversation `ask` inside `ask` (measured on 3 paths).
      *Accept MET (machine half):* 4 boxes preview == game pixel-exact (dark pixels), nested
      YES/NO, voices by blip hook (TEXT_SYSTEM, PYBOY_DEBUGGING S120). *User half:*
      `DWM_S120_dialogue_gates_test.gbc` (Echo Parlor). ~~Residual: the hero-name budget
      (4 cells) is INFERRED~~ — MEASURED S120b (the naming screen takes ≤ 4 letters).
      **S120b (user: "change TERRY to MILLY as default, but leave otherwise as 4 letters
      … Romhack is about milayou"; built, PyBoy-verified, NOT yet user-tested):** the
      font's 4 default-name tiles drawn "MILLY" in `patches/bank_04f.asm` (TEXT_SYSTEM
      `$F6`); pin `97659a4a…` (patched, historical); test ROM `DWM_S120b_milly_test.gbc`.
      **S121: moved under the Milly hook** (region `milly_name_tiles`; hook off = TERRY, P3.16).
      **S150: the game's OWN texts too** — the Text tab (Phase F T-author, built S150): every text
      id and text table editable as markup with the game-font picture, any length.
- [x] **P3.7 — Triggers/exits editor + World graph v0** — **DONE S98;
      doors USER-CONFIRMED 2026-09-26 in the user's own project ("Works
      now", arrival "Its now fixed"); talk / flags / spots in game built,
      NOT yet user-tested** (user: "Let's finish room work" = group C;
      "mostly two-way but I want the option of having a one-way teleport …
      a separate, rare object"; "happy with state rules as long as they're
      flexible enough"; "I just need the flag system to work so I can make
      an NPC set a flag"). As built (EDITOR_DESIGN §5.1 "S98 additions",
      PROJECT_COMPILER §2.14, ROOM_DATA_FORMAT "Interact entries ≥$80"):
      (a) **DOOR objects** (S98 r2, the user's design) — + Door puts an
      unconnected, named door on the selected cell; double-click → name +
      connect it to another door object (your doors in any room, or any
      vanilla door) from a searchable list — no coordinates; links are
      two-way, re-linking frees the old partner, delete leaves the partner
      unconnected; drag to move, re-aim, per-state presence; arrival
      computed from the MEASURED rules (vanilla partner's own bytes first;
      else ON the partner door cell — S98 r2 user choice, arrival never
      re-fires; r1's "step out of the doorway" rows migrate on open);
      doors on an edge that scrolls are refused; vanilla double doors get `twin_of`
      redirect rows; (b) **one-way teleport** = a plain exit row (More ▾);
      (c) **examine spots** ($80-$83/$8F, facing nibble) and **step-on
      triggers** ($90) — the "$8F spawn point" was a misnomer (DOC_AUDIT
      S98); spots are emitted before NPCs (both engine scans stop at the
      first NPC entry — measured); (d) **talk scripts** — text, optional
      YES/NO, then/yes/no blocks: say something, turn flags on/off, move
      the player (`map_transition`) — lowered to ordinary ops; this is how
      an NPC sets a flag; (e) edge-vs-scroll validators (x=0/9, y=0 with a
      neighbour screen never fire; a bottom-row exit blocks walking down)
      and "exit arrives on a screen the room lacks" (error); (f) **World
      tab** — read-only graph (doors, one-way exits, redirects, script
      warps; optional whole vanilla world), double-click opens the room.
      Door-arrival STATE (S97 carry-over): closed by user decision — state
      rules keyed on a flag the talk/examine sets cover it; no exit-path
      code. *Accept MET (machine half):* test_canvas v5 --rom — a fresh
      project authored through the dialog code paths: door A(4,7) ↔ the
      GreatTree 2F Library door and door A(7,2) ↔ B (B's end dragged) both
      ways with the measured arrivals, examine spot answers only when faced
      from below and sets its flag, step trigger sets its flag, the YES/NO
      NPC's YES sets `lab_flag` and reloads A in state 1 (VRAM == state-1
      grid), one-way teleport lands as authored; world graph = 2 doors +
      exit + warp. Pin unchanged (`ce24de8b…`, patched). *User half:*
      `DWM-S98r3-doors-test.gbc` (patched, `72cd22fe…`) + the user's own
      project (doors confirmed). **Round 2/3 (user feedback):** the door is
      an OBJECT placed first and connected by double-click (no coordinate
      dialog); arrival ON the partner door at a whole-tile pixel position
      (the r1 "step out" half-cell arrival, and vanilla's own `$88`, were
      rejected by the user); doors on a scrolling edge refused / red D!;
      + Examine (X); tileset tools (own copies by default, split-down move,
      purge unused borrowed / own; Walk toggle = walkability mode). v5 now
      asserts pixel positions after every arrival.
      Residuals: (1) arrival on a vanilla-to-vanilla double door edits only
      the named twin set (the editor handles the vanilla twins it knows);
      (2) the World graph layout is not saved (deterministic re-layout);
      (3) script warps with computed targets are not drawn; (4) step-on
      triggers fire on WALK-on only (never on arrival by door/warp —
      measured, engine fact); (5) the named-flag pool is still 16 flags;
      (6) the split-down move's "moved wall tile still blocks" path is
      checked in the editor (screen pixel-identical) but was not exercised
      in PyBoy (the test room had no placed tile at the moved slot);
      (7) animated tiles → P3.3e (DONE S99).
- [x] **P3.7b — Gates tab** [G-F partial] — both parts built (S100 / S101-S122); split S100 (user OK'd: "Yes but
      give a sense of how much work"; estimate given: part 2 ≈ 3-4 sessions).
  - [x] **P3.7b part 1 — custom rooms on gate floors** — **DONE S100, built,
        PyBoy-verified on the user's save, NOT yet user-tested** (user
        decisions: most gate rooms are special-function/boss rooms without
        battles; "at most once per dive"; saving as vanilla — special rooms
        yes, random floors / boss rooms no; floor 1 stays the gate's; music:
        the gate's OR the room's; example = floors 2-3 at 50 %). As built
        (GATE_GENERATION §7.6, PROJECT_COMPILER §2.16, EDITOR_DESIGN §5.1b):
        `custom.gate_inserts[]` (gate, floors, chance, flag terms, once per
        dive) → bank $71 entry 4 `CustomGateInsert` from the rewritten bank $16
        `GateDecisionFork` (S41 POC removed; B preserved — the vanilla
        special-room test divides it, §3 corrected: floors 3, 6, 9 … only);
        gate rooms: `gate_arrival`, Stairs down rows, `can_save` (bank $07
        `SaveAllowCheck` same-size rewrite + entry 5 `CustomRoomFlags`),
        `encounters.follow_gate` (entry 1 $FF = no pin), music = gate's or
        own (no engine change — measured); dive state `wGateDiveGate/Mask`
        saved via SRAM $BFCA/B; Gates tab + inspector "Inside gates" + S↓ / G
        markers. Also S100: gate names fixed (two sources wrong), bank $06
        `FieldStateDispatch` + `MapTransitionMachine` re-sectioned (the
        218-row SkillLearnReqTable). Pin `7cd7257b…` (patched; r3 = free-colour descent transition fix + LZSS MAX_COPY 256; r2 `91202c74…` = example rule once per dive; prev `4f13d2af…` historical); template 395 B. r3 editor: Stairs down paints the vanilla well; "Inside gates (gate floor)" is its own Rooms-tab section.
        *Accept MET (machine half):* test_compiler S100 cases, test_canvas v7
        --rom, the demo ROM on the user's save (GATE_GENERATION §7.6).
        *User half:* `DWM-S100-gates-test-v2.gbc` (patched, `d29e34b2…`; v1 `398b1b5c…` historical).
        Residuals: (a) a served room reached by warp or door (not through the
        fork) behaves as an ordinary room — its Stairs down then drops the
        player into a floor of the last gate dived (validator warning); (b) the floor plan assumes flags do not change mid-dive (toggle:
        hold / do not hold); (c) music picker lists
        project songs + raw ids only (no vanilla song names yet — P3.13b).
  - [x] **P3.7b part 2 — gate settings, boss floor, entrances** (DONE S122, built, NOT yet user-tested; S101: boss floors built — see below; ≈3-4
        sessions, S100 estimate): (1) per-gate config rows — floor count,
        the three floor-type rows (shared between gates — the UI must say so),
        depth tier, monster-pool binding — as a compiler-owned bank-$16
        region (Layer A-lite, ~1 session); (2) a CUSTOM BOSS FLOOR — byte 4 of
        `GateFloorDataTable` = a custom mapID is one byte, but the boss flow
        (battle with a chosen EID, join/redirect pair = Set 2, gate cleared,
        the trip home, boss music, no saving via `can_save`) must first be
        traced from a vanilla boss room (1-2 sessions); (3) gate entrances +
        unlock triggers — which pedestal/exit leads to which gate id and what
        makes it appear (~1 session). *Accept:* a vanilla gate's floor count
        + pool edited, a custom boss room fought and cleared, all from the
        GUI, verified in PyBoy.
        **S101 (first half) — built, PyBoy-verified on the user's save, NOT
        yet user-tested** (user decisions: boss rooms are multiscreen custom
        rooms with NPCs / flags / conversation trees / optional exits; the
        event stays fight → optional join → the helper takes you away; the
        boss NPC is the monster's follower sprite; a weaker join version +
        always / sometimes / never; battles of 1-3; vanilla boss rooms
        reusable; a chosen custom room per gate as the destination; flags
        only where the user sets them; floor count for every gate; a fight
        on arrival; hand-made gates). As built (GATE_GENERATION §7.7,
        PROJECT_COMPILER §2.17/§2.18, ROOM_DATA_FORMAT "Monster NPCs",
        MONSTER_DATA "Project enemy rows", EDITOR_DESIGN §5.1b): (1) partly —
        floor count per gate (2-99) + `hand_made` via the compiler-owned
        `GateFloorDataTable` region; (2) DONE — boss = custom room (arrival
        cell) or `vanilla:$xx`, monster NPCs $F0-$F3 (`CustomMonsterCast`),
        `talk.steps` conversations (say / ask / if / set / clear / battle 1-3
        / helper / move / end, `on_arrival`), project enemies in bank $6B +
        `join_as` redirects, boss song on the floor before; Gates tab
        settings, Enemies dialog, Monsters picker, Conversation dialog. Pin
        `9c813041…` (patched). *Accept MET (machine half):* test_compiler
        S101 cases, test_canvas v8 --rom (GUI-authored boss floor played),
        the demo on the user's save (PROJECT_STATE S101). *User half:*
        `DWM_S101_boss_floors_test.gbc` (patched, `ec9cbc96…`) — USER-CONFIRMED
        2026-09-27 ("everything works as intended") apart from the helper
        (sprite + facing) → r2 `DWM_S101r2_warubou_test.gbc` (patched,
        `2934c12a…`), NOT yet user-tested.
        **Still open in part 2:** private floor-type rows per gate (bytes 0-2
        are shared today — the compiler copies the vanilla row), ~~per-gate
        monster pools / floor bands (user: "then edit bands … dont care
        when"), per-room encounters inside dives~~ (DONE S114, P3.13a), ~~more than 32 gates~~
        (DONE S115, ARC NG / NG1), ~~gate
        entrances + unlock triggers~~ (DONE S117, NG2), ~~the maze look in the editor (the game's
        own tileset / palette — S120: a picture per floor type beside the picker, captured
        in PyBoy, `extracted/gate_floor_types/`; the full painted maze is still open)~~
        (DONE S122 — see below: the floors are random, so the editor got the MODEL and the
        themes as room tilesets, not a preview; user: "are they not random? How is
        previewing them helpful").
        **S120 (built, PyBoy-verified, NOT yet user-tested):** the three floor-type rows +
        depth (item tier) per gate (`maze_row` / `special_row` / `contents_row` / `depth`,
        GATE_GENERATION §7.8, PROJECT_COMPILER §2.17) — Gates tab "Maze floors" group;
        the rows stay SHARED between gates (the vanilla rows are picked, not copied — the
        tab says so). Measured residuals: (i) after a battle
        started by TALKING to a monster NPC the NPC is not redrawn until the
        screen reloads (slot active, cast intact — trace the post-battle
        sprite-sheet reload; an arrival fight keeps it); (ii) in a 2-3 enemy
        battle the join candidate is the last enemy knocked out (vanilla
        `$DD61`); (iii) CLOSED r2 — the helper (Warubou $39 by default)
        lands LEFT of the player at run time and faces them (user r2: "faces
        THE WRONG WAY … lands left of player? Ideally always"); if that cell
        is the talked-to monster's own cell (player talking from its right)
        the helper overlaps it — the monster is not drawn after the battle
        anyway (residual i). **S120: (i) NOT reproducible** — three scenarios on the
        user's save (talk → win, talk → join, arrival fight) all redrew the NPC
        (ROOM_DATA_FORMAT "Monster NPCs"); closed unless the user sees it again.
        *Carry-overs from S100 r3:* (a) CLOSED — the user passed r3 at S101
        start ("1) yes passed"); (b) and (c) still open. Original list: (a) user test of r3 —
        the Crystal Well test ROM (`5295a028…` patched: cream wipe + cream
        load screen from an own-colour-1 room), "Stairs down here" painting
        the well, the "Inside gates (gate floor)" section; (b) NOT measured:
        NORMAL door transitions (bank $06 `MapTransitionMachine` states
        $00-$06) out of an own-colour-1 room — they also fade to the buffer's
        colour 1 (KEY_LESSONS S100 r3 "Colour 1 … descent transition"), so
        the same own-colour fade is likely there; PyBoy a door exit from an
        imported room, fix like entry 20 if confirmed; (c) the PNG-imported
        rooms authored before S100 r3 must be REBUILT (LZSS MAX_COPY fix) —
        any whose sheet had 17+ leading empty slots drew shifted in-game.
        **S122: (b) MEASURED and REFUTED** (PyBoy, the user's save): a door exit from the
        free-colour-1 Cities_FOUNT room and from the Temptation boss room both fade to white
        (248,248,248) and fade in normally — no own-colour fade on doors (DOC_AUDIT S122).
        **S122 — part 2 finished (user: "P3.7b part 2" + "can I currently use gate themes for
        custom room build? … I would love to use them for custom rooms as an option for
        tileset, properly coloured" + "Obviously with the option of starting with gate
        tiles/palettes then borrowing additional tiles elsewhere" + "include carve trace";
        built S122, PyBoy-verified, NOT yet user-tested):** (1) **gate themes as room
        tilesets** — New room → *Or a gate theme* (16 themes in their own colours),
        Change tileset → *A gate theme* (+ its colours), the maze's own metatiles + stairs in
        the picker, *Maze screen…* (the 254 maze screens by open sides / pattern floors),
        themes in the Borrow list and borrowing INTO a theme room (`$40-$7F` free; a
        "release unused vocabulary?" prompt when the side is full) (GATE_GENERATION §7.10,
        PROJECT_COMPILER §2.35, help `12_gate_themes.md`); PyBoy: 4 / 4 theme screens == the
        editor preview tile for tile, and the demo walk (below) 3 / 3 screens; (2) **the carve
        trace** (Phase 2C boxes above); (3) **maze size 3-15** validated (Encounters tab
        range + build error); (4) NG2 residual (a) fixed (the win tails, ARC NG below).
        Residuals: theme rooms do not animate and their damage floors do no damage (the game
        hurts only on maze floors) — both by design, in the help; the per-gate floor-type rows
        stay shared (S120 decision).
- [x] **S101 r3/r4 user round (built, NOT yet user-tested):** helper text
      moved to the top of the helper editor ("Warubou says something
      first"); helper *at the Castle* = nothing / priest heal / a gate's
      King speech (castle-arrival codes decoded, GATE_GENERATION §7.7);
      World tab wheel zoom + drag pan + Fit / + / −.
- [x] **audit_mapid_range re-adjudication — DONE S120 (byte-neutral):** twelve sites
      adjudicated (eleven CP_UNSIGNED, `BattleBGMResolve#2` BOUNDED = a second $7F
      feature cap), four stale verdict keys found (renamed labels) and the tool now
      fails on a stale key; selftest PASS (clean 58 / patched 82) and the tool is in
      verify_integrity check 5 (CROSSBANK_ROOMS "S120 burn-down"). The list below
      (S118) named the wrong sites. Original box: (found S118, open since S117): `python3
      tools/audit_mapid_range.py --selftest` FAILS — 11 wMapID loads in the S117 shop code
      (bank $09 `ShopBuyStockFill` / `ShopSellPrice` in both trees, the bank $76 / $77
      templates) are NEEDS_REVIEW and the pins (clean 58 / patched band) are stale. Read each
      site (full byte vs < $70 assumption, CROSSBANK_ROOMS audit section), add the verdicts
      and pins, then put the tool in verify_integrity's SELFTEST_TOOLS so it cannot drift
      again. Small; annotation-class (DOC_AUDIT S118). S119 adds one more site to
      adjudicate: the bank $60 template's `CutPatchRoute` (`ld a,[wMapID] / cp
      CUSTOM_ROOM_START` — CP_UNSIGNED, the GateAwareDispatch rule).
- [x] **P3.H — Editor Help tab — the S101 r3 "to build out" list BUILT S167 (built S167, NOT yet user-tested; user: "a glossary, a '?' button per section, screenshots — I want this"): the Glossary (`95_glossary.md`, ≈ 80 terms linked), a round "?" on the tab bar / every sub-tab bar / the Rooms page column / 47 dialogs + F1 (`editor2/app/context_help.py`), links between topics + headings, "◀ Back to <tab>", 22 tab pictures (`tools/help_screenshots.py`), a Families topic (EDITOR_DESIGN §5.11). The topics still grow with every delivery (SESSION_PROTOCOL wrap-up 7).** (user S101 r2: "The editor needs a help
      tab … needs lookup"; "a) needs to be built out and b) always kept up
      to date as editor progresses"). **Wired S101 r3:** Help tab (topic list,
      search, Markdown topics in `editor2/help/`, Help → Editor help F1),
      10 first topics (start, rooms/states/rules, NPCs/monsters/spots/doors,
      flags, conversations, enemies, gates, boss floors step by step, build,
      limits); `_revision.md` stamp enforced by test_app (SESSION_PROTOCOL
      wrap-up item 7). **To build out:** Import art, Make animated, tileset
      tools, doors / teleports / World tab, palettes, talk dialog details,
      screenshots or small diagrams per topic, context help (a "?" on each
      section / dialog opening its topic), a glossary. Never "done" — it
      grows with every editor feature. **S122:** new topic `12_gate_themes.md` (themes,
      Maze screen…, borrowing, how a gate floor is built) + Rooms / Encounters / Gates /
      Limits updated (user: "Help tab also should be updated"). **S123** (user: "make sure
      help is FULLY up to date with everything"): new topics `65_worlds.md`, `11_doors.md`
      (doors, teleports, step-on triggers, stairs, game doors into your rooms, the World tab
      graph), `13_tilesets.md` (tilesets, metatiles, the metatile editor, the slot budget,
      Change tileset, BG palettes), `14_import_art.md` (the Import art tab, step by step);
      every topic updated for worlds / NPC colour / Make boss / Vanish / the swirl colour.
      Still open: screenshots / diagrams, context "?" help per section, a glossary.
- [x] **P3.8 — Cutscene storyboard + playback** [G-H] — **CROSSED OFF by the user at the
      S122 start ("Cutscenes you can cross off"); the residuals below stay as notes.** **S118 user direction:** "Reading
      in, displaying and playing back all existing cutscenes in all relevant rooms … the
      intro … Cutscene playback window … Include skipping text boxes as an option ·
      Cutscene editor where you can encode your own cutscenes, using appear/disappear/move
      npcs, use existing npcs" → on the audit: playback in the real game "if I dont have to
      navigate to cut-scene in-game"; start state "might depend on cut scene"; text auto
      with a manual toggle; sound yes; vanilla scenes are changed by CLONING the room
      ("Probably always clone room"). Split: **part A** (read / show / play) S118,
      **part B** (the editor) next, **part C** (vanilla in-place override) DROPPED.
      - [x] **Part A — built S118, NOT yet user-tested** (EDITOR_DESIGN §5.1d,
        BANK04_SCRIPT_ENGINE "Script opcodes as measured (S118)"): the 102 opcodes named /
        decoded (`editor2/core/script_ops.py`; bank $04 handlers labelled both trees,
        byte-perfect; `$24`/`$61` arity 0 → 1), the movement programs measured, every
        vanilla scene (519) + the project's (`editor2/core/cutscenes.py`), the Cutscenes tab
        (Chains / Your rooms / Game rooms, storyboard, recorded pictures), the Playback
        window (PyBoy in a child process — `editor2/core/playback_server.py`; set up
        without navigating: flags / RAM / quiet entry script / warp / the game's own talk /
        examine / step-on; auto text + YES/NO + D-pad, sound, keys); the intro chain
        (bedtime → Warubou → the dresser → tree tunnel → Starry Shrine → GreatTree with the
        old man → Castle) plays from the dresser on its own. *Accept MET (machine half):*
        `tools/census_cutscenes.py` — 519 scenes, 514 reached, 0 hung, the position model
        3,887 / 3,909 checks exact (BANK04 "Playing a scene"; S118b: 516, 3,989 / 3,998); test_app plays the intro and
        survives a killed game. *User half:* play the intro + a few rooms' scenes on the
        Mac (pyboy installed).
        Residuals: (a) 3 scenes not reached + 9 model misses (BANK04 "Census S118b");
        (b) ~~`$24`/`$61` tile patches in a CLONED room still read bank $0F's tables~~ —
        measured + fixed S119 (part d); (c) the recorded pictures are the
        last frame of each resting step (non-yielding steps share a picture); (d) project
        scenes play from the last build (build first).
      - [x] **S118b round (user's first look, built, NOT yet user-tested):** (1) "the
        wrong NPC jumps down" (GreatTree "Oh boy! This looks dangerous!") — the room state
        is now chosen from where the game writes it + an NPC-count / sibling-test rule
        (BANK04 "Room state (S118b)"; census `missing_npcs` 14 → 1); in the user's CLONED
        GreatTree the old man still jumped — a clone kept its own state counters, which
        the vanilla scripts never write (fixed S118c, below); (2) talks listed as cutscenes — the filter now means "someone
        moves" (218 of 519); (3) "nothing happens" — the Old Man Gate Room's step-on scene
        sends him where he already stands (the game does the same; the header says so);
        (4) ▶ Play scene / ▶ From this step; (5) editing = part B. Also: the fly programs
        per `$D8E3`/`$D8E4` measured (`script_ops.FLY`), NPC-slot RAM writes modelled —
        census 3,989 / 3,998 exact, 516 reached.
      - [x] **S118c — copies follow the game's room state** (user: "Yeah obviously";
        built, NOT yet user-tested): `step_counter.vanilla` (PROJECT_COMPILER §2.6
        "S118c"), Make editable writes it, existing copies migrated on open, Rooms →
        *Follow the game's room state*; PyBoy on the user's project: the copied
        GreatTree's screen 0 follows `$D92D` (state 2 = the cliff man only). Also
        **step-by-step**: Playback **Step ▸▸ / ◂ Step back** (the dispatch hook in the
        game process stops after the frame that runs the next step) and one recorded
        picture PER STEP (turns included; the arrow keys step through the storyboard).
      - [x] **S118d (user: the "Arena Rooms" scene reset the game; scene clicks did nothing —
        the S118b files were missing; "Are you sure you tested this stuff?"):** entry scenes
        reached through another script's room change are set up as that script leaves the
        game (`entry_caller`, 45 scenes); resets detected (census `reset`, the Playback
        log); test_app opens every 7th scene of the tree; deliveries are cumulative.
        Census: 516 reached, 0 hung, 0 resets, 0 empty-slot steps, 3,994 / 3,998.
      - [x] **S118e (user: the intro's Milayou / Terry in the wrong positions; "mute preview
        pyboy player GLOBALLY in the menu"):** the bedtime scene plays from a real new game;
        boss rooms use the gate table's arrival; walk-only screens are walked into (Warubou);
        View → Mute game playback (⌘⇧M), overriding every window (BANK04 "Where the player
        starts", KEY_LESSONS S118e).
      - [x] **S118f (user: "Some of these steps are uninterpretable … I want everything
        interpretable"):** every step in words — `editor2/core/ram_names.py` (room states,
        the decoded script variables, NPC slot fields), flags (`Catalogue.flag_desc`),
        rooms / items / monsters / skills / music / screen types / tile patches; test_app:
        no game-script step left as a bare address (BANK04 "Script variables").
      - [x] **S118g (user: "why are random things named Warubou? … ARE YOU NOT TAKING THIS
        INFO FROM GAME?"):** NPC names only from their own dialogue's speaker; room headers
        show how the game enters the room (exit tables + scripts); the hero's name; the
        naming-screen step corrected to "the hero's name" (KEY_LESSONS S118g).
      - [x] **Part B — the cutscene editor — built S119, NOT yet user-tested** (user S119:
        "Should be specific NPCs. Design should be visual … operates by tile … Custom
        cutscenes should be previewable. Everything should be in tiles" + "1) Step list
        plus room picture of course. Plus appear/disappear NPCs … 2) ALways in tiles …
        3) Enter room, talking npc, enter room + specific flag is ON, etc. 4) … All
        romhack scenes will be custom. 5) Yes of course 6) ALL FOUR 7) Yes"). As built
        (PROJECT_COMPILER §2.33, EDITOR_DESIGN §5.1d "As built S119", BANK04_SCRIPT_ENGINE
        "Writing scenes (S119)"): `custom.rooms[].cutscenes[]` with named actors
        (`actor` on NPC entries) and cast members (hidden, one NPC number in every state),
        25 step kinds in tiles (walk / face / appear / disappear / the game's movement
        programs / fly in-off / texts / YES-NO / flag tests / waits / music / sounds /
        shake / fade / flash / followers / give item-monster / change tiles / battle /
        warp / end), triggers entry / talk / examine / step-on + flags ON / OFF + plays
        once; one compiler pass = the ops AND the editor's model; the editor (step tree,
        the room as a stage with every actor in its facing — sprites captured from the
        game —, arrows, drag-to-walk, right-click actions, the step form, ▶ Preview from
        the model, ▶ Play in the game = build + the Playback window). *Accept MET (machine
        half):* test_compiler `test_cutscenes_s119`, test_app `s119_cutscene_editor`, PyBoy
        on the user's save: the demo "Stage Hall" (PROJECT_STATE S119) — four scenes through
        the real door, every end position == the model. *User half:* the test ROM + the
        editor on the Mac. **S119b (user 2026-10-04 19:23: "Why cant I select npc in a
        custom room when creating new cutscene? Want to select npc in Cities_FOUNT"; built,
        NOT yet user-tested):** the talk list held only NAMED NPCs (their shopkeeper had
        none) — every "talking to" / "Who" / "toward" list and the New cutscene dialog now
        list the screen's NPCs without a name too; picking one names it in the same undo
        step (`Shopkeeper` for a shop NPC, else `NPC n`; `cutscene_doc.unnamed_npcs` /
        `npc_token` / `resolve_tokens`). PyBoy on their project: a once-only talk scene on
        the Cities_FOUNT shopkeeper plays (texts + hop), the second talk opens his shop.
        Then (user 20:04: a walk's Who → an unnamed NPC → "Segmentation fault: 11" on the
        Mac): form edits rebuilt the form inside the sending combo's signal → deferred to
        the event loop (EDITOR_DESIGN §5.1d "S119b crash fix"). Then (user 20:43: "Why is
        text box so slow to type in?"): 1.1 s per key (a whole-project commit + every tab
        reloading + the box rebuilt, cursor reset) → texts stored on a pause / focus-out,
        forms kept when unchanged, the tabs' refreshes narrowed: 4 ms per key
        (EDITOR_DESIGN §5.1d "S119b typing"). Residual: one ~0.4 s commit per pause (the
        whole-project undo snapshot + the Rooms tab refill — every editor tab pays it).
        Then (user 21:15): the build log copyable + a build-error dialog; cutscene texts in
        the conversations' in-game box editor; the cut-off Cutscenes help (a raw `<…>`);
        every step / field explained on hover (EDITOR_DESIGN §5.1d "S119b — the user's
        four"). Then (user 22:44, the editor crashed at open): a cutscene error no longer
        fails `Project()` — the build's validation reports it (PROJECT_COMPILER §2.33).
        Residuals: (a) a talk scene cannot know which side the player talks from — his
        walks are the exact `$10`/`$11` (the scene waits for them); (b) the preview is the
        model (linear moves, a generic arc for programs; exact = Play in the game); (c) a
        cast member / tile change lasts until the room loads again (lasting = state
        rules); (d) helper exits / conversations stay in the Conversation dialog (a scene
        cannot use the `helper` step); (e) the YES/NO box opens on NO, as in the game
        (PyBoy: the cursor starts at NO). The Playback auto-answer reads only the game's
        banks to spot a question, so the editor now passes a project script's
        questions with Play / the step pictures (`questions_of`: texts followed by the
        `$C83C` test — measured on the demo: YES chosen, trick flag set).
      - [x] **Part c — editing a copied room's game scripts — built S119, NOT yet
        user-tested:** Edit / Insert / Delete step on the storyboard of a copy's own op
        scripts (`OpDialog`, any opcode + its doc, a live sentence); mapping checked on the
        user's GreatTree copy (506 / 506 steps).
      - [x] **Part d — tile patches (`$24` / `$61`) in custom rooms and copies — built S119,
        NOT yet user-tested:** residual (b) of part A measured (a copy drew nothing) and
        fixed: bank $04 same-size redirect → bank $60 entries 9 / 10, `patch_data`, clone
        migration, the *Change tiles* step. Pin `d19259a1…` (patched; historical since S120b).
      Earlier plan text (S101): symbolic stepper
      over ops, blocking keyframes on canvas, virtual flag/inventory
      branch walking; playback via P3.4. **S101 user direction (12:36):
      "Our cutscene editor can then edit or extend king's cutscenes etc."**
      — scope includes VANILLA cutscenes: the Castle arrival chain
      ($0C:$4804, one King speech per `$D9E3` code, the `$490A` priest path —
      GATE_GENERATION §7.7) as the first editable / extendable example (a
      custom speech code for a custom gate = one more chain entry + its
      branch; vanilla branches edited in place like any script). The S101
      conversation steps (`talk.steps`) are the natural storyboard model. *Accept:* the S70 demo quest's
      entry cutscene is legible & editable in the storyboard; an edit
      round-trips through compile_script and plays.
- [x] **P3.9 — Layer A-lite gamedata backend** [G-D] — **built S103,
      USER-CONFIRMED 2026-09-30 ("Rom - all correct", the demo test ROM)**
      (user 2026-09-29: "lets do 3.9"). As built
      (PROJECT_COMPILER §2.20, EDITOR_DESIGN §6.2): sparse `gamedata` —
      `monsters`, `enemies` (EIDs 0-486), `encounters` (pool format fully
      decoded: rate / group chances / slot chances / EIDs / MAX COUNT / maze
      size — DATA_STRUCTURES), `skills` (mp, learn ≤ $D9, record),
      `exp_curves`, `growth_curves`, `breeding.family` / `.special` (B5 logic
      ported), `boss_joins` — twelve same-size compiler regions (new hand patch
      `patches/bank_013.asm`); vanilla base = `extracted/gamedata_vanilla.json`
      (`tools/extract_gamedata.py`, verify check 5). Coherence: library recipe
      TEXT regenerated in place (bank $4D block re-sectioned, both trees), library
      tabs regrouped from the family bytes, Set 2 / 3 warnings; a pool that can
      freeze the 2nd / 3rd draw is refused (measured). The pre-S103 hand edits
      moved into the example project's `gamedata`; pin `0d60486e…` →
      `5d1dbc5f…` (patched; the only byte change = the example's 4 recipe
      strings now match its B4 recipes). The old tool emit paths are retired.
      *Accept MET (machine half):* empty gamedata == ROM per table
      (test_compiler + `--rom` vs the original ROM), test_compiler 227 `--rom`,
      test_app `--rom` (GUI build == pin), test_canvas `--rom` PASS; **PyBoy on
      the user's save** (their project + the example's gamedata + demo edits):
      the Gate of Beginning battle row = the edited EID 2 bytes, exp 500 split
      167 × 3, the Slime joins; HealMore shows USE MP 1 (5 before); Snaily's
      encyclopedia page shows the edited recipe; the Dragon tab lists 26 (Slime
      moved), the Slime tab 20. *User half:* `DWM_S103_gamedata_test.gbc`.
      Residuals: (a) the GUI (P3.10-P3.13); (b) names / descriptions (text
      tables), growth-curve reuse warnings, the enemy-side power bands of S76
      (profile_check / audit_threat run on a built ROM) are not compiler
      checks yet; (c) record +4 (`mp_byte`) reader not traced; (d) pool +1
      unread by the pool readers — confirm nothing else reads it; (e) ~~new
      species (Phase N, G3) still live in `extracted/new_species.json` +
      bank_06a / the hand EID-518 row~~ — DONE S105 (`custom.species`).
- [x] **P3.9b — Purge the proof-of-concept CONTENT from the hand overlay;
      keep every MECHANISM** — **built S105, USER-CONFIRMED 2026-09-30 ("Confirm all three appear as expected")** (user
      2026-09-30 16:21: "Yes let's clean all this stuff it wont make it into
      real romhack except for mechanics, other than custom skills which need to
      fire without pre-existing custom rooms"). As built (PROJECT_COMPILER
      §2.21/§2.22, PROJECT_STATE S105): (1) new species = `custom.species`
      (`ns_*` regions + compiler-owned bank $7E; empty = the original ROM
      bytes; the example carries Gorbunok byte-identically, its wild row now a
      project enemy); (2) custom skills kept — Anchor's dialogs are built into
      every build (`editor2/core/skill_scripts.json`, script type $FF), which
      also fixes a MEASURED soft-lock when Anchor was cast in a project without
      room $71; (3) ??? icon — done S104; (4) bank $16 entries 693/803 vanilla
      again; (5) the example project stays the compiler's test fixture (user
      16:21); + found by the S105 ROM diff: the S21 Dracky → Clam battle sprite
      (`patches/bank_036.asm`, deleted) and the ChopClown / Grendal follower
      attr bytes the S34 layout write had overwritten ($11:$413F). *Accept MET
      (machine half):* test_compiler --rom "blank project -> <site> == original
      ROM bytes" for all 21 sites + the per-table S103 checks; every mechanism
      test green (test_app / test_canvas --rom); PyBoy on the user's save:
      Anchor's 4 dialogs, ChopClown / Grendal OAM, Dracky battle, Gorbunok
      follower OAM unchanged (example). *User half:* `DWM_S105_purge_test.gbc`.
      Residuals: new-species capacity 1 (G3 below — raised to 19 the same
      session, `DWM_S105_G3_user.gbc` / `_demo.gbc` supersede the purge ROM);
      the NPC-monster thumbnail
      census (`extracted/monster_npc_sprites.json`) still holds the pre-S105
      example's Gorbunok row (the picker ignores ids >= 224 from it). (Original
      item follows.) (user 2026-09-30: "patches are POC trash … Please
      do not include any patches in the editor, they are all trash (in terms
      of custom monsters, custom rooms, etc. The mechanisms are obviously
      vital)"). Goal: a project with no content builds a game whose DATA is
      vanilla; every fork / hook / reader stays and reads project data (empty
      by default). S103 audit (read-only) of what still leaks from
      `patches/` into EVERY project's build:
      (1) **Gorbunok (new species 224)** — info row (bank $6A, build_new_species),
      EID-518 row (bank $14 tail), name + 4-char short name (bank $41,
      `LoadModeBaseRedirect` table), detail text / recipe line (bank $4D
      `HighLine2Ptrs` / `HighMode0Ptrs` / `GorbunokRecipeLine`),
      `FamilyRecipeResolve` entry (bank $16), battle art `$7E01` + palette
      (`HighBattlePal`, bank $17), follower art / layout / attr in the 8
      contexts (G1), the library tab (via `extracted/new_species.json`) — full
      site list: MONSTER_DATA "Species-indexed table overshoot registry". The
      forks stay; their data becomes project-driven (P3.10 new-species wizard /
      G3 fold) with an empty default. (2) ~~The 10 custom skills~~ — **NOT
      content to purge** (user 2026-09-30: "Custom skills absolutely stay!!
      They are NOT random trash, they were carefully designed for new
      romhack. All data related to them must also be in editor.") → P3.11c.
      The one project-specific leak inside them — Anchor hardcodes map $71 +
      the example's script indices in bank $72 — becomes project data there.
      (3) ~~The ??? family icon~~ — DONE S104 (P3.10a: ??? glyph vanilla
      again, Spirit on $1A). (4) The dead bank-$16 special
      table still carries the S12 mirror (entries 693 / 803) — restore to
      vanilla. (5) The example project (compiler regression fixture) carries
      POC rooms + gamedata (incl. Gorbunok references) — decide with the user:
      keep as a test fixture only, or replace. *Accept:* the user's project
      builds with vanilla data everywhere except what it authors (per-table
      ROM compare like S103's, extended to names / text / art / skill tables);
      every mechanism's test still passes.
- [x] **P3.10a — Spirit: the 11th family as a first-class family** — **built
      S104 (r1-r5), USER-CONFIRMED 2026-09-30** (test ROM = the user's project + a demo
      overlay: Healer / Spooky / Shadow / MadSpirit in Spirit, [Spirit × Dragon]
      → MadSpirit, [Dragon × Spirit] → Spooky). Engine: new bank $6D FAMILY
      SYSTEMS (icon gfx, text group, default name, SpiritIconStream) behind
      same-size forks in banks $01 / $0A / $04 / $09; `$FA` = Spirit in the
      bank-$16 family scan; ??? glyph restored, Spirit glyph $1A; bank $07
      "unknown parent" icon id 10 → 11 (a B9 regression found here). Editor:
      `"Spirit"` in monster families + matchers, library token, `"AnyFamily"`
      refused. PyBoy measurements: BREEDING_SYSTEM "Spirit — the 11th family
      (S104)". **S104 r2** (user 14:35: "Ghost whisp is the best BY FAR, use
      that. 2) Doesnt matter. Just make option in editor."; r1 test ROM
      passed except the Library door, which the user's own project
      redirects): icon = mock-up B ghost wisp; `gamedata.families`
      (`<family>.dialogue` voice A-D for ANY family, `spirit.names`) as
      compiler regions; the editor's new **Families** tab (members, move / add
      a monster, dialogue voice, Spirit names; one undo step each). Built,
      NOT yet user-tested. **S104 r3:** the reported Spirit-library freeze
      was an FX1 (S71) library-buffer bug on EVERY tab (writer $C0D8, readers
      wMonList) — fixed in bank $12. **S104 r4:** the reported save wipe /
      glitchy top row was an FX1 (S71) snapshot-restore bug (stale tile
      bytes broke the checksum after saving on a different screen) — fixed
      in bank $73 (KEY_LESSONS S104 r4); USER-CONFIRMED 2026-09-30. **S104
      r5:** display order Spirit before ??? (library tabs + editor), no
      family renumbering. (Original item follows.) (user
      2026-09-30: "I still want the FAMILY, but for now no monsters assigned.
      As I add new monsters, change existing ones, etc - I want to be able to
      assign to families. Then that propagates to breeding etc. … would be nice
      to have a new sprite for the spirit family"). Default: no monster in
      Spirit (vanilla + `gamedata.monsters[].family = 10` already assigns;
      the library has an 11th tab since B9). S103 audit of what is missing:
      (1) **its own icon** — today Spirit borrows font byte $19 = the vanilla
      ??? glyph (overwritten); byte $1A was blanked by the menu at runtime
      (BREEDING_SYSTEM "Family icons") → find a fill-immune font slot, new art
      from the user; (2) **breeding family code** — family 10 → code $F0+10 =
      $FA, which the FAMILY-table scan (bank $16 `jr_016_461a`, `cp $fa`) treats
      as the mate-side "any family" wildcard (zero vanilla data uses; the bank
      $69 special scanner has no wildcard) → repurpose $FA as Spirit (same-size
      edit of the wildcard test) and teach the editor's matchers "Spirit";
      (3) **family dialogue** — `FamilyTextPtrTable` ($04:$60F4) has 10
      entries: a family-10 monster reads the next bytes as its text group
      (garbage) → fork (bank $04 admits no inserts); (4) the library recipe
      token for Spirit (`<icon>family`) and the status / detail family line;
      (5) editor: family pickers show 11 families (P3.10). *Accept:* a monster
      moved to Spirit shows the Spirit icon in the library tab, status and
      detail pages, talks with its own text group at the farm, and a Spirit ×
      X recipe breeds in PyBoy.
- [x] **P3.10 — Monsters tab** — **split S106 (user 2026-10-01 on the audit:
      "Yeah that seems fine")** into part 1 species data (DONE S106, below),
      part 2 art of the ORIGINAL species, part 3 renames / descriptions (all three
      built; part 3 S108, test ROM USER-CONFIRMED 2026-10-01).
  - [x] **P3.10 part 1 — species data, enemy rows, new species from sprite
        sheets** — **built S106; test ROM r2 USER-CONFIRMED 2026-10-01 ("Ok
        perfect, this fixed it"); the tab + gate insertion USER-CONFIRMED 2026-10-01 15:16 on the
        Mac ("Can confirm inserting enemy works perfectly")** (user: "Here I will give
        you spritesheets for followers and monsters — either build them in or
        make a reader that can import them. Happy to adjust squares on top
        manually."). As built (EDITOR_DESIGN §5.2 "As built S106", PROJECT_STATE
        S106): the tab (Species / Where you meet it / Name & art), the sheet
        reader + dialog (`editor2/core/sheet_import.py`, draggable boxes, live
        game-exact preview, colour choice), one species source + renderer
        (`monsters.py`, `sprite_render.py`; NPC picker thumbnails of new species).
        Found + fixed: the LZ decoder (since S22), the bank-$11 follower attr
        extraction, the resistance wording. *Accept MET (machine half):*
        test_compiler --rom 431 (reader == the S34/S35 Gorbunok boxes + art,
        renderer == the PyBoy census, decoder == the manifest), test_app --rom
        (tab edits, sheet species created + undone), PyBoy on the user's save
        (battle art of 3 sheet species, a join, walking art in VRAM, the edited
        Slime row joining at Lv 20). *User half:* `DWM_S106_monsters_demo.gbc`
        → r2 `DWM_S106r2_monsters_demo.gbc` (4-colour poses) USER-CONFIRMED;
        the tab on the user's Mac confirmed (r3). **S106 r3:** "Put the selected row
        in a gate…" + "New enemy row for this monster" (gate wild lists from
        the tab; the full Encounters tab stays P3.13). Residuals: (a) the reader packs the 4
        layout-0 frames (down-b / up-b = mirrors) and walks like Armorpion —
        ((a2) S106 r2: battle poses use 4 colours — black, the cream that is
        ALSO the backdrop, 2 free; a sheet pose with more colours merges them
        into the nearest — a per-pose "which colours merge" control is open)
        other donors need their own tile order; (b) poses over 48 × 48 are
        shrunk (crop by tightening the box); (c) the sheets are not committed
        (ripped art; the user keeps them, projects copy what they use);
        (d) AI weights are plain numbers — the explainer + simulator preview is
        P3.15 (user OK'd; S130: the Balance tab's what-if — EDITOR_DESIGN §5.9); (e) a
        species' natural skills are learned on level-up, so the in-game check of a
        natural-skill edit needs a level-up — S130 CORRECTION: a joining monster DOES
        bring skills: its enemy row's 4 (measured 962/962, `tools/census_raising.py`,
        MONSTER_DATA "Raising a monster (S130)"); the natural queue is what level-ups add.
  - [x] **P3.10 part 2 — art of the ORIGINAL species** — **split S107; 2a + 2b + 2c
        USER-CONFIRMED 2026-10-01** (user
        2026-10-01 15:52: "lets start with 2a and see how we go"; "I probably WONT
        edit more than 50 monsters"; 215-220 "ARE NOT MONSTERS … DO NOT MESS WITH
        THEM beyond giving the ability to change their moves and stats" → Iron
        Rule 8).
    - [x] **2a — re-art an original monster from a sprite sheet** — **built S107,
          USER-CONFIRMED 2026-10-01** ("great job, can confirm"; test ROM
          `DWM_S107_art_demo.gbc`, patched `bdc408a8…`) with one note: a re-arted
          monster's library parent icon stood STILL where vanilla MOVES (layout 0
          = pure mirror, no bob — fixed by 2b's layout choice). As built (PROJECT_COMPILER §2.23, MONSTER_DATA "New art for
          ORIGINAL species", EDITOR_DESIGN §5.2 "As built S107"): `gamedata.art`
          (0-214) → regions over the ROM0 battle gfx table, the $17 battle
          palettes, the EIGHT walking gfx-ID copies (identical rows, all written),
          the bank $10 / $11 layout + attr tables (new walking art → the bank's own
          layout 0: Dragon `$10:$4E33` / Armorpion `$11:$4184`) + compiler-owned art
          banks $7F/$7C/$7A (49,149 B; 50 re-arted monsters fit, test-proven).
          Annotation (Iron Rule 6): the 7 misassembled walking tables and bank
          $10's layout / attr tables re-sectioned in both trees
          (`tools/resection_monster_art_tables.py`), the patched battle table head
          ported from the clean tree; pin unchanged `f22f56e1…` (patched). Editor:
          Name & art page for originals (sheet dialog mode `original`, colours-only
          edits, back to original, art meter). *Accept MET (machine half):*
          test_compiler --rom 507 (empty == ROM per region, the eight copies at
          their sym addresses, gfx-IDs resolve), test_app (dialog → art → undo),
          PyBoy on the user's save (followers' VRAM + OAM palettes, menu / INFO /
          library poses, a lineage parent icon (bank $12 copy), a wild re-arted
          Slime in battle + joining, a colours-only Dracky). *User half:* the demo
          ROM. Residuals: (a) a picture whose 2bpp bytes use all 256 values cannot
          be stored (no run-marker escape in the format) — the dialog says so
          (`sheet_import.literal_stream`); (b) the art files of a reset monster
          stay in `assets/art/` (like a removed species' files).
    - [x] **2b — walking LAYOUTS** — **built S107, USER-CONFIRMED 2026-10-01 17:26**
          ("Can confirm everything works correctly"; test ROM
          `DWM_S107b_walk_layouts_demo.gbc`, patched `f5bf7c12…`; pin
          `9740c1c9…`). As built (PROJECT_COMPILER §2.23 "Walking layouts",
          MONSTER_DATA "Walking layouts as project data", EDITOR_DESIGN §5.2):
          `editor2/core/walk_layouts.py` — a packer that fits the sheet's six
          frames to any of the 155 layouts (incl. the tile-sharing ones; exact for
          all 44 original monsters whose layout fits the 16×16 frame) and ranks
          all 155 by differing pixels; `follower.layout` in `gamedata.art` and
          `custom.species`; layouts the follower bank lacks are copied into its
          zero tail (`lay_copies_10` 1,405 B / `lay_copies_11` 1,634 B; only the
          frames the bank lacks, median 63 / 80 B); new species walk with ANY
          layout (bank $11 engine: `FollowerLayoutBase11` + `NewFollowerL1Table`;
          the S105 donor write is gone). Sheet dialog: "Walk style" list (best fit
          preselected, px off, "its own" / "copied into bank $xx"), the sheet's own
          frames walking beside the game's. *Accept MET (machine half):*
          test_compiler --rom 532 (ROM-decoded layouts through every level-1
          entry, MiniSM83 runs the new routine), test_app (picker), PyBoy on the
          user's save (the MadPlant parent icon on the Healer page now alternates
          two poses; Slime in bank $10 copy, Klamutra in a bank $11 copy: every
          follower OAM sample == its layout frames, all eight facings). *User
          half:* the demo ROM. Residual: the S24 "4-direction picker over the 155"
          is the dialog's list + live preview (layouts are always packed from a
          sheet — choosing a layout for the ORIGINAL art cannot work, the art is
          packed for its own).
    - [x] **2c — family-icon editor (G-P)** — **built S107, USER-CONFIRMED 2026-10-01 18:37 ("Great, can confirm works")**
          (test ROM `DWM_S107c_family_icons_demo.gbc`, patched `a4bbceaf…`; pin
          `77ccdab8…`). As built (BREEDING_SYSTEM "Family icons as project data",
          PROJECT_COMPILER §2.20 `families.<f>.icon`, EDITOR_DESIGN §5.2a):
          `gamedata.families.<f>.icon` (8 × 8, shades 0-3) → the font glyph
          (`gd_family_icons`, bank $4F) AND the gfx stream (`gd_family_icon_streams`,
          bank $2E — NEW hand patch; `gd_spirit_icon_stream`, bank $6D); Families
          tab: pixel editor (left paints, right picks), PNG import, previews in the
          INFO-page and continue-box colours (measured), back to original. Found +
          fixed: two unclamped saved-party icon tables S104 missed ($07:$62AB =
          the JOURNAL screen, $0A:$6013) — a saved Spirit party member stalled the
          JOURNAL (PyBoy); same-size forks to bank $6D FamilyIconGfxFromE; tables
          re-sectioned in both trees. *Accept MET (machine half):* test_compiler
          --rom 544, test_app (editor), PyBoy (continue box, field status bar, INFO
          page show the demo's heart / star; JOURNAL with a Spirit member shows the
          wisp, stub calls of both routines return). *User half:* MET (the demo ROM).
          (The white-vs-cream background defect of G-P is RESOLVED — user S106 r2
          "background colour is perfect".)
    - [x] **2d — art past the three art banks (all 215 originals)** — **built S170; ROM half
          user-tested S170 r2 ("Great everything works"; the farm's monster NPCs — plain NPC
          ids $3A-$4C, ROM0 `$2ADF` — keep their original art, "which is GREAT!")** (user S169: "Next session is more than 58 original art"; S170: "expand
          the monster graphics", compression OK, one-by-one re-art — no batch tool; the 8 shared
          walking palettes "not an issue"). As built (PROJECT_COMPILER §2.77, MONSTER_DATA "S170
          — all 215 can be re-arted", EDITOR_DESIGN §5.2 "As built S170"): past $7F / $7C / $7A the
          art spills into banks $80+ (the LAST ext kind), every stream stored compressed
          (`art.pack`, ≈ 31 % smaller; the game's own unpack speed, measured); no engine change
          (every reader → `DecompressTileLayout`, any bank — measured). *Accept (machine half):*
          test_compiler `test_s170` + `--rom`, test_app `s170_art_space`, `tools/walk_art.py`
          47 / 47 on the user's save (negative 25 FAIL). *User half:* `DWM-S170-mirror-test.gbc`
          (patched) — every monster mirrored / its walking colours swapped. Residual (S107 2a's
          (a)) now only for a picture whose compressed AND literal forms both fail (all 256 byte
          patterns and no copy covers the marker) — the dialog's plain message stands.
  - [x] **P3.10 part 3 — renaming original species + descriptions** — **built S108,
        test ROM r2 USER-CONFIRMED 2026-10-01 21:07 ("COnfirrmed")** (user 2026-10-01 19:03 on the audit: "need to be able to
        rename everything"; default nickname "1-4 like new species"; "pull all dialogue
        so I can inspect"; "Ok to regenerate, fix typo"). As built (PROJECT_COMPILER
        §2.24, TEXT_SYSTEM "Monster text blocks (S108)" / "Text id resolution (measured
        S108)", EDITOR_DESIGN §5.2 "As built S108"): `gamedata.monster_text` (0-214:
        name 1-9, nickname 1-4, description 1-3 × 18 cells) → regions over the three
        contiguous blocks (names $41:$5B1F, nicknames $41:$69F2 = mode 7, descriptions
        $4D:$53D3), first-fit with labels unchanged; overflow → the new-species text
        extents / `gd_monster_desc_extra`; recipe lines naming a renamed monster
        regenerated; `custom.species[].description` (own text). Editor: Monsters tab
        "Name and library text" (game-font preview, back to original, "Texts that name
        it…"), Dialogue tab (every text: 2,560 measured text ids + the text tables;
        search, per-monster mentions, export). Found + fixed: the join naming prefill
        is mode 7 (`FamilyCodePtrTable` renamed `MonsterNickPtrTable`); text ids use 8
        overflow banks; `text_id_map.json` matched the game for 62 of 2,061 ids
        (rebuilt from the measured `dialogue.json`; 6,520 script-bank previews + bank
        $47 id comments refreshed); bank $4D descriptions re-sectioned (both trees).
        *Accept MET (machine half):* test_compiler --rom 575 (no edits == ROM per
        block, labels == clean tree, round trips, spills, refusals, the built ROM's
        mode 5 / 7 / 1 tables lead to the authored text), test_app (tab fields →
        project, Dialogue tab filtered by old + new name, undo), PyBoy on the user's
        save (INFO pages, battle messages, the naming prefill "GOOB", text-engine stub
        calls for every edited species + Akubar's regenerated recipe line). *User
        half:* `DWM_S108r2_rename_demo.gbc` (r2: the demo raises the wild Slime to 50 % and
        lifts the user's Library-door redirect; PyBoy drove the real library screen —
        renamed list entries, Goober's description, Akubar's "Grendel" parents).
        Residuals: (b) the egg-hatching
        naming screen was not measured (whether it pre-fills the default nickname
        like a join — bank $09 `FuncFld9_621f` keys on $C8F4 / $C8F5); (c) dialogue stays read-only until P3.6 (literal names in it keep the
        old name — the Dialogue tab lists them); (d) battle-message control codes
        ($4C engine: $ED / $FC / $EC / $F2) are shown raw in the Dialogue tab.
  Original box text follows. (needs P3.9): stats/growth/ai_weights/
      learnset forms + battle-sprite and follower pickers over the GFX
      stack; new-species wizard hooks Phase N (G3 fold folded here or
      ticked separately). *Accept:* a vanilla species stat+sprite edit and
      a follower reassignment authored in GUI, verified in PyBoy.
      **S101 requirement (user: "What happens to your monster lists when we
      start adding custom monsters, changing existing monster sprites/names,
      etc?"):** today every species list in the editor (NPC picker Monsters
      tab, Enemies dialog species, battle-step names, canvas thumbnails)
      reads VANILLA data — names from `extracted/monsters_full.json` (+ the
      new-species file), thumbnails from the ROM census
      `extracted/monster_npc_sprites/`, safe-id limits hard-coded (216 blank,
      217-223 refused). When P3.9/P3.10 land, (1) one project-level
      `species()` source (project gamedata over vanilla) feeds all lists and
      the compiler's monster-NPC / enemy checks; (2) thumbnails are rendered
      from the PROJECT's follower art (the same bank $10/$11 layout + attr
      data the game uses) instead of the vanilla census, or the census tool
      is re-run on the project build and cached in the project; (3) the
      safe-id rule becomes "has real follower art" per project, not a fixed
      range; (4) enemies / NPCs referring to a species follow renames by id.
- [x] **P3.10b — Arena editor** [G-L] (E1→E2 wiring, promoted from
      Phase E) — **built S109, test ROM USER-CONFIRMED 2026-10-01 22:57 ("Can confirm")** (test ROM
      `DWM_S109_arena_demo.gbc`). User scope (S109 audit): its own tab; the
      masters' sprites + the class entry fees in scope; teams of 1-2 monsters
      wanted; bracket shape fixed; no prizes ("Only flags progression"); text
      read-only; the victory cascade read-only (the flags session's).
      **As built:** `gamedata.arena.<G..S|StarryNight|King>` (`fee`,
      `matches.<m>.master` / `.size`) → regions `gd_arena_masters_04/_50`,
      `gd_arena_fees`, `gd_arena_team_sizes`; NEW bank $6E `ArenaTeamFixup`
      (same-size tails of `ArenaBattleSetup` / `LoadArenaEnemyStats`;
      `$DA02` + hidden display entries for teams of 1 / 2); the team members
      are the enemy rows (EID $E0 + 9·class + 3·match + slot, the King
      481-483) edited in place; Arena tab after Dialogue (PROJECT_COMPILER
      §2.25, SIDEQUEST_MAP "Arena authoring as built — S109", EDITOR_DESIGN
      §5.2b). *Accept:* met — the demo project authored through the GUI
      document model builds `3653b29d…` (patched) == the PyBoy-verified demo
      (Starry Night 1 / 2 / 3 fought and won in turn, a monster master
      drawn, the King with 2, fee 20 charged). Residuals: (a) the arena text
      (announcer, masters' words, class names) is P3.6's; (b) the victory
      cascade / `$CAB4` is the flags item's (P3.14); (c) a new species with id
      239 cannot be a master and is not drawn before its fight (draw id
      239 + $10 = $FF = "nothing"; refused as master, warned in a team);
      (d) the King fights one match, so only its match 1 is offered (its
      size-table rows 2-3 are unused).
      Original box text: tiers×matches×slots grid over enemy-stats rows 224-304 +
      Monster Grandpa's match 481-483 (stats/skills/ai_weights per enemy via Layer A-lite);
      victory cascade shown read-only. Bracket-shape constants = expert
      knob only. *Accept:* one arena match's team re-authored in GUI and
      fought as-authored in PyBoy.
- [x] **P3.11 — Skills tab** — **built S110, test ROM `DWM_S110_skills_test.gbc`
      USER-CONFIRMED 2026-10-02 09:09 ("Excellent work. Give me editor files").** User scope (S110 audit): "Start with vanilla skills
      and add custom skills if there is scope and context" (custom → P3.11c,
      not done); names + SKIL texts in scope; target mode editable; the
      poorly-understood record fields shown with hover hints + the Help tab,
      editable where genuinely useful (→ a full reader census decoded every
      byte / bit, BATTLE_SKILL_SYSTEM §7); "looks / sounds like skill X"
      offered; battle items (176-212) shown read-only (an Items tab edits
      them later); the announce line read-only.
      **As built:** `gamedata.skills.<0-221>` gains `name` (1-9) /
      `description` (1-3 × 18) / `looks_like` (a donor id 0-221) next to
      `mp` / `learn` / `record`; `mp` now writes BOTH copies (the field
      table `$07` u16 AND record +4, the one the battle charges) — except
      Farewell / MegaMagic ("ALL") and the field-only StepGuard / MapMagic.
      Regions `gd_skill_names` ($41), `gd_skill_desc` / `gd_skill_desc_ptrs`
      / `gd_skill_desc_extra` ($56, bank re-sectioned), `gd_present_proxy_5f`
      (`StockPresentTable`, `GetPresentId` reads it for ids < $DE) and
      `gd_present_proxy_55` (NEW hand patch `patches/bank_055.asm`:
      `SfxPresentId` + `StockSfxTable` at the one SFX-table reader $55:$4061).
      Skills tab with sections (text, MP + learning, power, targets, AI,
      behaviour flags, looks, who has it) (PROJECT_COMPILER §2.26,
      EDITOR_DESIGN §5.3 "As built S110"). *Accept (re-scoped to vanilla
      skills by the user):* met — the demo authored through the GUI document
      model builds `ed8222b2…` (patched) == the PyBoy-verified demo on the
      user's save (Zap → "Spark": SKIL menu name + text + 1 MP, "Slib casts
      Spark!" with Bang's look, 78/77/78 to 3 foes; MetalCut aimed at all foes
      hits all 3; HealMore → "Cure" heals 200 for 1 MP). Residuals: (a) the
      custom skills ($DE-$E9) = P3.11c; (b) the announce line (bank $58
      `AnnounceTemplateTable`) read-only until P3.6; (c) items = an Items tab
      (P3.13); (d) a look made for the other side shows nothing (measured:
      Heal with Bang's look — no explosion on the party side) — warned, not
      refused; (e) record bits nobody reads (+0, +1 low nibble, +7 b2, +8 b3,
      +9 b6/b7) shown greyed; (f) NEW animations composed from existing frames (→ P3.11e, built S112)
      (user S110 question: "if I wanted spark to be the first frames of a
      skill") — not built; needs first the Iron-Rule-6 re-section of the
      frame tables ($5C/$5D/$5E $4071+) and the bank $5F per-skill tables
      (blocked by the $5F map-script boundaries, BATTLE_SKILL_SYSTEM §11.5),
      then a PyBoy trace of the frame timing and of where an animation's
      tiles come from (the `$c9` tile base); frames reuse only the tiles
      their own bank's animation has loaded.
      Original box text: the S74 knob surface as forms with the
      invariant validators (MP pair sync, budgets, table existence).
      **S100 hazard:** `SkillLearnReqTable` has 218 rows ($00-$D9); learn
      reqs for ids $DA-$DD are bank $06 `FieldStateDispatch` code — never
      offer them (build_skill_tables.py refuses such an emission; the tab
      greys them).
      *Accept:* a custom skill's damage tier + description edited in GUI,
      verified in battle in PyBoy.
- [x] **P3.11c — The custom skills are PROJECT DATA** — **built S111, test ROM
      `DWM_S111_custom_skills_test.gbc` USER-CONFIRMED 2026-10-02 15:08 ("Looks good")** (user S111: "start with
      vanilla [the 10 built-ins] … dont feel prohibited from diving into [P3.11d]";
      "Are current skill elementals editable? If not, add that. Also consider quake
      elemental damage"; "fix" [the sound overshoot]; schema "reasonable and
      consistent"). **As built:** `gamedata.skills.<224-233>` edits the built-ins' data
      (name, SKIL text, MP — refused where code spends it —, learn row or not learnable,
      AI / record fields — not the power words —, looks, sounds, element, own announce
      line or a stock one, Tame meters, Quake power, the Quake / Mourn banners, Anchor's
      dialogs); 222-223 retired (refused). 19 compiler regions in banks
      $07/$41/$4C/$54/$55/$56/$58/$5F/$72, the built-in baseline
      `editor2/core/custom_skills.json` read once from the S110 pin; with no edits the
      bytes are the S110 ones (test). Element override for EVERY skill (stock + custom,
      incl. Quake: `CustomElemTail52`) — BATTLE_SKILL_SYSTEM §15.3; the `{skill}`
      insert and the SFX overshoot fixed (§13.9). PROJECT_COMPILER §2.27, EDITOR_DESIGN
      §5.3 "As built S111". *Accept:* the user's project re-expresses the 10 skills
      byte-identically (the regions == the S110 bytes; its build changes only by the
      engine) — met; Quake MP edited in the GUI lands in project.json (test_app) and an MP
      edit compiles into CustomMPCostTable + record +4 (test_compiler, `MPPtrFromId` run
      from the ROM) and Tremor → "Rumble" (MP 8, Explosion, own line, power 60-80) works in
      PyBoy on the user's save — met; user-confirmed on the test ROM.
      **S111b (user 15:20 "Fix it now"; built, test ROM USER-CONFIRMED 2026-10-03 00:19 ("Tested, works")):** the
      built-ins' fixed RATIOS are editable too (MagicBurn burn / damage per MP, Tame damage
      of ATK, Anchor MP charge, Quake allies' share, Mourn bonus per fallen ally; bank $72
      `CustomRatioTable` + `ScaleHL72`), defaults PyBoy-identical; fixed: the AI cast
      MagicBurn / Tame at its own side (target rows). Open: MagicBurn spending again per
      foe (as since S49) — user's call.
      Original box text (S105): the one
      project-content dependency is gone — Anchor's 4 dialog scripts + texts
      are the compiler's built-in `editor2/core/skill_scripts.json`, script
      type $FF, in every build; making them EDITABLE is part of this item)
      (user 2026-09-30:
      "Custom skills absolutely stay!! … All data related to them must also
      be in editor."). Today the custom skills ($DE Scorch / $DF Smite — the
      S45 masquerade pair —, and $E0-$E9: MagicBurn, Tame ×3, Anchor, Tremor,
      Quake ×3, Mourn; confirm the full list with the user) live as hand bytes in banks
      $06/$07/$14/$41/$4C/$52-$58/$5F/$72 (BATTLE_SKILL_SYSTEM §13-14);
      `gamedata.skills` covers only ids 0-221. Scope: a `custom.skills`
      section (or `gamedata.skills` ids $E0+) owning every DATA row the
      custom skills use — 19-byte records, names (bank $41), descriptions
      (bank $56), MP / learn / announce rows, the battle-message pool
      strings, Anchor's map + script indices — emitted as compiler regions
      at the same addresses (byte-identical for today's set, pinned), while
      the bespoke handlers stay hand code (mechanism). Editor: a Skills tab
      page listing vanilla + custom skills with the same fields. *Accept:*
      the user's project re-expresses the 10 skills byte-identically; one
      field edit (e.g. Quake MP) changes the right byte and works in PyBoy.
- [x] **P3.11d — NEW custom skills from existing ones** (user S111: "New custom skills
      should also be able to be added from a) further sessions with you and b) from
      mix/matching existing skills and fiddling with their animations. These will be
      damage skills without new logic") — **built S111, test ROM USER-CONFIRMED
      2026-10-02 15:08.**
      `gamedata.skills.<234-254>` = 21 slots; `base` = the stock skill whose effect runs
      (bank $72 `FarSkillFork` → `CustomBaseTable`), everything else the skill's own:
      name, text, MP, learn row (prereqs any skill), power, targets, AI fields, looks
      (any of the 222 animations), sounds (any of the 222), element, announce. Bases =
      the 114 stock skills MEASURED to behave the same under a new id
      (`extracted/skill_clone_census.json`); 41 refused until traced (BATTLE_SKILL_SYSTEM
      §13.9 — heals, physical specials, status breaths / dances, summons, stances).
      Skills tab **New skill…** / **Delete**. Way (a) — a new handler from a future
      session — = a bespoke handler in bank $72 like the built-ins, then data here.
      *Accept:* Thunder (Zap's effect, Bang's look + sounds, own power) and FrostBite
      (Scorching's effect, IceStorm's look, IceBreath element) cast by the party and by
      enemies in PyBoy on the user's save, FrostBite learnt at a real level-up and shown
      in the SKIL menu (name, MP, text) — met; user-confirmed. Residuals: (a) the 41 differing bases (trace why, fork per
      case); (b) NEW animations composed from existing frames → **P3.11e (built S112)**;
      "fiddling with animations" is today looks + sounds from different skills.
- [x] **P3.11e — Skill ANIMATION editing — DONE S112, test ROM USER-CONFIRMED 2026-10-02 18:29 ("Fantastic, everything checks out")** (user 2026-10-02 15:08, after the S111
      sign-off: "Yeah, make sure that's next"; origin: S110 "if I wanted spark to be the
      first frames of a skill", S111 "mix/matching existing skills and fiddling with
      their animations"). Goal: a skill's animation built from existing frames (e.g. the
      first frames of one skill, then another's), frame order / timing editable, for
      stock and custom skills. **Groundwork first (Iron Rule 6 + measurement):** (1)
      re-section the animation frame tables of banks $5C/$5D/$5E (`$4071+`, today mgbdis
      code over data) and the bank $5F per-skill selection tables ($56ED / $57D5 /
      $58DD / $59C3 / $5AA9 / routine table $58BD — interleaved with map-script
      boundaries, BATTLE_SKILL_SYSTEM §11.5) into labelled data, both trees, byte-perfect;
      (2) decode the `$da81` command stream (§13.2) per renderer; (3) PyBoy trace of frame
      timing and of where an animation's tiles come from (the `$c9` tile base — a frame
      can only use tiles its own animation loaded); then (4) the data model + compiler
      regions + a Skills-tab animation editor with preview. *Accept:* a new animation
      (Spark's first frames + another skill's tail) authored in the GUI plays in PyBoy on
      the user's save without stalls, cast by the party and by enemies.
      **S112 (built; PROJECT_COMPILER §2.28, BATTLE_SKILL_SYSTEM §11.9, EDITOR_DESIGN §5.3
      "As built S112").** User choices: new slots only ($2D-$4C, ≤ 32; the stock 45
      untouched), mashups of stock frames + tiles (≤ 4 sources, ≤ 128 tiles), per skill
      animation + motion / screen effect / nothing, sides as vanilla, the editor preview
      with sound as the test bench, one session. Groundwork done: (1) re-section of banks
      $5C/$5D/$5E/$5F/$02/$50/$5A/$5B/$17/$00 (`tools/resection_battle_anims.py`, both
      trees, byte-perfect; the §11.5 "map-script" blocker was a wrong premise — bank $0F's labels); (2) the `$da81` byte
      IS the animation number, the timelines live in bank $02 row $60 (§11.9); (3) the
      tile / palette / shade path measured (shade on SCREEN: [1,2,0,3] order, identity $D2);
      census of all 45 in the developers' viewer (mode 5) = the decoded model frame by
      frame. (4) banks $6F (engine + frames) / $70 (sheets), forks in ROM0 / $02 / $50 /
      $5F, compiler emitters + regions, the Animations tab + Skills → Animation, help.
      *Accept:* met in PyBoy on the user's save — Spark storm (Zap's opening + bolt, then
      Bang's burst) on Zap and Frost slash (TwinSlash's cut + IceStorm's shards) on MetalCut,
      authored through the editor model (the GUI path is test_app's), party casts on 1 and
      3 foes, an enemy's HealMore on itself showing a new animation (S112 demo build), enemy
      Zap → party nothing; no stalls (14 cases); census $2D / $2E = model. Test ROM
      `DWM_S112_animations_test.gbc` — USER-CONFIRMED 2026-10-02 18:29 ("Fantastic, everything checks out"). Residuals: new tile art
      (user: later); the projectile "go back" op ($FE 4) is not authorable; frames are
      whole stock frames (no per-sprite editing).
- [ ] **P3.11b — AI ban-list (OPTIONAL)** [G-N]: measure the clean
      knows-it-never-casts-it mechanism (option-list filter in the AI
      build path; per-actor or per-skill ban table in a patch bank),
      then the per-boss checkbox UI. *Accept:* a boss with HealAll
      learned NEVER casts it across a scripted battle corpus; field-only
      skills confirmed already rejected (S73b).
- [x] **P3.12 — Breeding tab: edit + simulation — built S113, test ROM `DWM_S113_breeding_test.gbc` USER-CONFIRMED 2026-10-03 00:19 ("Tested, works")** (needs P3.9): table
      editor over the B1-B7 stack + the randomizer-derived tree explorer
      (depth profiles, reachability, orphans; live re-sim on edit;
      coherence Set 1 live). *Accept:* an added recipe shows correct tree
      placement + depth in the panel and works at the Starry Shrine in
      PyBoy.
      **S104 planning (user 2026-09-30: "Breeding table will utilize spirit
      extensively obviously all breeding tables will need to be heavily
      redesigned. Partially with optimizer randomizer and depth-breeding
      reading. Plan for it.").** The redesign is a DESIGN tool that writes
      `gamedata.breeding`, not a new engine:
      (a) **11-family model everywhere** — the randomizer's tree builder
      (`randomizer/`, S76/S77: regenerated tree, depth-targeted, bosses /
      arena / wild stratified by depth) and the simulator assume 10 family
      codes; lift them to read the family list + codes from
      `editor2/core/gamedata.py` (FAMILY_NAMES / FAMILY_CODES, `$FA` =
      Spirit) so Spirit rows are generated and scored like the others.
      (b) **Depth reading** — the S77 rule "depth is a function of matcher
      SPECIFICITY" (BREEDING_SYSTEM) becomes the panel's primary read-out:
      per species, the shallowest recipe depth from the wild/boss roots,
      the family-default fallback, orphans, and which recipes are shadowed
      (the S103 validators already report shadowing).
      (c) **Optimizer / randomizer as a proposer** — "generate / re-balance
      to a depth profile" runs the randomizer's tree regeneration on the
      PROJECT's species + families (Spirit included) and writes a candidate
      `gamedata.breeding` (family slots 0-214 + special overrides/appends)
      that the user edits; nothing is written to the ROM outside the
      compiler regions. Seeds + constraints (keep the vanilla rows the user
      pins, target depth per species, per-family counts) are project data.
      (d) **Engine limits that shape it** (all measured / decoded):
      family table = ONE family-cross default per result species (slot =
      result); special table ≤ 1650 entries, first match wins; family scan
      last-family-match-wins; fallback = parent 1; a new member of Spirit
      gets no family default until the table gives it one (S104 test: every
      non-Dragon Spirit cross falls back to parent 1). *Accept (planning):*
      the tree explorer shows Spirit rows; a generated table round-trips
      through the compiler with zero validator errors and PyBoy breeds three
      sampled recipes (one Spirit) with the stub harness (KEY_LESSONS S104).
      **S113 (built; PROJECT_COMPILER §2.29, EDITOR_DESIGN §5.4 "As built S113",
      BREEDING_SYSTEM "The resolver as measured (S113)" + "Auto-ordered special table").**
      User choices: generator folded in, egg rewards count as obtainable, plus handled
      as Claude decided (labelled, not charged), the special table AUTO-ORDERED (the user
      will rework the vanilla table heavily, many iterations), Spirit everywhere.
      Groundwork: bank $16 resolver annotated (both trees; the Phase D item below
      closed); the resolver model `editor2/core/breeding.py` == the game
      (`tools/census_breeding.py`: 53,156 calls + 300 eggs, 0 mismatches; negative
      control detected); no mutation (`$44DA` unreferenced). FIXED: the FX1 egg-plus
      bug (`$DA75/$DA76` = farm slots 20/21 since S71: every egg +1, no + recipe fired).
      Built: `special.removes` / `special.table`, auto-order, `breeding.Analysis` (roots
      incl. gifts and egg rewards, depth from the resolver, never-firing rows, library
      checks), `breed_gen.py` (depth-profile generator, 11 families, new species, pins),
      the Breeding tab. *Accept:* met in PyBoy on the user's save through the Old Man's
      BREED menu — an added recipe (Healer × BattleRex → Klamutra, a Spirit new species,
      beating the vanilla [Slime] × [Dragon] family recipe) previews "Klamutra+2" and
      hatches Klamutra +2; the tab lists the row under Klamutra's "Made by" (1 pair
      decided; Klamutra's depth stays 0 — it is also wild in the user's project) and in
      the species × species block; a +2 route (MadCat ×
      BattleRex → GoldSlime +2) and a removed original row (Dragon × BattleRex → Dragon)
      also bred as the model says; the generated tree round-trips through the compiler
      with zero errors (test_compiler). **Residuals:** (a) ~~the offspring's skills /
      stats in Try a cross (bank $16 entry 4 `label16_474a` + `InheritSkillList`, not
      decoded)~~ **DONE S169 (built S169, NOT yet user-tested): the premise was stale — S130 had
      decoded and measured it all (MONSTER_DATA "Raising a monster (S130)"; entry 4 = the birth
      finalizer); S169 wired it in: the Breeding tab's Try a cross page (EDITOR_DESIGN §5.4 "As built
      S169") — parents typical or from a .sav, the baby's max level / stats / AI / resistances /
      gender, its learn queue with sources and the level each skill is learned; `tools/walk_cross.py`
      2,694 / 2,694 on the user's save (negative 166 FAIL); KEY_LESSONS S169;** (b) a gender rule — the 15 boss species have female ratio 0 (= always
      male by `BreedGenderThreshold`), yet vanilla recipes pair two of them: ask the user /
      SameBoy; (c) family "last match wins" is code-read (no data exercised it); (d) DONE
      S113b (user: "Goes only to depth 6? What if I want deeper..?"): the generator
      takes any Deepest up to 40 (tested: 12, 15, 30 reached; 20 → 19 at seed 3) — the
      ceiling is the number of monsters not obtainable without breeding (43 on the
      user's project, 173 are wild); (e) the generator drops duplicate rows it draws (fewer rows than vanilla's 825 — e.g.
      552 on the user's project) — fine for the game, could redraw instead.
- [x] **P3.13a — Encounters tab: the project's own lists, per-gate floor lists, room lists,
      flag variants, rates [G-C, G-O] — built S114, test ROM `DWM_S114_encounters_test.gbc`
      USER-CONFIRMED 2026-10-03 09:52 ("Looks good. Give editor files")** (S114 split P3.13 into a / b; user S114: "Music next is fine"). User
      decisions: per-gate per-floor lists as an option ("especially if I want to insert custom
      rooms with its own encounters"); flag variants for gates too; a separate rate per room;
      level ranges now ("keep in mind future real fight-length numbers") — `encounters_doc.
      enc_list_threat_rows` is the hook; the unused gate 31 is irrelevant; NEW GATES wanted
      (arc NG below). As built (PROJECT_COMPILER §2.30, DATA_STRUCTURES "Encounter list choice
      (S114)", EDITOR_DESIGN §5.5 "As built S114", help `59_encounters.md`): bank $01
      `LoadNextDungeonFloor` same-size fork → NEW compiler bank **$76** `EncResolve` (the
      vanilla rule on byte copies; a gate's own per-floor plan; a custom room's own list —
      no gate pin, works inside dives —; flag variants first-match; a room's rate code) +
      the chosen list copied to `wEncListBuf` $D11E, the five readers read it; schema
      `custom.encounter_lists` (numbers 128-255), `custom.rooms[].encounters.{list,
      variants, rate}`, `custom.gates[].encounters.{floors, variants}`; the Encounters tab
      (Lists / Gates / Rooms). Found + corrected: the draw rule (first sum ≥ the draw, RNG
      word wRNG2:wRNG1 — the first slot +1 point), `encounters.json` floor ranges one floor
      late, the counter IS re-seeded at every room load (KEY_LESSONS S11 corrected),
      wC8A9 = the list's rate code at every step (DOC_AUDIT S114). *Accept:* met in PyBoy on
      the user's save (demo = the user's project + "Howling Den" behind the GreatTree 2F
      Library door): the den's own list only, the keeper's YES flips it (flag variant), rate
      code 7 = 200 per step; Gate of Beginning floors 1-2 on a project list, floor 3 on the
      user's list, the flag switches every floor; census 0 mismatches on the ORIGINAL ROM, the
      example, a fixture, the user's project and the demo. **Residuals:** (a) gate floors'
      base rate (EncounterRateData by floor type) is not shown in the steps estimate; (b)
      the list editor's "Monster…" picker is a flat list (no species art); (c) the
      randomizer / sweep_ttk still read +20 as a weight (P3.15 note).
- [x] **P3.13b — Music tab** [G-I] — **built S116, test ROM `DWM_S116_music_test.gbc`
      (`ecf4ca9a…`, patched) USER-REPORTED 2026-10-03 18:29 ("rom seems to work fine");
      the editor's ▶ "stopped early after a few seconds" and replay "froze completely" on
      the user's Mac → preview player rewritten S116b (EDITOR_DESIGN §5.6), NOT yet
      user-tested** (user on the audit: "Do music. 1) Can you
      not extract songs? 2) Doesnt matter their names as long as I can preview and name
      them myself. 3) Not per-floor … Need to set music for custom gates. And custom rooms
      obviously. 4) Battle music would be good. Specifically Milayou starry tournament uses
      different battle music … 5) Whatever is best. If you need to lay groundwork now, do
      it. 6) Include. 7) … Automatic please. 8) Great."). As built (SOUND_SYSTEM §9 / §10,
      PROJECT_COMPILER §2.9 "S116", EDITOR_DESIGN §5.6 "As built S116", help `61_music.md`):
      AUDITION = the game's own ROM0 sequencer run on the editor's SM83 interpreter
      (`dwm/sm83.py`, 498,000 SingleStepTests cases, 0 failures) + a synth
      (`core/apu_synth.py`); census: 85 vanilla ids × 2 paths × 3,000 frames and every
      project song of 5 builds (all 31 DWM2 songs, a MIDI import) identical to PyBoy. The
      vanilla catalog (`dump_sound_catalog.py` -> `sound_catalog.json`). Engine: InitBGM
      same-size rewrite + bank $71 entry 6 `CustomBGMStart` (a song's own 1-6 channels — the
      S64 trio rule gone), a second song bank $75 (master-table row 5 = region
      `rom0_audio_master`), gate songs in entry 2 (`$FF` = follow the gate), bank $51
      LoadBattle same-size -> entry 7 `BattleBGMResolve` (fight / arena / Starry final /
      room / gate / boss / normal); `tools/census_music_resolve.py` 4,000 stub calls ==
      the models. Music tab: Songs (▶, names, add / remove, Import MIDI automatic), Rooms,
      Gates, Battles. *Accept met in PyBoy on the user's save* (demo = the user's project
      + "Sound Stage" behind the GreatTree 2F Library door, the new gate 32 "Song Gate"
      (copy of Villager, 3 floors) and its boss room "Encore Hall" — NOT in their project):
      the stage plays DWM2 BGM #04 with 4 channels (noise alive); the DrumSlime fight its
      own song; the gate's floors (bank $75) + battles their songs, the floor before the
      boss and the boss room the gate song; the boss fight $2B; an arena match the arena
      song; vanilla gates $34 / $27 unchanged. **Residuals:** (a) battle VICTORY / level-up
      jingles and other event jingles ($4B/$4D battle start, $47, $4F …) are not editable
      (scripts' `set_bgm` already can play any song); (b) bank packing is first-id order (a
      big song at the boundary can waste up to ~one song of bank $74); (c) no per-floor gate
      songs (user: not necessary); (d) the synth is documentation-accurate, SameBoy is the
      ear test.
- [x] **P3.13c — Shops (E8, promoted from Phase E)** [G-K] — **built S117, PyBoy-verified,
      NOT yet user-tested** (user S117: "Do shops as well while you're there"): decode the
      stock/price table (opcode $04 sub 0 → bank $09; expected shallow
      per user S72), `gamedata.shops` emitter, shopkeeper-NPC click
      surface. *Accept:* a changed price + item list visible in SameBoy;
      a NEW shopkeeper in a custom room sells an authored list.
      As built (DATA_STRUCTURES "Shops (S117)", PROJECT_COMPILER §2.32, EDITOR_DESIGN §5.6b,
      help `62_shops.md`): every vanilla shopkeeper = `text $0680 / $FF04 $0000 $0680 / text
      $0682 / end`; the list is chosen by the ROOM (map $50 → gate shop, else wScreenIndex
      0/2/4/other); prices = `ItemInfoTable` $03:$71DA +1/+2 (was the mislabel
      `SpriteFrameDataTable`); bank $09 shop machines annotated (both trees). Engine: the
      64-byte choice + copy → bank $77 entry 0 `ShopFill` (`wShopID` $D240, else the room
      rule), the close tail → entry 1 `ShopClose`; `gamedata.items.<id>.price`,
      `gamedata.shops.<vanilla>`, `custom.shops[]`, `shop` scripts; the Shops tab + Rooms
      NPC "Shopkeeper…". *Accept met in PyBoy on the user's save* (demo "Portal Hall"
      stall, NOT in their project): the stall's own 12-item list (3 pages), Herb at 12G
      bought (gold −12), DEFseed on page 3 bought at its price; the Bazaar's vanilla list
      with Herb at 12G; the shop closes with wShopID 0; `ShopFill` census == the original
      for every map × screen. **Residuals:** sell prices are the game's rule (not
      editable); item EFFECTS / names / new items = E9 (built S151); a shop's own greeting texts beyond
      the first box (the "What would you like?" family $0683+) are the vanilla ones.
      **S117b (user on the S117 ROM: "The rest works" + "New shop in custom room - menu
      glitches with background colours from custom tiles"):** every bank $09 screen push →
      bank $77 `ScreenPush` (palette 7 for menu tiles in free-colour rooms) + `ShopBoxBottom`
      (a top dialog box re-seated at the bottom after a shop); built, NOT yet user-tested.
- [x] **ARC NG — NEW GATES** (parent box ticked S130: NG1-NG3 all done) **(user S114: "I WANT TO MAKE NEW GATES. This includes a) random
      gates just like vanilla - maybe copy a vanilla gate and edit encounters & link to new
      boss room, and b) FULLY CUSTOM GATES - ie series of rooms with branching structures,
      with per-room encounters settable").** Builds on P3.13a (lists are keyed by gate number
      0-255, rooms' own lists work inside dives) and P3.7b (served rooms, boss floors,
      hand-made gates). Facts already grepped (S114): a gate is entered by an exit row with
      gate flag 1 and dest = the gate number (ROOM_DATA_FORMAT exit byte 3; bank $16
      `label16_5b4e` sets wGateID := wMapID on the first floor); every gate-number reader
      that indexes `GateFloorDataTable` does `ld a,[wGateID] / add a / add a / add a` in 8
      bits — gate 32 wraps to gate 0 — and bank $01's breakpoint tables are 32 long (S114
      already reads them through bank $76); `GateDecisionFork` special-cases gate 0; wGateID
      is saved by bank $73. One box per session:
  - [x] **NG1 — New random gates (> 32)** — **built S115, test ROM USER-CONFIRMED 2026-10-03 12:39 ("Excellent, confirm works")** (test ROM
        `DWM_S115_newgates_test.gbc`): census of the readers = exactly two
        (`jr_016_5b72` / `jr_016_5be1`; no script reads `$C935`) → same-size calls to
        bank $16 `GateRowPtr` → bank $76 entry 1 `NewGateRowCopy` → `wGateRowBuf` ($D138);
        `custom.gates[]` 32-95 with `copy_of` + `name` (+ floors / boss / hand_made /
        encounters); unplanned floors + the floor gold value walk the SOURCE gate
        (`NewGateSource`); gate-entrance exits (`gate:N`, gate_flag 1); Gates tab New gate…
        / Rename / Delete, Rooms tab "Gate entrance here…" (GATE_GENERATION §7.8,
        PROJECT_COMPILER §2.31). *Accept met in PyBoy on the user's save:* gate 32 (copy of
        Memories) with its own lists and a custom boss room, entered from a painted hole in a
        new room, dived (floors 1 / 3 battles from its lists, a special room on floor 3)
        and cleared (boss battle → helper → Castle).
        Residual: PRIVATE floor-type rows (maze look) + depth tier per new gate (today the
        source's — bytes 0-2 / 7 of `NewGateRows` are copied); entrance conditions = NG2.
  - [x] **NG2 — Gate entrances + unlocks:** which door / pedestal opens which gate and when
        it appears (flag-conditioned exits / NPCs — the Triggers backend), what clearing it
        sets (flag, next gate, King speech — S101 `$D9E3` codes). Ask the user first.
        **Built S117, PyBoy-verified, NOT yet user-tested** — scope set by the user on the
        audit ("What is NG2? Is this literally just connecting swirly thing to gate, then
        setting a flag to stop swirtly thing from swirling? Sure" → "1) I am going to need
        dozens if not hundreds of flags … 3) … Boss cleared - no swirly. Boss cleared BUT we
        are inputting new boss or redirecting to new gate - swirly"). As built
        (GATE_GENERATION §7.9, EVENT_FLAGS "Extended flags (S117)", PROJECT_COMPILER §2.32):
        **FLAG EXPANSION** — ROM0 `ComputeFlagAddress` same-size → bank $73 entry 21: 2,048
        extended flags `$1000-$17FF` (`wExtFlags` $D140, saved via SRAM bank 3 "X1"); the
        editor's pool = 1,968 named flags. **Swirls** — the spinning swirl is NPC `$4D` hidden
        by the boss script's step advance; bank $0B `GetRoomDataPtr` same-size → bank $60
        entry 1 for every non-gate room: `$A0`/`$A1` flag-condition prefixes (the hidden bit)
        + `VanillaNPCExtTable` (vanilla portal rooms whose gate is re-bossed / re-routed);
        bank $50 boss win → bank $76 entry 2 `GateBossWin` (`GateClearTable`: own flag
        `$17A0 + gate`, + a re-bossed gate's vanilla flag). Editor: gate entrances get the
        swirl automatically, "Lead this portal to another gate…", `gate:N cleared` in every
        flag list, `shown_when` on NPCs (JSON). *Accept met in PyBoy on the user's save*:
        swirls of uncleared gates spin, cleared ones hidden; the gate-32 boss win sets
        `$17C0` and stops its swirls (the hall + the re-routed $24 portal); extended flags
        survive save / reload and rewind unsaved; the user's own project as-is: only room
        $23's swirl changes (gate 0 has their custom boss). Not built (not asked): new
        unlock pedestals / conditional EXITS (a portal stays a plain exit, as in the game);
        the King's-speech codes. S117 ROM USER-REPORTED 2026-10-03 21:57 ("The rest works").
        **S117b:** the user's vanishing NPCs = the hardware 10-objects-per-line limit (the
        party lined up on the NPCs' row) → warnings only, by user decision ("Just warning is
        fine for now, and Ill build around it"); an engine flicker (rotating the NPC OAM
        order each frame) stays an OPTION, not built. **Residuals:** ~~(a) a custom boss win does not advance the
        vanilla portal room's step counter~~ (FIXED S122, built, NOT yet user-tested: a
        re-bossed vanilla gate's win runs the vanilla boss script's own tail — the portal-room
        counter writes, the partner-flag tests, the further cleared flags — through bank $76
        `RunWinTail`; `extracted/gate_names.json` `win_tails`; 20 / 20 stub calls == the model;
        GATE_GENERATION §7.9, PROJECT_COMPILER §2.35); ~~(b) no GUI for an NPC's `shown_when` yet~~
        (DONE S120: NPC panel "Shown when … Flags…", up to 8 set / clear terms); (c) the extended flags are not in the
        flag-usage cross-reference (P3.14) — DONE S124 (P3.14a: the flag index lists every
        extended flag's uses).
  - [x] **NG3 — Worlds (was "Fully custom gates")** — **built S123, USER-CONFIRMED 2026-10-05 20:06 (r2).**
        User S123 redefined it: "just normal rooms with set encounters, and a flag for boss that
        can alter things (like encounters, NPC dialogue, things that used to block your path)
        … it doesnt need to act as a random gate, it needs to act as a world that can have
        encounters, encounter-free rooms (where you can also save), mini-bosses, endbosses,
        flags and triggers. Enter via swirling portal, portal stops when boss beaten, OR portal
        is different colour when boss beaten … Encounters should be set per-room" → "Entering
        should be JUST like entering a gate. Losing: Same as a gate. Same rules overall …
        minibosses with own flags are also ok". **Built:** a world = a new gate number (32-95)
        with a `world` block (start room / cell, rooms, saving rule calm / everywhere /
        nowhere): its portal is an ordinary gate entrance, the game's own gate entry serves
        the start room (bank $71 GateInsertTable, floor 1 at 100 %, hand-made, 2 floors); the
        other rooms are ordinary custom rooms joined by doors; per-room lists + flag variants
        (S114); losing = bank $50 BattleExitHandler (Castle, priest, half the gold — measured);
        the world's cleared flag `gate:N` is set only by a boss conversation. **Make boss…**
        (say → battle → own `…_beaten` flag [+ `gate:N`] → **Vanish** step → say → [helper];
        `shown_when` flag clear). **cleared_swirl** for ANY gate: stop, or spin in an OBJ
        palette (green = 1). **NPC colour** for any person / object NPC (engine: `$A2`
        prefix, bank $60 entry 11 `NpcColourDraw` via bank $06 `NPCDrawSlot`). Editor: World
        tab Worlds panel, Rooms tab *World entrance here…* / colour / Make boss…, the Vanish
        step, Gates tab *after clearing, the swirl*. Help `65_worlds.md` (+ every topic
        touched). PROJECT_COMPILER §2.36, GATE_GENERATION §7.11, ROOM_DATA_FORMAT (`$A2`).
        **User 19:35: "Its good"** + r2: the portal now runs the game's own start-of-gate whirl
        (it ran the floor-change whoosh — S41's `CustomDescentInGate` now acts on Stairs down
        only; bank $60 entry 12), built S123 r2, **USER-CONFIRMED 2026-10-05 20:06** ("Great, looks good").
        **r3 (user 20:15, "SHOW VISUALLY"):** cells picked on the room picture (New world…,
        the landing, Add portal…), the Worlds panel's *The way in* (portal picture ➜ landing
        picture, Go to / Change… / Remove), canvas markers P / W↓ — built S123 r3, NOT yet
        user-tested.
        Not built (not asked): branching random dives inside a world, a Gates-tab graph view
        (the World tab's *only this world* graph serves), an engine "world cleared" on a won
        battle without a conversation.
- [x] **P3.14 — Progression & Flags tab** — **every box built S124-S129** (b / c / d's last box
      S129, test ROM USER-CONFIRMED 2026-10-07 13:59; the user S129: "Do everything in one session. Finish off all
      P3.14 if doable"). *Accept, as met:* the demo quest is the NEW mini medal quest, authored
      in forms (Rooms tab → NPC → Quest…; user S124 "yes make new mini medal quest"); the S70
      battle quest stays as the legacy form (not form-editable, kept for old projects and its
      tests — its `npc_hide` / `npc_show` bug fixed S129); the report = the Problems page.
      Original text: flag manager (named flags,
      cross-ref), quest editor forms over progression.quests, orphaned-
      trigger report, **Triggers-as-sentences authoring** (EDITOR_DESIGN
      §5.1c; compiles to flag branches / state advances / show-hide /
      [G-O] pool variants). *Accept:* the S70 demo quest is fully re-authorable
      in forms; report lists preserved-island dependencies.
      **Re-cut S124 with the user** (audit: how vanilla drives its story — EVENT_FLAGS
      "Story Progression", GATE_GENERATION §7.7, SIDEQUEST_MAP; what the editor can author;
      what the script VM can test — BANK04_SCRIPT_ENGINE). User answers (S124): *"Make the
      whole thing sensible to work with from the point of view of designing basically a
      new game in same engine … if any key game design triggers are MISSING and how to add
      them"*; 1) the hub: "No, it will be new hub. Needs to be designated as hub. Can be
      similar throne room with different king NPC sprite and different exits … I will have
      completely different progression flags so no vanilla copy"; 2) item conditions:
      "Yes. Give as an option. So should monster, number of monsters, and flags (defeated
      x, triggered y)"; 3) counters: "Whatever is easier for visual UI romhacking. I prefer
      visual clear explanatory flags"; 4) order: "Whatever is best from your point of
      view"; 5) "yes make new mini medal quest" (replacing the legacy demo quest). Vanilla
      flags read-only ("most new flags in romhack will be novel"); quests still needed
      ("NPC interactions, flags, etc but also major story progression"). **User S124 (after
      P3.14a): "the current project is purely POC I will start a new one for actual romhack.
      Have that in mind for all design. It wont have any copies of vanilla rooms or random
      custom rooms with no exits."** → every P3.14 part is designed for a project of ONLY
      custom rooms, all connected: the hub replaces the Castle, the original game's rooms are
      never visited, so nothing may depend on one (P3.14d audits the engine's hard-wired
      vanilla destinations first). S124 recommended order: **d → b → c** (a playtest of the new
      project meets a lost battle / a gate return before it needs new checks; the mini medal
      quest needs b) — to confirm with the user. One box per session:
  - [x] **P3.14a — Flags + Triggers + Problems (the cross-reference)** — **built S124,
        NOT yet user-tested** (r2: who / where / when; r3: the place panel on the right +
        naming every NPC, the game's and yours — EDITOR_DESIGN §5.7 r3). `editor2/core/flag_index.py` (every use of every flag in
        words, with its place, JSON path and navigation; the original game's scripts and
        code; problems) + `editor2/app/flags_tab.py` (Flags / Triggers / Problems pages,
        click-through to the Rooms / Cutscenes / Encounters / Gates tabs; New / note /
        Rename / Renumber / Delete); **fixed flag numbers** (migration on open writes the
        compiler's own numbers; Rename / Delete never renumber — old saves keep their
        meaning); **`$0158` is the game's** (Arena Battle, measured S124) → new flags skip
        it, Renumber; the orphaned-trigger report = "checks waiting for the original
        game's progress". NG2 residual (c) closed. *Accept MET (machine half):*
        test_compiler `test_flag_index_s124` (the index finds every flag the compiler
        resolves / emits on 6 fixtures covering every site; Rename / pinning change no
        generated byte), test_app `s124_progression`. Byte-neutral (pin unchanged).
        *User half:* the tab on the Mac with their project. **r2 (user 08:55 on `$0080`:
        "Looks like it just randomly turns on by a million things"):** uses say WHO / WHERE /
        WHEN, one entry per script / place with its branches folded, an "In short" line
        (EDITOR_DESIGN §5.7 r2) — built, NOT yet user-tested.
  - [x] **P3.14b — Story checks (engine)** — **built S129, test ROM USER-CONFIRMED 2026-10-07 13:59.** A story
        check (`custom.checks`) = the virtual flag `$1800 + n` (bank $73 `FlagAddr` → bank $77
        entry 11 `StoryCheck` → `wStoryFlag`), so EVERY flag reader tests it with no change:
        item × n, gold, species / family (anywhere / party), monsters owned, party level (any
        / average / all), Library seen, random %, arena classes, bag room, story reached,
        AND / OR (NOT = must be OFF). Effects = story commands, op `$24 $FF01+` (bank $77
        `StoryCommand`): take items, give / take gold, give items × n (all or none); refresh =
        op `$26` (measured); heal existed (S125). PROJECT_COMPILER §2.42, EVENT_FLAGS "Story
        checks", help `71_story_quests.md`. PyBoy on the user's save: a census of 32 checks of
        every kind, the commands, the demo below. Original text: new CONDITIONS — has item X (× n), gold ≥ N,
        has monster species / family (party or farm), number of monsters owned, party
        monster level ≥ N, library seen ≥ N, random % — and EFFECTS — take item X (× n),
        give / take gold (`$33` already gives), heal the party — usable in conversations
        and cutscenes. Plan (S124 audit, BANK04_SCRIPT_ENGINE): no free opcode (the
        102-entry table in the full bank $04 is followed by code); a project script's op
        `$24 <word>` already lands in bank $60 entry 9 `CustomDrawTiles`, which reads its
        own word — a reserved word range → a story-command table (compiler-owned), the
        result tested by the existing `$15` (byte == value). Measure every command in
        PyBoy. Flags stay the story's "defeated X / triggered Y" (user).
  - [x] **P3.14c — Story + Quests** — **built S129, test ROM USER-CONFIRMED 2026-10-07 13:59.** The story spine
        (`custom.story.milestones`, Progression & Flags → Story), "Says by progress"
        (conversations; the latest milestone first), quests (`custom.quests`, Rooms tab → NPC
        → Quest…: offered when, objective = any condition incl. story checks, items handed
        over, reward items / gold / monster / flags / refresh, the words of every stage, its
        `<id>_started` / `<id>_done` flags) lowered into the giver's conversation;
        conversations got Give item × n / Give monster / Take item / Gold / Refresh, cutscenes
        Take item / Gold / Refresh. The example's NEW mini medal quest (pin moved); the legacy
        `progression.quests` KEPT (old projects, tests) with its hide / show fixed. Original
        text: milestones (the ordered story spine, a chapter = the
        latest milestone reached), quests as first-class objects (giver, offer, objective =
        any condition incl. P3.14b's, reward, consequences) compiled to conversations /
        flags (the legacy `progression.quests` lowering retired; its `npc_hide` /
        `npc_show` = face ops bug goes with it — DOC_AUDIT S124), "says by progress" (an
        NPC's lines by milestone = the vanilla highest-milestone-first ladder), OR / NOT
        in conditions, conversations and cutscenes able to do the same things (give item
        / monster, music…). The example's medal-vault quest becomes a NEW mini medal quest
        (user) — the regression pin moves that session.
  - [x] **P3.14d — The hub + world rules** (all boxes built S125-S129) — **re-cut S125 with the user** (after the audit
        below, done S125: every engine Castle send = bank $50 `$6559` an ordinary loss + `$64AF`
        the lost Starry / arena final, bank $06 `$6A39` the party wiped by damage floors, bank
        $07 `$5030` the WarpWing item — "code 6, the gate return" IS the WarpWing; the `$04`
        service menus are room-independent (code-read) and their state is global; the arena
        and breeding are hard-wired to their rooms (`$5D` checks, the `$08` ceremony)). User
        decisions S125: ONE hub room at a time, transferable by flag (e.g. to the vanilla
        Castle for the post-game); the original penalties stay (half the gold, the items); the
        main game lives in the project's own world ("GreatLog": custom hub, arena, breeding
        shrine, library …), the post-game in vanilla GreatTree — "one or the other, NEVER
        both", so **the active hub decides the realm**; every service exists ONCE (its state
        is global) and is reached from either realm; breeding reuses the vanilla `$08`
        ceremony ("nothing further is necessary"); an arena class won in the main game → the
        hub with a "class won" arrival scene; the ending (E5) → CONTINUE → the post-game hub
        in front of the King. Boxes, one per session:
    - [x] **P3.14d1 — The hub** — **built S125, test ROM USER-CONFIRMED 2026-10-06 12:48.** `custom.hub.rules`
          (flag-ordered; room or "castle"), bank $71 entry 9 `HubWarp` + `HubTable`, the four
          engine sends rewritten same-size, `wHubReason`; "home" for scripts (move / helper /
          cutscene move / the Anchor skill), arrival scenes (`trigger.arrival`), the hub
          room's default heal, the Heal step (op `$27`, measured); the World tab Hub box
          (PROJECT_COMPILER §2.38, EDITOR_DESIGN §5.8 "Hub (S125)", help `66_hub.md`).
          PyBoy on the user's save: loss / WarpWing / "home" → the demo hub with its scenes;
          the flag moves the hub to the Castle (priest heal). Not staged: the floor wipe and
          the Starry final (same call, MiniSM83-tested). *User half:* the test ROM.
    - [x] **P3.14e1 — Services in your rooms** — **built S126, NOT yet user-tested** (r2: NPCs
          vanished at a talk after the farm — `$FFD4` left at `$60`; the close restores it). The
          Vault, a farm keeper, the librarian, the Monster Namer, the Medal Man, the egg
          appraiser and the gate guide as **service NPCs** (`custom.scripts[].service`,
          Rooms tab → NPC → **Service…**): the game's `$04` menus in any room, any number
          of each (the state behind them is the game's one Vault / farm / medal count); their
          menu lines editable per NPC or for every NPC of a kind (`custom.service_lines`,
          also for shopkeepers — different shops, different words); an optional first visit
          remembered by a flag; the Medal Man's rewards editable (`gamedata.medals`, 1-8,
          any egg incl. project enemies); free-colour + animated rooms: the windows cream,
          the room's tile slots restored, animations paused (PROJECT_COMPILER §2.39,
          EDITOR_DESIGN §5.6c, help `67_services.md`). User answers S126: lines "editable",
          medal rewards "editable!!", several of one kind fine, several shops with their own
          lists, the post-game lines will differ anyway. Open: the user's "what gate
          guide??" (the Gate Hub guide's Travelers' Gates list — kept as a kind; it lists
          the original 31 gates only). *User half:* the test ROM.
    - [x] **P3.14e2 — Breeding in your room** — **built S127, NOT yet user-tested.**
          **Grandpa** (BREED / HATCH / EXIT, the game's fee) and **breeders** offering
          their own monster (`custom.scripts[].service` kinds `grandpa` / `breeder`, Rooms
          tab → NPC → Service…): the vanilla `$08` ceremony comes back to the room (a return
          script in front of the room's entry script turns the NPC the player talked to and
          runs the game's follow-up); a breeder = one fixed enemy row (its level fixed) or a
          mate **rolled from a breeding pool** each time the room appears (`custom.
          breeding_pools`: bands on the party's average level / arena classes won / monsters
          seen / story milestones — each scale checkable, the NEAREST band wins, then a mate
          by weight; at most 4 random breeders a room, "done for this visit" after one
          breeding); offers only when flags hold; a done flag; once only + new words. Gate
          rules for **every gate** with the chance **by the party's average level** (a
          wandering breeder room, at most once per dive). PROJECT_COMPILER §2.40,
          EDITOR_DESIGN §5.6c (S127), help `68_breeding_npcs.md`. User answers S127:
          Grandpa (not the priest), all four scales selectable, "the band snaps to the
          closest hit", the mate's level fixed, re-roll "every time room appears", the
          room at most once a gate, "once off only", breed once then new words / offer only
          when flags set, the ceremony and fee vanilla. P3.14b's op-`$24` command range is
          now in use (`$FF00` = the mate's name, bank $77 entry 10). r2 (user's first try): long
          words wrapped into boxes; a mate = a species at a level you choose. r3: every text
          box at the bottom (NO no longer splits the box); every text entry is a game box editor. *User half:*
          the test ROM.
    - [x] **P3.14e3 — Your arena** (S128, USER-CONFIRMED 2026-10-07 09:51; **S166 r2 FIX: its bank $51
          routine `ArenaScriptType51` sat on $51:$7B34, the last byte of gfx `$5112` — the battle YES / NO's
          "NO" had a tail; the byte restored, the routine at $7B35 (KEY_LESSONS S166 r2); built S166 r2,
          NOT yet user-tested**): copies of the
          Arena Lobby AND the Arena Battle room (Arena tab → ★ Your arena → Make your arena)
          the engine treats as `$06` / `$5D` (ROM0 `ArenaMapID` / `ArenaAlias`, 9 sites +
          the bank $71 template); the walk-in, the matches, the crowd, the arena's battle type
          and music lifted wholesale; paint both rooms, give the lobby any doors. Per class:
          opens when (flags; a locked class shows "-", the project's words), a won flag (+
          the lower classes'), the receptionist's words, where a win goes (lobby / a room's
          cell / the hub, reason `arena_won`); a loss → the lobby (no penalty, as vanilla);
          Starry Night offered by flag (YES / NO words), after the final → lobby / room / hub /
          the game's ending. PROJECT_COMPILER §2.41, EDITOR_DESIGN §5.2b, help
          `69_your_arena.md`. User answers S128: one central arena, lifted wholesale, edit
          battles + tiles in both rooms + redirect outwards; per class; the GreatLog arena
          ends on Starry Night, the post-game uses the game's own arena (Monster Grandpa's
          match — group 9 — stays there); higher class first allowed; keep the lobby's
          monsters; the fixed 8-class menu. r2: no flag lands on the game's `$0158` by
          default; group 9 named Monster Grandpa's match (not the King); copies share one
          layout per vanilla layout (paint the night arena once).
    - [x] (then) exits that open by flag, room music / shop stock by flag — **built S129, test
          ROM USER-CONFIRMED 2026-10-07 13:59.** User S129: "make a new room state and switch to that" → door /
          exit → **Lock until…** (`Document.lock_exit`: a shut state with the cell a wall and
          an examine spot saying the words, rules open-while / else shut; a Refresh step opens
          at once); music by flag for "custom rooms and gates also" (`MusicRuleTable`, bank
          $71 `MusicRulePick`); shops: "flag should lead to new item sets which are settable
          in editor" (`custom.shop_sets`, bank $77 `ShopSetPick`). PROJECT_COMPILER §2.42.
          Below: the S124 text.
        The S124 text: FIRST an audit of everything the engine sends to
        or needs from a VANILLA room, since the real project has none (user S124): a lost battle
        → the Castle (bank $50 `$64AF`, measured hard-wired); a gate return → the Castle's
        arrival code 6 (bank $07, GATE_GENERATION §7.7); the conversation helper's "at the
        Castle" heal / King speech; the Anchor skill → GreatTree (S73); the services that live
        in vanilla rooms (the farm / Pulio, breeding at the Starry Shrine, the arena, the
        library, the vault — can their `$04` screens run from a custom room?); new game → the
        bedroom (the Milly hook already leaves it). Then: designate a HUB room (user: a new hub, own
        throne room / King NPC / exits, own flags): a lost battle (bank $50 `$64AF`
        hard-wires the Castle, map 0, `$D92B = 8`) and the gate / world return go there,
        with the heal; hub arrival events (the vanilla Castle cascade = fact flag + seen
        flag pairs, newest first — GATE_GENERATION §7.7); exits that open by flag
        (bank $60 entry 7 reads every exit — avoids a room state per combination of open
        doors); room music and shop stock by flag. Banked (own investigation): a battle
        you may lose without going to the hub; using a key item in the field (E9 — S151: a
        key item's field use can be turned off / on; a field effect of its own is not built); the
        ending / credits (E5).
- [x] **P3.15 — Balance tab** (simulator-as-a-service) — **S132: both parts done (P3.15a /
      P3.15b built; P3.15b's remaining items banked by the user).** **split S130** (user: "Split sounds
      fine its a big job"). User spec S130: a read-only anchor of the original game's
      difficulty curve for every key fight (all gate encounters, all bosses, all arena
      battles, Starry Night, Monster Grandpa) as a clear UI-visible list to compare custom
      content against, recomputed from the project as skills / stat growth / exp curves /
      boss & arena difficulty / breeding tables / breeding availability change; how much a
      boss skillset change moves difficulty without trial runs; rolled teams a player might
      have organically assembled (skills and growth count — "3 random crap skills vs 8
      carefully curated"), for the original game too; view a team; set one / import it from
      a .sav; progression pinned to the story order (gates + order + bosses + arena +
      Starry Night + Grandpa, not the project's flags), fully custom gates "just need a
      number"; breeding opens per story step (user plans one step earlier); real draws;
      the gate dive measure ("excellent").
  - [x] **P3.15a — the simulator learns every battle skill + the raising model + the Balance
        tab** — **built S130, NOT yet user-tested** (no ROM bytes; byte-neutral). Every
        battle skill family wired into the simulator through registries (BATTLE_SKILL_SYSTEM
        §15.11; 10 families, each measured on the user's save and validated 0 mismatches);
        the raising model `simulator/raising.py` == the game (`census_raising.py`: creation
        962, level-ups 5,073, breeding 400 + 400, births 400, 0 mismatches); battles per maze
        floor (`census_dive.py`, GATE_GENERATION §4.4); the service `editor2/core/balance.py`
        + the anchor `extracted/balance_vanilla.json` (PROJECT_COMPILER §2.43); the tab
        (EDITOR_DESIGN §5.9 as built). *Accept:* the tab shows the original curve; a
        project's fights compute and compare; a boss what-if shows a delta; a .sav party
        imports. **S130 r2 (user: "no way I have ever played the game with a level of 81 …
        by S class"; "Which 8 skills you can bring together on 3 monsters is almost the
        sole determiner of success"; "Always command unless arena"; "one general kit";
        "30-40 level on average per mon"):** the player's orders measured and modelled
        exact (`measure_command.py`, 56 battles, `validate_command.py` 6,411 / 0 —
        BATTLE_SKILL_SYSTEM §15.10.7b; the party attack pick `$58:$41E9`); the 'player'
        profile = an optimised kit per step (`kits.py`) under the planner's orders
        (`planner.py`), best tactic in the arena — the main number (S class 32 / 28 / 38);
        level colours in the tab.
  - [x] **P3.15b — Balance follow-ups** — **S131: (1) / (2) / (3) built, NOT yet
        user-tested; (4) / the planner / kit-search items BANKED by the user S132 ("so minor
        I dont care … Move on to next big item"); (5) items BANKED by the user.** S131 (user: "Yes P3.15b"):
        - [x] (1) **breeding costs grinding** — user option B (2026-10-08: "I need to
          capture the total time investment needed. Keep in mind breeding chains get
          deeper and deeper further into the game … the best objective assessment of
          corresponding vanilla level"): the level axis = exp per party slot; a bred
          member's slot pays its ancestors' grind to level 10 on their own curves (the
          bank $0A level gate, MONSTER_DATA "The breeding level gate (S131)"); the
          player's pool = a cost-aware closure, generations as deep as the budget affords
          (≤ 6), Pareto routes (cost, plus), a route-swap search move; casual / strong pay
          the same. PROJECT_COMPILER §2.43 "Breeding costs grinding". An intermediate
          "option A" (kids at any level, parents free) read 3-8 mid-game and was rejected.
          Sample (S131 code): Bravery 4 · 4 · 4 · 10, D class 4 · 4 · 11, Strength 9 · 9 ·
          9 · 10 · 10, C class 10 · 12 · 12. The anchor was REBUILT by the user for 'S131.2'
          (selftest OK; PROJECT_STATE S131 block has the read of the curve).
        - [x] (2) special maze rooms walked as their own rooms (forest / mazes / conveyors,
          PyBoy 7 / 7 == the model; GATE_GENERATION §4.4 "Special rooms (S131)"). The
          Coliseum stays out (user: "irrelevant for difficulty scaling").
        - [x] (3) +20 = a max count: randomizer `Pool.slot_chances` / `live_slots` by chance,
          `sweep_ttk` weighs by chance (randomizer output byte-identical).
        - [x] "unmodelled" no longer counts full-HP heals (`balance.count_actions`).
        - [!] (4) obedience curves (WLD × tactic → obey %, the S87 model) and TTK sweeps per
          list as panels — **BANKED by the user S132** ("Honestly this seems so minor I dont
          care. I dont care about a single gate. Move on to next big item"), with the planner
          items below.
        - [!] the planner looks one action ahead (two-turn skills, summons, dive-long MP
          plans unvalued); the kit search is small and its skill pool ignores the 25-entry
          learn queue; tactics 0-2 left in place during a PLAN round (+45 bias + drift)
          decoded, not modelled; one kit per step is tuned to the step's wall, so a step's
          floors can read high (Strength floors 9 with the boss 10); S131.2 anchor: Gate of Sleep
          floors 21-29 — the kit tuned to Esterk (24) tops out at ~75 % wins against the undead
          groups at any level (strong reads 39): a kit per FIGHT GROUP (or a second kit for
          the floors) would fix it.
        - [!] (5) items — BANKED by the user (S131: "Honestly Im not sure the items are that
          important anymore. They are very early-mid game thing an not at all late-game
          thing"; herbs are picked up "constantly" in gates). What is known: no enemy row
          carries an item / unmodelled skill (0 rows), so items change no number unless the
          player uses them; the user: "When fed items, commands CANNOT be issued in that
          round"; the battle items are records $B0-$D4 (BATTLE_SKILL_SYSTEM §8). Reopen =
          measure the ITEM menu round (who acts, when) in PyBoy, a stock per story step,
          the planner's item-vs-orders choice.
        S130 text kept below.
        (open, from S130): (1) ~~calibrate against real
        play~~ — the player profile (S130 r2) lands the S class at 32 / 28 / 38 (user's
        30-40); the early-gate numbers that rest on status locks (Sleep / LegSweep on
        StoneMan, SleepAll on FunkyBird — allowed by their resistances) ACCEPTED by the
        user 2026-10-08 11:35 ("stoneman and funkybird are some of the easiest fights
        overall … it seems like the new average is a good reflection of difficulty which is
        what we want. If some monsters are more susceptible than others thats totally fine");
        noted: a step kit is searched against that step's fights, so it can lean on a
        boss's weakness more than a real run would (players keep skills that are useful on
        average); still open: "no bred kit below level 10" is a FLOOR — the original curve
        flattens at 10 over steps 10-21 (Bravery, Well, D class, Strength, Left Gate, C, B):
        a bred kid can be raised from level 1 once its parents reached 10, so the rule
        should apply to the parents, not the kit (needs an anchor rebuild); the planner
        looks one action ahead (two-turn skills, summons, dive-long MP plans unvalued); the
        kit search is small and its skill pool ignores the 25-entry learn queue and special
        recipes' minimum plus; tactics 0-2 left in place during a PLAN round (+45 bias +
        drift) decoded, not modelled; (2) special
        maze rooms (forest / maze / conveyor) walked as normal floors; (3) the old S114
        notes — per-list fight length from `encounters_doc.enc_list_threat_rows(n)` and
        `randomizer/romdata.Pool.weights` / `simulator/sweep_ttk.py` still weighing slots by
        +20 (the max count, not a chance — DOC_AUDIT S114): fix there or wrap; (4) obedience
        curves (WLD × tactic → obey %, the S87 model) and TTK sweeps per list as panels;
        (5) items / confusion metas / message ids are the only unregistered battle actions.
- [x] **P3.16 — M2R bifurcation** (one of the only remaining in-place
      vanilla edits under clone-to-custom, EDITOR_DESIGN §6.3): the
      dresser repoint + Terry-intro strip, authored via the World tab. *Accept:* new game →
      dresser → Milayou's first custom room in SameBoy; preserved-island
      flag audit run.
      **BUILT S121 as "the Milly hook" (user: "In the intro, when Milayou disappears into
      dresser … do NOT return control to player to play as terry … redirect to a new custom
      room. At THIS POINT, player sprite is no longer Terry, it is MILLY … This whole thing
      can be switched off as a 'milly hook' patch"; built, PyBoy-verified, NOT yet
      user-tested):** authored in the Cutscenes tab (Milly hook…), not the World tab:
      `custom.milly_hook` (PROJECT_COMPILER §2.34) — the bedroom tail stops at the dresser
      glow, sets `$179F`, names her MILLY and whirls (`$3B`, sound `$52` = Terry's) to the
      chosen room / tile, where she spins in (or appears) and becomes the player; "Roots room
      (Milly)" = a copy of `$08` with grey Warubou leading her out (editable scene, any
      destination); the "Name the hero" step. No exit repoint and no flag audit were needed:
      the Terry intro is cut at the script, the rest of the game is untouched (vanilla
      islands keep their flags). *Accept MET (machine half, PyBoy on the user's project):*
      new game → dresser → the roots room → GreatTree as Milly. *User half:* MET —
      `DWM-S121-milly-hook-test.gbc` / `DWM-S121-milly-hook-naming-test.gbc` (user 2026-10-05:
      "Perfect - everything works"); r2 keeps Terry drawn through the whirl (NOT yet user-tested).
      **Residuals:** debug-menu mode 3 (bank $02) and the link-battle teardown (mode 6, bank
      $18) still draw Terry's player shape; the Castle naming scene, if a project reached
      it BEFORE the dresser with the hook on, would draw her sheet with Terry's frames (the
      icon's sheet is a table entry; vanilla names after the dresser); other users of
      `FollowerGfxTable`s' entry 0 not swept.
- [x] **CONTINGENCY (banked, not scheduled) — ROM expansion 2→4 MB** — **CLOSED S157 (clean-up): built as ARC CAP1 (S134, USER-CONFIRMED).** **S133: PROMOTED to
      ARC CAP CAP1 (needed for hundreds of places; audited + measured buildable / bootable,
      a far call RAN in bank $80):**
      assessed S90 (EDITOR_DESIGN §6.4) — MBC5 8-bit ROMB0 covers 256
      banks; needs header size byte + link layout + a stored-bank-number
      audit. Open ONLY if the 176 KB free + spill ever runs out. NO
      prior session built or promised this (the expanded thing is SRAM,
      S69).
- [x] **P3.18 — Rooms tab usability (user S132)** — **built S132, USER-CONFIRMED 2026-10-09 09:47
      ("Rooms tab is fine");
      byte-neutral** (user's list: "Need to be able to borrow palette from any other room
      without having to recreate it / Why is placing tiles so incredibly laggy / Allow
      editing tiles by pixel / Really need a 'play this room' … / right panel is annoying
      as fuck to scroll through" → "sideways tabs going up/down", Draw "both"): the paint
      lag measured and removed (per cell 14 → 0.9 ms, stroke end 350 → 46 ms, the bank
      meter 2 s → 0.14 s), the side rail (one page at a time), Borrow palette…, the Draw
      tab (everywhere / as a new metatile), ▶ Play here (P3.4 above). EDITOR_DESIGN §5.1
      "As built S132"; help `10_rooms.md`, `16_play_here.md`.
- [x] **S169 (user-directed, outside the numbered boxes) — the window: "clicking on a different tab
      resizes the window and I have to make it fullscreen again every time".** Built S169, NOT yet
      user-tested: the tab row scrolls, every page in its own scroll area sized from its minimum
      (`editor2/app/page_tabs.py`), the window's size / place / full screen + docks kept between runs;
      the window's minimum 1,530 × 911 → 412 × 273 on the user's project (EDITOR_DESIGN §5.0 "The
      window", KEY_LESSONS S169). *Accept (machine):* test_app `s169_window_and_cross` — every tab
      shown, the window's size unchanged; *user:* full screen on the Mac survives every tab.
- [x] **P3.17 — Packaging**: per-OS bundles with RGBDS v0.6.1 bundled,
      signed macOS `.app`. *Accept:* a fresh Mac with no dev tools opens
      the example project, builds, plays. — **Built S171, NOT yet user-tested** (user: "I want to
      have the editor be a proper app I can run with everything included inside"; M3 Max, macOS
      15.7; download from GitHub; no Apple Developer ID → ad hoc signature; SameBoy inside; an
      icon): `tools/package_app.py` → `DWM1 Editor.app` (its own CPython 3.12, PySide6 cut to
      what the editor loads, PyBoy, RGBDS v0.6.1, SameBoy v1.0.5, the editor's files read-only;
      the original ROM never inside — asked for once, kept in Application Support);
      `editor2/packaging/launch.py` (a workspace of links + a real data/), `selftest.py`;
      `.github/workflows/editor-app.yml` (macos-15 → pre-release `editor-latest`); the builder
      without `make`, out of tree (PROJECT_COMPILER §3 S171). EDITOR_DESIGN §4.1. Machine accept:
      the Linux build of the same layout, no system Python / RGBDS, a failing `make` on PATH —
      self-check ALL PASSED. *User accept:* download from Releases, `xattr -cr`, open, locate the
      ROM, open the project, Build, Play (SameBoy from the app). Same session (user-reported):
      the stray empty window over the Arena tab fixed (EDITOR_DESIGN §5.0, KEY_LESSONS S171) and
      tabs made on first need (open 6.6 s → 0.3 s). **S172:** the known Balance-tab first-show
      stall (≈ 2-4 s) fixed — the cache peek runs in the load task (`balance_tab.peek_ctx`; 3.7 s →
      0.16 s on the user's project; EDITOR_DESIGN §5.0).
- [x] **P3.19 — Foods instead of meats, a tick (user S172)** — **built S172; r2 USER-CONFIRMED 2026-11-08 13:17 ("Yeah everything works … Other than that its freat");
      r3 (each food its own description by strength — "Tames monsters a little … greatly") built,
      PyBoy-verified, USER-CONFIRMED 2026-11-08 19:19 ("Perfect hand off zip please")** (user: "replace the meats and meat icons in the game with different items …
      Toast, Apple, Biscuit, Honey … Make this a TICK on the editor that I can turn on/off. When off
      its vanilla behaviour"; BadMeat → "BadApple is good"; "Dont care about story"; field sprite "YES,
      and disambiguate so not everything is meat"). `gamedata.foods` (PROJECT_COMPILER §2.78):
      items 19-23 named Toast / Apple / Biscuit / BadApple / Honey (defaults under the project's
      edits), each food its own NPC sprite $58-$5C (16 × 16 pictures, `editor2/assets/foods/`), the
      meat prop $5F = the Apple, bank $77 `NpcDrawPlain` holds those one-frame objects on frame 0;
      off = the game's bytes in both regions. The battle draws no meat (animation $2C is the note —
      the audit's "flying meat" was wrong, KEY_LESSONS S172). Items tab tick; the sprite picker
      lists the foods. r2: the pictures in the game's pickup style; each food its own gate-floor
      pickup icon (VRAM bank 1, bank $77 entries 33 / 34); the pictures drawn in the Items tab
      (`gamedata.food_art`, Apply / Restore default). *Accept (machine):* `tools/walk_foods.py`
      52 / 52 with r3's `descs` (`--negative` 12 FAIL), test_compiler `test_s172`, test_app
      `s172_foods`. *User accept:* r2 confirmed 13:17; r3 `DWM-S172r3-foods-test.gbc` (the bag's INFO box) confirmed 19:19;
      r2 was `DWM-S172r2-foods-test.gbc` — the PANTRY GUIDE in Cities_FOUNT, food pickups in a
      gate past the Gate of Beginning; the editor's tick and drawing on the user's own project.
      Same session (the "outstanding fixes"): `editor2/tests/test_canvas.py` passes again (S168 page 2
      / S171 r4 matched Borrow drift — PROJECT_STATE "Found, NOT fixed" S171), the Balance stall
      above, and the NPC sprite tables re-sectioned in both trees (Iron Rule 6).

### ARC CAP — campaign-scale capacity (S133; user: "Actual romhack will have HUNDREDS OF CUSTOM ROOMS")
User direction (S133): distinct places, each its own tileset ("Reusing tileset is NOT ideal
at all"); vanilla stays as post-game with edited NPCs / scripts / flags (one stage per room is
enough); the arena, every service and the farm are ESSENTIAL — "build outwards + on top of
rather than replace"; the current project is POC and will be thrown away — "make
capabilities identical" (any place to any place, places in gates, new + edited gates…); a 4 MB
ROM is fine ("most people will use emulators"). The design + every measurement:
EDITOR_DESIGN §6.4; the engine facts: CROSSBANK_ROOMS "S133 capacity audit", ARCHITECTURE
"ROM banks $80-$FF (S133)"; the numbers: `extracted/capacities.json`. Order agreed S133: the
audit (done) → spill → 4 MB → regions engine → regions editor; S133 suggests CAP1 before
CAP2 (it is small, and the spill allocator should be written knowing banks $80-$FF exist) —
the user picks.
- [x] **CAP0 — the audit (S133, byte-neutral).** Walls measured (one-byte map id: 128 places,
      `$EA`; one bank per data class: the POC filled $60 / $64 to 79 %; no whole bank free),
      the cost of a place (≈3-4 KB; vanilla copies 2-3.4 KB of scripts), every stored map id,
      the commit, the exit buffer fire → commit (PyBoy), script reads across a commit
      (PyBoy), 4 MB (built, booted, a far call ran in bank $80). The `$EA` ceiling is now
      enforced (`project.CUSTOM_MID_MAX`). Annotation: `wMapIDMirror` / `wInGateworldMirror`,
      the RST_28 artifact.
- [x] **CAP1 — 4 MB ROM.** **Built S134; USER-CONFIRMED 2026-10-09 (S135 start)** (user: "Ok that sounds fine.
      Proceed" after the downsides list). Every patched build is 4 MB: `patches/game.asm`
      INCLUDEs the compiler-generated `patches/bank_ext.asm` (emitter `ext_banks`: a section +
      self-ID byte per bank $80-$FF; `emitters.ext_bank_files` = CAP2's hook for place
      banks), `HeaderROMSize` `$07`; the staging lists find new bank files by rule
      (`verify_integrity._NEW_FILE_RE`, `builder._patch_lists`) and `build_rom` removes every
      generated file it created (a latent leak — KEY_LESSONS S133/S134);
      `validate_custom_data.check_banks` (verify check 6 + every editor build): 4 MB,
      `$0148` = `$07`, every bank $80-$FF and every changed bank starts with its number. Pin
      `807d9668…` (patched) — the example differs from the S129 pin only at `$0148` /
      `$014D` / `$014E-F`; the user's project built 2 MB vs 4 MB from the same code: the same
      four bytes. *Accept (machine half) MET:* PyBoy on the user's project + `.sav` (4 MB):
      CONTINUE, a custom room's entry scene + its door, the GreatTree redirect, the field
      menu, a real gate entry + a battle fought out, a JOURNAL save in a custom room + a
      reload into the same tile; every bank switch logged at the 23 ROM0 `ld [$2100], a`
      sites — 201,868 switches, 63 banks, highest `$7E`, **none ≥ $80** (the 2 MB build: the
      same set) — so no code relied on 2 MB bank mirroring. A far call executing in bank $80
      was measured S133 (scratch probe); the first REAL tenant is CAP2's place banks (the
      original acceptance's "compiler-emitted bank $80 entry from a real call site" moves
      there). *User half:* the test ROM in SameBoy.
- **CAP2 — the spill (split S135, user: "whatever works").** The S133 box bundled four
      independent changes; measured on the user's 11 rooms: $60 79 % / $64 79 % / $67 55 % / $17
      3,259 B free — the class banks bind at ~14-15 such rooms. Three boxes (S136: + CAP2d, bank $6C split off CAP2b; S137: + CAP2e, stale saves — built S138 with the room songs past $7F), each its own test ROM. **S139: every box built (all user-confirmed; d S139) — no per-room data class is bound to one bank any more below 128 places; next = CAP3 (regions).** **S140: CAP3a built (regions; USER-CONFIRMED) — bank $71 binds next at ≈950 places (15 B a place, CAP5).** **S141: CAP3b built (the game's own moves walked in region 2; USER-CONFIRMED 2026-10-11 10:18 ("Everything works", r3)) — next = CAP4.** **S142: CAP4 split a-d; CAP4a built (scale + safety; USER-CONFIRMED 2026-10-11 14:24 "Yeah seems ok") — next = CAP4b.** **S143: CAP4b built (places by name; USER-CONFIRMED 2026-10-12 14:09) — next = CAP4c.** **S144: CAP4c built (kept room states; USER-CONFIRMED 2026-10-12 14:09) — next = CAP4d.** **S145: CAP4b + CAP4c USER-CONFIRMED 2026-10-12 14:09 ("Cap4b/4c seems to work. Will come back later if I find something"); CAP4d built (the Capacity tab + two meters; the arc's acceptance as a machine run — a fresh 160-room project made in the editor, built, walked in PyBoy; USER-CONFIRMED 2026-10-12 17:16 ("Confirm everything works")) — next = CAP5 (the per-region step counters first) or the `$3E` decoder box.** **S146: CAP5's
      first box built (screens per group: one-state screens share one zero byte + new rooms move on
      at 90 %; USER-CONFIRMED 2026-10-13 18:23 ("Yes seems fine")) — next = the `$3E` decoder box, or
      the next CAP5 ceiling as it binds.** **S147: the S147 audit measured every CAP5 ceiling against
      a campaign of hundreds of places — songs bound first (the 11th DWM2 song stopped the user's
      project); CAP5's songs box built (one id per song, songs in any bank; USER-CONFIRMED 2026-10-15 22:12 ("everything works")); the
      user: "the rest seems very reasonable in terms of current limits and unlikely to be an issue" —
      next = the `$3E` decoder box, or the next CAP5 ceiling as it binds.** **S148: the `$3E` box built
      (where a script ends — one rule from the handlers; Make editable copies past `$16`; the script
      banks re-annotated; USER-CONFIRMED 2026-10-16 ("I confirm S148 works")) — every ARC CAP box is
      built; CAP5 stays open for the next ceiling that binds.** **S149: CAP5's battles box built (USER-CONFIRMED 2026-10-16 22:59 ("yep fixed. Give final files. Everything works"))
      (enemy rows past 640, battle lists past 128, a project row's own creation gender — the
      constructor's two unbounded original lookups fixed; + the arc's loose ends: the S148
      room-states harness race, room holes in the editor, the S141 checks not walked then; NOT yet
      user-tested).**
  - [x] **CAP2a — LZ streams: layouts, attr maps, tilesets past $64 / $67.** **Built S135;
        USER-CONFIRMED 2026-10-09 12:59 ("Yep all good can confirm").** Compiler-only (`DecompressTileLayout` takes the bank from every
        reference — ARCHITECTURE "LZ stream banks (S135)"): `Project.stream_plan()` first fit
        (home bank, then the open overflow banks, else the next bank $80+), `emit_stream_banks`
        → `patches/bank_0xx.asm`, meters. A project that fits is byte-identical (pins
        unchanged). *Accept (machine half) MET:* `tools/census_stream_banks.py` (48 generated
        rooms, 346 streams over $64 / $67 / $80-$86: all decode from the ROM; PyBoy 12 screens
        == the preview); the test ROM's 16 OVERFLOW HALLS × 3 screens == the preview on the
        user's save. *User half:* MET — `DWM-S135-overflow-test.gbc` in SameBoy. Also fixed: a room's
        undefined screen inside its size crashed (PROJECT_STATE Open defects S135).
  - [x] **CAP2b — place banks: scripts, text, NPC / exit / step lists, state rules, casts,
        tile patches.** **Built S136; USER-CONFIRMED 2026-10-09 15:14 ("Confirm everything seems to work")** (user: "Continue on the 4 mb
        expansion" → the audit → "1) Yes ok [bank $6C split off as CAP2d] 2) Sure [the ECHO
        ROOMS test ROM]"). Bank $60 entries 0/1/2/4/5/8/9/10 are forwarders: on EVERY call
        `PlaceOf` reads the place's home bank + index from `PlaceDirectory` (map id for steps /
        lists / rules, the script TYPE for script words and tile patches, `TextSectionBanks`
        [`$C822`] for text) → `wPlaceIdx` ($D50A) → `PlaceGo` calls that bank's reader entry (a
        local jump for bank $60). Every home bank carries the pinned reader block
        (`templates/place_readers.asm`; at `$4001` of a place bank, suffix `_Pxx`); globals stay in
        $60 (skill scripts type `$FF`, `VanillaExitExtTable`, `VanillaNPCExtTable`, entries 3 / 6 /
        7 / 11 / 12). No cached `wPlaceBank` (S135 decision kept). Compiler: `places.plan` — blocks
        (a room's scripts + patches + rules + cast + screens + lists, never split) then text
        sections, first fit from $60 into banks $80+ after the stream banks (`_take_ext_bank`);
        auto text ids start a new section before one passes 12,288 B. ARCHITECTURE "Place banks
        (S136)", PROJECT_COMPILER §2.45. *Accept (machine half) MET:* a generated project whose
        scripts / text exceed bank $60 builds (`census_place_banks.py --make-spill 40`: 8 banks,
        20,975 forwarded reads == the ROM bytes); PyBoy on the user's save in the S136 demo: NPC
        talk, an entry cutscene with a tile patch, YES / NO, doors (stairs) both ways, a battle,
        save / reload — in a bank $60 room AND a place-bank room ($81, texts from $82-$84); the
        example's and the user's projects behave the same (pins move once by design: example
        `05b8973d…`, user `341a5188…`, patched; warp A/B of every screen of the user's 11 rooms:
        script words / texts / lists identical). *User half:* MET — `DWM-S136-echo-test.gbc` in
        SameBoy.
  - [x] **CAP2c — palettes + render tables out of bank $17.** **Built S137; USER-CONFIRMED 2026-10-09 20:39 ("great please hand off files", after r2)** (user: "Continue on the 4 mb expansion" → the audit (bank $17 binds at
        ≈35-40 rooms: the user's 11 rooms used 1,378 B of its 3,259 B free, the S136 demo left
        1,371 B) → "1) Sure [CAP2c first] 2) Copies fine [a palette copied per room] 3) … just do
        the most robust thing [borrowed vanilla palettes stay in bank $17] 4) Sounds good [the
        TINTED HALLS test ROM]"). The rows + 32 B palettes are part of each PLACE BLOCK (not a
        palette bank): bank $17 `CustomAttrCheck` far-calls bank $60 entry 13 `PlaceFwdRender` →
        the home bank's `CustomRenderCopy` (state rules first, counter clamped to the last state)
        → a one-room WRAM table (`wRenderTable` … `wRenderPal`, 43 B) the unchanged walk reads;
        a borrow = pointer bit 15 (read in bank $17). ARCHITECTURE "Room colours in the place
        banks (S137)", PROJECT_COMPILER §2.46. *Accept (machine half) MET:* bank $17 no longer
        grows with the project (4,651 B free in every build); `census_place_banks.py` render
        checks through bank $17 entries 0 / 1 (S137 demo: 147 screen-states over $60 / $81, every
        state reached, 0 mismatched); PyBoy on the user's save: the demo's 64 screen-states ==
        the editor preview, the painter's YES → state 1 colours and back (halls in $60 and $81),
        colours restored after the field menu / a talk battle / the library (24 / 24), stairs
        $60 → $81, a JOURNAL save + reload in a painted place-bank hall; the user's 33 screens
        S136 vs S137: palette buffer + picture identical; pins move once (example `c31750e9…`,
        patched). *User half:* `DWM-S137-tint-test.gbc` in SameBoy — all good except the
        library (a project librarian talked to from below showed its two-box lines twice — a
        S126 lowering gap, fixed r2: op `$3C`); r2 `DWM-S137r2-tint-test.gbc` USER-CONFIRMED 2026-10-09 20:39 ("great please hand off files", after r2).
  - [x] **CAP2d — a room's own animated tiles past bank $6C (split from CAP2b, user S136: "Yes
        ok").** **Built S139; USER-CONFIRMED 2026-10-10 14:40 ("Confirmed - everything works")** (user: "Continue on the 4 mb expansion. I confirm
        s138 all worked on testing" → the audit (bank $6C holds every room's frames; it binds at
        ~15-80 animated rooms by style: a 4-tile drifting strip is 2 KB per row) → option A, the
        animation banks, + the TWINKLE CAVES test plan → "Sounds good. Proceed"). Bank $6C entry 0
        `CustomTileAnimate` is a FORWARDER: `TileAnimDirectory[wMapID − $6B]` = (bank, index) →
        a local jump to `TileAnimPlay` (bank $6C's own rooms) or `rst $10` to entry 0 of an
        ANIMATION BANK $80+ (`TileAnimPlay_A<bank>`, E = the index); every animation bank carries
        the pinned player (`templates/tileanim_player.asm`, 273 B) because the GDMA reads its
        frames from the bank it runs in. Compiler `tileanim.plan`: a room's groups + sequences +
        frames are never split, first fit in map id order — $6C, then banks from
        `_take_ext_bank('anims')` after the stream and place banks; a room bigger than one bank
        (~15.8 KB) is a build error naming it. ARCHITECTURE "Animation banks (S139)",
        PROJECT_COMPILER §2.48. *Accept (machine half) MET:* `tools/census_tile_anims.py` — the
        ROM tables through the directory == the model, the plan's bytes == the ROM, stub calls of
        bank $6C entry 0 for every map id `$00-$FE` reach exactly the room's bank with its index
        and restart its timers; in the game on the user's save every animated slot shows only its
        authored frames and every frame (the S139 demo: 14 rooms over $6C / $82-$86, 0
        mismatched; the negative control — the HBlank wait removed in the animation banks only —
        6,387 bad tile-frames, all in rooms of $82+, while the $6C rooms stayed clean); PyBoy on the
        user's save: the demo NPC → all 12 caves by the lamplighters (each names its real bank) and back,
        the field menu, a talk battle, the stairs cave 3 → 4 and
        back, a JOURNAL save in cave 11 (bank $85) + CONTINUE there — the frames step through
        their authored art after each; no frame dropped in any cave (600 / 600 field-loop
        passes); the user's two animated rooms play the same step sequence S138 vs S139 (run
        lengths identical). *User half:* MET — `DWM-S139-twinkle-test.gbc` + `DWM-S139-plain-test.gbc`
        in SameBoy.
  - [x] **CAP2e — stale saves: bound bank $71's per-room reads (found S137) + room songs past
        $7F.** **Built S138; USER-CONFIRMED 2026-10-10 09:14 ("I confirm s138 all worked on
        testing")** (user: "Continue on the 4 mb expansion" → the
        audit (CAP2d binds late; the stale-save hang; the S64 music cap at `$7F` = a project's
        22nd room) → "1) Sure sounds good [CAP2e + the music lift now, CAP2d next] 2) Whatever is
        the most robust for a NEW romhack … 3) Sure [the SONG GROTTOS + plain-project ROMs]").
        A custom map id with no place (past the last room, or a PLACEHOLDER = a deleted room's
        id, `CustomRoomFlagsTable` bit 7) — bank $71 `StalePlace`: entry 0 reads the Castle's
        record, entry 5 returns `$81`; the CONTINUE loader (bank $15, same size, over a DEAD
        vanilla gate-save relocation) far-calls NEW entry 10 `ContinueCheck` → `HubWarp`
        `HUB_CONTINUE` 7: the save starts at home (the hub's room + its arrival scene, else the
        Castle throne room healed, `$D92B` untouched) — the stale room is never loaded. Room /
        battle song tables 256 rows, no `cp $80` (the S66 A′1 follow-up). ARCHITECTURE "Stale
        places at CONTINUE (S138)", PROJECT_COMPILER §2.47, CROSSBANK_ROOMS "S138 sites".
        *Accept (machine half) MET:* `tools/census_stale_places.py` — every per-room reader for
        vanilla ids / places / placeholders / ids past the end: 0 mismatched (user's project
        2,791, + a deleted room 2,802, S138 demo 2,619; the S137 build: 274 mismatched); PyBoy:
        the user's save JOURNALed in demo room `$85` CONTINUEs in a build of the user's 11-room
        project in the Castle throne room (14, 5), healed, then saves and reloads normally; with
        a hub → the hub cell + "Your saved place is gone now."; a save in a then-deleted room
        (`$72`) → the Castle; the same save in the build that has the room → that room; the 16
        SONG GROTTOS' room songs + 4 battle songs (`$78`, `$80`, `$82`, `$85`) == the project.
        *User half:* MET — `DWM-S138-song-test.gbc` + `DWM-S138-plain-test.gbc` in SameBoy.
  - [x] **Tool drift: `tools/audit_wram.py` (found S137).** Broken since S102 (a `ds` with an
        `EQU`) — S137 taught it EQUs; its selftest now FAILS: the `$DE74` scratch block classifies
        A′ "rammap-span" (a `known_RAM_map` span over `wRoomRecScratch` … `wCustomRoomFlag`).
        Find the span, fix the doc or the classifier, then regenerate `extracted/wram_usage.json`
        (stale since ~S100: it lacks every WRAM carve S102-S137).
        **DONE S140:** the span was the classifier reading OUR OWN `known_RAM_map` rows (the
        custom room state / scratch block) as vanilla evidence — `CUSTOM_ROW_MARKERS` excludes
        them; selftest PASS; `extracted/wram_usage.json` regenerated (S140 carves included).
  - (moved to CAP3, S135) the place header / `wPlaceAttr` far copy: below 128 places the
        per-room tables of banks $71 / $76 / ROM0 `$26DD` do not overflow ($71 ≈ 60 B a
        room — measured S140: 15 B); they break only when ids repeat across regions. (S140:
        no header / far copy — the tables are indexed by the place number, CAP3a.)
- **CAP3 — regions (places beyond 128) (split S140, user: "Sounds good").** The S135 box: `wMapRegion`
      (saved, new game 0), the commit resolving link slots (`wExitLinks`, from `$FD <region>`
      prefixes) / global ids / `wWarpRegion` / unchanged, counters per region, the caches
      dropped on a change, `TileAnimDirectory` re-keyed, region-carrying hub / gate-insert rows,
      the gate boss region, `GateBossWin`, the script warps, Play here, automatic regions.
      (S135 had planned a place header / `wPlaceAttr` far copy; S140 instead keeps every table
      where it is, indexed by a 16-bit PLACE NUMBER — user: "Sounds good".)
  - [x] **CAP3a — the regions engine + compiler.** **Built S140; USER-CONFIRMED 2026-10-10 21:26
        ("I confirm everything works").** A place = (`wMapRegion`, `wMapID`); a project mapID
        carries the region in its high byte (`$16B` = region 1's `$6B`); region 0 = the ids
        written today, later regions automatic (`next_free_mapid`). NEW pinned
        `templates/place_number.asm` (`PlaceNum<bank>` from `RegionTable<bank>` +
        `GlobalPlaceIds<bank>`) in banks $60 / $6C / $71 / $76; link ids `$EB-$FE` (S135
        planned `$F0-$FE`); bank $73 `RegionCommit` / `RegionEnter` (counters
        `wCustomStepRegional..$CFFF` zeroed, `wNpcColourMap` / `wTileAnimRoom` dropped) + entry
        22; hub rows / gate-insert rows carry the region; the gate boss region (bank $16 nops →
        bank $71 entries 11 / 12, `GateBossRegionTable`); script warps get
        `write_ram wWarpRegion, region + 1` (no new command — the 255-entry command space is
        untouched); the arena copies = region-0 GLOBAL places; the save "X2" + region; per-place
        song rows; Play here / playback set `wWarpRegion`. ARCHITECTURE "Regions (S140)",
        PROJECT_COMPILER §2.49, CROSSBANK_ROOMS "S140 sites".
        *Accept (machine half) MET:* `tools/census_regions.py` — the user's project in 4 regions
        (337 places) 2,796 + place banks 12,587 + stale 3,670 checks, the example in 4 regions
        (329) 2,717 + 9,775 + 3,714, the demo 614 + 7,076 + 3,574 — 0 mismatched; `--negative`
        1; `census_tile_anims` demo + in game 1,374, 0. PyBoy on the user's `.sav`: doors within
        and across regions both ways, a script warp into each region (the same map id `$76`
        four times), a battle returns to its region, JOURNAL + CONTINUE in region 3 (the plain
        build → the Castle), a vanilla room entered from region 3 keeps it, a vanilla door
        redirect → region 0, the arena lobby (global) from region 3. *User half:* MET —
        `DWM-S140-compass-test.gbc` + `DWM-S140-plain-test.gbc`.
        - [x] **(FOUND + FIXED S162 — a census defect, not a ROM one) `census_regions`'s
          `gate_insert` check fails 1 on the example in 4 regions** (`test_compiler --rom`, "ROM
          S140: census_regions"): `('gate_insert', 'gate_rotation', (0, 3, 0), (109, 0, 0))` — the
          example's `gate_rotation` row is a 50 % chance (`custom.gate_inserts`, Villager floors 2-3,
          `once_per_dive`), but the check stub-calls bank $71 entry 4 once and expects the insert;
          the roll depends on the RNG in the reloaded state. Identical on an untouched HEAD
          worktree in the S162 environment (PyBoy 2.9.0), so not caused by S162; S161's run passed.
          (The tuple is (got, want): got `wMapID` 0 / region 3 as poked = no insert; want `$6D`.)
          Fixed: a row below 100 % is called from fixed RNG seeds until its roll hits (the check is
          about where the insert sends the player) — 1,117 / 1,117; TOOLS_AND_DATA S162.
  - [x] **CAP3b — the rest of the S135 acceptance, in game.** Play here into a region 1+ room
        (the poke is in, S140 — play it in the editor), the story-state model
        (`census_story_state` / the story-point game state) with regions, and the PyBoy
        acceptance not yet walked: the hub from each region, a place served in a gate from
        another region, a world, the arena copies from two regions, the breeding ceremony
        return, a WarpWing home from regions 1+ (the census covers the tables of the first
        three).
        **Built S141; USER-CONFIRMED 2026-10-11 10:18 ("Everything works", r3)** (user: "I dont really understand the story state hub
        and arena stuff or why all this is necessary" → the plain version: the game moves the
        player by itself at a lost battle, a WarpWing, the breeding ceremony, a gate's served
        room and boss floor — each must keep the region → a SMALL test → "Sure go ahead, check
        CAP3b."). The story-state item is DROPPED: `story_state.py` is flags + the vanilla step
        counters, with no map id or region in it. *Accept (machine half) MET:* NEW
        `tools/walk_regions.py` on the S141 demo (`examples/s141_dial_demo/`, the DIAL HALLS:
        region-2 rooms with region-0 decoys of the same map ids) and the user's save — 47 checks,
        0 failed: a loss in region 2 and in region 0 → the hub in region 2 (gold halved, the
        arrival line); Grandpa's BREED and HATCH ceremonies (`$08`) → back in the region-2 room;
        a region-0 portal → a region-2 room served on floor 2 → the WarpWing on floor 3 → the
        hub; the WarpWing on floor 1 (region 0) → the hub (region 2); the boss floor in region 2
        → the gate cleared (`$17C1`, `GateBossWin` with the region) → home by a script; the hub
        off → the Castle; Play here from a new game / the save / a story point into regions 0
        and 2 — 9 / 9. Negative control (`--negative`: `HubWarp` loses the region) — the two
        cross-region moves home FAIL (land in the region-0 decoy). **Found + fixed:** Play here
        from a save standing in a place the build lacks stayed in the Castle (the playback base
        state was saved before `ContinueCheck`'s warp home ran — `playback._continue_save` now
        waits; KEY_LESSONS S141). **Not walked (scope agreed S141):** an arena match from two
        regions, a world in regions ≥ 1, a JOURNAL save inside a dive in region ≥ 1 (their
        tables: the S140 census). **Walked S149** (`tools/walk_battles.py` THE FAR WING, region 1,
        on the user's save): the arena from region 1 (the lobby keeps the region; 3 matches won;
        its door out) and from region 0 (GreatTree's redirect door); a world whose rooms are in
        region 1 (portal, its door, a battle, out); a room of region 1 served on a gate floor, a
        JOURNAL save there + CONTINUE → that room in region 1, inside the dive again (gate 45
        floor 2). *User half:* `DWM-S141-dial-test.gbc` in SameBoy — r1: "After
        breeding, an NPC disappears and the one in the lower right corner glitches and becomes
        letters" → r2 (the sheets reloaded at the close) → "its still glitching WHILE menu is
        open" → **r3** (`DWM-S141r3-dial-test.gbc`): every windowed screen (shop, Vault, farm, eggs,
        namer, Grandpa, a master, "Take…") loads its window tiles over NPC sprite
        sheets 3-5 at `$8800+` (VRAM bank 0) — a custom room's sheets 3-5 now live in VRAM bank 1
        (bank $77 entries 12-15; PROJECT_COMPILER §2.40 "S141"; measured: every NPC piece on screen
        during and after each menu == its room-load bytes; `--negative-sheets` FAIL). USER-CONFIRMED 2026-10-11 10:18 ("Everything works", r3).
- **CAP4 — the editor for hundreds of places (split S142, user: "Ye sounds good").** Places by
      name (no map ids shown), "Make editable" copies ONE stage of a vanilla room by default
      (the user's post-Starry Night rooms), meters per data class + the whole ROM, the World tab
      at that scale (search / filter), help. *Accept (the whole arc):* the user builds a fresh
      project in the editor past 150 places. The S142 audit (a 311-place project = the user's
      project + 300 copies of its ordinary rooms made with the editor's own Copy — own layouts
      and tileset copies; it builds, 4 MB, 43 of the 128 new banks, three regions — driven in
      the real editor offscreen): opening 28 s (the user's 11 rooms 4.6 s; 29 compiler Project
      builds, each a deep copy of the whole project), every structural edit 0.5-2 s, undo memory
      14 MB per step with no limit, the World tab 4-6 s per show and a hairball; painting and
      switching rooms fast; ~30 places in the app print map ids; every room picker is a plain
      drop-down of every room; names are not unique (only the hidden id); Copy room SHARED its
      scripts / texts / door ids with the original (a copied NPC's words edited the original's —
      measured; a copied breeder made the project unbuildable). User answers S142: copies never
      share talk ("Yes ok"); named AREAS for rooms ("Yes all named"); vanilla map ids hidden too
      ("Hide"); destinations: "Whatever you think is best" → the stored `room:$XX` (the room's
      permanent number, what a save holds) stays, the editor never shows it; Make editable's one
      stage = CAP4c (explained to the user S142: a copy that follows the original story's
      counters shows the START-of-game look forever in a new romhack; one post-game stage +
      dropping scripts no NPC of that stage uses is the suggestion — answer at CAP4c).
  - [x] **CAP4a — scale + safety (byte-neutral, no test ROM).** **Built S142; USER-CONFIRMED
        2026-10-11 14:24 ("Yeah seems ok", S143 start).** Copy room gives the copy its OWN scripts + texts (any form: talk,
        conversations, shops, services; explicit `text_id`s dropped) and OWN doors (new ids,
        unconnected); generated quest scripts (`quest:` / `entry:`) and custom quests stay with
        the original; the room's attr refs are copied too (they were shared since S94). Speed:
        one shared compiler model per document revision (`Document.model_project`; touch() /
        the session bump the revision), pickled + interned undo snapshots
        (`document.Snapshot`: a step keeps only the items it changed), O(1) verified id lookups
        (`Document._index_of`), the text-size memo (`places.text_entry_size`), the
        `_payload_bytes` fast path (byte counts identical), the bank meter measures in a
        background thread, hidden tabs (Cutscenes, Import art, Music) refresh on show, the
        World tab's spring layout in numpy with the rooms' places kept between redraws.
        *Accept (machine half) MET:* the 311-place project opens in 4.3-5.4 s (3 Project builds; the user's
        11 rooms 2.8 s, was 4.6),
        add NPC / rename / new room / undo 0.1-0.25 s, 20 renames +0 MB, World tab first show
        1.3 s then 0.4 s; `test_app` `s142_scale` (300 copies of the example's rooms: open,
        10 rename steps' new bytes, undo, World tab, a moved room stays, the meter) +
        Copy-room checks; every room of every example project + the user's copied and validated
        (229 copies, 0 new errors); test_compiler `--rom` ALL 1507 PASSED, test_canvas `--rom` PASS,
        verify_integrity PASS; the S141 and S142 code build the 311-place project and the user's
        project to identical ROMs. *User half:* the editor on the user's project (Copy a room
        with talk, edit the copy's words; the World tab; a long editing session).
  - [x] **CAP4b — places by name.** One searchable place picker everywhere (doors, routes,
        conversation moves, gates, arena, world, import, cutscenes), unique room names (New /
        Copy / Rename suggest "Cave 2"), no map ids or regions shown (vanilla rooms by name
        too), named AREAS (folders in the Rooms list, a World tab filter), the Rooms list with
        search, the World tab's search / filter / "this room and its neighbours".
        **Built S143; USER-CONFIRMED 2026-10-12 14:09 ("Cap4b/4c seems to work")** (user: "1) Yeah seems ok 2) view show in case I want
        them 3) One level 4) Yes 5) No keep so I know wtf it is"). Byte-neutral, no test ROM.
        NEW `core/place_names.py` (every stored place reference in words; the game's rooms
        named uniquely — the eight unused ids that hold the Castle's room data "Castle (unused
        copy 1-8)", `$5F` "Gate Floor: Item Shop (unused copy)"; `room_ref` / `mid_ref` in
        messages; `SHOW_IDS`), NEW `app/place_picker.py` (`PlacePicker` + `ask_place`: all 28
        room choices), NEW `app/rooms/room_tree.py` (area folders + search); `Document`
        unique names (+ the on-open rename), areas (`custom.rooms[].area`,
        `custom._editor.areas`, editor-only); View → Show technical ids; the World tab's
        Find / Area / neighbours; script-warp edges keep their region. Also (user's flag): the
        Arena Battle copies' sprite warning — measured in PyBoy on the user's save (the room's
        NPCs ARE the party; ≤ 24 pieces, none dropped) → `formats.party_walks`.
        *Accept (machine half) MET:* `test_app.s143_names` — the example + 300 Copies in 3
        areas, regions 0-2: every tab (hidden pages too), a region-2 room, a game room, 10
        place dialogs and 627 validation warnings show 0 map-id texts (the same scan on the
        S142 code: 4,968 — the negative control; the user's project: 0); the picker fills 411
        places in ~6 ms and finds by typing; areas / search / World filters; unique names;
        Show technical ids; `test_compiler.test_s143` (12); the user's project and a 311-place
        3-region copy with areas build the same ROMs on the S142 and S143 code. *User half:*
        the editor on the user's project (rooms by name, areas, the picker, the World tab
        filters, View → Show technical ids).
  - [x] **CAP4c — Make editable copies one stage** (post-game by default; "every stage,
        following the story" kept), scripts no NPC of that stage uses dropped (the S142
        measure: Castle 5.2 → 4.8 KB, GreatTree 2.1 → 1.9, Farm 2.3 → 1.2, Arena Lobby
        2.9 → 1.9 of scripts).
        **Built S144; USER-CONFIRMED 2026-10-12 14:09 ("Cap4b/4c seems to work")** (user: "Uhm do you mean room states?" — yes, the
        word is ROOM STATES; "I am also going to edit boss rooms potentially, those have boss
        beaten states" → "1) Yes I want to be able to select states and play with states,
        vanilla and custom 2) yes of course is should stay [a beaten state after a save] 3) Yes
        [talk answered at the moment] … MAYBE Ill even add 1 more new greattree state for
        postgame-postgame"). Grew from "one stage" to KEPT STATES: Make editable opens a dialog
        (`app/rooms/states_dialog.py`) — every screen's states as pictures with their people,
        ticks + "starts here", a moment of the original story proposing them (after Starry Night
        for a town room, "about to do its gate" for a boss floor; + the states the room's own
        scripts reach from there), "Every state, following the original game's story" kept;
        Keep states… for any room with states; a state the room's own scripts switch to is
        remembered by a project flag + a state rule; talk answered at the moment; unused scripts
        dropped (positional table → a stub); ▶ Play here starts in the state shown.
        NEW `core/room_states.py` (PROJECT_COMPILER §2.52); byte-neutral for existing projects.
        *Accept (machine half) MET:* `tools/census_room_states.py` — the 101 game rooms copied
        with every state and with the defaults: every kept state == the reference's picture and
        entry bytes, 0 mismatched (`--negative` fails), scripts 51,412 → 30,140 B, the 101-copy
        project builds; `tools/walk_room_states.py` on the user's save — every kept state of the
        101 copies loads the same people / exits as the original state (780 checks, 0 failed;
        the kept bedroom first hung the game — the story model's "post-game" lacked the
        ending: `story_state.run_ending` now plays the measured ending, KEY_LESSONS S144) and the
        Villager copy: boss fought and won, the
        remembered flag on, a JOURNAL save, CONTINUE → the beaten state (9 checks; `--negative`
        without the rules: the dragon is back, 1 FAIL); Play here's state through the playback
        engine (the copy in state 0 / 1, GreatTree in state 2). *User half:* the editor on the
        user's project — Make editable a town room and a boss room, Keep states… on the
        GreatTree copy, ▶ Play here in a chosen state.
  - [x] **(found S144) the script decoder ends a script at op `$3E`** (`script_ops.TERMINAL`), but
        the handler yields and the game RESUMES after it (measured: the Farm's script 0 sets
        `$00E5` right after its `$3E`; `story_state.run_ending` adds it by hand). Fix: drop `$3E`
        from TERMINAL (check every other TERMINAL op against its handler the same way), then
        re-run `tools/census_cutscenes.py` (scenes / steps change), the flag index's
        "check-only" list, and story_state (the hand-added `$00E5` must then come from the
        decoded Farm script). Its own session: the saved cutscene census changes.
        **Built S148; USER-CONFIRMED 2026-10-16 ("I confirm S148 works")** (user: "1) Yes 2) Do now 3) replace 4) Test room +
        machine check"). The rule from the code: a script ends only where every path of the handler
        clears `wScriptStateFlags` — `$0F $3A $3B $43 $4F $58` (`script_param_counts.py`
        `ends_script`; `script_ops.TERMINAL` checked against it, verify check 5); `$3E` and `$16`
        yield. The decoder's 8 longer scenes (+51 steps), `$00E5` decoded (flag index, story_state),
        `entry_caller` never the scene itself. **Found + fixed (same class):** the copy tool
        (Make editable, `tools/extract_room.py`) stopped at `$16` and laid copies out by address — the
        Castle / Starry Shrine / Priest floor copies fell into another scene; old copies are repaired
        on open (`clone_scripts.py`; an edited site is reported). **Also (user: "Do now"):** the
        script banks $0C-$0F re-annotated from the decoder (`recomment_script_banks.py`, verify check
        5; the S43 comments put text previews on ~5,100 parameter words). PROJECT_COMPILER §2.56,
        BANK04_SCRIPT_ENGINE "Where a script ends (S148)". *Accept (machine half) MET:*
        `census_cutscenes.py` `yields` / `after_end` (every `$3E` / `$16` the game ran resumed; 0
        words after an end op); `tools/walk_replicas.py` on the user's `.sav` (THE REPLICA HALL): 16
        checks, 0 failed — the Castle copy runs the original Castle's 44 script words and gives the
        Herb, the Priest copy's heal ends with restore_bgm; `--negative` (copies by the old tool): 7
        FAIL; an old-tool demo opened by the S148 editor builds the same ROM as the fresh one.
        *User half:* `DWM-S148-replica-test.gbc` in SameBoy (the REPLICA GUIDE in Cities_FOUNT) +
        the Cutscenes tab on GreatTree (the scene after the night sky).
  - [x] **CAP4d — the Capacity page + help**, then the arc's acceptance (a fresh project past
        150 places): the whole ROM (≈2.3 MB for content), bank $71 (≈950 places), the
        secondary ceilings (story checks 256, commands 255, flags 1,965, encounter lists 128,
        breeding pools 100, new gates / worlds 64, enemy rows 640, songs …); the always-full
        spill-bank bars ($60 / $64 / $67 / $6C) replaced.
        **Built S145; USER-CONFIRMED 2026-10-12 17:16 ("Confirm everything works")** (user: "1) Cap4b/4c seems to work … 2) Sure [the
        `$3E` box later] 3) Sounds good [a Capacity tab + two meters] 4) Perfect [rows in words,
        the fullest room by name, banks only with Show technical ids] 5) Do a machine version. I
        dont have time to make a fake 150 room project"). NEW `editor2/core/capacity.py` (the
        report: ROM space = banks $60 / $64 / $67 / $6C + $80-$FF, 2.06 MB; rooms of ≈ bank $71's
        free / 15 — measured +15 B a place, +3 in $76; "about N more rooms like your average
        one"; 24 rows with the build's own counts; PROJECT_COMPILER §2.53), NEW
        `app/capacity_tab.py`, `app/space_meter.py` = ROM space + rooms + ⚠ (the six bank bars
        gone), help NEW `81_capacity.md`. *Accept (machine half) MET:* NEW
        `tools/walk_fresh_project.py` — the real editor window made a fresh project (File → New
        project, THE ATLAS HALLS: 160 rooms, own tilesets, 2 × 2 and two 4 × 4 rooms, guides,
        stairs, the GreatTree's Well door, areas, songs; one undo step a room), saved, re-opened
        (4.1 s to a ready window), measured, built by the window (4 MB; rooms 129-160 in region
        1); PyBoy on the user's save: 405 checks, 0 failed (every hall + every screen of the
        4 × 4 halls == the preview, every guide's words, stairs and script warps across the
        128-room boundary, the Well door, songs, JOURNAL + CONTINUE in hall 140); `--negative`
        (two tileset pointers swapped in bank $88) fails exactly those halls;
        `census_place_banks` 5,591 + `census_stale_places` 1,835, 0 mismatched. **Found + fixed:**
        opening that project took 22 s on the S144 code — the first space measurement
        LZ-compressed every distinct stream (16 s; S142's probe was Copies — memo hits) and
        held the interpreter: `tools/compress_tiles.py` `_Matcher` (byte-identical: 863 streams +
        300 random shapes, the whole 4 MB ROM; `--selftest` in verify check 5), the meter's first
        run after the window is up, the arrival migration's door index. **Found (measured), not
        fixed:** the per-region step-counter ceiling (CAP5 first item); custom rooms take 16
        screens (the S91 "8" was never true). *User half:* `DWM-S145-atlas-test.gbc` in SameBoy
        (the Well door → the halls, the guides' warps, the 4 × 4 halls, a JOURNAL save in hall
        140) + the Capacity tab on the user's project.
- [ ] **CAP5 — secondary ceilings (as they bind).** (S140: + bank $71's per-place tables, 15 B a place → ≈950 places; the regions' id space is 63 × 128.) Story checks 256 / commands 255, named
      flags 1,965 (WRAM-bound), project encounter lists 128, breeding pools 100, own-
      animation groups 32, screens per room 16 (S145: the "8 in the schema" was never true), screens
      WITH STATES per group of 128 rooms 640 (S146; one-state screens are free), songs 95 (S147: one
      id a song, any bank) — EDITOR_DESIGN §6.4 E. Measure a real project's need first; lift each in
      its own box. The Capacity tab (S145) shows each with the project's own count. **S147 audit
      (against a campaign of hundreds of places, "each its own music"): songs bound first (box
      below); then the project's battle lists 128 with enemy rows 640 (bank $6B, one full bank; 5
      rows a list) at ~128 places with battles of their own; flags 1,965 at ~500-650 rooms if 3-4 a
      room; story checks 256 / steps 255; new gates + worlds 64; ROM space ≈660 more rooms at the
      user's average 3.2 KB a room; bank $71 ≈957 rooms. User: "the rest seems very reasonable …
      unlikely to be an issue".**
  - [x] **(found S145, measured) screens per region — 640 step counters.** Every screen of a
        custom room gets a one-byte counter (`Project.step_counter_allocation`, one-state screens
        too) and a region's counters share the 640-byte area `$CD80-$CFFF` (§2.6 / §2.49): 128
        rooms × 6 screens (768) stop the build, and `Document.next_free_mapid` fills region 0 by
        map ids, not counters — a campaign of big town rooms hits this before 128 rooms. Options
        to weigh with the user: (a) a one-state screen needs no counter (the S133 design note —
        it would read a shared zero byte; check every reader / writer of a screen's counter
        label first: scripts `write_ram` it, the render row clamps it, the step reader does
        not); (b) the editor opens the next region when a room would not fit the current
        region's counters (editor-only, no engine change). Acceptance: 128 rooms of 6 screens
        build and play (PyBoy: every screen's state reads 0 / its rule).
        **Built S146; USER-CONFIRMED 2026-10-13 18:23 ("Yes seems fine")** (user: "1) Sounds good 2) Yes I also want (b) 3) Yes of
        course fix 4) Yes that's enough"). BOTH options: (a) a one-state screen whose counter no
        script names reads one shared always-zero byte `wCustomStepZero` (first free from `$CD80`;
        the original game's rule — 65 single-step screens read `$D998`, which nothing writes;
        audited S146: the engine only reads a screen's counter, rules write only existing states);
        (b) `Document.next_free_mapid` skips a group whose counters are 90 % used. Also fixed: Play
        here in the state shown for a room whose counters are EQUs (a later region) — the manifest's
        `step_counters` (`cutscenes.counter_address`). Compiler + editor only (PROJECT_COMPILER
        §2.54). *Accept (machine half) MET:* `tools/walk_counters.py` — 128 rooms × 6 one-state
        screens (+ 100 two-state rooms over two groups by (b) + a lever / tester room) built and
        walked on the user's save: 1,988 checks, 0 failed; `--negative` (zero byte poked) fails /
        hangs; censuses 26,037 checks, 0 mismatched; the user's project A/B S145 vs S146: 35
        screens identical. *User half:* `DWM-S146-user-test.gbc` (the user's project) in SameBoy +
        the Capacity tab / New room in the editor.

  - [x] **(found S149, measured) battles — 640 enemy rows, 128 battle lists, and project rows'
        creation.** The S147 audit's next ceiling: a project's own rows (bank $6B, one full bank)
        and lists (numbers 128-255) = about one original game's worth (it uses 487 rows and 128
        lists). The S149 audit found, by PyBoy stub calls, that the monster constructor (bank $14
        entries 2 / 3) gave project rows a fixed or junk GENDER (the original table has no bound:
        rows 519-532 always male, later rows junk) and, comparing only the low byte for a non-zero
        high byte, a rival tamer's master name (row 43 = EID 561) or the EGG flag (row 88 = EID
        606). **Built S149; USER-CONFIRMED 2026-10-16 22:59 ("yep fixed. Give final files. Everything works")** (user: "1) Yes 2) Sounds good 3) A … no reason to
        expand beyond vanilla funcitonality … 4) Yes fold in loose ends 5) Yes"). Rows up to 3,321
        (EIDs 519-3839; bank $6B, then BATTLE BANKS $80+), lists up to 3,968 (numbers 128-4095,
        16-bit in bank $76; its first 256, then battle banks), `progression.enemies[].gender`
        (rolled / male / female; a copy of an original row keeps its gender), bank $14
        `EnemyGenderCode` / `ForeignNamesGate` (same size, original rows unchanged); the battle
        JOIN = entry 3 `CreateJoinedMonster` (was `label14_401d`, "slot init/clear") running entry
        2's body; `EnemyGroupTable` = `$4A1D`, 512 B (the S130 "$4A0F, 526 B" was wrong).
        PROJECT_COMPILER §2.57, MONSTER_DATA "Project enemy rows" (S149). **Loose ends folded in
        (user: "Yes fold in loose ends"):** (a) the S148 `walk_room_states.py` 9 / 780 — a harness
        race: screens outside a room's view (Labyrinth 1, Forest Maze floors 1 / 2) are left by the
        game's own camera 5-40 frames after a warp (the originals too; no exit of the game names
        them) and the harness read 4 frames late; it reads at the arrival frame now: 789 / 789 on
        the user's current save; (b) room holes: Add screen fills the new rectangle's gaps, a
        gap-making removal is refused, old projects warn on open; (c) the S141 checks not walked
        (CAP3b, walked). *Accept (machine half) MET:* `tools/census_battles.py` (1,502 project rows + 600
        lists: 1,541 / 3,004 / 728 clean, the original special rows 4 / 4; `--negative` every class
        fails); `tools/walk_battles.py` on the user's save (THE MUSTER HALL + THE FAR WING): 53 (r2)
        checks, 0 failed; `--negative` (the S148 creation): 4 FAIL — a rival's name, an egg, gender
        50, a female row male. *User half:* `DWM-S149r2-muster-test.gbc` (r1 `DWM-S149-muster-test.gbc`: genders right, the joins came FAINTED — the demo rows' HP 1, fixed in r2) + r2's rule (the user: "0 HP should never be possible"): an enemy row's HP ≥ 2 (§2.57 r2) in SameBoy (the MUSTER GUIDE
        in Cities_FOUNT) + the Monsters tab's Gender column / the Rooms tab's screens in the editor.
  - [x] **(found S147, measured) songs — 95 ids, one per CHANNEL, two song banks.** S116 gave a
        project song one sound id per channel ($9E-$FC: 95 ids ≈ 31 three-channel songs) and only
        banks $74 / $75 for records + streams (2 × 16,000 B): adding DWM2 catalog songs to the user's
        project one at a time, the 11th stopped the build (the catalog is 31 songs, 57 KB).
        **Built S147; USER-CONFIRMED 2026-10-15 22:12 ("everything works")** (user: "2) Yes music 3) 95 is more than enough 4)
        perfect. Dont put too many npcs in one room please, it lags hard"). ONE id per song (95
        songs) and songs in ANY bank: bank $71 entry 6 forwards to bank $74 entry 0 `SongStart`
        (pinned `templates/bank_074_head.asm`): the song directory → per channel ROM0 AudioProcess on
        a DUMMY record of its (slot, hw), then the channel's stream + DATA BANK (+4) overwritten —
        the engine already maps state +4 before every tick (SOUND_SYSTEM §11, annotated in both
        trees). Songs first fit in $74 / $75 / banks $80+ (after the stream / place / animation
        banks). Cutscene Music steps name songs (resolved at emission); a talk-only room gets an
        empty entry script (found building the demo). PROJECT_COMPILER §2.55. *Accept (machine half)
        MET:* the whole catalog + the user's song (32 songs over $74 / $75 / $80 / $81) — the census
        (PyBoy's InitBGM vs the editor's `start_song`) 32 / 32 identical × 2,400 frames; the
        editor's preview == the built ROM's register writes (32 songs × 900 frames); the JUKEBOX
        HALLS on the user's save (`tools/walk_songs.py`): 11 halls' room songs, 21 bards' songs, a
        battle song, the hall song back, the hall song after a JOURNAL + CONTINUE — every start
        from its bank ($74 / $75 / $81 / $82), 116 checks, 0 failed; `--negative` (the bank store
        removed): exactly the 23 starts outside bank $74 fail; the user's project S146 vs S147: its
        song's register writes identical. *User half:* `DWM-S147-jukebox-test.gbc` in SameBoy (the
        JUKEBOX GUIDE in Cities_FOUNT) + the Music tab / Capacity tab in the editor.

### Phase D — Disassembly deepening (parallel; pick when blocked elsewhere)
Driven by what the editor must EDIT, not completionism:
- [x] **Annotate the new-species fork SEAMS in clean disassembly** — DONE across
      S30/S33/S38 (labels/comments only, build byte-perfect each time): info indexer
      ($03 label443f/SaveMon_4446), enemy stats ($14 LoadEnemyStats +
      EnemyStatsTrailingFree @ $7EAD — EIDs 487–517 unusable, first slot EID 518),
      encounter pool ($01), breeding sites ($16 label16_485c + the two $0301
      parent-family loads), the 8 follower gfx-ID copies, and the name/text/lineage
      chain ($41 / ROM0 $092F / $12 / $4d). Corrections recorded: ItemNamePtrTable =
      mode 8 (not 11); $4739 overshoots at id≥215 (fork covers ≥224).
      **DONE S113 (was "STILL PENDING"):** bank $16 breeding-determination internals
      annotated in both trees (`BreedPlusAndSpecial`, `BreedFamilySearch` /
      `BreedFamilyScan`, `BreedSpecialEntryCheck`, `BreedCreateOffspring`, the gender
      table, the unreferenced mutation) and measured (BREEDING_SYSTEM "The resolver as
      measured (S113)"). Entry 4 (inheritance) internals stay raw (P3.12 residual a) — **CLOSED S130:**
      entry 4 is the BIRTH FINALIZER (`BreedBirthFinalize`: WLD 0, master = player, learn
      queue rebuilt father-first, a dead 25-step roll), annotated and modelled
      (MONSTER_DATA "Raising a monster (S130)", census 400/400 births).
      → MONSTER_DATA "Species ID geography"; archive: SESSION_HISTORY Part 3.
- [x] Bank $03 monster table → `db` ✅ VERIFIED S51: `MonsterInfoTable` +
      per-monster `MonsterInfo_NNN_Name:` labeled `db` blocks (stale box; the
      conversion had already landed in an earlier pass).
- [x] Bank $14 enemy stats + boss tables → `db` ✅ VERIFIED S51: `EnemyStatsTable`
      + per-EID `EnemyStats_NNN:` labeled field-commented `db`/`dw` blocks.
- [x] Bank $01 encounter pools → `db` ✅ VERIFIED S114 (`EncounterPool_NNN` labeled `db` blocks since an earlier pass; S114 fixed the stale "Weights / Extra" banner and the per-pool comments in the clean tree, comments only).
- [x] Bank $16 breeding tables → `db` ✅ VERIFIED S51: `SpecialRecipeTable` +
      `FamilyRecipeTable` labeled `db` blocks.
- [~] Bank $51: annotate transitions + prove/disprove the 1,228 B
      free block is reference-free — **the free block PROVEN S166 r2 + S167** (the LZ gfx `$5112` ends at
      `$7B34`; no reader reaches `$7B35+`: ARCHITECTURE "The audit of every claimed run (S167)"); the transitions'
      annotation stays open.
- [x] **Patch-space audit (S167): every byte a patched build writes into a bank the original game uses** —
      `tools/audit_patch_space.py` (EDIT / FILL, what ends before each claimed run, every LZ stream of every
      `$4001` table, raw numbers / labels into claimed space, `--poison` = the original ROM with the claimed bytes
      changed for an A/B). FOUND + FIXED: ROM0 GrooveRowTable rows 3 / 4 (MapIDClampForPalette since S63 — the boss
      song's vibrato); 4 runs whose readers are unreachable annotated. Re-run it for any new claim (ARCHITECTURE,
      KEY_LESSONS S167).
- [ ] Bank $50 event state machine (story events)
- [ ] Save/SRAM code annotation (supports Phase 0 audit)
- [~] **Re-section misassembled data tables → labeled `db`/`dw`.** mgbdis rendered
      many in-bank DATA tables as fake instructions — they build byte-identical but
      can't be edited in source; this bit S14 ($0B tables), S18 (library bounds), S22.
      Convert per table with the probe-build line→address method (no opcode-size
      summing — the S22 trap); **build MUST stay `1ca6579…` after each**.
      Bank `$12` COMPLETE (S26+S27: bounds table, tab-column tables, all 29 window
      layouts → library_layouts.json). → DATA_STRUCTURES "Library / family-tab menu
      data (bank $12)"; TOOLS_AND_DATA; archive: SESSION_HISTORY Part 3.
      **NEXT (per-session, one each):**
      (1) ✅ bank `$12` — DONE (S26/S27).
      (2) ✅ STALE BOXES verified + ticked (S51): bank `$03`/`$14`/`$16` were
          already `db`-converted.
      (2b) ✅ DONE (S51): `SkillMPCostTable` ($07:$570C, 222×`dw` with per-skill
          name/MP comments) + `SkillLearnReqTable` ($06:$50E0, 222×18B `db` [S100: really 218 rows — the
          last 4 "rows" were bank $06 entry-6 code, re-sectioned back S100, DOC_AUDIT S100] with
          decoded stat/prereq comments) re-sectioned in BOTH trees via the new
          `tools/resection_skill_tables.py` (probe-build; clean build byte-perfect;
          verifier PASS 4/4). Two fake-decode artifact labels (`DispMapS_566b`,
          `label6_6034`) are kept at exact offsets — they're referenced by fake
          instructions in not-yet-re-sectioned regions of bank `$06`.
      (3) **Editor-driven only:** bank `$01` encounter pools (Encounters #2), bank
          `$51` transitions, bank `$50` event state machine — when the feature needs them.
      (4) **Checked, SKIP (no editor value, mis-split risk):** the `$ff`-padding banks
          `$08/$15/$2c/$33/$55/$66` — mostly filler, not discrete tables.
**STALE BOXES (verify + tick):** the first three boxes above (bank $03 monster
table, $14 enemy stats/boss, $16 breeding) appear ALREADY `db`-converted on disk
(bank_003/014/016 are heavily `db`/`dw` with labeled loaders). Confirm against
disassembly and check them off.

- [x] **GFX-1 — Sprite codec + gfx-table re-section** ✅ S22 — MonsterBattleGfxTable
      $00:$2B9F re-sectioned (23 cross-refs preserved); dwm/sprite_codec.py (decode
      byte-exact; decode(encode(x))==x on all 442 streams; round-trip is SEMANTIC by
      design, not vanilla re-encode); extract_monster_sprites.py (all 221);
      build_sprite_swap.py; Dracky→clam swap user-confirmed.
      → MONSTER_DATA "Monster sprite graphics system"; KEY_LESSONS S22; archive: SESSION_HISTORY.
- [x] **GFX-2 — Palettes + cross-bank sprite backbone** ✅ S23 — dwm/sprite_bank.py
      overflow allocator ($7E,$7F then $7C,$7A,$79; resolver has no bank gating →
      any of 221 monsters repointable); MonsterBattlePalettes @ $17:$62FD SOLVED
      (was mislabeled RoomAttrDataBlocks; 8 B/species, loaded by $17 entry 6);
      recolour = same-size 8-byte edit. User-confirmed (clam→Dracky purple + full
      integration ROM). → MONSTER_DATA "Monster battle palette system"; KEY_LESSONS
      S23; archive: SESSION_HISTORY Part 3.
- [x] **GFX-3 — Follower/walking sprite swap** ✅ S24 — ScreenTransDataTable
      $01:$49DF re-sectioned; metasprite render engine reversed (SaveScr_40cd:
      4-byte dy,dx,tile_offset,attr entries, $80-term; OAM tile += $ffc9 base
      $20/$30/$40; attr XOR $ffca; **OBJ idx0 = hardware-transparent** — opposite of
      the battle BG path); 118-layout library + follower_frame_picker.html +
      numbered-tile calibration method. User-confirmed all 4 directions.
      → MONSTER_DATA "Follower / walking-sprite system"; KEY_LESSONS S24; archive: SESSION_HISTORY.
- [x] **GFX-4 — Species→layout auto-map + custom-art import** ✅ S25 — level-1 layout
      tables LOCATED at $10/$11:$407f (+ per-species attr tables $10:$417f/$11:$412d);
      155 complete layouts (monster_follower_layouts.json); the **8 follower gfx-ID
      table copies** discovered ($01 $06 $07 $09 $0b $12 $18 $59 — a swap repoints
      ALL 8); build_follower_reassign.py (clone or custom-art import; reassignment =
      level-1 repoint, NOT a [$caca] edit). User-confirmed across overworld+menu+library.
      → MONSTER_DATA "Monster → layout dispatch"; KEY_LESSONS S25; archive: SESSION_HISTORY.

Raw audio banks ($5A, $63…) stay LOW priority. **Graphics banks ($32–$3A are NO LONGER
low-priority** — the monster sprite system there is editable and proven; see GFX-1/2/3 above.

---

## Definition of editor v1
A user with zero ASM knowledge builds: a custom room with their own layout,
NPCs with flag-gated branching dialogue, an item + monster reward, a warp
between two custom maps, a BGM change — clicks Build, plays it in SameBoy.
Everything except encounters/custom-art is already proven at ROM level;
the gap is formats and UI, not reverse engineering.

---

## Definition of a NEW CAMPAIGN (beyond editor v1) — Phase E gap analysis

Editor v1 (above) deliberately scopes to rooms / NPCs / dialogue / items / warps /
BGM — all proven at ROM level, so "the gap is formats and UI, not RE." **Fundamentally
writing a NEW CAMPAIGN** (a new questline, a new challenge progression, a new world —
not just editing the vanilla one) needs additional load-bearing subsystems that are
currently under-addressed. This section is the Session 27 gap analysis: each item gives
current state (grounded in the repo), why it is campaign-critical, where it is outlined
(if at all), a confidence level, and the owning doc / next step.

### Phase E — Campaign-scale subsystems (the "new campaign" gaps)
Priority: **E1 and E2 are the keystones** (E1 is the one true remaining RE gap; E2 is
the authoring-model backbone). E3/E4 are important; E5/E6 are lighter.
E7–E9 ADDED S72 (the gap-absent-from-scope audit): **E7 (Milayou player art)
is campaign-BLOCKING** — the POV flip cannot ship without it; E8/E9
(shops, items — incl. the WarpWing spec) are likely-shallow RE+authoring.

- [x] **E1 — Arena / gate-boss ROSTER data format — DECODED S67; arena path
      USER-VERIFIED on HW (SameBoy watchpoints: Class D wrote $DA02=$02 at
      $04:$5D8E, EIDs 251/252/253 = exact formula; $DA09=$01 by opcode $20 at
      $04:$5E69).** Headline: there IS no arena roster table — parties are
      FORMULA-addressed consecutive enemy-stats rows, `EID = $E0 +
      9*wArenaGroup + 3*wColiseumBattle + slot` (opcode $1F ArenaBattleSetup
      $04:$5D5B + bank $50 clone; groups 0-7 = G..S, 8 = Starry Night, 9 =
      King override $01E1-$01E3). Gate bosses are the opcode `$5A`/`$05` EID
      param in each boss ROOM's script (53-site census; Medal Gate has 3
      variants; Durran gate = Servants×2 → Terry 343 → Durran 199, all found);
      `$14:$4893` is only the fight→join RECRUITMENT redirect — the "boss
      table" framing was wrong semantics (DOC_AUDIT S67). In-gate Coliseum +
      Mimic + opcode-$52 battles are RNG (level-banded windows; Mimic tier =
      `$CAB4` = arena progress). Per-class VICTORY cascade (rank+catch-up
      flags, `$CAB4`, world step counters) extracted from Arena Lobby scr0.
      Owning prose: SIDEQUEST_MAP "Arena / gate-boss ROSTER format — DECODED
      S67"; data pair: `tools/dump_arena_brackets.py` →
      `extracted/arena_brackets.json` (self-checking); authoring spec for the
      E2/project.json wiring is in that section (arena bracket = rows
      224-304/481-483; boss = script param + redirect pair + stats row;
      bracket SHAPE changes = patch the formula constants). Residuals (minor,
      banked): `$DA09` modes 0/2/3 code-derived; intro Dracky (EID 4) trigger
      is engine-side; matches-2/3 re-entry loop not single-stepped (bank $50
      regen HW-observed). Byte-neutral session (clean build `1ca6579…`).

- [x] **E2 — Story progression as an AUTHORABLE model. COMPLETE S70,
      user-confirmed** (RE half + spec S68; schema wiring + demo quest +
      bug-fix pass S70, pin `a5a5e0d5…`). As built: `progression.quests[]`
      + `progression.enemies[]` lower to generated quest:/entry: scripts
      (condition ladder, YES/NO offer, trigger_battle3, init_dialog'd
      on_win tail, entry cutscene with seen/done gating) + bank $14 quest
      EID rows (519+, 12-row tail capacity); `custom.vanilla_exit_extensions`
      adds doors to vanilla rooms via bank $60 entry 7 (VanillaExitExtTable,
      step-counter variants). Demo: Medal Chamber ($71, GoldSlime L30 boss,
      joins on win, Castle re-arm on loss) — full round trip PyBoy-proven +
      user-played. Flag capacity: safe pool ($0158+) auto-allocation; the
      32-flag audit remains an E3-adjacent follow-up. Cosmetic residual:
      NPC sprite-id catalog (guardian renders draconic; species+$10
      disproven). S68 RE facts below remain the reference. S68 decoded, all ROM-byte-verified: wGameMode $C88A +
      the two ROM0 mode tables ($030F/$050F); bank $50 = BATTLE mode
      manager; $D9EC = 18-phase battle machine (BattlePhaseTable $5F3A,
      phase labels in both trees); $D9F4 = nested battle sub-machine (the
      old "11-state event machine" framing was wrong — DOC_AUDIT S68);
      $DB55 outcome 0/1/2 + bank $52 KO scans; **the win→script-resume
      guarantee** ($C8EA.7 makes bank $01 skip the script-state reset, so
      post-battle-opcode commands = the on-win rewards) and the LOSS path
      ($D92B=8, Castle warp, gold/2, item drop with keep-on-defeat bit
      +$0B.2 — TinyMedal/BeastTail/WarpStaff/ShinyHarp/BookMark, user FAQ
      list verified); the evaluation opcodes resolved ($CA8D = party count,
      $FF92 = hPlayerX, $D8E1 = 10-opcode evaluator family — census in
      BANK04_SCRIPT_ENGINE). **Remaining (wiring, weak-model-safe):**
      `progression.quests[]` schema layer in project.json that GENERATES
      room scripts (condition ladder + battle opcode + on_win tail) through
      the existing compiler — spec'd in SIDEQUEST_MAP; plus capacity
      (32-flag pool → E3 or audited vanilla-flag reuse). HW-pinned same
      session (user SameBoy): flee → $DB55=2 neutral (no penalty, resolver
      $50:$5808), caught → win 0, $C899/9A = live RNG → LoadBtl_5d29 =
      1/32-per-side random intro event. Residuals: $CAB9 snapshot writer;
      intro-event message text. Byte-neutral session (`1ca6579…`).
      *Recommendation recorded for the campaign (user Q, S68): author new
      spines in custom rooms via generated scripts; keep vanilla intact as
      postgame; arena gating survives as re-authored Arena Lobby scr0.*

- [x] **E3 — New-game initialization + save-schema headroom.
      THE 32 KB SRAM EXPANSION IS BUILT (S69, NOT yet user-tested);
      (a2) THE NEW-GAME START IS BUILT (S152; USER-CONFIRMED 2026-10-18 17:20 ("Great it all works", on r3));
      (b2) CLOSED S166 (clean-up): the banks 1-3 allocation map + the convention every consumer
      already follows (a magic per consumer, absent = a pre-feature save = empty, the commit at the
      explicit save or at once, `CF3NewGameClear` zeroes at NEW GAME) — ARCHITECTURE "SRAM banks 1-3:
      the allocation map (S166)"; a new story variable takes bank 3's free ranges by that rule.**
      **(a2) as built S152** (owning: PROJECT_COMPILER §2.60; DATA_STRUCTURES "New game
      start (S152)"): `custom.new_game` — the game's intro or one of the project's rooms
      (screen / cell / facing; bank $15 region `newgame_start` → bank $79 entry 2
      `NewGameStart`, the warp mailbox), the original opening as played (flags `$0000`
      `$0001` `$0002` `$0005` `$0007` `$0008` + 8 room bytes, measured on the original ROM;
      set by the first room's scene because `ClearAnimationState` wipes $D92A-$D9E9 at the
      first load); the first monster = a farm keeper's (Pulio's way) or a Give step (farm /
      party, named — bank $77 story command 4; given monsters were "0000"); gold / items /
      party start empty as in the game (user: "Starting with 0 gold is completely fine and
      normal"). Cutscenes → New game…; help 75. Acceptance: `tools/walk_opening.py` (a new
      project made through the editor, walked from the title: room 39 / 39, intro 41 / 41 on r3;
      controls FAIL). Test ROMs `DWM-S152r3-greatlog-room-test.gbc` / `-intro-test.gbc` (r2: the
      game's cross-screen walk, after the user's "milly disappears" report; r3: the door kept
      out of the walk's room state, after "room appears AGAIN").
      As built (owning doc: ARCHITECTURE "SRAM banking as built S69"):
      `$0149` $02→$03; **RAMB PIN** — the 19 ROM0 quadrant-convention RAMB
      writers retargeted one operand byte each to the MBC5-ignored `$6100`
      (boot's literal `RAMB:=0` writes kept; bank $20/$40 explicit writers
      untouched, adjudicated safe), so every existing SRAM consumer hits
      bank 0 with zero consumer changes; new banks 1-3 reachable ONLY via
      `CF3SRAMBankedCopy` (bank $73 entry 9, `wSRAMXfer*` mailbox
      $DE8B-$DE91, per-byte di-bracketed). **The S65 sketch ("RAMB=0
      establishment inside CF3's SRAM entry points") was INSUFFICIENT and
      was not built**: the audio ISR restores RAMB by *quadrant of the
      interrupted ROM bank* (AudioPopSetDE), so a per-entry set would be
      clobbered by any vblank mid-scan (DOC_AUDIT S69; KEY_LESSONS S69).
      Validation S69: byte-diff = exactly 19 operands + header + bank $73;
      entry 9 byte-executed (emitted-bytes interpreter): both directions,
      bank isolation, DE preserved, zero pin-invariant violations;
      verifier PASS 5/5; compiler 25/25 re-pinned `e719d286…` (patched).
      *Smoke results (user, S69 same session): old 8 KB .sav loads (32 KB on
      disk confirmed via uploaded .sav); gate run / warp heal / save+reload /
      breeding / farm pick+drop PASS. USER-REPORTED DEFECT, root-caused and
      FIXED same session (v2 ROM): unsaved battle deaths — and, per user, an
      unsaved CATCH — survived reset+reload. NOT an S69 regression: this was
      the CF3 v2 EAGER-ROSTER architecture's documented-but-untested reload
      consequence (canonicalizer mirrors party incl. HP to SRAM at every
      canonicalize; farm writes land live). Confirmed empirically from the
      user's .sav (slots 1-2: HP field $0000 + status bit 7 at +$4A; slot 0
      healthy). The initial S69 adjudication (Coliseum faint) was WRONG —
      user testimony: fainted monsters auto-revive win or lose (DOC_AUDIT
      S69v2). FIX = persistence v3, the ROSTER SNAPSHOT (owning: MONSTER_DATA
      "Persistence model (v3)"): bank 1 magic-gated save-time roster copy,
      restored over the eager image at load; reset-without-save now rewinds
      party AND farm to the last explicit save, vanilla semantics; first
      consumer of the E3 expansion, exercising CF3 bank-1 access in real
      gameplay. Validated: 4-scenario emitted-bytes execution (save/commit,
      death+catch+reset rewind, migration seed, non-main no-trigger); diff
      vs v1 = bank $73 + global checksum only; verifier 5/5; compiler 25/25
      re-pinned `94731e60…` (patched). *v2 USER-CONFIRMED (same session): all 5 smoke
      tests PASS — migration, death-rewind, catch-rewind, breed/deposit
      persistence, sleep/wake + in-gate save. E3 [~] status now reflects
      only the open subscopes (a2 init object; banks 2-3 schema), not the
      expansion itself, which is BUILT AND USER-TESTED.*
      Still open: ~~(a2) new-game INIT data as an authorable object~~ (built
      S152, above); (b2)
      story-variable headroom — allocation map + init/versioning convention
      for banks 1-3 (first consumer brings the format; banks arrive
      uninitialized by design).
      *(Historical S65 audit below — superseded where it sketches the
      per-entry approach.)*
      A new campaign sets its own starting party / items / flags / map position, and may add
      story variables. The opening is script-traced (ROUTING.md, FIRST_5MIN_TRACE.md; intro
      marker flag `$0000`). Persistent headroom TODAY: **32 safe flags**
      ($0158-$0167, $01E0-$01EF — EVENT_FLAGS) + the SRAM tail **$BFC8-$BFFF
      (56 B, untouched emergency reserve — user decision S65)**; the
      CF3-freed WRAM window is TRANSIENT permanently (CF4). The structural
      fix is declaring 32 KB SRAM ($0149 $02→$03; MBC5 + SameBoy support it;
      old .sav files load padded) — **BLOCKED on RAMB discipline, audited
      S65 (ARCHITECTURE "SRAM banking")**: (a) RST_18 writes
      RAMB:=rom_bank>>5 on EVERY `rst $10` (quadrant convention; $FFA3 is
      the shadow; vanilla's live SRAM users all run from quadrant 0, and
      bank $40 carries a genuine `di`-bracketed multi-bank 32 KB wipe —
      the infrastructure exists); (b) CF3 runs from bank $73 → RAMB=3 under
      expansion → farm hits the wrong bank; (c) the audio ISR dispatches
      into bank $74 every vblank while music plays → RAMB flips mid-access
      for anything not `di`-bracketed. Implementation session: RAMB=0
      establishment inside CF3's SRAM entry points with interrupt
      discipline, an accessor convention for new banked state, then flip
      $0149 + smoke (boot/new-game/save/reload/farm/sleep/custom rooms +
      .sav grows to 32 KB). Do NOT flip the header byte alone — silent
      farm/save corruption. Also still open from the original scope:
      (a2) new-game INIT data as an authorable object; (b2) story-variable
      headroom analysis beyond the audited custom range. *Confidence:
      HIGH for the expansion mechanics (instruction-verified S65);
      MEDIUM for init-object scope. Owning doc: ARCHITECTURE (SRAM
      banking) / known_RAM_map ($FFA3); this item for the editor-object +
      implementation work.*

- [x] **E4 — Overworld / gate-network structure at campaign scale. CLOSED S157 (ROADMAP
      clean-up, user OK'd): answered by ARC NG (NG1 new gates 32-95, NG2 entrances + unlocks,
      NG3 worlds), P3.14d (the hub + world rules) and ARC CAP3 (regions) — every box built and
      user-confirmed.** Original text:
      Custom rooms (mapID ≥ `$6B`, bank `$60`+) and individual warps are proven, but the
      **gate-selection / world-hub network** as an authorable graph — which gates exist, their
      unlock order, the gate-warp/selection menu, the GreatLog hub topology — is not specced
      beyond the Phase 3 "world/warp map" UI line. A *new world* (vs. editing the vanilla gate
      set) is the least-proven-at-scale piece. *Confidence: MEDIUM (rooms + warps proven; the
      gate-network DATA MODEL is the unknown). Owning doc: CROSSBANK_ROOMS / map docs; this
      item for the network-graph schema.*

- [x] **E5 — Title screen + ending / credits sequences. BUILT S153; USER-CONFIRMED 2026-10-18 20:51 ("Yep works great");
      test ROM `DWM-S153-ending-test.gbc`.** User: "If intro has "Milayou's Journey" or
      whatever text I want added to it that would be cool. The final cutscene before credits
      also should be editable and you can send a given cutscene to credits." Bank $5F
      decoded + labelled in full (intro stages, the title, the credits, TO BE CONTINUED);
      `custom.title` (lines on the title: row / column / three colours, VRAM bank 1, GBC only),
      `custom.credits` (pages = role / names / monster, 1-64; seconds; the credits and TBC
      songs); cutscene steps **Story point** (the original story at any of its 42 points),
      **Roll the credits** (then any room / tile), **TO BE CONTINUED** (the save; CONTINUE
      runs no entry scene — measured); Cutscenes → Title & ending…; help 76; walk 18 / 18
      (`tools/walk_ending.py`), negative 13 FAIL. PROJECT_COMPILER §2.61, DATA_STRUCTURES "The
      title screen and the ending (S153)". Not done (not asked): new title ART (the logo),
      the intro's logos / monster run, the special NIGHT Farm of the game's own ending.
      **Struck by the user (S153):** gate looks of your own for the random gate floors ("it's
      not necessary what's in the game is enough for me. Ill mostly make my own custom hand
      authored gates").
      *Before S153:*
      The opening cutscene is script-traced, but the title screen and the ending/credits
      sequences are not covered. **S125 notes (user + PyBoy):** after the Starry Night win the
      game goes to a special NIGHT Farm (NPCs everywhere, the King and Queen; the dark starry
      sky) — not normal play: talk to everyone, then cutscenes, then Milly & Terry's house,
      the credits, a reset; CONTINUE then lands in front of the King with the old party for
      the post-game. The night sky is **game mode 3** (bank $02: the starry sky pan and the
      night palettes; reached in PyBoy with flag `$00E4` + `$D940` = 2) — the room data is
      the ordinary blue-sky Farm, which is why the editor draws it blue (ARCHITECTURE
      "Game modes"). For the romhack (user): the ending → its own cutscenes → CONTINUE →
      the post-game hub (P3.14d1 rule: the Castle once a post-game flag is ON). A complete new campaign needs its own bookends; these are
      likely special-cased rendering paths that must be located. *Confidence: MEDIUM. Lower
      priority (cosmetic bookends). Owning doc: a new subsection of CUSTOM_CUTSCENES /
      DATA_STRUCTURES once found.*

- [x] **E6 — Text / script capacity at full-campaign scale. CLOSED S157 (clean-up): ARC CAP
      answered it — text sections per bank (CAP2b), text banks $80+ (S150), the Capacity tab
      (CAP4d).** **S133: answered by ARC CAP
      — text sections per bank (CAP2) + the measured per-place cost (EDITOR_DESIGN §6.4).**
      The dialogue compiler is specced (Phase 2: auto-wrap 18 ch, auto-DTE, page-split,
      two-level table emission, multi-bank spill). What is NOT validated is total capacity for
      a full new script across the four script banks (`$0C-$0F`) and the text banks — i.e. an
      allocation/budget strategy so a campaign-length script *provably* fits. *Confidence:
      MEDIUM. Mostly covered by Phase 2; flag capacity-planning as an explicit acceptance test.
      Owning doc: TEXT_SYSTEM + Phase 2 `build_project.py` validations.*

- [x] **E7 — Player-character art = Milayou (ADDED S72 — the POV flip's most
      glaring un-scoped requirement).** Zero coverage existed anywhere of
      the PLAYER's walking sprite (Terry's sheet) or any other player-art
      surface; the monster follower/battle sprite systems are solved but do
      not cover the hero. Likely small once located (find the sheet + its
      loader, same-size 2bpp swap through the proven codec pipeline), but
      it is unlocated RE today. Also sweep for other player-art surfaces
      (menu/status portraits if any exist, intro art). *Accept:* player
      walks all 4 directions as Milayou in SameBoy; loader + sheet
      addresses documented in MONSTER_DATA or a new ARCHITECTURE subsec.
      *Confidence: MEDIUM-HIGH (pipeline proven; location unknown).*
      **DONE S121 (with P3.16, the Milly hook; built, PyBoy-verified, NOT yet user-tested):**
      located (MONSTER_DATA "The player's sprite (S121)") — the sheet gfx-ID `$2F00` (bank $01
      `LoadFieldTilesDMA`), the shape = sprite type 0 via bank $04 entries 2 / 3
      (`data_4137` / `data_4157`), also the naming screen's icon (bank $09). Not a same-size
      2bpp swap: with the hook's flag set she is drawn with the game's OWN Milayou NPC sprite
      (`$14`: sheet `$3114`, 6 frames, palette 3) — frame tables in WRAM, bank $79. *Accept
      MET (PyBoy):* walks all 4 directions as Milayou; the naming icon is her.
      **Open residuals of copies of map $08 (user S123 r3: "roots room - why is it visually
      weird looking … flag in documentation"):** the missing tiles were the EDITOR's preview
      only (fixed S123 r3: BG ids `$80-$AF` = the common sheet `$29:$1D`, loaded in every
      room — ROOM_DATA_FORMAT "Common tiles $80-$AF"); in-game the copy == vanilla tile for
      tile. Still different: (a) no palette pulse — vanilla `$08`'s room handler cycles
      `wBGPalette` $D2/$D1/$C1 every 32 frames (bank $01 `$6220` logic, needs `$D9CB` = 0);
      a copy has `animation: none` → a bank $6C custom animation (palette cycle) would match
      it (~½ session, low-medium risk); (b) RISK, code-read: a 4th NPC species on a screen
      loads its sheet to `$8800-$88FF` (slot c at `$8500 + c·$100`) = BG tiles `$80-$8F`;
      vanilla `$08` is special-cased by `cp $08` (bank $06 `$4D99`, bank $0B `$492A` /
      `$4945`), copies are not — the roots room has 2 species today. A build warning (a
      room drawing tiles `$80-$8F` with > 3 species on a screen) is the cheap guard.

- [x] **E8 — Shop system RE + authoring (ADDED S72).** **DONE S117 as P3.13c** (DATA_STRUCTURES
      "Shops (S117)"; built, PyBoy-verified, NOT yet user-tested). EDITOR_DESIGN §1
      assumes "new shops = scripted room type, replicable" — UNVERIFIED.
      Total current knowledge: script opcode `$04` GameActionDispatch →
      bank `$09`, subcommand 0 = shop (BANK04_SCRIPT_ENGINE). Inventory
      lists, prices, buy/sell flow: undecoded. User note (S72): community
      hex editors already edit shop stock/prices, so the data is likely a
      simple table — find it, decode it, round-trip it
      (keystone-first per Phase F methodology). *Accept:* shop
      inventory/price table decoded + `extracted/` JSON + a changed price
      visible in SameBoy; authoring schema (`gamedata.shops`) specced.
      *Confidence: HIGH it's shallow (per user), unproven.*

- [x] **E9 — Item authoring: edit vanilla items + custom items (ADDED S72;
      carries a concrete user spec). CLOSED S157: the "single-slot" answer built as the
      ONE-ONLY rule (built S157, USER-CONFIRMED 2026-10-26 13:12 ("Great, it works"); test ROM `DWM-S157-oneonly-test.gbc`).** Read-only knowledge exists
      (ItemNamePtrTable/ItemDescPtrTable `$41`, 44 items; 37 item_effect
      records in `skill_records.json`); there is NO edit/add arc. **S117:** the 12-byte
      item records = `ItemInfoTable` $03:$71DA (+0 group, +1/+2 buy price — editable since
      S117, +$0B bit 2 keep-on-defeat; +3..+$0A undecoded) — DATA_STRUCTURES "Shops (S117)". Wanted:
      (a) edit existing items — names/descriptions (T-author path),
      effects (item_effect record edits), and item CLASS bits (what makes
      BeastTail single-slot/non-stacking, what makes an item consumed on
      use vs permanent); (b) net-new item ids past 44 (table extents +
      every indexer — same high-table pattern as Phase N species).
      **USER SPEC (S72), the acceptance content:** make **WarpWing a
      single-slot item like BeastTail AND permanent (not consumed on use)
      for warping anything** — i.e. the inventory-class bit flip + the
      consume-on-use flip, with warp behavior retained. *Accept:* that
      WarpWing lands in SameBoy (stays in inventory after use, occupies a
      single slot); the class/consume bit locations documented.
      *Confidence: MEDIUM (bits unlocated; likely near the item tables).*
      **BUILT S151 (engine + compiler + editor; built S151, USER-CONFIRMED 2026-10-18 11:32 ("Great. Everything works", on r3); the box stays open
      for the "single-slot" answer below;** user: "Lets
      do items. Lest also do it in 1 session"). The record decoded in full (DATA_STRUCTURES
      "Items (S151)"): +3 = the used-up chance % (bank $03 entry 8: RNG mod 100 < +3; 100 =
      always, **0 = permanent** — the consume bit the spec asked for), +4 field use, +5 the
      WHO window, +7 / +8 the use / result lines, +9 the power, +11 bit 0 = not sellable /
      bit 2 = kept after a lost battle; what an item DOES = code chosen by its id (bank $03
      entries 3 / 4: two 44-entry rst $00 tables, re-sectioned + every handler named,
      `tools/resection_items_03.py`). Every field of the 43 items editable
      (`gamedata.items`), their battle power (the item skill records 176-212), and **new
      items 44-127** (`custom.items`): each WORKS LIKE a game item (its base) — bank $77
      entry 16 `ItemRecordCopy` (+ `wItemBase`), entries 17 / 18 (the battle menu),
      `wItemInUse` (the battle names it); bank $07 / $09 / $50 / $52 / $54 same-size hooks;
      the SELL / Vault counts 128 ids. The Items tab (before Shops); names / descriptions /
      own use lines in the S150 text banks. PROJECT_COMPILER §2.59. The spec's half that is
      DONE: the WarpWing permanent (`gamedata.items.29.consume` = 0; walked on the user's save:
      it leaves the gate and stays in the bag). **OPEN (asked S151):** what "single-slot like
      BeastTail" means — every bag slot holds one item already (no stacks); the user's answer
      decides the rule (one in the bag / the shop will not sell a second / never in the Vault).
      Follow-ups (not built): a project item's OWN battle power (today its base's skill);
      items that work like the TinyMedal / BeastTail lack the Medal Man count / the gate-map
      compass (both test the real id); the gate-floor chests give the game's items only.
      **S157 — the answer (user: "If I set an item to permanent (doesnt break) user should not
      be allowed to have more than 1 AND that item should NOT appear as a pickup in random
      gates" / "bag or vault" / "Kept after lost battles yes" / a give of one held: "c
      ideally" = a line of its own / "I basically want warpwing to be permanent as QOL") —
      ONE-ONLY items:** used up 0 % (the game's BeastTail / ShinyHarp + any item set so) =
      at most one in the bag + the Vault: bank $77 entries 19 `GiveOne` (the give ops $2A /
      $37 / $54 / $57 / $5D, same-size in bank $04), 20 `BagFullCheck` (op $2C reads the
      script's next give ahead with the VM's own reader — `NextGive77`, `ScriptArity77` — and
      takes the "full" branch for a one-only item held; its first text becomes `OneOnlyLine`
      through bank $60 `TextOverride` → entry 22 `OneOnlySay`), 21 `BuyQtyMax` (bank $09 BUY
      state 5: the how-many window stops at 1), `ShopDropHeld77` (a held one-only item is
      off the shop list), the story give at most one; kept after a lost battle (the compiler
      sets +11 bit 2); the random gates' tables without them (`editor2/core/loot.py`, regions
      `gd_floor_loot` / `gd_rare_chest` / `gd_coliseum_prizes`, the share spread in
      proportion); `gamedata.item_rules.already_has` (default "{hero} already / has a {ins
      00}."); the Items tab's note + the One-only box; help 74. Walk `tools/walk_oneonly.py`
      on the user's save + `examples/s157_oneonly_demo` (THE AVIARY / THE PERCH): 28 / 28 incl.
      400 game-made floors (0 one-only items; the original ROM: 43 WarpWings on floors, 119 in
      chests), `--negative` 14 FAIL. PROJECT_COMPILER §2.65, DATA_STRUCTURES "One-only items
      (S157)", GATE_GENERATION §5 "S157". Not built (not asked): the gate Coliseum's prize
      is byte-checked, not walked; project gate rooms give what their author placed.

- [x] **E10 — The memorial: statues of the monsters that won and have left (ADDED + BUILT
      S154; built S154, USER-CONFIRMED 2026-11-02 22:11 ("S154 confirmed", on the r2 ROM); test ROM `DWM-S154-memorial-test.gbc`).** User:
      "A custom room, insertable into gates, where you can place objects that will take on
      sprites (non-moving) and interactables (text when examined) of any monsters the player
      beat a boss OR an arena level with … ONLY if monster is no longer with player (bred or
      released …)"; decided in the scoping: the level when they won; every boss (new bosses in
      existing gates too) + Starry Night; fainted fighters count; a SHARED POOL with a random
      pick, statues of one room all different ("otherwise stay blank"); the oldest dropped when
      full; any number of statues a room, more in later room states ("Maybe I want to have
      more statues as game goes on"). Built: the monster's tag in record +$82 (resistance 26 —
      read by no skill, packs to position 0, breeds mod 8: DATA_STRUCTURES "The memorial
      (S154)"), the list in SRAM bank 3 (8 B a monster, 8-120, rides the save), bank $79
      entries 6-9 (battle start / end, the room's statues, the words) + a picture bank (every
      species' standing frame), regions in banks $50 / $0B, bank $77 story command 7 + the
      BreedClose redraw; `custom.memorial` + `custom.rooms[].statues` + statue entries;
      **+ Statue (U)** in the Rooms tab, the statue panel, Memorial settings…, a statue's own
      words, the inserts `{fallen}` / `{fallen_level}` / `{fallen_species}`; help 77. Walk
      `tools/walk_memorial.py` 56 / 56, negative 19 FAIL. PROJECT_COMPILER §2.62. Not built
      (not asked): a statue's own picture per monster (it is the walking frame); a plaque
      listing every remembered monster; the memorial in the game's own rooms.
      **S154 r2 (the user on the r1 ROM: "Pedestal should be its own tile I can edit … Then
      monster sits on top"; "Monster should be grey but BACKGROUND should be transparent.
      Currently its a grey square"; "confirm this will work with a) monsters I swap sprites out
      and b) new custom monsters"):** two cells (the room's shared, editable Pedestal + the
      monster cell above holding a copy of the floor), the statue palette set up by the editor
      (the floor's colours + grey in an unused index), a per-statue shade map in the engine;
      walk 60 / 60 (see-through on screen, the grey, a new species on a statue), negative 20
      FAIL; a re-arted species (new art + layout) shown with its new art (probe 19 / 19).

- [x] **E11 — New built-in custom skills: Repel, LoneWolf, Punish, Finish, Rupture, Rust (ADDED
      + BUILT S155; built S155, USER-CONFIRMED 2026-10-21 10:05 ("Great! Everything works.", on the S155 r5 ROM); test ROM `DWM-S155-skills-test.gbc`).**
      User: "New custom skill functionality added and integrated with everything - editor,
      balance calculator for romhack (doesnt touch vanilla), AI, etc." + the per-skill
      answers ("repel as a one-level is fine, just mimics item … Lasts once per gate floor";
      LoneWolf "dead count as party"; Punish "exclude iron and transform … once per buff";
      Finish "from 0.2x to 2x (editable)"; Rupture 300 %, "any debuff counts … consume all …
      fail with mp spent"; Rust "fold under DefDown … floor 1 … patch [DeMagic / Surge]";
      targets "offer both"; "16 new slots is entirely acceptable"). Built: ids `$DE` / `$DF` /
      `$EB-$EE` as built-ins (NEW skills now `$EF-$FE`), bank $72 handlers + the `wCustomJump`
      dispatch, per-skill percentages (`gd_custom_pcts`) and result lines, one-foe / all-foes
      with a skill-aware AI target pick, the AI rules at bank $57's chain end, Repel's field
      effect (the Repellant flag; a room until the party leaves), DeMagic / Surge restoring a
      rusted ATK; the Skills tab's boxes; the simulator / Balance tab model; help 54. Walk
      `tools/walk_skills.py` on the user's save + `examples/s155_dojo_demo`. BATTLE_SKILL_SYSTEM
      §13.10, PROJECT_COMPILER §2.63. FIXED on the way: Balance never simulated `quake_power`
      edits (read the wrong key). Cost: the six names spill 27 B into the new-species name
      extents (19 maxed species now 2 letters over).
      **S155 r2 (the user on the ROM: "'A lone wolf's fury!' Should NOT coincide with damage
      sound but precede it … should be the same for all custom skills"):** the bonus line now
      replaces the announce before the attack and stays while it plays; every hit's damage sound
      and shake land with its "takes … damage" text (Quake's crossover banner fixed the same way);
      test ROM `DWM-S155r2-skills-test.gbc`.
      **S155 r3 (the user on the r2 ROM):** the line shows on every cast by default ("so the
      user can see what the skill is trying to do"; the editor's "Show it" offers "only when
      the bonus applies"); FIXED a poisoned monster "burning half its MP" (the `$FD` row,
      wrong since S2d); skill 238 renamed Blunt. Test ROM `DWM-S155r3-skills-test.gbc`.
      **S155 r4:** FIXED an original-game bug the user hit — "BombCrag doesn't have any skills"
      for HL after ATK → B → SKIL (bank $50 `NoSkillName50`). Test ROM `DWM-S155r4-skills-test.gbc`.
      **S155 r5:** Blunt does not stack (a second one on a blunted monster fails; the AI stops
      casting it). Test ROM `DWM-S155r5-skills-test.gbc`.
- [x] **E12 — Plunder (`$EA`, id 234; ADDED S155, BUILT S156; built S156, USER-CONFIRMED 2026-10-24 08:11 ("sign off", on the S156 r2 ROM; r2 "Works.");
      test ROM `DWM-S156-plunder-test.gbc`).** User (S155): "steal a foe's buff onto yourself as
      if you cast it that round on yourself … Requires enemy to have a buff. Requires to select
      enemy … Steal 1 at random … Exclude iron", "[the foe drops back to base and you get one
      Upper's worth on yourself, within the usual caps]: Yes"; S156: no buff → "But nothing
      happens!" (MP spent); random among the buffs the caster lacks, else any; timed buffs
      fresh; a side-wide buff only to the caster; always lands; iron ignored; one foe only;
      the AI as Punish's; "{name} steals {target}'s {buff}!". (The S155 plan sentence "moved
      bit-for-bit … a raised DEF / AGL as the amount over base" was superseded by those
      answers.) Built: bank $72 `SkillPlunder` + the 18-row `StealTable` (BuffTable with the
      raised stat split into DEF / AGL), one BattleRNG step, the stat moves through bank $57's
      bases and Upper's / Speed's caps, SuckAll's side marks; the result line (bank $4C line
      6; `{name}` [INS 20] / `{target}` [INS 00] / `{buff}` [INS 30] — measured slots); the AI
      rule + pick (`ScoreSteal72`); custom_skills.json row 234, `{buff}` in the compiler, the
      Skills tab, help 54; the simulator twin `s155_custom.plunder_one` (the walk compares it
      with the ROM byte for byte). Walk `tools/walk_plunder.py` on the user's save +
      `examples/s156_plunder_demo` (THE ROGUE HALL) 41 / 41, negative 31 FAIL.
      BATTLE_SKILL_SYSTEM §13.11, PROJECT_COMPILER §2.64. Not built (not asked): Plunder in
      an all-foes form; a resistance / hit roll.
      **S156 r2 (the user on the ROM: "Seems to work well. One thing - … the next textbox should
      report by how much the effect affects new monster. Same with enemies"):** a stolen raised
      DEF / AGL that rose on the thief adds a page "{name}'s defense / speed goes up by
      {amount}!" (editable: `def_rise` / `agl_rise`); walk 45 / 45, negative 33 FAIL; test ROM
      `DWM-S156r2-plunder-test.gbc`.
- [x] **E13 — more custom skill ids: 30 new skills (ASKED S159; BUILT S160; built S160, USER-CONFIRMED
      2026-10-29 14:48 ("Ok both twins work the same"); test ROM `DWM-S160-twins-test.gbc`).** User (S159): "30 skills would be ok
      and acceptable"; "I do NOT care about making ANY seeds, books and warpwing every work in
      battle. I jsut wanted to check its restricted to thems pecifically and messing with other
      skills/making new skills does not shift this"; (S160) "Mostly likely the new skills will
      be damage skills. but IDK yet. I need the space." / allocation "Sure" (the 16 high ids
      first). **Built:** the 14 item-effect ids whose record +10 = 1 — LifeAcorn, MysticNut, the
      four seeds (`$BC-$C1`, items 13-18), WarpWing, TinyMedal, the six books (`$CC-$D3`, items
      29-36) — hold NEW skills 17-30 (`custom_skills.NEW`); they act exactly like `$EF-$FE`
      (the stock rows filled by the compiler + `ReclaimBaseTable` / `ReclaimTargetTable` /
      own-line rows 33-46 + the id views `FxEstimate58` / `SkillView57` + `LearnFence06`); the
      14 items are field-only for good by their BASE (bank $77 `ReclaimedSkill77`: "Can't use
      this item in battle!" whatever the new skill's record says; their field use, the other
      items, new items on other bases and skill edits never move it). The ladder audit of every
      id-range site, the item path (`HeroItemAction_727a`, ex `Jump_052_727a`), the dead
      airborne check: BATTLE_SKILL_SYSTEM §13.12; PROJECT_COMPILER §2.68. Walk
      `tools/walk_reclaim.py` (PyBoy, the user's save, `examples/s160_twin_demo` THE TWIN HALL)
      44 / 44, negative 33 FAIL. Rejected options (S159): retiring built-ins
      (id-keyed in many forks), a second id byte (every skill list is one byte); the internal
      rows 151-175 are not free (Chance's outcomes, confusion actions, the AI defaults — S130).
      **Found S160, open:**
      - [x] **Two skills evolving from ONE skill freeze the level up** (measured: "… becomes X!"
        forever; bank $51 `LevelUpS04_LearnScan` code 1 finds no prerequisite left to replace).
        The original data never does it (42 parents, one child each); the compiler WARNS since
        S160. Engine fix to decide with the user: when the replaced skill is gone, ADD the second
        (what the simulator's `learn_scan` already does) — a few bytes in bank $51 (free space
        or a far call) + `census_raising.py`'s stub caller. **FIXED S161 (user: "do e17, e13 fix
        both"; built S161, USER-CONFIRMED 2026-11-02 12:43 ("Test fine I guess", on `DWM-S161-mirror-test-2.gbc`); test ROM `DWM-S161-mirror-test.gbc`):** bank $51
        `LearnUpgradeOrAdd51` (26 B of the free tail): the old id gone from `$C0D8` -> the plain
        "… and learned …!" line ($0B02) into the first free slot; measured `tools/walk_mirror.py`
        siblings / later / full / plain (the third child is never learned once the prerequisite
        is gone; eight + two -> the forget menu); `census_raising.py` stub mirrors it (5,073
        level-ups 0 mismatches); the warning reworded (both only at the SAME level up).
        BATTLE_SKILL_SYSTEM §13.12, PROJECT_COMPILER §2.69.
      - [x] **"Evolves from" two or more skills on a custom / new skill is never learned** (the
        S75 crash fence, `$DA+` and now the 14 ids): help 54 said "knows one of them" (wrong —
        a combination needs ALL, DOC_AUDIT S160); the help is corrected. Lifting the fence for
        new skills needs the S75 crash re-measured. **FIXED S164 (user: "Do all of B or however
        much is feasible"; built S164, NOT yet user-tested):** the S75 premise re-read — the scanner
        skips a row with no prerequisite before code 2 (the S75 crash itself was the echo-RAM slot
        40, `SlotProbeGuard50`, which stays); bank $06 `LearnFence06` = `ld a, c / and a / ret`
        (code 2 open for every id); `validate_custom_data.py` accepts it with the scanner's skip
        present; no compiler warning; `raising.learn_scan` learns it; Skills tab note + help 54.
        Measured `tools/walk_combo.py` (`examples/s164_conflux_demo`, THE CONFLUX HALL: Fusion from
        Blaze AND Bang) 8 / 8, negative 3 FAIL; `census_raising.py --quick` 0 mismatches.
        BATTLE_SKILL_SYSTEM §13.8 "S75 fences" (S164), PROJECT_COMPILER §2.72.
      - [x] **The clone census re-measure is timing-sensitive:** a 700-frame window flips 8
        bases between runs (34, 36, 38, 61, 89, 108, 129, 213 — BeDragon likely a real
        difference, the rest the window); S160 kept the S111 verdicts and added the reclaim
        section. Make the census compare whole battles before trusting a re-run. **FIXED S164:**
        `census_skill_clone.py --whole` (the S163 twin method: the RNG pinned at every `BattleRNG`
        call and every `GenerateRNG` call from a ROMX bank, 3 seeds, messages + the board after
        each over the common prefix, fallen allies for the revives) on the S163 engine: 138 bases
        a new skill may run (was 114; the heals, Beat / Defeat, TwinSlash, HighJump, Cover, Dodge …
        — the S163 base view and the heal rig), the reclaimed twins alike; `extracted/
        skill_clone_census.json` regenerated (the compiler / New skill dialog follow it).
        BATTLE_SKILL_SYSTEM §13.9 (S164).
      - [x] **The 17 bases a copy still cannot run (FOUND S164) — FIXED S165 (built S165, USER-CONFIRMED 2026-11-04 19:44 ("Yep looks good");
        the user: "do 1, 2 and 3 and check things yourself"):** the S163 census ran only
        the bases the compiler allowed, so a refused base was never run as a base: `census_act_id_lists
        .py --refused` writes the refused bases' twins into a built ROM's bytes (`poke_twins`) — 40 new
        roots: the 17 bases' reads AND 11 bases S164 had just allowed (Beat / Defeat, Ironize,
        TwinSlash, Ramming, Kamikaze, HighJump, Imitate, Cover, Dodge, SuckAll, LifeSong — their id
        tests sat in paths the whole-battle census never took: the turn order's defensive list, the
        act-state ladder, Imitate's own check). Patched (same size): 13 reads in bank $52, 10 in bank
        $53 → `call ActBase52 / ActBase53`, bank $58 `TurnOrderDefensiveBoost_56cf`'s queue read →
        `call QueueBase58` + 2 nops; the census: 0 unjudged roots (364 sites, every base + the
        refused); `census_skill_clone.py --whole --reclaim`: **155 same, 0 differ** (every stock skill
        a new skill may run, high and reclaimed ids alike — `extracted/skill_clone_census.json`);
        `tools/walk_actbase.py --set s165` (`examples/s165_chorus_demo`, THE CHORUS HALL) — see
        BATTLE_SKILL_SYSTEM §13.14 "S165". Original note: Sacrifice, Bounce (its line 154 vs
        153), Farewell (MP not zeroed), Massacre (130 vs 120), QuadHits / Vacuum (damage), PoisonAir
        (208 vs 206), SandStorm (184 vs 162), DeMagic / ThickFog (casts),
        UltraDown, Tatsu / Diago / SamsiCall (the summon's HP / MP), Guardian / StrongD / BladeD
        (status bits) — act-time id reads the S163 census missed (copies to other RAM, per-id
        tables, message numbers built from the id). Next: run `tools/census_act_id_lists.py`'s
        output compare on these bases' handlers with the copy scan of S163 r2 (every store of the id
        into other RAM followed), patch each read like S163 (`ActBase…`), re-run the census.
- [x] **E14 — the built-in custom skill names out of bank $41 (S156: banked until it binds).**
      **BUILT S164 (user: "Do all of B or however much is feasible"; built S164, NOT yet
      user-tested):** the names past the 94-B region go to the S150 text banks (`custom_skills
      .text_slots` → `gametext.resolve` → TextOverride: bank $41 `SkillNamePtrTable` row id) instead
      of the `ns_text_*` extents; their pointer rows → the empty placeholder. Measured
      `tools/walk_names.py` (a hook after SaveBankAndSwitch's level-2 read: every mode-6 lookup of a
      custom id): the battle announce + `$C190` (Punish, Finish, Rupture, Blunt, Plunder; Tame from
      bank $41), the field SKIL list, the level-up line — 16 / 16, negative (TextLevel1Hook's far
      call off) 12 FAIL. PROJECT_COMPILER §2.72, TEXT_SYSTEM (S164 note). Original box:
      The 17 built-in names overflow the 94-B `gd_custom_skill_names` region by 36 B (S156;
      27 B S155) into the `ns_text_*` extents the new species' names use — the "19 new
      species, 8-letter names + 4-letter nicknames" fixture is a few letters over. Plan when a
      project needs the room: read the custom ids' names (mode 6, ids ≥ $DE) through the S150
      text-override hook from a text bank $80+ (TEXT_SYSTEM "Edited game text (S150)"), which
      frees the region and the extents; measure every name reader (the SKIL menu, the battle
      announce `$C190`, the learn / upgrade messages, Plunder's `{buff}` copy). The user (S156:
      "what do YOU think?") was told: accept the cost now, move them when it binds.
- [x] **E15 — Breeding hints: monuments teach a cross, archives list a family's (ADDED + BUILT
      S158; built S158, USER-CONFIRMED 2026-10-28 13:09 ("Seems to work" / "Happy with results"); test ROM `DWM-S158-hints-test.gbc`).** User: "Since
      I am scrambling breeding, the player needs in-game hints of new combinations" — a
      monument in a custom room (in a gate) reveals a combination the player has not unlocked;
      unlocked by a monument OR by breeding it the first time; a pool, whitelist or blacklist
      (default: everything but the basic), made from the breeding table as it stands; the
      words, a riddle, or both; an archive per family ("would you like to view it?", "It seems
      you have not found any clues yet…", the unlocked ones with whether the player made
      them). Decided: a hint = ONE special-table row ("I want individual"); basic = the family
      table ("what library already knows"); no all-families archive; the same hint on a re-read
      in one visit, a new one the next visit; skip children the player has owned (a monument
      tick, default on); written to the save at once; "Keep reading?" after every entry; the
      archive's art is the author's ("book case with family emblem"); link breeding too.
      Built: bank $69 `wHintRow` (the special row that made the egg), bank $16 region
      `hint_breed_16` → bank $79 entry 11 `HintBreed`; bank $79 entries 10 `HintCommand`
      (pick / riddle / archive start / next) + 12 `HintSay` (the riddle through bank $60
      `TextOverride`); bank $77 story command 8; SRAM bank 3 "H1" $A007 + UNLOCKED $B000 / BRED
      $B100 (2048 hints), bank $73 `HintNewGameClear`; `custom.hints` + `rooms[].monuments` /
      `archives`; the Breeding tab's Hints page, **+ Monument (O)** / **+ Archive (K)**, the
      inserts `{parent1}` / `{parent2}` / `{child}` / `{bred}` / `{family}`; help 78. Walk
      `tools/walk_hints.py` (PyBoy, the user's save) 72 / 72, negative 19 FAIL.
      PROJECT_COMPILER §2.66, DATA_STRUCTURES "Breeding hints (S158)". Not built (not asked): an
      all-families archive; hints for family-table recipes; a hint art tile drawn by the editor.
      **S158r2 (the user: "Archive is gramatically bad … fixable in editor?" → "Update the help
      section with this specifically"):** help 78 § 4 "Fixing the grammar of the default words";
      the default words unchanged (a possible follow-up: better defaults, not asked).
      **S158r3 (the user: "take the shown out" froze the editor):** the Hints table's header
      re-measured every row at each cell (`ResizeToContents`) — fixed (one resize after the fill).

- [x] **E16 — Resistances: the visualiser + setter, EARTH (the 27th), the skills' elements in
      the simulator (ADDED + BUILT S159; built S159, USER-CONFIRMED 2026-10-29 11:05 ("Great, works"); test ROM
      `DWM-S159-earth-test.gbc`).** User: "a proper resistance table visualizer and setter …
      all possible options (vanilla + quake family) … Stat resistances need to be separated
      from elemental … what is HEAT resistance? … are resistances and changes to both skill
      and monster resistances propagated to difficulty simulator?" → "Grouping good. Make sure
      that I can look up which skills fall where … Real earth resistance so I can add new
      earth skills". Found: Heat = the Firebal line, Fire = the Blaze line (two types in the
      game, census S111); monster resistance edits reached the Balance simulator, **skill
      element edits never did** (`Board.elem_override` was filled only by the validators).
      Built: patched bank $51 `SaveBtlS_4404` packs index 26 = Earth into position 27
      (position 0 stays 0: the original AI exactly); bank $79's memorial masks its tag `$F8`
      (Earth in bits 0-1); `RESIST_NAMES[26]` "Earth" (old "Unused" loads); the Resistances tab
      (`editor2/core/resistances.py`, `app/resistances_tab.py`: the grid in six groups, This
      resistance, Skills by resistance + right-click moves), the Monsters / Skills tabs grouped;
      the simulator: `elem_override` / `custom_elem` from the project, Earth at position 27;
      help 79. Walk `tools/walk_earth.py` (PyBoy, the user's save) 40 / 40 + memorial 5 / 5,
      negative 21 FAIL / memorial negative 3 FAIL; walk_memorial 60 / 60 (HEAD 60 / 60, an
      emptied memorial). BATTLE_SKILL_SYSTEM §15.3 "Earth", PROJECT_COMPILER §2.67,
      EDITOR_DESIGN §5.2d. Not built (not asked): renaming the stored FAQ names (the tab shows
      subtitles), per-enemy resistances (the game has none: enemies use the species row).
- [x] **E17 — the enemy AI and NEW skills (FOUND S159; BUILT S161 — user: "do e17", "[AI preference]
      Yes, with a sane base value"; built S161, USER-CONFIRMED 2026-11-02 12:43 ("Test fine I guess", on `DWM-S161-mirror-test-2.gbc`); test ROM `DWM-S161-mirror-test.gbc`).**
      **Built:** the AI judges a NEW skill AS ITS BASE — during the rule chain `$DB8A` holds the base
      (bank $57 `AIViewArm57` -> bank $72 `AIViewArm72`), every record read gives the new skill's own
      (bank $54 `Fork54_RecordIndex`), the view off at the chain end / a veto; then its AI
      **preference** (`gamedata.skills.<id>.ai_preference`, -60 … +60, default 0 = as its base;
      bank $72 `AIPrefEnd72` / region `gd_ai_pref`); the party's damage estimate as the base (bank
      $58 `EstimateView58`); `SkillView57` retired; the simulator's `ChainRules` the same; the
      Skills tab's Preference. Measured `tools/walk_mirror.py` (THE MIRROR HALL, 35 / 35, later 37 / 37
      with `dupcast`; negative 28, later 30 FAIL): twins decide alike (72 / 72 / 81 decisions), new skills cast as often as their
      bases (18 / 18, 3 / 3), PBang -60 never, PSnow +60 30 vs 0, Sleep's veto applies to NSleep,
      the new skill's own MP read in the chain, the estimate = the base's. BATTLE_SKILL_SYSTEM
      §13.13, PROJECT_COMPILER §2.69. **Found S161, open:**
      - [x] **The S81 rule model is wrong for Sleep / Sap / PsycheUp / BoltSlash on a three-opponent
        board** (an INT-200 enemy alone vs three defending monsters: Sleep +40 in the ROM vs 0 in
        `ai_rules`, Sap +30 vs 0, BoltSlash +25 / +5 vs +35, PsycheUp vetoed vs +35 — measured S161,
        `walk_mirror.py` `sim_check`: every chain end of the four, stock and new alike). The S81
        sweep (`s81_sweep_corpus.json`) had ONE party monster. **FIXED S163 (simulator only — the ROM
        is unchanged; user: "Do all of A + fix B4 and B5"; built S163, signed off 2026-11-02 22:29 with the S163 r2 ROM ("Sounds good hand off zip") — this editor / simulator change itself not separately user-tested):** the
        sweep re-run on the user's save with 3 / 2 / 1 party monsters alive, defending or attacking
        (`simulator/sweep_rules.py --party-live / --party-act --wram`, the board each chain read
        captured: 10 boards, `simulator/s163_board_corpus.json.gz`); NEW `simulator/rom_rules.py` runs
        bank $57's own chain walker over a captured RAM image (`tools/sm83run.py`; 160 / 160 chain ends
        exact) and lists what each rule READS; `ai_rules.py` re-derived from the code: the three
        chains' rule lists (a rule runs only for a category whose chain holds it), the id ladders read
        from the rule heads (the S81 sets were the ids SEEN firing on one board), the class bonuses
        $5FFD / $6180 / $61BC / $604A / $60C8 / $6107 / $6144 (count the eligible live opponents
        against their resistance; the FIRST opposing slot is counted twice — a vanilla quirk), $4D56
        (the physical class: the "average DEF" the vanilla code never computes), $6444 / $4C13 /
        $6382 / $4BCC / $66FB / $6C8C exact, the family cut's +20 on the first opposing slot only (a
        vanilla loop bug). NEW `simulator/validate_rules_boards.py`: 1,573 / 1,573 chain ends on the
        ten boards; validate_rules 240 / F10 rules 332 / command 6,411 / F10 1,335 / battle unchanged.
        BATTLE_SKILL_SYSTEM §15.10.5 "S163".
      - [x] **Act-time id lists outside the AI.** **FIXED S163 + r2 (engine, patched; built S163, USER-CONFIRMED 2026-11-02 22:29 ("Sounds good hand off zip", on `DWM-S163r2-echo-test.gbc`)):** NEW `tools/census_act_id_lists.py` (8 census builds: every allowed base on a high
        and a reclaimed id; NEW `tools/sm83run.py` runs each of 363 sites that read `$DB8A` / `$DB4F` /
        `$DCEC` once as the base and once as the new id, taint-tracked; differing ID TESTS and message
        numbers = candidates, judged by hand) found 49 act-time reads where a new skill did not act as
        its base — e.g. a new skill on Vivify acted as Revive (full HP, never fails), one on SickLick as
        LushLicks, one on TailWind as StormWind, the hit ladders of Sleep / the one-shot dances, the act
        routing, the multi-hit continuations, boss protection, revive targets, turn-order keys. Each is
        now `call ActBase…` / `MenuBase50` / `QueueBase…` / `CmpBase53` (banks $50 4 / $52 22 + the
        bank $57 entry 1 caller `Entry1Base52` / $53 17 / $58 5; same size; a new skill → its base via
        bank $72 entry 13 `AIBaseOrSelf72`, every other id unchanged). 9 roots left, judged (names keyed
        by the real id, slot numbers in `$DB4F`, item actions, an equality compare …; `ROOT_VERDICTS`).
        Walk NEW `tools/walk_actbase.py` (PyBoy, the user's save, `examples/s163_echo_demo` THE ECHO
        HALL: 14 stock skills and their new twins under three pinned RNGs — the same battle messages and
        board after each) 44 / 44, negative 16 FAIL. **r2** (the user's test: "EVivify cannot select
        [the] dead monster"): the battle menu's WHO list keeps a COPY of the id (`$DD76` / `$C1C2`) and
        compares it with Vivify / Revive later — the two copy sites now copy the base; walk step `menu`
        (the real menu). BATTLE_SKILL_SYSTEM §13.14, PROJECT_COMPILER §2.71.
        **History:** The duplicate-group conversion FIXED later S161
        (the user: "fix the issues if not too large"; built S161, USER-CONFIRMED 2026-11-02 12:43 ("Test fine I guess", on `DWM-S161-mirror-test-2.gbc`)): bank $53
        `DupCastSkillListCheck_4ed6` `call DupBase53` + bank $72 entry 13 `AIBaseOrSelf72` — a new
        skill is tested against the 77-id `GroupDupSkillList_4ee4` AS ITS BASE (two NEW MAGES: 21 / 21
        conversions vs two stock, `walk_mirror.py` `dupcast`; BATTLE_SKILL_SYSTEM §13.13). The census
        of the other act-time code: S163, above.
      - [x] **Project enemy rows and `EnemyDupConvFlagTable_41df`** (FOUND later S161; **FIXED S162
        — user: "B sounds fine", "make sure in a proper romhack nothing gets messed up not just what I
        have"; built S162, USER-CONFIRMED 2026-11-02 13:27 ("rom works exactly as intended"); test ROM `DWM-S162-volley-test.gbc`):** the per-EID gate
        of the conversion is 486 bytes (EIDs 0-485, 181 set; EID 486 reads the next code byte `$FE`); a
        project row (EID ≥ 519) read past it — 3,259 of 3,321 EIDs non-zero, so whether a project enemy's
        second group spell converted was an accident. Built: `progression.enemies[].holds_group_spells`
        (absent = casts; a copy of an original row keeps its flag; the original rows read-only), bank $6B
        `ProjectEnemyHolds` + entry 2 `EnemyHoldsOf`, bank $53 `DupConvFlag53` (a bounded read: EIDs 0-486
        the original bytes); the Balance simulator reads the rows' flags; Monsters tab **Group spells**
        column + the Enemies dialog's tick box. Found: the flag follows row BLOCKS (early wild rows +
        random battles 0-4 hold back, never a boss or the arena). Walk `tools/walk_holds.py` (PyBoy, the
        user's save, `examples/s162_volley_demo` THE VOLLEY HALL) 13 / 13, negative 3 FAIL.
        BATTLE_SKILL_SYSTEM §13.13 (S162), PROJECT_COMPILER §2.70. Not built (not asked): editing the
        original rows' flags (the table would become a compiler region in bank $53).
      - [x] **`tools/walk_skills.py` (S155) on the user's current save: 2 LoneWolf checks FAILED** — FIXED
        later S161: the walk's assumptions, not the ROM (the user's party is three, with high DEF):
        `run(..., two=True)` now makes "a party of two" itself (party list +2 = $FF, `$CA8D` = 2) and
        `_soft_target` holds DEF 1 for "an enemy alone"; 33 / 33 on the user's save.
      - [x] **The original AI's bugs as project switches (ADDED + BUILT S164 — the S164 audit's B10:
        "Do all of B"; built S164, NOT yet user-tested).** Five rules of bank $57 that do not do what
        they were written for (S81 / S130 / S163 decodes): `$4E36` (AoE +20, the first slot thrice),
        the status-class count (`CallBtlAI_7d4d`, the first slot twice), `$4C41` (family cut, the
        first slot only), `$6BCB` (DeMagic, the first slot thrice), the averages (`FuncBtlAI_7dc5`
        never sums; `AIRule_551b` divides by the sum's high byte). `gamedata.ai_fixes`, NEW
        `editor2/core/ai_fixes.py` (six same-size regions in bank $57, original bytes by default),
        the Skills tab's **Enemy AI fixes…**, the Balance simulator (`ai_rules.evaluate_chain
        (fixes=)`); decoded on the way: `AIRule_551b` (new in the model), MultiCut's `$4C41` row.
        Measured: `simulator/validate_ai_fixes.py` (the ROM's own bank $57 via `rom_rules.Oracle`, the
        S163 corpus + 4 mutations each) 6,763 / 6,763 for all five and each alone, 821 decisions
        differ; `tools/walk_aifix.py` (PyBoy, the demo's TACTICIAN / WARDEN) 8 / 8, negative 7 FAIL.
        BATTLE_SKILL_SYSTEM §15.10.5 "S164", PROJECT_COMPILER §2.72, help 54.
      - [x] **The rule model on arbitrary boards (FOUND S164) — FIXED S165 (simulator only;
        byte-neutral):** 22 rules of bank $57 modelled from their bytes (`ai_rules._s165_rules`:
        $4AF6 / $5EE5 the reflect vetoes, $4B3D the breath veto, $5F1F / $5F91 the capable-foe vetoes,
        $4A94 / $5B4A / $6C0F the option-list vetoes, $47D9 / $62A8 / $5BCD the already-surrounded /
        sandstormed / cursed vetoes, $4890 Upper / Increase's DEF cap (the base DEF of BaseStatDEF_424a:
        x4 party, x2 enemies), $4B8C, $4E76, $54E4, $54BE, $5660, $5739, $59F7) — with the original's
        slips kept (the slot pointer that lands on the next slot's bytes, the count never reset, the
        caster read at index 2 x actor, the stale `$DB58` word …); the trait byte the rules read =
        `$DB8B + slot`. NEW `simulator/rule_gaps.py` (the ROM's chain cached, rule by rule):
        **0 / 7,865** (seed 164, 4 mutations), **0 / 14,157** (seed 165, 8), **0 / 26,741** (seed 7, 16), **0 / 39,325** (seed 11, 24; BATTLE_SKILL_SYSTEM §15.10.5 "S165"); validate_ai_fixes 7,865 / 7,865 both ROMs. Two rules
        need board facts the Balance battles do not carry (`view.base_def`, `view.db58`): left out
        there. Original note: the S163 model is exact on the
        captured boards (1,573) but not on mutated ones — 1,102 of 7,865 chain starts differ for the
        ORIGINAL rules (`validate_ai_fixes.py` prints the rules: `$4AF6` 312, `$5F1F` 203, `$4B3D` 181,
        `$4A94` 75, `$4890` 74, `$5660` 60, `$6C8C` 49, `$4E76` 44, `$5B4A` 42 …); live in the walk:
        `$4DF9` (+5 physical specials, S81 "omitted") and `$4B8C` (penalty 20). Next: per rule, the
        reads (`rom_rules.Oracle(…).chain(reads=True)`) on the mismatching boards, model, re-run
        `validate_ai_fixes.py` until the original rules are exact there too.
      Original note: An enemy (INT 200, AI
      weights 30 / 250 / 30 / 0) whose only skill is a NEW skill on Bang never cast it in
      23-27 actions — the S158 build too; with Boom beside it the AI cast Boom. Trace which
      rule chain / category a new id gets (bank $57 chain tables by id, bank $58 rows,
      `CustomAI57`), then decide with the user. **S160:** wider — INT-200 enemies whose four
      skills are all new (EvilSlash / Beserker / SquallHit / Whistle bases; Sleep / Sap /
      PsycheUp / BoltSlash) cast none in 19-20 actions each, high and reclaimed ids alike
      (walk_reclaim.py `enemy`). Also here: the AI damage estimate of every new skill is row
      `$1B` (CalcSkillDefense), not its base's estimate; the simulator's `core_alias` applies the
      BASE's id-keyed rules to a new skill where the ROM treats `$EF+` generically (both kinds
      of new id) — one decision for both.

**Bottom line (updated S67):** for editor v1 the RE is done and the gap is formats + UI.
**E1 is DECODED (S67, arena path HW-verified)** — for a *new campaign* the remaining work
is **E2** (the authoring backbone, now unblocked: E1's authoring spec feeds straight into
it, and E1 removed part of E2's unknowns by decoding the Arena Lobby scr0 victory cascade
and the `$CAB4` progress tier); E3-E6 are schema / UI / capacity questions on top of
largely-known mechanics.

---

## Phase F — Authorable subsystems: text, custom skills + AI, custom music
Three subsystems promoted from "parked/under-stated" to first-class after the S43
disassembly audit (PROJECT_STATE "S43"). Methodology mirrors the proven arcs
(breeding B1→B6, GFX): **prove understanding with a byte-identical round-trip
keystone first, then relocate/redirect into a free bank, then author**. One item =
one session, each with a hard acceptance test. Honest risk: **S3 and M1 are real RE**
(could expand); their downstream authoring items can't be precisely scoped until they
land. Arc 1 (text) is fully predictable.

### Arc 1 — Text re-section + vanilla-text editing (lowest risk, useful now)
Extends the `[~]` "re-section misassembled tables" item to the dialogue corpus; the
text *format* is fully known (TEXT_SYSTEM.md) and the dumpers already locate every
string, so this is mechanical + byte-perfect. Unlocks Layer-A vanilla-text edits and
yields the E6 capacity numbers.
- [x] **T1 — Text re-section keystone (bank `$47`)** ✅ S43 — resection_text_bank.py:
      69 strings, run $4174–$5b74, 5607 fake lines → labeled `db` with decoded
      comments; byte-perfect, idempotent, data-driven bounds.
      → TEXT_SYSTEM "Source re-section"; TOOLS_AND_DATA; archive: SESSION_HISTORY.
- **S108 note for T2…Tn:** the text corpus is wider than these banks — each corpus
      bank forwards part of its id range to an overflow bank ($1A $1B $1F $21 $22 $3F
      $18 $4F; TEXT_SYSTEM "Text id resolution (measured S108)"), and the region bounds
      must come from the MEASURED `extracted/dialogue.json` (the old
      `text_id_map.json` had 62 / 2,061 right). Bank $47's T1 region misses its first
      string `$40C1` (id $03C8) — redo its bounds first (PROJECT_STATE open defects).
      **DONE S164:** bank $47 re-run from the measured map (`$40C1-$5B74`, 56 strings).
- [x] **T2…Tn — Roll-out across `$42-$46, $48-$4B, $4E`** (one or two banks/session, same
      tool). *Accept:* each bank re-sectioned; MD5 stays `1ca6579…` after each. **DONE S166 (the
      user: "if time allows do C"):** all ten in one session (`resection_text_bank.py --apply
      --name-dispatch`: 1,244 strings as `TextStr_<bank>_<addr>` `db`, the dispatch rows named, the
      copy / show-refresh stubs labelled); `1ca6579…` after each bank. TEXT_SYSTEM "Source
      re-section". Open (not in this box): the overflow banks' strings.
- [x] **T-author — Edit/replace a vanilla string.** A tool that rewrites a vanilla text id's
      bytes (same-size in place, or relocate to a free bank via its pointer-table entry).
      *Accept:* a known vanilla line shows new text in SameBoy; clean MD5 unchanged. Byproduct:
      the E6 per-bank capacity/budget numbers.
      **Built S150 (editor + engine); USER-CONFIRMED 2026-10-17 08:46 ("I confirm everything works")** (user: "Continue on the big ticket items"
      → the audit → "1) Let's start with dialogue. 2) Everything but differentiate by tab within
      editor. Samesize NOT preferred"). Not a tool but the whole path: EVERY text the game shows or
      copies — the 2,560 text ids and 20 tables (battle messages + treats / veils / commands / the
      BeastTail, level-up / spell lines, the battle tutorial; item names / descriptions / use lines;
      field messages, personalities, the families' default names, Watabou; the credits + "TO BE
      CONTINUED") — any length, relocated to text banks $80+: ONE hook where the game finds every
      text (ROM0 SaveBankAndSwitch's level 1 → bank $60 entry 14 → the text home bank), keyed by
      the text's POINTER SLOT (measured per id); `gamedata.text`; the **Text** tab (Dialogue /
      Battle / Items / Menus & field / Credits / Other tabs) replaces the read-only Dialogue tab;
      shared lines edited with their copies. Monster / skill names and descriptions stay on the
      Monsters / Skills tabs (in place, S108 / S110). TEXT_SYSTEM "Edited game text (S150)",
      PROJECT_COMPILER §2.58. *Accept (machine half) MET:* `tools/census_text_override.py` (every
      slot shown + copied on a build with every text edited: 3,850 / 3,850 × 2, the nickname
      redirect 512 / 512; negative fails); `tools/walk_text.py` on the user's save (17 checks, 0
      failed; negative 8 FAIL); clean `1ca6579…` unchanged. *User half:* `DWM-S150-scribe-test.gbc`
      (the throne room's lady, the bag's FairyDew / BayLeaf, "… pours 1 FairyDew on …", THE
      SCRIBE'S HALL / FIELD) + the Text tab in the editor.
- [x] **T-follow (S150) — what the Text tab does not reach yet. CLOSED S166 (built S166, NOT yet user-tested; (d) closed by design; the user's test: "Everything works BUT … the NO has a bit of a glitch" = an S128 fault, fixed S166 r2, built S166 r2, NOT yet user-tested).** **S166 ((a) the other screens, (b), (c); the user: "Do A1-3, close A4"):** (a) rest — the windows of banks $09 (shop, Vault, gate list, naming) / $0A (Grandpa, the egg appraiser) / $12 (the farm, the namer, the library — its S26 / S27 `LibWinLayout_*` run re-emitted, labels kept) / $18 (the link mode) / $50 / $51 (the battle) re-sectioned as labeled `db` in both trees (25 runs, byte-neutral `1ca6579…`; every `ld de, $<stream>` named, the 12 drawer entries named — `LoadPaletteFromDE` $50:$75F0 was a misnomer: DOC_AUDIT S166), each run a compiler region; the screens' letters MEASURED on a PyBoy tour of the GLOSSARY HALL (one NPC of each service + a battle + the ITEM page, the user's save): a cell's letter = its tile's 8 x 8 shape against the text font (bank $4F) — every screen keeps the same typeface at its own tile numbers ("NO" = `$31 $32` / `$9D $9C` / `$A8 $A7`); 47 more editable words (the shop, the farm, the Monster Namer, Grandpa, the egg appraiser, the egg page, the battle) with each screen's own letters; not editable: the naming keyboard, the pedigree picture, the battle's join / party-full windows (bank $51: an UNDECODED writer re-letters tiles $83-$8A / $9C-$9E between the text renders and the draws — measured: misc 10 "WHOSTROK" is drawn, the screen shows "WHO INFO OK"; next: hook VRAM writes to tiles $82-$8A after the misc 27 render to find it), the link-cable windows (banks $15 / $18 — no partner in PyBoy), windows no tour opened (68 of 136 streams). (b) the packed rows ARE text CANVASES: the engine draws a text into tiles (`ld hl, <tile address> / ld de, <cols, rows>` → [$C827-$C82A], bank $09 `LoadFld9_412f` / $51 `LoadBtlS_73a3` …) and the window shows cells of it: the Vault's PUT / TAKE / EXIT = field 11 cut 4 / 4 / 4, ITEM / GOLD / EXIT = field 12, Grandpa's EXIT = field 16 cells 1-4 (8-cell canvas), field 85 = the Vault's ITEM box; `WHOINFOOKMONEGG` (field 74) is read only by bank $18 (the link mode); misc 9 `Who Us Thm` by no code found — the Window words page edits the slots (key `T:<table>:<row>/<offset>`, the row rewritten in gamedata.text). (c) the tables' windows measured on the same tour (`text_widths`): battle messages, level-up lines, item descriptions and use lines 18 cells, item names / personalities 9 (+ the credits 20 / 11, S153) — the Text tab warns past them (never on the game's own rows); not drawn on the tour (no width claimed): spell lines, treats / veils / commands, the BeastTail, the tutorial, Watabou. (d) the debug texts (bank $41 modes 0 / 1, bank $56 mode 0, bank $55's viewer): CLOSED BY DESIGN — the developers' viewers no normal game reaches (the user: "close A4"). PyBoy: `tools/walk_window_words.py --services` 50 / 50, negative 11 FAIL. PROJECT_COMPILER §2.74, TEXT_SYSTEM "Window words (S165)" + "Text canvases (S166)", DATA_STRUCTURES "Window layout streams (S165)". **S165 ((a), built S165,
      USER-CONFIRMED 2026-11-04 19:44 ("Yep looks good")): the words drawn in the WINDOWS are editable — the Text tab's Window words
      page** (`gamedata.window_words`, editor2/core/window_words.py, PROJECT_COMPILER §2.73): the
      field menus (bank $07: INFO ITEM / SKIL OPTN, the INFO page's ATK DEF AGL INT WLD / HP MP /
      MASTER / NEXT LV, ITEM's USE / DEL, SKIL's USE MP, OPTN's TEXT SPD / CH ORDER / CH PLAN /
      JOURNAL, CHARGE / MIXED / CAUTIOUS / COMMAND, YES / NO) and the title menu (bank $15:
      CONTINUE / NEW GAME / VS MODE / BREEDING) — 42 words, the same length at most, the letters of
      the screen's measured font. **Correction of the S164 note below:** the field menu's words are
      window LAYOUT STREAMS in bank **$07** (not $15 — bank $15's are the title / map / arena
      windows; DOC_AUDIT S165); a stream = `dw position`, cells (TILE numbers: the field keeps a
      23-letter font in VRAM, no Q / Z / lower case), `$D8` newline, `$D9` end, drawn by 8 copies of
      one routine (banks $07 $09 $0A $12 $15 $18 $50 $51; DATA_STRUCTURES "Window layout streams
      (S165)"). Measured: `tools/census_window_layouts.py` (119 streams in 31 runs, 15 drawn in the
      tour with their font measured), `tools/walk_window_words.py` 36 / 36, negative 5 FAIL.
      **Open:** the other banks' windows (shops $09, breeding $0A, $18, the battle $50 / $51 — their
      fonts not measured; their words read as other tiles), (b)-(d) below. (a) Words drawn as TILES,
      not text: the field menu's INFO / ITEM / SKIL / OPTN, the INFO page's ATK / DEF …, the HP / MP
      bar (measured S150: no SaveBankAndSwitch call draws them) — locate the tile strings and their
      readers; (b) the field messages holding several menu words in one line (`PUT TAKEEXIT`,
      `ITEMGOLDEXIT`, `WHOINFOOKMONEGG` …, bank $41 mode 2 rows 11 / 12 / 16 / 74; misc rows 9 /
      10 / 27): which screens show them and how they are cut is NOT measured — the help says keep
      each word's length; (c) the text window widths of each table (battle window, item page,
      credits) beyond the dialogue box's measured 2 × 18 — the editor warns only for dialogue;
      (d) the debug texts (bank $41 modes 0 / 1, bank $56 mode 0, bank $55's viewer) are left out.
      **S164 (found, (a)):** the field menu's words are not tile pictures but WINDOW LAYOUT
      scripts in bank $15 (e.g. `$15:$6855` "INFO" between `$FF $D8` / `$FE` / `$E0` blank /
      `$EE` / `$EF` border bytes, then "OK", "NO" …) — the same glyph codes as text (A = `$24`, a =
      `$3E`). Next: decode the layout format (its reader in bank $15 / ROM0), list every window's
      words, make them editable (same length first) with a measured walk.

### Arc 2 — Custom skills, then per-skill AI (high value; one real RE gate)
Skill *effects* are a known pattern (`SkillFunctionTable $52:$4011`, **222 entries** ($00–$DD)
→ 115 handlers, dispatch `$52:$6CC7`; names `$41:$4539`); plus the now-decoded
`SkillMPCostTable $07:$570C` (u16, 999=ALL) and `SkillLearnReqTable $06:$50E0` (18B/skill).
The editor data side is captured in `extracted/skill_records.json`; the **presentation**
layer (record params, item/meat, animation dispatch) is decoded (S46, `BATTLE_SKILL_SYSTEM.md`
§7–§10). Remaining RE: the full AI weighted-pick (S3). (S2c message format done + validated 2026-06-28; S2c-anim renderer reversed + emulator-verified 2026-06-28 — see §11.)
- [x] **S1 — Skill data foundation** ✅ S44 — SkillMPCostTable ($07:$570C, renamed
      S51) + SkillLearnReqTable ($06:$50E0) decoded + FAQ-validated;
      skill_records.json (222 = 155 skill / 37 item_effect / 30 internal);
      build_skill_tables.py --selftest byte-identical; BugCut (id 215 = the
      Bug-family cut) proven 3 ways + renamed, SameBoy-confirmed; bank $52 header
      corrected ($6CC7 / 222 / 115). → BATTLE_SKILL_SYSTEM; DOC_AUDIT #12–14;
      archive: SESSION_HISTORY Part 3.
- [x] **S2 — Custom skills (ARC, not a single item).** (CLOSED S157, clean-up: every child
      built — custom skills as project data S111, new skills S111d / S155 / S156; only the
      optional per-enemy hit-blink stays banked by the user.) S45 marked this "done" off a
      narrow POC; corrected (S46). The arc:
  - [x] **S2a — Alias EFFECTS POC** (S45, SameBoy-confirmed; S155: the ids $DE / $DF are
        Repel / LoneWolf now, the alias commit neutralized — E11): net-new ids $DE Scorch /
        $DF Smite via commit-time templatize-to-Blaze + $db86 stash + FarSkillFork.
        Narrow (single caster, Blaze-shaped). → §1–§6; KEY_LESSONS S45; archive: SESSION_HISTORY.
  - [x] **S2b — Record-table round-trip + presentation foundation** (S46,
        byte-neutral): record table $54:$4013→$41CF (222×19B) decoded, FAQ-validated
        field map, re-sectioned to `db` in bank_054; item-effect/meat system; animation
        dispatch located. → §7–§10; archive: SESSION_HISTORY Part 3.
  - [x] **S2c — Effect MESSAGE format** (S47): bank $4c is the shared text VM;
        $dd70/71 = a packed hit/miss message-id PAIR (mode-0 two-level table
        $4c:$4019); 67/67 statically-resolved skills FAQ-validated. Tool
        decode_effect_messages.py → effect_messages.json. → §9; archive: SESSION_HISTORY.
  - [x] **S2c-anim-cleanup — convert the verified battle-anim DATA tables to `db`/`dw` in the
        disassembly (label-only, byte-neutral).** **DONE S112** (box found stale S117: bank $5F
        `AnimCmdTableFoe/Own`, `AnimRoutineTable`, `AnimRoutineIdxParty/Enemy/Link` and the
        `AnimFrameTable5C/5D/5E` are `db`/`dw` with comments — BATTLE_SKILL_SYSTEM §11.9).
        Original text: [OPEN — blocked on `$5f` map-script RE] The
        anim tables (`$5f:$56ed/$57d5/$58bd/$58dd/$59c3/$5aa9`; `$5c/$5d/$5e` frame tables at
        `$4071`+) currently mis-disassemble as instructions. `tools/emit_anim_data_sections.py`
        emits byte-exact directives, but the `$5f` span overlaps mgbdis `Map*_Script*` labels
        (some bogus, some maybe-real) — see DOC_AUDIT #15. **Must reverse the `$5f` map-cutscene
        script accessors first** to set correct boundaries, else risk mislabeling real scripts
        or absorbing them into anim tables (a silent error a passing MD5 won't catch). The
        `$5c/$5d/$5e` frame tables have the same code/data-interleave hazard.
  - [x] **S2c-anim — Animation renderer reversed** (S47, emulator-verified): $dd68 is
        a metasprite/OAM engine; full chain skill id → $5f:$52F0 → side tables
        $58dd/$59c3/$5aa9 → routine table $58bd ($0d = no visual) → builders
        $5c/$5d/$5e; 3 presentation layers (sprite anim, sound+flash, SCY shake).
        Tool decode_battle_animations.py → battle_animations.json (45 anims).
        → §11; archive: SESSION_HISTORY Part 3.
  - [x] **S2d-audit — Skill-id bucketing map** (S48, byte-neutral): $db8a, 254 reads /
        9 banks → reduces to a small verified fork set; keystone = the record indexer
        $54:$4013 (3 sites — one fork fixes magnitude/targeting/MP/status/ai_weight +
        the enemy AI). Tool map_skill_id_buckets.py (self-checking).
        → §12; KEY_LESSONS S48; archive: SESSION_HISTORY Part 3.
  - [x] **S2d — Skill #1 MagicBurn ($E0)** (S49, user-confirmed): non-aliased,
        end-to-end — own record/handler/name + announce + animation + hit-flash +
        cast sound via clean indirection (AnnounceTemplateTable slot, $4c:$7326
        message pool, GetPresentId proxy in $5f). Per-skill recipe: **§13**.
        → KEY_LESSONS S49; archive: SESSION_HISTORY Part 3.
  - [x] **S2e — Skill #2 Tame ($E1)** (S50, user-confirmed): recruit + anti-abuse
        damage (ATK/4), single-target. New reusable infra: custom-message render fork
        ($FD → per-skill pool string) + presentation timing (note→hit sequencing).
        → §13.5 + §11.7; TEXT_SYSTEM ($FD fork); KEY_LESSONS S50; archive:
        SESSION_HISTORY Part 3. **Follow-ups split out as the next three boxes.**
  - [x] **Tame Stage 2 / SKILL EVOLVE** (S52). Crank reverted (`TameMeterTable` dw
        10/100/400 = FeedMeat/PorkChop/Sirloin; the box's "$000A = Beef Jerky" was a
        mislabel and "mirrors in bank_052" was FALSE — the vanilla cap; DOC_AUDIT S52).
        3-tier chain $E1→$E2→$E3 via `LearnLoopFork` (bank $06 loop-bound splice +
        `CustomLearnReqTable`); vanilla EVOLVE/replace semantics (prereq path);
        real MP 10/30/50 via `MPPtrFromId` fork of ALL THREE `$570C` readers;
        `AnnounceIdxFork` (vanilla table tail overlaps code at `$58E8`); upgrade-msg
        "!"-orphan fixed by `MiscText_03_Paged` repoint. *Accept variance:* natural-to-
        Slime DE-SCOPED by user ("editor lays real data" — the fork makes any species
        slot work); harness KEPT per user. Learn/upgrade user-confirmed (v34); MP
        charge + meter values + msg page-split built, NOT yet user-tested.
        → §13.6 (systems), §11.7 (blink), KEY_LESSONS S52.
  - [x] **§13.4 follow-ups** (CLOSED S157, clean-up: (a) the custom-id name insert S111 —
        bank $50 `SaveBtl_5ad2`; (b) the `$FD` escape became the general custom-message
        path with Tame, S50 — BATTLE_SKILL_SYSTEM §13.4 / §13.5) — (a) custom-id skill-NAME insert so name-inserting
        announce templates work for ids ≥ $DE; (b) a 2nd bespoke-message render path
        beyond the single `$FD` escape. *Accept:* a custom skill using a
        name-inserting stock announce template renders correctly. → §13.4.
  - [ ] **(optional polish) Per-enemy hit-blink** — mechanism SOLVED S52 (HW captures):
        enemy is BG-DRAWN; blink = tilemap toggle, bank `$5f` entry 5, `$da83` phase →
        `$da84` sub-dispatch `$4b99` (blank `$4ba5`/enemy `$4bcb`, copy `$4e1f`).
        Implementation deferred by user ("bank it"). Plan: drive the blink phase from
        `TameGateHook` via `$da82/$da83/$da84/$da34` state injection; expect 1-2
        SameBoy iterations. Full map: → §11.7.
  - [x] **S2f — FIELD-cast custom skill (e.g. teleport/warp).** (CLOSED S157, clean-up: Anchor
        `$E4`, S73 — BATTLE_SKILL_SYSTEM §14 "closes the §13.4(c) open item"; Repel S155.) A different code path the
        battle foundation (§13) doesn't touch yet — genuinely new groundwork. *Accept:* a custom
        field skill (warp) fires from the field menu in SameBoy.
- [x] **S3 — AI selection RE (partly answered S46).** (CLOSED S157, clean-up: the whole AI
      decoded + modelled S80 / S81 — `simulator/ai.py` 26 / 26, the rule chains 240 / 240 —
      and annotated S82, BATTLE_SKILL_SYSTEM §15.) **Found:** the per-skill AI lever is
      **record +3 (`ai_weight`)** — the enemy AI (`$57 AIState3SkillSums_7529`) walks its skill list and
      SUMS record[+3] into the score table `$dce4`, then picks weighted (Sacrifice/MegaMagic=0).
      Distinct from per-monster enemy-stats `+17..20`. *Remaining:* trace the weighted pick + how
      per-monster weights combine; confirm with a SameBoy watchpoint on `$dce4`/record+3.
      *Accept:* selection algorithm documented (MONSTER_DATA battle-AI subsec).
- [x] **S4 — Per-skill AI authoring.** (CLOSED S157, clean-up: the Skills tab's Monster AI
      box — plan / weight / element, S110; the custom skills' own AI rules, S155.) Likely easy now: edit record +3 (`ai_weight`) per skill
      (round-trips via `build_skill_tables.py`). *Accept:* changing a skill's ai_weight measurably
      shifts enemy choice in SameBoy.

### Arc 3 — Custom music (discovery-gated; longest pole)
Unparks the "custom music" line. ~~Song data lives in banks `$61 $62 …`~~ **CLAIM
FALSIFIED S61 (DOC_AUDIT S61):** the engine is entirely ROM0 ($3331–$3AB2 region,
VBlank-driven) and ALL audio data lives in banks **$1C/$1D/$1E** (master table @
ROM0 `$3466`); banks $61+ hold sparse non-audio data. Owning doc: SOUND_SYSTEM.md.
- [x] **M1 — Audio engine + data discovery (RE, no patch).** DONE S61 (byte-neutral).
      Master table, per-id channel records, 2-byte-pair sequence format, pitch/noise/wave
      tables all pinned; `tools/enumerate_songs.py` + `extracted/songs.json`: 86 sounds /
      158 streams, all terminate, zero overruns; track $06 decoded note-by-note.
      **BONUS (user-supplied DWM2 GBS):** DWM2 runs the same engine family — pitch table
      + all 16 wave instruments byte-identical, same stream format; **DWM2 BGM #06
      (user's target track, internal id $16) = 1,762 B of relocatable data, direct port
      judged feasible** (SOUND_SYSTEM.md §7). This replaces MP3 transcription for the
      user's custom-well-music goal.
- [x] **M2 — Song round-trip keystone.** DONE S62, acceptance exceeded: `tools/song_codec.py
      selftest` decodes ALL audio in banks $1C/$1D/$1E (157 streams incl. 4 orphans) and
      re-emits the full 16KB banks **byte-identical**; `extracted/songs_spec.json` is the
      M3 common intermediate. Grammar corrected en route (no 3-byte $FC token; loop-jump =
      Bn-pair prm=$FC + target pair — SOUND_SYSTEM §5, DOC_AUDIT S62).
- [x] **M3 — Custom song authoring.** Core acceptance MET (custom tracks play in-game,
      user-confirmed S62/S63); M3a complete; M3b/M3c open below. (CLOSED S157, clean-up: M3b /
      M3c done S64, the Music tab S116, songs at campaign scale S147; the CI gap below stays
      open on its own.)
  - [x] **M3-POC (S62, user-confirmed by ear):** DWM2 BGM #06 ported into custom well
        room $6B (BGM NPC, SetBGM $9E). **ZERO ROM0 changes** — ids $9E-$A0 ride the
        4 orphan record slots @ $1E:$419D that the open-ended master-table row already
        resolves; translated streams (5,035 B) in bank $1E filler @ $6B80.
        **DWM2→DWM1 translation layer** (song_codec.py, trace-equivalence proved): DWM2's
        $AC/$AD call-return phrases (stored past $FF!) inlined; per-slot mark loops →
        Bn/$FC jump form; nested counted loops unrolled; headers carried verbatim
        (field-identical parse, verified in the GBS driver). SOUND_SYSTEM §7 has the
        full DWM2 driver grammar.
  - [x] **M3a — general song slots. COMPLETE S63, USER-CONFIRMED (v4 + v5: two custom songs live).** The ROM0
        free-run blocker dissolved by auditing our own claims instead of vanilla filler
        (KEY_LESSONS S63): `MapIDClampForDispatch`/`ForPalette` were byte-identical
        twins (merged @ $3BC2, both labels one body) and `CustomGFXMapID` was dead
        since S42 (deleted) — freeing the 24-B $3FE8 slot for **`AudioMasterTableExt`**
        (3 vanilla rows byte-identical + row `[$9E,$4001,$74]` + sentinel; one spare
        future row). One 2-byte operand repoint @ $33D9 (`AudioProcess`). **Bank $74 =
        song bank** (fixed 95-slot record area $4001-$417C, streams from $4180;
        `song_codec.py emit-song-bank` ← `extracted/custom_songs.json`); BGM #06
        migrated byte-identically (import-port; static re-trace matched S62's
        1858/1566/2287 event counts); **bank $1E reverted to 100% vanilla** (orphan
        route retired). Static proof: all vanilla ids $00-$9D resolve identically
        through the new table. Capacity: ~31 3-ch songs / 10,965 stream B free.
        *v4 acceptance MET (user)*: well BGM identical, no issues; save/reload
        transience = vanilla SetBGM (SOUND_SYSTEM §8, M3b room-defaults). *Also fixed en route*: S62's silent
        compiler-regression break (bank_060 hand edits folded into the example
        project; pin `168c5f1b…`→`c23beed7…`; DOC_AUDIT S63).
  - [x] **CI gap (S63)**: `.github/workflows/verify.yml` runs only
        `verify_integrity.py` — add `editor2/tests/test_compiler.py --rom` so
        compiler-owned-bank hand edits fail in CI, not two sessions later.
        **FIXED S164:** (the S63 note was loose — CI ran the clean + patched builds, not the
        verifier). The compiler needs the original ROM (`data/DWM-original.gbc`, read by
        `loot.py` and the censuses) even in its fast mode; CI now copies the byte-perfect clean
        build to `data/` inside the runner (never committed), installs PyBoy / Pillow / numpy / PySide6 6.9.1 (test_compiler imports editor modules; Qt offscreen), and
        runs `tools/verify_integrity.py` (all checks) and `test_compiler.py --rom`. Not run on
        GitHub from here (no push) — the first push is its acceptance.
  - [x] **M3b — USER REQUIREMENTS (S62): song LIBRARY in the editor** — import multiple
        custom songs, assign to rooms/gates/events (SetBGM wiring per assignment).
        **DONE S116 (P3.13b, the Music tab; NOT yet user-tested).**
        *v5 BUILT + USER-CONFIRMED S63*: **DWM2 BGM #07**
        (GBS index 6 → internal id $19; song map @ GBS $0FC0) → DWM1 ids $A1-$A3,
        2,471 B in bank $74 via new `add-gbs-song` mode; room $6C screen 0 NPC (5,6)
        `SetBGM $A1` — wired through project.json + `--apply` (bank_060 now
        compiler-generated; pin `3009b75e…`). End-to-end trace proof from ROM bytes
        vs GBS bytes (954/645/840 ev). Foreign `$AA`×20 = DWM2 ornament, verified
        non-flow @ GBS $37AE, dropped as no-op in DWM1 — ear test judges.
        *v5 acceptance MET (user)*: both NPC songs play; $AA-ornament drop
        unremarked by ear. Remaining M3b (then): room defaults, schema, MIDI.
  - [x] **M3b — COMPLETE S64, USER-CONFIRMED (v6)**: room-default music for
        ANY mapID (vanilla or custom) + `custom.music` schema. Traced
        `LoadNewBGMIdIntoA` ($01:$432D; caller runs on map entry AND
        save-load — hence the S63 transience) + `RoomBGMTable` ($01:$4373,
        $70 entries, re-sectioned from fake instructions in both trees);
        SAME-SIZE 70-byte rewrite dispatches bank $71 entry 2
        `CustomRoomBGMResolve` first (E-return; generated 128-entry
        `CustomRoomBGMTable`; gate floors excluded). Schema: `music.
        {libraries, songs, room_defaults}` + `rooms[].music`; music emitter
        owns bank $74; full 31-song DWM2 catalog committed
        (`extracted/dwm2_song_library.json`, all trace-proven;
        `custom_songs.json` retired byte-identically). v6 confirmed:
        Library ($12) plays the MIDI song, gate_island ($6B) defaults to
        BGM #07 incl. save/reload, NPC overrides still work. Details:
        SOUND_SYSTEM §8, PROJECT_COMPILER §2.9.
  - [x] **M3c — MIDI import. COMPLETE S64, USER-CONFIRMED (same v6)**:
        `tools/midi_to_song.py` (pure-python SMF 0/1): frame-accurate
        boundary rounding (engine lengths ARE frames — S64 correction,
        SOUND_SYSTEM §4), per-channel monophonize, lowest-mean-pitch→wave
        auto-map, $A7 tie-holds past 255 frames, `$A3 $80` groove-off
        (every groove row is live vibrato — §5), `B0 $FC` whole-song loop,
        decode round-trip check. dq6_town1: 3ch, 1,325 B, 92s loop.
  - [x] **DONE S116 (CustomBGMChanTable, bank $71 entry 6; SOUND_SYSTEM §1).**
        **InitBGM channel-count extension** (unblocks DWM2 BGM #04's noise
        channel + 4/5-channel jingles as BGM): InitBGM starts exactly 3
        consecutive ids for a normal BGM; the music emitter currently pads
        2ch→3ch silent and DROPS >trio channels with a warning. Extension =
        a per-first-id channel-count column (or id-range rule) in the
        InitBGM path.
  - [x] **DONE S116 (gates: `music.gates`, bank $71 entry 2; battles: `music.battle`,
        entry 7 — SOUND_SYSTEM §10; event jingles stay script `set_bgm`).**
        **Gate/event music assignment**: gate floors derive music from the
        floor path ($34 / boss-type table), deliberately excluded from
        CustomRoomBGMResolve (wMapID is not room-meaningful in gateworld).
        Assigning per-gate/per-floor music needs its own hook at the
        gate branch (+ event triggers = script `set_bgm`, which already
        works).

**Recommended order:** T1 ✅ → S1 ✅ → S2a–S2e ✅ → **Tame Stage 2 ✅ (S52 — four
custom skills live, evolve chain proven)** → S2f (field
skill) / S3 → S4 → M1 → M2 → M3 / T2 roll-out, slotting text roll-out into spare
sessions. Fire the two RE discovery sessions (M1, S3) before their authoring items
depend on them.

---

## Phase N — Add NEW monster species (ids 224–255, 32-slot budget)
User goal: add brand-new monsters *on top of* the existing 221 (not reskins of
existing slots). Scoped Session 28. Architecture: **high-table + single forked
loader, vanilla 0–220 byte-identical** (full detail in MONSTER_DATA "Species ID
geography"). Species id is a byte → first free id **224 (`$E0`)**, budget **32**.
Beyond 32 needs 16-bit ids everywhere (avoid).

- [x] **N1 — Scope + slot map** (S28): 256-slot species map (map_species_slots.py,
      self-checking); single indexers verified; slot geography 215–219 special /
      220–223 empty / 224–255 free. → MONSTER_DATA "Species ID geography"; archive: SESSION_HISTORY.
- [x] **N2 — Info-table fork (keystone)** (S29/S30, SameBoy-confirmed): SaveMon_4446
      forked zero-shift, id≥224 → bank $6A high table; ids 0–220 byte-identical;
      tool-owned (build_new_species.py ← new_species.json). → MONSTER_DATA; archive: SESSION_HISTORY.
- [x] **N3 — Enemy stats: NO fork needed** (16-bit EID; EID 518 @ $14:$7EB3, bank
      trailing free); wild-encounter wiring tool-owned (same-size EncounterPoolData
      edit, validates the slot was empty). SameBoy-confirmed. → MONSTER_DATA; archive: SESSION_HISTORY.
- [x] **N4 — Sprite + palette, BAKED** — follower half = **G1** (S34: all-8-copy
      gfx-ID fork, attr-overshoot fixed at root, clean-attr mask $B8, art stored
      un-flipped); battle half = **G2** (S35: $2b9f same-size repoint → $7e01;
      HighBattlePal fork in $17 filler tail). User-playtested OK.
      → MONSTER_DATA "NEW species followers" / "NEW species battle sprite";
      KEY_LESSONS S35; archive: SESSION_HISTORY Part 3.
- [x] **N5 — Name / joinability / breeding / library wiring** — DONE S32,
      user-tested: all 3 breeding paths (result append; parent via the forked $0301
      loader; display via FamilyRecipeResolve); hatch crash fixed
      (FollowerArtResolve0b, bank $0b); default-nickname/narration overshoot fixed
      (LoadModeBaseRedirect @ ROM0 $00F0 → short-name "Gorb" @ $41:$7FF9). Lineage
      parent-name line fixed S38 (HighModeTable4D mode-0 → "Snaily   BattleRex",
      two fixed 9-char fields). → BREEDING_SYSTEM; MONSTER_DATA; TEXT_SYSTEM;
      archive: SESSION_HISTORY Part 3.
- [x] **N6 — Top-range gates: NOT species gates** (S31): the 4 cp-ladder sites branch
      on $db8a (a skill/effect id, never a species byte) — false positives; no patch.
      → MONSTER_DATA "Species ID geography" N6; DOC_AUDIT; archive: SESSION_HISTORY.
- [~] **G3 — new_species.json schema fold + capacity** — **the fold is DONE S105 as
      project.json `custom.species`** (P3.9b; PROJECT_COMPILER §2.21): one
      project entry drives every new-species artifact through 17 compiler
      regions + bank $7E (Gorbunok's bytes identical until G3 re-addressed
      them to row 224-221); the hand-staged
      pieces are deleted; `new_species.json` is historical. **(1) CAPACITY —
      DONE S105 (USER-CONFIRMED 2026-09-30 ("Confirm all three appear as expected")): 19 species, ids 221-239** (user:
      "Alright, 19 monsters it is"): the game's ceiling (seen bits 0-239,
      family codes $F0-$FA, follower router wrap at 240); the eight follower
      forks compute the gfx-ID into WRAM `wNewSpeciesGid` (no tables), every
      other table is 19 rows, names packed into bank $41's free extents
      (PROJECT_COMPILER §2.21; PyBoy: followers, battles, joins, library pages
      for ids 221 / 224 / 239). **Still open:** (2) 19 nine-letter names each
      with its own nickname do not pack — no more bank-$41 space; (3) the real
      description TEXT (line 2 is still "the description of
      species N", `description_from`); (4) the editor's thumbnails for the
      project's species (P3.10). Original item: One
      JSON drives EVERY Gorbunok artifact (info, enemy stats, encounter, name,
      short-name, library, breeding, **the real description string** — line 2 still
      reuses Dracky's $60BC placeholder — and the art hooks) through
      build_new_species.py; reproducible from the clean tree. *Accept:* rebuilding
      from the JSON alone reproduces the current baked state byte-for-byte; the
      hand-staged pieces are deleted.

## S73 user-directed item — custom skill $E4 "Anchor" (outside the numbered phases)
- [x] **SHIPPED, USER-CONFIRMED** (v1 mechanics + S73b descriptions/battle rejection; pin `224b1176…`): field-cast skill
  "Anchor" — anchor a STANDARD gate floor → confirm dialog → warp to GreatTree
  (WarpWing recipe); cast in town → confirm ("spend most MP") → return to the
  exact anchored floor, regenerated + FORCED standard, 3/4 of current MP
  charged upon arrival; anchor persists through save (save-image bytes
  $D9D7-8), single-use, overwritten by re-anchoring. Error dialogs in
  special/boss/custom rooms and for no-anchor town casts. Slim (new-game
  harness) knows it. v2 backlog: boss-room anchoring (needs the 53-site
  boss-script flag survey), "can't use in battle" message (battle cast is a
  silent no-op in v1), YES/NO default-cursor feel, dedicated script-container
  room instead of medal_vault hosting, optional persist-after-use policy flag.
- [x] S73b (user feedback round 1): mechanics USER-CONFIRMED; skill
  descriptions added for $E0-$E4 (blank-box fix; table $56:$6667 found);
  battle cast now rejects via StepGuard's exact path (message, no turn
  consumed, excluded from the AI pool). New pin `224b1176…`. The reported
  save-wipe + castle-top corruption did not reproduce (user retest + 3 PyBoy
  cycles) — transient/unconfirmed, watch.
- **S74 (2026-08-01, v2 2026-08-02): Earthquake chain $E5-$E8 — v2 BUILT +
  PyBoy-verified end-to-end, awaiting user test.** v2 delivered: allies hit
  even on a battle-winning cast (step-6 victory gate; `$70bd` lands
  victory/defeat one action later); Infernos wind anim removed at the
  anim-index source (`GetAnimPresentId` → quiet id, idx `$0D`) with the
  ordering announce → tier-count shake bursts (1/2/3/4 × 16 f) → damage
  text; 2-line announce (`$F1` exonerated); bank $056 SKIL descriptions for
  all four tiers; ROM0 reverted to vanilla. v3 (2026-08-02b): announce -> shakes ->
  blink/damage ordering (shake train lives in the cast-anim slot), 3-line
  "Allies are caught in the seismic wave!" banner, per-target "But X flew
  above it!" fly beats on both sides (solo-caster silent). v4 (2026-08-02c): banner box-fit,
  party-side-only fly line, honest per-beat damage sounds. Remaining
  backlog: earth-resistance slot (+$29) semantics; caster derivation
  robustness (two same-tier queuers); all-enemies-flying cast is a no-op
  (the commit has no valid target — vanilla behavior); full "the seismic
  wave" wording needs the engine-driven page path (gate-inserted renders
  cap at 2 lines).

## S75 user-directed item — custom skill $E9 "Mourn" (outside the numbered phases)
- [x] **BUILT + PyBoy-VERIFIED, awaiting user test** (patched pin `a914e489…`):
  battle skill "Mourn" — single-foe attack; damage = the vanilla ATK-vs-DEF
  physical roll × (dead allies + 1): 0 dead (all alive or caster alone) = 1×
  = a normal attack, 1 dead = 2×, 2 dead = 3×. MP 10. Natural learn:
  standalone, lvl 3, no prereq. Announce "used Mourn!"; boost banner
  "Fallen allies / lend power!" (2-line, 40-frame hold) only when the
  multiplier fired. Presentation: EvilSlash proxy played TWICE back-to-back
  (anim-slot replay, sticky $FF terminal). Architecture new to this session:
  the SECOND dispatch trampoline (MournDispatch52 in the $52:$6c56 dead
  bytes, `call CalcDefenseWrapper` instead of MegaMagicDamage_653e) lets any
  custom skill pick which vanilla damage machine seeds $db56 — zero cost to
  existing customs. Measured: multipliers 1×/2×/3× incl. persistence across
  8+ rounds after the engine's KO scan ($dd1b three-state finding: presence
  = != $FF, NOT == 0); MP deduct + afford stop; announce→banner→damage
  ordering; kill chain + victory; Tremor/Infernos/plain-attack regressions.
  Details: BATTLE_SKILL_SYSTEM §13.8. v1 backlog: real-menu battle commit
  not rig-exercised; one -13 among eleven 2× events (apply-time variance
  suspicion — watch in user test); aborted-action $FF leftover skips one
  animation then self-heals; slash count is fixed at 2 (could scale with
  dead count as a v2 flourish).
- [x] **v1 mechanics USER-CONFIRMED 2026-08-02 ("works perfectly").**
- [x] **v2 (same day): banner BEFORE the attack animation (user feedback) —
  BUILT + PyBoy-verified, awaiting user test.** Pin `762c0df0…`. Dead-count
  evaluated in the anim fork (shared MournCountDead); banner + $FE hold
  precede the slashes; handler keeps only the multiplier; bank $72 only.
  v3 flourish ideas: N slashes scaling with dead count (arm with explicit
  $da82 clear — see §13.8 v2 note on the stale done-flag).
- [x] **S75 v3/v4 — crash investigation + hardening (user-reported wild-gate
  Dracky freeze).** The rig-stall "bank_006 regression" was RETRACTED (input-
  alignment artifact — S74 stalls at other cadences too). Shipped: the
  LearnCode2Guard06 fence (custom ids can never stat-learn via code 2), the
  SlotProbeGuard50 fence (level probe rejects slot >= 40; kills the phantom
  slot-40 echo-RAM read/write hazard, plausibly the S73b transient), and
  tools/validate_custom_data.py wired into verify_integrity check 6 + the
  editor builder (crash-capable configs are build errors at every level, per
  user directive). Pin `ce1e7369…`, verifier 6/6, compiler 39/39, Mourn
  suite re-verified on v4. **The user's actual crash is NOT yet reproduced**
  — SameBoy trap kit issued; if it fires, that trace lands the origin
  directly (next session).

---

## S76 user-directed item — standalone randomizer (outside the numbered phases)

- [x] **Randomizer built, user-tested, SHIPPED.** `randomizer/`, no patches
      applied, runs on the English and German builds. Bosses (identity, moves,
      joinability), breeding (family + special), encounters, natural skills,
      growth, resistances, exp-curve remap, arena rosters, starter-with-Heal.
      Deterministic per seed; spoiler log in the ROM's own language.
- [x] German build (`08bca718…`) audited for portability — see DATA_STRUCTURES
      §"Region portability". Only bank `$14` moves (`+$70`); boss trigger EIDs
      proven region-independent.
- [x] Library recipe TEXT decoded (bank `$4D`, entry = species + 5) and made
      rewritable — see BREEDING_SYSTEM §"Library recipe TEXT".
- [x] Power calibration captured for editor use — BATTLE_SKILL_SYSTEM §"Power
      calibration", PROJECT_COMPILER §"Coherence sets the editor must maintain".

Follow-on candidates (not scheduled):
- [x] Editor: enforce the three coherence sets (PROJECT_COMPILER §"Coherence
      sets") — regenerate bank `$4D` strings whenever a family recipe changes,
      keep boss fight/join rows in sync, and run `audit_threat.py` in the build.
      **CLOSED S164 (clean-up; already built):** Set 1 = the compiler region
      `gd_library_text` (every changed family slot's encyclopedia line regenerated, S103 /
      S113); Set 2 + Set 3 = `editor2/core/gamedata.py` warnings on an enemy row's species
      change (the boss FIGHT row's join row, the species-owned resistances / flying / metal);
      `audit_threat.py` stays the randomizer's gate — the editor's difficulty check is the
      Balance tab (S130, P3.15a).
- [ ] Randomizer: option to keep `SpecialRecipeTable` coherent with the family
      defaults so the library's displayed default is not shadowed more often
      than vanilla's 9%.
- [ ] Third-region support: the tools fail loudly rather than guessing; a new
      build needs its family-word strings identified for `librarytext.py`.


## S77 — randomizer part 2 (user-directed)

- [x] Breeding tree REGENERATED rather than re-pointed; depth targeted and
      reached (3-6, tiers built in ascending order, best-of-N retry).
- [x] Bosses / arena / wild stratified by breeding depth and level cap against
      vanilla's measured correlations; boss joinability level-biased so the
      endgame showcase survives.
- [x] Skill assignment rebuilt on **vanilla placement** rather than record power,
      fixing the whole handler-computed-damage blind spot in one change.
- [x] Growth shuffled within vanilla-ordering bands; paralysis and full heals
      banned on boss/arena rows; encounter pools de-duplicated.
- [x] `randomizer/profile_check.py` — per-entity envelope checks, build gate.
- [ ] Starter roll is unconstrained (`--starter-min-cap` floors at 20 only) and
      is probably the largest single driver of early-game difficulty across
      seeds. Constrain to a band.
- [ ] Residual `profile_check` failures: 27 growth pairs (all on species whose
      vanilla baseline is ~14 points, where ratio is misleading) and 2 skills
      drifting >8 rows. Needs a per-species absolute clamp.
- [x] Combat simulator for pacing/TTK — **CLOSED S164 (clean-up): built S78-S90 + S130 (the
      pacing layer S86, every skill family S130; dashboard row "Combat simulator").** UNBLOCKED by S78: the full damage
      layer is traced and differentially validated (698 exact checks, 0
      mismatches; `simulator/damage.py`, BATTLE_SKILL_SYSTEM §15). Spell/DEF
      answered (DEF does NOT reduce spells). Remaining for the simulator
      itself: turn order + AI (S79 boxes below).


## S78 — combat simulator arc part 1: damage tracing (user-directed)

User direction: full simulator, "not just for randomizer but the full
romhack"; two control variants matter for acceptance — gates/bosses
(per-monster commands) vs arena (tactics only, e.g. Passive = guard if
high HP / heal if ally low); AI itself to be reverse-engineered "at some
point". EDITOR_DESIGN §11's never-simulate rule superseded by the user.

- [x] Physical roll, record spells, resistances (packing + all ladders),
      boss-protection gate ($DB73 battle type), handler specials — traced,
      modelled (`simulator/damage.py`), 698/698 differential checks exact.
- [x] Measurement tooling: `simulator/measure_rig.py` (S75 rig + waypoint
      hooks), `simulator/validate_damage.py`, corpus
      `simulator/s78_master_events.json`.
- [x] S79 — simulator core: turn order (AGL formula), action loop, damage
      APPLY step exclusions ($52:$6DB0), status application/durations;
      measure the traced-only items (slot-2 ×0.8 via 3-monster party,
      RainSlash hits 2+, Sacrifice magnitudes, arena variants).
      DONE S79: turn order traced ($58:$54D1 TurnOrderBuild — key =
      AGL−span+rand, span≈31%, +$0600 defensive class / +$0400 SquallHit /
      PsycheUp-last) and validated 143/143 over 47 rounds
      (simulator/turn_order.py + measure_order.py + validate_order.py +
      s79_order_events.json). All four traced-only items MEASURED: slot-2
      ×0.8 (party3 rig), RainSlash 4-hit cap + per-hit ×0.8/0.6/0.4/0.4,
      Sacrifice (CURRENT-HP kill/survivor, 4/4), arena variants — which
      falsified two forks: Kamikaze's and WindBeast's "arena" branches key
      on $C86C (LINK), and real arena (db73=2) takes the boss/enemy-side
      paths (measured; damage.py corrected, S78 corpus still 698/698).
      28-state action machine mapped ($52:$6C60), apply-step id lists
      named, phase 9 = END-OF-ROUND DoT processor (poison /16, heavy /6,
      caps), status byte map measured per-skill (§15.8), sleep wake exact
      ($53:$4AEB port). Round core assembled: simulator/battle.py
      (components engine-exact; loop glue NOT yet differentially
      validated — S80 box below). NOT built S79: AI, meta-actions,
      $DB07 timer statuses, curse magnitude, loop-level validation.
      ROADMAP breadcrumb falsified: BattleFunc_6a13/6a49 are the
      Upper/AglUp stat-CAP helpers, not flee/order checks.
      S78 breadcrumbs for the tracer: the turn SEQUENCER is battle phase 9
      = bank $50 $6AAC (sub-machine on $D9ED; the per-action dispatch is
      the `ld a,[$d9ed] / rst $00` table at $52:$6C5C — states 0-7 =
      6C98/6CB2/6D56/6E2B/6E74/6F56/6FFA/7227, state 3 routes Sacrifice
      to bank $53 entry $0D). Candidate order/flee math glimpsed but NOT
      traced: BattleFunc_6a13 ($52) compares target DEF×2-or-×4, and
      BattleFunc_6a49 compares wBattleAGL×4 capped $01FF — likely the
      flee/order checks. The damage APPLY (HP subtract + skill-id
      exclusion lists) is the jr_052_6db0..6de8 block. Beat outcome hook
      pattern for rigs: hit path $52:$4200, miss $52:$4225. To rebuild
      the rig environment: make (emits disassembly/game.sym), pip install
      pyboy, boot patched ROM + hacked .sav, CONTINUE, close menus,
      p.save_state -> boot.state (recipe in simulator/measure_rig.py).
- [x] S80 (partial) — AI reverse-engineering: the enemy decision machine
      is traced + validated 26/26 (BATTLE_SKILL_SYSTEM §15.10;
      simulator/ai.py + measure_ai.py + validate_ai.py; 10-EID event
      corpus in simulator/ai_events_*.json). CORRECTION: the machine is
      bank $57 (not $58 — $58 entry 11 is only the cat-1 plain-attack
      score service). Pinned: ai_weights→category-base mapping
      (+17/+19/+18→cat1/2/3, +20→$DC5C state-0 preamble), category score
      formula + mod ladder, quirky partial sort + the not-rank1 +$1E
      cat1 bonus (hidden $73AB check), option-list {tag, skill} layout,
      per-skill sum, tag filter, pick argmax + RNG-bit0 tie, commit
      (skill only, target $FF), $dd0b modes (0 lightweight/1 full/
      2 finisher), retry $76A9 = the S79 stall ROOT CAUSE ($dd02++
      unbounded). PyBoy hook-timing trap found + protocol fixed
      (PYBOY_DEBUGGING).
- [x] **S82 — ANNOTATION CATCH-UP, part 1 (GATE — Iron Rule 6): bank $57
      AI machine. DONE S82** via `tools/resection_ai_bank57.py`
      (idempotent, probe-build technique; both builds byte-perfect):
      state dispatch AIDecisionStateDispatch_6e0e + AIStateDispatchTable_6e12
      converted (states 0-7 named); AIRuleChainIndex_4302 + the three
      chains converted to labeled dw lists — counts BYTE-VERIFIED
      39/**85**/40 (the S81 "61" for cat2 was a miscount; DOC_AUDIT S82);
      all 131 rules labeled (~30 semantic + provenance comments, rest
      AIRule_<addr>); stage/helper renames (AIState1..7, AISatAdd_455f,
      AIScanSlots_4456, AICategoryRank_7322, walker/veto/retry/commit
      family) with references updated repo-wide; $4E36 bug comment;
      CheckMonsterSlot ($00:$2FA5) contract comment FIXED — old comment
      said CF=valid, actual is CF SET = NOT live (byte-verified).
      Acceptance met: verifier PASS, clean build `1ca6579…`.
      **Residuals (named backlog, per Iron Rule 6 → S83+):**
      (a) rule BODIES: inline rst $00 handler tables desynced mgbdis
      inside many rule internals (all 131 heads boundary-align;
      64 `call AISatAdd_455f` sites render as soup) — body re-emission
      with table-aware decode is future re-section work;
      (b) DanceShut/MouthShut ($91/$92) + DeMagic/ThickFog ($80/$83)
      rule addresses not yet identified among the neutral labels.
- [x] **S83 — ANNOTATION CATCH-UP, part 2 (GATE): banks $52/$53/$58
      battle core.** ✅ DONE 2026-08-20 (byte-neutral; verifier PASS 6/6;
      `tools/resection_battle_core.py`, idempotent per bank). All §15.1-
      15.8 damage/status/turn-order findings + the S81 target-resolution
      trace are now labels/comments/dw-dp tables in source: 28-state
      BtlActStateTable_6c60, SetupSubStateTable_44ce (9),
      ActPhaseStateTable_51ec (16), the bank $58 head split into 14
      rst $10 service slots + the 230-dw per-skill
      BtlSkillTargetDispatch_401d (previously undocumented), turn-order
      family, boss gate, sleep wake, Sacrifice, confusion rewrite
      (+ table = bank $52, DOC_AUDIT). **CORRECTED: the act-time
      resolver far-call is $58 ENTRY 8 (BtlQueueFetchService_5498), not
      entry 4** — $6379 (dw slot 4) is the measured resolver reached
      per-skill; rst $10 convention pinned (addr=$4001+2·L).
      **THE ANNOTATION GATE IS CLEAR — the S81 remainder and S80 pacing
      layer are UNBLOCKED.** Residual (non-gating): the neutral
      BtlActState_/ActPhaseState_/SetupSub_ internals and the unlabeled
      per-skill service bodies ($62BF/$63D6/$634D…) get semantics only
      when future sessions measure them (S70 rule).
- [x] S81 — AI residuals + loop validation (**CLOSED S164 (clean-up): the arc was adjudicated
      done for purpose S90 (user-conferred) and its residuals banked as the S89 boxes below; S88 / S89
      closed the rider chances, the curse MP, the poison cap and the `$DB06` / `$DB07` writers, S130
      the `$DB42` setter and the +8/+9 consumers;
      S163 re-derived the rule model on boards of 1-3 opponents (BATTLE_SKILL_SYSTEM §15.10.5
      "S163"). Open: the meta-actions box below.** History: **PARTIAL, S81 session 1;
      REMAINDER was BLOCKED behind the S82/S83 annotation gate — GATE CLEARED S83**):
      ✔ evaluator rule chains DONE — per-CATEGORY chains (NOT
      effect_class-indexed; hypothesis falsified), full 160-skill sweep,
      model `simulator/ai_rules.py` **240/240** vs corpus
      (`validate_rules.py` + `s81_sweep_corpus.json`); vanilla bug found
      + user-flagged as romhack enemy-AI fix candidate ($4E36
      non-incrementing AoE scan). §15.10.5 rewritten.
      ✔ S84: enemy target resolution CLOSED (commit-time write site =
      entry 8 itself, frame-exact; $6379 side-blind BY DESIGN =
      Massacre-class; $4C87 breadcrumb resolved = player Massacre path);
      $dd0b init assignment CLOSED (per-slot INT ladders both sides,
      boundary-measured, enemy lo-byte quirk = editor validation note);
      tactics CLOSED ($DD03 nibble tactic 0-3, +20/+45 category bias via
      $6F8C, obedience level gate, $7997 table extracted — the "$DB50-52
      plan adjusts" hypothesis confirmed-with-mechanism; user anchors
      match: Cautious biases cat3-heal, 77a4 IS the Cautious check);
      lightweight picker tail CLOSED (full decode incl. self-healing
      empty-category cursor walk); MISS/dodge CLOSED (bank $53 act-time
      gate machine, thresholds byte-exact; $DA33 = presentation only;
      $52 twins dead code). §15.10.7a-.10.10.
      ✔✚ S84 CRASH FIX: dispatch-table bounds guard (DispatchBoundsStub)
      for AI-committed ids > $E5 — built, PyBoy-verified, NOT yet
      user-tested (PROJECT_STATE S84, KEY_LESSONS S84).
      ✔ S85: **loop-level differential validation of simulator/battle.py
      DONE** — `measure_battle.py` (31 waypoints, full board) + 25-battle
      corpus `s85_battle_events.json` + `validate_battle.py`: **6614
      comparisons / 0 mismatches**, 37 check kinds (BATTLE_SKILL_SYSTEM
      §15.8b). CLOSED with it: group-cast→$3A rule
      (`EnemyDupCastConversion_4e63`: enemy converts iff ANY enemy
      precedes it in the order, per-EID flag table $53:$41DF, list
      $4EE4, $DD0B!=2 — 424/424); $DB07 timer TICK (phase-9 sub 0/2);
      +2 bit1 applier = PoisonAir $6D; curse self-hit (4 RNG2 branches,
      MaxHP/6); LoadBtlC_5857 (= skill $41 exemption); act-time re-resolve
      + MP/seal veto rules; status-spell ladders; DoT cap CORRECTED
      (remainder, not quotient — status.py fixed).
      ✚ S85 PATCH: AI-committed Tremor/Quake swept the PARTY (stub row
      $6367 = own-side base) → $E5-$E8 now route to $62BF; AI-committed
      Anchor was a self-inflicted MegaMagic → S85b: AI-committed $E4 is
      rewritten to Attack at commit (vanilla-equivalent; the no-op showed
      an orphan "Has no effect" line in the user's test). **USER-CONFIRMED
      S85: AI Tremor/Mourn/Infernos work** (ROM `4c8de38a…`); the Anchor
      rewrite (patched ROM `a17bff8e…`) USER-CONFIRMED S86 (works, no
      orphan-line recurrence; user-reported).
      Still open: multi-candidate target RNG pick (commit/act dispatch RNG
      not captured — validator takes the engine's); confusion action
      table vs the curse-induced $99 HitAlly; PoisonHit/Paralyze rider
      chances; poison cap >=10 sample; curse MP-drain amount;
      $DB07 timer WRITERS; `simulate_round` driver not validated as a
      whole (needs an RNG idle-step policy — the pacing layer's first
      question); editor2 `test_compiler --rom` pin RE-PINNED S85b to `a17bff8e…`
      (39/39; S84's `b99455d6…` move was never recorded there);
      state-0 TRUE-loaf branch runtime sighting ($6f64 codes $98/$8D);
      mode-2 finisher variant $448A internals; $7997 table consumption
      point; bank $58 entry 11 internals; meta-action codes (vanilla
      flee $E9 vs custom Mourn id COLLISION — vanilla flee path
      reachability unmeasured, SameBoy candidate); small rule residuals
      (§15.9: $4DF9 condition, Shut/util pass-branches, SuckAir/Surge
      presumptions). Also still open from S79: sleep-application writer;
      $db06 bit2 semantics. (Timer tick, DoT applier, curse magnitude and
      LoadBtlC_5857 closed S85 — see above.)
- [x] S80 — pacing layer — **DONE S86** (byte-neutral; verifier PASS):
      ✔ RNG policy ANSWERED BY MEASUREMENT: the live RNG is a full-period
      16-bit LCG, so every idle-step count between captured waypoints is
      uniquely recoverable offline — `simulator/measure_idle.py` over the
      S85 corpus (5,636 pairs) → `simulator/s86_idle_model.json` (8
      measured per-class pools + proofs: same-frame pairs carry only the
      deterministic k∈{0,1}; phase-9 consecutive DoT rolls are k=0, an
      IDENTICAL state; MISS→core is same-frame). `battle.simulate_round`
      restructured to idle at exactly the measured sites (+ the decoded
      §15.10.10 front-weighted target pick); validate_battle regression
      intact 6614/6614.
      ✔ Full-battle driver `simulator/pacing.py`: IdlePolicy (empirical /
      uniform / identity; O(log k) affine stepping), commit machine
      (category machine + S81 chains for $dd0b 1/2; decoded lightweight
      picker for 0; tactics bias + obedience gate per §15.10.7a),
      `simulate_battle()`, `ttk()`, board construction from
      enemy_stats/encounters/species (resistance packing).
      ✔ Aggregate validation `simulator/validate_pacing.py`: LEVEL 1 =
      round-level PIT, 197 clean corpus rounds ×200 sims from the
      engine's own board+queue — engine outcomes rank UNIFORM (KS 0.038 <
      0.097 crit, coverage 87.8% in [5,95], KO sets always ≥5% model
      events); **empirical and uniform idle policies statistically
      indistinguishable** (the "both work" hypothesis is now a finding —
      'empirical' stays default as the measured one). LEVEL 2 = 5 FRESH
      unforced real-save battles (S86 .sav; corpus
      `simulator/s86_fresh_battles.json`): validate_battle 802/802 on
      never-seen data; engine outcomes at sim percentiles 75/46/85/82/48.
      ✔ TTK sweeps `simulator/sweep_ttk.py` (any ROM build via
      randomizer Rom.load; gate pools from extracted/encounters.json;
      level-scaled reference parties `party_for_level`; both party
      policies) — vanilla early-gate curve is clean and monotonic.
      ✔ Wired: `randomizer/profile_check --ttk` (opt-in; default run
      unchanged) — per-pool weighted median TTK ≤ 2.0× vanilla,
      level-scaled party, identically-seeded per ROM so
      vanilla-vs-vanilla is exactly 1.00× (verified PASS, 128 pools).
      RESIDUALS (S86, also §15.9): ~~party-side category-base fill~~
      **CLOSED S87** (instance record +$5B..$5E; creation roll; WLD);
      ~~obedience mid-band banded-RNG term~~ **CLOSED S87** (exact,
      889/889); the rule chains' element→resist_score mapping unpinned
      (validated with the zero stub; pacing keeps that configuration —
      feeding flags9 is WRONG and was reverted in-session); custom-room
      pool sweeps (bank $71 RoomEncTable) out of sweep_ttk scope.

## S87 — commit-model close-out: party bases, obedience, WLD (user-directed)

User direction: finish the simulator arc's remaining stand-ins; "err on
the side of doing more". Hacked .sav supplied (fresh game, Slib L1 with
custom skills $E4/$E5/$E9).

- [x] Party-side category-base fill DECODED + MEASURED (hook-verified on
      the real save): bank $51 `LoadBtlS_44cb` walks the party monster's
      own instance record; +$5B/+$5C/+$5D/+$5E → $DC44/$DC54/$DC5C/$DC4C
      (wBattlePostFlag-gated; swap-in re-sync $53:$6236). Source =
      enemy-stats ai_weights through the one-time CREATION ROLL
      (bank $14 `SaveEnem_47fd`/`_4821`: ($CD+RNG mod $34)/256, the $100
      overflow = exactly 1.0×). Slib's 80/186/189/85 = a legit roll of
      EID 1's [100,200,100,200]. §15.10.1; MONSTER_DATA.
- [x] Obedience gate EXACT + validated **889/889**
      (measure_obedience.py → s87_obedience_events.json →
      validate_obedience.py): band table {5,7,9,11,13,15}, the
      mod-with-multiples-promoted quirk over RNG&$3F with LCG-step
      replay, the COMPLETED inequality (S84's note dropped $db4d and
      $db53), boundaries + all four tactics. §15.10.7a.
- [x] $7997 consumption point CLOSED (= the decide's $db53 addend);
      table re-sectioned to `db` (`ObedienceThreshTable_7997`,
      byte-identical).
- [x] TRUE-loaf RUNTIME-SIGHTED: plan-$81 Command carry-divert; all
      three codes ($98/$3A/$8D) live; `SetBtlAI_7f5f` exact
      (cat1-dominance rule). The sim's tactic-3 always-Attack shortcut
      corrected.
- [x] **wBattleLVL = the WLD stat, not the level** (INFO-screen
      verified; record slot+$60; init 5×level − 10×arenaTier; breeding
      zeroes it; Add/SubMonsterWLD item adjusters). Instance-record map
      corrected (MONSTER_DATA — the old $4B..$5A rows were missing the
      MaxHP/MaxMP words; the S36 "±2 WLD-style" prose was the LEVEL CAP
      roll).
- [x] Mislabels fixed both trees: SetMonsterSkill1/2/3 +
      ClearMonsterSkill1/2/3 → Add/SubMonsterAIWeightCat1/3/2;
      ClearMonsterAGL → SubMonsterWLD (+ AddMonsterWLD label).
- [x] pacing.py: exact obedience on WLD; real party bases
      (make_board `ai_weights`/`wld`, `party_bases_from_row`,
      `default_wld`; PARTY_FALLBACK_BASES = labeled reference);
      validate_pacing `--pbases` (default = the measured Slib record).
      Full regression green: 6614/0 + 802/0, rules 240/240, ai 26/26,
      idle CHECK OK, level-1 PIT unchanged, level-2 72/44/89/77/46
      (S86's recorded 75/46/85/82/48 = `--pskills 0xe9,0xe5`, now
      recorded), profile_check --ttk PASS 1.00× vanilla-vs-vanilla.
      Byte-neutral session (clean `1ca6579…`, patched `a17bff8e…`
      both verified after every annotation batch).

## S88 — Simulator wrap-up part 1: Group A residuals (built S88, NOT yet user-tested)

- [x] Confusion end-to-end (§15.8c): generator $4BEB decoded + measured
      (10/10 picks incl. live RUN + blocked-$A1 re-roll), meta-actions
      $99-$A1, uniform target picks ($642C/$6479 family), on-hit
      snap-out $5F15 (8/8, mask &$63), curse-confusion unified (state
      $11). The S79 $7AB5 attribution was WRONG (Transform/BeDragon —
      DOC_AUDIT S88; labels corrected, byte-neutral).
- [x] Status riders $67/$68/$69 modelled (rider_roll 40/40); $69 boss
      veto = application-only ($69 REMOVED from BOSS_PROTECTED_SKILLS —
      its damage lands); $68 = sleep rider via $5C8F -> $6749 STATUS
      ladder (only Sleep $15 gets the B-ladder).
- [x] Poison DoT cap >=10: 15/15 exact (10 + RNG16%6) on MaxHP 300.
- [x] Curse MP drain = MaxMP//6 (4/4; maxmp plumbed through rig+Board).
- [x] Sleep counter source: CONSTANT $8C (SleepApply_4262).
- [x] PsycheUp carry-over: closed EMPTY — $56 shares the x1.5 TwinSlash
      handler $462F; no charge mechanism. PHYSICAL_IDS += $56/$9A/$9B.
- [x] $DB06 map + $DB07 surround/dodge writers + TailWind guard (+4
      bit6) + incapacitated-target dodge exemption (miss_gate fix) +
      one-shot consume-clear (status_forced_action fix).
- [x] New corpora: s88_confusion_events (2824/0), s88_rider_events
      (3422/1 — ONE flagged ±1 calcdef anomaly, repro in §15.9),
      s88_curse_events (3083/0). Legacy corpora green: s85 6614/0
      (count changed 6614->6614 after the wrong confusion_clear check
      was replaced by modelled checks), s86 802/0. measure_battle: 9 new
      waypoints + --db73 + maxmp capture.
- [x] $DB07 stun writers — CLOSED S89: **Ironize $2A / IRONIZE $DC**
      ($C0 = 3-round counter, phase-9 tick; forced $11 + FULL incoming
      immunity via the $56E1 flags8-bit2 gate; party cast irons the
      WHOLE side per byte-read). WarCry-family EXONERATED (+5 one-shots:
      $7D bit4, $7B/$7C bit2). §15.9 CLOSED S89.
- [x] "Interception redirects" referent — CLOSED S89: the act-time
      guard-table redirect (Cover $88 one ally / Guardian $89 both
      others; $DB08/09+8t mark+protector, one round, first-protector-
      wins; consumers ~$552x/$567x flags8-bit1-gated + $670E state 0;
      HP-flow-proven). $670E rst table re-sectioned byte-neutrally.
      Model: battle.guard_redirect (driver path; validator integration
      = open box below).
- [x] element -> resist_score mapping PINNED (record status_id = res
      pos; $6A8A service + $7AA6 shifts + $4532 prologue byte-read;
      packing verified vs live arrays; 240/240 + PIT green; stub
      retired in validate_rules AND the pacing adapter).
- [x] S87 corpus-field deferral discharged: measure_battle now captures
      ai_bases ($DC44..$DC63) + WLD words ($DC23+2i), live-verified
      (Slib WLD 5 / enemy $00FF). s88 corpora predate the fields.
- [x] WLD post-creation level-up writer trace — CLOSED EMPTY S89:
      L1→L13 one-scan, +$60 frame-sampled unchanged; writer set closed
      (creation/breeding/items). MONSTER_DATA + default_wld updated.
- [x] s85/s86 corpus regeneration carrying the new ai_bases/WLD fields —
      DONE S89 (patched pin a17bff8e + the user's .sav boot.state):
      s85_battle_events.json REPLACED (25 scenarios, 5751 ev, 6614/0
      exact check parity); s86_fresh_battles.json KEPT (802/0);
      s89_fresh_battles.json ADDED (5 fresh unforced, 343 ev, 426/1 —
      the 1 = the flagged low-stat calcdef edge, §15.9).
      board_from_event now consumes the fields; level-1 PIT re-run
      GREEN with them (KS 0.055, coverage 91%).
- [~] Meta-actions — PARTIAL S89: $E9-class metas are the HERO slot's
      MENU verbs (queue-forcing idx 3 never enters the order —
      readiness-gated); empty-option-list enemies never emit metas;
      outleveled wild EID 3 never fled (db73=0). NEXT: real-menu drive
      (directed d-pad) for Flee/Item/Shift commit writes; vanilla id
      space needs the CLEAN ROM + franken-state (the hacked .sav is
      REJECTED by the clean build — S75 build-specificity, confirmed
      live S89).

      Still open (inherited): bank $07 CallFld_451e INFO-screen
      renderer noted, internals unexplored. (S89 discharged: the WLD
      writer trace, the corpus fields, the stand-ins.)

## S89 — Simulator wrap-up part 2: Group B residuals (built S89, NOT yet user-tested)

- [x] All four Group B boxes above (stun writers / interception / WLD /
      corpora) + the defensive-set sweep (+8/+9 flags: Imitate/Dodge/
      SuckAll/Defence-class levels — setters measured, §15.9).
- [x] Annotation (byte-neutral, clean MD5 1ca6579… re-verified): $670E
      dispatcher re-sectioned (7-state rst table) + InterceptGate_6720
      label; GuardMark writer, $4BD3 checker, SkillIronize/SkillCover/
      SkillDodge/SkillBladeD_Defense comments. SacrificeEntry_670e
      attribution corrected (DOC_AUDIT S89).
- [x] Validator suite re-run on the final layout: battle s85 6614/0,
      s86 802/0, s88 2824/0+3083/0+3422/1(known), s89 426/1(flagged);
      damage all-exact; obedience 889/0; rules 240/240; order 143/0;
      ai 26/26; pacing level-1 UNIFORM w/ real fields (KS 0.055).
- [x] LOW-STAT CALCDEF EDGE — SOLVED S89 (PyBoy): never a calcdef bug —
      an unmodelled **×1.5 damage boost gated on `$DB42` bit 6**
      (attacker). Consumer decoded byte-exact at `$53:$59CD`
      (`dmg + (dmg>>1)`, half truncated), runs after CalcSkillDefense and
      after the slot-2/floor adjust. Correlation 8/8. Closes BOTH
      deterministic repros — s89_fresh 426/1→426/0 AND the S88 rider
      anomaly 3422/1→3422/0. Model: `battle.db42_boost()` in the physical
      and record damage paths; Board carries `db42`.
- [x] `$DB42` bit6 SETTER — **CLOSED S130: the bank $58 command-phase "tension" rolls
      (`TensionRollA_5a40` / `TensionRollB_5ba1`, party slots only) — BATTLE_SKILL_SYSTEM "The
      `$DB42` 'tension' roll".** Original note: the one genuinely open sub-item: observed set
      in the command/order phase ($D9EC==5) and cleared in phase 9 (a
      one-round actor mark), but NOT written as `set 6,[hl]` / `or $40` /
      `ld [hl],$40` against a `$DB42` pointer anywhere in banks $50-$5F.
      Find the writer (some other addressing form) and the game-facing
      trigger (crit? charge? tactic?).
- [x] guard_redirect FULL per-victim integration — DONE S89: marks are
      set when Cover/Guardian resolve (`battle.set_guard_mark`) and
      cleared each round (`clear_guard_marks`); side sweeps start at the
      QUEUED target and walk forward (measured: $0A queued on slot 5
      swept [5,6], never touching 4 — `side_victims(start=)`), each
      victim redirecting independently WITHOUT dedupe (a protector
      covering two allies is hit twice). s89_guard 20 mismatches → 1
      (a residual waypoint-grouping edge where one victim group lacks a
      `miss_in`), pinned corpora unaffected.
- [x] guard_redirect VALIDATOR — DONE S89: new `guard_redir` waypoint
      ($53:$5544) in measure_battle.py + `s89_guard_events.json`
      (--eskill 0x89/0x88 --ecount 3); model validated **14/14** against
      the captured marks (incl. dead-protector fall-through). Full per-
      victim integration into validate_battle's main runner is the
      remaining polish (standalone check green).
- [x] +8/+9 defensive-flag CONSUMERS (Imitate/Dodge/SuckAll/defense
      levels) + the $4BD3 attacker $30 setter. **CLOSED S130 (§15.11.F6; the record +8 / +9
      bit tables in BATTLE_SKILL_SYSTEM "record fields").**
- [ ] Meta-actions real-menu drive (recipe in the [~] box above).

## S90 — EDITOR_DESIGN v2: UI/use-perspective revision (user-directed; byte-neutral)

User direction: "revisit plan but also from ui and use perspective" +
tab list (rooms/palette/NPCs/dialogue/triggers/cutscenes+playback, room
state switching, monster editing incl. sprites, breeding edit+simulation
per the randomizer, encounters, flags, music/MIDI, one-screen canvas
with obvious room boundaries) — "We want to make a game here."

- [x] EDITOR_DESIGN rewritten as v2: full tabbed UI spec (§5, every
      surface citing its decoded/built backing), Layer A-lite decision
      (§6 — vanilla data-table editing via same-size emitters before
      full extraction), simulator-as-a-product Balance tab (§5.9),
      backend gap register (§9, G-A..G-I), milestones re-cut (§10),
      superseded-v1 ledger (§11; stale v1 §7/§8 retired — DOC_AUDIT S90).
- [x] Phase 3 re-sequenced into one-session boxes P3.1-P3.17, each with
      an acceptance test (replaces the coarse "canvas → … → world map"
      and "game-data editors after Phase D" boxes).
- [x] Simulator arc adjudicated DONE for purpose (audit, this session):
      residuals banked as existing boxes ($DB42 setter, +8/+9 consumers,
      meta-actions menu drive [needs a CLEAN-build .sav or franken-state],
      guard validator polish) — none block Phase 3.
      Byte-neutral session: verifier PASS 6/6, clean MD5 1ca6579… only.
- [x] v2.1 (same session, user workflow decisions): FORK-DON'T-FIDDLE
      principle (clone vanilla→custom + repoint while capacity lasts;
      in-place edits only under capacity pressure) + CANVAS-FIRST
      interaction rule; clone-to-custom extractor specced (P3.2b, arena
      first); Gates tab (P3.7b); Triggers-as-sentences (+ flag-keyed
      pool variants G-O); Arena editor (P3.10b) + Shops decode (P3.13c)
      promoted from Phase E; AI ban-list banked optional (P3.11b);
      CAPACITIES reference (P3.0) + capacity-meters principle; family-
      icon editor + follower visualizer + the sprite-background
      white-vs-cream defect logged (G-P; PROJECT_STATE Open defects);
      ROM-expansion 2→4 MB assessed + banked as contingency (NO prior
      session claimed it; the S69 expansion was SRAM). Layer A proper
      shrunk to exit repoints + M2R (EDITOR_DESIGN §6.3).
