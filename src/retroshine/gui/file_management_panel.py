import os
from pathlib import Path
from PIL import Image

import threading

from retroshine.i18n import _
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QToolButton,
    QLabel,
    QFrame,
    QHBoxLayout,
    QFileDialog,
    QProgressBar,
    QMessageBox,
    QComboBox,
    QAbstractItemView,
)
from PyQt6.QtCore import pyqtSignal, Qt, QDir, QThread, QLocale, QObject, QCollator
from retroshine.utils.autolevels_wrapper import process_image
#from retroshine.utils.async_processor import AsyncProcessor
from retroshine.utils.packaging import resource_path
from autolevels import next_free_path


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


class Worker(QObject):
    """Thread for calling autolevels on multiple images and --model option"""
    error_occurred = pyqtSignal(str, str, object)
    last_one_failed = pyqtSignal(str)
    wrap_up_after_error = pyqtSignal()
    finished = pyqtSignal()
    callback_invoke = pyqtSignal(str, bool, str)

    def __init__(self, panel,
                 input_paths: str, input_folder: str, parameters: dict,
                 output_folder: str = None, output_suffix: str = None,
                 loaded_model = None,
                 callback: callable = None):
        super().__init__()
        self.panel = panel
        self.input_paths = input_paths
        self.input_folder = input_folder
        self.parameters = parameters
        self.output_folder = output_folder
        self.output_suffix = output_suffix
        self.loaded_model = loaded_model
        self.callback = callback
        self._resume = True  # continue/resume processing
        self._resume_all = False # always continue on errors
        #assert callback is not None, 'callback is None!'  # DEBUG

    def run(self):
        input_paths = self.input_paths
        self._resume = True
        self._resume_all = False
        try:
            for _attempts in range(100):
                success, message = process_image(input_paths, self.input_folder, self.parameters,
                    self.output_folder, self.output_suffix, self.loaded_model, self.callback)

                if success:
                    return
                elif 'user abort' in message:
                    print("worker shutting down after user abort")
                    return
                else:
                    # Get input_path of the image that triggered the error and some stats
                    num_processed = int(self.panel.completed_files)
                    input_path = self.input_paths[num_processed]
                    num_total = int(len(self.input_paths))
                    num_errors = int(self.panel.files_with_errors)

                    # Update progress bar, status bar via signal to main thread
                    self.callback_invoke.emit(input_path, False, message)
                    num_processed += 1
                    num_errors += 1

                    if num_processed == num_total:
                        # The last image in batch failed, the callback has already wrapped up.
                        # Don't ask the user what to do, just inform (without blocking) via status update
                        messages = []
                        messages.append(_("Batch processing complete."))
                        messages.append(_("{N} files processed, {M} with errors.").format(N=num_processed, M=num_errors))
                        messages.append(_("Last one with {error_message}").format(error_message=message))
                        self.last_one_failed.emit(" ".join(messages))
                        return

                    if not self._resume_all:
                        # Ask user whether to resume or abort
                        event = threading.Event()
                        self.error_occurred.emit(message, input_path, event)
                        event.wait()  # worker blocks here until main thread responds

                    if self._resume:
                        input_paths = self.input_paths[num_processed:]
                    else:
                        self.wrap_up_after_error.emit()
                        return

        except Exception as e:
            print(f"autolevels_wrapper.process_image raised an Exception: {e}")
            self.callback(input_path, False, str(e))
            self.wrap_up_after_error.emit()

        finally:
            self.finished.emit()


