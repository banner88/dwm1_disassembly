"""validators.py — build-time enforcement of the hard-won rules.

Every rule cites its source (KEY_LESSONS.md entry or owning reference doc).
The class of bug that cost the most sessions — wrong-size entries, missing
terminators, guessed screen bytes, table overshoots, bank overflow found at
runtime — becomes a build ERROR pointing at the offending project.json
field. Warnings surface risky-but-legal authoring.

Returns (errors, warnings): lists of strings. Errors abort the emit.
"""

import os
import re

from editor2.core.place_names import room_ref as _rref, mid_ref as _mref
from . import formats as F
from . import textenc as T
from . import scriptgen as S

# Bank capacity constants: template head sizes measured from the reference
# patched build's game.sym (S53; see PROJECT_COMPILER.md §bank-accounting).
# addr(first generated label) - $4000. Pinned by tools/build_project.py
# --pin-templates after a successful regression build; None = check skipped
# with a warning.
TEMPLATE_SIZE = {
    0x60: 1897,  # addr(SkillScriptPtrTable)-$4000 = $4769 — push-only exits: entry 15 PushExitResolve (+ the wExitPushScan write in VanillaExitResolve, 10 B) and CopyExitListToBuffer's `$FC` rows (28 B); measured from the example game.sym. Prev 1859 = $4743 — S158 (ROADMAP E15, the breeding hints: TextOverride's wHintSay test -> bank $79 entry 12 HintSay, +17 B; measured from the S158 example game.sym). Prev 1842 = $4732 — S157 (ROADMAP E9: TextOverride's head tests wOneOnlySay -> bank $77 entry 22, +17 B; measured from the S157 example game.sym). Prev 1825 = $4721 — S150 (+ entry 14 TextOverride: the dw + 29 B — the S105 nickname redirect moved from ROM0 $00F0 + the forward to the text home bank; measured from the S150 example game.sym). Prev 1794 = $4702 — S140 (ARC CAP3a: + PlaceNum60 55 B (templates/place_number.asm, after the head) and the reader block's CopyExitListToBuffer link rows (+54 B); measured from the S140 example game.sym). Prev 1691 = addr(SkillScriptPtrTable)-$4000 = $469B — S137 (ARC CAP2c: + entry 13 PlaceFwdRender in the head (590 B) and CustomRenderCopy + entries 11-13 in the reader block (1,101 B); measured from the S137 example game.sym). Prev 1515 = $45EB — S136 (ARC CAP2b: the forwarding head 571 B = self-ID + 13 entries + PlaceOf / PlaceGo / the 8 forwarders + the globals, then bank $60's place reader block 944 B; measured from the S136 example game.sym). Prev 1306 = addr(CustomScriptMasterTable) $451A — S127 (CustomDrawTiles: op $24 $FFxx = a compiler command -> bank $77 entry 10, 13 B). Prev 1293 S123 r2 ($450D: + entry 12 CustomDescentFeel, 20 B). Prev 1273 S123 ($44F9 in the S123 example game.sym: + entry 11 NpcColourDraw, NpcColourRecord, the $A2 colour prefix — 203 B over S122's real $42E = 1070; the 678 below was never re-measured after S119's entries 9/10 + patch readers, so the pre-build check under-counted bank $60 by 392 B — DOC_AUDIT S123). Prev 678 S117 (558 + CustomReadInteract's vanilla VanillaNPCExtTable branch + CopyNPCListToBuffer with the $A0/$A1 condition prefixes; measured from the S117 game.sym). Prev 558 S105 reference game.sym (549 + CustomScriptRead's SKILL_SCRIPT_TYPE branch, 9 B). Prev 549 S101 reference game.sym (492 S97 + CustomMonsterCast + its call at the head of CustomStateRules). Prev: S97 reference game.sym (383 S94b -> 492 S97: entry-8 dw + CustomStateRules + the CustomReadStep call)
                 # (283 S53 -> 348 S70 -> 358 S70v3 (+2x5B wCustomY7Cmp arming): entry-7 dw + VanillaExitResolve +
                 # factored CopyExitListToBuffer in the template head; 383 S94: VanillaExitResolve rows keyed
                 # by (mapID, screen) — `db mapID, screen` with $FF = any screen)
    0x71: 1367,   # addr(Custom26DDTable)-$4000 = $4557, S175 (ROADMAP P3.3o: CustomRoomBGMResolve asks the SCREEN's own song first — MusicRulePick with kind MUSIC_RULE_SCREEN + wScreenIndex, +12 B; measured from the S175 example game.sym). Prev 1355 = $454B, S147 (ARC CAP5: entry 6 CustomBGMStart = a 5-byte forwarder to bank $74 SongStart, was the 26-byte CustomBGMChanTable loop; measured from the S147 example game.sym). Prev 1380 = $4564, S140 (ARC CAP3a: PlaceNum71, RoomSongByte71 / RoomKey71 / RoomFlagsPtr, word-keyed MusicRulePick, BossRegionEnter / BossRegionOf / BossRegion71, region bytes in the gate-insert / hub rows; measured from the S140 example game.sym). Prev 1150 = addr(Custom26DDTable)-$4000 = $447E, S138 (ARC CAP2e: CopyCustomRoomRecord's StalePlace bound, entry 10 ContinueCheck + StalePlace, HubWarp's HUB_CONTINUE branch; the two `cp $80` music guards gone; measured from the S138 example game.sym). Prev 1070 = $442E, S129 (+ MusicRulePick / TermsHold71 and the room / gate rule calls in CustomRoomBGMResolve, 119 B; measured from the S129 example game.sym). Prev 951 = $43B7, S127 (+ GATE_ANY in CustomGateInsert + ScaledChance reading E, 43 B). Prev 908 S126 (+ CustomAnimSource's screen-effect pause + AnimPauseTypes, 43 B; measured $438C). Prev 865 S125 (+ entry 9 dw + HubWarp, 138 B; measured from the S125 example game.sym $4361). Prev 727 S121 (+ entry 8 dw + TextSpriteMode, 39 B; measured from the S121 example game.sym $42D7). Prev 688 S116 (444 S102 + entries 6/7 dw + CustomRoomBGMResolve gate songs + CustomBGMStart + BattleBGMResolve; measured from the S116 example game.sym). Prev 444 S102 (440 S101 + CustomAnimSource's far call to bank $6C entry 0, 4 B; measured from the S102 reference game.sym). Prev 440 S101 (395 S100 + CustomRoomBGMResolve .gatePath: the custom boss song on the floor before the boss). Prev 395 S100 (164 S99 + entries 4/5 dw + CustomGateInsert + CustomRoomFlags + entry-1 follow-gate test; measured from the S100 reference game.sym). Prev 164 S99 (142 S64 + entry-3 dw + CustomAnimSource 20 B; measured from the S99 reference game.sym). Prev 142 S64 (S55 116 + entry-2 dw + CustomRoomBGMResolve; measured from the S64 reference game.sym)
    0x6C: 378,    # addr(RegionTable6C)-$4000 = $417A, S168 (ROADMAP P3.3g: TileAnimCopy's destination VRAM bank — bit 0 of the word -> wTileAnimDstVBK, VBK 0 again before ei; +14 B; measured from the S168 example game.sym). Prev 364 = $416C, S140 (ARC CAP3a: + PlaceNum6C 55 B after the player; the region tables are the first generated bytes; measured from the S140 example game.sym). Prev 307 = addr(TileAnimDirectory)-$4000 = $4133, S139 (ARC CAP2d: the forwarder CustomTileAnimate 31 B — TileAnimDirectory lookup, local jump or rst $10 — then the player block templates/tileanim_player.asm 273 B; measured from the S139 example game.sym). Prev 285 = addr(TileAnimRoomTable)-$4000, S102 (bank self-ID + entry table + CustomTileAnimate / TileAnimRestart / TileAnimCopy; measured from the S102 reference game.sym)
    0x6F: 391,    # addr(CustomAnimFrameTable)-$4000, S112 (bank self-ID + 4-entry table + CustomAnimTick / Init / Load / Step + CustomAnimNone; measured from the S112 game.sym)
    0x76: 580,    # addr(RegionTable76)-$4000 = $4244, S149 (ARC CAP5: 16-bit list numbers — the room target dw, floor runs [db, dw], the project index + LISTS_HERE / ListBankTable far copy to a battle bank's entry 1; measured from the S149 example game.sym). Prev 530 = $4212, S140 (ARC CAP3a: + PlaceNum76 55 B, EncResolve by place number, GateBossWin's region test; measured from the S140 example game.sym). Prev 460 = addr(EncRoomTable)-$4000, S122 (GateBossWin row x6 + the WinTail jump, +RunWinTail; measured from the S122 game.sym $41CC). Prev 358 S117 (+2 entry-2 dw, +60 GateBossWin; measured from the S117 game.sym). Prev 296 S115 (+2 entry-1 dw, +17 EncVanillaNumber new-gate source, +36 NewGateRowCopy; measured from the S115 game.sym). Prev 241 S114 (bank self-ID + entry table + EncResolve / EncPickVariant / EncFloorRun / EncVanillaNumber)
    0x77: 3320,   # addr(ShopPtrTable)-$4000 = $4CF8: S177 r2 (entry 35 LibraryOpenAttrs + PushRunIsMenu + the push's run reset, +225 B; measured from the S177 r2 example game.sym). Before: 3095 = $4C17, S177 (ScreenPush: the Library (op $04 type 8) pushes tiles only — `cp $08 / jr nz / ld b, $00 / jr .keep`, +8 B; measured from the S177 example game.sym). Prev 3087 = $4C0F: S172 r2 (the gate pickup icons: $4001 rows 28-32 FoodIcon0-4, entries 33 FoodIconsLoad / 34 FoodIconDraw; +165 B; measured from the S172 r2 example game.sym). Prev 2922 = $4B6A: S172 (gamedata.foods: NpcDrawPlain's call of NpcStaticFrame77 + the routine, the $4001 rows 23-27 FoodSheet0-4; +33 B; measured from the S172 example game.sym). Prev 2889 = $4B49: S168 (ROADMAP P3.3g, page 2: PushAttrActive answers $80 in a page-2 room, ScreenPush's PushRowBoth — attribute + tile per cell — and PushCellAttr split out of PushRowAttrs; +104 B; measured from the S168 example game.sym). Prev 2785 = $4AE1: S160 (ROADMAP E13, the reclaimed skill ids: BattleItemProbe / BattleItemPick refuse the 14 field-only items by their base — ReclaimedSkill77, +44 B; measured from the S160 example game.sym). Prev 2741 = $4AB5: S158 (ROADMAP E15, the breeding hints: StoryCommand kind 8 hint [sub, arg] -> bank $79 entry 10 HintCommand, +11 B; measured from the S158 example game.sym). Prev 2730 = $4AAA: S157 (ROADMAP E9, one-only items: ShopDropHeld77, StoryCommand give_item's test, entries 19-22 GiveOne / BagFullCheck / BuyQtyMax / OneOnlySay + IsOneOnly77 / ItemHeld77 / OneOnlyHeld77 / ScriptWord77 / NextGive77; measured from the S157 example game.sym). Prev 2241 = $48C1: S154 (the memorial: + StoryCommand kind 7 memorial (far call to bank $79 entry 9) and BreedClose's tail `call WaitDMATransfer / jp MemorialRedraw77` — 12 B; measured from the S154 example game.sym). Prev 2229 = $48B5: S153 (ROADMAP E5: + StoryCommand kinds 5 story_point (far call to bank $79 entry 5) / 6 credits_after (wCreditsAfter) — 29 B; measured from the S153 example game.sym). Prev 2200 = $4898: S152 (ROADMAP E3 a2: + StoryCommand kind 4 name_given — the naming screen's name onto the newest monster — and two jr -> jp; measured from the S152 opening demo game.sym). Prev 2074 = $481A: S151 (ROADMAP E9: + entries 16-18 ItemRecordCopy / BattleItemProbe / BattleItemPick + BattleSkillOf, 107 B; measured from the S151 example game.sym). Prev 1967 = $47AF: S141 r3 (+ entries 12-15 NpcSheetLoad0B / NpcSheetLoad06 / NpcDrawPlain / NpcDrawMonster + NpcSheetToBank1, 179 B: a custom room's NPC sheets 3-5 in VRAM bank 1; measured from the S141 demo game.sym). Prev 1788 = $46FC: S129 (+ entry 11 StoryCheck + the 12 kinds, TermsHold / TermOne / BagCount / MonCount / MonMatch, StoryCommand, ShopSetPick, 678 B; measured from the S129 example game.sym). Prev 1110 = $4456: S127 r3 (+3: BreedClose calls ShopBoxBottom). S127 = 1107 ($4453) (+ entries 7-10 BreedClose / BreedSlotEID / PartyAvgLevel / ScriptCommand + BreedRoll, 419 B). Prev 688 = $42B0: S126 r2 (+4: $FFD4 := $80 at the service close); S126 = 684 (+ entries 3-6 SayText / SetPairs / ScanPairs, ServiceClose*, ServiceOpenTiles, ScreenPush full-screen + room-tile rules, 246 B). Prev 438 = $41B6: S117b (+ entry 2 ScreenPush / PushRowAttrs, ShopClose -> ShopBoxBottom; was 93 S117; measured from the S117b game.sym)
    0x74: 445,    # S147 (ARC CAP5): addr(SongDirectory)-$4000 = $41BD (self-ID + entry word + the 95 dummy records SongRecords $4003 + SongSilent + SongStart; measured from the S147 example game.sym)
    0x6B: 129,    # addr(RowBankTable)-$4000 = $4081, S162 (+ entry 2 EnemyHoldsOf — holds back group spells; measured from the S162 example game.sym). Prev 100 = $4064, S149 (ARC CAP5: + entry 1 EnemyGenderOf, RowIndexOf, CopyEnemyRowExt's far path to a battle bank; measured from the S149 example game.sym). Prev 53 = addr(ProjectEnemyRows)-$4000, S101 (bank self-ID + entry table + CopyEnemyRowExt; measured from the S101 reference game.sym)
}
# S136 (ROADMAP ARC CAP2b): a PLACE BANK's fixed part = self-ID byte + the reader
# block (templates/place_readers.asm) = addr(PlaceRoomTable_P<bank>) - $4000.
# S139 (ROADMAP ARC CAP2d): an ANIMATION BANK's fixed part = self-ID + the entry
# word + the player block (templates/tileanim_player.asm) =
# addr(TileAnimRoomTable_A<bank>) - $4000 (+ tileanim.ALIGN_PAD for the frames).
ANIM_TEMPLATE_SIZE = 290   # S168: + 14 B (the page-2 destination bank, tileanim_player.asm). S139: 276 = 1 + 2 + the player $4022-$4132 of bank $6C (273 B) in the S139 example game.sym
PLACE_TEMPLATE_SIZE = 1184   # 1 + the reader block $42CA-$4768 of bank $60 (1,183 B; CopyExitListToBuffer's `$FC` push-only rows, +28). Prev 1156 S140: 1 + the reader block $427F-$4701 of bank $60 (1,155 B; CopyExitListToBuffer's `$FD <region>` link rows, +54). S137 1102: 1 + the reader block $424E-$469A of bank $60 (1,101 B; + CustomRenderCopy, entries 11-13). Prev 945 S136 (944 B)
BANK_SIZE = 0x4000


