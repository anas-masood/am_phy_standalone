"""Two light tables for the ConcatenateDays plugin, and the colours of a linked row.

CandidateView      the clusters of set 1 that could be the cluster selected in phy (set 2), best first.
CandidateListView  the fixed candidates (the good units of set 1), with what is confirmed and what is left.

They are plain Qt tables, not web pages like phy's cluster view: a few rows, filled from what the match already
holds in memory, with no page to load. They never take the keyboard focus, so every key of phy keeps working
after a click in them. The rows are filled by the plugin (ConcatenateDays.py); nothing here reads a file.
"""
import logging
import time

logger = logging.getLogger('phy')

# a confirmed link, and a link to confirm again (the linked cluster was merged or split away): the same two
# colours in these tables and in the rows of phy's cluster view and similarity view
LINKED_HEX = '#4FA3FF'
STALE_HEX = '#9CC9FF'

# text colour of a row by its state, as (r, g, b)
COLORS = {
    'good': (134, 209, 109),       # phy's green of a good cluster (#86D16D)
    'noise': (119, 119, 119),      # phy's grey of a noise cluster (#777)
    'plain': (255, 255, 255),
    'linked': (79, 163, 255),      # LINKED_HEX
    'stale': (156, 201, 255),      # STALE_HEX
}
# background of the marked row (the candidate drawn in white / the fixed candidate the list is on): the grey of a
# selected row in phy's own tables (#444)
CURRENT_BG = (68, 68, 68)
FONT_PT = 8
# smallest height of the table part, in pixels: its header and one row
MIN_TABLE_PX = 40

# The columns of the two tables in the order shown. The plugin gives one value per column, in this order
# (ConcatenateDays.candidate_table and fixed_table). In the list the link and the best match come before depth and
# spike count, so they stay in sight when the dock is narrow.
# The last column takes the width that is left (see _LightTable): it is the note written from set 2 on the unit of
# set 1 (match_comment), after the comment written in set 1 itself.
CANDIDATE_COLUMNS = ('id', 'sc', 'kind', 'q', 'link', 'n_spikes', 'depth', 'w', 'p', 'a', 'comment',
                     'match_comment')
LIST_COLUMNS = ('id', 'kind', 'q', 'link', 'best', 'sc', 'n', 'depth', 'n_spikes', 'comment',
                'match_comment')

# marks the rules below in a page, so that they are added once per table
ROW_STYLE_MARK = '/* ConcatenateDays: rows with a link */'


def row_style(attr):
    """The two rules for a table page of phy: a row whose attribute data-<attr> is 'confirmed' is blue, 'again'
    pale blue and italic. `#table tr[...]` outranks phy's own rule for a good cluster (`table tr[data-group]`),
    so blue wins over green."""
    return '''
%s
#table tr[data-%s='confirmed'] { color: %s; }
#table tr[data-%s='again'] { color: %s; font-style: italic; }
''' % (ROW_STYLE_MARK, attr, LINKED_HEX, attr, STALE_HEX)


# Every part of the widget is painted black, as in phy's own tables: the table, its header strip (also where no
# column is: Qt paints that part with the light colour of the system otherwise, the white block seen on
# 2026-12-09), the corner and the scroll bars.
_STYLE = '''
QWidget { background-color: black; }
QTableWidget { background-color: black; color: white; border: none; gridline-color: black; }
QHeaderView { background-color: black; border: none; }
QHeaderView::section { background-color: black; color: #bbbbbb; border: none; padding: 1px 4px; }
QTableCornerButton::section { background-color: black; }
QAbstractScrollArea::corner { background-color: black; }
QLabel { background-color: black; color: #dddddd; padding: 1px 4px; }
QScrollBar:vertical { background-color: black; width: 10px; margin: 0px; border: none; }
QScrollBar:horizontal { background-color: black; height: 10px; margin: 0px; border: none; }
QScrollBar::handle:vertical { background-color: #53575e; min-height: 20px; border-radius: 3px; }
QScrollBar::handle:horizontal { background-color: #53575e; min-width: 20px; border-radius: 3px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background-color: black; }
'''


