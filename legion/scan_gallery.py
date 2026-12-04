"""Image tab backed by the same sorted and filtered rows as the inventory table."""
from collections import OrderedDict
import subprocess
from pathlib import Path
import time

from PySide6 import QtCore, QtGui, QtWidgets
from deposit_gui.view.vmdiarea_frames.query_frame_elements.query_tab_images import ListHeader
from scan_previews import ALTERNATES, FORMATS, preview_path, render

class PreviewJob(QtCore.QRunnable):
    def __init__(self, service, source, key):
        super().__init__()
        self.service, self.source, self.key = service, source, key

    def run(self):
        try:
            path = str(render(self.source, *self.key, self.service.drive_root))
            error = ''
        except subprocess.TimeoutExpired:
            path, error = '', 'Google Drive took too long to supply this file. Keep Drive connected and retry.'
        except Exception as exc:
            path, error = '', str(exc)
        self.service.completed.emit(self.key, path, error)

class PreviewService(QtCore.QObject):
    completed = QtCore.Signal(object, str, str)
    refreshed = QtCore.Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.pool = QtCore.QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.icons = OrderedDict()
        self.drive_root = None
        self.pending = set()
        self.errors = {}
        self.completed.connect(self.finish, QtCore.Qt.QueuedConnection)

    def open_source_folder(self, parent):
        if self.drive_root is not None:
            return
        settings = QtCore.QSettings('LEGION', 'Deposit scan inventory')
        previous = settings.value('localDriveRoot', '', type=str)
        if previous and Path(previous).is_dir():
            self.drive_root = Path(previous)
            return
        selected = QtWidgets.QFileDialog.getExistingDirectory(
            parent, 'Select the local Drive folder containing Meine Ablage', str(Path.home()))
        if selected:
            root = Path(selected)
            if not (root / 'Meine Ablage').is_dir():
                QtWidgets.QMessageBox.information(parent, 'Scan previews',
                    'Select the parent folder of Meine Ablage as recorded in the inventory.')
                return
            self.drive_root = root
            settings.setValue('localDriveRoot', selected)

    def request(self, source, key):
        if key in self.icons or key in self.pending:
            return
        if key in self.errors:
            if time.monotonic() - self.errors[key][0] < 60:
                return
            self.errors.pop(key)
        if self.drive_root is None and not preview_path(*key).is_file():
            self.errors[key] = (time.monotonic(), 'Open the source folder from the Images tab to load this preview.')
            return
        if self.pool.tryStart(PreviewJob(self, source, key)):
            self.pending.add(key)

    @QtCore.Slot(object, str, str)
    def finish(self, key, path, error):
        self.pending.discard(key)
        if path:
            icon = QtGui.QIcon(path)
            if not icon.isNull():
                self.icons[key] = icon
                if len(self.icons) > 400:
                    self.icons.popitem(last=False)
            else:
                error = 'The preview could not be decoded.'
        if error:
            self.errors[key] = (time.monotonic(), error)
        QtCore.QTimer.singleShot(20, self.refreshed.emit)

def placeholder(label):
    pix = QtGui.QPixmap(224, 168)
    pix.fill(QtGui.QColor('#e8eaeb'))
    painter = QtGui.QPainter(pix)
    painter.setPen(QtGui.QColor('#3b4248'))
    painter.setFont(QtGui.QFont('Helvetica Neue', 15))
    painter.drawText(pix.rect(), QtCore.Qt.AlignCenter, label)
    painter.end()
    return QtGui.QIcon(pix)