_CHARMAP_KEYS = None


def _string_bytes(text):
    """Bytes rgbasm emits for a quoted string: the global charmap
    (disassembly/charmap.asm) matched longest-first — ".." is ONE byte ($61),
    so "medals..." is 8 bytes, not 9 (S136: the place planner's count was 2 B
    over a bank holding two such texts); a character the charmap lacks = 1 byte."""
    global _CHARMAP_KEYS
    if _CHARMAP_KEYS is None:
        keys = set()
        path = os.path.join(os.path.dirname(__file__), '..', '..', 'disassembly', 'charmap.asm')
        try:
            for line in open(path):
                m = re.match(r'\s*charmap\s+"((?:[^"\\]|\\.)*)"', line)
                if m and len(m.group(1)) > 1:
                    keys.add(m.group(1))
        except OSError:
            pass
        _CHARMAP_KEYS = sorted(keys, key=len, reverse=True)
    n, i = 0, 0
    while i < len(text):
        for k in _CHARMAP_KEYS:
            if text.startswith(k, i):
                i += len(k)
                break
        else:
            i += 1
        n += 1
    return n


def _payload_bytes(asm_text):
    """Exact byte size of generated db/dw/ds lines (quote-aware)."""
    total = 0
    for raw in asm_text.splitlines():
        line = raw.strip()
        if line.startswith('db ') or line.startswith('dw '):
            kind = line[:2]
            body = line[3:]
            if '"' not in body:
                # S142 (ARC CAP4a): the fast path — no string, so the first ';'
                # starts the comment (the same count as the loop below; the
                # space meter measures ~1 MB of generated text at 300 places)
                n = sum(1 for t in body.split(';', 1)[0].split(',') if t.strip())
                total += n if kind == 'db' else 2 * n
                continue
            # strip trailing comment outside quotes
            toks, cur, inq = [], '', False
            for ch in body:
                if ch == '"':
                    inq = not inq
                    cur += ch
                elif ch == ';' and not inq:
                    break
                elif ch == ',' and not inq:
                    toks.append(cur.strip())
                    cur = ''
                else:
                    cur += ch
            if cur.strip():
                toks.append(cur.strip())
            for t in toks:
                if not t:
                    continue
                if t.startswith('"') and t.endswith('"'):
                    total += _string_bytes(t[1:-1])
                else:
                    total += 1 if kind == 'db' else 2
        elif line.startswith('ds '):
            arg = line[3:].split(';')[0].split(',')[0].strip()
            total += F.val(arg)
    return total


