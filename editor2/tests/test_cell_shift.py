#!/usr/bin/env python3
"""test_cell_shift.py — editor2/core/cell_shift.py (moving a group of cells), headless.

1. CORE — on random shapes, every direction, wrap on / off: swap mode is a
   permutation of the screen (nothing lost, nothing duplicated), the selected
   cells land exactly (dx, dy) away, and the opposite move restores the screen.
   Brush mode: selected cells land, the gap is the brush, everything else stays.
   Moving off the edge without wrap is refused.
2. CANVAS (needs PySide6) — on a scratch copy of the example project, the real
   RoomCanvas: Ctrl+click builds a shape, arrow keys move it (tiles AND
   palettes), the selection follows, one undo step per move restores the
   project exactly, row / column / screen selection, wrap and brush modes.

Run: python3 editor2/tests/test_cell_shift.py
"""

import os
import random
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO)

from editor2.core.cell_shift import plan_shift, row_cells, column_cells   # noqa: E402

W, H = 10, 8
DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def apply(grid, plan, brush='B'):
    old = dict(grid)
    out = dict(grid)
    for d, s in plan.items():
        out[d] = brush if s is None else old[s]
    return out


def test_core():
    rng = random.Random(7)
    base = {(x, y): f'{x},{y}' for x in range(W) for y in range(H)}
    n = 0
    for _ in range(400):
        sel = {(rng.randrange(W), rng.randrange(H)) for _ in range(rng.randint(1, 30))}
        for dx, dy in DIRS:
            for wrap in (False, True):
                try:
                    plan, moved = plan_shift(sel, dx, dy, W, H, wrap=wrap)
                except ValueError:
                    assert not wrap
                    assert any(not (0 <= x + dx < W and 0 <= y + dy < H) for x, y in sel)
                    continue
                g = apply(base, plan)
                assert sorted(g.values()) == sorted(base.values()), 'swap must be a permutation'
                for (x, y) in sel:
                    d = ((x + dx) % W, (y + dy) % H)
                    assert g[d] == base[(x, y)], 'a selected cell did not land'
                assert moved == {((x + dx) % W, (y + dy) % H) for x, y in sel}
                back, _ = plan_shift(moved, -dx, -dy, W, H, wrap=wrap)
                assert apply(g, back) == base, 'the opposite move must restore'
                # brush mode
                plan_b, _ = plan_shift(sel, dx, dy, W, H, wrap=wrap, gap='brush')
                gb = apply(base, plan_b)
                for c in base:
                    if c in moved:
                        x, y = c
                        assert gb[c] == base[((x - dx) % W, (y - dy) % H)]
                    elif c in sel:
                        assert gb[c] == 'B', 'the gap must be the brush'
                    else:
                        assert gb[c] == base[c], 'an unselected cell changed'
                n += 1
    # a whole row with wrap rotates; the other rows are untouched
    plan, _ = plan_shift(row_cells([3]), -1, 0, W, H, wrap=True)
    g = apply(base, plan)
    assert [g[(x, 3)] for x in range(W)] == [base[((x + 1) % W, 3)] for x in range(W)]
    # a whole column moved down, no wrap: refused (the bottom cell would leave)
    try:
        plan_shift(column_cells([2]), 0, 1, W, H)
        raise AssertionError('should refuse')
    except ValueError as ex:
        assert 'bottom' in str(ex)
    # rows 0-6 moved down one: row 7 is overwritten... in swap mode it comes back to row 0
    plan, _ = plan_shift(row_cells(range(7)), 0, 1, W, H)
    g = apply(base, plan)
    assert [g[(x, 0)] for x in range(W)] == [base[(x, 7)] for x in range(W)]
    print(f'OK core: {n} random moves (swap permutation, landing, exact reverse, brush gap)')


def _setup_canvas():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print('SKIP canvas: PySide6 not installed')
        return None
    from editor2.app.main import MainWindow
    tmp = tempfile.mkdtemp(prefix='cellshift_')
    proj = os.path.join(tmp, 'proj')
    shutil.copytree(os.path.join(REPO, 'editor2', 'example-project'), proj)
    app = QApplication.instance() or QApplication(sys.argv)
    w = MainWindow()
    w.open_project(proj)
    app.processEvents()
    rt, s = w.rooms_tab, w.session
    w.tabs.setCurrentWidget(rt)
    app.processEvents()
    doc = s.doc
    room = doc.room('medal_vault')
    try:
        s.renderer.room_gfx(room)
    except RuntimeError:
        # no original ROM here: give the room its own (blank) sheet so it renders
        tid = doc.new_blank_tileset('ts_cellshift')
        rec = room['record']
        rec.pop('gfx_id', None)
        rec.pop('gfx_bank', None)
        rec['tileset'] = tid
        s.renderer.invalidate()
    rt.canvas.show_custom('medal_vault', 0)
    app.processEvents()
    return app, w, rt, s, tmp


