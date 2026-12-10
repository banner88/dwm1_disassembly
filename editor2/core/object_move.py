"""object_move.py — move / copy a room object to another screen of its room.

A Document mixin (no Qt). The Rooms tab's "Move to screen ▸" and ⌘X / ⌘C / ⌘V.

An object is what the canvas selects: an entry of a state's `npcs` list (an NPC,
an examine / step spot, a jump, a statue …) or a row of a state's `exits` list (a
door object, a one-way exit). The same object in several room states is matched the
way the panels' "In states" boxes match it (npc_signature, a jump by its cell,
exit_signature, a door by its id). Moving takes it out of every state of its screen
and puts it into EVERY state of the target screen (deleting from a state is easier
than adding). A door keeps its id, name and link — its partner re-aims at the new
place (as move_door does on one screen); a copied door arrives unconnected (doors
link in pairs). Warnings name the scenes that may need a look.
"""

import copy
import json

from editor2.core import jumps as J


def _v(x):
    if isinstance(x, int):
        return x
    s = str(x).strip()
    return int(s[1:], 16) if s.startswith('$') else int(s, 0)


class ObjectMoveMixin:
    # ------------------------------------------------------------ positions
    def object_pos(self, room, kind, entry):
        """(x, y) of an object (a raw NPC keeps its cell in its bytes)."""
        if kind == 'npc':
            v = self.npc_view(room, entry)
            return int(v['x']), int(v['y'])
        return _v(entry['x']), _v(entry['y'])

    @staticmethod
    def _placed(entry, x, y):
        """A copy of `entry` standing on (x, y)."""
        e = copy.deepcopy(entry)
        if e.get('kind') == 'raw':
            b = list(e['bytes'])
            b[2], b[3] = f'0x{int(x):02X}', f'0x{int(y):02X}'
            e['bytes'] = b
        else:
            e['x'], e['y'] = int(x), int(y)
        return e

    # ------------------------------------------------------------ finding
    def object_rows(self, room, key, kind, entry):
        """[(state, index)] of the object `entry` (kind 'npc' | 'exit') in every
        state of screen `key`."""
        key = int(key)
        out = []
        n_st = len(self.states(room, key))
        if kind == 'exit':
            did = entry.get('door')
            sig = None if did else self.exit_signature(entry)
            for n in range(n_st):
                for i, e in enumerate(self.exits_of(room, key, n)):
                    if (did and e.get('door') == did) or (sig and self.exit_signature(e) == sig):
                        out.append((n, i))
            return out
        if J.is_jump(entry):
            return self._jump_rows(room, key, entry['x'], entry['y'])
        sig = self.npc_signature(room, entry)
        for n in range(n_st):
            for i, e in enumerate(self.npc_entries(room, key, n)):
                if self.npc_signature(room, e) == sig:
                    out.append((n, i))
        return out

    def object_label(self, kind, entry):
        if kind == 'exit':
            if entry.get('door'):
                return f"door '{entry.get('name') or entry['door']}'"
            return 'the exit'
        if entry.get('actor'):
            return f"'{entry['actor']}'"
        k = entry.get('kind') or 'npc'
        return {'npc': 'the NPC', 'raw': 'the NPC'}.get(k, f'the {k}')

    # ------------------------------------------------------------ checks
    def _object_problem(self, room, to_key, kind, entry, x, y):
        """A sentence when `entry` cannot stand on (x, y) of every state of to_key."""
        if not (0 <= x <= 9 and 0 <= y <= 7):
            return f'({x},{y}) is off the screen'
        n_st = len(self.states(room, to_key))
        if kind == 'exit':
            cells = [(x, y)]
            if entry.get('door'):
                for *_r, t in self._twin_rows(entry['door']):
                    cells.append((x + _v(t['x']) - _v(entry['x']), y + _v(t['y']) - _v(entry['y'])))
            for cx, cy in cells[1:]:
                if not (0 <= cx <= 9 and 0 <= cy <= 7):
                    return f"the door's second cell would leave the screen ({cx},{cy})"
            for n in range(n_st):
                for e in self.exits_of(room, to_key, n):
                    if (_v(e['x']), _v(e['y'])) in cells:
                        what = f"door '{e.get('name') or e['door']}'" if e.get('door') else 'an exit'
                        return f'({_v(e["x"])},{_v(e["y"])}) already holds {what} (state {n})'
            return None
        moved = self._placed(entry, x, y)
        if J.is_jump(entry):
            p = J.entry_problem(room, to_key, moved)
            if p:
                return p
        v = self.npc_view(room, moved)
        one_per_cell = ('examine', 'step', 'spawn', 'statue', 'monument', 'archive', 'jump')
        takes_slot = entry.get('kind') == 'npc' or (
            entry.get('kind') == 'raw' and _v(entry['bytes'][0]) < 0x80)
        for n in range(n_st):
            if takes_slot:
                have, cap = self.state_capacity(room, to_key, n)
                if have >= cap:
                    return f'state {n} of screen {to_key} already has {have} NPCs (hard cap {cap})'
            if entry.get('monster') is not None:
                cast = {_v(e['monster']) for e in self.npc_entries(room, to_key, n)
                        if e.get('monster') is not None}
                if _v(entry['monster']) not in cast and len(cast) >= 4:
                    return (f'state {n} of screen {to_key} already shows 4 different monsters '
                            '(the engine has 4 slots)')
            if v['kind'] in one_per_cell:
                for e in self.npc_entries(room, to_key, n):
                    w = self.npc_view(room, e)
                    if (w['x'], w['y']) == (x, y) and w['kind'] in one_per_cell:
                        return f"({x},{y}) already has a {w['kind']} (state {n})"
        return None

    def _scene_warnings(self, room, key, kind, entry, to_key, x, y):
        """Scenes that may need a look after the object left (key) / arrived."""
        out = []
        name = entry.get('actor')
        cell = self.object_pos(room, kind, entry)
        for sc in room.get('cutscenes') or []:
            if int(sc.get('screen', 0)) != int(key) or int(key) == int(to_key):
                continue
            label = sc.get('name') or sc['id']
            if kind == 'npc' and name and f'"{name}"' in json.dumps(sc.get('steps') or []):
                out.append(f"scene '{label}' (screen {key}) uses {name} — he now stands on "
                           f'screen {to_key}')
            if kind == 'exit' and entry.get('door'):
                if f'[{cell[0]}, {cell[1]}]' in json.dumps(sc.get('steps') or []):
                    out.append(f"scene '{label}' (screen {key}) walks to {cell}, where "
                               f"{self.object_label(kind, entry)} was — check it")
        for ru in room.get('state_rules') or []:
            scr = ru.get('screens')
            if kind == 'exit' and scr is not None and int(key) in [_v(s) for s in scr] \
                    and int(to_key) not in [_v(s) for s in scr] and int(key) != int(to_key):
                out.append(f'a state rule picks states on screen {key} only — screen {to_key} '
                           'has its own states')
                break
        if kind == 'npc' and int(key) != int(to_key):
            for n in range(len(self.states(room, key))):
                if any(isinstance(e, dict) and isinstance(e.get('talks_for'), dict)
                       and (int(e['talks_for'].get('x', -1)),
                            int(e['talks_for'].get('y', -1))) == cell
                       for e in self.npc_entries(room, key, n)):
                    out.append(f'a counter spot on screen {key} still talks for {cell} — move '
                               'or delete it')
                    break
        return out

    def _slot_warning(self, room, to_key, entry):
        """A named NPC must be the same NPC number in every state for scenes."""
        name = entry.get('actor')
        if not name or entry.get('kind') not in ('npc', 'raw'):
            return []
        from editor2.core import cutscene_build as CB
        try:
            _n, err = CB.Cast(room, int(to_key)).slot(name)
        except Exception:                                # noqa: BLE001
            return []
        return [err] if err else []

    def _free_actor_name(self, room, to_key, entry):
        """Rename a named NPC whose name is taken on screen to_key (scenes find NPCs by
        name, one per screen). Mutates `entry`; returns a warning or []."""
        if not entry.get('actor'):
            return []
        from editor2.core import cutscene_build as CB
        taken = set(CB.Cast(room, int(to_key)).names())
        base, k = entry['actor'], 2
        while entry['actor'] in taken:
            entry['actor'], k = f'{base} {k}', k + 1
        if entry['actor'] == base:
            return []
        return [f"named '{entry['actor']}' ('{base}' is taken on screen {to_key})"]

    # ------------------------------------------------------------ move
    def move_object(self, room_id, key, kind, entry, to_key, x=None, y=None):
        """Move the object (every state of screen `key`) to (x, y) of screen to_key —
        every state there. x / y default to its own cell. Returns warnings."""
        room = self.room(room_id)
        key, to_key = int(key), int(to_key)
        if str(to_key) not in (room.get('screens') or {}):
            raise ValueError(f'this room has no screen {to_key}')
        ox, oy = self.object_pos(room, kind, entry)
        x = ox if x is None else int(x)
        y = oy if y is None else int(y)
        rows = self.object_rows(room, key, kind, entry)
        if not rows:
            raise ValueError('the object is gone (changed since it was picked)')
        if kind == 'exit' and entry.get('door'):
            return self._move_door_to(room, entry['door'], to_key, x, y)
        lists = self.exits_of if kind == 'exit' else self.npc_entries
        tmpl = copy.deepcopy(lists(room, key, rows[0][0])[rows[0][1]])
        if key == to_key:
            # one screen: in place, like a drag (the NPC numbers stay as they are)
            if kind == 'exit':
                for n in {n for n, _i in rows}:
                    for e in self.exits_of(room, key, n):
                        if (_v(e['x']), _v(e['y'])) == (x, y) and \
                                self.exit_signature(e) != self.exit_signature(tmpl):
                            raise ValueError(f'({x},{y}) already holds an exit or door (state {n})')
                for n, i in rows:
                    e = self.exits_of(room, key, n)[i]
                    e['x'], e['y'] = x, y
            elif J.is_jump(tmpl):
                self.update_jump(room, key, rows[0][0], rows[0][1], x=x, y=y)
            else:
                for n, i in rows:                    # raw bytes, a counter spot follow along
                    self.update_npc(room, key, n, i, x=x, y=y)
            self.touch()
            return []
        p = self._object_problem(room, to_key, kind, tmpl, x, y)
        if p:
            raise ValueError(p)
        warn = self._scene_warnings(room, key, kind, tmpl, to_key, x, y)
        if kind == 'npc':
            warn += self._free_actor_name(room, to_key, tmpl)
        for n, i in sorted(rows, reverse=True):
            lists(room, key, n).pop(i)
        for n in range(len(self.states(room, to_key))):
            lists(room, to_key, n).append(self._placed(tmpl, x, y))
        self.touch()
        return warn + self._slot_warning(room, to_key, tmpl)

    def _move_door_to(self, room, did, to_key, x, y):
        end = self.door_end(did)
        if end is None or end['kind'] != 'room':
            raise ValueError('only your own doors move (a vanilla door is fixed)')
        if int(end['screen']) == to_key:
            self.move_door(did, x, y)
            return []
        p = self._object_problem(room, to_key, 'exit', end['row'], x, y)
        if p:
            raise ValueError(p)
        key = int(end['screen'])
        dx, dy = x - end['x'], y - end['y']
        tmpl = copy.deepcopy(end['row'])
        twin_tmpls, seen = [], set()
        for r, k, n, t in self._twin_rows(did):
            c = (_v(t['x']), _v(t['y']))
            if r is room and int(k) == key and c not in seen:
                seen.add(c)
                twin_tmpls.append(copy.deepcopy(t))
        warn = self._scene_warnings(room, key, 'exit', tmpl, to_key, x, y)
        for n in range(len(self.states(room, key))):
            rows = self.exits_of(room, key, n)
            rows[:] = [e for e in rows if e.get('door') != did and e.get('twin_of') != did]
        for n in range(len(self.states(room, to_key))):
            e = copy.deepcopy(tmpl)
            e['x'], e['y'] = x, y
            self.exits_of(room, to_key, n).append(e)
            for t in twin_tmpls:
                t2 = copy.deepcopy(t)
                t2['x'], t2['y'] = _v(t['x']) + dx, _v(t['y']) + dy
                self.exits_of(room, to_key, n).append(t2)
        p = self.door_partner(did)
        if p is not None:
            self._write_link(p, self.door_end(did))      # the partner arrives on the new place
        self.touch()
        return warn

    # ------------------------------------------------------------ copy
    def copy_object(self, room_id, kind, entry, to_key, x, y):
        """A copy of the object on (x, y) of screen to_key — every state there. A door
        copy is a new, unconnected door; a named NPC gets a free name. Returns
        (warnings, the new entry)."""
        room = self.room(room_id)
        to_key, x, y = int(to_key), int(x), int(y)
        if str(to_key) not in (room.get('screens') or {}):
            raise ValueError(f'this room has no screen {to_key}')
        warn = []
        if kind == 'exit' and entry.get('door'):
            src = self.door_end(entry['door'])
            if src is None or src['kind'] != 'room':
                raise ValueError('only your own doors can be copied')
            p = self._object_problem(room, to_key, 'exit', src['row'], x, y)
            if p:
                raise ValueError(p)
            names = {d['name'] for d in self.custom_doors()}
            base = f"{src['name']} copy"
            name, k = base, 2
            while name in names:
                name, k = f'{base} {k}', k + 1
            did = self.add_door(room_id, to_key, x, y, name=name)
            dx, dy = x - src['x'], y - src['y']
            seen = set()
            for r, kk, _n, t in self._twin_rows(src['id']):
                c = (_v(t['x']), _v(t['y']))
                if r is room and int(kk) == int(src['screen']) and c not in seen:
                    seen.add(c)
                    for n in range(len(self.states(room, to_key))):
                        self.exits_of(room, to_key, n).append(
                            {'x': c[0] + dx, 'y': c[1] + dy, 'twin_of': did, 'name': name})
            self.touch()
            return ['the copy is not connected yet — double-click it, then its partner'], \
                self.door_end(did)['row']
        p = self._object_problem(room, to_key, kind, entry, x, y)
        if p:
            raise ValueError(p)
        new = self._placed(entry, x, y)
        if kind == 'npc':
            warn += self._free_actor_name(room, to_key, new)
        for n in range(len(self.states(room, to_key))):
            (self.exits_of if kind == 'exit' else self.npc_entries)(room, to_key, n).append(
                copy.deepcopy(new))
        self.touch()
        return warn + self._slot_warning(room, to_key, new), new