def validate(prj, generated=None):
    """generated=None → content checks (run BEFORE emit so schema errors
    are reported as validation, not emitter crashes); generated={target:
    text} → bank-accounting checks only (needs the emitted text)."""
    errors, warnings = [], []
    if generated is not None:
        _validate_accounting(prj, generated, errors, warnings)
        return errors, warnings
    warnings += list(prj.warnings)
    if getattr(prj, 'cutscene_error', None):            # S119b: recorded by Project()
        errors.append(prj.cutscene_error)
    from . import milly as _MH                          # S121: the Milly hook
    _e, _w = _MH.validate(prj)
    errors += [e for e in _e if e != getattr(prj, 'cutscene_error', None)]
    warnings += _w
    from . import newgame as _NG                        # S152: the new game's start
    _e, _w = _NG.validate(prj)
    errors += [e for e in _e if e != getattr(prj, 'cutscene_error', None)]
    warnings += _w
    from . import ending as _EN                         # S153: the title screen + the credits
    _e, _w = _EN.validate(prj)
    errors += _e
    warnings += _w
    from . import memorial as _MM                       # S154: the memorial statues
    _e, _w = _MM.problems(prj)
    errors += _e
    warnings += _w
    from . import hints as _HT                          # S158: the breeding hints
    _e, _w = _HT.problems(prj)
    errors += _e
    warnings += _w
    from . import jumps as _JU                          # S175: jumping points
    from . import screen_music as _SMU                  # S175: a screen's own song
    _e, _w = _SMU.problems(prj)
    errors += _e
    warnings += _w
    _e, _w = _JU.problems(prj)
    errors += _e
    warnings += _w
    from . import podium as _PD                         # S177: a spot that talks for an NPC
    _e, _w = _PD.problems(prj)
    errors += _e
    warnings += _w
    from . import page2 as _P2                          # S168: page 2 (VRAM bank 1 tiles)
    _e, _w = _P2.problems(prj)
    errors += _e
    warnings += _w
    from . import services as _SV                       # S126: service NPCs + medal rewards
    _e, _w = _SV.validate(prj)
    errors += _e
    warnings += _w
    from . import breeders as _BR                       # S127: breeding NPCs + pools
    _e, _w = _BR.validate(prj)
    errors += _e
    warnings += _w
    # S129 (ROADMAP P3.14b / c): story checks, quests
    for _attr in ('check_error', 'story_error'):
        if getattr(prj, _attr, None):
            errors.append(prj.__dict__[_attr])
    try:
        _recs = prj.story_check_records()
    except Exception as ex:                             # noqa: BLE001
        errors.append(str(ex))
        _recs = []
    from . import story as _ST
    try:
        _ms = _ST.milestones(prj.custom)
        for _f, _n in _ms:
            prj.resolve_flag_write(_f, f"custom.story milestone {_n!r}")
    except Exception as ex:                             # noqa: BLE001
        errors.append(str(ex))
    from . import your_arena as _YA                     # S128: your arena (custom.arena)
    if getattr(prj, 'arena_error', None):
        errors.append(prj.arena_error)
    else:
        try:
            warnings += _YA.validate(prj)
        except _YA.ArenaRoomError as ex:
            errors.append(str(ex))
    rooms = [r for r in prj.rooms if not r.get('placeholder')]
    # S125 (ROADMAP P3.14d): the hub — arrival scenes that can never play, and a
    # loss arrival that does not heal (the party would stand there at 0 HP)
    try:
        hub_rules = prj.hub_rules()
    except Exception:                                  # noqa: BLE001 (reported by lowering)
        hub_rules = []
    hub_screens = {}
    for ru in hub_rules:
        if not ru['castle']:
            hub_screens.setdefault(ru['room_id'], set()).add(ru['screen'])
    from . import cutscene_build as _CB
    for r in rooms:
        for sc in r.get('cutscenes') or []:
            arr = (sc.get('trigger') or {}).get('arrival')
            if not arr or sc.get('disabled'):
                continue
            nm = f"room {_rref(r)} cutscene {sc.get('name') or sc.get('id')!r}"
            if r.get('id') not in hub_screens:
                warnings.append(f"{nm}: an arrival scene, but no hub rule sends the player "
                                "to this room (custom.hub) — it never plays")
                continue
            if int(sc.get('screen', 0)) not in hub_screens[r.get('id')]:
                warnings.append(f"{nm}: on screen {sc.get('screen', 0)}, but the hub rules "
                                f"land on screen(s) {sorted(hub_screens[r.get('id')])} — it "
                                "never plays")
            loss = [a for a in arr if a in ('lost', 'wiped', 'final_lost')]
            if loss and not any(_CB.step_kind(st) == 'heal'
                                for _p, st in _CB.walk_steps(sc.get('steps') or [])):
                warnings.append(f"{nm}: plays after {', '.join(loss)} but has no Heal step — "
                                "the party arrives with no HP (the Castle's priest heals; "
                                "add a Heal step)")
    # S118c: a screen that follows the game's own room state names one of the
    # ORIGINAL rooms' step counters ($D92A-$D99A, ROOM_DATA_FORMAT)
    for r in rooms:
        for k, scr in (r.get('screens') or {}).items():
            sc = scr.get('step_counter') if isinstance(scr, dict) else None
            if isinstance(sc, dict) and sc.get('vanilla') is not None:
                try:
                    a = F.val(sc['vanilla'])
                except Exception:                      # noqa: BLE001
                    a = -1
                if not 0xD92A <= a <= 0xD99A:
                    errors.append(f"room {_rref(r)} screen {k}: step_counter.vanilla "
                                  f"{sc['vanilla']} is not one of the game's room-state "
                                  "counters ($D92A-$D99A)")
                elif r.get('state_rules'):
                    warnings.append(f"room {_rref(r)} screen {k}: has state rules, so it "
                                    "keeps its own room-state counter (it does not follow "
                                    "the game's)")

    # ---------------------------------------------------------- gamedata
    # S103 (P3.9, PROJECT_COMPILER §2.20): Layer A-lite overrides. Any schema
    # / range / coherence error stops the build here; warnings are the
    # coherence notes (Sets 1-3) and the soft checks.
    from . import gamedata as GD
    from . import species as SP
    try:
        gd = prj.gamedata()
    except (GD.GamedataError, SP.SpeciesError) as e:
        errors.append(str(e))
    else:
        warnings += [w for w in gd.warnings if w not in warnings]
        # S105 (P3.9b, PROJECT_COMPILER §2.21): custom.species — the art files
        # are read and decoded here, so a bad stream is a validation error.
        try:
            SP.resolve(prj)
        except SP.SpeciesError as e:
            errors.append(str(e))
        # S107 (P3.10 part 2a, PROJECT_COMPILER §2.23): gamedata.art — art
        # files decoded, species 0-214 only (Iron Rule 8), the art banks' room
        from . import art as ART
        try:
            ART.place(prj)
        except ART.ArtError as e:
            errors.append(str(e))
        else:
            # S107 2b: walking layouts a follower bank lacks are copied into
            # its free tail — refused here (not at emit) when they do not fit
            from . import walk_layouts as WL
            try:
                WL.copies(WL.needed(prj), getattr(prj, 'repo_root', None))
            except (WL.LayoutError, SP.SpeciesError) as e:
                errors.append(str(e))
        # S108 (P3.10 part 3, PROJECT_COMPILER §2.24): gamedata.monster_text —
        # names / nicknames / descriptions encode and fit
        from . import monster_text as MT
        try:
            MT.check(prj)
        except (MT.MonsterTextError, SP.SpeciesError) as e:
            errors.append(str(e))
        # S150 (ROADMAP P3.6, PROJECT_COMPILER §2.58): gamedata.text — the game's
        # own texts, edited: each encodes (textmark), names fit their field
        from . import gametext as GT
        _e, _w = GT.check(prj)
        errors += _e
        warnings += [w for w in _w if w not in warnings]
        # S109 (P3.10b, PROJECT_COMPILER §2.25): gamedata.arena — fees, masters,
        # team sizes; every fighting team member must be a drawable monster
        from . import arena as AR
        try:
            warnings += [w for w in AR.check(prj) if w not in warnings]
        except AR.ArenaError as e:
            errors.append(str(e))
        # S117 (P3.13c, PROJECT_COMPILER §2.32): gamedata.items prices,
        # gamedata.shops (the vanilla lists), custom.shops
        from . import shops as SH
        # S151 (ROADMAP E9, PROJECT_COMPILER §2.59): gamedata.items (every field of the
        # game's items) + custom.items (the project's new items 44-127)
        from . import items as IT
        _e, _w = IT.check(prj)
        errors += _e
        warnings += [w for w in _w if w not in warnings]
        # S172 (PROJECT_COMPILER §2.78): gamedata.foods — the foods instead of the meats
        from . import foods as FD
        _fe, _fw = FD.check(prj)
        errors += _fe
        warnings += [w for w in _fw if w not in warnings]
        try:
            if not _e:
                SH.check(prj)
        except SH.ShopError as e:
            errors.append(str(e))
        # S110 (P3.11, PROJECT_COMPILER §2.26): gamedata.skills names /
        # descriptions / looks_like — encode, fit, and only same-side looks
        from . import skills as SK
        try:
            warnings += [w for w in SK.check(prj) if w not in warnings]
        except SK.SkillError as e:
            errors.append(str(e))
        # S111 (P3.11c/d, PROJECT_COMPILER §2.27): the custom skills (built-in
        # $DE-$EE + new $EF-$FE since S155) and the stock skills' element override
        from . import custom_skills as CS
        try:
            warnings += [w for w in CS.check(prj) if w not in warnings]
        except (CS.CustomSkillError, MT.MonsterTextError) as e:
            errors.append(str(e))
        # S112 (P3.11e, PROJECT_COMPILER §2.28): custom.animations (mashups of
        # stock frames) + gamedata.skills.<id>.presentation
        from . import battle_anims as BA
        try:
            warnings += [w for w in BA.check(prj) if w not in warnings]
        except BA.AnimError as e:
            errors.append(str(e))
        # S114 (P3.13a, PROJECT_COMPILER §2.30): the project's own encounter
        # lists, the rooms' lists / variants / rates, the gates' plans
        from . import encounters as EN
        try:
            warnings += [w for w in EN.check(prj) if w not in warnings]
        except EN.EncounterError as e:
            errors.append(str(e))
        # S105 G3: up to 19 new species can land in ONE family's encyclopedia
        # tab — its 32-member cap is checked here, not only when bank $12 is
        # emitted (which used to surface as an exception)
        try:
            GD.emit_library_grouping(gd)
        except GD.GamedataError as e:
            errors.append(str(e))

    # ------------------------------------------------------------- music
    # M3b (S64) / S116: resolve custom.music up front so schema/reference errors
    # surface as validation. Capacity (S147: 95 songs — one id each, $9E-$FC —, a
    # song within one bank, 1-6 channels per song, gates 0-95) is enforced by
    # music.plan; the song banks past $75 come out of the 4 MB ROM's banks $80+.
    if prj.custom.get('music') or any(r.get('music') for r in prj.rooms):
        try:
            P = prj.music_plan()
        except Exception as e:
            errors.append(f"custom.music: {e}")
        else:
            warnings += [w for w in P.warnings if w not in warnings]
            gates = set((prj.gate_configs() or {}).keys()) if hasattr(prj, 'gate_configs') else set()
            for key in ((prj.custom.get('music') or {}).get('gates') or {}):
                g = F.val(key)
                if gates and g not in gates:
                    errors.append(f"custom.music.gates: gate {g} is not defined "
                                  "(a vanilla gate 0-31 or a project new gate)")

    # ------------------------------------------------------------- master
    # KEY_LESSONS S53 finding: CustomScriptRead indexes the master table by
    # (wScriptMapType-$6B) on the bank-$06 scroll path (raw wMapID). A table
    # narrower than the room count overshoots for high rooms when they
    # scroll. Default = full width; compat list reproduces the legacy
    # 3-entry layout for byte-identity and is flagged.
    compat = (prj.build.get('compat') or {}).get('master_table_rooms')
    if compat:
        cov = {F.val(m) for m in compat}
        exposed = [F.hexb(F.val(r['mapID'])) for r in prj.rooms
                   if F.val(r['mapID']) not in cov]
        if exposed:
            errors.append(
                "build.compat.master_table_rooms reproduces the LEGACY "
                f"narrow master table but rooms {', '.join(exposed)} are not "
                "covered — since S70 the bank $01 initial-entry revert routes "
                "EVERY custom room's FIRST ENTRY through CustomScriptRead, so "
                "an uncovered room overshoots the table at entry (not merely "
                "on scroll as pre-S70). Remove the compat key (full-width "
                "table) or cover every room.")
        else:
            warnings.append(
                "build.compat.master_table_rooms covers all rooms — the "
                "compat table is then byte-identical to the default "
                "full-width table; the key is legacy-only (S70)")
        order = [F.val(m) for m in compat]
        if order != sorted(order) or order[0] != 0x6B or \
                order != list(range(0x6B, 0x6B + len(order))):
            errors.append(
                "build.compat.master_table_rooms must be dense ascending "
                "from $6B (the table is indexed wScriptMapType-$6B)")

    # ------------------------------------------------- room animation (S99)
    # custom.rooms[].animation -> CustomAnimSrcTable (bank $71 entry 3; the
    # bank-$01 PerRoomVRAMDispatch rewrite). ROOM_DATA_FORMAT "Animated tiles".
    for r in rooms:
        rid = _rref(r)
        try:
            _v, kind, _why = F.anim_source(r)
        except ValueError as e:
            errors.append(f"room {rid}: {e}")
            continue
        if kind == 'legacy':
            warnings.append(
                f"room {rid}: no `animation` set — it runs Castle's handler "
                "(the pre-S99 behaviour: tiles 77-78 roll). Set 'none', "
                "'source' or a vanilla map id (the editor migrates on open)")

    # ---------------------------------------- own tile animations (S102)
    # custom.rooms[].tile_anims -> bank $6C (PROJECT_COMPILER §2.19).
    from . import tileanim as TA
    from . import animation as A
    for r in rooms:
        items = r.get('tile_anims') or []
        if not items:
            continue
        rid = _rref(r)
        try:
            sheet = prj.room_sheet(r)
        except Exception as e:
            errors.append(f"room {rid}: tile_anims: tileset unreadable ({e})")
            continue
        errs = TA.problems(r, items, sheet or bytes(2048), A.room_slots(r))
        errors += [f"room {rid}: {e}" for e in errs]
        if not errs and TA.load(items)['pct'] > 100:
            warnings.append(f"room {rid}: animated tiles — {TA.load_words(items)}")
    # S139 (ARC CAP2d): where every room's animations live — a room bigger than
    # one bank, or the ROM full, is an error here (not an emitter crash)
    if not errors and any(r.get('tile_anims') for r in rooms):
        try:
            TA.plan(prj)
        except Exception as ex:                      # noqa: BLE001
            errors.append(str(ex))

    # ------------------------------------------ gate insertion (S100, P3.7b)
    _validate_gates(prj, rooms, errors, warnings)
    _validate_worlds(prj, rooms, errors, warnings)      # S123 (ROADMAP NG3)
    # S124 (ROADMAP P3.14a): a named flag on a number the original game uses
    from .project import GAME_SHARED_FLAGS
    for nm, idx in sorted(prj.flag_map().items()):
        if idx in GAME_SHARED_FLAGS:
            warnings.append(
                f"flag {nm!r} is ${idx:04X}, which {GAME_SHARED_FLAGS[idx]} also uses — "
                "Progression & Flags → Renumber gives it a free number (S124)")

    # ------------------------------------------------- per-room structure
    for r in rooms:
        rid = _rref(r)
        mid = F.val(r['mapID'])
        screens = prj.room_screens(r)
        if not screens:
            errors.append(f"room {rid}: no screens")
            continue

        # scripts: index 0 reserved for room entry (KEY_LESSONS S2 "Script
        # index 0 = room entry script"); NPC ids reference 1+.
        table = dict(prj.room_script_table(r))
        if table and 0 not in table:
            errors.append(f"room {rid}: script table has entries but no "
                          "index 0 (room-entry) — index 0 is RESERVED and "
                          "runs on every scroll/reload (KEY_LESSONS S2)")
        for idx, sid in table.items():
            try:
                prj.script(sid)
            except Exception as e:
                errors.append(f"room {rid}: script[{idx}]: {e}")

        # S97 state rules (ROADMAP P3.5a): resolvable flags, states that
        # exist, and a warning for flags outside the save image.
        if r.get('state_rules') and not r.get('placeholder'):
            try:
                resolved = prj.state_rules(r)
            except Exception as e:
                errors.append(str(e))
                resolved = []
            from .project import flag_persistent
            seen = set()
            for k, lst in resolved:
                for st, terms in lst:
                    for idx, _clr in terms:
                        if not flag_persistent(idx) and idx not in seen:
                            seen.add(idx)
                            warnings.append(
                                f"room {rid}: state rule tests flag "
                                f"{F.hexw(idx)} — $0278+ is not in the save "
                                "image, so the state resets on reload "
                                "(EVENT_FLAGS.md)")

        # $26DD record: required for EVERY non-placeholder room (S94 — rows
        # $6B-$6F are the compiler-owned ROM0 region, $70+ the bank $71
        # Custom26DDTable; PROJECT_STATE keystone S42 + S94).
        if not r.get('record'):
            errors.append(f"room {rid} requires a "
                          "'record' (tileset/dims/collision threshold — "
                          "ROM0 rows $6B-$6F or Custom26DDTable $70+)")
        rec = r.get('record')
        if rec:
            w, h = F.val(rec['width_px']), F.val(rec['height_px'])
            if w % 160 or h % 128:
                errors.append(f"room {rid}: record dims {w}x{h} not multiples"
                              " of 160x128 (ROOM_DATA_FORMAT: width=cols*160,"
                              " height=rows*128; KEY_LESSONS S10 movement "
                              "clamp)")
            cols, rows_n = w // 160, h // 128
            need_rows = max(i // 4 for i in screens) + 1
            need_cols = max(i % 4 for i in screens) + 1
            if rows_n < need_rows or cols < need_cols:
                # S96: a WARNING, not an error — vanilla rooms do this on
                # purpose (Labyrinth $42, the Forest Mazes $53/$61-$63: record
                # 1x1, extra screens entered only through an exit's
                # screen_byte, like the GreatTree floors — KEY_LESSONS S92).
                # A screen outside the record cannot be SCROLLED to.
                outside = sorted(i for i in screens
                                 if i // 4 >= rows_n or i % 4 >= cols)
                warnings.append(
                    f"room {rid}: screens {outside} lie outside the record's "
                    f"{cols}x{rows_n} scroll area — reachable only through an "
                    "exit/redirect naming them (screen_byte), never by "
                    "walking off an edge (KEY_LESSONS S10/S92)")
            if cols > 4 or rows_n > 4:
                errors.append(f"room {rid}: record {cols}x{rows_n} exceeds the "
                              "engine's 4x4 scroll grid (ROOM_DATA_FORMAT)")

        single_width = True
        if rec:
            single_width = F.val(rec['width_px']) <= 160

        for i, s in screens.items():
            if not (0 <= i <= 15):
                errors.append(f"room {rid} screen {i}: index outside the "
                              "4x4 grid (ROOM_DATA_FORMAT: row*4+col, "
                              "engine ceiling 16 — capacities.json)")
            lay = s.get('layout')
            if not lay:
                errors.append(f"room {rid} screen {i}: missing layout")
                continue
            # S92 states[] ([G-G] backend half): validate EVERY step entry.
            states = prj.screen_states(s)
            if s.get('states') and (s.get('npcs') or s.get('exits')):
                errors.append(
                    f"room {rid} screen {i}: has BOTH 'states' and top-level "
                    "npcs/exits — with states, all content lives inside the "
                    "state items (top-level layout is the inheritable "
                    "default)")
            if len(states) > 16:
                warnings.append(
                    f"room {rid} screen {i}: {len(states)} states — the "
                    "engine indexes counter*6 with NO clamp (CustomPtrChase); "
                    "keep the counter in range via the entry script")
            for v, st in enumerate(states):
                _validate_state(prj, r, rid, i, v, st, len(states),
                                errors, warnings)
            # S98: no "spawn entry" requirement any more — the $8F "spawn"
            # is an EXAMINE SPOT (PyBoy-measured); arrival always comes from
            # the source exit / warp (KEY_LESSONS S4). A map_transition warp
            # lands on its own pixel coords (PyBoy S98, no $8F in the room).

    _validate_layouts_tilesets(prj, errors, warnings)

    # ------------------------------ progression enemies (S70 E2; S101 bank $6B)
    from .project import PROJECT_EID_BASE, PROJECT_EID_CAP, REDIRECT_ROWS_MAX
    ens = prj.progression.get('enemies', []) if hasattr(prj, 'progression') \
        else []
    eids = sorted(e['_eid'] for e in ens)
    if eids:
        if eids != list(range(PROJECT_EID_BASE, PROJECT_EID_BASE + len(eids))):
            errors.append(
                f"progression.enemies: EIDs must be dense from "
                f"{PROJECT_EID_BASE} (bank $6B row = EID-{PROJECT_EID_BASE}; a gap "
                "would misaddress every later row)")
        if len(eids) > PROJECT_EID_CAP:
            errors.append(
                f"progression.enemies: {len(eids)} rows — at most "
                f"{PROJECT_EID_CAP:,} (EIDs {PROJECT_EID_BASE}-"
                f"{PROJECT_EID_BASE + PROJECT_EID_CAP - 1}; $0F00+ are the random "
                "breeders' slots — S149, editor2/core/battles.py)")
    try:
        reds = prj.enemy_redirects()
    except Exception as ex:                              # noqa: BLE001
        errors.append(str(ex))
        reds = []
    if len(reds) > REDIRECT_ROWS_MAX:
        errors.append(f"progression.enemies: {len(reds)} join_as rows exceed the "
                      f"bank $14 redirect capacity ({REDIRECT_ROWS_MAX})")
    known = {e['_eid'] for e in ens}
    for fight, join, name in reds:
        if join >= PROJECT_EID_BASE and join not in known:
            errors.append(f"progression.enemies: {name} — join EID {join} is not "
                          "a row of this project")
    for e in ens:
        eid = e['_eid']
        ctx = f"progression.enemies[{e.get('id')}]"
        unknown = set(e) - {'id', 'eid', 'species', 'level', 'exp', 'joinability',
                            'hp', 'mp', 'atk', 'def', 'agl', 'int', 'ai_weights',
                            'skills', 'join_as', 'name', 'comment', '_eid', 'gender',
                            'holds_group_spells'}
        if unknown:
            errors.append(f"{ctx}: unknown keys {sorted(unknown)}")
        if not isinstance(e.get('holds_group_spells', False), bool):
            errors.append(f"{ctx}: holds_group_spells {e.get('holds_group_spells')!r} — true "
                          "or false (S162: a group spell becomes Attack when another enemy "
                          "acted before it in the round)")
        if e.get('gender', 'rolled') not in ('rolled', 'male', 'female'):
            errors.append(f"{ctx}: gender {e.get('gender')!r} — 'rolled' (by the "
                          "species' female ratio, the default), 'male' or 'female' (S149)")
        sp = F.val(e.get('species', -1))
        if not (0 <= sp <= 220 or sp in prj.new_species_ids()):
            errors.append(f"{ctx}: species {sp} — a vanilla species 0-220 or one "
                          "of this project's custom.species (S105)")
        if not (1 <= F.val(e.get('level', 0)) <= 99):
            errors.append(f"{ctx}: level must be 1-99")
        if not (0 <= F.val(e.get('joinability', 7)) <= 7):
            errors.append(f"{ctx}: joinability 0-7 ($00 always joins, $07 "
                          "never — MONSTER_DATA)")
        for f16 in ('exp', 'hp', 'mp', 'atk', 'def', 'agl', 'int'):
            if not (0 <= F.val(e.get(f16, 0)) <= 0xFFFF):
                errors.append(f"{ctx}: {f16} must be 16-bit")
        # S149 r2 (the user: "0 HP should never be possible") — gamedata.ENEMY_HP_MIN
        from editor2.core.gamedata import ENEMY_HP_MIN, ENEMY_HP_WHY
        if F.val(e.get('hp', 0)) < ENEMY_HP_MIN:
            errors.append(f"{ctx}: hp {F.val(e.get('hp', 0))} — at least {ENEMY_HP_MIN}: "
                          f"{ENEMY_HP_WHY}")
        ai = e.get('ai_weights', [0, 0, 0, 0])
        if len(ai) != 4 or any(not (0 <= F.val(x) <= 255) for x in ai):
            errors.append(f"{ctx}: ai_weights must be 4 bytes")
        sk = e.get('skills', [])
        if len(sk) > 4 or any(not (0 <= F.val(x) <= 255) for x in sk):
            errors.append(f"{ctx}: skills must be <= 4 byte ids ($FF pads)")
        if (F.val(e.get('joinability', 7)) != 7 and F.val(e.get('hp', 0)) > 1023
                and e.get('join_as') in (None, e.get('id'))):
            warnings.append(
                f"{ctx}: joinable enemy with hp {F.val(e['hp'])} and no join_as "
                "— the JOINED monster inherits these battle stats as its "
                "creation base (80-100% roll, MONSTER_DATA); give it a weaker "
                "join version (join_as)")

    # ------------------------------- vanilla exit extensions (S70, Entry 6)
    # S94b: VanillaExitResolve takes the FIRST row matching (mapID, screen);
    # an 'any' row shadows every per-screen row of the same map behind it,
    # and two rows for one (map, screen) can never both fire.
    seen_keys = {}
    for ext in getattr(prj, 'vanilla_exit_exts', []):
        mid = F.val(ext.get('mapID', -1))
        scr = ext.get('screen', 'any')
        scr_k = 'any' if scr in (None, 'any') else F.val(scr)
        src = ('entrance_redirects' if ext.get('_generated')
               else 'vanilla_exit_extensions')
        for (pm, ps), psrc in seen_keys.items():
            if pm == mid and (ps == scr_k or 'any' in (ps, scr_k)):
                errors.append(
                    f"{src}: {_mref([], mid)} screen {scr_k} already has an "
                    f"exit override from {psrc} (screen {ps}) — one override "
                    "per (room, screen); merge them into one entry")
        seen_keys[(mid, scr_k)] = src
    for ext in getattr(prj, 'vanilla_exit_exts', []):
        mid = F.val(ext.get('mapID', -1))
        ctx = f"vanilla_exit_extensions[{F.hexb(mid) if mid >= 0 else '?'}]"
        if not (0 <= mid < 0x6B):
            errors.append(f"{ctx}: mapID must be a VANILLA room (< $6B) — "
                          "custom rooms own their exit lists in bank $60")
        scr = ext.get('screen', 'any')
        if scr not in (None, 'any') and not (0 <= F.val(scr) <= 15):
            errors.append(f"{ctx}: screen must be 0-15 or 'any'")
        if 'step_counter' not in ext:
            errors.append(f"{ctx}: step_counter (the room's vanilla WRAM "
                          "counter, e.g. $D95E for MedalMan) is required — "
                          "variants are selected by its value")
        steps = ext.get('steps') or []
        if not (1 <= len(steps) <= 16):
            errors.append(f"{ctx}: needs 1-16 step variants")
        for si, st in enumerate(steps):
            rows = st.get('exits') or []
            if len(rows) > 17:
                errors.append(f"{ctx} step {si}: {len(rows)} rows exceed the "
                              "wCustomExitBuffer copy budget (17 rows + "
                              "terminator in 127 bytes)")
            for e in rows:
                x, y = F.val(e.get('x', -1)), F.val(e.get('y', -1))
                if x == 0xFF:
                    errors.append(f"{ctx} step {si}: trigger_x $FF is the "
                                  "list terminator (CROSSBANK_ROOMS "
                                  "authoring rule 2)")
                # S94b: Entry 9 (boundary y=0/7) reads the extension too.
                if 'screen_byte' not in e:
                    errors.append(f"{ctx} step {si}: exit ({x},{y}) has no "
                                  "screen_byte — NEVER guessed (KEY_LESSONS "
                                  "v14-v18/S40)")
                dest = e.get('dest')
                try:
                    dmid = prj.resolve_dest(dest)
                except Exception as ex:
                    errors.append(f"{ctx} step {si}: dest {dest!r}: {ex}")
                    continue
                if dmid >= 0x6B and F.val(e.get('gate_flag', 0)) != 0:
                    errors.append(
                        f"{ctx} step {si}: exit to "
                        f"{_mref(prj.rooms, dmid)} must use gate_flag=0 (flag=1 takes "
                        "the gate-entry path and garbage-indexes "
                        "GateFloorDataTable — CROSSBANK_ROOMS mapID audit)")

    # ------------------------------------------------------------ dialogue
    for e in prj._dialogue:
        tid = e['_tid']
        if e.get('_service'):
            continue        # S126: service lines keep the vanilla line's frame (services.py)
        try:
            if not T.entry_terminator_ok(e):
                errors.append(
                    f"text {F.hexw(tid)} ({e.get('id','')}): must end "
                    "$F7 $F0 (plain) or $E7 $F0 (choice) — $E7 is CHOICE, "
                    "not END (KEY_LESSONS S2 / TEXT_SYSTEM)")
            stream = T.entry_stream(e)
            flat = []
            for kind, v in stream:
                flat += (v if kind == 'ctl' else [None] * len(v))
            for j, b in enumerate(flat):
                if b == 0xEE and (j == 0 or flat[j - 1] != 0xEF):
                    errors.append(
                        f"text {F.hexw(tid)}: bare $EE newline — must be "
                        "$EF $EE (KEY_LESSONS S2 '$EE needs $EF before it')")
            # S105: the built-in skill texts (skill_scripts.json, measured +
            # user-confirmed S73) are not the author's to fix — no warning
            if 'lines' in e and 'raw' not in e and \
                    not str(e.get('id', '')).startswith('skill:'):
                ls = e['lines']
                if len(ls) > T.BOX_LINES or (ls and T.cells(ls[0]) > T.FIRST_LINE):
                    warnings.append(
                        f"text {F.hexw(tid)} ({e.get('id','')}): 'lines' form — "
                        f"lines past {T.BOX_LINES} scroll without waiting and the "
                        f"first line has {T.FIRST_LINE} cells after '*:' (engine "
                        "wraps mid-word); the 'boxes' form waits per box (S97 r2)")
        except T.TextError as ex:
            errors.append(f"text {F.hexw(tid)} ({e.get('id','')}): {ex}")

    # ------------------------------------------------------------- scripts
    sw = []
    for sid, sc in prj._scripts.items():
        try:
            S.emit_script(f"chk_{sid}", sc['ops'],
                          warnings=sw)
        except S.ScriptError as ex:
            errors.append(str(ex))
    warnings += sw

    # ------------------------------------------------ talk scripts (S98)
    by_did = {e.get('id'): e for e in prj._dialogue if e.get('id')}
    for sid, sc in prj._scripts.items():
        t = sc.get('talk')
        if not t:
            continue
        ctx = f"script {sid} (talk)"

        def _dlg(did, what):
            if did and did not in by_did:
                errors.append(f"{ctx}: {what} dialogue {did!r} not defined")
            return by_did.get(did)
        q = _dlg(t.get('text'), 'question' if t.get('question') else 'text')
        if q is not None:
            if t.get('question') and not q.get('choice'):
                errors.append(f"{ctx}: a YES/NO talk needs its text to end in the "
                              "choice box — dialogue 'choice': true ($E7 $F0)")
            if not t.get('question') and q.get('choice'):
                warnings.append(f"{ctx}: the text opens a YES/NO box but the talk "
                                "has no question (the answer is ignored)")
        for part in ('yes', 'no', 'then'):
            b = t.get(part) or {}
            d = _dlg(b.get('text'), f'{part} reply')
            if d is not None and d.get('choice'):
                warnings.append(f"{ctx}: the {part} reply opens another YES/NO box "
                                "that nothing reads")
            mv = b.get('move')
            if mv and mv.get('dest') == 'hub':
                pass                            # S125: the hub ladder (hub_rules checks)
            elif mv:
                try:
                    dmid = prj.resolve_dest(mv.get('dest'))
                    dr = prj.room_by_mid(dmid) if str(mv.get('dest', '')).startswith('room:') else None
                    if dr is not None and int(mv.get('screen', 0)) not in prj.room_screens(dr):
                        errors.append(f"{ctx}: {part}.move goes to screen {mv.get('screen')} "
                                      f"which room {dr.get('id')} does not have")
                except Exception as ex:
                    errors.append(f"{ctx}: {part}.move: {ex}")

    # ------------------------------------ conversation steps (S101, talk.steps)
    def _walk_steps(steps, ctx, after_exit=False):
        for i, st in enumerate(steps or []):
            c = f"{ctx}[{i}]"
            if not isinstance(st, dict):
                continue
            kind = prj.step_kind(st)
            if after_exit:
                warnings.append(f"{c}: never runs — an earlier step already moved "
                                "the player out of the room")
                after_exit = False
            if kind == 'say':
                if st['say'] not in by_did:
                    errors.append(f"{c}: dialogue {st['say']!r} not defined")
                elif by_did[st['say']].get('choice'):
                    warnings.append(f"{c}: 'say' text opens a YES/NO box nothing reads "
                                    "(use an 'ask' step)")
            elif kind == 'ask':
                d = by_did.get(st['ask'])
                if d is None:
                    errors.append(f"{c}: dialogue {st['ask']!r} not defined")
                elif not d.get('choice'):
                    errors.append(f"{c}: an 'ask' needs its text to end in the "
                                  "choice box — dialogue 'choice': true ($E7 $F0)")
                _walk_steps(st.get('yes'), c + '.yes')
                _walk_steps(st.get('no'), c + '.no')
            elif kind == 'if':
                if not st.get('if'):
                    errors.append(f"{c}: 'if' needs at least one flag term")
                _walk_steps(st.get('then'), c + '.then')
                _walk_steps(st.get('else'), c + '.else')
            elif kind == 'helper':
                h = st['helper'] or {}
                if h.get('say') and h['say'] not in by_did:
                    errors.append(f"{c}: helper dialogue {h['say']!r} not defined")
                ev = h.get('castle') or 'none'
                if ev not in ('none', 'heal', 'king'):
                    errors.append(f"{c}: helper 'castle' is none / heal / king")
                elif ev != 'none':
                    from editor2.core.conversation import KING_SPEECHES
                    if h.get('dest') == 'hub':
                        pass                    # S125: runs when the hub is the Castle
                    elif str(h.get('dest')) != 'vanilla:$00' or int(h.get('screen', 0)) != 1:
                        errors.append(f"{c}: a castle event ({ev}) needs the destination "
                                      "Castle throne room (vanilla:$00, screen 1) or "
                                      "the hub")
                    code = int(F.val(h.get('king_speech', 0x31)))
                    if ev == 'king' and code not in {k for k, _n in KING_SPEECHES}:
                        errors.append(f"{c}: king_speech {h.get('king_speech')} is not one of "
                                      "the King's gate speeches")
                    elif ev == 'king':
                        from editor2.core.conversation import SPEECH_NOTES
                        if code in SPEECH_NOTES:
                            warnings.append(f"{c}: King speech ${code:02X}: {SPEECH_NOTES[code]}")
                land = h.get('land')
                if isinstance(land, dict):
                    if not (0 <= int(land.get('x', 4)) <= 9 and 0 <= int(land.get('y', 3)) <= 7):
                        errors.append(f"{c}: helper landing cell outside the 10x8 screen")
                elif land not in (None, 'player'):
                    errors.append(f"{c}: helper 'land' is a cell {{x, y}} or \"player\" "
                                  "(beside the player — the default)")
                after_exit = True
            elif kind == 'move':
                after_exit = True
            elif kind == 'battle':
                for e in (st['battle'] or {}).get('enemies') or []:
                    try:
                        eid = prj.enemy_ref(e, c)
                    except Exception as ex:                 # noqa: BLE001
                        errors.append(str(ex))
                        continue
                    if not 0 <= eid < 0x10000:
                        errors.append(f"{c}: enemy {e!r} is not an EID")
                    elif 487 <= eid <= 517:
                        errors.append(f"{c}: EID {eid} does not exist (487-517 would "
                                      "read bank $14 code)")
                    elif eid >= 519 and eid not in {x['_eid'] for x in
                                                    prj.progression.get('enemies', [])}:
                        errors.append(f"{c}: EID {eid} is past the vanilla table but "
                                      "is not a project enemy")
    for sid, sc in prj._scripts.items():
        t = sc.get('talk') or {}
        if 'steps' in t:
            _walk_steps(t['steps'], f"script {sid} (conversation)")

    # ------------------------------------------------------ doors (S98)
    # S98 r2: a door is a named OBJECT (exit rows on one cell sharing a
    # `door` id); `link` names the partner object (custom id or vanilla
    # `vdoor_MM_k_x_y`, whose redirect row carries `door`/`link`). An
    # unconnected door has no dest and is not emitted. S98 r1 projects
    # (two ends sharing one id, no `link`) are checked the old way.
    cells, links, names, unlinked = {}, {}, {}, []
    for r in rooms:
        for k, s in prj.room_screens(r).items():
            for st in (s.get('states') or [s]):
                for e in st.get('exits', []):
                    did = e.get('door')
                    if not did:
                        continue
                    cells.setdefault(did, set()).add(
                        ('room', F.val(r['mapID']), k, F.val(e['x']), F.val(e['y'])))
                    names[did] = e.get('name') or did
                    if e.get('link'):
                        links[did] = e['link']
                    if 'dest' not in e:
                        unlinked.append((did, _rref(r), k, F.val(e['x']), F.val(e['y'])))
    for rd in prj.custom.get('entrance_redirects') or []:
        did = rd.get('door')
        if did:
            cells.setdefault(did, set()).add(
                ('vanilla', F.val(rd['mapID']), F.val(rd['screen']),
                 F.val(rd['x']), F.val(rd['y'])))
            names.setdefault(did, did)
            if rd.get('link'):
                links[did] = rd['link']
    seen_unlinked = set()
    for did, rid, k, x, y in unlinked:
        if did not in seen_unlinked:
            seen_unlinked.add(did)
            warnings.append(f"door '{names[did]}' (room {rid} screen {k} ({x},{y})) is not "
                            "connected to another door yet — it does nothing in game")
    for did, es in sorted(cells.items()):
        if did in links or did in seen_unlinked:
            if len(es) != 1:
                warnings.append(f"door '{names[did]}' sits on {len(es)} cells {sorted(es)} — "
                                "a door object is one cell (a hand edit?)")
            if did in links:
                other = links[did]
                if other not in cells:
                    warnings.append(f"door '{names[did]}' is linked to {other!r}, which does "
                                    "not exist")
                elif links.get(other) != did:
                    warnings.append(f"door '{names[did]}' leads to '{names.get(other, other)}' "
                                    "but that door does not lead back")
        elif len(es) != 2:
            warnings.append(f"door {did}: {len(es)} end(s) {sorted(es)} — a door has "
                            "exactly two (the editor keeps them paired; a hand edit "
                            "may have broken the pair)")

    # ----------------------------------------------------------- palettes
    for pal in prj.palettes:
        rows = pal.get('colors_rgb555')
        if not rows or len(rows) != 8 or any(len(x) != 4 for x in rows):
            errors.append(f"palette {pal.get('id')}: needs exactly 8 "
                          "sub-palettes x 4 colours (GATE_GENERATION §7.1; "
                          "the S6 regex bug that dropped line 8 broke dialog "
                          "rendering — KEY_LESSONS 'Palette regex must write "
                          "exactly 8 db lines')")
            continue
        free1 = bool(pal.get('free_color1'))
        # S163: only slots 0-3 reach the ROM (S137: emitters.palette_slots_asm writes
        # 32 B a palette, the game loads 4 — CustomPalCheck b = 4 / LoadPal_46a1); slots
        # 4-7 of the stored 8 are never emitted, so they are not checked (a copy of a game
        # room keeps zeros there — it warned 6 times on the user's project)
        loaded = rows[:4]
        bad_rows = [ri for ri, row in enumerate(loaded)
                    if (F.val(row[1]) != 0x6BFF and not free1)
                    or F.val(row[3]) & 0x7FFF != 0x0000]
        if free1 and any(F.val(r[1]) & 0x8000 or F.val(r[0]) & 0x8000 or
                         F.val(r[2]) & 0x8000 for r in loaded):
            warnings.append(f"palette {pal.get('id')}: bit 15 set in a colour — "
                            "ignored by the hardware")
        if bad_rows:
            warnings.append(
                f"palette {pal.get('id')} rows {bad_rows}: idx1 != $6BFF or "
                "idx3 != $0000 — engine FORCES those two colours at runtime; "
                "authored values there will not display (KEY_LESSONS S7/S39)")
        if not pal.get('label'):
            errors.append(f"palette {pal.get('id')}: missing 'label'")

    return errors, warnings


def _validate_state(prj, r, rid, i, v, st, n_states, errors, warnings):
    """One screen step-entry's NPC/exit checks (S92: runs per state)."""
    tag = (f"room {rid} screen {i}" if n_states == 1
           else f"room {rid} screen {i} state {v}")
    real_npcs = [n for n in st.get('npcs', [])
                 if (n.get('kind') == 'npc'
                     or (n.get('kind') == 'raw' and n.get('bytes')
                         and F.val(n['bytes'][0]) < 0x80))]
    if len(real_npcs) > 8:
        errors.append(
            f"{tag}: {len(real_npcs)} NPCs — the per-screen-state ceiling is "
            "8 HARD (S91 measured: $0B:$470F fills exactly $101 B at $D7D2; "
            "a 9th entry silently corrupts $D8D9+ script state — "
            "capacities.json / ROOM_DATA_FORMAT 'NPC capacity')")
    else:
        # S163: the game's own sheet cache (6 different sprites; $E0-$E3 / $FF take none —
        # measured, formats.sheet_budget). S151 r3 counted different sprites but warned
        # past 3 (the S91 rule, before S141 moved sheets 4-6 out of the menus' way) and
        # counted the arena's party shapes $E0-$E3
        for msg in F.sheet_budget(real_npcs):
            warnings.append(f"{tag}: {msg}")
    # S117b: the hardware sprite limits (10 per line, 40 on screen) with the
    # player + 3 monsters (formats.sprite_budget; user: "Just warning is fine")
    for msg in F.sprite_budget(st.get('npcs', []), party=F.party_walks(r)):   # S143
        warnings.append(f"{tag}: {msg}")
    # S151 r3: the game's speed — 5+ NPCs on a screen (with the party) halve it (measured)
    for msg in F.frame_budget(st.get('npcs', []), party=F.party_walks(r)):
        warnings.append(f"{tag}: {msg}")
    try:
        prj.resolve_layout(st['layout'], ctx=tag)
    except Exception as ex:
        errors.append(str(ex))
    for n in st.get('npcs', []):
        if n.get('kind') == 'raw':
            bs = n.get('bytes', [])
            if len(bs) != 5 or any(not (0 <= F.val(b) <= 255) for b in bs):
                errors.append(f"{tag}: raw interact entry must be exactly "
                              "5 bytes 0-255 (ROOM_DATA_FORMAT interact "
                              "entry)")
            continue
        x, y = n.get('x'), n.get('y')
        if not (0 <= x <= 9 and 0 <= y <= 7):
            errors.append(f"{tag}: NPC/spawn at ({x},{y}) outside 10x8 walk "
                          "grid (ROOM_DATA_FORMAT scroll/walk grid)")
        if n['kind'] == 'spawn':
            # S98: the legacy 'spawn' kind emits an $8F EXAMINE SPOT (PyBoy-
            # measured, ROOM_DATA_FORMAT "Interact entries"): an A press on or
            # facing the cell runs its script — script 0 = the room's ENTRY
            # script (KEY_LESSONS 'ghost NPC'). Nothing reads it as a spawn.
            if F.val(n.get('script', 0)) == 0:
                warnings.append(
                    f"{tag}: legacy 'spawn' marker at ({x},{y}) is an $8F "
                    "examine spot (S98) — pressing A on or facing it re-runs the "
                    "room's ENTRY script (index 0). It does not choose where the "
                    "player appears (the exit does); delete it unless intended")
        elif n['kind'] in ('examine', 'step'):
            sid = n.get('script')
            if sid in (None, 'none'):
                errors.append(f"{tag}: {n['kind']} spot ({x},{y}) needs a script "
                              "(byte 4 = the room's script index)")
            elif isinstance(sid, int):
                if not 0 <= sid <= 0xFF:
                    errors.append(f"{tag}: {n['kind']} spot script index {sid} out of range")
            else:
                try:
                    if prj.script_index(r, sid) == 0:
                        warnings.append(
                            f"{tag}: {n['kind']} spot ({x},{y}) runs script index 0 "
                            "— the room's ENTRY script")
                except Exception as e:
                    errors.append(f"{tag}: {e}")
            if n['kind'] == 'examine' and n.get('facing', 'any') not in F.EXAMINE_FACING:
                errors.append(f"{tag}: examine facing must be one of "
                              f"{sorted(F.EXAMINE_FACING)}")
        else:
            sid = n.get('script')
            if isinstance(sid, int):
                # S97: a cloned raw entry edited in the GUI keeps its raw
                # script index when the room's table has no id for it
                if not 0 <= sid <= 0xFF:
                    errors.append(f"{tag}: NPC script index {sid} out of range")
            elif sid not in (None, 'none'):
                try:
                    si = prj.script_index(r, sid)
                    if si == 0:
                        errors.append(
                            f"{tag}: NPC references script index 0 — "
                            "reserved for room entry (KEY_LESSONS S2)")
                except Exception as e:
                    errors.append(f"{tag}: {e}")
            if n.get('facing') and n['facing'] not in F.FACING:
                errors.append(f"{tag}: unknown facing {n['facing']!r}")
            # S97 behaviour (type byte low nibble — ROOM_DATA_FORMAT "NPC
            # behaviour types"): gate-only wanderers freeze elsewhere; the
            # patterned walkers never test tiles, so a path leaving the
            # 10x8 screen walks the NPC off-screen.
            try:
                bv = F.behaviour_value(n.get('behaviour', 0))
            except ValueError as e:
                errors.append(f"{tag}: {e}")
                bv = 0
            if bv in F.GATE_ONLY_BEHAVIOURS:
                warnings.append(
                    f"{tag}: NPC ({x},{y}) behaviour {F.BEHAVIOUR_NAMES[bv]} "
                    "only acts on the gate-floor wanderer screen ($C926) — "
                    "in a room it stands frozen and unanimated")
            off = [(x + dx, y + dy) for dx, dy in F.npc_path(bv)
                   if not (0 <= x + dx <= 9 and 0 <= y + dy <= 7)]
            if off:
                warnings.append(
                    f"{tag}: NPC ({x},{y}) {F.BEHAVIOUR_NAMES.get(bv, bv)} "
                    f"walks off the screen at {off[0]} (walkers ignore "
                    "walls and edges)")
    for e in st.get('exits', []):
        if 'screen_byte' not in e:
            errors.append(
                f"{tag}: exit ({e.get('x')},{e.get('y')}) has no "
                "screen_byte — NEVER guessed; copy from an existing exit to "
                "the same destination (KEY_LESSONS v14-v18 + S40 off-map "
                "spawn)")
            continue
        sb = F.val(e['screen_byte'])
        dest = e.get('dest')
        try:
            dmid = prj.resolve_dest(dest)
        except Exception as ex:
            errors.append(f"{tag}: exit dest {dest!r}: {ex}")
            continue
        if isinstance(dest, str) and dest.startswith('room:'):
            dr = prj.room_by_mid(dmid)
            # S98: the low nibble IS the destination screen index on the 4x4
            # grid ($2DE7 offsets) — screen 4 of a 1-wide, 2-high room is
            # legal; the check is "does that screen exist" (KEY_LESSONS S40:
            # a stale nibble stranded the player off-map)
            dscreens = prj.room_screens(dr) if not dr.get('placeholder') else {}
            if dscreens and (sb & 0x0F) not in dscreens:
                errors.append(
                    f"{tag}: exit to {_mref(prj.rooms, dmid)} arrives on screen "
                    f"{sb & 0x0F}, which that room "
                    "does not have — the player would land off-map (KEY_LESSONS S40)")
        ex, ey = F.val(e.get('x')), F.val(e.get('y'))
        if e.get('push'):
            # a push-only exit fires through bank $0B Entry 9, which runs only when a
            # move is clamped at the ROOM's outer edge (bank $01's four clamp sites)
            try:
                rows_n = F.val((r.get('record') or {}).get('height_px', 128)) // 128
            except Exception:                                # noqa: BLE001
                rows_n = 1
            if ey != 7:
                errors.append(
                    f"{tag}: exit ({ex},{ey}) is set to fire on a push, but only a "
                    "bottom-row exit (y=7) can be (top / left / right edge exits already "
                    "fire only on a push)")
                continue
            if i // 4 != rows_n - 1:
                errors.append(
                    f"{tag}: push exit ({ex},{ey}) is not on the room's bottom row of "
                    f"screens (screen {i} is row {i // 4} of {rows_n}) — pressing down "
                    "there scrolls instead, so it would never fire")
                continue
        edge = _edge_neighbour(prj, r, i, ex, ey)
        if edge:
            side, nb = edge
            if side == 'bottom':
                warnings.append(
                    f"{tag}: exit ({ex},{ey}) on the bottom row borders screen "
                    f"{nb} — in a custom room a y=7 exit fires on WALK-ON, so "
                    "the player can never walk down into that screen through "
                    "this cell (S70v3 / S98)")
            else:
                warnings.append(
                    f"{tag}: edge exit ({ex},{ey}) on the {side} edge never "
                    f"fires — screen {nb} lies beyond that edge and pushing "
                    "into it SCROLLS instead (PyBoy S98: x=9 exit + neighbour "
                    "screen -> scroll; Entry 6 skips x=0/9 and y=0 rows)")


def _edge_neighbour(prj, r, key, x, y):
    """S98: ('left'|'right'|'top'|'bottom', neighbour screen) when an exit
    cell sits on a screen edge that borders another screen of the room inside
    the record's scroll area (the engine scrolls there), else None."""
    try:
        screens = prj.room_screens(r)
    except Exception:
        return None
    rec = r.get('record') or {}
    try:
        cols = F.val(rec.get('width_px', 160)) // 160
        rows = F.val(rec.get('height_px', 128)) // 128
    except Exception:
        cols = rows = 1
    c, rw = key % 4, key // 4
    for side, cond, dc, dr in (('left', x == 0, -1, 0), ('right', x == 9, 1, 0),
                               ('top', y == 0, 0, -1), ('bottom', y == 7, 0, 1)):
        if not cond:
            continue
        nc, nr = c + dc, rw + dr
        if 0 <= nc < cols and 0 <= nr < rows and (nr * 4 + nc) in screens:
            return side, nr * 4 + nc
    return None


def _validate_layouts_tilesets(prj, errors, warnings):
    # S99: slots each project tileset's rooms animate (spec-slot warning)
    from . import animation as A
    anim_by_tid = {}
    for r in prj.rooms:
        t = (r.get('record') or {}).get('tileset')
        if t is not None and not r.get('placeholder'):
            anim_by_tid.setdefault(t, set()).update(A.room_slots(r))
    """S92 [G-A]: content checks for custom.layouts / custom.tilesets."""
    # S135: a stream the compiler could not build (a spec row it cannot resolve,
    # a grid cell that is not a number …) is an ERROR — stream_plan() keeps an
    # empty placeholder only so references resolve while validation runs
    try:
        prj.stream_plan()
        for msg in getattr(prj, '_stream_errors', None) or []:
            errors.append(f"cannot build {msg}")
    except Exception as ex:                          # e.g. "the ROM is full"
        errors.append(str(ex))
    for lay in prj.layouts:
        lid = lay.get('id', '?')
        if 'tiles' not in lay and 'attr' not in lay:
            errors.append(f"custom.layouts {lid!r}: needs 'tiles' and/or "
                          "'attr'")
        for key, name in (('tiles', 'tile'), ('attr', 'palette')):
            grid = lay.get(key)
            if grid is None:
                continue
            if len(grid) != 16 or any(len(row) != 20 for row in grid):
                errors.append(f"custom.layouts {lid!r}: {key} must be 16 "
                              "rows x 20 cols (visible grid; the 12 VRAM "
                              "pad cols are added at compile)")
                continue
            hi = 255 if key == 'tiles' else 15
            for rr, row in enumerate(grid):
                for cc, vv in enumerate(row):
                    # S168: a tile value $100-$17F = page-2 tile 0-127 (page2.py)
                    if not (0 <= int(vv) <= hi or (key == 'tiles' and 0x100 <= int(vv) <= 0x17F)):
                        errors.append(
                            f"custom.layouts {lid!r}: {name} value {vv} at "
                            f"({rr},{cc}) outside 0-{hi}"
                            + (" or $100-$17F (page 2)" if key == 'tiles' else ''))
                        break
                else:
                    continue
                break
    for ts in prj.tilesets:
        tid = ts.get('id', '?')
        if ('raw2bpp' in ts) == ('spec' in ts):
            errors.append(f"custom.tilesets {tid!r}: exactly one of "
                          "'raw2bpp' or 'spec'")
            continue
        key = 'raw2bpp' if 'raw2bpp' in ts else 'spec'
        path = os.path.join(prj.root, ts[key])
        if not os.path.exists(path):
            errors.append(f"custom.tilesets {tid!r}: {key} file not found: "
                          f"{ts[key]}")
        elif key == 'raw2bpp' and os.path.getsize(path) not in (2048, 4096):
            errors.append(f"custom.tilesets {tid!r}: raw2bpp must be 2048 "
                          f"bytes (or 4096 with page 2, S168), got {os.path.getsize(path)}")
        elif key == 'spec':
            import json
            try:
                spec = json.load(open(path))
            except Exception as ex:
                errors.append(f"custom.tilesets {tid!r}: spec unreadable: "
                              f"{ex}")
                continue
            for row in spec.get('palette', []):
                slot = int(row.get('slot', -1))
                if not (0 <= slot < 128):
                    errors.append(f"custom.tilesets {tid!r}: spec slot "
                                  f"{slot} outside 0-127")
                if slot in anim_by_tid.get(tid, ()):
                    warnings.append(
                        f"custom.tilesets {tid!r}: spec places a tile at "
                        f"slot {slot}, which a room drawing with this sheet "
                        "animates (its `animation` handler — ROOM_DATA_FORMAT "
                        "'Animated tiles'); the graphic will move in game")


def bank_usage(generated):
    """{bank: (used_bytes, capacity)} for the compiler-owned banks, measured
    on the generated text exactly as the pre-build overflow check does
    (S96: the editor's space meters read this). Banks $64/$67 are pure
    payload; $60/$71 add their pinned template head."""
    out = {}
    for bank, fname in ((0x64, 'patches/bank_064.asm'),
                        (0x67, 'patches/bank_067.asm')):
        text = generated.get(f"file:{fname}")
        if text is not None:
            out[bank] = (_payload_bytes(text), BANK_SIZE)
    for bank, fname in ((0x60, 'patches/bank_060.asm'),
                        (0x71, 'patches/bank_071.asm')):
        text = generated.get(f"file:{fname}")
        if text is None:
            continue
        gen_bytes = _payload_bytes(
            text.split('SCRIPT DATA (generated', 1)[-1]
            if bank == 0x60 else
            text.split('Custom26DDTable —', 1)[-1])
        out[bank] = ((TEMPLATE_SIZE.get(bank) or 0) + gen_bytes, BANK_SIZE)
    # S102: bank $6C = own tile animations (template head + generated data;
    # the frame section is 16-aligned — up to 15 pad bytes)
    text = generated.get("file:patches/bank_06c.asm")
    if text is not None:
        gen_bytes = _payload_bytes(text.split('TILEANIM DATA (generated', 1)[-1])
        out[0x6C] = ((TEMPLATE_SIZE.get(0x6C) or 0) + gen_bytes + 15, BANK_SIZE)
    # S112: bank $6F = new battle animations (template head + data), bank $70
    # = their tile sheets (pure payload)
    text = generated.get("file:patches/bank_06f.asm")
    if text is not None:
        gen_bytes = _payload_bytes(text.split('NEW ANIMATION DATA (generated', 1)[-1])
        out[0x6F] = ((TEMPLATE_SIZE.get(0x6F) or 0) + gen_bytes, BANK_SIZE)
    # S114: bank $76 = encounter lists (template head + data)
    text = generated.get("file:patches/bank_076.asm")
    if text is not None:
        gen_bytes = _payload_bytes(text.split('ENCOUNTER DATA (generated', 1)[-1])
        out[0x76] = ((TEMPLATE_SIZE.get(0x76) or 0) + gen_bytes, BANK_SIZE)
    # S117: bank $77 = shops (template head + lists)
    text = generated.get("file:patches/bank_077.asm")
    if text is not None:
        gen_bytes = _payload_bytes(text.split('SHOP LISTS (generated', 1)[-1])
        out[0x77] = ((TEMPLATE_SIZE.get(0x77) or 0) + gen_bytes, BANK_SIZE)
    text = generated.get("file:patches/bank_070.asm")
    if text is not None:
        out[0x70] = (_payload_bytes(text), BANK_SIZE)
    # S147 (ARC CAP5): bank $74 = the song head + directory + records + streams;
    # bank $75 = a song bank (self-ID + streams, pure payload)
    text = generated.get("file:patches/bank_074.asm")
    if text is not None:
        gen_bytes = _payload_bytes(text.split('SONG DATA (generated)', 1)[-1])
        out[0x74] = ((TEMPLATE_SIZE.get(0x74) or 0) + gen_bytes, BANK_SIZE)
    text = generated.get("file:patches/bank_075.asm")
    if text is not None:
        out[0x75] = (_payload_bytes(text), BANK_SIZE)
    # S149 (ARC CAP5): bank $6B = the row head + RowBankTable + genders + rows
    text = generated.get("file:patches/bank_06b.asm")
    if text is not None:
        from .battles import MARKER_6B
        gen_bytes = _payload_bytes(text.split(MARKER_6B, 1)[-1])
        out[0x6B] = ((TEMPLATE_SIZE.get(0x6B) or 0) + gen_bytes, BANK_SIZE)
    # S135 (ARC CAP2a): the LZ stream overflow banks $80+ (pure payload);
    # S136 (ARC CAP2b): a place bank = its reader block + its data
    for target, text in generated.items():
        m = re.fullmatch(r'file:patches/bank_0([89a-f][0-9a-f])\.asm', target)
        if m:
            if 'PLACE DATA (generated' in text:
                used = PLACE_TEMPLATE_SIZE + _payload_bytes(
                    text.split('PLACE DATA (generated', 1)[1])
            elif 'TILEANIM DATA (generated' in text:       # S139 (ARC CAP2d)
                used = ANIM_TEMPLATE_SIZE + _payload_bytes(
                    text.split('TILEANIM DATA (generated', 1)[1]) + 15
            elif 'TEXT DATA (generated' in text:           # S150 (edited game text)
                from .gametext import TEXT_HOME_FIXED, TEXT_BANK_FIXED, MARKER
                fixed = TEXT_HOME_FIXED if 'TextOvrFind_T' in text else TEXT_BANK_FIXED
                used = fixed + _payload_bytes(text.split(MARKER, 1)[1])
            elif 'Page2Sheets_P' in text:                  # S168: a page-2 bank
                from . import page2 as _P2
                used = (_P2.COPY_CODE_BYTES + (_P2.HOME_CODE_BYTES if 'Page2Room:' in text else 0)
                        + _payload_bytes(text) + 255)      # + the ALIGN[8] padding
            elif 'BATTLE BANK DATA (generated' in text:    # S149 (ARC CAP5)
                from .battles import BATTLE_TEMPLATE_SIZE
                used = BATTLE_TEMPLATE_SIZE + _payload_bytes(
                    text.split('BATTLE BANK DATA (generated', 1)[1])
            else:
                used = _payload_bytes(text)
            out[int(m.group(1), 16)] = (used, BANK_SIZE)
    return out


def _validate_accounting(prj, generated, errors, warnings):
    # EDITOR_DESIGN §6: bank overflow must fail BEFORE rgbasm runs (rgbasm
    # reports only the first excess byte — KEY_LESSONS S52 #3).
    usage = bank_usage(generated)
    for bank in (0x64, 0x67, 0x70, 0x75) + tuple(b for b in sorted(usage) if b >= 0x80):
        # S92: banks $64/$67 have no engine template head — the db/dw payload
        # (self-ID + pointer table + streams) IS the whole bank.
        if bank not in usage:
            continue
        gen_bytes = usage[bank][0]
        if gen_bytes > BANK_SIZE:
            errors.append(
                f"bank ${bank:02X} OVERFLOW: {gen_bytes} > {BANK_SIZE} "
                "bytes of layout/tileset data — trim content "
                "(KEY_LESSONS S52: rgbasm reports only the first excess "
                "byte)")
        elif gen_bytes > BANK_SIZE - 256 and bank in (0x70,):   # S147: $75 fills first-fit
            # S135: $64 / $67 / $80+ are filled first-fit and spill on by design —
            # "nearly full" is their normal state, not a warning
            warnings.append(
                f"bank ${bank:02X}: {BANK_SIZE - gen_bytes} bytes free "
                "(under 256) — nearly full")
    for bank in (0x60, 0x71, 0x6C, 0x6F, 0x74, 0x6B):
        if bank not in usage:
            continue
        tmpl = TEMPLATE_SIZE.get(bank)
        total = usage[bank][0]
        gen_bytes = total - (tmpl or 0)
        if tmpl is None:
            warnings.append(
                f"bank ${bank:02X}: template size not pinned yet — "
                "pre-build overflow check limited to generated payload "
                f"({gen_bytes} bytes); run build_project.py "
                "--pin-templates after the first successful build")
            if gen_bytes > BANK_SIZE:
                errors.append(f"bank ${bank:02X}: generated payload "
                              f"alone ({gen_bytes}) exceeds bank size")
        else:
            if total > BANK_SIZE:
                errors.append(
                    f"bank ${bank:02X} OVERFLOW: template {tmpl} + "
                    f"generated {gen_bytes} = {total} > {BANK_SIZE} "
                    "bytes — trim content (rgbasm would only report the "
                    "first excess byte; KEY_LESSONS S52)")
            elif total > BANK_SIZE - 256 and bank not in (0x60, 0x6C, 0x74, 0x6B):
                # S136: bank $60 is filled first-fit and spills into place banks
                # by design (as $64 / $67 since S135; S139: $6C into animation
                # banks) — nearly full is normal
                warnings.append(
                    f"bank ${bank:02X}: {BANK_SIZE - total} bytes free "
                    "(under 256) — nearly full")


def _validate_gates(prj, rooms, errors, warnings):
    """custom.gate_inserts[] + the rooms they serve (S100, ROADMAP P3.7b;
    PROJECT_COMPILER §2.16). Engine facts: GATE_GENERATION §7.6."""
    from . import gates as G
    from .project import flag_persistent
    for r in rooms:
        if 'can_save' in r and not isinstance(r['can_save'], bool):
            errors.append(f"room {_rref(r)}: can_save must be true/false")
        enc = r.get('encounters') or {}
        if enc.get('follow_gate') and not enc.get('enabled'):
            warnings.append(f"room {_rref(r)}: encounters.follow_gate set but "
                            "encounters are not enabled — no battles")
    # ---- per-gate settings + boss floors (S101, P3.7b part 2)
    try:
        cfg = prj.gate_configs()
    except Exception as e:
        errors.append(str(e))
        return
    for gid, c in sorted(cfg.items()):
        if not c['boss_room']:
            continue
        r = prj.room_by_id(c['boss_room'])
        if r.get('can_save') is True:
            warnings.append(
                f"room {_rref(r)}: boss room of gate {gid} but saving is allowed "
                "— vanilla refuses the JOURNAL in every boss room")
        if prj.gate_rooms().get(r.get('id')):
            warnings.append(
                f"room {_rref(r)}: gate {gid}'s boss room is also served on "
                "ordinary floors (custom.gate_inserts)")
        enc = r.get('encounters') or {}
        if enc.get('enabled') and not enc.get('follow_gate') and 'list' not in enc:
            errors.append(
                f"room {_rref(r)}: boss room of gate {gid} with a FIXED encounter "
                "pool — pinning rewrites the current gate/floor every step")
        if F.val(r['mapID']) > 0x7F and not r.get('music'):
            warnings.append(
                f"room {_rref(r)}: this boss room is "
                "past the $7F room-music table — the floor before the boss plays "
                "the gate theme")
        if not r.get('music'):
            warnings.append(
                f"room {_rref(r)}: boss room of gate {gid} has no song — the "
                "gate's song (or the gate theme $34) keeps playing (vanilla boss "
                "rooms have their own boss song, which starts on the floor before)")
    # ---- new gates (S115, ROADMAP NG1) + gate entrances
    entered = {}
    for r in rooms:
        if r.get('placeholder'):
            continue
        for k, scr in prj.room_screens(r).items():
            for st in prj.screen_states(scr):
                for e in st.get('exits', []) or []:
                    if not G.is_gate_entrance(e):
                        continue
                    gid = G.entrance_gate(e)
                    where = f"room {_rref(r)} screen {k} ({e.get('x')},{e.get('y')})"
                    if gid is None or not G.gate_exists(prj.custom, gid):
                        errors.append(
                            f"{where}: gate entrance to gate {e.get('dest')!r}, which is "
                            "neither a vanilla gate (0-31) nor one of this project's new "
                            "gates — the dive would read a wrong gate row")
                        continue
                    entered.setdefault(gid, []).append(where)
    for rd in prj.custom.get('entrance_redirects') or []:
        if G.is_gate_entrance(rd):
            gid = G.entrance_gate(rd)
            if gid is not None and G.gate_exists(prj.custom, gid):
                entered.setdefault(gid, []).append(_mref([], rd.get('mapID')))
            else:
                errors.append(f"entrance_redirects ({_mref([], rd.get('mapID'))}): gate entrance "
                              f"to undefined gate {rd.get('dest')!r}")
    for gid, c in sorted(cfg.items()):
        if not c.get('new'):
            continue
        if gid not in entered:
            if c.get('world'):
                warnings.append(
                    f"world {c['name']} (gate {gid}) has no portal — add one on a room "
                    "cell (Rooms tab: More ▾ → \"World entrance here…\") or nothing "
                    "can enter it")
            else:
                warnings.append(
                    f"new gate {gid} ({c['name']}) has no entrance — add one on a room "
                    "cell (Rooms tab: \"Gate entrance here\") or nothing can enter it")
        if c.get('world'):
            continue                   # S123: a world never reaches its boss floor
        if not c['boss_room']:
            warnings.append(
                f"new gate {gid} ({c['name']}) ends in a VANILLA boss room "
                f"({_mref([], c['boss_map'])}): its vanilla scripts run unchanged — they "
                "also mark the ORIGINAL gate cleared and play its King speech (this "
                "gate's own cleared flag, which stops its swirls, is still set by the "
                "win). Give it a custom boss room for its own ending")
    try:
        rows = prj.gate_insert_rows()
    except Exception as e:
        errors.append(str(e))
        return
    # hand-made gates: every ordinary floor should always be one of the
    # author's rooms (a floor no rule serves falls back to the gate's maze)
    for gid, c in sorted(cfg.items()):
        if not c['hand_made']:
            continue
        for fl in range(1, c['floors']):
            ok = any(rw['gate'] in (gid, 0xFE) and rw['first'] <= fl <= rw['last']
                     and rw['chance_byte'] == 100 and not rw['terms'] and not rw['once_bit']
                     for rw in rows)
            if not ok:
                warnings.append(
                    f"gate {gid} ({c['name']}) is hand-made but floor {fl} has no "
                    "rule that always serves a room (100 %, no flag terms, not once "
                    "per dive) — some dives will get the gate's own maze there")
    served = {}
    for row in rows:
        served.setdefault(row['room_id'], []).append(row)
        for idx, _clr in row['terms']:
            if not flag_persistent(idx):
                warnings.append(
                    f"custom.gate_inserts[{row['index']}]: tests flag "
                    f"{F.hexw(idx)} — $0278+ is not saved (EVENT_FLAGS.md)")
    # a rule that can never fire: an earlier rule on the same gate always
    # wins on every floor it covers (100 %, no flags, not once-per-dive)
    for j, b in enumerate(rows):
        for a in rows[:j]:
            if (a['gate'] in (b['gate'], 0xFE) and a['chance_byte'] == 100 and not a['terms']
                    and not a['once_bit'] and a['first'] <= b['first']
                    and b['last'] <= a['last']):
                warnings.append(
                    f"custom.gate_inserts[{b['index']}] ({b['room_id']}) can never "
                    f"be served: rule {a['index']} ({a['room_id']}) always takes "
                    + ('every gate' if a['gate'] == 0xFE else f"gate {a['gate']}")
                    + f" floors {b['first']}-{b['last']} (100 %, no "
                    "flag terms, not once-per-dive)")
                break
    for rid, rrows in served.items():
        r = prj.room_by_id(rid)
        if all(rw.get('world') is not None for rw in rrows):
            continue        # S123: a world's start room — doors, not stairs (_validate_worlds)
        stairs, other = 0, []
        for k, scr in prj.room_screens(r).items():
            for st in prj.screen_states(scr):
                for e in st.get('exits', []) or []:
                    if G.is_stairs_down(e):
                        stairs += 1
                    elif 'dest' in e:
                        other.append((k, e.get('x'), e.get('y')))
        if not stairs:
            errors.append(
                f"room {rid}: served inside gates (custom.gate_inserts) but has "
                "no Stairs down exit — the player could never leave the floor")
        if other:
            k, x, y = other[0]
            warnings.append(
                f"room {rid}: served inside gates but has {len(other)} ordinary "
                f"exit(s) (first: screen {k} ({x},{y})) — walking through one "
                "leaves the dive the way a door does")
        mid = F.val(r['mapID'])
        ways_in = []
        for r2 in prj.rooms:
            if r2 is r or r2.get('placeholder'):
                continue
            for k2, scr2 in prj.room_screens(r2).items():
                for st2 in prj.screen_states(scr2):
                    for e2 in st2.get('exits', []) or []:
                        try:
                            if 'dest' in e2 and not G.is_stairs_down(e2) \
                                    and prj.resolve_dest(e2['dest']) == mid:
                                ways_in.append(f"room {r2.get('id')}")
                        except Exception:
                            pass
        for rd in prj.custom.get('entrance_redirects') or []:
            try:
                if prj.resolve_dest(rd.get('dest')) == mid:
                    ways_in.append(_mref([], rd.get('mapID')))
            except Exception:
                pass
        if ways_in:
            warnings.append(
                f"room {rid}: served inside gates but also reachable by a door "
                f"({sorted(set(ways_in))[0]}) — entered that way, outside a dive, its "
                "Stairs down drops the player into a floor of the last gate dived")
        enc = r.get('encounters') or {}
        if enc.get('enabled') and not enc.get('follow_gate') and 'list' not in enc:
            errors.append(
                f"room {rid}: served inside gates with a FIXED encounter pool "
                f"(gate {enc.get('gate_id')}, floor {enc.get('floor')}) — the pool "
                "is pinned by rewriting the current gate/floor every step, so the "
                "next floor would belong to that gate. Use \"follow the gate\" "
                "(encounters.follow_gate) or turn encounters off")


def _validate_worlds(prj, rooms, errors, warnings):
    """S123 (ROADMAP NG3): custom.gates[].world (PROJECT_COMPILER §2.36,
    GATE_GENERATION §7.11). The engine facts were measured: the portal = the
    game's gate entry, the start room = floor 1 (100 %), the rest = doors."""
    from . import gates as G
    try:
        worlds = prj.worlds()
    except Exception as e:                                         # noqa: BLE001
        errors.append(str(e))
        return
    if not worlds:
        return
    by_mid = {F.val(r['mapID']): r.get('id') for r in rooms if not r.get('placeholder')}
    # which flags any script turns ON (after every lowering: conversations,
    # talks, cutscenes, quests)
    set_flags = set()
    for sc in list(prj._scripts.values()):
        for op in sc.get('ops') or []:
            if isinstance(op, list) and len(op) >= 3 and op[0] == 'op' and op[1] == 'set_flag':
                try:
                    set_flags.add(op[2] if isinstance(op[2], int)
                                  else prj.resolve_flag_ref(op[2], 'world check'))
                except Exception:                                  # noqa: BLE001
                    pass
    for gid, w in sorted(worlds.items()):
        name = w['name']
        members = set(w['rooms'])
        flag = prj.resolve_flag_ref(f"gate:{gid}", f"world {name}")
        if flag not in set_flags:
            warnings.append(
                f"world {name}: nothing turns its cleared flag (gate:{gid}) ON — its "
                "portal swirl never stops / changes colour. Give the end boss's "
                f"conversation a \"Turn flags ON\" with \"gate:{gid} cleared\" (Make "
                "boss… → end boss does it)")
        # reachability inside the world from the start room
        edges, leaves = {}, False
        for rid in members:
            r = prj.room_by_id(rid)
            for k, scr in prj.room_screens(r).items():
                for st in prj.screen_states(scr):
                    for e in st.get('exits', []) or []:
                        if 'dest' not in e or G.is_stairs_down(e):
                            continue
                        try:
                            mid = prj.resolve_dest(e['dest'])
                        except Exception:                          # noqa: BLE001
                            continue
                        if G.is_gate_entrance(e):
                            leaves = True
                            continue
                        to = by_mid.get(mid)
                        if to in members:
                            edges.setdefault(rid, set()).add(to)
                        else:
                            leaves = True
            for _i, sid in prj.room_script_table(r):
                sc = prj._scripts.get(sid) if isinstance(sid, str) else None
                for op in (sc or {}).get('ops') or []:
                    if isinstance(op, list) and len(op) >= 2 and op[0] == 'op' and \
                            op[1] in ('map_transition', 'warp_fade'):
                        leaves = True
        seen, todo = {w['start_room']}, [w['start_room']]
        while todo:
            for nx in edges.get(todo.pop(), ()):
                if nx not in seen:
                    seen.add(nx)
                    todo.append(nx)
        for rid in w['rooms']:
            if rid not in seen:
                warnings.append(
                    f"world {name}: room {rid} cannot be reached from the start room by "
                    "the world's doors / exits")
        if not leaves:
            warnings.append(
                f"world {name}: no door, exit or warp leads out of it — the player can "
                "only leave by losing a battle")
        for rid in w['rooms']:
            r = prj.room_by_id(rid)
            enc = r.get('encounters') or {}
            if enc.get('enabled') and 'list' not in enc:
                warnings.append(
                    f"world {name}: room {rid} has battles without a list of its own — "
                    "they "
                    + ("follow the world's source gate (its floor 1 list)"
                       if enc.get('follow_gate') else
                       f"use gate {enc.get('gate_id')} floor {enc.get('floor')} (pinned)")
                    + "; pick a list for the room (Encounters tab → Rooms)")

