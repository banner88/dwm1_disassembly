"""cell_shift.py — move a group of cells one step left / right / up / down.

User request: "shift a group of tiles all at once, left right up and down — rows,
columns, but also custom selected shapes of multiple tiles."

Pure Python, no Qt: the canvas (editor2/app/rooms/canvas.py) turns the plan into
one undo step. A plan is {destination cell: source cell | None}. Every cell
written to is a key; None means "the gap filler" (the brush).

Rules:
  * Every selected cell moves by (dx, dy). Without wrap, a cell that would leave
    the screen stops the whole move (ValueError, nothing changes). With wrap,
    it comes back on the opposite edge, so a whole row moved left rotates.
  * The cells the selection moves ONTO are covered. The cells it moves OFF are
    the gap. gap='swap' (default): the covered cells slide into the gap, so
    nothing is lost and moving back undoes the move exactly. gap='brush': the
    gap is filled with the brush and the covered cells are overwritten.
"""

GAPS = ('swap', 'brush')


def plan_shift(cells, dx, dy, width=10, height=8, wrap=False, gap='swap'):
    """cells: iterable of (cx, cy). Returns (plan, moved_cells).

    plan: {dest (cx, cy): source (cx, cy) or None (fill with the brush)}.
    moved_cells: the selection after the move (where its cells landed).
    Raises ValueError when the move would push a cell off the screen
    (wrap=False) or the input is unusable."""
    if gap not in GAPS:
        raise ValueError(f'gap must be one of {GAPS}')
    if (dx, dy) == (0, 0):
        raise ValueError('nothing to move: the step is (0, 0)')
    sel = {(int(x), int(y)) for x, y in cells}
    if not sel:
        raise ValueError('no cells selected')
    for x, y in sel:
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError(f'cell ({x},{y}) is outside the {width}×{height} screen')

    def fwd(c):
        x, y = c[0] + dx, c[1] + dy
        if wrap:
            return x % width, y % height
        if not (0 <= x < width and 0 <= y < height):
            return None
        return x, y

    def back(c):
        x, y = c[0] - dx, c[1] - dy
        return (x % width, y % height) if wrap else (x, y)

    plan = {}
    for c in sel:
        d = fwd(c)
        if d is None:
            side = ('left' if dx < 0 else 'right') if dx else ('top' if dy < 0 else 'bottom')
            raise ValueError(f'cell {c} would leave the screen at the {side} edge '
                             '(turn on "Wrap round at the screen edge", or select less)')
        plan[d] = c
    moved = set(plan)
    covered = moved - sel                 # cells the selection lands on
    vacated = sel - moved                 # cells it leaves behind
    if gap == 'brush':
        for v in vacated:
            plan[v] = None
        return plan, moved
    # swap: a covered cell's content travels back along the move's line, past the
    # selected cells, to the first cell the selection left (its own line's gap)
    for c in covered:
        v = back(c)                       # in sel: c is the image of v
        for _ in range(len(sel) + 1):
            prev = back(v)
            if prev not in sel:
                break
            v = prev
        else:                             # a closed loop has no gap (cannot happen
            raise ValueError('internal: no gap on this line')   # when c is covered)
        assert v in vacated, (c, v)
        plan[v] = c
    return plan, moved


def row_cells(rows, width=10):
    return {(x, y) for y in rows for x in range(width)}


def column_cells(cols, height=8):
    return {(x, y) for x in cols for y in range(height)}