class FileManagementPanel(QWidget):
    file_selected = pyqtSignal(object, object)  # absolute paths of input and output image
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

        browse_folder_button = QToolButton()
        browse_folder_button.setText("🗁")
        browse_folder_button.clicked.connect(self._browse_folder)

        folder_layout.addWidget(self.folder_path)
        folder_layout.addWidget(browse_folder_button)

        # File Filter Section
        # Qt6 file filter are case-sensitive on Unix-like systems but not on Windows
        filter_label = QLabel(_("File Filter"))
        self.file_filter = QLineEdit()
        self.file_filter.setPlaceholderText(_("File pattern (e.g., *.jpeg)"))
        self.file_filter.textChanged.connect(self._update_file_lists)
        LIMITED_FORMATS = {'PALM', 'PDF', 'BUFR', 'GRIB', 'HDF5', 'MPEG'}
        extensions = {ext: fmt for ext, fmt in Image.registered_extensions().items() if fmt not in LIMITED_FORMATS}
        pattern = (lambda ext: f'*{ext}') if os.name == 'nt' else (lambda ext: f'*{ext}|*{ext.upper()}')
        ALL_IMAGES = '|'.join(pattern(ext) for ext in extensions.keys())
        JPEG = '|'.join(pattern(ext) for ext, fmt in extensions.items() if fmt == 'JPEG')
        PNG = '|'.join(pattern(ext) for ext, fmt in extensions.items() if fmt == 'PNG')
        TIFF = '|'.join(pattern(ext) for ext, fmt in extensions.items() if fmt == 'TIFF')
        WEBP = '|'.join(pattern(ext) for ext, fmt in extensions.items() if fmt == 'WEBP')
        self.filter_combo = QComboBox()
        self.filter_combo.addItem(_("All Files"), userData="*.*")
        self.filter_combo.addItem(_("All Images"), userData=ALL_IMAGES)
        self.filter_combo.addItem("JPEG", userData=JPEG)
        self.filter_combo.addItem("PNG", userData=PNG)
        self.filter_combo.addItem("TIFF", userData=TIFF)
        self.filter_combo.addItem("WEBP", userData=WEBP)
        self.filter_combo.currentTextChanged.connect(self._update_file_filter)
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(self.file_filter)
        filter_layout.addWidget(self.filter_combo)

        # Input Files Section
        input_label = QLabel(_("Input Files"))
        self.input_list = QListWidget()
        self.input_list.itemSelectionChanged.connect(self._on_input_selection_changed)
        self.input_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

        # Output Folder Section
        output_label = QLabel(_("Output Folder"))
        output_dir_layout = QHBoxLayout()

        self.output_dir = QLineEdit()
        self.output_dir.setPlaceholderText(_("Output folder (optional)"))
        self.output_dir.textChanged.connect(self._update_file_lists)
        self.output_dir_portal = ""  # output_dir: realpath

        browse_output_button = QToolButton()
        browse_output_button.setText("🗁")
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
        self.output_list.itemSelectionChanged.connect(self._on_output_selection_changed)
        self.output_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

        # Add Processing buttons
        self.write_selected_button = QPushButton(_("Process Selected"))
        self.write_selected_button.clicked.connect(self._write_output_images)
        self.write_all_button = QPushButton(_("Process all Files"))
        self.write_all_button.clicked.connect(self._write_output_images)
        self.abort_button = QPushButton(_("Stop Processing"))
        self.abort_button.clicked.connect(self._abort_processing)
        self.abort_button.hide()
        write_layout = QHBoxLayout()
        write_layout.addWidget(self.write_selected_button)
        write_layout.addWidget(self.write_all_button)
        write_layout.addWidget(self.abort_button)

        # Add progress bar (initially hidden)
        self.progress_bar = QProgressBar()
        self.progress_bar.hide()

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
        layout.addLayout(filter_layout)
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
        layout.addLayout(write_layout)

        # Create async processor for batch processing (no --model)
        #self.async_processor = AsyncProcessor(max_threads=2)
        #self.async_processor.processing_complete.connect(self._on_batch_processing_complete)

        # Tracking variables for batch processing
        self.total_files = 0
        self.completed_files = 0
        self.files_with_errors = 0
        self.current_parameters = {}

        # Panel default state
        self.defaults = {
            "folder_path": "",
            "file_filter": "*.*",
            "filter_combo": 1,
            "output_dir": "",
            "output_suffix": "",
        }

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

    def _update_file_filter(self, current_text):
        self.file_filter.setText(self.filter_combo.currentData())

    def _update_file_lists(self):
        # Remember all selected filenames and current row
        selected_input_filenames = {
            self.input_list.item(i).text()
            for i in range(self.input_list.count())
            if self.input_list.item(i).isSelected()
        }
        current_row = self.input_list.currentRow()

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
        pattern_str = self.file_filter.text() or "*.*"
        patterns = pattern_str.split('|')

        # Get output directory (use input directory if not specified)
        # print(f"Updating outdir, portal: {self.output_dir_portal}, ui: {self.output_dir.text()}")
        self.output_dir_portal = DeFuse.get_portal_path(self.output_dir.text())
        output_dir = Path(self.output_dir_portal) if self.output_dir_portal else folder_path

        # Get custom suffix if provided
        custom_suffix = self.output_suffix.text()

        # Show full path for output files?
        main_window = self.window()
        self.show_output_path = main_window.control_panel.show_output_path.isChecked()

        # Find all matching input files
        input_paths = []
        for pattern in patterns:
            for input_path in sorted(folder_path.glob(pattern)):
                if input_path.is_file():
                    # Get path relative to input folder
                    rel_path = input_path.relative_to(folder_path)
                    input_paths.append(rel_path)

        # Sort naturally, case-insensitive, locale-sensitive
        collator = QCollator()
        collator.setNumericMode(True)
        collator.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        input_paths = sorted(input_paths, key=lambda p: collator.sortKey(p.name))

        # Create output paths with custom or default suffix
        output_paths = []
        for input_path in input_paths:
            if custom_suffix:
                if '.' in custom_suffix:  # User provided extension
                    output_suffix = custom_suffix
                else:  # Just the suffix part, keep original extension
                    output_suffix = f"{custom_suffix}{input_path.suffix}"
                if '?' in output_suffix:
                    output_path = next_free_path(output_dir, input_path.stem, output_suffix)
                    output_name = output_path.name
                else:
                    output_name = f"{input_path.stem}{output_suffix}"
            else:
                # Default suffix
                output_name = f"{input_path.stem}_al{input_path.suffix}"

            # Keep subfolder structure of input files?
            if self.keep_input_subfolders:
                subfolder = input_path.parent
                output_path = output_dir / subfolder / output_name
            else:
                output_path = output_dir / output_name

            output_paths.append(output_path)

        # Add paths as items to their list widget
        for input_path, output_path in zip(input_paths, output_paths):
            self.input_list.addItem(str(input_path))

            # Add to output list with status indicator
            exists = output_path.exists()
            status = "[✓]" if exists else "[✗]"
            item_text = f"{status} {output_path if self.show_output_path else output_path.name}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, str(output_path))
            self.output_list.addItem(item)

        # Restore selection if possible
        if selected_input_filenames:
            self.input_list.blockSignals(True)
            self.output_list.blockSignals(True)
            for i in range(self.input_list.count()):
                if self.input_list.item(i).text() in selected_input_filenames:
                    self.input_list.item(i).setSelected(True)
                    if i < self.output_list.count():
                        self.output_list.item(i).setSelected(True)
            if current_row:
                self.input_list.setCurrentRow(current_row)
                self.output_list.setCurrentRow(current_row)
            self.input_list.blockSignals(False)
            self.output_list.blockSignals(False)

            # Emit signal to update preview if a single item is selected
            current = self.output_list.currentItem()
            if current and len(selected_input_filenames) == 1:
                # Preview needs either input or output path (row index is irrelevant)
                output_path = Path(current.data(Qt.ItemDataRole.UserRole))
                input_path = Path(self.folder_path_portal) / self.input_list.currentItem().text()
                self.file_selected.emit(input_path, output_path)

    def _on_input_selection_changed(self):
        # Transfer currentRow and (multi-) selection to output_list
        # Weird: output_list.currentIndex() and input_list.currentIndex() return same object!
        # But currentItem/currentRow are discoupled from currentIndex!
        selected_indices = self.input_list.selectedIndexes()
        self.output_list.blockSignals(True)  # prevent signal ping-pong
        self.output_list.setCurrentRow(self.input_list.currentRow())
        self.output_list.clearSelection()
        for idx in selected_indices:
            if idx.row() < self.output_list.count():
                self.output_list.item(idx.row()).setSelected(True)
        self.output_list.blockSignals(False)

        # Debug: What is the current item after multi-selection?
        if False:
            print("\ncurrent input_list properties:")
            print(f"  currentRow: {self.input_list.currentRow()}")  # int (last clicked)
            print(f"  currentItem: {self.input_list.currentItem()}")  # QListWidgetItem
            print(f"  currentIndex: {self.input_list.currentIndex()}")  # QModelIndex

            print("\ncurrent output_list properties:")
            print(f"  currentRow: {self.output_list.currentRow()}")  # -1
            print(f"  currentItem: {self.output_list.currentItem()}")  # None
            print(f"  currentIndex: {self.output_list.currentIndex()}")  # is input_list currentIndex!
            return

        # Emit signal to update preview if a single item is selected
        current = self.input_list.currentItem()
        if current and len(selected_indices) == 1:
            # Preview needs either input or output path (row index is irrelevant)
            input_path = Path(self.folder_path_portal) / current.text()
            output_path = Path(self.output_list.currentItem().data(Qt.ItemDataRole.UserRole))
            self.file_selected.emit(input_path, output_path)

    def _on_output_selection_changed(self):
        # Transfer currentRow and (multi-) selection to input_list
        selected_indices = self.output_list.selectedIndexes()
        self.input_list.blockSignals(True)
        self.input_list.setCurrentRow(self.output_list.currentRow())
        self.input_list.clearSelection()
        for idx in selected_indices:
            if idx.row() < self.input_list.count():
                self.input_list.item(idx.row()).setSelected(True)
        self.input_list.blockSignals(False)

        # Emit signal to update preview if a single item is selected
        current = self.output_list.currentItem()
        if current and len(selected_indices) == 1:
            # Preview needs either input or output path (row index is irrelevant)
            output_path = Path(current.data(Qt.ItemDataRole.UserRole))
            input_path = Path(self.folder_path_portal) / self.input_list.currentItem().text()
            self.file_selected.emit(input_path, output_path)

    def _write_output_images(self):
        """Process all or selected output images in the list."""
        main_window = self.window()
        process_all = self.sender() is self.write_all_button

        if process_all:
            indices = list(range(self.output_list.count()))
        else:
            indices = sorted(self.output_list.row(item) for item in self.output_list.selectedItems())

        if not indices:
            msg = (
                _("No output files to process")
                if process_all
                else _("No files selected. Use Ctrl+Click or Shift+Click to select files.")
            )
            QMessageBox.information(self, _("No Files"), msg)
            return

        N = len(indices)

        # Confirm with the user based on ask_before_processing setting
        ask_mode = main_window.control_panel.ask_before_processing.currentText()
        should_ask = False
        num_overwitten = 0
        input_and_output_folder_are_identical = Path(self.output_dir_portal) == Path(self.folder_path_portal)
        if ask_mode == "Always":
            should_ask = True
        elif ask_mode == "Only if files are overwritten":
            # Check if any output files already exist
            for i in indices:
                item = self.output_list.item(i)
                output_path = Path(item.data(Qt.ItemDataRole.UserRole))
                if output_path.exists():
                    should_ask = True
                    num_overwitten += 1
        elif ask_mode == "Only if input and output folder are identical":
            if self.output_dir_portal is None or input_and_output_folder_are_identical:
                should_ask = True

        if should_ask:
            message = _("Process {N} images with current settings?\n\n"
                "Outputs will be written to \n  {filename}").format(
                    N=N,
                    filename=self.output_dir_portal or 'original folder')
            if input_and_output_folder_are_identical:
                message += _("\n\nInput and Output Folder are the same")
            if num_overwitten > 0:
                message += _("\n\n{N} files will be overwritten").format(N=num_overwitten)
            reply = QMessageBox.question(
                self,
                _("Write Output Files"),
                message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        # Get the current parameters from the control panel
        self.current_parameters = main_window.control_panel.current_parameters

        # Get folder path
        folder_path = self.folder_path_portal
        if not folder_path:
            QMessageBox.warning(self, _("Error"), _("Please select an input folder"))
            return

        # Reset progress tracking
        self.total_files = N
        self.completed_files = 0
        self.files_with_errors = 0

        # Show and reset progress bar, disable processing buttons, update status
        self.progress_bar.show()
        self.progress_bar.setRange(0, self.total_files)
        self.progress_bar.setValue(0)
        self.write_selected_button.hide()
        self.write_all_button.hide()
        self.abort_button.show()
        self.abort_button.setEnabled(True)
        self.status_updated.emit(_("Starting batch processing of {N} images...").format(N=N))

        input_paths = [self.input_list.item(i).text() for i in indices]

        # If free curve model(s) are used, process all images in a single autolevels run
        #if "model" in self.current_parameters and self.current_parameters["model"]:
        if True:  # use for all batch processing

            # Run autolevels with batch-processing callback
            self.batch_processor_with_model_thread = QThread()
            self.batch_processor_with_model_worker = Worker(
                self,
                input_paths,
                folder_path,
                parameters=self.current_parameters,
                output_folder=self.output_dir_portal,
                output_suffix=self.output_suffix.text(),
                callback=self._on_batch_processing_complete
            )
            self.batch_processor_with_model_worker.moveToThread(self.batch_processor_with_model_thread)

            self.batch_processor_with_model_thread.started.connect(self.batch_processor_with_model_worker.run)
            self.batch_processor_with_model_worker.error_occurred.connect(self._on_batch_processing_error)
            self.batch_processor_with_model_worker.last_one_failed.connect(self._on_last_batch_image_failed)
            self.batch_processor_with_model_worker.wrap_up_after_error.connect(self._wrap_up_after_processing_error)
            self.batch_processor_with_model_worker.callback_invoke.connect(self._on_batch_processing_complete)
            self.batch_processor_with_model_worker.finished.connect(self.batch_processor_with_model_thread.quit)
            self.batch_processor_with_model_worker.finished.connect(self.batch_processor_with_model_worker.deleteLater)
            self.batch_processor_with_model_thread.finished.connect(self.batch_processor_with_model_thread.deleteLater)

            self.batch_processor_with_model_thread.start()
            return

        # Queue all files for async processing
        #for input_path in input_paths:
        #    self.async_processor.process_image(
        #        process_image,
        #        input_path,
        #        folder_path,
        #        self.current_parameters,
        #        output_folder=self.output_dir_portal,
        #        output_suffix=self.output_suffix.text()
        #    )

    def _abort_processing(self):
        """Stop image processing after the currently processed image"""
        if hasattr(self, 'batch_processor_with_model_worker'):
            self.batch_processor_with_model_worker._resume = False
        self.abort_button.setEnabled(False)  # disable while waiting for worker shutdown

    def _on_batch_processing_complete(self, input_path, success, message):
        """Called when a batch processing task completes.

        Returns:
            True if image processing shall continue else False
        """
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

        # Update output file list
        if self.output_suffix.text() and '?' in self.output_suffix.text():
            # Rebuild entire output list (because output paths have changed)
            self._update_file_lists()
        else:
            # Just update processing status
            for i in range(self.output_list.count()):
                item = self.output_list.item(i)
                output_path = Path(item.data(Qt.ItemDataRole.UserRole))
                input_list_file_name = self.input_list.item(i).text()
                if input_list_file_name == Path(input_path).name:
                    exists = output_path.exists()
                    status = "[✓]" if exists else "[✗]"
                    item_text = f"{status} {output_path if self.show_output_path else output_path.name}"
                    item.setText(item_text)
                    break

        # Wrap up on user abort or when all files have been processed
        if hasattr(self, 'batch_processor_with_model_worker'):
            aborted = self.batch_processor_with_model_worker._resume is False
        else:
            aborted = False
        if aborted or self.completed_files >= self.total_files:
            self.write_selected_button.show()
            self.write_all_button.show()
            self.abort_button.hide()
            messages = []
            messages.append(_("Batch processing stopped.") if aborted else _("Batch processing complete."))
            if self.files_with_errors > 0:
                messages.append(_("{N} files processed, {M} with errors.").format(N=self.completed_files, M=self.files_with_errors))
            else:
                messages.append(_("{N} files processed.").format(N=self.completed_files))
            self.status_updated.emit(' '.join(messages))
            self.progress_bar.hide()
            return False if aborted else True
        else:
            return True

    def _on_batch_processing_error(self, message: str, input_path: str, event: threading.Event):
        """Handle batch processing error when autolevels was called with --model option and multiple input files"""
        # Ask user whether to continue
        msgBox = QMessageBox(self.window())
        msgBox.setText(_("Batch Processing Error"))
        msgBox.setInformativeText(
            _('Processing of “{file}” failed.\n\n{error_message}').format(
                file=input_path,
                error_message=message))
        continueButton = msgBox.addButton(_("Continue"), QMessageBox.ButtonRole.AcceptRole)
        continue_allButton = msgBox.addButton(_("Always Continue"), QMessageBox.ButtonRole.YesRole)
        abortButton = msgBox.addButton(_("Abort"), QMessageBox.ButtonRole.RejectRole)
        msgBox.setDefaultButton(continueButton)
        msgBox.layout().setColumnMinimumWidth(1, 500)
        msgBox.exec()

        self.batch_processor_with_model_worker._resume_all = (msgBox.clickedButton() == continue_allButton)
        self.batch_processor_with_model_worker._resume = (msgBox.clickedButton() in {continueButton, continue_allButton})
        event.set()  # unblocks the worker

    def _on_last_batch_image_failed(self, status_message: str):
        self.status_updated.emit(status_message)

    def _wrap_up_after_processing_error(self):
        self.write_selected_button.show()
        self.write_all_button.show()
        self.abort_button.hide()
        status_message = _("Batch processing aborted. {N} files processed, {M} with errors.").format(
            N=self.completed_files,
            M=self.files_with_errors)
        self.status_updated.emit(status_message)
        self.progress_bar.hide()

    #def closeEvent(self, event):
    #    """Clean up resources before closing."""
    #    if hasattr(self, 'async_processor'):
    #        self.async_processor.shutdown()
    #    super().closeEvent(event)

    def get_processing_parameters(self) -> dict:
        """Get parameters needed for autolevels processing."""
        return {
            "folder": self.folder_path_portal,
            "files": self.file_filter.text() or "*.jpeg",
            "output_dir": self.output_dir_portal
        }