def test_canvas():
    env = _setup_canvas()
    if env is None:
        return
    app, w, rt, s, tmp = env
    from PySide6.QtCore import Qt, QPoint
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    cv = rt.canvas
    if not cv.is_editable():
        print('SKIP canvas: medal_vault did not open editable here')
        return
    doc = s.doc
    lid = cv.lid
    # give every cell a unique metatile and palette so moves are visible
    tiles = doc.layout(lid)['tiles']
    attr_id = cv.attr_lid
    for cy in range(H):
        for cx in range(W):
            for dr in (0, 1):
                for dc in (0, 1):
                    tiles[cy * 2 + dr][cx * 2 + dc] = (cy * W + cx + dr * 2 + dc) % 256
    if attr_id:
        at = doc.layout(attr_id)['attr']
        for cy in range(H):
            for cx in range(W):
                for dr in (0, 1):
                    for dc in (0, 1):
                        at[cy * 2 + dr][cx * 2 + dc] = (cx + cy) % 4
    cv.reload()
    snap0 = doc.dumps()
    grid0 = {(x, y): cv.cell_metatile(x, y) for x in range(W) for y in range(H)}

    def cell_center(c):
        p = cv.mapFromScene(c[0] * 16 + 8, c[1] * 16 + 8)
        return QPoint(p.x(), p.y())

    def click(c, mods=Qt.NoModifier):
        from PySide6.QtTest import QTest
        QTest.mouseClick(cv.viewport(), Qt.LeftButton, mods, cell_center(c))
        app.processEvents()

    def key(k, mods=Qt.NoModifier):
        cv.keyPressEvent(QKeyEvent(QEvent.KeyPress, k, mods))
        app.processEvents()

    cv.set_tool('select')
    cv.set_zoom(2)
    app.processEvents()
    # an L shape: click, then Ctrl+click two more cells
    shape = [(2, 2), (2, 3), (3, 3)]
    click(shape[0])
    for c in shape[1:]:
        click(c, Qt.ControlModifier)
    assert cv.selected_cells() == set(shape), cv.selected_cells()
    # Ctrl+click toggles a cell off again
    click((5, 5), Qt.ControlModifier)
    click((5, 5), Qt.ControlModifier)
    assert cv.selected_cells() == set(shape)
    n0 = s.undo.index()
    key(Qt.Key_Right)
    assert s.undo.index() == n0 + 1, 'one move = one undo step'
    assert cv.selected_cells() == {(x + 1, y) for x, y in shape}, 'the selection follows'
    for x, y in shape:
        assert cv.cell_metatile(x + 1, y) == grid0[(x, y)], 'tiles + palettes moved'
    # nothing lost: the multiset of metatiles is unchanged
    now = sorted(repr(cv.cell_metatile(x, y)) for x in range(W) for y in range(H))
    assert now == sorted(repr(m) for m in grid0.values())
    key(Qt.Key_Left)
    assert all(cv.cell_metatile(*c) == grid0[c] for c in grid0), 'the opposite move restores'
    assert cv.selected_cells() == set(shape)
    key(Qt.Key_Down)
    key(Qt.Key_Down)
    assert cv.selected_cells() == {(x, y + 2) for x, y in shape}
    for _ in range(4):
        s.undo.undo()
    app.processEvents()
    assert s.undo.index() == n0
    assert doc.dumps() == snap0, 'undo restores the project exactly'
    # off the edge without wrap: refused, nothing changes
    click((0, 4))
    key(Qt.Key_Left)
    assert s.undo.index() == n0 and doc.dumps() == snap0
    # whole row 4, wrap: rotates
    cv.select_rows()
    assert cv.selected_cells() == row_cells([4])
    cv.move_wrap = True
    key(Qt.Key_Left)
    assert [cv.cell_metatile(x, 4) for x in range(W)] == \
        [grid0[((x + 1) % W, 4)] for x in range(W)]
    s.undo.undo()
    cv.move_wrap = False
    # column, brush gap
    click((6, 0))
    cv.select_columns()
    assert cv.selected_cells() == column_cells([6])
    brush = {'tiles': [7, 7, 7, 7], 'pal': 1 if attr_id else None}
    cv.set_brush(brush)
    cv.move_gap = 'brush'
    key(Qt.Key_Right)
    for y in range(H):
        assert cv.cell_metatile(7, y) == grid0[(6, y)]
        assert cv.cell_metatile(6, y)['tiles'] == [7, 7, 7, 7]
    s.undo.undo()
    cv.move_gap = 'swap'
    # whole screen down without wrap: refused; with wrap: every row moves
    key(Qt.Key_A, Qt.ControlModifier)
    assert len(cv.selected_cells()) == W * H
    key(Qt.Key_Down)
    assert doc.dumps() == snap0
    cv.move_wrap = True
    key(Qt.Key_Down)
    assert all(cv.cell_metatile(x, (y + 1) % H) == grid0[(x, y)] for x, y in grid0)
    s.undo.undo()
    cv.move_wrap = False
    app.processEvents()
    assert doc.dumps() == snap0, 'every undo restores the project exactly'
    # the toolbar menu has the commands
    names = [a.text() for a in rt.move_btn.menu().actions()]
    assert any('left' in t.lower() for t in names), names
    shutil.rmtree(tmp, ignore_errors=True)
    print('OK canvas: shape select, arrow moves (tiles + palettes), selection follows, '
          'edge refusal, row wrap, column brush gap, whole screen, exact undo')


if __name__ == '__main__':
    test_core()
    test_canvas()