class GalleryModel(QtCore.QIdentityProxyModel):
    def __init__(self, frame, service):
        super().__init__(frame)
        self.frame, self.service = frame, service
        self.setSourceModel(frame.tab_table.model())
        self.jobs = {}
        self.loading = placeholder('Loading preview')
        self.unavailable = placeholder('Preview unavailable')
        self.sourceModel().modelReset.connect(self.jobs.clear)
        self.sourceModel().dataChanged.connect(lambda *_: self.jobs.clear())

    def record(self, index):
        item = self.frame.get_item(index.row(), 0)
        oid = item.obj_id_row
        if oid not in self.jobs:
            scan = self.frame.get_object(oid)
            source = tuple(scan.get_descriptor(n) for n in ('Path', 'File', 'Drive ID'))
            content = next((o for o, r in scan.get_relations() if r == 'stores_content'), None)
            key = None
            if content and scan.get_descriptor('Format') in FORMATS:
                digest, size = content.get_descriptor('MD5'), content.get_descriptor('Size in bytes')
                try:
                    preview_path(digest, size)
                    key = (digest,size)
                except (TypeError, ValueError):
                    pass
            self.jobs[oid] = (source,key,scan.get_descriptor('Format'))
        return self.jobs[oid]

    def data(self, index, role):
        if not index.isValid():
            return None
        if role == QtCore.Qt.DisplayRole:
            return super().data(index, role)
        if role in (QtCore.Qt.DecorationRole, QtCore.Qt.ToolTipRole):
            source, key, fmt = self.record(index)
            if role == QtCore.Qt.ToolTipRole:
                note = '\nFirst page of PDF.' if fmt=='PDF' else ''
                if source[2] in ALTERNATES:
                    note += '\nA second local path is available. Preview generation checks the file size and MD5.'
                if key in self.service.errors:
                    note += '\n' + self.service.errors[key][1]
                return f'{source[1]}\n{source[0]}{note}'
            if key is None or key in self.service.errors:
                return self.unavailable
            if key in self.service.icons:
                self.service.icons.move_to_end(key)
                return self.service.icons[key]
            return self.loading
        return None

class GalleryDelegate(QtWidgets.QStyledItemDelegate):
    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def paint(self, painter, option, index):
        view = self.parent()
        model = index.model()
        source, key, _ = model.record(index)
        if key and option.rect.intersects(view.viewport().rect()):
            model.service.request(source, key)
        painter.save()
        painter.setClipRect(option.rect)
        selected = bool(option.state & QtWidgets.QStyle.State_Selected)
        colors = option.palette
        if selected:
            painter.fillRect(option.rect.adjusted(2, 1, -2, -1), colors.highlight())
        height = view.iconSize().height()
        rect = option.rect.adjusted(6, 3, -6, -2)
        box = QtCore.QRect(rect.left(), rect.top(), rect.width(), height)
        icon = model.data(index, QtCore.Qt.DecorationRole)
        icon.paint(painter, box, QtCore.Qt.AlignCenter)
        text = QtCore.QRect(rect.left(), box.bottom() + 3, rect.width(), option.fontMetrics.height() + 3)
        label = option.fontMetrics.elidedText(str(source[1]), QtCore.Qt.ElideMiddle, text.width())
        painter.setPen(colors.highlightedText().color() if selected else colors.text().color())
        painter.drawText(text, QtCore.Qt.AlignCenter, label)
        painter.restore()

class ScanGallery(QtWidgets.QFrame):
    def __init__(self, frame, service):
        super().__init__(frame)
        self.frame = frame
        self.header = ListHeader(frame)
        self.view = QtWidgets.QListView(self)
        self.model = GalleryModel(frame, service)
        self.view.setViewMode(QtWidgets.QListView.IconMode)
        self.view.setMovement(QtWidgets.QListView.Static)
        self.view.setResizeMode(QtWidgets.QListView.Adjust)
        self.view.setUniformItemSizes(True)
        self.view.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.view.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.view.setTextElideMode(QtCore.Qt.ElideMiddle)
        self.view.setModel(self.model)
        self.view.setItemDelegate(GalleryDelegate(self.view))
        service.refreshed.connect(self.view.viewport().update)
        self.view.activated.connect(self.open_in_drive)
        self.view.selectionModel().selectionChanged.connect(self.on_selected)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.addWidget(self.header)
        layout.addWidget(self.view)
        self.set_thumbnail_size(frame.INITIAL_THUMBNAIL_SIZE)

    def set_thumbnail_size(self, size):
        self.header.set_zoom_slider(size)
        self.view.setIconSize(QtCore.QSize(size, size))
        self.view.setGridSize(QtCore.QSize(size+24,size+37))

    def open_in_drive(self, index):
        item = self.frame.get_item(index.row(), 8)
        if item.value:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(item.value.url))

    def on_selected(self, *args):
        items = [self.frame.get_item(i.row(),8) for i in self.view.selectedIndexes()]
        self.frame.on_query_selected(items)
        self.header.set_to_object_enabled(len(items)==1)
        self.header.set_object(items[0].obj_id if items else None)

    def get_row_count(self):
        return self.model.rowCount()

    def clearSelection(self):
        self.view.clearSelection()

    def selectAll(self):
        self.view.selectAll()

    def on_close(self):
        pass
