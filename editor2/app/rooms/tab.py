"""tab.py — the Rooms tab, v2 (EDITOR_DESIGN §5.1; S93 → S94).

Layout:   [VANILLA rooms | CUSTOM rooms | mini-map]  |  [tool bar / state bar /
          banner / canvas / status]  |  [metatile picker / palettes / inspector]

Room model (user decision S94 — fork, don't fiddle):
  • Vanilla rooms (97 named, all rendered live, read-only). "Make editable"
    clones one into the project (extract_room.py + layouts localized) after
    a confirmation; the original is untouched.
  • Custom rooms: New (blank, on a vanilla tileset), Copy, Rename, Delete.
Every edit goes through rooms/commands.py so ⌘Z always works.
"""

import copy
import os

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QKeySequence, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QGroupBox, QLineEdit,
                               QGridLayout, QHBoxLayout, QInputDialog, QLabel, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPushButton,
                               QScrollArea, QSizePolicy, QSpinBox, QSplitter, QTabWidget,
                               QToolBar, QToolButton, QVBoxLayout, QWidget)

from editor2.core.animation import rng as ANIMR
from editor2.core import page2 as P2
from editor2.core.animation import slots as ANIM_slots
from editor2.core import tileanim as TA
from editor2.core import parking as PK
from editor2.core import place_names as PN
from editor2.app.place_picker import PlacePicker, ask_place
from editor2.core.document import val, GRID_COLS, metatile_key
from editor2.app.session import REPO
from editor2.app.rooms import commands as C
from editor2.app.rooms.canvas import RoomCanvas, metatile_at
from editor2.app.rooms.inspector import Inspector
from editor2.app.rooms.metatile_editor import MetatileEditor
from editor2.app.rooms.metatile_picker import MetatilePicker
from editor2.app.rooms.minimap import MiniMap
from editor2.app.rooms.palette_panel import PalettePanel
from editor2.app.rooms.redirect_dialog import RedirectDialog, ExitDialog
from editor2.app.rooms.door_dialog import DoorDialog
from editor2.app.rooms.tileset_map import TilesetMap
from editor2.app.rooms.tileset_dialog import TilesetDialog
from editor2.app.collapsible import Section
from editor2.app.qt_safe import combo_row_enabled            # S167


THEME_KEY = 0x100      # S122: Borrow-list data for gate theme t = THEME_KEY + t


class NewRoomDialog(QDialog):
    def __init__(self, renderer, parent=None):
        super().__init__(parent)
        self.setWindowTitle('New room')
        f = QFormLayout(self)
        self.name = QComboBox()
        self.name.setEditable(True)
        self.name.setCurrentText('New room')
        # S143: one searchable place picker, names only
        self.src = PlacePicker()
        self.src.set_entries(PN.Places([]).vanilla_entries(renderer.vanilla_rooms()))
        f.addRow('Name', self.name)
        f.addRow('Tileset / palette from', self.src)
        from PySide6.QtWidgets import QCheckBox
        self.blank = QCheckBox('start with a BLANK tileset (for imported PNG art)')
        self.blank.setToolTip('The room gets its own empty 256-slot sheet (page 1 + page 2); palette and '
                              'engine source still come from the room above.')
        f.addRow('', self.blank)
        # S122: a maze floor type of the gates as the room's tiles + colours
        from editor2.core.maze import THEME_NAMES
        self.theme = QComboBox()
        self.theme.addItem('(none — tiles from the room above)', None)
        for t, nm in enumerate(THEME_NAMES):
            self.theme.addItem(f'{t:2d}  {nm}', t)
        self.theme.setToolTip('Start on a GATE THEME: the sheet and colours of one of the 16 '
                              'maze floor types (the screens of the gates). The room gets the '
                              'theme\'s metatiles in its picker; "Maze screen…" fills a screen '
                              'with a real maze screen; Borrow adds tiles from any room.')
        self.theme.currentIndexChanged.connect(
            lambda _i: (self.src.setEnabled(self.theme.currentData() is None),
                        self.blank.setEnabled(self.theme.currentData() is None)))
        f.addRow('Or a gate theme', self.theme)
        f.addRow(QLabel('The room starts as one screen of floor. Connect it with "Add door '
                        'here…" on a cell (a vanilla door as the other end is the quickest '
                        'in-game test).'))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


class _ObjectPanels:
    """The inspector's `npc` hook (S97: 'a new selection hides the NPC
    form') now hides every object panel of the Object section (S98)."""

    def __init__(self, tab):
        self.tab = tab

    def setVisible(self, on):
        t = self.tab
        if not on:
            for p in (t.npc_panel, t.door_panel, t.tele_panel, t.spot_panel, t.statue_panel,
                      t.hint_panel, t.jump_panel):
                p.setVisible(False)
            t.npc_hint.setVisible(True)

    def isHidden(self):
        t = self.tab
        return all(p.isHidden() for p in (t.npc_panel, t.door_panel, t.tele_panel, t.spot_panel,
                                          t.statue_panel, t.hint_panel, t.jump_panel))


