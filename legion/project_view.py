"""Project-specific layout for the native Deposit GUI."""
import os
import sys
from pathlib import Path
from PySide6 import QtCore, QtGui, QtWidgets
from scan_gallery import PreviewService, ScanGallery
from deposit import Store
from deposit_gui.controller.controller import Controller
from deposit_gui.view import vmdiarea
from deposit_gui.view.vmdiarea_frames import query_frame
from deposit_gui.view.vmdiarea_frames.query_frame_elements import query_tab_table
from deposit_gui.dgui.dview import DView
from deposit_gui.view.vmdiarea_frames.query_frame_elements import query_tab_graph

INVENTORY = 'Scan inventory (9 columns)'
EXAMPLE = 'Graph - COHORS and CENTURIA'
FIELDS = ['File', 'Folder', 'Dataset', 'Path', 'Type', 'Pair', 'Note', 'Format', 'Link']
HEADERS = ['Filename', 'Folder', 'Dataset', 'Drive path', 'File type', 'Duplicate pair', 'Notes', 'Format', 'Drive link']
WEIGHTS = [15, 13, 10, 15, 10, 10, 13, 7, 7]

def is_inventory(query):
    return query.columns == [('Scan', f) for f in FIELDS]

class InventoryModel(query_tab_table.TableModel):
    def headerData(self, section, orientation, role):
        if (is_inventory(self._query) and orientation == QtCore.Qt.Horizontal
                and role == QtCore.Qt.DisplayRole and 0 <= section < len(HEADERS)):
            return HEADERS[section]
        return super().headerData(section, orientation, role)

    def data(self, index, role):
        if index.isValid() and index.column() == 8 and is_inventory(self._query) and role == QtCore.Qt.ForegroundRole:
            return QtGui.QColor('#193752')
        if role == QtCore.Qt.ToolTipRole and index.isValid() and is_inventory(self._query):
            value = self.get_query_item(index).value
            if hasattr(value, 'url'):
                return value.url
            return str(value) if value is not None else None
        return super().data(index, role)

class InventoryTable(query_frame.QueryTabTable):
    def __init__(self, frame):
        self.fit_columns = False
        super().__init__(frame)
        self.fit_columns = is_inventory(self._query)
        if self.fit_columns:
            header = self.horizontalHeader()
            header.setMinimumSectionSize(1)
            header.setStretchLastSection(False)
            header.setSectionResizeMode(QtWidgets.QHeaderView.Fixed)
            self.fit_width()

    def fit_width(self):
        width = self.viewport().width()
        previous = 0
        for i in range(len(WEIGHTS)):
            right = width * sum(WEIGHTS[:i + 1]) // 100
            self.horizontalHeader().resizeSection(i, right - previous)
            previous = right

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit_columns:
            self.fit_width()

class RelationshipView(query_tab_graph.DGraphView):
    def populate(self, nodes, edges, positions, progress=None):
        # The two scan branches share a folder and one release reuses the source content.
        if not positions and {node.node_id for node in nodes} == {6, 7, 8, 9, 11, 12, 14, 15}:
            positions.update({14: (160, 0), 8: (810, 0), 11: (465, 125),
                              6: (15, 170), 15: (240, 340), 7: (700, 180),
                              9: (1020, 170), 12: (700, 340)})
        super().populate(nodes=nodes, edges=edges, positions=positions, gap=40,
                         x_stretch=1.4, y_stretch=1.5, edge_font_size=10,
                         edge_arrow_size=5, progress=progress)


