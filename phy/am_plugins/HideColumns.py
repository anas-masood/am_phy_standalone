"""
Hide and show columns of the cluster view and the similarity view while phy runs

MEAColumns removes columns when phy starts. This plugin hides them live.
A hidden column is one CSS rule in the page of each table; nothing runs
when a cluster is selected, merged or split. The data of a hidden column
stay in the table, so sorting, filtering and the saved `cluster_info.tsv`
are the same as with the column shown.

How to use it:

Menu button of the cluster view (or of the similarity view) > Columns.
A ticked column is shown. The menu stays open while columns are ticked,
so several can be changed in one go. `Show all columns` is at the bottom.

Snippets: `:col depth` hides or shows one column, `:col depth ch sh`
several, `:colall` shows all.

The column `id` always stays: it carries the colour of a selected cluster.

Configuration:

The names of the hidden columns are kept in the phy configuration
directory, usually {HOME}/.phy/plugin_hidecolumns.json. The file is
written when a column is hidden or shown; it does not exist before that.
Both tables share one list.
"""

import json
import logging
from pathlib import Path

from phy import IPlugin, connect
from phy.gui import Actions
from phy.gui.qt import QMenu
from phy.utils import phy_config_dir

logger = logging.getLogger('phy')

# id of the <style> element this plugin owns in each table page
STYLE_ID = 'am-hide-columns'

# `id` carries the colour of a selected cluster
ALWAYS_SHOWN = ('id',)

# Creates the <style> element on first use, then only replaces its text.
_JS = (
    '(function(css){'
    'var s=document.getElementById("' + STYLE_ID + '");'
    'if(!s){s=document.createElement("style");s.id="' + STYLE_ID + '";document.head.appendChild(s);}'
    's.textContent=css;'
    '})(%s);'
)


def css_for(hidden):
    """One rule per hidden column: its header cell and its body cells."""
    rules = []
    for name in sorted(hidden):
        # the table script writes <th data-sort="name"> and <td class="name">;
        # a quoted attribute value also holds for names that are not valid CSS identifiers
        q = json.dumps(name, ensure_ascii=False)
        rules.append('#table th[data-sort=%s], #table td[class=%s] {display: none;}' % (q, q))
    return '\n'.join(rules)


def flatten(args):
    """Snippet arguments as a flat list of names (phy turns `a,b` into a list and digits into numbers)."""
    out = []
    for a in args:
        if isinstance(a, (list, tuple)):
            out.extend(str(x) for x in a)
        else:
            out.append(str(a))
    return out


class StayOpenMenu(QMenu):
    """A menu that stays open when a tick box is clicked, so several columns change in one go."""

    def mouseReleaseEvent(self, e):
        a = self.activeAction()
        if a is not None and a.isCheckable() and a.isEnabled():
            # tick or untick without closing the menu
            a.trigger()
            return
        super(StayOpenMenu, self).mouseReleaseEvent(e)


class HideColumns(IPlugin):
    def __init__(self):
        self.path = Path(phy_config_dir()) / 'plugin_hidecolumns.json'
        self.hidden = set()
        # no file until a column is hidden: nothing to read and nothing created at start
        if self.path.exists():
            try:
                with open(self.path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self.hidden = set(str(c) for c in data.get('hidden', []))
            except Exception as e:
                logger.warning('HideColumns: could not read %s (%s). All columns are shown.', self.path, e)

    def save(self):
        try:
            with open(self.path, 'w', encoding='utf-8') as f:
                json.dump({'hidden': sorted(self.hidden)}, f, ensure_ascii=False, indent=4)
        except Exception as e:
            logger.warning('HideColumns: could not write %s (%s).', self.path, e)

    def attach_to_controller(self, controller):
        plugin = self
        # the menu is kept here so Python does not drop it while Qt still shows it
        keep = {}

        def tables():
            """The two tables, once phy has made them."""
            sup = getattr(controller, 'supervisor', None)
            out = []
            for name in ('cluster_view', 'similarity_view'):
                view = getattr(sup, name, None)
                if view is not None:
                    out.append(view)
            return out

        def columns():
            """Every column of the two tables in the order shown, without the ones that always stay."""
            out = []
            for view in tables():
                for c in (getattr(view, 'columns', None) or []):
                    if c not in out and c not in ALWAYS_SHOWN:
                        out.append(c)
            return out

        def apply(views=None):
            """Send the current rules to the tables: one small script per table."""
            js = _JS % json.dumps(css_for(plugin.hidden))
            for view in (tables() if views is None else views):
                view.eval_js(js)

        def tell(gui=None):
            gui = gui or keep.get('gui')
            if gui is None:
                return
            here = [c for c in columns() if c in plugin.hidden]
            gui.status_message = 'Hidden columns: ' + (', '.join(here) if here else 'none')

        def set_shown(name, shown):
            if shown:
                plugin.hidden.discard(name)
            else:
                plugin.hidden.add(name)
            apply()
            plugin.save()

        def toggle_columns(*names):
            """Hide or show columns by name, for instance `:col depth ch`."""
            known = columns()
            changed = False
            for name in flatten(names):
                if name not in known:
                    logger.warning('HideColumns: no column named `%s`.', name)
                    continue
                if name in plugin.hidden:
                    plugin.hidden.discard(name)
                else:
                    plugin.hidden.add(name)
                changed = True
            if changed:
                apply()
                plugin.save()
            tell()

        def show_all_columns():
            """Show every column again."""
            if plugin.hidden:
                # names of columns this data set does not have go too: `all` means all
                plugin.hidden.clear()
                apply()
                plugin.save()
            tell()

        @connect
        def on_ready(sender):
            # A table page was built or rebuilt (start, a new label column, ReorderColumns): the new
            # page has no rule yet. Other senders of `ready` are ignored.
            if not plugin.hidden:
                return
            for view in tables():
                if sender is view:
                    apply([view])

        @connect
        def on_gui_ready(sender, gui):
            if sender is not controller:
                return
            try:
                views = tables()
                if not views:
                    return
                keep['gui'] = gui
                menu = StayOpenMenu('Columns', gui)

                def fill():
                    menu.clear()
                    for name in columns():
                        a = menu.addAction(name)
                        a.setCheckable(True)
                        a.setChecked(name not in plugin.hidden)
                        a.triggered.connect(lambda checked, n=name: set_shown(n, checked))
                    menu.addSeparator()
                    a = menu.addAction('Show all columns')
                    a.triggered.connect(lambda checked=False: show_all_columns())

                # Filled again each time it opens: the columns can change while phy runs (a new label).
                menu.aboutToShow.connect(fill)
                # Filled once now as well, so the entry never points at an empty menu.
                fill()
                for view in views:
                    view.dock._menu.addMenu(menu)
                keep['menu'] = menu

                # No entry in the menu bar: the names start with `_`, so these two exist as snippets only.
                actions = Actions(gui, name='HideColumns')
                actions.add(toggle_columns, name='_toggle_columns', alias='col')
                actions.add(show_all_columns, name='_show_all_columns', alias='colall')
                keep['actions'] = actions
            except Exception as e:
                logger.warning('HideColumns: the Columns menu could not be made (%s).', e)
