"""The product tree in the panel (November 2026): the project's cabinets and their parts, by kind, in the workshop's
words (``services.product_tree``). A click on a part opens "This part" and selects it in 3D; a click on a cabinet
selects the cabinet; a part picked in 3D is shown here too."""
from typing import Any

from mobilya.i18n import tr
from mobilya.services.product_tree import TreeNode, find
from mobilya.ui.qt import QAbstractItemView, QHeaderView, Qt, QTreeWidget, QTreeWidgetItem, Signal

NODE = Qt.ItemDataRole.UserRole


class ProductTreeView(QTreeWidget):
    part_picked = Signal(str, list)        # cabinet name, roles
    cabinet_picked = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("productTree")
        self.setColumnCount(2)
        self.setHeaderLabels([tr("Part"), tr("Size · material")])
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.header().setStretchLastSection(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setUniformRowHeights(True)
        self.setToolTip(tr("Every cabinet of the project and its parts. Click a part to open \"This part\" and see it "
                           "in 3D; click a cabinet to select it."))
        self.root: TreeNode | None = None
        self._items: dict[tuple[str, tuple[str, ...]], QTreeWidgetItem] = {}
        self.itemClicked.connect(self._clicked)

    # ------------------------------------------------------------------ filling
    def set_tree(self, root: TreeNode) -> None:
        """Draw the tree again; what was open stays open (by the rows' titles along their path)."""
        opened = self._opened()
        first = self.root is None
        self.root = root
        self._items.clear()
        self.blockSignals(True)
        self.clear()
        for cabinet in root.children:
            self.addTopLevelItem(self._item(cabinet, (), opened))
        if first:                          # the first time: each cabinet open on its kinds
            for index in range(self.topLevelItemCount()):
                self.topLevelItem(index).setExpanded(True)
        self.blockSignals(False)

    def _item(self, node: TreeNode, path: tuple[str, ...], opened: set[tuple[str, ...]]) -> QTreeWidgetItem:
        item = QTreeWidgetItem([node.title, node.detail])
        item.setData(0, NODE, node)
        item.setToolTip(0, node.title)
        item.setToolTip(1, node.detail)
        if node.kind == "cabinet":
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
        here = path + (node.owner, node.title)
        for child in node.children:
            item.addChild(self._item(child, here, opened))
        if here in opened:
            item.setExpanded(True)
        if node.kind == "cabinet" or node.roles:
            self._items[(node.owner, node.roles if node.kind != "cabinet" else ())] = item
        return item

    def _opened(self) -> set[tuple[str, ...]]:
        found: set[tuple[str, ...]] = set()

        def walk(item: QTreeWidgetItem, path: tuple[str, ...]) -> None:
            node = item.data(0, NODE)
            here = path + (node.owner, node.title)
            if item.isExpanded():
                found.add(here)
            for index in range(item.childCount()):
                walk(item.child(index), here)

        for index in range(self.topLevelItemCount()):
            walk(self.topLevelItem(index), ())
        return found

    # ------------------------------------------------------------------ the 3D view and the panel
    def mark(self, owner: str, roles: tuple[str, ...] | list[str] = ()) -> bool:
        """Show a cabinet or a part chosen elsewhere (3D pick, cabinet list) as the selected row, opened to it."""
        if self.root is None:
            return False
        node = find(self.root, owner, tuple(roles)) if roles else None
        item = self._items.get((owner, tuple(roles))) if node is not None else None
        if item is None:
            item = self._items.get((owner, ()))
        if item is None:
            return False
        self.blockSignals(True)
        parent = item.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        self.setCurrentItem(item)
        self.scrollToItem(item)
        self.blockSignals(False)
        return True

    def node_of(self, item: QTreeWidgetItem) -> TreeNode:
        return item.data(0, NODE)

    def _clicked(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        node: Any = item.data(0, NODE)
        if node is None:
            return
        if node.kind == "cabinet":
            self.cabinet_picked.emit(node.owner)
        elif node.roles:
            self.part_picked.emit(node.owner, list(node.roles))
        else:                               # a heading opens or closes
            item.setExpanded(not item.isExpanded())
