from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QListWidget,
    QPushButton,
    QFileDialog,
)
from PyQt6.QtCore import pyqtSignal


class FileListWidget(QWidget):
    currentFileChanged = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)

        # Create list widget
        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_current_changed)

        # Create buttons
        add_button = QPushButton("Add Files...")
        add_button.clicked.connect(self._add_files)

        # Add widgets to layout
        layout.addWidget(self.list_widget)
        layout.addWidget(add_button)

    def _add_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Images",
            "",
            "Images (*.png *.jpg *.jpeg *.tiff *.webp *.bmp)"
        )
        for file in files:
            self.list_widget.addItem(file)

    def _on_current_changed(self, current, previous):
        if current:
            self.currentFileChanged.emit(current.text())
