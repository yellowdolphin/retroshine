import gettext

from PyQt6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QSplitter,
    QStatusBar,
)
from PyQt6.QtCore import Qt, pyqtSlot, QLocale
from PyQt6.QtGui import QIcon
from retroshine.gui.file_management_panel import FileManagementPanel
from retroshine.gui.preview_widget import PreviewWidget
from retroshine.gui.control_panel import ControlPanel
from retroshine.utils.packaging import resource_path

gettext.bindtextdomain("retroshine", resource_path("_internal/locale"))
gettext.textdomain("retroshine")
locale = QLocale.system()

language_code = locale.name()  # e.g. "de_DE"
language = language_code.split('_')[0]
locale_path = resource_path("_internal/locale")
translation = gettext.translation("retroshine", localedir=locale_path, languages=[language], fallback=True)
translation.install()
_ = translation.gettext


class MainWindow(QMainWindow):
    def __init__(self, small_screen, window_size):
        super().__init__()

        if small_screen:
            # Adapt to screensize of older laptops
            self.resize(*window_size)
        else:
            self.resize(*window_size)
        #self.setMinimumSize(1366, 768)  # allows window to be smaller (squeeze)

        self.setWindowTitle("RetroShine")
        icon_path = resource_path('_internal/icons/icon128.png')
        self.setWindowIcon(QIcon(str(icon_path)))  # On GNOME there are no title bar icons

        # Create splitter for resizable panels
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(13)  # default is 4

        # Create central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)  # left, top, right, bottom

        # Create file management panel (left)
        self.file_panel = FileManagementPanel()
        splitter.addWidget(self.file_panel)

        # Create preview panel (center)
        self.preview = PreviewWidget()
        splitter.addWidget(self.preview)

        # Create control panel (right)
        self.control_panel = ControlPanel(small_screen)
        splitter.addWidget(self.control_panel)

        # Set initial sizes for the panels (proportionally)
        splitter.setSizes([320, 640, 200])

        # Set stretch factors to keep control panel's width
        splitter.setStretchFactor(0, 1)  # internally normalized to 0 or 1
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)

        # Add splitter to main layout
        main_layout.addWidget(splitter)

        # Create status bar
        self.statusBar = QStatusBar()
        self.setStatusBar(self.statusBar)
        self.statusBar.showMessage(_("Ready"))

        # Connect signals
        self.file_panel.input_file_selected.connect(self.preview.update_preview)
        self.file_panel.output_file_selected.connect(self.preview.update_preview)
        self.control_panel.parameters_changed.connect(self.preview.update_parameters)
        self.control_panel.model_changed.connect(self.preview.load_model)

        # Connect the status update signals
        self.preview.status_updated.connect(self.update_status)
        self.file_panel.status_updated.connect(self.update_status)

        # Connect the progress bar to signals from the callback
        self.file_panel.progress_bar_updated.connect(self.file_panel.progress_bar.setValue)

        print("Signal connection complete.")

        # Don't use tempfile.gettempdir(): causes access violation in snaps
        # Use tempfile.mkdtemp(prefix="retroshine_cache_") instead

        # Test ways to convert fuse paths
        #print("Environment variables:")
        #import os
        #for key, value in os.environ.items():
        #    if not ('/user/' in value or f'{os.environ['USER']}' in value):
        #        continue
        #    print(f"{key:<20}: {value}")
        #print("realpath:", os.path.realpath(__file__))


        # Initialize current_parameters
        self.control_panel._on_parameters_changed()

        # Load default model
        self.preview.load_model(self.control_panel.model_combo.currentData())

    @pyqtSlot(str)
    def update_status(self, message):
        """Update the status bar with the given message."""
        self.statusBar.showMessage(message)

    def closeEvent(self, event):
        """Clean up resources before closing."""
        self.preview._cleanup_temp_dir(rmdir=True)
        self.control_panel.exported_curves.unlink(missing_ok=True)

        super().closeEvent(event)
        event.accept()