class RoomsTab(QWidget):
    status = Signal(str)
    gatesRequested = Signal(str)            # S100: room id -> the Gates tab
    hintsRequested = Signal()               # S158: the Breeding tab's Hints page
    HELP = ('V select · D / X add a door / examine spot on the selected cell · double-click to edit · B paint · I / right-click eyedrop · W walkability · '
            'arrows move the selected cells (⌘/Ctrl+click: any shape) · '
            'S still tile · hold H clean view · Esc select · ⌘/Ctrl+wheel or + − zoom · space-drag pan · , . state · 0-9 screen · ⌘Z undo')

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.s = session
        self.room_id = None          # custom room id, or None when viewing vanilla
        self._sel_npc = None         # S97: index of the selected NPC entry
        self.vanilla_mid = None
        self.key = 0
        self.state_idx = 0
        self._build()
        self.s.structureChanged.connect(self._on_structure)
        self.s.layoutChanged.connect(self._on_layout)
        self.s.paletteChanged.connect(lambda _p: self._refresh_side())
        self._fill_rooms()

    # ------------------------------------------------------------- build
    def _build(self):
        # ---------- left: vanilla | custom | minimap
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(4, 4, 4, 4)
        lsplit = QSplitter(Qt.Vertical)

        # S143 (ROADMAP ARC CAP4b): one search box over both lists; your rooms in
        # their AREAS (folders), the game's rooms in groups — names only
        from editor2.app.rooms.room_tree import PlaceTree
        self.room_search = QLineEdit()
        self.room_search.setPlaceholderText('Search rooms by name or area…')
        self.room_search.setClearButtonEnabled(True)
        self.room_search.textChanged.connect(self._filter_rooms)
        lv.addWidget(self.room_search)
        vbox = QWidget()
        vl = QVBoxLayout(vbox)
        vl.setContentsMargins(0, 0, 0, 0)
        self.vanilla_header = QLabel('Game rooms (read-only)')
        self.vanilla_list = PlaceTree()
        self.vanilla_list.currentItemChanged.connect(self._vanilla_picked)
        self.btn_clone = QPushButton('Make editable → clone into project')
        self.btn_clone.clicked.connect(self._clone_vanilla)
        vl.addWidget(self.vanilla_header)
        vl.addWidget(self.vanilla_list, 1)
        vl.addWidget(self.btn_clone)
        lsplit.addWidget(vbox)

        cbox = QWidget()
        cl = QVBoxLayout(cbox)
        cl.setContentsMargins(0, 0, 0, 0)
        self.rooms_header = QLabel('Your rooms')
        self.room_list = PlaceTree(droppable=True)
        self.room_list.currentItemChanged.connect(self._room_picked)
        self.room_list.itemDoubleClicked.connect(
            lambda it, _c=0: it.data(Qt.UserRole) is not None and self._rename_room())
        self.room_list.roomDropped.connect(self._room_to_area)
        self.room_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.room_list.customContextMenuRequested.connect(self._room_list_menu)
        row = QHBoxLayout()
        for text, fn, tip in (('New', self._new_room, 'Blank room on a game room\'s tileset'),
                              ('Copy', self._copy_room, 'Copy the selected room (own layouts, scripts, texts)'),
                              ('Rename', self._rename_room, 'Rename the selected room (names are unique)'),
                              ('Area…', self._area_of_room, 'Put the selected room in an area (a folder)'),
                              ('Delete', self._delete_room, 'Delete the selected room')):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        cl.addWidget(self.rooms_header)
        cl.addWidget(self.room_list, 1)
        cl.addLayout(row)
        lsplit.addWidget(cbox)
        lsplit.setSizes([260, 300])
        lv.addWidget(lsplit, 1)
        lv.addWidget(QLabel('Screens (4×4 grid — click + to add, right-click: copy / paste / '
                             'shift / remove)'))
        self.minimap = MiniMap()
        self.minimap.screenSelected.connect(self.select_screen)
        self.minimap.addScreenRequested.connect(self._add_screen)
        self.minimap.removeScreenRequested.connect(self._remove_screen)
        # S175 (ROADMAP P3.3n): bank a screen's art elsewhere in the room; shift its objects
        self.minimap.copyScreenRequested.connect(self._copy_screen)
        self.minimap.pasteScreenRequested.connect(self._paste_screen)
        self.minimap.shiftRequested.connect(self._shift_objects)
        self.minimap.ownColoursRequested.connect(self._screen_colours)       # S176
        self._screen_clip = None
        lv.addWidget(self.minimap, 0, Qt.AlignHCenter)
        srow = QHBoxLayout()
        srow.setSpacing(2)
        self.btn_copy_screen = QPushButton('Copy screen')
        self.btn_copy_screen.setToolTip('Copy screen (⌘⇧C) — the tiles, colours and stamps of '
                                        'the screen shown, in the state shown, to paste over '
                                        'another screen of this room (a backup of the art)')
        self.btn_copy_screen.clicked.connect(lambda: self._copy_screen(self.key))
        self.btn_paste_screen = QPushButton('Paste here')
        self.btn_paste_screen.setToolTip('Paste over this screen (⌘⇧V) — the copied tiles, '
                                         'colours and stamps; its NPCs, doors, triggers, jumps, '
                                         'cutscenes and scripts stay as they are')
        self.btn_paste_screen.clicked.connect(lambda: self._paste_screen(self.key))
        self.btn_paste_screen.setEnabled(False)
        srow.addWidget(self.btn_copy_screen)
        srow.addWidget(self.btn_paste_screen)
        srow.addSpacing(8)
        srow.addWidget(QLabel('Objects'))
        for txt, d, tip in (('◀', (-1, 0), 'left'), ('▶', (1, 0), 'right'),
                            ('▲', (0, -1), 'up'), ('▼', (0, 1), 'down')):
            b_ = QToolButton()
            b_.setText(txt)
            b_.setToolTip(f'Shift objects {tip} one cell — every NPC, spot, trigger, jump, door, '
                          'exit, stamp and cutscene place of this screen (every state), and every '
                          'arrival INTO it from anywhere (doors, warps, moves). Edge exits stay on '
                          'the edge. Nothing moves if something would leave the screen.')
            b_.clicked.connect(lambda _c=False, dd=d: self._shift_objects(self.key, *dd))
            srow.addWidget(b_)
        srow.addStretch(1)
        lv.addLayout(srow)
        for seq, fn in (('Ctrl+Shift+C', lambda: self._copy_screen(self.key)),
                        ('Ctrl+Shift+V', lambda: self._paste_screen(self.key))):
            a_ = QAction(self)
            a_.setShortcut(QKeySequence(seq))
            a_.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            a_.triggered.connect(fn)
            self.addAction(a_)

        # ---------- centre
        centre = QWidget()
        centre.setMinimumWidth(320)
        cv = QVBoxLayout(centre)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(2)
        # S173 (user: "Move archive button and something else button to the side arrow and
        # put eyedrops and walkability as button because those are far more important";
        # measured: at 1,512 px the one bar hid everything after + NPC — Paint, Eyedrop,
        # Walkability, Grid, Zoom): TWO rows — the tools, then the view; Statue / Monument
        # / Archive ("very situational") in the + More menu, their keys unchanged
        self.tools = QToolBar('Tools')
        self.tools.setMovable(False)
        self.tools.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.tool_group = QActionGroup(self)
        self.tool_actions = {}
        # S98 r2: Rect / Fill dropped from the bar (user: "kinda pointless")
        # — their R / F keys still work.
        for name, text, key, shown, tip in (
                ('select', 'Select', 'V', True, 'select cells and markers; drag markers to move'),
                ('paint', 'Paint', 'B', True, 'paint the picked metatile (its picture follows '
                 'the mouse before you click)'),
                ('rect', 'Rect', 'R', False, ''), ('fill', 'Fill', 'F', False, ''),
                ('pick', 'Eyedrop', 'I', True, 'copy a cell\'s metatile (also right-click)'),
                ('walk', 'Walkability', 'W', True, 'click a cell to flip wall / walkable'),
                ('still', 'Still', 'S', True, 'click a MOVING cell, choose one of its frames: '
                 'that cell stops (a new tile that never moves) — the tile is also in My '
                 'metatiles, your brush for other cells'),
                # S174 (ROADMAP P3.3m): pictures on top of the tiles (stamps.py)
                ('stamp', 'Stamp', 'T', True, 'put the picture chosen on the Stamps page on top '
                 'of the tiles (a wall torch…): click to place, drag to move, Del removes, '
                 '⌘C / ⌘V copy and paste, right-click for its light — the tiles under it are '
                 'never changed')):
            # S174: the label without its key (in the tooltip) — with the Stamp tool the row no
            # longer fitted at 1,512 px (+ More went behind »; KEY_LESSONS S173)
            a = QAction(text, self)
            a.setCheckable(True)
            a.setShortcut(QKeySequence(key))
            a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            if tip:
                a.setToolTip(f'{text} ({key}) — {tip}')
            a.triggered.connect(lambda _c, n=name: self._set_tool(n))
            self.tool_group.addAction(a)
            if shown:
                self.tools.addAction(a)
            else:
                self.addAction(a)
            self.tool_actions[name] = a
        self.tools.addSeparator()
        # S98 r2 (user design): select a cell, press Add door — the
        # door appears there; double-click it to name / connect it
        self.act_add_door = QAction('+ Door', self)
        self.act_add_door.setShortcut(QKeySequence('D'))
        self.act_add_door.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.act_add_door.setToolTip('+ Door (D) — add a door on the selected cell — then '
                                     'double-click it to name it and connect it to '
                                     'another door')
        self.act_add_door.triggered.connect(self._add_door_selected)
        self.tools.addAction(self.act_add_door)
        # S98 r2 (user: "Why is examine spot not a button?")
        self.act_add_examine = QAction('+ Examine', self)
        self.act_add_examine.setShortcut(QKeySequence('X'))
        self.act_add_examine.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.act_add_examine.setToolTip('+ Examine (X) — add an examine spot on the selected cell (a '
                                        'sign, a book, a pot…): the player presses A '
                                        'on or facing it. Double-click it to edit.')
        self.act_add_examine.triggered.connect(
            lambda: self._add_on_selected(lambda c: self._add_spot(c, 'examine')))
        self.tools.addAction(self.act_add_examine)
        # S132: + NPC on the bar too (the "Add NPC here…" button now
        # sits on the Object page, one click away)
        self.act_add_npc = QAction('+ NPC', self)
        self.act_add_npc.setShortcut(QKeySequence('N'))
        self.act_add_npc.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.act_add_npc.setToolTip('+ NPC (N) — add an NPC on the selected cell')
        self.act_add_npc.triggered.connect(lambda: self._add_on_selected(self._add_npc))
        self.tools.addAction(self.act_add_npc)
        # S154: a memorial statue (editor2/core/memorial.py, help 77)
        self.act_add_statue = QAction('+ Statue (U)', self)
        self.act_add_statue.setShortcut(QKeySequence('U'))
        self.act_add_statue.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.act_add_statue.setToolTip(
            'Add a memorial statue: its pedestal on the selected cell, the monster on the '
            'cell above. It shows a monster that won a boss battle, an arena class or '
            'Starry Night with the player and has left since (bred, released, traded). '
            'Every statue of a room a different one.')
        self.act_add_statue.triggered.connect(
            lambda: self._add_on_selected(self._add_statue))
        # S158: the breeding hints (editor2/core/hints.py, help 78)
        self.act_add_monument = QAction('+ Monument (O)', self)
        self.act_add_monument.setShortcut(QKeySequence('O'))
        self.act_add_monument.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.act_add_monument.setToolTip(
            'Add a hint MONUMENT on the selected cell (put it on your own art: a '
            'stone, a pillar): read, it teaches a breeding cross the player has not '
            'found yet — typically in a room served on gate floors.')
        self.act_add_monument.triggered.connect(
            lambda: self._add_on_selected(lambda c: self._add_hint_object(c, 'monument')))
        self.act_add_archive = QAction('+ Archive (K)', self)
        self.act_add_archive.setShortcut(QKeySequence('K'))
        self.act_add_archive.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.act_add_archive.setToolTip(
            'Add a hint ARCHIVE on the selected cell (a bookcase with a family\'s '
            'emblem): it lists the crosses of ONE family the player has unlocked.')
        self.act_add_archive.triggered.connect(
            lambda: self._add_on_selected(lambda c: self._add_hint_object(c, 'archive')))
        # S175 (ROADMAP P3.3n): a jumping point (editor2/core/jumps.py)
        self.act_add_jump = QAction('+ Jump (J)', self)
        self.act_add_jump.setShortcut(QKeySequence('J'))
        self.act_add_jump.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.act_add_jump.setToolTip(
            'Add a JUMPING POINT on the selected cell (the GreatTree cliff jump): walking onto '
            'it, the player jumps straight down to a cell of the screen below — choose where '
            'on its page. Paint the cell like a ledge so the player can see it.')
        self.act_add_jump.triggered.connect(lambda: self._add_on_selected(self._add_jump))
        self.more_btn = QToolButton()
        self.more_btn.setText('+ More')
        self.more_btn.setStyleSheet('QToolButton::menu-indicator { image: none; }')
        self.more_btn.setPopupMode(QToolButton.InstantPopup)
        self.more_btn.setToolTip('Add on the selected cell: a Jump (J), a memorial Statue (U), '
                                 'a breeding-hint Monument (O) or Archive (K)')
        mm = QMenu(self.more_btn)
        mm.setToolTipsVisible(True)
        for a in (self.act_add_jump, self.act_add_statue, self.act_add_monument,
                  self.act_add_archive):
            mm.addAction(a)
            self.addAction(a)               # the keys work without opening the menu
        self.more_btn.setMenu(mm)
        self.tools.addWidget(self.more_btn)
        self.tools.addWidget(self._build_move_button())
        self.tool_actions['select'].setChecked(True)
        for seq, fn in ((',', lambda: self.select_state(self.state_idx - 1)),
                        ('.', lambda: self.select_state(self.state_idx + 1)),
                        ('PgUp', lambda: self.select_state(self.state_idx - 1)),
                        ('PgDown', lambda: self.select_state(self.state_idx + 1))):
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            a.triggered.connect(fn)
            self.addAction(a)
        for k in range(10):
            a = QAction(self)
            a.setShortcut(QKeySequence(str(k)))
            a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            a.triggered.connect(lambda _c, kk=k: self._jump_screen(kk))
            self.addAction(a)
        self.tools.addSeparator()
        self.brush_label = QLabel('  brush: none  ')
        self.tools.addWidget(self.brush_label)
        cv.addWidget(self.tools)

        # ---- S173: the view row (overlays, clean view, animation preview, zoom, windows)
        self.view_bar = QToolBar('View')
        self.view_bar.setMovable(False)
        self.view_bar.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.layer_buttons = {}
        for name, text, tip in (('grid', 'Grid', 'cell grid (16px) + subtile grid — off = the '
                                 'tiles side by side with nothing between them'),
                                ('attr', 'Palettes', 'palette-slot overlay per cell'),
                                ('walk', 'Walk', 'walkability overlay: red = wall'),
                                ('markers', 'Markers', 'NPC / spawn / exit markers'),
                                ('anim', 'Anim', 'outline the tiles this room animates in game '
                                 '(dashed teal) — vanilla: the room\'s own animation; custom: '
                                 'the inspector\'s "Animated tiles" setting'),
                                ):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.setCheckable(True)
            b.setChecked(name in ('grid', 'markers', 'anim'))
            b.toggled.connect(lambda on, n=name: self.canvas.set_layer(n, on))
            if name == 'walk':
                # S98 r2 (user: "Why can I no longer change walkability by
                # clicking walk button and click on a tile?"): the Walk
                # button IS the walkability mode now — on = Walkability tool
                # (click a cell to flip wall / walkable), off = back to Select
                b.setToolTip('Walkability: click a cell to flip wall / walkable (red = wall). '
                             'Same as the W tool.')
                b.clicked.connect(self._walk_button)
            else:
                # S173: the Walkability tool on the tools row IS this button (S98 r2) —
                # not shown twice; kept in sync by _tool_changed
                self.view_bar.addWidget(b)
            self.layer_buttons[name] = b
        # S173 (user: "Allow removal of grid (toggle) so I can see how it all fits together
        # neatly"): Clean = the art only — no grid, markers, outlines or selection
        self.clean_btn = QToolButton()
        self.clean_btn.setText('Clean')
        self.clean_btn.setCheckable(True)
        self.clean_btn.setToolTip('Clean view: only the art — no grid, markers, outlines or '
                                  'selection. Or HOLD H on the canvas for a quick look.')
        self.clean_btn.toggled.connect(lambda on: self.canvas.set_clean(on))
        self.view_bar.addWidget(self.clean_btn)
        # S99 (user: "Can preview animation (maybe button or something so it
        # doesnt take up right hand side room unless used)"): one toggle
        self.play_btn = QToolButton()
        self.play_btn.setText('▶ Play')
        self.play_btn.setCheckable(True)
        self.play_btn.setToolTip('Play this room\'s tile animation on the canvas at game '
                                 'speed (water, torches, swirls…). Measured from the game '
                                 '(ROOM_DATA_FORMAT "Animated tiles").')
        self.play_btn.toggled.connect(self._play_toggled)
        self.view_bar.addWidget(self.play_btn)
        from editor2.app.rooms.canvas import ZOOMS, zoom_text
        self._zooms = ZOOMS
        zout = QToolButton()
        zout.setText('−')
        zout.setToolTip('Zoom out (−, or ⌘/Ctrl + wheel, or pinch)')
        zout.clicked.connect(lambda: self.canvas.zoom_step(-1))
        self.view_bar.addWidget(zout)
        self.zoom_box = QComboBox()
        self.zoom_box.addItems([zoom_text(z) for z in ZOOMS])
        self.zoom_box.setToolTip('Zoom (1× = the Game Boy\'s own size). Half steps are '
                                 'sharp on a Retina screen.')
        self.zoom_box.currentIndexChanged.connect(
            lambda i: i >= 0 and self.canvas.set_zoom(self._zooms[i]))
        self.view_bar.addWidget(self.zoom_box)
        zin = QToolButton()
        zin.setText('+')
        zin.setToolTip('Zoom in (+, or ⌘/Ctrl + wheel, or pinch)')
        zin.clicked.connect(lambda: self.canvas.zoom_step(1))
        self.view_bar.addWidget(zin)
        zfit = QToolButton()
        zfit.setText('Fit')
        zfit.setToolTip('The biggest zoom at which the whole screen fits')
        zfit.clicked.connect(lambda: self.canvas.fit_zoom())
        self.view_bar.addWidget(zfit)
        self.view_bar.addSeparator()
        # S173 (user: "Whole room view - yes. Reference window - YES")
        self.room_view_btn = QToolButton()
        self.room_view_btn.setText('Whole room')
        self.room_view_btn.setToolTip('Every screen of this room joined into one picture '
                                      '(the screen edges marked) — click a screen to edit it')
        self.room_view_btn.clicked.connect(self._open_room_view)
        self.view_bar.addWidget(self.room_view_btn)
        self.ref_btn = QToolButton()
        self.ref_btn.setText('Reference')
        self.ref_btn.setToolTip('Open any room — the game\'s or yours — in a window of its '
                                'own beside the editor, to look at while you build')
        self.ref_btn.clicked.connect(self._open_reference)
        self.view_bar.addWidget(self.ref_btn)
        cv.addWidget(self.view_bar)

        sb = QHBoxLayout()
        sb.setContentsMargins(6, 0, 6, 0)
        self.screen_label = QLabel('Screen 0')
        self.screen_label.setStyleSheet('font-weight: bold;')
        sb.addWidget(self.screen_label)
        sb.addSpacing(16)
        sb.addWidget(QLabel('State'))
        self.state_prev = QToolButton()
        self.state_prev.setText('◀')
        self.state_prev.clicked.connect(lambda: self.select_state(self.state_idx - 1))
        self.state_box = QComboBox()
        self.state_box.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.state_box.setMinimumContentsLength(18)
        self.state_box.currentIndexChanged.connect(self._state_box_changed)
        self.state_next = QToolButton()
        self.state_next.setText('▶')
        self.state_next.clicked.connect(lambda: self.select_state(self.state_idx + 1))
        sb.addWidget(self.state_prev)
        sb.addWidget(self.state_box)
        sb.addWidget(self.state_next)
        self.state_add = QToolButton()
        self.state_add.setText('+ State')        # S173: short labels — the row fits
        self.state_add.setToolTip('Add a state to this screen (a copy of this one, with or '
                                  'without its own layout, or an empty one)')
        self.state_add.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(self.state_add)
        m.addAction('Duplicate this state (shares layout)', lambda: self._add_state(True, False))
        m.addAction('Duplicate this state with its OWN layout copy', lambda: self._add_state(True, True))
        m.addAction('Empty state (no NPCs / exits)', lambda: self._add_state(False, False))
        self.state_add.setMenu(m)
        self.state_del = QToolButton()
        self.state_del.setText('− State')
        self.state_del.setToolTip('Remove the state shown')
        self.state_del.clicked.connect(self._remove_state)
        sb.addWidget(self.state_add)
        sb.addWidget(self.state_del)
        # S144 (ROADMAP ARC CAP4c; user: "select states and play with states, vanilla and
        # custom"): keep only some states of every screen, pick the one each starts in
        self.state_keep = QToolButton()
        self.state_keep.setText('Keep…')
        self.state_keep.setToolTip(
            'Keep states… — choose which states every screen of this room keeps and the one it starts in — '
            'the room\'s scripts follow the new numbers; a state the room\'s own scripts '
            'switch to is remembered by a flag (it stays after a save). A copy of a game '
            'room can also answer its talk at a moment of the original story.')
        self.state_keep.clicked.connect(self._keep_states)
        sb.addWidget(self.state_keep)
        # S122: this screen/state starts from a real maze screen of the gates
        self.maze_btn = QToolButton()
        self.maze_btn.setText('Maze…')
        self.maze_btn.setToolTip('Maze screen… — replace this screen (this state) with one of the gates\' maze '
                                 'screens — tiles and palette slots. Best in a room on a gate theme '
                                 '(New room / Change tileset → a gate theme). Undo restores it.')
        self.maze_btn.clicked.connect(self._maze_screen)
        sb.addWidget(self.maze_btn)
        sb.addStretch(1)
        # S132 (user: "Really need a 'play this room' … Then you immediately enter
        # room from editor"): ▶ Play here = build if needed, then the game from the
        # selected cell with the game state of the Play dialog (▾)
        self.play_here_btn = QToolButton()
        self.play_here_btn.setText('▶ Play here')
        self.play_here_btn.setPopupMode(QToolButton.MenuButtonPopup)
        self.play_here_btn.setStyleSheet('QToolButton { font-weight: bold; color: #7fe07f; }')
        self.play_here_btn.setToolTip(
            'Play the game in this room from the selected cell (F5) — with the game state '
            'set in ▾ Game state… (a story point with a team, your save, or by hand). Builds '
            'first when the project changed.')
        pm = QMenu(self.play_here_btn)
        pm.addAction('▶ Play here now (F5)', self._play_here_now)
        pm.addAction('Game state…', self._play_setup)
        self.play_here_btn.setMenu(pm)
        self.play_here_btn.clicked.connect(self._play_here_now)
        a = QAction(self)
        a.setShortcut(QKeySequence('F5'))
        a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        a.triggered.connect(self._play_here_now)
        self.addAction(a)
        sb.addWidget(self.play_here_btn)
        sb.addSpacing(8)          # S173: ▶ Play (the animation preview) is on the view row
        self.cap_label = QLabel('')
        sb.addWidget(self.cap_label)
        cv.addLayout(sb)
        self.shown_when = QLabel('')
        self.shown_when.setStyleSheet('color: #7fe07f; padding: 0 6px;')
        self.shown_when.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.shown_when.setToolTip('State rules that select this state (inspector → '
                                   'State rules). Rules run every time a screen loads.')
        cv.addWidget(self.shown_when)

        self.banner = QLabel('')
        self.banner.setStyleSheet('background: #5a4a10; color: #ffe08a; padding: 4px;')
        self.banner.setVisible(False)
        self.banner.setWordWrap(True)
        self.banner.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        cv.addWidget(self.banner)

        self.canvas = RoomCanvas(self.s)
        self.canvas.hoverInfo.connect(self._hover)
        self.canvas.brushPicked.connect(self._brush_picked)
        self.canvas.markerSelected.connect(self._marker_selected)
        self.canvas.objectMenuRequested.connect(self._object_menu)
        self.canvas.objectClipRequested.connect(self._object_clip)
        self.canvas.objectPasteRequested.connect(self._object_paste)
        self._obj_clip = None          # {'mode': 'cut'|'copy', 'room_id', 'key', 'kind', 'entry', 'label'}
        self.canvas.markerMoveRequested.connect(self._move_marker)
        self.canvas.cellSelected.connect(self._cell_selected)
        self.canvas.walkFlipRequested.connect(self._flip_walk)
        self.canvas.zoomChanged.connect(self._zoom_changed)
        self.canvas.stillRequested.connect(self._still_cell)            # S173
        # S174: the Stamp tool
        self.canvas.stampPlaceRequested.connect(self._stamp_place)
        self.canvas.stampSelected.connect(self._stamp_selected)
        self.canvas.stampMoveRequested.connect(self._stamp_move)
        self.canvas.stampDeleteRequested.connect(self._stamp_delete)
        self.canvas.stampCopyRequested.connect(self._stamp_copy)
        self.canvas.stampPasteRequested.connect(self._stamp_paste)
        self.canvas.stampMenuRequested.connect(self._stamp_menu)
        self._stamp_clip = None
        self.canvas.cleanChanged.connect(self._clean_changed)          # S173
        self._zoom_changed(self.canvas.zoom())
        self.canvas.editRequested.connect(self._edit_requested)
        self.canvas.markerActivated.connect(self._marker_activated)
        self.canvas.cellActivated.connect(self._animate_cell)
        self.canvas.cellsSelected.connect(self._cells_selected)
        self.canvas.toolChanged.connect(self._tool_changed)
        cv.addWidget(self.canvas, 1)
        self.status_line = QLabel(self.HELP)
        self.status_line.setStyleSheet('color: #bbb; padding: 2px 6px;')
        self.status_line.setToolTip(self.HELP)
        # S94b (user report: maximised window slid off-screen when hovering
        # the right pane): a QLabel's minimum width follows its text, and
        # hover strings are long — the growing minimum pushed the whole
        # window wider than the screen. Ignored = never asks for width.
        self.status_line.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status_line.setMinimumWidth(0)
        cv.addWidget(self.status_line)

        # ---------- right: ONE page at a time behind sideways tabs (S132; user:
        # "right panel is annoying as fuck to scroll through" → "sideways tabs
        # going up/down"). Was: five foldable sections in a splitter (S96-S100).
        from editor2.app.side_rail import SideRail
        right = QWidget()
        right.setMinimumWidth(400)
        right.setMaximumWidth(680)
        rv = QVBoxLayout(right)
        rv.setContentsMargins(2, 2, 2, 2)
        self.rail = SideRail('rooms')
        rv.addWidget(self.rail)
        self._vocab_cache = {}
        self.picker_tabs = QTabWidget()
        # tab 1 — this room's tiles + my metatiles
        self.picker = MetatilePicker(sections=('found', 'custom'))
        self.picker.brushSelected.connect(self._brush_selected)
        self.picker.hoverInfo.connect(self._hover)
        self.picker.hoverMetatile.connect(self._picker_hover_mt)        # S173: where it is used
        self.picker.editRequested.connect(self._edit_metatile)
        self.picker.removeRequested.connect(self._remove_metatile)
        self.picker.parkedPicked.connect(self._unpark)              # S171 r5
        self.picker.parkedRemove.connect(self._delete_parked)
        self.picker.copyInRow.connect(self._copy_in_row)            # S171 r6
        self.picker.parkedCopyInRow.connect(self._parked_copy_in_row)
        pscroll = QScrollArea()
        pscroll.setWidgetResizable(True)
        pscroll.setWidget(self.picker)
        self.picker_tabs.addTab(pscroll, 'This room')
        # tab 2 — borrow from another room (S95: separated on user request)
        btab = QWidget()
        bl = QVBoxLayout(btab)
        bl.setContentsMargins(0, 0, 0, 0)
        # S171 r3 (user: "Borrow should show my custom rooms … its an enormous giant
        # unalphabetized list at least have 2 drop downs, 1 for custom 1 for vanilla"):
        # YOUR rooms and the GAME's rooms (+ the gate themes), each A-Z; picking in one
        # list clears the other
        tip = ('Show another room\'s tiles, drawn with THIS room\'s palettes. Same tileset: '
               'click = brush. Other tileset: click imports the 4 subtiles into this room\'s '
               'tileset.')
        frow = QGridLayout()
        frow.addWidget(QLabel('Your room:'), 0, 0)
        self.foreign_custom = QComboBox()
        self.foreign_custom.setToolTip(tip + ' Your own rooms, A-Z.')
        self.foreign_custom.currentIndexChanged.connect(lambda _i: self._foreign_picked('custom'))
        frow.addWidget(self.foreign_custom, 0, 1)
        frow.addWidget(QLabel('Game room:'), 1, 0)
        self.foreign_box = QComboBox()
        self.foreign_box.setToolTip(tip + ' The game\'s rooms and the 16 gate themes, A-Z.')
        self.foreign_box.currentIndexChanged.connect(lambda _i: self._foreign_picked('vanilla'))
        frow.addWidget(self.foreign_box, 1, 1)
        for b in (self.foreign_custom, self.foreign_box):
            b.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            b.setMinimumContentsLength(18)
            b.setMaxVisibleItems(30)
        frow.setColumnStretch(1, 1)
        bl.addLayout(frow)
        # S171 r4 (ROADMAP P3.3i — user: "if you import a sort of similar looking tileset the
        # colours are fairly random … It does NOT work well if you are ADDING it to an
        # existing room"): tiles come in with their REAL colours matched to this room's rows;
        # a picture (PNG) is a source too; several at once
        mrow = QHBoxLayout()
        self.borrow_match = QCheckBox('Match colours')
        self.borrow_match.setChecked(True)
        self.borrow_match.setToolTip(
            'Ticked: the tiles show in their OWN colours, and an import puts each 8x8 piece in '
            'the row of this room whose colours look closest (its pixels renumbered to them); '
            'the editor remembers the real colours for Palettes → Re-plan colours. Unticked: the '
            'old way — colour numbers and rows copied as they are (and a tile the source room '
            'animates keeps moving).')
        self.borrow_match.toggled.connect(lambda _on: self._refresh_foreign())
        mrow.addWidget(self.borrow_match)
        # S171 r6 (user: "I may want some tiles to be 1 colour and some other tiles to be a
        # different (palette-compatible) colour"): which row(s) an import may take
        self.borrow_rows = QComboBox()
        self.borrow_rows.addItem('into the closest row', None)
        for r in range(4):
            self.borrow_rows.addItem(f'into row {r}', r)
        self.borrow_rows.setToolTip(
            'Where matched tiles go: each 8x8 piece into the row of this room that looks '
            'closest, or every piece into the row you pick. Either way each colour of the art '
            'takes its own colour number — shapes are never merged.')
        self.borrow_rows.currentIndexChanged.connect(lambda _i: self._borrow_preview_changed())
        crow = QHBoxLayout()
        crow.addWidget(QLabel('colours'))
        crow.addWidget(self.borrow_rows)
        self.borrow_preview = QCheckBox('show as they will look here')
        self.borrow_preview.setToolTip('Draw the tiles (and picture cells) as they will look in '
                                       'this room after the import — the rows chosen on the left.')
        self.borrow_preview.toggled.connect(lambda _on: self._borrow_preview_changed())
        crow.addWidget(self.borrow_preview)
        crow.addStretch(1)
        self.borrow_png_btn = QPushButton('A picture (PNG)…')
        self.borrow_png_btn.setToolTip('Borrow cells of a PNG straight into this room — no '
                                       'helper room needed (colours matched).')
        self.borrow_png_btn.clicked.connect(lambda: self._borrow_png())
        mrow.addWidget(self.borrow_png_btn)
        mrow.addStretch(1)
        bl.addLayout(mrow)
        bl.addLayout(crow)
        self.picker_foreign = MetatilePicker(sections=('foreign',))
        self.picker_foreign.brushSelected.connect(self._foreign_brush)
        self.picker_foreign.hoverInfo.connect(self._hover)
        self.picker_foreign.importRequested.connect(self._import_metatile)
        self.picker_foreign.foreignSelection.connect(self._borrow_selection)
        self._fscroll = fscroll = QScrollArea()
        fscroll.setWidgetResizable(True)
        fscroll.setWidget(self.picker_foreign)
        bl.addWidget(fscroll, 1)
        from editor2.app.rooms.png_source import PngCells
        self.png_box = QWidget()
        pv = QVBoxLayout(self.png_box)
        pv.setContentsMargins(0, 0, 0, 0)
        self.png_head = QLabel('')
        self.png_head.setWordWrap(True)
        pv.addWidget(self.png_head)
        pr = QHBoxLayout()
        self.png_auto = QCheckBox('grid found by itself')
        self.png_auto.setChecked(True)
        self.png_auto.setToolTip('Each panel of the picture on its own best 16-px grid (as the '
                                 'Import art tab proposes). Untick to set the offset yourself.')
        self.png_auto.toggled.connect(lambda _on: self._png_recut())
        pr.addWidget(self.png_auto)
        self.png_ox, self.png_oy = QSpinBox(), QSpinBox()
        for sp, lab in ((self.png_ox, 'x'), (self.png_oy, 'y')):
            sp.setRange(0, 15)
            sp.valueChanged.connect(lambda _v: self._png_recut())
            pr.addWidget(QLabel(lab))
            pr.addWidget(sp)
        self.png_walk = QComboBox()
        self.png_walk.addItem('walkable', True)
        self.png_walk.addItem('wall', False)
        self.png_walk.setToolTip('the side the imported cells go to (the bottom-right piece '
                                 'decides walkability)')
        pr.addWidget(self.png_walk)
        pr.addStretch(1)
        pv.addLayout(pr)
        self.png_cells = PngCells()
        self.png_cells.importRequested.connect(self._png_import)
        self.png_cells.selectionChanged.connect(self._borrow_selection)
        self.png_cells.hoverInfo.connect(self._hover)
        pscroll2 = QScrollArea()
        pscroll2.setWidgetResizable(True)
        pscroll2.setWidget(self.png_cells)
        pv.addWidget(pscroll2, 1)
        self.png_box.hide()
        bl.addWidget(self.png_box, 1)
        srow = QHBoxLayout()
        self.borrow_sel_btn = QPushButton('Import the selected (0)')
        self.borrow_sel_btn.setToolTip('Ctrl / Shift + click tiles above to select several; '
                                       'they come in as one undo step')
        self.borrow_sel_btn.setEnabled(False)
        self.borrow_sel_btn.clicked.connect(self._import_selected)
        srow.addWidget(self.borrow_sel_btn)
        srow.addStretch(1)
        bl.addLayout(srow)
        self._png = None                 # (path, PIL image) of the picture shown
        self.picker_tabs.addTab(btab, 'Borrow')
        # tab 3 — the tileset's 256 slots (P3.3c, S96; S168: page 1 + page 2)
        self.tileset_map = TilesetMap()
        self.tileset_map.hoverInfo.connect(self._hover)
        self.tileset_map.highlightTile.connect(self._highlight_tile)
        self.tileset_map.releaseToggled.connect(self._release_vocab)
        self.tileset_map.ownCopyRequested.connect(self._own_tileset)
        self.tileset_map.purgeRequested.connect(self._purge_metatiles)
        tscroll = QScrollArea()
        tscroll.setWidgetResizable(True)
        tscroll.setWidget(self.tileset_map)
        self.picker_tabs.addTab(tscroll, 'Tileset')
        # tab 4 — Animate (S102; was S99 r3 "Make animated"): the room's own
        # animated tiles, made from scratch (core/tileanim.py, bank $6C)
        from editor2.app.rooms.animate_tab import AnimateTab
        self.animate_tab = AnimateTab()
        self.animate_tab.createRequested.connect(self._tanim_create)
        self.animate_tab.replaceRequested.connect(self._tanim_replace)
        self.animate_tab.removeRequested.connect(self._tanim_remove)
        self.animate_tab.useSelectionRequested.connect(self._tanim_use_selection)
        self.animate_tab.importRequested.connect(self._tanim_import_png)      # S173 r3
        self.animate_tab.showRequested.connect(self._tanim_show)
        self.animate_tab.stillRequested.connect(self._make_still)
        self.animate_tab.status.connect(self.status_line.setText)
        ascroll = QScrollArea()
        ascroll.setWidgetResizable(True)
        ascroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        ascroll.setWidget(self.animate_tab)
        self.picker_tabs.addTab(ascroll, 'Animate')
        self._anim_scroll = ascroll
        # tab 5 — Draw (S132, user: "Allow editing tiles by pixel - maybe past the
        # animate button"): paint a metatile; redraw it everywhere or save it new
        from editor2.app.rooms.draw_tab import DrawTab
        self.draw_tab = DrawTab()
        self.draw_tab.loadCellRequested.connect(self._draw_load_cell)
        self.draw_tab.loadBrushRequested.connect(self._draw_load_brush)
        self.draw_tab.blankRequested.connect(self._draw_blank)
        self.draw_tab.everywhereRequested.connect(self._draw_everywhere)
        self.draw_tab.newRequested.connect(self._draw_new)
        self.draw_tab.status.connect(self.status_line.setText)
        self.draw_tab.editColoursRequested.connect(                      # S176
            lambda: self.rail.show_page('palettes'))
        dscroll = QScrollArea()
        dscroll.setWidgetResizable(True)
        dscroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        dscroll.setWidget(self.draw_tab)
        self.picker_tabs.addTab(dscroll, 'Draw')
        self._draw_scroll = dscroll
        self.picker_tabs.setMinimumHeight(120)
        self.sec_tiles = self.rail.add_page(
            'tiles', 'Tiles', self.picker_tabs, scroll=False,
            tip='Metatiles to paint with (click = brush · corner dot: red wall / green '
                'walkable), Borrow from other rooms, the Tileset, Animate, Draw')
        # S174 (ROADMAP P3.3m): the stamp library + the selected stamp's light
        from editor2.app.rooms.stamps_panel import StampsPanel
        self.stamps_panel = StampsPanel()
        self.stamps_panel.importRequested.connect(self._stamp_import)
        self.stamps_panel.chosen.connect(self._stamp_chosen)
        self.stamps_panel.renameRequested.connect(self._stamp_rename)
        self.stamps_panel.replaceRequested.connect(self._stamp_replace)        # S176
        self.stamps_panel.removeRequested.connect(self._stamp_remove_lib)
        self.stamps_panel.speedChanged.connect(self._stamp_speed)
        self.stamps_panel.litToggled.connect(lambda on: self._stamp_set_light(lit=on))
        self.stamps_panel.lightChosen.connect(lambda c: self._stamp_set_light(light=c))
        self.stamps_panel.deleteRequested.connect(
            lambda: self.canvas.stamp_sel is not None and self._stamp_delete(self.canvas.stamp_sel))
        self.stamps_panel.showToggled.connect(lambda on: self.canvas.set_layer('stamps', on))
        self.stamps_panel.copyRequested.connect(
            lambda: self.canvas.stamp_sel is not None and self._stamp_copy(self.canvas.stamp_sel))
        self.sec_stamps = self.rail.add_page(
            'stamps', 'Stamps', self.stamps_panel,
            tip='Pictures on top of the tiles (a wall torch…): import, choose, then the Stamp '
                'tool (T)')
        palbox = QWidget()
        pl = QVBoxLayout(palbox)
        pl.setContentsMargins(6, 6, 6, 6)
        _pl_head = QLabel('<b>BG palettes</b> — double-click a colour to edit; click a row '
                          'to paint palette slots (Palettes layer)')
        _pl_head.setWordWrap(True)
        pl.addWidget(_pl_head)
        # S176 (user: "I WAS UNDER THE IMPRESSION PALETTE WAS FIRMLY FIXED FOR ALL ROOMS OF A
        # MULTISTAGE ROOM! Please allow per-screen palette! … Make it explicit visually"):
        # WHOSE colours the rows below are — the whole room's, or this screen's own — said in
        # a coloured strip, with the one button that switches
        self.pal_scope = QLabel('')
        self.pal_scope.setWordWrap(True)
        self.pal_scope.setTextFormat(Qt.RichText)
        pl.addWidget(self.pal_scope)
        srow = QHBoxLayout()
        self.btn_screen_own = QPushButton('Give this screen its own colours')
        self.btn_screen_own.setToolTip(
            'This screen gets a copy of the colours it shows now — nothing looks different '
            'until you change a row here. The other screens of the room keep the room\'s '
            'colours. (An 8×8 tile still draws with one of 4 rows; this gives THIS screen its '
            'own 4.)')
        self.btn_screen_own.clicked.connect(lambda: self._screen_colours(self.key, True))
        self.btn_screen_room = QPushButton('Use the room\'s colours again')
        self.btn_screen_room.setToolTip('Drop this screen\'s own colours: it draws with the '
                                        'room\'s rows again (⌘Z brings them back)')
        self.btn_screen_room.clicked.connect(lambda: self._screen_colours(self.key, False))
        srow.addWidget(self.btn_screen_own)
        srow.addWidget(self.btn_screen_room)
        srow.addStretch(1)
        pl.addLayout(srow)
        self.pal_scroll_warn = QLabel('')
        self.pal_scroll_warn.setWordWrap(True)
        self.pal_scroll_warn.setStyleSheet('color: #ff9a50;')
        self.pal_scroll_warn.setVisible(False)
        self.palettes = PalettePanel()
        self.palettes.colorEdited.connect(self._color_edited)
        self.palettes.hoverInfo.connect(self._hover)
        self.palettes.makeEditableRequested.connect(self._palette_make_editable)
        pl.addWidget(self.palettes, 0, Qt.AlignLeft)
        pl.addWidget(self.pal_scroll_warn)
        prow = QHBoxLayout()
        self.pal_sys = QCheckBox('show system 4-7')
        self.pal_sys.setToolTip('Slots 4-7 are the shared system palettes (HUD, menus, '
                                'monsters) — shown read-only.')
        self.pal_sys.toggled.connect(self.palettes.set_show_system)
        self.pal_free1 = QCheckBox('own colour 1')
        self.pal_free1.setToolTip(
            'Colour 1 of slots 0-3 is normally forced to cream ($6BFF) by the engine. '
            'Ticked, this palette keeps its own colour 1 in this custom room '
            '(FreeColor1Hook, S96) — three colours of your own per slot.')
        self.pal_free1.toggled.connect(self._free1_toggled)
        prow.addWidget(self.pal_sys)
        prow.addWidget(self.pal_free1)
        prow.addStretch(1)
        pl.addLayout(prow)
        self.pal_stamps = QLabel('')               # S174 r2: the rows stamps use
        self.pal_stamps.setWordWrap(True)
        self.pal_stamps.setStyleSheet('color: #f0c060;')
        self.pal_stamps.setVisible(False)
        pl.addWidget(self.pal_stamps)
        # S132 (user: "borrow palette from any other room without having to
        # recreate it"): any room / screen / step / gate theme, whole or by rows
        self.btn_borrow_pal = QPushButton('Borrow palette from another room…')
        self.btn_borrow_pal.setToolTip('Take the colours of any room — yours, a game room (any '
                                       'screen and step), or a gate theme — for this room, this '
                                       'screen only, or just some rows. Preview first.')
        self.btn_borrow_pal.clicked.connect(self._borrow_palette)
        pl.addWidget(self.btn_borrow_pal)
        # S171 r4 (ROADMAP P3.3i — user: "there is no way to re-roll the colour allocation
        # or change it"): plan the room's 4 rows again from the tiles' real colours
        self.btn_replan = QPushButton('Re-plan colours… (re-roll)')
        self.btn_replan.setToolTip('Work out the 4 rows that draw this room\'s tiles best (their '
                                   'real colours, when the editor knows them), see several '
                                   'plans side by side, keep rows you like, re-roll the rest.')
        self.btn_replan.clicked.connect(self._replan_colours)
        pl.addWidget(self.btn_replan)
        self._palbox_layout = pl              # the inspector's palette combos go here
        self.sec_pal = self.rail.add_page(
            'palettes', 'Palettes', palbox,
            tip='The room\'s BG palettes: edit colours, borrow another room\'s, pick the '
                'palette of the room or of this screen / state')
        self.inspector = Inspector()
        self.inspector.thresholdEdited.connect(self._threshold_edited)
        self.inspector.paletteChosen.connect(self._palette_chosen)
        self.inspector.animationChosen.connect(self._animation_chosen)
        self.animate_tab.attach_vanilla_controls(self.inspector.r_anim,
                                                 self.inspector.r_anim_note)
        self.inspector.localizeRequested.connect(self._localize)
        self.inspector.nameEdited.connect(self._rename_to)
        self.inspector.areaEdited.connect(
            lambda a: self.room_id and self._room_to_area(self.room_id, a))
        self.inspector.addRedirectRequested.connect(self._add_redirect)
        self.inspector.removeRedirectRequested.connect(self._remove_redirect)
        self.inspector.routeDoorRequested.connect(self._route_door)
        self.inspector.portalGateRequested.connect(self._portal_to_gate)   # S117
        self.inspector.statePaletteChosen.connect(self._state_palette_chosen)
        self.inspector.screenMusicChosen.connect(self._screen_music_chosen)     # S175
        self.inspector.s_music_pick.rom_path = lambda: self.s.settings.value('rom/path')
        self.inspector.addExitRequested.connect(self._add_exit)
        self.inspector.removeExitRequested.connect(self._remove_exit)
        self.inspector.tilesetChangeRequested.connect(self._change_tileset)
        # S97: NPC inspector (P3.5) + state rules (P3.5a)
        self.inspector.addNpcRequested.connect(self._add_npc)
        # S98 (P3.7): doors, examine spots / step triggers
        self.inspector.addDoorRequested.connect(self._add_door)
        self.inspector.addSpotRequested.connect(self._add_spot)
        self.inspector.removeDoorRequested.connect(self._remove_door)
        self.inspector.goDoorRequested.connect(self._go_door_here)
        self.inspector.rules.rulesEdited.connect(self._rules_edited)
        self.inspector.rules.followEdited.connect(self._follow_edited)
        # S100 (P3.7b part 1): rooms served as gate floors
        gg = self.inspector.gate_group
        gg.arrivalHereRequested.connect(self._gate_arrival_here)
        gg.arrivalClearRequested.connect(
            lambda: self._gate_room_op('Clear gate arrival', lambda doc, r: doc.clear_gate_arrival(r)))
        gg.canSaveToggled.connect(
            lambda on: self._gate_room_op('Saving allowed' if on else 'No saving here',
                                          lambda doc, r: doc.set_can_save(r, on)))
        gg.encounterModeChosen.connect(
            lambda m: self._gate_room_op(f'Battles: {m}', lambda doc, r: doc.set_encounter_mode(r, m)))
        gg.musicChosen.connect(
            lambda v: self._gate_room_op(f'Room music: {v or "none"}',
                                         lambda doc, r: doc.set_room_music(r, v)))
        gg.openGatesRequested.connect(lambda: self.gatesRequested.emit(self.room_id or ''))
        gg.arrivalConversationRequested.connect(self._arrival_conversation)   # S101
        self.inspector.addStairsRequested.connect(self._add_stairs)
        self.inspector.addGateEntranceRequested.connect(self._add_gate_entrance)   # S115
        self.inspector.addWorldEntranceRequested.connect(self._add_world_entrance)  # S123
        self.inspector.playHereRequested.connect(self._play_here)                  # S120
        # S132: the palette combos (room / this screen) sit on the Palettes page
        g_pal = QGroupBox('Which palette')
        gpl = QVBoxLayout(g_pal)
        gpl.addWidget(self.inspector.palette_row)
        self._palbox_layout.addWidget(g_pal)
        self._palbox_layout.addStretch(1)
        # S97 r2: the NPC form is its own foldable section (user request);
        # S98: the section holds whichever OBJECT is selected — NPC, door,
        # one-way exit, examine spot / step trigger
        from editor2.app.rooms.npc_panel import NpcPanel
        from editor2.app.rooms.object_panels import DoorPanel, SpotPanel, TeleportPanel
        npcbox = QWidget()
        nl = QVBoxLayout(npcbox)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.addWidget(self.inspector.object_page)
        self.npc_hint = QLabel('Click an NPC, a door (D), an examine spot (X) or a step trigger '
                               '(T) with the Select tool (V) to edit it here — or click an '
                               'empty cell and use the "Add … here" buttons above.')
        self.npc_hint.setWordWrap(True)
        self.npc_hint.setStyleSheet('color: #aaa;')
        nl.addWidget(self.npc_hint)
        npc = self.npc_panel = NpcPanel()
        npc.setTitle('')
        npc.setVisible(False)
        nl.addWidget(npc)
        self.door_panel = DoorPanel()
        self.door_panel.setVisible(False)
        nl.addWidget(self.door_panel)
        self.tele_panel = TeleportPanel()
        self.tele_panel.setVisible(False)
        nl.addWidget(self.tele_panel)
        self.spot_panel = SpotPanel()
        self.spot_panel.setVisible(False)
        nl.addWidget(self.spot_panel)
        from editor2.app.rooms.object_panels import StatuePanel          # S154
        self.statue_panel = StatuePanel()
        self.statue_panel.setVisible(False)
        nl.addWidget(self.statue_panel)
        from editor2.app.rooms.object_panels import HintObjectPanel      # S158
        self.hint_panel = HintObjectPanel()
        self.hint_panel.setVisible(False)
        nl.addWidget(self.hint_panel)
        from editor2.app.rooms.object_panels import JumpPanel            # S175
        self.jump_panel = JumpPanel()
        self.jump_panel.setVisible(False)
        nl.addWidget(self.jump_panel)
        nl.addStretch(1)
        self.inspector.npc = _ObjectPanels(self)
        npc.fieldsEdited.connect(self._npc_fields)
        npc.spriteRequested.connect(self._npc_sprite)
        npc.newTalkRequested.connect(self._npc_new_talk)
        npc.newConversationRequested.connect(self._npc_new_conversation)     # S101
        npc.shopRequested.connect(self._npc_shop)                            # S117
        npc.serviceRequested.connect(self._npc_service)                      # S126
        npc.questRequested.connect(self._npc_quest)                          # S129
        npc.shownWhenRequested.connect(self._npc_shown_when)                 # S120
        npc.colourEdited.connect(self._npc_colour)                           # S123
        npc.bossRequested.connect(self._npc_make_boss)                       # S123
        npc.nameRequested.connect(self._npc_name)                            # S124 r3
        from editor2.app.rooms.npc_panel import NpcPanel
        if NpcPanel.OBJ_PAL is None:
            NpcPanel.load_obj_palettes(self.s.renderer.rom)
        from editor2.app.rooms.canvas import SpriteCache
        SpriteCache.bind_rom(self.s.renderer.rom)
        npc.editTalkRequested.connect(self._npc_edit_talk)
        npc.presenceToggled.connect(self._npc_presence)
        npc.deleteRequested.connect(self._npc_delete)
        dp = self.door_panel
        dp.goRequested.connect(self._go_end)
        dp.statesToggled.connect(self._door_states)
        dp.deleteRequested.connect(self._door_delete)
        dp.reaimRequested.connect(self._door_reaim)
        dp.editRequested.connect(lambda: self._edit_door(getattr(self, '_sel_door', None)))
        dp.disconnectRequested.connect(self._door_disconnect)
        dp.lockRequested.connect(self._lock_exit)                              # S129
        dp.pushToggled.connect(self._exit_push)
        tp = self.tele_panel
        tp.pushToggled.connect(self._exit_push)
        tp.lockRequested.connect(self._lock_exit)                              # S129
        tp.statesToggled.connect(self._exit_states)
        tp.deleteRequested.connect(self._exit_delete)
        tp.goRequested.connect(self._go_end)
        sp = self.spot_panel
        sp.fieldsEdited.connect(self._spot_fields)
        sp.talksForChosen.connect(self._spot_talks_for)
        sp.newTalkRequested.connect(self._npc_new_talk)
        sp.editTalkRequested.connect(self._npc_edit_talk)
        sp.presenceToggled.connect(self._npc_presence)
        sp.deleteRequested.connect(self._npc_delete)
        stp = self.statue_panel                                          # S154
        stp.wordsRequested.connect(self._statue_words)
        stp.settingsRequested.connect(self._memorial_settings)
        stp.orderRequested.connect(self._statue_order)
        stp.presenceToggled.connect(self._statue_presence)
        stp.deleteRequested.connect(self._statue_delete)
        hp = self.hint_panel                                             # S158
        hp.fieldsEdited.connect(self._hint_fields)
        hp.wordsRequested.connect(self._hint_words)
        hp.settingsRequested.connect(lambda: self.hintsRequested.emit())
        hp.presenceToggled.connect(self._hint_presence)
        hp.deleteRequested.connect(self._hint_delete)
        jp = self.jump_panel                                             # S175
        jp.fieldsEdited.connect(self._jump_fields)
        jp.presenceToggled.connect(self._jump_presence)
        jp.deleteRequested.connect(self._jump_delete)
        jp.goBelowRequested.connect(lambda: self._jump_screen(self.key + 4))
        self.sec_npc = self.rail.add_page(
            'object', 'Object', npcbox,
            tip='The selected cell, NPC, door, exit or spot — opens by itself when you '
                'click one on the canvas')
        self.npc_scroll = self.rail.scroll_area('object')
        self.sec_insp = self.rail.add_page(
            'room', 'Room', self.inspector.room_page,
            tip='The room: name, tileset, size, music, doors that lead here, state rules')
        self.sec_screen = self.rail.add_page(
            'screen', 'Screen', self.inspector.screen_page,
            tip='The screen and state shown on the canvas: its states, NPC slots, layout')
        # S100 r3: the "Inside gates and worlds" group has its own page; shown
        # only for rooms it applies to (the group says when)
        self.sec_gate = self.rail.add_page(
            'gates', 'Gates', gg,
            tip='Inside gates and worlds: arrival, stairs, saving, battles, music')
        gg.shownChanged.connect(self.sec_gate.setVisible)
        self.sec_gate.setVisible(False)
        self.inspector.reveal_hook = self._reveal
        self._sel_exit = None           # S98: index of the selected exit row
        self.rail.restore('tiles')

        split = QSplitter()
        split.addWidget(left)
        split.addWidget(centre)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([340, 760, 420])
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(split)

    # ------------------------------------------------------------ browser
    def _fill_rooms(self, keep=None):
        from editor2.core import place_names as PN
        self.vanilla_list.blockSignals(True)
        if self.vanilla_list.count() == 0 or getattr(self, '_vanilla_ids', None) != PN.SHOW_IDS:
            self._vanilla_ids = PN.SHOW_IDS
            cur = self.vanilla_mid
            self.vanilla_list.clear()
            places = PN.Places.of(self.s.doc)
            scr_of = {m: s for m, _n, s in self.s.renderer.vanilla_rooms()}
            for e in places.vanilla_entries(self.s.renderer.vanilla_rooms()):
                n = len(scr_of.get(e.value, ()))
                self.vanilla_list.add_row(e.group, e.group, PN.with_id(PN.vanilla_name(e.value), e.value, True)
                                          + (f'   ({n} screens)' if n > 1 else ''), e.value)
            self.vanilla_list.finish()
            if cur is not None:
                self.vanilla_list.select_data(cur)
        self.vanilla_list.blockSignals(False)
        self.room_list.blockSignals(True)
        self.room_list.clear()
        rooms = [r for r in self.s.doc.rooms if not r.get('placeholder')]
        self.rooms_header.setText(f'Your rooms ({len(rooms)})')
        places = PN.Places.of(self.s.doc)
        for a in self.s.doc.areas():          # empty areas show as folders too
            self.room_list.folder(a, a)
        sel = -1
        for e in places.room_entries('id'):
            r = places.by_id[e.value]
            scr = r.get('screens') or {}
            nst = sum(max(1, len(v.get('states') or [])) for v in scr.values())
            tag = (f"   ({len(scr)} screen{'s' if len(scr) != 1 else ''}"
                   + (f", {nst} states)" if nst > len(scr) else ')')
                   if len(scr) > 1 or nst > 1 else '')
            self.room_list.add_row(e.group, e.group, e.label + tag, e.value)
            if keep and e.value == keep:
                sel = self.room_list.count() - 1
        self.room_list.finish()
        self._filter_rooms(self.room_search.text())
        # S142 (ARC CAP4a): the row is set with signals still blocked — the
        # signal AND the explicit call below each redrew the room (twice per edit)
        if sel >= 0:
            self.room_list.setCurrentRow(sel)
            self.room_list.blockSignals(False)
            self._room_picked(self.room_list.currentItem())
        elif keep is None and self.room_list.count():
            self.room_list.setCurrentRow(0)
            self.room_list.blockSignals(False)
            self._room_picked(self.room_list.currentItem())
        else:
            self.room_list.blockSignals(False)
            if self.room_list.count() == 0 and self.vanilla_list.count() and self.vanilla_mid is None:
                self.vanilla_list.setCurrentRow(0)
                self._vanilla_picked(self.vanilla_list.currentItem())

    def _filter_rooms(self, text):
        self.room_list.apply_filter(text)
        self.vanilla_list.apply_filter(text)

    # ---- areas (S143, ARC CAP4b)
    def _room_to_area(self, rid, area):
        from editor2.app.rooms.commands import SnapshotCommand
        if (self.s.doc.room(rid).get('area') or '') == area:
            return
        self.s.undo.push(SnapshotCommand(
            self.s, f'Move {self.s.doc.room_name(self.s.doc.room(rid))} to '
                    f'{area or "no area"}', lambda d: d.set_room_area(rid, area)))

    def _area_of_room(self, rid=None):
        rid = rid or self.room_id
        if not rid:
            QMessageBox.information(self, 'Area', 'Select one of your rooms first.')
            return
        areas = self.s.doc.areas()
        cur = self.s.doc.room(rid).get('area') or ''
        items = ['(no area)'] + areas
        txt, ok = QInputDialog.getItem(
            self, 'Area', f'Put "{self.s.doc.room_name(self.s.doc.room(rid))}" in which area?\n'
            '(type a new name to make a new area)', items,
            items.index(cur) if cur in items else 0, True)
        if not ok:
            return
        txt = txt.strip()
        self._room_to_area(rid, '' if txt in ('', '(no area)') else txt)

    def _room_list_menu(self, pos):
        it = self.room_list.itemAt(pos)
        from editor2.app.rooms.room_tree import FOLDER_ROLE
        from editor2.app.rooms.commands import SnapshotCommand
        doc = self.s.doc
        m = QMenu(self)
        rid = it.data(Qt.UserRole) if it is not None else None
        folder = it.data(FOLDER_ROLE) if it is not None else None
        if rid:
            m.addAction('Put in area…', lambda: self._area_of_room(rid))
            sub = m.addMenu('Move to')
            for a in ['(no area)'] + doc.areas():
                sub.addAction(a, lambda a=a: self._room_to_area(rid, '' if a == '(no area)' else a))
            m.addSeparator()
            m.addAction('Rename…', self._rename_room)
            m.addAction('Copy', self._copy_room)
        m.addAction('New area…', self._new_area)
        if folder and folder != 'No area':
            m.addSeparator()
            m.addAction(f'Rename area "{folder}"…', lambda: self._rename_area(folder))
            m.addAction(f'Move area "{folder}" up',
                        lambda: self.s.undo.push(SnapshotCommand(
                            self.s, 'Move area up', lambda d: d.move_area(folder, -1))))
            m.addAction(f'Move area "{folder}" down',
                        lambda: self.s.undo.push(SnapshotCommand(
                            self.s, 'Move area down', lambda d: d.move_area(folder, 1))))
            m.addAction(f'Delete area "{folder}" (its rooms stay, with no area)',
                        lambda: self.s.undo.push(SnapshotCommand(
                            self.s, f'Delete area {folder}', lambda d: d.delete_area(folder))))
        m.exec(self.room_list.viewport().mapToGlobal(pos))

    def _new_area(self):
        from editor2.app.rooms.commands import SnapshotCommand
        name, ok = QInputDialog.getText(self, 'New area', 'Name of the new area:')
        if not ok or not name.strip():
            return
        try:
            if name.strip().casefold() in {a.casefold() for a in self.s.doc.areas()}:
                raise ValueError(f'there is already an area called "{name.strip()}"')
            self.s.undo.push(SnapshotCommand(self.s, f'New area {name.strip()}',
                                             lambda d: d.add_area(name)))
        except ValueError as ex:
            QMessageBox.warning(self, 'New area', str(ex))

    def _rename_area(self, old):
        from editor2.app.rooms.commands import SnapshotCommand
        name, ok = QInputDialog.getText(self, 'Rename area', f'New name for "{old}":', text=old)
        if not ok or not name.strip() or name.strip() == old:
            return
        if name.strip().casefold() != old.casefold() and \
                name.strip().casefold() in {a.casefold() for a in self.s.doc.areas()}:
            QMessageBox.warning(self, 'Rename area', f'There is already an area called "{name.strip()}".')
            return
        self.s.undo.push(SnapshotCommand(self.s, f'Rename area {old}',
                                         lambda d: d.rename_area(old, name)))

    def _room_picked(self, item, _prev=None):
        if not item or item.data(Qt.UserRole) is None:
            return
        rid = item.data(Qt.UserRole)
        self.vanilla_list.blockSignals(True)
        self.vanilla_list.setCurrentRow(-1)
        self.vanilla_list.blockSignals(False)
        self.vanilla_mid = None
        if rid != self.room_id:
            self.room_id = rid
            room = self.s.doc.room(rid)
            keys = self.s.doc.screen_keys(room)
            self.key = keys[0] if keys else 0
            self.state_idx = 0
        self._show()

    def _vanilla_picked(self, item, _prev=None):
        if not item or item.data(Qt.UserRole) is None:
            return
        mid = item.data(Qt.UserRole)
        self.room_list.blockSignals(True)
        self.room_list.setCurrentRow(-1)
        self.room_list.blockSignals(False)
        self.room_id = None
        if mid != self.vanilla_mid:
            self.vanilla_mid = mid
            scr = next(s for m, _n, s in self.s.renderer.vanilla_rooms() if m == mid)
            self.key = scr[0]
            self.state_idx = 0
        self._show()

    def current_room(self):
        return self.s.doc.room(self.room_id) if self.room_id else None

    # ----------------------------------------------------------- display
    def _show(self):
        # the canvas drops its selection on every (re)show — so does the
        # NPC form (S97; an edit re-selects through _after_npc_edit)
        QTimer.singleShot(0, self._sync_room_view)        # S173: the Whole room window
        self._sel_npc = None
        self.inspector.show_selection(None)
        if self.vanilla_mid is not None:
            self._show_vanilla()
            self.animate_tab.show_room(self.s.doc, None, self.s.renderer)
            return
        room = self.current_room()
        if room is None:
            self.canvas.clear()
            self.minimap.set_screens({}, 0)
            self.state_box.clear()
            return
        if not room.get('screens'):
            self.canvas.clear()
            self.minimap.set_screens({}, 0)
            self.banner.setText('Room declares no screens — add one on the mini-map.')
            self.banner.setVisible(True)
            self.inspector.show_room(self.s.doc, self.s.renderer, room, self.key, 0)
            self.state_box.clear()
            return
        keys = self.s.doc.screen_keys(room)
        if self.key not in keys:
            self.key = keys[0]
        nst = len(self.s.doc.states(room, self.key))
        self.state_idx = max(0, min(self.state_idx, nst - 1))
        try:
            self.canvas.show_custom(self.room_id, self.key, self.state_idx)
        except Exception as e:
            self.banner.setText(f'Cannot render this screen: {e}')
            self.banner.setVisible(True)
            self.status.emit(str(e))
            return
        self._set_state_widgets(True)
        self._refresh_side()
        self._refresh_minimap()
        self._refresh_stamps()

    def _show_vanilla(self):
        mid = self.vanilla_mid
        scr = next(s for m, _n, s in self.s.renderer.vanilla_rooms() if m == mid)
        if self.key not in scr:
            self.key = scr[0]
        nst = len(self.s.renderer.vanilla_steps(mid, self.key))
        self.state_idx = max(0, min(self.state_idx, nst - 1))
        try:
            self.canvas.show_vanilla(mid, self.key, self.state_idx)
        except Exception as e:
            self.banner.setText(f'Cannot render the game room {PN.vanilla_name(mid)}: {e}')
            self.banner.setVisible(True)
            return
        self._set_state_widgets(False)
        for w_ in (self.state_prev, self.state_next, self.state_box):
            w_.setEnabled(True)
        self.state_box.blockSignals(True)
        self.state_box.clear()
        for i in range(nst):
            self.state_box.addItem(f'vanilla state {i} of {nst}')
        self.state_box.setCurrentIndex(self.state_idx)
        self.state_box.blockSignals(False)
        self.state_prev.setEnabled(self.state_idx > 0)
        self.state_next.setEnabled(self.state_idx < nst - 1)
        self.screen_label.setText(f'Screen {self.key}')          # S173: the row fits
        self.screen_label.setToolTip(f'Screen {self.key}: column {self.key % 4}, row {self.key // 4} '
                                     'of the 4 × 4 screen grid')
        self.cap_label.setText('')
        self.shown_when.setText('')
        self.shown_when.setVisible(False)
        self.banner.setText(f'Game room {PN.with_id(PN.vanilla_name(mid), mid, True)} — '
                            'read-only. "Make editable" clones it into your project; '
                            'the original stays untouched.')
        self.banner.setVisible(True)
        gfx, pals = self.canvas.gfx, self.canvas.pals
        self.picker.set_context(self.s.renderer, gfx.sheet, pals, gfx.threshold)
        self.picker_foreign.set_context(self.s.renderer, gfx.sheet, pals, gfx.threshold)
        self.picker.set_lists(self._harvest(), [])
        self.picker.set_parked([])
        self.picker.set_flags({}, '')
        self.picker.set_animated(self.canvas.anim_slots)
        self.tileset_map.clear()
        self.picker_tabs.setTabText(2, 'Tileset')
        self._fill_foreign_box()
        self._refresh_foreign()
        self.palettes.set_palettes(pals, None, None)
        self.pal_free1.setEnabled(False)
        self._refresh_pal_scope(None)                  # S176
        self.inspector.show_vanilla(self.s.renderer, mid, self.key)
        imgs = {}
        for k in scr:
            try:
                imgs[k] = self.s.renderer.render_vanilla_screen(mid, k, 1)
            except Exception:
                pass
        self.minimap.set_screens(imgs, self.key)

    def _set_state_widgets(self, on):
        for w in (self.state_prev, self.state_next, self.state_add, self.state_del, self.state_box,
                  self.state_keep):
            w.setEnabled(on)

    @staticmethod
    def _harvest_grid(tiles, attr, seen, out):
        for cy in range(8):
            for cx in range(10):
                mt = metatile_at(tiles, attr, cx, cy)
                key = metatile_key(mt)
                if key not in seen:
                    seen.add(key)
                    out.append(mt)

    def _vanilla_vocab(self, mid):
        """Every metatile a vanilla room uses on any screen/step (cached)."""
        if mid not in self._vocab_cache:
            r = self.s.renderer
            seen, out = set(), []
            try:
                screens = next(sc for m, _n, sc in r.vanilla_rooms() if m == mid)
            except StopIteration:
                screens = []
            for k in screens:
                for st in range(len(r.vanilla_steps(mid, k))):
                    try:
                        tiles = r.vanilla_screen_grid(mid, k, st)
                        attr = r.vanilla_attr_grid(mid, k, st)
                    except Exception:
                        continue
                    self._harvest_grid(tiles, attr, seen, out)
            self._vocab_cache[mid] = out
        return self._vocab_cache[mid]

    def _room_vocab(self, room):
        """S95: the room's WHOLE vocabulary — every metatile on any of its
        screens/states now, plus everything its vanilla source room uses —
        so a tile painted over never disappears from the picker."""
        seen, out = set(), []
        r = self.s.renderer
        for k in self.s.doc.screen_keys(room):
            for n in range(len(self.s.doc.states(room, k))):
                try:
                    st = r.screen_state(room, k, n)
                    tiles, _lid = r.layout_grid(st['layout'])
                    attr, _note = r.attr_grid(room, k, n)
                except Exception:
                    continue
                self._harvest_grid(tiles, attr or [[0] * 20 for _ in range(16)], seen, out)
        src = val(room.get('source_mapID', 0)) if room.get('source_mapID') is not None else None
        theme = self.s.doc.gate_theme(room)
        if theme is not None:
            # S122: a gate-theme room's vocabulary = the maze screens' metatiles
            extra = self.s.renderer.maze_vocab()
        elif src is not None and src < 0x6B and self.s.doc.room_sources_vocab(room):
            # only while the room still draws with (a copy of) its source's
            # sheet — the same rule as the protected slots (S122: a blank or
            # imported sheet no longer lists the source room's tile numbers)
            extra = self._vanilla_vocab(src)
        else:
            extra = []
        if extra:
            for mt in extra:
                key = metatile_key(mt)
                if key not in seen:
                    seen.add(key)
                    out.append(mt)
        # S96: the slots behind the vocabulary are protected by
        # Document.tile_usage (derived from the source room, releasable) —
        # no session registration here any more
        return out

    def _harvest(self):
        room = self.current_room()
        if room is not None:
            return self._room_vocab(room)
        if self.vanilla_mid is not None:
            return self._vanilla_vocab(self.vanilla_mid)
        return []

    def _fill_foreign_box(self):
        self._fill_custom_box()
        if self.foreign_box.count():
            return
        self.foreign_box.blockSignals(True)
        self.foreign_box.addItem('(none)', None)
        items = [(e.label, int(e.value))
                 for e in PN.Places.of(self.s.doc).vanilla_entries(self.s.renderer.vanilla_rooms())]
        # S122: the 16 maze floor types (gate themes) — data THEME_KEY + type
        from editor2.core.maze import THEME_NAMES
        items += [(f'Gate theme {t}: {nm}', THEME_KEY + t) for t, nm in enumerate(THEME_NAMES)]
        for lab, v in sorted(items, key=lambda it: (it[0].casefold(), it[1])):   # S171 r3: A-Z
            self.foreign_box.addItem(lab, v)
        self.foreign_box.blockSignals(False)

    def _fill_custom_box(self):
        """S171 r3: the project's rooms, A-Z (the room shown is left out), refilled each
        time (rooms come, go and get renamed); the choice is kept when it still exists."""
        b = self.foreign_custom
        keep = b.currentData()
        cur = self.current_room()
        places = PN.Places.of(self.s.doc)
        items = sorted(((places.room_label(r), str(r['id'])) for r in self.s.doc.rooms
                        if cur is None or r['id'] != cur['id']),
                       key=lambda it: it[0].casefold())
        b.blockSignals(True)
        b.clear()
        b.addItem('(none)', None)
        for lab, rid in items:
            b.addItem(lab, rid)
        i = b.findData(keep) if keep is not None else 0
        b.setCurrentIndex(max(i, 0))
        b.blockSignals(False)

    def _foreign_picked(self, which):
        """One source at a time: a choice in one list clears the other (and the picture)."""
        self._png_close()
        other = self.foreign_box if which == 'custom' else self.foreign_custom
        mine = self.foreign_custom if which == 'custom' else self.foreign_box
        if mine.currentData() is not None and other.currentIndex() != 0:
            other.blockSignals(True)
            other.setCurrentIndex(0)
            other.blockSignals(False)
        self._refresh_foreign()

    def _foreign_room(self):
        """The project room picked in 'Your room', or None."""
        rid = self.foreign_custom.currentData()
        if rid is None:
            return None
        for r in self.s.doc.rooms:
            if str(r['id']) == rid:
                return r
        return None

    def _custom_vocab(self, src):
        """A project room's tiles for the Borrow tab: every metatile on its screens
        (+ its source room's) and the 'My metatiles' of its tileset."""
        out = list(self._room_vocab(src))
        seen = {metatile_key(mt) for mt in out}
        for mt in self.s.doc.metatiles(self.s.doc.tileset_key(src)):
            if metatile_key(mt) not in seen:
                seen.add(metatile_key(mt))
                out.append(mt)
        return out

    def _refresh_foreign(self):
        room = self.current_room()
        src_room = self._foreign_room()
        if src_room is not None and self.canvas.gfx is not None:     # S171 r3: your room
            r = self.s.renderer
            gfx = r.room_gfx(src_room)
            same = (room is not None and
                    self.s.doc.tileset_key(src_room) == self.s.doc.tileset_key(room))
            self.picker_foreign.set_foreign(PN.Places.of(self.s.doc).room_label(src_room),
                                            self._custom_vocab(src_room), gfx.sheet,
                                            gfx.threshold, same,
                                            pals=self._source_rows() if not same and
                                            self.borrow_match.isChecked() else None)
            self._borrow_preview_changed()
            return
        sel = self.foreign_box.currentData()
        if sel is None or self.canvas.gfx is None:
            self.picker_foreign.set_foreign('', [], None, 0, True)
            return
        r = self.s.renderer
        mid = int(sel)
        if mid >= THEME_KEY:                     # S122: a gate theme
            from editor2.core.maze import THEME_NAMES
            gfx = r.theme_gfx(mid - THEME_KEY)
            title, vocab = f'Gate theme: {THEME_NAMES[mid - THEME_KEY]}', r.maze_vocab()
        else:
            gfx = r.vanilla_gfx(mid)
            title, vocab = r.vanilla_name(mid), self._vanilla_vocab(mid)
        same = (bytes(gfx.sheet[:2048]) == bytes(self.canvas.gfx.sheet[:2048]))
        if room is None:
            same = same  # vanilla view: brush only when the sheets match
        self.picker_foreign.set_foreign(title, vocab, gfx.sheet, gfx.threshold, same,
                                        pals=self._source_rows() if not same and
                                        self.borrow_match.isChecked() else None)
        self._borrow_preview_changed()

    # ------------------------------------------- S171 r6: rows chosen + preview
    def _allowed_rows(self):
        r = self.borrow_rows.currentData()
        return (0, 1, 2, 3) if r is None else (int(r),)

    def _preview_image(self, qs):
        """4 Quarters -> a 16x16 PIL picture as the import would draw them here."""
        from PIL import Image
        from editor2.core import recolour as RC
        cv = self.canvas
        if qs is None or cv.pals is None:
            return None
        rows = [list(cv.pals[i]) for i in range(4)]
        img = Image.new('RGB', (16, 16))
        for k, q in enumerate(qs):
            r, idx, _e = RC.best_row(q, rows, allowed=self._allowed_rows())
            t = Image.new('RGB', (8, 8))
            t.putdata([tuple(rows[r][v][:3]) for v in idx])
            img.paste(t, ((k % 2) * 8, (k // 2) * 8))
        return img

    def _borrow_preview_changed(self):
        on = self.borrow_preview.isChecked()
        if on and self.borrow_match.isChecked():
            def fmt(mt):
                got = self._source_quarters(mt)
                return self._preview_image(got[0]) if got is not None else None
            self.picker_foreign.set_preview(fmt, (self._allowed_rows(), id(self.canvas.pals)))
        else:
            self.picker_foreign.set_preview(None)
        if getattr(self, '_png', None) is None:
            return
        if on:
            from editor2.app.rooms.png_source import cell_quarters
            from editor2.core import recolour as RC
            self.png_cells.set_preview(lambda cell: self._preview_image(
                [RC.Quarter.from_rgb(q) for q in cell_quarters(cell)]))
        else:
            self.png_cells.set_preview(None)

    # ------------------------------------------- S171 r4: colour-true borrowing
    def _source_rows(self):
        """The 8 rows of RGB the Borrow source is drawn with in its own place."""
        from editor2.core import recolour as RC
        r = self.s.renderer
        src_room = self._foreign_room()
        if src_room is not None:
            keys = self.s.doc.screen_keys(src_room)
            return r.room_palettes(src_room, keys[0] if keys else 0, 0)
        sel = self.foreign_box.currentData()
        if sel is None:
            return None
        mid = int(sel)
        if mid >= THEME_KEY:
            rows = [list(row) for row in r.theme_palettes(mid - THEME_KEY)]
            for row in rows[:4]:
                row[1], row[3] = RC.CREAM, RC.BLACK
            return rows
        return r.vanilla_palettes(mid)

    def _source_quarters(self, mt):
        """The metatile's 4 quarters in their REAL colours (recolour.Quarter), or None for
        a tile the source animates (that one keeps the old import, so it keeps moving)."""
        from editor2.core import recolour as RC
        from editor2.core import tile_draw as TD
        from editor2.core import animation as ANIM
        rows = self._source_rows()
        if rows is None:
            return None
        r = self.s.renderer
        src_room = self._foreign_room()
        if src_room is not None:
            gfx = r.room_gfx(src_room)
            m = self.s.doc.room_animation(src_room)['map']
            anim = set(ANIM.slots(m)) if m is not None else set()
            anim |= set(self.s.doc.own_anim_slots(src_room))
        else:
            mid = int(self.foreign_box.currentData())
            gfx = r.theme_gfx(mid - THEME_KEY) if mid >= THEME_KEY else r.vanilla_gfx(mid)
            anim = set() if mid >= THEME_KEY else set(ANIM.slots(mid) or ())
        if any(P2.slot_key(t) in anim for t in mt['tiles'] if not P2.is_common(t)):
            return None
        px = TD.metatile_pixels(gfx.sheet, mt, r.common_blocks())
        pals = TD.quarter_pals(mt)
        return [RC.quarter_from_indices(px[q], rows[pals[q]]) for q in range(4)], \
            P2.walkable(mt['tiles'][3], gfx.threshold)

    def _import_true(self, items, label):
        """items = [(4 Quarters, walkable, name)] -> one undo step; the status line says
        how close the colours came."""
        from editor2.core import recolour as RC
        room = self.current_room()
        if room is None:
            QMessageBox.information(self, 'Import', 'Select a custom room first — a vanilla '
                                    'room is read-only (clone it to import tiles).')
            return None
        cv = self.canvas
        rid, thr = room['id'], cv.gfx.threshold
        rows = [list(cv.pals[i]) for i in range(4)]
        own = bytes(cv.gfx.sheet[:2048])

        allowed = self._allowed_rows()

        def op(doc):
            out = []
            for qs, walk, name in items:
                new, _msg, errs = RC.import_true_metatile(doc, rid, qs, rows, thr, walk, name,
                                                          own_sheet=own, allowed_rows=allowed)
                out.append((new, errs))
            return out
        cmd = C.SnapshotCommand(self.s, label, op)
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Import', str(cmd.error))
            return None
        words = [RC.match_words(errs) for _new, errs in cmd.result]
        n = {w: words.count(w) for w in ('exact', 'close', 'rough')}
        txt = (f"Imported {len(words)} — colours: {n['exact']} exact, {n['close']} close, "
               f"{n['rough']} rough")
        npk = sum(1 for new, _e in cmd.result if new.get('parked'))
        if npk:                                   # S171 r5
            txt += (f" — {npk} parked (the tiles on the screens fill the tileset; a parked "
                    'metatile takes slots when you paint with it)')
        if n['rough'] or n['close']:
            txt += ' — Palettes → Re-plan colours… fits the rows to all your tiles'
        self.status_line.setText(txt)
        self._show()
        live = [new for new, _e in cmd.result if not new.get('parked')]
        if live:
            self._brush_selected(live[-1])
        return cmd.result

    def _borrow_selection(self, n):
        self.borrow_sel_btn.setText(f'Import the selected ({n})')
        self.borrow_sel_btn.setEnabled(n > 0)

    def _import_selected(self):
        if self._png is not None and not self.png_box.isHidden():
            idx = sorted(self.png_cells.selected)
            self._png_import(idx)
            return
        ticked = sorted(getattr(self.picker_foreign, 'foreign_ticked', ()))
        mts = [self.picker_foreign.foreign[i] for i in ticked
               if i < len(self.picker_foreign.foreign)]
        items, still = [], 0
        for mt in mts:
            got = self._source_quarters(mt) if self.borrow_match.isChecked() else None
            if got is None:
                still += 1
                continue
            qs, walk = got
            items.append((qs, walk, f"{self.picker_foreign.foreign_title} {list(mt['tiles'])}"))
        if items:
            self._import_true(items, f'Borrow {len(items)} tiles (colours matched)')
        if still:               # an animated tile (or matching off): the old way, one by one
            for mt in mts:
                if (self._source_quarters(mt) if self.borrow_match.isChecked() else None) is None:
                    self._import_metatile_raw(mt)
        self.picker_foreign.foreign_ticked = set()
        self.picker_foreign.update()
        self._borrow_selection(0)

    # PNG source
    def _borrow_png(self, path=None):
        from PySide6.QtWidgets import QFileDialog
        if path is None:
            path, _f = QFileDialog.getOpenFileName(self, 'A picture to borrow from',
                                                   self.s.doc.project_dir or '',
                                                   'Pictures (*.png *.gif *.bmp)')
            if not path:
                return
        from PIL import Image
        try:
            img = Image.open(path).convert('RGB')
        except OSError as e:
            QMessageBox.warning(self, 'Picture', f'Cannot open the picture: {e}')
            return
        self._png = (path, img)
        for b in (self.foreign_box, self.foreign_custom):
            b.blockSignals(True)
            b.setCurrentIndex(0)
            b.blockSignals(False)
        self.picker_foreign.set_foreign('', [], None, 0, True)
        self._fscroll.hide()
        self.png_box.show()
        self._png_recut()

    def _png_recut(self):
        if self._png is None:
            return
        from editor2.app.rooms.png_source import cut_cells
        auto = self.png_auto.isChecked()
        self.png_ox.setEnabled(not auto)
        self.png_oy.setEnabled(not auto)
        cells, what = cut_cells(self._png[1], None if auto else self.png_ox.value(),
                                None if auto else self.png_oy.value())
        self.png_cells.set_cells(cells)
        self._borrow_preview_changed()
        self.png_head.setText(f'<b>{os.path.basename(self._png[0])}</b> — {len(cells)} different '
                              f'cells ({what}). Click = import one; Ctrl / Shift + click = '
                              'select several.')

    def _png_close(self):
        if self._png is not None:
            self._png = None
            self.png_box.hide()
            self._fscroll.show()

    def _png_import(self, idx):
        from editor2.app.rooms.png_source import cell_quarters
        from editor2.core import recolour as RC
        if self._png is None or not idx:
            return
        walk = bool(self.png_walk.currentData())
        name = os.path.splitext(os.path.basename(self._png[0]))[0]
        items = []
        for i in idx:
            x, y, cell = self.png_cells.cells[i]
            items.append(([RC.Quarter.from_rgb(q) for q in cell_quarters(cell)], walk,
                          f'{name} ({x},{y})'))
        self._import_true(items, f'Import {len(items)} picture cell(s) (colours matched)')
        self.png_cells.selected = set()
        self.png_cells.update()
        self._borrow_selection(0)

    def _replan_colours(self):
        """S171 r4: Palettes → Re-plan colours… (replan_dialog + recolour.apply_plan)."""
        from editor2.app.rooms.replan_dialog import ReplanDialog
        from editor2.core import recolour as RC
        from editor2.core import tile_draw as TD
        room = self.current_room()
        if room is None:
            QMessageBox.information(self, 'Re-plan colours', 'This is a game room (read-only) — '
                                    'Make editable first.')
            return
        cv = self.canvas
        if cv.gfx is None or cv.tiles is None:
            return
        doc, r = self.s.doc, self.s.renderer
        anim = (doc.animated_slots(doc.tileset_key(room)) if 'tileset' in room['record']
                else TD._room_anim_slots(doc, room))
        scope = RC.Scope(doc, room, self.key, self.state_idx, cv.pals, cv.gfx.sheet,
                         r.common_blocks(), anim)
        pid = scope.pid
        free1 = bool(pid and doc.palette(pid).get('free_color1'))
        dlg = ReplanDialog(doc, scope, self.key, self.state_idx, free1, self)
        # S174 r2: the rows stamps use start kept (the stamps' colours stay as written)
        from editor2.core import stamps as ST
        for rr, names in (ST.rows_report(doc, pid) if pid else {}).items():
            if rr < 4:
                dlg.locks[rr].setText(f"row {rr} (stamps: {', '.join(names)})")
                dlg.locks[rr].setChecked(True)
        self._replan_dlg = dlg                      # tests drive it
        if scope.problems:
            dlg.box.button(QDialogButtonBox.Apply).setEnabled(False)
        if dlg.exec() != QDialog.Accepted:
            return
        rows, nfree = dlg.chosen()
        self._replan_apply(rows, nfree)

    def _replan_apply(self, rows, nfree):
        from editor2.core import recolour as RC
        from editor2.core import tile_draw as TD
        room = self.current_room()
        cv = self.canvas
        doc, r = self.s.doc, self.s.renderer
        rid, key, st = room['id'], self.key, self.state_idx
        anim = (doc.animated_slots(doc.tileset_key(room)) if 'tileset' in room['record']
                else TD._room_anim_slots(doc, room))
        words = None
        if doc.effective_palette(room, key, st) is None:
            words = [[RC.to555(c) for c in row] for row in r.room_palettes(room, key, st)]
        rows_old = [list(x) for x in cv.pals]
        own = bytes(cv.gfx.sheet[:2048])
        thr = cv.gfx.threshold
        common = r.common_blocks()
        cmd = C.SnapshotCommand(              # S171 r5: short of slots = park unplaced first
            self.s, 'Re-plan colours',
            lambda d: PK.evicting(d, rid, rows_old, lambda: RC.apply_plan(
                d, rid, key, st, rows, nfree, rows_old, d.read_sheet(
                    d.tileset_key(d.room(rid))) if 'tileset' in d.room(rid)['record'] else own,
                common, anim, thr, own_sheet=own, vanilla_words=words), thr))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Re-plan colours', str(cmd.error))
            return False
        self.status_line.setText('Re-plan colours: ' + str(cmd.result))
        self._show()
        return True

    def _import_metatile(self, mt):
        # S171 r4: colours matched (the default) unless the source animates the tile
        if self.borrow_match.isChecked() and not self.picker_foreign.foreign_same \
                and self.current_room() is not None:
            got = self._source_quarters(mt)
            if got is not None:
                qs, walk = got
                self._import_true([(qs, walk, f"{self.picker_foreign.foreign_title} "
                                              f"{list(mt['tiles'])}")],
                                  f'Borrow a tile (colours matched)')
                return
        self._import_metatile_raw(mt)

    def _import_metatile_raw(self, mt):
        room = self.current_room()
        sel = self.foreign_box.currentData()
        src_room = self._foreign_room()
        if room is None or (sel is None and src_room is None):
            QMessageBox.information(self, 'Import', 'Select a custom room first — a vanilla '
                                    'room is read-only (clone it to import tiles).')
            return
        r = self.s.renderer
        mid = int(sel) if sel is not None else None
        from editor2.core import animation as ANIM
        from editor2.core.document import AnimationSwitchNeeded, VocabReleaseWouldHelp
        still_note = ''
        if src_room is not None:                 # S171 r3: one of your rooms
            gfx = r.room_gfx(src_room)
            src_name = PN.Places.of(self.s.doc).room_label(src_room)
            # a tile it animates with a game room's animation keeps moving (that game
            # room's slots); one of its own animated tiles comes in still
            mid = self.s.doc.room_animation(src_room)['map']
            keys = {P2.slot_key(t) for t in mt['tiles']}
            anim = mid if (mid is not None and keys & set(ANIM.slots(mid))) else None
            if anim is None and keys & set(self.s.doc.own_anim_slots(src_room)):
                still_note = ' (its animation stays in ' + src_name + ': imported still)'
            if anim is None:
                mid = None
        elif mid >= THEME_KEY:                   # S122: a gate theme (never animated)
            from editor2.core.maze import THEME_NAMES
            gfx = r.theme_gfx(mid - THEME_KEY)
            src_name = f'gate theme {THEME_NAMES[mid - THEME_KEY]}'
            anim = None
        else:
            gfx = r.vanilla_gfx(mid)
            src_name = r.vanilla_name(mid)
            # S99 r2: a tile the source room ANIMATES keeps moving — it goes into
            # the same slots and the room plays that room's animation
            e = ANIM.map_entry(mid)
            anim = mid if (e.get('slots') and not e.get('inert_in_vanilla')
                           and any(P2.slot_key(t) in ANIM.slots(mid) for t in mt['tiles'])) else None
        # S171 r3: one of your rooms may have a page 2 — its whole sheet (import_metatile
        # reads page-2 tiles by their slot key)
        src_sheet = bytes(gfx.sheet) if src_room is not None else bytes(gfx.sheet[:2048])
        src_thr = gfx.threshold
        own = bytes(self.canvas.gfx.sheet[:2048])
        name = f"{src_name} {mt['tiles']}"
        rid = room['id']
        switch = False
        release = False

        rows = [list(self.canvas.pals[i]) for i in range(4)]
        thr_here = self.canvas.gfx.threshold

        def _imp(doc, a, sw, rel):
            if rel:                     # S122: release the unused vocabulary first
                doc.set_released(doc.tileset_key(doc.room(rid)), True)
            # S171 r5: a full sheet parks the unplaced My metatiles; still full = this
            # import is parked (a still tile only — an animated one needs its slots)
            from editor2.core.document import NoFreeSlot
            try:
                return PK.evicting(doc, rid, rows, lambda: doc.import_metatile(
                    doc.room(rid), mt, src_sheet, src_thr, own_sheet=own, name=name,
                    anim_src=a, switch_ok=sw), thr_here)
            except NoFreeSlot:
                tid = doc.tileset_key(doc.room(rid))
                if a is not None or ':' in str(tid):
                    raise
                from editor2.core import tile_draw as TD
                from editor2.core import recolour as RC
                px = TD.metatile_pixels(src_sheet, mt, self.s.renderer.common_blocks())
                pals = TD.quarter_pals(mt)
                tr = [RC.quarter_from_indices(px[q], rows[pals[q] & 3]) for q in range(4)]
                return PK.park_new(doc, tid, name, px, [p & 3 for p in pals],
                                   P2.walkable(mt['tiles'][3], src_thr), tr)
        for _attempt in range(4):          # ask at most once each, then retry
            cmd = C.SnapshotCommand(
                self.s, f'Import metatile from {src_name}',
                lambda doc, a=anim, sw=switch, rel=release: _imp(doc, a, sw, rel))
            self.s.undo.push(cmd)
            if isinstance(cmd.error, VocabReleaseWouldHelp) and not release:
                # (a failed command is obsolete — the stack has already dropped it)
                if QMessageBox.question(self, 'Borrow', str(cmd.error)) != QMessageBox.Yes:
                    return
                release = True
                continue
            if isinstance(cmd.error, AnimationSwitchNeeded):
                box = QMessageBox(self)
                box.setWindowTitle('Animated tile')
                box.setText(str(cmd.error))
                b_sw = box.addButton(f'Switch to {PN.vanilla_name(mid)}\'s animation', QMessageBox.AcceptRole)
                b_st = box.addButton('Import it still (it will not move)', QMessageBox.RejectRole)
                box.addButton(QMessageBox.Cancel)
                box.exec()
                if box.clickedButton() == b_sw:
                    switch = True
                elif box.clickedButton() == b_st:
                    anim = None
                else:
                    return
                continue
            break
        else:
            return
        if cmd.error is not None:
            QMessageBox.warning(self, 'Import failed', str(cmd.error))
            return
        note = getattr(self.s.doc, 'last_import_note', '') + still_note
        if note:
            self.status_line.setText('Imported — ' + note + '. ▶ Play to see it.')
        self._show()
        if cmd.result is not None and cmd.result.get('parked'):
            self.status_line.setText(f"'{cmd.result['name']}' parked — the tiles on the screens "
                                     'fill the tileset; it takes slots when you paint with it')
        elif cmd.result is not None:
            self._brush_selected(cmd.result)

    def _refresh_side(self):
        room = self.current_room()
        if room is None or self.canvas.tiles is None:
            return
        # S171 r7 (user: "Does it get identity from the original tile and not from current
        # drawing window"): the drawing follows the palette of the screen it came from
        dk = getattr(self, '_draw_from', None)
        if dk == (self.room_id, self.key, self.state_idx) and self.draw_tab.loaded():
            try:        # from the document (the canvas may reload after this slot)
                pals = self.s.renderer.room_palettes(room, self.key, self.state_idx)
                self.draw_tab.set_rows([list(pals[r]) for r in range(4)])
                self._draw_scope()                               # S176
            except Exception:                                    # noqa: BLE001
                pass
        sts = self.s.doc.states(room, self.key)
        self.state_box.blockSignals(True)
        self.state_box.clear()
        for i, st in enumerate(sts):
            self.state_box.addItem(f"{i}: {st.get('comment', '') or 'state'}"[:40])
        self.state_box.setCurrentIndex(self.state_idx)
        self.state_box.blockSignals(False)
        self.state_prev.setEnabled(self.state_idx > 0)
        self.state_next.setEnabled(self.state_idx < len(sts) - 1)
        self.state_del.setEnabled(len(sts) > 1)
        self.screen_label.setText(f'Screen {self.key}')          # S173: the row fits
        self.screen_label.setToolTip(f'Screen {self.key}: column {self.key % GRID_COLS}, row '
                                     f'{self.key // GRID_COLS} of the 4 × 4 screen grid')
        rules = self.s.doc.rules_for_state(room, self.key, self.state_idx)
        self.shown_when.setVisible(bool(rules))
        self.shown_when.setText(('State shown when: ' + '  |  '.join(
            (self.s.doc.describe_rule(ru) if ru.get('when') else 'no rule above matches')
            for _i, ru in rules)) if rules else '')
        n, cap = self.s.doc.state_capacity(room, self.key, self.state_idx)
        self.cap_label.setText(f'NPCs {n}/{cap}')
        self.cap_label.setStyleSheet('color:#ff6060;' if n > cap else
                                     'color:#e0b040;' if n == cap else 'color:#bbb;')
        msgs = []
        if not self.canvas.is_editable():
            msgs.append('This state uses a VANILLA layout reference — it renders but cannot '
                        'be painted. Use "Make editable" in the inspector.')
        elif self.canvas.lid:
            users = [u for u in self.s.doc.layout_users(self.canvas.lid) if u[3] == 'layout']
            if len(users) > 1:
                msgs.append(f"Layout '{self.canvas.lid}' is shared by {len(users)} screens/states "
                            '— painting changes all of them.')
        if self.canvas.attr_note.startswith('WARNING'):
            msgs.append(self.canvas.attr_note)
        # S117b: sprite limits — NPCs the Game Boy hides with your party around
        from editor2.core import formats as _F
        for msg in _F.sprite_budget(self.s.doc._state_target(room, self.key, self.state_idx).get('npcs'),
                                    party=_F.party_walks(room)):        # S143: arena copies
            msgs.append('Sprite limit: ' + msg + '.')
        # S151 r3: the game's speed (5+ NPCs on a screen halve it — measured)
        for msg in _F.frame_budget(self.s.doc._state_target(room, self.key, self.state_idx).get('npcs'),
                                   party=_F.party_walks(room)):
            msgs.append('Speed: ' + msg + '.')
        self.banner.setText('\n'.join(msgs))
        self.banner.setVisible(bool(msgs))
        gfx, pals = self.canvas.gfx, self.canvas.pals
        self.picker.set_context(self.s.renderer, gfx.sheet, pals, gfx.threshold)
        self.picker_foreign.set_context(self.s.renderer, gfx.sheet, pals, gfx.threshold)
        self.picker.set_lists(self._harvest(), self.s.doc.metatiles(self.s.doc.tileset_key(room)))
        self.picker.set_parked(PK.parked(self.s.doc, self.s.doc.tileset_key(room)))
        self._refresh_slots(room)
        self._fill_foreign_box()
        self._refresh_foreign()
        if self.canvas.brush:
            self.picker.select_metatile(self.canvas.brush)
        pid, words = self.s.renderer.room_palettes_555(room, self.key, self.state_idx)
        free1 = bool(words) and bool(self.s.doc.palette(pid).get('free_color1'))
        self.palettes.set_palettes(pals, words, pid if words else None, free1=free1)
        self.pal_free1.blockSignals(True)
        self.pal_free1.setChecked(free1)
        self.pal_free1.setEnabled(bool(words))
        self.pal_free1.blockSignals(False)
        self._refresh_stamp_rows()                     # S174 r2
        self._refresh_pal_scope(room)                  # S176
        self.inspector.show_room(self.s.doc, self.s.renderer, room, self.key, self.state_idx)
        self.animate_tab.show_room(self.s.doc, room, self.s.renderer)
        self._update_brush_label()

    # ---------------------------------------------- tileset slots (P3.3c)
    def _refresh_slots(self, room):
        """Slot map + per-side free counts (picker header, tab title) +
        'graphic may change' flags on the vocabulary metatiles."""
        gfx = self.canvas.gfx
        if gfx is None:
            return
        doc = self.s.doc
        tid = doc.tileset_key(room)
        self.tileset_map.set_room(doc, self.s.renderer, room, gfx.sheet,
                                  self.canvas.pals, gfx.threshold)
        fc = doc.free_counts(tid, gfx.threshold)
        self.picker_tabs.setTabText(2, f"Tileset ({fc['total']} free)")
        flags = {}
        for i, u in enumerate(self.tileset_map.usage or []):
            if u['placed']:
                continue
            if u['vocab'] and u['changed']:
                flags[i] = 'changed'
            elif u.get('released'):
                flags[i] = 'released'
        self.picker.set_flags(flags, f"{fc['wall']} wall / {fc['walkable']} walkable slots free")
        self.picker.set_animated(self.canvas.anim_slots)
        # S171 r5: a brush whose slots nothing holds any more (it was parked — an import or
        # another parked metatile needed the room) would paint whatever those slots get next
        b = self.canvas.brush
        usage = self.tileset_map.usage or []
        if b and ':' not in str(tid) and usage and any(
                not P2.is_common(t) and usage[P2.slot_key(t)]['status'] == 'free'
                for t in b.get('tiles', ())):
            self.canvas.set_brush(None)
            self._update_brush_label()

    def _maze_screen(self):
        """S122: fill the current screen/state from a maze screen."""
        room = self.current_room()
        if room is None:
            QMessageBox.information(self, 'Maze screen', 'Select a custom room first — a vanilla '
                                    'room is read-only.')
            return
        from editor2.app.rooms.maze_dialog import MazeScreenDialog
        theme = self.s.doc.gate_theme(room)
        dlg = MazeScreenDialog(self.s.renderer, theme, self.canvas.gfx, self.canvas.pals, self)
        if dlg.exec() != QDialog.Accepted or dlg.choice() is None:
            return
        cell, mode = dlg.choice()
        if theme is None and QMessageBox.question(
                self, 'Maze screen',
                'This room does not draw with a gate theme, so the maze screen will show THIS '
                'room\'s tiles in those places (the tile numbers of the maze). Use "Change tileset '
                '→ A gate theme" first for the real look.\n\nFill the screen anyway?') \
                != QMessageBox.Yes:
            return
        rid, key, st = room['id'], self.key, self.state_idx
        rend = self.s.renderer
        cmd = C.SnapshotCommand(self.s, f'Maze screen {cell} on screen {key}',
                                lambda doc: doc.stamp_maze_screen(rid, key, st, cell, mode, rend))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Maze screen', str(cmd.error))
            return
        self._show()

    def _change_tileset(self):
        room = self.current_room()
        if room is None:
            return
        dlg = TilesetDialog(self.s.doc, self.s.renderer, room, self.canvas.pals, self)
        if dlg.exec() != QDialog.Accepted:
            return
        kind, value, thr = dlg.choice()
        rid = room['id']
        colours = kind == 'gate' and dlg.theme_colours()

        def run(doc):
            key = doc.set_room_tileset(rid, kind, value, thr)
            if colours:                          # S122: the theme's own colours too
                return key, doc.use_theme_palette(rid, int(value))[1]
            return key, []
        cmd = C.SnapshotCommand(self.s, f'Change tileset ({kind})', run)
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Change tileset', str(cmd.error))
        elif cmd.result and cmd.result[1]:
            self.status_line.setText(
                'Theme colours set as the room\'s palette; screens with a palette of their own '
                'kept it: ' + ', '.join(f'screen {k}' + (f' state {n}' if n else '')
                                        for k, n in cmd.result[1]))

    def _purge_metatiles(self, kind):
        """S98 r2: drop every unused own / borrowed metatile of this room's
        tileset (one undo step). S171 r5: 'park' = park every unplaced one (kept, no
        slots); 'delete_parked' = forget the parked ones."""
        room = self.current_room()
        if room is None:
            return
        if kind in ('park', 'delete_parked'):
            self._park_action(room, kind)
            return
        if kind == 'repack':                                  # S177 (tile_budget.repack)
            from editor2.core import tile_budget as TB
            tid = self.s.doc.tileset_key(room)
            thr = val(room['record']['collision_threshold'])
            done = []
            cmd = C.SnapshotCommand(self.s, 'Repack the tileset',
                                    lambda doc: done.extend(TB.repack(doc, tid, thr)))
            self.s.undo.push(cmd)
            if cmd.error is not None:
                QMessageBox.warning(self, 'Repack', str(cmd.error))
                return
            self._show()
            walk = sum(1 for a, _d in done if not P2.is_wall(a, thr))
            self.status_line.setText(
                f'Repacked {len(done)} tile(s) — {walk} walkable / {len(done) - walk} wall slot(s) '
                'free again on the side that was running out; nothing changes on screen (undo '
                'puts them back).')
            return
        tid = self.s.doc.tileset_key(room)
        thr = val(room['record']['collision_threshold'])
        n, fr = self.s.doc.purge_preview(tid, kind, thr)
        if not n:
            return
        cmd = C.SnapshotCommand(self.s, f'Purge {n} unused {kind} metatiles',
                                lambda doc: doc.purge_unused_metatiles(tid, kind))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Purge', str(cmd.error))
            return
        self._show()
        self.status_line.setText(f"Purged {n} unused {kind} metatiles — {fr['walkable']} walkable "
                                 f"and {fr['wall']} wall slots free again (undo restores them).")

    def _park_action(self, room, kind):
        tid = self.s.doc.tileset_key(room)
        thr = val(room['record']['collision_threshold'])
        if kind == 'park':
            n, fr = PK.preview(self.s.doc, tid, thr)
            if not n:
                return
            rows = [list(self.canvas.pals[i]) for i in range(4)] if self.canvas.pals else None
            cmd = C.SnapshotCommand(self.s, f'Park {n} unplaced metatiles',
                                    lambda doc: PK.park_unplaced(doc, tid, rows, thr))
            done = (f"Parked {n} unplaced metatiles — {fr['walkable']} walkable and {fr['wall']} "
                    'wall slots free; they stay in the picker (Parked) and take slots again '
                    'when you paint with them.')
        else:
            n = len(PK.parked(self.s.doc, tid))
            if not n or QMessageBox.question(
                    self, 'Delete parked metatiles',
                    f'Forget the {n} parked metatiles of this tileset? (Undo brings them '
                    'back.)') != QMessageBox.Yes:
                return
            cmd = C.SnapshotCommand(self.s, f'Delete {n} parked metatiles',
                                    lambda doc: PK.delete_parked(doc, tid))
            done = f'Deleted {n} parked metatiles.'
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Parked metatiles', str(cmd.error))
            return
        self._show()
        self.status_line.setText(done)

    def _unpark(self, index):
        """S171 r5: a parked metatile clicked in the picker — into the tileset (parking
        other unplaced ones when the sheet is full), then it is the brush."""
        room = self.current_room()
        cv = self.canvas
        if room is None or cv.gfx is None:
            return
        rid, thr = room['id'], cv.gfx.threshold
        rows = [list(cv.pals[i]) for i in range(4)]
        own = bytes(cv.gfx.sheet[:2048])
        pk = PK.parked(self.s.doc, self.s.doc.tileset_key(room))
        if not 0 <= index < len(pk):
            return
        cmd = C.SnapshotCommand(self.s, f"Use parked metatile '{pk[index].get('name')}'",
                                lambda doc: PK.unpark(doc, rid, index, rows, thr, own_sheet=own))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Parked metatile', str(cmd.error))
            return
        new, msg = cmd.result
        self._show()
        self.status_line.setText(msg)
        self._brush_selected(new)
        self.picker.select_metatile(new)

    def _copy_in_row(self, mt, row):
        """S171 r6 (user: "I may want some tiles to be 1 colour and some other tiles to be a
        different (palette-compatible) colour"): a My metatile with the same tiles drawn in
        `row` — the shapes and colour numbers kept, no tileset slot spent; it is the brush."""
        from editor2.core.document import metatile_key
        room = self.current_room()
        if room is None:
            QMessageBox.information(self, 'Copy in row', 'This is a game room (read-only) — '
                                    'Make editable first.')
            return
        tid = self.s.doc.tileset_key(room)
        new = {'name': f"{mt.get('name') or 'metatile'} (row {row})",
               'tiles': [int(t) for t in mt['tiles']], 'pal': int(row)}
        have = [m for m in self.s.doc.metatiles(tid) if metatile_key(m) == metatile_key(new)]
        if not have:
            self.s.undo.push(C.SnapshotCommand(
                self.s, f'Copy in row {row}',
                lambda doc: doc.add_metatile(tid, new['name'], new['tiles'], row)))
            self._show()
        self._brush_selected(have[0] if have else new)
        self.picker.select_metatile(have[0] if have else new)
        self.status_line.setText(f"'{new['name']}' — the same tiles in row {row}'s colours "
                                 '(no new slot); it is the brush')

    def _parked_copy_in_row(self, index, row):
        room = self.current_room()
        if room is None:
            return
        tid = self.s.doc.tileset_key(room)
        self.s.undo.push(C.SnapshotCommand(self.s, f'Copy parked metatile in row {row}',
                                           lambda doc: PK.copy_in_row(doc, tid, index, row)))
        self._show()
        self.status_line.setText(f'A parked copy in row {row} — under Parked; click it to paint')

    def _delete_parked(self, index):
        room = self.current_room()
        if room is None:
            return
        tid = self.s.doc.tileset_key(room)
        self.s.undo.push(C.SnapshotCommand(self.s, 'Delete parked metatile',
                                           lambda doc: PK.delete_parked(doc, tid, [index])))
        self._show()

    def _own_tileset(self):
        """S98 r2: this room stops sharing its tileset (private copy)."""
        room = self.current_room()
        if room is None:
            return
        rid = room['id']
        cmd = C.SnapshotCommand(self.s, 'Own copy of the tileset',
                                lambda doc: doc.set_room_tileset(rid, 'own'))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Own copy of the tileset', str(cmd.error))
        self._show()

    def _relayout_right(self):
        """S96-S131 sized the right-hand splitter's sections; S132 replaced
        them with the side rail (one page at a time) — nothing to lay out."""

    def _reveal(self, widget):
        """Show the rail page holding `widget` and scroll it into view."""
        for key in self.rail.order:
            page = self.rail.page_widget(key)
            if page is widget or page.isAncestorOf(widget):
                self.rail.show_page(key)
                self.rail.ensure_visible(key, widget)
                return

    def _free1_toggled(self, on):
        room = self.current_room()
        pid = self.palettes.pid
        if room is None or not pid:
            return
        self.s.undo.push(C.SnapshotCommand(
            self.s, ('Own' if on else 'Engine') + f' colour 1 for {pid}',
            lambda doc: doc.set_palette_free1(pid, on)))

    def _highlight_tile(self, i):
        self.canvas.set_highlight(None if i < 0 else i)

    def _release_vocab(self, on):
        room = self.current_room()
        if room is None:
            return
        tid = self.s.doc.tileset_key(room)
        self.s.undo.push(C.SnapshotCommand(
            self.s, ('Release' if on else 'Protect') + ' tileset vocabulary',
            lambda doc: doc.set_released(tid, on)))

    def _refresh_minimap(self, only=None):
        """The 4x4 screen thumbnails. S132: `only` = the screen keys to redraw
        (a paint stroke changes one screen; the others come from the cache)."""
        room = self.current_room()
        cache = getattr(self, '_mini_cache', None)
        if only is None or cache is None or cache[0] != room.get('id'):
            cache = self._mini_cache = (room.get('id'), {})
            only = None
        imgs = cache[1]
        keys = self.s.doc.screen_keys(room)
        for k in list(imgs):
            if k not in keys:
                del imgs[k]
        for k in keys:
            if only is not None and k not in only and k in imgs:
                continue
            try:
                imgs[k] = self.s.renderer.render_screen(room, k, 0, 1)
            except Exception:
                imgs.pop(k, None)
        self.minimap.set_screens(dict(imgs), self.key)

    # ------------------------------------------------------------ events
    def _on_structure(self):
        keep = self.room_id
        if keep:
            try:
                self.s.doc.room(keep)
            except KeyError:
                keep = None
                self.room_id = None
        self._fill_rooms(keep=keep)
        if self.vanilla_mid is not None and self.room_id is None:
            self._show()

    def _on_layout(self, lid):
        """A layout grid changed (a paint stroke emits it for the tiles and the
        attr grid). S132: coalesced into ONE side-panel refresh after the canvas
        has repainted, and only the screens drawing that layout are re-rendered."""
        if not self.room_id:
            return
        self._pending_lids = getattr(self, '_pending_lids', set()) | {lid}
        if not getattr(self, '_layout_timer', None):
            from PySide6.QtCore import QTimer
            self._layout_timer = QTimer(self)
            self._layout_timer.setSingleShot(True)
            self._layout_timer.setInterval(0)
            self._layout_timer.timeout.connect(self._layout_settled)
        self._layout_timer.start()

    def _layout_settled(self):
        lids, self._pending_lids = getattr(self, '_pending_lids', set()), set()
        if self.room_id:
            room = self.current_room()
            if room is None:
                return
            keys = set()
            for k in self.s.doc.screen_keys(room):
                for n in range(len(self.s.doc.states(room, k))):
                    ref = self.s.doc.state_layout_ref(room, k, n) or {}
                    if ref.get('id') in lids:
                        keys.add(k)
            self._refresh_minimap(only=keys | {self.key})
            self.picker.set_lists(self._harvest(), self.s.doc.metatiles(self.s.doc.tileset_key(room)))
            self.picker.set_parked(PK.parked(self.s.doc, self.s.doc.tileset_key(room)))
            self._refresh_slots(room)
            if self.canvas.brush:
                self.picker.select_metatile(self.canvas.brush)

    def select_screen(self, key):
        self.key = int(key)
        self.state_idx = 0
        self._show()

    def _jump_screen(self, key):
        if self.vanilla_mid is not None:
            scr = next(s for m, _n, s in self.s.renderer.vanilla_rooms() if m == self.vanilla_mid)
            if key in scr:
                self.select_screen(key)
            return
        room = self.current_room()
        if room and key in self.s.doc.screen_keys(room):
            self.select_screen(key)

    def select_state(self, idx):
        if self.vanilla_mid is not None:
            n = len(self.s.renderer.vanilla_steps(self.vanilla_mid, self.key))
            self.state_idx = max(0, min(int(idx), n - 1))
            self._show()
            return
        room = self.current_room()
        if room is None:
            return
        n = len(self.s.doc.states(room, self.key))
        self.state_idx = max(0, min(int(idx), n - 1))
        self._show()

    def _state_box_changed(self, i):
        if i >= 0 and i != self.state_idx and (self.room_id or self.vanilla_mid is not None):
            self.select_state(i)

    def _set_tool(self, name):
        self.canvas.set_tool(name)
        self.canvas.setFocus()

    def _build_move_button(self):
        """Moving a group of cells (canvas.move_selection, core/cell_shift.py): the
        arrow keys do it on the canvas; this menu has the same moves, the row / column /
        screen selections and the two options."""
        self.move_btn = QToolButton()
        self.move_btn.setText('Move')
        self.move_btn.setStyleSheet('QToolButton::menu-indicator { image: none; }')
        self.move_btn.setPopupMode(QToolButton.InstantPopup)
        self.move_btn.setToolTip(
            'Move the selected cells one cell at a time (the arrow keys on the room do the '
            'same). Select a rectangle by dragging, any shape with ⌘/Ctrl+click or drag, '
            'or whole rows / columns from this menu.')
        m = QMenu(self.move_btn)
        m.setToolTipsVisible(True)

        def run(fn):
            def go(*_a):
                if self.canvas.tool != 'select':
                    self._set_tool('select')
                fn()
                self.canvas.setFocus()
            return go
        for text, d in (('Move left   ←', (-1, 0)), ('Move right   →', (1, 0)),
                        ('Move up   ↑', (0, -1)), ('Move down   ↓', (0, 1))):
            m.addAction(text, run(lambda d=d: self.canvas.move_selection(*d)))
        m.addSeparator()
        a = m.addAction('Select the whole row(s)',
                        run(lambda: self.canvas.select_rows()))
        a.setToolTip('Every row the selection touches (or the row under the mouse)')
        a = m.addAction('Select the whole column(s)',
                        run(lambda: self.canvas.select_columns()))
        a.setToolTip('Every column the selection touches (or the column under the mouse)')
        m.addAction('Select the whole screen   ⌘/Ctrl+A',
                    run(lambda: self.canvas.select_all_cells()))
        m.addAction('Select nothing   Esc', run(lambda: self.canvas.clear_cell_selection()))
        m.addSeparator()
        self.act_move_wrap = m.addAction('Wrap round at the screen edge')
        self.act_move_wrap.setCheckable(True)
        self.act_move_wrap.setToolTip(
            'On: a cell pushed past an edge comes back on the opposite edge (a whole row '
            'moved left rotates). Off: a move that would push a cell off the screen is '
            'refused.')
        self.act_move_wrap.toggled.connect(lambda on: setattr(self.canvas, 'move_wrap', on))
        grp = QActionGroup(m)
        for gap, text, tip in (
                ('swap', 'Gap: the tiles pushed aside fill it',
                 'Nothing is lost: the cells the selection moves onto slide into the space '
                 'it leaves, so moving back undoes the move.'),
                ('brush', 'Gap: fill it with the brush',
                 'The space the selection leaves is painted with the current brush; the '
                 'cells it moves onto are overwritten.')):
            a = m.addAction(text)
            a.setCheckable(True)
            a.setChecked(gap == 'swap')
            a.setToolTip(tip)
            a.triggered.connect(lambda _c, g=gap: setattr(self.canvas, 'move_gap', g))
            grp.addAction(a)
        m.addSeparator()
        a = m.addAction('Any shape: ⌘/Ctrl+click or drag adds / removes cells')
        a.setEnabled(False)
        a = m.addAction('Doors, NPCs and other objects stay where they are')
        a.setEnabled(False)
        self.move_btn.setMenu(m)
        return self.move_btn

    def _tool_changed(self, name):
        self.tool_actions[name].setChecked(True)
        if name in ('paint', 'rect', 'fill', 'pick'):
            # S132: painting needs the brushes — open the Tiles page
            self.rail.show_page('tiles')
        elif name == 'stamp':                     # S174: the stamps to choose from
            self.rail.show_page('stamps')
            if self.canvas.stamp_brush is None:
                self.canvas.set_stamp_brush(self.stamps_panel.current_id())
        b = self.layer_buttons.get('walk')
        if b is not None and b.isChecked() != (name == 'walk'):
            b.blockSignals(True)
            b.setChecked(name == 'walk')
            b.blockSignals(False)
            self.canvas.set_layer('walk', name == 'walk')

    def _play_toggled(self, on):
        self.play_btn.setText('■ Stop' if on else '▶ Play')
        self.canvas.set_preview(on)

    def _walk_button(self, on):
        self._set_tool('walk' if on else 'select')

    def _update_brush_label(self):
        b = self.canvas.brush
        self.brush_label.setText('  brush: none  ' if not b else
                                 f"  brush: {b.get('name', 'metatile')} {b['tiles']} pal {b.get('pal')}  ")
        self.brush_label.setToolTip(self.brush_label.text().strip())

    # ------------------------------------------------------------- S173 view aids
    def _zoom_changed(self, z):
        zs = self._zooms
        i = min(range(len(zs)), key=lambda j: abs(zs[j] - z))
        self.zoom_box.blockSignals(True)
        self.zoom_box.setCurrentIndex(i)
        self.zoom_box.blockSignals(False)

    def _clean_changed(self, on):
        if on and not self.clean_btn.isChecked():
            self.status_line.setText('Clean view (H held): the art only — release H for the '
                                     'grid and markers again.')
        elif not on:
            self.status_line.setText(self.HELP)

    def _picker_hover_mt(self, mt):
        """S173 (user: "Show where tile is used is good"): the cells of this screen
        drawn with the metatile under the mouse in the picker, outlined in magenta; the
        status line counts them (this screen / the whole room)."""
        n = self.canvas.set_used(mt)
        if mt is None:
            return
        room = self.current_room()
        total = None
        if room is not None and self.vanilla_mid is None:
            try:
                total = len(self.s.doc._cells_of(room, mt))
            except Exception:                                    # noqa: BLE001
                total = None
        where = (f'used on {n} cell{"s" if n != 1 else ""} of this screen'
                 + (f', {total} in the whole room' if total is not None else ''))
        if n == 0 and not total:
            where = 'not used in this room yet'
        self.status_line.setText(self.status_line.text().split('   ⟶ ')[0] + '   ⟶ ' + where)

    def _view_source(self):
        if self.vanilla_mid is not None:
            return ('vanilla', self.vanilla_mid)
        if self.room_id is not None:
            return ('custom', self.room_id)
        return None

    def _open_room_view(self):
        """S173 (user: "Whole room view - yes")."""
        from editor2.app.rooms.room_view import WholeRoomView
        if getattr(self, 'room_view', None) is None:
            self.room_view = WholeRoomView(self.s, self)
            self.room_view.screenPicked.connect(self.select_screen)
        self.room_view.show()
        self.room_view.raise_()
        self.room_view.activateWindow()
        self._sync_room_view()

    def _sync_room_view(self):
        rv = getattr(self, 'room_view', None)
        if rv is None or not rv.isVisible():
            return
        src = self._view_source()
        if src is not None:
            rv.show_room(src, self.key, self.state_idx)

    def _open_reference(self):
        """S173 (user: "Reference window - YES"): any room in a window of its own."""
        from editor2.app.rooms.room_view import ReferenceWindow
        first = getattr(self, 'ref_win', None) is None
        if first:
            self.ref_win = ReferenceWindow(self.s, self)
            self.ref_win.brushOffered.connect(self._reference_brush)
        self.ref_win.show()
        self.ref_win.raise_()
        self.ref_win.activateWindow()

    def _reference_brush(self, mt, sheet):
        """Right-click in the reference window: the cell becomes the brush when that room
        draws with the same tiles as this one; else say how to bring it over (Borrow)."""
        room = self.current_room()
        cv = self.canvas
        if room is None or cv.gfx is None or self.vanilla_mid is not None:
            self.status_line.setText('Reference: open one of YOUR rooms to paint with what '
                                     'you take from the reference.')
            return
        mine = P2.pad_sheet(bytes(cv.gfx.sheet))
        theirs = P2.pad_sheet(bytes(sheet or b''))
        same = all(mine[P2.slot_key(t) * 16:P2.slot_key(t) * 16 + 16]
                   == theirs[P2.slot_key(t) * 16:P2.slot_key(t) * 16 + 16]
                   for t in mt['tiles'])
        if not same:
            self.status_line.setText(
                'Reference: that room draws with other tiles — Tiles page → Borrow → pick '
                'that room to bring its tiles into this one.')
            return
        mt = dict(mt, name='from the reference')
        self.picker.select_metatile(mt)
        self._brush_selected(mt)
        self.status_line.setText(f"Brush from the reference: {mt['tiles']} palette "
                                 f"{mt.get('pal')} — this room's colours.")

    # ------------------------------------------------------------ S174 stamps
    def _refresh_stamps(self):
        from editor2.core import stamps as ST
        todo = ST.unclaimed(self.s.doc)
        if todo and not getattr(self, '_claiming', False):
            # r2: stamps placed before S174 r2 — their colour rows into the palette, once
            self._claiming = True
            try:
                cmd = C.SnapshotCommand(self.s, 'Stamps: their colours into the palette',
                                        lambda d: [ST.claim(d, REPO, rid, i) for rid, i in todo])
                self.s.undo.push(cmd)
                if cmd.error is None:
                    self.status_line.setText(f'{len(todo)} stamp(s): their colour rows are now in '
                                             'the palette (Palettes page).')
                    self._show()
                    return
            finally:
                self._claiming = False
        self._refresh_stamp_rows()
        try:
            self.stamps_panel.set_library(self.s.doc)
        except Exception as e:                                   # noqa: BLE001
            self.status_line.setText(f'Stamps: {e}')
        self._stamp_selected(self.canvas.stamp_sel)

    # ------------------------------------------------ a screen's own colours (S176)
    def _stamp_rows_sim(self):
        """{(room id, placement, state): rows} from the cached stamp simulation (may be {})."""
        c = getattr(self.s, '_stamp_sim', None)
        return {k: v.get('rows') or [] for k, v in (c[1] if c else {}).items()}

    def _refresh_pal_scope(self, room):
        """The Palettes page's strip: whose colours the rows are; the rows that are not the
        room's; the mini-map's strips; the scroll warning."""
        from editor2.core import screen_palettes as SP
        doc = self.s.doc
        if room is None:
            self.pal_scope.setText(
                '<div style="background:#3a3a40; color:#ddd; padding:5px;">A game room '
                '(read-only): <b>Make editable</b> to change its colours.</div>')
            for b in (self.btn_screen_own, self.btn_screen_room):
                b.setVisible(False)
            self.pal_scroll_warn.setVisible(False)
            self.palettes.set_notes({})
            self.minimap.set_own_palettes({}, False)
            return
        key, st = self.key, self.state_idx
        keys = doc.screen_keys(room)
        name = doc.room_name(room)
        eff = doc.effective_palette(room, key, st)
        base = SP.room_palette(room)
        own_scr = SP.own(doc, room, key)
        sts = doc.states(room, key)
        own_state = sts[st].get('palette') if (doc.screen(room, key).get('states')
                                               and st < len(sts)) else None
        owners = SP.screens_with_own(doc, room)
        try:
            shown = self.s.renderer.room_palettes(room, key, st)
        except Exception:                                        # noqa: BLE001
            shown = None
        notes = {}
        diff = []
        if (own_scr or own_state) and shown is not None and eff != base:
            # the room's rows as another screen shows them: a screen without its own
            other = next((k for k in keys if k not in owners), None)
            try:
                room_shown = (self.s.renderer.room_palettes(room, other, 0)
                              if other is not None else None)
            except Exception:                                    # noqa: BLE001
                room_shown = None
            if room_shown is not None:
                diff = SP.differing(shown, room_shown)
                notes = {r: ('not the room\'s', '#ff9a50') for r in diff}
        self.palettes.set_notes(notes)
        many = len(keys) > 1
        if own_state and eff == own_state:
            txt = (f'<div style="background:#6a3d10; color:#ffe0b8; padding:5px;"><b>STATE {st} '
                   f'OF SCREEN {key}: ITS OWN COLOURS</b> — only this state of this screen. '
                   + (f"Row{'s' if len(diff) != 1 else ''} {', '.join(map(str, diff))} "
                      f"{'are' if len(diff) != 1 else 'is'} not the room's." if diff else
                      'Every row is still the same as the room\'s.') + '</div>')
        elif own_scr:
            txt = (f'<div style="background:#6a3d10; color:#ffe0b8; padding:5px;"><b>SCREEN '
                   f'{key}: ITS OWN COLOURS</b> — a colour changed here changes this screen '
                   'only. '
                   + (f"Row{'s' if len(diff) != 1 else ''} {', '.join(map(str, diff))} "
                      f"{'are' if len(diff) != 1 else 'is'} not the room's." if diff else
                      'Every row is still the same as the room\'s — change the rows you need.')
                   + '</div>')
        else:
            n_room = len([k for k in keys if k not in owners])
            txt = ('<div style="background:#1f3f5c; color:#d4e8ff; padding:5px;"><b>THE ROOM\'S '
                   f'COLOURS</b> — {name}: '
                   + (f'{n_room} of its {len(keys)} screens draw with these 4 rows; a colour '
                      'changed here changes all of them.' if many else
                      'its one screen draws with these 4 rows.')
                   + (f" Screen{'s' if len(owners) != 1 else ''} "
                      f"{', '.join(str(k) for k in sorted(owners))} "
                      f"{'have' if len(owners) != 1 else 'has'} colours of "
                      f"{'their' if len(owners) != 1 else 'its'} own." if owners else '')
                   + '</div>')
        self.pal_scope.setText(txt)
        self.btn_screen_own.setText(f'Give screen {key} its own colours')
        self.btn_screen_own.setVisible(not own_scr and many)
        self.btn_screen_room.setVisible(bool(own_scr))
        self.btn_screen_room.setText(f'Use the room\'s colours on screen {key} again')
        # the mini-map: a strip of colours in the corner of every screen with its own
        strips = {}
        for k in owners:
            try:
                p8 = self.s.renderer.room_palettes(room, k, 0)
                strips[k] = [tuple(p8[r][0]) for r in range(4)]
            except Exception:                                    # noqa: BLE001
                strips[k] = [(255, 150, 40)] * 4
        self.minimap.set_own_palettes(strips, many)
        lines = []
        if owners:
            try:
                rep = SP.scroll_report(doc, self.s.renderer, room, self._stamp_rows_sim())
                lines = SP.report_text(doc, room, rep, key)
            except Exception:                                    # noqa: BLE001
                lines = []
        self.pal_scroll_warn.setText('⚠ ' + '\n⚠ '.join(lines) if lines else '')
        self.pal_scroll_warn.setVisible(bool(lines))

    def _screen_colours(self, key, own):
        """Give screen `key` its own colours (a copy of what it shows) / back to the room's.
        One undo step; the stamps on the screen claim their rows again."""
        from editor2.core import screen_palettes as SP
        from editor2.core import stamps as ST
        room = self.current_room()
        if room is None or self.vanilla_mid is not None:
            return None
        rid = room['id']
        shown = self.s.renderer.room_palettes(room, key, 0)

        def op(d):
            r = d.room(rid)
            if own:
                pid = SP.give(d, r, key, shown)
            else:
                pid = SP.drop(d, r, key)
                for i, pl in enumerate(r.get('stamps') or []):
                    if int(pl.get('screen', -1)) == int(key):
                        ST.claim(d, REPO, rid, i)
            return pid
        cmd = C.SnapshotCommand(self.s, f'Screen {key}: its own colours' if own else
                                f'Screen {key}: the room\'s colours', op)
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Screen colours', str(cmd.error))
            return None
        self._show()
        self.rail.show_page('palettes')
        self.status_line.setText(
            (f'Screen {key} has its own colours now ({cmd.result}) — it looks the same until you '
             'change a row: double-click a colour. The other screens keep the room\'s.')
            if own else f'Screen {key} draws with the room\'s colours again.')
        return cmd.result

    def _refresh_stamp_rows(self):
        """r2: under the palette — which rows stamps use (they stay theirs)."""
        from editor2.core import stamps as ST
        room = self.current_room()
        pid = None
        if room is not None and self.vanilla_mid is None:
            pid, words = self.s.renderer.room_palettes_555(room, self.key, self.state_idx)
            pid = pid if words else None
        rep = ST.rows_report(self.s.doc, pid) if pid else {}
        self.pal_stamps.setText('' if not rep else 'Rows stamps use (written here when placed; '
                                'paint tiles with them freely — do not recolour them): '
                                + '; '.join(f"row {r}: {', '.join(n)}" for r, n in sorted(rep.items())))
        self.pal_stamps.setVisible(bool(rep))

    def _stamp_room(self, what):
        room = self.current_room()
        if room is None or self.vanilla_mid is not None:
            self.status_line.setText(f'{what}: open one of your rooms (a game room: Make editable '
                                     'first).')
            return None
        return room

    def _stamp_run(self, label, op, select=None):
        cmd = C.SnapshotCommand(self.s, label, op)
        self.s.undo.push(cmd)
        if cmd.error is not None:
            self.status_line.setText(f'{label}: {cmd.error}')
            return None
        if select is not None:
            self.canvas.stamp_sel = select(cmd.result)
        self._show()
        return cmd.result

    def _stamp_import(self, path=None):
        from PySide6.QtWidgets import QFileDialog
        from editor2.core import stamps as ST
        from editor2.app.rooms.stamps_panel import StampImportDialog
        if path is None:
            path, _f = QFileDialog.getOpenFileName(self, 'Import a stamp', '',
                                                   'PNG pictures (*.png)')
            if not path:
                return None
        try:
            dlg = StampImportDialog(path, self)
        except Exception as e:                                   # noqa: BLE001
            QMessageBox.warning(self, 'Import a stamp', str(e))
            return None
        if getattr(self, '_import_auto', None) is not None:      # tests
            vals = self._import_auto(dlg)
            if vals is None:
                return None
        else:
            if dlg.exec() != QDialog.Accepted:
                return None
            vals = dlg.values()
        cmd = C.SnapshotCommand(self.s, f"Stamp library: {vals['name']}",
                                lambda d: ST.add_to_library(d, path, vals['name'], vals['w'],
                                                            vals['h'], vals['speed']))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Import a stamp', str(cmd.error))
            return None
        self._refresh_stamps()
        self.stamps_panel.choose(cmd.result)
        self.rail.show_page('stamps')
        self.status_line.setText(f"Stamp '{vals['name']}' added — the Stamp tool (T) puts it "
                                 'down: click a cell on the canvas.')
        return cmd.result

    def _stamp_replace(self, sid, path=None):
        """S176: Stamps → Replace picture… — another PNG for a library stamp; every placement
        keeps its place (stamps.replace_picture) and claims its colour rows again. One undo
        step."""
        from PySide6.QtWidgets import QFileDialog
        from editor2.core import stamps as ST
        from editor2.app.rooms.stamps_panel import StampImportDialog
        st = ST.stamp_of(self.s.doc.custom, sid)
        if st is None:
            return None
        if path is None:
            path, _f = QFileDialog.getOpenFileName(
                self, f"A new picture for '{st['name']}'", '', 'PNG pictures (*.png)')
            if not path:
                return None
        try:
            dlg = StampImportDialog(path, self)
        except Exception as e:                                   # noqa: BLE001
            QMessageBox.warning(self, 'Replace picture', str(e))
            return None
        dlg.setWindowTitle(f"A new picture for '{st['name']}'")
        dlg.name.setText(st['name'])
        dlg.name.setEnabled(False)
        i = dlg.speed.findData(int(st.get('speed') or ST.SPEED_DEFAULT))
        if i >= 0:
            dlg.speed.setCurrentIndex(i)
        dlg.speed.setEnabled(False)
        if getattr(self, '_import_auto', None) is not None:      # tests
            vals = self._import_auto(dlg)
            if vals is None:
                return None
        else:
            if dlg.exec() != QDialog.Accepted:
                return None
            vals = dlg.values()

        def op(d):
            moved = ST.replace_picture(d, sid, path, vals['w'], vals['h'])
            warns = [ST.claim(d, REPO, rid, j) for rid, j in moved]
            return len(moved), [w for w in warns if w]
        cmd = C.SnapshotCommand(self.s, f"Stamp picture: {st['name']}", op)
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Replace picture', str(cmd.error))
            return None
        self._show()
        self._refresh_stamps()
        self.stamps_panel.choose(sid)
        n, warns = cmd.result
        self.status_line.setText(
            f"Stamp '{st['name']}': the new picture, {n} placed stamp{'s' if n != 1 else ''} "
            'kept where ' + ('they are' if n != 1 else 'it is')
            + (f' — {len(warns)} with a colour warning ("!" on the canvas)' if warns else '')
            + '. ⌘Z puts the old picture back.')
        return n

    def _stamp_chosen(self, sid):
        self.canvas.set_stamp_brush(sid)
        if sid and self.canvas.tool != 'stamp':
            self._set_tool('stamp')

    def _stamp_rename(self, sid):
        from PySide6.QtWidgets import QInputDialog
        from editor2.core import stamps as ST
        st = ST.stamp_of(self.s.doc.custom, sid)
        if st is None:
            return
        name, ok = QInputDialog.getText(self, 'Rename stamp', 'Name', text=st['name'])
        if ok and name.strip():
            self._stamp_run('Rename stamp', lambda d: ST.set_library(d, sid, name=name.strip()[:40]))

    def _stamp_remove_lib(self, sid, ask=True):
        from editor2.core import stamps as ST
        st = ST.stamp_of(self.s.doc.custom, sid)
        if st is None:
            return
        n = len(ST.uses(self.s.doc, sid))
        if ask and QMessageBox.question(
                self, 'Remove stamp',
                f"Take '{st['name']}' out of the library"
                + (f" and off the {n} place{'s' if n != 1 else ''} it is on" if n else '')
                + '? The tiles under it stay as they are (they were never changed).')                 != QMessageBox.Yes:
            return
        self.canvas.stamp_sel = None
        if self.canvas.stamp_brush == sid:
            self.canvas.set_stamp_brush(None)
        self._stamp_run('Remove stamp', lambda d: ST.remove_from_library(d, sid))

    def _stamp_speed(self, sid, v):
        from editor2.core import stamps as ST
        self._stamp_run('Stamp speed', lambda d: ST.set_library(d, sid, speed=int(v)))

    def _stamp_warn_status(self, idx, verb):
        info = self.canvas.stamp_info(idx) if idx is not None else None
        if info and (info.get('warn') or info.get('error')):
            self.status_line.setText(f"{verb} — ⚠ {info.get('error') or info['warn']}")
        else:
            self.status_line.setText(f'{verb}. The tiles under it are unchanged; the build '
                                     'draws it in.')

    def _stamp_place(self, cell, sid=None, lit=True, light=None, label='Stamp'):
        from editor2.core import stamps as ST
        room = self._stamp_room('Stamp')
        if room is None:
            return None
        sid = sid or self.canvas.stamp_brush or self.stamps_panel.current_id()
        st = ST.stamp_of(self.s.doc.custom, sid) if sid else None
        if st is None:
            self.rail.show_page('stamps')
            self.status_line.setText('Stamp: choose a stamp on the Stamps page first (or Import '
                                     'PNG… one).')
            return None
        x, y = ST.anchor(st, cell)
        rid, key = room['id'], self.key

        def op(d):
            j = ST.place(d, rid, sid, key, x, y, lit=lit, light=light)
            ST.claim(d, REPO, rid, j)          # r2: its colour rows into the palette
            return j
        i = self._stamp_run(label, op, select=lambda r: r)
        if i is not None:
            self._stamp_warn_status(i, f"{label}: '{st['name']}' at cell ({x},{y})")
        return i

    def _stamp_selected(self, idx):
        from editor2.core import stamps as ST
        room = self.current_room()
        if room is None or idx is None or idx >= len(room.get('stamps') or []):
            self.stamps_panel.show_placement(None)
            return
        pl = room['stamps'][idx]
        self.stamps_panel.show_placement(pl, ST.stamp_of(self.s.doc.custom, pl['stamp']),
                                         self.canvas.stamp_info(idx))

    def _stamp_move(self, idx, x, y):
        from editor2.core import stamps as ST
        room = self._stamp_room('Move stamp')
        if room is None:
            return
        rid = room['id']
        cmd = C.SnapshotCommand(self.s, 'Move stamp', lambda d: (ST.move(d, rid, idx, x, y),
                                                                 ST.claim(d, REPO, rid, idx)))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            self.status_line.setText(f'Move stamp: {cmd.error}')
            self._show()
            return
        self.canvas.stamp_sel = idx
        self._show()
        self._stamp_warn_status(idx, f'Stamp moved to cell ({x},{y})')

    def _stamp_delete(self, idx):
        from editor2.core import stamps as ST
        room = self._stamp_room('Remove stamp')
        if room is None:
            return
        rid = room['id']
        self.canvas.stamp_sel = None
        cmd = C.SnapshotCommand(self.s, 'Remove stamp', lambda d: ST.remove(d, rid, idx))
        self.s.undo.push(cmd)
        self._show()
        self.status_line.setText(f'Remove stamp: {cmd.error}' if cmd.error is not None else
                                 'Stamp removed — the tiles under it are exactly as they were.')

    def _stamp_copy(self, idx):
        room = self.current_room()
        if room is None or idx is None:
            return
        self._stamp_clip = dict(room['stamps'][idx])
        self.status_line.setText('Stamp copied — ⌘V puts it under the mouse (any screen, any of '
                                 'your rooms).')

    def _stamp_paste(self, cell):
        c = self._stamp_clip
        if not c:
            self.status_line.setText('Paste: copy a stamp first (Stamp tool, select it, ⌘C).')
            return None
        return self._stamp_place(cell, sid=c['stamp'], lit=c.get('lit', True),
                                 light=c.get('light'), label='Paste stamp')

    def _stamp_set_light(self, lit=None, light=False):
        from editor2.core import stamps as ST
        room = self._stamp_room('Stamp light')
        idx = self.canvas.stamp_sel
        if room is None or idx is None:
            return
        rid = room['id']
        self._stamp_run('Stamp light', lambda d: (ST.set_light(d, rid, idx, lit=lit, light=light),
                                                  ST.claim(d, REPO, rid, idx)),
                        select=lambda _r: idx)
        self._stamp_warn_status(idx, 'Stamp light changed')

    def _stamp_menu(self, idx, pos):
        from editor2.core import stamps as ST
        room = self.current_room()
        if room is None:
            return
        pl = room['stamps'][idx]
        m = QMenu(self)
        a = m.addAction('Light (its glow)')
        a.setCheckable(True)
        a.setChecked(pl.get('lit', True))
        a.triggered.connect(lambda on: self._stamp_set_light(lit=on))
        sub = m.addMenu('Light colour')
        for name, rgb in ST.LIGHTS:
            sub.addAction(name, lambda v=(ST.colour_text(rgb) if rgb else None):
                          self._stamp_set_light(light=v))
        sub.addAction('Custom…', lambda: (self.stamps_panel.light.setCurrentIndex(
            self.stamps_panel.light.count() - 1), self.stamps_panel._light(0)))
        m.addSeparator()
        m.addAction('Copy (⌘C)', lambda: self._stamp_copy(idx))
        m.addAction('Remove (Del)', lambda: self._stamp_delete(idx))
        m.exec(pos)

    def _still_cell(self, cell):
        """S173 the Still tool (user: "Select a tile and click on it to stop all animation
        for that tile" → "stop entirely … Make a new un-animated tile I can use. Do NOT count
        the previous animated tile as used … yes [own animations too] … I want to choose a
        frame"): the frames of the clicked cell → choose one → a NEW still metatile in My
        metatiles (animate.make_still_tile), the brush; no cell of the map changes."""
        cv = self.canvas
        room = self.current_room()
        if room is None or self.vanilla_mid is not None or cv.tiles is None:
            self.status_line.setText('Still: a game room is read-only — Make editable first.')
            return
        cx, cy = cell
        if not cv.cell_moves(cx, cy):
            self.status_line.setText(
                f'Still: cell ({cx},{cy}) does not move in this room. The Anim layer outlines '
                'the tiles that do (dashed teal).')
            return
        from editor2.core import animate as AN
        from editor2.app.rooms.room_view import StillFrameDialog
        mt = cv.cell_metatile(cx, cy)
        frames = AN.cell_frames(cv.anim_mid, self.s.doc.tile_anims(room), cv.gfx.sheet,
                                mt['tiles'])
        start = 0
        if cv.previewing():
            now = cv.cell_gfx_now(cx, cy)
            start = frames.index(now) if now in frames else 0
        dlg = StillFrameDialog(self.s.renderer, cv.gfx.sheet, cv.pals, mt, frames, start,
                               cell=(cx, cy), parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        k = dlg.chosen()
        self._make_still_tile(mt, frames[k], k, cell=(cx, cy))

    def _make_still_tile(self, mt, gfx, frame, cell=None):
        """S173 r2 (user: "I made the animation still but the play here button shows it
        still animating in-game"): the clicked cell gets the new still tile too (r1 only
        made the tile — nothing on the map changed, so the cell kept moving)."""
        room = self.current_room()
        rid = room['id']
        own = bytes(self.canvas.gfx.sheet[:2048])
        place = (self.canvas.lid, cell[0], cell[1]) \
            if cell is not None and self.canvas.lid is not None else None
        cmd = C.SnapshotCommand(self.s, 'Still tile',
                                lambda doc: doc.make_still_tile(rid, mt, list(gfx),
                                                                own_sheet=own, frame=frame,
                                                                place=place))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Still tile', str(cmd.error))
            return None
        note = getattr(self.s.doc, 'last_import_note', '')
        self._show()
        if cmd.result is not None:
            self.picker.select_metatile(cmd.result)
            self._brush_selected(cmd.result)
        self.status_line.setText('Still: ' + note + ' — it is your brush now (Paint) for '
                                 'other cells; the moving tile is unchanged elsewhere.')
        return cmd.result

    def _foreign_brush(self, mt):
        """Same-sheet brush from another room (S99 r2): if that room animates
        the metatile's slots but this room does not, offer its animation."""
        room = self.current_room()
        sel = self.foreign_box.currentData()
        if self._foreign_room() is not None:     # S171 r3: your room on the same tileset
            sel = None
        if room is not None and sel is not None and int(sel) < THEME_KEY:
            from editor2.core import animation as ANIM
            mid = int(sel)
            e = ANIM.map_entry(mid)
            slots = ANIM.slots(mid)
            info = self.s.doc.room_animation(room)
            if e.get('slots') and not e.get('inert_in_vanilla') and info['map'] != mid \
                    and any(P2.slot_key(t) in slots for t in mt['tiles']):
                stop = (f" The current animation ({PN.vanilla_name(info['map'])}: {info['text']}) stops."
                        if info['slots'] else '')
                if QMessageBox.question(
                        self, 'Animated tile',
                        f"This tile moves in the game room {PN.vanilla_name(mid)} "
                        f"({ANIM.describe_effects(mid)}). Make this room play that animation "
                        f"so it moves here too?{stop}") == QMessageBox.Yes:
                    self._animation_chosen(f'0x{mid:02X}')
        self._brush_selected(mt)

    def _brush_selected(self, mt):
        self.canvas.set_brush(mt)
        self._update_brush_label()
        if self.canvas.tool in ('select', 'walk', 'pick', 'still'):
            self._set_tool('paint')
        self.canvas.setFocus()

    def _brush_picked(self, mt):
        self.picker.select_metatile(mt)
        self._update_brush_label()
        if self.canvas.tool in ('select', 'pick'):
            self._set_tool('paint')

    def _hover(self, text):
        self.status_line.setText(text or self.HELP)

    def _marker_selected(self, sel):
        self.inspector.show_selection(sel, editable=self.current_room() is not None)
        self._sel_npc = None
        self._sel_exit = None
        if sel:
            self.status_line.setText(sel['label'])
            ref = sel.get('ref')
            if sel['kind'] == 'npc' and ref and ref[0] == 'npc':
                self._show_npc_panel(ref[1], ref[2])
            elif sel['kind'] in ('examine', 'step', 'spawn') and ref and ref[0] == 'npc':
                self._show_spot_panel(ref[1], ref[2])
            elif sel['kind'] == 'statue' and ref and ref[0] == 'npc':     # S154
                self._show_statue_panel(ref[1])
            elif (sel['kind'] == 'monument' or sel['kind'].startswith('archive')) \
                    and ref and ref[0] == 'npc':                           # S158
                self._show_hint_panel(ref[1])
            elif sel['kind'] == 'jump' and ref and ref[0] == 'npc':          # S175
                self._show_jump_panel(ref[1])
            elif sel['kind'] == 'jump_land' and ref and ref[0] == 'jump_land':
                self.status_line.setText(sel['label'] + ' — drag it up / down to change where '
                                         'the player lands; double-click: the jump')
            elif sel['kind'] in ('door', 'door_open', 'door_dead') and ref:
                self._show_door_panel(ref)
            elif sel['kind'] in ('exit', 'stairs', 'portal') and ref and ref[0] == 'exit':
                self._show_exit_panel(ref[1], ref[2])

    # ------------------------------------------- objects: move to screen / cut / copy / paste
    @staticmethod
    def _object_of(ref):
        """(kind 'npc' | 'exit', entry) of a canvas marker ref, or None."""
        if not ref or ref[0] not in ('npc', 'exit') or not isinstance(ref[2], dict):
            return None
        return ref[0], ref[2]

    @staticmethod
    def _screen_label(k):
        return f'screen {k}  (col {k % 4}, row {k // 4})'

    def _object_menu(self, ref, cell, gpos):
        room = self.current_room()
        if room is None:
            return
        m = QMenu(self)
        obj = self._object_of(ref)
        if obj is not None:
            sub = m.addMenu('Move to screen ▸')
            for k in self.s.doc.screen_keys(room):
                if k != self.key:
                    sub.addAction(self._screen_label(k),
                                  lambda _c=False, k=k: self._object_move(ref, k))
            m.addAction('Cut  (⌘X)', lambda: self._object_clip('cut', ref))
            m.addAction('Copy  (⌘C)', lambda: self._object_clip('copy', ref))
        a = m.addAction(f'Paste here {tuple(cell)}  (⌘V)', lambda: self._object_paste(cell))
        a.setEnabled(bool(self._obj_clip) and self._obj_clip['room_id'] == self.room_id)
        m.addSeparator()
        m.addAction('Eyedrop this tile', lambda: self.canvas._pick(cell))
        m.exec(gpos)

    def _object_done(self, kind, to_key, x, y, warnings, verb):
        """Show screen to_key with the object at (x, y) selected; say what happened."""
        if self.key != int(to_key):
            self.select_screen(to_key)
        else:
            self._show()
        room = self.current_room()
        if kind == 'exit':
            self._select_exit_at((x, y))
        else:
            for i, e in enumerate(self.s.doc.npc_entries(room, self.key, self.state_idx)):
                if self.s.doc.object_pos(room, 'npc', e) == (int(x), int(y)):
                    self._after_npc_edit(i)
                    break
        txt = f'{verb} — screen {to_key} ({x},{y}), in every room state there.'
        if warnings:
            txt += '  ⚠ ' + ' · '.join(warnings)
        self.status_line.setText(txt)

    def _object_move(self, ref, to_key, x=None, y=None, src_key=None):
        """Move the object (every state of its screen) to screen to_key (every state)."""
        obj = self._object_of(ref)
        if obj is None or self.current_room() is None:
            return
        kind, entry = obj
        entry = copy.deepcopy(entry)
        rid, key = self.room_id, self.key if src_key is None else int(src_key)
        ox, oy = self.s.doc.object_pos(self.current_room(), kind, entry)
        x = ox if x is None else int(x)
        y = oy if y is None else int(y)
        label = self.s.doc.object_label(kind, entry)
        if kind == 'exit' and int(to_key) != key:
            dead = self._dead_edge((x, y), 'door' if entry.get('door') else 'exit', key=int(to_key))
            if dead:
                QMessageBox.warning(self, 'Cannot move it there', dead)
                return
        cmd = self._door_op(f'Move {label} to screen {to_key} ({x},{y})',
                            lambda doc: doc.move_object(rid, key, kind, entry, to_key, x, y))
        if cmd is not None:
            self._object_done(kind, to_key, x, y, cmd.result or [], f'Moved {label}')

    def _object_clip(self, mode, ref):
        obj = self._object_of(ref)
        if obj is None:
            return
        kind, entry = obj
        label = self.s.doc.object_label(kind, entry)
        self._obj_clip = {'mode': mode, 'room_id': self.room_id, 'key': self.key, 'kind': kind,
                          'entry': copy.deepcopy(entry), 'label': label}
        self.canvas.paste_ready = True
        self.status_line.setText(f"{'Cut' if mode == 'cut' else 'Copied'} {label} — pick a "
                                 'screen, point at a tile and press ⌘V (or right-click → Paste '
                                 'here).')

    def _object_paste(self, cell):
        clip = self._obj_clip
        if not clip:
            return
        if self.current_room() is None or clip['room_id'] != self.room_id:
            self.status_line.setText('Paste works inside the room the object came from — open '
                                     'that room again.')
            return
        if cell is None:
            self.status_line.setText('Point at the tile to paste on, then press ⌘V.')
            return
        x, y = int(cell[0]), int(cell[1])
        kind, entry, rid, to_key = clip['kind'], clip['entry'], self.room_id, self.key
        if kind == 'exit' and (to_key != clip['key'] or clip['mode'] == 'copy'):
            dead = self._dead_edge((x, y), 'door' if entry.get('door') else 'exit', key=to_key)
            if dead:
                QMessageBox.warning(self, 'Cannot put it there', dead)
                return
        if clip['mode'] == 'cut':
            src = clip['key']
            cmd = self._door_op(f"Move {clip['label']} to screen {to_key} ({x},{y})",
                                lambda doc: doc.move_object(rid, src, kind, entry, to_key, x, y))
            if cmd is not None:
                self._obj_clip = None
                self.canvas.paste_ready = False
                self._object_done(kind, to_key, x, y, cmd.result or [], f"Moved {clip['label']}")
            return
        cmd = self._door_op(f"Copy {clip['label']} to screen {to_key} ({x},{y})",
                            lambda doc: doc.copy_object(rid, kind, entry, to_key, x, y))
        if cmd is not None:
            self._object_done(kind, to_key, x, y, (cmd.result or ([], None))[0],
                              f"Copied {clip['label']}")

    def _show_object(self, panel):
        for p in (self.npc_panel, self.door_panel, self.tele_panel, self.spot_panel,
                  self.statue_panel, self.hint_panel, self.jump_panel):
            p.setVisible(p is panel)
        self.npc_hint.setVisible(panel is None)
        if panel is not None:
            self.sec_npc.set_expanded(True)

    # ------------------------------------------------- doors (S98, P3.7)
    def _door_id_of_ref(self, ref):
        """Door object id behind a canvas marker ref (custom door row, or a
        vanilla door's redirect row / plain vanilla exit in a vanilla view)."""
        if not ref:
            return None
        e = ref[2] if isinstance(ref[2], dict) else {}
        if ref[0] == 'exit' and e.get('door'):
            return e['door']
        if ref[0] == 'exit' and e.get('twin_of'):        # S128 r3: a double door's 2nd cell
            return e['twin_of']
        if ref[0] == 'redirect':
            d = e.get('door')
            if d and self.s.doc.parse_vanilla_door_id(d):
                return d
            if self.vanilla_mid is not None:
                return self.s.doc.vanilla_door_id(self.vanilla_mid, self.key,
                                                  val(e['x']), val(e['y']))
        if ref[0] == 'exit' and self.vanilla_mid is not None:
            return self.s.doc.vanilla_door_id(self.vanilla_mid, self.key,
                                              val(e['x']), val(e['y']))
        return None

    def _show_door_panel(self, ref):
        doc = self.s.doc
        did = self._door_id_of_ref(ref)
        me = doc.door_end(did) if did else None
        if me is None:
            return
        room = self.current_room()
        pres, note = None, ''
        if me['kind'] == 'room' and room is not None:
            self._sel_exit = ref[1]
            pres = doc.exit_presence(room, self.key, self.state_idx, ref[1])
            c = doc.edge_conflict(room, self.key, me['x'], me['y'])
            if c and c[0] != 'bottom':
                note = (f'This {c[0]} edge scrolls into screen {c[1]} — the door never fires '
                        '(PyBoy S98). Drag it off the edge.')
        self._sel_door = did
        push = self._push_info(me['row']) if me['kind'] == 'room' and room is not None else None
        self.door_panel.show_door(doc, self.s.renderer, me, doc.door_partner(did), pres, note,
                                  push)
        self.door_panel.btn_del.setEnabled(me['kind'] == 'room')
        self._show_object(self.door_panel)

    def _marker_activated(self, sel):
        """S98 r2: double-click — a door (custom, or a vanilla door in a
        vanilla view) opens its name / connection dialog."""
        if not sel:
            return
        ref = sel.get('ref')
        if sel['kind'] == 'jump_land' and ref and ref[0] == 'jump_land':     # S175: to the jump
            src, (jx, jy) = ref[1], ref[2]
            self._jump_screen(src)
            self._reselect_jump((jx, jy))
            return
        if sel['kind'] in ('door', 'door_open', 'door_dead') or \
                (self.vanilla_mid is not None and sel['kind'] in ('exit', 'redirect')):
            did = self._door_id_of_ref(ref)
            if did:
                self._edit_door(did)
            return
        # S128 r3 (user: "When I double click on an exit or entry, it should bring up a
        # window that can set both ends"): a plain exit of your room (a copied room's
        # game exit, a one-way teleport) opens the same connect window
        room = self.current_room()
        if room is not None and sel['kind'] == 'exit' and ref and ref[0] == 'exit' and \
                isinstance(ref[2], dict) and self.s.doc._is_plain_exit(ref[2]):
            self._edit_door(self.s.doc.exit_ref_id(room['id'], self.key,
                                                    val(ref[2]['x']), val(ref[2]['y'])))
            return
        self._marker_selected(sel)
        if sel['kind'] in ('npc', 'examine', 'step', 'spawn') and self.current_room() is not None \
                and self._sel_npc is not None:
            self._npc_edit_talk()            # double-click = edit what it says / does

    def _push_info(self, row):
        """The exit panels' push box: None = hidden (not a bottom-row exit), else
        (checked, why it cannot be set — '' when it can)."""
        room = self.current_room()
        if room is None or val(row.get('y', 0)) != 7:
            return None
        rec = room.get('record') or {}
        try:
            rows_n = val(rec.get('height_px', 128)) // 128
        except Exception:                                # noqa: BLE001
            rows_n = 1
        why = '' if self.key // 4 == rows_n - 1 else (
            f'Screen {self.key} is not on the room\'s bottom row of screens: pressing down here '
            'scrolls to the screen below, so a push exit would never fire. Put it on a bottom '
            'screen (as the game does).')
        return bool(row.get('push')), why

    def _exit_push(self, on):
        """The selected exit (door or one-way): fire on a push / on walk-on."""
        room = self.current_room()
        idx = getattr(self, '_sel_exit', None)
        if room is None or idx is None:
            return
        try:
            row = copy.deepcopy(self.s.doc.exits_of(room, self.key, self.state_idx)[idx])
        except IndexError:
            return
        rid, key = self.room_id, self.key
        what = 'push into the edge' if on else 'walk-on'
        cmd = self._door_op(f'Exit ({row["x"]},{row["y"]}) fires on {what}',
                            lambda doc: doc.set_exit_push(doc.room(rid), key, row, on))
        if cmd is not None:
            self._show()
            self._select_exit_at((val(row['x']), val(row['y'])))
            self.status_line.setText(
                f'Exit ({row["x"]},{row["y"]}) now fires ' +
                ('only when the player presses into the bottom edge.' if on else
                 'when the player steps onto it.'))

    def _show_exit_panel(self, index, row):
        room = self.current_room()
        if room is not None:
            self._sel_exit = index
            pres = self.s.doc.exit_presence(room, self.key, self.state_idx, index)
            note = ''
            c = self.s.doc.edge_conflict(room, self.key, val(row['x']), val(row['y']))
            if c and c[0] != 'bottom':
                note = (f'This {c[0]} edge scrolls into screen {c[1]} — the exit never fires '
                        '(PyBoy S98).')
            from editor2.core import gates as G
            push = None if G.is_stairs_down(row) or G.is_gate_entrance(row) \
                else self._push_info(row)
            self.tele_panel.show_exit(self.s.doc, self.s.renderer, row, pres, True, note, push)
        else:
            self.tele_panel.show_exit(self.s.doc, self.s.renderer, row, None, False,
                                      'Vanilla door. Double-click it to connect it to one of '
                                      'your doors (two-way), or use "Route this door into a '
                                      'custom room…" for one-way.')
        self._show_object(self.tele_panel)

    def _door_op(self, label, fn):
        cmd = C.SnapshotCommand(self.s, label, fn)
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, label, str(cmd.error))
            return None
        return cmd

    def _add_door_selected(self):
        self._add_on_selected(self._add_door)

    def _add_on_selected(self, fn):
        cell = self.canvas.selected_cell
        if self.current_room() is None:
            self._edit_requested()
            return
        if cell is None:
            self.status_line.setText('Select a cell first (Select tool, click a cell), then '
                                     'press the + button.')
            return
        fn(cell)

    def _dead_edge(self, cell, what='door', key=None):
        """S98 r2 (user: "I walk onto door but nothing happens"): an exit on
        a screen edge that borders another screen of the room NEVER fires —
        pushing into that edge scrolls (PyBoy S98). Returns the message, or
        None when the cell is fine."""
        room = self.current_room()
        key = self.key if key is None else int(key)
        c = self.s.doc.edge_conflict(room, key, *cell) if room else None
        if not c or c[0] == 'bottom':
            return None
        x, y = cell
        inward = {'left': (x + 1, y), 'right': (x - 1, y), 'top': (x, y + 1)}[c[0]]
        return (f'Cell ({x},{y}) is on the {c[0]} edge of screen {key}, and screen {c[1]} '
                f'lies beyond it: walking into that edge SCROLLS to screen {c[1]}, so a {what} '
                f'there can never fire (the game checks edge exits only where the room ends). '
                f'Put the {what} one cell in, e.g. ({inward[0]},{inward[1]}).')

    def _add_door(self, cell):
        """S98 r2 (user design): the door appears on the cell at once, not
        connected yet; double-click it to name it and connect it."""
        room = self.current_room()
        if room is None:
            return
        dead = self._dead_edge(cell)
        if dead:
            QMessageBox.warning(self, 'A door cannot go here', dead)
            return
        rid, key = room['id'], self.key
        cmd = self._door_op(f"Add door ({cell[0]},{cell[1]})",
                            lambda doc: doc.add_door(rid, key, cell[0], cell[1]))
        if cmd is not None:
            self._show()
            self._select_exit_at(cell)
            self.status_line.setText('Door added — double-click it to name it and connect it '
                                     'to another door.')

    def _edit_door(self, did):
        """Name / connection / states of a door object (DoorPropsDialog)."""
        if not did:
            return
        from editor2.app.rooms.door_dialog import DoorPropsDialog
        doc0 = self.s.doc
        if doc0.door_end(did) is None and doc0.plain_exit_end(did) is None:
            return
        dlg = DoorPropsDialog(self.s, did, self)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.result_values()
        if doc0.door_end(did) is None:                   # S128 r3: a plain exit
            me = doc0.plain_exit_end(did)
            if v['link'] is None:
                return

            def apply_exit(doc):
                a, _b = doc.connect_ends(did, v['link'])
                doc.rename_door(a, v['name'])
            if self._door_op(f"Connect exit ({me['x']},{me['y']})", apply_exit) is not None:
                self._show()
                self._select_exit_at((me['x'], me['y']))
            return
        me = self.s.doc.door_end(did)
        cur = me.get('link')

        def apply(doc):
            end = doc.door_end(did)
            if end['kind'] == 'room' and v['name'] != end['name']:
                doc.rename_door(did, v['name'])
            if v['states'] is not None and sorted(v['states']) != end['states']:
                doc.set_door_states(did, v['states'])
            if v['link'] != cur:
                if v['link'] is None:
                    doc.unlink_door(did)
                else:
                    doc.connect_ends(did, v['link'])     # S128 r3: a plain exit becomes a door
        if v['name'] == me['name'] and v['link'] == cur and \
                (v['states'] is None or sorted(v['states']) == me.get('states')):
            return
        cmd = self._door_op(f"Door '{v['name']}'", apply)
        if cmd is not None:
            cell = (me['x'], me['y'])
            self._show()
            if me['kind'] == 'room':
                self._select_exit_at(cell)
            else:
                self.canvas.selected_cell = cell
                self.canvas.viewport().update()

    def _door_disconnect(self):
        did = getattr(self, '_sel_door', None)
        if did and self._door_op('Disconnect door', lambda doc: doc.unlink_door(did)) is not None:
            cell = self.canvas.selected_cell
            self._show()
            if cell:
                self._select_exit_at(cell)

    def _select_exit_at(self, cell):
        room = self.current_room()
        if room is None:
            return
        rows = self.s.doc.exits_of(room, self.key, self.state_idx)
        for i, e in enumerate(rows):
            if (val(e['x']), val(e['y'])) == tuple(cell):
                ref = self.canvas.select_marker('exit', i)
                if ref is not None:
                    m = next(m for m in self.canvas.markers if m[5] is ref)
                    self._marker_selected({'kind': m[0], 'x': m[1], 'y': m[2], 'sprite': m[3],
                                           'label': m[4], 'ref': ref})
                return

    def _door_states(self, target, present):
        room = self.current_room()
        if room is None or self._sel_exit is None:
            return
        rid, key, st, idx = self.room_id, self.key, self.state_idx, self._sel_exit
        cmd = self._door_op(('Add door to' if present else 'Remove door from') + f' state {target}',
                            lambda doc: doc.set_exit_presence(doc.room(rid), key, st, idx,
                                                              target, present))
        if cmd is not None:
            cell = self.canvas.selected_cell
            self._show()
            if cell:
                self._select_exit_at(cell)

    def _door_delete(self):
        sel = getattr(self, '_sel_door', None)
        if not sel:
            return
        self._remove_door(sel)

    def _remove_door(self, did):
        if self._door_op(f"Delete door '{self.s.doc.door_name(did)}'",
                         lambda doc: doc.remove_door(did)) is not None:
            self._sel_door = None
            self._show()
            self.inspector.show_selection(None)

    def _door_reaim(self):
        sel = getattr(self, '_sel_door', None)
        if sel and self._door_op('Re-aim door arrivals',
                                 lambda doc: doc.refresh_door(sel)) is not None:
            cell = self.canvas.selected_cell
            self._show()
            if cell:
                self._select_exit_at(cell)

    def open_node(self, key):
        """Open a room given a world-graph key (S98). S123 r3: a key of 5,
        (kind, id, screen, x, y), opens that screen with the cell selected
        (the World tab's portal / landing pictures → Go to). S124: a 6th item
        = the room state to show (Progression & Flags tab)."""
        if len(key) in (5, 6):
            kind, ident, scr, x, y = key[:5]
            st = int(key[5]) if len(key) == 6 else 0
            if kind == 'room':
                self.state_idx = st
                self._go_end({'kind': 'room', 'room': ident, 'screen': int(scr), 'x': int(x),
                              'y': int(y), 'states': [st]})
            else:
                # S124 r3: the game room at ITS screen AND state (was: state 0 always,
                # so an NPC of a later state — Santi — was not there)
                self._go_end({'kind': 'vanilla', 'mapID': int(ident), 'screen': int(scr),
                              'x': int(x), 'y': int(y), 'state': st})
            if int(x) < 0:
                self.canvas.selected_cell = None
            elif self.canvas.selected_marker is None:
                # S124: an NPC / spot there is selected (its panel opens)
                m = self.canvas._marker_at((int(x), int(y)))
                if m is not None and m[5] is not None:
                    self.canvas.selected_marker = m[5]
                    self._marker_selected({'kind': m[0], 'x': m[1], 'y': m[2],
                                           'sprite': m[3], 'label': m[4], 'ref': m[5]})
            self.canvas.viewport().update()
            return
        if key[0] == 'room':
            room = self.s.doc.room(key[1])
            self._go_end({'kind': 'room', 'room': key[1],
                          'screen': self.s.doc.screen_keys(room)[0], 'x': -1, 'y': -1,
                          'states': [0]})
            self.canvas.selected_cell = None
        else:
            scr = next(sc for m, _n, sc in self.s.renderer.vanilla_rooms() if m == key[1])
            self._go_end({'kind': 'vanilla', 'mapID': key[1], 'screen': scr[0], 'x': -1, 'y': -1})
            self.canvas.selected_cell = None
        self.canvas.viewport().update()

    def _go_door_here(self, did):
        """Select this room's end of door `did` (Doors & entrances list)."""
        e = self.s.doc.door_end(did)
        if e is not None and e['kind'] == 'room':
            self._go_end(e)
        elif e is not None:
            p = self.s.doc.door_partner(did)
            if p is not None:
                self._go_end(p)

    def _go_end(self, end):
        """Show a door end / exit destination: its room, screen, state, cell."""
        if not end:
            return
        if end['kind'] == 'room':
            self.vanilla_mid = None
            self.room_id = end['room']
            self.key = int(end['screen'])
            sts = end.get('states') or [0]
            self.state_idx = self.state_idx if self.state_idx in sts else sts[0]
            self._fill_rooms(keep=end['room'])
            self.key = int(end['screen'])
            self._show()
            self._select_exit_at((end['x'], end['y']))
            if self.canvas.selected_marker is None:
                self.canvas.selected_cell = (end['x'], end['y'])
                self.canvas.viewport().update()
        else:
            self.room_id = None
            self.room_list.blockSignals(True)
            self.room_list.setCurrentRow(-1)
            self.room_list.blockSignals(False)
            self.vanilla_mid = int(end['mapID'])
            for i in range(self.vanilla_list.count()):
                if self.vanilla_list.item(i).data(Qt.UserRole) == self.vanilla_mid:
                    self.vanilla_list.blockSignals(True)
                    self.vanilla_list.setCurrentRow(i)
                    self.vanilla_list.blockSignals(False)
            self.key, self.state_idx = int(end['screen']), int(end.get('state') or 0)
            self._show()
            self.canvas.selected_cell = (end['x'], end['y'])
            self.canvas.viewport().update()

    # ------------------------------------------ one-way exits / teleports
    def _lock_exit(self):
        """S129 (ROADMAP P3.14d, user: "UNWALKABLE and interactable THEN walk-upon-able
        when flag set … make a new room state and switch to that"): the selected door /
        exit stays shut until conditions hold (Document.lock_exit)."""
        room = self.current_room()
        if room is None:
            return
        cell = None
        did = getattr(self, '_sel_door', None)
        if did is not None and self.door_panel.isVisible():
            try:
                end = self.s.doc.door_end(did)
                if end and end.get('room') == self.room_id:
                    cell = (int(end['x']), int(end['y']))
            except Exception:                                    # noqa: BLE001
                cell = None
        if cell is None and self._sel_exit is not None:
            try:
                row = self.s.doc.exits_of(room, self.key, self.state_idx)[self._sel_exit]
                cell = (int(row['x']), int(row['y']))
            except Exception:                                    # noqa: BLE001
                cell = None
        if cell is None:
            QMessageBox.information(self, 'Lock', 'Select a door or an exit of this room first.')
            return
        from editor2.app.story_widgets import LockDialog
        dlg = LockDialog(self.s.doc, self.s.renderer.rom,
                         title=f'Lock the exit at ({cell[0]}, {cell[1]})', parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        terms, boxes = dlg.result()
        rid, key = self.room_id, self.key
        out = {}

        def op(doc):
            out['state'] = doc.lock_exit(rid, key, cell[0], cell[1], terms, boxes)
        cmd = C.SnapshotCommand(self.s, f'Lock the exit at ({cell[0]}, {cell[1]})', op)
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Lock', str(cmd.error))
            return
        self._show()
        try:
            self.select_state(out['state'])
        except Exception:                                        # noqa: BLE001
            pass
        self.status_line.setText(f"Locked: state {out.get('state')} is the shut look (paint "
                                 'the closed door there); the room shows state 0 while the '
                                 'conditions hold. A "Refresh the room" step opens it at once.')

    def _exit_states(self, target, present):
        room = self.current_room()
        if room is None or self._sel_exit is None:
            return
        rid, key, st, idx = self.room_id, self.key, self.state_idx, self._sel_exit
        cmd = self._door_op(('Add exit to' if present else 'Remove exit from') + f' state {target}',
                            lambda doc: doc.set_exit_presence(doc.room(rid), key, st, idx,
                                                              target, present))
        if cmd is not None:
            cell = self.canvas.selected_cell
            self._show()
            if cell:
                self._select_exit_at(cell)

    def _exit_delete(self):
        if self._sel_exit is not None:
            self._remove_exit(self._sel_exit)

    # ----------------------------------------- examine spots / step triggers
    def _show_spot_panel(self, index, entry=None):
        room = self.current_room()
        doc = self.s.doc
        if room is None:
            view = doc.npc_view({}, entry)
            self.spot_panel.show_spot(view, [], None, None, editable=False)
            self._show_object(self.spot_panel)
            return
        lst = doc.npc_entries(room, self.key, self.state_idx)
        if not 0 <= index < len(lst):
            return
        view = doc.npc_view(room, lst[index])
        self._sel_npc = index
        sid = view.get('script')
        talk = doc.talk_spec(sid) if isinstance(sid, str) and sid != 'none' else None
        pres = doc.npc_presence(room, self.key, self.state_idx, index)
        from editor2.core import podium as _PD             # S177: a spot that talks for an NPC
        npcs_here = doc.npc_entries(room, self.key, self.state_idx)
        notes = (_PD.spot_notes(room, self.key, self.state_idx, npcs_here, lst[index])
                 if view.get('talks_for') is not None else [])
        self.spot_panel.show_spot(view, doc.room_script_ids(room), talk,
                                  pres if len(pres) > 1 else None, editable=True,
                                  npcs=doc.podium_candidates(room, self.key, self.state_idx),
                                  notes=notes)
        self._show_object(self.spot_panel)

    # ------------------------------------------ gate rooms (S100, P3.7b)
    def _gate_room_op(self, label, fn):
        room = self.current_room()
        if room is None:
            return None
        rid = self.room_id
        cmd = self._door_op(label, lambda doc: fn(doc, doc.room(rid)))
        if cmd is not None:
            self._show()
        return cmd

    def _gate_arrival_here(self):
        cell = self.canvas.selected_cell
        if cell is None:
            QMessageBox.information(self, 'Gate arrival', 'Select a cell first (Select tool, V).')
            return
        cx, cy = cell
        if not self.canvas.cell_walkable(cx, cy):
            if QMessageBox.question(self, 'Gate arrival',
                                    f'Cell ({cx},{cy}) is a wall — the player would stand in '
                                    'it. Use it anyway?') != QMessageBox.Yes:
                return
        key = self.key
        self._gate_room_op(f'Gate arrival ({cx},{cy}) screen {key}',
                           lambda doc, r: doc.set_gate_arrival(r, key, cx, cy))

    def _add_stairs(self, cell):
        room = self.current_room()
        if room is None:
            return
        cx, cy = cell
        dead = self._dead_edge((cx, cy), 'exit')
        if dead:
            QMessageBox.warning(self, 'Stairs down', dead)
            return
        rid, key, st = self.room_id, self.key, self.state_idx
        cmd = self._door_op(f'Stairs down ({cx},{cy})',
                            lambda doc: doc.add_stairs(doc.room(rid), key, st, cx, cy))
        if cmd is not None:
            self._show()
            self._select_exit_at((cx, cy))
            # S100 r3: the cell is painted with the vanilla next-floor well
            note = getattr(self.s.doc, 'last_import_note', '')
            self.status_line.setText(note or f'Stairs down at ({cx},{cy}) — painted with the '
                                     'next-floor well. Walking onto it goes one floor down.')

    def _add_gate_entrance(self, cell):
        """S115 (NG1): an exit that enters a gate (a vanilla gate or one of the
        project's new gates) — the vanilla portal form. S117 (NG2): the cell
        gets the vanilla portal's still swirl and the spinning swirl object,
        shown until the gate is cleared (repaint / delete either as you like)."""
        from PySide6.QtWidgets import QInputDialog
        room = self.current_room()
        if room is None:
            return
        cx, cy = cell
        dead = self._dead_edge((cx, cy), 'exit')
        if dead:
            QMessageBox.warning(self, 'Gate entrance', dead)
            return
        gates = self.s.doc.all_gates()
        gates = [g for g in gates if g.get('new')] + [g for g in gates if not g.get('new')]
        items = [f"{g['id']:2d}  {g['name']}" + ('  (new)' if g.get('new') else '')
                 for g in gates]
        it, okd = QInputDialog.getItem(self, 'Gate entrance',
                                       'Stepping on this cell enters gate:', items, 0, False)
        if not okd:
            return
        gid = gates[items.index(it)]['id']
        rid, key, st = self.room_id, self.key, self.state_idx

        def op(doc):
            r = doc.room(rid)
            full = doc.add_gate_entrance(r, key, st, cx, cy, gid)
            notes = []
            if full:
                notes.append('no room for the swirl object (8 NPCs on this screen)')
            try:
                doc.paint_swirl(r, key, st, cx, cy)       # S117 (NG2): the portal look
            except RuntimeError as ex:
                notes.append(f'the swirl picture was not painted: {ex}')
            doc.last_import_note = ('Gate entrance added, but ' + '; '.join(notes)) if notes else ''
        cmd = self._door_op(f'Gate entrance ({cx},{cy}) -> gate {gid}', op)
        if cmd is not None:
            self._show()
            self._select_exit_at((cx, cy))
            note = getattr(self.s.doc, 'last_import_note', '')
            self.status_line.setText(note or f'Gate entrance at ({cx},{cy}) -> '
                                     f'{self.s.doc.gate_name(gid)} — a swirl that spins until the '
                                     'gate is cleared. Walking onto it starts a dive at floor 1.')

    def _add_spot(self, cell, kind):
        room = self.current_room()
        if room is None:
            return
        from editor2.app.rooms.npc_panel import TalkDialog
        dlg = TalkDialog(title=('What does the player find here?' if kind == 'examine'
                                else 'What happens when the player steps here?'),
                         rom=self.s.renderer.rom, parent=self, doc=self.s.doc, room=room,
                         key=self.key,
                         boxes=[['There is nothing', 'special here.']] if kind == 'examine'
                         else [['Something happens!']])
        if dlg.exec() != QDialog.Accepted:
            return
        spec, new_flags = dlg.spec(), dlg.new_flags()
        cx, cy = cell

        def op(doc, r, k, st):
            for nm in new_flags:
                if not any(f.get('name') == nm for f in doc.flags()):
                    doc.add_flag(nm)
            sid = doc.new_talk(r, spec, name='examine' if kind == 'examine' else 'step')
            return doc.add_spot(r, k, st, kind, cx, cy, sid)
        cmd = self._npc_op(f'Add {kind} spot at ({cx},{cy})', op)
        if cmd is not None:
            self._after_spot_edit(cmd.result)

    def _after_spot_edit(self, index):
        self._show()
        if index is None:
            return
        ref = self.canvas.select_npc(index)
        if ref is not None:
            m = next(m for m in self.canvas.markers if m[5] is ref)
            self.inspector.show_selection({'kind': m[0], 'x': m[1], 'y': m[2], 'sprite': m[3],
                                           'label': m[4], 'ref': ref}, editable=True)
            self._show_spot_panel(index)

    def _spot_fields(self, fields):
        idx = self._sel_npc
        if idx is None:
            return
        what = ', '.join(f'{k}={v}' for k, v in fields.items())
        cmd = self._npc_op(f'Spot {what}',
                           lambda doc, r, k, st: doc.update_spot(r, k, st, idx, **fields))
        if cmd is not None:
            self._after_spot_edit(idx)

    def _spot_talks_for(self, cell):
        """S177: the spot answers as the NPC on `cell` does (None: its own script again)."""
        idx = self._sel_npc
        if idx is None:
            return
        what = f'talks for the NPC at {cell}' if cell else 'its own script'
        self._npc_op(f'Spot {what}',
                     lambda doc, r, k, st: doc.set_talks_for(r, k, st, idx, cell))
        self._after_spot_edit(idx)       # also puts the chooser back after a refusal

    # ------------------------------------------------------ NPCs (S97, P3.5)
    def _show_npc_panel(self, index, entry=None):
        room = self.current_room()
        panel = self.npc_panel
        if room is None:
            # vanilla view: read-only form from the raw bytes (S124 r3: but it can
            # be NAMED — editor data, custom._editor.npc_names)
            view = self.s.doc.npc_view({}, entry)
            self._sel_vnpc = index
            panel.show_npc(view, [], None, None, editable=False,
                           bytes_hint=' '.join(str(b) for b in entry.get('bytes', [])),
                           name=self._npc_user_name(index))
            self._show_object(panel)
            return
        lst = self.s.doc.npc_entries(room, self.key, self.state_idx)
        if not 0 <= index < len(lst):
            panel.setVisible(False)
            return
        entry = lst[index]
        view = self.s.doc.npc_view(room, entry)
        if view['kind'] != 'npc':
            panel.setVisible(False)
            return
        self._sel_npc = index
        sid = view.get('script')
        talk = (self.s.doc.talk_spec(sid) if isinstance(sid, str) and sid != 'none' else None)
        conv = (self.s.doc.conversation_spec(sid) if isinstance(sid, str) and sid != 'none'
                else None)
        pres = self.s.doc.npc_presence(room, self.key, self.state_idx, index)
        panel.show_npc(view, self.s.doc.room_script_ids(room), talk,
                       pres if len(pres) > 1 else None, editable=True,
                       bytes_hint=' '.join(str(b) for b in entry.get('bytes', [])),
                       conversation=(self.s.doc.describe_conversation(conv)
                                     if conv is not None else None),
                       name=entry.get('actor'),
                       service=self._service_text(room, index))           # S126
        self._show_object(panel)                # selecting an NPC opens its section

    def _service_text(self, room, index):
        """S129: a quest giver says which quest; else the service / shop line."""
        try:
            v = self.s.doc.npc_view(room, self.s.doc.npc_entries(room, self.key,
                                                                 self.state_idx)[index])
            q = next((q for q in self.s.doc.quests() if q.get('giver') == v.get('script')),
                     None)
        except Exception:                                        # noqa: BLE001
            q = None
        if q is not None:
            return (f"Gives the quest “{q.get('name') or q.get('id')}” (Quest… or Edit talk… "
                    'to change it)')
        return self._service_text0(room, index)

    def _service_text0(self, room, index):
        """S126: "Farm keeper — lines: Mira's lines — first visit: flag mira_met"
        for a service NPC, else None."""
        from editor2.core import services as SV
        doc = self.s.doc
        try:
            sv = doc.service_of(room, self.key, self.state_idx, index)
        except Exception:                                      # noqa: BLE001
            return None
        if sv is None:
            return None
        txt = SV.KINDS.get(sv.get('kind'), {}).get('name', sv.get('kind'))
        if sv.get('lines'):
            names = {st['id']: st['name'] for st in doc.service_line_sets()}
            txt += f" — lines: {names.get(sv['lines'], sv['lines'])}"
        else:
            txt += " — the game's lines"
        if sv.get('first_time'):
            txt += f" — first visit (flag {sv['first_time'].get('flag')})"
        return txt + '  (Service… to change; Services tab for the lines)'

    def _after_npc_edit(self, index):
        """Reload, then keep the edited NPC selected (marker refs are rebuilt)."""
        self._show()
        if index is None:
            return
        ref = self.canvas.select_npc(index)
        if ref is not None:
            m = next(m for m in self.canvas.markers if m[5] is ref)
            self.inspector.show_selection({'kind': m[0], 'x': m[1], 'y': m[2], 'sprite': m[3],
                                           'label': m[4], 'ref': ref}, editable=True)
            self._show_npc_panel(index)

    def _npc_number(self, index):
        """S124 r3: entry index of this screen state -> NPC number n (1-based, spots
        not counted — the game's numbering, npc_names.py)."""
        from editor2.core.cutscene_build import is_npc_entry
        room = self.current_room()
        if room is not None:
            lst = self.s.doc.npc_entries(room, self.key, self.state_idx)
        else:
            lst = self.s.renderer.vanilla_markers(self.vanilla_mid, self.key, self.state_idx)[0]
        if not 0 <= index < len(lst) or not is_npc_entry(lst[index]):
            return None
        return sum(1 for e in lst[:index + 1] if is_npc_entry(e))

    def _npc_user_name(self, index):
        from editor2.core import npc_names as NN
        n = self._npc_number(index)
        if n is None or self.vanilla_mid is None:
            return None
        return NN.name_of(self.s.doc.data.get('custom') or {}, self.vanilla_mid, self.key,
                          self.state_idx, n)

    def _npc_name(self):
        """Name… — the selected NPC (a project room's or a game room's)."""
        room = self.current_room()
        index = self._sel_npc if room is not None else getattr(self, '_sel_vnpc', None)
        if index is None:
            return
        n = self._npc_number(index)
        if n is None:
            return
        if room is not None:
            cur = self.s.doc.npc_entries(room, self.key, self.state_idx)[index].get('actor') or ''
        else:
            cur = self._npc_user_name(index) or ''
        text, ok = QInputDialog.getText(
            self, 'Name this NPC', 'Your name for this NPC (empty = no name).\nThe same NPC '
            '(sprite + cell) in this screen\'s other states gets it too:', text=cur)
        if not ok:
            return
        rid, mid, key, st = self.room_id, self.vanilla_mid, self.key, self.state_idx
        if room is not None:
            op = lambda doc: doc.name_npc(text, room=rid, screen=key, state=st, n=n)  # noqa: E731
        else:
            op = lambda doc: doc.name_npc(text, mid=mid, screen=key, state=st, n=n)   # noqa: E731
        cmd = C.SnapshotCommand(self.s, 'Name an NPC', op)
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Name this NPC', str(cmd.error))
            return
        self._show()
        ref = self.canvas.select_npc(index)
        m = next((m for m in self.canvas.markers if m[5] is ref), None) if ref else None
        if m is not None:
            self._marker_selected({'kind': m[0], 'x': m[1], 'y': m[2], 'sprite': m[3],
                                   'label': m[4], 'ref': m[5]})
            self.canvas.viewport().update()

    def _npc_op(self, label, fn, keep=True):
        room = self.current_room()
        if room is None:
            return None
        rid, key, st = self.room_id, self.key, self.state_idx
        cmd = C.SnapshotCommand(self.s, label, lambda doc: fn(doc, doc.room(rid), key, st))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, label, str(cmd.error))
            return None
        return cmd

    def _add_npc(self, cell):
        room = self.current_room()
        if room is None:
            return
        n, cap = self.s.doc.state_capacity(room, self.key, self.state_idx)
        if n >= cap:
            QMessageBox.warning(self, 'Add NPC', f'This screen/state already has {n} NPCs — '
                                f'the engine hard cap is {cap} (S91 measurement).')
            return
        from editor2.app.rooms.npc_panel import SpritePicker
        dlg = SpritePicker(parent=self, project_data=self.s.doc.data)
        if dlg.exec() != QDialog.Accepted or dlg.value is None:
            return
        cx, cy = cell
        if isinstance(dlg.value, tuple):             # S101: a monster NPC
            sp = int(dlg.value[1])
            from editor2.app.rooms.canvas import monster_name
            cmd = self._npc_op(f'Add monster NPC {monster_name(sp)} at ({cx},{cy})',
                               lambda doc, r, k, st: doc.add_npc(r, k, st, cx, cy, 0xF0,
                                                                 monster=sp))
        else:
            spr = int(dlg.value)
            cmd = self._npc_op(f'Add NPC ${spr:02X} at ({cx},{cy})',
                               lambda doc, r, k, st: doc.add_npc(r, k, st, cx, cy, spr))
        if cmd is not None:
            self._after_npc_edit(cmd.result)

    def _move_marker(self, ref, cx, cy):
        room = self.current_room()
        if not ref or room is None:
            return
        if ref[0] == 'world_land':                 # S123 r3: drag the world's landing cell
            gid, key, rid = ref[1], self.key, self.room_id
            self._gate_room_op(f'World landing ({cx},{cy}) screen {key}',
                               lambda doc, r: doc.set_world_start(gid, rid, key, cx, cy))
            return
        if ref[0] == 'gate_arrival':               # S100
            key = self.key
            self._gate_room_op(f'Gate arrival ({cx},{cy}) screen {key}',
                               lambda doc, r: doc.set_gate_arrival(r, key, cx, cy))
            return
        if ref[0] == 'exit':
            e = ref[2]
            dead = self._dead_edge((cx, cy), 'door' if e.get('door') else 'exit')
            if dead:
                QMessageBox.warning(self, 'Cannot move it there', dead)
                self._show()
                return
            if e.get('door') or e.get('twin_of'):
                did = e.get('door') or e['twin_of']
                mx, my = cx, cy
                if not e.get('door'):                    # S128 r3: dragged by its 2nd cell
                    main = self.s.doc.door_end(did)
                    mx, my = cx - (val(e['x']) - main['x']), cy - (val(e['y']) - main['y'])
                if self._door_op(f'Move door to ({mx},{my})',
                                 lambda doc: doc.move_door(did, mx, my)) is not None:
                    self._show()
                    self._select_exit_at((cx, cy))
                return
            rid, key, st, idx = self.room_id, self.key, self.state_idx, ref[1]

            def mv(doc):
                r = doc.room(rid)
                row = doc.exits_of(r, key, st)[idx]
                sig = doc.exit_signature(row)
                for n in range(len(doc.states(r, key))):
                    for e2 in doc.exits_of(r, key, n):
                        if doc.exit_signature(e2) == sig:
                            e2['x'], e2['y'] = int(cx), int(cy)
                doc.touch()
            if self._door_op(f'Move exit to ({cx},{cy})', mv) is not None:
                self._show()
                self._select_exit_at((cx, cy))
            return
        if ref[0] == 'jump_land':                  # S175: drag the landing up / down
            src, (jx, jy) = ref[1], ref[2]

            def op(doc, r, k, st):
                for s_ in range(len(doc.states(r, src))):
                    for i, e in enumerate(doc.npc_entries(r, src, s_)):
                        if e.get('kind') == 'jump' and (int(e['x']), int(e['y'])) == (jx, jy):
                            return doc.update_jump(r, src, s_, i, land_y=cy)
                raise ValueError('the jump is gone')
            if self._npc_op(f'Jump landing row {cy}', op) is not None:
                self._show()
            return
        if ref[0] != 'npc':
            return
        idx = ref[1]
        v = self.s.doc.npc_view(room, self.s.doc.npc_entries(room, self.key, self.state_idx)[idx])
        if v['kind'] == 'jump':                    # S175: the landing column moves with it
            cmd = self._npc_op(f'Move jump to ({cx},{cy})',
                               lambda doc, r, k, st: doc.update_jump(r, k, st, idx, x=cx, y=cy))
            if cmd is not None:
                self._show()
                self._reselect_jump((cx, cy))
            return
        if v['kind'] in ('examine', 'step', 'spawn'):
            cmd = self._npc_op(f'Move spot to ({cx},{cy})',
                               lambda doc, r, k, st: doc.update_spot(r, k, st, idx, x=cx, y=cy))
            if cmd is not None:
                self._after_spot_edit(idx)
            return
        cmd = self._npc_op(f'Move to ({cx},{cy})',
                           lambda doc, r, k, st: doc.update_npc(r, k, st, idx, x=cx, y=cy))
        if cmd is not None:
            self._after_npc_edit(idx)

    def _npc_fields(self, fields):
        idx = self._sel_npc
        if idx is None:
            return
        what = ', '.join(f'{k}={v}' for k, v in fields.items())
        cmd = self._npc_op(f'NPC {what}',
                           lambda doc, r, k, st: doc.update_npc(r, k, st, idx, **fields))
        if cmd is not None:
            self._after_npc_edit(idx)

    def _npc_sprite(self):
        idx = self._sel_npc
        room = self.current_room()
        if idx is None or room is None:
            return
        from editor2.app.rooms.npc_panel import SpritePicker
        cur = self.s.doc.npc_view(room, self.s.doc.npc_entries(room, self.key, self.state_idx)[idx])
        now = ('monster', cur['monster']) if cur.get('monster') is not None \
            else cur.get('sprite')
        dlg = SpritePicker(current=now, parent=self, project_data=self.s.doc.data)
        if dlg.exec() == QDialog.Accepted and dlg.value is not None:
            if isinstance(dlg.value, tuple):         # S101: a monster NPC
                self._npc_fields({'sprite': 0xF0, 'monster': int(dlg.value[1])})
            else:
                self._npc_fields({'sprite': int(dlg.value)})

    def _sel_is_spot(self):
        room = self.current_room()
        idx = self._sel_npc
        if room is None or idx is None:
            return False
        lst = self.s.doc.npc_entries(room, self.key, self.state_idx)
        return 0 <= idx < len(lst) and \
            self.s.doc.npc_view(room, lst[idx])['kind'] in ('examine', 'step', 'spawn')

    def _npc_new_talk(self):
        """New talk script for the selected NPC / spot (S98: text, YES/NO,
        flags, move — talk_editor.TalkDialog, editor2/core/talk.py)."""
        idx = self._sel_npc
        room = self.current_room()
        if idx is None or room is None:
            return
        from editor2.app.rooms.npc_panel import TalkDialog
        spot = self._sel_is_spot()
        dlg = TalkDialog(rom=self.s.renderer.rom, parent=self, doc=self.s.doc, room=room,
                         key=self.key)
        if dlg.exec() != QDialog.Accepted:
            return
        spec, new_flags = dlg.spec(), dlg.new_flags()

        def op(doc, r, k, st):
            for nm in new_flags:
                if not any(f.get('name') == nm for f in doc.flags()):
                    doc.add_flag(nm)
            sid = doc.new_talk(r, spec, name='examine' if spot else 'talk')
            if spot:
                doc.update_spot(r, k, st, idx, script=sid)
            else:
                doc.update_npc(r, k, st, idx, script=sid)
            return sid
        if self._npc_op('New talk', op) is not None:
            (self._after_spot_edit if spot else self._after_npc_edit)(idx)

    def _play_here(self, cell):
        """Inspector More ▾ → Play the game here: the S132 flow from that cell."""
        self._play_here_now(cell=cell)

    # ------------------------------------------- Play here (S132, P3.4)
    def _play_room(self):
        room = self.current_room()
        mid = val(room['mapID']) if room is not None else self.vanilla_mid
        pl = PN.Places.of(self.s.doc)
        return room, mid, ((pl.room_label(room) if room is not None else pl.vanilla_label(mid))
                           if mid is not None else '')

    def _play_cell(self, cell=None):
        """The selected cell when it is walkable, else the walkable cell nearest
        the screen's middle."""
        cv = self.canvas
        if cv.tiles is None:
            return (5, 4)
        cand = cell or cv.selected_cell
        if cand is not None and cv.cell_walkable(*cand):
            return tuple(cand)
        best = None
        for cy in range(8):
            for cx in range(10):
                if cv.cell_walkable(cx, cy):
                    d = abs(cx - 4.5) + abs(cy - 3.5)
                    if best is None or d < best[0]:
                        best = (d, (cx, cy))
        return best[1] if best else (cand or (5, 4))

    def _play_setup(self):
        """▾ Game state…: the Play dialog; OK plays."""
        from editor2.app.rooms.play_dialog import PlayDialog, load_setup, save_setup
        room, mid, label = self._play_room()
        if mid is None:
            return
        cell = self._play_cell()
        dlg = PlayDialog(self.s, label, f'screen {self.key}, cell ({cell[0]},{cell[1]})',
                         load_setup(self.s.project_dir), REPO, self)
        self._play_dlg = dlg                         # tests drive it
        if dlg.exec() != QDialog.Accepted:
            return
        save_setup(self.s.project_dir, dlg.result_setup)
        self._play_go(dlg.result_setup, cell)

    def _play_here_now(self, _checked=False, cell=None):
        from editor2.app.rooms.play_dialog import load_setup
        setup = load_setup(self.s.project_dir)
        if setup is None:                            # the first time: ask
            self._play_setup()
            return
        self._play_go(setup, self._play_cell(cell))

    def _needs_build(self):
        import os
        rom = getattr(self.s, 'last_rom', None)
        if not rom or not os.path.exists(rom) or self.s.dirty:
            return True
        pj = os.path.join(self.s.project_dir, 'project.json')
        try:
            return os.path.getmtime(pj) > os.path.getmtime(rom)
        except OSError:
            return True

    def _play_go(self, setup, cell):
        """Build when needed, work out the game state (a background thread),
        then the Playback window in this room."""
        from editor2.core import playback as PB
        ok, why = PB.available()
        if not ok:
            QMessageBox.information(self, 'Play', why)
            return
        room, mid, _label = self._play_room()
        if mid is None:
            return
        self._play_pending = (dict(setup), tuple(cell), self.key)
        if self._needs_build():
            win = self.window()
            if not hasattr(win, 'build'):
                QMessageBox.information(self, 'Play', 'Build the project first (⌘B / Ctrl+B).')
                return
            self._say_status('Play here: building the project first…')
            win.build()
            w = getattr(win, 'worker', None)
            if w is None or not w.isRunning():
                return                               # save refused / no build started
            w.finished_build.connect(self._play_built)
            return
        self._play_resolve()

    def _play_built(self, res):
        if not getattr(res, 'ok', False):
            self._say_status('Play here: the build failed — see the Build log')
            return
        self._play_resolve()

    def _play_resolve(self):
        from editor2.app.rooms.play_dialog import Resolver
        from editor2.core.project import Project
        from editor2.core import balance as B
        setup, _cell, _key = self._play_pending
        cache = None
        import copy
        # a COPY (Project() lowers quests / cutscenes into the dict it is given);
        # also read for the Milly hook
        prj = Project(copy.deepcopy(self.s.doc.data), self.s.project_dir)
        prj.repo_root = REPO
        if setup.get('source') in ('project', 'manual'):
            try:
                cache = B.FightCache(B.project_cache_path(prj))
            except Exception:                                    # noqa: BLE001
                cache = None
        self._say_status('Play here: setting up the game state…')
        self._play_token = getattr(self, '_play_token', 0) + 1
        th = Resolver(self._play_token, setup, prj, REPO, cache=cache, parent=self)
        th.done.connect(self._play_resolved)
        self._play_thread = th
        th.start()

    def _play_resolved(self, token, res):
        import os
        from editor2.core import cutscenes as CS
        from editor2.app.cutscenes_tab import PlaybackWindow
        if token != getattr(self, '_play_token', None):
            return
        if isinstance(res, Exception):
            QMessageBox.warning(self, 'Play here', f'Could not set up the game state:\n{res}')
            return
        setup, cell, key = self._play_pending
        room, mid, label = self._play_room()
        rom = getattr(self.s, 'last_rom', None)
        if not (rom and os.path.exists(rom)):
            QMessageBox.information(self, 'Play', 'There is no build to play.')
            return
        rom = os.path.abspath(rom)                   # the game runs in its own process
        cache = os.path.abspath(os.path.join(self.s.project_dir, 'build', 'playback'))
        os.makedirs(cache, exist_ok=True)
        sav = os.path.abspath(res['base_sav']) if res['base_sav'] else None
        rec = CS.room_recipe(mid, int(key), int(cell[0]), int(cell[1]), facing=0)
        rec = rec._replace(flags_set=tuple(res['flags_set']), flags_clear=tuple(res['flags_clear']),
                           ram=dict(res['ram']),
                           notes=tuple(rec.notes) + (res['label'],) + tuple(res['notes']))
        extra = {'repoke': False}
        if res['records']:
            extra['records'] = [r.hex() for r in res['records']]
        # S144 (ROADMAP ARC CAP4c; user: "play with states, vanilla and custom"): the
        # room starts in the state the canvas shows
        st_ram, st_on, st_off, st_note = self._play_state(room, mid, key, rom)
        if st_ram:
            extra['state_ram'] = {str(a): v for a, v in st_ram.items()}
        if st_on or st_off:
            rec = rec._replace(flags_set=tuple(sorted(set(rec.flags_set) | st_on)),
                               flags_clear=tuple(sorted((set(rec.flags_clear) | st_off) - st_on)))
        if st_note:
            rec = rec._replace(notes=tuple(rec.notes) + (st_note,))
        old = getattr(self, 'playback', None)
        if old is not None:
            try:
                old.close()
            except RuntimeError:
                pass
        title = f'{label} — {res["label"]}'
        self.playback = PlaybackWindow(self, rom, sav, cache,
                                       [(rec, CS.RoomOnly, title)], title, start_extra=extra)
        self.playback.show()
        self._say_status(f'Play here: {res["label"]}')

    def _play_state(self, room, mid, key, rom):
        """S144: ({counter address: state}, flags to set, flags to clear, note) that make
        screen `key` load in the state shown — a game room: its own counter; a project
        room: its counter from the build's game.sym (or the game's counter a copy
        follows) and its state rules' flags (rules run at every load)."""
        import os
        idx = int(self.state_idx or 0)
        if mid is None:
            return {}, set(), set(), ''
        if room is None:                                     # a game room
            try:
                n = len(self.s.renderer.vanilla_steps(mid, int(key)))
                a = self.s.renderer.vanilla_counter(mid, int(key))
            except Exception:                                # noqa: BLE001
                return {}, set(), set(), ''
            if n <= 1:
                return {}, set(), set(), ''
            return {a: idx}, set(), set(), f'screen {key} in state {idx}'
        scr = (room.get('screens') or {}).get(str(key)) or {}
        if len(scr.get('states') or []) <= 1:
            return {}, set(), set(), ''
        sc = scr.get('step_counter')
        addr = None
        if isinstance(sc, dict) and sc.get('vanilla') is not None and not room.get('state_rules'):
            addr = val(sc['vanilla'])
        else:
            from editor2.core.project import Project
            from editor2.core.cutscenes import counter_address
            lab = sc.get('label') if isinstance(sc, dict) and sc.get('label') else \
                Project._def_step_label(room, int(key))
            addr = counter_address(rom, lab)
        on, off = set(), set()
        nums = self.s.doc.flag_numbers() if hasattr(self.s.doc, 'flag_numbers') else {}
        for ru in room.get('state_rules') or []:
            scrs = ru.get('screens')
            if scrs is not None and int(key) not in [int(x) for x in scrs]:
                continue
            terms = ru.get('when') or []
            want = int(val(ru.get('state', 0))) == idx
            for t in terms:
                f = t.get('flag')
                if isinstance(f, str) and f in nums:
                    f = nums[f]
                else:
                    try:
                        f = val(f)
                    except Exception:                        # noqa: BLE001
                        continue
                if not isinstance(f, int):
                    continue
                is_set = t.get('is', 'set') != 'clear'
                if want:
                    (on if is_set else off).add(f)
                elif is_set and len(terms) == 1:
                    off.add(f)
        if addr is None and not on:
            return {}, set(), set(), f'state {idx}: no build symbol for its counter — build first'
        return ({addr: idx} if addr is not None else {}), on, off - on, \
            f'screen {key} in state {idx}'

    def _say_status(self, msg):
        try:
            self.window().statusBar().showMessage(msg, 6000)
        except Exception:                                      # noqa: BLE001
            pass

    def _npc_shown_when(self):
        """S120 (ROADMAP NG2 residual b): show the selected NPC only while flags hold."""
        idx = self._sel_npc
        room = self.current_room()
        if idx is None or room is None or self._sel_is_spot():
            return
        from editor2.app.rooms.npc_panel import ShownWhenDialog
        cur = self.s.doc.npc_entries(room, self.key, self.state_idx)[idx].get('shown_when')
        dlg = ShownWhenDialog(self.s.doc, cur, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        terms, new_flags = dlg.terms(), dlg.new_flags()

        def op(doc, r, k, st):
            for nm in new_flags:
                if not any(f.get('name') == nm for f in doc.flags()):
                    doc.add_flag(nm)
            doc.set_npc_shown_when(r, k, st, idx, terms)
        if self._npc_op('NPC shown when', op) is not None:
            self._after_npc_edit(idx)

    def _npc_colour(self, palette):
        """S123: draw the selected NPC in another OBJ palette (None = its own)."""
        idx = self._sel_npc
        room = self.current_room()
        if idx is None or room is None or self._sel_is_spot():
            return
        label = 'NPC own colours' if palette is None else f'NPC colour: palette {palette}'
        if self._npc_op(label, lambda doc, r, k, st: doc.set_npc_colour(r, k, st, idx, palette)) \
                is not None:
            self._after_npc_edit(idx)

    def _npc_make_boss(self):
        """S123 (ROADMAP NG3): Make boss… — words, a battle, its own flag, gone after
        the win (Vanish + shown while the flag is OFF), optionally a world's END boss
        and the helper's way out (WorldsMixin.make_boss)."""
        idx = self._sel_npc
        room = self.current_room()
        if idx is None or room is None or self._sel_is_spot():
            return
        cur = self.s.doc.npc_entries(room, self.key, self.state_idx)[idx].get('script')
        if cur not in (None, 'none') and QMessageBox.question(
                self, 'Make boss', 'This NPC already has a talk script; the boss conversation '
                'replaces it here (the old script stays in the project). Go on?') \
                != QMessageBox.Yes:
            return
        from editor2.app.rooms.boss_dialog import MakeBossDialog
        dlg = MakeBossDialog(self.s.doc, self.s.renderer.rom, room, self.key, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        args = dlg.result_args()
        cmd = self._npc_op(f"Make boss ({args['flag_name']})",
                           lambda doc, r, k, st: doc.make_boss(r, k, st, idx, **args))
        if cmd is not None:
            self._after_npc_edit(idx)
            self._say_status(f"Boss made: flag {args['flag_name']} turns ON when it is beaten"
                             + (' — and the world is cleared' if args['end_of_world'] is not None
                                else ''))

    def _add_world_entrance(self, cell):
        """S123 (ROADMAP NG3): the PORTAL of a world on this cell — the game's own gate
        entry into the world's start room; the swirl spins until the world is cleared,
        then stops or takes the world's colour (World tab)."""
        from PySide6.QtWidgets import QInputDialog
        room = self.current_room()
        if room is None:
            return
        doc = self.s.doc
        ids = doc.world_ids()
        if not ids:
            QMessageBox.information(self, 'World entrance', 'This project has no world yet — '
                                    'make one on the World tab (New world…), then come back.')
            return
        cx, cy = cell
        dead = self._dead_edge((cx, cy), 'exit')
        if dead:
            QMessageBox.warning(self, 'World entrance', dead)
            return
        items = [f'{doc.world_name(g)}  (gate {g})' for g in ids]
        it, okd = QInputDialog.getItem(self, 'World entrance',
                                       'Stepping on this cell enters the world:', items, 0, False)
        if not okd:
            return
        gid = ids[items.index(it)]
        rid, key, st = self.room_id, self.key, self.state_idx

        def op(doc):
            full = doc.add_world_entrance(doc.room(rid), key, st, cx, cy, gid)
            doc.last_import_note = ('World entrance added, but there was no room for the swirl '
                                    'object (8 NPCs on this screen)') if full else ''
        cmd = self._door_op(f'World entrance ({cx},{cy}) -> {doc.world_name(gid)}', op)
        if cmd is not None:
            self._show()
            self._select_exit_at((cx, cy))
            note = getattr(doc, 'last_import_note', '')
            self.status_line.setText(note or f'World portal at ({cx},{cy}) -> '
                                     f'{doc.world_name(gid)}: walking onto it enters the world '
                                     'exactly like a gate (its start room).')

    def _npc_shop(self):
        """S117 (P3.13c): the selected NPC becomes a shopkeeper — which shop
        (Shops tab) + an optional greeting (two-line boxes; empty = the game's
        "Item shop. May I help you?")."""
        idx = self._sel_npc
        room = self.current_room()
        if idx is None or room is None or self._sel_is_spot():
            return
        doc = self.s.doc
        try:
            shops = doc.shop_list()
        except Exception as ex:
            QMessageBox.warning(self, 'Shopkeeper', str(ex))
            return
        cur = doc.shopkeeper_of(room, self.key, self.state_idx, idx)
        dlg = QDialog(self)
        dlg.setWindowTitle('Shopkeeper')
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('This NPC sells:'))
        combo = QComboBox()
        for sh in shops:
            combo.addItem(f"{sh['name']}  ({len(sh['items'])} items)"
                          + ('' if sh['vanilla'] else '  — yours'), sh['key'])
        if cur:
            combo.setCurrentIndex(max(0, combo.findData(cur[0])))
        v.addWidget(combo)
        v.addWidget(QLabel('Greeting (optional) — each box as the game shows it:'))
        from editor2.app.rooms.talk_editor import GameTextField     # S127 r3
        ed = GameTextField(self.s.renderer.rom, cur[1] if cur and cur[1] else None,
                           empty_note='the game\'s "Item shop. May I help you?"')
        v.addWidget(ed, 1)
        dlg.resize(760, 560)
        v.addWidget(QLabel('Then the game\'s BUY / SELL / EXIT shop, then "Thank you. '
                           'Come again!". Edit the lists and prices on the Shops tab.'))
        # S126 (P3.14e1): the shop menu's own lines ("What will you buy?", …)
        v.addWidget(QLabel('Shop menu lines (line sets are edited on the Services tab):'))
        lines_combo = QComboBox()
        lines_combo.addItem("the game's lines", None)
        for st in doc.service_line_sets('shop'):
            lines_combo.addItem(st['name'] + ('  (every shopkeeper)' if st['everywhere'] else ''),
                                st['id'])
        cur_lines = None
        if cur:
            sc = doc.shop_script(doc._npc_script_id(room, self.key, self.state_idx, idx))
            cur_lines = (sc or {}).get('shop', {}).get('lines')
        lines_combo.setCurrentIndex(max(0, lines_combo.findData(cur_lines)))
        v.addWidget(lines_combo)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        shop = combo.currentData()
        if ed.problem():
            QMessageBox.warning(self, 'Shopkeeper', f'Greeting: {ed.problem()}')
            return
        boxes = ed.value()

        sel_lines = lines_combo.currentData()

        def op(d, r, k, st):
            out = d.make_shopkeeper(r, k, st, idx, shop, boxes)
            if sel_lines is not None:
                d.set_shop_lines(r, k, st, idx, sel_lines)           # S126
            return out
        if self._npc_op('Shopkeeper', op) is not None:
            self._after_npc_edit(idx)
            self.status_line.setText(f'This NPC now sells "{combo.currentText()}". '
                                     'Lists and prices: the Shops tab.')

    def _npc_service(self):
        """S126 (P3.14e1): the selected NPC becomes a service NPC — the Vault, a
        farm keeper, the librarian, the namer, the Medal Man, the egg appraiser or
        the gate guide (the game's menus; any room), with optional own lines and a
        first visit."""
        from editor2.app.rooms.service_dialog import ServiceDialog
        idx = self._sel_npc
        room = self.current_room()
        if idx is None or room is None or self._sel_is_spot():
            return
        doc = self.s.doc
        cur = doc.service_of(room, self.key, self.state_idx, idx)
        dlg = ServiceDialog(doc, cur, self)
        if dlg.exec() != QDialog.Accepted:
            return
        kind, lines, ft, new_set = dlg.result_spec()
        brd = dlg.breeder_spec()                                  # S127
        fm = dlg.starter_spec()                                   # S152: the first monster

        def op(d, r, k, st):
            ls = lines
            if new_set:
                ls = d.add_service_lines(kind, new_set)
            sid = d.make_service_npc(r, k, st, idx, kind, ls, ft, first_monster=fm)
            if brd is not None:
                d.set_breeder_options(sid, **brd)
            return sid
        if self._npc_op('Service NPC', op) is not None:
            self._after_npc_edit(idx)
            from editor2.core import services as SV
            note = getattr(self.s.doc, 'last_service_note', '')     # S168 r2
            self.status_line.setText(f"This NPC is now the {SV.KINDS[kind]['name']}"
                                     + (". Edit its lines on the Services tab." if (lines or new_set)
                                        else '.') + (f' {note[0].upper()}{note[1:]}.' if note else ''))

    def _npc_edit_talk(self):
        idx = self._sel_npc
        room = self.current_room()
        if idx is None or room is None:
            return
        spot = self._sel_is_spot()
        v = self.s.doc.npc_view(room, self.s.doc.npc_entries(room, self.key, self.state_idx)[idx])
        sid = v.get('script')
        if isinstance(sid, str) and any(q.get('giver') == sid for q in self.s.doc.quests()):
            self._npc_quest()                                # S129: the quest's own dialog
            return
        if isinstance(sid, str) and self.s.doc.conversation(sid) is not None:
            self._edit_conversation(sid, idx, spot)          # S101
            return
        spec = self.s.doc.talk_spec(sid) if isinstance(sid, str) else None
        if spec is None:
            return
        from editor2.app.rooms.npc_panel import TalkDialog
        dlg = TalkDialog(title=f'Edit {sid}', rom=self.s.renderer.rom, parent=self,
                         spec=spec, doc=self.s.doc, room=room, key=self.key)
        if dlg.exec() != QDialog.Accepted:
            return
        new, new_flags = dlg.spec(), dlg.new_flags()

        def op(doc, r, k, st):
            for nm in new_flags:
                if not any(f.get('name') == nm for f in doc.flags()):
                    doc.add_flag(nm)
            doc.set_talk(sid, new)
        if self._npc_op(f'Edit talk {sid}', op) is not None:
            (self._after_spot_edit if spot else self._after_npc_edit)(idx)

    def _npc_quest(self):
        """S129 (ROADMAP P3.14c): the selected NPC gives a quest (QuestDialog). Its
        script becomes the quest's conversation (a talk it had is replaced — asked)."""
        idx = self._sel_npc
        room = self.current_room()
        if idx is None or room is None or self._sel_is_spot():
            return
        doc = self.s.doc
        v = doc.npc_view(room, doc.npc_entries(room, self.key, self.state_idx)[idx])
        sid = v.get('script') if isinstance(v.get('script'), str) else None
        q = next((q for q in doc.quests() if q.get('giver') == sid), None) if sid else None
        if q is None and sid and sid != 'none':
            try:
                sc = doc.script(sid)
            except KeyError:
                sc = None
            if sc is not None and (sc.get('talk') or sc.get('shop') or sc.get('service') or
                                   any(isinstance(o, list) and o and o[0] == 'text'
                                       for o in sc.get('ops') or [])):
                if QMessageBox.question(
                        self, 'Quest', 'This NPC already talks (or sells / serves). A quest '
                        'replaces what it does now. Go on?') != QMessageBox.Yes:
                    return
        from editor2.app.story_widgets import QuestDialog
        base = q or {'id': 'new_quest', 'name': 'New quest', 'giver': sid}
        dlg = QuestDialog(doc, self.s.renderer.rom, base, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        spec, new_flags = dlg.spec(), dlg.new_flags()
        qid0 = q.get('id') if q else None

        def op(d, r, k, st):
            for nm in new_flags:
                if not any(f.get('name') == nm for f in d.flags()):
                    d.add_flag(nm)
            qid = qid0 or d.quest_for_npc(r, k, st, idx, spec.get('name') or 'quest')
            d.update_quest(qid, spec)
            return qid
        if self._npc_op('Quest' if q else 'New quest', op) is not None:
            self._after_npc_edit(idx)
            self.status_line.setText('This NPC gives the quest. Its flags and the story spine: '
                                     'the Progression & Flags tab → Story.')

    # ------------------------------------------- conversations (S101, P3.7b)
    def _conversation_dialog(self, room, spec=None, title='Conversation', entry=False):
        from editor2.app.rooms.conversation_dialog import ConversationDialog
        dlg = ConversationDialog(self.s.doc, rom=self.s.renderer.rom, room=room, key=self.key,
                                 spec=spec, title=title, entry=entry, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return None
        return dlg.spec(), dlg.new_flags(), dlg.enemies()

    @staticmethod
    def _apply_conversation_side(doc, new_flags, enemies):
        for nm in new_flags:
            if not any(f.get('name') == nm for f in doc.flags()):
                doc.add_flag(nm)
        if enemies is not None:
            doc.set_project_enemies(enemies)

    def _npc_new_conversation(self):
        idx = self._sel_npc
        room = self.current_room()
        if idx is None or room is None:
            return
        got = self._conversation_dialog(room, title='New conversation')
        if got is None:
            return
        spec, new_flags, enemies = got

        def op(doc, r, k, st):
            self._apply_conversation_side(doc, new_flags, enemies)
            sid = doc.new_conversation(r, spec, name='conv')
            doc.update_npc(r, k, st, idx, script=sid)
            return sid
        if self._npc_op('New conversation', op) is not None:
            self._after_npc_edit(idx)

    def _edit_conversation(self, sid, idx=None, spot=False):
        room = self.current_room()
        if room is None:
            return
        got = self._conversation_dialog(room, spec=self.s.doc.conversation_spec(sid),
                                        title=f'Edit conversation {sid}',
                                        entry=bool((self.s.doc.conversation(sid) or {})
                                                   .get('on_arrival')))
        if got is None:
            return
        spec, new_flags, enemies = got

        def op(doc, r, k, st):
            self._apply_conversation_side(doc, new_flags, enemies)
            doc.set_conversation(sid, spec)
        if self._npc_op(f'Edit conversation {sid}', op) is not None:
            if idx is None:
                self._show()
            else:
                (self._after_spot_edit if spot else self._after_npc_edit)(idx)

    def _arrival_conversation(self):
        """The room's ENTRY script as a conversation (a fight that starts on
        arrival, a greeting …). Replaces a plain entry script."""
        room = self.current_room()
        if room is None:
            return
        ent = (room.get('scripts') or {}).get('0')
        if ent is not None and self.s.doc.conversation(ent) is not None:
            self._edit_conversation(ent)
            return
        if ent is not None:
            sc = next((x for x in self.s.doc.custom.get('scripts', []) if x.get('id') == ent),
                      {})
            if sc.get('ops') not in (None, [['end']]) or sc.get('talk'):
                if QMessageBox.question(self, 'Arrival conversation',
                                        f'The room already has an entry script ({ent}) that '
                                        'does something. Replace it with a conversation? '
                                        '(the old script is kept, just no longer the entry '
                                        'script)') != QMessageBox.Yes:
                    return
        got = self._conversation_dialog(room, title='Arrival conversation', entry=True)
        if got is None:
            return
        spec, new_flags, enemies = got

        def op(doc, r, k, st):
            self._apply_conversation_side(doc, new_flags, enemies)
            return doc.new_conversation(r, spec, name='arrival', entry=True)
        if self._npc_op('Arrival conversation', op) is not None:
            self._show()

    def _npc_presence(self, target, present):
        idx = self._sel_npc
        if idx is None:
            return
        cmd = self._npc_op(('Add NPC to' if present else 'Remove NPC from') + f' state {target}',
                           lambda doc, r, k, st: doc.set_npc_presence(r, k, st, idx, target, present))
        if cmd is not None:
            self._after_npc_edit(idx)

    def _npc_delete(self):
        idx = self._sel_npc
        if idx is None:
            return
        label = 'Delete spot' if self._sel_is_spot() else 'Delete NPC'
        if self._npc_op(label, lambda doc, r, k, st: doc.remove_npc(r, k, st, idx)) is not None:
            self._sel_npc = None
            self._show()
            self.inspector.show_selection(None)

    # ------------------------------------------------- breeding hints (S158)
    def _sel_hint(self):
        """(room, kind, id, npcs index) of the selected monument / archive, or None."""
        room = self.current_room()
        idx = self._sel_npc
        if room is None or idx is None:
            return None
        lst = self.s.doc.npc_entries(room, self.key, self.state_idx)
        if not 0 <= idx < len(lst) or lst[idx].get('kind') not in ('monument', 'archive'):
            return None
        k = lst[idx]['kind']
        return room, k, lst[idx].get(k), idx

    def _show_hint_panel(self, index):
        room = self.current_room()
        if room is None:
            return
        doc = self.s.doc
        lst = doc.npc_entries(room, self.key, self.state_idx)
        if not 0 <= index < len(lst) or lst[index].get('kind') not in ('monument', 'archive'):
            return
        e = lst[index]
        kind = e['kind']
        oid = e.get(kind)
        obj = doc.monument(room, oid) if kind == 'monument' else doc.archive(room, oid)
        if obj is None:
            return
        self._sel_npc = index
        pres = [any(x.get('kind') == kind and x.get(kind) == oid for x in s2.get('npcs') or [])
                for s2 in doc.states(room, self.key)]
        self.hint_panel.show_object(kind, doc.npc_view(room, e), obj,
                                    doc.hint_object_words(room, kind, oid), pres, editable=True)
        self._show_object(self.hint_panel)

    def _reselect_hint(self, index):
        ref = self.canvas.select_npc(index)
        if ref is not None:
            m = next((m for m in self.canvas.markers if m[5] is ref), None)
            if m is not None:
                self.inspector.show_selection({'kind': m[0], 'x': m[1], 'y': m[2],
                                               'sprite': m[3], 'label': m[4], 'ref': ref},
                                              editable=True)
        self._show_hint_panel(index)

    def _add_hint_object(self, cell, kind):
        """S158: a monument / an archive on the selected cell — a new one, or (the room
        has one that does not stand in this state) that one again."""
        from PySide6.QtWidgets import QInputDialog
        from editor2.core import hints as HT
        room = self.current_room()
        if room is None:
            return
        doc = self.s.doc
        objs = doc.monuments(room) if kind == 'monument' else doc.archives(room)
        here = {x.get(kind) for x in doc.npc_entries(room, self.key, self.state_idx)
                if x.get('kind') == kind}
        others = [o for o in objs if o['id'] not in here]
        which = None
        family = None
        if others:
            items = [f'A new {kind}'] + [f"{o['id']}" + (f" ({o['family']})" if kind == 'archive'
                                                         else '') + ' — the same one as in '
                                         'another state' for o in others]
            it, ok = QInputDialog.getItem(self, f'Add a {kind}', f'Which {kind} stands here?',
                                          items, 0, False)
            if not ok:
                return
            if items.index(it) > 0:
                which = others[items.index(it) - 1]['id']
        if which is None and kind == 'archive':
            taken = {o.get('family') for o in doc.archives(room)}
            fams = [f for f in HT.FAMILIES]
            first = next((i for i, f in enumerate(fams) if f not in taken), 0)
            it, ok = QInputDialog.getItem(self, 'Add an archive', 'The archive of which family?',
                                          fams, first, False)
            if not ok:
                return
            family = it
        cx, cy = cell

        def op(doc2, r, k, st):
            if which is not None:
                return doc2.place_hint_object(r, k, st, cx, cy, kind, which)
            if kind == 'monument':
                doc2.add_monument(r, k, st, cx, cy)
            else:
                doc2.add_archive(r, k, st, cx, cy, family)
            return len(doc2.npc_entries(r, k, st)) - 1
        cmd = self._npc_op(f'Add {kind} ({cx},{cy})', op)
        if cmd is None:
            return
        self._show()
        self._reselect_hint(cmd.result)
        self.status_line.setText(
            f'{kind.capitalize()} on ({cx},{cy}) — an examine spot: draw your own art there. '
            + ('It teaches a cross from the hint pool (Breeding tab → Hints).'
               if kind == 'monument' else
               f'It lists the {family or "its family"} crosses the player has unlocked.'))

    def _hint_fields(self, fields):
        sel = self._sel_hint()
        if sel is None:
            return
        _room, kind, oid, idx = sel
        if kind == 'monument':
            op = (lambda doc, r, k, st: doc.update_monument(r, oid, **fields))
        else:
            op = (lambda doc, r, k, st: doc.update_archive(r, oid, family=fields.get('family')))
        self._npc_op(f'{kind.capitalize()} settings', op)
        self._show()
        self._reselect_hint(idx)

    def _hint_words(self):
        sel = self._sel_hint()
        if sel is None:
            return
        room, kind, oid, idx = sel
        from editor2.app.hints_dialog import HintWordsDialog
        from editor2.core import hints as HT
        w = self.s.doc.hint_object_words(room, kind, oid)
        labels = ({'intro': 'Before the cross (optional)', 'text': 'The cross\'s words',
                   'outro': 'After the cross (optional)',
                   'exhausted': 'When nothing is left to teach'} if kind == 'monument' else
                  {'ask': 'Its question (YES / NO)', 'empty': 'Nothing unlocked yet',
                   'entry': 'One entry (a cross)', 'more': 'After each entry (YES / NO)',
                   'end': 'After the last entry', 'no': 'Answered NO (optional)'})
        roles = [(r, labels[r], (w[r][0] or None), w[r][1],
                  'the project\'s words' if w[r][0] else 'none') for r in labels]
        dlg = HintWordsDialog(self.s.renderer.rom, f"{oid} — its words", roles,
                              family=(kind == 'archive'), parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        vals = dlg.values()

        def op(doc, r, k, st):
            for role, boxes in vals.items():
                doc.set_hint_object_words(r, kind, oid, role, boxes)
        self._npc_op(f'{kind.capitalize()} words', op)
        self._show()
        self._reselect_hint(idx)

    def _hint_presence(self, state, on):
        sel = self._sel_hint()
        if sel is None:
            return
        room, kind, oid, idx = sel
        e = self.s.doc.npc_entries(room, self.key, self.state_idx)[idx]
        x, y = int(e['x']), int(e['y'])

        def op(doc, r, k, st):
            lst = doc.npc_entries(r, k, state)
            hit = [i for i, e2 in enumerate(lst) if e2.get('kind') == kind and e2.get(kind) == oid]
            if on and not hit:
                doc.place_hint_object(r, k, state, x, y, kind, oid)
            elif not on and hit:
                doc.remove_hint_object_here(r, k, state, hit[0])
        self._npc_op(f"{kind.capitalize()} {'in' if on else 'out of'} state {state}", op)
        self._show()
        self._reselect_hint(idx)

    def _hint_delete(self):
        sel = self._sel_hint()
        if sel is None:
            return
        _room, kind, _oid, idx = sel
        if self._npc_op(f'Remove {kind}', lambda doc, r, k, st: doc.remove_hint_object_here(
                r, k, st, idx)) is not None:
            self._sel_npc = None
            self._show()
            self.inspector.show_selection(None)

    # ------------------------------------------------- jumping points (S175)
    def _cell_walkable(self, key, x, y, state=0):
        room = self.current_room()
        r = self.s.renderer
        st = r.screen_state(room, key, min(state, len(self.s.doc.states(room, key)) - 1))
        g, _lid = r.layout_grid(st['layout'])
        from editor2.core import jumps as JU
        return JU.cell_walkable(g, r.room_gfx(room).threshold, x, y)

    def _add_jump(self, cell):
        room = self.current_room()
        if room is None:
            return
        from editor2.core import jumps as JU
        cx, cy = cell
        below = JU.landing_key(self.key)
        if below is None or str(below) not in (room.get('screens') or {}):
            QMessageBox.information(
                self, 'Add jump',
                f'A jump lands on the screen directly below (screen {below if below is not None else "—"}), '
                'and this screen has none. Add that screen on the mini-map first. (Measured: a '
                'jump that lands on its own screen locks the player for good.)')
            return
        ly = self.s.doc.default_landing(room, self.key, cx, cy,
                                        walkable=lambda k, x, y: self._cell_walkable(k, x, y))
        cmd = self._npc_op(f'Add jump at ({cx},{cy})',
                           lambda doc, r, k, st: doc.add_jump(r, k, st, cx, cy, ly))
        if cmd is not None:
            self._show()
            self._reselect_jump((cx, cy))
            self.status_line.setText(f'Jump at ({cx},{cy}): lands on screen {below} ({cx},{ly}) '
                                     '— change the landing on the Object page (click the '
                                     'picture) or drag the ↓J marker on that screen.')

    def _reselect_jump(self, cell):
        room = self.current_room()
        if room is None:
            return
        for i, e in enumerate(self.s.doc.npc_entries(room, self.key, self.state_idx)):
            if e.get('kind') == 'jump' and (int(e['x']), int(e['y'])) == tuple(cell):
                ref = self.canvas.select_npc(i)
                if ref is not None:
                    m = next(m for m in self.canvas.markers if m[5] is ref)
                    self.inspector.show_selection({'kind': m[0], 'x': m[1], 'y': m[2],
                                                   'sprite': m[3], 'label': m[4], 'ref': ref},
                                                  editable=True)
                self._show_jump_panel(i)
                return

    def _show_jump_panel(self, index):
        room = self.current_room()
        if room is None:
            return
        from editor2.core import jumps as JU
        doc = self.s.doc
        lst = doc.npc_entries(room, self.key, self.state_idx)
        if not 0 <= index < len(lst) or lst[index].get('kind') != 'jump':
            return
        self._sel_npc = index
        v = doc.npc_view(room, lst[index])
        below = JU.landing_key(self.key)
        img, walls = None, []
        try:
            img = self.s.renderer.render_screen(room, str(below), 0)
            walls = [not self._cell_walkable(below, v['x'], r) for r in range(8)]
        except Exception:                                        # noqa: BLE001
            pass
        try:
            warns = JU.warnings_for(doc, room, self.key, self.state_idx, v)
        except Exception as ex:                                  # noqa: BLE001
            warns = [str(ex)]
        self.jump_panel.show_jump(v, self.key, below, img, walls,
                                  doc.jump_presence(room, self.key, self.state_idx, index),
                                  warns)
        self._show_object(self.jump_panel)

    def _jump_fields(self, fields):
        idx = self._sel_npc
        if idx is None:
            return
        what = ', '.join(f'{k}={v}' for k, v in fields.items())
        room = self.current_room()
        e = self.s.doc.npc_entries(room, self.key, self.state_idx)[idx]
        cell = (int(e['x']), int(e['y']))
        if self._npc_op(f'Jump {what}',
                        lambda doc, r, k, st: doc.update_jump(r, k, st, idx, **fields)) is not None:
            self._show()
            self._reselect_jump(cell)

    def _jump_presence(self, state, on):
        idx = self._sel_npc
        if idx is None:
            return
        room = self.current_room()
        e = self.s.doc.npc_entries(room, self.key, self.state_idx)[idx]
        cell = (int(e['x']), int(e['y']))
        if self._npc_op(f"Jump {'in' if on else 'out of'} state {state}",
                        lambda doc, r, k, st: doc.set_jump_presence(r, k, st, idx, state, on)) \
                is not None:
            self._show()
            self._reselect_jump(cell)

    def _jump_delete(self):
        idx = self._sel_npc
        if idx is None:
            return
        if self._npc_op('Remove jump', lambda doc, r, k, st: doc.remove_jump(r, k, st, idx)) \
                is not None:
            self._sel_npc = None
            self._show()
            self.inspector.show_selection(None)

    # ------------------------------------------------- memorial statues (S154)
    def _sel_statue(self):
        """(room, statue id, npcs index) of the selected statue, or None."""
        room = self.current_room()
        idx = self._sel_npc
        if room is None or idx is None:
            return None
        lst = self.s.doc.npc_entries(room, self.key, self.state_idx)
        if not 0 <= idx < len(lst) or lst[idx].get('kind') != 'statue':
            return None
        return room, lst[idx].get('statue'), idx

    def _show_statue_panel(self, index):
        room = self.current_room()
        if room is None:
            return
        doc = self.s.doc
        lst = doc.npc_entries(room, self.key, self.state_idx)
        if not 0 <= index < len(lst):
            return
        e = lst[index]
        sid = e.get('statue')
        st = doc.statue(room, sid)
        if st is None:
            return
        self._sel_npc = index
        n = len(doc.statues(room))
        pres = [any(x.get('kind') == 'statue' and x.get('statue') == sid
                    for x in s2.get('npcs') or [])
                for s2 in doc.states(room, self.key)]
        sh = st.get('shades') or [1, 2, 3]
        look = (f"palette slot {st['palette']}, the monster's middle shade in its colour "
                f"{sh[1]}" if st.get('palette') is not None else '')
        self.statue_panel.show_statue(doc.npc_view(room, e), doc.statue_number(room, sid), n,
                                      [val(t) for t in st['tiles']],
                                      doc.statue_words(room, sid), pres, editable=True,
                                      look=look)
        self._show_object(self.statue_panel)

    def _add_statue(self, cell):
        """S154: a statue on the selected cell — a new one, or (the room has statues
        that do not stand in this state) one of those (the same monster in a later room
        state). The cell keeps its palette; the room's sheet gives the new statue 4
        free tiles (the empty-statue picture)."""
        from PySide6.QtWidgets import QInputDialog
        from editor2.core.document import VocabReleaseWouldHelp
        room = self.current_room()
        if room is None:
            return
        doc = self.s.doc
        here = {x.get('statue') for x in doc.npc_entries(room, self.key, self.state_idx)
                if x.get('kind') == 'statue'}
        others = [s2 for s2 in doc.statues(room) if s2['id'] not in here]
        which = None
        if others:
            items = ['A new statue'] + [f"Statue {doc.statue_number(room, s2['id'])} "
                                        f"({s2['id']}) — the same one as in another state"
                                        for s2 in others]
            it, ok = QInputDialog.getItem(self, 'Add a statue', 'Which statue stands here?',
                                          items, 0, False)
            if not ok:
                return
            if items.index(it) > 0:
                which = others[items.index(it) - 1]['id']
        cx, cy = cell
        release = [False]

        def op(doc2, r, k, st):
            if which is not None:
                return doc2.place_statue(r, k, st, cx, cy, which)
            if release[0]:
                # the room's own sheet (a room still drawing with a game sheet gets its
                # copy first — record.tileset is absent until then)
                doc2.set_released(doc2._room_sheet(r, k, st, cx, cy)[0], True)
            sid = doc2.add_statue(r, k, st, cx, cy)
            return len(doc2.npc_entries(r, k, st)) - 1, sid
        try:
            cmd = self._npc_op_raw(f'Add statue ({cx},{cy})', op)
        except VocabReleaseWouldHelp as ex:
            if QMessageBox.question(self, 'Add a statue', str(ex)) != QMessageBox.Yes:
                return
            release[0] = True
            cmd = self._npc_op(f'Add statue ({cx},{cy})', op)
        if cmd is None:
            return
        self._show()
        idx = cmd.result[0] if isinstance(cmd.result, tuple) else cmd.result
        self._reselect_statue(idx)
        note = getattr(self.s.doc, 'last_statue_note', '') if which is None else ''
        self.status_line.setText(
            f'Statue: its pedestal on ({cx},{cy}), the monster above it on ({cx},{cy - 1}) '
            '(drawn over the floor that was there). The pedestal is the room\'s "Pedestal" '
            'metatile — redraw it in the Draw tab. ' + (note[:1].upper() + note[1:] + '.'
                                                       if note else ''))

    def _npc_op_raw(self, label, fn):
        """_npc_op that hands a VocabReleaseWouldHelp back to the caller (to ask)."""
        from editor2.core.document import VocabReleaseWouldHelp
        room = self.current_room()
        if room is None:
            return None
        rid, key, st = self.room_id, self.key, self.state_idx
        cmd = C.SnapshotCommand(self.s, label, lambda doc: fn(doc, doc.room(rid), key, st))
        self.s.undo.push(cmd)
        if isinstance(cmd.error, VocabReleaseWouldHelp):
            raise cmd.error
        if cmd.error is not None:
            QMessageBox.warning(self, label, str(cmd.error))
            return None
        return cmd

    def _statue_words(self):
        sel = self._sel_statue()
        if sel is None:
            return
        room, sid, idx = sel
        from editor2.app.rooms.memorial_dialog import StatueWordsDialog
        dlg = StatueWordsDialog(self.s.doc, room, sid, self.s.renderer.rom, self)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        self._npc_op('Statue words', lambda doc, r, k, st: doc.set_statue_words(
            r, sid, text=v['text'], empty=v['empty'], own=v['own']))
        self._reselect_statue(idx)

    def _memorial_settings(self):
        from editor2.app.rooms.memorial_dialog import MemorialDialog
        dlg = MemorialDialog(self.s.doc, self.s.renderer.rom, self)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        sel = self._sel_statue()          # before the edit: a re-show drops the selection
        cmd = C.SnapshotCommand(self.s, 'Memorial settings',
                                lambda doc: doc.set_memorial(cap=v['cap'], text=v['text'],
                                                             empty=v['empty']))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Memorial settings', str(cmd.error))
        if sel is not None:
            self._reselect_statue(sel[2])

    def _reselect_statue(self, index):
        """After a statue edit: the canvas re-shows (every undo push does, and drops its
        selection) — select the statue's marker again and re-open its panel."""
        ref = self.canvas.select_npc(index)
        if ref is not None:
            m = next((m for m in self.canvas.markers if m[5] is ref), None)
            if m is not None:
                self.inspector.show_selection({'kind': m[0], 'x': m[1], 'y': m[2],
                                               'sprite': m[3], 'label': m[4], 'ref': ref},
                                              editable=True)
        self._show_statue_panel(index)

    def _statue_order(self, delta):
        sel = self._sel_statue()
        if sel is None:
            return
        _room, sid, idx = sel
        self._npc_op('Statue fill order', lambda doc, r, k, st: doc.move_statue_order(r, sid, delta))
        self._reselect_statue(idx)

    def _statue_presence(self, state, on):
        sel = self._sel_statue()
        if sel is None:
            return
        room, sid, idx = sel
        x, y = (int(v) for v in (lambda e: (e['x'], e['y']))(
            self.s.doc.npc_entries(room, self.key, self.state_idx)[idx]))

        def op(doc, r, k, st):
            lst = doc.npc_entries(r, k, state)
            hit = [i for i, e in enumerate(lst) if e.get('kind') == 'statue'
                   and e.get('statue') == sid]
            if on and not hit:
                doc.place_statue(r, k, state, x, y, sid)
            elif not on and hit:
                doc.remove_statue_here(r, k, state, hit[0])
        self._npc_op(f"Statue {'in' if on else 'out of'} state {state}", op)
        self._show()
        self._reselect_statue(idx)

    def _statue_delete(self):
        sel = self._sel_statue()
        if sel is None:
            return
        _room, _sid, idx = sel
        if self._npc_op('Remove statue', lambda doc, r, k, st: doc.remove_statue_here(
                r, k, st, idx)) is not None:
            self._sel_npc = None
            self._show()
            self.inspector.show_selection(None)

    # ------------------------------------------------- state rules (P3.5a)
    def _rules_edited(self, rules, new_flags):
        room = self.current_room()
        if room is None:
            return
        rid = self.room_id

        def op(doc):
            for nm in new_flags:
                if not any(f.get('name') == doc._slug(nm) for f in doc.flags()):
                    doc.add_flag(nm)
            doc.set_state_rules(doc.room(rid), rules)
        cmd = C.SnapshotCommand(self.s, 'Edit state rules', op)
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'State rules', str(cmd.error))
        self._show()

    def _follow_edited(self, on):
        room = self.current_room()
        if room is None:
            return
        rid = self.room_id
        cmd = C.SnapshotCommand(self.s, "Follow the game's room state" if on else
                                'Own room state', lambda doc: doc.set_follow_game(doc.room(rid), on))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Room state', str(cmd.error))
        self._show()

    def _cell_selected(self, cell):
        if cell is None or self.canvas.tiles is None:
            self.inspector.show_selection(None)
            return
        mt = self.canvas.cell_metatile(*cell)
        self.inspector.show_cell(cell, mt, self.canvas.cell_walkable(*cell),
                                 editable=self.current_room() is not None)
        # S99 r3 / S102: say whether (and how) the cell animates
        room = self.current_room()
        own = []
        if room is not None:
            for t in mt['tiles']:
                it = self.s.doc.anim_of_slot(room, P2.slot_key(t))
                if it is not None and it.get('name') not in own:
                    own.append(it.get('name') or it.get('id'))
        van = [P2.slot_key(t) for t in mt['tiles']
               if P2.slot_key(t) in ANIM_slots(self.canvas.anim_mid)]
        bits = []
        if own:
            bits.append('yes — ' + ', '.join(own))
        if van:
            bits.append(f"moves with the copied animation of {PN.vanilla_name(self.canvas.anim_mid)}")
        txt = '; '.join(bits) or 'no'
        self.inspector.add_cell_row('animated', txt + ' — double-click the cell to animate it')

    # ------------------------------------------------ Animate tab (S102; was S99 r3 Make animated)
    def _animate_context_ok(self):
        room = self.current_room()
        if room is None or not room.get('record'):
            self.status_line.setText('Animate: open a custom room (vanilla rooms: "Make editable" '
                                     'first).')
            return None
        return room

    def _cells_selected(self, rect):
        """S102: several cells selected (drag / Shift+click)."""
        c0, r0, c1, r1 = rect
        if (c0, r0) != (c1, r1):
            self.status_line.setText(f'{c1 - c0 + 1}×{r1 - r0 + 1} cells selected — Animate tab → '
                                     '"Use the selected cells" to make them move.')

    def _animate_cell(self, cell):
        """Double-click a plain cell: select it and load it into the Animate tab."""
        if cell is None:
            return
        self.canvas.set_selection((cell[0], cell[1], cell[0], cell[1]))
        self._cell_selected(cell)
        self._tanim_use_selection()

    def _tanim_sel(self, room, rect):
        """The Animate tab's view of the selected cells on the current canvas."""
        cv = self.canvas
        c0, r0, c1, r1 = rect
        sheet = cv.gfx.sheet
        art, pals, slots = [], [], []
        for r in range(r0 * 2, r1 * 2 + 2):
            for c in range(c0 * 2, c1 * 2 + 2):
                t = P2.slot_key(cv.tiles[r][c])
                art.append(bytes(sheet[t * 16:t * 16 + 16]))
                slots.append(t)
                p = (cv.attr[r][c] & 7) if cv.attr else 0
                pals.append([tuple(x) for x in cv.pals[p]])
        where = (f'at ({c0},{r0})' + (f'–({c1},{r1})' if (c0, r0) != (c1, r1) else '')
                 + f' on screen {self.key}')
        return {'lid': cv.lid, 'rect': (c0, r0, c1, r1), 'art': art, 'pals': pals,
                'slots': slots, 'rows': (r1 - r0 + 1) * 2, 'cols': (c1 - c0 + 1) * 2,
                'where': where}

    def _tanim_use_selection(self):
        room = self._animate_context_ok()
        self.picker_tabs.setCurrentWidget(self._anim_scroll)
        try:
            self.sec_tiles.set_expanded(True)
        except Exception:
            pass
        if room is None:
            return
        rect = self.canvas.selection()
        if rect is None:
            self.status_line.setText('Animate: select cells first — Select tool (V), click a cell '
                                     'or drag over several.')
            return
        sel = self._tanim_sel(room, rect)
        doc = self.s.doc
        if sel['lid'] not in doc._room_layout_ids(room):
            self.status_line.setText('Animate: the canvas does not show an editable layout of this '
                                     'room (vanilla layout? "Make editable" / paint once first).')
            return
        # an existing animation drawn exactly here -> edit it
        mine = None
        for it in doc.tile_anims(room):
            w = it.get('where') or {}
            if w.get('layout') == sel['lid'] and (w.get('x'), w.get('y'), w.get('x', 0) + w.get('w', 1) - 1,
                                                   w.get('y', 0) + w.get('h', 1) - 1) == tuple(rect):
                mine = it
                break
        hit = [it for it in doc.tile_anims(room) if set(TA.slots_of(it)) & set(sel['slots'])]
        self.animate_tab.load_selection(sel, anim=mine)
        if mine is None and hit:
            self.status_line.setText(
                'These cells already show part of ' + ', '.join(repr(h.get('name')) for h in hit)
                + ' — a new animation here gives them their own tiles; to change that one, '
                  'select it in the list and press Edit.')
        else:
            self.status_line.setText(('Editing ' + repr(mine.get('name')) if mine else
                                      'Animate: pick how the cells move and how fast, then '
                                      'Create animation.'))
        # the VANILLA animation copied into this room moves this cell? -> Make still
        mt = self.canvas.cell_metatile(rect[0], rect[1])
        van = doc.room_animation(room)['slots']
        self.animate_tab.set_still_candidate(
            mt if any(P2.slot_key(t) in van for t in mt['tiles']) else None)

    def _tanim_import_png(self, path=None):
        """S173 r3 (user: "Allow the editor to import them then, please, rather than fiddling
        with my project"): a PNG of animation frames onto the selected cells —
        editor2/core/anim_import (read_frames → plan → the window → apply, one undo step)."""
        import os
        from PIL import Image
        from editor2.core import anim_import as AI
        from editor2.app.rooms.anim_import_dialog import AnimImportDialog
        room = self._animate_context_ok()
        if room is None or self.vanilla_mid is not None:
            self.status_line.setText('Import frames: open one of your rooms (a game room: Make '
                                     'editable first).')
            return None
        rect = self.canvas.selection()
        if rect is None:
            self.status_line.setText('Import frames: select the cells first — Select tool (V), '
                                     'click a cell or drag over several.')
            return None
        c0, r0, c1, r1 = rect
        if path is None:
            from PySide6.QtWidgets import QFileDialog
            path, _f = QFileDialog.getOpenFileName(
                self, 'Import frames from PNG', '', 'PNG pictures (*.png)')
            if not path:
                return None
        try:
            frames, info = AI.read_frames(Image.open(path), c1 - c0 + 1, r1 - r0 + 1)
            plan = AI.plan(self.s.doc, self.s.renderer, room, self.key, self.state_idx,
                           self.canvas.lid, self.canvas.attr_lid, rect, frames)
        except (AI.ImportError_, OSError) as e:
            QMessageBox.warning(self, 'Import frames from PNG', str(e))
            return None
        doc = self.s.doc
        rec = room['record']
        free = None
        if 'tileset' in rec:
            tid = rec['tileset']
            used = doc.used_tiles(tid) | doc.animated_slots(tid) | doc.service_slots_anywhere(tid) | \
                doc.own_anim_slots_tileset(tid)
            free = sum(1 for s_ in range(P2.SLOTS) if s_ not in used)
        dlg = AnimImportDialog(plan, info, free if free is not None else 999,
                               os.path.basename(path), self)
        if getattr(self, '_import_auto', None) is not None:        # tests
            vals = self._import_auto(dlg)
            if vals is None:
                return None
        else:
            if dlg.exec() != QDialog.Accepted:
                return None
            vals = dlg.values()
        own = bytes(self.canvas.gfx.sheet[:2048])
        cmd = C.SnapshotCommand(self.s, 'Import frames',
                                lambda d: AI.apply(d, plan, speed=vals['speed'],
                                                   order=vals['order'], name=vals['name'],
                                                   own_sheet=own))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Import frames from PNG', str(cmd.error))
            return None
        note = getattr(doc, 'last_import_note', '')
        self._show()
        if info['n'] > 1:
            self.play_btn.setChecked(True)
        self.status_line.setText('Imported — ' + note + '. The cells\' metatiles are in My '
                                 'metatiles: paint them elsewhere and they move too, for no '
                                 'extra tiles.')
        return cmd.result

    def _tanim_run(self, label, op):
        room = self.current_room()
        if room is None:
            return None
        own = bytes(self.canvas.gfx.sheet[:2048])
        cmd = C.SnapshotCommand(self.s, label, lambda doc: op(doc, room['id'], own))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Animate', str(cmd.error))
            return None
        note = getattr(self.s.doc, 'last_import_note', '')
        self._show()
        return note

    def _tanim_add(self, doc, rid, own, req):
        return doc.add_tile_anim(rid, req['lid'], req['rect'], req['motion'], req['speed'],
                                 frames=req['frames'], order=req['order'], strip=req['strip'],
                                 amplitude=req['amplitude'], name=req['name'],
                                 private=req['private'], own_sheet=own)

    def _tanim_create(self, req):
        note = self._tanim_run('Animate tiles',
                               lambda doc, rid, own: self._tanim_add(doc, rid, own, req))
        if note is None:
            return
        self.animate_tab.cancel_edit()
        self.play_btn.setChecked(True)
        self.status_line.setText('Animated — ' + note + '. Playing on the canvas (■ Stop).')

    def _tanim_replace(self, req):
        def op(doc, rid, own):
            room = doc.room(rid)
            idx = next((i for i, a in enumerate(room.get('tile_anims') or [])
                        if a.get('id') == req['aid']), 0)
            doc.remove_tile_anim(rid, req['aid'])
            item = self._tanim_add(doc, rid, own, req)
            lst = room['tile_anims']
            lst.insert(idx, lst.pop())          # keep its place in the list
            return item
        note = self._tanim_run('Edit animation', op)
        if note is None:
            return
        self.animate_tab.cancel_edit()
        self.play_btn.setChecked(True)
        self.status_line.setText('Saved — ' + note + '. Playing on the canvas (■ Stop).')

    def _tanim_remove(self, aid):
        it = self.s.doc.tile_anim(self.current_room() or {}, aid) or {}
        note = self._tanim_run('Remove animation',
                               lambda doc, rid, own: doc.remove_tile_anim(rid, aid))
        if note is None:
            return
        self.animate_tab.cancel_edit()
        self.status_line.setText(f"Removed {it.get('name') or aid!r} — its tiles show their "
                                 'first frame again.')

    def _tanim_show(self, aid):
        """Select an animation's cells (switching screen / state) and edit it."""
        room = self.current_room()
        it = self.s.doc.tile_anim(room, aid) if room else None
        if it is None:
            return
        w = it.get('where') or {}
        lid = w.get('layout')
        found = None
        for k, scr in (room.get('screens') or {}).items():
            if (scr.get('layout') or {}).get('id') == lid:
                found = (int(k), 0)
            for i, st in enumerate(scr.get('states') or []):
                if (st.get('layout') or scr.get('layout') or {}).get('id') == lid:
                    found = found or (int(k), i)
            if found:
                break
        if found is None:
            self.status_line.setText(f"{it.get('name')!r}: its cells are not on any screen now "
                                     '(layout changed) — Remove it and animate again.')
            return
        if (self.key, self.state_idx) != found:
            self.key, self.state_idx = found
            self._show()
        rect = (w['x'], w['y'], w['x'] + w['w'] - 1, w['y'] + w['h'] - 1)
        self.canvas.set_selection(rect)
        self.animate_tab.load_selection(self._tanim_sel(room, rect), anim=it)
        self.status_line.setText(f"Editing {it.get('name')!r} — change it below, then Save "
                                 'changes.')

    def _make_still(self, mt):
        """S99 r4: stop one tile moving (Make still)."""
        room = self.current_room()
        if room is None:
            return
        rid = room['id']
        own = bytes(self.canvas.gfx.sheet[:2048])
        cmd = C.SnapshotCommand(self.s, 'Make still',
                                lambda doc: doc.make_still(rid, mt, own_sheet=own))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Make still', str(cmd.error))
            return
        note = getattr(self.s.doc, 'last_import_note', '')
        self._show()
        if cmd.result is not None:
            self._brush_selected(cmd.result)
        self.animate_tab.set_still_candidate(None)
        self.status_line.setText('Made still — ' + note + '.')

    def _edit_requested(self):
        if self.vanilla_mid is not None:
            self._clone_vanilla()
        else:
            self._localize_prompt()

    # ------------------------------------------------------------- rooms
    def _clone_vanilla(self):
        if self.vanilla_mid is None:
            it = self.vanilla_list.currentItem()
            if not it:
                return
            mid = it.data(Qt.UserRole)
        else:
            mid = self.vanilla_mid
        name = PN.vanilla_name(mid)
        # S144 (ROADMAP ARC CAP4c): which room states the copy keeps (a moment of the
        # original story proposes them) — or every state, following the game (S118c)
        from editor2.app.rooms.states_dialog import KeepStatesDialog
        dlg = KeepStatesDialog(self.s, self, mid=mid, repo=REPO)
        if dlg.exec() != QDialog.Accepted:
            return
        spec = dlg.spec()
        rend = self.s.renderer
        cmd = C.SnapshotCommand(self.s, f'Make editable: {name}',
                                lambda doc: doc.clone_vanilla(mid, name, REPO, rend, keep=spec))
        self.s.undo.push(cmd)
        self.vanilla_mid = None
        self.room_id = cmd.result
        self.key, self.state_idx = 0, 0
        self._fill_rooms(keep=cmd.result)
        rep = getattr(self.s.doc, 'last_states_report', None) if spec is not None else None
        if rep is not None:
            from editor2.core import room_states as RS
            self._say_status('Made editable — ' + RS.describe(rep))
            self.s.doc.last_states_report = None

    def _keep_states(self):
        """S144: Keep states… on the room shown."""
        room = self.current_room()
        if room is None:
            return
        from editor2.app.rooms.states_dialog import KeepStatesDialog
        from editor2.core import room_states as RS
        why = RS.locked_reason(self.s.doc, room)
        if why:
            QMessageBox.information(self, 'Keep states', why[0].upper() + why[1:] + '.')
            return
        dlg = KeepStatesDialog(self.s, self, room_id=self.room_id, repo=REPO)
        if dlg.exec() != QDialog.Accepted:
            return
        spec = dlg.spec()
        if spec is None:
            return
        rid = self.room_id
        cmd = C.SnapshotCommand(self.s, f'Keep states: {self.s.doc.room_name(room)}',
                                lambda doc: doc.keep_states(rid, spec))
        self.s.undo.push(cmd)
        self.state_idx = 0
        self._show()
        if cmd.result is not None:
            self._say_status('Kept states — ' + RS.describe(cmd.result))

    def _new_room(self):
        dlg = NewRoomDialog(self.s.renderer, self)
        if dlg.exec() != QDialog.Accepted:
            return
        name = dlg.name.currentText().strip() or 'New room'
        src = dlg.src.currentData()
        blank = dlg.blank.isChecked()
        theme = dlg.theme.currentData()
        rend = self.s.renderer
        cmd = C.SnapshotCommand(self.s, f'New room {name}',
                                lambda doc: doc.new_room(name, src, rend, blank_tileset=blank,
                                                         gate_theme=theme))
        self.s.undo.push(cmd)
        self.vanilla_mid = None
        self.room_id = cmd.result
        self.key, self.state_idx = 0, 0
        self._fill_rooms(keep=cmd.result)

    def _copy_room(self):
        room = self.current_room()
        if room is None:
            return
        name, ok = QInputDialog.getText(self, 'Copy room', 'Name for the copy:',
                                        text=self.s.doc.unique_room_name(
                                            f'{self.s.doc.room_name(room)} 2'))
        if not ok or not name.strip():
            return
        if self.s.doc.room_name_taken(name):     # S143: names are unique
            QMessageBox.warning(self, 'Copy room', f'Another room is already called '
                                f'"{name.strip()}". Try "{self.s.doc.unique_room_name(name)}".')
            return
        rid = self.room_id
        cmd = C.SnapshotCommand(self.s, f'Copy room {name}',
                                lambda doc: doc.copy_room(rid, name.strip()))
        self.s.undo.push(cmd)
        self.room_id = cmd.result
        self.key, self.state_idx = 0, 0
        self._fill_rooms(keep=cmd.result)
        # S142 (ARC CAP4a): the copy has its own scripts / texts / doors; its
        # doors start unconnected (a door link is two-way)
        cp = self.s.doc.room(cmd.result) if cmd.result else None
        if cp is not None:
            loose = {e['door'] for s in (cp.get('screens') or {}).values()
                     for st in (s.get('states') or [s]) for e in st.get('exits') or []
                     if e.get('door') and 'dest' not in e}
            self.status_line.setText(
                f'Copied — the copy has its own scripts and texts (editing it never changes '
                f'the original)' + (f'; its {len(loose)} door(s) are not connected yet.'
                                    if loose else '.'))

    def _rename_room(self):
        room = self.current_room()
        if room is None:
            return
        name, ok = QInputDialog.getText(self, 'Rename room', 'Name:',
                                        text=self.s.doc.room_name(room))
        if ok and name.strip():
            self._rename_to(name.strip())

    def _rename_to(self, name):
        room = self.current_room()
        if room is None or name == self.s.doc.room_name(room):
            return
        rid = self.room_id
        if self.s.doc.room_name_taken(name, exclude=rid):     # S143: names are unique
            QMessageBox.warning(self, 'Rename room', f'Another room is already called '
                                f'"{name.strip()}". Try '
                                f'"{self.s.doc.unique_room_name(name, exclude=rid)}".')
            self.inspector.r_name.setText(self.s.doc.room_name(room))
            return
        self.s.undo.push(C.SnapshotCommand(self.s, f'Rename room to {name}',
                                           lambda doc: doc.rename_room(rid, name)))

    def _delete_room(self):
        room = self.current_room()
        if room is None:
            return
        if QMessageBox.question(
                self, 'Delete room',
                f'Delete "{PN.Places.of(self.s.doc).room_label(room)}"? '
                'Layouts only it used are removed too. Undo restores everything.') != QMessageBox.Yes:
            return
        rid = self.room_id
        self.room_id = None
        self.s.undo.push(C.SnapshotCommand(self.s, f'Delete room {self.s.doc.room_name(room)}',
                                           lambda doc: doc.delete_room(rid)))

    # ---------------------------------------------------------- metatiles
    # --------------------------------------------- entrance redirects (S94b)
    def _add_redirect(self, preset=None):
        room = self.current_room()
        if room is None or room.get('placeholder'):
            return
        dlg = RedirectDialog(self.s, room['id'], self, preset=preset)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        self._add_redirect_entry(v['source_mid'], v['screen'], v['x'], v['y'],
                                 v['dest_screen'], v['spawn_x'], v['spawn_y'])

    def _add_redirect_entry(self, src_mid, screen, x, y, dest_screen, sx, sy):
        rid = self.room_id
        name = PN.vanilla_name(src_mid)
        self.s.undo.push(C.SnapshotCommand(
            self.s, f'Route {name} door ({x},{y}) → {self.s.doc.room_name(self.s.doc.room(rid))}',
            lambda doc: doc.add_redirect(src_mid, screen, x, y, rid, dest_screen, sx, sy,
                                         comment=f'{name} screen {screen} door ({x},{y}) -> {rid}')))

    def _remove_redirect(self, index):
        rd = self.s.doc.redirects()[index]
        self.s.undo.push(C.SnapshotCommand(
            self.s, f"Remove entrance {PN.vanilla_name(val(rd['mapID']))} ({rd['x']},{rd['y']})",
            lambda doc: doc.remove_redirect(index)))

    def _portal_to_gate(self, preset):
        """S117 (NG2): a vanilla gate portal enters another gate (an entrance
        redirect with dest gate:N); its swirl follows that gate's cleared flag."""
        from PySide6.QtWidgets import QInputDialog
        gates = self.s.doc.all_gates()
        gates = [g for g in gates if g.get('new')] + [g for g in gates if not g.get('new')]
        items = [f"{g['id']:2d}  {g['name']}" + ('  (new)' if g.get('new') else '')
                 for g in gates]
        mid, scr, x, y = preset['mapID'], preset['screen'], preset['x'], preset['y']
        name = self.s.renderer.vanilla_name(mid)
        mine = [i for i, rd in self.s.doc.portal_redirects()
                if (val(rd['mapID']), val(rd['screen']), val(rd['x']), val(rd['y']))
                == (mid, scr, x, y)]
        undo_item = '(back to the gate the game gives it)'
        if mine:
            items = [undo_item] + items
        it, okd = QInputDialog.getItem(self, 'Lead this portal to a gate',
                                       'Walking onto this portal enters gate:', items, 0, False)
        if not okd:
            return
        if it == undo_item:
            idx = mine[0]
            self.s.undo.push(C.SnapshotCommand(
                self.s, f'{name} portal ({x},{y}) back to its own gate',
                lambda doc: doc.remove_redirect(idx)))
            self._show()
            return
        gid = gates[items.index(it) - (1 if mine else 0)]['id']
        self.s.undo.push(C.SnapshotCommand(
            self.s, f'{name} portal ({x},{y}) → gate {gid}',
            lambda doc: doc.add_portal_redirect(
                mid, scr, x, y, gid,
                comment=f'{name} screen {scr} portal ({x},{y}) -> gate {gid}')))
        self._show()
        self.status_line.setText(f'{name} portal ({x},{y}) now enters '
                                 f'{self.s.doc.gate_name(gid)}; its swirl spins until that '
                                 'gate is cleared. (Entrances list: Remove puts it back.)')

    def _route_door(self, preset):
        """From the vanilla view: pick WHICH custom room this door should
        lead to, then open the dialog pre-filled with the door."""
        rooms = [r for r in self.s.doc.rooms if not r.get('placeholder')]
        if not rooms:
            QMessageBox.information(self, 'No custom rooms',
                                    'Clone or create a custom room first, then route this door to it.')
            return
        rid = ask_place(self, 'Route this door', 'Your room the door should lead to:',
                        PN.Places.of(self.s.doc).room_entries('id'))
        if rid is None:
            return
        room = self.s.doc.room(rid)
        self.vanilla_mid = None
        self.room_id = room['id']
        self.key = self.s.doc.screen_keys(room)[0]
        self.state_idx = 0
        self._fill_rooms(keep=room['id'])
        self._add_redirect(preset)

    def _edit_metatile(self, seed):
        cv = self.canvas
        if cv.gfx is None:
            return
        dlg = MetatileEditor(self.s.renderer, cv.gfx.sheet, cv.pals, cv.gfx.threshold,
                             seed=seed, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        mt = dlg.result_metatile()
        room = self.current_room()
        if room is None:
            # vanilla view: just use it as the brush
            self._brush_selected(mt)
            return
        key = self.s.doc.tileset_key(room)
        self.s.undo.push(C.SnapshotCommand(
            self.s, f"New metatile {mt['name']}",
            lambda doc: doc.add_metatile(key, mt['name'], mt['tiles'], mt['pal'])))
        self._brush_selected(mt)

    def _remove_metatile(self, index):
        room = self.current_room()
        if room is None:
            return
        key = self.s.doc.tileset_key(room)
        self.s.undo.push(C.SnapshotCommand(self.s, 'Delete metatile',
                                           lambda doc: doc.remove_metatile(key, index)))

    # --------------------------------------------------------- walkability
    def _flip_walk(self, cx, cy):
        cv = self.canvas
        if cv.is_vanilla():
            self._clone_vanilla()
            return
        if not cv.is_editable():
            self._localize_prompt()
            return
        room = self.current_room()
        rec = room.get('record') or {}
        if 'tileset' not in rec:
            if QMessageBox.question(
                    self, 'Copy tileset into project',
                    'Walkability is a property of the TILESET (tile index < collision '
                    'threshold = wall). Flipping a cell needs a twin of its bottom-right '
                    'subtile on the other side of the threshold, which means editing the '
                    'tileset — so it must be copied into your project first (bank $67).\n\n'
                    'Copy this room\'s vanilla tileset into the project now?') != QMessageBox.Yes:
                return
        want = not cv.cell_walkable(cx, cy)
        rid, lid, sheet = self.room_id, cv.lid, cv.gfx.sheet
        shift = [False]

        def op(doc):
            r = doc.room(rid)
            tid = doc.localize_tileset(r, sheet)
            return doc.set_cell_walkable(lid, tid, cx, cy, want, shift_ok=shift[0])
        # S98 r2 fix: SnapshotCommand CATCHES a failing op (S95: no trace
        # left) and stores it in .error — the old `except RuntimeError` here
        # never fired, so a refused flip (e.g. no free tileset slot for the
        # twin subtile) did nothing, silently. Say why.
        label = f'Make cell ({cx},{cy}) {"walkable" if want else "a wall"}'
        cmd = C.SnapshotCommand(self.s, label, op)
        self.s.undo.push(cmd)
        from editor2.core.document import ThresholdShiftNeeded
        if isinstance(cmd.error, ThresholdShiftNeeded):
            # S98 r2 (user: "make that an option"): ask before moving the split
            if QMessageBox.question(self, 'Walkable side is full', str(cmd.error)) \
                    == QMessageBox.Yes:
                shift[0] = True
                cmd = C.SnapshotCommand(self.s, label + ' (split moved down)', op)
                self.s.undo.push(cmd)
            else:
                cmd.error = None
        if cmd.error is not None:
            msg = str(cmd.error)
            others = self.s.doc.tileset_sharers(self.s.doc.room(rid))
            if others:
                msg += ('\n\nThis tileset is SHARED with: '
                        + ', '.join(self.s.doc.room_name(r) for r in others)
                        + ' — their tiles use slots too. Tileset tab → "Give this room its '
                          'own copy" stops sharing.')
            QMessageBox.warning(self, 'Cannot flip walkability', msg)
        self._show()

    # ---------------------------------------------------------- commands
    def _add_state(self, copy=True, own=False):
        room = self.current_room()
        if room is None:
            return
        grid = self.canvas.tiles if own else None
        n_before = len(self.s.doc.states(room, self.key))
        self.s.undo.push(C.AddState(self.s, self.room_id, self.key,
                                    copy_from=self.state_idx if copy else None,
                                    own_layout=own, renderer_grid=grid))
        self.state_idx = n_before
        self._show()

    def _remove_state(self):
        room = self.current_room()
        if room is None or len(self.s.doc.states(room, self.key)) <= 1:
            return
        if QMessageBox.question(self, 'Remove state',
                                f'Remove state {self.state_idx} of screen {self.key}? '
                                '(Undo restores it.)\n\nThe later states move down one and '
                                'scripts that switch to them are NOT renumbered — '
                                '"Keep states…" drops states AND renumbers the scripts and '
                                'state rules (S144).') != QMessageBox.Yes:
            return
        self.s.undo.push(C.RemoveState(self.s, self.room_id, self.key, self.state_idx))
        self.state_idx = max(0, self.state_idx - 1)
        self._show()

    def _localize_prompt(self):
        if QMessageBox.question(
                self, 'Layout is read-only',
                'This state renders a VANILLA layout (bank/entry reference). '
                'Copy it into the project as an editable layout?') == QMessageBox.Yes:
            self._localize()

    def _localize(self):
        room = self.current_room()
        if room is None:
            return
        ref = self.s.doc.state_layout_ref(room, self.key, self.state_idx)
        if not ref or 'id' in ref:
            return
        grid = self.s.renderer.vanilla_layout_grid(val(ref['bank']), val(ref['entry']))
        self.s.undo.push(C.LocalizeLayout(self.s, self.room_id, self.key, self.state_idx, grid))
        self._show()

    def _add_screen(self, key):
        room = self.current_room()
        if room is None:
            if self.vanilla_mid is not None:
                self._clone_vanilla()
            return
        thr = self.s.renderer.room_gfx(room).threshold
        grid = self.s.doc.blank_grid(min(thr, 127))
        attr = self.s.doc.blank_grid(0)
        # S95: the new screen shows the palette the author is looking at
        pal = None
        if str(self.key) in (room.get('screens') or {}):
            pal = self.s.doc.effective_palette(room, self.key, self.state_idx)
        cmd = C.AddScreen(self.s, self.room_id, key, grid, attr, palette=pal)
        self.s.undo.push(cmd)
        if getattr(cmd, 'filled', None):
            self._say_status('Also added blank screen(s) '
                             + ', '.join(str(k) for k, _l in cmd.filled)
                             + ' — a room has every screen inside its size (S149)')
        self.key, self.state_idx = key, 0
        self._show()

    def _remove_screen(self, key):
        room = self.current_room()
        if room is None:
            return
        if len(self.s.doc.screen_keys(room)) <= 1:
            QMessageBox.information(self, 'Remove screen', 'A room keeps at least one screen.')
            return
        holes = self.s.doc.holes_if_removed(room, key)
        if holes:
            QMessageBox.information(
                self, 'Remove screen',
                f'Screen {key} is inside the room: without it the room would have a hole '
                '(screen ' + ', '.join(str(k) for k in holes) + ') that shows stray tiles '
                'in the game. Remove the screens at the edge first, or paint this screen '
                'as a wall instead.')
            return
        if QMessageBox.question(self, 'Remove screen',
                                f'Remove screen {key}? (Undo restores it.)') != QMessageBox.Yes:
            return
        self.s.undo.push(C.RemoveScreen(self.s, self.room_id, key))
        self._show()

    # ------------------------------------------- S175: copy / paste a screen, shift objects
    def _copy_screen(self, key):
        """Copy the screen's visual layer (tiles + colours + palette + stamps) in the state
        shown — a snapshot (editor2/core/screen_tools.py)."""
        room = self.current_room()
        if room is None or self.vanilla_mid is not None:
            self.status_line.setText('Copy screen: open one of your rooms (a game room: Make '
                                     'editable first).')
            return
        key = int(key)
        st = self.state_idx if key == self.key else 0
        try:
            self._screen_clip = self.s.doc.screen_visual(room, key, st, self.s.renderer)
        except Exception as ex:                                  # noqa: BLE001
            QMessageBox.warning(self, 'Copy screen', str(ex))
            return
        nst = len(self.s.doc.states(room, key))
        label = f"screen {key}" + (f" (state {st})" if nst > 1 else '')
        self.minimap.can_paste = f"{self.s.doc.room_name(room)} {label}"
        self.btn_paste_screen.setEnabled(True)
        n = len(self._screen_clip['stamps'])
        self.status_line.setText(f'Copied {label}: its tiles, colours'
                                 + (f' and {n} stamp(s)' if n else '')
                                 + ' — right-click another screen of this room (or ⌘⇧V on it): '
                                 'Paste. The copy is kept as it is now.')

    def _paste_screen(self, key):
        room = self.current_room()
        clip = self._screen_clip
        if room is None or self.vanilla_mid is not None:
            self.status_line.setText('Paste screen: open one of your rooms.')
            return
        if clip is None:
            self.status_line.setText('Paste screen: Copy a screen first (right-click it on the '
                                     'mini-map, or ⌘⇧C).')
            return
        if clip['room'] != room['id']:
            QMessageBox.information(self, 'Paste screen',
                                    'A screen pastes only into another screen of the room it '
                                    'was copied from (for now).')
            return
        key = int(key)
        st = self.state_idx if key == self.key else 0
        rid = room['id']
        what = f"screen {clip['screen']}" + (f" state {clip['state']}" if clip['state'] else '')
        cmd = C.SnapshotCommand(self.s, f'Paste {what} over screen {key}',
                                lambda d: d.paste_screen_visual(d.room(rid), key, st, clip,
                                                                repo=REPO))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Paste screen', str(cmd.error))
            return
        self.s.renderer.invalidate()
        self.key, self.state_idx = key, st
        self._show()
        notes = [n for n in (cmd.result or []) if n]
        self.status_line.setText(f'Pasted {what} over screen {key}: tiles, colours'
                                 + (', stamps' if clip['stamps'] or any('stamps' in n for n in notes)
                                    else '')
                                 + ' — its objects, doors, triggers and scripts stayed.'
                                 + (' ' + '; '.join(notes) if notes else ''))

    def _shift_objects(self, key, dx, dy):
        room = self.current_room()
        if room is None or self.vanilla_mid is not None:
            self.status_line.setText('Shift objects: open one of your rooms.')
            return
        rid, key = room['id'], int(key)

        def op(d):
            from editor2.core import stamps as ST
            res = d.shift_screen_objects(d.room(rid), key, dx, dy)
            for j in res['stamps']:                       # the tiles under them changed
                ST.claim(d, REPO, rid, j)
            return res
        arrow = {(-1, 0): '◀', (1, 0): '▶', (0, -1): '▲', (0, 1): '▼'}.get((dx, dy), '')
        cmd = C.SnapshotCommand(self.s, f'Shift objects {arrow} (screen {key})', op)
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.information(self, 'Shift objects', str(cmd.error))
            return
        res = cmd.result or {}
        self.key = key
        self._show()
        moved = ', '.join(res.get('moved') or []) or 'nothing on this screen'
        self.status_line.setText(f'Shifted {arrow} on screen {key}: {moved}.'
                                 + (' ' + ' '.join(res.get('notes') or []) if res.get('notes')
                                    else ''))

    def _threshold_edited(self, v):
        room = self.current_room()
        if room is None or not room.get('record'):
            return
        self.s.undo.push(C.SetRoomField(self.s, self.room_id, ('record', 'collision_threshold'),
                                        f'0x{v:02X}', 'Set collision threshold'))
        self._show()

    def _vanilla_palette_words(self, mid):
        from editor2.app.rooms.palette_panel import to555
        from PySide6.QtGui import QColor
        pals = self.s.renderer.vanilla_palettes(mid)
        return [[to555(QColor(*c)) for c in row] for row in pals]

    def _animation_chosen(self, value):
        """S99 (P3.3e): which room's tile animation this room plays."""
        room = self.current_room()
        if room is None or room.get('animation') == value:
            return
        rid = room['id']
        cmd = C.SnapshotCommand(self.s, 'Set room animation',
                                lambda doc: doc.set_room_animation(rid, value))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Animated tiles', str(cmd.error))
        self._show()

    def _palette_chosen(self, pid):
        if self.room_id is None:
            return
        if isinstance(pid, tuple):            # ('vanilla', mid): copy into the project
            mid = pid[1]
            words = self._vanilla_palette_words(mid)
            rid = self.room_id
            name = self.s.renderer.vanilla_name(mid)

            def op(doc):
                new = doc.add_palette_from_words(f'pal_from_{mid:02X}', words,
                                                 f'copied from the game room {name}')
                doc.room(rid).setdefault('render', {})['palette'] = new
                return new
            self.s.undo.push(C.SnapshotCommand(self.s, f'Room palette from {name}', op))
        else:
            self.s.undo.push(C.SetRoomField(self.s, self.room_id, ('render', 'palette'), pid,
                                            'Set room palette'))
        self._show()

    # ------------------------------------------------ Draw tab (S132)
    def _draw_context(self):
        """(room, problem) — the Draw tab works on your rooms."""
        room = self.current_room()
        if room is None:
            return None, ('This is a game room (read-only) — Make editable to draw on its '
                          'tiles.')
        if self.canvas.gfx is None or self.canvas.tiles is None:
            return None, 'Nothing on the canvas.'
        return room, None

    def _draw_show(self):
        self.rail.show_page('tiles')
        self.picker_tabs.setCurrentWidget(self._draw_scroll)

    def _draw_open(self, mt, desc, walkable, selection_ok=False):
        from editor2.core import tile_draw as TD
        room, why = self._draw_context()
        self._draw_show()
        if room is None:
            self.status_line.setText('Draw: ' + why)
            return
        cv = self.canvas
        if mt.get('blank'):
            px = [[0] * 64 for _ in range(4)]
        else:
            px = TD.metatile_pixels(cv.gfx.sheet, mt, self.s.renderer.common_blocks())
        pals = [cv.pals[p] for p in TD.quarter_pals(mt)]
        rid, thr, own = room['id'], cv.gfx.threshold, bytes(cv.gfx.sheet[:2048])
        old = [list(q) for q in px]

        def reporter(new, walk, mt=dict(mt)):
            doc = self.s.doc
            rep = TD.report(doc, doc.room(rid), mt, old, new, thr, walk, own_sheet=own)
            tid = doc.tileset_key(doc.room(rid))
            if not rep['new']['ok'] and ':' not in str(tid):
                # S171 r5: saving parks the unplaced My metatiles when the sheet is full
                nw, n = PK.as_if_parked(doc, tid, lambda: TD.plan_new(
                    doc, doc.room(rid), mt, new, thr, walk, own_sheet=own))
                if nw['ok'] and n:
                    nw['parks'] = n
                    rep['new'] = nw
            return rep
        self.draw_tab.reporter = reporter
        # the cells selected when the drawing was loaded ("put it on the selected
        # cells" still works after an apply re-drew the canvas)
        sel = cv.selection()
        if sel is not None and cv.lid is not None:
            self._draw_cells = (self.room_id, self.key, self.state_idx, cv.lid, sel)
        # S171 r4: every row of the room is offered; each quarter starts in its own row
        self._draw_from = (self.room_id, self.key, self.state_idx)       # S171 r7
        self.draw_tab.load(mt, px, pals, desc, walkable=walkable, selection_ok=selection_ok,
                           rows=[list(cv.pals[r]) for r in range(len(cv.pals))],
                           qrow=list(TD.quarter_pals(mt)))
        self._draw_scope()                                               # S176

    def _draw_scope(self):
        """S176: the Draw tab's line over the rows — whose colours they are, which rows the
        stamps use."""
        from editor2.core import screen_palettes as SP
        from editor2.core import stamps as ST
        room = self.current_room()
        if room is None or not self.draw_tab.loaded():
            return
        doc = self.s.doc
        eff = doc.effective_palette(room, self.key, self.state_idx)
        if eff != SP.room_palette(room):
            text = f'screen {self.key}\'s own (only this screen)'
        elif len(doc.screen_keys(room)) > 1:
            text = f'the room\'s (every screen of {doc.room_name(room)} without its own)'
        else:
            text = 'the room\'s'
        notes = {}
        if eff:
            for r, names in ST.rows_report(doc, eff).items():
                notes[r] = 'also the stamps\' (' + ', '.join(names) + ')'
        self.draw_tab.set_scope(text, notes)

    def _draw_load_cell(self):
        cell = self.canvas.selected_cell
        if cell is None or self.canvas.tiles is None:
            self.status_line.setText('Draw: select a cell first (Select tool, click a cell).')
            return
        mt = self.canvas.cell_metatile(*cell)
        self._draw_open(mt, f'cell ({cell[0]},{cell[1]}) of screen {self.key}',
                        self.canvas.cell_walkable(*cell),
                        selection_ok=self.canvas.is_editable())

    def _draw_load_brush(self):
        mt = self.canvas.brush
        if mt is None:
            self.status_line.setText('Draw: pick a brush first (click a metatile).')
            return
        thr = self.canvas.gfx.threshold if self.canvas.gfx else 0
        self._draw_open(mt, f"the brush ({mt.get('name') or 'metatile'})",
                        (mt['tiles'][3] & 0xFF) >= thr, selection_ok=self.canvas.is_editable())

    def _draw_blank(self, pal):
        thr = self.canvas.gfx.threshold if self.canvas.gfx else 0
        self._draw_open({'tiles': [0, 0, 0, 0], 'pal': int(pal), 'blank': True,
                         'name': 'blank'}, f'a blank tile in colours {pal}', True,
                        selection_ok=self.canvas.is_editable())

    def _draw_everywhere(self, req):
        from editor2.core import tile_draw as TD
        room, why = self._draw_context()
        if room is None:
            QMessageBox.information(self, 'Draw', why)
            return
        rid, thr = room['id'], self.canvas.gfx.threshold
        own = bytes(self.canvas.gfx.sheet[:2048])
        cmd = C.SnapshotCommand(
            self.s, 'Draw: redraw tiles everywhere',
            lambda doc: TD.apply_everywhere(doc, rid, req['mt'], req['old'], req['new'], thr,
                                            own_sheet=own))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Draw', str(cmd.error))
            return
        self.status_line.setText('Draw: ' + str(cmd.result))
        self._show()
        mt = dict(req['mt'])
        self._draw_open(mt, 'redrawn tile', (mt['tiles'][3] & 0xFF) >= thr,
                        selection_ok=self.canvas.is_editable())

    def _draw_new(self, req):
        from editor2.core import tile_draw as TD
        room, why = self._draw_context()
        if room is None:
            QMessageBox.information(self, 'Draw', why)
            return
        place = req['place']
        if place == 'room' and req['mt'].get('blank'):
            place = None
        if place == 'selection':
            rect = self.canvas.selection()
            lid = self.canvas.lid
            kept = getattr(self, '_draw_cells', None)
            if (rect is None or lid is None) and kept and kept[:3] == (
                    self.room_id, self.key, self.state_idx):
                lid, rect = kept[3], kept[4]
            if rect is None or lid is None:
                QMessageBox.information(self, 'Draw', 'Select the cells to put it on first '
                                        '(Select tool: click a cell or drag over several).')
                return
            c0, r0, c1, r1 = rect
            place = [(lid, cx, cy) for cy in range(r0, r1 + 1) for cx in range(c0, c1 + 1)]
        rid, thr = room['id'], self.canvas.gfx.threshold
        own = bytes(self.canvas.gfx.sheet[:2048])
        mt = {k: v for k, v in req['mt'].items() if k != 'blank'}
        rows = [list(self.canvas.pals[i]) for i in range(4)]
        cmd = C.SnapshotCommand(              # S171 r5: a full sheet parks unplaced ones
            self.s, f"Draw: new metatile '{req['name']}'",
            lambda doc: PK.evicting(doc, rid, rows, lambda: TD.apply_new(
                doc, rid, mt, req['new'], thr, req['walkable'], own_sheet=own, pal=req['pal'],
                name=req['name'], place=place), thr))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Draw', str(cmd.error))
            return
        new, msg = cmd.result
        self.status_line.setText('Draw: ' + msg)
        self._show()
        self._brush_selected(new)
        self._draw_open(new, f"new metatile '{new['name']}'", req['walkable'],
                        selection_ok=self.canvas.is_editable())

    def _borrow_palette(self, _checked=False, preset=None):
        """S132: Palettes page → Borrow palette… (palette_borrow_dialog)."""
        from editor2.app.rooms.palette_borrow_dialog import BorrowPaletteDialog
        from editor2.core import palette_borrow as PB
        room = self.current_room()
        if room is None:
            if self.vanilla_mid is not None:
                self._edit_requested()
            return
        if self.canvas.tiles is None or self.canvas.gfx is None:
            return
        dlg = BorrowPaletteDialog(self.s, room, self.key, self.state_idx, self.canvas, self)
        self._borrow_dlg = dlg                    # tests drive it
        if preset:
            dlg.select_source(*preset)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        rid, key, st = room['id'], self.key, self.state_idx
        cmd = C.SnapshotCommand(self.s, 'Borrow palette',
                                lambda doc: PB.apply_borrow(doc, rid, key, st, **v))
        self.s.undo.push(cmd)
        if cmd.error is not None:
            QMessageBox.warning(self, 'Borrow palette', str(cmd.error))
        else:
            self.status_line.setText('Borrowed: ' + (cmd.result[1] if cmd.result else ''))
        self._show()

    def _screen_music_chosen(self, value):
        """S175 (ROADMAP P3.3o): this screen's own song — one undo step."""
        room = self.current_room()
        if room is None or self.vanilla_mid is not None:
            return
        rid, key = self.room_id, self.key
        from editor2.app.song_pick import LIB, resolve_value
        # S175r3: a DWM2 / MIDI library song is added to the project's songs and
        # assigned in the same undo step
        added = isinstance(value, str) and value.startswith(LIB)

        def op(doc):
            doc.set_screen_music(doc.room(rid), key, resolve_value(doc, value))
        self.s.undo.push(C.SnapshotCommand(
            self.s, f'Screen {key} music' + (' (adds the song)' if added else ''), op))
        shown = self.s.doc.screen_music(self.s.doc.room(rid), key) if value else None
        self.status_line.setText(
            f'Screen {key}: ' + (f'its own song {shown}' if value else "the room's song")
            + (' (added to your songs — the Music tab lists it)' if added else '')
            + ' — walking onto it from another screen of the room switches the music only '
            'when the song is different.')

    def _state_palette_chosen(self, pid):
        room = self.current_room()
        if room is None:
            return
        rid, key, st = self.room_id, self.key, self.state_idx
        if isinstance(pid, tuple):
            mid = pid[1]
            words = self._vanilla_palette_words(mid)
            name = self.s.renderer.vanilla_name(mid)

            def op(doc):
                new = doc.add_palette_from_words(f'pal_from_{mid:02X}', words,
                                                 f'copied from the game room {name}')
                doc.set_state_palette(doc.room(rid), key, st, new)
                return new
            label = f'Screen {key} palette from {name}'
        else:
            def op(doc):
                return doc.set_state_palette(doc.room(rid), key, st, pid)
            label = f'Screen {key} state {st} palette'
        self.s.undo.push(C.SnapshotCommand(self.s, label, op))
        self._show()

    # ------------------------------------------------------------ exits (S95)
    def _add_exit(self, cell):
        """S98: 'One-way teleport here…' (the rare object; doors are the
        two-way default). Arrives exactly on the chosen cell."""
        room = self.current_room()
        if room is None:
            return
        dlg = DoorDialog(self.s, room['id'], self.key, self.state_idx, cell, self, teleport=True)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.teleport_values()
        rid, key, st = self.room_id, self.key, self.state_idx
        cmd = self._door_op(f"One-way teleport ({v['x']},{v['y']}) → {v['dest']}",
                            lambda doc: doc.add_teleport(doc.room(rid), key, st, **v))
        if cmd is not None:
            self._show()
            self._select_exit_at(cell)

    def _remove_exit(self, index):
        room = self.current_room()
        if room is None:
            return
        rid, key, st = self.room_id, self.key, self.state_idx
        self.s.undo.push(C.SnapshotCommand(
            self.s, f'Delete exit #{index}',
            lambda doc: doc.remove_exit(doc.room(rid), key, st, index)))
        self._show()

    def _palette_make_editable(self, slot, idx):
        """Double-click on a borrowed (vanilla) palette colour."""
        if self.vanilla_mid is not None:
            if QMessageBox.question(
                    self, 'Vanilla palette',
                    'This is a vanilla room (read-only). Clone it into your project '
                    'to edit its colours?') == QMessageBox.Yes:
                self._clone_vanilla()
            return
        room = self.current_room()
        if room is None:
            return
        if QMessageBox.question(
                self, 'Borrowed palette',
                'This room still borrows its vanilla palette. Copy the palette into '
                'your project so you can edit its colours?\n\n(The room then owns a '
                'palette item; the vanilla original is untouched.)') != QMessageBox.Yes:
            return
        pals = self.s.renderer.room_palettes(room, self.key, self.state_idx)
        from editor2.app.rooms.palette_panel import to555
        from PySide6.QtGui import QColor
        words = [[to555(QColor(*c)) for c in row] for row in pals]
        key, st = self.key, self.state_idx
        cmd = C.SnapshotCommand(
            self.s, 'Make palette editable',
            lambda doc: doc.localize_palette(doc.room(room['id']), key, st, words))
        self.s.undo.push(cmd)
        self._show()
        self.palettes.edit_color(slot, idx)

    def _color_edited(self, pid, slot, idx, rgb):
        self.s.undo.push(C.SetPaletteColor(self.s, pid, slot, idx, rgb))
        self._show()

    def current_screen_image(self):
        return self.canvas.screenshot()
