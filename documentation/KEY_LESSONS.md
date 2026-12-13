> **NOTE:** The files described here are EDITOR PATCHES, not repo changes. The repo always builds to the original MD5. The editor applies these patches at build time.

# Key Lessons — Cross-Bank Room Implementation

## The Debugging Timeline (19 versions)

This document records every bug encountered and the root cause. Future implementers: READ THIS FIRST. Every one of these bugs will bite you if you don't understand why.

### v1-v2: Inserting bytes into banks with raw embedded pointers
**Symptom**: New game crashes, library has inverted colors, everything broken.
**Root cause**: Banks $01 and $17 have data sections with raw `db` pointer bytes (e.g., `db $BD, $48` = pointer to $48BD). These are NOT labels. Inserting code bytes shifts data, breaking every embedded pointer. Bank $01 had 6,601 byte diffs. Bank $17 had 9,552.
**Fix**: Use same-size `ld a,[wMapID]` → `call ROM0Helper` replacements (3 bytes each). Zero data shifting.
**Rule**: NEVER insert bytes into banks without verifying all data pointers use labels. Bank $0B tolerates insertions IN PATCHES ONLY (its data section is pinned at $4B43). Banks $01, $17 (and $04) are NOT safe anywhere. And `disassembly/` itself admits ZERO byte-changing edits of any kind — a bank-$0B 'safe' refactor there is what broke byte-perfection for several sessions (DOC_AUDIT.md A.9).

### v3: rst $10 clobbers register A
**Symptom**: Tileset graphics completely scrambled (wrong tileset loaded).
**Root cause**: `rst $10` return sequence does `pop af`, restoring A to the saved bank number ($0B), not the function's return value. My Entry 0 patch expected A to contain the source mapID from bank $60.
**Fix**: Return values via DE or HL (preserved by rst $10), or use ROM0 `call` helpers that don't clobber A.
**Rule**: rst $10 destroys A on return. Use DE/HL for return values, or avoid rst $10 entirely.

### v3-v4: NPC/exit copy terminates on internal $FF bytes
**Symptom**: Room crashes on entry, or only partial NPC data loaded.
**Root cause**: Copy loop checked every byte for $FF terminator. NPC entries have $FF in the spawn param byte (byte 1) and script_id byte (byte 4). The copy stopped after 2 bytes.
**Fix**: Copy 5-byte (NPC) or 7-byte (exit) entries at a time. Only check the FIRST byte for $FF.
**Rule**: The $FF terminator is the first byte of an ENTRY, not any byte in the stream.

### v5-v7: Movement completely frozen (correct graphics)
**Symptom**: Room renders perfectly, NPCs visible, but player cannot move at all. Can change facing direction and see walk animation, but character stays in place.
**Root cause**: THREE unpatched mapID table lookups:
1. **ROM0 collision threshold** ($26E3, ×8) — reading past 107-entry table gave wrong threshold, classifying ALL tiles as walls
2. **Room entry script** (bank $01) — ScriptInit with mapID $6B routed to bank $0F which had no valid entry → script engine read garbage → hung with script-active flag set → input suppressed
3. **NPCWalkDataTable** (bank $01, $4506, ×4; S152: really `DefaultSpawnTable`, the new game's default spawn, 96 rows) — reading past table bounds

**Fix**: Same-size `call MapIDClampForPalette` for all three sites, plus the $5E7D table.
**Rule**: EVERY table indexed by mapID must be found and patched. Search ALL banks for `ld a, [wMapID]` followed by table arithmetic.

### v8: Yellow palette
**Symptom**: Entire room palette turns yellow.
**Root cause**: MapIDClampForDispatch was returning $65 (RET-only handler) instead of $00 (Castle handler). Castle's VRAM handler maintains display state needed for correct palette. Without it, palette corrupts.
**Fix**: Return $00 (Castle) from MapIDClampForDispatch, not a bare RET handler.
**Rule**: The VRAM dispatch handler for custom rooms must be Castle's ($00), not a no-op.
*S99 correction:* MEASURED FALSE today — forcing a bare-`ret` handler in two custom rooms left the screen pixel-identical and the palette buffer unchanged (vanilla's own table already points $6B-$6F at a `ret`). The v8 yellow was most likely the clamp's OTHER use at the time (palette lookups). Custom rooms now pick their animation (`none` = the `ret` row) — ROOM_DATA_FORMAT "Animated tiles"; DOC_AUDIT S99.

### v11-v12: Wrong source mapID (WRAM timing)
**Symptom**: Tileset scrambled when entering MedalMan room (showed Castle tiles).
**Root cause**: MapIDClampForPalette read wCustomRoomFlag which was set by CustomPtrChase. But Entry 0 calls MapIDClampForPalette BEFORE CustomPtrChase runs. wCustomRoomFlag was 0 (uninitialized) → returned $00 (Castle) instead of $16 (MedalMan).
**Fix**: Compute source mapID directly in ROM0 via conditional logic, not WRAM.
**Rule**: MapIDClampForPalette is called BEFORE bank $60 functions. It cannot depend on WRAM values set by bank $60.

### v14-v17: $FFFF screen crash in multi-screen rooms
**Symptom**: Crash when scrolling to non-existent screen in Castle clone.
**Root cause**: CustomPtrChase read $FFFF from sub-table for unused screens, then dereferenced it. Initial fix used DummyStepEntry with tileset_bank=$00 — the decompressor then read RST handler bytes as tile data.
**Fix**: DummyStepEntry must use VALID tileset data (e.g., step_id=1, tileset_bank=$2A). DummyExits must have actual exit entries so the player can leave.
**Rule**: Every dummy/fallback entry must reference valid data in valid banks.

### v14-v18: Spawn position and screen byte confusion
**Symptom**: Player spawns at wrong position, or in wrong GreatTree screen, or can't move sideways.
**Root cause**: Screen byte in exit data indexes the $2DE7 table AND has a bit 7 flag. Using $88 (entry 8 + bit 7) gave different results than $80 (entry 0 + bit 7). Different existing rooms use different screen bytes for the same destination.
**Fix**: Copy the EXACT screen byte from an existing room that exits to the same destination. WellStairway uses $08 for GreatTree screen 8.
**Rule**: Don't guess screen bytes. Find an existing exit to the same destination and copy its screen byte + spawn coordinates exactly.

---

## Method: Finding ALL mapID Table Lookups

Run this search across all bank files:
```bash
grep -rn "ld a, \[wMapID\]" bank_*.asm | grep -v "^.*:;"
```

Then for each hit, check if the next few lines use A as a table index:
```bash
# Look for: add, ld l/a, add hl, rst $00 after wMapID load
```

Every table lookup with mapID must be patched for custom rooms (mapID ≥ $6B).

**Complete list found (11 sites across 4 banks):**
- Bank $0B: 6 sites (4 reader functions + 2 tileset entries)
- Bank $01: 4 sites (dispatch, walk data, script, special effects)
- Bank $17: 2 sites (palette lookups)  
- Bank $00: 1 site (collision threshold)

---

## What NOT To Do

1. **Don't use WRAM trampolines** — the original plan was to copy room data to WRAM buffers via a ROM0 trampoline. This is unnecessary. rst $10 calls to bank $60 work directly.

2. **Don't try SharedPtrChase overrides** — modifying SharedPtrChase to check a WRAM flag was another early plan. The 4-caller intercept approach is simpler and more maintainable.

3. **Don't insert bytes into bank $01 or $17** — use same-size call replacements only.

4. **Don't assume rst $10 preserves A** — it doesn't. Use DE/HL or ROM0 calls.

5. **Don't use byte-by-byte copy for NPC/exit data** — use entry-sized copies (5 or 7 bytes).

6. **Don't guess screen bytes or spawn coordinates** — find an existing exit to the same destination and copy exactly.

---

## Session 2 Lessons — Custom NPC Scripts, Text & Items

### rst $10 entry index: L = entry NUMBER, not byte offset
**Symptom**: Every custom dispatch call crashed (white screen).
**Root cause**: rst $10 does `add hl,hl` internally (ROM0 $0020). L is the entry NUMBER. Entry 4 = `$6004`, NOT `$6008`. Entry 5 = `$6005`, NOT `$600A`.
**Rule**: Always use entry number for L. The ×2 multiplication happens inside rst $10.

### Script index 0 = room entry script
**Symptom**: Every screen scroll in custom Castle room froze the game.
**Root cause**: Bank $01 ($4C3D) runs wScriptNPCId=0 on every room enter and scroll. Script table index 0 had NPC dialogue → text queued during scroll → freeze.
**Fix**: Index 0 must be `dw $FFFF` (no-op). NPC scripts at index 1+. NPC data byte 4 must reference 1+.
**Rule**: Script pointer table index 0 is RESERVED for room entry. Never put NPC dialogue there.

### $E7 is CHOICE, not END
**Symptom**: Text displayed but YES/NO boxes appeared after every message.
**Root cause**: TEXT_SYSTEM.md documented $E7 as "END". It's actually the CHOICE control code (shows YES/NO box, sets $C83C). Text strings actually end with `$F7 $F0`.
**Rule**: Don't trust documentation labels. Verify against ROM data. `grep` for the byte in actual text data before assuming.

### $EE needs $EF before it
**Symptom**: Second line overwrites first line instead of appearing below.
**Root cause**: $EE (NEWLINE) alone resets cursor position. Must use `$EF $EE` (PAGE + NEWLINE) for proper line break.
**Rule**: Line breaks = `$EF $EE`, never `$EE` alone.

### YES/NO is two-part: text + script
**Symptom**: YES/NO box appeared but no follow-up message regardless of choice.
**Root cause**: Spent 6 iterations guessing at text-engine-internal mechanisms. The answer: original scripts use opcode $15 to check $C83C after text. Found immediately by `grep -rn "c83c" bank_0*.asm`.
**Fix**: Text ends with `$E7 $F0`, script uses `$FF15 / $C83C / $0001 / branch_target`.
**Rule**: When you don't know how something works, **grep for how the original game does it**. Don't theorize about engine internals.

### Opcode $04 is NOT "give item"
**Symptom**: White screen crash when trying to give Beef Jerky.
**Root cause**: Opcode $04 is GameActionDispatch (dispatches through bank $09 jump table). Index $13 (Beef Jerky) was past the table bounds → jumped to garbage.
**Fix**: Use opcode $12 (WriteRAM) to write item ID directly to inventory address.
**Rule**: Always verify opcode behavior against actual handler code, not comment labels.

### Text pointer table needs two levels
**Symptom**: Text displayed garbage or crashed.
**Root cause**: `SaveBankAndSwitch` (ROM0 $0940) does two-level indexing: `table[$C822*2]` → section, `section[$C823*2]` → text address. A flat pointer table causes the engine to read text bytes as pointers.
**Rule**: Custom text pointer table structure must be: top-level table of section pointers, each section is a table of text data pointers.

### Method: finding script patterns
When implementing new behavior (YES/NO, item give, etc.):
```bash
# 1. Find the RAM variable involved
grep -rn "c83c" disassembly/bank_0*.asm

# 2. Find scripts that USE that variable
grep "C83C" extracted/all_scripts.json

# 3. Copy the exact opcode pattern from the original script
```
This takes 30 seconds. Guessing takes hours.

### NEVER insert bytes into bank $04
**Symptom**: Visual glitches EVERYWHERE (corrupted sprites, unreadable text, broken menus) even in unmodified areas of the game.
**Root cause**: Something outside bank $04 references bank $04 addresses by hardcoded value (not labels). Inserting 3 bytes shifted all subsequent addresses → global corruption.
**Fix**: Use wrapper in padding area. Redirect jump table entry to wrapper. Zero bytes inserted in existing code. Original handler completely untouched.
**Rule**: Add banks $04 to the "NEVER insert bytes" list alongside $01 and $17. Use same-size replacements or wrappers in free space only.

---

## Session 3 Lessons — Monster Give, Teleport, BGM

### Opcode handlers that use bare `ret` freeze in custom scripts
**Symptom**: Game freezes after opcode $29 (AddMonster) executes from a custom NPC script.
**Root cause**: The script engine dispatches opcodes via `rst $00` → `jp hl` (NOT `call`). Handlers must end with `jp Jump_004_55f5` (ScriptExecContinue) to return to the script loop. Handlers ending with bare `ret` pop a stale return address and crash. Opcodes $29 (AddMonster) and $2A (GiveItem) both have this bug.
**Fix**: Redirect jump table entry to a wrapper: `call original_handler; jp Jump_004_55f5`. GiveItem already had this fix. AddMonster now shares the `jp` via `SharedScriptContinue` to save space.
**Rule**: Any new opcode used in custom scripts that ends with `ret` instead of `jp Jump_004_55f5` needs a wrapper. Check the handler's last instruction before using it.

### Opcode $0E is NOT teleport — $0F is
**Symptom**: Would have been "NPC talks, nothing happens" if anyone used $0E for teleport.
**Root cause**: Bank $04 inline comment at $59D2 said "$0E = SetMapTransition". BANK04_SCRIPT_ENGINE.md also said $0E = SetMapTransition and $0F = SetScreenScroll. Both wrong. $0E = BranchByScreen (branches if wScreenIndex matches param). $0F = MapTransitionFull (the real teleport).
**Fix**: Corrected all three docs (bank_004.asm comment, BANK04_SCRIPT_ENGINE.md, ROADMAP.md).
**Rule**: Always verify opcode behavior against the HANDLER CODE, not against comments or doc labels. Comments have been wrong multiple times ($E7, $04, $29, $0E).

### Bank $04 end-of-bank padding is exhausted
**Space accounting**: Original ROM had 40 bytes free at $7FD8-$7FFF. After all patches: DispatchBank0F_Ext (10 bytes) + TextQueueCheck_Ext (19 bytes) + AddMonsterWrapper (3 bytes) + SharedScriptContinue (3 bytes) + GiveItemWrapper (3 bytes) + jr (2 bytes) = 40 bytes. Zero bytes remaining. Any future bank $04 wrapper needs space from elsewhere (optimize existing code, or use a different bank's padding).
**Rule**: Track free space in bank $04 — it's a critical, shared resource.

---

## Session 4 Lessons — Custom Tile Layouts

### Player spawn comes from the SOURCE room's exit data, not the destination
**Symptom**: Changing $8F NPC spawn marker and MapTransitionFull script coordinates in bank $60 had no effect on player spawn position.
**Root cause**: The player enters Room $6B via `Exit_GreatTree_s8` in bank_00b.asm: `db $04, $05, $6B, $00, $00, $07, $06`. Bytes 5-6 of the exit data ($07, $06) are the spawn position in the DESTINATION room. The $8F marker in the destination room's NPC table and any teleport script coordinates are separate mechanisms — the exit data takes priority for normal room transitions.
**Fix**: Change bytes 5-6 of `Exit_GreatTree_s8`'s Room $6B exit entry.
**Rule**: To move the player spawn for Room $6B, edit the exit in `Exit_GreatTree_s8` (bank_00b.asm), not bank_060.asm. The source room's exit controls where the player appears.
*S98 note:* the "$8F spawn marker" is not a spawn at all — it is an EXAMINE spot (A-press target; ROOM_DATA_FORMAT "Interact entries ≥$80"). Arrival is only ever the exit row's bytes 4-6.

### MapIDClampForPalette is hardcoded in ROM0, not table-driven
**Symptom**: Changing `CustomSourceMapTable` in bank $60 from $16 to $04 had no effect — room still loaded MedalMan tileset.
**Root cause**: `MapIDClampForPalette` at ROM0 $3FE8 has a hardcoded `ld a, $XX` instruction per custom room. It does NOT read from `CustomSourceMapTable` in bank $60. The table in bank $60 is dead code for this purpose.
**Fix**: Change the `ld a, $XX` byte directly in `patches/bank_000.asm`.
**Rule**: To change which tileset a custom room uses, edit `MapIDClampForPalette` in `patches/bank_000.asm`. The `CustomSourceMapTable` in bank_060.asm is not wired to GFX/palette loading.

### GBC palette attributes are per-position, causing color mismatches in custom layouts
**Symptom**: Tiles placed at new positions in a custom layout show wrong colors (e.g., blue instead of brown). Tiles that happen to be at the same position as the source room look correct.
**Root cause**: The GBC BG attribute map (256 bytes, loaded from bank $17 via the source mapID) assigns a palette to each SCREEN POSITION, not each tile index. When a custom layout moves tiles to different positions, the palette assignment doesn't follow.
**Fix path (not yet implemented)**: Generate custom attribute data using the tile→palette mapping (75 bytes compressed, stored in bank $64 entry 1). Redirect bank $17's attribute lookup for custom rooms using the ~8KB free space at $60DB and unused mapID slot $65. Palette color data ($56DD) stays the same — only the position→palette mapping changes.
**Rule**: Changing a tile layout without changing the attribute map produces palette mismatches. Full custom room support requires custom attribute data alongside the layout.

### Bank $17 has ~8KB free space at $60DB-$7FF7
Contrary to initial analysis ("bank $17 is full"), the LZSS attribute data ends well before the bank boundary. Addresses $60DB-$7FF7 are all nops — available for custom attribute entries, intercept code, and future expansion.

---

## Session 5 Lessons — Palette Attributes & Collision Thresholds

### GBC palette attribute format is nibble-packed, not byte-per-tile
**Symptom**: Initial attr data analysis assumed each byte was one tile's attribute (like standard GBC VRAM attribute bytes). Produced 512-byte maps that didn't match the game's 256-byte format.
**Root cause**: The game uses a custom compressed format: 256 bytes = 8 rows × 32 bytes. Each row covers 2 tile rows. Each 32-byte row: [10 bytes for even row][6 padding][10 bytes for odd row][6 padding]. Each byte is nibble-packed: high nibble = left tile's palette (0-7), low nibble = right tile's palette (0-7). Total: 10×2 nibbles × 8 rows × 2 halves = 320 palette assignments = 20 cols × 16 rows.
**Fix**: `tools/generate_attr_map.py` generates correct 256-byte nibble-packed format. Verified by decompressing vanilla Farm attr data and cross-referencing with tile layouts from the HTML editor.
**Rule**: The attr map is NOT standard GBC VRAM attributes. It's a custom nibble-packed format decompressed to $C200, then the engine copies it to VRAM BG attributes.

### Collision threshold table uses ×8 stride, not ×1
**Symptom**: Reading ROM0 $26E3 as consecutive bytes gave threshold=0 for MedalMan (mapID $16), implying all tiles are walls — clearly wrong since the player walks in that room.
**Root cause**: The code does `add hl,hl; add hl,hl; add hl,hl` (×8) before indexing. Each mapID's entry is 8 bytes apart, not 1. The first byte at each 8-byte entry is the threshold.
**Fix**: Read `rom[$26E3 + mapID * 8]` instead of `rom[$26E3 + mapID]`. MedalMan's correct threshold is 64 (tiles <64 walkable, ≥64 wall).
**Rule**: Collision table: ROM0 $26E3, stride 8 bytes per mapID. Threshold = first byte. Tile index < threshold = WALL (blocked). Tile index ≥ threshold = WALKABLE. `jr c` after `cp [hl]` means tile < threshold → B=$FF (BLOCKED); tile ≥ threshold → B=$0F (passable). **CORRECTION** (Session 6): Previous version had walkable/blocked swapped. User verified across every room with overlay: floor tiles always have index ≥ threshold, walls always < threshold. $FF = blocked, $0F = walkable.

### CustomAttrCheck must match exact mapID, not range
**Symptom**: Room $6C (Castle tileset) showed scrambled palettes after the attr intercept was added.
**Root cause**: `cp CUSTOM_ROOM_START / jr nc` caught ALL custom rooms (≥ $6B), including $6C. Room $6C got Room $6B's Farm attr data instead of its own Castle attrs.
**Fix**: Changed to `cp $6B / jr z` — only exact match. Room $6C+ falls through to MapIDClampForPalette as before.
**Rule**: Per-room intercepts must match exactly. When adding more custom rooms with custom attr data, extend with additional `cp $6C / jr z` etc., not a range check.

### Bank $17 free space starts at $6C75, not $60DB
**Symptom**: KEY_LESSONS.md previously stated "~8KB free space at $60DB-$7FF7".
**Root cause**: The $60DB figure came from early analysis of the LZSS attribute data endpoint. Actual measurement: last non-zero byte is at offset $2C74 (addr $6C74), so free space starts at $6C75.
**Fix**: CustomAttrCheck placed at $6C75 (22 bytes). Remaining free: ~4981 bytes at $6C8B-$7FFF.
**Rule**: Always verify free space boundaries against the ROM, not previous documentation.


---

## Session 6 Lessons — Tileset Mashup & Editor

### CORRECTION: Collision threshold direction was documented backwards
**Symptom**: Editor walkability overlay showed walkable tiles as walls and vice versa, confirmed by user across EVERY room.
**Root cause**: Session 5 documented "tile < threshold = walkable, $FF = passable." This is BACKWARDS. In bank $01, `cp $FF; jp nz, $51B2` — when B=$FF the code does NOT jump (continues to clear movement flag = BLOCKED). When B=$0F, it JUMPS to the movement handler (ALLOWED).
**Fix**: `isWalkable` in editor changed to `tileIdx >= threshold`. Build tool sorts WALL tiles first (low indices), walkable after. Threshold = wall count.
**Rule**: tile < threshold → $FF → BLOCKED. tile ≥ threshold → $0F → WALKABLE. This was proven empirically by the user across every room with blue/orange overlay.

### Tileset PNG and tile data MUST use identical flat indexing
**Symptom**: 84% of NORDEN tiles showed wrong colors in ROM — grey stone appeared orange, floor appeared solid white, bookshelf tiles were completely different.
**Root cause**: The NORDEN tileset PNG was organized in 2×2 meta-tile groups (tiles 0,1 = top of meta-tile 0; tiles 2,3 = bottom). But the editor draws tiles using flat left-to-right indexing: `x=(idx%16)*8, y=(idx//16)*8`. This meant tile index 2 read from PNG position (16,0) but the actual tile 2 was at (0,8). The editor showed one tile, the build tool read a different one.
**Fix**: Rebuild tileset PNG, 2bpp, and palette JSON all in flat scan order (left-to-right, top-to-bottom, 16 tiles per row). Verify with: `for each tile, PNG colors at flat position ⊆ JSON stored colors`.
**Rule**: The tileset PNG, 2bpp file, and palette JSON must ALL index tiles in the same order. The editor uses flat order. NEVER use meta-tile-internal ordering for tile indices.

### 2bpp re-encoding required when merging subset palettes
**Symptom**: Tiles with 3 unique colors sharing a 4-color palette slot rendered wrong — grey pixels appeared white.
**Root cause**: A 3-color tile [grey, brown, black] encodes grey as index 0 (lightest of its own palette). When placed in a 4-color palette [white, grey, brown, black], index 0 maps to white, not grey. The pixel indices are relative to the tile's own sorted palette, not the shared palette.
**Fix**: At build time, for each EXT: tile, compute a remap table from tile-local indices to palette-slot indices. Re-encode the 2bpp data using the remapped indices.
**Rule**: When merging a tile into a palette with more colors than the tile uses, the 2bpp data must be re-encoded. Index alignment is NOT automatic.

### Claude's upload system silently converts PNG to JPEG
**Symptom**: Analysis showed 41,003 unique colors in a "PNG" that should have had 41 (Mode P indexed palette).
**Root cause**: The upload system converts PNG→JPEG while keeping the .png extension. `file` command reveals "JPEG image data, JFIF standard 1.01." JPEG compression introduces thousands of artifact colors, destroying pixel-perfect tile data.
**Fix**: Upload PNGs inside a .zip file. The zip bypasses the JPEG conversion.
**Rule**: Never trust uploaded PNG files. Always verify with `file` command. Use zip for pixel-perfect data.

### NORDEN map extraction parameters
**Verified values**: Grid offset (3,3), bottom separator at y=579 (3-pixel green band), background color (0,128,0), content area 320×576 pixels = 20×36 meta-tiles → 106 unique meta-tiles (448 tiles in flat order). Image is RGB with exactly 36 unique colors. User confirmed (3,3) offset visually.
**Rule**: Any re-extraction must use these exact parameters. Different offsets produce misaligned tiles with green background bleed.

### Palette regex must write exactly 8 db lines
**Symptom**: Dialog boxes rendered as solid black in custom room. All other rooms fine.
**Root cause**: The Python regex replacing palette data in bank_017.asm silently dropped the 8th line (palette 7). The game read garbage bytes past the 7th palette entry, corrupting palette slot 7's colors.
**Fix**: Always count db lines after replacement. Assert exactly 8 lines between `CustomPaletteColors_6B:` and the next code.
**Rule**: After every palette update in bank_017.asm, verify: `grep -c 'db \$' | == 8`. Missing palette lines cause garbage colors AND break dialog rendering.

---

## Session 7 Lessons — Palette Index 1 Forced Color & Animated Tile Indices

### BG palette color index 1 is FORCED by the game engine at runtime
**Symptom**: All NORDEN tiles appeared "way too white" in-game despite correct palette data in the ROM. Floor, walls, bannisters, drapes all washed out. Palette bytes in ROM verified correct. Editor/PNG showed correct colors.
**Root cause**: The game engine overwrites BG palette color index 1 in ALL 8 palette slots to a shared value (`$6BFF` = (248,248,208) light yellow-white) every frame. This is a palette refresh/animation system tied to the "source" tileset (MapIDClampForPalette returns $16=MedalMan for room $6B). The NORDEN extraction tool encoded tiles with index 0=lightest (white), index 1=second-lightest (grey-blue). At runtime, the game replaced index 1 (grey-blue) with the forced light-yellow, making everything appear washed out/white. ROM tilesets are already encoded to work with this constraint — their 2bpp data accounts for the forced color at index 1.
**Discovery method**: `>palette` command in SameBoy while inside the room. Showed `6BFF` at position 1 in all 8 BG palettes. This took 5 minutes; reasoning from hex dumps took hours and found nothing.
**Fix**: In `build_combined_tileset.py`, for EXT tilesets, swap palette colors 0↔1 so the lightest color (expendable, similar to the forced value) goes to index 1, and the second color goes to index 0 (preserved). Re-encode all EXT tile 2bpp data to match the swapped palette. ROM tileset palettes are used as-is (they already have the correct convention).
**Verification**: `>palette` in SameBoy after fix showed custom colors at indices 0, 2, 3 (preserved) and the forced `6BFF` at index 1 (acceptable — close to white). Tiles displayed with correct grey-blue stone, olive shadows, proper bannister colors.
**Rule**: BG palette color index 1 is NOT freely assignable in this game. It is forced to a shared value at runtime. All custom palette data must place expendable/lightest colors at index 1 and critical colors at indices 0, 2, 3. Always verify runtime palette state with SameBoy `>palette` — static ROM analysis cannot detect runtime overwrites.

### Castle VRAM handler animates tile indices 77-78
**Symptom**: Blue gravestone tiles in custom room were cycling/animated despite being static tiles.
**Root cause**: `MapIDClampForDispatch` returns $00 (Castle) for custom rooms. Castle's per-room VRAM handler at bank $01 `label1_61f9` does `ld hl, $94D0; call CheckVisualEffectType` which rotates pixel data at VRAM address $94D0-$94FF = tile indices 77-78 (($94D0-$9000)/16 = 77). The build tool's wall/walkable sort placed the gravestone tiles at indices 76-79, with tiles 77-78 landing exactly in the animated range.
**Fix**: `build_combined_tileset.py` now reserves indices 77-78 as "animated no-go zones." After sorting, tiles are remapped to skip those indices (blank tiles inserted at 77-78, subsequent tiles shifted to 79+). The `ANIMATED_INDICES` set is checked during GFX building, layout remapping, and palette assignment.
**Rule**: Custom rooms using Castle as their dispatch source (mapID $00) must not place tiles at indices 77-78. The build tool handles this automatically. If MapIDClampForDispatch is changed to a different source room, the animated indices may be different — check that room's VRAM handler in bank $01.
*S99:* superseded — the dispatch now takes each custom room's `animation` source (bank $71 entry 3), and the full per-handler slot census lives in ROOM_DATA_FORMAT "Animated tiles" / `extracted/room_animations.json`. The range is $94D0-$94EF (2 tiles), not "-$94FF".

### K-means palette grouping replaced with exact-color matching
**Symptom**: NORDEN tiles had wrong colors — bookshelf black, crate black, grey tiles showing wrong tones.
**Root cause**: The original `extract_png_tileset.py` used k-means clustering to group 448 tiles into 8 palette groups by color similarity. K-means assigned tiles to groups whose averaged palette didn't contain their actual colors. A grey-toned tile could end up in an orange-dominated group, getting orange palette colors instead of grey.
**Fix**: Replaced k-means with exact-color grouping in NORDEN_palettes.json: group tiles by identical 4-color sets (26 unique sets), then merge subsets (tile with 3 colors fits in a 4-color group containing those 3). Result: 10 exact palette groups. Each group's palette IS the exact tile colors, not averages. Per-tile `color_remap` stored for tiles that need 2bpp re-encoding when merged into a superset group. TILE_PAL in editor updated to match new group numbers. localStorage key bumped to v4 to force cache clear.
**Rule**: Never use k-means or any approximate clustering for GBC palette assignment. Use exact-color matching: group tiles by identical color sets, merge strict subsets. The GBC has 4 colors per palette — there is no room for approximation.

### ROM palette data is never raw RGB15 — game engine always transforms it
**Symptom**: Editor shows wrong colors for Starry Shrine and other rooms (uniform color instead of colorful).
**Root cause**: The ROM's step entry `pal_ptr` points to palette data that the game engine transforms at runtime before writing to hardware palette registers. **No step-0 palette pointers have bit 15 set** (verified: zero out of 107 entries). The earlier claim about "bit 15 set = encoded" was wrong. The actual issue: the ROM palette bytes at `pal_ptr` are *always* in an engine-internal format, not raw RGB15, for *all* 80+ rooms — they simply do not match the runtime palette values. Additionally, BG palette slots 4-7 are dynamically set by the engine (monster display + menu text) and differ from the ROM data in all rooms.
**Fix (Session 9)**: `regenerate_tileset_pngs.py` renders all 86 editor tileset PNGs using `room_palettes.json` (runtime-dumped palette data from SameBoy). Force-preview toggle ("Frc" button) marks colour index 1 pixels with a distinctive tint. All rooms now show correct colours in the editor.
**Rule**: Never read palette colours from ROM step entry data. Always use `room_palettes.json` (runtime ground truth). The ROM palette bytes are engine-internal and cannot be decoded without running the game.

### Verify against runtime state, not static analysis
This session's two biggest bugs (forced index 1 and animated tiles) were both invisible in static ROM analysis. The palette bytes in the ROM were correct. The 2bpp encoding was correct. The tile indices were valid. Only runtime observation (SameBoy `>palette` command, visual inspection of animation) revealed the actual problems. **30 seconds of runtime observation beats hours of hex-dump theorizing.**

## Session 8 Lessons — Palette Budget, Gate Detection, SRAM

### BG palette slots 4-7 are SYSTEM-RESERVED — hard 4-slot limit for tiles
**Symptom**: Monster sprites displayed wrong colors when opening the party menu in the custom room.
**Root cause**: CustomPalCheck loaded all 8 BG palette slots (B=$08) with custom tileset colors. BG palette slots 4-7 are used by the game engine for monster display (slot 4=monster 1, 5=monster 2, 6=monster 3) and menu text (slot 7). Overwriting them with tileset colors made monsters display with tileset palette instead of standard monster colors. The menu does NOT trigger any palette reload — it uses whatever BG palette the room has.
**Verification**: SameBoy VRAM viewer on monster stats screen confirmed tile attributes: monster tiles use palette 4/5/6, text uses palette 7. `>palette` during menu confirmed custom tileset colors persisting in slots 4-7. All 85 original DWM1 tilesets use max palette group 3 — verified programmatically. Zero exceptions.
**Fix**: CustomPalCheck changed from B=$08 to B=$04 — only loads custom palette into slots 0-3. Slots 4-7 are left for the game engine's standard system palette.
**Rule**: Custom rooms may use **at most 4 unique palette groups** for tile graphics. This is a hard engine constraint, not an artificial limit. All original DWM1 rooms observe it. The NORDEN (DWM2) tileset has 10 groups — only 4 can be active at once; the user picks which 4 per room. The PalGrp toggle in the editor shows which tiles share palette groups.

### Bank $07 gate-detection blocks saving in custom rooms
**Symptom**: JOURNAL (save) option unavailable in Room $6B despite wInGateworld=0.
**Root cause**: Bank $07 at $6061 has a mapID whitelist for "normal" rooms: mapID<$30 is normal, $5A/$5B/$5C/$50/$51 are exceptions, everything else is treated as gate-like (blocks save, changes transition). MapID $6B falls through all exceptions → gate behavior.
**Fix**: Same-size 3-byte replacement: `ld a, [wMapID]` → `call MapIDClampForPalette` at bank $07 $6061. Returns $16 (MedalMan) for custom rooms, which is <$30 → normal behavior.

### Bank $06 $C905 state machine treats custom rooms as gate-like
**Symptom**: Custom room exhibited gate-like menu behavior.
**Root cause**: Bank $06 at $6B93 (`Jump_006_6b87`) has a similar mapID≥$50 check that sets $C905=$10 (gate-like state). MapID $6B triggers this.
**Fix**: Same-size 3-byte replacement: `ld a, [wMapID]` → `call MapIDClampForPalette` at bank $06 $6B93.

### Spawn point NPC entry can be "talked to" — ghost NPC
**Symptom**: Player could press A facing down from spawn position (7,6) and trigger NPC dialogue from the spawn entry.
**Root cause**: Spawn entry `db $8F, $FF, $07, $06, $01` has script_id=$01. The interaction code iterates all NPC entries including spawn points. If the player's facing direction intersects the spawn position, it triggers the spawn entry's script.
**Fix**: Changed spawn script_id from $01 to $00. Script 0 is the room entry script (no-op `dw $FFFF` for Room $6B).
*S98 note:* measured — `$8F` IS an examine spot (any facing), and the lookup checks the player's own cell and the faced cell; that is why it answered. Script 0 still runs (the entry script) on A. The editor now authors these deliberately (`kind: examine`), and the legacy `spawn` kind warns.

### SRAM save audit confirmed — custom flags persist
**Verified**: Event flag $0158 (RAM byte $D9C6, bit 0) set via NPC script opcode $03, persists through save and reload. Flag is within SRAM save range ($C8EA–$D9E9) and unused by the original game. Tested with a purpose-built ROM: set flag → save → close → reload → flag still set.

### Session 10: Multi-screen room scrolling

### $26DD table bytes 2-5 are room dimensions (not spawn data)
**Discovery**: The $26DD tileset table has room width (bytes 2-3, LE) and height (bytes 4-5, LE) in pixels. Width = columns × 160, height = rows × 128. The movement system clamps player position to these bounds.
**Impact**: Custom Room $6B at $2A35 had height=$0080 (128 = 1 row). Changing to $0100 (256 = 2 rows) enabled vertical scrolling. Without this, the player is physically blocked at the screen edge.
**Rule**: When adding screens to a custom room, ALWAYS update the room dimensions in the $26DD table to match.

### Screen index formula was documented backwards
**Bug**: ROOM_DATA_FORMAT.md had X/$80 → column, Y/$A0 → row. Actual code: Y($FF95)/$80 → row (×4), X($FF92)/$A0 → column (×1). Grid is [0][1][2][3] / [4][5][6][7] — horizontal indices first, vertical rows in multiples of 4.
**Impact**: First attempt used indices 0+1 (horizontal neighbor), needed 0+4 (vertical neighbor below).

### Entry 6 vs Entry 9 exit handling
**Discovery**: Entry 6 (ExitChecker) handles exits at Y=1-6 only (interior positions, walk-onto trigger). Entry 9 (SpecialRooms) handles exits at Y=0 and Y=7 only (boundary positions, requires walking into screen edge). Entry 9 has INVERTED logic from Entry 6 — it skips Y=1-6 and processes Y=0/Y=7.
**Impact**: Boundary exits (Y=0, Y=7) can't coexist with scroll transitions on the same edge. For vertical scrolling between screens 0 and 4, screen 0 must NOT have Y=7 exits (the scroll takes priority).

### Per-screen palette/attr data is engine-supported
**Discovery**: Bank $17 entries 0 (palette) and 1 (attr) both index by wScreenIndex then step counter. Each screen can have its own palette colors and attr map. 11 original rooms use different palettes across screens.
**Impact**: CustomAttrCheck extended to dispatch per-screen attr entries from bank $64 (screen 0 → entry 1, screen 4 → entry 3).
**S176 correction (measured):** true when a room is ENTERED on a screen. On a SCROLL the new screen's colour grid is shown but its palette is only loaded into the buffer `$C797` — never pushed (bank $06 `ScreenScrollTick`); the "11 original rooms" are never walked across between their differently coloured screens. Patched builds push it (bank $73 entries 23 / 24 — ROOM_DATA_FORMAT "A screen's own colours and the scroll"; KEY_LESSONS S176).

### Never run `make clean` (CANONICAL entry; violated TWICE — now structurally fixed)
**Reminder**: Violated the documented rule (PROJECT_STATE, SESSION_PROTOCOL, README all say never). `make clean` deletes committed .2bpp source files; regenerating from PNG produces different bytes. Only delete build artifacts: `rm -f game.o game.gbc game.sym game.map`.
**Violated AGAIN in S51** (a session-authored tool called `make clean` without
checking the rules — the second recorded violation by a different instance, and
the violator then wrongly told the user no such rule existed; grep the docs
before making claims about the docs). Two violations proved the prose rule
doesn't reliably prevent the accident, so S51 removed the hazard itself:
the Makefile `clean` target no longer touches gfx, the `%.2bpp: %.png` pattern
rules are deleted (measured: **17 of 18 committed .2bpp are not PNG-regenerable**,
regen builds MD5 `91609a37…`), and `disassembly/gfx/README.md` sits at the
hazard point. The rule stands; it just can't be violated by `make clean` anymore.

### Stale palette data from `--build` restore behavior
**Discovery**: `build_combined_tileset.py --build` patches bank_017.asm palette data in-memory, builds the ROM, then RESTORES the original file. If the palette slot order changes between runs, the committed bank_017.asm has stale data. Always commit after running `--build`.

## Session 11 Lessons — Random Encounters in Custom Rooms (Strategy A)

Full mechanism in DATA_STRUCTURES.md ("Encounter Runtime Flow"); recipe + editor
spec in CROSSBANK_ROOMS.md ("Random Encounters in Custom Rooms").

### The per-step encounter whitelist is the town/encounter discriminator
**Discovery**: Random encounters are gated at `$0B:Jump_00b_4674` by a hardcoded
mapID whitelist (`$53`, `$54-$56`, `$57-$59`, `$61-$64`). Non-whitelisted normal
rooms hit `ret` before the encounter step ever runs — that is *why* towns/castle
have no encounters, not `wInGateworld`. Gate rooms reach the step via
`Jump_00b_46a7` when `wInGateworld != 0`.
**Rule**: To enable encounters in a custom (non-gate) room, add its mapID to the
`Jump_00b_4674` whitelist. That single change is sufficient to make battles fire.

### Non-gate custom rooms inherit a STALE encounter pool
**Symptom**: Encounters fired in custom Room $6B but spawned mid-game monsters
(Boneslave) instead of the intended starters.
**Root cause**: The battle pool is `GateBasePoolIndex[wGateID] + floor_subindex`,
resolved at battle time from `wGateID`/`wCurrentFloor`. A non-gate room never
sets these, so they hold whatever the last *real* gate left behind (observed:
gate 7 / floor 8 → pool 18). Runtime `examine $C935/$C939/$CA38` showed `07/08/12`
instead of the expected `00/01/00`.
**Fix**: Pin `wGateID`/`wCurrentFloor` to the desired gate/floor. Writing them
every step in the whitelist hook (`xor a; ld [wGateID],a; inc a;
ld [wCurrentFloor],a`) is safe — they are read only when a battle fires.
**Rule**: A custom room's encounter table is undefined until you pin
`wGateID`+`wCurrentFloor`. Never assume the seed "should" be 0/1; verify with
`examine` at a battle break.

### Room-entry script (index 0) is unreliable for battle-time state
**Symptom**: A `write_ram` seed of `wGateID=0` placed in the room-entry script
appeared correct (the write fired) yet `$C935` still read the stale value at
battle time. A SameBoy watchpoint on `$C935` only fired on *scroll to the next
screen* (through `$06:$66e3`), never at initial entry.
**Root cause**: Script index 0 runs on screen scroll and post-battle reload, but
not dependably at initial room entry — so state it writes is not guaranteed
present when a battle fires on the first screen.
**Fix**: Seed per-step/battle-critical state (gate/floor) in ASM at the
per-step hook; use the room-entry script only for one-shot arming that tolerates
running on reload (the encounter step counter).
**Rule**: Don't rely on the room-entry script for values that must be correct at
an arbitrary later step. `write_ram` (opcode $12) *does* work in custom rooms
(params route via `DispatchBank0F_Ext → CustomScriptRead`), but its firing
*timing* is the trap, not the write itself.

### Vanilla counter seeding skips non-gate rooms — WRONG (S114 correction)
**S114 (grep + PyBoy):** the one `call SetRandomEncounterCounter` is at the head of
bank $16 entry 6 (`label16_5fe4`), BEFORE its `wInGateworld` test, and entry 6 is
far-called by bank $0B Entry 0 at every room load (post-battle reloads included).
Measured in a custom room (wInGateworld 0) on the user's save: the counter at entry
and after every battle was a `RandomEncounterCounterTable` value. The text below is
the S11 belief, kept for the record; the entry-script seed it recommends is
harmless but not needed (DOC_AUDIT S114).
**Discovery (S11, superseded)**: `SetRandomEncounterCounter` ($16:$6E14) is only reached via
`label16_5b4e`, which `ret z`s when `wInGateworld = 0`. So a non-gate custom
room's `wEncounterCounter` is never armed by the engine.
**Fix**: Seed `wEncounterCounter` ($CA39/$CA3A) from the custom room's entry
script; it re-arms on each post-battle room reload, giving repeatable encounters.
**Rule**: Encounters in a non-gate custom room need an explicit counter seed;
without it, timing is whatever stale value carried in.

### Win/flee return cleanly with wInGateworld=0 (Strategy A validated)
**Discovery**: A wild battle triggered in a non-gate custom room returns to the
room intact on win and flee — saving/menus keep working because the room is not
in gate mode. (Loss follows the normal DWM "back to King" flow, expected.) This
confirmed Strategy A (encounters decoupled from full gate mode) over Strategy B
(true `wInGateworld=1` gate, which suppresses saving).

## Session 12 Lessons — Custom Breeding (special-recipe edit + table format)

Full reference in BREEDING_SYSTEM.md; overhaul/extension spec there +
ROADMAP Phase 2B.

### Add a recipe without inserting bytes: overwrite a provably-dead entry
**Symptom**: Wanted Anteater × BattleRex → GoldSlime, but bank $16 has embedded
pointers (gate floor tables at $70A6+) — inserting a table entry shifts them
and corrupts the bank.
**Root cause**: The special recipe table ($16:$4B30, 825×5, $FF-terminated) is
contiguous data with real code immediately after the terminator ($5B4D). Growing
it in place is impossible without a shift.
**Fix**: Same-size overwrite of an entry that is already unreachable. Two kinds
of dead entry exist in vanilla: an exact duplicate (entry 803 == 802, both
Zombie-fam×Swordgon→Skullgon) and a shadowed entry (693 has identical matchers
to 682 but a later index, so 682 always wins first). Overwriting either changes
nothing in vanilla. A focused build (only bank_016 over the clean tree) diffed
the original ROM at EXACTLY the intended bytes (+ the 2 header-checksum bytes).
**Rule**: To add a recipe at fixed table size, target a duplicate/shadowed entry
(`patch_breeding_recipe.py --list-dead`) and verify with a focused build diff
(expect only your bytes + $014E/$014F). Never insert into bank $16.

### The family ("defaults") table encodes the result as the SLOT INDEX
**Symptom**: Plausible to assume the family table stores a result species per
entry (like the special table). It does not.
**Root cause**: `LoadBrd_45ff` walks 2-byte `[B,C]` pairs incrementing D on every
read (separators included), and on a match does `ld a,d; ld [$da71],a` — the
offspring species IS D, the positional index. `$FFFF` separators are slots that
can't match but still advance D, used to align a matcher to its result species.
**Fix/understanding**: To make `famA×famB → species S`, place `[codeA,codeB]` at
slot S. Each species has ≤1 family default (one slot = one pair); many→one must
go in the special table. Verified: slot 0 Slime×Dragon→DrakSlime, slot 19
MetalKing²→GoldSlime.
**Rule**: When rewriting defaults, author "result ← parents" and place at the
result's slot; a compiler must reject two pairs claiming the same result species
(positional conflict) and preserve the `$FA` "any family" wildcard.

### Extending past bank space: relocate + rst $10, leave the original dead
**Symptom**: Want 1×–2× more special recipes; bank $16 has no room.
**Root cause**: Breeding executes in ROMX bank $16; you can't page another bank
into ROMX mid-execution.
**Fix (design, not yet built)**: Put the extended table + a ported scanner in a
free bank ($69) and call it via `rst $10` (handler in ROM0 saves/switches/
restores ROMX — same far-call the custom rooms use). Redirect bank $16's scan
entry with a same-size `ld hl,$6900; rst $10` (+NOP pad); leave the vanilla
table in place (dead) so nothing in bank $16 shifts.
**Rule**: Cross-bank data that a ROMX routine must read goes behind a free-bank
scanner invoked via rst $10; never relocate by removing in-bank data (it shifts
embedded pointers).

## Session 14 Lessons — Bank $0B repointing (breeding-cutscene fix)

Rule also captured in SESSION_PROTOCOL §4 ("What a session must never do").

### Labelize in the byte-identical disassembly FIRST, then port to the patch
**Symptom**: Custom ROM's breeding cutscene showed the wrong parent monsters with the
correct palette ("wrong data, right palette" = a pointer reading the wrong address).
**Root cause (two layers)**: (1) three raw pointer refs into bank $0B's shift region were
never labelized (`add $74/adc $49`→`$4974` sprite table; `ld hl,$42c8`/`$4308` gate table
with raw `dw` entries), so the custom dispatch's shift left them stale — the same drift
class as the bank $04 incident. (2) Worse, the patch had *attempted* to labelize the sprite
ref but pointed it at a label (`RoomScreenPtrTable`, `$49b5`) 164 bytes off from the real
`$4974` data (`$4911`), which sat orphaned. A wrong label *looks* fixed and passes review.
**Fix**: re-section both tables into labeled `dw`/`db` in the disassembly (build stays
byte-identical to `1ca657…`), then port to `patches/bank_00b.asm` and repoint the mislabeled
sprite consumer to the correct table.
**Rule**: Always labelize a raw pointer in the disassembly first and confirm `MD5==1ca657`
(a mislabel changes bytes → fails instantly). Only then port to the patch. Patches have no
vanilla-MD5 guard, so never hand-author a pointer label directly in a patch without verifying
where it resolves — check the bytes at the label's address, not just that a label exists.

### No trampolines — finish the labelization instead
**Reminder**: A full disassembly makes WRAM/ROM0 trampolines unnecessary (KEY_LESSONS #1).
When a shift breaks a reference, the fix is to labelize the reference, not to add an
indirection layer or avoid the shift. Shifting code is fine once every reference into the
shifted region is a label.

## Session 15 Lessons — Breeding B3 (special-table capacity extension)

Full reference in BREEDING_SYSTEM.md "Planned"; phased plan + acceptance tests in
ROADMAP Phase 2B.

### An appended special recipe only fires if it is UNSHADOWED — verify against the table
**Symptom**: Chose `MadCat × BattleRex → DracoLord` as the >824 capacity-proof recipe.
Had it been appended in that order, the in-game test would have produced **Yeti**, not
DracoLord, and looked like B3 had failed.
**Root cause**: The special table is first-match-wins, checked before the family table.
`MadCat × BattleRex` is already vanilla **special entry 187 → Yeti ($3B)**, at a far lower
index, so it wins before the appended entry at index 825 is ever reached. The appended
recipe was *shadowed* (dead).
**Fix**: Append the **reverse** order `BattleRex(Pedigree) × MadCat(Mate) → DracoLord`,
which no base entry matches (checked: byte0 ∈ {p1 species, p1 family} AND byte1 ∈ {p2
species, p2 family} for all 825 entries → no hit). DracoLord can then only come from the
>824 entry, so the in-game result is an unambiguous pass. `build_breeding.py` now runs this
shadow check at emit time and FAILS the build on a dead appended recipe.
**Rule**: Before adding a special recipe, confirm no earlier entry matches the same parents
(species OR family code, ignoring plus). For a capacity/override proof, the cross MUST be
unshadowed or the test is meaningless. Remember matchers can be family codes ($F0–$FA), so
a `[$F2,$F1]` (Beast×Dragon) entry shadows every Beast×Dragon species cross. Parent ORDER
matters (p1=Pedigree `$DA6F`, p2=Mate `$DA70`); a cross can be free in one order and taken
in the other.

### Grow the relocated table by appending before the $FF — the scanner has no count
**Discovery**: The bank `$69` scanner (B2) is a pure scan-to-`$FF` loop (`cp $ff; jr z,.done`;
`add $05` per entry). It has no hardcoded entry count, so the table grows simply by writing
more 5-byte entries before the terminator. Vanilla bank `$16` tables stay dead-in-place
(zero shift). B3's whole ROM impact was **4 bytes** in bank `$69` (old `$FF` + padding →
one appended entry + new `$FF`) plus the header checksum.
**Rule**: When relocating a `$FF`/`$0000`-terminated table to a free bank, port the scan as
terminator-driven (not count-driven) so later capacity growth is data-only. Keep the base
slice byte-identical to its source (assert it) so appends can never silently corrupt the
inherited recipes.

## Session 16 Lessons — Breeding B4 (family-defaults rewrite)

Full reference in BREEDING_SYSTEM.md "Planned"; acceptance test in ROADMAP Phase 2B.
Tool: `tools/build_breeding.py --emit-family`; spec: `extracted/breeding_family_defaults.json`.

### The family table is positional, so a "recipe change" is a slot edit, not a free mapping
**Discovery**: Offspring species == slot index in the family table ($16:$4974). You cannot
"set Slime×Dragon → species X" directly; you write the matcher pair `[$F0,$F1]` into the
SLOT whose index == X. One slot = one result species (strict 1:1). Many→one must go in the
SPECIAL table. The table is exactly 222 pairs / 444 bytes and bank $16 has embedded pointers
downstream, so the rewrite is IN PLACE only (zero shift): edit matcher bytes at existing
recipe slots, convert a separator (`$FFFF`) slot to a recipe to ADD a default, or vice-versa
— never grow/shrink the pair count.
**Rule**: Author family defaults as `result_species → (p1,p2)` and place at the result's slot.
The compiler rejects two overrides claiming the same result (positional conflict) and asserts
the emitted table is still 444 bytes. A zero-collateral change = permute existing matchers
among their own slots (result set unchanged, just reached by different parents) + add new
recipes only at empty separator slots. B4 did exactly this: 5 changed bytes total.

### SPECIAL > FAMILY: a species-specific special silently masks a family default
**Symptom**: After setting Beast×Dragon → Wyvern (family slot 71), `MadCat × BattleRex`
still produced **Yeti**, not Wyvern — looked like the change failed.
**Root cause**: The resolver is special → family → fallback(parent1). `MadCat(68) × BattleRex(42)`
is vanilla SPECIAL entry **187** (`[68,42,0,59,0] → Yeti`), a SPECIES-SPECIFIC match that fires
before the family table is ever consulted. The family default was correct and present; it was
simply out-ranked for that exact pair. Crosses that hit no special (FunkyBird×BattleRex →
DrakSlime; Snaily×BattleRex → Almiraj; Dragon×Dragon → GreatDrak) showed the new family
defaults immediately.
**Rule**: Before claiming a family default works for a given pair, check the SPECIAL table for
BOTH a family-code match (`[p1fam,p2fam]`) AND a species-specific match (`[p1,p2]`) in the
player's parent ORDER (p1=Pedigree $DA6F, p2=Mate $DA70). `--emit-family` warns on family-code
shadows; species-specific shadows depend on the exact monsters and are surfaced at play-test —
so when picking a proof cross, choose parents with no special at all (Slime pedigree + any
Dragon mate is fully clear) or expect the special's result.

### Family-table internal precedence: exact-species returns immediately; family-code last-wins; two passes
**Discovery (grepped `LoadBrd_45ff`/`45d5`, do not re-trust)**: within the family scan, an EXACT
parent-1 species match (`cp b` on $DA6F) returns immediately, but a parent-1 FAMILY-code match
stores the result and KEEPS scanning (so the LAST family-code match wins). The search also runs
TWICE: pass 1 with parent 2 as its specific species, pass 2 with parent 2 converted to its
family code. So a family-code default `[Fx,$F1]` only surfaces in pass 2, and only if no exact
or higher-slot family match out-ranks it.
**Rule**: For a clean family-code default, ensure no duplicate `[b,c]` family pair exists at a
higher slot and no exact-species family entry catches the same parents first. `--emit-family`'s
shadow check flags duplicate family-code matchers; the positional 1:1 rule prevents result
collisions by construction.

### The `$FA` "AnyFamily" wildcard is supported by the scanner but used ZERO times in vanilla
**Discovery**: `LoadBrd_45ff` special-cases `cp $fa` (matches any family-coded parent 2), but
no vanilla family entry uses `$FA`. So "preserve the `$FA` wildcard" means preserve the SCANNER
capability — there is no data depending on it. `--emit-family` can still emit `$FA` (mate side
only; it rejects `$FA` on the pedigree side, matching the scanner).
**Rule**: Don't assume documented "wildcard" data exists; grep the table. The compiler keeps the
capability available for authored recipes without inventing data that was never there.

## Session 17 Lessons — Breeding B5 (full special-table authoring)

Full reference in BREEDING_SYSTEM.md "Planned"; acceptance test in ROADMAP Phase 2B.
Tool: `tools/build_breeding.py --emit-special`; spec: `extracted/breeding_special.json`.

### Author from the ROM, not from the patched mirror — one source of truth
**Symptom**: B3's relocation sourced the bank `$69` table from the **patched** `bank_016.asm`
(so custom recipes survived a re-emit). That works, but it means a recipe lives in two places
(the dead bank `$16` db block AND bank `$69`), and editing a base entry would require touching a
shift-sensitive bank for zero runtime benefit (bank `$16`'s special table is already dead — B2
redirects the scan via `rst $10`).
**Root cause**: Dual bookkeeping is exactly the loophole that caused the historical byte-perfect
drift. The patched mirror was a crutch for "preserve existing edits across a re-emit," but once a
JSON spec owns the edits, the mirror is redundant.
**Fix**: B5 decodes the 825 base entries from the **vanilla ROM** and applies authored
`overrides`/`appends` from `breeding_special.json`. Bank `$16`'s special table stays
byte-identical to the ROM forever; the ONLY authored source is the JSON, the ONLY emit target is
bank `$69`. Existing custom recipes (e.g. the S12 GoldSlime cross) are re-expressed as overrides
at their dead entries (693/803), so behavior is preserved without inheriting from the mirror.
**Rule**: When a table is relocated to a free bank and the original is left dead, AUTHOR from the
canonical ROM decode + an explicit override list, not from the patched copy. The dead in-bank
table must equal vanilla (assert it: "untouched base entries == vanilla"); a single authored
source can't silently diverge from two places.

### A first-match-wins table needs a WHOLE-table validator, not an append-only one
**Symptom**: B3 only checked whether an *appended* recipe was shadowed. With B5 able to edit any
base entry, two more failure modes appear: an *override* can be shadowed by an earlier entry (its
edit never surfaces), and an edit can newly *shadow a later* entry for the same parents (silent
collateral).
**Root cause**: Precedence in a first-match-wins table is global. Any edit's effect depends on
every earlier entry (does something win first?) and every later entry (do I now win before it?).
Checking only the tail misses both.
**Fix**: `special_shadow_report` runs the precedence analysis across the full authored table.
ERRORS (build-failing): a shadowed append or a shadowed override. WARNINGS: an edit that now
precedes a later different-result entry, and — when an override CHANGES a result species — a list
of the OTHER surviving entries that still produce the old result.
**Rule**: For first-match-wins data, the validator must consider the whole table both before AND
after each edit. "Edit fired in my one test" is not proof it's globally correct; "no earlier entry
shadows it AND it doesn't shadow a different later result" is.

### Editing one cross's result ≠ removing that monster from breeding
**Symptom**: Plausible to think "change entry 187 MadCat×BattleRex from Yeti to DracoLord" removes
Yeti from the game. It does not — **23 other entries still produce Yeti** as offspring of other
crosses (Yeti is a frequent result, and is also a parent *matcher* in entries 166–188, which is a
different thing again).
**Root cause**: The special table is many→one: a result species typically appears as the result
byte of many entries. Editing one entry's result byte only changes that one cross.
**Fix**: The validator emits a "residual result" note whenever an override changes a result
species, listing the other entries that still yield the old result. This keeps the editor honest:
"recolor this recipe" is not "delete this monster."
**Rule**: Before claiming an edit removes a species/outcome, grep the result column for every other
producer. To truly remove an outcome you must edit (or shadow) ALL of its producers, not one.

### Duplicate species NAMES require id-based disambiguation
**Symptom**: `"result": "DracoLord"` resolved to species **201**, not the intended **200** — two
distinct species share the name "DracoLord" (id 200 = level_cap 50 base form, id 201 = level_cap
80 second form), and the name→id map let the later id win.
**Root cause**: `monsters_full.json` has non-unique names; a name→id reverse map is lossy for
collisions (last write wins).
**Fix**: The B5 proof spec uses the numeric id `200` explicitly. The resolver still accepts names
for convenience, but ambiguous ones must be given by id.
**Rule**: When authoring against a name table that has duplicate names, prefer numeric ids for the
colliding entries; the future editor should disambiguate by id (and show level_cap/form) rather
than trust the name string.

## Session 18 Lessons — Breeding B6 (family reassignment + dynamic library)

Full reference in BREEDING_SYSTEM.md "B6 — family reassignment" + "Dynamic library".
Tools: `tools/build_family_reassign.py`, `tools/build_dynamic_library.py`.

### One value, three readers: a family edit looks half-applied until you trace all consumers
**Symptom**: Changed a monster's family byte ($03:$4461+$00). Breeding behaved as
the new family (bred new offspring), but the status menu and the library showed the
OLD family — and the library and menu disagreed with each other.
**Root cause**: The family byte reaches three systems by three different paths.
(1) Breeding reads it LIVE every cross. (2) Status/menus read the per-monster party/
storage struct byte at +$0A ($CACB), which is STAMPED from the live byte only at
CREATION (breed: bank $16; recruit/catch: bank $14) — so pre-existing monsters keep
the old stamp (snapshot semantics). (3) The library groups by species-id RANGE, not
the family byte at all.
**Fix**: Verify each path separately. Snapshot semantics are correct for a fresh hack
(obtain the monster after patching → correct). The library needed a code change.
**Rule**: When one byte feeds multiple subsystems, a partial-looking result means
DIFFERENT READ PATHS, not a failed write. Grep every reader and classify it
(live / snapshot-at-creation / independent representation) before concluding.

### The library groups by id-range, the single id-range family assumption in the ROM
**Discovery (grepped S18, do not re-trust)**: `SetItem_6242` ($12:$6242) populates a
family tab by scanning a CONTIGUOUS species-id range from `LibraryFamilyTabBounds`
($12:$6294 = [0,20,45,70,90,110,130,155,175,200,215]). It works in vanilla only
because families are id-contiguous. Audit confirmed this is the ONLY place a family
is derived from an id range (checked every `cp` against the boundary ids; all other
family uses read the family byte or take a species id directly).
**Rule**: Before a "dynamic family" feature, confirm the id-range assumption is
isolated — one routine + one table here. Reassignment is then safe everywhere except
that routine, which must be made to scan by family byte.

### The library tab index is a flat 2-col×5-row cell, not the column var alone
**Symptom**: First dynamic-library attempt put whole families under the wrong tab and
made other families vanish from the library entirely.
**Root cause**: The tab strip is a 2-column×5-row grid. The FAMILY index is
`wOPTN_and_Item_selection*5 + (wMenu_selection & $7F)` (the value the original stores
into $cac0). `wOPTN_and_Item_selection` ALONE is just the column (0..1) — using it as
the family meant only families 0 and 1 were ever scanned; 2..9 never matched.
**Fix**: Compute the flat index exactly as the original did. Confirmed by simulation
against the patched ROM (each reassigned monster maps to the right tab) before
re-testing in SameBoy.
**Rule**: When replacing a menu routine, reproduce the EXACT selection-index math the
original used (the `*5 + row` flat-cell encoding here), don't assume a selection var
maps 1:1 to the logical item. Simulate the index→result map before building a ROM.

### Reassignment doesn't gate eligibility — that's the joinability byte + boss table
**Discovery**: Every family-byte reader outside breeding is display or struct-copy
(bank $01 battle copy, $04 text dispatch, $07 sprite/icon, $09 VRAM index, $14 recruit
stamp). NONE gate scout/recruit/AI/resistance on family==9. Recruit eligibility is the
enemy-stats joinability byte ($14 +$3) + boss table ($14:$4897).
**Rule**: "Is this a boss/unbreedable?" is NOT the family byte. Moving a monster in/out
of ??? changes its family label/grouping/breeding, not its recruitability — those are
separate tables. Don't assume family==9 means "boss-locked".

### Don't optimize a runtime path that the editor should precompute
**Symptom**: The dynamic-library POC lags (~221 cross-bank family reads per render).
Tempting to add a 221-byte WRAM family cache to speed it up.
**Root cause**: The lag is intrinsic to computing static data at runtime. In a shipped
hack, family membership never changes — so it should be precomputed at BUILD time.
**Fix**: Keep the runtime POC as a proof that dynamic grouping works; plan the
production library to read a build-time-emitted family→members table (zero runtime RAM,
zero far-loads). A runtime WRAM cache was rejected: it claims standing RAM for one menu
and needs coherence.
**Rule**: Before optimizing runtime code, ask whether the data is static in the shipped
product. If yes, move the work to the build tool (the editor) — don't spend RAM or
cycles recomputing at runtime what can be a baked table.

## Session 19 Lessons — Breeding B7 (production library grouping)

### "Looks empty" is not "junk" — verify a slot's ROLE before treating it as free
**Symptom**: Auditing the library, ids 215–220 are excluded by the vanilla id-range
bounds table and read as empty (level cap 0, all skills "Blaze", no growth, id 220
blank). The natural inference: dead placeholder slots, free to repurpose for new
monsters.
**Root cause**: Empty-looking STATS only mean a monster needs no recruit/breed/growth
data — not that it is unused. 215 `TERRY?` is a scripted story enemy (Durran fight);
216–219 (`Tatsu`/`Diago`/`Samsi`/`Bazoo`) are the four tiers of a summon skill. They are
real, functional combat entities; overwriting any of them would break that fight or the
summon. The vanilla bounds table stops at 214 because the library is the COLLECTION
register (recruitable monsters), not a bestiary — so non-collectible combat entities are
correctly omitted, not "missing".
**Fix**: Treat the collectible set as authored data (`COLLECTIBLE_MAX = 214`), enumerate
215–220 explicitly as PROTECTED special entries in `build_library_table.py`, and make the
tool REFUSE any reassignment that targets them. Confirmed with the user (who knows the
game) rather than inferred from stats.
**Rule**: Before calling a data slot free/unused, confirm its in-game ROLE (grep its
usage, or ask the user). "Empty stats" can mean "special-cased elsewhere", not "garbage".
A wrong "it's a free slot" assumption corrupts live content silently.

### Replacing a POC with a build-time table — keep one source of truth
**Symptom**: Two consumers of family membership (bank_003 family bytes via B6; the new
library table via B7) could drift if each derived membership independently.
**Root cause**: Duplicated derivation = divergence risk (the status menu would show one
family, the library another).
**Fix**: `build_library_table.py` sources family assignment from the vanilla family byte
plus the SAME `breeding_family_reassign.json` spec that B6 feeds to bank_003, and
validates each `from` == vanilla (same guard as B6). One spec → two consistent artifacts.
A `--selftest` proves the no-reassign path reproduces the vanilla bounds table exactly,
so the default build is provably behavior-identical to vanilla.
**Rule**: When two emitted artifacts depend on the same fact, both must derive it from one
source file, not re-derive it independently. Add a self-check that the no-op case
reproduces vanilla byte/behavior, so "I didn't break the default" is machine-verified.

## Session 20 Lessons — Family icons (B8/B9 "name" path)

Full reference: BREEDING_SYSTEM.md "Family icons (B8/B9)". Tool:
`tools/build_family_icon.py`; data `extracted/family_icons.json`; patch
`patches/bank_04f.asm`; annotation in `disassembly/bank_04f.asm`.

### The "family name" we hunted for two sessions was never a string — it's a font tile
**Symptom**: B8/B9 were blocked on "trace the family-NAME string render path." Three
prior sessions correctly ruled out `FamilyTextPtrTable` ($04:$60F4) but left the real
path "untraced," and earlier searches for the family-name TEXT (Slime/Beast/…) only
found a flavor-text SENTENCE (bank $1A $6A46, "…Slimes… Beasts… and ???"), never a
short tab-label table.
**Root cause**: There is no family-name string. The family identity shown to the
player is a graphical ICON: 10 font tiles at $4F:$4110-$41A0, addressed by text bytes
$10-$19 (ComputeTileDataAddr in $00: addr = $4010 + byte*16). The detail screen prints
`<$F0><icon $1x>"family"` (bank $4D); the library tab strip blits the same tiles. The
charmap (dwm.tbl) literally hinted this with commented `10=[slime] … 19=[???]`.
**Fix**: Confirm the render medium with the USER before hunting (they said "it has
symbols, not text" in one line — slime, dragon face, paw, feather, …). Then verify the
byte→tile formula from ROM code, not docs. A rename/add becomes a GRAPHICS edit.
**Rule**: Before tracing a "text/name" render path, confirm it IS text. A one-line
question to the user ("is that label text or a graphic?") can redirect an entire
multi-session hunt. Charmap comments naming non-ASCII glyphs (`[slime]`) are a tell
that the "name" is a tile.

### A "blank filler" tile is genuine free space — but verify it's filler, not a used blank
**Symptom**: Needed a slot for an 11th-family icon. The tile right after the 10 icons
(byte $1A / $4F:$41B0) reads `$ff,$00` repeated — looks free.
**Root cause/check**: `$ff,$00`×8 is the font's blank-tile pattern (every pixel index
1 = menu background). The charmap independently documents "20-23 are blank," and bytes
$1A-$23 are 10 such tiles. Confirmed it's unreferenced filler, not a space/used glyph,
before claiming it. (Contrast S19: "empty-looking" monster stat slots 215-220 were NOT
free — they were special combat entities. Same discipline, opposite outcome.)
**Fix**: Same-size 16-byte tile insert at $41B0, zero shift; bank $4F stays byte-
identical to vanilla everywhere else. `build_family_icon.py --selftest` asserts the
shipped Spirit grid encodes to exactly the bytes in the patch.
**Rule**: "Looks blank" needs the same role-check as "looks empty" (S19). A blank font
tile IS reusable, but prove it's filler (charmap + no references) first.

### Tile graphics are palette-independent; "make it yellow" is a separate palette question
**Symptom**: User asked for the new icon's "head" to be yellow. A 2bpp tile can't carry
colour — it carries 4 palette INDICES; colour comes from the menu's CGB BG palette.
**Fix**: Build the shape now (done), and encode the head on palette index 0 (Variant A)
so it shows yellow IF that menu palette's index-0 is yellow; ship a Variant B (head on
index 2) as a fallback. Leave the actual palette confirmation to SameBoy (the menu
palette loads via LoadGBCPalettes → rst $10 bank $17 entry $03; palette attribution is
a historically SameBoy-verified area here — see PROJECT_STATE "Palette Index 1 Forced").
**Rule**: Separate the tile (shape, palette-independent, deliver now) from the palette
(colour, menu-bound, SameBoy-verified). Don't guess palette behaviour from the tile;
encode against the index and confirm the colour in the emulator.

## Spirit B9 Lessons — family-10 VRAM corruption + icon slot

Tools/patches: `patches/bank_000.asm` (ClampFamIdx), `patches/bank_001.asm` (lookup
routing), `patches/bank_04f.asm` (Spirit icon), `tools/build_family_icon.py`.
This work sits ON TOP of the gate-entry-freeze fix (GateAwareDispatch / CustomGFXMapID
in ROM0); the two ROM0 routines coexist (ClampFamIdx immediately follows CustomGFXMapID
in the same end-of-bank padding). Clean build stays `1ca6579…`; integrity PASS.

### A family-indexed graphics table sized to 10 runs off the end for family 10
**Symptom**: Catching a family-10 (Spirit) monster (Dracky sp.78 / DarkDrium sp.214),
adding it to the party, then returning to the map corrupted ALL of VRAM (tileset +
tilemap turned to garbage). Live SameBoy watchpoint on a garbage tilemap address
($9863) broke with BC=$2196 (an 8598-byte runaway copy), DE=$55fc (source), HL=$9864,
backtrace through the ROM0 copy ($1ac3←$159a←$1581) ← 01:$49da ← 01:$497f ← 01:$4865.
**Root cause**: `bank_01:$49C0` builds a graphics source pointer by indexing a
**10-entry, family-indexed pointer table at `01:$4BAD`** (families 0–9 → clean
`$2E03..$2E0C`; entry[10] and beyond = garbage). `ReadActiveMonsterByte` ($2284) returns
family=10 for a Spirit monster, so `$4BAD[10]` is read out of bounds → a garbage source
pointer AND a garbage copy length → the copy loop overruns the whole VRAM region.
**Fix**: 8-byte `ClampFamIdx::` in ROM0 end-of-bank padding (it replaced 8 `rst $38`
filler bytes, landing at ROM0 $3BCB): `call ReadActiveMonsterByte / cp $0a / ret c /
dec a / ret` (any family ≥ 10 clamps to 9). `patches/bank_001.asm` routes ONLY the
`$4BAD` lookup ($49C0) through `call ClampFamIdx` — a same-size `CD xx xx` replacement
(Iron-Rule-2 compliant for bank $01: zero byte shift). User-confirmed in SameBoy: no
corruption, correct follower sprites, library correct, family attribution correct.
**Rule**: Before letting an 11th family (index 10) reach the renderer, grep every
family-INDEXED array/pointer table (not just the breeding/library ones) and confirm its
length. A 10-entry GFX pointer table indexed by a now-possible family value 10 reads OOB
and a bad length turns one bad index into a whole-VRAM wipe. Clamp at the read, in ROM0,
same-size.

### Clamp the FAMILY-indexed table, not the SPECIES-indexed one next to it
**Symptom**: A first fix also clamped a SECOND lookup at `01:$499D` and broke every
follower sprite ("BigEye shows MadCat" — all followers shifted by one).
**Root cause**: `$499D` is NOT family-indexed. It uses the species byte ($caca) to index
the **215-entry per-species follower table at `01:$49DF`** ($10→$2F01 … $1A→$2F0B, all
valid). Clamping a species index corrupts a perfectly in-range lookup. ($cacb = family →
$4BAD; $caca = species → $49DF — two different bytes, two different tables.)
**Fix**: Reverted the $499D clamp; only the family-table lookup at $49C0/$4BAD is routed
through ClampFamIdx.
**Rule**: "Indexed near the same code" ≠ "indexed by the same thing." Identify the index
SOURCE byte (family vs species) and the TABLE LENGTH before clamping. Clamping the wrong
one silently corrupts valid data.

### The Spirit icon ships on byte $19, not the "free" $1A slot ($1A is not fill-immune)
> **SUPERSEDED S104:** not reproduced — $1A renders once the mode-4 Spirit string says
> "$1A"; Spirit is on $1A/$41B0 and ??? is vanilla again (S104 lessons below).
**Symptom**: The S20 plan placed the Spirit family icon on the first free font slot,
byte $1A ($4F:$41B0). In practice that tile rendered blank — the menu blanks $1A at
runtime, so the icon never showed.
**Root cause**: $1A is not fill-immune; the library/detail menu clears it. Byte $19
($4F:$41A0, the vanilla ??? glyph) survives.
**Fix**: Ship the option-5 whip on byte **$19**, overwriting the vanilla ??? glyph (??? and
Spirit now share the whip — acceptable, ??? is rare). The free $1A slot is left blank.
`extracted/family_icons.json` `spirit` grid + `tools/build_family_icon.py --selftest`
were reconciled to verify the JSON grid against the $19 patch bytes, so the icon is
rederivable from tracked data with NO PNG. PROJECT_STATE/ROADMAP/BREEDING_SYSTEM that
still say "$1A" predate this and are corrected here.
**Rule**: A "free/blank" font slot is not necessarily a usable one — confirm a candidate
tile survives the menu's runtime fill before committing art to it (same family as the
S19 "looks empty ≠ free" lesson, applied to tiles instead of species ids).

## Session 22 Lessons — GFX-1 (sprite codec + re-sectioning a misassembled data table)

Full reference: MONSTER_DATA.md "Monster sprite graphics system". Tools:
`tools/resection_battle_gfx_table.py`, `tools/extract_monster_sprites.py`,
`tools/build_sprite_swap.py`; codec `dwm/sprite_codec.py`; data
`extracted/monster_sprites.json`; annotation in `disassembly/bank_000.asm`
(`MonsterBattleGfxTable` @ `$2B9F`).

**Re-sectioning a mgbdis-misassembled data table without breaking the build.**
The battle gfx-ID table at `$00:$2B9F` was decoded by mgbdis as fake instructions,
with 27 hallucinated labels on data bytes. **23 of those fake labels are referenced
from OTHER banks** (themselves misassembled data whose bytes happen to encode
`jp/jr/ld` to those addresses). Two traps bit, in order:
1. **Naive `dw` re-section dropped the labels → link errors.** Converting to `dw`
   deletes the fake labels; the cross-bank fake-instructions then fail to assemble
   ("Unknown symbol"). **Rule:** before re-sectioning, grep the WHOLE tree for every
   label in range; any that's referenced must be re-created at its exact address.
2. **Opcode-size line-mapping drifted by 2 bytes → a downstream shift.** Computing
   the replaced span's end by summing instruction sizes is fragile; a single
   mis-sized line shifted everything after the table by −2 (first visible as a real
   `jp $2EEA → $2EE8`). **Rule:** don't size instructions to find boundaries. Anchor
   the replacement between two REAL label lines whose addresses come from the linker
   `.sym`, and emit the EXACT ROM bytes for the whole inter-label range
   (`ROM[start_addr:end_addr]`), attaching preserved labels at `addr-start` offsets.
   Then byte-perfectness is structural, not arithmetic. Verify with verify_integrity.

**LZ encode is many-to-one; pick the right round-trip contract.** `decode()` is
deterministic and byte-exact, but `encode(decode(vanilla))` is NOT byte-identical to
the vanilla stream — many valid streams decode to the same payload and the game's
encoder made different greedy choices. The editor never re-emits originals, so the
correct, sufficient guarantee is SEMANTIC: `decode(encode(x)) == x` (verified on all
442 streams). **Rule:** don't chase vanilla-byte-identical re-encoding — zero editor
value, and it's a research rabbit hole. Documented in `dwm/sprite_codec.py` so a
future session doesn't "fix" it.

**Shared-pool back-refs mean cross-monster transplants must be self-contained.**
All 221 battle streams back-reference a shared VRAM pool. A swapped sprite encoded
non-literally inherits the TARGET monster's pool state, not the source's. Encode new
art with `--literal` (self-contained) for transplants. Standalone extraction decodes
pool refs as zero-fill, which happens to be correct for display because meaningful
refs are self-covered (Slime/Dracky/Anteater verified visually).

**Palette is a separate slot+colour system (GFX-2 lead).** User VRAM data: the enemy
monster uses ONE shared OBJ palette slot (slot 4 — Dracky and a blue slime both show
attr `04`); per-species colours are loaded into slot 4 at battle-init. So a tile swap
keeps the target's colours (Anteater-on-Dracky rendered mostly RED, = Dracky index-0).
Recolour = edit the per-species colour data, entry `FuncFld_6942`/`SetGBCPalette`
(bank `$07`, `ld h,$04`). **Rule:** tile swaps and recolours are independent jobs;
don't expect a sprite swap to change colours.

## Session 23 Lessons — GFX-2 (cross-bank sprite backbone + monster palette recolour)

Full reference: MONSTER_DATA.md "Monster sprite graphics system" + "Monster battle
palette system". Tools: `dwm/sprite_bank.py` (cross-bank allocator),
`tools/build_sprite_swap.py` (rewritten battle swap, cross-bank + `--palette`),
`tools/extract_monster_palettes.py`; data `extracted/monster_palettes.json`,
`extracted/monster_sprites.json` (regenerated, all 221). Disassembly annotation in
`bank_017.asm` (`MonsterBattlePalettes` @ `$62FD`, loader `label17_41d0`).

### The cross-bank allocator is the fundamental enabler for bulk DWM2 swaps
**Symptom**: the S22 swap tool only handled monsters whose battle art is in bank `$36`
(~40 of 221) and only same-bank free space — useless for swapping arbitrary or many
monsters. **Root cause**: battle sprites are spread across 6 banks (`$2F,$32–$36`),
followers across 5 (`$2E,$2F,$38–$3A`), each with tiny trailing free space.
**Fix**: a cross-bank allocator (`dwm/sprite_bank.py`) that places streams into the
reserved overflow region (`$7E–$7F`, then `$7C/$7A/$79`) with a pointer table at
`$4001`, and repoints the species→gfx-ID entry. **Verified the resolver supports
this**: `DecompressTileLayout` ($00:$1627) reads the stream pointer from
`$<bank>:$4001 + index*2` with NO bank-validity gating — so any monster can point at
any bank, including a fresh one you lay a pointer table into. **Rule**: never place
swaps in the original bank; the editor's sprite backend is overflow-bank allocation +
repoint, identical for battle (`$00:$2B9F`) and follower (`$01:$49DF`).

### Prove the plumbing with a lossless relocation before touching art
**Fix**: the cleanest regression proof of "cross-bank place + repoint" is to copy a
monster's EXISTING stream bytes unchanged into overflow and repoint — decode is
byte-identical, so it renders identically (Slime, user-confirmed). Back-refs are
ABSOLUTE into the VRAM output base, so a stream is position-independent — relocating
the bytes changes nothing. **Rule**: separate "does the plumbing work" (relocate
unchanged) from "is the new art right" (literal-encode new art); debug them apart.

### The monster battle palette: BG slot 4, table `$17:$62FD`, found via SameBoy + grep
**Symptom**: a swapped sprite rendered in the TARGET monster's colours; the
per-monster palette source would not surface in static tracing (the GFX-2 "semi-
speculative" gap). Two things hid it: (1) the monster renders as **BG tiles on BG
palette slot 4**, not OBJ — so an OBJ-buffer (`$c7f7`) watchpoint was a red herring;
the live BG buffer is `$c797`, slot 4 = `$c7b7`. (2) The ROM table was **mislabeled
`RoomAttrDataBlocks`**, so grepping for a "palette" label found nothing.
**Fix**: a SameBoy palette dump gave the exact bytes (Dracky BG4 = `007b 6bff 2a97
0000`); grepping the ROM for those bytes landed on `0x5e56d`, and Dracky(78)/Slime(8)
being 560 B / 70 species apart proved an 8-B/species table at **`$17:$62FD`**
(`MonsterBattlePalettes`), loaded by **entry 6** (`label17_41d0` / far-call `$1706`:
`$c81e`=species index ×8 + base, `$c81f`=dest slot). **Rules**: when a static trace
stalls, a SameBoy slot dump + ROM grep of the *exact* bytes beats hours of tracing;
always check existing labels — a misnomer can be sitting on the table you're hunting;
and confirm OBJ-vs-BG before chasing the wrong buffer.

### Per-monster vs shared: dump the slot for two monsters
**Fix**: Dracky BG4 (`007b 6bff 2a97 0000`, red) vs Slime BG4 (`5c0f 6bff 7ea0
0000`, blue) differed while every other slot was identical → per-monster, settled in
one comparison. **Rule**: to decide per-monster-vs-shared for any palette/asset, read
the slot for two different subjects; identical-except-the-one-slot = per-subject.

### Recolour = a same-size 8-byte edit of one species' entry (Iron-Rule-2 safe)
Each entry is `[c0, c1=$6bff backdrop(forced), c2, c3=$0000 black]`; only c0/c2 vary.
Editing Dracky's entry (`$17:$656d`) to the clam's colours touched 4 bytes, recoloured
ONLY Dracky (per-species), and is a same-size edit in bank `$17` (no insertion →
Iron-Rule-2 OK). `build_sprite_swap.py --palette` does it. **Rule**: a same-size data
edit in a no-insert bank is allowed; the insert ban is about *shifting* bytes.

### Corrected GFX-2 doc leads (were wrong)
`FuncFld_6942`'s `ld h,$04` is a pointer high byte for VRAM **tile** streaming, NOT
"OBJ slot 4"; the bank `$07` `SetGBCPalette` calls are scene palettes; and
`SetGBCPalette($04)` is the constant battle-palette REFRESH — the per-monster colours
come from `MonsterBattlePalettes` via entry 6, not from that call. **Rule**: trace
palette colour to the per-index TABLE LOADER, not the upload/fade/refresh path.

### The sprite/palette system is orthogonal to all prior custom work
The combined ROM (custom rooms + encounters + breeding + library + Spirit family +
clam swap + Dracky→Spirit) ran clean. The swap lives entirely in bank `$7e` (art) +
2 bytes in `$00` (repoint) + one entry in `$17` (palette) — none of the breeding
(`$69`), library (`$12`), custom-content (`$60/$64/$67`), or family (`$03`) banks.
**Rule**: graphics swaps and the content/data systems don't interact; they can be
developed and tested independently.

## Session 24 Lessons — GFX-3 (follower walking-sprite swap + metasprite engine)

**1. A symmetric test subject masks layout bugs — pick an asymmetric one.** The first
follower swap used a DWM2 *clam* (a near radially-symmetric blob). It rendered correctly in
all four directions and we believed the tile→direction layout was solved. It was not: a blob
looks identical whether or not subtiles are swapped, flipped, or mis-mapped, so it validated
the *mechanism* but silently passed a wrong *layout*. Switching to a directional *dragon*
(distinct head / back / profile) immediately exposed the errors. **Rule:** validate any
spatial/sprite layout with the most asymmetric subject available; a symmetric one gives false
confidence. (Cost us several rebuild cycles before we changed subjects.)

**2. OBJ index 0 is hardware-transparent — the opposite of the battle BG path.** Battle
sprites render as BG tiles where the backdrop is colour index 1 (GFX-2). Followers are OBJ
sprites where **index 0 is transparent by hardware**. Empty pixels MUST be idx0 or the sprite
gets an opaque box. Carrying the battle assumption (idx1 backdrop) into the follower path was
the first wrong turn. **Rule:** transparency convention is per sprite category — confirm it,
don't inherit it.

**3. Numbered-tile calibration beats screenshot-decoding.** We first tried to read the layout
from screenshots of bar-coded tiles and decode pixel patterns programmatically — noisy and
self-contradictory. The fix: build a calibration ROM where **each of the 16 VRAM tiles renders
its own hex index (0–F) plus a small "foot" in one corner** (foot on the left = unflipped, on
the right = X-flipped). The user then just *reads the numbers* off-screen per direction — zero
decoding, zero ambiguity. (Force black-digit/red-foot by overwriting the 8 OBJ palettes so the
glyphs are legible against terrain.) **Rule:** when you need ground truth from a running game,
make the game spell out the answer rather than inferring it from pixels.

**4. The follower render is a metasprite engine — recover the FORMAT from code, the VALUES by
calibration.** `SaveScr_40cd` walks 4-byte `(dy, dx, tile_offset, attr)` entries; tile =
offset + base (`$ffc9`), attr = `$ffca XOR` entry (X-flip bit5), `$80`-terminated, selected by
`$ffc7`→`$ffc8`. Static analysis cleanly recovered this *format* but NOT the literal per-monster
tile tables (they sit behind a type-byte/bank-routing indirection). Once the format was known,
calibration filled the values in a single clean pass — and any reading that didn't fit
`(position, tile 0–15, flip)` was rejected as a misread. **Rule:** code gives you the schema;
the running game gives you the data — use each for what it's good at instead of forcing one to
do both.

**5. Followers use PER-MONSTER layouts (118 of them), not one universal arrangement.** When the
dragon scrambled on Dracky but was perfect on DarkDrium with identical art, the cause was that
`$ffc7` (the monster's sprite-class) selects one of **118 distinct layouts**. ~64% are
**non-sharing** (down/up/side use disjoint tiles → any distinct art renders clean) and ~36% are
**sharing** (up/side reuse tiles — tile-budget-efficient for blobs, wrong for directional art).
The user's instinct ("the game has 200+ *distinct* monsters, so reuse can't be universal") was
exactly right and is what prompted testing a second monster. **Rule:** don't generalize a
layout from one sample; if the data model *could* be per-entity, test a second, deliberately
different entity before declaring it universal.

**6. Decouple art from layout in the editor.** Because art (16 tiles) and layout (metasprite)
are orthogonal, the editor should treat them as two independently-stored, independently-editable
things, and **default every import to a non-sharing layout** (reassigning the host's sprite-class
if needed) so arbitrary art always renders clean — the blob-sharing layouts only matter for
original-game fidelity or tile budget.

## Session 25 Lessons — GFX-4 (monster→layout map, custom-art import, multi-context consistency)

**1. The same datum can be duplicated N times across the ROM — find ALL copies before declaring a
swap "done."** GFX-3 repointed the overworld follower-art table (`$01:$49DF`) and looked complete.
But the per-species follower gfx-ID table is copied **eight** times (`$01 $06 $07 $09 $0b $12 $18
$59`), one per UI context (overworld, menu, library, battle-adjacent, cutscene…). The menu loaded
its own copy, so a "swapped" monster kept its old art there while rendering on the *new* (shared)
layout — broken subtiles + wrong palette. The user caught it instantly by opening the menu.
**Rule:** when a swap is correct in one place and wrong in another, the wrongly-rendered place is
reading a *different copy* of the same table. Grep the whole ROM for the table signature (a
distinctive ~10-byte run of the first few entries) and validate hits by comparing the full record
against the canonical copy — don't assume one table.

**2. A field's NAME in the docs is a hypothesis, not a fact — re-derive it from the struct.** The
docs called `[$caca]` a "sprite-class byte" that selects the layout. It is actually the party
struct's **species** field (`$cac1 + $09`). That single correction collapsed the whole GFX-4
"sprite-class extraction" sub-task: the layout is indexed by species directly, so there was nothing
extra to extract — and it killed the planned "reassign by a same-size `[$caca]` edit" (you can't
change a monster's species to restyle it; you repoint its `$407f` level-1 entry instead).
**Rule:** before building on a named field, confirm the name against the structure definition; a
wrong name can invent or hide entire subsystems.

**3. "Located via brute-force pattern match" ≠ "located on the real code path."** S24's layout
extractor scanned banks `$05/$10/$11` for any six-pointer table and deduped by signature, then the
docs recorded bank-`$05` example addresses. The *actual* follower path never touches bank `$05`
(that's the ObjTest viewer); the real level-1 tables are at fixed `$10/$11:$407f`, reached by
`ld de,$407f; call $0d91` in bank `$10`/`$11` entry 0. Dedup-by-signature hid the discrepancy
because identical layouts appear in multiple banks. **Rule:** to locate a table the game uses,
trace the code that reads it (here: the `$0402` dispatch → `$407f`), don't pattern-match the data
and hope; verify by reproducing a known runtime result (Healer + DarkDrium reproduced byte-for-byte
through `$10`/`$11`).

**4. An over-strict decoder silently shrinks your dataset.** The S24 extractor required each frame
to be exactly 4 metasprite entries and `return None` otherwise — so every small/blob monster (Slime,
Metaly, …), whose frames are 3 entries (one head tile + two mirrored body halves), was dropped. The
"118 distinct layouts" was really "118 of the 4-entry layouts"; the true count is **155**. The
authoritative species-indexed walk (which must decode *every* species) naturally exposed the gap.
**Rule:** a "complete" library built by filtering is only as complete as its acceptance test;
prefer driving extraction from the authoritative index (every entry must decode) over a permissive
scan that's allowed to skip.

**5. Don't trust a tool's baked-in packing — pack to the target layout's actual geometry.** The
`follower_frame_picker.html` `copyp` payload samples only the `-a` walk frames and uses a fixed
16-tile arrangement that matches no single in-game layout (its side view would mis-render). Packing
the imported art to the *chosen* layout's real tile→quadrant mapping (layout 0: 0–3=DOWN-a, 4–7=
SIDE-a, 8–11=SIDE-b, 12–15=UP-a, with engine auto-mirror for down_B/up_B and LEFT) is correct by
construction and uses both side walk frames. The user's DOWN/SIDE/UP × a/b frames map directly.
**Rule:** when art and layout are separate, slice the art to the layout you're assigning, not to a
tool's hardcoded template — and verify with an engine-accurate render (tiles + layout + OBJ palette)
before building the ROM.

---

## New-Monster / Encyclopedia Detail Freeze (Gorbunok id 224, 2026-06-22)

### Per-species table entry counts VARY — there is no global "monster count"
The biggest structural lesson. Different systems size their per-species tables
differently (monster info 221, FamilyRecipeTable 222, detail-description 215,
name 256, FamilyCode 215, …). There is **no runtime bounds check** anywhere: every
reader does `base + id*stride` blind. A high new id silently overshoots any table
shorter than the id and reads whatever follows. **Before wiring a new species into
any system, look up that system's table size** — see `MONSTER_DATA.md` (Species ID geography).
**Rule:** treat every `base + id*stride` as a potential overshoot; verify the count.

### Text source is a mode×species double indirection, not a direct pointer
`SaveBankAndSwitch` (`$00:$092F`) resolves the text source as
`[ [$4007 + mode*2] + species*2 ]`. Assuming `de=$4007` was the source (it is the
*mode-table base*) wasted time. When a render's source looks like garbage, trace
**both** indirections and check which mode's table you landed in and its size.
**Rule:** for `$4007`-based text, the source = mode-table[mode] then [..][species].

### Overshoot into CODE reads opcodes as a pointer → renders code as glyphs → spin
The description table ended exactly at routine code; id 224's slot was *inside*
`SetB4d_43b9`, so the "pointer" was the opcode bytes `09 06` = `$0609`. The text VM
then rendered ROM0 code as text endlessly and the screen-update wait spun. The
freeze address `$0609`/`$0617` in the crash dump **was** the overshoot value — match
dump pointers against table-plus-index arithmetic early.

### Cosmetic glitches downstream of a freeze are usually abort artifacts
The "material" family icon and stale "Healer" info were **not** separate bugs — the
page froze mid-draw so later refreshes never ran. They vanished when the freeze was
fixed. **Rule:** fix the hang first; don't chase secondary visual oddities that sit
*after* the hang in the draw order until the hang is gone.

### Fix shape that keeps working: byte-neutral reader fork → free-space resolver
Every fix this session followed the proven pattern: replace the reader's index
math in place with `call Resolver` + `ds`-pad (same length), and put the
species-gated logic in trailing free space, padding the bank with `ds $8000-@,$00`.
Diff vs the prior ROM must show only the intended regions + header checksum.

### Build hygiene: copy generated banks with a plain shell loop
The recurring build break was `bank_064/067/069/06a.asm` not reaching
`disassembly/` because a Python one-liner that imported `PATCH_FILES` errored on
`__file__`. **Rule:** copy the patch + generated banks with a hardcoded bash `for`
loop (or `cp patches/*.asm disassembly/`), never an `exec`-of-the-verify-script.

### A table-index overshoot can inject a hardware FLIP, not just wrong data
New-species follower (id 224): the per-species attr read `[$412d + (species-$80)]` overshot
its 87-entry table into live layout data at `$418d = $41`. That ONE garbage byte produced TWO
"separate" cosmetic bugs at once — **bit6 ($40) = OBJ Y-flip** (every tile rendered upside-down
in place) and **low3 = 1 = green palette**. The OAM builder (`SaveScr_40cd`) does
`attr = [$ffca] XOR entry_attr`, so any flip bit in the overshoot byte flips the whole sprite.
**Rule:** when an overshoot is in play, "upside-down/mirrored sprite" and "wrong palette" are
often the SAME root cause — decode the stray byte's bits before treating them as independent
problems. The clean fix is to fork the READ (supply a correct attr), not to pre-flip the art
(which only cancels the symptom and silently couples art orientation to a garbage byte).

### Sanitising a base attr: clear ONLY the garbage bits, never the X-flip the engine drives
Follow-on from the above. After forking the new-species attr read, the clean attr must be built
with a SURGICAL mask. `[$ffca]` is the **engine's** base OBJ attr, and the engine sets **bit5
($20 = X-flip) every frame for the LEFT facing** — in layout-0, LEFT and RIGHT share the SIDE
frames and LEFT is produced by a global X-flip carried in `[$ffca]` bit5 (the vanilla
`[$ffca] |= attr` preserved it, which is why an existing-monster reassign mirrors LEFT
correctly). Two builds in a row had the follower face RIGHT while walking LEFT (up/down/right
fine) because the fork used `and $98` (`1001_1000`), which clears bit6 (Y-flip, correct) **and
bit5 (X-flip, WRONG)** — wiping the engine's left-facing flip each frame. The fix is `and $B8`
(`1011_1000`): clear only the genuine garbage — **bit6 (Y-flip) + low3 (palette)** — and
preserve bit5. **Rule:** a "clean attr" mask must touch ONLY the bits that are actually garbage
(Y-flip + the palette you're overriding). Bit5 is the engine's per-direction X-flip; clearing it
is a silent directional bug that static byte-tracing won't surface (it only manifests for the
one mirrored facing). Decode every bit of a mask against what the engine writes before using it.

### Static byte-tracing can "prove" a fix that the emulator disproves — use a numbered-tile ROM
The overworld follower stayed wrong across several builds while every byte I checked (clamp,
fork, overflow pointer, layout index, engine dy-sign) said it should be right. The gap was a
prior-session placeholder clamp that I'd verified as "narrowed" but whose EFFECT I'd mis-modeled,
plus the attr overshoot the static read never surfaced. **Rule:** after 2 builds that "should
work" but don't, stop re-deriving and ship a calibration ROM (follower tiles replaced by glyphs
0–F). Reading back which digits land where, and whether they're flipped, collapses "is the art
loading?" vs "is the layout/flip wrong?" into one decisive user report.

### Bank $10 and bank $11 follower tables are NOT at twin addresses
Long-standing doc error: attr table listed as `$10/$11:$417f`. Real: bank `$10` = `$417f`
(128 entries) but bank `$11` = `$412d` (87 entries), because bank `$11`'s level-1 pointer table
is shorter so its attr table packs lower. Any "covers 0–255 symmetrically" assumption about the
follower tables is wrong — bank `$11` only has rows for species 128–214, so 215+ overshoot.

## Session 35 Lesson — G2 (new-species BATTLE sprite + palette baked)

### Two sibling species-indexed tables can need OPPOSITE mechanisms at the top of the id range
The battle GFX table (`MonsterBattleGfxTable $00:$2B9F`, 256 real slots — ids 216–255 are uniform
`$320f` placeholder padding) and the battle PALETTE table (`MonsterBattlePalettes $17:$62FD`, only
~216 slots) sit next to each other conceptually but behave oppositely for a NEW species (id 224):
- **Gfx = a same-size 2-byte table write, NO fork.** id 224's slot `$2b9f+224*2 = $2d5f` exists (it
  holds the `$320f` placeholder), so repointing it to the overflow gfx-ID (`$7e01`) is a direct edit.
- **Palette = a fork, NOT a table write.** `$62fd+224*8 = $69fd` overshoots into `PaletteColorData`,
  so there is no slot to write — the reader's add-base (`label17_41d0`) must be intercepted
  byte-neutral and a resolver returns a custom palette for id ≥ 224.

**Rule:** never assume "it's a species table, so a new species is always either a write or always a
fork." Check each table's real length against the target id independently — `slot exists` vs
`overshoots` is per-table, and it decides write-vs-fork. (The contrast with G1, where ALL 8 follower
gfx tables overshoot and every one needed an id-indexed fork, is the tell: same "new species, new
art" goal, completely different edit shape per table.)

### Re-expressing a mgbdis-misassembled data slot as `db` is byte-neutral and unlocks the edit
The `patches/bank_000.asm` copy predates the S22 re-section, so the battle gfx table reads there as
fake `ld [hl-],a`/`rrca` instructions. To repoint one entry, replace just the label-bounded span
covering it with explicit `db` (bytes copied from the ROM, one word changed). The build stays
byte-identical except the intended 2 bytes; all 23 mgbdis cross-ref labels in the region keep their
addresses because they bound the span rather than sit inside it. Verify by diffing the patched build
against the *previous* patched build — the G2 delta should be exactly: the 2-byte repoint, the
byte-neutral palette fork, the resolver in bank `$17` filler, the overflow-bank growth, and the auto
header checksum. Nothing else.

### Adding a 2nd overflow entry shifts the 1st stream's address but not its gfx-ID
Putting the battle stream at index 1 grows the bank `$7e` pointer table from 1 to 2 `dw`s, so the
follower stream (index 0) slides 2 bytes — but its gfx-ID `$7e00` still resolves, because the
resolver dereferences the pointer table (`$<bank>:$4001+index*2`), it never hardcodes the stream
address. Confirm by decoding both gfx-IDs back to their payload md5s after the rebuild.

### A write-watchpoint on the affected RAM beats grepping for an unknown mechanism (S37, damage tiles)
**Symptom**: "Where does floor-tile damage get applied?" Static search was fruitless — `cp $38`
(the known brown damage-tile id) appears 30+ times across banks, all unrelated (animation counters,
skill dispatch, misassembled data); the ground-feature list (`$D793`), the per-step encounter
handler, and the `$D7D2` NPC scan were all dead ends.
**Root cause**: detection is NOT a raw tile-id compare. The engine reads the standing tile id into
HRAM `$AA` (`$00:$1E96`) and tests its **behavior class** `$AA>>2` (`$0E` = damage, ids `$38-$3B`).
A grep for the *mechanism* can't find a routine that never names the constant you're searching for.
**Fix**: one SameBoy write-watchpoint on the party leader's current HP (`$CB11`) + a single step
onto the tile broke exactly at the HP store; the backtrace (`$01:$5E23 ← ... ← $00:$1E96`) handed
over the whole routine chain in one shot. Mechanism fully documented in minutes after hours of grep.
**Rule**: when hunting "where does X happen to Y" and the code may not name any constant you know,
set a write-watchpoint on Y and trigger X once — the break PC + backtrace is the answer. Reserve
grep for when you already know a label/constant the target code must contain. (Behavior class =
`tile_id >> 2` is the unifying trick: `$0E`=damage, `$0F`=staircase share one `$AA` lookup.)

---

## Session 39 Lesson — custom gate room + room-palette derivation

### Every BG palette has two engine-forced colours — derive only indices 0 and 2
**Symptom**: ROM palette bytes read straight from a room's pointer didn't match the
SameBoy dump for several rooms (Stable, Well), even though others (GreatTree) matched.
**Root cause**: the engine **overwrites BG colour index 1 → `$6BFF` and index 3 →
`$0000`** in every palette at runtime. Rooms whose ROM bytes already hold those values
matched by luck; rooms that don't got "corrected" on load. So only indices 0 and 2 are
real palette data.
**Fix**: read colours 0 and 2 from the room's palette block; force 1=`$6bff`, 3=`$0000`.
30/30 dumps + the gate floor then reproduced exactly (`tools/derive_room_palette.py`).
**Rule**: when derived data is right for some inputs and wrong for others, look for a
runtime normalisation that makes the wrong ones *look* right by coincidence — don't
trust a partial match. (Object palettes are a global block at `$17:$5615`; BG slots 4–7
are a shared system set; only slots 0–3 are per-room.)

### A room's palette can live on a screen other than screen 0 — scan, don't assume
**Symptom**: Starry Shrine (`$09`) "had no palette"; the Intro (`$2F`) looked
script-driven; both seemed like underivable special cases.
**Root cause**: a room's attr block is a list of screen pointers, and **screen 0 can be
`$FFFF` (empty)** with the real data on a later screen (Starry Shrine → screen 1;
Intro → screen 4). Reading only screen 0 finds nothing or the wrong block.
**Fix**: scan screens for the first whose step-0 `pal_ptr` lands in the palette region
(`$5200–$6300`); refuse only if none resolves. Both rooms then derived correctly — no
script path involved. The Intro and the Library's opening cutscene even **share a
screen** (`$5ADD`), which is why their dumps were identical; the normal Library (`$12`)
is a different palette (`$583D`) on every screen.
**Rule**: before declaring a room "script-driven / special", scan all its screens — an
empty screen 0 is normal. And a tool that can't resolve a palette must **refuse, not
guess**: a plausible-but-wrong palette is worse than an honest failure.

### User-facing room labels were DECIMAL; mapIDs are hex
**Symptom**: "Well (mt24)" derived garbage at mapID `$24`.
**Root cause**: the human's `mtNN` labels are **decimal** (Well mt24 = mapID `$18`,
Library mt18 = `$12`, boss rooms mt49–60 = `$31–$3C`). Feeding the label as hex hit the
wrong room entirely — which masqueraded as a derivation bug.
**Rule**: pin the radix of any externally-supplied index before trusting a mismatch;
a "wrong output" is often a wrong *input* in the wrong base. (`mtNN` decimal → `$NN` hex.)

### Maze "trees/dunes" are 2×2 metatiles, and need per-position palette
**Symptom**: arranging gate-tileset fragments into green/sand blobs didn't read as the
trees/dunes the user knew were in the tileset.
**Root cause**: trees/dunes are **specific 2×2 object metatiles** (`$34-$37` tree,
`$38-$3B` dune in bank `$28` step `$0D`), not free-form texture. The *same* tiles are a
green tree on pal3 or a sand dune on pal0 — palette, not tile, distinguishes them. A
pure tile-id→palette threshold rule can't express this (trees and ocean both sit on the
same side of the `$30` collision threshold yet need different palettes).
**Fix**: assign palette **per position** in the attr nibbles (`tools/build_gate_room.py`).
**Rule**: in a shared maze tileset, "what is this" is set by tile **and** palette
together; author decorative objects as metatiles with explicit per-cell palette, and
keep the custom-room palette load to slots 0–3 only (widening it clobbers the shared
system slots and corrupts monster colours).

## Session 40 Lessons — Pillar A (table-driven custom-room rendering, 2nd custom room)

### Warp screen-byte must be $00 for a single-width custom room (off-map spawn reads as "can't move")
**Symptom**: Second custom room ($6C) loads and renders fine; player can change facing but
cannot walk in **any** direction; tiles/area around the player look like garbage.
**Root cause**: the 7-byte exit's **byte-4 is the `screen_byte` that indexes the `$2DE7`
spawn-offset table** (documented in the bank `$0B` warp parser at `$0B:$45A8`), NOT a
"destination screen number". `$2DE7[idx]` is an (X,Y) metatile base for horizontally-tiled
screens: idx 0→X+0, 1→X+10, 2→X+20, 3→X+30 (idx 4-7 add Y+8). The exit carried
`screen_byte=$01` — a **stale value from when `$6C` was a wide multi-screen Castle clone**,
where `$01` was legitimate. For the 20-tile-wide gate room `$01` adds +10 metatiles →
final spawn at tile **column 35**, far outside the room in the off-map `$FF` padding. The
player is stranded off-map, so every step is blocked. (This is the exact failure the
v14-v18 lesson warns about; I carried a guessed field label and even *dismissed* the
`$01`/`$00` difference because my wrong label made it look like a harmless facing flag.)
**Fix**: `screen_byte=$00`. Player lands at metatile (7,6) = tile (15,13), inside the room.
**Rule**: (reinforces v14-v18) Decode a binary format from the code that **consumes** it
before editing data in that format — never infer a field's meaning from its struct
position. For a single-screen-width custom room, exit byte-4 must be `$00`. Verify in
SameBoy: `wWarpSpawnXLo` must compute to the intended pixel X, not +160 (= +10 metatiles).

### Night palette-swap: a cheap, powerful room variant via the per-room palette table
**Idea**: once rendering is table-driven (`CustomRoomPalPtr[mapID-$6B]`), a second *distinct*
room can be made by reusing an existing room's layout + tileset + attr and pointing only its
palette-table entry at a new 64-byte palette. `$6C` is `$6B`'s sandy island recolored to a
coherent **moonlit-night** palette (cool slate ground, navy water, dusk-teal trees) — same
layout, ~64 bytes of new data, zero new render code.
**Why it must preserve value structure**: the gate tiles' pixel→index mappings were authored
for the gate palette, so a recolor must keep **idx1 light, idx3 dark** and shift only hues,
keeping idx0/idx2 close in value — otherwise a textured floor tile renders as high-contrast
**stripes** instead of a smooth surface. A first attempt with saturated magenta/green/cyan
read as "glitchy" for exactly this reason (it broke the value relationships, and the player
was simultaneously stranded off-map by the warp bug above, compounding the "it's broken"
impression).
**Use**: day/night and biome variants (snow, volcanic, cave) of one room cost ~64 bytes each
and no new code — strong tool for campaign-room variety.
**Rule**: recolor = hue-shift inside a **preserved value structure**; derive the new palette
from the source palette, not from scratch; keep the custom-room palette load to slots 0–3.

### Renderer/tooling: custom layouts are 32-wide VRAM format, not 20-wide
**Symptom**: a standalone preview-renderer produced scrambled output — 2×2 tree/hole
metatiles split apart, objects misplaced, "coordinates all screwed up".
**Root cause**: a decompressed layout is **512 bytes = 32 columns × 16 rows** (GB BG width):
visible columns 0-19, columns 20-31 = `$FF` padding (see
`tools/tile_layout_compiler.py:pad_layout` docstring). Reading it with a 20-stride offsets
every row.
**Fix**: stride **32**, render columns 0-19. Attr is unpacked separately (nibble-packed,
`base = attr_row*32 + half*16`).
**Rule**: read a format from the tool that **produces** it before consuming its output. A
wrong coordinate model is more expensive than a wrong byte — this one silently invalidated
several rounds of "the spawn tile is walkable" reasoning during the warp-bug hunt.

### Tooling: ROM0 (bank $00) file offset = address, NOT address − $4000
**Symptom**: a byte known to be non-zero (e.g. the `$26DD[$6C]` record at ROM0 `$2A3D`) read
as zeros when dumped by a tool, sending the debug down a false path.
**Root cause**: for **ROM0 addresses (`< $4000`)** the flat file offset **equals the address**
(`$2A3D` → file `$2A3D`). The `bank*$4000 + (addr−$4000)` formula is only for banked addresses
(`≥ $4000`). Applying `addr−$4000` to a ROM0 address reads from the wrong place.
**Rule**: `file_off = addr if addr < $4000 else bank*$4000 + (addr − $4000)`. Most `$26DD`/
`$2A5D` gate tables and ROM0 helpers live below `$4000` — get this wrong and every ROM0 dump
lies to you.

---

## Session 41 Lessons — Pillar B (custom room inserted into the gate rotation + descent)

### A `call`-based fork can stay byte-neutral if the handler `pop`s the return address
**Context**: inserting a custom room into gate 1's floor rotation, the cleanest hook is the
6-byte gate-0 exclusion at `$16:$5BA9` (`ld a,[wGateID]/or a/jr z,jr_016_5bbf`). Replacing it
**in place** with `call GateDecisionFork`+3 nop keeps the byte count (6→6) so nothing in the
bank shifts — but a naive `call`/`ret` returns to *just past the call* (into the RNG gating
that the original `jr z` skipped), which re-runs the standard path and clobbers `wMapID`.
**Fix**: in the fork, the branches that must behave like the original `jr z` (`gate 0` →
maze, `gate 1` → custom) do `pop hl` to **discard the call's return address**, then `jp` to
their target. Their downstream `ret` then unwinds one frame further — to entry-5's *caller* —
exactly as the vanilla `jr z` did. The fall-through branch (other gates) just `ret`s normally
to continue into the code after the call. `HL` is dead at that point (reloaded on every
downstream path), so popping into it is safe.
**Rule**: a mid-routine `jr/jp z, X` can be converted to `call Fork`+pad **only** if the fork
discards the pushed return address (`pop`) on the paths that emulate the original jump.
Verify the target labels resolve and decode the built ROM (`call` operand + each `pop/jp`).

### `wInGateworld = 0` makes the engine treat a descent as a *fresh hub→gate entry*
**Symptom**: a custom gate room descended to the next floor correctly, but with the **slow
dissolve** (the hub→gate-entry fade) and the **BGM restarting every descent**, instead of the
maze-floor **whoosh + continuous BGM**.
**Root cause (one cause, both symptoms)**: the custom room runs with `wInGateworld = 0`
(special-room render mode). The fade-style and BGM decisions read `wInGateworld` *during the
transition window* (after the exit fires, before the room reloads), when the leaving room's
display value (`0`) is still live → "we are entering a gate from outside" → dissolve + the
gate-entry path stops the music, so `LoadNewBGMIdIntoA` (`$01:$4364`, restarts only on
`call nz, SetBGM` when the id differs) re-loads it. Maze floors keep `wInGateworld` nonzero
(`$01`) the whole time, so their descents read as in-gate floor changes → whoosh, BGM kept.
**Rule**: in-gate-vs-fresh-entry transition feel is gated on `wInGateworld` at transition
time, not on the warp flags (both maze and special-room descents set `wWarpFlag=$80`).

### Don't make a custom room a "real in-gate floor" by setting `wInGateworld` during display
**Symptom (regression)**: setting `wInGateworld=$01` while the custom room is on screen (to
get the smooth descent) **froze the game and stopped the room rendering**.
**Root cause**: `wInGateworld` is the master gate/maze selector — it gates the tileset table
(`$26DD` vs `$2A5D`), the exit checker (exit-list vs maze staircase), per-step maze handlers,
and more. Flipping it nonzero routes the custom room through **all** of those, and the ones
not intercepted go reading maze state (staircase screen `$C960`, grid buffers) the custom
room never set up. There is **no** nonzero value that avoids the maze paths (they test
`or a / jr nz`).
**Rule**: a table-driven custom room must keep `wInGateworld = 0` for the entire time it is
displayed. Anything that needs the in-gate value must be **transient**.

### Transient-flag-during-transition: flip a master flag only in the warp window, let the engine reset it
**Technique**: to get the in-gate descent feel without the freeze, set `wInGateworld=$01`
**only at the gate-flag exit transition point** (`$0B` `jr_00b_466b`/`$45F9`), gated on
`wMapID ≥ $6B`, via a byte-neutral `call CustomDescentInGate` (it also restores the
`ld hl, wGameState` it displaced). The engine's own reload flow then resets the flag (Entry 0
sets it from `wWarpFlag`, then the fork → `CustomGate1Setup` sets it back to `0`) **before the
room redraws** — so the fade/BGM read "in gate" during the transition, while the room never
*displays* in the broken in-gate state. Non-custom rooms (`wMapID < $6B`) are untouched.
**Why it works**: the symptom-causing read and the freeze-causing reads happen at *different
times* (transition window vs display/room-load). A flag that is wrong for one and right for
the other can be satisfied by toggling it across that boundary rather than holding one value.
**Rule**: when a single flag is read at two phases needing opposite values, set it transiently
in the phase that needs the exception and rely on the engine's existing reset for the other —
don't hold the exceptional value through both phases.

## Session 42 Lessons — Keystone (table-driven dispatch, $26DD ceiling lifted)

### Empty-bank-as-logic-home: dodge dense-bank fragmentation entirely
**Problem**: the three remaining hardcoded intercepts live in dense banks (ROM0, `$0B`) with
no contiguous free space — the largest genuine runs were ~9 B (`$0B`) and the only big ROM0
run was inside audio data (see next lesson). Scattering ~40 B of interdependent helpers across
6-12 B fragments with `jr`-range constraints is fragile.
**Technique**: put **all new logic + data in a previously-empty reserved bank** (here `$71`)
and reach it via `rst $10`. Each in-bank edit then collapses to a **≤10-byte byte-neutral
stub** (`ld hl,$71xx / rst $10 / ld hl,wScratch` + nops). No ROM0/`$0B` free space needed;
no shifting of dense code/audio.
**Rule**: when an edit needs more contiguous free bytes than a dense bank offers, don't
fragment — move the body to an empty bank behind `rst $10` and leave a fixed-size trampoline
in place. The far-call **far-COPY** contract (routine writes WRAM scratch, caller reads it; DE
preserved) is the reliable shape — mirror `bank_06a`/`NewSpeciesInfoCopy`, don't rely on
returning a pointer in HL.

### `push bc`/`pop bc` survives an `rst $10` round trip — use it to protect a live register
**Context**: the ROM0 collision-threshold reader holds the player's tile value in `C` across
the record lookup (`ld c,[hl]` before, `ld a,c` after). `rst $10` clobbers `BC`, so routing
that site through bank `$71` looked impossible.
**Technique**: wrap the far call as `push bc / ld hl,$7100 / rst $10 / pop bc`. `rst $10` is
stack-balanced (the whole game relies on it returning), so a value pushed before it is intact
after — `C` is preserved.
**Rule**: `rst $10` clobbers A/BC and is unreliable for HL-return, but it does **not** corrupt
the caller's stack; `push`/`pop` around it protects any register the routine would otherwise
destroy.

### The free-space scanner lies inside data regions — runs of $00/$FF can be live data
**Symptom**: `tools/find_free_space.py`-style scans reported "free" runs at ROM0 `$318E`,
`$3A83`, and an `AudioNOPBlock` — but these sit **inside decoded audio wave/song data**
(`cp $fe` = `$FE` samples, `ld bc,$0101` = `$01` samples, NOP runs = rests). Overwriting them
would corrupt sound, not reclaim space.
**Rule**: a filler-valued run is only *safe* free space if it is end-of-bank fill or
explicitly-known padding. (**S167 correction:** this lesson used to cite the `$3BC1` "unreferenced
rst $38" run as such padding — it is row 3 step 15 + row 4 of the ROM0 groove row table, read by
songs `$0C` / `$12`; see "S167 — unreferenced rst $38 inside a TABLE" below.)
Verify against labels/section boundaries before trusting a scan; in pinned data banks, a
`$00`/`$FF` byte may be meaningful. This is what pushed S42 to the empty-bank approach above.

### Recognise when a "hardcoded" thing is already O(1) — don't add a table for its own sake
**Context**: `MapIDClampForPalette` looked like a hardcoded `cp`-chain, but it already returned
`$00` for *every* mapID `≥ $6C` — only the lone `$6B→$16` case was special, and that fallback
was dead (overridden by `CustomRoomAttr`/`CustomRoomPalPtr`). Adding rooms never required
editing it.
**Rule**: before "table-ifying" an intercept, check its actual scaling. If it's already O(1),
the systematic move is to remove the one special case (here: make it uniform `$00`), not to
build a per-room table that costs scarce space for no benefit.

### Staircase tiles ($3C-$3F) are inert outside gates — safe as visible exit markers
**Context**: edge exits were invisible walk-on triggers on plain sand. The gate tileset's
PIT/staircase quad (`$3C-$3F`, behavior class `$0F`) is the natural "step here to transition"
visual.
**Why safe**: class `$0F` is auto-detected **only** by the gate-world exit handler
(`$0B:$46A7`, `$AA>>2==$0F`). In a non-gate room that handler is inactive, so a staircase tile
is purely cosmetic + walkable; the warp is still driven by the coordinate-based exit record.
**Rule**: you can place a class-`$0F` staircase on any exit metatile to mark it, as long as the
room isn't running the gate exit handler — it won't auto-trigger anything; the exit record does
the work. (Shared layouts mean the marker also appears in sibling rooms that reuse the entry;
it only warps where a record exists.)

## Session 45 Lessons — Custom skill EFFECTS (ROADMAP S2, alias framework)

Full RE + framework: see `BATTLE_SKILL_SYSTEM.md`. Shipped patched ROM (md5
`6e8b8337805d020ca6cdbf878c21f1c6`, **patched** not original) verified in-game:
Scorch = Blaze 14 dmg, Smite = 80 dmg, attacks fine.

### ⚠️ TRUST CALIBRATION — this took 9 test iterations; my confidence was often wrong
Multiple times this session I stated a fix was correct, and in-game testing
proved it broke something (enemy stat corruption, wrong targeting, no
animation). **Do not accept a "this is correct" claim about the battle engine
without a build + live test.** Items I label INFERRED in the docs are
hypotheses. The only things that are truly settled are the ones a human watched
work on hardware/emulator.

### id-range bucketing is pervasive — there is no single "current skill" variable
The engine buckets the skill id by NUMERIC RANGE in many independent places
(targeting, animation, cast message, MP, per-skill record), each with its own
`cp`-chain or 222-entry table bound, spread across banks $50/$52/$53/$58. A
net-new high id ($DE) overshoots/falls through ALL of them, so it presents wrong
everywhere at once. Fixing buckets one at a time is endless whack-a-mole.

### Alias > re-implement: make the new id masquerade as a template skill
Instead of teaching every bucket about the new id, templatize it to an existing
skill (Blaze=0) for the whole engine and peel off the real id only for the
custom effect + the name. The leverage point is the **action queue `$dcec`** —
the single source every bucket re-derives from. Templatize the queue and the
engine inherits the template for free.

### Templatize at the COMMIT, not at cast-setup — TIMING is load-bearing
Targeting is locked in at the selection readback ($50:1866), which runs BEFORE
the cast-time attacker setup ($53:943). Templatizing at 943 was too late — the
caster hit himself with no animation. Templatizing at the commit (before 1866)
fixed presentation completely. Same byte, different line = pass/fail.

### `$db4c` is re-derived FROM `$db8a` during the cast — propagation works in our favour
The record/targeting index `$db4c` is repeatedly set from `$db8a` mid-cast
($53:1433/1778/2018/5054). So templatizing the queue → `$db8a`=template →
`$db4c`=template → correct record/targeting, with no separate `$db4c` patch.

### The literal-reference "free RAM" scan LIES for base+offset arrays (cost: 3 corruptions)
I picked "0 literal references" bytes ($ddf0, $ddfe, $de36) as scratch — all
three were inside the per-combatant battle struct array ($dd80 + 26*k), accessed
via a base pointer, so the scan never saw them. Each corrupted live enemy
stats / status / damage. **A scalar `ds` gap between two NAMED vars** (we used
$db86, between $db85 and $db88) is far safer, and you MUST confirm freeness by
in-game test, not by grep. Updated `known_RAM_map.md` accordingly.
**(corrected S130 — the same trap again):** `$db86` is NOT free — `wJoinability $db85` is
the base of a per-enemy table (`$DB85 + c`), so `$db86` holds enemy 2's joinability in 2-3
enemy battles and the alias path misroutes Blaze there. The in-game test was a 1-enemy
battle. See "A 'free' scalar gap can be element 2 of a base+offset table (S130)".

### The `$db8a == 0` dispatch guard avoids needing the (unreliable) attacker index
`wBattleAttackerIdx` is repurposed during target processing, so it's wrong at
effect-dispatch time — a per-combatant stash indexed by it read the wrong slot.
The guard "use the stash only when the working id is 0 (templatized/Blaze)"
distinguishes the aliased cast from normal casts (which carry a nonzero id)
without ever needing the caster index at dispatch. Caveat: a real Blaze cast is
also id 0, so the guard has one unclosed edge (enemy casts real Blaze with a
player custom pending, enemy first) — see BATTLE_SKILL_SYSTEM.md §"Limitations".

### Tooling: a SM83 disassembler-at-address (`tools/sm83dis.py`) was essential
mgbdis renders routines that are jumped-to from data tables as raw `db`/`nop`,
so the real instructions are invisible in the .asm. `sm83dis.py <bank> <addr>
[n]` decodes live bytes at any address. Validated against SkillBlaze + the
dispatch only — spot-check exotic shapes.

## Session 48 Lessons — Skill-ID bucketing audit (S2d foundation, RE)

### Classify the id-reads before counting them — a huge surface can be mostly inert
**Symptom:** the working skill id `$db8a` is read at 254 sites across 9 banks (148 in
enemy AI alone). That looks like "endless whack-a-mole" (S45's words) and is why S45
aliased instead of de-aliasing.
**Root cause:** raw counts conflate kinds of reads. 204 of the 254 are *equality* checks
against specific skill ids, and the highest value compared is `$C5`.
**Fix:** a custom id (`≥ $DE`) matches none of them, so all 204 are auto-safe; the real
surface is the handful of fixed-size *table indexers* + a few range gates.
**Rule:** before concluding a bucketing surface is intractable, classify each read
(equality vs range vs table-index). An equality check against a value below the new id
is inert by construction — assert the max-equality invariant and move on.

### A dramatic-looking gate can be a symptom, not the root cause — trace the hot path
**Symptom:** I first flagged `$54:$535F` (which zeroes the record index for ids `≥ $d6`)
as the "critical divert" that breaks custom-skill magnitude.
**Root cause:** `$535F` is only ONE of four record readers, and a minor one. The MAIN
magnitude path is `$52:$66D6` → record reader entry 1, which *indexes the record table by
the id* and overshoots. SameBoy proved it: casting Scorching hit `$66D9`; `$535F` never
fired for Scorch/Zap/IceStorm.
**Fix:** the keystone is the shared record-table indexer fork, not the `$535F` special-case;
`$535F` can be deferred.
**Rule:** when a gate looks load-bearing, confirm it's actually on the live path (hardware
breakpoint) before designing around it. The root cause is usually the boring shared indexer.

### Verify a command's dispatch path before using it as a probe (RUN ≠ menu Flee)
**Symptom:** a breakpoint on skill `$DB`'s handler (`$52:$4E3A`) never fired when the user
chose Flee/Run from the battle menu.
**Root cause:** the menu Flee is a top-level battle command; skill id `$DB` "RUN" is a
separate skill-system entry, reached only when the skill machinery needs a flee effect.
**Fix:** don't use menu Flee to probe skill-id dispatch; high-id function dispatch is
already proven by the shipped S45 patch (Scorch `$DE`/Smite `$DF`).
**Rule:** a name match in a table (skill `$DB` = "RUN") does not mean the obvious UI action
routes through it. Trace the dispatch before spending a hardware breakpoint on it.

### Prove a fork is byte-neutrally *implementable*, not just *enumerated*
**Symptom:** enumerating the fork points doesn't tell you they can be built without inserting
bytes (the iron rule).
**Fix:** for the keystone, the 3 indexer sites are identical 5-byte windows
(`21 13 40 09 09`); checked there are no interior branch-targets; confirmed bank `$54` has
~10550 free in-bank bytes; then RGBDS-assembled a `call Fork`+nop+nop trampoline and
byte-executed it (mini SM83 interp) to show normal ids stay vanilla-identical and custom
ids index a high table.
**Rule:** a foundation session that gates an authoring session should end by proving the
fork *assembles 5-for-5 and behaves*, not just by listing addresses. Cheap, zero ROM risk,
and it catches "the window isn't replaceable" before the patch session discovers it the hard way.

---

## S49 (2026-06-29) — custom-skill PRESENTATION, end to end

### Missing presentation is empty DATA, not broken code
**Symptom:** custom skill `$E0` dealt damage + showed result text but had no
announcement, no animation, no hit-flash, no cast sound.
**Root cause:** every presentation layer reads a *per-skill data slot* indexed by
skill id, and `$E0`'s slots were empty/sentinel or overshot: announce
`AnnounceTemplateTable[$E0]=$FF` (silent), and the `$5f` anim-command tables
(`$56ed`/`$57d5`) overshoot past their valid range for `$E0` → garbage command →
the script never finishes → `$52:$6c4d` spins on `$da82` (hang).
**Fix:** fill the announce slot; for animation, fork the skill-id reads to a proxy
(below).
**Rule:** when a custom id is silent/invisible/hangs, look for an empty or
overshot per-skill table slot before suspecting logic. The engine is data-driven.

### Full-proxy the skill id; don't "trigger" a custom animation
**Symptom:** an earlier naive attempt to *trigger* `$E0`'s animation hung; `$E0`
has no script.
**Root cause:** the script VM keys off the skill id only at *selection* time
(bank `$5f`, 12 reads of `$db8a`); the renderers (`$5c`/`$5d`/`$5e`) read the id
**zero** times — they consume the `$da81` command stream. So a half-substituted id
desyncs and hangs.
**Fix:** `GetPresentId` — identity for stock ids, a per-skill PROXY id for custom
ids — forked into ALL 12 `$5f` reads (byte-neutral `ld a,[$db8a]`→`call`). The
custom skill then plays a real skill's *entire* script to completion. Flash + SFX
ride along because they are commands inside that script.
**Rule:** to borrow a behavior keyed by an id, repoint the id at every selection
read consistently — partial substitution is worse than none. Verify the diff is
confined to exactly the intended sites + free-space routine before trusting it.

### Re-disassembling a misdisassembled data table: clean form in patches/, label in disassembly/
**Symptom:** a per-skill data table (`$58:$5806`) is disassembled as fake code
(`inc hl`/`rst $38`/…); a one-byte data edit looked like poking a magic byte into
opcodes.
**Fix:** the clean labeled `db` table lives in `patches/bank_058.asm` (byte-identical
to the original except the one intended slot — verified by diffing the built bank);
`disassembly/` gets only a label-pointer comment (zero byte impact, integrity stays
`1ca6579…`).
**Rule:** representation fixes that change how bytes are *expressed* (code→data) are
functional changes → they belong in `patches/`; `disassembly/` gets a comment that
points at the clean form. Never "improve" `disassembly/` past labels/comments.

## Session 50 (S2e) Lesson — sequencing a note-then-hit custom skill (Tame)

**Symptom**: Tame's recruitment heart and its "takes X damage" sound/message played at the same
time; the enemy never blinked. Several "obvious" fixes did nothing.

**Root cause (a chain of wrong assumptions, each settled only by an emulator test)**:
1. The heart (note) and the hit-flash are BOTH layer-2 animation commands (`$56ed`→`$da81`),
   one slot per presentation → they cannot co-exist. A proxy "split" (anim on one id, flash on
   another) fails because the note IS the layer-2 command, not a layer-1 sprite.
2. Swapping the descriptor `$a8`→`$a0` changed nothing — both are bit6-clear, same state-machine
   path. The descriptor byte was never the timing lever.
3. The real timing lever is `$53:$5b07`: only ids `$84`–`$87` WAIT for the animation done-flag
   `$da82` before the message. But gating Tame on `$da82` STILL didn't separate them — the
   note's done-flag fires before the note visually finishes.

**Fix**: a FIXED FRAME DELAY in the effect state machine (fork `$5b07`→`TameGateHook`, counter
`wTameDelay`) holds the message N frames so the heart plays first; suppress the early damage
sound (`$5501`/`$5502` at `$5add`/`$5afa`) and re-fire it near the text. Damage `ATK/2`→`ATK/4`
(ATK/2 equalled a normal hit). Full detail: BATTLE_SKILL_SYSTEM §11.7 + §13.5.

**Rule**: For battle-presentation timing, the lever is the effect state machine's per-id
animation-wait gate (`$53:$5b07`) plus a frame counter — NOT the descriptor byte and NOT the
animation done-flag (it can fire before the sprite visually finishes). Two visually distinct
animations on one hit need two beats or a delay, never one presentation. Verify every
presentation hypothesis on the emulator — static reading of this control flow was wrong 4+ times
in one session (see the §11 warning banner).

**Still open**: the per-enemy-sprite blink (normal-ATK style) — not `wBGPalette` (whole screen),
not OBP-only; likely an OAM visibility toggle of the enemy sprite, not yet found. Deferred
(BATTLE_SKILL_SYSTEM §11.7).

## Session 51 — `make clean` violation #2 (see the CANONICAL entry above) + new hazards

1. **`make clean`: see the canonical "Never run `make clean`" entry earlier in
   this file** — S51 was the SECOND violation of that four-doc rule, and the
   session then falsely claimed the rule didn't pre-exist. Grep the docs before
   asserting what the docs say. The hazard is now structurally removed
   (Makefile fixed; gfx/README.md added; 17/18 .2bpp measured non-regenerable).
2. **Never `git checkout -- disassembly/` (or any broad path) mid-session.** It
   restores EVERYTHING under the path, silently reverting the session's
   uncommitted label/comment work (it undid the S51 rename once). Recover
   single files surgically (`git show HEAD:path > path`) and re-apply edits, or
   check `git status` first and checkout only the files you mean.
3. **Probe-build re-section works and is now a reusable pattern** —
   `tools/resection_skill_tables.py` (after `resection_library_tables.py`):
   zero-size `Lprobe_N:` labels before every code line, one build, read real
   line addresses from `game.sym`. Two traps it now handles: (a) a pre-existing
   bare `Label:` line above the splice must be absorbed or you emit a duplicate
   label; (b) fake-decode artifact labels inside the region that are referenced
   by OTHER fake-decoded regions must be kept at their exact byte offsets
   (splitting a `db` row), not deleted — bank `$06` had two (`DispMapS_566b`,
   `label6_6034`). An "entry-point-looking" name inside a proven data table is
   not evidence of code: check what the referencing site actually is.

## Session 52 (Stage 2) Lessons — evolve chain, three forks, and the blink hunt

**1. Verify the RENDER LAYER before designing a visual effect.** Three blink fixes in a row
targeted layers the battle enemy doesn't use (OBP0/1 — it isn't OBJ; whole-BGP — that's the
PLAYER-hit flash; `$ffc3` — that's the PLAYER-hit shake). One static check would have
prevented all three: `LoadBtl_7627` writes the enemy to the BG map. When an effect "does
nothing", suspect the layer, not the values.

**2. SameBoy `watch $a-$b` is SUBTRACTION, not a range.** `watch $c000-$c03f` silently set
one watchpoint at `$ffc1` (= $c000-$c03f as arithmetic). Give users single-address watch
lists. Also: buffers rewritten every frame (shadow OAM) are unusable watch targets — anchor
on a value that changes once (e.g. enemy HP `$dbab`) or a stable VRAM cell (the `$9929`
tilemap watch cracked the blink in one run: value alternates `$14`⇄`$e0`, backtrace names
the writer).

**3. rgbasm reports section overflow at the FIRST excess byte** ("reached 0x4001"), not the
total. Don't "fix one byte" and rebuild — count the bytes you appended.

**4. Loop-bound splices extend vanilla scanners cheaply.** The natural-learn loop's
`ld a,c / cp $da` (3 bytes) → `call LearnLoopFork` lets the SAME loop walk a custom table —
no engine duplication, vanilla semantics (incl. the code-1 UPGRADE/replace path) for free.
Pattern generalizes: any `cp BOUND / jp nz,LOOP` is a fork point.

**5. "256-wide" tables may physically END early.** The announce table's byte for id `$E2`
is the first OPCODE of `Jump_058_58e8`. Editing "the table" would corrupt code — check
what the bytes AT your target index actually are before writing (a lookup fork is the fix).

**6. `ld hl,$0bXX` constants can be mgbdis-mislabeled as ROM0 labels.** `$0b03` (a text
(mode,idx) pair) rendered as `ld hl, DispatchAboveE2`. When a "label load" makes no sense
as an address, decode it as data.

## Session 53 Lessons — project compiler (headless editor backend)

Full reference: PROJECT_COMPILER.md (schema, pipeline, regions, pinning).

### The room-entry script has TWO trigger paths with DIFFERENT map-type sources
**Symptom (resolves the S11 mystery)**: the room-entry script (index 0) "runs on
scroll and post-battle reload but not dependably at initial room entry" — S11
recorded the behavior; the mechanism was never traced.
**Root cause (grep-verified S53, engine untouched)**: two independent trigger
sites set `wScriptMapType` differently. The scroll/reload path (bank `$06`
`$66e3`) stores **raw `wMapID`** → dispatch ≥`$40` → `GateAwareDispatch` →
`CustomScriptRead` — this is what reaches bank-`$60` scripts. The initial-entry
path (bank `$01` `$4C3E`) stores **`call MapIDClampForPalette`**, which post-S42
returns `$00` for ALL custom rooms → bank `$0C` → **Castle's script 0** runs at
initial entry of every custom room (benign: its actions are flag/var-guarded).
The inline comment "`$16` for custom rooms" at that site is stale (pre-S42).
**Rule**: "script 0 timing is unreliable" is really "two paths, two map-type
sources". Anything that must run at initial entry cannot live in the custom
room-entry script; per-step ASM (the S11 pattern) remains the correct home.
When a clamp helper changes (S42 made it uniform `$00`), re-audit every CALLER
for semantic drift — the comment at a call site is not the behavior.

### A latent table overshoot only surfaces when data becomes code-generated
**Symptom**: `CustomScriptMasterTable` had 3 entries; rooms extend to index 5
(`$70`). On the scroll path a high room indexes past the table into following
data and executes a garbage "script". Never fired in play ONLY because `$6E/$6F`
are unreachable and `$70` is single-screen (cannot scroll).
**Fix (compiler, built S53, NOT yet user-tested)**: default emit = full-width
master table + shared `CustomScriptNoop_PtrTable → dw $FFFF` (+10 bytes);
`build.compat.master_table_rooms` reproduces the legacy narrow bytes for the
byte-identity regression and WARNS at compile time.
**Rule**: when acceptance is byte-identity to a proven artifact, inherited
defects must be reproduced — make each one an EXPLICIT, warned compat switch,
ship the fix as the default, and prove the fix build's delta is exactly the
intended bytes (here: bank `$60` `$4010–$45B8` + header checksums, nothing
else). "Byte-identical" and "fixed" are two builds, not one argument.

### Verify opcode param counts against the HANDLER, even when a tool asserts them
**Symptom**: `tools/compile_script.py` declares `set_bgm` (`$41`) with 2 params;
the proven hand-authored script passes ONE and works.
**Root cause**: the handler (`$04:$669D`) advances the script counter once and
consumes one word (`ld a, c / call SetBGM`). The tool's table is wrong — the
same failure class as the wrong comments of S2/S3 (`$E7`, `$04`, `$0E`), now in
a TOOL's data table, which reads as more authoritative than a comment.
**Rule**: a tool's opcode table is a claim, not a verification. Before encoding
an opcode in a new emitter, read the handler (the bank_004 per-opcode reference
block + code). Log tool-table defects where the next session will look
(TOOLS_AND_DATA row + owning doc) instead of silently diverging — and don't
"fix" the tool without re-testing its decompiler twin's round-trip.

## Session 54 Lessons — WRAM collision root cause (egg-give room corruption)

### "No literal refs" is NOT "unclaimed WRAM" — indexed arrays are invisible to grep
**Symptom**: `$FF29` (AddMonster) egg give in custom room `$6B` → bottom exit
dead + crash on scroll-up. Pre-existing across builds; only on a full save.
**Root cause**: the party/storage monster array is accessed EXCLUSIVELY through
`GetMonsterDataPtr` (`HL = field + slot×$95`, 20 slots) so it spans
**`$CAC1-$D664` with zero literal `$D3xx/$D4xx` refs**. The Phase-0 grep audit
therefore declared `$D378-$D477` "unclaimed", and ALL custom WRAM was placed
inside monster slots 14-16. The give writes a 149-byte record into the first
empty slot: for slot 16 that lands SkyDragon's 27 resistance bytes on
`$D479-$D493` = the live step counters + `wRoomRecScratch` → garbage step-entry
pointer (dead exit) + garbage tileset/collision record read on the next screen
load (crash). Party+farm+eggs share the one 20-slot limit (user-confirmed), so
"how full is the save" is the trigger variable — which is why it "used to work"
on early saves and why party size changes don't help.
**The reverse direction is the silent killer**: `CopyCustomRoomRecord` rewrites
`wRoomRecScratch` on EVERY room transition (since S42), and custom-room
NPC/exit buffer copies spray `$D379-$D477` — stored monsters #15-17 get
corrupted by NORMAL PLAY, and saving persists it.
**This is the THIRD instance of the class**: `$D95E` (MedalMan collision) and
`$D9A0-$D9A2` (inside `wEventFlags`) were the first two — both "fixed" by
moving to `$D478+`, i.e. deeper into the same unaudited hole.
**Rule**: never claim WRAM is free from literal-grep evidence. Free-space
claims need POSITIVE evidence covering all three access classes: literal refs,
indexed arrays (base + index×stride helpers like `GetMonsterDataPtr` /
`Mul8x8To16` users), and pointer-walked buffers (literal base + loop, e.g.
library seen-bits `$CA94-$CAB1` scanned to bit `$EF`). `tools/audit_wram.py`
now encodes this; its gaps are reported as "UNVETTED", never "free", and its
`--selftest` pins the detection of this exact collision.

### A "mixed up the gates" report can hide a refutable suspect — kill suspects statically before designing probes
The S53 anomaly (a) ("Pillar B $6D absent in Gate of Villager") dissolved as a
user misread, but its recorded suspect ("story-step-dependent hub exit data")
was ALSO statically false: room `$24`'s four step variants carry byte-identical
exits (pedestal (2,2) → dest 1 / gate_flag 1 in every step; steps only toggle
the sprite-77 pedestal objects). Ten minutes of `map_table.json` reading
removed both a phantom bug and a phantom mechanism.
**Rule**: before handing the user a runtime probe, spend the grep/extract pass
that could make the probe unnecessary — and when an anomaly is closed as
user-error, still check whether its written-down suspect would have survived;
delete it from the docs if not, or it will be chased again.

### Per-frame-refreshed state masks its own corruption — probe the non-refreshed neighbors
**Symptom (S54 probe)**: after the corrupting give, `wRoomRecScratch` read back
byte-identical to its pre-give value, which could be misread as "the scratch
was never hit". It WAS hit — the ROM0 collision-threshold reader re-populates
it via bank $71 entry 0 on essentially every movement frame, so any corruption
self-heals before a human can `examine` it. The step counters have no
refresher and held the garbage (`$D478=$c8`, `$D479=$22`), which is why they —
not the scratch — are the persistent crash vector. Same pattern: the
NPC/exit buffers self-heal per read (re-copied by every
CustomReadInteract/CustomExitCheck call), so a slot-14/15 give is transient
while a slot-16 give is persistent.
**Rule**: when probing for memory corruption, know each variable's refresh
cadence first; an unchanged read of frequently-rewritten state proves nothing.
Probe the neighbors that nothing rewrites. And when relocating such state,
verify the NEW addresses for both the refreshed and non-refreshed vars — the
self-heal will hide a botched move of the refreshed ones.

## Session 55 Lessons — WRAM relocation vetting (why the gap list lied)

### A "gap" below a decompression destination is the buffer, not free space
**Symptom**: audit_wram's two largest relocation candidates ($C20D-$C2C2 182 B,
$C42B-$C4C3 153 B) had zero real literal refs and looked placeable.
**Root cause**: both sit inside STAGING BUFFERS whose writes are invisible to
literal-ref scanning: $C200 is the attr decompression destination (the stream
HEADER declares the write length — every attr stream in the ROM declares 256),
and $C300-$C4FF is a 512-byte screen staging unit (proven by a bank $06 bulk
copy `$C500→$C300 ×$0200`, and by the save routine copying both blocks to SRAM
whole). Ten more "gaps" sat inside the $C500 battle tile buffer the tool's
curated list lacked.
**Fix**: curated arrays added (attr staging, screen staging ×$200, battle tile
buffer, audio channels, battle stat tables); wram_usage.json regenerated
(51→34 gaps).
**Rule**: before trusting any WRAM gap, find the nearest decompression/copy
DESTINATION below it and bound that buffer from its own evidence (declared
declen in the stream header, bulk-copy length, save-block length). A gap's
edges as drawn by junk literals mean nothing.

### Read the loop bound, not the doc label — the "battle struct array" was the audio engine
**Symptom**: known_RAM_map called $DD80-$DE4F an "(INFERRED) per-combatant
battle struct array, ~8 slots", making all of $DExx battle territory.
**Root cause**: the inference came from observed stride-26 bases. The actual
init loop (`ClearAudioChannels`, bank $00) reads `ld hl,$dd80 / ld b,$06` —
SIX channels × 26 B = $DD80-$DE1B, with audio scalars enumerating to $DE2B.
It's the sound engine. (S45's "battle corruption" when poking $DDF0/$DDFE was
audio channel bytes.)
**Rule**: when an array's extent matters, find its INIT/CLEAR loop and read
the bound register — a `ld b,$06` beats any inferred "~8 slots". Corollary
proven same session: the sleep pool's extent came free from SRAM save-map
arithmetic ($BCC8−$B124 = $BA4 = exactly 20×$95).

### Big feature ≠ big WRAM — measure exclusivity before proposing a sacrifice
**Symptom**: debug mode (a whole wGameMode dispatch family: banks $55/$56/$59)
looked like a sacrificial WRAM donor for the romhack.
**Root cause**: debug menus DRIVE the real engine (real anim vars, real audio,
real game state) and borrow shared menu scratch. A full cross-bank exclusivity
scan found ~10 exclusive bytes.
**Rule**: to cost a feature-sacrifice, compute the set of addresses referenced
ONLY by that feature's banks — in a codebase this shared, expect near-zero.
The scarce resource is runtime-mutable memory, and vanilla already shares it
aggressively; the real donors are ARRAYS with negotiable bounds (monster
slots, counter pools), not features.


### Vetted-unclaimed is NOT initialized — relocation must audit init AND restore paths
**Symptom (S55, user hardware test)**: after relocating custom state
$D478->$DE74, hard crash ON ENTRY to room $6B (previously the crash was on a
give); and loading a save made inside the room crashed on the first scroll.
**Root cause**: the vetting proved nobody CLAIMS $DE74-$DEDD — which also
means nobody INITIALIZES it. The old location was defined entirely by
accident of address: inside the boot clear (ClearAllWRAM zeroes only
$C000-$DDFF — it stops short of the stack zone) AND inside the SRAM save
image ($C8EA-$D9E9, so new-game init zeroed it and load restored it). The new
location had neither: SameBoy/hardware randomize WRAM at power-on -> garbage
step counter -> garbage step-entry pointer -> entry crash (the S53 crash
mechanism, resurrected by the fix that was supposed to bury it). And
wCustomRoomFlag, silently load-bearing on save-image restoration, read $00
after loading in-room -> bank $0B readers took the vanilla path for a custom
mapID -> garbage walk on scroll.
**Fix**: ClearAllWRAM $1E00->$1EE0 (same-size operand edit; single call site,
early boot); flag DERIVED from wMapID every movement frame at
CopyCustomRoomRecord head (template re-pinned per PROJECT_COMPILER §5,
TEMPLATE_SIZE 0x71: 103->116). Counters after load-in-room legitimately read
step 0 (transient semantics, documented).
**Rule**: when moving ANY WRAM, audit three things, not one: (1) who claims
the destination, (2) who INITIALIZES the source region today (boot clears,
save-image init, implicit zeroing) and whether the destination inherits any
of it, (3) who RESTORES the source on load and what breaks when restoration
stops. A variable can be load-bearing through pure address accident.

### One variable per test ROM
**Symptom (S55)**: the first S55 test ROM shipped the relocation ON TOP OF
the S53 master-table fix — which itself had never been user-tested (the S53
user loop ran the compat config). Two untested changes, one crash report.
**Rule**: a test ROM tests ONE change against the last USER-TESTED
configuration. Check PROJECT_STATE for which config the user actually ran —
"built SN, NOT yet user-tested" in the docs means it does not count as a
baseline. Deliver the isolating build first; stack configs only after each
passes alone.

## Session 56 Lessons — CF1 boundary RE (the access map)

### Never record a count without its method — "44 walkers" cost an hour to re-derive
**Symptom**: S55 recorded "44 read-walkers" as the size of the proxy problem;
no list, no method. S56 had to reverse the number before it could do the
actual work (it is the count of `ld [$cac0], a` sites — the slot-select
writer sites, one per access path).
**Rule**: any quantified claim in the docs carries its generator: the grep
pattern, the tool, or the enumeration itself. A bare count is a puzzle for
the next session, not a fact.

### Classify the selection funnel, not the readers
**Symptom**: 326 GetMonsterDataPtr call sites looked like the classification
universe. Nearly all take their slot from `[$CAC0]`; classifying the 44
writer sites (+ the register/stride loops that bypass $CAC0) classified
everything in one pass.
**Rule**: for base+index×stride structures, find where the INDEX is chosen
before enumerating where the pointer is used. The writers of the index
variable are the access map; the readers are fan-out.

### An index helper that masks its argument defines a LARGER address space than the array
**Symptom**: GetMonsterDataPtr does `and $7F` — indices $14/$15 are valid and
vanilla USES them ($D665/$D6FA staging pseudo-slots for breeding parents,
trade transit, menu scratch). known_RAM_map's "20 slots, end $D664" was true
for the logical array and still hid 298 live bytes from the audit.
**Rule**: when documenting an indexed structure, state the ADDRESSABLE
extent implied by the helper's mask/bounds, then enumerate which indices are
actually used and by whom. audit_wram now carries the staging slots as their
own curated entry ($D665-$D78E pinned in its selftest).

## Session 57 Lessons — CF2 (pending farm exp + drain)

### "Safe flag ranges" from script analysis alone are NOT safe — audit engine literals too
**Symptom**: CF2 needed 3 persistent bytes; EVENT_FLAGS' "broader safe ranges"
offered $01E0-$023F, and the first pick ($D9E0-$D9E2, flags $0228-$023F)
looked ideal — until a routine literal-grep found live engine refs in banks
$01/$04/$12, and all_scripts.json showed $D9E0/$D9E2 script-referenced. The
compiler's `FLAG_SAFE_RANGES` carried the same lie, so the flag ALLOCATOR
could have written onto live engine variables the first time a project
declared enough flags.
**Root cause**: the flag analysis enumerated flags used BY SCRIPTS (via the
flag opcodes) and WriteRAM collisions; it never checked whether the engine
names the underlying BYTES directly. Same failure class as the S54 "no
literal refs ≠ unclaimed", inverted: here the claim was derived from one
access class (script flag ops) while another (engine literals) was live.
**Fix**: per-byte audit of every byte in every claimed range (engine literal
grep across disassembly/ + patches/, plus all_scripts.json full-text). Truly
clean: $D9C6-$D9C7 + $D9D7-$D9D8 (+$D9C8-$D9CA, taken by wPendingFarmExp).
EVENT_FLAGS rewritten in place; FLAG_SAFE_RANGES corrected; DOC_AUDIT row.
**Rule**: a WRAM byte is only allocatable when EVERY access class is clean:
literal refs (disassembly AND patches), script references (all_scripts.json),
indexed-array coverage, and pointer-walked buffers. A "safe range" claim in a
doc names its evidence classes or it is a hypothesis.

### Persistence requirements come from the GAME's save model, not the variable's lifetime
**Symptom**: the obvious home for a "transient" accumulator was the vetted
$DE89+ block (outside the save image) — pending exp only lives between a
battle and the next town visit, so transient "felt" right.
**Root cause**: DWM1 allows saving INSIDE gates (small save rooms — FAQ
line ~560), so "between battle and town" can span a save+reload. A transient
accumulator silently loses a run's farm exp on every in-gate save+reload.
**Fix**: put the accumulator INSIDE the save image ($D9C8-$D9CA) — save/load
then carries it for free, no extra hooks, and pre-CF2 saves migrate as 0
(bytes were never written). The alternative (drain-before-save hook) costs a
second engine hook and still misses force-save paths.
**Rule**: before classifying custom state transient vs persistent, enumerate
the save points the PLAYER can reach while the state is nonzero (the FAQ is
the fastest source). If any exist, the state goes in the save image or every
save site needs a hook.

### Zero the INPUT of a vanilla loop instead of patching the loop
**Technique (CF2's core trick)**: the exp walker reads the farm share from
HRAM $DB-$DD, computed once at the walker head. Zeroing that input (and
banking the real value elsewhere) made the walker's farm branch AND the
downstream all-20 level scan farm-inert with ZERO edits to either loop —
one same-size 14-byte window instead of surgery on branch logic, and party
behavior stays byte-identical by construction.
**Rule**: when a vanilla loop must stop affecting a subset, look for a
loop-invariant input that is zero-neutral for that subset (share=0 → adds 0 →
downstream scans see no change). Patching the head beats patching the body.

## Session 58 Lessons — CF3 party-first sort (v1 defect + phantom investigation)

### A doc's description of a WRAM cell is its role in ONE flow, not its contract
**Symptom (S58 v1)**: the sort exchange-fixed `$CA40` across record swaps,
justified by MONSTER_DATA's (accurate) S56 note "`$CA40` = offspring
first-empty slot persist". Reading the farm UI during the phantom-monster
investigation showed `$CA40` is ALSO the drop/pick flow's live candidate
register (written per selection at `$0A:~$5CC4` with `$CAC0`/`$C908`;
consumed by `SetFldA_6ad5` + the direct-pick list append) — so the fixup
rewrote UI state behind the flow's back, feeding paths that force-mark
in-use flags with NO validity guard.
**Rule**: before writing to any engine WRAM cell from custom code, enumerate
ALL its writers and readers (grep, not docs) — a doc names the roles a past
session needed, not the cell's full contract. Selection registers
(`$CAC0`, `$CA40`, `$C908`, cursor caches) are written fresh by each flow
and must never be "helpfully" remapped.

### Straight-line audits cannot clear state machines
**Symptom (S58)**: "no caller consumes the `$C0D8` map after canonicalize"
was concluded from a 20-line scan below each call site. Menu state machines
resume in a LATER FRAME, far beyond any static window — the farm UI reads
`$C0D8` display lists across canonicalize boundaries as a matter of course
(vanilla survives because it rebuilds and because vanilla's leftover map is
self-consistent where the sort's is stale-by-one-permutation).
**Rule**: an "unconsumed after X" claim needs the consumer TYPE stated:
straight-line callers (static scan suffices) vs state machines / interrupt
readers (need flow tracing or a runtime watchpoint). Say which one was
checked.

### Unreproducible corruption: date the fossils before hunting the ghost
**Symptom (S58)**: phantom farm monsters (garbage species, 0 HP/MP, paired
junk names, level 1→cap spread) first appeared only in an old save; every
clean-save reproduction attempt failed — until the user found the trigger
(enter/exit a custom room), and the byte trace closed it: the NPC/exit
buffer copies spray monster slot 15/16 IN-USE FLAG bytes ($D37C = NPC
buffer byte 3, $D411 = exit buffer byte 24 — a documented-but-incomplete
S55 hazard: the <=14 rule protects occupied slots, not empty ones), and the
next canonicalize mints the spray into real farm records. CF2's drain then
leveled the old save's fossils into that 1→cap spread (0 HP because
level-ups don't heal). The NEW patch (the sort) was blamed first and was
innocent.
**Rule**: when corruption appears only in an old save, the first split is
Test 0 = same save on the PREVIOUS build, and the first suspects are prior
bug classes archived in the docs — not the newest patch. Keep the corrupt
save as evidence; record hypotheses as hypotheses until a repro + byte
trace closes them — a user-found reproduction beats any amount of static
theorizing.

## Session 59 Lessons — Phase 0 close-out (verifier check 5; skills.json retired)

### A table with no terminator is bounded by the next thing in the bank — read that, not a round number

**Symptom**: `extracted/skills.json` carried 34 junk records (ids 222–255):
blank names, "handler addresses" like `$FFCD` / `$CD5B` / `$E7CD`. Three
generators consumed the file and emitted them as table entries with blank
comments.

**Root cause**: `dump_skills.py` read the skill function table as **256**
entries because 256 is the size of a byte's id space — a plausible round
number, never verified. The table is **222** entries (ids `$00..$DD`,
`$52:$4011..$41CC`, 444 B). It has no terminator; its bound is simply where
the next thing starts — `SkillBlaze` @ `$52:$41CD`. The 34 phantom entries
were 68 bytes of that handler's CODE decoded as little-endian pointers. The
tell was in the data all along: `$CD` is the `call` opcode, so `call $5BFF`
(`CD FF 5B`) surfaces as the "pointer" `$FFCD`.

**Fix**: ported the three real readers to `skill_records.json` (which stops
correctly at 221), fixed `gen_skill_table_db.py` to emit 222, deleted
`skills.json`, and made `dump_skills.py` an inert tombstone that exits
non-zero rather than silently recreating the retired file.

**Rule**: when a table's length is a suspiciously round number (256, 128,
100), treat it as unverified until you find the byte that ends the table.
For an unterminated table that means locating the next label/handler and
proving adjacency — `table_start + n*stride == next_symbol` is the proof.
Corollary: garbage decodes are evidence, not noise. Pointer values dense in
`$CD`/`$C9`/`$21` are opcodes wearing a pointer's clothes, and they tell you
you have run off the end.

### The doc naming a stale dependency can be the one that is stale

**Symptom**: ROADMAP and PROJECT_STATE both said `skills.json` was "still read
by `gen_name_tables_db.py`" — the item's entire scope.

**Root cause**: exactly backwards. `gen_name_tables_db.py` declared
`SKILLS_PATH` and **never opened it** (a dead constant, one occurrence). The
three tools that *did* read it — `gen_skill_table_db.py`,
`gen_enemy_stats_db.py`, `gen_monster_db.py` — went unmentioned in both docs.
A one-line grep for the *reads* rather than the *name* would have caught it at
any point. The same row also miscounted the junk entries as 33 (it is 34:
256 − 222).

**Rule**: a roadmap item's stated scope is a claim like any other — grep it
before costing the work. Verify a dependency by its **use** (`open(`, the
call site), never by the presence of a path constant or an import; declaring
a path is not reading a file. Rule of thumb: if a doc names exactly one
consumer, count them yourself — the count is cheap and the doc's is stale.


## S60 — CF3: dispatcher contracts, split-tier persistence, and the vanilla oracle

**`rst $10` clobbers BC — validate dispatcher contracts by execution, not by
reading.** The cross-bank dispatcher preserves DE only; its `RST_20` tail
(`ld bc,$4001`) destroys BC, and A/HL/flags go with it. Forty-eight walker
patches initially assumed BC survived; every live loop counter died. The
interpreter battery caught it pre-ship because it EXECUTED the emitted bytes.
**Rule**: a helper's register contract is a claim about machine behavior —
prove it by running the real bytes (a 200-line interpreter suffices), not by
reading the helper's happy path. Corollary: `ld hl,$NNNN` costs 3 bytes where
`ld h,$NN / ld l,$NN` costs 4 — the freed byte funded the `push bc/pop bc`
everywhere.

**Split-tier storage must have a uniform persistence policy.** Moving the
farm to live SRAM while the party stayed save-time-lazy WRAM worked until an
operation SWAPPED records across the boundary: the SRAM half committed
instantly, the WRAM half waited for a save, and reload-without-save
duplicated one record and destroyed the other. The fix made the whole roster
one tier (eager: checksum exclusion + canonicalize-time mirror). **Rule**:
when state spans storage tiers with different commit semantics, any operation
that MOVES data across the boundary is a distributed transaction — either
make the tiers' policies uniform for that data, or never let records cross.

**Differential simulation against the vanilla oracle ends speculation.**
Three sessions of hypothesis-grinding about the sleep flow's semantics were
settled in minutes by loading the ORIGINAL ROM into the interpreter next to
the patched one, feeding both identical synthetic states, and diffing
outcomes. The oracle also decoded the flag convention ($02=party-protected)
that no amount of code-reading had pinned down. **Rule**: when a mod must
preserve behavior, the original binary is an executable specification — diff
against it instead of arguing with yourself. And when synthetic states all
pass but the field bug persists, STOP GUESSING STATES and get the user's real
save file; two fingerprints from it (checksum format, record hashes) solved
what a day of simulation could not.

**A save's checksum format fingerprints the build that wrote it.** The
"third field bug" dissolved when the user's saves showed v1-formula stored
checksums — proof they were running the recalled first build, since v2 stamps
its own formula on every save. **Rule**: give every save-format revision a
distinguishable stored signature; it turns "which binary touched this file?"
from an interrogation into an arithmetic check.

**Save states do not survive storage-architecture migrations.** An emulator
state snapshots WRAM+SRAM atomically UNDER ONE BUILD'S LAYOUT. Loading a
pre-migration state under the post-migration build splices two timelines
(state WRAM has the old layout; new code reads the moved region from the
state's older SRAM) — no code can reconcile it, and the symptom masquerades
perfectly as data corruption. **Rule**: when a mod moves persistent state
between memory tiers, declare old save STATES (not saves — those migrate)
invalid across the boundary, loudly, in the hand-off notes.

## S62 — M2 codec + DWM2 port: grammar from instructions, translation with proof

### Data-pattern grammar is a hypothesis; the handler's instructions are the grammar
S61 inferred a standalone 3-byte `$FC lo hi` jump token from stream data. It
doesn't exist: `AudioCheckFC` inspects the **Bn pair's own param byte**, and
`$FC` there makes the *next pair* a jump target — 4 bytes, pair-aligned, no
odd-length token anywhere. The mislabel survived a whole session because the
byte-accounting happened to align either way. A byte-identical round-trip
selftest catches *carriage* errors but not *labeling* errors; only reading
the dispatch instruction-by-instruction nailed the real shapes. **Rule: for
any interpreter, grammar claims cite the handler's instructions, not
patterns in the data it consumes.**

### "Same engine family" ≠ "same language" — translate with an equivalence proof, don't feed raw
DWM2's driver shares DWM1's pitch table, fetch model, and header fields — and
still broke playback three separate ways when its bytes were fed raw: a
call/return pair (`$AC`/`$AD`) whose phrases live PAST the `$FF` terminator
(naive extraction truncates them), per-slot mark loops that collapse onto
DWM1's single mark, and a DWM1 elapse path that eats the pair after any
foreign-param loop. The fix that worked: a **translation layer to
DWM1-native constructs** plus a **static trace-equivalence prover** — execute
the original bytes under source-driver semantics and the translated bytes
under target-driver semantics, require identical event traces before
shipping. The prover caught nothing on the final build *because* the
translator was built against RE'd handler semantics; its value is that "it
sounds right" stopped being the only evidence. **Rule: porting data between
engine dialects gets a translator + machine-checked equivalence, never
"unknown commands are probably no-ops."**

### A script in a table is not a feature until an entity is wired to it
S61's docs said a custom-room NPC "currently sets BGM $1E". The script
existed in the script-pointer table; **no NPC record referenced it**, so it
was unreachable dead data — found only when the user reported no such NPC
in-game. Placement lives in a different structure (screen NPC records) than
behavior (script table); documenting the second without grepping the first
asserted an in-game behavior that had never existed. **Rule: any "X happens
in-game" doc claim needs the full wiring chain verified — script AND the
entity/trigger that invokes it — or it's marked as unwired.**

## S63 — M3a: the ROM0 space was hiding in our own patches

### "No free space" audits must re-audit the CLAIMED space — duplicates and dead code are free bytes
**Symptom**: M3a was blocked on "ROM0 has NO 17-byte free run" (S62 audit,
correct on its own terms: every vanilla filler run was already patch-claimed
or live data). The extended master table looked homeless; the first design
(WRAM-resident table + boot-path rewrite) was invasive and spent the
custom-room WRAM reserve — the user rejected it.
**Root cause**: the audit counted *unclaimed* bytes only. Auditing the
*claims* found 17 bytes inside them: `MapIDClampForDispatch` and
`MapIDClampForPalette` were byte-identical 8-byte twins authored in
different sessions (merge → 8 bytes), and `CustomGFXMapID` had been dead
since S42 (bank $71 Entry 0 replaced all consumers — its own header still
said "used by"; 9 bytes).
**Fix**: merge the twins (one body, both exported labels — every `call`
site relinks automatically), delete the dead function, host
`AudioMasterTableExt` in the freed 24-byte $3FE8 slot; one 2-byte operand
repoint in `AudioProcess`. Zero WRAM, zero boot changes, zero net ROM0
bytes.
**Rule**: when a free-space audit comes up empty, audit the existing claims
next: grep every patch-owned ROM0 symbol for (a) zero remaining call sites
and (b) byte-identical siblings. In a multi-session codebase both
accumulate silently, and they are the cheapest bytes available.

### A hand edit to a compiler-owned file is invisible until something rebuilds from source
**Symptom**: S63 ran `test_compiler.py --rom` (mandatory: the session
changed patches) and the regression failed BEFORE any S63 change was
relevant — the committed S62 tree already failed it.
**Root cause**: S62 hand-edited compiler-owned `bank_060.asm` (BGM NPC +
`SetBGM $9E` + text) without updating the example project or the pin — the
exact hazard PROJECT_COMPILER warns about. CI runs only
`verify_integrity.py`, which assembles the hand files and stays green; only
a from-source compile exposes the divergence.
**Fix**: S62's content ported into `project.json` (three edits: NPC record,
`set_bgm 0x9E`, dialogue line); compat build == hand-staged tree again
(`c23beed7…`); pin re-pinned with the S60→S63 lineage in its comment.
**Rule**: any session that touches a compiler-owned bank runs
`test_compiler.py --rom` at wrap-up even if it "only" hand-verified the
ASM — and CI should run it too (ROADMAP box added S63) so the next
violation fails in public, not two sessions later.

### The tick model was inferred from a control byte, not the countdown — note lengths are FRAMES
**Context (S64)**: SOUND_SYSTEM (S61) said `$A3` sets "frames per tick" and
note lengths are "in ticks" — an inference from the `$A3` handler alone
(`(xx&$0F)*2 → $FA/$FB`). Building the MIDI converter forced the question:
what does `$FB` actually gate?
**Finding**: reading the per-frame driver's countdown (bank_000 ~11110):
BOTH branches of the `$FB` check fall into `dec [hl]` on `$FFEC` — the note
length decrements unconditionally EVERY FRAME; `$FB` only gates the groove
stepper (`AudioProcessChannel` early-`ret`, groove table $3B83). Lengths
are frames (~59.73/s). Duration cross-check: the 0:01 jingles are ~1 s at
frame semantics, ~12 s at tick semantics. Bonus finding: every groove row
is a live vibrato/detune shape (no all-zero row), so `$A3 $80` (bit7=1 →
`$E5 &= $0F`, groove OFF) is the only deterministic straight form.
**Rule**: a control register's WRITER tells you what a value is; only the
READER tells you what it does. Verify the consuming loop before building
timing math on a doc's model — the S61 reading survived two sessions
because byte carriage never depends on semantics.

### Same-size rewrites can be self-funding: audit the function's own fat before hunting free space
**Context (S64)**: the room-BGM hook needed 7 bytes inside a 70-byte
function in dense bank $01 with its padding already consumed (S63).
**Technique**: the function itself paid: a vestigial `ld b,[hl] / ld a,b /
cp $09 / ret nz / ret` tail whose flags the single caller immediately
overwrites (`cp b` before acting) collapses to `ld a,[hl] / ret` (−4); a
second `ld a,[wMapID]` was redundant because A survives a pure `cp` chain
(−3); `ld a,$00 / adc h` → `adc h / sub l` at two table lookups (−2).
Net −9 funded the 7-byte `rst $10` prologue with 2 bytes to pad.
**Rule**: before declaring "no room", disassemble the exact footprint being
replaced: vestigial compare-tails (flags nobody reads), redundant reloads
across flag-only instructions, and the `adc h / sub l` idiom are recurring
free bytes inside vanilla functions — and a same-size rewrite keeps every
address stable, which is the whole game in banks $01/$04/$17.

## S65 — WRAM migration: freed ≠ persistent, and $CD mints phantom operands

### A decision doc and the shipped architecture can silently diverge — re-verify DECISIONS, not just facts, before building on them
**Symptom**: the S58 layout rule said the CF3-freed window's save semantics =
"EXPLOIT the vanilla block copy" (persistent), and planned the bulk as the
editor's persistent-state pool. S65 started from that plan.
**Root cause**: S60's v2 architecture put the LIVE farm at exactly the
window's save-image address ($A3BA-$AD9E) and therefore skips the window in
BOTH copy directions (bank $73 entries 5/6) — the EXPLOIT trick is not
"unimplemented", it is UNIMPLEMENTABLE without evicting the farm. No doc
recorded the refutation; the S58 decision text stood for five sessions after
the build had foreclosed it.
**Fix**: window documented TRANSIENT-permanently everywhere it's described;
persistent state = flags + entry scripts now, SRAM expansion later (E3);
refutation annotated at the S58 decision text itself (ROADMAP) + DOC_AUDIT.
**Rule**: when an architecture session lands, re-read the standing DECISIONS
that touch its memory/semantics and annotate any it forecloses, at the place
the decision is written. A refuted fact gets fixed in place; a refuted
decision must be too — otherwise the next session builds on it (this one
nearly did).

### $CD is the CALL opcode — misassembled data mints fake $CDxx operand refs in dense clusters
**Symptom**: a literal-ref census of the freed window showed 136 referenced
addresses, with a dense, real-looking cluster at $CCB4-$CDFF — including
named "code" (PaletteStoreCD80) in FULLY ANNOTATED banks 000/003 — casting
doubt on the window being free at all.
**Root cause**: any data run containing $CD bytes decodes as `call $XXCD`/
`... $CDxx` when misassembled; annotated banks still contain misassembled
DATA regions (bank 000's groove/audio tables, bank 003's info sub-tables),
and auto-named labels on them look like real functions. The structural
disproof: the vanilla monster array OCCUPIED the window — a live gameplay
writer would have corrupted monsters, a live reader would have consumed
monster bytes as its input; vanilla working IS the proof no live claimant
exists. (Boot-time residue is a separate, real concern — see next lesson.)
**Rule**: inside any range a vanilla structure verifiably occupied, treat
interior literal refs as data-as-code artifacts until a coherent-code
reading proves otherwise — and expect $CDxx (and $C3xx/jp, $C9/ret-adjacent)
clusters specifically. "Fully annotated bank" does not mean "no misassembled
data"; a plausible auto-name on top of instruction soup is still soup.

### State that was masked by a restore-copy loses its initialization when the copy is skipped
**Symptom (designed-out, not debugged)**: pre-CF3, any boot-time scribble
into the window was invisible — the save-load image copy overwrote the whole
window before gameplay. The CF3 skip removed that masking: boot residue (or
a previous session-segment's live values, or another save's) would now reach
gameplay in the migrated counters — a garbage step counter indexes past the
step sub-table into a garbage step-entry pointer (the S53 crash mechanism).
**Fix**: deterministic init at every gameplay entry route — ClearAllWRAM
(power-on) + CF3NewGameClear (new game, already covered $C8EA-$D9E9) + a
NEW bank $73 entry 6 tail-clear after the main-image restore copy (gated on
its unique source end $B124; callers enumerated in the entry header).
Reload-in-room now deterministically shows step 0 (also closes the
S55-accepted cross-save staleness).
**Rule**: when a mod stops a restore path from writing a region, list what
that write was silently INITIALIZING and re-provide it explicitly. S55's
init lesson ("vetted-unclaimed is NOT initialized") has a copy-skip
corollary: skipped-on-restore is uninitialized-on-restore.

### An 8 KB cart makes every RAM-bank write a dead store — audit them before declaring SRAM expansion "free"
**Symptom**: 32 KB SRAM expansion looked header-only ($0149 $02→$03; no
physical cart constraints).
**Root cause**: vanilla writes the MBC5 RAMB register constantly — RST_18
(`rst $10` tail) sets RAMB:=rom_bank>>5 as a quadrant convention with an
HRAM shadow ($FFA3), and bank $40 carries a genuine `di`-bracketed
multi-bank 32 KB SRAM wipe — all no-ops on the 8 KB cart (only bank 0
exists), all LIVE at 32 KB. Under expansion: CF3 (bank $73) would run on
RAMB=3, and the audio ISR's bank $74 dispatch flips RAMB every vblank while
music plays, tearing any non-`di`-bracketed access.
**Fix (this session)**: expansion NOT layered in; full audit banked into
ARCHITECTURE "SRAM banking" + E3 so the implementing session lands RAMB
discipline first.
**Rule**: before widening any hardware resource a mapper masks (SRAM banks,
ROM bank high bits), census every write to its register range and classify
each as real code vs data-as-code — dead stores under the old mask are the
whole hazard, and the ISR is part of the census (a register the vblank
handler touches is not yours between di/ei).

---

## Session 66 Lessons — mapID ≥$80 audit

### mapID is unsigned EVERYWHERE — the SM83 cannot sign-test it
The SM83 has no sign flag (`jp m`/`jp p` are Z80, not GB). Every wMapID
comparison in the ROM is an unsigned `cp`, so a mapID ≥$80 takes the same
branch as $6B-$70 at every compare site. When auditing for range hazards,
look for these instead:
1. **8-bit `add a` doubling** — `add a / add l / … / adc h` loses the $100
   carry (the `add l` overwrites it before `adc h`). **RST_00 has exactly
   this shape**: every `rst $00` jump-table dispatch is $7F-capped by
   construction (RST_20 likewise caps L). Any mapID-driven `rst $00` must be
   clamped (`MapIDClampForDispatch`) or diverted first.
2. **Fixed-size tables** indexed by raw mapID.
Custom code must `sub CUSTOM_ROOM_START` BEFORE any 8-bit doubling (safe to
mapID $EA); 16-bit `sla/rl` or `add hl,hl` walks are safe to $FE.

### `bit 7` near a mapID read is usually NOT a mapID test
All census hits were on other variables (wInGateworld, $c8ea, skill id
$db8a) or on the NPC-entry TYPE byte, whose ≥$80 range is the by-design
spawn/exit discriminator ($8F/$90 — ROOM_DATA_FORMAT). Read the operand, not
the pattern.

### Exits to custom rooms must carry gate_flag=0
The gate-entry path (bank $16 label16_5b4e) copies wMapID into wGateID and
×8-indexes GateFloorDataTable with it — fine for gate ids ≤$1F, garbage for
a custom mapID. trigger_x=$FF is likewise forbidden (exit-list terminator).
Both are recommended compiler validators (ROADMAP A′1 follow-up).


## S67: Script opcode words are `op | $FF00` — byte-search accordingly
Script streams in banks $0C-$0F are WORD streams; opcode words carry $FF in
the high byte (`5A FF`, `05 FF`, `13 FF`…), params are plain words. A byte
search built from the decompiler's decimal view (`5a 00`…) finds nothing and
can "prove" a trigger doesn't exist. The Durran chain hid this way: the
decompiler also mis-types some opcodes' params (`$05`'s EID shows as
`text_or_param`, `$20` grabs the NEXT command's bytes as fake params), so
filter-by-opcode scans over all_scripts.json miss anything not in the filter
list. When a battle/effect has no visible trigger: (1) raw-scan `op|$FF`
patterns across banks $0C-$0F, (2) list ALL writers of the target RAM with a
ROM-wide `EA lo hi` scan, (3) only then conclude "engine-side".

## S67: "Zero doc hits" needs synonym greps before it justifies a session
E1 was pitched as a from-scratch RE gap ("no roster doc hits"), but the core
arena formula sat in QUEST_OPCODES under the name ArenaBattleSetup. Half the
session's value was in the OTHER half (boss triggers, coliseum RNG, victory
cascade) — but the framing was wrong and a less careful session could have
re-derived the formula at length. Grep the concept's synonyms (setup,
bracket, opponent, $-addresses you already know) across documentation/
before accepting any "not documented" premise, including the ROADMAP's own.

## S68: A bank header is one flow's perspective — the ROM0 mode tables are the ground truth for "what runs when"
bank_050.asm's header called the bank "the main game state" ($D9F4, 11
states) and $C86C a "gate world flag"; MONSTER_DATA called $D9EC a
"15-state post-battle machine". All three claims came from reading the bank
in isolation. The two ROM0 dispatch tables on wGameMode $C88A ($00:$030F
mode-init from the main loop $02B0; $00:$050F per-frame tick) settle scope
in minutes: bank $50 is mode 2 = BATTLE only, $D9F4 is a nested battle
sub-machine, $D9EC is the 18-phase battle machine, and the "(overworld)/
(gate world)" state split is LOCAL vs LINK ($C86C's only writers are the
bank $03 serial code; wInGateworld is $C969). Before trusting any "state
machine" framing, find which mode row calls the dispatcher — and check a
flag's WRITERS (one `EA lo hi` scan) before accepting its documented name.

---

## Session 69 Lessons — E3: 32 KB SRAM via the RAMB pin

### The ISR restores RAMB by QUADRANT CONVENTION, not by saved value — so "set RAMB at entry" cannot work
**Symptom (predicted, caught before building)**: the S65-audited plan — establish
RAMB=0 inside CF3's bank $73 SRAM entry points — looks sufficient on paper.
**Root cause**: the vblank audio tick saves only the interrupted ROM bank
(`ld a,[$4000]` / `push af`) and on exit recomputes `RAMB := quadrant(popped
bank)` (AudioPopSetDE, and identically every RST_10/28 return tail). RAMB is
NOT part of the saved interrupt context; it is re-derived. Any code running in
bank $73 (quadrant 3) that sets RAMB=0 gets RAMB=3 back the moment a vblank
fires and returns. The same applies to the $50/$51 walker dereferences
(quadrant 2) that CF3 rebases onto farm SRAM addresses.
**Fix**: remove the convention instead of disciplining consumers — retarget all
19 quadrant-convention `ld [$4100],a` writers to the MBC5-ignored `$6100`
(one operand byte each; A/flags/timing preserved for callers that might
observe the trampoline's flags), keep boot's literal `RAMB:=0`, and route all
future banks-1-3 access through one di-bracketed copy helper that restores
RAMB=0 before every `ei`.
**Rule**: before adding a discipline at N consumer sites, check whether the
hazard source is a single derived-state CONVENTION that can be removed at its
few producer sites instead. And never assume an ISR preserves memory-mapped
banking state — verify what the ISR's exit path actually restores (here it
restores a recomputation, not the saved value).

### A retargeted store beats a neutered computation when trampoline flags leak
**Symptom**: the obvious pin edit — `and $03` → `and $00` (or `xor a`) — is
same-size but flips the Z flag seen by every quadrant-1..3 caller after
`rst $10` returns (today they always see Z=0 from the quadrant math).
**Fix**: change the STORE ADDRESS operand ($4100→$6100), not the computed
value: A, flags, and timing stay bit-identical for all callers; only the
side effect (the RAMB write) disappears, into an address MBC5 ignores —
which vanilla itself already writes at boot (proven-inert on this mapper).
**Rule**: when neutering a side effect inside a shared trampoline, prefer
redirecting the effect to a proven-inert sink over altering any register or
flag the trampoline leaks to its callers.

### Eager persistence changed a player-visible contract, not just crash-consistency (S69v2)
**Symptom**: unsaved battle deaths and catches survived reset+reload; found by the user, weeks after v2 shipped and passed its tests.
**Root cause**: CF3 v2 made the roster EAGER to kill the v1 duplication bug. Every test targeted the property being fixed (no duplication, reload consistency) — nobody re-derived the full player-visible persistence contract, where vanilla guarantees "reset without saving rewinds everything". The consequence was even documented ("roster changes are never undone by reloading") and read as a feature.
**Fix**: persistence v3 — the save-time roster snapshot in SRAM bank 1; the eager image remains for crash-consistency and live addressing but reloads restore the snapshot.
**Rule**: when changing WHEN state persists, enumerate the before/after PLAYER-visible persistence matrix (each state class × {save, reset-no-save, crash}) and test the rows that changed — "documented consequence" is not "accepted consequence" until the user has seen it in play. And when a bug report contradicts an architecture's known consequences, re-derive from the architecture before theorizing external causes; my Coliseum theory was refuted by game knowledge the user had and I did not.

## S70 — E2 quest wiring + the emulator revolution

- **CLAUDE CAN RUN THE ROM (PyBoy).** The defining lesson of the session:
  every S70 bug was root-caused by headless emulation with RAM access,
  hooks, and screenshots, and two of Claude's own bugs were caught before
  delivery. Runtime claims must be measured, gameplay changes
  emulator-verified before shipping. See PYBOY_DEBUGGING.md +
  tools/pyboy_harness.py. Sixty-nine sessions of ship-and-wait were
  unnecessary.
- **Script text is serviced ONLY in dialog mode.** The text queue
  ($D8D7.1 → $D8D9/DA) is drained by $C915-machine slot $0B ($06:$69D0);
  field mode never runs it. NPC interactions enter dialog mode for you;
  entry scripts and post-battle tails do NOT — a bare `text` there
  deadlocks. The vanilla protocol (Healer post-battle FF07/0059…FF07/0146;
  Warubou bedroom): **`init_dialog` ($07, 0 params — the "1 param" table
  row is a set_bgm-class decompiler defect) before EVERY say outside an
  interaction**, because dismissing a script-initiated text tears dialog
  mode down again. The compiler now auto-injects it (project.py
  `_lower_actions(dialog_prefix=True)`).
- **Field-mode scripts tick 1/8 frames; dialog mode per frame.** Author
  delays for the mode they run in (delay 30 = 4 s field, 0.5 s dialog).
- **A script stream MUST terminate** (`end`/goto/warp_castle) or execution
  falls into the next script's words with input suppressed forever — the
  exact "can't move in the room" freeze, caused by an edit dropping
  `['end']`. emit_script now hard-errors on non-terminated scripts.
- **The encounter counter drains 100/step** (measured identically S64→S70).
  The old "seed 100 ≈ 5 steps" note was fiction: 100 = a battle EVERY step.
  gate_island now seeds 1200 (~12 steps) via one `write_ram2` ($13,
  vanilla-proven 16-bit write: addr, value).
- **Custom rooms classifying gate-like (≥ MAP_OLDWELL $30 in
  CheckGateWorldMapType) is LOAD-BEARING**: Entries 6/9 and all custom-room
  movement run on the gate side — flipping the classifier to town-like
  freezes movement outright (emulator-proven). But that classification also
  routed every exit FROM a custom room through the ~385-frame
  "return-from-gateworld" ceremony — a **day-one defect** (identical in
  five pinned historical builds back to the editor keystone), fixed by an
  in-place 19→24-byte rewrite of the bank $0B transition tail (custom
  sources → town fast path; 18 frames, faster than a vanilla door).
- **Custom-room boundary exits are now WALK-ON** (S70v3): Entry 6's y=7
  skip is data-driven via wCustomY7Cmp ($DE74, carved from the S65 pad),
  armed fresh by bank $60 entry 7 before every scan — $07 on the vanilla
  branch (semantics unchanged), $FE for custom rooms (arrival fires the
  exit; Entry 9 push remains as fallback). Entry 9's caller is
  movement-attempt-gated — it NEVER runs while standing, which is why
  "stand on the tile" could never work through Entry 9.
- **The canonicalizer erases hand-made party state at transitions** — poke
  party RAM only AFTER the last warp, or battles abort in ~200 frames and
  wedge $C88A=2, perfectly imitating an engine bug (this red herring cost
  a third of the debugging session).
- **Event flags pack MSB-first**: bit = 7-(idx&7) within $D99B+(idx>>3).
- **NPC sprite ids ≠ species+$10** (disproven: $23 renders a draconic
  guard, not GoldSlime; $11 hard-crashes the room render to black). A
  sprite-id catalog needs its own empirical session.

## S71 — FX1 farm expansion

- **A magic byte written inside a checksummed range is a save-wiper if the
  ordering is wrong.** The F2 reformat stamp ($BFC8-9) sits inside every
  LEGACY checksum range AND v3's tail segment. The first build stamped F2
  before the self-heal comparison → every legacy sum mismatched → the
  vanilla corrupt-save wipe fired and ZEROED the user's farm. Caught by
  PyBoy on the real .sav pre-delivery. Rule: when converting stored-format
  data in place, compute the OLD format's validation over the OLD bytes,
  mutate, then compute the NEW format over the NEW bytes — and re-add any
  relocated bytes' contribution (here: the migrated pool, summed from its
  bank-2 image) so legacy sums still match.
- **GMDP's computed-address space makes slot INDEX and ADDRESS one fact:**
  index 20 IS $D665. Any plan that reuses indices 20/21 for real slots must
  move the staging INDICES (to 40/41), never the addresses — address-based
  staging consumers (breeding +$0BA4 math, trade copy loops) then need zero
  edits. The rebase entry decodes windows, so the index→address function
  stays single-sourced in bank $73.
- **Bound-literal sweeps need per-site adjudication, not grep-replace.**
  `$14` in this ROM is: roster bound (extend), inventory bound (leave),
  menu STATE number `[$c906]:=$14` (leave), level-tier compare (leave),
  opcode-dispatch case (leave), staging INDEX (remap to $28), the
  give-opcode's last-slot fallback `ld c,$13` (remap to $27), a timer
  reload value $0014 (leave), and a per-record field-walk length (leave).
  The walkers JSON's "nearest bound" attribution also mislabeled builder
  bounds as count-walker bounds (±30-line proximity) — five count walkers
  were nearly missed. Verify each edit against the actual loop label.
- **PyBoy's .ram persistence is a foot-gun for SRAM experiments:** the
  emulator writes SRAM back to `<rom>.ram` on stop, and savestate loads
  carry their OWN SRAM — a later `p.stop()` from an old savestate silently
  reverts the .ram. Sequence multi-boot SRAM tests inside explicit fresh
  sessions and re-read the pre-continue state to know what you booted from.
- **DWM renders text into tile PATTERNS, not readable tilemap indices** —
  tilemap→charset OCR via dwm.tbl is a dead end for menu verification.
  Verify menus by RAM state vars + list buffers (wMonList contents proved
  the 28-entry farm list without reading a pixel), and hand VISUAL flows to
  the user.

## Session 73 Lessons — Anchor / field-cast skills

### Arming a script from code: the counter must be $FFFF, not 0
**Symptom**: externally-armed custom script skipped its first word (the text
displayed but init_dialog never ran; counter read 1 with only one consume).
**Root cause**: only `ScriptInit` (bank $04 entry 5) reads at counter 0 — the
per-frame ticker `ScriptExecContinue` PRE-increments before every read.
**Rule**: when arming a script by poking `$D8D3/$D8D4/$D8D7` (no ScriptInit
call), set `$D8D5/$D8D6 = $FFFF`. The first tick lands on word[0].

### Field-menu close from code = shell state 4, not `$c90d=1`
**Symptom**: after the Anchor cast the "closed" menu reappeared at the main
page and the armed script never ticked (UI-busy gate).
**Root cause**: the item flow's `SetFld_6a8f + $c90d=1` is "back to main
menu" (state 1 redraws and advances to 2). The FULL teardown is state 4
(`label7_6b04` — the main-menu B-exit), which restores tiles/OAM, clears
`wGameState.1` and `$c90d`, and reloads gate VRAM when needed.
**Rule**: to close the field menu from a fork, write `$c90d = 4` and unwind.

### Bank $07 is FULL — 2 bytes of slack
The patched bank $07 section has ~2 free bytes. In-place byte-exact rewrites
(e.g. `jr z,<ret-target>` → `ret z`, 4→3 bytes each) or consuming the $7F58
free-run padding (S52 precedent; the run head at $7F58 itself is call-
targeted — consume from the TAIL) are the only ways in. Measure with the
`game.map` EMPTY line, not by counting by hand.

### Explicit text_ids break test-fixture density — prefer auto-ids
**Symptom**: `test_compiler --rom`'s no-quest fixture failed "text ids must
be contiguous" after adding dialogue with explicit `text_id`s above the
auto-assigned block.
**Rule**: new project dialogue should omit `text_id` (auto-assign keeps every
project VARIANT dense). Explicit ids are only for entries that something
outside the project references by number.

### The choice box answered "NO" to blind A-mashing
`$E7` choice boxes: the first A dismisses the text, the next A confirms the
CURRENT cursor — which landed on NO in scripted input; `up, up` then A gave
YES ($C83C=0). Judge the default-cursor feel in real play before "fixing".

### PyBoy hook_register silently never fired
Code hooks at bank:addr registered without error but never hit even for code
measured (by side effects) to have executed — in this environment, treat
hook absence as MEANINGLESS and verify by RAM side effects instead.


### S73b: skill descriptions live in bank $56, not $41
The SKIL-menu description box reads a 256-entry dw table at **$56:$6667**
(found by encoding "Heals" and searching the ROM — the $41 config-list modes
are names/items only). Unused ids → the $664A empty string = the "blank box"
symptom for every custom skill. The table renders in mgbdis output as
`ld c,d / ld h,[hl]` instruction pairs (raw $4A,$66) — count pairs from the
run end to index by id ($DB-$FF = the 37-pair run). Descriptions render as
DRAWN TILES (sequential ids), not charset tilemap entries — verify via tile
PATTERNS (plane 2; plane 1 is $FF paper), not tilemap decoding.

### S73b: battle rejection of field-only skills = LoadBtl_4b98
Z from $50:$4B98 → $0302 message + ret WITHOUT queueing (no turn used), and
the $50:$498A ladder keeps the id out of the usable-count pool. Extend BOTH
when adding a field-only skill. Bank $50's mid-bank pad run funds appended
code; a shift audit (sym diff + grep old raw addresses) confirmed all
post-pad helpers are label-relinked — the three raw-literal grep hits were
other banks' coincidental data/comments.

## S74 — Earthquake chain ($E5-$E8)

- **A LOOPING sound effect deadlocks the battle effect pipeline.** Effect
  step 2 ($52:$6D56) requires `($dd80 & $dd9a)==$FF`, and that mask includes
  the sound-driver-done bits. SFX `$68` (GreatTree rumble) loops until
  replaced — play it near a battle effect and `$d9ed` pins at 2 forever.
  ANY newly queued SE replaces a looping one (`$00` works and is silent).
  Corollary: Tame's delay==8 `$5501/$5502` refire is LOAD-BEARING — it is
  the stopper for its own suppressed/lingering audio, not a nicety.
- **`$db88` (wBattleAttackerIdx) is target-contaminated mid-sweep** — the
  per-target redirect ($53:CallBtlC_5e38) rewrites it to the current target.
  Capture the caster once (queue-scan `$dcec` for your id) and key
  side-dependent logic on your own phase variable, not on `$db88`/`$db89`
  (the first dispatch also runs BEFORE the target is set).
- **Custom record power words must stay ZERO** — nonzero powers in the
  19-byte bank $54 record loop the presentation phase (same `$dd80`-cycling
  signature). Drive damage from the handler; the doc claim that MagicBurn
  needed `+9=$17` was stale (its live byte is `$02` and it works).
- **The interrupt-vector gap bytes $0051-$0057/$005C-$005F are usable ROM0
  free space** once audited (timer `$50` + joypad `$60` are immediate-reti;
  no refs target the gaps; keep the `reti` first bytes and don't touch
  `$58`'s serial jp or `$61+`). Pre-header `$00F0` is already taken
  (LoadModeBaseRedirect); `$3A83`'s zero run is REFERENCED (live data);
  `$31E4` sits inside fade-ramp gradients — leave both alone.
- **Bank-full byte reclaim tricks that shipped:** `cp $ff`→`inc a` when
  callers are Z-only and reload A (-1 B); dropping retired table rows by
  rebasing the index (`sub $DE`→`sub $E0`, -4 B).
- **Fabricating a battle-side combatant in RAM for harness tests** needs
  `$dd1b[slot]=0` (0=valid, $FF=empty, other=skip — CheckMonsterSlot CF SET
  means INVALID), a live `$dd13[slot]`, real `$db8b[slot]` flags, and HP.
- **A byte-neutral window's "spare nop pad" is EXECUTED fall-through path,
  not dead space.** Code placed there runs inline; a trampoline with a `ret`
  makes the host routine return mid-flow (S74 v2: step 6 wedged, sweep
  called every frame). Either `jr` over the stash — a byte can be paid for
  with `ld a,e / dec d / jp z,…` replacing `ld a,d / or a / ld a,e /
  jp nz,…` (dec d: Z iff D==1, carry untouched) — or find genuinely dead
  bytes.
- **The `$5F` entry-5 driver is BOTH the cast-animation player and the
  engine that ticks the `d9ee` action-setup machine.** Forcing `$da82:=1`
  to skip an animation starves the setup machine and wedges the action
  (even scoped to d9ee==3, the cast-anim wait state). Kill an unwanted cast
  animation at the SOURCE instead: the Layer-1 routine-index lookup
  (`$5f` tables `$58dd/$59c3/$5aa9`), where index `$0D` is the bare-`ret`
  "no visual" sentinel — substitute an id that is `$0D` in ALL THREE side
  tables (e.g. `$12`; HealMore `$2c` is NOT — side-B `$00` — which is why
  it stalled as a v1 proxy).
- **After `verify_integrity` (which restores the clean tree), the next
  build MUST re-overlay EVERY patch file, not just the ones edited this
  round.** A partial overlay builds a clean/patched Franken-ROM that can
  fail anywhere (S74 v2: vanilla bank $14 broke the harness intro flow →
  `to_bedroom` hang blamed on innocent code).
- **`rst $10`'s HL operand is H=bank, L=ENTRY INDEX** (`ld hl,$5305` =
  bank $53 entry 5, not address $5305); and A/flags do NOT survive the
  return (the dispatcher pops af to restore the bank) — far-fork contracts
  must return through other registers (D/E) and re-derive flags.
- **Cast-time validation enforces the learn-table LEVEL** ("doesn't know
  that yet", msg $1D) per ACTOR — harness pokes that blanket-rewrite
  `$db8a` poison enemy actions too; gate pokes on `$db88==0` and, to cast
  a not-yet-learned tier, also rewrite `$dc65` (battle-side (level,id)
  skill-pair cache) + the party record copy.
- **Same-address/different-bank scan trap:** a full-ROM scan for branch
  targets in a ROMX range also matches OTHER banks' code at those addresses
  (bank $53 `call $6c59` is bank $53's own $6c59, not bank $52's). Only
  same-bank branches (plus ROM0/rst paths) can actually enter a window.
- **Effect-pipeline geography:** effect-step 2 of target N runs AFTER
  target N's step-1 presentation — a stall there can never precede the
  first target's message/blink. Presentation that must precede ALL targets
  belongs in the cast-animation slot (`d9ed==1 && d9ee==3`); note d9ee also
  idle-cycles 1,2,3 under `d9ed==0`, so the pair must be checked together.
- **Far-fork verdicts must be authoritative end-to-end:** if the window's
  fall-through re-derives the decision from the original variable (the
  $6c4d re-read of $da82), the fork's return value is dead — widen the
  window to swallow the re-read.
- **Hold-release reports from a per-frame fork must be sticky** until the
  observed machine actually leaves the state, or the fork re-triggers its
  own entry actions every frame of the transition.
- **0-damage hits auto-route to miss messages ($B7/$B8)** — a cheap,
  handshake-safe place to substitute custom per-target outcome text
  (LoadB4c_Fork interception keyed on skill id + target state).
- **The battle box is a 2-line surface**: a third `$F1` line never shows.
  The vanilla `FC 10 EC F2` page-ender scrolls to it in ENGINE-driven
  messages, but inside a gate-inserted render it eats the next beat's
  message — keep inserted strings to 2 lines (18 chars each).
- **When two vars both claim to hold "the current target", trust the one
  the damage math already proved** (`$db89` here; `$db88` diverged on
  real-menu casts even though it passed in the harness rig).
- **Prefer deleting a compensation over scoping it**: the Tame-style sound
  suppress+refire existed only because of the looping rumble; once the
  rumble stopped in the anim slot, restoring the vanilla per-beat sounds
  (one byte per hook: `cp $e9`→`cp $e5`) made hit/miss audio honest for
  free instead of hand-sequencing it.


## S75 — Mourn ($E9)

- **`$dd1b[slot]` is THREE-state, and "alive" tests must pick the right two.**
  `$00` = alive, `$01` = processed-KO ("skip"), `$FF` = never existed. The
  engine flips a 0-HP combatant 0→1 only when its KO scan runs (~400 frames
  after the HP hit in the measured battle). A "slot has a monster" test must
  be `!= $FF`; a `== 0` test silently excludes corpses after the scan — the
  Mourn boost worked for exactly two rounds and then quietly became 1×.
  Rule: state bytes that look boolean rarely are; enumerate the values in the
  emulator before comparing against one.
- **The S74 sticky-release trap generalizes to ANY re-armed anim-slot
  machine.** Using the work counter's 0 as both "not armed" and "finished"
  re-arms the train every frame the sub-machine lingers in d9ee==3 (~2
  frames) → infinite animation (measured: one EvilSlash per 26-frame lap,
  forever). Reserve a terminal sentinel ($FF) distinct from idle (0), and
  have the effect HANDLER clear it (it runs right after the anim slot in
  every normal action). Rule: a per-frame fork's "done" report must stay
  true until the observed machine actually leaves the state.
- **A second dispatch trampoline is how a custom skill picks its vanilla
  damage machine.** FarSkillFork can return per-id pointer-holders:
  $7FED → CustomDispatch52 (LoadBattle_653e, the MP-context base) for the
  MagicBurn family, MournDispatchPtr → MournDispatch52
  (CalcDefenseWrapper, the physical ATK-vs-DEF base) for Mourn — both
  converge on CustomDispatch52_shared (descriptor + $72 far-call). Zero
  bytes of change to existing customs.
- **`ld h, HIGH(table)` after an 8-bit index add is a 3-byte saving that
  MUST carry a link-time ASSERT** (`ASSERT LOW(table) <= 256 - size`): it is
  correct only while the table cannot cross a page. The assert turns a
  future silent corruption (a new row pushing the table over a boundary)
  into a build failure. Used to fit the Mourn MP row in the full bank $07.
- **The battle rig can start a battle from ANY field state by mimicking
  opcode $05 TriggerBattle's own writes**: `$DA03/04`=EID, `$DA02`=0 (single
  enemy), `$DA09`=1, `$C905`=0, set bit6 of `$C8EB`. Combined with a real
  .sav (legitimate party), per-frame forcing of `$dcec[slot0]` casts any
  skill deterministically — no menu scripting, no gateworld entry, no
  fabricated monsters.
- **A .sav from the ORIGINAL ROM will not CONTINUE on the patched ROM** —
  the S69/S71 checksum-v3 save format rejects it and the title menu shows
  only NEW GAME. Ask for a save written by the hacked ROM.

## S75b — crash investigation (fences + validator)

- **Sweep input cadences before declaring a timing regression.** The A-only
  masher wedges in post-battle menus (join naming flow) at unlucky press
  alignments on ANY ROM — S74 "clean" at 3 cadences stalled at 4 others.
  A single-cadence A/B that differs between two ROMs proves ONLY that their
  timing differs, which any code change causes. Rule: an emulator-rig stall
  is a rig artifact until it reproduces across a cadence sweep that the
  control ROM survives.
- **`$CAC1 + slot*$95` for slot 40 is $E209 = ECHO RAM aliasing $C209** (live
  battle/menu state). The S71 farm walkers legitimately leave `$cac0 == 40`
  (post-increment terminal), and any later stale-`$cac0` consumer processes
  the phantom slot: reads garbage that varies with sprite streams, input
  alignment, and upstream cycle counts — and the level probe's post-probe
  path WRITES exp into the alias. Fenced at the single chokepoint
  (SlotProbeGuard50: index >= $28 rejects with carry). Rule: any RAM-array
  index that a walker leaves at its terminal value is a loaded gun for every
  later reader; bound at the consumer chokepoint, not at each caller.
- **The learn scanner has a THIRD exit (code 2, Jump_006_50b5 — `LearnFoundAllPrereqs`
  since the S130 rename): blanket
  stat-qualification with no species latch** — vanilla DWM's stat-learning. *(S130 decode:
  code 2 = a skill NOT in the learn queue whose 2-5 prereqs are all known; MONSTER_DATA
  "Raising a monster".)*
  Custom ids had never traversed its display path; LearnCode2Guard06 diverts
  ids $E1+ to the skip-record path (scan continues) so customs learn only
  via code 0/1. The jr-reach trick: `jp nc, jr_006_507c` from the $7F1F
  free run reaches the vanilla skip path with the scan's 3 pushes intact —
  no stack surgery.
- **Validators are the fence that survives refactors.** The crash-capable
  CONFIGURATION (universal learn rows without the code-2 fence; slot fence
  absent; sprite redirect decoding to a different tile count) is what the
  build must reject — checking the built ROM's bytes for the fence
  signatures makes the check robust to source-level rearrangement.
  validate_custom_data.py runs as verify_integrity check 6 AND inside
  editor2 build_rom, so neither build path can ship the config.
- **A backtrace's deepest frames can be victims, not origins.** The user's
  $58 FX-driver frames sat above an already-garbage stack (WRAM return
  address); chasing the frames cost several instrument cycles. Check SP
  sanity and the WRAM-address smell FIRST, then hunt the corruption source,
  not the crash site.
- **dwm.sprite_codec is the arbiter of stream validity** — the hand-made S21
  Clam literal stream decodes to exactly 36 tiles, same as the original;
  "literal vs compressed" is not a defect. Redirect validity = decoded
  length equality, now enforced by the validator.

## S76 — randomizer, region portability, and two shipped difficulty bugs

- **A "learn gate" is not a "damage gate".** `SkillLearnReqTable` answers "can
  this species ever learn this", not "is this fair at level 3". Breath skills are
  species-gated in vanilla, so their stat thresholds are low; filtering enemy
  movesets by learn requirement put FireAir (flat 10–16 to ALL foes, ignoring
  ATK/DEF/level) on Gate-of-Beginning enemies. The user hit it in ten minutes.
  Band on the enemy-side power pair (`$54:$41CF` +15/+17) instead.
- **Sorting candidates by difficulty and taking the top is not "randomizing".**
  The same pass then handed every enemy the nastiest legal option. Sample from a
  band; do not rank and pick the max.
- **Quantile banding is wrong at the bottom of a curve.** Bucketing 543
  encounter slots into 10 quantile bands moved level-4/5 rows into a level-1
  gate. Low-level difficulty tracks ABSOLUTE stat deltas; group by exact level.
- **Asymmetric bands beat symmetric ones for "keep it the same".** ±35% let six
  bosses gain damage by luck of the draw. −35%/+0% left 1,135 moves changed and
  ZERO rows harder than vanilla. "No worse than before" is a cheap, checkable
  invariant; "roughly the same" is not.
- **Power comparison cannot see target breadth.** HealAll (one ally) and
  HealUsAll (all allies) are both power 999, so a same-power swap turned a
  single-ally full heal into a whole-team one — strictly worse than the vanilla
  case the user complained about. Match breadth explicitly for EVERY skill kind,
  not just damaging ones.
- **Write the regression harness for the bug you shipped.**
  `randomizer/audit_threat.py` does per-row damage parity across all 487 enemy
  rows. Per-POOL comparison was the wrong granularity and produced 66 false
  alarms; the row is the unit the design actually guarantees.
- **Two sources for one fact means one of them is stale.** The library shows
  breeding parents as sprites (live, from `FamilyRecipeTable`) and as text
  (hand-authored strings in bank `$4D`, entry = species + 5). Randomizing the
  table moved the sprites only. I asserted the opposite conclusion first — that
  text and icons shared a source — from reading the icon path alone; the user's
  four concrete examples proved it backwards. **Read BOTH paths before claiming
  they agree.**
- **Vanilla typos are evidence.** Four bank-`$4D` strings per region disagree
  with the name table (`Mistfigur`/Mystfigur, `Drakcrab`/Darkcrab,
  `Whiteking`/WhiteKing). No generator produces typos — that is what proved the
  strings were hand-authored rather than derived, after a whole-ROM search for a
  second recipe table (every stride, several encodings) found nothing.
- **Reconstruct-before-write is the portable-format gate.** Before rewriting bank
  `$4D`, rebuild the VANILLA strings from the VANILLA tables and diff: 193/197
  byte-exact proves the format for that specific ROM. A tool that passes this
  check can safely write a region it has never seen; one that cannot should
  refuse.
- **A "region port" can be nearly free.** Every mechanical table in the German
  build is at the same offset with identical bytes except two in bank `$14`,
  shifted `+$70`. Locating those by content signature — anchored on EID 0 and
  deliberately NOT on bytes the tool itself rewrites — made one codebase serve
  both builds. Only text moved.
- **An empty `.sav` looks exactly like a real one.** The first save supplied was
  8,192 bytes of zeros with a valid-flag of 0 and the checksum-of-nothing
  (`$4638`) at `$A000` — worth 2 lines of validation before building a session
  around it. The real save later turned a multi-hour static hunt into a
  five-minute on-screen reproduction.
- **Emulator UI navigation is worth brute-forcing.** Blind button-mashing never
  opened the library detail page; enumerating short input sequences and stopping
  on a hook fire (bank `$16` `$485C`) found the path (`up`,`a`) in seconds.

## S77 — aggregates hide outliers, and one blind field caused six bugs

- **Six "how is this in gate 1" bugs were one bug.** FireAir, BigBang, Lähmer,
  BeDragon, MegaMagic, Sacrifice — each got its own patch before anyone noticed
  they were the same failure: 43 skills have record power 0 because their handler
  computes damage, so every power-based rule was blind to exactly the dangerous
  ones. **When the third instance of a bug class appears, stop patching instances
  and go find what they share.**
- **Vanilla's own placement is a free danger rating.** Rather than tracing 43
  handlers or maintaining a blacklist, ask where vanilla is willing to USE each
  skill: Sacrifice never below L20, MegaMagic never below L48. Complete coverage
  of all 222 skills, no formula work. The shipping data is often a better oracle
  than the code.
- **Every check being an aggregate is itself a bug.** "0 rows harder than
  vanilla", correlations, depth profiles and multiset equality all passed on a
  build with a species at 23x vanilla MP growth and a skill on 44 rows instead of
  1. Distributions are preserved by construction while individuals are absurd.
  Per-ENTITY envelope checks against vanilla found five real defects in one run.
- **Preserving one dimension is not preserving the thing.** Moves-per-row was
  held exactly; rows-per-move drifted 44x. A constraint on one axis silently
  licenses drift on every other.
- **Order of dealing matters when supply is constrained.** Dealing enemy skills
  highest-level-first drained the pool and left 34% of slots falling back to
  vanilla, concentrated on the early bosses the player sees first. Serve the most
  constrained consumers first.
- **Count preservation fights novelty.** With usage counts and placement floors
  both enforced, low-level rows draw from a small pool where common skills
  dominate, so "randomized" content keeps coming out vanilla. An explicit
  prefer-to-differ tiebreak is needed on top.
- **Depth is a MIN, so one shallow recipe collapses a deep target.** Build tiers
  in ascending order against MEASURED depth, never against target depth — the
  picker will silently fall back to a shallower parent and cave the tier.
- **Structural changes leak into each other.** Making late bosses non-joinable to
  protect the showcase removed them as breeding roots and changed the whole tree;
  identity assignment added 6 roots that collapsed depth 5 to 4. Any pipeline
  where pass B consumes pass A's output needs A re-run after B, or an explicit
  fixpoint.
- **The user's "feels off" was right three times running while the metrics said
  green.** Low HP + big MP traced to drawing growth noise independently per stat
  column, producing lopsided monsters. "Enemies suddenly hit for 13" traced to
  duplicate EIDs in a pool (42 of 128; vanilla 0), not to any stat change.
  Subjective reports located defects the instrumentation was built to miss.


## S78 — damage tracing: waypoints, ladder routers, and a mistyped flag

- **$DB73 was documented as a "freeze gate" but is the BATTLE TYPE** (wild 0 /
  boss 1 / arena 2 / $FF loss-freeze, set by LoadBtlS_43c9 from $DA09 and
  $C86C). Three sessions had used it (S68 loss flow, S71/S75 edges) without the
  type reading, and the boss-protection rule hiding behind it (death/paralysis
  skills auto-fail vs enemies when ==1) was invisible until Beat "missed" at
  resistance 0. A flag consumed in several places deserves a WRITER census, not
  just a reader interpretation at the first site found.
- **The S75 battle rig makes every battle a BOSS battle** ($DA09=1 is one of
  TriggerBattle's own writes, and battle init types db73 from it). Any behavior
  gated on battle type silently takes the scripted branch in rig measurements —
  poke $db73=0 in-battle to reproduce the wild condition. The Kamikaze fork
  ((casterHP-1)/2 vs targetHP-1) and the Beat gate both only surfaced this way.
- **Differential validation compares values AT THE CAPTURE POINT, not the
  routine's final answer.** The $61EC hook sees the physical roll BEFORE the
  zero floor (RNG2&1) because the floor runs at the tail of Jump_052_6183;
  the one "mismatch" in 47 was the model being right about the engine and
  wrong about the waypoint. Pin each hook's position in the dataflow before
  trusting a diff.
- **Near-duplicate ladder routers differ in WIRING, not rows** — BitCheck_6749
  has NO bit6 branch (unguarded Beat vs death-res-0 is a 74.6% roll, not a
  sure hit), while its sibling CheckTargetGuardB does. Extrapolating a router
  from its siblings produced a wrong model that 50 gate-blocked observations
  could not catch; only wild-condition events exercised the rows. Validate
  each router with events that actually REACH it.
- **The damage code's 16-bit RNG dividend is byte-swapped** relative to the
  LCG state: state = (RNG1<<8)|RNG2 but divisions consume (RNG2<<8)|RNG1.
  Every mod-based formula (regimes B/C, MegaMagic/WindBeast/Vacuum variance)
  needs the swap or validates as noise.
- **A .sav is build-specific — verify CONTINUE loads before building a
  measurement session on it.** The attached DWM-original.sav is rejected by
  the English vanilla ROM (title shows only NEW GAME). User confirms no
  saves are German-build, so a file NAMED for the original ROM was most
  likely written by an older patched build (the S69/S71 checksum formats
  reject across build generations in both directions). Filenames lie;
  the title menu is the test. The patched ROM + DWM-hacked.sav pair was
  the working ground truth (patches leave the damage machinery untouched).

## S79 — simulator core: turn order, statuses, §15.6 measurements

### Rig-forced HP above MaxHP wedges the enemy AI
**Symptom**: rig battles stall forever in battle phase 5 (d9ed=2) after the
enemy AI queues action $E9; some runs produce ZERO events for thousands of
frames.
**Root cause**: measurement rigs forced enemy current HP to 250 while the
EID's real MaxHP stayed (e.g. 30). The AI's selection state re-rolls under
that degenerate ratio and loops on the flee-class meta-action $E9 (action
codes >= ~$BA are META actions, not skill ids).
**Fix**: every rig that forces HP now forces MaxHP ($DBB3+slot*2) to the
same value (measure_rig.py, measure_order.py).
**Rule**: when poking battle stats, keep the invariants the engine
maintains (HP <= MaxHP, MP <= MaxMP) or the AI machine — not the damage
code — is what breaks. And treat any "battle produced no events" run as an
AI stall first, not a hook bug. Corollary hazard filed in ROADMAP S80:
enemies with CUSTOM skill ids need an AI-table audit or they can stall
real battles.

### "arena" in the S78 damage-fork notes meant the LINK flag
**Symptom**: Kamikaze under real arena conditions (db73=2) dealt
(casterHP−1)/2, contradicting §15.5's "wild/arena -> targetHP−1".
**Root cause**: the forks at $52:$6259 (Kamikaze) and $52:$642B
(WindBeast/Vacuum side split) test **$C86C (link)**, then db73==0. S78
traced them correctly but NAMED the c86c branch "arena"; real Coliseum
battles are db73=2 with c86c=0 and take the other branch.
**Fix**: measured both skills under db73=0/2 (party- and enemy-cast);
damage.py params renamed link= with arena= kept as deprecated alias;
§15.5 corrected. *(corrected S130: the S79 corpus holds only 2 Vacuum events, both
PARTY-cast; measured enemy casts (90 Vacuum events, L 3-150) show Vacuum is 2L+30 for both
sides — the `cp $04` after the `$C86C` test compares the link byte, not the attacker.
§15.11.F3.)*
**Rule**: $C86C = LINK, $DB73 = battle TYPE (0 wild / 1 boss / 2 arena)
— never label a c86c test "arena". When a traced-only note names a
condition, re-verify the actual RAM address before building on the name.

### ROADMAP breadcrumbs are hypotheses, not findings
**Symptom**: S78 left "BattleFunc_6a13/6a49 ... likely the flee/order
checks" as the S79 starting point; both are actually the stat-CAP helpers
inside the Upper (DEF x2/x4) and AglUp (AGL x4 cap $01FF) skill handlers.
*(corrected S130: AGL is ×4 for a TARGET slot < 4 or a link battle and ×2 for an enemy
target, like DEF, and a sum ≥ 511 / > 999 clamps to 511 / 999 even above a lower ×2 cap —
§15.11.F7.)*
The real turn order lives in bank $58 ($54D1), found by tracing the live
state machine instead.
**Fix/Rule**: treat "candidate/glimpsed/likely" breadcrumbs as leads to
FALSIFY first — 20 minutes of live state-machine tracing
(trace_machine.py pattern: per-frame diff of the phase vars) beats hours
of following a wrong static lead. The falsification itself is a
deliverable: both routines are now correctly identified in §15.6 notes.

### S80: blank-line-bounded sed reads hide instructions (the $73AB trap)
**Symptom**: `sed -n '/^AICat1RunnerUpCheck_73a5:/,/^$/p'` showed a 3-instruction
routine ending `ret z`, apparently falling through into AICat1RunnerUpBump_73b1 —
producing a "+30 always" model that two live decisions contradicted
(same rank2 value, different bump outcome: logically impossible).
**Cause**: the routine has a SECOND check (`ld a,[$dd01]; cp $01; ret`)
after the first blank line; the address gap ($73a5→$73b1 = 12 bytes vs
6 decoded) was the tell.
**Fix/Rule**: when a disassembly read informs a formula, check that the
byte span between labels matches the instructions you read (or dump the
raw ROM bytes). A contradiction between two clean measurements means the
CODE READ is wrong, not the measurements.

### S80: hooks are not free — and the wedge wasn't a wedge
Three wrong theories (data-read corruption, bank-mismatch loop,
callback deadlock) fell to one debug log: pyboy hooks singlestep and
shift input timing; the "wedge" was a menu waiting for a missed A-press
(PYBOY_DEBUGGING trap entry). Rule: when a hooked run diverges from a
no-hook run, suspect INPUT ALIGNMENT before emulator internals, and get
the emulator's own logs before theorizing.

### S80: the AI machine rewards measure-then-read
The category formula (base//10 + adj + r16'%ladder-mod), the weight→
category mapping (+17/+19/+18→cat1/2/3), and the not-rank1 +30 bonus
were each pinned by ONE targeted live capture that then made the static
read unambiguous. Reading first produced two wrong sort models; the
26/26 validator caught both.

## S81 — rule chains: measure-first paid off; three traps caught in-session

### S81: sm83dis takes a BANK argument — a wrong bank decodes plausible garbage
`python3 tools/sm83dis.py 00 45ea` (bank 00) instead of `57 45ea` produced
a coherent-looking but wrong routine for $57:$45EA, which briefly derailed
the $4E18 condition decode ("$45EA = dec h; ret z" garbage vs the real
`hl += a*2` indexer). The fix that caught it: when a decoded helper
contradicts measured behavior, re-dump the RAW BYTES at the address
(bank-explicit) before trusting either. The measured MP matrix
(250→+10, 100→+20, 40→+20, 9/9→0) was what exposed the bad decode.

### S81: aggregate deltas can misattribute mid-chain vetoes
The sweep aggregator paired each rule-call with the NEXT captured event;
for walks ending in a veto, a later rule's $FF landed on the last
delta-producing rule (K.O.Dance "vetoed by $5D8E" — actually an
end-of-chain BORROW veto: bonus 0 < penalty 20, $78A2's `jr c, $788b`).
Per-rule claims need the precise per-call pre/post capture
(measure_rules.py), not the batch aggregate. Corollary decoded: $788B is
entered from BOTH the mid-chain $FF check ($787D) and the end-of-chain
borrow ($78B3/$78BA) — net-negative chains zero the cell too.

### S81: off-by-one in a jump table produced a false "engine bug" claim
First decode of the $6848 family-cut handler table indexed CleanCut at
entry 7 instead of 6, making it look anti-Slime; the resulting "family
constant clobbered via $db4c" theory was reported to the user before a
4-point hook probe (entry hooks that never fired) exposed the misindex.
CleanCut is anti-MATERIAL (family 8); the pair $6848/$4C41 is correct.
Lesson: before reporting an engine bug, hook the ENTRY of the code
you think is buggy and confirm it executes — a handler that never fires
means your dispatch decode is wrong, not the engine. (The one REAL bug
stands and was verified this way: $4E36 never increments its scan
cursor; entry hook fires, cursor provably static across iterations.)

### S81: the option-list force is the cheap path to exhaustive AI coverage
Forcing $DC64+idx*16 (+ category bases $DC44/4C/54) per-frame lets ANY
skill run the real evaluator chains — 160 skills × a board-state matrix
beat static-reading 131 rule routines, and doubles as the S79-hazard
custom-skill audit. Two rig rules learned: give the actor huge MP or the
$45F2 usability veto turns the sweep into an all-veto $76A9 retry storm
(wall-clock blowup via hook cost — the S79/S80 stall reproduced from a
new direction); and with ecount>1 force EVERY enemy slot's list+bases,
because decisions interleave and single-slot forcing yields
actor-ambiguous captures.

## S82 — annotation catch-up: census labels from game.sym, not name patterns

### S82: a suffix-regex label census missed suffix-less labels — nearly double-labeled two helpers
**Symptom:** the S82 pre-work census ("which target addresses already have
labels?") reported $455F and $45E4 as UNLABELED, and a byte-scan found 64
`call $455f` sites with ZERO textual matches in bank_057.asm — two
"contradictions" that each burned a debugging loop.
**Root cause:** the census regex extracted a `_<hex4>` suffix from label
names, so suffix-less hand-era labels (`AddBToHL16` @ $455F,
`ClearBattleAction` @ $45E4, ROM0's `CheckMonsterSlot` @ $2FA5) were
invisible to it; the "missing" call sites rendered as `call AddBToHL16`
all along (inside body soup for the accumulator — see the ROADMAP S82
residual — which hid them from the instruction-shaped grep too).
Blindly proceeding would have inserted DUPLICATE labels at those
addresses (rgbasm would at least have errored) and, worse, written
comments asserting the helpers were unlabeled/unreferenced.
**Fix:** census from the linker's `game.sym` (authoritative addr→name for
every label, any naming era) — `resection_ai_bank57.py` and the S82
analysis both do this now.
**Rule:** when asking "is address X labeled / who references it", parse
`game.sym` (or build once to get it); never infer label existence from
name patterns, and never conclude "no references" from a grep for the
ADDRESS when a semantic label may carry the reference.

### S82: list-splice insertion ops need end=start+1 when they re-emit the anchor line
The tool's first apply pass used `(ln, ln, comment+[lines[ln]])` splice
ops — `lines[ln:ln] = repl` INSERTS and leaves the anchor line in place,
so every labeled instruction line was emitted twice (+1 bank overflow,
caught by rgbasm, zero bytes shipped). The op that re-emits its anchor
must span it: `(ln, ln+1, …)`. The guard that made this a 2-minute fix
instead of a corruption: the tool builds and asserts the ORIGINAL_MD5
before touching anything else, and `git checkout` of the two generated
files is safe because the tool is idempotent from the clean tree.

## S83 (2026-08-20) — battle-core annotation catch-up (banks $52/$53/$58)

- **"Entry N" prose must be re-derived from the far-call OPERAND, not the dw
  slot you found the address in.** §15.10.6 said the act-time resolver is
  "bank $58 entry 4 ($6379)" because $6379 sits in dw slot 4 — but the actual
  far-call at $53:$522D is `ld hl,$5808` = ENTRY 8 under the rst $10
  convention (byte-verified at $00:$0020: `add hl,hl; ld h,0; +$4001` → addr
  = $4001 + 2·L, L = entry index). Entry 8 is a state-keyed queue service
  that dispatches per-skill through a second, previously invisible table at
  $58:$401D; $6379 is one of its services. The measurement (hooks at $6379)
  was right; the call-path attribution was inferred and wrong. When a doc
  says "entry N", grep the caller's `ld hl` operand before repeating it.
- **A dw region can be TWO tables.** Bank $58's "245-entry dispatch table"
  head comment hid the real structure: 14 rst $10 service slots + a 230-dw
  per-skill table ($401D = slot 14 = skill $00). The tell: rst $10 can only
  reach L ≤ $7F cleanly, and callers only ever used L ≤ 13, while
  $58:$54C2 indexes $401D by SKILL ID with `call $0008`. If a table's tail
  is only ever reached by a different indexing site, split it.
- Tool-internal: rename collision checks must match label DEFINITIONS
  (`^name:`), not word occurrences — cross-bank COMMENTS legitimately
  mention new names before their own bank applies (bit in-session; the
  multi-bank variant of the S82 single-bank assumption).

## S84 — AI residuals, tactics decode, dispatch-table crash + fix

### BtlSkillTargetDispatch_401d has NO bounds check — ids > $E5 wild-jump
**Symptom**: battle hard-hangs (PC executing WRAM, observed parked at $C1E2 in
the $C1E0 menu save-buffer) the first time the tactics AI naturally committed
Mourn ($E9) from the hacked save's starter movepool.
**Root cause**: BtlQueueFetchService_5498 (bank $58 entry 8) computes
`$401D + 2*id` and RST_08-dispatches with no range check. The table has 230
rows ($00-$E5) and abuts the $41E9 Attack service, so out-of-range ids read
CODE BYTES as pointers: E6->$5621, E7->$01DB, E8->$0008, E9->$CDAF (WRAM).
Vanilla slack rows $DE-$E5 all hold $6367 (TargetSelfWrite) — which is why
E4 Anchor / E5 Tremor AI-commits "worked" (self-target) while E6-E8 Quake
ranks and E9 Mourn crashed.
**Why S74/S75 verification missed it**: the measurement rigs FORCE the queue
per-frame, bypassing the AI commit that triggers the commit-time dispatch
(entry-8 at act-state 3). The hole only fires when the AI itself commits an
out-of-range id — first possible on a save whose party knows one.
**Fix (S84; Mourn AI-commit path USER-CONFIRMED on the real save —
Charge tactics; Quake ranks PyBoy-verified, not yet user-tested)**:
same-size call-site replacement at
$54C2 -> DispatchBoundsStub in bank-$58 free space ($694F): in-range ids keep
the exact vanilla index math; $E6-$E8 -> $6367 (matching E5's slack row);
$E9 -> $41E9 attack-target service; $EA+ -> $6367 (harmless, no wild jump).
Emulator-verified: forced E9-only and E6-only option lists -> AI commits,
stub .custom route fires where the wild jump used to, targets $04/own-idx
respectively, battles complete with damage.
**Rules**:
- Any new custom skill id > $E5 is AI-commit-CRASH-capable unless routed in
  DispatchBoundsStub (or the table is relocated). Editor validation must
  enforce dispatch coverage for every id reachable from any movepool.
- Likely also the true mechanism of the S79 "enemy queues $E9 and stalls"
  wreck (flee-meta code = $E9 on vanilla id space) — HYPOTHESIS, not yet
  measured: the vanilla flee path may bypass entry 8; needs a trace or
  SameBoy session before rewriting the S79 entry.

### The "vanilla tactics stall" scare was wrong — the lightweight picker self-heals
An apparent livelock when forcing tactics (Mixed on a monster with no cat2
options) was chased through three wrong theories (bit6 clobber, sandbox
slowdown, $76A9 retry storm). Measured truth: the lightweight picker
(AILightweightPick_76df) handles an empty biased category by `$dd02++` and
re-reading the next rank cell — actor commits cleanly from the next category
(dd02 3->4 observed, then commit). The real hang was the E9 dispatch crash
above, reached because the option-weight RNG picked Mourn. **Rule**: a hang
with a frozen frame counter means PC may be outside ROM — sample PC from a
watchdog thread (p.register_file.PC) before theorizing about AI loops. A
run that dies with NO hook events and NO output is the same signature.

### Rig lesson: per-frame forcing of $DD03 is safe only with bit6 preserved
The preamble sets bit6 of $DD03[idx] as its "committed" flag; per-frame
forcing must RMW (`(old & $C0) | tactic`) or the machine re-enters state 0
forever. (This was a real bug in the first probe even though it wasn't the
final hang cause.)

## S87 (2026-09-15) — WLD, the record source, and reproducing baselines before judging drift

### A battle array named after the wrong stat cost three sessions of subtly wrong prose
**Symptom**: S84/S86 docs describe the obedience gate as running "on
wBattleLVL low byte" = the level; the model gated on `level`.
**Root cause**: the sym label. wBattleLVL is filled from record slot+$60
— the WLD (wildness) stat shown on the INFO screen — not from the level
byte (slot+$4B → $db9b). One live read on the real save (display L1,
wBattleLVL=5) plus one INFO-screen screenshot settled it.
**Fix**: comments at the wram definition + every consumer; model input
renamed; MONSTER_DATA record map corrected.
**Rule**: a WRAM label is a HYPOTHESIS, not a fact — before building a
model input on a named array, read the array AND its record source on a
real save and check they say the same thing.

### Reproduce the recorded baseline with HEAD before judging your diff
**Symptom**: after the commit-model changes, validate_pacing --level2
printed 2%/0% percentiles and flipped winners vs the recorded S86
numbers — looking exactly like a regression.
**Root cause**: the recorded run's INVOCATION wasn't written down; the
defaults (no --pskills) never exercised the changed code path at all.
HEAD code with the same defaults produced byte-identical "bad" output;
`--pskills 0xe9,0xe5` reproduced the recorded numbers on both.
**Fix**: invocation recorded in §15.8c; --pbases added with the
measured default.
**Rule**: when a validation result is quoted in docs, its exact
command line ships next to it — and before blaming a diff for drift,
rerun the OLD code under the SAME invocation first.

### The record constructor is the answer key for "where does X come from"
**Symptom**: the party bases (80/186/189/85) matched no enemy_stats row,
suggesting the user's editor wrote them.
**Root cause**: creation applies a per-value roll (($CD+RNG mod $34)/256)
— the values are a legitimate transform of EID 1's row.
**Rule**: before declaring a save-file value "hacked/custom", run it
through the creation transforms (bank $14 entry 2: stat roll, level-cap
±2, WLD formula); most "impossible" values are one measured roll away
from a table row. And per the S85 convention rule: Div8x8 returns B=B//A
with the REMAINDER in A — pin it before reading any caller.

## S86 (2026-09-15) — the pacing layer; measuring what looked unmeasurable

### A full-period LCG makes idle counts recoverable OFFLINE from any waypoint corpus
The "frame-timing-dependent idle count" (S85) sounded like something only
live instrumentation could measure. It is not: state*5+$1357 mod 2^16 is
full-period (a≡1 mod 4, c odd), so the step count between ANY two captured
RNG states is unique mod 2^16 — walk the chain, get the exact k. The whole
S86 idle model came out of the EXISTING S85 corpus with zero emulator
minutes. **Rule**: before instrumenting for a new quantity, check whether
an existing capture already determines it — an invertible/countable
process (LCG, counter, checksum chain) often does.

### The engine's idle structure is not noise — model its SHAPE, not just its size
Same-frame waypoint pairs move only the code's own deterministic k∈{0,1};
the gate/curse block and MISS→damage-core are same-frame (correlated
rolls); phase-9 consecutive DoT rolls share an IDENTICAL state (222/222 at
k=0 — the wait loop is not idling there, so two poisoned neighbours roll
the same capped tick); idling lives at actor boundaries and animations.
A driver that sprays idle() uniformly between every step is WRONG in both
directions. **Rule**: place stochastic elements where the measurement says
the engine has them, and preserve the measured deterministic couplings.

### Validate a policy-driven simulator by PIT, not by replay
Exact replay is impossible by construction (S85), but "statistically
right" is testable: replay each captured round N times from the engine's
own pre-state under the policy, rank the engine's actual outcome in the
simulated distribution, and demand the ranks be Uniform(0,1) (probability
integral transform) — KS + decile histogram + central-coverage envelope.
197 rounds sufficed to PASS cleanly and would have caught a biased damage
core or misplaced idle immediately. Bonus finding: empirical and uniform
idle policies are statistically indistinguishable here — the scrambling
is so heavy that pacing is policy-insensitive (keep the measured one as
default anyway; it costs nothing and needs no argument).

### O(k) affine stepping is a real trap; compose the map in O(log k)
k LCG steps form an affine map state'=a_k*state+c_k. Building (a_k,c_k)
by iterating k times (k up to 65k, hundreds of unique ks, rebuilt per
policy instance) made the first sweep ~50x slower than the fixed version:
binary composition of the affine map + a module-level cache. **Rule**:
any "apply this linear/affine update k times" gets exponentiation-by-
squaring before it gets a loop.

### Do not "upgrade" a validated stub without pinning the mapping
ChainRules initially fed the skill's flags9 into the rule chains'
resist_score — plausible, crash-capable (index >26), and UNVERIFIED: the
chains were validated 240/240 with a ZERO resist stub, so zero is the
configuration the validation covers. Reverted; the element→resist mapping
is a named residual. **Rule**: a model component inherits exactly the
configuration it was validated under; improving it requires re-validation,
not plausibility.

## S85 (2026-09-05) — loop-level validation of the round core; the AI-commit target bugs

### The battle RNG cannot be replayed seed-to-end (non-link) — validate by injection
`MainWaitLoop` ($00:$0457) calls `GenerateRNG` on every idle iteration while
`$C86C==0`, so between any two battle waypoints the live pair $C899/9A
advances a frame-timing-dependent number of steps. `BattleRNG` ($52:$556D)
switches to the private deterministic $C1ED/EE chain ONLY in LINK mode.
**Rule**: a battle simulator validates against the engine by injecting the
captured RNG at each waypoint (as S78-S81 did) and diffing everything
else; a "replay from the seed" claim for wild/boss battles is impossible by
construction. (known_RAM_map's C899 row called $C1ED a phase-6 save/
restore — it is the link chain; corrected.)

### Full-board waypoint capture beats targeted rigs for glue validation
`simulator/measure_battle.py` snapshots ALL 8 slots (stats, HP/MP, the
64-byte status area, resistances, queue, order, readiness/life marks, RNG)
at 31 waypoints and lets the validator rebuild the board from the engine's
own pre-state at every step. That is what made a 6614-comparison,
zero-mismatch loop validation possible in one session — every mismatch
pointed at a concrete rule (nine were real decode errors, listed below),
none at rig noise. **Rule**: capture the whole board, not the variables you
think matter; the byte you did not capture is the one you need next.

### Decode errors the corpus caught (each now byte-read AND measured)
- **DoT cap**: `Div16x8To16` returns the QUOTIENT in HL and the REMAINDER
  in A; `add $0a`/`add $1e` are on A → capped ticks are 10+(RNG16 mod 6) /
  30+(RNG16 mod 11), not "RNG16/6+10" (S79 doc + status.py were wrong;
  heavy class measured 13/13). **Rule**: for every ROM0 helper, pin the
  register CONVENTION (which register carries what on return) before
  reading any caller — a wrong convention silently produces thousands.
- **The "2nd group cast → Attack" rule** is not "same skill as an earlier
  enemy": the scan in `EnemyDupCastConversion_4e63` never excludes the
  actor's own $DB79 entry, so it self-matches — an enemy converts iff ANY
  enemy precedes it in the order (EID flag set, $DD0B!=2). Modelling the
  literal loop (not the intent one reads into it) is what matched 424/424.
- **Flying victims are visited** by the Quake sweep; only the damage is
  skipped (§13.7 "flying-skip on advance" was wrong).
- **KO transient**: the KO state's second tick shows full HP in the slot
  before it settles at 0 — compare HP AFTER the pair, not at the next
  event.
- **Sacrifice re-resolves before the $DD0B check**; the tactic byte compare
  is the FULL byte (enemies hold $FF, not a nibble).
- **Status-spell ladders**: Sleep/StopSpell/Surround all use `$6710`
  (= LADDER_HIT_B), not the Beat ladder.
- **The 9th turn-order sort id is always $FF** at build time (the build's
  own fill covers $DB4C-$DB54); using $DB54 as found at build ENTRY gave a
  phantom duplicate actor.

### Custom skills have TWO commit paths — test both
The player menu and the tactics/enemy AI reach the battle through different
code: the menu writes the record's side base and runs the field-only
rejection; the AI commits through the bank $58 per-skill target dispatch
and no rejection at all. Two S73/S74 features that were "user-tested" only
through the menu were broken on the AI path: Tremor/Quake swept the PARTY
(self-target row → base 0) and Anchor was a self-inflicted MegaMagic (the
dispatcher's damage setup precedes the "no-op" ret). **Rule**: every custom
skill gets an AI-commit test on the real save (tactics on, skill in the
movepool) in addition to the menu test — the S85 rig's unforced mode does
exactly this; and any "harmless fall-through" claim about a dispatcher must
be checked against what the dispatcher already did BEFORE the fall-through.

### Rig: force queues in phases 4-6 only
Forcing $DCEC every battle frame (the S78 rig) fights the sweep's own
per-victim target stepping and the AI's phase-4 write order; forcing while
`4 <= $D9EC <= 6` (command/order/fetch) and leaving phase 7 alone gives
the engine a clean act. Stat forcing goes in ONCE at init (phase <= 3,
$D9ED >= 1), never per round (phase 3 recurs between rounds and the
re-force hides the engine's own HP bookkeeping — first S85 capture bug).

## S88: How the resist stub was legitimately retired (and the $7AB5 lesson)

The S86 guard said: do not upgrade a validated stub without PINNING the
real mapping. The pin took three INDEPENDENT confirmations that all had
to agree before touching the model: (1) the rule prologue LoadBtlAI_4532
byte-read (field +5 -> e=elem&3, d=elem>>2); (2) the service chain
$6A8A -> $67BB-$67D9 accessor table -> $7AA6 shift cases; (3) the
cross-check that Sleep's status_id 8 lands on exactly the res position
the INDEPENDENTLY decoded $5C8F sleep roll reads. Then the packing
convention was verified byte-exact against LIVE battle res arrays for
two species before the fixtures got real data. Only then: 240/240 with
real values, and the PIT re-run because the pacing adapter changed.
Retiring a stub is a chain of proofs, not a substitution.

Same session, the inverse lesson: TransformActionRewrite_7ab5 (né
"ConfusionActionRewrite") sat mislabeled for nine sessions because S79
decoded the routine perfectly but never traced its CALLERS. The S85
curse-confusion $99 observations contradicted the table the whole time
and nobody reconciled them. When a measurement contradicts a documented
mechanism, one of them is wrong TODAY — do not file the contradiction
as a residual and move on. (It cost: battle.py shipped a 'skipped'
stand-in for confusion that was wrong in KIND, not just detail — the
engine acts a rewritten meta-action, including attacking its own side.)

## S89 (2026-09-17) — corpus capture hygiene; the degenerate-measurement trap; candidates are not findings

**Never run corpus writers in the background.** A `nohup`'d regeneration
script was assumed reaped between tool calls, foreground re-runs were
started — and the background process was in fact still alive, racing the
foreground into the SAME `--out` file (measure_battle APPENDS). The
poisoned file produced validator "mismatches" whose diagnostic signature
is worth memorizing: per-scenario frame numbers RESET mid-stream and the
event list is EXACTLY doubled. The check is now one line of hygiene
after any capture: frames must be strictly increasing within a scenario.
Cost before root-cause: one phantom "damage model bug" chased through the
regime math. Rule: emulator captures run FOREGROUND, chunked under the
call timeout; after any kill, `ps` for stragglers BEFORE the next write
to the same file.

**A 1-member party cannot distinguish "self" from "whole side".**
Ironize measured as "self-cast sets own counter" — true but degenerate:
the byte-read showed a b=4 side-walk (party branch) vs b=1 (enemy self).
With one monster the two are indistinguishable. When a measurement is
taken on a minimal board, check the routine for loops over slots before
writing semantics; the measurement bounds the claim, the bytes complete
it.

**Named candidates in a residuals list are hypotheses, not leads to
confirm.** The +7 stun writers carried "WarCry-family" as candidates for
two sessions; measurement exonerated the whole family in one run (they
set +5 one-shots) and the real writer (Ironize) was found by grepping
CONSUMER sites instead. Hunting the candidate first cost three rig runs;
grepping writers of the byte cost one. Prefer "who writes this byte" to
"does the suspect write this byte".

**Two anomalies with the same shape are one finding.** The S89 fresh_c
calcdef case (atk 9/dfn 6, engine 6 vs model 2) landed next to S88's
rid_yp2 (atk 9/dfn 9, engine 3 vs model 2) — both deterministic, both
low-stat, both regime-C-adjacent. Filed as ONE low-stat edge with two
repros for SameBoy rather than two unrelated flags; the level-2 tail
percentile on that battle (~0%, engine faster than the whole envelope)
corroborates it firing repeatedly, not once.

## S91 (2026-09-18) — phantom steps, solo renders, and measuring ceilings

**Room-data scanners must re-implement the engine's *implicit* bounds, not
its explicit ones.** Symptom: npc_catalog.json reported a 28-NPC castle
step; the block decoded to sprite $FA at y=200. Root cause: step lists have
NO terminator — count is implicit in which step values RAM can reach — and
the dumpers' only explicit check (tileset_bank in (0,$80) — S133: a TOOL check, the engine
checks nothing) passes garbage,
so a scanner walking "all steps" reads past the list into neighboring data.
Fix: validity = tileset bank in the real tileset-bank set + pointer range +
coordinate sanity, dedup by (mt, ptr). Rule: when a structure's bound is
"whatever RAM values occur", a dumper inherits the burden of proving each
index reachable or plausible — grep the consumers for the real invariant
before trusting a linear walk.

**Per-id render censuses need SOLO placements.** Symptom: sprite ids
rendered blank in 8-id batches but fine alone; blank sets shifted with
batch composition. Root cause: NPC sheets fill a shared per-screen VRAM
tile budget first-come; overflow renders blank, silently. Fix: one id per
boot, and verify determinism by priming VRAM differently (arena- vs
castle-primed renders hashed identical). Rule: before cataloging "id X
looks like Y", prove the render is a function of X alone — vary everything
else once.

**A ceiling has three separable facts: the structural bound, whether
vanilla respects it, and the measured overflow behavior.** The 8-NPC slot
ceiling needed all three (fill size $101; census max exactly 8; 9th entry
corrupts $D8D9+ script state vs a same-warp control run) — and the control
run mattered: two of the "corrupted" bytes change on ANY warp. Rule:
overflow measurements get a compliant control under the identical harness,
or normal churn gets reported as corruption.

## S92 — clone extraction + room states

- **State selection happens at room LOAD, before the entry script.** The NPC
  buffer is built from the step counter's value at load; an entry script
  writing its own room's counter affects the NEXT load only. The HUB room arms
  the destination (custom.script_preludes on the hub's entry). PyBoy-measured:
  vault prelude → counter=1 → clone loads V1 (buffer diff `40 54`→`40 3a`).
- **Step counters survive room transitions.** The $CD80 window is zeroed at
  save-restore (S65 tail), NOT per room load — presetting a counter in room A
  and transitioning to room B reads the preset. Measured twice (Castle preset
  → clone; vault prelude → clone).
- **Script-word decode ground truth (measured over docs):** counter deltas in
  a PyBoy dispatcher trace give effective params directly (next−cur−1).
  $27 = 0 params, not a branch (scriptgen's (0x27,1) row was WRONG — inherited
  from the decompiler; corrected S92 with alias). $21 = 1 param. Bare
  non-$FFxx words are text displays (the compiler's ["text",id] naked dw).
  Vanilla scripts legitimately FALL THROUGH into the next script's body
  (lobby scr10→scr11) — clones duplicate the shared tail per script.
- **A segmentation proof beats a trusted table:** requiring every branch
  target to land on a decoded op boundary caught all three defects above
  before any corrupt clone could be emitted.
- **PyBoy driving:** A-spam after a cutscene OPENS MENUS (the S92 "identical
  frozen screenshots" were the pause/INFO screen) — advance with A only while
  $D8D7 ≠ 0, then close menus with B before walking. Warping into a
  collision pocket (lobby trophy statues) or beside a blocking NPC
  (MedalMan at the vault spawn) reads as "movement broken"; route from the
  walkability grid (tiles ≥ threshold) first. Same-room chained warps do not
  redraw the tilemap (trap #7 corollary): to screenshot another screen of the
  same room, WALK the boundary or reload via a different room.
- **PNG-file md5 ≠ framebuffer-bytes md5 for identity checks — pick one.**
  (The S92 "everything frozen" scare was comparing the two.)
- **vanilla_exit_extensions on multi-screen vanilla rooms is a trap:** the
  replacement list applies wholesale to EVERY screen of the mapID (exit
  entries have no screen field), so a door tile walkable on one floor
  cross-fires wherever the same coords are walkable on another. The Library
  ($12, 2 stacked screens) has NO safe tile; its single-screen Gate Room
  ($13) does. Audit sub_room count BEFORE choosing an extension room.
- **Entrance instructions must be written in the USER's game vocabulary**,
  from the user's actual reachable topology — not repo room ids. S92's first
  two instruction sets failed because the assumed vault-door route was not
  the user's map.
- **Repointing an EXISTING vanilla door beats injecting a new one** when the
  source room is multi-screen: a dest-byte edit in bank $0B is same-size,
  in-place (S70v2 precedent), screen-scoped by nature, and trivially
  reversible — the S92v3 GreatTree→Library door edit is the pattern.
  vanilla_exit_extensions stays for single-screen rooms.
- **GreatTree floors are sub-rooms selected by the SOURCE exit's
  screen_byte** — the warp mailbox cannot choose them ($C925 is re-derived
  at load). To PyBoy-test a specific GreatTree floor, enter it through a
  real exit from an adjacent room. Vertical 2-screen interiors: absolute
  warp y = local y + 8 for the lower floor (the S92 Library tests failed
  twice on this).
- **Authoring visible state changes (S92v5):** ids only render reliably if
  their sheet is already loaded on that screen; several vanilla-used ids
  ($54 family) render empty BY DESIGN — they are interaction points (desk
  talk-spots), and cloning them invisible is faithful. The zero-risk state
  demo is REMOVAL of a visibly-rendered NPC; sprite swaps need the lobby's
  loaded-sheet context checked first. And when pixel identity matters,
  show the frames to the user — the S92 "blue slime" was never a slime.

## S93 — the room canvas (editor-as-product session)

### Palette-slot (attr) grids are per SCREEN, not per state
**Symptom**: painting palette slots while viewing state 1 of a screen also changed state 0's colours; the canvas and the game agree (PyBoy-verified), so it is not a renderer bug.
**Root cause**: `CustomAttrCheck` (patches/bank_017.asm) selects the attr stream by mapID + screen index (base entry for screen 0, base+2 otherwise) and never consults the step counter; only the 6-byte step entry's `step_id/tileset_bank` (the TILE layout) varies per state. `states[]` therefore forks tiles, NPCs and exits — never attrs.
**Fix**: the editor paints the one attr grid in effect and names it in the inspector; the shared-edit consequence is stated, not hidden. Per-state attrs would be an engine change (table-driven attr per step entry).
**Rule**: any "per-state" editor surface must be checked against which ROM table the engine actually indexes by the step counter. Tiles yes; attrs no; palettes (`CustomRoomPalPtr`) no.

### A layout list is a bank-$64 ENTRY ORDER — never insert, only append
**Symptom**: (design-time catch) inserting a forked layout next to its source would have shifted every later entry, so gate_island's screen 4 attr (base+2) would silently point at a different item.
**Root cause**: `custom.layouts[]` declaration order == bank $64 entry numbering (tiles then attr per item), and the engine's base+2 stride hardwires relative positions between items.
**Fix**: `Document.add_layout` appends; the undo path is the only caller allowed to restore at an index.
**Rule**: when a JSON list's order is a ROM table's index, editor operations must be append-only (or re-validate every dependent reference on reorder).

### Exact undo needs the document to be the only truth
**Symptom**: the acceptance test compared VRAM against a grid captured BEFORE a full undo/redo cycle and reported 92 differing tiles; the ROM was right.
**Root cause**: AddState's undo REMOVES the state-1 layout item and its redo recreates it; a Python reference to the old list survives with stale contents.
**Fix**: read grids from the Document by id after any command cycle; views re-read on `layoutChanged`/`structureChanged`, never cache dict references across commands.
**Rule**: QUndoCommands that create/remove objects invalidate every outside reference to them — look objects up by id after undo/redo, and test with a full undo→redo→compare-to-disk pass (the test asserts project.json is byte-identical after full undo).

### GUI acceptance = the same VRAM check the engine sees
**Rule** (extends S70): a canvas is "correct" when the BG tilemap at $9800 in the running game equals the editor's grid tile-for-tile for every state, not when the screenshots look alike — the two vault states differed by 32 sand tiles that no eye could tell apart; the tilemap check is decisive and cheap.

## S94 — canvas v2, the room model, and two engine facts

### Collision samples the BOTTOM-RIGHT subtile of the target cell
**Symptom**: "walkability per cell" seemed impossible — the engine keys on tile INDEX (< threshold = wall), not on position.
**Root cause / measurement**: `TileBuffer_1E96` reads ONE tile from `$C300` at the player's target pixel position; PyBoy (gate_rotation `$6D`, tile 0 poked into one subtile of the neighbouring cell at a time, all four approach directions, 16/16): only the bottom-right subtile blocks.
**Fix**: Walkability mode swaps a cell's BR subtile for a graphic twin on the other side of the threshold (`Document.ensure_twin`); the other three subtiles never matter for collision.
**Rule**: measure which subtile a per-cell engine check samples before designing a per-cell UI; one PyBoy poke loop answers it in seconds.

### `base_entry+2` was an engine limitation, not a schema quirk
**Symptom**: a 6-screen Farm clone rendered screens 2/4/5/6 with screen 1's palette assignments — identically in the editor and in PyBoy (100+ mismatching tiles per screen vs vanilla).
**Root cause**: `CustomAttrCheck` (S42) hardwired `base_entry+2` for EVERY non-zero `wScreenIndex`; the island proof rooms only ever had screens 0 and 4, so it passed.
**Fix**: first a per-room 17-byte attr map indexed by `wScreenIndex` (S94), then — same session — the VANILLA table shape per (screen, state) (S94b, next lesson). The S93 append-only layout rule and the stride banner are retired.
**Rule**: when a table-driven intercept is validated only on the proof content's shape, the first clone of a real room is the test — clone the biggest vanilla room and diff every screen against vanilla before calling a room pipeline done.

### Attr AND palette are per STATE — copy the vanilla table shape, don't invent one
**Symptom**: the S94 per-screen attr map could not reproduce the Servant boss room (`$3F`): its two steps (burning / cleared) differ in 221 attr cells and use a different BG palette, and the user remembered that from play.
**Root cause**: bank $17's vanilla walk is `AttrPtrTable[map] → screen table → [step counter] + per step [attr_entry, attr_bank, pal_ptr]` — attr and palette are selected by the step counter, exactly like layouts. The S93 "attr is per screen, never per state" claim was an assumption that two earlier intercepts had baked in.
**Fix**: `CustomAttrPtrTable → RoomAttr_<mid> → ScrAttr_<mid>_<k>` in the vanilla row format; `CustomAttrCheck` swaps only the table base and lets the engine walk it; clones carry per-state attr items and palettes (`<rid>_s<k>_st<n>`, `pal_<rid>_s<k>_st<n>`). PyBoy: Servant clone both states pixel-identical to vanilla.
**Rule**: when replacing a vanilla table, emit the VANILLA shape and let the vanilla reader walk it — every dimension the original varies (screen, step) comes for free, and future "the engine can't do X" claims die on the spot.

### Redirect a door by replacing ONE row per state, keyed per screen — never the whole map
**Symptom**: the S92 Library-door repoint was a hand-edited byte in bank $0B (POC state that reached every project); a `vanilla_exit_extensions` row for GreatTree would have replaced the exit lists of ALL its screens (S92's wholesale-replacement trap).
**Fix**: `VanillaExitExtTable` rows carry `(mapID, screen)`; `custom.entrance_redirects` lowers to per-step lists rebuilt from `extracted/map_table.json` with only the named `(x, y)` row substituted; Entry 9 is diverted like Entry 6 so edge doors qualify. `Exit_GreatTree_s8` is vanilla again.
**Rule**: an override table for vanilla data must be keyed by every index the engine uses to select that data (here map AND screen AND step) — otherwise "add one door" silently rewrites unrelated rooms. And a testing convenience that lives in the hand overlay is POC state: put it in the example project as data the same session.

### Labels grow the window: hover text in a QLabel becomes a minimum width
**Symptom** (user): maximised editor slid off the right of the screen when hovering the right pane.
**Root cause**: the status line / banner QLabels asked for the width of their (long) hover text; Qt honours a child's minimum size hint, so the top-level window grew past the screen.
**Fix**: `QSizePolicy.Ignored` horizontally on labels whose text is data (tab minimum now 1106 px).
**Rule**: any widget fed runtime strings must not carry a text-derived minimum width.

### Snapshot undo must capture EVERY asset before the op, not after
**Symptom**: undoing the second walkability flip deleted the tileset sheet the first flip had created; the doc still referenced it → render exceptions in slots (the test still passed — the file came back on redo).
**Root cause**: `SnapshotCommand` computed its asset list AFTER running the op, so `files_before` was empty for assets that already existed; undo wrote `None` = delete.
**Fix**: snapshot all existing asset files before the op, then union with anything the op created.
**Rule**: a snapshot command's "before" must cover every file it might later restore; derive the file list from the document state before AND after the op.

### VRAM checks off screen 0 must follow SCX/SCY
**Symptom**: the tilemap check on screen 4 (grid row 1) reported 320/320 tiles wrong while the screenshot was right.
**Root cause**: the BG map is 32×32; row-1 screens are written at SCY=128 (`$9A00`), not `$9800`.
**Rule**: read the visible map as `$9800 + ((SCY/8 + r) % 32)*32 + ((SCX/8 + c) % 32)`; `$FF97/$FF98` walk coords are ABSOLUTE (row 1 = y+8) — the S92 GreatTree lesson generalized.

## S95 — vocabulary, borrowing tiles, and mixed checkouts

### A palette of "found" tiles must be a vocabulary, not a census of the current screen
**Symptom** (user): the tiles "found in this room" vanished the moment the last copy was painted over — you could not paint them back.
**Root cause**: the list was harvested from the screen being shown.
**Fix**: harvest every screen/state of the room plus the vanilla source room's screens, and protect those sheet slots from reuse by twins/imports (a tile you can still pick must keep its graphic).
**Rule**: anything offered as a brush must survive its own removal from the canvas, and the data behind it must be pinned while it is offered.

### Tiles from another room are graphics, not indices
A metatile is 4 sheet INDICES + a palette slot, so it only means the same thing on the same 2bpp sheet. Borrowing across tilesets = copying the 8×8 graphics into free slots of the destination sheet; the bottom-right subtile must land on the source's side of the destination threshold (it decides walkability, S94), the other three may sit anywhere. Free-slot budget is what makes this fail: GreatTree's sheet leaves 8 slots, Arena Rooms 1 — say so in the error, don't silently reuse.

### Old data + new code is the most common "build failed"
**Symptom** (user): "mapID $6B requires a 'record'" — the app ran from a Downloads checkout, the project lived in the Desktop repo, so S94b code met an S93 project.json.
**Fix**: the editor migrates known schema gaps on open (legacy $26DD rows for $6B-$6D) and logs it; the compiler stays strict.
**Rule**: every REQUIRED-field schema change ships with an on-open migration in the Document layer, because users run the new editor against yesterday's project before they apply the zip's project.json.

### An undo command whose op can fail must undo itself
`SnapshotCommand` used to let the exception out of `redo()` — Qt had already pushed the command. Now it restores the before-snapshot (doc + asset files), records `error`, and marks itself obsolete so the stack drops it. Rule: a command's first `redo()` must leave the document unchanged on failure.

### Every level that can render needs a place to say which palette it shows
**Symptom** (user): delete the servant room's burning state, add a second screen — the new screen came up burning.
**Root cause**: palettes lived on `states[n]` or the room; a screen without states had no slot, so it inherited the room default the author had abandoned.
**Fix**: `screens[k].palette`, and add-screen copies the palette in effect.
**Rule**: whatever the engine varies per (screen, state) — layout, attr, palette — the schema must allow at every level the GUI can create, and a new item must inherit what the author is looking at, not a global default.


## S96 — rooms build-out: tiles, tilesets, PNG import — and the clone pipeline was wrong

### Count what a handler CONSUMES, not what it reads
**Symptom**: the first handler-analysis pass (count `call MapTypeDispatch` per path) said set_flag takes 2 params, goto 2, set_bgm 2 — contradicting three PyBoy-verified rows.
**Root cause**: (1) handlers end by jumping to ScriptExecContinue, which itself calls MapTypeDispatch to fetch the NEXT op — that read is not a parameter; (2) a handler can skip a word by incrementing the counter without reading it.
**Fix**: count the 16-bit counter INCREMENT sequence per path and stop at the three tails ($55F5 continue, $7212 branch, ret). Result: one arity per opcode, agreeing with every verified row and correcting 36 guessed ones.
**Rule**: when deriving an interface from handler code, first identify the dispatcher's own entry/exit tails and exclude them — then measure the resource that actually advances (the counter), not the operation that usually accompanies it (the read).

### A decoder that "has 0 unknowns" can be wrong everywhere
**Symptom**: decompile_script reported 0 unknown opcodes over 5,377 commands, and extract_room's "segmentation proof" passed — while 36 arities were wrong.
**Root cause**: a wrong arity shifts the stream onto other words that ALSO look like valid opcodes/params; self-consistency checks pass on garbage. Worse, extract_room read every room's scripts from bank $0D, so most clones decoded filler that happened to parse.
**Fix**: arity from the handlers; the script bank from MapTypeDispatch; then the proof re-run over ALL 98 rooms.
**Rule**: a consistency check proves nothing about data you never cross-checked against an independent source; and a constant that is right for the proof case (the Arena, bank $0D) must be checked against the dispatch that chooses it.

### Test the whole population, not the proof room
**Symptom**: "Make editable" worked on every room anyone had tried (Farm, Arena, Servant) and crashed or silently mis-cloned GreatTree, Castle, Bazaar, boss rooms, Labyrinth.
**Fix**: a 12-second sweep — clone every vanilla room, render every screen × state against vanilla, compile each — found five independent defects in one run (8-slot attr parse, script bank, arity, per-screen palettes, over-strict record validator). It now runs in test_canvas.
**Rule**: when an operation applies to a finite, enumerable set (98 rooms, 102 opcodes, 128 slots), test all of it; it is usually cheaper than reasoning about which members are special.

### Read-only accessors must not create keys
**Symptom**: the full-undo acceptance ("project.json byte-identical after undoing everything") failed the moment the Import tab existed.
**Root cause**: the tab's `imports()` accessor used `setdefault`, so merely opening a project added `custom._editor.imports: []`.
**Rule**: split readers (`.get` chains) from writers (`setdefault`) in any model with a byte-exact save; the full-undo test is the detector.

### The "forced colour" was one copy loop at palette load — and it has an off switch now
**Finding (S96)**: KEY_LESSONS S7 guessed "a palette refresh/animation system … every frame"; the real mechanism is bank $17 `LoadPal_4102`: after the room palette lands in the WRAM buffer `$C797`, it copies the system slot-7 palette's colour 1 (cream) and colour 3 (black) into slots 0-6. Found in minutes by searching WRAM for a known authored colour and grepping the buffer address.
**Fix**: `FreeColor1Hook` — same-size `jp` at the copy, opt-in per palette via a bit-15 marker in slot 0's colour 3 (a bit the hardware ignores and no vanilla palette sets), so no table, no emitter region and no change for existing content.
**Rule**: to locate a runtime overwrite, find the RAM buffer that holds the final value (search WRAM for a value you authored), then grep who writes that buffer; and prefer an in-data marker in a hardware-ignored bit over a new lookup table when the data already flows through the hook.

### A palette "load" routine is also a "re-force" routine — markers must survive their own consumer
**Symptom** (user S96, SameBoy): in a free-colour room, opening the field menu and closing it left the room washed out permanently; the menu wipe showed coloured squares.
**Root cause**: (1) the round-2 marker lived in colour 3, which the same routine then overwrote — fine for the room load, but the field menu calls `LoadPal_4102` STANDALONE (via $17 entry 6) and nothing reloads the room palette on close (entry 8 just pushes the buffer), so the second call saw no marker and forced cream for good. (2) The menu blanks the BG to a colour-1 tile under the room's attrs for ~8 frames — vanilla relies on every colour 1 being cream.
**Fix**: per-slot markers put back after the colour-3 pass; a same-size far call at menu open sets hardware colour 1 to cream for marked slots (buffer untouched, the close push restores).
**Rule**: when a hook keys on a marker in data the hooked routine rewrites, ask who ELSE calls the routine — and make the marker idempotent (restore it) so every later call decides the same way. And an "invariant" the vanilla game never breaks (colour 1 is always cream) is load-bearing for code you haven't read yet: grep for transitions that draw with it (blank tiles, wipes). Also: the harness "cannot open menus" was only an empty party — `give_party_monster(p)` makes the field menu testable.

### Make the running code identify itself
**Symptom** (user S96): "I don't see any arrows on the right panel" after applying the delivery — `rsync -av "$HOME/Downloads/S96_rooms_A_3" repo/` (no trailing slash) copies the FOLDER into the repo instead of its contents, so the editor ran the previous code; and macOS renames repeated downloads (`_2`, `_3`), so "which folder is current" is ambiguous too.
**Fix**: `editor2.EDITOR_REVISION`, shown in the window title and the build log on open; deliveries use a unique wrapper name per round.
**Rule**: any tool the user runs from files they copy by hand must print its own revision where they will see it — it turns a whole class of "your fix didn't work" reports into a one-glance check. (rsync: `rsync -av SRC/ DEST/` — trailing slash on the source.)

### DWM2 art is black + THREE colours per palette; DWM1 gives two
**Finding**: every DWM2 8×8 tile uses black plus up to three colours (the rips are exact GBC colours ×8); the DWM1 engine forces colour 1 = cream `$6BFF` and colour 3 = black in every BG palette (KL S7/S39), and a room has four BG palettes. The importer folds the colour nearest cream onto colour 1 and fits ≤4 palettes; water/sky/gold suffer when a map needs more. Same-graphic-different-palette tiles share one sheet slot (the DWM1 idiom), which is what makes a whole town fit in 128 slots (Pei: 87).
**Rule**: before building an art importer, measure the source's colour structure per tile against the target engine's palette rules — the limit is colours per palette, not tile count.

### DWM2 maps are 10×9-cell screens; a DWM1 screen is 10×8 (S178)
**Symptom** (user S178): "why does importing DWM2 pngs offset into half a room? Why is everything shifted?" — a stamped DWM2 town or dungeon drifts further up each screen down.
**Root cause** (measured on the user's 37 rip PNGs with `png_import`'s own panel detection; not measured in the game): every DWM2 map panel is a multiple of 160×144 — DWM2 composes its maps from whole GB-screen-sized screens of 10×9 cells. DWM1's room screen is 20×16 tiles = 10×8 cells (`SCREEN_H`; the field's LYC-127 line, DOC_AUDIT `LCDCStateTable`). The Import art tab's *spill* (`import_tab._import`) starts a new DWM1 screen every 8 rows, so DWM2 screen *n* lands *n* rows above its own edge (4 screens down = half a DWM1 screen), and anything past row 31 falls off the 4×4 grid (Border Mine: 36 rows). The widths agree (10 cells), and the 16-px grid phase is right (the panel's corner in 156 of 157 large panels). Side note: `png_import.best_offset` scores distinct 8×8 tiles, which is the same at every 8-px shift — it can never detect a half-cell grid; distinct 16×16 cells can.
**Rule**: when moving art between two games on the same hardware, compare the games' SCREEN units, not the LCD — the same 160×144 display can hold 9 map rows in one game and 8 in the other.


## S97 — room state rules, NPC behaviours, and "who reads it first"

### Hook the FIRST reader of a value, not the obvious one
**Symptom**: flag rules evaluated in bank $60 Entry 0 (`CustomReadStep`, "the step read") picked the right layout and NPCs but the servant clone came up in the BURNING palette with the cleared layout.
**Root cause**: at a custom-room load, bank $17 `CustomAttrCheck`/`CustomPalCheck` walk the per-(screen, state) attr/palette table — reading the step counter — one frame BEFORE bank $0B Entry 0 runs (PyBoy code-hook order). The S92 "state is selected at LOAD" rule was right, but "load" has several readers.
**Fix**: the rule evaluator is bank $60 entry 8, called from `CustomAttrCheck`'s custom path first (`StateRulesHook17`) and again from `CustomReadStep`; it is idempotent. A/B: without the bank-$17 call the palette RAM held state 0's colours with counter = 1.
**Rule**: before hooking "where X is read", hook-trace EVERY reader of X during the event (a 5-line PyBoy script listing first-hit frames) and attach to the earliest; make the hook idempotent so later readers may call it too.

### `rst $00` followed by nonsense is a jump table
**Symptom**: `LoadMapS_4043` ended in `and $0f / rst $00 / ld [hl], b / ld b, b / sub b …` — "code" nobody could explain, and the NPC type low nibble had been a 3-year guess ("may control movement pattern").
**Fix**: read the 32 bytes after the `rst $00` as `dw` — 16 handler addresses, each starting cleanly; the handlers had their own `rst $00` sub-tables (9 more) and two byte tables. Re-sectioned with a line-number script, byte-perfect.
**Rule**: whenever mgbdis output shows `rst $00` (or `jp hl` after an index calc) followed by `ld b, X`/`ld [hl], b` runs, decode the bytes as a `dw` table before anything else — every entry should land on a clean instruction start in the same bank.

### A behaviour table is decoded fastest by poking one slot and watching RAM
Rewriting one NPC's type byte in a live slot ($D7D2+32·i) and logging +$06/+$18/+$1A for 900 frames named all 16 behaviours in minutes, including the ones vanilla never uses (9) and the gate-only ones (E/F do nothing without `$C926`). Talking/turning semantics needed a non-shop NPC (a shopkeeper's menu loop masked the test). Rule: for per-object engine behaviour, measure by poking the object's RAM record in a vanilla room — no build needed — and read the code afterwards to explain what was measured.

### "No rule matched" must be explicit
**Symptom** (demo ROM): clearing the flag did not bring the fire back — rules only WRITE on a match, and with "state 1 when flag" alone the counter kept its 1.
**Fix**: "Otherwise: state n" = a trailing unconditional rule, shown as its own combo in the rules group; "keep" remains the default so script-driven counters keep working.
**Rule**: a declarative selector over mutable state needs a visible default branch; decide and show what happens when nothing matches.

### S97 r2 — Engines that "look right" because of a forced colour hide attribute debt
**Symptom** (user, SameBoy): talking to an NPC in a room with its own colour 1 drew the text box in the room's tile colours.
**Root cause**: the dialog box (bank $06) and the YES/NO box (bank $56/$00) write tile ids only; the cells keep the room's GBC attributes. Vanilla looked right solely because every BG palette's colour 1 is forced cream — the S96 FreeColor1Hook removed that assumption for custom rooms (the S96 menu wipe was the same debt, fixed there in hardware colour instead).
**Fix**: same-size far calls to bank $73 entries 14-18 save the covered attrs, set palette 7 while the box is up, and restore them cell by cell on close — only when a free-colour marker is loaded, so every other room stays pixel-identical.
**Rule**: when an engine patch removes a global invariant (a forced colour, a fixed palette, a reserved tile), list every renderer that silently relied on it — menus, text boxes, choice boxes, battle transitions — and test each in the new mode before shipping.

### S97 r2 — Measure the text box before building a text editor
**Symptom**: auto-wrapped NPC text cut words ("I spin i" / "place") and long text scrolled without stopping.
**Root cause**: the wrap assumed 18 cells on every line, but "*:" takes 2 cells of box 1's first line; a line past its edge is NOT wrapped safely (the extra cells go to the next line and are overwritten — lost, and the line count goes off by one); consecutive `$EF $EE` lines scroll without waiting. Pages must be joined with `$FA $F7 $EF $EE` (6,029 vanilla uses).
**Rule**: before writing an editor for a display format, dump what the engine actually draws for boundary cases (16/17/18/19 cells, 2/3 lines, box breaks) — one raw-bytes test text and a screenshot per stage. Then make the editor show exactly that, drawn with the ROM's own font.

## S98 — doors, examine spots, and names that lie

### A label that describes the value is not a description of the mechanism
**Symptom**: every doc and tool called `$8F` a "spawn point" (and `$90` a "walk-on exit"); the pre-S98 validator even warned that rooms without a spawn broke teleports. A spot authored after an NPC never fired.
**Root cause**: nothing ever reads a "spawn" at arrival — the exit row's bytes 4-6 place the player. `$80-$83/$8F` are EXAMINE spots (A press on the own/faced cell; low nibble = required facing, F = any) and `$90` is a STEP-ON trigger (walking onto the cell runs the script). Both bank-$0B scans STOP at the first NPC entry (bit 7 clear), so a spot listed after an NPC is dead — vanilla orders spots first in 157/160 lists, and `$1F` screen 0's trailing `$81` is dead in the original game.
**Fix**: measured in PyBoy on an authored room (facing matrix, walk-on vs arrival, list order A/B); labels renamed in both trees (`RoomEntry4_TalkTargetLookup`, `RoomEntry5_StepTriggerLookup`, `InteractEntryAtPos`, …); the emitter partitions spots before NPCs; the legacy `spawn` kind warns.
**Rule**: a name inherited from the first use of a value ("spawn" because the first room had one near the door) is a hypothesis. Before building an editor object on it, make one authored instance, vary its bytes and its list position, and watch what the engine does.

### Measure arrival before auto-writing return exits
A door editor must write the RETURN row for the author, so it has to know where the player appears. Measured S98: arrival on an exit cell never re-fires it (an edge door may land ON its partner); screen-byte bit 7 = +8 px (the vanilla "step out of the doorway" — Library → GreatTree sb `$88` (5,3) stands on (5,4)); an x=0/9 or y=0 exit bordering another screen of the room never fires (pushing scrolls first); a custom-room y=7 exit fires on walk-on and blocks scrolling down through that cell. The editor's default arrival = the vanilla partner's own bytes when one exists, else these rules. **Rule**: when a tool writes the other half of a pair automatically, derive its bytes from the engine's measured behaviour and prefer vanilla's own bytes for vanilla ends.

### A talk that sets a flag is the whole "state switch" feature
The S97 carry-over ("a door that arrives in a chosen state") needed no exit-path code: a talk / examine / step script sets a flag, and the S97 state rules pick the state when the room loads. The user confirmed rules are enough. **Rule**: before adding engine code for a special case, check whether two existing, measured primitives compose into it.

### S98 r2 — Model editor objects the way the author thinks about them
**Symptom** (user): "How do you add a new door?" then "this is bad design … OBVIOUSLY IT SHOULD NOT NEED COORDINATE ADJUSTMENT IN THE ROOM YOU PLACED IT". The r1 door was an abstract PAIR created in one dialog that asked for the other end's room/screen/x/y; a toolbar "Door tool" on top of it did not fix the model.
**Fix**: a door is an OBJECT on a cell (placed like an NPC, named, unconnected at first) and a connection is a relation between two objects picked from a list. Same bytes as r1 (the demo ROM is identical); only the data model (`door` + `name` + `link`) and the UI changed.
**Rule**: when an editor feature is "a thing in the world" (door, sign, NPC), make it an object you place first and configure second (select → add → double-click); relations between objects are chosen from a list of objects, never typed as coordinates. Ask "what would the author click?" before designing the dialog.

### S98 r2 — A command that swallows errors turns every caller's `except` into dead code
**Symptom** (user): "Why can I no longer change walkability by clicking walk button and click on a tile?" Two causes: the tool-bar **Walk** toggle was only an overlay (the flip lives on the W tool), and a flip the document REFUSES (no free slot for the twin subtile) did nothing at all.
**Root cause**: S95 made `SnapshotCommand.redo` catch the op's exception (restore, `.error`, obsolete) so a failed edit leaves no trace; `_flip_walk` still wrapped `undo.push` in `except RuntimeError`, which could never fire.
**Rule**: when a shared wrapper changes from raising to recording errors, grep every call site for try/except around it and switch them to the recorded error (`cmd.error`). And a button that looks like a mode (Walk) should BE the mode.

### S98 r2 — Shared data between "copies" must be an explicit choice
**Symptom** (user): "tileset has no free walkable slot for a twin" on a small vanilla-derived room ("Not custom. Seems a fairly small tileset") — then "when I make a custom room it should STOP sharing tilesets by default, no?"
**Root cause** (likely — the user's project was not inspected): `copy_room` deep-copied the record, so the copy kept pointing at the SAME project tileset (and "A tileset in this project" shares on purpose); the slot budget (placed tiles, metatiles, vocabulary) is per sheet, so imports in one room silently consumed another's free slots. Fresh clones of the servant room have 34 free walkable slots — the tileset itself was never the problem.
**Rule**: anything the author perceives as "my room" must not silently alias another room's mutable data; sharing is an explicit choice ("A tileset in this project") and the UI shows it ("SHARED with …") with a one-click way out.

### S98 r2 — Redesigning a flow must carry its guards across
**Symptom** (user): "I walk onto door but nothing happens." The door sat at (9,3) on screen 0's right edge with screen 1 beyond — the measured never-fires case. The S98 r1 dialog refused such cells; the r2 place-first redesign (+ Door, no dialog) dropped the check, so only a build-log warning remained.
**Rule**: when a workflow is rebuilt, list every validation the old path enforced (here: edge-scroll, occupied cell) and re-attach each to the new entry points (add, drag) — and make impossible states visible on the canvas (red D!), not only in the build log.

### S98 r3 — Measure the thing the user sees, not a proxy for it
**Symptom** (user, twice): "I still arrive half a tile below the door." The r2 PyBoy check asserted the logical CELL ($FF97/$FF98) after arrival — identical whether or not the player is drawn half a cell off (screen-byte bit 7 = +8 px).
**Fix**: assert the PIXEL position ($FF92-96: every standing position has x, y ≡ 8 mod 16). The same probe showed vanilla's own Library→GreatTree return ($88) lands at y=320 — half a cell below the door — so "copy vanilla's bytes" was not what the user wanted either.
**Rule**: when the complaint is visual, the emulator check must read the quantity that is drawn (pixels / OAM), not a derived logical value.

## S99 — animated tiles: measure on a pattern, re-measure the "because"

### A slot effect is invisible on blank art — census it over a patterned VRAM
**Symptom**: measuring each vanilla room in place showed NO animation in the
Secret Passage and both Goopy rooms, although their handlers clearly roll /
swap tiles.
**Root cause**: the slots those handlers touch are blank (all-zero) in the
rooms' own sheets — rolling or swapping identical/blank tiles changes nothing.
In-place measurement only sees effects on art that happens to sit there.
**Fix**: `tools/census_room_animation.py` warps to a `ret`-handler room, fills
VRAM $9000-$97FF with a random pattern, forces the dispatch index with a code
hook (`p.register_file.A = map` at the `rst $00`, $01:$6118) and classifies
every change (roll right/left = each byte rotated; swap = the tile now holds
another tile's previous bytes). All 65 handlers in 26 s; the in-place result
becomes a per-map "inert" flag instead of a missing effect.
**Rule**: to learn what code does to a buffer, run it over input where every
possible change is visible (a unique pattern), and separately ask what the
real input makes of it. Forcing a dispatch index from a hook is cheap — use
it instead of reaching each room.

### A workaround's "because X breaks" must be reproduced before it shapes design
**Symptom**: for 98 sessions every custom room ran Castle's handler "because a
bare `ret` handler causes yellow palette corruption" (KEY_LESSONS v8, CROSSBANK
§6) — so slots 77/78 were reserved in every custom room and clones never
animated.
**Root cause**: the claim was never re-tested after the clamp stopped serving
the palette lookups. A handler that executes only `ret` cannot touch a
palette; vanilla's own table already points $6B-$6F at one.
**Fix**: forced a `ret` handler in two custom rooms (PyBoy hook): screen
pixel-identical, palette buffer identical, only the 77/78 roll stopped. The
animation source became a per-room choice with `none` = that `ret` row.
**Rule**: when a design constraint cites a failure ("X breaks Y"), reproduce
the failure first — one A/B run — especially when the code involved could not
plausibly cause it. Constraints outlive their causes.

### A same-size rewrite still changes timing — A/B for convergence, not frame equality
**Symptom**: after the bank-$01 guard rewrite, a frame-by-frame A/B against the
old build from one savestate differed on 1-29 frames per room.
**Root cause**: the new path is ~35 cycles cheaper per frame, so a multi-frame
VRAM tile load (text box / menu graphics) is a few bytes further along at a
frame edge; the differing tiles are partial writes.
**Fix/Rule**: prove the logic separately (the guard was checked exhaustively
over all 65,536 input pairs), then A/B from ONE savestate and require that
every difference re-converges within a few frames and the final VRAM, screen
and counters are identical — not that every frame matches.

### S99 r2 — copying a graphic is not copying its animation
**Symptom** (user): "I borrowed the moving water from castle and put it into
my custom room but it doesnt move."
**Root cause**: the game animates SLOTS (Castle rolls whatever sits in 77-78);
the Borrow import copied the water's 8×8 graphics into free slots — by design
it even AVOIDED animated slots — and the room's own animation was none.
**Fix**: an animated tile keeps its slot index (and a swap's hidden partner
frame), tiles in the way move, and the room takes that room's animation
(asked when it would replace another). PyBoy: the Farm-sheet room's water
moves.
**Rule**: when an object's behaviour is keyed on WHERE it lives (a slot, an
address, an index), copying its content elsewhere loses the behaviour —
a copy operation must carry the key or say plainly that it didn't.

### S99 r3 — switching a shared resource changes EVERYTHING keyed on it
**Symptom** (caught before delivery): making one Farm tile flip with Zoma's
animation made 51 subtiles animate — ordinary Farm tiles that happened to sit
in Zoma's OTHER slots (49-50, 58-61…) started rolling/flipping too.
**Root cause**: a room plays one animation, and that animation moves ALL of
its slots; the op only cleared the slots it wrote.
**Fix**: on a switch, every tile in use in any slot of the new animation
(except the one being animated) moves to a free slot on its own side of the
threshold; the candidate list counts those moves and says "no room" when the
sheet cannot take them (the r2 borrow path got the same fix). PyBoy: only
the chosen cells animate.
**Rule**: when an edit re-points something shared (a per-room mode, a
palette, a tileset), enumerate everything ELSE keyed on it and decide each
one explicitly — assert the side effect count in the test (here: animated
cells == the chosen cells).

### S99 r4 — a migration that turns a feature ON must check what the feature will touch
**Symptom** (user): "Why is the mirror in $6b moving? I never wanted it to
move. It also didnt move in earlier editor versions."
**Root cause**: the S99 migration gave every clone its source animation when
the room "still draws with its source room's sheet" — true for the sheet,
but pre-S99 imports had filled the source's unplaced HIDDEN-FRAME slots
(free by the old rules) with the user's own art (a mirror in the Servant
room's flame slots 62-63). Turning the animation on started moving it.
**Fix**: on open, list every tile a `source` room places in its animated
slots whose art is not the source's own, and offer to move it to a still
slot (source art restored); Make still for any tile; deliberate animation
stores an explicit id so it is never mistaken for a stray.
**Rule**: when a migration switches on behaviour that acts on data (slots,
flags, addresses), check the DATA it will act on — not just the container
it lives in — and report every item whose behaviour changes.

### S99 r6 — a greyed-out button must say which limit it hit, and a "full" resource should be re-assignable
**Symptom** (user): "Make animated is greyed out when trying to make a tile
animated? Surely it should allow me to shift animation to tile I'm
editing??" + "I'm still very unclear how many tiles per room are allowed to
be animated."
**Root cause**: three different limits all ended as one grey button with a
terse tag: (1) the room's animation was FULL (its slots drawn by the tile
already moving — treated as untouchable), (2) the TILESET had no free
still slot on the right wall/walkable side to move tiles in the way to
(the user's fountain room: 0 free wall slots), (3) the animation is too
SMALL for the tile (Castle moves 2 pieces; a tile with 3-4 different
quarters needs 3-4). Nothing showed how much of the room's animation was
used.
**Fix**: (1) take-over — when no free unit is left, the tile takes a slot
from what moves there (that tile's quarters in the slot move to a still
copy; same look; asked first); (2) slots the tile itself gives up count as
free, and the note says how many more free wall/walkable slots are needed;
(3) a count box ("slide 2 of 2 slots used — FULL; moving here: …") in the
Make animated tab and the Selection panel.
**Verified**: on the user's project the take-over keeps every cell of the
room pixel-identical at frame A and starts exactly the chosen tile's
cells; PyBoy ($6E): the new tile's slot moves, the water's taken quarters
now draw a still slot (115, unchanged over 300 frames), its other quarter
keeps moving.
**Trap**: a scripted check through ProjectRenderer must clear
`renderer._sheet_cache` as well as `invalidate()` after a sheet write (the
GUI's SnapshotCommand does both) — otherwise it compares against the old
sheet and reports a false "look changed".

### S99 r7 — the feasibility check must count exactly what the operation will do
**Symptom** (user): "I go to fountain room, click on palm, and want to make
it animated but button is GREYED OUT … it says … this tileset needs 2 more
free wall slots … removing walkability from like 10 tiles doesnt make the
button not greyed out … Even clickin on water and selecting 'make still'
doesnt allow 'make animated' on palm tree."
**Root causes** (all reproduced on the user's project): (1) the fountain
tileset had 0 free wall slots and 11 free walkable ones — only walls were
short, and nothing moved the split; (2) "removing walkability" moves art to
the WALL side, consuming wall slots (made it worse); (3) Castle moves 2
pieces, the palm has 4 different quarters — stopping the water could never
help; (4) every quarter counted as moving, so the palm's walkable
bottom-right needed a walkable animated slot none of the big animations
has; (5) the check under-counted what a switch moves: only the requested
kind's slots, not the handler's other kind (Zoma also rolls 49-50), and it
treated the OLD animation's slots as unusable although a switch stops
them — so "fits" and the operation disagreed ("no free wall slot" at apply).
**Fix**: quarters unchanged in frame B stay in their own slots (need no
pair, keep walkability); frame B starts as a copy of A; when one side is
short and the other has room, the split moves (tiles at it move to their
own side — look and walkability unchanged); the check counts every slot
the new animation moves and frees the old animation's; the grey reason is
spelled out next to the button (too small / N more free slots, and how
many a purge of unused My metatiles frees).
**Verified**: user project — palm (top quarters) + fountain water both on
Zoma after a purge: every cell's look (frame A) and walkability identical,
14 palm cells + 6 water cells move, nothing else; PyBoy $6E: Zoma's slots
change, palm and water slots on screen move.
**Rule**: a "can I?" check and the "do it" code must share one model of
what moves; test the check against the operation on real (full) data, not
only on roomy demo sheets.


## S100 — gate rooms: implicit inputs, return registers, shared staging

### A helper's implicit input makes a "dead" register live (and hid a doc error for 60 sessions)
**Symptom**: GATE_GENERATION §3 said vanilla special rooms (treasure / priest /
forest / maze) come from "wRNG1 bit 4 AND RNG mod 3 == 2". Measured S100: they
appear ONLY on floors 3, 6, 9 … (5/13 on floors 3/6, 0/39 elsewhere).
**Root cause**: the test is `ld a,$03 / call Div8x8 / cp $02`, and `Div8x8`
divides **B** (`B = B // A; A = B % A`) — B was loaded with `wCurrentFloor`
a few instructions earlier for the boss test. The reader saw `ld a,$03` and
assumed the dividend was an RNG value in A. The same fact makes B LIVE across
`GateDecisionFork`: a far call (`rst $10` clobbers BC) inserted there without
`push bc` would have silently changed every vanilla gate's special-room floors.
**Fix**: GATE_GENERATION §3 corrected; the S100 fork brackets its far call
with `push bc` / `pop bc`; comments at the test in both trees.
**Rule**: before stating what a `call` computes, read the callee's input
contract (which registers it READS); before inserting code into a routine,
list every register the downstream code consumes — including the implicit
inputs of the helpers it calls — and preserve them.

### A routine that returns in a register must set it on EVERY exit
**Symptom**: first S100 build — any gate floor transition hung (`wMapID` 0,
`wInGateworld` $80, no decision hook fired) on a gate with NO rule.
**Root cause**: `CustomGateInsert` returns E (1 = room served) per the rst $10
DE-return contract, set E = 0 at entry — then reused E for record sizes while
skipping non-matching records, and the table end was a bare `ret z`. The
fork read E = 11 as a hit and unwound entry 5 with nothing set up.
**Fix**: the table end jumps to `.none: ld e,$00 / ret`.
**Rule**: when the result lives in a register, give the routine explicit exit
labels that load it (`.hit` / `.none`), and never use the result register as
scratch between them. A hook trace of the exit labels (`.next` then the fork's
`.custom`) found this in one run — trace exits before theorising.

### Two builds at once corrupt the CLEAN tree
**Symptom**: a test_canvas v5 `--rom` build failed ("Unterminated string …
'blank/Empty_'"), and afterwards `git status` showed 32 files of
`disassembly/` modified — the patched code, in the clean tree.
**Root cause**: `editor2/core/builder.build_rom` STAGES `patches/` + generated
files into `disassembly/`, runs make, then restores the backups it took at its
own start. A second build started meanwhile (a demo `build_project.py` run
while `test_canvas.py --rom` was running) backed up the FIRST build's staged
files as "originals" and restored them — leaving the patched tree in place.
**Fix**: per-file `git show HEAD:<file> > <file>` for every modified
disassembly file (never a broad checkout), re-apply the session's own
annotation edits, byte-perfect rebuild (1ca6579…), rebuild the ROM that was
built during the overlap and compare md5 (identical here).
**Rule**: never run two ROM builds (build_project, test_app/test_canvas
`--rom`, verify_integrity) concurrently in one checkout. Background a long
test only if nothing else will build until it finishes.

### A data table's extent comes from its READER, not from the id space
**Symptom**: bank $06's own entry table lists `dw label6_6034`, but the S51
re-section had turned $6034-$607D into `SkillLearnReqTable` rows $DA-$DD
("LIFE lvl 250", "RUN lvl 203" …) and called `label6_6034` a "fake-decode
artifact … NOT a real entry point".
**Root cause**: the table was sized 222 rows because there are 222 skill ids.
Its reader (the learn scanner, bank $06 entry 5) loops ids `0..$D9` only —
218 rows; the next 72 bytes are entry 6 `FieldStateDispatch`, the per-frame
field router (called from bank $01 `$4E0F`). The S51 lesson "an entry-point-
looking name inside a proven data table is not evidence of code" was applied
to a label that the bank HEADER references — the strongest evidence of code
there is.
**Fix**: re-sectioned back to code (labels `FieldStateDispatch` + `.notMenu`
/ `.notBit3` / `.notBattle` land exactly on mgbdis's original `jr_006_6059/
6062/606b`); `build_skill_tables.py` refuses to emit changed rows $DA-$DD.
**Rule**: size a table by its reader's loop bound (or the next proven
reference), never by "how many ids exist"; a label listed by the bank's own
`rst $10` entry table is code until proven otherwise.

### Two partly-wrong name lists: key on two independent ROM fields
**Symptom**: `extracted/gate_names.json` was right for gates 0-22 and one gate
late for 23-31; `tools/gate_reference.py` was right for 0-11 and 18-31 but in
FAQ chapter order for 12-17. Each looked authoritative.
**Root cause**: the generator indexed the boss fight/join REDIRECT table
($14:$4897 — one row per boss, two for Demolition) by gate id; the hand list
copied the FAQ's chapter order.
**Fix**: derive from the gate-indexed `GateFloorDataTable` and require two
independent fields to agree for every gate — floor count (byte 3, == FAQ
"Levels") and boss map (byte 4, named via map_names) — `--check` in verify.
**Rule**: an id→name map is only trustworthy when derived from a table the
engine indexes by that id, cross-checked by a second independent field.

### Test ROMs: nothing invisible, every room says what it is (user rule S100)
**Symptom**: the first S100 demo put its flag switch on an invisible examine
spot ("a lever on the cell to the right") and cloned a room with leftover
NPCs (a jerky-giver, a music changer); its stairs first sat on plain sand.
(Correction S100 r2: the "merchant" the user asked about was the VANILLA
merchant special room — I wrongly explained it as the clone's NPCs. Ask
what they saw before explaining it away.) The user: "STOP USING INVISIBLE
LEVERS OR OTHER INVISIBLE SHIT … you do this CONSTANTLY THEN are AMAZED I
get confused. I cant see invisible shit."
**Root cause**: demo content built for the harness (which knows the
coordinates) instead of for a person looking at the screen.
**Fix**: demo v2 — a visible guide NPC states the room ("This is the REST
STOP. Once per dive. You can save.") and asks the YES/NO; the vault drops
the cloned NPCs, gets its own sign NPC and the night palette; both stairs
are the rooms' visible pits.
**Rule**: PROJECT_STATE Iron Rule 7 — test content is visible, self-
describing and visually distinct; instructions name what the user sees.
Demo rooms are brand-new (not reused / copied project rooms) with names the
project and game do not already use.

### A gate rule without once-per-dive can serve its room twice in one dive (S100 r2)
**Symptom**: the user saw the example project's `gate_rotation` on two floors
of one Villager dive and read it as a broken "once" mechanic.
**Root cause**: the example rule (floors 2-3, 50 %) never set
`once_per_dive`, and the Gates-tab dialog started new rules with it OFF —
so each floor rolled independently (25 % of dives: both).
**Fix**: example rule `once_per_dive: true` (pin `91202c74…` patched); new
rules start with it ON. PyBoy 40 dives: floor 2 19x, floor 3 12x, never both.
**Rule**: defaults follow the user's stated intent ("at most once per dive"),
not the minimal feature set.

### The game's LZSS length is 8-bit — a Python round trip proved nothing (S100 r3)
**Symptom**: a brand-new imported room (blank tileset, 58 empty slots before
its art) drew in PyBoy as flat colour blocks; the tilemap in VRAM matched the
layout exactly.
**Root cause**: `compress_tiles.py` emitted copies up to 274 bytes; the game
adds 19 to the extended-length byte in 8 bits (`HandleCompressedRun`, `dec/jr
nz`, 0 = 256), so a 257-274-byte copy became 1-18 and the rest of the sheet
landed 256 B early. `decompress_tiles.py` added the 19 in Python ints, so the
round trip "✅" agreed with the compressor, not with the game.
**Fix**: MAX_COPY 256; the decoder mirrors the 8-bit add; test_compiler LZSS
cases. The example sheet re-encoded (its old stream decoded right by luck).
**Rule**: a codec's reference decoder must copy the game's arithmetic widths;
check VRAM tile data (not only the tilemap) when a new sheet shape appears.

### "Colour 1 is always cream" also carries the descent transition (S100 r3)
**Symptom** (user): stepping into a custom room's well, "background is not
CREAM but room-tile coloured".
**Root cause**: bank $06 states $10-$17 blank with tile $E0 (colour 1) under
the room's attrs, then fade every colour to the palette BUFFER's colour 1 —
the S96 lesson predicted exactly this class ("grep for transitions that draw
with it"), and S96-S97 fixed only the menu and the text boxes.
**Fix**: bank $73 entries 19 `GateWipeAttr` (blank rows → attr 7) and 20
`GateLeaveFreePal` (buffer + HW colour 1 := cream once the room is a line).
A first attempt (HW cream at the start) turned the room's walls cream for
half a second before the shrink — the room must keep its colours until it is
off screen.
**Rule**: after a "free colour" feature, list every routine that reads colour
1 (tile $E0 users, fades from the buffer) and test each with a free-colour
room — before the user finds them one by one.

### A combo is as wide as its longest item (S100 r3)
**Symptom** (user): Room / screen / selection "needs to be scrolled both down
and to the right".
**Root cause**: the animation combo held a 130-character item → ~1,400 px
minimum width; the scroll area grew sideways.
**Fix / Rule**: `narrow_combo` (AdjustToMinimumContentsLengthWithIcon + popup
sized to its items) on every inspector combo; measure `minimumSizeHint()` of
the children when a panel scrolls sideways.


### A boss floor is DATA; the boss EVENT is the room's script (S101)
**Symptom**: "custom boss floor" looked like an engine job (bank $16 boss
flow, clear flags, trip home).
**Root cause**: bank $16 entry 5 only reads `GateFloorDataTable` bytes 4-6
(no RNG, no flags); everything a player sees — the fight, the join, the
helper, the fade home — is the vanilla boss room's own talk script
($5A/$5B battle, win resumes, `$3B` warp).
**Fix**: the table became a compiler region; the event became a
conversation (`talk.steps`) with a helper step that re-creates the vanilla
exit op for op.
**Rule**: before designing engine code for a "system", trace one vanilla
instance to the byte and find which part is data and which part is script —
the script part is usually already editable.

### A fly-in "target" was a distance and a curve (S101, corrected r2)
**Symptom** (user, r2): Watabou "faces THE WRONG WAY" after landing; the
first S101 lesson had said `$1C $16NN` flies the NPC to the tile in
`$D8E3/$D8E4`, and an arrival fight's helper landed three rows off.
**Root cause**: program $16 starts from the NPC's CURRENT pixel position,
runs `$D8E3`·8 frames at +2 px right each and adds the dy table `$D8E4`
picks (1-3, else 4). With the helper's home at tile (0,0), `$D8E3` looked
like a landing column (x = 0 + D8E3) and row 3 happened to match `$D8E4 = 3`
on the first tests — a coincidence, not a coordinate. The vanilla helper
lands left of Terry and its last spin op is face RIGHT ($4A); ours landed
right of the player with the same final op.
**Fix**: fixed flight ($D8E3/$D8E4 = 3/3 → +48/+43 px); the compiler writes
the helper's START pixels = landing − (48, 43), the landing = the player's
left (byte compares on `$FF97/$FF98` at run time; their right on a screen's
column 0, facing left). PyBoy: lands on the exact pixel, faces the player.
**Rule**: when two parameters of a vanilla animation "work" as coordinates,
sweep them (a hook that overrides them on the handler) before building on
them — one test point cannot tell a coordinate from a distance.

### Species ids that exist in tables may not exist as graphics (S101)
**Symptom**: the monster-NPC census hung / crashed on species 217-220.
**Root cause**: their follower-art table rows are not real graphics (Diago /
Samsi / Bazoo / the last row are never followers in vanilla).
**Fix**: census 0-216 + 224, blank batches retried singly; the compiler
refuses 217-223.
**Rule**: capture every id of a new feature in the emulator before offering
it in a picker — a crash is a data point, not a harness bug.

### New opcode names re-spell the example project (S101)
**Symptom**: test_app "document model must round-trip project.json
byte-for-byte" failed after adding names to `scriptgen.OPS`.
**Root cause**: the Document canonicalises raw `0x0E`-style ops to their
names on load, so the example's `0x0E`/`0x0D` ops now dump as
`branch_screen`/`npc_write`.
**Fix**: re-save the example project through the Document and prove the
compiled bytes are identical (only `; name` comments move).
**Rule**: naming an opcode is a data migration of every project that used
its raw form — re-save the example in the same session.

### PyBoy: a choice box is on screen before it takes input (S101)
**Symptom**: scripted "UP, A" at the YES/NO box answered NO (or nothing),
and a pixel test "found" the box on a sandy floor.
**Root cause**: the box is drawn a few frames before the cursor accepts
input; the detector looked for dark pixels, which the floor pattern has.
**Fix**: detect the box as a mostly-cream region with dark glyphs, then
wait ~90 frames before UP / A (scratch `d1.py answer()`).
**Rule**: drive menus by state (text-box / cursor RAM or a strict pixel
signature) with a settle delay, never by fixed frame counts after A.

### The delivery zip mirrors the repo — no extra folder level (S101)
**Symptom**: the user's usual `rsync -av "…/S101_delivery/" repo/` put
every file under `repo/files/…`; the editor still said S100r3.
**Root cause**: the S101 zip nested the repo tree in a `files/` subfolder
(and carried the test ROM) — against SESSION_PROTOCOL "Delivery format"
(wrapper folder = repo root; ROM delivered separately).
**Fix / Rule**: build the zip from the protocol text every time:
`DWM-S<NN>-<slug>-changed-files.zip` → one wrapper folder whose inside IS the
repo root (+ APPLY_THESE_CHANGES.md); the `.gbc` goes out as its own file.

### "Flags changed" can be the RAM byte you poked (S101 r4)
**Symptom**: every castle-arrival trial reported flags $0240-$0247 changed —
it looked as if each King speech advanced the story.
**Root cause**: the flag bitfield $D99B+ overlaps RAM variables; flags
$0240-$0247 ARE the byte $D9E3 the trial itself set (EVENT_FLAGS "poisoned"
rows).
**Fix / Rule**: before reading a flag diff, mask the flag indices that alias
a RAM variable the test writes (EVENT_FLAGS lists them); and scan the ROM for
every reader of a variable before naming it ("story progression counter"
had exactly two readers).

## S102 — own animated tiles: fix the limit, prove timing with a broken twin

### A UI that needs a page of caveats is exposing an engine limit — remove the limit
**Symptom** (user): "This is NOT UI friendly. I dont … understand the budget,
how it works … I have NO understanding why you built in a drop down list for
importing animations when I want to mostly make them myself." Their two-part
cloud stopped half-way: animating the second cell took over the first's pairs.
**Root cause**: S99 modelled the ENGINE's limit (a room replays one vanilla
room's handler: fixed slots, hidden partner frames, fixed rhythm) and showed
it to the author as a source list, pair counts, take-overs and split moves —
seven rounds of explanations for a limit nobody asked for.
**Fix**: a new engine (bank $6C) that copies authored frames into any slot
at any speed; the UI talks about cells, frames and speed, and its budget is
three plain numbers (load %, free tiles, frame storage). The old model stays
behind one button.
**Rule**: when the explanation of a limit keeps growing, spend the next
session measuring whether the limit is real (here: HDMA unused, ~40 scanlines
of headroom, VRAM bank 1 empty) before writing more explanation.

### Prove a timing-sensitive VRAM path with a deliberately broken twin
**Symptom**: the GDMA copy must never run in mode 3 (VRAM blocked); an
emulator that never blocks would pass a wrong implementation.
**Fix**: `tools/sameboy/dwmcheck.c` (SameBoy core, boots the user's save,
warps, compares every animated slot with its authored frames every frame) +
the same check in PyBoy; then a ROM with the HBlank wait patched out (`jr nz`
→ `nop nop`): 631 (SameBoy) / 581 (PyBoy) bad tile-frames; the real build 0.
Both emulators DO block mode-3 writes (a session-internal assumption that
PyBoy does not was wrong — DOC_AUDIT S102).
**Rule**: a "timing is safe" claim is proven only when a deliberately broken
variant FAILS the same check; otherwise the check may be blind.

### deleteLater'd widgets still paint — hide and unparent before rebuilding a row
**Symptom**: the frame painter was a grey box; only the frame buttons showed.
**Root cause**: `_rebuild_frame_btns` removed the old buttons from the layout
with `deleteLater()` (still alive, still children until the event loop runs)
and created new ones without a parent — some sat at their default 640×480
geometry over the painter.
**Fix**: `hide(); setParent(None); deleteLater()` and create with the parent.
Found by listing the container's children with geometry, not by staring at
the screenshot.
**Rule**: when rebuilding widgets inside a live layout, detach the old ones
immediately; to debug "invisible" widgets, dump `findChildren` geometry.

### An operation keyed on what the canvas shows must check it belongs to the target
**Symptom** (test): an animation made in room "Flip test" recorded another
room's layout (`farm_castle_water_s0`) and repointed ITS cells.
**Root cause**: the test created the room straight on the document (no
renderer refresh), so the canvas still showed the previous room's layout id
while `current_room()` was the new room; the op trusted the canvas.
**Fix**: `add_tile_anim` refuses a layout the room does not draw; the tab
refuses a selection whose layout is not the room's; the test refreshes the
renderer like the GUI's New does.
**Rule**: when an edit takes "where" from the view and "what" from the model,
assert they agree before writing — a stale view must fail loudly, not edit
another object. (Also recurred: the S99 r7 rule "the check and the operation
share one model" — the free-tile count differed for rooms still on a vanilla
sheet until both used `_free_anim_tiles`.)

## S103 — tables become regions: anchors, overlapping tables, and old tools that still write

### A table turned into a generated region can still hold other code's labels
**Symptom**: the first build with `MonsterInfoTable` / `EncounterPoolData` as
generated regions failed to link: `Unknown symbol "Jump_003_68ab"`,
`DataMon_59d0`, `EncounterDataTable_1` …
**Root cause**: mgbdis put labels INSIDE the tables because other bytes in the
bank (mostly data decoded as code) jump or call there; replacing the hand
text dropped them.
**Fix**: before wrapping a table in markers, list every label inside it that
anything outside references (`region_labels` scan); the emitter re-emits each
at its byte offset (`gamedata.ANCHORS`, a row it falls into is split into db
chunks).
**Rule**: a region's labels are part of its interface — census the in-region
labels referenced from outside BEFORE generating the region, and keep them.

### Two tables can share words — change the data, not the pointer
**Symptom**: the library recipe strings looked like a plain pointer table
(entry = species + 5); repointing species 0's string is what the randomizer
does.
**Root cause**: the bank $4D mode table ($4007, entries 3-10) overlaps the
recipe table ($400B = entry 5): species 0-5's pointers ARE the mode 2-7 bases.
**Fix**: every English recipe string is exactly one 19-byte slot, so the
compiler rewrites strings in place and never touches a pointer.
**Rule**: before repointing an entry of a table, check whether its words are
also read as another table (overlapping bases); prefer a same-size in-place
data change when the format allows it.

### When the compiler takes a region over, retire every tool that wrote it
**Symptom** (found by reading, not by breakage): `build_breeding.py
--emit-family`, `build_family_reassign.py --emit` (which rewrote the WHOLE
bank_003 from the clean disassembly), `build_library_table.py --emit` and
`build_new_species.py` (bank_014 regenerated from the clean file — it would
erase the S101 divert) all still wrote the bytes the new regions own.
**Fix**: those paths now stop with a "RETIRED S103" message naming the
project.json section; their `--selftest`s stay in verify check 5.
**Rule**: a region has exactly one writer. When ownership moves, grep every
tool for the file it writes and close the old path in the same session.

### A "weight" byte that makes the game hang
**Symptom**: pool +20..+24 were documented as selection weights; editing
them like weights can freeze the game.
**Root cause**: they are per-slot MAX COUNTS; the 2nd / 3rd monster is
re-drawn until a slot accepts it, so a pool whose first draw has max 0 and no
slot allowed twice loops forever (PyBoy: 28,257 passes, no battle).
**Fix**: decoded the whole pool record; the compiler refuses such pools.
**Rule**: before exposing a byte as an editable number, find the loop that
consumes it and ask what value makes that loop never end.

## S104 — adding an 11th family: sentinels, twin tables, and a finding that did not reproduce

### "Entry N+1" of a vanilla table may already mean "none"
**Symptom**: after the 11th family was wired, the pedigree page drew the
Spirit icon for every UNKNOWN parent (Darkdrium's DAD/MOM lines). It had
been doing so since B9 (S28) — the whip then sat on $19.
**Root cause**: bank $07 `jr_007_69ac` prints family `$FF` as text mode 4
id **10**; vanilla's mode-4 table has 11 entries and id 10 is the EMPTY
string. The table's extra slot was the "no family" sentinel, and B9's
relocation gave that id to Spirit.
**Fix**: the request now asks for id 11 (the relocated table points ids
11-15 at the same empty string).
**Rule**: before giving index N to a new member of an N-entry family table,
decode what index N already holds in vanilla and grep for code that loads
N as a constant (`ld a,$0a` + the table's mode) — an "extra" entry is often
a sentinel.

### A clamp on one reader is not a fix for the family of readers
**Symptom**: B9 clamped family 10 at the bank $01 icon DMA (ClampFamIdx);
the byte-identical table in bank $0A ($0A:$46B5, the arena / shrine / egg
lists) was never clamped and read code bytes as a gfx id.
**Fix**: one bank-$6D answer per question (icon gfx, text group, default
name), all readers far-call it; the vanilla tables stay in place, dead.
**Rule**: when widening an index, search the ROM for every copy of the
table's BYTES (not just its label or address) — twins are common.

### A recorded runtime finding can be wrong; re-measure before building on it
**Symptom**: KEY_LESSONS/BREEDING_SYSTEM said font byte $1A "is blanked by
the menu at runtime (not fill-immune)", so Spirit overwrote the ??? glyph.
**Finding**: with the bank-$41 mode-4 Spirit string set to "$1A", PyBoy
shows the glyph on the INFO page and the library tab strip (S104). The old
failure was not reproduced; the ??? glyph is vanilla again.
**Rule**: a "does not work at runtime" note without a reproduction recipe
is a hypothesis. Re-measure it when a design depends on it.

### Stub-calling a routine from WRAM beats menu hunting
**Symptom**: reaching the breeding / arena list screens by button presses
cost many attempts (warp spawns on exit tiles, NPCs present only at some
steps).
**Fix**: write `di / set bank / call <routine> / jr $` into WRAM, set PC
there between ticks, run a few frames, read RAM/VRAM (`/tmp` helper in
S104: `run_stub`). Used for `$16` entry 3 (breeding), `$09` LoadFld9_688e
(default name), `$04` opcode-$2D body and `$0A` LoadFldA_4610 (list icons),
each compared old build vs new build.
**Rule**: for a fork deep inside a UI flow, prove the fork's contract by
calling its enclosing routine directly with the RAM it reads; save menu
navigation for what only the screen can show.

### A buffer rename must move its writers AND its readers (S104 r3)
**Symptom**: user: looking up a Spirit monster in the library froze. In
PyBoy every tab listed DrakSlime, SpotSlime … and a lookup opened species =
the list INDEX; only the Slime tab looked right (its ids 0-19 are in order).
**Root cause**: vanilla has ONE list buffer ($C0D8) for the roster lists and
the library list. FX1 (S71) moved every bank-$12 READER to wMonList ($D001)
for the 40-slot roster, but the B7 library writer `LibScanByFamily` kept
writing $C0D8 — the library read the roster list. A Spirit lookup landed on
an unseen species id and printed text id $FF (mode 0) → garbage pointer →
text never finished (the S29 freeze class).
**Fix**: `LibScanByFamily` writes wMonList (same-size `ld hl`), restoring the
vanilla one-buffer contract.
**Rule**: when relocating a shared buffer, list every writer and reader of
the old address across ALL banks (not just the feature you are moving) and
move them together; a "lists look right on the first tab" test is not a test.

### A "proven no-op" that depends on call ORDER is not proven (S104 r4)
**Symptom** (user): the save file was "wiped" after a reset; after CONTINUE
the top row of the screen was wrong. PyBoy reproduced it from a clean save
on the S103 and S104 builds alike: save at the farm, save again in the
castle, CONTINUE, reset → no save (new game).
**Root cause**: FX1 (S71) snapshots the extended farm in 32-byte chunks; the
94th chunk also carries 28 bytes of the tile-buffer image $BCC8-$BCE3. The
design note called restoring them "a proven no-op" because those bytes
"only change at explicit save". But SaveGameState writes the main image
(which triggers the snapshot commit) BEFORE the $C300 -> $BCC8 tile block,
so the snapshot always holds the PREVIOUS save's tile row. CONTINUE put it
back into bank 0 (and then into $C300 — the glitchy row) without redoing the
checksum, which covers $BCC8 → the next boot rejected the save.
**Fix**: the R4 restore stops at $BCC7 (93 chunks + a 4-byte tail copy).
**Rule**: when a design argument says "these extra bytes are always equal
at time X", check the ORDER of the writes that make them equal; a snapshot
commit inside a multi-block save sees only the blocks written before it.
And test save → save somewhere else → load → reset, not just save → load.

## S105 — purging POC content: whole-ROM diffs, borrowed addresses, engine code naming project content

### A purge audit is a whole-ROM diff of a real project, not a list of remembered edits
**Symptom**: the S103 read-only audit of "POC content in every build" listed
Gorbunok, the ??? icon and the S12 mirror — and missed the S21 Dracky → "Clam"
battle sprite that had been in `patches/bank_036.asm` since 2026-06-19 (every
patched build fought a clam). TOOLS_AND_DATA even said the patched build was
"CLEAN" of the clam swap (it meant a different, bank-$7E swap).
**Fix (S105)**: built the user's project, diffed EVERY byte against the original
ROM, named each run with the build's `.sym`, and classified run by run
(mechanism / project content / leak). That found the Clam and the ChopClown /
Grendal bytes below. The acceptance is now a test: a BLANK project's build equals
the original ROM at every purged site (test_compiler --rom).
**Rule**: "what leaks into every build" is answered by building an empty (or the
user's) project and diffing the whole ROM — never by recalling which sessions
edited what.

### A "slot past the end" of a short table is another table's data
**Symptom** (found by the S105 diff): every patched build since S34 drew Grendal
upside-down in green and ChopClown in the wrong palette as followers.
**Root cause**: new species 224's walking layout was installed by WRITING a
pointer at `$11:$407f + (224−$80)*2 = $413F`. Bank $11's level-1 table has only
87 entries and is followed directly by the 87-byte attr table — `$413F` is
ChopClown's and Grendal's attr bytes. The S34 note even said the write "lands in
the attr-table region … not a free slot", and shipped it anyway.
**Fix**: nothing is written there any more; `NewAttrHandler` (already the first
thing both bank-$11 entries run) rewrites HRAM `$C7` to a DONOR species' index,
so the lookup reads the donor's own pointer. PyBoy: ChopClown / Grendal OAM attrs
back to vanilla, Gorbunok's follower OAM identical before/after.
**Rule**: before writing an index that lies past a table's real count, name the
table and the INDEX that owns those bytes. If it is someone else's data, redirect
the READ (index or pointer), never write the slot.

### Engine code that names project content by number breaks every other project
**Symptom** (measured S105): in the user's project, casting Anchor soft-locked
the game — a script stayed active (counter stuck at 8) and the player could not
move; no dialog appeared.
**Root cause**: bank $72 (hand engine code, in every build) armed script type
`$71` / ids 2-5 = the EXAMPLE project's medal_vault room. The user's project has
no room `$71`, so `CustomScriptRead` indexed past its master table and ran
garbage. The S73 doc had flagged "that constant must follow" — for the example
only.
**Fix**: the skill's dialogs ship with the compiler (`editor2/core/
skill_scripts.json`, script type `$FF` → `SkillScriptPtrTable` in every build).
**Rule**: hand/engine code may reference only data that is built into EVERY
build. If a feature needs content, ship the content with the engine (or make it
project data with a validator) — never a custom mapID / script index / text id.

### Growing an enum: grep the old count in every range check
**Symptom**: the gamedata shadow validator missed a special recipe shadowed by
an earlier `[Spirit × …]` entry.
**Root cause**: S104 made Spirit family 10 (code `$FA`), but `Gamedata.fam_code`
kept `f <= 9`, so a Spirit species had "no family" for the checks — while the
game's scanners convert it to `$FA`.
**Fix**: `f <= 10`; test_compiler proves the old code misses the case and the new
code catches it.
**Rule**: when an enumeration grows (families 10 → 11), grep for the old bound
in every form (`<= 9`, `< 10`, `cp $0a`, `range(10)`) across code AND tools.

### A compiler's output folder is an overlay — delete what it no longer writes
**Symptom** (S105 G3): after the follower-fork regions of banks $09/$0B/$18/$59
were retired, the example build still assembled the OLD forks (threshold 224,
one-entry tables) — only four of the eight forks changed in the ROM diff.
**Root cause**: `builder.build_rom` copies EVERY file in `<out>/patches` over
`patches/`; `write_outputs` only wrote files, so a bank the compiler used to
emit stayed in the build folder and silently replaced the hand overlay. A user
project's build folder would have done the same after an editor update.
**Fix**: `compiler.write_outputs` deletes files in `<out>/patches` that the
current build does not generate.
**Rule**: any generated-files directory that is layered over sources must be
rewritten as a WHOLE (stale files removed), and a ROM diff after retiring an
output must show every site you expected to change.

### Fixed-count padding blocks region growth
**Symptom** (S105 G3): a 3-species project failed to assemble — bank $12 "grew
too big" — though the bank had 714 free bytes.
**Root cause**: the free bytes were 714 literal `nop` lines at the end of the
file; the compiler region `gd_library_grouping` above them grows by one byte
per new species, and the fixed nop count pushed the section past $8000.
**Fix**: `ds $8000 - @, $00` (identical bytes), and a 19-species build in
test_compiler --rom proves every bank still fits.
**Rule**: after a compiler-owned region that can grow, pad with `ds <end> - @`,
never a counted run; test the maximum configuration, not only the example.

### Test fork semantics by running the ROM's own bytes
**Rule** (S105 G3): for small straight-line forks, a 40-opcode SM83 subset
(`MiniSM83` in test_compiler) that executes the BUILT ROM over every input id
catches threshold / base / table-address mistakes that byte diffs and one-id
PyBoy runs miss (mutation check: changing one fork's `cp $da` back to `$e0`
fails ids 221-223 exactly). PyBoy then proves the UI paths end to end.

### Audit tables inherit their author's mislabels
**Symptom**: `tools/map_species_slots.py` lists four "top-range special-case
gates" for ids 221/222/223 (bank $5F clears for 221/223, $57/$58 special-case
221) — which would have made 221-223 unusable for new species.
**Root cause**: all four ladders compare `$db8a` / `GetPresentId`, a SKILL id
(S31 had already said so in MONSTER_DATA N6; the tool's labels were never
updated).
**Rule**: before trusting a "gate" list, read what register/RAM the compare
actually tests.

## S106 — the Monsters tab: a decoder checked by eye, a census that inherits its build, labels from the consumer

### A decoder is verified against the real routine over the whole corpus, not by looking at three pictures
**Symptom**: rendering the original battle poses for the Monsters tab gave
cream stripes and solid colour fields around every monster — although S22 had
recorded "extracted sprites render correctly (Slime/Dracky/Anteater verified)"
and S22 / MONSTER_DATA explained the oddities as a "shared VRAM tile pool".
**Root cause**: the decompressor ($00 `WaitDMATransfer`) re-checks every copied
source byte: at/after the payload's end it wraps 4 KB down and, landing below the
destination, writes 0 (`TextMakeVisible`) — then the next byte reads the stream's
own output. `dwm/sprite_codec.decode` returned 0 for the WHOLE copy. Vanilla
battle streams open with `$FFF, 96` (= one 0, then "repeat the last 2 bytes"),
so 213 of 221 battle and 49 walking streams decoded wrong. The "pool" never
existed; `tools/decompress_tiles.py` had the right rule all along.
**Fix**: decode per byte like the game (+ 8-bit extended length); PyBoy stub-calls
the real routine for all 442 streams (`tools/census_lz_decode.py`: 442 equal, and
none changes when the VRAM below the destination is $00 vs $AA); data regenerated.
**Rule**: a codec is proven by running the game's own routine on EVERY input it
will ever see and comparing bytes — with a perturbation (here: the bytes outside
the destination) that would expose a hidden dependency. Two decoders of one format
in a repo is a smell: diff them before trusting either.

### A census captured on build X carries build X's bugs
**Symptom**: the new walking-sprite renderer disagreed with the S101 PyBoy census
on exactly two species, ChopClown and Grendal.
**Root cause**: the census was captured on a pre-S105 build, which had those two
species' attr bytes overwritten (S105 fix); the renderer reads the original bytes.
**Rule**: an emulator capture is ground truth only for the build it ran on — record
the build md5 with it (the census does) and re-check outliers against that build's
known defects before "fixing" the code that disagrees.

### Label an enum from the code that consumes it
**Symptom**: MONSTER_DATA called resistance level 0 "weak" and 2 "normal" (and so
would the Monsters tab have).
**Root cause**: the labels were guessed from the FAQ letters; the damage ladders
(S78, simulator-validated) say 0 = full effect, 1 = ×0.85, 2 = ×0.5, 3 = immune.
**Rule**: before showing an author what a value means, find the reader that turns
it into behaviour (here `CheckTargetGuardA`) and label from that.

### Only delete files git does not track
**Symptom**: clearing `__pycache__` with `find … -exec rm -rf` deleted tracked
`.pyc` files (the repo committed some — S108: removed from git, `__pycache__/` and
`*.pyc` are in `.gitignore` now).
**Fix**: restored each with `git show HEAD:<file>`; caches are kept out of the tree
with `PYTHONDONTWRITEBYTECODE=1`, and cleanup uses `git ls-files --others`.
**Rule**: clean up by asking git what is untracked; never by directory name.

### S106 r2 — a "fixed" palette entry can still be a usable colour
**Symptom** (user): Goldhorn (Estark) in battle had lost its white sword edges and
highlights — "I am guessing you somehow minus background colour within the
sprite?"
**Root cause**: the battle palette is [c0, c1 = cream forced by the engine, c2,
c3 = black]. The import treated "forced" as "background only" and fitted the pose
to black + 2 colours, so white merged into gold. Every original pose (215 / 215)
draws its white / cream parts with c1 — a forced colour is still a colour.
**Fix**: nearest of {black, cream, c0, c2} with c0 / c2 fitted; in-game ==
preview 2304 / 2304 px on all three demo poses.
**Rule**: before deciding how many colours a format offers, count what the
ORIGINAL data uses each index for (here: enclosed cream pixels in all 215 poses),
not what the docs call the index.

### S106 r3 — a checker that crashes must still say why
**Symptom** (user, fresh clone): "BUILD FAILED: crash-config validation failed:" and
nothing after it.
**Root cause**: the validator read `data/DWM-original.gbc` unguarded; on a clone
without the ROM it died with a traceback on stderr, and the builder showed only
stdout.
**Rule**: a build step's failure message must include stderr, and every file a
tool needs is checked with a plain-language error naming where it must be.


## S107 — re-arting the originals: probe labels, a table that moved, a format without an escape

### A probe label is a GLOBAL label — it re-scopes `.local` labels
**Symptom**: the first probe build of bank $06 failed to link: `Unknown symbol
"Lprobe_3925.notBattle"`.
**Root cause**: the probe-build method inserts `Lprobe_N:` before every code
line; rgbasm scopes `.local` labels to the last GLOBAL label, so a probe between
`FieldStateDispatch:` and its `.notBattle` turned `jr .notBattle` into a
reference to `Lprobe_N.notBattle`. Older probe tools ran on banks without local
labels.
**Fix**: lines whose scope (up to the next global label) defines or uses a
`.local` label are not probed (`tools/resection_monster_art_tables.py`).
**Rule**: a probe must not change how the source resolves — skip local-label
scopes, and always assert the probe build is byte-perfect before trusting it.

### The same table can sit at different addresses in the two trees
**Symptom**: the label census of the art regions put bank $0B's fake labels 96
bytes "early" in the patched build.
**Root cause**: the patched bank $0B is laid out differently since S14 (shared
helpers); its follower table is at `$4914`, the clean one at `$4974`. Same bytes,
different address.
**Fix**: region anchors are OFFSETS from the region start; ROM checks find each
table by its label in `game.sym`.
**Rule**: in patched banks, address tables by label (sym), never by the clean
address — and compare bytes, not addresses, when proving a re-section neutral.

### A literal stream needs one unused byte value (S107)
**Symptom** (test): `literal_stream` raised on a 576-byte payload using all 256
byte values; the sheet dialog would have crashed.
**Root cause**: the LZ format has no escape for the run marker; a literal copy
needs a marker the payload never uses, and a compressed stream can only produce
the marker value by copying an earlier copy of it.
**Fix**: literal if possible, else an ordinary LZ stream, else a plain message
("move or shrink a box by a pixel").
**Rule**: before relying on a format's "store anything" path, find the input it
cannot represent and give the author words for it.

### A mirrored B frame looks "still" — check animation as changing tiles (S107 2b)
**Symptom** (user, 2a ROM): "When you changed healer parent sprint in library it
is STILL. Vanilla behaviour is MOVING."
**Root cause**: 2a packed all new walking art for layout 0, whose down_B / up_B
are the A frame X-flipped. The 2a check counted "two OAM states" (flip on / off)
as animation; for a left-right symmetric monster those two states draw the SAME
picture. The sheets have real B frames (20 of 26 on bug.png differ from a mirror).
**Fix**: 2b — pack the sheet's six frames for any of the 155 layouts, ranked by
pixels drawn differently; the icon now alternates different tiles (PyBoy).
**Rule**: "it animates" means the drawn PIXELS change between frames, not that
the OAM attributes do — compare rendered frames, and compare against what the
vanilla monster does.

### A new module name can be an existing module (S107 2b)
**Symptom**: writing `editor2/core/layouts.py` for the walking layouts silently
replaced the room-layout packer of the same name (P3.2, imported by six modules);
the Write tool's "updated" (not "created") was the only hint.
**Fix**: restored from git at once; the new module is `walk_layouts.py`.
**Rule**: before creating a file, `ls` / glob the target path — a generic name
(`layouts`, `art`, `tiles`) is likely taken in a project this size.

### On CGB the FIRST metasprite entry is on top (S107 2b)
**Symptom**: the editor's walk preview drew overlapping entries last-on-top;
137 of the 930 vanilla frames overlap.
**Root cause**: the draw loop writes entry k to OAM slot `[$cb]+k`; on CGB the
lower OAM index wins where two sprites' opaque pixels overlap.
**Fix**: renderers draw the entries in reverse (entry 0 last); the packer's error
uses the same order; the per-entry Y-flip bit (one entry in the ROM) is honoured.
**Rule**: a sprite renderer must follow the hardware's priority rule, not list
order.

### Audit a table family by its DATA, not by the code you already know (S107 2c)
**Symptom**: S104 "audited every reader indexed by family" and forked two
10-entry family-icon tables; a saved Spirit party member still stalled the
JOURNAL screen.
**Root cause**: two more copies of the same table (`$07:$62AB`, `$0A:$6013`)
sat in code-decoded bytes, read by `ld hl, $62ab` with no label — invisible to
a label / caller search.
**Fix**: search the ROM for the table's BYTES (the word run `$2E03 … $2E0C`):
four hits, all forked; the two new ones re-sectioned with labels.
**Rule**: before declaring "every reader handled", search the ROM for the data
signature of the table itself; each hit is a reader to account for.

### A PyBoy run that never returns is a measurement (S107 2c)
**Symptom**: scripts that opened the JOURNAL with a Spirit party member hit the
10-minute timeout; the same script with a normal save finished in a second.
**Fix**: bound every run (`timeout`, frame budgets, stub calls checked for
return within N frames) and log the PC: the stub-called routine sat in the
ROM0 decompressor (`$1593`) on a garbage gfx id.
**Rule**: when an emulator run stalls, bisect with a bounded stub call of the
suspect routine — "does not return" is the bug, not the harness.


## S108 — renaming the originals: a modelled map, comments that inherit it, blocks kept in place

### An id map is measured by running the game's resolver, not modelled
**Symptom**: the Dialogue tab needed every text with its id; `extracted/text_id_map.json`
(2,061 entries, "structurally identical", used for 6,520 script-bank previews) said id
$0000 was "Milayou... zzz." — the new-game intro shows "Milayou:Terry! Wait! It's time
for bed!".
**Root cause**: the dump modelled the cascade: a fixed pointer-table base $400B (bank
$42's mode-0 table starts at $4009), a guessed per-page index rule, and nothing about
the corpus banks' entry 0 forwarding the upper part of each id range to an overflow
bank ($1A $1B $1F $21 $22 $3F $18 $4F — 1,177 ids). 62 of its 2,061 entries matched.
**Fix**: `tools/dump_dialogue.py` stub-calls the ROM0 `TextBankDispatch` for all 2,560
ids in PyBoy and reads the text engine's own result ($C824, $C82D/E); the intro
screenshot confirms id $0000. text_id_map.json is derived from it.
**Rule**: when a value comes out of a chain of game routines (dispatch → bank entry →
forward → table), get it by running the chain over EVERY input and reading the result
— a re-implementation is a hypothesis, and "structurally identical to the last dump"
proves nothing about the game.

### Generated annotations inherit their generator's data bugs
**Symptom**: the script banks' `; Text $XXXX: "…"` comments read as authoritative and
were wrong for most of the 6,520 sites; bank $47's T1 re-section started one string late.
**Root cause**: both were generated from the faulty map; nobody re-checked a comment
against the screen.
**Fix**: `tools/refresh_script_text_comments.py` re-derives them from the measured map
(comments only, clean build byte-perfect); the comments now carry `$bank:$addr` so a
reader can check one.
**Rule**: when you correct a data file, grep for every tool that turned it into SOURCE
(comments, labels, region bounds) and regenerate those too in the same session.

### Make a variable-length table editable by keeping its labels, not its addresses
**Rule** (S108 design, test-proven): the name / nickname / description blocks are
emitted first-fit in id order under the clean tree's labels; a string that no longer
fits keeps its label but moves to free space. No pointer table changes, an unedited
project is byte-identical, and a rename that grows by one byte spills only the last
string of its block (the strings after the rename shift; their labels follow).

## S109 — the arena editor: a stub that resumes, a tail anchored by length, flags that `dec` does not set

### A stub call into a running game must hand control back, not park it
**Symptom**: stub-calling a bank routine from WRAM (`di`, call, `jr $`) froze the game
afterwards — the next battle / room never ran, so nothing after the call could be measured.
**Root cause**: the stub left PC parked with interrupts off and the old ROM bank switched
out; the game's own frame never resumed.
**Fix**: the stub pushes AF/BC/DE/HL, saves the current bank (read from the bank's own id
byte at `$4000` — true for the code banks and every custom bank, NOT for `$20`/`$40` or
vanilla-empty banks), switches, calls, restores the bank + registers and `jp`s back to the
PC it replaced (PYBOY_DEBUGGING "S109 techniques").
**Rule**: a stub call is an interrupt you inject — it must leave every register, the bank
and the PC as it found them, or the measurement after it is of a broken game.

### Anchor a re-section's END by length when the text repeats
**Symptom**: `tools/resection_arena_menu.py` truncated the PATCHED bank_009 (restored from
`git show HEAD:`) — its end anchor `ld a, [$c905]` matched an earlier occurrence in the
patched file.
**Fix**: the patched tree's end index = `len(new_lines) − (len(clean_lines) − clean_end)`
(the tail after the region is identical in both trees), and the tool re-reads HEAD when the
patched file is already processed.
**Rule**: in a tool that edits both trees, find the region once in the clean tree and map
it into the patched tree by the shared head/tail, never by searching for an instruction
that can occur twice; probe-build both before writing.

### `dec a` does not set carry
**Symptom**: `ArenaTeamFixup`'s first draft `dec a / ret c` meant "size 0 → leave"; MiniSM83
showed it fell through with A = $FF.
**Rule**: on the SM83 `inc`/`dec` (8-bit) leave C untouched; test zero BEFORE the `dec`
(`or a / ret z`). The ROM-execution test caught it — run new engine code from the built
ROM over every index, not only the ones the demo uses.

### Hiding an arena monster = the resolver's own "nothing" value, not a new branch
**Rule** (S109, PyBoy): the Arena Battle room's NPCs `$F0-$F3` draw from the display list
`$D7CA`; a draw id `$FF` gives sprite `$FF`, which bank $0B `Call_00b_4839` already treats
as "not drawn" (vanilla `SetBtl_67ae` uses it for the coliseum). The team-size engine
writes `[$FF, $00]` into the absent slots' entries and needs no room-script change. The
same rule makes species 239 (draw id 239 + $10 = $FF) undrawable — refused as a master.

### A catalog category is a hint, not a range check
**Symptom**: the master picker offered `$E0`/`$E1` (the S91 NPC sprite catalog lists them
'normal').
**Root cause**: `$E0-$E3` are special only as an NPC's OWN sprite byte (bank $0B tests them
before the display-list branch); a display entry's draw id goes straight to the sheet table.
**Rule**: derive a picker's legal set from the CODE PATH the value takes (here: ids < $E0 +
the ids vanilla masters use), and say why in the module.

## S110 — the Skills tab: who chooses the action, a stall claim that did not reproduce, hand edits hiding in a region

### Under FIGHT the action is chosen at ACT time — force the skill every frame
**Symptom**: the first looks-like census (222 donors × 7 borrowers) came back "all ok" —
and was void: the borrowers never cast. "Slib attacks!" in the screenshots.
**Root cause**: with FIGHT selected the party AND the enemies pick their action when they
ACT (act state $18 = bank $57 entry 0, the AI machine) and overwrite the queue `$DCEC+`;
the rig forced the queue only outside phase 7, so the AI replaced the forced skill with
Attack. Forcing the TARGET bytes every frame instead breaks group skills (phase 7 steps
the queue target per victim).
**Fix**: force the SKILL bytes every frame, the TARGET bytes (and keep-alive HP / MP)
only in phases 4 ≤ `$D9EC` ≤ 6; count an act as (`$D9EC` 7, `$D9ED` 1, `$DB8A` = the
skill, `$DB88` = the caster) — the moment the MP is charged.
**Rule**: a rig result is only as good as its proof that the forced thing HAPPENED —
assert the act (and look at one screenshot) before trusting any "ok".

### A remembered "X stalls" is a claim about one path
**Symptom**: S74's note "HealMore's look stalls" would have refused 4 donors and every
cross-side look.
**Root cause**: it was measured on the CUSTOM-skill presentation path (bank $72 / the
cast-anim slot), not on stock skills lending a look through `GetPresentId`.
**Rule**: re-measure a hazard on the path you are building before turning it into a
validator; the corrected census (1,554 battles) found no stall, so nothing is refused and
the two real effects (other-side looks show nothing; summons only blink) are warnings.

### A compiler region can hide a hand edit
**Symptom**: the first `gd_skill_names` build failed `Unknown symbol SkillName_215_BugCut`.
**Root cause**: S44 had renamed skill 215 by hand INSIDE the names block (label
`SkillName_215_BugCut`, "BugCut" + 3 `$F0` pad); the region emitter (vanilla labels)
could not see it.
**Fix**: patches/ back to the vanilla line; the rename is example-project data
(`gamedata.skills.215.name`) — the pin moved because the names after it no longer carry
the pad.
**Rule**: before turning a block into a compiler region, diff the patched block against
the clean one; every difference is either project data or engine and must be moved
deliberately.

### `build_project --apply` rewrites region bodies — keep hand comments OUTSIDE the markers
**Symptom**: an `--apply` run dropped the S110 FIELD MAP header (it had been inserted
between `@BUILD_PROJECT BEGIN` and the region's own comment) and the hand-readable forms
of earlier regions (address comments, S108/S109 notes).
**Rule**: comments that must survive go above `; @BUILD_PROJECT BEGIN`; and `--apply`
is not needed for a patched build to be right (the compiler injects the regions) —
diff before keeping its output.

## S111 — the custom skills as data: every id-indexed table has a length, a census needs a pinned RNG, a copy needs its base's target row

### An id past a table's end reads whatever follows — census EVERY reader before adding ids
**Symptom**: custom skills announced with "casts {skill}!" printed "CleanCut"; their
cast sounds differed between party and enemy casters.
**Root cause**: two id-indexed readers were never forked for ids ≥ $DE: bank $50
`SaveBtl_5ad2` indexes a 4-byte table for ids ≥ $DA (id $E0 read the low byte of
`call ClearSpriteBuffer` = $4E CleanCut), and bank $55 `SfxPresentId` passed custom ids
to the 222-byte SFX tables (the next table's rows; from the last table, code).
**Fix**: both readers bounded (same size / a 33-B `CustomSfxTable`); all per-id tables now
cover $DE-$FE so a new id cannot fall off any of them.
**Rule**: before a new id range flows through an engine, list every reader of that id
(BATTLE_SKILL_SYSTEM §12's census) with its table LENGTH, and measure what an
out-of-range id actually reads — "it worked" can be "it read something plausible".

### A census that compares two builds must pin the RNG
**Symptom**: the element census re-run on the S111 build differed from the S110 run in
one skill (CallHelp: 1 act + a ladder hit vs 2 acts, none).
**Root cause**: the rig left wRNG1 / wRNG2 free; the new build's extra far calls shifted
the rolls, so CallHelp's helper behaved differently. With the RNG pinned (as the clone
census already did) both builds give identical results for all 222 skills.
**Rule**: any census whose result is compared across builds (or used as an A/B proof)
pins the RNG every frame; an unpinned difference is not evidence of a code change.

### A copied skill must be served by its base's TARGET row too
**Symptom**: the first clone test (a Blaze copy at $EA, effect pointer = Blaze's) did not
behave like Blaze.
**Root cause**: the effect handler came from the base, but bank $58's commit-time target
service (`DispatchBoundsStub`, which every action passes under FIGHT — KEY_LESSONS S110)
still routed $EA+ to the S84 "self" row ($6367).
**Fix**: `CustomTargetBaseTable` — a new skill takes its base's row (or the row of a
stock skill with its changed target mode).
**Rule**: "runs the same code" means every per-id dispatch the action passes through —
handler, target service, records, presentation — not just the effect pointer.

### The learn scanner reads the monster's known skills from its RECORD
**Symptom**: a stub call of the custom learn path returned "nothing to learn" although
the prereq skill was in the party's skill list.
**Root cause**: the scanner checks prereqs against the monster record's 8 known skills
at +$29 (level +$4B, exp +$4D), not against the menu's copy at $C0D8.
**Rule**: when driving a scanner directly in PyBoy, set the state it actually reads —
find its reads first (here: bank $06 entry 5).

### A "harmless" default row is only harmless for the ids it was measured on
**Symptom** (S111b, the ratio A/B): Tame and MagicBurn damage landed on the PARTY in the
rig, in the old build as well as the new.
**Root cause**: S84 gave every custom id without its own service the "self" target row
`$6367` ("a harmless target write") — measured harmless for the ids that crashed then, but
MagicBurn / Tame are committed by the act-time AI too, and that row aims them at the caster.
**Rule**: a fallback that changes WHERE an action lands needs a test per id that can reach
it; an A/B that shows the same wrong result in both builds is still a finding — read the
numbers, not only the equality.


## S112 — battle animations: measure colours on the SCREEN, use the developers' own viewer, splice data before its readers

### A colour model checked against a RAM buffer is not checked
The mashup's first build showed the wrong colours although the OBJ palette buffer
(`$C7D7`) held exactly the bytes the compiler meant. On GBC the game passes every OBJ
palette through the DMG shade `wObj1Palette` while committing it, in the order
[1, 2, 0, 3] (bank $17's `$440C` offsets 2, 4, 0, 6) — the buffer is an INPUT. Only the
screen shot (PyBoy `screen.image`) showed it. **Rule**: for anything visual, compare the
pixels on screen with the model, not the bytes one step before the hardware.

### Look for the developers' debug mode before building a rig
Game mode 5 is the developers' "Effect" viewer: it plays any animation number on a blank
battle screen, no battle state needed. Driving it made a frame-by-frame census of all 45
animations possible (frames, timing, sounds, tiles, colours) with a negative control —
far cleaner than catching animations inside battles. **Rule**: before rigging a subsystem,
grep the mode / state dispatchers for an unused entry that exercises it.

### Re-sectioning: write the data and its labels before the code that names them
`resection_battle_anims.py` first spliced pointer tables (`dw AnimTimeline_00…`) before
the labels they named existed → failed builds and partial trees (restored with `git show
HEAD:<file> >`). Order: the data blocks and their labels first, then the tables of
pointers, then the code operands; a label added by context must grow its context until it
is unique (identical routines in banks $5C/$5D/$5E).

### A mixin's helper names share one namespace
`AnimsMixin._new_anim_id` silently replaced `TileAnimMixin._new_anim_id` (same Document,
MRO), breaking the tile-animation ids. **Rule**: prefix a mixin's private helpers with its
subject (`_new_battle_anim_id`) and grep the Document's bases for the name.

## S113 — breeding: test the whole creation path, moved indices hide in writers, read addresses from the .sym

### A model of the resolver can be perfect while the egg is wrong
The Python resolver matched the game's `BreedResolveOffspring` for 49,056 calls — with
the parents' plus / level read from roster slots 0 / 1, as the census set them. The REAL
caller, `BreedCreateOffspring`, passes slot numbers 20/21 — which FX1 (S71) had turned
into farm slots in SRAM (the staging records became indices 40/41). Every egg since S71
came out +1 and no "+N" recipe could fire, while the shrine's preview (another caller,
with the real slots) still showed the right result. Found only by calling entry 0 with the
real staging records and reading the record it CREATED. **Rule**: a census of a routine
must also drive it through its real caller with the caller's own inputs, and check the
artefact the player keeps (the created record), not the routine's return value.

### When indices move, grep the WRITERS of every slot-number variable
FX1 changed "index writers" for the staging slots in banks $15/$18/$0A/$50/$14, but
`$DA75/$DA76` (`wBreedParent1Slot/2Slot`) are slot NUMBERS written by bank $16 and read
through `GetMonsterDataPtr` — a writer outside the roster walkers. **Rule**: when a
numbering changes, list every RAM variable that holds such a number (wram.asm names,
`GetMonsterDataPtr` callers' `ld a,[...]`) and adjudicate each writer.

### Count bytes from the .sym, not from a hex dump by eye
The first S113 annotation said the gender table and the flag-clear routine sat one byte
below the addresses the code uses ("an off-by-one in vanilla") — a mis-indexed dump
(`$44C4 …` counted from the wrong byte). Writing the claim as `BreedGenderThreshold + 1`
changed the build's md5 and exposed it at once. **Rule**: take addresses from the built
`.sym` (labels added at the boundaries) before claiming an anomaly; the byte-perfect
rebuild is the check that makes such a label claim testable.

### A stub must not live inside the RAM the routine uses
The egg census first put its call stub at `$D700` — inside staging record 2
($D6FA-$D78E): the mate's species read `$16` (the stub's operand byte) → Dragon family,
wrong eggs. **Rule**: before placing a WRAM stub, check the routine's inputs' ranges
(here the two staging records) — the census now uses `$DD40` (battle WRAM, idle at the
title screen).

### A name can be a family and a species
`"Slime"` as a breeding matcher resolves to the Slime FAMILY (family names are checked
first); a test meant for the Slime species changed every slime's eggs. **Rule**: the
editor writes species as ids and families by name; tests use ids for species.

## S114 — encounter lists: a fork must leave the registers its callers relied on, a census of the draw, an A that talks again

### A same-size fork must reproduce the REGISTERS the replaced code left, not only memory
**Symptom**: after replacing the five `EncounterPoolData + number*26 + k` sequences in
bank $01 with `ld hl, wEncListBuf + k` + padding, every list choice matched the model
(633/633) but 2,366 of 15,192 battle draws differed — always the second / third monster.
**Root cause**: the old sequence called `Mul16x8To24`, which leaves BC = 0 (its first
partial product, popped into BC). `LookupEncounterEntry` accumulates the running sum of
the slot chances in B — and the slot-sum site never set B itself: it inherited 0 from the
multiply. After the fork B still held the group-size index (0-2), so the slot sums started
at 0, 1 or 2.
**Fix**: each site writes `ld hl, wEncListBuf + k` / `ld bc, $0000` + pad (same size).
**Rule**: when replacing code that calls a helper, list what the helper leaves in every
register and flag, and check the instructions after the site for reads before writes; a
census of the WHOLE routine (here the battle draw, not only the list choice) is what
catches it.

### Census the draw with the RNG pinned, against an exact model, plus a negative control
The model of the battle draw (`encounters.simulate_battle`) first mismatched 14,855 of
15,192 draws on the ORIGINAL ROM: `CalcEncounterPoolIdx` draws from wRNG2:wRNG1 (L is
loaded from wRNG1), not wRNG1:wRNG2. With that fixed: 0 mismatches; a model with `>`
instead of `>=` gives 1,417. **Rule**: pin the RNG state before each stub call
(GenerateRNG is a pure LCG — nothing else feeds it), compare whole outcomes, and always
run the deliberately wrong model to prove the census can fail.

### In a PyBoy talk, an extra A after the answer starts the talk again
Driving the Den keeper's YES with "A × 8 to close" set the flag and then cleared it: the
later A presses re-opened the talk (the player still faces the NPC) and the next
question, which starts on NO, took the A. **Rule**: after a YES/NO answer advance exactly
the answer's boxes, then wait for `wGameState` 0 and the script flag clear — never A to
close (PYBOY_DEBUGGING "S114 techniques").

## S115 — new gates: widen the readers, not the table; a menu left open is not "no battle"

### Before widening a fixed-size table, count its readers and fork THEM
**Situation**: `GateFloorDataTable` is 32 × 8 B in the middle of bank $16 (tables follow
it); gate numbers past 31 were wanted. **What worked**: a census of every reader of the
table and of `wGateID` / `$C935` (labels, raw addresses, scripts) found exactly two table
readers, both `ld a,[wGateID] / add a ×3 / … adc h` — an 8-bit gate·8, so gate n ≥ 32
silently read gate n & 31 — and showed every other gate-number user was already 8-bit and
table-free. Forking the two 15-byte sequences into one `call GateRowPtr` (same size) that
serves 0-31 from the table and the rest from a compiler-owned bank kept every byte of the
table and its neighbours in place, and the old wrap for any undefined number.
**Rule**: to grow an indexed table, find ALL its readers first; route them through one
accessor (same size at each site) and keep the old behaviour for out-of-range indices —
then a stub-call sweep of the accessor over the whole index range (0-255) proves it.

### A field menu left open by the battle loop looks like "no battle"
**Symptom**: the PyBoy battle loop reported "no battle" after 400 steps on a gate floor.
**Root cause**: the single B press after a won battle had opened the field menu (INFO
page shown) — the walk inputs went to the menu. **Rule**: after a battle press B until
`wGameState` ($C8EB) is 0 before walking again; when a joining boss asks "Choose a
monster back to farm" (full party), the A mash needs a `down` now and then to reach OK
(PYBOY_DEBUGGING "S115 techniques").


## S116 — the Music tab: run the game's code instead of re-implementing it

### When the editor needs a subsystem's behaviour, execute the ROM's code
**Situation**: the editor had to play any song exactly as the game does — vanilla, DWM2
ports, MIDI conversions — and the sequencer's effect handlers (`$Cn`, `$A5`, `$A8`) were
never fully decoded. A Python re-implementation would have needed every handler right and
a census to prove it, and would drift with every engine patch. **What worked**: a complete
SM83 interpreter (`dwm/sm83.py`, checked against the 498,000 SingleStepTests cases)
running the ROM0 engine itself over a 60-line memory map (`sound_engine.Machine`), with
the hardware's register read-back rules where the engine reads them (NR52 bit 2, the NRx2
envelopes). It plays the PATCHED engine too (the census ran the built InitBGM → bank $71
custom path) at ~1.7 M instructions/s — 18× real time for the sound driver.
**Rule**: for a self-contained engine routine (no interrupts, a known memory footprint),
an interpreter over the ROM bytes is the exact model; spend the effort on the census that
proves the footprint (log reads outside it — here only wCurrPlayingBGM), not on
transcribing the routine.

### Hook the routine you replay, not the path you expect to reach it
**Symptom**: the first census compared the game at the instruction after `call
ProcessBGMQueue` with the model after one `frame()` — the game was one driver tick ahead
at random points. **Root cause**: the frame driver is ALSO called from `VBlankReentry` on
lag frames, without the queue pass; a per-VBlank hook missed those ticks. **Fix**: hook the
driver's own entry ($3473) and the queue call, record them as events, replay the events.
**Rule**: when replaying a routine against the game, hook the routine's entry (every
caller) and replay what happened, never an assumed per-frame pattern.

### PyBoy's sound registers exist only with sound emulation on
**Symptom**: NR50 read 0 in PyBoy while the engine had written $77. **Root cause**: with
`sound_emulated=False` PyBoy keeps no APU registers; with it on, reads apply the hardware
masks (NR32 $20 reads $BF), and a CGB read of wave RAM while the wave channel plays returns
the sample being played. **Rule**: compare sound registers with `sound_emulated=True`, as
read back (masked), and wave RAM only while the wave channel is off.

### A doc address that "everyone uses" still gets checked against game.sym
**Symptom**: the first census requests did nothing — `$C8B4` (SOUND_SYSTEM §1's wBGM) is
not wBGM; game.sym says **$C8B7**. Nobody had poked wBGM from Python before. **Rule**: an
address quoted in prose is a claim; take addresses from the build's game.sym (the
KEY_LESSONS S80 grep lesson, again).

### S116b — Qt audio output: feed what fits, at the device's rate, and never drain on restart
**Symptom** (user, macOS): "pressing play on castle theme button 1) stopped early after a few
seconds, 2) I went to press replay and the whole thing froze completely". Headless tests had
only rendered PCM — no audio device ever ran the player. **Root causes** (reproduced on a
PipeWire null sink + read from Qt Multimedia 6.10.3 / 6.11.0's CoreAudio sink): (1) the player
wrote only when a whole 0.25 s chunk fitted in `bytesFree()` — the sink's real buffer can be
smaller (a 0.34 s buffer left 0.09 s of margin; a smaller one never takes another write);
(2) it opened the sink at 32,768 Hz — Qt's macOS sink then sets the output DEVICE's hardware
rate to the nearest one, and a device reconfiguration stops the stream; (3) replay = `stop()`
(drains asynchronously, the stream outlives the call) + delete + a new sink. Also:
PySide cannot deliver `QAudioSink.stateChanged` ("QAudio::State cannot be converted", even
to a lambda), and Qt >= 6.10 returns `QtAudio` enums that never equal `QAudio`'s.
**Fix**: open at the device's preferred rate and resample in the editor; top up exactly
`bytesFree()` every 15 ms (keep the unwritten tail of a partial write); `reset()` (discard)
on ONE reused sink for stop / replay; poll `state()` each tick, compare enums by `.name`,
restart a stream the system stopped; print `[music] …` to stderr. **Rule**: a feature whose
output is a device (audio) is not tested until a real device driver has consumed it — set
up a virtual one (PipeWire + `support.null-audio-sink`) and stress play / replay / stop /
device loss; and when a user reports a hang in a backend you cannot run, read that
backend's source for the version they run (the FFmpeg version Qt prints identifies it).

## S117 — extended flags, gate swirls, shops

### A byte-perfect rebuild does not prove a re-section is right
**Symptom**: the first bank $09 shop re-section (the same splice tool that had done bank
$03) rebuilt byte-perfect — and had turned live shop CODE into `db` rows. **Root cause**:
the splice probe matched assembled bytes to source lines and skipped `.local`-scoped label
lines, so its spans widened past the tables into the code around them; `db` of the same
bytes assembles identically, so the clean build could not notice. **Fix**: both trees
restored from git; `tools/resection_shops_09.py` replaces exact text blocks (each table
quoted verbatim, asserted to occur once) and builds. **Rule**: a re-section is checked by
its TEXT diff (only the intended lines changed: code stays code) as well as the byte-perfect
build; never let a heuristic choose the span in a bank with local labels.

### Every same-size patch gets an address check of what follows it
**Symptom**: the bank $09 ShopBuyStockFill replacement was 65 bytes for a 64-byte hole
(60 nops instead of 59). The build succeeded; `BazaarInventory` and every later bank $09
address moved by one — the BUY / SELL jump tables would have jumped one byte off. **Caught
by** test_compiler's address map (the labels after the patch in the patched game.sym ==
the original's) before any ROM went out. **Rule**: for every same-size rewrite, compare the
address of the next labels (and the bank's last label) against the original build, in a
test — counting nops by hand is where the byte goes missing.

### A mailbox is cleared when the whole interaction ends, not when it is first read
**Symptom**: a project shop sold its own list on the first BUY and the Bazaar's on the
second BUY of the same visit. **Root cause**: `ShopFill` cleared `wShopID` after reading
it, assuming the fill runs once per visit; BUY state 0 runs again every time BUY is
picked from the menu. **Fix**: `ShopFill` only reads; bank $77 entry 1 `ShopClose` (a
same-size call in the shop's close tail, reached by QUIT and by B) clears it. **Rule**:
before giving a script → engine mailbox "consume" semantics, measure how often its reader
runs during one interaction (PyBoy hook count), and clear it at the interaction's exit.

### The op-name table is a migration input
**Symptom**: test_app's first check ("the document model must round-trip project.json")
failed after `'game_action': (0x04, 2)` was added to `scriptgen.OPS`. **Root cause**:
`Document._migrate` regroups every script by `regroup_ops`, which names opcodes from
`OPS`: every raw `["op", "0x04", …]` in an existing project (the example has 17)
became `["op", "game_action", …]` on open — same bytes, but a dirty, rewritten project.
**Fix**: the shop lowering emits `["op", "0x04", 0, $0680]`; `OPS` unchanged. **Rule**:
naming an opcode that saved projects already contain is a schema migration — do it on
purpose (with a note) or not at all.

### Measure what a "simple" visual is made of before designing around it
**Situation**: the user expected NG2 to be "connecting swirly thing to gate, then setting a
flag". Measured first: the swirl is TWO things — still background art and a spinning NPC
object (`$4D`) — and the object disappears because the boss script advances the room's
STEP counter, not because anything tests a flag; and the portal never checks the swirl.
So "stop swirling" = hide an NPC on a flag, which needed a general NPC condition
(`$A0`/`$A1` prefixes) and a way into vanilla rooms' lists (bank $0B `GetRoomDataPtr`, the
single reader) — the same machinery then gave every NPC `shown_when`. **Rule**: dump the
RAM slots and the scripts of the thing the user sees before choosing the mechanism; the
measured structure decides the design, and often generalizes it.

### S117b — PyBoy's screen does not show the 10-sprites-per-line limit
**Symptom** (user, their emulator): in the Portal Hall, walking left / right along the
NPCs' row with 3 following monsters made the bell keeper and the slime vanish. Every
PyBoy screenshot showed them. **Root cause**: hardware — at most 10 objects per screen
line, lowest OAM index first; the player + 3 monsters (OAM 0-15) lined up use 8 of a
line, the first NPC takes the rest. PyBoy draws them all. **Fix**: none in the engine (the
user chose warnings: "Just warning is fine for now, and Ill build around it");
`formats.sprite_budget` warns on the Rooms tab and in the build; the demo hall has one NPC
per row. **Rule**: for anything sprite-dense, model the per-line budget from OAM ($FE00,
y/x/tile, 8×8 or 8×16 per LCDC bit 2) frame by frame instead of trusting screenshots; and
lay demo NPCs out the way the game's own rooms do.

### S117b — Test a colour fix in a room whose colours differ from cream
**Symptom** (user): the new shop's menus in their own custom room took the room's tile
colours. All S117 shop screenshots had looked right — they were taken in the demo hall,
a non-free-colour room whose colour 1 IS cream. **Fix**: bank $77 `ScreenPush` (the bank
$09 screen push) writes attributes in free-colour rooms. **Rule**: the S97 r2 rule again
("list every renderer that relied on colour 1 = cream"): any new UI shown in custom rooms
is checked in a free-colour room (the user's own `free_color1` rooms) before it ships.

### S117b — A vanilla layout assumption that a custom placement breaks
**Symptom** (found while testing the colour fix): after a custom shop, the "Thank you"
box stayed on screen in every custom room. **Root cause**: the dialog box goes to the top
when the player stands in the lower half of the screen; the shop's screens assume the
bottom. Every vanilla shopkeeper is talked to from the upper half. **Fix**: `ShopClose`
re-seats a top box at the bottom (base, tile backup, attribute save). **Rule**: when a
vanilla engine feature becomes placeable anywhere, check the position-dependent branches
its vanilla placements never reach (here bank $06's top / bottom box choice) — and verify
the screen AFTER the feature closes, not only while it is open.

## S118 — the Cutscenes tab: playing any scene from a synthetic state

### Never poke the player's HRAM position to satisfy a script condition
**Symptom**: the census froze on a scene whose path tested the player's X (`$FF92`): the
set-up wrote the tested value straight into HRAM and the game never reached the room.
**Root cause**: `$FF92/$FF95/$FF97/$FF98` are the live player position the field engine
scrolls and collides with; a stray value left it in a state it never leaves. **Fix**:
`cutscenes._apply_pos` turns a position test into WHERE the player is placed (warp
arrival / the side he talks from); HRAM is never written. **Rule**: a scene's conditions
are reproduced through the game's own inputs (warp, walk, talk, flags in WRAM) — never
by writing HRAM a tool did not decode completely.

### A crashed game freezes PyBoy's tick() — put the emulator in its own process
**Symptom**: the census hung for good on three of the Starry Shrine's egg scenes
("Inside it is a baby [INS 20]! …"); py-spy showed it inside `PyBoy.tick()`. **Root
cause**: text code `$F9 $20` prints the name at `$C180 + $20` (bank $56, `jr_056_4806`),
which the egg appraiser fills right before; set up from a new game the slot was never
filled, the text engine printed on through RAM (`$C1A0` … `$C529`, screenshot: a box of
garbage) for ~9,000 frames, then the game jumped into VRAM with interrupts off (PC
`$8020`, IE 0) and PyBoy never finished that frame — a Python deadline checked between
frames cannot fire. **Fix**: (1) `Engine._name_slots` puts a placeholder name in every
insert slot that has no end mark (the three scenes now play: "Oh, you don't have enough
money."); (2) `editor2/core/playback_server.py` runs the game in a child process; every
call has a timeout, a silent game is killed and reported ("the game stopped answering …
the editor is fine", Restart starts it again); the census plays each map in a worker
process and records `hung` scenes. **Rule**: an emulator driven from a GUI or a long
census runs out of process with a watchdog — never trust a per-frame time check to catch
a crash; and a scene started from a synthetic state needs every buffer its texts READ
(inserted names), not only the flags its branches test.

### A savestate made without sound plays back silent
**Symptom**: the Playback window had no sound although the emulator was created with
sound. **Root cause**: the cached start state had been saved by a sound-less emulator
(the recorder / census); PyBoy restores the APU from the state and `sound.ndarray` stays
empty. **Fix**: one cached start state per sound mode (`base_<md5>_snd.state`). **Rule**:
key cached emulator states by every constructor option that the state carries.

### A scene's steps can run inside one frame — detect "reached" by a code hook
**Symptom**: the census said the Castle King's speech at step 761 was "not reached"
although it played. **Root cause**: the counter only RESTS on yielding steps; a run of
flag writes / faces / branches executes within one tick and the per-frame counter never
shows them. **Fix**: `Engine.trace_ops()` hooks `MarkScriptActive` (`$04:$5613`, every
dispatched word) for the census; the Playback window (no hook: hooks perturb timing,
PYBOY_DEBUGGING S80) maps a resting counter to the step with `step_at_counter`.
**Rule**: per-frame sampling of a VM's program counter misses non-yielding instructions;
hook the dispatcher when every step matters.

### An interaction right after a warp is swallowed — wait for the field to be idle
**Symptom**: placing the player next to an NPC and pressing A after a warp did nothing
about half the time. **Root cause**: the fade-in / room load holds `$C850` (field busy);
the A press landed during it. **Fix**: `Engine._settle` waits for the map, `$C96C` clear
AND `$C850` clear before pressing; a failed side is retried from a savestate. **Rule**:
after any warp, wait for the game's own busy flags, not a fixed frame count.

### A tracer that stops at a far call undercounts the parameters
**Symptom**: opcodes `$24` / `$61` were catalogued with 0 parameters, so the word after
them decoded as a "text". **Root cause**: their handlers `rst $10` into the script bank's
entry 1 / 2, which reads one more script word itself. **Fix**: `script_param_counts.py`
follows `rst $10` into the script banks (`cross_bank`) — `$24` / `$61` = 1; every
existing decode was already byte-consistent. **Rule**: a handler's arity is every read of
the script counter on every path, including the banks it far-calls.

### S118b — "NPC n" is a slot of the CURRENT room state: pick the state, not just the flags
**Symptom** (user, the S118 Cutscenes tab): "Oh boy this looks dangerous — the wrong NPC
jumps down. OLD MAN shouldnt be jumping down the stairs, it should be NPC down the
cliffs." The census had said REACHED with the model exact. **Root cause**: the set-up
chose GreatTree screen 0's state from the scene's conditions only; they never test
`$D92D`, so it fell to state 0, where NPC 1 is the old man; in the game the Castle's
script has set `$D92D := 2` together with flag `$0009` (state 2: NPC 1 = the man by the
cliff). The census checked positions against a model seeded from RAM — it agreed with
whatever stood in the slot, so it could not see a wrong PERSON. **Fix**:
`Catalogue.state_hint` (the counter value the game writes in the run that sets the
scene's flags), the NPC-count rule and the sibling-test rule (`recipe_for`); the census
now records `missing_npcs` (a step acting on an empty slot); the header names the state
and why. **Rule**: a scene's identity of actors comes from the room STATE; derive the
state from where the game writes it (the story's own scripts), and verify identity with
a check that does not read its expectation from the emulator it is checking (a model
seeded from RAM only proves positions).

### S118b — An empty NPC slot is type `$FF`, not sprite `$FF`
**Symptom**: the first `missing_npcs` census flagged the boss rooms' body parts as
missing. **Root cause**: a big boss sprite's extra parts keep sprite byte `$FF` in an
OCCUPIED slot (type `$40`); only an empty slot has type byte `$FF`. The census'
`ram_actors` had skipped those parts too (fewer model checks). **Rule**: test slot
occupancy on byte +0 (`$FF` = empty) — measured in PyBoy on room `$37`.

### S118c — A copied room must keep the original's story state, not just its bytes
**Symptom** (user, S118b): the copied GreatTree ("Make editable") moved the old man in the
cliff scene; the user: "this doesn't happen in the vanilla game". **Root cause**: the copy
step (S94) gave every screen its own transient counter in `$CD80+` and rewired the copy's
OWN scripts to it — but the story writes the room state from OTHER rooms' scripts (the
Castle sets `$D92D := 2` with flag `$0009`), and those still wrote the original's counter;
the copy stayed in state 0 forever (and lost its state on reload). **Fix**: S118c —
`step_counter.vanilla`: the copy's screens ARE the original's counters (EQU; saved with
the game); existing copies migrated on open; a toggle for copies that should keep their
own state. **Rule**: when a feature copies game content, list every place in the WHOLE
game that writes the copied thing's state (here: `write_ram` on the counter in every
room's scripts, not just the copied room's), and keep those writes reaching the copy.

### S118d — "Ended" is not "worked": a census must check the game is still the game
**Symptom** (user): "Arena Rooms - script 0 - a random npc moves down, then game resets
and plays logo, while glitching colours" — the census had listed that scene REACHED and
ENDED. **Root cause**: the census' end test was "the script is no longer active"; a
crash-reset also ends the script. The scene had been set up on the wrong screen: it is
reached only by falling through the Farm's hole (`$04` scripts 41 / 42 write `$D9E5 = 1`,
`$C8ED = 15` and warp to screen 6, whose state has the falling party's NPC slots); on
screen 0 the slots were empty. **Fix**: `Catalogue.entry_caller` (set an entry scene up as
the script that sends you there leaves the game); `Engine.reset` (wGameMode 0 during a
scene) in the census (`reset`) and in the Playback log. **Rule**: every automated "it
played" check also asserts the machine is still in the expected mode / room at the end
(no reset, no title, no unexpected map) — and a user-visible feature is clicked through
in the GUI test (every scene opened), not only exercised through its model.

### S118d — Deliver session work as one cumulative overlay
**Symptom** (user's traceback): `module 'editor2.core.script_ops' has no attribute 'FLY'`
on every scene click — the S118c zip carried `cutscenes.py` that needs S118b's
`script_ops.py`, and the S118b zip had not been applied. **Rule**: inside one session,
each re-delivery is the CUMULATIVE set of files changed since the session's base (the
previous push), never a delta on top of an earlier zip of the same session.

### S118e — A set-up that lands the player somewhere plausible is still wrong
**Symptom** (user): "Game intro where milayou and terry run around … is completely wrong -
both are in wrong positions". **Root cause**: the bedtime scene's set-up warped Terry to
the room's arrival point; a new game places him elsewhere, and the scene's walks are
relative, so every later position was off. The census could not see it: its position
model is seeded from RAM at the scene's start, so it checks the steps, not the start. 36
other entry scenes started the player at the screen centre (no arrival data). **Fix**: the
new-game scene plays from a real new game (`newgame_state`), boss rooms use the gate
table's arrival, walk-only screens are walked into; the first frames of the bedtime scene
were compared against an uninterrupted new game (identical). **Rule**: for a scene the
START state is part of the scene — compare it against the game reaching the scene by
itself (or derive it from the game's own data); a check seeded from the emulator's state
can never catch a wrong start.

### S118g — Labels are not game data: never show a hand-made name as a fact
**Symptom** (user): "Why are random things named Warubou?" / "ARE YOU NOT TAKING THIS INFO
FROM GAME?" — the storyboard called 215 different NPCs "Watabou / generic helper" and the
GreatTree old man "Terry / Player sprite", and room names read like facts. **Root cause**:
NPC names came from `extracted/npc_names.json` `sprite_names` (hand-typed guesses per
SPRITE id — a sprite is shared by many characters), room names from `dwm/map_names.py`
(hand-typed labels). Also, in S118f the naming-screen step was labelled "the new monster"
from a helper agent's reading taken unchecked — the game's own `[HERO]` text code reads
that buffer ($CA42), so it names the hero. **Fix**: an NPC is named only by the speaker
prefix of its OWN talk text (`cutscenes.script_speaker`; anonymous "*" → "NPC n (sprite
$xx)"); every room header says how the game's exit tables / scripts enter it
(`Catalogue.room_origin`); the hero's name buffer gets TERRY like the naming screen
leaves it (the placeholder printed "TERRY0000"). **Rule**: every name or meaning the
editor shows is either read from the game (text, tables, code) or marked as a label; a
helper's reading is checked against a second game source (here the text engine) before it
is shown.

## S119 — the cutscene editor: dialog mode, a suspected bug measured, keys a rebuild drops

### A text after a walk needs init_dialog — even inside a talk script
**Symptom**: a scratch talk script `text / close_text / npc_walk_x / wait_movement /
face / text` showed the first box, walked, then hung forever (`$D8D7` = 3: text queued,
never shown); `delay 2 / text` hung the same way, in talk, examine and step-on scripts.
**Root cause**: the dialog mode the A press opens holds only while the script's first
words run without yielding; after a yield (a wait, a walk, a delay, a close) the field
no longer services the text queue — exactly the S70 rule for entry scripts, which also
applies to talks. **Fix**: the cutscene compiler emits `init_dialog` before every text
that follows a yielding step (harmless when the box is still open) and `close_text`
before any other step and before the end (PROJECT_COMPILER §2.33, BANK04 "Writing scenes
(S119)"). **Rule**: when a generator interleaves texts with other steps, re-open the
dialog before each text group; never rely on the interaction's dialog surviving a yield.

### A "read from the code, not measured" residual must be measured before it is built on
**Symptom**: S118 recorded that `$24` / `$61` tile patches in a copied room "still read
bank $0F's tables (read from the code, not measured)". Part d of the cutscene editor
depended on it. **Root cause** (measured S119, PyBoy): in a copy of the Castle the chest
patch is not drawn at all; the far call reads the param word through bank $0F's tables.
The first try at verifying the fix showed NO difference between the copy and the
original — because the chest scene's patch redraws tiles that are already there; only a
poke-then-replay (BG cells overwritten, script re-armed at the patch) showed the patch
landing, and flipping the two redirect bytes back in the ROM image showed the copy
without the fix drawing nothing. **Fix**: bank $60 entries 9 / 10 + the same-size bank
$04 redirect; clone migration copies the patches into the room. **Rule**: a visual
effect is verified only when the test can tell "drawn" from "already there" — make the
before-state differ from the expected after-state, and run the same check with the fix
removed (a byte flip in a copy of the ROM) to prove the check can fail.

### A Document method that rebuilds an entry drops the keys it does not know
**Symptom** (found by reading before shipping): naming an NPC for cutscenes adds
`actor` / `cast` to its entry; `Document.update_npc` rebuilds the entry from its view
(`_npc_entry(v)`) and re-attached only `swirl_of` / `shown_when` — any Rooms-tab edit of
that NPC (facing, sprite, behaviour) would have silently unnamed it and broken every
scene using it. **Fix**: `actor` and `cast` ride along (S119). **Rule**: when a feature
adds keys to an existing schema object, grep every place that REBUILDS that object
(not only the places that read it) and carry the new keys through.

### A documented limitation can be stale — check the later docs and measure
**Symptom**: KEY_LESSONS S11 / S53 and PROJECT_COMPILER §7 say a custom room's entry
script "runs on scroll and reload but not dependably at initial entry" — which would
have made "play when entering the room" impossible. **Root cause**: S70v3 reverted the
`$01:$4C3E` site (CROSSBANK_ROOMS); the older texts were never updated. PyBoy S119: the
entry scene plays at the first arrival (door and warp). **Fix**: the old texts carry an
S119 note; DOC_AUDIT S119. **Rule**: before designing around a documented limitation,
grep the docs for the same mechanism in LATER sessions and measure it once.

### A save-file start state is field-busy — wait for $C850 before a warp
**Symptom**: the demo check from the user's .sav warped nowhere and then opened the
field menu. **Root cause**: right after CONTINUE `$C850` = 252 (the field is busy); the
warp mailbox is ignored while it is set; the A taps meant for the scene opened the menu.
**Fix**: wait until `$C850` = 0 (and press B) before warping (Engine.start's own wait
already covers its path). **Rule**: every scripted warp waits for the game's busy flags
first (S118 rule, now also for the start state itself).

### Name a door from the game's data, and check what the project already does with it (S119 r2)

**Symptom**: the S119 test ROM's hand-off said "go through the Library door on GreatTree
screen 4". The demo had redirected GreatTree screen 4 cell (5, 3) — the right half of the
**Arena Lobby** door (map $06) — and the user's real Library door (screen 8, (5, 3) → map
$12) already leads to their own room: "No it doesnt, leads to my own custom room". The
PyBoy check passed because it warped next to the redirected cell, so it proved the door
worked, not that it was the door the text named.
**Fix**: the demo's room moved to the Copycat House door (screen 12, (4, 4) → map $10),
which the user's project does not redirect; the way back lands ON that door (the S98 r3
rule).
**Rule**: before telling the user which door to use, name it from the game's own data
(the door's destination map from the exit table → `Rooms.name`) and list the project's
`entrance_redirects` for that screen. Never take over a door the player needs (an arena,
the castle). In a hand-off, give the screen, the cell and what the door normally leads to.

### A picker must offer everything the user can mean, not only what is prepared (S119b)
**Symptom**: user: "Why cant I select npc in a custom room when creating new cutscene?
Want to select npc in Cities_FOUNT" — the talk trigger listed only NPCs that already had a
scene name; their room's one NPC (a shopkeeper) had none, so the list was empty and the
New cutscene dialog had no NPC choice at all. The S119 tests named NPCs first, so they
never saw an unnamed screen. **Fix**: every actor list ends with the screen's unnamed
NPCs; picking one names it in the same undo step. **Rule**: when an object needs a
preparation step (a name, a flag, a slot) before a list can use it, list the unprepared
ones too and do the preparation on pick; test the picker on a project that has done none
of the preparation (the user's own project, not the fixture).

### Never open a file for writing in the same expression that reads it (S119, twice)
**Symptom**: `open(p,'w').write(open(p).read().replace(…))` emptied
`editor2/help/_revision.md` — the `'w'` open truncates before the read runs (Python
evaluates the call target first). It happened twice in S119; both times restored from
`git show HEAD:`. **Rule**: read into a variable first, then write; or use `sed -i` for a
one-line change; check the file's size after a scripted edit.

### Never hold a QComboBox's QStandardItem across clear() (S175 r3)
**Symptom**: test_app segfaulted (exit 139) in UNRELATED later tests (Skills tab, inside
`context_help._DialogWatcher.eventFilter`), at a different place each run, once the Screen
page's song picker greyed its group headers with `combo.model().item(k).setEnabled(False)` /
`.setFont(...)` and the combo was refilled (`clear()`) on every screen change. Removing those
two calls → PASS. **Fix**: header items set through item data only —
`combo.setItemData(k, 0, Qt.UserRole - 1)` (no flags = not selectable) and
`combo.setItemData(k, font, Qt.FontRole)`. **Rule**: in a combo that is refilled, style items
with `setItemData`, never through a `QStandardItem` wrapper; a segfault that wanders between
unrelated tests means memory was corrupted earlier — bisect the newest Qt code, not the crash
site.

### Never rebuild a widget inside its own signal — macOS segfaults (S119b)
**Symptom**: user's Mac: picking an unnamed NPC in a walk step's *Who* list → "Segmentation
fault: 11". Every step-form edit committed synchronously; the commit's `structureChanged`
reloads the editor, whose `StepForm.show_step` → `QFormLayout.removeRow` DELETES the
form's widgets — including the combo whose `currentIndexChanged` was still running.
Offscreen Linux survived it in the editor (luck), but a minimal PySide6 case (a combo that
removes its own form row in its signal) segfaults on Linux too. **Fix**: `StepForm._emit`
queues the edit (with the step's path) and emits it from `QTimer.singleShot(0)`; the
header's trigger / player-start commits and the form's *New flag…* button are deferred the
same way. test_app asserts the combo is still valid right after `setCurrentIndex`.
**Rule**: a slot that can end in a rebuild of the widget that sent the signal must defer
the work to the event loop; check with `shiboken6.isValid(sender)` after triggering it.

### An edit per key press is not an edit model (S119b)
**Symptom**: user: "Why is text box so slow to type in? When making cutscene?" — measured
on their project: 1.1 s per key. Every keystroke was a SnapshotCommand (a whole-project
snapshot) → `structureChanged` → every tab reloaded (the Cutscenes tab re-lowered the
whole project into its catalogue, the Import tab re-fitted palettes, the Rooms tab
re-rendered) and the step form was rebuilt — the text box came back with the cursor at
the start ("Hello there" was stored "ereht olleH") and without focus. **Fix**: a text box
stores its text after a 0.7 s pause or when it loses focus (one undo step); a commit that
leaves the shown step unchanged keeps the form (cursor / focus), unless the lists it was
built from changed; spin boxes count typed digits on Enter / leaving; while the cutscene
editor is open the Cutscenes tab refreshes only "Your cutscenes" (the compiled catalogue
on return); the Import tab re-fits only when the rooms (minus cutscenes) changed. 4 ms
per key, ~0.4 s once per pause. **Rule**: free-text and number fields commit on a pause /
focus-out, never per key; time an edit on the user's own project (not the small
example) with every tab alive before calling a form done.

### A raw <word> in a help topic hides the rest of it (S119b)
**Symptom**: user: "Your help tab is cut off for cutscenes" — `63_cutscenes.md` had
`"<selected actor> walks here"`; Qt's `setMarkdown` passes raw HTML through, reads
`<selected actor>` as an unknown tag and drops everything after it (15,196 chars of
markdown rendered as 10,462). **Fix**: the text reworded; test_app renders every topic and
checks its last words are shown. **Rule**: in help markdown, angle-bracket placeholders go
in code spans (`` `<id>` ``) or are written in words.

### Reuse the editor's own widget for the same job (S119b)
**Symptom**: user: "Why not preview message using in-game boxes for new line and next box
type thing? This is already implemented in NPC conversations??" — the cutscene form had a
plain text box (an empty line = next box) while the conversation dialog already drew
every box with the game's font, frame and red overflow, with Fit. **Fix**: the cutscene
text fields use `talk_editor.BoxList` (a `vertical` layout for the narrow form). **Rule**:
before building a field, look for the widget the editor already uses for that kind of
data — the user expects the same behaviour everywhere.

### A half-written scene must never stop the editor from opening (S119b)
**Symptom**: the user's editor crashed at open: "gamedata.encounters.0.eids[3] =
'klamutra': no such enemy row — not a progression.enemies id of this project". Cause: S119
made `Project.__init__` lower the cutscenes and RAISE on a cutscene error; their scene had
a 54-cell text line, so every `Project()` failed — and the Families tab (also Breeding,
Monsters) builds one for its model; its fallback model has no project enemies, so their
encounter list naming the project enemy `klamutra` raised at window creation. **Fix**:
`Project()` records `cutscene_error` and goes on; `validators.validate` reports it, so the
build stops with the scene's message; the Families fallback falls back to the game's data
instead of raising. **Rule**: anything a user can leave half-done while editing (a text,
a step) is a BUILD error, not a construction error of the model every tab uses; test an
in-progress mistake by OPENING the user's project in the editor, not only by building.


## S120 — a stale generated file, a table from another game, and Python's falsy zero

### A generated file the repo commits must be checked against its generator, not just built
**Symptom**: the S120 start audit found `patches/bank_060.asm` still the S117 file although
S119 had re-pinned its template — `patches/bank_004.asm` already far-called bank $60
entries 9 / 10 that the committed file lacked. The verifier passed (check 2 only asked
"does it assemble?"), test_compiler passed (it builds from project.json, not from
`patches/`). **Root cause**: the S119 delivery changed the template and the pin but never
ran `build_project.py --apply`. **Fix**: regenerated; verify check 2 now requires the
committed overlay to build to `REFERENCE_MD5`. **Rule**: every committed build artifact
needs a check that it equals what its generator makes NOW — a check that it merely
assembles proves nothing; after any template change run `--apply` in the same session.

### Read the font before trusting a text table (no DTE here)
**Symptom**: TEXT_SYSTEM, `dwm/text.py` and the dialogue dumper decoded `$6D` as "th",
`$6B` as "n'", `$65` as "ll" — the Dialogue tab showed "Dn'a wanna know…". **Root cause**:
the "DTE" table was another game's; nobody rendered the glyphs. **Fix**: the font drawn
(`$4F:$4010 + code×16`) shows one-cell contractions and a quote; usage counts agree ('t
after "don" 228×); decoders + data fixed. **Rule**: a code → character table is verified by
drawing the glyphs and by its contexts in the real text, before any tool relies on it.

### Measure what a control code does before naming it
**Symptom**: docs said `$EB` "indents under *:", `$EC` "inserts an NPC name", `$ED` "a
monster name", `$EA` "takes 2 parameter bytes". **Root cause**: names guessed from where
the codes appear. **Fix**: the bank $56 handlers read + the same text under `$EA` / `$EB`
in PyBoy with a `PlaySoundEffect` hook: identical layout, different blip; `$EC` / `$ED` are
speed codes that never occur in dialogue. **Rule**: a control code's name comes from its
handler and a side-by-side run, not from the texts it sits in.

### `0 in (None, False, '')` is True
**Symptom**: test_app: picking maze row 0 for a gate stored nothing. **Root cause**:
`set_gate_setting` dropped a key when `v in (None, False, '')` — `0 == False` in Python.
**Fix**: `v is None or v is False or v == ''`. **Rule**: never test "unset" with `in (None,
False, …)` when 0 is a legal value; compare with `is`.

### A `raw` string is assembled through the charmap — unknown characters are not errors
**Symptom**: an S120 probe text "Name:" printed "NameW". **Root cause**: rgbasm passes a
character the charmap lacks as its ASCII byte (`:` = `$3A` = the glyph W). **Fix**: raw
strings are validated (charmap characters only); other glyphs go through `boxes` / `lines`
(hex-emitted) or `["bytes", …]`. **Rule**: any text that reaches `db "…"` must be checked
against the charmap first — the assembler will not complain.

### An inferred limit is a guess until the game is played to it (S120b)
**Symptom**: S120 set the hero-name budget to 4 cells from vanilla line widths and the
4-byte new-game placeholder — "inferred", flagged to the user as an open question; the
editor's Playback meanwhile put the hero in as "TERRY" in FIVE normal letters (S118),
another guess. **Measured S120b** (the real Castle naming scene in PyBoy, found by
searching the scripts for op `$04 15`): the naming screen stops at 4 letters, the offered
default is the 4 tiles `$D3-$D6`, and accepting it stores them + `$F0` × 4. The tiles
exist once in the ROM (font `$4F:$4D40`), so "MILLY" is 64 bytes in the overlay, not an
engine change. **Rule**: when a limit or a stored value is only inferred, find the game's
own code path that produces it (here: a script search for the op) and play it before
building on the guess; and grep the ROM for a tile's bytes before assuming it has copies.

### A "no data" sentinel read as an error hides whole rooms (S121)

`tools/dump_map_table.py` rejected an exit pointer of `$FFFF` — which is how the game says
"this room has no exits" (map `$08`, the tree roots; `$5D`; `$5E`). Those rooms came out
with ZERO steps, so the editor could not copy them (the Milly hook needed `$08`). Before
treating an odd pointer as corrupt, find what the ROM does with it.

### Only the first entry scene of a room ever played (S121)

Every lowered entry scene ended with `goto @cut_orig` (the room's own arrival script), so
a second matching entry scene in the same room never ran. A scene that must hand on to
the next (the Milly arrival before the roots room's own scene) needs a fall-through
(`_then_next`). Test the second scene, not just the first.

### Sprites over high tile ids vanish while a text box is open (S121)

ROM0 `SaveHLBC` hides sprite pieces over BG tile ids ≥ `$80` while a box is open (the box
is drawn with font tiles); the game exempts maps `$08` / `$5D` BY MAP ID, so a COPY of
those rooms loses its actors during every text. Rules keyed on vanilla map ids do not
follow a room into a copy — look for them when a copy behaves differently.

### Hook the shared builder, not the caller you first found (S121)

The first draw hook went into bank $01's field-player call; the naming screen's hero
icon (bank $09) is the same sprite type through the same bank $04 entries, so it stayed
Terry. Moving the hook to bank $04 entries 2 / 3 (with the frame tables in WRAM, because
the builders read with bank $04 mapped) covered both. Trace every caller of the routine
before choosing where to redirect.

### A form must not keep a value the new choice cannot take (S121 r3)

The Milly dialog's "Warubou leads her to" kept GreatTree's screen 12 when the user picked
SBOSS (screens 0 / 4); the build took it and the game crashed on arrival. A screen /
cell / index field depends on the room chosen above it: list only what that room has,
reset when the choice changes, and have the build refuse the impossible value anyway.

### A "random" thing needs a model, not a preview (S122)

The plan offered a preview of each gate's maze floors; the user asked "are they not
random? How is previewing them helpful". A random floor has no single picture — what
helps is (a) the rules modelled exactly (so the editor can show what CAN happen and
refuse what breaks) and (b) the parts reusable (the themes as room tilesets). Before
proposing a preview of generated content, ask what the user would do with it.

### Hook after the last write you read (S122)

The maze census first hooked `$16:$63AC`, one instruction BEFORE `ld [hl], $FF` closed the
item list — the captured list ran on into stale bytes and "mismatched" the model. Hook
the instruction after the terminator / the last store of the data you capture
(`$63AE`), and check one capture by hand before trusting a census.

### An editable count without the engine's range is a freeze (S122)

Maze size was a free 0-255 spin box. The carve loop takes it as given: 1-2 can produce a
grid with no reachable cell (the stairs search spins forever — measured with seed
`$8192`), 0 / 16+ write past the 16-cell grid. Every editable number that a game loop
consumes needs its range MEASURED and enforced in both the build and the widget.

### Restore from git only after reading the diff (S122)

A two-pass annotation script failed half way through the second tree; four already
correct files were then restored from memory of "what it touched" and the work had to
be redone. When a scripted edit fails part way, `git diff --stat` first, then restore
EVERY touched file with `git show HEAD:path` and rerun the whole script once.

### A failed SnapshotCommand is already gone from the undo stack (S122)

The borrow-retry path called `undo()` after a command that raised — it undid the
user's PREVIOUS edit. A failed command restores its snapshot and marks itself obsolete,
so Qt drops it; there is nothing to undo. Test the undo stack's index around an error.

### `pkill -f <name>` can kill the shell that runs it (S122)

`pkill -f census_maze` matched the bash command line that contained the pattern and
killed the tool call itself. Kill by PID (`$!`, `pgrep -f … | grep -v $$`) or use a
pattern that does not occur in the invoking command.

### A copied event tail must be the WHOLE tail (S122)

S117's `GateBossWin` re-created only the cleared flag of a re-bossed vanilla gate; the
vanilla boss script also bumps the portal room's state counter and tests partner flags
after it. Copying "the important write" of a vanilla routine drops the rest: decode the
whole tail (`win_tails`) and run it, then compare every flag / RAM byte against the model.

### `shown_when` is read when the screen loads — a beaten NPC needs a Vanish (S123)

The first world demo set the warden's `…_beaten` flag after the battle and relied on
`shown_when` to hide him: he stood there until the next screen load (the `$A0`/`$A1`
prefixes are evaluated only in `CopyNPCListToBuffer`). Anything that must change NOW is a
script action (the S123 Vanish step: `trigger_anim $0Dnn` / `npc_write n,0,$40`); the
condition only makes it last.

### A size table nobody re-measures goes stale silently (S123)

`validators.TEMPLATE_SIZE[0x60]` still said 678 while the bank $60 template was 1070 B
(S122) — the check guarded nothing. When a template grows, re-measure its size in the same
commit as the pin (`--pin-templates`) and let the test compare the table with the real size.

### Initialise every attribute a lazy path can reach before the first call (S123)

A conversation testing `gate:N` reached `resolve_flag_ref` → `self.repo_root` before
`__init__` had set it (AttributeError, an existing bug). Set such attributes (`repo_root`,
`_rooms_resolved`, `_vanish_places`) at the top of `__init__`, not where they are first
filled.

### An EID is a word — read both bytes (S123)

A PyBoy probe read the enemy id's low byte and "found" EID 8 in a Woods battle; it was 520
(Klamutra, `$0208`). Read 16-bit ids as words, always.

### "Like the game" is measured on the game's path AND on ours — not on a shortcut (S123 r2)

The r1 world portal was declared "the game's own gate entry (measured)" from a warp written
into the exit mailbox while standing in a VANILLA room. The real path — walking onto a
portal in a CUSTOM room — went through S41's `CustomDescentInGate`, which turned every
gate-flag exit of a custom room into the floor-change whoosh; the user saw it at once. When
the claim is "behaves like X", walk both X and ours the way a player does and compare the
same trace (here the `$C905` state ladder + the sound id), frame for frame.

### "Looks wrong" — check the game before the editor, and the editor before the game (S123 r3)

The user's "the roots room looks like tiles are missing" read like an engine bug. PyBoy
showed the copy == vanilla tile for tile; the missing tiles were the editor's preview,
which had carried a guessed rule ("ids ≥ 128 draw tile 0") since S93. A rule copied from
an older tool is a hypothesis: the one-line `ld a, $08` (not `cp`) before the second sheet
load made every room carry 48 extra tiles. Compare the editor's picture with a PyBoy frame
of the same screen pixel for pixel before deciding which side is wrong.

## S124 — the flag index: a "safe" pool that was not, numbers by position, an index tied to the compiler

### "No reference found" is a statement about the decoder, not the game (S124)

**Symptom**: the editor's flag pool started at `$0158`, rated SAFE since S8/S57 ("zero
engine literals, zero script refs"); every project's first named flag got it (the user's
`milly_roots_seen`). The S124 flag index, built on `cutscenes.Catalogue` (the ROM, the
handler arities), listed the original game's Arena Battle script testing and setting
`$0158` (Milayou's rematch) — PyBoy confirmed both branches. **Root cause**: the S57
audit read `extracted/all_scripts.json`, decoded with the pre-S96 arity table, which never
reached that branch; "zero refs" was the old decoder's reach. **Fix**: new flags come
from `FLAG_AUTO_RANGES` (`$0159-$0167` + extended), `GAME_SHARED_FLAGS` warns, Renumber
moves a flag off it. **Rule**: a "free / unused" verdict that rests on not finding a
reference must be re-run whenever the decoder that searched improves — and the first
number a pool hands out deserves one direct measurement.

### Numbering by position turns a deletion into a save bug (S124)

**Symptom** (audit): named flags were `"auto"` and numbered by their position in
`custom.flags`; deleting or moving one renumbered every later flag, so a save made before
meant something else (and the number appeared only in the build manifest). **Fix**: one
numbering function (`project.number_flags`) for the compiler and the editor; the editor
writes the compiler's own numbers into the project on open (same bytes) and gives a new
flag a fixed number at once; Rename keeps the number. **Rule**: anything whose value a
save keeps (flags, counters, ids) gets a fixed number written into the project when it is
created — never one derived from list order at build time.

### A cross-reference is only complete if the compiler says so (S124)

**Situation**: "who sets / who reads this flag" had to cover ~15 places where the compiler
resolves a flag (talks, conversations, cutscene starts and steps, state rules, NPC
conditions, colours, swirls, battles, gate rules, quests, raw ops, preludes, the engine's
boss win). A walker written from the schema alone silently misses the next site a later
session adds. **Fix**: `flag_index.compiler_coverage` compiles a project while logging
every `resolve_flag_ref` / `_flag_index` result and every flag op of the lowered scripts;
test_compiler fails when the index does not know one, and requires every `KINDS` site to
be exercised by a fixture. **Rule**: an editor view that claims "everything that uses X"
is tested against the compiler's own resolution of X, not against a list of places.

### A list of uses is not a story — group by who, say when (S124 r2)

**Symptom** (user, on game flag `$0080`): "it is NOT clear how the progression goes from the
screen. Looks like it just randomly turns on by a million things." The details listed ten
"in the scene «…»" lines — nine were branches of ONE script (Santi's progress ladder, a line
per arena rank, each setting "you have talked to Santi"). **Fix**: every use says who runs it
(the room data's NPC / spot / entry, named by the script's own lines), where, and when (the
branch's rung, or the conditions that reach a check); one script = one entry with its
branches folded; an "In short" sentence per flag. **Rule**: a cross-reference meant for a
designer shows the ACTOR and the CONDITION, grouped per actor — a flat list of occurrences
reads as noise even when every line is correct.

### "Go to" must carry the whole address — a room is screen + STATE + cell (S124 r3)

**Symptom** (user): "When you go 'show' it takes me to default greatTree screen from initial
new game screen where monster grandpa blocks stairs … That's NOT where Santi is." The
index knew the exact script; its link carried only the map, and the Rooms tab's door-end
path then reset the state to 0. Santi exists only in GreatTree screen 12 states 1-2, so the
first screen in state 0 shows someone else entirely. **Fix**: every use carries all its places
(map, screen, state, cell, NPC n) and every hop keeps them (`navigate_to` → `open_node` →
`_go_end`); the test asserts the landing screen / state and the selected NPC, not just the
tab. **Rule**: a navigation target in a room with states is (room, screen, state, cell) — test
that the destination SHOWS the thing (the NPC is at the cell in that state), not that a tab
opened.

## S125 — the hub: a warp that only worked because of where it went

### A vanilla exit can leave work to its destination (S125)

**Symptom**: the WarpWing sent the player to the new hub room correctly (map, cell, the
arrival scene's text) but every sprite — the player, the monsters, the NPCs — stayed
invisible, even after walking. A lost battle to the same room drew them fine. **Root
cause** (PyBoy, RAM diff, then code): the WarpWing's own exit (bank $07, right after the
warp mailbox) sets `$C8EC` = 1 (all field sprites hidden) and does not run the transition
ladder that clears it; in the game it always lands in the Castle, whose arrival code
(`$D92B` = 6, bank $06 `MapTrans_S04` + the priest's script) un-hides them. Redirecting
the warp kept the hiding and lost the un-hiding. **Fix**: a hub room's arrival script
starts with `$C8EC := 0` for the WarpWing reason (`cutscene_build.hub_reveal_ops`).
**Rule**: when a hard-wired destination becomes a choice, test EVERY sender into a
non-original destination in the emulator — the sender's side effects may have been
finished by the original destination's own code. The same-size redirect was correct; the
assumption "a warp is just a map and a cell" was not.

### Read the sender before naming it (S125)

**Symptom**: ROADMAP / PROJECT_STATE called bank $50 `$64AF` "the lost battle" and bank
$07's code 6 "the gate return". **Measured / code-read S125**: an ordinary loss is
`$6559` (`$64AF` is the Starry Night / arena final, `wBattlePostFlag` = 1); code 6 is
written only by the WarpWing item's use path. Both mattered here: the hub has a reason per
sender. **Rule**: a site's name comes from what reaches it (its guard, its caller), not
from the first case that was traced through it.


## S126 — service NPCs: a menu is a room's guest

### A vanilla screen can use the room's own tile slots and never give them back (S126)

**Symptom**: after the farm menu closed in a custom room, monster family icons stayed in
the floor; after the egg appraiser, egg icons. **Root cause** (PyBoy VRAM diff, then the
8 `ld hl, $9600` sites): the farm writes its icons into the ROOM's sheet slots `$60-$6F`
and the egg appraiser into `$70-$78`; the game never restores them because no vanilla
room shows those slots where the menus open. **Fix**: save `$9600-$97FF` at the open,
restore at the close (bank $77 entries 6 / 4 / 5), custom rooms only. **Rule**: a vanilla
screen moved into a new room must be checked for VRAM it borrows — diff the room's tile
data before / after, both screen halves, not only the picture.

### A same-size patch must stay the same size, every time (S126)

**Symptom**: the first close-tail replacement assembled to 11 bytes over a 10-byte
original (6 NOPs instead of 5) and bank $12 overflowed by one byte — and in a bank with
free space it would have silently shifted every label after it. **Rule**: count the
original bytes, count the replacement's, and compare the `.sym` addresses of every label
after the site with the previous build (S126: 0 moved) before trusting a "same size"
patch.

### A copied routine is copied in every bank (S126)

**Symptom**: the S117b free-colour window fix worked for the shop and the Vault (bank $09)
but the farm, Library, namer, Medal Man and egg windows were still garbled in a
free-colour room. **Root cause**: banks $0A and $12 each carry their own byte-identical
copy of bank $09's window push (`LoadFld9_40fa` = `ScreenPush0A` / `ScreenPush12` at
`$40E5`, mis-named `GetScreenPos`) and of the say helper (`ScreenEffectSay0A` /
`ScreenEffectSay12`, mis-named `LoadFldA_441f` / `AddCursorOffset`). **Rule**: before
patching an engine routine, search the other banks for its byte pattern; mgbdis gives each
copy a different auto-name.

### A longer speaker name changes the game's own lines (S126)

**Symptom**: giving the Vault keeper the speaker "Clerk" (6 cells with the colon, the
game's is "*:" = 2) made untouched game lines overflow their first box line — the game
wraps mid-word. **Fix**: untouched lines are re-flowed for the new label width
(`services.fit_text`); lines the user typed are checked and refused when they do not fit.
**Rule**: a frame change (label, opener) is an edit of every line that uses the frame.

### A line's tail can own a line of its box (S126)

**Symptom**: a shop set's "Want anything\nelse, friend?" scrolled the box over the shop's
window (PyBoy screenshot: the second line drawn into the menu). **Root cause**: the game's
line ("Anything else?", "How many?", "Thank you!") ENDS with `$EF $EE` — the menu writes
its next text on the line after; two lines plus that break = a third line = a scroll.
**Fix**: a line whose tail starts with `$EF $EE` holds one line in its last box
(`services.tail_lines`, a build error otherwise; the re-flow splits). **Rule**: the
format checks of a text must read its whole frame — opener, label AND tail.

### A screen can leave a rule switched for the rest of the room (S126 r2)

**Symptom** (user, the test ROM): "When I talk to e.g. service yard teleporter NPC, all
NPCs vanish from screen … doesn't seem to be universal". **Root cause** (PyBoy: a talk
showed 32 sprites before the farm, 0 after it; `$FFD4` read before / after): the farm menu
sets `$FFD4` = `$60` (the threshold of the text-box sprite rule, ROOM_DATA_FORMAT "Text
boxes and sprites") and leaves it; only the next map load sets `$80`. While any text box
is open every sprite over a BG tile ≥ `$60` is skipped — the SERVICE HALL's floor is tile
`$7B`, so the player, the party and every NPC vanished at the next talk in that room. Not
universal: only after the farm, only in rooms drawn with tile ids ≥ `$60`, and only until
the room reloads (the yard, `$44` grass, kept its sprites). **Fix**: the service close
sets `$80` again in custom rooms (bank $77 `ServiceTilesBack`). **Rule**: the S126 "diff
VRAM before / after a screen" check is not enough — diff the HRAM / WRAM a screen writes
too (`$FF80-$FFFE` before / after), and test a TALK after every menu, not only the menu.

### A far call returns the CALLER's bank in A (S127)

`rst $10` comes back through `pop af`: A is the calling bank again, whatever the callee
left in it (BC is clobbered by `ld bc,$4001` too). bank $71 `ScaledChance` read the
party's average level from A after calling bank $77 `PartyAvgLevel` — every gate room
rolled with the bank number as the level. **Rule**: a far-called routine returns its
result in E (or memory); the caller reads E.

### A yield ends the talk's dialog (S127)

Op `$24` yields the script for a frame; the talk's dialog state does not survive it — a
text after it never showed (PyBoy: the box stayed closed, the script ran on). **Rule**:
after any yielding op in a talk, `init_dialog` before the next text.

### Test the routine, not its call site (S127)

`PartyAvgLevel` kept the sum in A and wrote `ld e,a` early for the empty party — the low
byte of the sum was clobbered and every average came out 1. The compiler tests passed (the
call sites were right); the ROM test that RUNS the routine on MiniSM83 against a Python
model on 120 random parties caught it. **Rule**: every engine routine gets a ROM test that
executes it against the model, not only byte checks.

### Ten sprites per line (S127)

Three demo NPCs stood exactly where the room data put them (OAM checked) and were not on
screen: they shared row 3 with the arrival, and the player alone is 8 OAM entries per line
(4 palette layers × 2 columns); the hardware draws 10. **Rule**: NPCs one row off the
player's paths (ROOM_DATA_FORMAT "What NPCs cost per frame"); when sprites are "missing",
count the OAM entries per scanline before suspecting the loader.

### A stale RAM byte is not a reading (S127, PyBoy)

`$C8EF` (the last screen type) and `$C180` (insert slot 0) keep their values after a menu
closes — a driver that checked them "after the talk" read the previous menu and
reported a pass. **Rule**: poke a sentinel before the action and require the change.

### A free-text box must be cut to the game's box before it is saved (S127 r2)

**Symptom** (user): "BUILD FAILED … box 1 line 1 is 28 cells (max 16)" — a breeder's
"afterwards" words typed as one line. The S126 / S127 dialogs split plain text on newlines
only and kept it as typed (and dropped a box's third line); the compiler's box check then
stopped the build, far from where the words were typed. **Fix**: the model wraps every box
that does not fit (`breeders_doc.fit_boxes`, the game's rule: 16 cells after "*:", 18
after, 2 lines a box), and projects saved before are wrapped on open. **Rule**: any field
that becomes game text is fitted (or refused with the reason) where it is typed — never
left for the build to find.

### Show the choice the user means, not the table behind it (S127 r2)

The mate picker listed the 487 enemy rows ("Slime Lv 1 (row 1)" …) — correct data, but the
user read it as "a random selection" of levels. What they choose is a species and a level;
the row is an implementation detail the editor can make (a project enemy). **Rule**: when a
game table forces odd combinations, let the user pick the two things they think in and
build the row for them; keep the raw table as the advanced option.

### The game text rule, at last (S127 r3)

**User**: "Use game text box previews. FOr the love of god make that default for all text
entries in editor this is like the fifth time this comes up." The S97 r2 box editor existed;
each new dialog (S117 shop greeting, S126 first visit, S127 breeder words) was built with a
plain text field again, and r2 only wrapped the text after the fact. **Rule**: game words are
typed in `GameTextField` / `BoxList` — the picture of the box beside the field — and a test
(test_app `s127r3_game_text_rule`) now refuses a new plain text edit. Copy the widget, not the
idea.

### Test talks from where the player will stand (S127 r3)

Every S127 PyBoy talk was from the upper half of the screen (the default box at the bottom).
The user's NPC sat on row 6: the box opened at the top, the menu's question at the bottom, and
the farewell split across two boxes. **Rule**: walk-throughs talk to each NPC from above and
from below (the box placement flips at player y − scroll ≥ `$50`); a script that shows a
screen effect puts `$3C` before `init_dialog` and every text.

### deleteLater is not "gone" (S127 r4)

A box editor field filled after it was built (`set_value`) removed its first box with
`removeWidget` + `deleteLater` only; the old box stayed drawn under the new one until the
event loop got to it (the user: "box1 duplicated weirdly glitchily"; offscreen: two BoxEditor
children, one in the list). **Rule**: a widget taken out of a layout is `hide()`n and
unparented before `deleteLater`; a test counts the children against the list.

### A copy must keep every state the original can reach (S128)

The first copy of the Arena Battle room had ONE state: the step reader rejected an exit
pointer of `$FFFF` (= no exits), so steps 1-4 were dropped. Starry Night writes `$D999` =
1-3 and the copy's state list has no clamp — the game read past it and crashed. **Rule**:
when copying a room whose counter scripts write, check the copy's state count against the
highest value they write; a sentinel in the source data is data, not an error.

### Shared pictures stay shared (S128 r2)

The copy gave each of the night arena's four steps its own layout because each step was
processed alone — the original draws the same layout (`$2315`) for all four. A user's paint
showed in Starry Night's first match only. **Rule**: when copying, de-duplicate by the
original's pointer, so one edit means what it meant in the original.

### A warp in the first entry tick leaves a white screen (S128)

The arena copy's entry script warped out at once after the Starry final — the screen stayed
white (the room had not finished its fade-in). Eight frames' delay first fixes it.

### "Auto" must never mean "the first number" (S128 r2)

Every project's first "auto" flag — the compiler's own quest flags included — got `$0158`,
which the original game also uses. The editor had stopped handing it out (S124), but the
compiler's numbering still did, and a manual Renumber was the only cure. User: "This should
NOT be happening by default, not requiring manual curation." **Rule**: a reserved number is
excluded at EVERY allocator (compiler and editor), and existing data is moved automatically
on open with a note — never left to the user.

### The player is drawn in more than one way (S128 r3)

The Milly hook replaced the player's art and the FIELD player's frame table — but the
arena shows the player as an NPC (sprite `$E0`), which takes a different frame id
(`$5E`, Terry's NPC frames) over the same VRAM sheet: her tiles cut up by his frames,
in the game's arena too. Two first fixes failed in PyBoy: giving the NPC the field
player's type 0 (right tiles, wrong frame semantics for an NPC), and resolving it as a
plain NPC `$14` (the sheet allocator then broke the whole group). The fix that works
keeps the player's sheet and swaps only the frame id to Milayou's NPC frames. **Rule**:
when replacing a sprite, list every id that draws from its sheet (`$E0` the stand-in,
the naming icon, the field player) and test each on screen.

### A copied room's exits must be connectable (S128 r3)

The arena copy worked, but nothing led into it: a copied room keeps the game's exits as
plain rows, and only door objects could be connected — the user had to delete and
re-add cells per state. **Rule**: whatever the editor copies must be editable through the
same gesture as what the user makes (double-click → connect both ends).

### The in-place builder is one at a time (S129)

`build_project` / the test suites stage the generated banks INTO the repo's `patches/`
and `disassembly/` and restore them afterwards. A `test_compiler` run started while
another run (or an edit-and-build) was in flight read the other run's staged template
and failed a pin check that was fine on its own. **Rule**: never run two builds in the
repo at once; run long suites in a copy (`tar` the tree — not `.git` — into scratch) or a
`git worktree` for a baseline, and keep the repo for the one build you are watching.

### A model of the RAM must be the game's model (S129)

The SM83 test of "owns 4 monsters" counted 2: the test put farm monsters at `$CAC1 +
slot × $95`, but the patched ROM0 `GetMonsterDataPtr` rebases every farm slot into SRAM
(S60 CF3). The code was right (PyBoy on the real save agreed); the fixture was wrong.
**Rule**: in a stub-call test, place data where the game's OWN accessor says (call it to
get the address), never where an old doc's formula says.

### Defaults are game text too (S129)

Two step defaults ("Your bag is full!", "A monster joined!") and a quest's built-in
bag-full words were 17 cells — one past the box. The S127r3 rule covered fields the user
types, not the words the editor writes for them. **Rule**: every default text goes
through `textenc.flow_boxes`; the app test runs `spec_problems` on freshly added steps.

## S130 — every battle skill (ten families in parallel) + the raising census

### Read the common exit of a dispatch, not only your branch (S130 F1)
**Symptom**: the status validator was fine on single statuses and failed "decay" / "round_st"
as soon as two one-shot compulsions stacked. **Root cause**: every forced action code
($11/$13/$0F/$DB/$12-$18) leaves through `Jump_053_462c`, which calls `ClearOneShots_4b39`
(+5 &= $C0) — all pending one-shots drop at once. **Fix**: clear all bits in
`status_forced_action`. **Rule**: when modelling one branch of a dispatch, read the shared
exit it jumps to.

### A waypoint chain that stops early: check the pre-MISS gates (S130 F1)
**Symptom**: an enemy's whole action vanished (only `target_fetch`), no status reason.
**Root cause**: a target with `$DB42` bit7 "easily dodges" every flags8-bit7 action BEFORE the
MISS machine (`$53:$563C`). **Rule**: snapshot `$DB42`; when a chain stops early, check the
pre-MISS gates (`$5678` guard, `$563C` easy dodge, `$56E1` iron) before suspecting the model.

### A forced cast on a party slot may not be what acts (S130 F1, F5, F6)
**Symptom**: a forced `--skill` on party slot 0 ran Attack (or another skill), MP was not
spent, the handler waypoint never fired. **Root cause**: two engine paths replace a
commanded action at act time — a `$DD0B == 2` actor that is not first in the round
RE-DECIDES (`$53:SetupSub_4692` → state $18 / `$46A8`; its CalcSkillDefense evaluations
appear before `target_fetch`), and the obedience roll replaces a disobedient monster's command
(Darkdrium). **Fix**: take the skill from the queue at the target fetch. **Rule**: force rig
casts on mode-0/1 actors or slots 1/2 (or poke `$DD0B`), cast the skill under test from more
than one slot, and count the handler waypoints per skill and side before trusting coverage.

### Party paralysis is a loss condition (S130 F1)
**Symptom**: a rig battle ended mid-round with everyone alive. **Root cause**:
`BattleFunc_76c8` ends the battle when every live party member is paralysed. **Rule**: keep at
least one party member immune in long captures.

### Where a rig's pokes go (S130 F1, F7, F10)
**Symptoms**: (a) next-round board comparisons broke after re-arming a status; (b) a `$DB42`
poke made at battle init never showed up at the cast; (c) a per-round status poke "restored"
the bytes a dispel had just stripped. **Root causes**: (a) the re-arm happened after the
round_start snapshot; (b) `$DB42` is rewritten after battle init (and cleared every phase 9);
(c) between actors the engine passes through `$D9EC = 6`, so a poke loop over `4 ≤ $D9EC ≤ 6`
re-applies mid-round. **Fix / Rule**: re-arm pokes INSIDE the round_start hook (before its
snapshot) and record them in the event; per-combatant flag pokes go in the per-frame
command-phase block, not the init block; board pokes only at `$D9EC` 4/5.

### One file per rig battle, then merge (S130 F1)
**Symptom**: corpus capture slowed to a crawl past ~25 MB. **Root cause**: the
append-and-rewrite JSON loop is quadratic. **Rule**: write one JSON per rig battle and merge
once at the end (gzip the result; drop the tags nobody validates).

### A "free" scalar gap can be element 2 of a base+offset table (S130 F23)
**Symptom**: on the patched build, Blaze in 2-3 enemy battles did 0 damage to Blaze-res-0
targets and full damage to Blaze-immune ones. **Root cause**: `$DB86` (the S45 alias stash, a
"free `ds` gap" after `wJoinability $DB85`) is `wJoinability+1`: `SaveBtlS_47e0` writes the
per-enemy array `$DB85 + c`. With ≥ 2 enemies it holds enemy 2's joinability (3), so
`FarSkillFork`'s `$DB8A == 0 → [$DB86]` alias ran the Firebal handler for Blaze. **Fix**: none
applied (patch owner): move the stash or gate the alias path on a real custom id. **Rule**: a
named scalar in `wram.asm` may be the base of an indexed table — grep for `ld hl, <name>`
followed by `add l`, not only for absolute references; test with 1, 2 and 3 enemies.

### A crit skips the damage handler (S130 F23, F4)
**Symptom**: two flags8-bit4 hits had a post-calc value and an apply but no `calcdef_in`.
**Root cause**: the crit roll ($53:$586A) runs before the $52 handler; on a crit the handler
is skipped and `$53:$5941` builds the damage from ATK, then clears +4 bit7 — the flag is gone
by the end of post-calc. **Rule**: detect a crit by the missing core entry after the crit
gate, not by +4 bit7 at the apply.

### Caster tails need a surviving target (S130 F23)
**Symptom**: TwinSlash/Kamikaze killed the target and the caster took no recoil. **Root
cause**: after a KO the act machine goes to state $1A and never reaches the state-4 tail
dispatcher; a dodge / miss / zero damage skips the apply and the tail too. **Rule**: model
caster tails as "after an applied, non-lethal hit".

### Filter core waypoints by act state (S130 F23)
**Symptom**: `calcdef_in` events at act state $19 for party actors with `$DD0B ≠ 0`, before
`target_fetch` (278 in the corpus) — each steps the RNG. **Root cause**: the act-time AI
re-decide evaluates CalcSkillDefense. **Rule**: inside a victim group take core waypoints only
at `$D9ED == 1`.

### A table addressed with `ld de, Label` was rendered as code (S130 F4)
**Symptom**: two families quoted the crit table as "$53:$4000/$4001 + species"; the asm had
`ld de, DispatchEntry_53_0` and 442 bytes of `ld [bc],a` / `inc bc` "code". **Root cause**:
mgbdis named the first label after a dispatch `dw` list "Dispatch entry 0" and disassembled
the data. **Fix**: `db` rows `CritChanceTablePartyLink_4025` / `CritChanceTableEnemy_4102`,
byte-identical. **Rule**: when code does `ld de, X / add <index>`, X is a table — resolve the
label in `game.sym` and look at the bytes; never trust a generated name.

### A setter search by literal mask misses `or d` (S130 F4)
**Symptom**: S89 searched banks $50-$5F for `set 6,[hl]` / `or $40` / `ld [hl],$40` against
`$DB42` and concluded the ×1.5 setter was "elsewhere". **Root cause**: the writer is a shared
tail (`ld a,[hl] / or d / ld [hl],a`) whose mask is loaded by eight small stubs (`ld hl,$dcXX /
ld d,$40 / jr ladder`). **Rule**: to find a writer, list every `ld hl, <base>` (and `ld de,
<base>`) site and read the NEXT store through it, whatever the operand.

### Measure the RNG idle count at every new waypoint pair (S130 F4, F8)
**Symptom**: none — two traps avoided. The crit message wait polls `$DD80 & $DD9A` for
several frames, which looked like an idle-step site (measured k = 0, 507/507); in the multi-hit
loop the snap-out roll sits one animation after the apply, the continuation → re-pick is the
same frame and the continuation → next fetch is one frame (~46 steps). **Rule**: measure k on
every new pair of waypoints before placing an idle; assuming the S86 classes would have put
the CallHelp early-stop read and the re-pick on the wrong RNG.

### Rig runs are deterministic (S130 F4)
Re-running the same `measure_f4.py` battle produced the identical event stream (158,794
events, same RNG trajectory). **Rule**: a recipe + the rig reproduce a corpus exactly; a
changed count means a changed rig or ROM.

### A hook sees the memory BEFORE its instruction runs (S130 F5, F9)
**Symptoms**: group-sweep victims "lagged by one" (MP0 victims 4,4,5,6,0,1); Chance outcome
targets all looked like "self"; the rewritten dragon target read 0/255. **Root causes**: the
`$53:$520C` target-fetch hook fires before the fetch loads `wBattleTargetIdx` / `$DB89` (the
walk stages the next slot in the queue byte); the hook at `$52:$7AF6` fires before `ld [hl],a`
writes the target. **Fix**: read the victim at `miss_in` / `miss_rng`, the queue at the
re-run's actor fetch. **Rule**: never take a value from a hook at the routine (or store) that
produces it — hook the next waypoint.

### Dedupe polled hooks in the callback (S130 F5)
**Symptom**: `apply_in` events exploded (hundreds per action). **Root cause**: `$52:$6D56` is
re-entered every frame while the apply animation waits. **Rule**: keep the first hit of each
run inside the callback, not afterwards.

### Commit-time decisions need unforced runs (S130 F5)
**Symptom**: commit-time row outputs never reached the queue in forced runs. **Root cause**:
the rig rewrites the queue every frame of phases 4-6. **Rule**: validate commit-time
decisions only in unforced (AI) scenarios.

### A hook right after a `call` can stall PyBoy (S130 F6)
**Symptom**: a rig battle with BladeD counters ran at ~35 frames/s and never finished; no hook
fired repeatedly; a faulthandler dump showed the time inside `p.tick`. **Root cause**: the hook
at `$52:$7C18`, the instruction after `call BattleRNG` in `BladeDCounter_7bec`; every other
address in the routine was fine. **Fix**: hook `$7C47` (after the RNG1 writes) and model the
step in between. **Rule**: when a capture crawls, bisect the HOOK LIST first (`F6_NOHOOK=tag,…`
in `measure_f6.py`), not the scenario; avoid hooking the return address of a call.

### `pkill -f <pattern>` from the tool shell kills the shell (S130 F6, integrator)
**Symptom**: the Bash tool call died with the background job it meant to stop. **Root cause**:
the tool's own shell command line contains the pattern. **Rule**: kill by PID (`pgrep` first)
or use a pattern that cannot match itself (`pkill -f '[m]easure_f6'`).

### For clamp code, model the check's return registers (S130 F7)
**Symptom**: a "min(999, cap)" model of Upper/Speed predicted DEF 840 for an enemy the engine
left at 999. **Root cause**: the clamp writes the BC of the cap check that FAILED, and the
999 / 511 test runs before the per-slot cap. **Fix**: model the check routine literally
(carry, zero and BC). **Rule**: for clamp code, model the returned registers, not the intent.

### Never force a queue with a counter that moves mid-round (S130 F7)
**Symptom**: a schedule keyed on the `round_end` waypoint (`$53:$4640`) never advanced.
**Fix**: count `round_start` waypoints and latch the round index in the command phase
(`$D9EC == 4`). **Rule**: the queue is also read at act time — a counter that increments
between the order build and the act phase changes the CURRENT action.

### Take the post state at the end of the effect's own machine (S130 F7)
**Symptom**: a "post" snapshot of UltraDown / Transform showed no change. **Root cause**: they
apply in later act states (`$53:$65AC` machine, act state 5) after the handler returned.
**Rule**: snapshot at the end of the effect's state machine (`UltraDownEnd_66bd`, `$52:$6D37`),
not at the dispatch return `$52:$6CDD`.

### A 0-mismatch validator proves only the branches it saw (S130 F8)
**Symptom**: a SideStep-status target "dodged" 50 % in the sim, more often in the engine.
**Root cause**: `battle.miss_gate` returned 'pass' after a failed 50 % roll, while the ROM
falls through to the AGL ladder — exactly as §15.10.9 already said. The code drifted from a
correct decode and no corpus had exercised the branch. **Fix**: fall through (S130 F8).
**Rule**: re-read the code against the decode for every branch the corpus never hit.

### A waypoint that does not fire is data (S130 F8)
**Symptom**: "damage mismatch, engine None". **Root cause**: a 0-damage hit never enters the
`$52:$6D56` apply (the "no damage" route). **Rule**: treat the absence of an apply as the
engine's 0; never read a stale `$DB56`.

### Measure a slot's "source" by transforming into it (S130 F9)
**Symptom**: a Transform into a summoned helper copied a stranger's stats. **Root cause**: the
engine's source for slot 3/7 is the enemy_stats row `$0100 | $DC3C` (472-475), not the
helper's own row. **Rule**: measure what the engine reads, not what the summon code suggests.

### Rig pokes do not survive a KO (S130 F9)
**Symptom**: a KO'd, rig-poked monster came back with different stats. **Root cause**: every KO
reloads the slot from its source (bank $51 entry 15). **Rule**: the model must know the
source (`Board.base`); a poke is not the monster's stat.

### Check that A survived a re-pointed store (S130 F10)
**Symptom**: the model predicted +7 & $33 after DeMagic on an iron target; the engine wrote $11.
**Root cause**: the iron branch `push hl / ld hl,$dd13 / … / pop hl` leaves A = $DD and the
following `and $33` uses it. **Rule**: when a branch re-points HL around a store, check
whether A survived before the next ALU op.

### Check the index scale of every array helper (S130 F10)
**Symptom**: reverting party slot 1 changed slot 2's level; slot 2 changed enemy slot 4's.
**Root cause**: `ByteArrayWriteX2_6546` is the word-array index helper (`add a`) used on byte
arrays — a vanilla bug. **Rule**: check each array helper's index scale against the element
size of the array it is used on.

### The AI chain category comes from the option-list tag (S130 F10)
**Symptom**: DeMagic chain runs showed cat-1 rules. **Root cause**: the chain is picked by the
`$DC64` TAG, not by the record; the rig's random tags ran other chains. **Rule**: derive the
category from the actor's `$DC64` pair when validating.

### A stub that leaves a routine mid-call must restore SP (S130 raising)
**Symptom**: the raising census hung inside `tick()` after hundreds of stub calls. **Root
cause**: the past-the-max-level apply path ends in bank $51's battle-screen redraw, which waits
forever at the title; the hook that jumps out to the stub's park left that routine's stack
frames behind, and SP drifted down into WRAM. **Fix**: `tools/census_raising.py` `TAIL_HOOK`
saves SP when the stub starts and restores it before setting PC to the marker write. **Rule**:
any hook that abandons a routine must also abandon its stack.

### Detect a stub's completion by a marker byte, not by the PC (S130 raising)
**Symptom / root cause**: a driver that ticks frames until the PC sits at the stub's park
loop can miss the end of the call — at the end of a frame the PC can be inside an interrupt
handler, not at the park loop. **Fix**:
the stub writes $A5 to a marker byte after the call; the driver ticks until the marker is set
(`stub_rst`, `run_learn`). **Rule**: poll a byte the stub writes, never the PC.

### Parallel family work: a frozen base, a 3-way merge, a registry (S130)
The ten skill families were built in parallel working copies (`wt/F1` … `wt/F10`) from one
frozen base copy and merged back by 3-way merge against that base. What made it merge cleanly:
a registry in the shared round loop (`battle.py` ACTION_HANDLERS, POST_CALC, … — BATTLE_SKILL_SYSTEM
§15.11) so each family ADDED a module (`skillfx/*.py`) instead of editing one function, and
every shared-file edit marked `# S130 Fn`. The one collision was a name: F4 and F6 both created
`POST_ACTION_HOOKS` with different call sites — F6's was renamed `POST_SWEEP_HOOKS` at the merge.
**Rule**: for parallel work on one loop, land the extension points first, freeze a base, give
each worker its own registry names (prefix new ones), and merge against the base, not each
other.

### Never seed a reproducible roll from Python's hash() of a string (S130 Balance)
`hash((seed, 'dive', gid))` differs per process (PYTHONHASHSEED salts str hashes), so the
same "rolled team" changed between runs and a gate-9 dive read 78 % then 94 % clear.
Seeds that must reproduce (an anchor JSON re-derived by a selftest, a per-fight cache)
come from `hashlib` (`balance._seed`).

### A "strong player" heuristic must not let support outscore offence (S130 Balance)
`skill_value` scored a heal by its raw power (HealAll ≈ full HP), so "best of six rolls"
picked three Healers that never attack: strong teams lost to Gate of Villager floors the
casual teams won at level 1-2 (battles ran to the 60-round cap). Fixed by capping heals at
30 and rating members on bulk + offence + at most one heal — caught by an agent reading
the anchor's rows, not by any validator: sanity-read the curve before shipping numbers.

### Search a noisy, capped win curve from below (S130 Balance)
Bisecting 1..99 assumes the win rate rises with level. It doesn't at the top: rosters
reach their level caps, the cap-swap pulls in odd members, and a team "at 99" can do worse
than at 30 — so "test 99 first" reported "99+" for fights won at level 24.
`balance.first_level` probes 1, 2, 4, 8 … up to the first success and bisects below it.

### A whole-round replay finds the idle gaps a per-waypoint validator never sees (S130 P3.15b)
**Symptom**: the Command corpus replayed every round through `battle.simulate_round` with
an oracle idle (the engine RNG at each waypoint). It failed on confused actors, on snap-outs
after a hit, on act-time re-resolves and on party Attacks, although every per-step validator
was green. **Root cause**: four places where the engine spends frames, or picks, at a point
the round core did not mark. (a) The confused action pick comes ~40 frames after the curse
stage ("is confused" text). (b) The on-hit snap-out roll comes after the damage animation.
(c) A re-resolve / dead-target re-pick runs at the bank $58 fetch (`qfetch`, d9ed $19 / 0),
frames BEFORE `target_fetch`. (d) The party side of the plain-attack target service is an
estimate argmin (`$41E9`), not the enemy's front-weighted roll. The per-step validators had
taken the engine's state or target at each of these points, so they never tested them.
**Fix**: idle classes `pre_conf` / `pre_snap`, the oracle maps `pre_target` to the earlier
of `qfetch` / `target_fetch`, and `battle.party_attack_pick`. **Rule**: when a model is
validated waypoint by waypoint, also replay whole rounds from one injected state per
waypoint class. Anywhere the replay drifts is an idle class or a decision nobody modelled.

### "Plan $81" was the top-menu PLAN, not a Command switch (S130 P3.15b)
Earlier sessions forced wMenu_selection = $81 and called it "Command". Driving the real menu
showed that $81 is the PLAN entry of FIGHT / ITEM / PLAN / RUN. COMMAND is the 4th TACTIC
in PLAN's per-monster list, and its order goes straight into the action queue. Two things
followed that the poked runs could not show. A FIGHT round never asks for orders: a
tactic-3 monster just attacks. An obeyed order is never re-targeted, and it fizzles on a
dead target. **Rule**: before naming a RAM value after a menu entry, drive the menu once
with the joypad and watch which byte each press writes.

### A long background job dies with the turn in a cloud workspace — make it resumable (S130 Balance)
The anchor rebuild (~3 h) was started with `nohup … &` and the turn ended; the workspace was
reclaimed while idle ("up 0 min") and the build vanished — twice, once after a real crash
nobody saw for 30 minutes. Long builds now append each finished unit to a `.partial` file
(tagged with the simulator version) and resume from it; and the session stays in the turn,
polling, until the job is done.

## S131 — Balance follow-ups (P3.15b)

### A room change is not over when wMapID changes (S131, PyBoy)
**Symptom**: the special-room walker re-planned from map `$63` cell (8, 0) — a wall in that
room — and gave up; a 20-frame "nothing changes" settle did not help. **Root cause**: wMapID
flips at the start of the transition; the screen is white and `$FF97/$FF98` still hold the OLD
room's cell for the whole fade (`$C88A` = 1, wGameState 0 — every quiet-looking test passes).
**Fix**: after a map change, wait ~420 frames before reading the cell (`census_dive.py
measure_specials`). **Rule**: a transition's end is the new cell / a drawn screen, not a quiet
RAM byte; read the position only after it.

### One log tag with two meanings skews a metric (S131)
**Symptom**: the S130 anchor reported up to 13 % "unmodelled" actions in G class matches for
heal-heavy teams, yet no unmodelled skill was in those fights. **Root cause**: the round core logs
`'no-effect'` both for a skill with no core (a real gap) and — through f5_heal — for a heal on a
full-HP target (the game's own "no effect"); the Balance service counted both. **Fix**:
`balance.count_actions` counts only the skill-id payload. **Rule**: before turning a log tag into
a metric, list every site that writes it.

### A name in a table is a claim — check it against the exits (S131)
`dwm/map_names` called `$61-$64` "Forest Maze Gate Floor 1-4" and bank $0B called them
"sub-rooms"; their exit tables show the forest maze's other rooms (one screen each, edge exits
back and forth, two wrapping onto themselves). Modelled as gate floors they would have been wrong
twice (no boss floor, no random battles of their own floor). **Rule**: identify a room by where its
exits lead, not by a label someone typed.

### Build exactly what you priced (S131 r3)
**Symptom**: the user's anchor build stopped at once ("stopped (0 parts saved)"); its new log showed
`no parent form for species 200` seven calls deep in `kits.build_member`, at Starry Night / S class /
Judgement. **Root cause**: the breeding closure priced each route from specific parent entries, but
the builder re-picked every bred parent as "the cheapest route with at least this plus" — a
different, deeper route; high-plus late-game routes (+14, +16) recursed past the generation guard.
**Fix**: a route keeps the parent entries it was costed from (`kits.StepPool` refs, `_route`), and
`build_member` follows that tree (depth = its generations, grind = its charge). **Rule**: a cost
model and its builder must walk the same structure — store the choice, do not re-derive it.

### A long parallel job needs a log of its own (S131 r2)
The Balance tab's build ran 16 workers and showed only "Stopped" — a worker's exception killed the
pool and the traceback scrolled away. `build_balance_anchor.py` now appends to
`extracted/balance_vanilla.build.log` (platform, progress, each failed unit's traceback;
`faulthandler` for hard crashes) and a failed unit no longer stops the others. **Rule**: anything the
user runs unattended writes a log file they can send back.

### A model that prices with one rule and builds with another drifts (S131 r4)
The first S131 anchor showed kit members at +20-22 for ~3,000 exp of grinding, a Gate of Sleep floor
"unwinnable at 99" (members stuck at level 42-44) and a Judgement spike. The breeding closure
computed plus with the level-sum bonus of level-10 parents (+0) while the builder used the game's
rule with the parents' real levels (late recruits at 40+ → +4 per cross): the closure believed no
high-plus route existed, so capped members never re-bred; the re-breed also asked for the plus of
the CAPPED level, not of the level its exp reaches. **Rule**: the search and the builder must use
the same game rule with the same inputs; read the anchor's kits (plus, grind, levels reached), not
only its level numbers, before accepting a rebuild.

## S132 — the Rooms tab made usable (paint lag, side rail, Borrow palette, Draw, Play here)

### Profile the slow path on the USER'S project before touching it (S132)
**Symptom:** "Why is placing tiles so incredibly laggy". **Root cause** (cProfile, the user's
project, offscreen): three separate costs — every mouse move recomposed the whole screen in
PIL (320 8×8 images, ~14 ms, even inside the same cell); the stroke's end refreshed hidden
tabs, every picker picture, every minimap thumbnail and the tileset map (~350 ms); and 0.7 s
later the bank space meter re-emitted the WHOLE project and LZ-recompressed every layout and
tileset on the UI thread (2 s — the biggest, and invisible from the canvas code). **Fix:**
skip unchanged cells, a buffer compose from cached row strips (pixel-identical, 5×),
coalesced side refresh with only the edited screens' thumbnails, lazy hidden tabs, memoised
compression, the meter measuring only its four banks. **Rule:** measure the user's real
project end to end (mouse event → stroke end → the next idle second) — the cost that hurts
may be in a timer far from the code the complaint names.

### A harness that re-pokes after the load hides what the room's script wrote (S132, PyBoy)
**Symptom:** the story census said an arena class win changed nothing — the cascade's
counters were back at their old values. **Root cause:** `Engine.start` re-pokes the
recipe's RAM after the room loads (right for a cutscene's set-up), so the Arena Lobby's
entry script — which runs the whole victory cascade in the arrival frames — had its writes
overwritten by the pre-state. **Fix:** `start(repoke=False)` (a story state: poke before the
warp only). **Rule:** when measuring what a room's own scripts do on arrival, never write
the same RAM after the arrival.

### The event-flag bitfield is not all flags (S132)
**Symptom:** the census reported "flags" $0190-$0196 and $0240-$0247 set by the game and not
by the model. **Root cause:** bytes $D9CB-$D9E9 of the $D99B bitfield are engine variables
(EVENT_FLAGS "Free Flag Slots" audit): $D9CD = `wColiseumBattle` ($FE → "flags" $0190-$0196),
$D9E3 = the King's speech code. **Fix:** compare flags only in $0000-$017F (+ the
script-referenced $0248-$0257), the rest as RAM. **Rule:** before diffing flags, take the
audited flag range, not "every bit from $D99B".

### Project() changes the dict you give it (S132)
**Symptom:** test_app `s132_rooms_ui`: "script id 'quest:medal_vault' already exists" on the
second Play. **Root cause:** `Project(data)` lowers quests / cutscenes INTO `data`; Play here
passed the live document. **Fix:** `Project(copy.deepcopy(doc.data), …)` as every other
caller does. **Rule:** never hand the Document's dict to `Project()`; the test's "document
unchanged" check is what caught it.

### A boss room's arrival is not the win (S132, PyBoy + decode)
**Symptom:** a win tail armed after a warp into the Gate of Beginning's boss room ended at
the Castle with the priest's heal, not the King's speech. **Root cause:** the boss room's
ENTRY script writes `$D92B := 6` on arrival (script 0 pos 0 — a WarpWing out of the gate gets
the priest); the WIN branch writes `$D9E3` (the speech) and `$D92B := 7` right before the
tail (script 1 pos 69 / 74). **Fix:** the census writes both as the boss script does before
arming the tail. **Rule:** arming a script mid-way = also doing what it did just before.

## S133 / S134 — campaign-scale capacity (the audit; the 4 MB ROM)

**A file list that enumerates "what the build adds" rots; discover by rule instead.**
**Symptom (S134, found by reading, never fired):** `editor2/core/builder.build_rom` copied
EVERY generated file into `disassembly/` but deleted only `PATCH_NEW_FILES` (a literal list
in `tools/verify_integrity.py`) afterwards — a compiler file the list did not name would
have stayed in the clean tree, and the next clean build would have included it silently or
failed check 1. The first ARC CAP2 place bank (`bank_080.asm`) would have been that file.
**Fix:** both stagers add, by one rule, every `bank_0xx.asm` / `bank_ext.asm` in `patches/`
with no clean counterpart; `build_rom` also removes every file it CREATED. **Rule:** when a
pipeline adds files, the cleanup is "what I created", never "what a list says I create".

**"The engine checks X" needs the engine line.** The "step validation checks tileset_bank <
$80" (ROOM_DATA_FORMAT, KEY_LESSONS S91, DOC_AUDIT S91) came from a dumper's own filter and
was repeated as an engine fact for 40 sessions; it would have argued against banks $80-$FF.
`ReadStepBlock` passes the byte straight through. **Rule:** a claimed engine limit cites the
routine and line that enforces it, or it is a tool's limit (S133).

**A bank's first byte is load-bearing.** `rst $10`, `AudioSaveBankState` and the text engine
remember "the current bank" by READING `[$4000]` and switch back to it — so a code / music /
text bank that does not start with its own number returns the game to the wrong bank. It was
called "convention, ignored" in `dwm/sprite_bank.py`. **Rule:** every bank the build writes
starts with `db <bank>`; `validate_custom_data.check_banks` enforces it on every build (S134).

## S135 — the LZ stream spill (ROADMAP ARC CAP2a)

**A `$0000` in a table the engine walks is a crash, not "none".**
**Symptom (S135, PyBoy, found while tracing every reader of the moved data):** a custom room with
screens 0 and 5 in a 2 × 2 size — walking east from screen 0 into screen 1 set game mode `$FE`
and PyBoy never returned from `tick()`. **Root cause:** the compiler wrote `dw $0000` for the
undefined screens of `RoomAttr_<mid>` ("$0000 = absent", per its own comment), but the bank $17
walk (`label17_409e`) dereferences every word unchecked — it read ROM0 `$0000` as the screen's
row, then a junk attr bank / entry for `DecompressTileLayout`. Bank $60's step tables had the
`$FFFF` guard (CROSSBANK_ROOMS lesson 4) — the render table, emitted by another emitter, did not.
**Fix:** a screen inside the room's size always gets a real row (+ a build warning).
**Rule:** a sentinel is only "none" if the READER tests it — before emitting `$0000` / `$FFFF` into
a table, find the engine line that compares it; when two tables are indexed by the same thing (a
screen), check every reader, not the one you remember.

**When the placement depends on the compiled size, plan before you resolve.** S92 allocated bank
$64 entries by declaration order at load time, which works only while everything fits one bank. A
spill needs every stream's COMPRESSED size before the first reference is resolved, so the plan is
one lazy, cached pass (`Project.stream_plan()`) that every resolver reads — never two allocators
(one for references, one for emission) that could disagree. **Rule:** one plan, read by both the
references and the emitter; a project that fits must reproduce the old layout byte for byte (the
regression pin proves it).

## S136 — place banks (ROADMAP ARC CAP2b)

**An "exact byte count" over asm text must use the assembler's charmap.**
**Symptom (S136, the ROM half of test_s136):** the place planner said a text-only place bank held
14,126 B; the assembled bank held 14,124. **Root cause:** `validators._payload_bytes` counted a quoted
string as one byte per character, but the global charmap maps `".."` to ONE byte (`$61`) — "medals..."
is 8 bytes, not 9. Harmless while the count only fed a "nearly full" check; wrong once it decides where
every room lives. **Fix:** `_string_bytes` matches `disassembly/charmap.asm` longest-first (plan == ROM
for bank $60 and every place bank since). **Rule:** a byte count that drives placement is checked
against the assembled ROM in a test, not only against itself (the non-ROM "meter == plan" check was
tautological — both sides used the same counter).

**A far-call forwarder must hand back every register the old callee returned — including the
"useless" ones.** The script reader returns BC (the word) AND HL (the word's address, in bank $60 —
meaningless to the caller in bank $04, or so it looks). Bank $04's branch tail computes counter +=
(target − HL) / 2 with an absolute target address, so HL is load-bearing. `rst $10` keeps BC / DE /
HL on the way back, so two nested far calls (bank $60 forwarder → place bank) are transparent; a
forwarder that did `push hl / … / pop hl` around its call would have broken every branch in a
spilled room. **Rule:** before wrapping an entry, list what its callers READ after the call (the
whole tail, not the obvious result register) — BANK04_SCRIPT_ENGINE "Parameter counts" had it.

**Script words that are addresses move when the layout moves — compare them by label.** The S136 A/B
(S135 vs S136 build, every screen of the user's rooms) differed at the 5th word: `$4678` vs `$47AB`.
Both were the same branch label (`CustomRoom2_Scr00_L5799`). **Rule:** in an A/B of two builds whose
data moved, map every word in `$4000-$7FFF` to the label at that address in its bank before comparing
— raw equality reports a layout change as a behaviour change.

**A planner's "fit" decision must not collide with what the author pinned.** The first text-section
budget jumped an auto id to the next section start without looking for explicit `text_id`s: a project
with an explicit `$0B00` later in the list stopped loading (duplicate id) — found by the independent
review, not by a test. **Rule:** an allocator that skips ahead first collects every explicitly claimed
number and never lands on (or leaves a gap before) one; a test pins the mix.

**Every "not found" fallback of a room reader must leave the player a way out.** The first out-of-range
exit forwarder returned an empty exit list while the step forwarder returned the dummy step — a stale
save in a deleted room would load into a screen with no exits (KEY_LESSONS v14-v17 says why
DummyExits has five). **Rule:** a new fallback copies the existing fallback's whole set (step AND
exits), not just the part that prevents the crash.

## S137 — room colours in the place banks (ROADMAP ARC CAP2c)

**A size measured by trimming trailing zeros is not a size.**
**Symptom (S137, the ROM half of test_s136):** "the bank's bytes == the plan's count" failed for two
place banks by 2 B each after the rooms' palettes joined their blocks. **Root cause:** the test
measured a bank as `len(bank.rstrip(b'\0'))`; a bank whose last item is a palette ends in colour 3 =
`$0000`, so the measure dropped real bytes. The plan was right. **Fix:** the test now allows the
plan to exceed the trimmed length only by zero bytes and requires nothing after the plan's end.
**Rule:** when data may legitimately end in zeros, measure the end from the layout (a label, the
plan), not from the bytes.

**A census that pokes a state counter never sees a ruled state.** The first S137 render census
poked each state into the screen's counter and read the result — all green, but on a screen with a
"state 0 when nothing else holds" rule the reader's rules ran first and wrote 0 back: state 1 was
never reached. **Fix:** a scenario per rule with its flags made true, and a `render_states` check
that every state was actually reached. **Rule:** when the code under test may overwrite the input
you poke, record what was actually exercised and assert the coverage, not just the equality.

**A data class in a bank nobody meters fills silently.** The rooms' render rows + palettes grew
bank $17 by ~120 B a room since S94b; the space meter never had a bank $17 bar and the pre-build
overflow check never looked at it — the first sign would have been rgblink refusing the build at
≈35-40 rooms. **Rule:** every bank the compiler writes per-room data into is metered or the data
moves to a bank that is (S137 moved it).

**Flags are numbered per project; a save carries the numbers of the build it was made in.** The
user's S136 save had the S136 demo's flags set (`$0159`-`$015F`); the S137 demo's new flags took the
same numbers from the safe pool, so five TINTED HALLs loaded "already painted" (PyBoy). **Fix:** the
demo's entrance NPC clears the demo's flags; the walk-through reads a flag before judging a toggle.
**Rule:** a test ROM continued from an older save must not assume its own flags start clear.

**A per-room table indexed by map id without a bound turns a stale save into a hang.** Found S137
(PyBoy, the user's save stands in map `$78` — an S136 demo room — loaded into a build of the
user's project with 11 rooms): bank $71 `CopyCustomRoomRecord` copies `Custom26DDTable[mapID −
$70]` unchecked → a junk tileset bank `$E1` → `DecompressTileLayout` overwrites WRAM → `wMapID` =
`$FF` → hang; the S136 build hangs the same way. Bank $60 (S136) and bank $17 (S137) are bounded.
**Rule:** the S136 rule ("every 'not found' fallback must leave a way out") applies to EVERY
per-room table — the next one to bound is bank $71's (PROJECT_STATE Open defects S137).

**A vanilla screen effect inherits the vanilla room's geometry.** (S137 r2, user: "For families
with NO monsters caught, the text box DUPLICATES.") **Symptom:** a project librarian, talked to
from the lower half of the screen: the empty family's two-box line ("You haven't caught any
from / that family yet.") was printed at the bottom AND scrolled at the top, over the family
list (PyBoy). The vanilla Library and the same librarian talked to from the upper half: once.
**Root cause:** the library speaks through the text engine into the box the greeting opened —
base `$C83E`, chosen by bank $06's placer opposite the player (`$FFD3` 1 = top, 2 = bottom). The
vanilla Library's counter keeps the player in the upper half, so the game only ever met the
bottom box; the S126 lowering copied the vanilla SCRIPT, not the geometry it relies on. (The
horizontal scroll was a red herring — screen 0 vs 1 differed only in where the player stood.)
**Fix:** op `$3C` (bottom box) before the librarian's greeting (`services.service_ops`).
**Rule:** when a vanilla menu / screen effect runs outside its room, list what the room
guaranteed (player position, box side, scroll, tile slots) and pin each one in the lowering —
and test it from every side of the NPC.

## S138 — stale saves + room songs past $7F (ROADMAP ARC CAP2e)

**Dead vanilla code next to a hook site can be the developers' own version of the feature — and
its bytes pay for the hook.** The CONTINUE loader (bank $15 `ContinueLoadSave`) ends in a `jr`
over 122 bytes nothing reaches (`ContinueGateSaveRelocate`): a gate save continued twice was sent
to the Castle by writing the warp mailbox, `$C8EA := 1` (not the loader's `$80`) and healing the
party. That is exactly "a save that cannot be continued where it stands goes home", designed by
the developers if never run by the shipped game; its first 9 bytes + the `jr` became the
same-size far call to bank $71 entry 10. **Rule:** before designing a hook, read the dead code
around the call site — it may be the recipe, and it is free space no live path depends on (prove
"dead": no reference to its address anywhere, the jumps around it unconditional).

**Try the mechanism with a hook before writing the code.** Before any patch, a PyBoy hook on the
loader's `jr` (`$15:$445B`) poked the warp mailbox like the dead block — on the build that HUNG
on that save; the game started in the Castle and the room record was read only for map 0. That
one run decided the design (a warp armed at CONTINUE needs no "first load the room safely"), and
the same hook-and-poke pattern then measured every variant (hub room, placeholder, valid save).
**Rule:** when the question is "does the engine do X if state Y is set at moment Z", set Y at Z
from a hook and watch — it costs minutes and needs no build.

**A model that another feature changed under it stays green only on projects that don't use that
feature.** `music.model_battle_bgm` compared the raw map id with `$5D`; since S128 bank $71 entry 7
asks ROM0 `ArenaMapID`, which turns the project's arena copy into `$5D`. The census passed on the
example (no arena copy) and on every demo; on the user's project it had 15 / 3,000 mismatches —
since S128, unnoticed. **Rule:** when a feature aliases an input (a copy that "counts as" the
original), grep every model and census reading that input; and run each census on the user's
real project, not only the example and demos.

**A number outlives the thing it named.** Map ids are numbers the editor reassigns: deleting a room
leaves a placeholder, the next new room takes the number. "Is this save stale?" can only see the
first case (no place, or a placeholder); a save in a deleted room whose number was reused loads into
the NEW room. **Rule:** say which half a numeric-identity check covers (help `66_hub.md`) and put
the other half where identity becomes a name (ARC CAP3 / CAP4), instead of pretending the check is
complete.

**A "feature cap" note waits for a trigger nobody watches.** The S64 / S66 / S120 docs all said
"lift the `cp $80` music cap when the first room ≥ $80 ships". The first such room is a project's
22nd; the S136 and S137 demos had rooms up to `$85` without music, so nothing tripped. **Rule:** a
deferred cap gets a meter or a test that fails when content crosses it — or it gets lifted when a
session works in the same code (S138 did, with the bank $71 bounds).

## S139 — animation banks (ROADMAP ARC CAP2d)

**When the same code is copied into several banks, prove WHICH copy ran.** Since S139 the tile
animation player exists once per animation bank (bank $6C + every `$8x`); a check that "every
animated slot shows its authored frames" would pass just as well if the forwarder sent every room
to bank $6C's copy and that copy happened to read the right data. **Fix (the census's negative
control):** patch the HBlank wait out of the copies in the NEW banks only (`jr nz` → `nop nop` at
`TileAnimCopy_A<bank>.hblank`): 6,387 bad tile-frames, every one in a room the plan put in `$82+`,
the rooms of bank $6C clean — so the copy that runs is the room's own bank's. **Rule:** when code
is duplicated per bank (place readers S136, the player S139), break ONE copy and show that exactly
its rooms fail; the stub census's hook on each copy's entry is the cheap twin of the same proof.

**"Nothing else changes" must list what else is allowed to change.** The first in-game census run
flagged the user's `New roomS` ($6C): slots 76 / 78 / 90 / 91 changed outside its own animations
— the room's VANILLA animation (`animation` `$47`, bank $01) moves them, by design, next to the
room's own. **Fix:** the census allows `animation.room_slots(room)`. **Rule:** before asserting
"only X writes this range", list every writer the room has (S99: the vanilla handler; S102: the own
animations; menus: S126) — then assert the complement.

**A label in a comment satisfies a text split.** `t.split('TileAnimDirectory:')[1]` in the first
test_s139 landed in the bank $6C head's banner (`;   TileAnimDirectory: 2 B per room …`), not on
the table, and the directory check failed on correct output. **Rule:** when a test parses generated
asm, anchor labels at a line start (`'\nLabel:'`) — the templates' banners name the same labels.

## S140 — regions (ROADMAP ARC CAP3a)

**Measure the cost before choosing the design.** S133 estimated bank $71 at "≈60 B a room" and
planned a place header + far copy (CAP3) to keep the per-place tables small. Measured from the S140
demo's game.sym (label distance ÷ place count): **15 B a place** (record 8, encounters 3, anim 1,
flags 1, two songs). At 15 B, bank $71 holds ≈950 places, so the tables could stay where they were
and be indexed by a 16-bit place number. That is a simpler engine than a cache that has to be
refreshed. **Rule:** re-measure a carried-over estimate from the current build before it decides an
architecture; label distances in game.sym are the cheapest exact measurement.

**rgbasm only WARNS when a value is cut to fit.** A region's project mapID (`$176`) put into a `db`
where the engine wants the real id assembles as `$76` with a `-Wtruncation` warning, and the build
"passes". With regions, the high byte is real data, so every such cut is a compiler mistake.
**Fix:** `builder.py` refuses a build whose output mentions a truncation. **Rule:** when a byte
gains a meaningful high part, make the assembler's truncation warning fatal for that build path.

**Placeholders that are never indexed still break a model.** In regions ≥ 1 the arena copies' ids
are reserved (the engine finds them as region 0's places in every region), so those regions'
dense tables have a hole there. The first census runs counted those rows as places and mismatched
the ROM. **Fix:** mark them `global_alias` (`place_number` maps them to region 0's P); every census
skips them. **Rule:** a table row the engine can never reach must be marked as such in the model,
not just filled.

**A test harness's convenience can test the wrong thing.** `pyboy_harness.warp(p, $6E, …)` keeps
the CURRENT region for a plain id (a project mapID > `$FF` sets `wWarpRegion`). Carrying region 3,
a "warp to Cities_FOUNT ($6E)" landed on region 3's empty `$6E` slot, not the user's region-0
place, and the talk that followed "failed". **Rule:** with regions, name the region of every
destination in a driver (for region 0, poke `W_REGION` = 1); check where the warp landed (map id
AND region) before reading the result.

**Read the allocator before describing it.** The first doc text said region 0's step counters
were kept across a region change. The allocator (`step_counter_allocation`) puts region 0's
counters in the shared area too; only the reserved / explicit / global places' counters sit below
it. Caught before delivery by reading the code while writing ARCHITECTURE. **Rule:** a sentence
about who shares memory is checked against the allocating code, not against the plan.

**`open(p, 'w').write(open(p).read() …)` empties the file.** The write handle is opened (and the
file truncated) before the read runs. This emptied `editor2/help/_revision.md` (restored from git).
**Rule:** read into a variable first, then write.

## S141 — regions in the game's own moves (ROADMAP ARC CAP3b)

**A cached start state must be taken at rest — "the field is up" is not rest.**
**Symptom (S141, PyBoy, the editor's Play here):** with **My save file** = the user's save (made in
a S140 demo room this build does not have), Play here into any room stayed in the Castle and logged
"the room did not finish loading"; a new game or a story point worked. **Root cause:** since S138 a
save in a missing place CONTINUEs with the warp home ARMED (bank $71 `ContinueCheck` →
`wIsPlayerChangingMaps` 1); the field runs it a moment later. `playback._continue_save` stopped as
soon as `GAME_MODE` was 1 and no box was open — the cached base state held that pending warp, and
every Play here warp written over it raced it and lost. **Fix:** wait for a calm field (no
transition, no script, no box, four checks 10 frames apart — PYBOY_DEBUGGING S140 "Idle"); cache
under a new name so old states are not reused; "arrived" also compares `wMapRegion`.
**Rule:** a state that later runs are built on is saved only after everything the load set in
motion has finished — test it with the inputs that set the most in motion (here: a stale save,
which the user actually had), not only the clean case.

**A "does X keep Y" walk needs a case where losing Y changes the outcome.** The S141 demo rooms were
planned around region-2 TEST rooms with region-0 DECOYS of the same map ids; a move that loses its
region lands in a room that says "BUG" (and the walk sees map id + region). The negative control —
`HubWarp`'s region store removed — failed exactly the two cross-region moves home and passed the
same-region ones: a region-2 loss with the region forgotten still lands right. **Rule:** for a
"does X keep Y" walk, include a case where losing Y CHANGES the outcome (cross the boundary), or
the walk cannot fail.

**A choice box opens on its own — an A held at that moment answers it.** A talk driver that pressed
A on a timer (every 30 frames, held 4) answered YES / NO questions NO about half the time: the
question's last box opens the YES / NO box by itself when its text ends, and an A still held then
confirms the default (NO). **Fix:** press A only while a box WAITS — the print pointer `$C82D` has
stood still for 12 frames — and answer a choice by moving the cursor until `$C83C` shows the answer
(0 YES / 1 NO), then A. **Rule:** advance text on the game's "waiting" signal, never on a timer.

**A vanilla screen's VRAM habits assume a vanilla room's sprite count (S141 r2 / r3).**
**Symptom (the user on the S141 test ROM):** "After breeding, an NPC disappears and the one in
the lower right corner glitches and becomes letters." **Root cause (PyBoy):** the room's NPC
sprite sheets sit at `$8500 + c·$100` (one per distinct sprite, cache `$D7BE`); every WINDOWED
screen effect (Grandpa, a master, "Take…", the shop, the Vault, the farm, the egg appraiser, the
namer) DMAs its window tiles to `$8800+` = sheets 3-5, in VRAM bank 0.
Vanilla rooms that host these menus never show a 4th sheet; the S141 demo room had 5 distinct
sprites. S126 / S127 checked the BG slots `$40-$7F` the menus borrow and missed the OBJ side;
their demo rooms had few NPCs. **r2 fixed the symptom the user named — "after"** (reload the
sheets at the close) — **and the user answered "its still glitching WHILE menu is open"**: two
things that need the same VRAM at the same time cannot be fixed by restoring it afterwards.
**r3:** a custom room's sheets 3-5 live in VRAM BANK 1 (unused tile area in the field), OAM attr
bit 3 set for them. **Rules:** when a vanilla screen runs outside its room, check BOTH VRAM halves
it writes (BG slots and the shared tiles `$8000-$8FFF`) in the busiest room the editor allows, not
a sparse demo; and when two users of one resource overlap in TIME, separate them in SPACE — a
restore at the end only fixes the end. Measure the state DURING the conflict (the menu open), not
only after it.

## S142 — the editor at 300+ places (ROADMAP ARC CAP4a)

**A view that copies the whole project is O(views × project) — and it hides until the project is
big.** **Symptom (S142 audit, a 311-place project in the real editor):** opening took 28 s (the
user's 11 rooms: 4.6 s), every structural edit 0.5-2 s, undo 14 MB a step. **Root cause
(cProfile):** each read-only view built its own compiler `Project` from a `copy.deepcopy` of the
whole document (29 builds while the tabs filled), the breeding view keyed its cache on
`json.dumps` of the whole project (223 calls, 63 ms each), every undo step held two deep copies,
hidden tabs (Cutscenes, Import art) re-read the whole project after every edit, and id lookups /
`tile_usage` were linear scans inside loops. None of it showed at 11 rooms. **Fix:** one shared
model per document revision (`Document.model_project`, the revision bumped by `touch()` and by
every undo-stack move), interned pickled snapshot pieces (`document.Snapshot`), verified id →
index maps, hidden tabs refresh on show, the meter off the UI thread. **Rules:** (1) measure the
editor on a GENERATED project at the scale the roadmap promises (the 300 Copies probe,
`test_app.s142_scale`) before calling a feature scale-ready — a small POC project hides every
O(n²); (2) a read-only view shares one model keyed by a revision counter, never a fresh copy and
never a content hash of the whole document per call; (3) undo stores what changed (or shares
what did not), never the whole document per step.

**A copy must own every per-room object it points at — not only its tiles (S98) but its scripts,
texts and doors.** **Symptom (S142 audit, measured):** a copied room's innkeeper sign given new
words → the ORIGINAL sign showed them too; a copy of the user's breeder room → "one breeding NPC
per script", the project no longer built; copied doors carried the original's door ids (two door
objects, one id). **Root cause:** `copy_room` deep-copied the room dict, whose NPCs / spots /
script table hold script IDS and whose exits hold door IDS — the objects behind the ids stayed
shared (S98 r2 had fixed the same thing for tilesets only: "STOP sharing tilesets by default").
**Fix:** `_own_scripts_for_copy` / `_own_doors_for_copy` (new ids; texts found anywhere in the
copied scripts, but never a string that is also a flag / check / script / room name; doors
unconnected because a door link is two-way). **Rule:** when an editor op copies an object, list
every ID it holds and decide for each kind — own it (scripts, texts, doors, layouts, tilesets) or
share it on purpose (flags, quests) — and test the copy by EDITING it and reading the original.

## S143 — places by name (ROADMAP ARC CAP4b)

**Hiding an id means the NAME must become an id — and a scan with a negative control is the
only way to know none is left.** **Symptom (S143 audit):** ~100 places printed map ids, in 28
pickers re-implemented ~20 times, and room names were not unique (Make editable twice = two
"GreatTree"), so hiding the id would have made two rooms indistinguishable; the game's own
table had five rooms of one name. **Fix:** one module for words (`place_names`), one picker,
unique names enforced at every creation path + renamed on open, the game's duplicates named by
what they are (measured in the disassembly: the Castle's data under unused ids). **Rules:**
(1) before hiding an identifier, make the visible name unique at EVERY place an object is
created (new, copy, clone, import, migration) — a check at rename time alone is not enough;
(2) prove "nothing shows an id" with a scan of every widget text (hidden pages too) on a
generated project at scale AND run the same scan on the old code — S143's found 4,968 on the
S142 code and 0 after; a scan that finds nothing on the old code is not testing anything.

**A QComboBox with group-header rows: appending rows to an empty model makes row 0 current —
the header.** **Symptom (S143, test_app):** a world dialog's room picker returned `None`
(KeyError in `CellPicker.set_room`). **Root cause:** `QStandardItemModel.appendRow` on an empty
combo sets the current index to 0 even when that row is a disabled header. **Fix:**
`PlacePicker.add_entries` re-selects the first place, `setCurrentIndex` skips header rows.
**Rule:** a combo whose rows are not all choices must own "what is current" — never rely on
Qt's default row.

**A warning that assumes the walking party — check rooms where the scene replaces it.**
**Symptom (user S143):** the Arena Battle room copy warned "row 5 has 2 NPCs … shows only 1".
**Root cause (PyBoy on the user's save):** in `$5D` the party is drawn as the room's own NPCs
(`$E0` / `$E1-$E3`) and the match script holds the player; the warning added the walking party
(8 objects a line) on top. **Fix:** `formats.party_walks` → `sprite_budget(party=False)`.
**Rule:** a hardware-budget warning must model what the game really puts on screen in that
room; when a vanilla room "breaks" the rule the editor warns about, measure that room first.

## S144 — kept room states (ROADMAP ARC CAP4c)

**A copy frozen at one moment must answer every test of what it froze — not only drop the other
looks.** **Symptom (S144 audit, the GreatTree copy):** dropping the states other than the post-game
one would have left the copy's ENTRY script testing its own counter (`check_and_branch` on the
screen's counter, flag `$00EE` → the ending scene that writes the counter to 4): a one-state copy's
counter is always 0, so the script would take the start-of-game branch and could write a state number
the screen no longer has (the S128 past-the-list crash class). **Fix:** `room_states.fold_ops` — a
one-state screen's tests become fixed answers against the kept state's ORIGINAL number, its writes go;
a several-state screen's are renumbered; then unreachable steps are pruned. **Rule:** when an editor op
removes alternatives (states, branches, entries), find every reader and writer of the thing that
SELECTED between them — in the whole project, not only the object — and resolve or renumber each.

**A positional table cannot lose a middle entry.** **Symptom (S144 design):** dropping the scripts no
kept state uses — the room's `scripts` map is `{index: id}`, but `emitters._room_scripts` emits one
`dw` per SORTED index, so a missing index 5 makes NPC byte 6 run script 7. **Fix:** a dropped middle
index points at a one-word stub (`<room>_unused` = `end`); trailing ones are cut. **Rule:** before
deleting from a dict that becomes a table, check how the emitter lays it out — a sparse dict over a
dense table shifts every later index silently.

**Flatten a state into its screen with the screen's OWN resolution order.** **Symptom
(`census_room_states --negative`):** the Bazaar's and the Farm's one-state screens drew the wrong
colours when the kept state's layout went up to the screen without its attr. **Root cause:** a
state's attr = its own > its layout item's > the screen rule; a plain screen's = its own > its layout
item's > render.attr — and the screen still carried the BASE attr, which outranks the layout item.
**Fix:** `_flatten_into` writes the state's attr (or its layout item's) explicitly. **Rule:** moving
data between two levels with different fallback chains = write the resolved value explicitly; prove
it with a pixel compare of every moved item and a negative control.

**A room's remembered state uses the project's ordinary flags first — a test must clear BOTH flag
ranges.** **Symptom (walk_room_states, the Castle copy screen 5):** the kept state 0 loaded as state 1
on the user's save. **Root cause:** `Document.add_flag` takes `$0159-$0167` before `$1000+`; the walk
cleared only `wExtFlags`, and the user's save had `$015C` (a flag of the user's own project) ON — the
copy's state rule fired. A test artifact, not a defect: in one project the numbers never collide.
**Rule:** a driver that sets / clears project flags handles `< $1000` at `$D99B` and `$1000+` at
`$D140` (`walk_room_states.ext_set`); a save from another project carries ITS flags in the shared pool.

**States of one screen often share their tiles — a picker must show the people.** **Symptom (the
first dialog screenshot):** GreatTree's five entrance states looked identical. **Root cause:** the
states differ in their NPC lists and exits, the thumbnails drew only the tiles. **Fix:** the
canvas's NPC sprites drawn on, exits outlined, "2 people, 1 exit" under each. **Rule:** a picker of
alternatives draws what DIFFERS between them — measure that on real data before drawing.

**A shortcut in a shared model hides until a feature leans on it — the "post-game" was missing
the ending.** **Symptom (walk_room_states, the kept intro bedroom):** the copy hung the game
(PyBoy's `tick()` never returned) where the every-state copy ran on. **Root cause:** the kept copy's
talk was answered at the story model's "after Starry Night", which had `$00EE` but not `$00EF`, so
its entry script took the ENDING's bedroom branch; the model's `run_ending` (S132) set `$00EE` and
ran the King's cascade only — measured S144 against the real ending, it missed 8 flags and 11
rooms' states (Bazaar, Gate Hub, Farm, Stable, Arena Rooms, MedalMan, Queen …). **Fix:**
`story_state.run_ending` plays the measured chain; `census_story_state` plays Starry Night to the
post-game (40 / 40 playable steps, all equal). **Rules:** (1) a model step that a census "cannot play" is a
step nobody has measured — play it before a feature depends on it; (2) when the game seems to
"know" something after a cutscene, find WHERE it saves: the ending saves only at "TO BE
CONTINUED" after a button + YES.

**A save hook fires before the bytes land.** **Symptom (census_story_state, the ending):** the
CONTINUE booted a nearly new game. **Root cause:** the cartridge RAM was dumped the frame the
`SaveGameState` hook fired. **Fix:** run 300 frames after the hook before dumping. **Rule:** a
hook at a routine's ENTRY says it started; read its results after it returns.

**A decoder that ends a script where the game only pauses it hides what comes after.**
**Symptom:** `$00E5` "set by no decoded script" (S124) — yet the ending sets it. **Root cause
(per-frame watch of `$D9B7` + the script registers):** the Farm's script 0 sets it right after op
`$3E` (change game mode), whose handler yields (`ret`) and resumes when the mode returns;
`script_ops.TERMINAL` treats `$3E` as the end. **Rule:** classify an op as terminal only from its
handler (a `jp` to the script-end path / a room change), never from what it looks like it does.

## S145 — the Capacity tab and the 4 MB arc's acceptance (ROADMAP ARC CAP4d)

**A scale probe made of COPIES measures the copies, not the scale.** **Symptom (S145, the arc's
acceptance):** a fresh 160-room project made in the editor (each room its own tileset) took 22 s
to open — S142 had measured a 311-place project at 4-5 s. **Root cause (cProfile + timing on the
S144 and S145 code alike):** the first space measurement after opening LZ-compressed every
DISTINCT layout / attr grid / tileset (`tools/compress_tiles.py`'s brute-force match search,
16 s); S142's probe was 300 Copies of a few rooms — identical streams, all memo hits
(`layouts._LZ_MEMO`). **Fix:** the same search through a 4-gram index + slice compares —
byte-identical (863 streams of every project in the repo + 300 random shapes, the 160-room
project's whole 4 MB ROM), 37× faster; `--selftest` in verify check 5. **Rules:** (1) a scale
probe must have the DISTINCT content the real use has — copies hit every cache; build it the way
the user will (new rooms, own art) before calling a feature scale-ready; (2) when making a
deterministic generator faster, keep the old one callable and prove equality on every real input
the repo has plus random shapes, then on a whole build's md5.

**"Off the UI thread" in Python is not free.** **Symptom:** the meter's measurement ran in a
`threading.Thread` (S142) — yet opening was 22 s with it and 4.4 s without it. **Root cause:**
the GIL: a CPU-bound Python thread and the UI thread take turns. **Fix:** a fast measurement, and
the first one started from the event loop after `open_project` returns. **Rule:** a background
Python thread only hides WAITING (I/O, a subprocess); CPU work in it still costs the UI its time
— make it cheap, or start it once the window is ready, and time the UI with and without it.

**A page of limits finds the limits nobody listed.** **Symptom (S145, while writing the Capacity
rows):** every screen of a custom room — one-state screens too — gets a one-byte step counter,
and a region's counters share the 640-byte area; 128 rooms × 6 screens stop the build ("step
counters exceed …"), and the editor numbers new rooms by map id, so big rooms hit it inside region
0. No doc listed it as a ceiling (S140 documented the sharing, not the size). **Rule:** when you
show "used of limit" for every ceiling, derive each count from the code that REFUSES (here
`step_counter_allocation`'s two raises), not from the docs' list of ceilings — and measure the
refusal on a generated project.

**A window that reads its settings back makes a test depend on the last run.** **Symptom:**
`test_app.s143_names` failed ("hub" stayed picked) on the S144 code as well. **Root cause:** a
scratch script toggled View → Show technical ids and ended with `os._exit` before Qt flushed
QSettings; the persisted `true` was read back by the test's new `MainWindow()` after the test
had set `PN.SHOW_IDS = False`, so the picker's labels carried ids. **Fix:** `_ids_toggled`
syncs the setting at once; the test pins the setting before creating its window. **Rule:** a
test that builds a window must set every persisted setting that window reads, not the module
flag it copies it into.

## S146 — screens per group: one-state screens share one zero byte (ROADMAP ARC CAP5)

**Before giving a value "a byte of its own", ask who WRITES it — the original game may already
share it.** **Symptom (S145):** 128 rooms × 6 screens stopped the build — every custom screen had
its own step counter. **Root cause:** the allocator gave one-state screens a counter they never
use: the engine only READS a screen's counter (`CustomPtrChase`, `CustomRenderCopy`), state rules
write only states the screen has, and the original game points 65 single-step screens at ONE byte,
`$D998`, that no script or instruction names (a ROM scan: no `$FF12/13/15 $D998`, no `ld [$D998]`,
no pointer load). **Fix:** one-state screens whose counter no script names share `wCustomStepZero`
(PROJECT_COMPILER §2.6 "S146"). **Rule:** list every reader and writer of a resource (templates,
scripts the build emits — after lowering —, the editor's own pokes, the original game's habit)
before sizing it; a resource nobody writes can be shared, and the vanilla ROM is the first place
to look for the precedent.

**A label-only pin is a NAME, not an address.** **Symptom:** while splitting "auto" from
"explicit" counters, treating `{"label": …}` screens as pinned would have kept every kept-state
copy (S144 gives each screen a label-only dict) on its own byte. **Root cause:** S92's label-only
form exists so scripts can NAME a counter; the scan of every emitted script already finds those
names. **Rule:** decide by what the data is FOR (here: is the name used?), not by which schema
form it was written in.

**A negative control that breaks the game can hang the emulator itself.** **Symptom (S146):** the
`--negative` walk (the zero byte poked to 1) never returned. **Root cause:** a one-state screen
then reads 6 bytes past its only step entry: garbage NPC / exit pointers trash WRAM (map id `$10`,
game mode `$5F`, then `$8F` / 5), and PyBoy's `tick` stops returning; first, the walk's own
NPC-list scan (`while byte != $FF`) looped forever on the garbage list. **Fix:** every scan of
game RAM is bounded; each negative case runs in its own process with a time limit, and the same
case without the poke must pass (`walk_counters.py --negative`). **Rule:** a negative control must
be able to FAIL by crashing — bound every RAM walk and run it under a watchdog, with a paired
positive run proving the harness is not what fails.

## S147 — songs at campaign scale: one id per song, songs in any bank (ROADMAP ARC CAP5)

**A per-object field the engine re-reads every tick is a free indirection — reuse the engine's own
init and patch only that field.** **Symptom:** a project song took one sound id PER CHANNEL and had
to sit in banks $74 / $75 (the master table maps an id to ONE bank: stream + record together); the
11th DWM2 song stopped the user's project. **Root cause:** nothing in the engine needs that — ROM0
`AudioProcess` stamps `[$4000]` (the bank it mapped for the record) into channel state +4, and the
frame driver maps state +4 before every tick; the id → record mapping is only how a channel STARTS.
**Fix:** bank $74 `SongStart` runs the unchanged AudioProcess on a dummy record of the channel's
(slot, hw) — so every engine side effect (NR51 mask, +1, +9, positions) is the engine's own — then
overwrites +2/+3 (stream) and +4 (bank) from a song directory (SOUND_SYSTEM §11). **Rule:** before
widening an id space or adding table rows in ROM0, find the state the engine keeps per object and
re-reads; if it already carries the bank / pointer, start through the engine's own init and patch
the state afterwards — no ROM0 change, and the init stays exact.

**ROMX code cannot map another ROMX bank — call the ROM0 routine that does the mapping.** SongStart
lives in bank $74 and must read records in bank $74 while the song's streams sit elsewhere: the
records stay in its own bank (local reads), and the only cross-bank work (AudioProcess's record
read, the driver's ticks) is ROM0 code that saves `[$4000]` and returns to the caller's bank.
**Rule:** keep every table a ROMX routine reads in that routine's own bank; let ROM0 do the bank
switches.

**"Is it playing?" by motion is a heuristic — a rest can last 20 seconds.** **Symptom:** the first
song walk failed BGM #04 (its noise channel's position never moved in 600 frames) and every short
jingle (all channels already ended when the check ran after the talk). **Root cause:** the noise
channel's first rest is 1,228 frames (the Machine says so); jingles end in ~1 s and the talk's idle
wait is longer. **Fix:** capture the channel states at the moment the song STARTS (a hook on bank
$74 SongStart's `ret`) and afterwards check invariants (same bank, inside its own stream; a channel
may end), with frame-exact playback proven by the census against the model. **Rule:** check a
running engine against invariants or a model, never against "it should have changed by now".

**A trigger that adds a script to a room must also give the room what every script table needs.**
**Symptom:** the demo's halls (two bards with talk cutscenes, nothing else) did not build: "script
table has entries but no index 0 (room-entry)". **Root cause:** `lower_project` wired a talk scene
at index `max + 1` = 1 of an EMPTY table; `Document.new_conversation` has always added an empty entry
script, the cutscene path never did — a fresh room + a talk cutscene was unbuildable since S119.
**Fix:** the lowering adds `cut:<room>:noentry` (`[['end']]`) at index 0 when the table has none.
**Rule:** two code paths that create the same kind of thing must share its invariants — test the
path with the smallest input (a brand-new room), not only rooms that already have scripts.

**`--apply` regenerates every region it owns — expect byte-neutral comment drift in files you did not
mean to touch.** **Symptom:** after `build_project.py --apply` on the example, `patches/bank_004.asm`,
`bank_04d.asm` and `bank_056.asm` showed hundreds of changed lines. **Root cause:** their `gd_*`
regions were committed with older comment formats (an address in each label comment, a `dw $60BC`
written later as its label) — the same bytes. **Fix:** compared with comments stripped (identical
bytes), restored those three files from HEAD so the delivery carries only this session's changes.
**Rule:** after an `--apply`, diff code-only (`;` comments stripped) every file you did not intend to
change; deliver only real changes, and note the drift instead of folding it in silently.


## S148 — where a script ends: one rule from the handlers (ROADMAP ARC CAP4 "$3E" box)

**Two decoders, two different wrong "this is the end" lists, two different symptoms.**
**Symptom:** the editor's cutscene decoder ended scripts at op `$3E` (8 scenes short, `$00E5`
"never set" — S144); the copy tool (Make editable) did not stop at `$3E` but stopped at `$16`
— and its copies of the Castle, the Starry Shrine and the Priest gate floor ran into ANOTHER
scene (the Castle's priest never gave the Herb and the run left for the original Castle; the
priest said his other line and kept the heal tune — PyBoy, `walk_replicas.py --negative`).
**Root cause:** each list was made by looking at what an op seems to do: `$3E` "changes the
game mode" (it only requests it and yields), `$16` was named "return" by the S43 decompiler (it
redraws the sprites and yields). Only a handler that stores 0 into `wScriptStateFlags` ends a
script — six of them, all room changes. **Fix:** the handler tracer records `ends_script`;
`script_ops.TERMINAL` must equal it (verify check 5); the copy tool stops only at `goto` and at
those six; old copies are repaired on open (`clone_scripts.py`). **Rule:** a fact two tools need
lives in ONE place derived from the code (the handler analysis JSON), and each tool is checked
against it — a hand-kept copy in a second tool drifts in its own direction.

**A copy laid out by address turns a decoding stop into a jump.** The copy tool emits the decoded
words sorted by address; a word it never decoded is not "missing at the end" — the next decoded
block simply follows, so the copy runs a different scene without any error. **Rule:** when a
decoder output is re-assembled, check that every fall-through of the output is a fall-through of
the input (the A/B here: the copy's executed script words == the original's, arrival to end).

**A scene that grows can become its own cause.** **Symptom:** after the `$3E` fix the census
played GreatTree's arrival scene FORCED, with 5 position mismatches. **Root cause:** the scene now
runs on to a warp back to GreatTree, and `Catalogue.entry_caller` ("which block sends the player
here?") picked the scene's own block as its caller — the recipe put the player on screen 0
instead of 12. **Fix:** a scene's own block is excluded. **Rule:** when a model gets more
complete, re-run every derived choice (recipes, callers, hints) and diff them — not only the
model's direct outputs.

**A stall rule tuned for menus misreads a mode change.** The census treats "the script counter
stood still 900 frames on a screen op" as a hand-over to a menu; a `$3E` mode change (the night
sky) takes longer and then RESUMES. **Fix:** 6,000 frames on a `$3E`. **Rule:** a timeout that
decides WHAT happened (not only that time ran out) must know the slowest legitimate case.

**Regenerate an annotation from the decoder the tools trust, not from the one that wrote it.**
The script banks' S43 comments looked complete ("every dw word annotated") and were wrong for a
third of the words (parameters shown as texts, wrong op names, targets as numbers, reached words
as db). **Rule:** an annotation generator is a decoder: when the decoder is corrected, re-run the
annotation through the corrected one and make its check part of the verifier.

## S149 — battles at campaign scale: enemy rows past 640, battle lists past 128 (ROADMAP ARC CAP5)

**Widening an ID space wakes every reader that assumed the old range.** **Symptom:** none
reported — found by the audit: a monster made from a project enemy row (EID 519+) was always
male (rows 519-532), had a junk gender byte (8, 30, 200 … from row 533), joined with a rival
tamer's master name (EID 561) or as an EGG (EID 606) — PyBoy stub calls of the constructor on
120 and 1,500 rows. **Root cause:** two original lookups that were safe for the original rows
(0-486): the gender read `EnemyGroupTable[EID]` has no bound (512 entries, then
`EnemyStatsTable` bytes), and `CreateForeignMasterNames` is entered for every non-zero high
byte but compares only the LOW byte. S101 (bank $6B, EID 519+) checked the stats copy, not the
other readers of the EID. **Fix:** bank $14 `EnemyGenderCode` / `ForeignNamesGate` (same size;
a project row's own gender code). **Rule:** when an ID can take values the original never used,
census EVERY reader of that ID (indexing without a bound, compares on part of it, sentinel
values like $FF / $0F00 in other fields) before the first project uses the new range — and run
the census past the first few values (the junk began at the 15th row, the egg at the 88th).

**A hook on a routine's head misses a second entry into its body.** **Symptom:** the walk's
hook on the constructor (`label14_40b4`) never fired, yet a monster joined. **Root cause:** the
battle join enters through bank $14 entry 3 (misnamed "party slot init/clear"), which does its
own setup and JUMPS into entry 2's body. **Rule:** measure on the code the result depends on
(here the gender read inside the shared body), not on the function's documented entry; a
zero-hit hook on a head is not proof the body did not run.

**A demo builder's room dict can go stale under the Document.** **Symptom:** THE MUSTER HALL
had no NPCs in the game; the project file showed `npcs: []`. **Root cause:**
`Document.set_room_battles` commits a fresh copy of the project; the builder kept editing the
old dict it fetched before. **Rule:** after any Document write that commits (encounters, gate
inserts, …), fetch rooms again with `d.room(id)` before editing them.

**A harness check that passed by timing is not a passing check.** **Symptom:** S148 — 9 / 780
room-state checks failed on the user's new save, 0 on the S144 save. **Root cause:** those
screens lie outside the room's view; the game's camera leaves them 5-40 frames after a warp (the
originals too) and the harness read 4 frames late — whether it saw screen k depended on the
save's timing. **Fix:** read at the arrival frame. **Rule:** when a check reads a state the game
changes by itself, read it at a defined event (the arrival frame), never "a few frames later";
and when a check flips between saves, look for a race before blaming either save.

**A world / gate number reused across demos inherits the user's progress.** The S149 portals
showed no swirl: the user's save had cleared gate 33 (the S141 demo's DIAL GATE) and the Gate of
Villager. **Rule:** a test ROM's new gates take numbers no earlier demo used, and its portals
are checked as SHOWN in the walk (Iron Rule 7) — the swirl object's hidden bit + the art.

**Test data with values the game never uses tests something else.** **Symptom:** S149 r1 — the
user: the MUSTER HALL's monsters "FAINT AFTER JOINING". **Root cause:** the demo gave the rows HP 1
/ MP 0 (for short fights); the creation roll (×0.80-1.00, `SaveEnem_4821`, rounded down) makes
HP 1 a 0-HP monster 51 times in 52 — measured HP 0/0 MP 0/0 on the r1 ROM, HP 29/29 MP 14/14 with
HP 30. The engine was right; the walk never read HP. The game's own rows are HP 2 or more.
**Rule:** demo rows get values in the game's own range (shorten a fight in the HARNESS — it pokes
the battle copy's HP — not in the data), and a join check reads the whole new record, not only the
fields the session changed. **Follow-up (the user: "0 HP should never be possible"):** what the
game itself never does (a row below HP 2) the editor now refuses — `gamedata.ENEMY_HP_MIN`, old
projects raised on open (PROJECT_COMPILER §2.57 r2). When a test finds data the game would never
hold, ask whether the editor should let it exist at all.

## S150 — the game's own texts: one hook where every text is found (ROADMAP P3.6 / Phase F T-author)

**One resolver can have two consumers — test both.** ROM0 `SaveBankAndSwitch` serves
`CallTextEngine` (SHOW: the engine reads the text from bank `[$C824]`) and `RunTextHandler`
(COPY: the bytes are copied into a buffer, e.g. an item's name into the use line's slot $20).
A hook that only redirected the pointer would show edited texts but copy from the wrong bank.
**Rule:** before hooking a shared routine, list every caller and what it does with the result
(the census stub-calls BOTH; the walk's "pours 1 FairyDew on" check is the copy path in game).
And the bank $41 helper comments (S33-era) said entry 1 "fetches the pointer only" — it copies;
a comment on a helper is a claim to re-measure, not a fact.

**A terminator byte can also be a parameter.** **Symptom:** when the battle tutorial (bank $59)
was added to the dump, its texts ended mid-sentence. **Root cause:** `$FB $F0` = code $FB with its one parameter byte $F0, not
the end; the dump cut at the first $F0. **Rule:** a text ends at the first $F0 that is NOT a
control code's parameter (`textmark.PARAMS`: E8 2, E9 / F8 / F9 / FB / FC 1) — every scanner
(dump, codec, census, walk) uses the one `textmark.scan`.

**"Unchanged" means as the BUILD has it, not as the original ROM had it.** **Symptom:** the
census reported false fails on unedited slots (a skill description, id 224). **Root cause:** a
`gamedata` region of the project had moved that text; the census compared with the original
ROM. **Rule:** the expectation for an untouched item is read from the build under test (its own
slot), the original only for what the build must keep byte-identical.

**Measure which row a screen uses before writing its check.** The walk's use-line check assumed
row 6 ("sprinkles") of the item use messages; the field's FairyDew uses row 3 ("uses 1 X on") —
the hook log showed it. **Rule:** log what the engine is handed on the real screen first, then
pick the row to edit for the demo.

**"Every text" needs a measured boundary.** The field menu's INFO / ITEM / SKIL / OPTN, the INFO
page's ATK / DEF and the HP / MP bar never pass through SaveBankAndSwitch — they are tiles. The
help and ROADMAP say so (T-follow) instead of promising them. **Rule:** when a feature claims a
whole class ("every text"), measure the class's edge on screens and write the leftovers down.

**A negative stub run hangs instead of failing.** With the hook off, a stub call that waits for
a result can run to its tick budget on every case (400 ticks × 3,850 slots). **Fix:**
`max_fails` (stop after 20 fails — the negative only has to fail). **Rule:** a negative mode
gives up early; the positive run keeps the full budget.

**Read a file before opening it for writing.** `editor2/help/_revision.md` was emptied: the
script opened it with `'w'` and then read it. Restored from git. **Rule:** read → change →
write, never open-for-write first (the same file, one handle).

## S151 — items: a new id runs nothing; give it a base (ROADMAP E9)

**What a game does with an id is code chosen by the id — so a new id needs a stand-in.** The
item record (12 B) holds the numbers (price, power, used-up %, flags), but what an item DOES is
two `rst $00` tables in bank $03 plus ~10 `cp <id>` sites in banks $07 / $09 / $12 / $19 / $50 /
$52 / $54. A new id falls off every table. **Fix:** every new item names a BASE (one of the
game's 43); the record copy that every flow does first (bank $03 entry 2) also stores the base
(`wItemBase`), and every dispatch reads it. **Rule:** before adding ids to a table-driven
system, list every site that tests the id (a byte scan for `cp $xx` / `sub $xx` / `+ $AF` near
the copy target, then the disassembly) and decide per site: keyed by the base, or by the
item's own id (the name: banks $52 / $54 read `wItemInUse`).

**A byte scan of the record's RAM is the decode.** All twelve record bytes were placed by
scanning the ROM for every load of `$DA62-$DA6D` (`ld a, [$da6b]` …) and reading each site —
three bytes are read by nothing (+0, +6, +10). Faster and more complete than following the menu
code. **Rule:** for a copied record, scan for every absolute load of each byte of the copy.

**"Unused" scratch must be measured to its end.** The SELL / Vault lists count items at `$D665
+ id`, cleared 48 B and scanned 47 ids — ids 44-127 needed 128 B. `$D665` is staging slot 20
(breeding / trade transit), unused while a menu list is built; 128 B stay inside its 149 B.
**Rule:** when a count array grows, prove the new end is inside a region nothing else holds at
that moment (here: the staging slot is only live during breeding / trades).

**Drive a menu from a known screen, never from a saved state that might be inside another.**
The walk's field-item step pressed A from a state saved right after the shop — facing the
shopkeeper, so A opened the shop again and every later press bought things. PYBOY_DEBUGGING
already said "A opens the field menu when FACING NOTHING". **Rule:** a walk step that opens a
menu first moves to a known quiet tile and faces a wall; grep PYBOY_DEBUGGING before a menu walk.

**A battle shows its own HP copy.** Poking a party monster's record HP during a battle changes
nothing on screen — the battle works on `$DBA3 + 2·combatant` and writes back at the end
(known_RAM_map). The walk's heal check read the record and saw no change. **Rule:** in battle,
read / poke the battle stat tables.

### S151 r2 — a box rule the S127 fix only applied to some services

**Symptom** (user, the S151 ROM): the Vault keeper talked to from below opened its greeting at
the TOP; the box jumped to the bottom when the menu appeared. **Root cause:** the S127 r3 /
S137 fixes (op `$3C`, the bottom box) went to the services whose bug was REPORTED (breeding,
the egg appraiser, the namer, the librarian) — not to the Vault, farm, Medal Man, gate guide
or shops, which share the same cause (bank $06 opens a talk's box opposite the player; every
service screen draws its windows for a bottom box). **Rule:** when a bug's cause is a shared
mechanism, fix and test every user of that mechanism together — the walk talks to all of them
from the lower half (`walk_items.py services`), and checks the next plain talk is unaffected.

### S151 r2 — "the step after it" must not run when the step did nothing

**Symptom** (user): the KEYKEEPER, asked with a full bag, said "full"; asked again he said
"I gave you the key already" — and never gave it. **Root cause:** the demo set the "given" flag
in the step after the Give, and a Give with no room fell through to the next step (S129). The
editor made the mistake the natural way to write it. **Fix:** a Give's `on_full` defaults to
`stop` (the conversation ends after the "full" words; a cutscene goes to its end); `continue`
keeps the old flow. **Rule:** a step that can fail must make the steps after it conditional by
default — an author reads a list of steps as "then", not "regardless".

### S151 r3 — never filter a build's warnings out of sight

**Symptom** (user): "You put so many NPCs in that room some of them are invisible and the whole
thing lags massively. Did the editor not make a warning about this kind of thing?" **Root
cause:** the build DID warn (rows hiding NPCs, 6 of 8 drawn); the session ran the demo build
as `build_project.py … | grep -v WARN` to shorten its output and never saw them. The lag had no
warning at all (measured now: ≈13-14 of 154 scan lines per NPC on screen; 5+ with the party =
half speed). **Fix:** `frame_budget` warnings; the demo script compiles its own project and
stops on any warning about its rooms; the walk measures every demo room's speed. **Rule:** a
build's warnings are read, not filtered — a demo / test project must build with ZERO warnings
about the content the session added; anything a player can see or feel (sprites, speed) gets
a walk check (here: ticks per frame ≥ 0.97 in every room).

## S152 — the opening: the first load wipes what you set before it (ROADMAP E3 a2)

### A new game's first field load zeroes the story range again
**Symptom:** the first NewGameStart set the original opening's flags ($0001 …) and room bytes
before the first load — every one read 0 in the room. **Root cause (measured, PyBoy):** the new
game's first field load runs with `$C8EA` = 0, and bank $01 `ClearAnimationState` then zeroes
$D92A-$D9E9 (step counters, room bytes, flags $0000-$0277) — after the title's own clear. **Fix:**
NewGameStart sets only EXTENDED flags ($1000+, outside the range); the game's own flags / bytes
go into the start room's first scene (or the Milly hook's arrival scene). **Rule:** state a new
game must start with is written AFTER the first field load — by a scene — unless it lives
outside $D92A-$D9E9.

### The warp mailbox needs its destination even when wMapID is already right
**Symptom:** the room start (wMapID = the room, `wIsPlayerChangingMaps` = 1, the cell in
`wWarpSpawn*`) loaded the Castle. **Root cause:** a warp arrival takes its room from
`wWarpGateId` (bank $0B entry 0 commits it to wMapID), which the title's clear left 0 = map 0.
**Fix:** `wWarpGateId` := the map, `wWarpFlag` := 0. **Rule:** use the whole mailbox (destination,
flag, cell, region) — never half of it.

### A replaced script tail takes its side effects with it
**Symptom:** with the Milly hook, flag `$0000` (the bedroom done) stayed OFF after the whirl (the
intro walk's story check). **Root cause:** S121 replaced the bedroom tail (pos 951-1044) whose
LAST steps set `$0000` and `$D974`; the replacement did the visible part only. **Fix:** the hook
script sets both (S152). **Rule:** when a hook replaces game script, list every state write of the
replaced words (flags, RAM) and keep them — not just what the player sees.

### "0000" — a monster from an enemy row has no name
**Symptom:** the first monster LOGGO gave was called "0000". **Root cause:** the constructor
zero-fills the nickname; the game names a joining monster on the join naming screen and its
scripted gifts use the few named EIDs. **Fix:** story command 4 `name_given` after every
project give (the species' default nickname; optionally the naming screen). **Rule:** walk
every new give path to the monster's NAME and stats on screen, not just "it is in the party".

### A text after the naming screen needs init_dialog
**Symptom:** after the naming screen the farm menu opened and the keeper's farewell never
ended (script waiting, no box). **Fix:** the game's order: `close_text`, op `$04 15`,
`init_dialog`, the next text. **Rule:** copy the game's own sequence around a screen (the
Castle's hero naming, Grandpa's newborn) — op `$04` screens close the dialog.

### "Purely via the editor" is a test, not a claim
The demo project was made by driving the editor's window, dialogs and undo commands
(`tools/walk_opening.py make`), then walked from the title in PyBoy. Every gap it hit — the
nameless monster, the stuck farewell, flag names with spaces refused at build — was a real
editor bug a user would have hit; three of them were found only by the walk, none by the unit
tests. Help 75 was written from that project.

### S152 r2 — a walk over two screens: do what the game does, and look at the frames
**Symptom** (user): "In second screen, milly disappears. THen warubou is sitting inside the
entrance hall. Then he goes ABOVE the hole and then milly appears. Not ideal. See how vanilla game
does it." **Root cause (a frame log):** the r1 scene walked the player off the screen's top edge —
the engine's scroll started while the scripted walk still ran and left her one row below the new
screen; the walk checks only asked "which screens, which room at the end", never "is she on the
screen". The door object sat on the trunk above the hole. **The game's way** (GreatTree's old man,
map $01 script 0): walk to the edge, op `$0F` to the next screen, its own entry script goes on; the
helper is an NPC of every screen; into a door = into the hole, sound `$51`, hidden, warp. Hiding the
player before a warp then showed a second engine fact: the hidden bit (HRAM `$FF90` bit 6) survives
the room change (the game's destination scripts all start "the player is shown"). **Fix:** the
builder refuses a player walk off the screen and shows a hidden player again in the destination
room; the demo re-made; the walk samples the player's cell / the helper's slot every 4 frames.
**Rule:** a scene's acceptance includes what the player SEES (everyone on the screen, no pop-in,
nobody walking over the art) — sample positions, and look at the frames; and copy the game's own
pattern for a staging problem before inventing one.

### S152 r2 — never run two project builds at once
**Symptom:** after two `walk_opening.py make` ran in parallel, test_compiler failed "the original
font still says TERRY" — 37 files of `disassembly/` held patched / generated text. **Root cause:**
`builder.build_rom` stages its files OVER `disassembly/`, builds, then restores from a backup taken
at its start — the second build's backup was the first build's staged files. **Fix:** each damaged
file restored (the commit's copy; this session's two annotated files from the delivered set), clean
`1ca6579…` byte-perfect, the ROMs rebuilt on the clean tree (identical md5s). **Rule:** builds
(editor Build, `build_project.py`, `walk_*.py make`, test suites with `--rom`, verify_integrity) run
one at a time; PyBoy walks may run in parallel.

### S152 r3 — a door fires under a scripted walk
**Symptom** (user): "They go in at top of tree, then room appears, then Milly's sprite disappears,
then white screen AGAIN and room appears AGAIN." **Root cause (frame log):** r2 put the door ON
the hole and walked Milly into it in the scene — walk-on exits are checked during scripted walks,
so the door loaded the throne room mid-scene; the scene's remaining steps (sound, Disappear,
Warp) ran in the throne room and the Warp loaded it again. The r2 walk only checked where she
ended up. **The game:** GreatTree screen 0 has NO exits in the room state its walk scene plays in
(state 0); the door is in state 1. **Fix:** the builder refuses a player walk onto an exit of a
state the scene can play in; the demo's door moved to a state picked after the walk; the walk
counts room loads (one). **Rule:** when copying a game staging pattern, copy its room states too —
check the game room's exits per state, not just its script.

## S153 — the title and the ending (ROADMAP E5)

### S153 — a monster's colours in the credits are not its palette row
**Symptom:** the Title & ending dialog's page picture differed from PyBoy on credits page 7
(species 164) — black in the game, dark red in the picture. **Root cause:** the engine loads the
monster's battle palette into BG palette 4 and FORCES colour 1 = `$6BFF` and colour 3 = `$0000`
(as for battle backgrounds, KEY_LESSONS S7 / S39); species 164's row ends in `$1800`. Also the
sprite renderer's RGB888 rounding differs from the model's RGB555 → compare in RGB555 space.
**Fix:** `ending.page_picture` draws from the raw tiles + the 4 palette words with colours 1 / 3
forced; 0 pixels differ over all 27 game pages. **Rule:** a preview is "pixel-exact" only after it
was compared against the emulator on EVERY vanilla case, in the hardware's colour space.

### S153 — `--apply` rewrites comment-only regions it does not own
**Symptom:** `test_compiler --apply` left `patches/bank_004.asm`, `bank_04d.asm` and
`bank_056.asm` changed (comments only) although S153 touched none of their regions. **Root cause:**
those files' region emitters regenerate the region text from the current emitter, whose comments
had moved on since the files were last applied. **Fix:** restored with `git show HEAD:` (bytes
identical either way). **Rule:** after `--apply`, `git diff --stat patches/` — keep only the files
this session owns; a comment drift elsewhere is a separate, deliberate change.

### S153 — CONTINUE runs no entry scene
**Symptom:** the demo's post-game was an ENTRY scene of the room the "TO BE CONTINUED" save was
made in; after CONTINUE nothing played (`walk_ending.py`: map right, flag `tbc_shown` ON,
`post_game_seen` OFF). **Root cause:** the room-entry script runs on a warp / door arrival and on
scroll reloads (KEY_LESSONS "two trigger paths"); loading a save is neither. The game's own ending
works the same way (CONTINUE: the player stands where he saved). **Fix:** the post-game starts from
a talk / step-on / examine scene or a door — the TO BE CONTINUED step's help, help 76 §6, the
demo (the AFTER KEEPER's talk). **Rule:** a scene meant to follow a save + reset must be started
by the player, not by the room load.

## S154 — the memorial (ROADMAP E10)

### S154 — a "free" record byte is free only for the values every reader tolerates
**Symptom (found in the design review, before any code):** resistance 26 (record +$82) looked
free — 0 in every species row, "no skill uses it" (BATTLE_SKILL_SYSTEM §15.3 said "position 0
unused"). A tag of 1-255 there would have changed battles and breeding. **Root cause:** the byte
has three readers the docs did not list: the battle packer writes index 26 & 3 into packed
POSITION 0 (bank $51 `SaveBtlS_4404`), which element 0 (134 skills: the AI veto `AIRule_4c13`)
and the FireSlash target row read; breeding indexes a 7-row table by (p1 + p2) & 7 — a sum of 7
runs into code. **Fix:** the tag is a multiple of 8 (8 … 248): & 3 = 0 in battle, (t1 + t2) & 7
= 0 in breeding — every reader sees what it sees for the game's 0. **Rule:** before storing data
in a byte "nobody uses", list EVERY instruction that reads it (ROM byte scan of its address
forms, plus the block copies that move it) and choose values each reader maps to the vanilla
case; write the readers into the owning doc.

### S154 — data written outside the save must not overwrite what the save points at
**Symptom (design):** the memorial's entries are written into SRAM at the win (bank 3), but which
entries are live (`wMemCount` / `wMemHead`) is WRAM state that rides the explicit save. With a
ring of exactly `MEM_CAP` entries, a win after a save (full list) writes over the oldest entry of
the SAVED window: a reset without saving restores the old count / head and shows the new
monster's bytes in an old entry. **Fix:** the ring is `MEM_CAP` + 9 — nine new entries after a
save land outside the saved window (`walk_memorial.py save` measures a win after the save
forgotten by a reset with the saved entries intact; the full-list wrap is the ring arithmetic,
code-read). **Rule:** when a feature writes SRAM directly
but commits its index at the save, size the storage so the writes between two saves cannot
reach the committed window — or commit the data itself at the save.

### S154 — an offscreen GUI test waits for ever on a message box
**Symptom:** `test_app` ran > 10 min with no output after S153's line; `py-spy dump` showed the
main thread inside `QMessageBox.warning` called from the new `_add_statue`. **Root cause:** the
retry after the "release the vocabulary?" question read `room['record']['tileset']`, absent for a
room still drawing with a game sheet (KeyError → the command's error → a warning box, modal,
offscreen = nobody presses OK). **Fix:** the retry resolves the room's sheet as `add_statue`
does (`_room_sheet`: the vanilla sheet is localized first); the S154 test replaces
`QMessageBox.warning` with an AssertionError for its run. **Rule:** a GUI test that drives a
handler able to warn patches the warning to FAIL; when a run goes quiet, `py-spy dump --pid`
before guessing.

### S154 — every undo push re-shows the Rooms canvas and drops the selection
**Symptom:** after Memorial settings… the statue panel's next button (Its words…) did nothing —
`_sel_statue()` was None. **Root cause:** the session's undo push re-shows the room (`_show`
clears `_sel_npc` — S97 design); the handler read the selection AFTER the push. **Fix:** the
statue handlers read the selection before the edit and call `_reselect_statue(index)` after it
(the marker selected again + the panel). **Rule:** a Rooms-tab handler captures what is
selected before pushing a command and re-selects after (as `_after_npc_edit` does for NPCs).

### S154 — a ROM check's offset is the instruction bytes before the site, counted
**Symptom:** `test_s154 --rom` FAILED "bank $50 far-calls entry 7 at BattleExitHandler" (found
`$14240F`, expected `$14240E`) while the walk showed the hook working. **Root cause:** the test
assumed the region starts 4 bytes into `BattleExitHandler`; the code before it is `ld a, [$c825]`
(3) / `or a` (1) / `ret nz` (1) = 5. **Fix:** + 5, with the instructions named in the test.
**Rule:** an offset in a ROM assertion is derived from the listed instructions (or a region
label in the .sym), never estimated.

### S154 r2 — "transparent" on a GBC background is a copied floor plus a free palette index
**Symptom (the user, on the r1 ROM):** "Monster should be grey but BACKGROUND should be
transparent. Currently its a grey square." **Root cause:** the r1 statue cell drew the monster
over an author picture whose empty area was colour 0 of a separate "stone" slot (`$2D6B`) — a
square of that colour on the floor. A background tile has no see-through colour: each 8 × 8
tile is one palette slot of 4 colours, colours 1 / 3 forced to cream / black in custom rooms.
**Fix:** the monster cell's tiles start as a COPY of the floor that was there; the statue slot
= the floor's slot with the one index the floor does not use (colour 0 or 2) set to grey; the
engine draws the monster's middle shade in that index (a per-statue shade map in
`MemRoomTable`, `MemShade`). Measured on screen: the empty pixels of the monster cell == a
plain floor cell, 72 / 72; the middle shade one grey. **Rule:** for anything drawn "over" the
background in BG tiles, composite onto a copy of what is behind and spend palette indices the
background leaves unused; check it on the SCREEN against an untouched neighbour, not in VRAM.

### S154 r2 — a Document mixin helper name shadowed by another mixin
**Symptom:** the r2 `add_statue` raised `TypeError: list indices must be integers` inside
`state_layout_ref`. **Root cause:** `memorial_doc` defined `_paint_cell(tiles_grid, attr_grid,
…)`; `gates.py` already has `_paint_cell(room, key, …)` and comes first in `Document`'s MRO, so
the call went to the gates one. **Fix:** renamed `_statue_paint`. **Rule:** a mixin's private
helpers carry the mixin's prefix (`_statue_…`, `_mem_…`); before adding one, `grep -rn "def
<name>" editor2/core`.

## S155 — the new built-in custom skills (Repel, LoneWolf, Punish, Finish, Rupture, Rust)

### S155 — at a skill handler the caster is `$DB88`, not `$DB77`
**Symptom:** LoneWolf cast by an enemy alone gave ×2 (the party's count) instead of ×4, and
earlier readings of the S155 handlers were inconsistent. **Root cause:** `GetCaster72` read
`$DB77` (the pending-action actor); measured at the bank $72 handlers it already reads `$FF`
("consumed"), so the side test fell to the party's side. **Fix:** `wBattleAttackerIdx`
(`$DB88`) — measured = the caster for a one-foe cast and on every victim of an all-foes sweep.
**Rule:** a per-action WRAM byte is read where it is measured to hold, at the very instruction
that uses it (a hook there), never by its name from another phase.

### S155 — a low-INT enemy never runs the AI rule chains
**Symptom:** the S155 AI rules (bank $72 `CustomAIRule72`) never fired in the first PyBoy
runs: the rig's enemy (EID 3, INT 5) picked its skills at random. **Root cause:** `$DD0B` (the
AI mode from INT: an enemy's low byte < `$15` → 0) sends the actor to bank $57
`AILightweightPick`, which skips every rule chain. **Fix:** the measurements and the demo's
bosses use INT 100-200; the bonuses were sized against the cat-1 plain-attack score (bank $58
entry 11 = 20 + 10 per threshold). **Rule:** an AI rule is tested on an actor whose `$DD0B` is
1 or 2, and checked to OUT-SCORE plain Attack, or it is dead code that looks fine.

### S155 — `wRoomEncFlag` describes the room of the last STEP, not the room you are in
**Symptom:** `tools/walk_skills.py`: Repel cast in Cities_FOUNT (no battles) right after
arriving from the WOLF DEN was accepted and spent 4 MP. **Root cause:** bank $0B
`CustomRoomEncCheck` refreshes `wRoomEncFlag` only at each step; until the first step in the
new room it still says "encounters on". **Fix:** `EncountersHere72` asks bank $71 entry 1
(`CustomEncResolve`) itself. **Rule:** a per-step cache is not a per-room fact; at an arrival
ask the source table.

### S155 — the farm's monster records 3-19 live in SRAM, not at `$CAC1 + 149·k`
**Symptom:** the walk could not find the GIFT MASTER's monster: party list `[0, 1, $0B]`, but
`$CAC1 + 149·11` held zeros. **Root cause:** S60 CF3 moved slots 3-19 to SRAM bank 0 `$A3BA +
149·(k−3)` (known_RAM_map); the WRAM window is reused. **Rule:** read a monster slot k ≥ 3
from SRAM (`p.memory[0, $A3BA + 149·(k−3) + off]`); search all of WRAM AND SRAM before
concluding a record is missing.

### S155 — the built-in skill names share bank $41's last bytes with the new species
The six S155 names (42 B) overflow `gd_custom_skill_names` (94 B) by 27 B into the
`ns_text_*` extents the new-species names use: the `--rom` "19 species" fixture (8-letter
names + 4-letter nicknames) went 1 B over — and, at 42 strings, past the exact packer's
40-string limit, so even 292 B "did not pack" (first fit wastes bytes in the 10-B extents).
`species._pack` now runs up to 48 strings under a 200,000-state budget (worst 0.43 s on 200
random near-full inputs; unbounded, one ran for minutes); two names a letter shorter fit.
**Rule:** every new
built-in string in a full bank is a capacity cost for some other feature — run the max
fixtures of every feature sharing the space (test_compiler `--rom`), and document the new
limit where the old one was promised (species.py, PROJECT_COMPILER §2.21 / §2.63).

### S155 — two builds at once, again
A `test_compiler --rom` run and `verify_integrity` were started together (the S130 / S153 rule:
the builder stages `patches/` INTO `disassembly/` and restores it). Killed within seconds;
verify's tree-restore step and `git status` showed only the session's comment edits. The rule
stands: ONE build at a time; PyBoy walks on finished ROMs may run beside it.

### S155 — a negative control must remove the EFFECT, not one road to it
**Symptom:** the first `walk_skills.py --negative` (bank $72 `NewDispatch72` = `ret`) PASSED
the multiplier checks, then hung in the boss battles. **Root cause:** `CustomBattleRun` still
dispatches the S155 handlers on the S111 path, so they ran — on a different `$DB56` — and both
sides of "roll × k == message" moved together. **Fix:** the negative ROM makes the five
handlers and `CustomAIRule72` return at once: 15 of 28 FAIL (every effect, the AI casts,
Repel). A check's "only `$BB`" also had to be filtered by `$DB8A` (other actors print `$BB`).
**Rule:** the negative control patches the code that produces the measured effect; every check
reads values attributable to the skill under test.

### S155 — the balance anchor's raising digest moves with any baseline record
`build_balance_anchor --selftest` failed "raising digest differs" after the six S155 records
joined `BattleData(None)`. The digest hashes every record; none of the six is learnable or in
an original enemy row, so no anchor number can change. Proven, not assumed: the new code's
digest without those six records = the old `879a8933…`; the anchor's tag was re-set to
`fecea30b…` and the selftest re-derived 3 fights + 1 dive + 2 player fights == the JSON. The
percentages enter the digest only when edited (vanilla = the defaults). **Rule:** before
re-tagging a cached result, show the input change cannot reach it AND re-derive a sample.

### S155 r2 — a battle line goes where its beat is: flavour before the attack, the hit with its sound
**Symptom (the user on the S155 ROM):** "'A lone wolf's fury!' should NOT coincide with
damage sound but precede it. The damage sound and screen shake (when I am attacked) should
coincide with 'X takes y damage'"; "'It goes in for the kill' … should be there WHILE slash
is happening". **Root cause:** r1 put the bonus line in the HIT message (page 1 of `$FD`).
The effect machine fires the damage sound (bank $55 entry 2) and the hit reaction (bank $5F
entry 4: the blink / the party's shake) on the frame the hit message renders — so page 1
got the sound, and "takes … damage" came a page later, after the slash. The same shape hid
in Quake's crossover banner (rendered in the message gate after the ally's sound + shake).
**Fix:** the bonus line renders in the announce slot (first poll of the `$da82` gate, d9ed
1 / d9ee 3), the animation plays under it, the hit keeps the game's own message; the Quake
ally hit holds its sound + reaction until the banner's hold ends. **Rule:** a battle
presentation is beats on frames — announce → flavour → animation → hit (sound + reaction +
damage text on ONE frame). Measure the beats with a frame log (message renders `$4C:$42D1`,
visuals `$5F:$52F0`, sounds `$55:$4035`, the reaction `HitReactionArm`, SCY / hFFBB for the
shake) before and after, for party AND enemy casters, for every custom skill.

### S155 r3 — a repointed "dead" table row was live: the poison tick rendered MagicBurn's line
**Symptom (the user on the S155 r2 ROM):** "WINGSNAKE BURNS HALF OF ITS MP! A HUGE BURST OF …
— NOTHING HAPPENS. Is this normal? Should it know manaburn?" The WingSnake did not know
MagicBurn. **Root cause:** S2d repointed the battle-message table's `$FD` row (`$4c:$4213`,
vanilla `$5F6C` = an empty string) to MagicBurn's text; S2e moved custom lines to
`CustomMsgPtrTable` and the row was called "dead". It is not: after the poison tick (`$E1`)
the game renders a stock `$FD` (an empty follow-up) through `LoadB4c_Fork_stockfd` → that
row — so every poisoned monster "burned half its MP" since S2d (rarely seen: it needs a
poison tick). Found with a hook on `LoadB4c_Fork_stockfd` (actor, `$db8a`, the message
before it). **Fix:** the row is `$5F6C` again. **Rule:** a vanilla table slot is "unused"
only when a measurement says so (a hook on its reader over real play), not because a newer
path stopped reading it; a stock-id `$FD` IS rendered by the game. Walk check: the poison
tick's stock `$FD` reads `$F0`.

### S155 r4 — an original-game bug in a shared insert buffer: "BombCrag doesn't have any skills"
**Symptom (the user on the r3 ROM, the VIPER + BURSTER battle):** SKIL on HL (no skills) said
"BombCrag doesn't have any skill". **Root cause (the original game's, PyBoy + code):** the
message (battle_command #2, bank $50 `jr_050_4945`) prints `[INS 00]` = `$C180` without filling
it; the command menu fills it with the commanded monster's name, but ATK's target list
overwrites it with each foe's name as the cursor moves — ATK → (cursor on BombCrag) → B → SKIL
printed the foe. Found by logging `$C180` every frame with the command state. **Fix:** bank $50
`NoSkillName50` (11 B of the S155 freed AliasCommit bytes; the site's 16 B rewritten in place)
refills `$C180` from `$C8DD`'s party slot (`CheckSlotUnder3`, the game's own name copy).
**Rule:** an `[INS nn]` message must fill its slot itself; a report of the wrong name is a
buffer-lifetime question — reproduce the exact menu path (incl. B / cancel), not just the
straight one (the straight path showed "HL" correctly three times).

### S155 r5 — a debuff the AI can score must know it already landed
**Symptom (the user on the r4 ROM):** "MadKnight cast blunt like 6 times in a row, only THEN
used Upper" — Blunt stacked (−50 % of base each time down to 1), and the AI's scorer
(`ScoreRust72`: 1 + ATK / 4) kept the highest-ATK monster attractive after each hit. **Fix:**
a per-battle per-slot "already blunted" bit (WRAM, zeroed at BattleInit, cleared where the
stat is restored) checked by the handler AND the scorer. **Rule:** a new debuff needs its own
"already applied" state when its stat has no other trace (the shared `+8 bit 7` lowered mark
also covers Sap); give the AI the same test as the handler, and walk a boss fight to the end
to see the AI's choice after the first success.

## S156 — Plunder, the buff thief (ROADMAP E12)

### S156 — a battle line must fit its WORST names, not the example's
**Symptom:** the first default Plunder line, "{name} steals" / "{target}'s {buff}!", read
fine on paper; in PyBoy (a screenshot every 4 frames) "Anteater's MagicBack!" (20 cells)
showed "Anteater's MagicBac", and the overflow then printed "Bac" and a stray "A" over the
next box. **Root cause:** a battle box line holds 18 cells; an 8-letter species name + "'s"
+ a 9-letter skill name (MagicBack, TakeMagic, ALLCHANGE, MagicWall) is 20. **Fix:** the
default is two pages, "{name} steals / {target}'s" then "{buff}!". **Rule:** size a line with
inserts for the longest value each insert can take (species names 8, nicknames 4, skill names
9, numbers 3) and LOOK at the longest case on screen before shipping the default.

### S156 — the walk rig pins the RNG on every battle frame
**Symptom:** "three buffs over 8 seeds" picked the same row 8 times. **Root cause:**
`tools/walk_skills.py` `SkillWalk.rig(pin=True)` writes `$C899/$C89A` on EVERY battle frame —
a seed written in the command phases was overwritten before the act. **Fix:** `pin=False`
plus the seed in the command phases only, and the expected pick computed by the simulator
twin from the RNG read at the handler's entry (the act's own state). **Rule:** a check that a
roll VARIES must first prove the RNG it varies reaches the roll — read it at the consumer.

### S156 — an insert slot holds what the game left there at THAT render
Before adding `{buff}` the slots were logged at the handler and at the `$FD` result render,
party and enemy caster: at the render `[INS 00]` = the target, `[INS 10]` = the hit's number,
`[INS 20]` = the CASTER (the game refills $C180 / $C190 / $C1A0 for the hit message), and
`[INS 30]` ($C1B0) = untouched zeros — free for the handler to fill. **Rule:** a new insert
token is mapped to a slot only after logging `$C180-$C1BF` at the handler AND at the render
for both sides; an unfilled slot prints through RAM (S118).

### S156 — `--apply` rewrote comments again (the S153 lesson, repeated)
`build_project.py --apply` on the example rewrote comment-only text in regions this session
does not own (bank $04 arena masters, bank $56 skill-text addresses, bank $04D a label for a
raw `dw $60BC`). **Rule (S153, kept):** after `--apply`, restore HEAD's text for every region
whose code (comments stripped) is unchanged and that the session's change does not own; only
the owned regions' new comments travel.

### S157 — the "got" text comes BEFORE the give: decide at the bag check
**Symptom:** the plan for "a give of a one-only item already held shows its own line" put the
test in op `$2A` (the give) — but the game's WarpWing gives say "Got a WarpWing." / "[HERO] got
a WarpWing!" BEFORE the `$2A` (Castle script 6, the Stable dresser script 15): a refusal at the
give would follow the "got" words. **Root cause:** the script's only decision point is op
`$2C` (bag full → its branch), which runs before the text; `$2A` has no branch. **Fix:** op
`$2C`'s count (bank $77 `BagFullCheck`) reads the script ahead for its next give (the VM's own
reader + the op arities) and takes the "full" branch; that branch's first text becomes the
line (the text hook). **Rule:** to change what a script SAYS about an action, find the op that
DECIDES the branch (decode the script — `cutscenes.decode_vanilla` — before designing), not the
op that performs the action.

### S157 — event flag bits are MSB-first
**Symptom:** the walk's "flag $0090 clear" left the dresser's flag set and read another bit;
the dresser took a different branch on the next run. **Root cause:** the walk used `1 << (n %
8)`; the game's mask table (ROM0 `$26D5`) is `$80 $40 … $01` — bit `$80 >> (n % 8)`. **Fix:**
`walk_oneonly.flag` / `set_flag` use the table's order. **Rule:** a harness reading or writing
an event flag uses `$D99B + n / 8` with mask `$80 >> (n % 8)` (EVENT_FLAGS), never the low bit
first.

### S157 — a doc's label for a variable is a claim: follow the value to its use
**Symptom:** GATE_GENERATION §5 said deeper gates "draw from higher item ranges" (`RNG mod 13 +
7`, `RNG mod 30 + 40`) — it would have put the one-only filter at the wrong place. **Root
cause:** the numbers are written to `wGroundItemData` and ADDED TO THE PURSE (`jr_001_5b22`):
they are the gold of a gold pickup; the item id is the floor entry's sub-kind, chosen when the
floor is built. **Fix:** corrected (DOC_AUDIT S157); the filter is on the build-time tables.
**Rule:** before relying on "X is the item / amount / id", follow the register to its store and
the store to its reader.

## S158 — breeding hints (ROADMAP E15)

### S158 — SRAM a save never wrote is junk: a new store needs a magic
**Symptom:** the walk's first monument read reported hints "already learned" on the user's
save, before anything had been read. **Root cause:** SRAM bank 3 above the memorial's list had
never been written by this game; the user's file holds `$FF` there, so every bit read as set.
**Fix:** a magic "H1" at `$A007`; `HintEnsure` zeroes both bitsets when it is missing, and the
walk's `bits()` reads nothing without it; NEW GAME writes it (`HintNewGameClear`). **Rule:** a
new store in cartridge RAM starts with a magic and treats "no magic" as empty — never trust the
bytes of an area the game did not own before.

### S158 — PyBoy savestates carry the cartridge RAM
**Symptom:** the crypt step found every hint already learned ("worn away") on a fresh start.
**Root cause:** the persist step's `s_continue` re-saved `continue.state` after the monuments had
been read; a PyBoy state includes cartridge RAM, so every later step began with those bits.
**Fix:** the persist step backs `continue.state` up and restores it. **Rule:** a step that
writes SRAM and then saves a state changes every later step's starting save; keep the shared
start state read-only (or restore it).

### S158 — a filter bug hides behind a value that passes everything
**Symptom:** the "every family" pillar worked; the Slime-only pillar taught Dragon crosses.
**Root cause:** `HintCandidate` read the row's PLUS byte (+5) as the child's family (+6); with
the all-families mask every value passes, so only a narrow monument showed it. **Fix:** the
missing `inc hl`. **Rule:** test a filter with a NARROW setting first — a wide-open mask proves
nothing about the field it reads.

### S158 — "both" must mean "once" when one half is missing
**Symptom:** the "riddle, then the cross" pillar showed the cross twice for a hint without a
riddle. **Root cause:** sub 1 left the text unswapped when there was no riddle, and the script
then printed the cross again. **Fix:** sub 1 `[1, 1]` returns `$D8E1` = 0 when the hint has no
riddle and the lowering skips the riddle's text then. **Rule:** a compound mode lowers every
part behind a "is this part there" branch, decided by the engine that knows.

### S158 — the game breeds only from level 10
**Symptom:** the walk's breeding ceremony ended with "You can't breed low level monsters!".
**Root cause:** the user's Healer is level 5; the shrine refuses parents below 10. **Fix:** the
walk sets the Healer's record level to 10 (a rig, said in the log). **Rule:** a breeding test
checks both parents' levels (record +$4B ≥ 10) before driving the menus — and the test
instructions tell the user.

### S158 — a negative control that leaves a branch variable stale hangs the game
**Symptom:** the `--negative` walk sat for 50 minutes after its second check; py-spy showed
`p.tick()` never returning. **Root cause:** story command 8 patched to a bare `ret` left `$D8E1`
at 1, so the archive's script looped "entry / Keep reading?" with no command behind it and the
game hung (no frame completed). **Fix:** the negative patch is `xor a / ld [$D8E1], a / ret` —
the feature gone, its report "none". **Rule:** a negative removes the feature AND its result
(set the outputs the script branches on to "nothing"); and run walks with `python3 -u`, or a
killed run loses every buffered line.

### S158r3 — a ResizeToContents header on a big table freezes a SHOWN window
**Symptom:** the user: "take the shown out" froze the editor for 3+ minutes; every offscreen
test passed in a fraction of a second. **Root cause:** the Hints table's header was
`QHeaderView.ResizeToContents`, which re-measures every row at each `setItem` — but only while
the widget is shown; the S158 GUI test ran `s158_hints` alone in a hidden window. 169 rows took
12 s, the whole pool (823 × 9 cells) 316 s. **Fix:** header `Interactive`, updates off
during the fill, one `resizeColumnsToContents()` at the end (2 s for the whole pool); the test
now times the whole pool out and back in. **Rule:** a table of more than a few dozen rows is
filled with updates off and resized once; time GUI operations with the window SHOWN at the
largest size a user's project gives (the whole pool, not a family).

### S159 — a skill id in `$DB8A` during act phase 7 is not the action being taken
**Symptom:** the AI walk "saw" the SEISMIC SAGE cast Rockfall every round — at Earth 0 AND at
Earth 3; counting it once per phase-7 entry instead gave only attacks. **Root cause:** the
act-time AI scores every candidate skill of the next actor during phase 7, writing each one
into `$DB8A`; a skill seen there was only considered. **Fix:** count the skills that RUN — a
hook on bank $72 `FarSkillFork` (every acting skill's handler dispatch) with `$DB88` (the
attacker). **Rule:** measure an action where it executes (the handler dispatch, its damage
line), never from a working variable the AI also scribbles on.

### S159 — the user's save is not the save a walk was written for
**Symptom:** `walk_memorial.py` failed 14-15 of 60 on BOTH the S158 build and the S159 build.
**Root cause:** the user has played the memorial since S154: the save's list holds 3 entries
(the walk assumes an empty list). **Fix:** compare the two builds' verdicts on the same save
(identical but for the random statue rolls), then run both on a copy of the save with the
memorial's magic "M1" (SRAM bank 3 `$A003-$A004`) zeroed: 60 / 60 each. **Rule:** before
reading a regression into an old walk's failures, run the same walk on the previous build with
the same save; reset only the feature's own magic when a walk needs a fresh state.

### S159 — moving a hidden byte into the slot every reader already assumes beats teaching readers
**Symptom (design):** index 26 packed into position 0 — the one position the AI reads for
"element 0 = none" (134 skills) and the FireSlash row's off-by-one mask; making it Earth there
would have changed vanilla AI decisions. **Fix:** the packer (same size) writes index 26 into
position 27 — the position the S111 element reader (t + 1) and the AI element convention
(record +5 = t + 1) already give index 26; position 0 stays 0, so every original reader sees
exactly the original game. **Rule:** when a new meaning needs a byte the game already moves
around, first look for the layout under which no existing reader's view changes; prefer one
same-size move at the producer over hooks at every consumer.

### S160 — compare id ladders at the EFFECT level, not the landing address
**Symptom:** the first concrete ladder walk (every `cp` chain after a `$DB8A` read, run for
`$EF` and each reclaimed id) flagged 12 sites in bank $57 alone — most were `ret c` vs `ret
nc` on the same rule: different addresses, the same "no opinion" return. **Fix:** walk until
an effect (a `ret` of either flag = RET, else the first non-ladder instruction) and compare
those; four real sites remained (the AI estimate, `AIRule_4785`, the dead airborne check, the
`$FD` line). **Rule:** a static id-range audit must normalise its landings to what they DO;
then measure the survivors (here: twin skills cast from one saved state, stub calls of the
routines in a live battle).

### S160 — a routine the walk never reaches is tested by calling it
**Symptom:** the AI damage estimate (bank $58 `SaveBtlFX_43ff` → bank $52 entry 3), the very
site the reclaim had to fix, ran 0 times in every sparring battle — enemies take another
target path, and the party's own picks need `$DD0B` ≠ 0 at act time. **Fix:** in a live battle
(phase 4) write a WRAM stub (`di / ld a,bank / ld [$2100],a / ld c,n / call addr / ld a,$A5 /
ld [MARK],a / jr $` in the audio engine's free margin `$DE40`), set `$DB8A` / `$DB88` and run
it — the H and R twins return the same value and the hook on `AIDamageEstimate_538f` shows
`$EF`; the state is reloaded after each call. A nested `rst $10` returns to the stub's bank
because RST_10 saves the caller's bank from `[$4000]` (each bank's first byte). **Rule:** when
the gameplay path to a patched routine is rare, prove the routine itself by a stub call in a
real context, and say so next to the gameplay measurement.

### S160 — a "hang" in a demo battle may be the demo's own question
**Symptom:** the TRAINING DUMMY battle never ended (phase 13, a blank screen) — on the S160
build AND on a variant without any new skill. **Root cause:** the dummy had joinability 0 (it
asks to join); the party was full, "Choose a monster back to farm" looped under the walk's
A presses. **Fix:** joinability 7. **Rule:** before blaming the feature for a stuck battle,
rebuild the same scene without the feature; screenshot the phases (`$D9EC` / `$D9F4`) — a
loop of sub-states is a menu, not a crash.

### S160 — the original data can hide an engine assumption the editor lets a project break
**Symptom:** with HFireb and RFireb both "evolving from Blaze" the level up repeated
"… becomes HFireb!" forever. **Root cause:** bank $51 `LevelUpS04_LearnScan` replaces the
prerequisite in the working list; a second skill from the same prerequisite finds nothing to
replace, nothing is placed and the scanner offers it again. The original game never has two
children of one parent (42 parents, one child each), so it never shows. **Fix:** a compiler
warning naming the pair; the demo uses parents nothing else evolves from. **Rule:** for every
editable table the engine reads, list the invariants the ORIGINAL data happens to keep (unique
children, sorted rows, no gaps) and check them in the compiler — the editor makes the cases
the original never had.

## S161 — the enemy AI and new skills (ROADMAP E17); two skills from one skill (E13 note)

### S161 — a rig that pins the RNG every frame measures one decision, many times
**Symptom:** S160's walk counted "0 new-skill casts" for INT-200 enemies; S161's first trace showed
the STOCK twin casting none either (all Attack). **Root cause:** the S110 rig writes the RNG on every
battle frame, so every AI decision of a battle starts from the same RNG: one decision repeated. The
E17 gap was real (free RNG: the stock mage cast Bang 16 / 58, its new twin 0 / 50), but the pinned
measurement could not have shown it. **Fix:** measure AI frequencies with the RNG free (seeded once)
over several battles, and always beside a STOCK twin. **Rule:** a frequency is measured with the RNG
free and a control that is known to vary; a pinned RNG proves equality, never a rate.

### S161 — the RNG steps while the CPU waits: a few more cycles change every roll after
**Symptom:** STOCK and NEW twins with the RNG re-seeded at every AI decision still drifted apart
(the same first decision, then different RNG at the next pick / act). **Root cause:** the battle's
wait loops step the RNG (§15.8c idle model: thousands of steps per frame), so the CPU time a frame
takes changes the count — the new skill's far calls (the AI view) cost a few cycles, the next frame's
RNG differs. **Fix:** re-seed at EVERY stage that reads the RNG (each AI state 0-5 and 7, the commit,
each act) and hold what an act changes on the board (the party's HP and status) — then the twins
decide alike over whole battles (72 / 72 / 81). **Rule:** any byte change moves the RNG of every later
frame; an A/B of two builds compares decisions from re-seeded stages and equal boards, never a whole
battle from one seed.

### S161 — a rule table keyed by id: present a new id as the id the table knows
**Symptom (design):** 131 AI rules select skills by id ladders; teaching each one the new ids would
touch every rule. **Fix:** one producer-side view: `$DB8A` = the base during the chain, and the ONE
record-index routine every reader shares (bank $54 `Fork54_RecordIndex`) answers the base's index with
the new skill's record — the rules unchanged, their numbers the new skill's. The view is armed at the
one entry (state 4) and dropped at both exits (chain end, veto exit), with an outer view saved around a
nested user (the estimate). **Rule:** to make new ids behave like old ones in id-keyed code, find the
single place the id is loaded for that code and the single routine its data reads share; a view there
beats teaching each consumer (S159's "move the byte the readers assume", for ids).

### S161 — tell a model gap from a feature gap with the stock twin
**Symptom:** the simulator's rule chain differed from the ROM at every chain end of the NEW CASTER's
skills. **Root cause:** not the view — the S81 rule model differs from the ROM for Sleep / Sap /
PsycheUp / BoltSlash on a three-opponent board (its sweep had one opponent); the STOCK caster's own
skills differ the same way, chain end for chain end. **Fix:** the walk compares the new skills' gap with
the stock twin's on the same boards (equal) and logs the model gap (ROADMAP E17 note). **Rule:** when a
model disagrees with the ROM about a new thing, run the same comparison on its original twin first —
a gap both share is the model's, not the feature's.

### S161 — a far call through RST_10 eats A and BC: hand the value over in E
**Symptom:** the first `DupBase53` passed the queued skill id to bank $72 in A (and expected it back
in C): every id came back as garbage, the conversion list never matched. **Root cause:** RST_10's
entry is `ld a, [$4000] / push af / … / ld bc, $4001` and its return `pop af` — A / F and BC are the
far call's own; only DE / HL (and memory) survive both ways. **Fix:** `push de / ld e, c / ld hl,
$720D / rst $10 / ld c, e / pop de`; bank $72 `AIBaseOrSelf72` takes and returns E. **Rule:** a value
crosses an RST_10 far call in D / E (or HL after the target is loaded, or WRAM) — never A, F, B or C;
save DE around it when the caller needs it.

### S161 — a walk that fails on a new save: check its assumptions about the save first
**Symptom:** `walk_skills.py` (S155) failed its two LoneWolf checks on the user's current save, on the
S160 build as on S161's. **Root cause:** the walk assumed the S155 save — two party monsters ("a party
of two" got no bonus with three) and a party DEF the enemy could pierce (a 0 roll took the miss line).
**Fix:** the walk sets the board it needs (party slot 3 emptied, the target's DEF held at 1). **Rule:**
when a walk fails identically on the previous build, suspect the walk's picture of the save before the
ROM — and make the walk set what it assumes instead of reading it from the save.

## S162 — holds back group spells (ROADMAP E17 note "Project enemy rows")

### S162 — a per-EID table read with no bound: find EVERY one before a project adds rows
**Symptom:** project enemy rows (EID 519+) "held back" their group spells at random — 3,259 of the
3,321 project EIDs read a non-zero byte for bank $53 `EnemyDupConvFlagTable_41df`. **Root cause:** the
original game indexes its per-EID tables by the 16-bit EID with no bound (it never had an EID past
486); S149 found two such reads in the monster constructor (gender, foreign names), S161 / S162 a
third in battle. Each table also ends at its own length (512 B, 486 B …), not at the enemy table's 487.
**Fix:** a bounded read per table — the original bytes below the original length, the project row's
own field above it (bank $6B entry 1 / entry 2), 0 / the neutral value otherwise. **Rule:** when a
project can create ids past the original range, census every table indexed by that id (grep the id's
WRAM home, e.g. `wTempEnemyId1` / `wTempEnemyStatsId`, and every `add LOW(table)`), and measure each
table's real length from the bytes after it — the next label, not the row count of a sibling table.

### S162 — `timeout … | tail` reports the pipe's exit, not the test's
**Symptom:** a `test_compiler.py --rom` run "completed (exit code 0)" while its log stopped at line
1,186, before the regression check. **Root cause:** `timeout 3500` killed the run; the shell's exit
status was the trailing `grep`'s. **Fix:** no cap on the long runs (background), and `echo "EXIT $?"`
written into the log right after the test command. **Rule:** a test's verdict is the test's own exit
code or its final summary line in the log ("ALL n TESTS PASSED") — never the exit status of a pipeline
or of the wrapper. (Also: `pkill -f '<pattern>'` from a shell whose own command line holds the
pattern kills that shell — S162 lost a restart to it.)

### S162 — a walk's `battle_won` ends the battle by poking the foes' HP to 1
**Symptom:** the demo's conversation battle against two holding imps showed 0 conversions, though the
flag read saw the right EID. **Root cause:** `Walk.battle_won` (tools/walk_regions.py) sets every
enemy's HP to 1 at each poll, and the user's party one-shots a 900-HP imp besides — the second imp
never acted after the first. **Fix:** watch the battle first (the party DEFENDING in its queue cells,
both sides' HP held, 5,000 frames — `walk_holds.watch`), then `battle_won`; the demo's guide tells
the user to DEF for a few rounds. **Rule:** a behaviour that needs several rounds is measured before
any helper that ends the battle, with the user's (strong) party neutralised — and the demo's
instructions say how a player sees it.

### S162 — a census check on a path behind a random roll must control the roll
**Symptom:** `test_compiler --rom` "ROM S140: census_regions" failed 1 (`gate_insert`, the example's
`gate_rotation`) on S162's code AND on an untouched HEAD; S161's run had passed. **Root cause:** the
row is a 50 % insert; the census stub-called bank $71 entry 4 once, and the roll (`GenerateRNG`, then
RNG16 mod 100 < chance) ran from the reloaded savestate's RNG — which differs with the emulator build
(PyBoy 2.9.0 here) — so it missed. **Fix:** the check tries fixed RNG seeds until the roll hits (it is
about where the insert sends the player). **Rule:** a check that is not about a random outcome sets the
RNG (or retries over fixed seeds) before the code that rolls; an environment change that flips a
"deterministic" check points at an uncontrolled roll first.


### S163 — a same-size replacement needs an `ASSERT`, and `test_compiler --rom` will not catch a shifted bank
**Symptom:** after the act-time base view, walk_reclaim's AI battles failed (enemies stopped casting /
the battle went astray) while test_compiler `--rom` passed. **Root cause:** `SetHLBattle_7d77` (5
bytes: `ld hl, $5701 / rst $10 / ret`) was replaced by `jp Entry1Base52 / nop / nop / ret` = 6 bytes —
every routine after it in bank $52 moved by one byte, while the far calls into them from other banks
(`ld hl, $xxxx / rst $10` — literal addresses) still pointed at the old ones. The pin moved (expected for a patch) so nothing flagged it.
**Fix:** `jp Entry1Base52 / nop / ret` + `ASSERT @ == $7d7c`; the stubs in the dead bytes end with
`ds $7690 - @, $00 / ASSERT @ == $7690`. **Rule:** every same-size hand patch ends with an `ASSERT` on
the next original address; a moved pin is not evidence that only the intended bytes moved — diff the
example ROM against HEAD's (only the sites + stubs may differ).

### S163 — an id census by branches misses ids used as NUMBERS
**Symptom:** the first census (branch outcomes that depend on the id) was clean for SickLick /
LushLicks, yet the twins printed different lines. **Root cause:** `SkillLushLicks` builds its message
number from the id (`ld a, [$db8a] / add $2F`), SandStorm likewise (`add $30`) — arithmetic, no branch.
**Fix:** the census also compares the message writes (`$DD70` / `$DD71` / `$C822` / `$C823`); three
more bank $52 sites patched. **Rule:** a "does this code treat X differently" census compares the
OUTPUTS the code writes (messages, state), not only the branches it takes — and is confirmed by an
end-to-end twin walk (the same messages and board).

### S163 — twin walks: pin the battle RNG at every `BattleRNG` call, not once a frame
**Symptom:** stock / new twins drifted apart after a few acts although each act matched. **Root
cause:** the battle RNG also steps while the CPU idles (S86); a new id's few extra cycles (its far call
to bank $72) move a later roll within a frame (S161's lesson in another form). **Fix:** hook the
`BattleRNG` symbol and poke `$C899` / `$C89A` = the seed at each call (`walk_actbase`), or re-seed at
each stage (`walk_mirror`: also at `TurnOrderKeyRoll_5662`); run each pair under several seeds so
rolls both land and miss. **Rule:** A/B walks of code that differs in cycle count control the RNG at
the point it is read.

### S163 — the third time: two builds at once corrupted `disassembly/` (S152 r2, again)
**Symptom:** a clean `make` failed ("Unable to open included file 'bank_060.asm'"); 38 files of
`disassembly/` held patched text; test_compiler "the original font still says TERRY"; two regression
walks failed. **Root cause:** a background regression script (demo builds), a backgrounded test chain
(`test_compiler --rom` → `test_canvas --rom` → `test_app --rom`) and the session's own comment edits
ran at the same time — `builder.build_rom` stages over `disassembly/` and restores from a backup taken
at its start. **Fix:** every process stopped; each modified file restored from HEAD one by one; the
session's 49 `[S163]` comments re-inserted by label anchors (+1 left out before); verify PASS; every
build and test re-run strictly in sequence (one script). **Rule (S152 r2, kept):** builds run one at a
time; killing one step of a `;`-chained background command starts the next — kill the chain's shell
first; never edit `disassembly/` or `patches/` while a build may be staging.

### S163 r2 — a census from the read misses COPIES compared later; a rig that skips the menu misses the menu
**Symptom:** the user, on the first S163 ROM: "EVivify cannot select [the] dead monster in party" —
while the census was clean and the twin walk passed 44 / 44. **Root cause:** the battle menu copies
`$DB8A` into `$DD76` / `$C1C2` when the WHO list opens; the compares (Vivify `$30` / Revive `$31`) run
frames later on the copy — the census ran ≤ 900 instructions from each read; and the walk's S110 rig
writes the act into the queue, so the menu was never shown. **Fix:** both copy sites → `call
ActBase50`; a static scan of every store of the id into other RAM; `walk_actbase.py` step `menu` drives
PLAN → COMMAND → SKIL → WHO with a fallen ally. **Rule:** a "the code treats X like Y" census also lists
every place X is COPIED to other RAM and follows the copy; a walk that measures player-facing behaviour
goes through the player's own input path (the menu) at least once.

## S164 — outstanding fixes (combinations, the clone census, the AI's bugs as switches, E14)

### S164 — a fence built on a guess outlives the guess: re-read the code it guards
**Symptom:** a custom / new skill that evolves from two or more skills was never learned (ROADMAP
E13 note); the S75 fence `LearnCode2Guard06` was "hardening" against "a universal row (no
prerequisite, zero stats) stat-learned by any monster through the unexercised code-2 path".
**Root cause:** the premise was never true — `SkillLearnScan` skips a row whose FIRST prerequisite
is `$FF` before it tests any prerequisite, so code 2 needs 2-5 prerequisites all known; the S75 crash
itself was the echo-RAM slot 40 (`SlotProbeGuard50`). **Fix:** `LearnFence06` open; the validator
checks the scanner's skip instead; the walk measures a universal row never learned off the queue.
**Rule:** before keeping (or lifting) a defensive fence, find the exact instruction that makes its
hazard possible; a fence whose comment names a path ("unexercised", "could") but no instruction is a
guess — measure the path.

### S164 — pin the RNG where battle code READS it, not only at its wrapper
**Symptom:** the whole-battle clone census still split Thordain / SleepAir from their copies at the
last message with `BattleRNG` pinned at every call. **Root cause:** banks $53 / $57 / $58 call ROM0
`GenerateRNG` directly (damage rolls, the AI); between those reads the per-frame idle step runs a
cycle-dependent number of times. **Fix:** hook `GenerateRNG` and pin when the return address is in a
ROMX bank (a battle caller), let the ROM0 idle steps run. **Rule:** for A/B walks, enumerate every
caller of the RNG routine in the banks under test (`grep "call GenerateRNG"`) and pin at the routine
itself, filtered by caller — a wrapper hook covers only the wrapper's callers.

### S164 — a model validated on captured boards is exact only there: mutate the boards
**Symptom:** the S163 AI rule model passed 1,573 / 1,573 captured chain ends, yet on seeded mutations
of the same boards (foes killed / revived, other species, status bits, stats, AI tier) 1,102 of
7,865 chains differ for the ORIGINAL rules, and live in the walk `$4DF9` / `$4B8C` fired. **Root
cause:** the captured boards never exercise many rule conditions (`$4AF6`, `$5F1F`, `$4B3D` …); the
`$551B` rule and MultiCut's `$4C41` row were never seen at all. **Fix:** S164 judges the AI switches
only on the boards where the model is exact for the original rules (the ROM itself — `rom_rules.Oracle`
— is the referee) and logs the rest as a found item. **Rule:** a hand model of ROM logic is validated
by the ROM run on MANY boards (mutated from captured ones), not by the captured corpus that built it;
use the ROM-run oracle as the arbiter and report the inexact region instead of hiding it.

### S164 — an APPLY list's DELETE line can be missed: a test that names the file catches it
**Symptom:** test_compiler on an untouched HEAD failed "the example project carries no unnamed sheet
file (the stray ts_28_0D.2bpp …)". **Root cause:** S163 deleted `editor2/example-project/assets/
ts_28_0D.2bpp` in its DELETE list; the repo still has it. **Fix:** deleted again (S164 DELETE).
**Rule:** run `test_compiler --rom` on HEAD at session start (in a scratch copy) — a failing HEAD is
the first fix; DELETE entries deserve the same attention as REPLACE.

### S164 — two hooks on one address: hook one instruction in
**Symptom:** "Hook already registered for this bank and address" — `walk_mirror.spar` already hooks
the chain walker / chain end / veto heads. **Fix:** the S164 walk hooks the instruction after each
(`$7868`, `$78A8`, `$788C`), where nothing it reads has changed yet. **Rule:** PyBoy allows one hook
per address: when a helper owns the head, hook the next instruction whose state is still the one you
need (read the disassembly for what that instruction already did).

### S164 — a resource allocator that numbers on demand must number in ONE order
**Symptom:** test_compiler's S147 ROM check (the songs' banks in the plan == in the ROM) failed once
the example's build gained a text bank. **Root cause:** the $80+ banks are taken first come, first
served (`Project._take_ext_bank`); `gametext.plan` asked `battles.plan` to go first, but that plans
the song banks only when battles need a bank — so text vs song order depended on the caller.
**Fix:** each planner calls every earlier planner explicitly before it takes a bank. **Rule:** a
lazily-numbered shared space needs a fixed precedence that every allocator enforces itself
(call all predecessors first), never one inherited through another planner's conditional call.

## S165 — the outstanding fixes (the 17 bases, the window words, the rule model on any board)

### S165 — a census only covers the inputs it was given: the refused bases were never run as bases
**Symptom:** after S163's "0 unjudged roots" and S164's whole-battle census (138 bases allowed), 17
bases still made a copy behave differently, and nobody knew where their code asked for the id.
**Root cause:** `census_act_id_lists.py` built its census projects from `clone_bases()` — the bases
the compiler ALLOWED; a refused base never ran as a base, so its id tests never appeared. Worse,
S164 then allowed 24 more bases on the strength of whole battles without re-running the act-id
census: 11 of them still had id reads in paths a rig battle never takes (the turn order's defensive
list, Imitate's own check, the act-state ladder, HighJump's airborne turn). **Fix:** `--refused`
writes the refused bases' twins into a built ROM's bytes (the compiler would refuse to emit them);
40 new roots, 24 reads patched; then every base re-measured (155 same, 0 differ). **Rule:** a
census that justifies a fence must run the fenced inputs too (poke them in if the tool chain refuses
them), and when the allowed set grows, re-run every census whose verdict depends on it — a
whole-run comparison measures only the paths the run happened to take.

### S165 — a model "exact on the corpus" is exact on the corpus: mutate the boards and cache the oracle
**Symptom:** the S163 rule model matched the ROM on all 1,573 captured chain starts and missed
1,102 of 7,865 mutated ones. **Root cause:** rules that never fired on the captured boards (a foe
that reflects, a breath user, a surrounded foe, a high DEF) were not modelled at all, and several
rules carry slips (a pointer that walks 7 bytes past a dead slot, a count never reset, the caster
read at index 2 x actor, a stale `$DB58`, `GetCombatantATK` called with the foes' base). **Fix:**
`simulator/rule_gaps.py` caches the ROM's chain for the mutated boards and lists the rules that fired
on each mismatch; each was read from its bytes and modelled WITH its slips — 0 mismatches on 7,865 /
14,157 / 26,741 / 39,325 boards (four seeds). Two "gaps" were the harness: the trait byte the rules read is
`$DB8B + slot` (not the species' flags) and the oracle build moves species between families (the
example's Spirit) — the board view must read what the ROM reads. **Rule:** validate a hand model on
boards the game never produced (seeded mutations), with the ROM as the oracle and the result cached
so a rule can be iterated in seconds; when the model and the oracle disagree, check first that the
view gives the model the same bytes the ROM reads.

### S165 — the words in a window are tile numbers: decode them with the screen's font, measured
**Symptom:** the field menu's INFO / ITEM / SKIL / OPTN could not be found as text (S150), and the
S164 note put them in bank $15 because "INFO" appeared there in the text glyph numbers. **Root
cause:** a window LAYOUT STREAM holds tile numbers; the field keeps its own 23-letter font in VRAM
(I = `$05`, N = `$08` …), so the field menu's words (bank $07) are invisible to a text-glyph search,
while bank $15's title / map windows happen to use the text font. **Fix:** the font measured from
VRAM at draw time (bitmap for bitmap, hooks on all 16 drawer entries during a PyBoy tour), the
streams decoded per font; editing limited to the measured font's letters. **Rule:** before saying
where a word is drawn, find the draw call on screen (a hook on the drawer, the BG map cells) — a
byte search only finds the words that share the searched encoding.

### S165 — `builder.build_rom` stages over `disassembly/`: no edits there while any build runs (again)
**Symptom:** none this time — caught before damage: a backgrounded `test_compiler --rom` was
running while the session wrote `[S165]` comments into `disassembly/bank_052.asm` and ran a clean
`make`. **Root cause:** the S152 r2 / S155 / S163 hazard (the builder stages patched files over
`disassembly/` and restores its own backup at the end — a restore can overwrite edits made in
between, and a `make` in between builds the staged text). **Fix:** the test killed, `git status`
showed only the session's 5 clean-tree files, the clean build `1ca6579…`; tests re-run one at a time
afterwards. **Rule (kept):** a backgrounded build or test that compiles a ROM owns `disassembly/`
until it ends — queue clean-tree edits (and `make`) after it, or run them before starting it.

## S166 — the outstanding fixes A1-A3 (the other screens' window words, the packed rows, the line widths)

### S166 — "the tile still holds what was drawn" must be checked in the VRAM bank that was drawn to
**Symptom:** the census attributed the full-party window's INFO / OK to the text `WHOSTROK` (misc 10)
— cells whose letters were plainly I N F O. **Root cause:** a canvas tile was "live" when its bytes in
VRAM bank 0 OR bank 1 still equalled the bytes captured after the render; the engine writes ONE bank
(VBK at the call), and the other bank's untouched bytes equal themselves forever. **Fix:** record VBK
at the CallTextEngine hook and compare only that bank. **Rule:** an "unchanged since" test over GBC
VRAM names its bank; comparing a region nothing wrote proves nothing.

### S166 — a window can be drawn into the screen buffer: read the tile map later, and wrapping
**Symptom:** the walk found every field / farm word but never the battle's FIGHT / ITEM window nor
Grandpa's menu. **Root cause:** the battle draws its menus into the screen BUFFER (drawer entry B) —
the tile map holds them only some frames after the draw call; Grandpa's window starts at map column 29
and continues at column 0 (the map is 32 wide and wraps under the scroll). **Fix:** a second look 30
frames after every draw (`census_window_layouts._late`), and rows searched around their end.
**Rule:** to read what a draw routine put on screen, look after the frame that copies the buffer, and
treat the 32 × 32 map as a torus.

### S166 — a probe label must not split a local label from its parent
**Symptom:** the re-section tool's probe build failed: "Unknown symbol Lprobe_1430.fill_inventory_loop"
(bank $09). **Root cause:** the probe inserts a GLOBAL label before every source line; a `.local`
label after it then belongs to the probe, and the code's `Parent.local` references break. **Fix:**
after the first global label of the file the probes are local (`.Lprobe_n:`), found in the sym as
`Parent.Lprobe_n`. **Rule:** instrumentation labels inserted into hand-written RGBDS source are local
labels unless they precede the first global one.

### S166 — two identical streams decode to identical source text: replace the k-th copy
**Symptom:** "the patched tree does not hold the run $6F3C verbatim (2 copies)". **Root cause:** bank
$0A's two YES / NO streams (`$6F3C`, `$70C5`) are the same bytes, so mgbdis wrote the same fake-code
lines twice. **Fix:** the k-th occurrence in the clean tree (counted before the run's first line) is
the k-th in the patched tree; checked by the build (the labels' addresses, `WinLayout_0A_70C5` at
`$70C5`). **Rule:** a text-matching rewrite between two trees must locate by occurrence order (or by a
line address), never by "the" match.

### S166 — a letter tile "seen" at a draw may be a picture's tiles before the picture loads
**Symptom:** the egg page's stream `$07:$765B` decoded as the words ARIKT / OXMNBF. **Root cause:** the
window is a picture (the pedigree) whose tiles `$00-$0F` hold the field font for the frames before the
picture's stream loads. **Fix:** excluded by name (`window_words.EXCLUDE`) after reading every
measured word by eye. **Rule:** a measured "word" is a candidate until a human reads it; keep an
explicit exclusion list with the reason beside each entry.

### S166 r2 — an LZ stream may END in a literal `$00`: free space starts at the decoded end
**Symptom:** the user: "when the drakslime … given option to join party - YES/NO - the NO has a bit of
a glitch at the bottom" (on every build since S128). **Root cause:** bank $51's free space was taken
as "the `$00` fill from `$7B34`"; `$7B34` is the last byte of the LZ stream gfx `$5112` (the U N O
letters, `$51:$7B0F`, 38 B) — a literal `$00`, the O's bottom row. S128's `ArenaScriptType51` wrote
`$FA` over it; the O got a tail. **Fix:** `db $00` kept before the routines (they move one byte);
test_s166 `--rom` compares every gfx stream the code loads (`ld de, id` + `call WaitDMATransfer`,
40 ids) with the original. **Rule:** before using a `$00` / `$FF` run as free space, decode what
ends next to it (`dwm.sprite_codec.read_stream` for an LZ stream, the table's length for data):
the run starts AFTER the last byte a reader consumes, and a run of equal bytes says nothing about
where the data before it ends.


### S167 — "unreferenced rst $38" inside a TABLE: the ROM0 groove rows ($3B83) were live since S63
**Symptom:** none reported — found by `tools/audit_patch_space.py` (every byte a patched build changes
in a bank the original uses, classed EDIT = replaced on purpose / FILL = written into a run of equal
`$00` / `$FF` bytes, then: what ends before each run, who reads it). **Root cause:** S42 / S63 took ROM0
`$3BC1-$3BD2` as "17 unreferenced rst $38" (the KEY_LESSONS free-space lesson even cited it as the
*safe* example) and kept `MapIDClampForPalette` + `ClampFamIdx` at `$3BC2`. Those bytes are row 3 step
15 + all of row 4 of the GROOVE ROW TABLE (8 × 16 signed steps; `AudioSetEDZero`: `ld hl, $3B83 / add
hl, de`, E = ([$E5] & $70) | ([$DE22] & $0F) — SOUND_SYSTEM §5 `A3 xx`, which already said "ALL live").
Measured with the editor's sound engine (92 vanilla sounds × 3,600 frames, a read hook on $3B83-$3C02):
`$3BC2` read 309 times a minute by songs `$0C` and `$12` (the boss song); the S166 build wrote other
sound-register values in 174 frames a minute of `$12` (from frame 15) and 24 of `$0C`. **Fix:** the
clamp moved to the vanilla master sound table `$3466-$3472` (13 B, dead in patched builds: its only
reader's operand `$33D9` points at `$3FE8`, no byte of a patched ROM0 is `66 34`, and a `ret` ends the
routine before it); `ClampFamIdx` (no callers since S104) deleted; `$3B83-$3C02` re-sectioned as
`GrooveRowTable` in both trees (`tools/resection_groove_00.py`) — original bytes; test_compiler
`test_s167 --rom` (the table, the clamp, $12 frame for frame). **Rule:** a run of `$FF` / `$00` inside
a bank is space only when (1) code ends before it with an unconditional `ret` / `jp` / `jr`, or the
data before it has a measured end (a terminator, a reader's bound, a decoded stream), AND (2) no
reader's index range reaches into it. "mgbdis found no label there" proves nothing about data — a
table is read by base + index, never by a label on its middle bytes.

### S167 — a free run after DATA is only as free as that data's reader is reachable
**Symptom:** four claimed runs (`$01:$7FD5`, `$02:$7FC3`, `$11:$792D`, `$4C:$7326`) sit right after data
with no end marker; at `$01:$7FD5` the patch overwrote the `$FF` that ends the 8th of 8 tile-string
pages, and bank $11's `$7777` table reader runs to `$7976`, through `NewAttrHandler`. **Root cause:**
each claim was "the last non-zero byte + 1". **Fix (measured, not changed):** every reader of those
data is UNREACHABLE — `$01:$7DFF` (a 3-state screen: no call / jump / table entry names it; the only
`FF 7D` byte pairs in bank $01 are `ld hl, $xxFF / ld a, l`), `$02:$7F02` / `$7F2E`, `$11:$752F` (no
pointer in ROM0 or their bank); bank $4C's code reads only its text tables (the highest pointer ≈
`$6944`). Annotated in both trees. Cross-checked dynamically: the ORIGINAL ROM vs the original with
every claimed byte poisoned to `$A5`, the 519-scene cutscene census (68 runs, 31,374 RAM / VRAM / OAM
hashes) and a battle / menu corpus — identical (a positive control, two title-menu bytes poisoned,
differed in 55 samples). **Rule:** to prove a run after data is free, find the data's readers and
either bound their index or prove them unreachable; then run the original game with the run poisoned
and compare traces (RAM / VRAM do not show sound — check the sound engine's register writes for audio
data).

### S167 — a stale PySide wrapper: `QMenu.addAction` returned a `QStandardItem`
**Symptom:** S166's test_app printed a traceback in the S119 cutscene step test — talk_editor
`BoxEditor`'s Insert menu, `'QStandardItem' object has no attribute 'triggered'`; not on every run
(not on S167's baseline run). **Root cause:** Shiboken keeps one Python wrapper per C++ address. A
wrapper of a `QStandardItem` Qt made itself (`combo.model().item(i)` — a combo's own rows) is not told
when Qt deletes the item; while it is still alive, the next C++ object at that address is handed to
Python as that old wrapper. Reproduced: keep `combo.model().item(5)`, `combo.clear()`, then
`QMenu.addAction` → a `QStandardItem` within ~400 calls. The Insert menu half-built inside a slot (Qt
printed the traceback; the test went on). **Fix:** `editor2/app/qt_safe.py` — combo rows changed by
INDEX (flags in role `Qt.UserRole - 1`), actions made in Python (`menu_action`); the three
`model().item(…)` sites (skills_tab ×2, draw_tab, rooms tab) and the Insert menu use them; test_app
`s167_qt_safe` fails on any `model().item(` / `itemFromIndex(` in editor2/app. **Rule:** never hold a
Python wrapper of an object Qt owns and may delete (combo / view items made by Qt); change such items
through their model by index, and make objects you will connect to in Python.

## S168 — page 2: the second 128 tiles of a room (ROADMAP P3.3g)

### S168 — the LZ decoder cannot fill VRAM bank 1: copy raw with GDMA
**Symptom (design, read before building):** the natural loader for a second sheet — `WaitDMATransfer`
with VBK = 1 — would leave stray bytes in bank 0. **Root cause:** the decoder writes one byte at a time
with interrupts on between bytes (`Write_gfx_tile_and_inc_HL`) and READS ITS OWN OUTPUT back for the
copies; the VBlank handler's scroll copy leaves VBK 0 behind it (S141), so every byte after the first
interrupt goes to (and is read from) bank 0. **Fix:** page 2 is stored RAW (2 KB a tileset) and copied
by General-Purpose DMA in 64 chunks of 32 B, each started as HBlank begins (the S102 tile-animation
player's proven timing), VBK 1 only inside the `di` window. **Rule:** any routine that reads back what
it wrote, or runs with interrupts on, is bound to the VRAM bank the interrupt handlers leave behind —
target bank 1 only from code that holds VBK itself with interrupts off for every access.

### S168 — a window draws a row's tiles before its attributes: check the frames in between
**Symptom (PyBoy, `tools/walk_page2.py`):** after wiring `wPage2On` into the box / window attribute
paths, the shop and the Vault still showed 1-4 cells of letters read from VRAM bank 1 for 2-6 frames
as their windows opened (the YES / NO box and Grandpa were clean). **Root cause:** bank $77
ScreenPush (S117b) writes a whole 32-cell row of tiles, then the row's 20 attributes — between the two
passes a letter stands on the room's attribute (bit 3 = bank 1). In a free-colour room the same gap
only showed the room's palette for a frame, which nobody saw. **Fix:** in a page-2 room ScreenPush
writes each cell's attribute and then its tile (`PushRowBoth`) — a cell is between the two for at
most a scan line; tiles `$E0-$FF` (the blank + window frames, never rewritten by the windows except
`$E5` / `$E6`, measured) are mirrored into bank 1 at the page load for the field menu's / the gate
wipe's full-map `$E0` fills. **Rule:** when a layer depends on TWO VRAM writes (tile + attribute),
sample every couple of frames WHILE the screen builds, not only once it is up; order or pair the writes
so no frame shows one without the other.

### S168 — a census of "never used" needs a seed, and a negative needs the gate itself
**Symptom (method):** "VRAM bank 1's tile area is empty in the field" (S102) was 7 screens of zeros —
a write of zeros (a clear loop) would not show, and battles / cutscenes were never looked at.
**Fix:** `tools/census_vram_bank1.py` seeds bank 1 with a pattern at power-on and logs every changed
run (and every screen with attribute bit 3) over the title, 8 gates' battles + the field menu and the
519-scene cutscene census; a positive control (the hook writes one byte + one bit) must be reported.
For the window checks the negative control forces the GATE (`wPage2On` := 0 every frame) rather than
removing code — 6 of the 7 overlays then fail; the field menu stays clean because it fills palette 7
itself (vanilla), which is exactly what the negative proved. **Rule:** prove "unused" against a seeded
pattern on the widest corpus available, and make the negative control flip the one condition the fix
depends on — whatever still passes then was never depending on it.

### S168 r2 — a "use every slot" demo walks into every slot the game borrows

The NUMBERED GALLERY drew all 256 tiles; its Grandpa then wrote "EXIT INFO" over the floor (user
report). Not a page-2 fault — the breeding screens borrow page-1 slots `$38-$7F` WHILE the room
shows (S127 knew `$40-$7F`), and no earlier room had used them where a breeding NPC stood. The S168
walk checked letters read from VRAM BANK 1 only, so it passed. Lesson: an overlay check must also ask
"does every visible ROOM cell still show its own graphic?" (`walk_page2.room_art_damage`: map tile +
attribute unchanged since arrival, slot bytes changed) — it catches any menu drawing into the room's
slots, whatever bank; and a stress demo must keep out of the slots the game's own screens claim
(`services.BORROWED_SLOTS`). Measured on the user's breeder room first: clean (its tiles avoided the
written `$38-$3F` / `$78-$7C`) — one clean room proves nothing about the slot set.

## S169 — the window and the baby of a cross

### S169 — a tab widget is as big as its biggest page (and a scroll area asks for the PREFERRED height)

**Symptom:** (user) "clicking on a different tab resizes the window and I have to make it fullscreen
again every time." **Root cause (measured offscreen, the user's project):** a QTabWidget's minimum size
is the largest minimum of ALL its pages plus the tab row, and a QMainWindow never goes below its
central widget's minimum. The macOS style gives a tab bar no scroll arrows (SH_TabBar_PreferNoArrows),
so 23 tabs asked for 1,669 px; the World / Music / Cutscenes pages for 1,435-1,666 px; the window's
minimum was 1,530 × 911 (1,696 wide with the Mac tab bar) — wider than a 1,440 / 1,512 px laptop
screen. Five pages grow their minimum the first time they are shown, so a tab click re-applied a
minimum the screen could not hold and the window left full screen. **Fix:** `editor2/app/page_tabs.py`
— the tab row scrolls, every page sits in a scroll area whose page is sized BY HAND to max(viewport,
the page's `minimumSizeHint`); the wrapper answers `widget()` / `indexOf()` / `currentWidget()` /
`setCurrentWidget()` with the page, so no caller changed; window geometry saved / restored. A first
try with `setWidgetResizable(True)` showed scroll bars on pages that fit: QScrollArea asks a page whose
layout has height-for-width (any word-wrapped QLabel) for `heightForWidth()` — its PREFERRED height —
not its minimum. **Rule:** never let a page's minimum reach the main window: wrap the pages, and size a
scrolled page from its minimum yourself; a long one-line QLabel is a minimum width (`setWordWrap`).
(S94b met the same mechanism in one label — the Rooms tab's hover line, `QSizePolicy.Ignored`.)

### S169 — "not decoded" in a residual can be stale: grep the owning doc before planning RE

ROADMAP P3.12 residual (a) still said the offspring's skills / stats were "not decoded" (bank $16
`label16_474a` + `InheritSkillList`); S130 had decoded and measured all of it (MONSTER_DATA "Raising
a monster (S130)", `simulator/raising.py`, census 0 mismatches) and called the residual's premise
wrong — in its own doc, not in the ROADMAP line. The S169 work was wiring + one new measurement (the
pedigree names read from save records, `tools/walk_cross.py`), not reverse engineering. **Rule:** a
residual's "not decoded" is a claim like any other — grep the subsystem's reference doc and
TOOLS_AND_DATA for its routine names before scoping RE; and a session that decodes a residual's
subject closes the residual line in the ROADMAP too.

## S170 — monster art in banks $80+, compressed

### A stub's scratch bytes inside the stub's own code
**Symptom:** the speed stub (`tools/walk_art.py` step `stub`) never reached its marker: every
unpack "took" 120 frames and every picture was wrong. **Root cause:** the stub (26 bytes from
`$DEC0`) stored LY to `$DED0` / `$DED1` — inside itself; the first store rewrote its own
`ld de, gfx-ID` operand. **Fix:** the samples at `$DEDA` / `$DEDB` (after the code, before the marker
`$DEDC`). **Rule:** lay a stub out on paper — code, then scratch, then the marker — and assert the code
length against the scratch address before running it.

### A negative control that crashes the game tests nothing
**Symptom:** the first `--negative` (bit 7 of every bank $80+ gfx-ID cleared) failed everything, the
$7C monster too, and CONTINUE landed in map $2F. **Root cause:** a gfx-ID into banks $02-$06 makes
the decoder read code bytes as a header (any length) — it overwrote WRAM; the run said only "a
broken ROM breaks". **Fix:** rotate each art bank $80+'s pointer table by one within its kind:
every gfx-ID there names another VALID picture of the same size — the game runs, exactly the
monsters stored in banks $80+ fail (19), the home-bank ones pass. **Rule:** a negative control must
keep the game running and break exactly the claim under test; and the expectations come from the
BUILT ROM, never from the copy the control mutated (the first static check read the mutated copy's
tables and "passed").

### An optimisation with a proof: same output, not "equivalent output"
`sprite_codec._find_match` scanned every earlier offset (12 s for 430 pictures). The encoder only
uses a match of 4+ bytes, so only offsets sharing the next 4 bytes can matter: an index of 4-byte
keys gives the SAME (offset, length) — the lowest offset among the longest — whenever the answer is
used. Every user of the encoder (battle animation sheets, the title, the sheet import) gets the same
bytes, which the unchanged pin and test_s170's 462-payload equality prove. **Rule:** when speeding up
an encoder other builds depend on, keep its tie-breaking exactly and prove byte equality against
the old path kept beside it (`_find_match_scan`).

## S171 — the packaged app; the stray window; tabs made on first need

### setParent(None) without hide() can turn a dropped widget into a window
- **Symptom:** (user, screenshot) "when I change tabs a random empty window pops up that never
  loads, and I have to close it" — over the Arena tab, sometimes after a minute of use.
- **Root cause:** measured offscreen on the user's project. `ClassArenaBox.show_class` ran twice
  in one event-loop turn (a quick change of class; the refresh after an edit). The first call
  put a new `FlagTerms` into a SHOWN page — `QLayout.addWidget` then queues
  `_q_showIfNotHidden` on it; the second call took it out with `setParent(None)`, which hides
  the widget but CLEARS its "explicitly hidden" mark. The queued call then ran on a parentless
  widget: `setVisible(True)` = a top-level window. Same pattern in the Encounters room-battle
  list and the Skills tab's parameter rows. The S166-S170 offscreen checks never saw it: they
  looked for windows after single refreshes.
- **Fix:** `qt_safe.discard(w)` — `hide()` FIRST (the mark stays: Qt skips the queued show), then
  unparent, then `deleteLater()`; the app's `StrayWindowGuard` keeps any parentless plain widget
  off screen and names it in the Build log; test_app `s171_app_window` (negative: the old
  unparenting gives 5 FlagTerms windows) + a static check of every `setParent(None)`.
- **Rule:** never `setParent(None)` a widget that was ever in a shown layout without `hide()` on
  the line before (use `qt_safe.discard`). To find an "empty window" report, watch
  `QApplication.topLevelWidgets()` for parentless visible widgets after TWO refreshes in one turn.

### A lazy tab must not be made while the tabs are being removed
- **Symptom:** (S171, measured) after a re-open, seven tabs of the PREVIOUS project were built.
- **Root cause:** `QTabWidget.clear()` removes tabs one by one; the current index walks across
  the remaining ones and `currentChanged` fires for each — the "make the page shown" slot made
  them.
- **Fix:** `PageTabs.clear()` sets a flag the slot honours; unmade wrappers are deleted.
- **Rule:** a slot on `currentChanged` that does work must ignore the changes a `clear()` /
  `removeTab` makes.

### The packaged app: a real interpreter, a read-only tree, a writable workspace
- **Lesson (design, S171):** this editor runs its own scripts as separate processes with
  `sys.executable` and loads tools/*.py by path. A freezer (PyInstaller) makes `sys.executable`
  the app — every helper process would start a second editor. Bundling a standalone CPython
  keeps the code unchanged; the app's files stay read-only and a workspace of symbolic links
  (+ a real `data/`) gives every `__file__`-derived REPO a writable data folder.
- **Rule:** in the app, never `Path(__file__).resolve()` to find the repository (it leaves the
  workspace); use `os.path.abspath`. Never write into the repository at run time (the builder
  assembles in a temporary folder since S171).

### Test a read-only app as a user that is not root
- **Symptom:** (S171) the app's self-check passed as root with the app `chmod -R a-w`, and failed
  as an ordinary user: `PermissionError … /tmp/dwm-build-…/bank_000.asm`.
- **Root cause:** root ignores file modes. `shutil.copy` copies the MODE too: the app's read-only
  patch files arrived read-only in the build's temporary folder, and the compiler's file of the
  same name could not replace them.
- **Fix:** `shutil.copyfile` for every copy out of the app (the builder's stage, the new
  project's template, Playback's ROM copy); the check runs as `su tester` on a read-only copy.
- **Rule:** a "read-only" test run as root proves nothing; copy files out of a read-only tree with
  `copyfile` (content only).

### Colours: one RGB convention, and a planner that never steps back (S171 r4)
- **Symptom:** the planner scored the room's OWN palette "0 % exact" against its own tiles;
  later, plans started from that palette came out worse than it.
- **Root cause:** (1) two RGB555→RGB conventions — `(c << 3) | (c >> 2)` in the new module,
  `c * 8` in render_project / png_import — so a colour read from the renderer never equalled
  the same word expanded again; (2) the k-medoids refit of a row could replace it by a worse
  row (a local optimum from a farthest-first start).
- **Fix:** recolour.py uses the editor's `c * 8` everywhere (snap = round to 5 bits); a refit
  keeps the old row unless the new one draws its pieces better (`_fit_row_keep`); seed 0 starts
  from the rows as they are; empty / black-only rows are reseeded from the worst-drawn pieces.
- **Rule:** compare colours only after snapping both sides to the GBC's 5 bits with the
  editor's convention; an optimiser offered to the user must never return worse than "as it is".

### A slot is spent by what the screens show, not by what the picker offers (S171 r5)
- **Symptom:** "I added 38 metatiles and immediately get 'The tileset has no free walkable
  slot'" — with most of them on no screen.
- **Root cause:** a My metatiles entry kept its four slots whether or not a screen drew it
  (`tile_usage` 'mine'); the only way out (Purge) threw the tiles away.
- **Fix:** parked metatiles (editor2/core/parking.py) — the picture lives in the entry, the
  slot is taken when a screen needs it; everything that brings tiles in parks the unplaced
  ones on `NoFreeSlot` and tries again.
- **Also found:** `tile_draw.plan_new` searched the WHOLE sheet for a reusable picture, so a
  free slot an earlier quarter of the same metatile had just claimed (still showing its stale
  picture) could be "reused" by a later quarter — both quarters ended up with the later one's
  graphic. Only parking made free slots with distinct stale pictures common enough to hit it.
- **Rule:** a slot allocator must treat its own pending claims as taken in every search
  (reuse AND free), not only the free-list.

### Recolouring must be one-to-one (S171 r6)
- **Symptom:** "why does it just make a whole quarter a blank colour instead of filling in or
  doing pixel by pixel?" — painting one pixel with another row's colour flattened the quarter.
- **Root cause:** moving a quarter to another row renumbered every pixel to the CLOSEST colour
  of the new row; three browns are all closest to one green. `quantize` merged the same way
  (two near shades → one colour number) for every import.
- **Fix:** a row change keeps the colour numbers; `quantize` assigns the distinct colours
  one-to-one (best of ≤ 24 assignments); merging only when a piece has more than 4 colours.
- **Rule (the user's):** "only RECOLOR ALL PIXELS THAT ARE EXACTLY THE SAME COLOUR. Only me
  clicking individual pixels should change STRUCTURE" — any automatic colour mapping in the
  editor is a bijection on the colours a piece uses.
- **Also:** an editor tab with its own history must take ⌘Z while it is the thing being edited
  (`MainWindow._undo` → `DrawTab.owns_undo`), or the shortcut silently undoes the project.

### A colour is an RGB to the user, a (row, number) to the hardware (S171 r7)
- **Symptom:** "I click on black and it recolours other colours?"
- **Root cause:** the Draw tab treated the swatch picked as (row, number): black of row 2 in
  a row-0 quarter "needed" row 2, so the quarter moved; the right-click pick and the
  palette at load time were (row, number) leftovers too.
- **Rule:** map what the user picked by its RGB onto what the target can show (the quarter's
  own row); change the hidden structure (a quarter's row) only by an explicit action.

### A label is not a picture: render it before describing it (S172)
- **Symptom:** the S172 audit told the user the meats "fly in an arc" in battle as a meat icon
  that each food should replace. The user: "THERE IS NO MEAT ANIMATION IN FLYING ARC IN GAME.
  Only a note appears. Did you hallucinate this????"
- **Root cause:** the animation's LABEL (`AnimTimeline_2c_FEEDMEAT`, the skill-name table's word)
  and the table comments ("FEEDMEAT, BEFFJERKY, PORKCHOP, SIRLOIN") were read as what it SHOWS.
  The 16 × 16 tiles were even rendered — a music note — and still described as meat; the
  frames' rising path was read as "an arc". BATTLE_SKILL_SYSTEM §13.5 already called it the
  "note command".
- **Fix:** both trees' comments now say "the NOTE" (zero bytes); BATTLE_SKILL_SYSTEM §8 says
  what `$C2-$C6` show and that three of their names are one off.
- **Rule:** before telling the user what something looks like in game, look at it as the game
  shows it (a PyBoy screenshot, or the decoded frames on a screen-sized canvas) and describe
  the picture, not its name — and grep the docs for the word the user would use ("note").
  When a claim about the game's look is not measured, say so and ask.

### A one-frame object drawn as a standing NPC flickers junk (S172)
- **Symptom (negative control):** the food props (plain sprite ids that reuse an object's
  frame list) showed broken pieces on 471 of 900 frames, and 240 / 240 while talked to.
- **Root cause:** `NpcSpriteFrameTable`'s object lists ($50 / $51 / $58-$5D / $5F) hold ONE
  frame — the list's second word is the frame's own bytes — while a standing NPC steps between
  frames 0 and 1 and a talked-to one turns (frames 2-5). The game shows its objects only from
  scripts.
- **Fix:** bank $77 `NpcDrawPlain` holds the ids in `NpcStaticIds` on frame 0.
- **Rule:** an NPC sprite id offered to the author must have all 6 frame pointers valid, or the
  draw must pin its frame; measure a new sprite over a few hundred frames AND through a talk.

### A loader that runs before the data it would read (S172 r2)
- **Symptom:** the first gate-pickup hook loaded only the icons of the foods it found on the
  floor list; in PyBoy the test's forced list was gone by the time the floor showed.
- **Root cause:** bank $16 `jr_016_6002` (the pickup-tile load) runs at the ROOM LOAD, before
  `MazePlacements` builds the new floor's `$D793` list — the scan read the previous floor's list,
  and the placement then overwrote what the test wrote.
- **Fix:** load all five icons every time (64 B each, ≈ 2 frames); write test lists after the
  floor is placed.
- **Rule:** before a hook READS game state, measure WHEN that state is written relative to the
  hook (a watchpoint on the data, a breakpoint on the hook — which fires first).

### A register is not what the code around it suggests (S172 r2)
- **Symptom:** `FoodIconDraw` took B as the item id (the code above the call had just used it)
  and every floor item drew as the meat.
- **Root cause:** at the far call B = $40 — the position code reused it; the item is at DE-2
  (DE = the entry + 3 after the X / Y reads).
- **Rule:** read a far-call entry's registers in PyBoy at the entry (a hook) before relying on
  one; prefer re-reading the data through a pointer that is measured.

### A control the user cannot see does not exist (S173)
- **Symptom:** the user asked for a grid toggle, a zoom and "eyedrops and walkability as
  button" — all four were already on the Rooms tab's tool bar.
- **Root cause:** one `QToolBar` held 17 controls; at the user's window (1,512 px, the canvas
  column 652 px) everything after + NPC went into the » overflow menu, which nobody opens.
- **Fix:** two bars (tools / view), the situational adds in a + More menu, short labels;
  test_app asserts every control `isVisible()` at 1,512 px.
- **Rule:** before building a control the user "wants", check whether it exists and is merely
  hidden — render the window at the user's size (offscreen grab) and list what each bar shows.
  Any bar that gains a control gets a visibility check at that size.

### Two PySide traps met in one session (S173)
- **Symptom 1:** the Reference window opened on the wrong room; `QComboBox.findData(('vanilla',
  0))` returned -1. **Root cause:** a Python tuple stored as item data comes back as a new
  object and findData does not compare it by value. **Fix:** compare `tuple(itemData(i))` by hand.
- **Symptom 2:** the Still frame chooser's selected frame looked grey-green, the others brown.
  **Root cause:** an IconMode `QListWidget` draws the selected item's icon in `QIcon.Selected`
  mode — Qt tints it with the highlight colour. **Fix:** `icon.addPixmap(pm, QIcon.Selected)`.
- **Rule:** never `findData` a Python container — store a string key or compare by hand; any
  icon that shows art the user judges by colour gets the same pixmap for the Selected mode.

### A test that holds Qt items across an action that refills the view (S173)
- **Symptom:** test_app stopped at the Capacity block ("Internal C++ object
  (QTreeWidgetItem) already deleted") — on a clean HEAD copy too.
- **Root cause:** the test read the tree's rows, opened a room (the Rooms tab showing refills
  the Capacity tree) and then used the rows read before.
- **Fix:** read the rows again after the action.
- **Rule:** in GUI tests, re-read widgets' items after every action that can show another tab
  or emit a project signal; never keep a QTreeWidgetItem / QListWidgetItem across one.

### A tool that makes something must also do the thing the user clicked for (S173 r2)
- **Symptom:** "I made the animation still but the play here button shows it still animating
  in-game" — the user's build was byte-identical to a project where the new still tile sat in
  My metatiles and no cell drew it.
- **Root cause:** the Still tool (r1) made the tile and changed no cell — a literal reading of
  "Make a new un-animated tile I can use", against the first ask "click on it to stop all
  animation for that tile". The status line said "it is your brush now", which is easy to miss.
- **Fix:** the clicked cell gets the new tile (`make_still_tile(place=…)`), the tile also stays
  the brush; `walk_still.py --place` measures the clicked cell in the game.
- **Rule:** when a tool is used by clicking ON something, the thing clicked must visibly change
  (or the tool must say loudly that it did not). When an answer to a clarifying question can be
  read as "only make X", check it against the user's original wording before dropping the
  original effect; and diagnose a "does not work in game" report by diffing the user's build
  against their project before suspecting the engine.


### A glow round a flame is at least the flame's own 8×8 pieces (S173 r3)
- **Symptom:** three rounds of torch art: a red square (r1: "needs to be a round halo"), a round
  halo 3 cells wide (r2: "a bit too big … It should be 1 or 2 tiles").
- **Root cause:** an 8×8 piece shows one 4-colour row, colour 3 black (colour 1 cream unless
  own colour 1). The bark needs brown + tan + black, the flame red + orange (+ cream) + black:
  a piece holding flame colours cannot show the bark, so every flame piece is fully "lit"
  (the game's own torches: the bricks recoloured, a lit square). Only the pieces AROUND the
  flame (bark + one light colour, own colour 1) can draw a round edge.
- **Rule:** before drawing art across palette rows, count each 8×8 piece's colours (≤ 4 with
  black) and check them by script; a round glow needs light pieces round the flame pieces, so
  its size is set by the flame's pieces, not by taste — say so with the first mock-up.

### A recording can show a rhythm the game does not have (S173 r4)
- **Symptom:** "It seems to wiggle slightly faster ever x cycles? why?" — on an emulator GIF of a
  2-frame torch.
- **Root cause:** the GIF sampled every 4th frame and played each at a fixed 67 ms (GIF delays
  are in 10 ms steps): some swaps were shown early. The game, measured frame by frame: every
  piece every 32 frames exactly (8 pieces on one frame, the rest the next — the 8-tile groups).
- **Rule:** answer a timing question by measuring the emulator per frame first; record GIFs
  from EVERY frame with each picture held for its true time (`walk_anim_import.py --gif`).

### "Look at how the game does it" means its pixels, first (S173 → S174)
- **Symptom:** ten rounds of torch PNGs; the user: "It just looks like shit. IDK how to explain
  it. LOOK AT HOW FLAMES IN THE ACTUAL GAME MOVE. PLEASE."
- **Root cause:** the flames were invented (black-outlined blobs, a shear "wave", two blob
  shapes) and judged by eye. The game's torch, read pixel by pixel from the renderer (both
  frames of the Room of Beginning's torch cell as letters): a THIN CREAM OUTLINE round a RED
  flame, the hot core the field colour at the bottom, no black outline; the two frames are two
  different OUTLINES (a slim single tip; leaning left, wider, a second tongue) — nothing waves.
  Drawn that way (round 9 / 10) the user said "VERY NICE" and "Perfect" at once.
- **Rule:** when art must look like the game's, dump the game's own pixels (both frames, as a
  character grid) before drawing, copy its structure (outline colour, fill, what changes), and
  show the side-by-side; and when the user says "just give me PNGs", give PNGs — no code, no
  emulator runs until asked.

### A data field the editor offers must be MEASURED in the game first (S176)
- **Symptom:** the Palettes page had offered "this screen / state" palettes since S94; a
  session told the user "screen 15 can have its own palette" from the schema and the docs
  ("Per-screen palette/attr data is engine-supported", S10) — and the first PyBoy walk showed
  the player arriving on that screen in the OLD screen's colours, switched only by the next
  menu.
- **Root cause:** the S10 lesson was true for ENTERING a room on a screen. The scroll (bank
  $06 `ScreenScrollTick`) builds the new screen through bank $0B entry 3, which loads the new
  palette into the buffer `$C797` and never pushes it; the original game joins no two
  differently coloured screens by a scroll, so nothing ever showed. The renderer drew each
  screen with its own palette, so the editor looked right.
- **Fix:** bank $73 entries 23 / 24 push the changed rows (start, or end when only the screen
  leaving draws with the row); `tools/walk_screen_palette.py` reads the real palette RAM on
  every frame of the scroll.
- **Rule:** "the data path exists" is a claim about one code path. Before the editor offers
  a per-screen / per-state anything, walk EVERY way the player reaches that screen (door,
  warp, CONTINUE, scroll) in the emulator and compare the hardware with the editor's
  picture; and say a capability to the user only after that walk.

### A control the user must find below the fold is a refusal (S176)
- **Symptom:** "it shows palette rows but wont let me change the row? But then I can 'recolor'
  and it randomly flips the colours?" — every piece existed (S171 r4-r7): the row buttons,
  Recolour…, the reason for a refused click.
- **Root cause:** the answer to a refused click was a status line under the canvas; the row
  buttons were 400 px below the swatches, past the page's edge, behind a "tools act on"
  choice; the row move kept colour NUMBERS, which reads as random unless the columns are
  explained; unusable colours were dimmed, so the palette looked broken. Four sessions had
  each fixed the behaviour the user named and added a control at the bottom.
- **Rule:** when a click cannot do what was asked, answer AT the click with the one button
  that makes it possible (and a preview of what that changes); put a constraint's control
  beside the thing it constrains (the quarters' marks beside the rows); measure the panel
  against its page after every addition (`minimumSizeHint` in the test); and when a user
  cannot follow a design question, the question describes machinery — show the two outcomes
  instead.

### A planner must not hand out a row it has just used (S176)
- **Symptom:** `walk_stamps.py` with a lone 3×3 torch: placing it wrote row 1 = tan / cream /
  amber into the palette and warned "74 pixels nearest"; the build drew it with row 1 = brown
  / amber / tan and warned 30.
- **Root cause:** `anim_import.plan` step 1 gives pieces any row that holds their colours —
  also a row no tile draws; step 2 then took that same row as "free" for other pieces and
  REWROTE it. The pieces of step 1 were quantized to the new row without being counted
  (`off_px` counts step 3 only), and the build, planning again from the rewritten palette,
  chose differently.
- **Fix:** `free_rows` excludes the rows step 1 assigned. Claim, simulate and bake agree
  (75 px in that scene — the honest count).
- **Rule:** a multi-step allocator must treat what an earlier step relied on as taken; and a
  warning count must include every pixel that is not drawn in its own colour, whichever step
  caused it. A plan run twice on its own output must not change (the walk compares the
  claimed palette with the baked one).

### A picture on top of the map is data, not paint (S174)
- **Symptom (asked for):** "When I remove it put the tiles back as before and don't create a
  million random crappy broken tiles."
- **Root cause:** the S173 import wrote the picture into the cells' tiles for good — removing
  it would need the old tiles kept and every new tile / row / animation found and freed.
- **Rule:** keep an overlay as a record (what, where, options) and let the BUILD draw it into a
  copy; the editor draws the same plan on the canvas. Removal is then deleting the record, and
  "nothing left behind" is checkable: the ROM of the project with the overlay removed has the
  md5 it had before (`walk_stamps.py`). And only a cell's bottom-right tile decides walking —
  an overlay's other pieces may take any free slot (the first bake over a ladder ran out of
  walkable slots by keeping every piece's side).
- **r2 addendum:** "data, not paint" must not mean INVISIBLE. r1 put the stamps' colour rows
  only into the build's copy; the Palettes page kept showing rows that, in the game, held the
  torches — the user (angrily): "currently it just pretends its not there". Anything an
  overlay takes from a shared budget (palette rows) is written where the user looks
  (`stamps.claim`) and labelled; only what is truly per-build (the tiles) stays in the bake.

### A "jumping step" was a step-on trigger, and a lock only a scroll clears (S175)
- **Symptom (the ask):** "set in ui a jumping point like in GreatTree … and set where it dumps
  you on the screen below". Walking onto the bump in a fresh hijacked state did nothing — the
  player just stopped there.
- **Root cause:** the jump is not a tile behaviour (no `$AA` class, nothing in the movement
  code): it is a `$90` step-on trigger whose script walks the player down — and GreatTree
  screen 0 has it only from state 2 (after the opening's cliff scene); the hijacked bedroom
  state had every counter at 0. `extract_room.py --step N` over the states found the three
  `$90` entries in seconds. The script locks input (`$D9E8 := 1`) and the ONLY clear is the
  end of a screen scroll (bank $06 `ScrollEndCommit`), which starts after the script ends.
  Patching the fall length in ROM copies (one byte) measured the consequences: same screen =
  locked for good, two screens = odd controls, the screen below = fine.
- **Rule:** before modelling a "special tile", list the room's interact entries in EVERY state
  (a story state hides them) and read the script; then A/B the one parameter that matters by
  patching a ROM copy — the editor offers only what the game measurably survives (a jump lands
  on the screen directly below).

### An offscreen GUI script hangs on a message box (S175)
- **Symptom:** a Qt-offscreen driver of the Rooms tab never returned (600 s timeout).
- **Root cause:** a refusal opened a modal `QMessageBox` — `exec()` waits for a click nobody
  makes.
- **Rule:** in GUI drivers, start a `QTimer` that rejects `QApplication.activeModalWidget()` and
  prints its text, plus `faulthandler.dump_traceback_later`; a hang then becomes a line of
  output.

### A song set by a script is gone after CONTINUE (S175)
- **Symptom:** a prototype (the room's script 0 writing the song request per screen) played
  the screen's song on entry and at every scroll — and a save made on that screen CONTINUEd
  to the room's song.
- **Root cause:** CONTINUE re-derives the room's song (`LoadNewBGMIdIntoA` → bank $71 entry
  2) but does NOT run script 0 (entry and scroll do — hooked `ScriptInit`). Same reason
  SOUND_SYSTEM §1 says script `SetBGM` is "transient in custom rooms".
- **Rule:** anything that must hold after a save is loaded belongs in the path CONTINUE runs
  (here the resolver: a `MusicRuleTable` row per screen); test the save → CONTINUE leg of a
  feature, not only entering and walking.

### An attribute pass over a screen the game paints itself undoes it (S177)
- **Symptom (user):** "Visual glitches in library room. Why is monster palette wrong? Why does
  description have part of a tile in it?" — S126 had written "the library … full screens write
  their own attributes" and S168's walk had passed "the library (a full screen)".
- **Root cause (PyBoy, the original's map $12 vs the user's build):** the library DOES paint
  its own attributes (bank $17 entry 10: all 7; entries 6 / 7: palette 4 on the picture) — and
  then pushes its window through bank $77 `ScreenPush`, whose free-colour / page-2 pass re-wrote
  every cell: a font tile ≥ `$80` (the picture too) → palette 7, a tile < `$80` equal to the
  room's tile under it (`$C300`) → the room's attribute. On a full screen that equality is a
  coincidence (one cell: the "s" of "shell" = `$5C` = a page-2 floor tile → VRAM bank 1). S168's
  check looked only at font tiles drawn from bank 1, so a letter in a ROOM slot passed.
- **Fix:** a running type-8 screen pushes tiles only. `tools/walk_library.py` checks EVERY cell's
  attribute of the family list and a monster's page against the original's (7, picture 4).
- **Rule:** before adding a pass that writes attributes (or anything) over the game's screens,
  list who already writes them (`grep` the far calls: `ld hl, $170a` / `$1706`) and compare
  the result with the ORIGINAL ROM cell by cell — "it looks like a room cell" is not a test on
  a screen that has no room cells.

### A reservation is as wide as where the thing can happen — measure where (S177)
- **Symptom (user):** "no free walkable tile left on room GreatLog's tileset … I thought a room
  could have 256 tiles at this point wtf?"
- **Root cause:** S168 r2 kept Grandpa's `$38-$7F` free on EVERY screen of the room — every
  page-1 walkable slot of a $50-split sheet — while his menu can only be open on his own screen
  and closing it reloads the sheet (measured S177: 35 slots written, all back after it). Then
  the import order put a floor cell's every quarter on the walkable side (31 of 42 walkable
  slots held quarters that never decide walking), and 85 slots still held unplaced vocabulary.
  The error advised "release / purge", which alone would not have helped.
- **Fix:** reservations per screen (`services.screen_reservations`), the non-deciding quarters
  on the roomier side, Repack, and an error that counts what holds the side.
- **Rule:** scope a reservation to where the reserving thing is measurably active (a screen,
  a state), and when a budget runs out, report what holds it — the user cannot fix what the
  message does not name.

### `inc` / `dec` clear the flag the compare just set — and `$C500` is not the screen (S177 r2)
- **Symptom:** the first S177 r2 build fixed Grandpa's name but put his letters into the room
  GAP between two windows; the first library-opening fix wiped the dialog box, the next one
  drew the start menu's old party window over the library.
- **Root cause (PyBoy, hooks on the routine's local labels with `register_file`):** `dec h /
  dec h / cp [hl] / inc h / inc h / jr z` — `inc h` sets Z from H, so the compare never
  matched: every cell "differed". And `$C500` is the menu composer's buffer, not a copy of the
  screen: before the library's first push it still held older menus' windows.
- **Fix:** `sub [hl]` (the result stays in A) + `or a` after restoring HL; the opening reads
  the tiles from the BG map itself.
- **Rule:** after a compare, nothing that writes flags (inc / dec / add / and / or …) between
  it and the branch — move the restore before the compare or keep the result in A. Never take
  a RAM buffer for "what is on screen" without measuring it at that moment; read VRAM.