def make_table_classes():
    """Build the two view classes on demand: Qt is imported only when the plugin is active."""
    from PyQt5 import QtCore, QtGui, QtWidgets
    Qt = QtCore.Qt

    class _Table(QtWidgets.QTableWidget):
        """A table that tells its owner when its visible width changed (the dock was resized, a scroll bar came or
        went)."""
        on_resized = None

        def resizeEvent(self, e):
            super(_Table, self).resizeEvent(e)
            if self.on_resized is not None:
                self.on_resized()

    class _LightTable(QtWidgets.QWidget):
        """A line of text on top of a table. Rows are given as lists of cell values; the first cell is the id."""
        columns = ()
        _default_position = 'left'

        def __init__(self, matcher=None, on_pick=None):
            super(_LightTable, self).__init__()
            self.matcher = matcher
            # called with the id of the row that was clicked
            self.on_pick = on_pick
            # set by the plugin when the dock is closed: a closed table is no longer filled
            self._closed = False
            # what is shown now, for the plugin and for tests: ids, cell texts and states of the rows, marked id
            self.row_ids = []
            self.row_texts = []
            self.row_states = []
            self.current_id = None
            self.text = ''
            # seconds each fill took (the last 200), to check the cost of a selection
            self.times = []
            self.setFocusPolicy(Qt.NoFocus)
            self.setStyleSheet(_STYLE)
            lay = QtWidgets.QVBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            self.label = QtWidgets.QLabel('')
            self.label.setFocusPolicy(Qt.NoFocus)
            # the width the text of the last column asks for, measured at each fill
            self._want_last = 0
            self.table = _Table(0, len(self.columns))
            t = self.table
            t.on_resized = self._fit_last
            # no keyboard focus: the arrows, b, g, k ... stay phy's own keys after a click here
            t.setFocusPolicy(Qt.NoFocus)
            t.setHorizontalHeaderLabels(list(self.columns))
            t.verticalHeader().setVisible(False)
            t.verticalHeader().setDefaultSectionSize(17)
            # Qt's own minimum for a table is about 75 px high: in a small window that took the height from phy's
            # cluster view and similarity view above. The header and one row are enough as a minimum.
            t.setMinimumHeight(MIN_TABLE_PX)
            hh = t.horizontalHeader()
            hh.setHighlightSections(False)
            # The last column takes the width that is left, like the tables of phy, which fill their dock, and
            # never less than its text: see _fit_last. (Qt's own modes do one or the other: Stretch cuts a text
            # that is wider than the room left and gives no scroll bar; setStretchLastSection is only applied
            # again when the dock is resized, so after a refill the column shrank to its text and uncovered the
            # header strip.)
            hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
            # the marked row is drawn with its background, so the colour of its text stays readable
            t.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
            t.setShowGrid(False)
            t.setWordWrap(False)
            f = t.font()
            f.setPointSize(FONT_PT)
            t.setFont(f)
            self.label.setFont(f)
            t.cellClicked.connect(self._clicked)
            lay.addWidget(self.label)
            lay.addWidget(t)

        def attach(self, gui):
            """Called by phy when the view is made from View > New view or restored at the start."""
            gui.add_view(self, position=self._default_position)

        def _clicked(self, row, col):
            try:
                if self.on_pick is not None and 0 <= row < len(self.row_ids):
                    self.on_pick(self.row_ids[row])
            except Exception:
                logger.warning('%s: the click could not be handled.', self.__class__.__name__, exc_info=True)

        def fill(self, text, rows, states, current_id=None):
            """text: the line on top. rows: one list of cell values per row, the id first. states: one key of
            COLORS per row. current_id: the row drawn with the lighter background."""
            t0 = time.perf_counter()
            t = self.table
            self.text = text
            self.label.setText(text)
            self.row_ids = [int(r[0]) for r in rows]
            self.row_texts = [['' if v is None else str(v) for v in r] for r in rows]
            self.row_states = list(states)
            if t.rowCount() != len(rows):
                t.setRowCount(len(rows))
            for i, cells in enumerate(self.row_texts):
                brush = QtGui.QBrush(QtGui.QColor(*COLORS.get(self.row_states[i], COLORS['plain'])))
                for j, v in enumerate(cells):
                    item = t.item(i, j)
                    if item is None:
                        item = QtWidgets.QTableWidgetItem()
                        t.setItem(i, j, item)
                    item.setText(v)
                    item.setForeground(brush)
            self.set_current(current_id)
            # every column as wide as its text; the last one also takes the width that is left
            for j in range(t.columnCount() - 1):
                t.resizeColumnToContents(j)
            last = t.columnCount() - 1
            self._want_last = max(t.sizeHintForColumn(last), t.horizontalHeader().sectionSizeHint(last))
            self._fit_last()
            self.times.append(time.perf_counter() - t0)
            del self.times[:-200]

        def _fit_last(self):
            """The last column: as wide as the room the other columns leave, and at least as wide as its text (the
            table then scrolls sideways). Run at each fill and when the visible width changes. It never raises:
            it is called from inside Qt."""
            try:
                t = self.table
                hh = t.horizontalHeader()
                last = t.columnCount() - 1
                room = t.viewport().width() - hh.sectionPosition(last)
                width = max(self._want_last, room, hh.minimumSectionSize())
                if hh.sectionSize(last) != width:
                    hh.resizeSection(last, width)
            except Exception:
                logger.debug('%s: the last column could not be sized.', self.__class__.__name__, exc_info=True)

        def set_current(self, current_id):
            """Mark one row (None: no row) and scroll to it."""
            t = self.table
            self.current_id = None if current_id is None else int(current_id)
            on = QtGui.QBrush(QtGui.QColor(*CURRENT_BG))
            off = QtGui.QBrush(QtGui.QColor(0, 0, 0))
            for i, rid in enumerate(self.row_ids):
                brush = on if rid == self.current_id else off
                for j in range(t.columnCount()):
                    item = t.item(i, j)
                    if item is not None:
                        item.setBackground(brush)
            if self.current_id in self.row_ids:
                item = t.item(self.row_ids.index(self.current_id), 0)
                if item is not None:
                    # up or down to the row only: the sideways position is his (a long match comment he is
                    # reading would go out of sight at every fill)
                    bar = t.horizontalScrollBar()
                    x = bar.value()
                    t.scrollToItem(item)
                    bar.setValue(x)

    class CandidateView(_LightTable):
        """The clusters of set 1 that could be the cluster selected in phy, best first. The marked row is the
        one drawn in white in the waveform view. A click on a row, or ctrl+shift+down / up, moves the mark."""
        columns = CANDIDATE_COLUMNS

    class CandidateListView(_LightTable):
        """The fixed candidates: the good units of set 1, one per row, blue once a match of set 2 is confirmed.
        A click on a row selects its match in phy."""
        columns = LIST_COLUMNS

    return CandidateView, CandidateListView