class ProjectFrame(query_frame.QueryFrame):
    def __init__(self, query, cmodel, cview):
        self.inventory = is_inventory(query)
        self.example = query.columns == [('Example', 'Caption')]
        super().__init__(query, cmodel, cview)
        if self.inventory or self.example:
            self.findChild(QtWidgets.QSplitter).setSizes([1000, 0])
        if self.inventory:
            self.tabs.setTabToolTip(2, 'Relationships of the selected scan. With no selection, shows two documented examples.')
        if self.example:
            QtCore.QTimer.singleShot(0, lambda: self.tabs.setCurrentIndex(2))

    def title(self):
        if self.inventory:
            return INVENTORY
        if self.example:
            return EXAMPLE
        return super().title()

    def get_data(self):
        if not self.inventory or self.tabs.currentIndex() != 2:
            return super().get_data()
        selected = self.tab_table.selectionModel().selectedIndexes()
        if not selected:
            examples = self._cmodel.get_class('Example').get_members(direct_only=True)
            return {x.id: {('Example', 'Caption'): x.get_descriptor('Caption')} for x in examples}
        active = self.tab_table.currentIndex()
        row = active.row() if active.isValid() else selected[0].row()
        scan = self.get_object(self.get_item(row, 0).obj_id_row)
        out = {scan.id: {('Scan', 'Filename'): scan.get_descriptor('File')}}
        for target, label in scan.get_relations():
            if label == 'is_in_folder':
                out[target.id] = {('Folder', 'Name'): target.get_descriptor('Folder')}
            elif label == 'is_source_for':
                out[target.id] = {('Release', 'Name'): target.get_descriptor('Name')}
            elif label == 'stores_content':
                out[target.id] = {('File', 'Content'): 'Source file content'}
                for identifier, relation in target.get_relations():
                    if relation == 'P1_is_identified_by':
                        out[identifier.id] = {('Identifier', 'ID'): identifier.get_descriptor('Identifier')}
        return out

    def populate_tab_images(self):
        if not self.inventory:
            return super().populate_tab_images()
        previews = QtWidgets.QApplication.instance().legion_previews
        if self.tab_table.model().rowCount():
            previews.open_source_folder(self)
        if isinstance(self.tab_images, ScanGallery):
            return
        placeholder = self.tab_images
        self.tab_images = ScanGallery(self, previews)
        with QtCore.QSignalBlocker(self.tabs):
            self.tabs.insertTab(1, self.tab_images, 'Images')
            self.tabs.removeTab(2)
            self.tabs.setCurrentIndex(1)
            self.tabs.setTabToolTip(1, 'Scan previews. Double-click a preview to open the original in Google Drive.')
        placeholder.deleteLater()

    def on_sorted(self):
        if not self.inventory:
            super().on_sorted()

    def populate_tab_graph(self):
        if self.inventory and isinstance(self.tab_graph, query_frame.QueryTabGraph):
            self.tab_graph._positions.clear()
            self.tab_graph.populate_graph()
        else:
            super().populate_tab_graph()
        if self.inventory or self.example:
            QtCore.QTimer.singleShot(0, self.tab_graph._graph_view.reset_zoom)

    def update_count(self):
        if self.inventory and self.tabs.currentIndex() == 2:
            self.footer.set_count(len(self.get_data()))
        else:
            super().update_count()

def project_title(self, name=None):
    self.setWindowTitle(f'{name} - Deposit' if name else 'LEGION - Deposit')

def main():
    os.environ['PATH'] = os.environ.get('PATH', '') + ':/Applications/Deposit.app/Contents/MacOS'
    app = QtWidgets.QApplication(sys.argv)
    app.legion_previews = PreviewService(app)
    app.setApplicationName('LEGION Deposit')
    app.setApplicationDisplayName('LEGION Deposit')
    query_tab_graph.DGraphView = RelationshipView
    query_tab_table.TableModel = InventoryModel
    query_frame.QueryTabTable = InventoryTable
    vmdiarea.QueryFrame = ProjectFrame
    # Keep Qt's Cocoa application delegate when assigning window titles.
    DView.set_title = project_title
    if len(sys.argv) > 1:
        database = Path(sys.argv[1]).expanduser().resolve()
    else:
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            None, 'Open LEGION scan inventory', str(Path(__file__).parent),
            'Deposit database (*.json)')
        if not chosen:
            return 0
        database = Path(chosen)
    store = Store()
    if not store.load('JSON', path=str(database)):
        QtWidgets.QMessageBox.critical(None, 'LEGION Deposit', 'Could not open '+str(database))
        return 1
    if not store.get_saved_query(INVENTORY):
        QtWidgets.QMessageBox.critical(None, 'LEGION Deposit',
                                       'This database has no LEGION scan inventory query.')
        return 1
    controller = Controller(store)
    window = controller.cview._view
    navigator = controller.cnavigator._vnavigator
    navigator.findChild(QtWidgets.QToolBox).setCurrentIndex(1)
    workspace = controller.cmdiarea._vmdiarea._mdiarea
    workspace.setViewMode(QtWidgets.QMdiArea.TabbedView)
    window.showMaximized()
    splitter = window.centralWidget().findChild(QtWidgets.QSplitter)
    splitter.setSizes([165, max(700, window.width()-165)])
    controller.cmdiarea.add_query(store.get_saved_query(INVENTORY))
    return app.exec()

if __name__ == '__main__':
    sys.exit(main())
