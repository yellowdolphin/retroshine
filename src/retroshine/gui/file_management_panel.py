import os
from pathlib import Path
import gettext

from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QLabel,
    QFrame,
    QHBoxLayout,
    QFileDialog,
    QProgressBar,
    QMessageBox,
)
from PyQt6.QtCore import pyqtSignal, Qt, QDir, QThread, QLocale
from retroshine.utils.autolevels_wrapper import process_image
from retroshine.utils.async_processor import AsyncProcessor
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


class DeFuse():
    map = {}

    @classmethod
    def get_ui_path(cls, path):
        # TODO: remove this once xdg-desktop-portal 1.19 is out
        if not str(path).startswith("/run/user/"):
            return path

        s = str(path) if isinstance(path, Path) else path
        s = '/'.join(s.split('/')[6:])
        home_path = os.getenv("SNAP_REAL_HOME")
        if home_path:
            s = home_path + "/" + s

        cls.map[s] = str(path)

        return Path(s) if isinstance(path, Path) else s

    @classmethod
    def get_portal_path(cls, path):
        # TODO: remove this once xdg-desktop-portal 1.19 is out
        if str(path) in cls.map:
            s = cls.map[str(path)]
            return Path(s) if isinstance(path, Path) else s
        return path


class FileManagementPanel(QWidget):
    input_file_selected = pyqtSignal(str)  # absolute path
    output_file_selected = pyqtSignal(tuple)  # (absolute_path, exists_bool)
    status_updated = pyqtSignal(str)  # Status update for the main window status bar
    progress_bar_updated = pyqtSignal(int)  # Progress bar value update

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)

        # Remove margins in favour of handle widths
        layout.setContentsMargins(-1, -1, 0, 0)  # left, top, right, bottom

        # Input Folder Section
        folder_label = QLabel(_("Input Folder"))
        folder_layout = QHBoxLayout()

        self.folder_path = QLineEdit()
        self.folder_path.setPlaceholderText(_("Select folder..."))
        self.folder_path.textChanged.connect(self._update_file_lists)
        self.folder_path_portal = ""  # folder_path: realpath

        browse_folder_button = QPushButton(_("Browse..."))
        browse_folder_button.clicked.connect(self._browse_folder)

        folder_layout.addWidget(self.folder_path)
        folder_layout.addWidget(browse_folder_button)

        # File Filter Section
        filter_label = QLabel(_("File Filter"))
        self.file_filter = QLineEdit("*.jpg")
        self.file_filter.setPlaceholderText(_("File pattern (e.g., *.jpeg)"))
        self.file_filter.textChanged.connect(self._update_file_lists)

        # Input Files Section
        input_label = QLabel(_("Input Files"))
        self.input_list = QListWidget()
        self.input_list.currentItemChanged.connect(self._on_input_file_selected)

        # Output Folder Section
        output_label = QLabel(_("Output Folder"))
        output_dir_layout = QHBoxLayout()

        self.output_dir = QLineEdit()
        self.output_dir.setPlaceholderText(_("Output folder (optional)"))
        self.output_dir.textChanged.connect(self._update_file_lists)
        self.output_dir_portal = ""  # output_dir: realpath

        browse_output_button = QPushButton(_("Browse..."))
        browse_output_button.clicked.connect(self._browse_output_dir)

        output_dir_layout.addWidget(self.output_dir)
        output_dir_layout.addWidget(browse_output_button)

        # TODO: turn into option "Keep subfolders of Input Files", visible when '/' in file_filter
        # Not supported by autolevels 1.0 though!
        self.keep_input_subfolders = False

        # Output Suffix Section
        suffix_label = QLabel(_("Output Suffix"))
        self.output_suffix = QLineEdit()
        self.output_suffix.setPlaceholderText(_("Default: _al.* (keeps original extension)"))
        self.output_suffix.textChanged.connect(self._update_file_lists)

        # Output Files Preview Section
        output_preview_label = QLabel(_("Output Files"))
        self.output_list = QListWidget()
        self.output_list.currentItemChanged.connect(self._on_output_file_selected)

        # Add "Write Output Files" button
        self.write_button = QPushButton(_("Write Output Files"))
        self.write_button.clicked.connect(self._write_output_images)

        # Add progress bar (initially hidden)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)

        # Add horizontal separators
        def create_separator():
            separator = QFrame()
            separator.setFrameShape(QFrame.Shape.HLine)
            separator.setFrameShadow(QFrame.Shadow.Sunken)
            return separator

        # Build layout
        layout.addWidget(folder_label)
        layout.addLayout(folder_layout)
        layout.addWidget(filter_label)
        layout.addWidget(self.file_filter)
        layout.addWidget(create_separator())
        layout.addWidget(input_label)
        layout.addWidget(self.input_list, stretch=1)
        layout.addWidget(create_separator())
        layout.addWidget(output_label)
        layout.addLayout(output_dir_layout)
        layout.addWidget(suffix_label)
        layout.addWidget(self.output_suffix)
        layout.addWidget(create_separator())
        layout.addWidget(output_preview_label)
        layout.addWidget(self.output_list, stretch=1)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.write_button)

        # Create async processor for batch processing (no --model)
        self.batch_processor = AsyncProcessor(max_threads=2)
        self.batch_processor.processing_complete.connect(self._on_batch_processing_complete)

        # Tracking variables for batch processing
        self.total_files = 0
        self.completed_files = 0
        self.files_with_errors = 0
        self.current_parameters = {}

    def _browse_folder(self):
        # print(f'trying to open QFileDialog.getExistingDirectory with dir="{self.folder_path_portal}"...')
        s = QFileDialog.getExistingDirectory(
            self,
            _("Select Input Folder"),
            self.folder_path_portal or os.getenv('SNAP_REAL_HOME') or QDir.homePath()
        )
        # print("return value:", s)
        self.folder_path_portal = s or self.folder_path_portal  # keep if cancelled
        folder_path_ui = DeFuse.get_ui_path(self.folder_path_portal)  # make transparent once xdg-desktop-portal 1.19 is out
        self.folder_path.setText(folder_path_ui)

    def _browse_output_dir(self):
        # print(f"opening QFileDialog.getExistingDirectory with dir={dir}")
        s = QFileDialog.getExistingDirectory(
            self,
            _("Select Output Directory"),
            self.output_dir_portal or self.folder_path_portal or os.getenv('SNAP_REAL_HOME') or QDir.homePath()
        )
        # print("return value:", s)
        self.output_dir_portal = s or self.output_dir_portal  # keep if cancelled
        output_dir_ui = DeFuse.get_ui_path(self.output_dir_portal)  # make transparent once xdg-desktop-portal 1.19 is out
        self.output_dir.setText(output_dir_ui)

    def _update_file_lists(self):
        # Remember current selection by filename rather than index
        current_input_filename = None
        if self.input_list.currentItem():
            current_input_filename = self.input_list.currentItem().text()

        # Clear existing lists
        self.input_list.clear()
        self.output_list.clear()

        # Get input folder and filter
        # print(f"Updating input folder, portal: {self.folder_path_portal} ui: {self.folder_path.text()}")
        self.folder_path_portal = DeFuse.get_portal_path(self.folder_path.text())
        folder = self.folder_path_portal
        if not folder:
            return

        folder_path = Path(folder)
        if not folder_path.is_dir():
            return

        # Get file pattern
        pattern = self.file_filter.text() or "*.jpg"

        # Get output directory (use input directory if not specified)
        # print(f"Updating outdir, portal: {self.output_dir_portal}, ui: {self.output_dir.text()}")
        self.output_dir_portal = DeFuse.get_portal_path(self.output_dir.text())
        output_dir = Path(self.output_dir_portal) if self.output_dir_portal else folder_path

        # Get custom suffix if provided
        custom_suffix = self.output_suffix.text()

        # Find all matching input files
        try:
            for input_path in sorted(folder_path.glob(pattern)):
                if input_path.is_file():
                    # Add relative path to input list
                    rel_path = input_path.relative_to(folder_path)
                    self.input_list.addItem(str(rel_path))

                    # Create output path with custom or default suffix
                    if custom_suffix:
                        if '.' in custom_suffix:  # User provided extension
                            output_name = f"{input_path.stem}{custom_suffix}"
                        else:  # Just the suffix part, keep original extension
                            output_name = f"{input_path.stem}{custom_suffix}{input_path.suffix}"
                    else:
                        # Default suffix
                        output_name = f"{input_path.stem}_al{input_path.suffix}"

                    # Keep subfolder structure of input files?
                    if self.keep_input_subfolders:
                        subfolder = rel_path.parent
                        output_path = output_dir / subfolder / output_name
                    else:
                        output_path = output_dir / output_name

                    # Add to output list with status indicator
                    exists = output_path.exists()
                    status = "[✓]" if exists else "[✗]"
                    item_text = f"{status} {output_path}"

                    item = QListWidgetItem(item_text)
                    item.setData(Qt.ItemDataRole.UserRole, str(output_path))
                    self.output_list.addItem(item)

            # Restore selection if possible
            if current_input_filename:
                # Find the item with the same filename
                for i in range(self.input_list.count()):
                    if self.input_list.item(i).text() == current_input_filename:
                        # Select this item in both lists without triggering signals
                        self.input_list.blockSignals(True)
                        self.output_list.blockSignals(True)
                        self.input_list.setCurrentRow(i)
                        self.output_list.setCurrentRow(i)
                        self.input_list.blockSignals(False)
                        self.output_list.blockSignals(False)
                        break

        except Exception as e:
            print(f"Error updating file lists: {e}")

    def _on_input_file_selected(self, current, previous):
        if current:
            # Select the corresponding output file without triggering signals
            if self.output_list.count() > self.input_list.currentRow():
                self.output_list.blockSignals(True)
                self.output_list.setCurrentRow(self.input_list.currentRow())
                self.output_list.blockSignals(False)

            # Emit the signal for the selected input file
            self.input_file_selected.emit(
                str(Path(self.folder_path_portal) / current.text())
            )

    def _on_output_file_selected(self, current, previous):
        if current:
            # Select the corresponding input file without triggering signals
            if self.input_list.count() > self.output_list.currentRow():
                self.input_list.blockSignals(True)
                self.input_list.setCurrentRow(self.output_list.currentRow())
                self.input_list.blockSignals(False)

            # Emit the signal for the selected output file
            file_path = current.data(Qt.ItemDataRole.UserRole)
            exists = Path(file_path).exists()
            self.output_file_selected.emit((file_path, exists))

    def _write_output_images(self):
        """Process all output images in the list."""
        # Check if we have any files to process
        if self.output_list.count() == 0:
            QMessageBox.information(self, _("No Files"), _("No output files to process"))
            return

        # Confirm with the user
        reply = QMessageBox.question(
            self,
            _("Write Output Files"),
            _("Process {N} images with current settings?\n"
              "Outputs will be written to \n{filename}.").format(
                N=self.output_list.count(),
                filename=self.output_dir_portal or 'original folder'),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        # Get the current parameters from the control panel
        main_window = self.window()
        if not hasattr(main_window, 'control_panel'):
            QMessageBox.warning(self, _("Error"), _("Could not access control panel"))
            return

        self.current_parameters = main_window.control_panel.current_parameters

        # Add exiftool path
        exiftool_executable = 'exiftool.exe' if os.name == 'nt' else 'exiftool'
        exiftool_path = resource_path(f'_internal/exiftool/{exiftool_executable}')
        if exiftool_path:
            self.current_parameters['exiftool'] = str(exiftool_path)

        # Get folder path
        folder_path = self.folder_path_portal
        if not folder_path:
            QMessageBox.warning(self, _("Error"), _("Please select an input folder"))
            return

        # Reset progress tracking
        self.total_files = self.output_list.count()
        self.completed_files = 0
        self.files_with_errors = 0

        # Show and reset progress bar
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, self.total_files)
        self.progress_bar.setValue(0)

        # Disable write button during processing
        self.write_button.setEnabled(False)

        # Update status
        self.status_updated.emit(_("Starting batch processing of {N} images...").format(N=self.total_files))

        # If free curve model(s) are used, process all images in a single autolevels run
        if "model" in self.current_parameters and self.current_parameters["model"]:
            # Check input/output lists have same length
            if self.input_list.count() != self.total_files:
                self.status_updated.emit(_("Error: Number of input files and output files differ!"))
                self.write_button.setEnabled(True)
                self.progress_bar.setVisible(False)
                return

            # Get list of input files
            input_paths = [self.input_list.item(i).text() for i in range(self.total_files)]

            # Run autolevels with batch-processing callback
            class WorkerThread(QThread):
                """Thread for batch processing with --model"""

                def __init__(self, *args, **kwargs):
                    super().__init__()
                    self.args = args
                    self.kwargs = kwargs

                def run(self):
                    callback = self.kwargs.get('callback')
                    try:
                        success, message = process_image(*self.args, **self.kwargs)
                        if not success and callback:
                            for input_path in input_paths:
                                callback(input_path, False, message)
                    except Exception as e:
                        if callback:
                            for input_path in input_paths:
                                callback(input_path, False, str(e))

            # Assign worker to class attribute to prevent garbage collection before
            # the worker has finished.
            self.batch_processor_with_model = WorkerThread(
                input_paths,
                folder_path,
                self.current_parameters,
                output_folder=self.output_dir_portal,
                output_suffix=self.output_suffix.text(),
                callback=self._on_batch_processing_complete
            )
            self.batch_processor_with_model.start()
            # Note: the batch_processor will now run in the background, it has not finished yet!
            return

        # Queue all files for processing
        for i in range(self.output_list.count()):
            # Get corresponding input file
            input_item = self.input_list.item(i)
            if input_item:
                input_path = input_item.text()  # relative to folder_path

                # Queue the processing task
                self.batch_processor.process_image(
                    process_image,
                    input_path,
                    folder_path,
                    self.current_parameters,
                    output_folder=self.output_dir_portal,
                    output_suffix=self.output_suffix.text()
                )
        # Note: the batch_processor will now run in the background, it has not finished yet!
        return

    def _on_batch_processing_complete(self, input_path, success, message):
        """Called when a batch processing task completes."""
        self.completed_files += 1

        # Update progress bar
        self.progress_bar_updated.emit(self.completed_files)

        # Update status
        status = _("Processed {n}/{N}: ").format(n=self.completed_files, N=self.total_files)
        if success:
            status += str(input_path) + _(" - Success")
        else:
            status += str(input_path) + _(" - Failed: ") + str(message)
            self.files_with_errors += 1
            print(message)  # console output for debugging

        self.status_updated.emit(status)

        # Update output file list item to show processing status
        for i in range(self.output_list.count()):
            item = self.output_list.item(i)
            output_path = item.data(Qt.ItemDataRole.UserRole)
            input_list_file_name = self.input_list.item(i).text()
            if input_list_file_name == Path(input_path).name:
                if Path(output_path).exists():
                    item_text = f"[✓] {output_path}"
                else:
                    item_text = f"[✗] {output_path}"
                item.setText(item_text)
                break

        # Check if all files are processed, then wrap up
        if self.completed_files >= self.total_files:
            self.write_button.setEnabled(True)
            if self.files_with_errors > 0:
                status_message = _("Batch processing complete. {N} files processed, {M} with errors.").format(N=self.completed_files, M=self.files_with_errors)
            else:
                status_message = _("Batch processing complete. {N} files processed.").format(N=self.completed_files)
            self.status_updated.emit(status_message)

            # Hide progress bar when processing is complete
            self.progress_bar.setVisible(False)

    def closeEvent(self, event):
        """Clean up resources before closing."""
        if hasattr(self, 'batch_processor'):
            self.batch_processor.shutdown()
        super().closeEvent(event)

    def get_processing_parameters(self) -> dict:
        """Get parameters needed for autolevels processing."""
        return {
            "folder": self.folder_path_portal,
            "files": self.file_filter.text() or "*.jpeg",
            "output_dir": self.output_dir_portal
        }
