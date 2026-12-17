import sys
from pathlib import Path
import json
from retroshine.i18n import _

from PyQt6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QSplitter,
    QStatusBar,
    QMessageBox,
)
from PyQt6.QtCore import Qt, pyqtSlot, QStandardPaths
from PyQt6.QtGui import QIcon
from retroshine.gui.file_management_panel import FileManagementPanel
from retroshine.gui.preview_widget import PreviewWidget
from retroshine.gui.control_panel import ControlPanel
from retroshine.utils.packaging import resource_path
from retroshine.utils.session import get_state, set_state


class MainWindow(QMainWindow):
    def __init__(self, small_screen, window_size):
        super().__init__()

        self.resize(*window_size)
        #self.setMinimumSize(1366, 720)  # allows window to be squeezed (smaller) on wayland but not X11

        self.setWindowTitle("RetroShine")
        icon_path = resource_path('icons/icon128.png')
        self.setWindowIcon(QIcon(str(icon_path)))  # on GNOME there are no title bar icons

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

        # Connect signals between different panels
        self.file_panel.file_selected.connect(self.preview.update_preview)
        self.control_panel.parameters_changed.connect(self.preview.update_parameters)
        self.control_panel.model_changed.connect(self.preview.load_model)
        self.control_panel.icc_display.currentIndexChanged.connect(self.preview.update_display_profile)

        # Connect the status update signals
        self.preview.status_updated.connect(self.update_status)
        self.file_panel.status_updated.connect(self.update_status)

        # Connect the progress bar to signals from the callback
        self.file_panel.progress_bar_updated.connect(self.file_panel.progress_bar.setValue)

        print("Signal connection complete.")

        # Resume last session
        self.restore_session_data()

        # Initialize current_parameters
        self.control_panel._on_parameters_changed()
        if self.preview.current_view_mode == 'input':
            self.preview.input_button.setChecked(True)
        elif self.preview.current_view_mode == 'preview':
            self.preview.preview_button.setChecked(True)
        else:
            self.preview.output_button.setChecked(True)

        # Load model
        try:
            self.preview.load_model(self.control_panel.model_combo.currentData())
        except Exception as e:
            # Translate autolevel's ImportError
            message = _(
                "onnxruntime failed to load a required DLL. Install the Microsoft "
                "Visual C++ Redistributable (x64):\nhttps://aka.ms/vs/17/release/vc_redist.x64.exe\n"
                "If it is already installed, please report your issue at\n"
                "https://github.com/yellowdolphin/autolevels/issues/"
            ) if "Visual C++ Redistributable" in str(e) else str(e)

            box = QMessageBox(QMessageBox.Icon.Warning, _("Model could not be loaded"), message)
            ignore = box.addButton(_("Ignore"), QMessageBox.ButtonRole.RejectRole)
            exit_ = box.addButton(_("Exit"), QMessageBox.ButtonRole.AcceptRole)
            box.setDefaultButton(exit_)
            box.setEscapeButton(ignore)
            box.exec()
            if box.clickedButton() is exit_:
                sys.exit(message)


    def get_session_file_path(self):
        r"""
        Returns path of session.json inside a writable folder.

        Linux:   ~/.local/share/RetroShine
        Windows: C:\Users\...\AppData\Roaming\RetroShine
        """
        app_data_dir = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
        app_data_dir.mkdir(parents=True, exist_ok=True)
        return app_data_dir / "session.json"


    def save_session_data(self):
        session_file_path = self.get_session_file_path()
        if self.control_panel.resume_sessions.isChecked():
            # Save UI state in session file
            session_data = {
                'file_panel': get_state(self.file_panel, list(self.file_panel.defaults.keys())),
                'preview_panel': {'current_view_mode': self.preview.current_view_mode},
                'control_panel': get_state(self.control_panel, list(self.control_panel.defaults.keys())),
            }
            with open(session_file_path, 'w') as f:
                json.dump(session_data, f)
        else:
            # No session file signals: control_panel.resume_sessions is unchecked
            session_file_path.unlink(missing_ok=True)


    def restore_session_data(self):
        session_file_path = Path(self.get_session_file_path())
        if session_file_path.exists():
            self.control_panel.resume_sessions.setChecked(True)
            with open(session_file_path, 'r') as f:
                try:
                    session_data = json.load(f)
                except json.JSONDecodeError:
                    print("Error: Could not resume session (session file corrupted)")
                    return
            set_state(self.file_panel, session_data['file_panel'])
            self.preview.current_view_mode = session_data['preview_panel'].get('current_view_mode', 'input')
            set_state(self.control_panel, session_data['control_panel'])


    @pyqtSlot(str)
    def update_status(self, message):
        """Update the status bar with the given message."""
        self.statusBar.showMessage(message)


    def closeEvent(self, event):
        """Clean up resources, save session data, and close the application."""
        self.preview.exported_curves.unlink(missing_ok=True)
        self.preview._cleanup_temp_dir(rmdir=True)
        self.save_session_data()

        super().closeEvent(event)
        event.accept()