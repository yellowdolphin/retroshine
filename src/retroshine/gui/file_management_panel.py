import os
from pathlib import Path
from PIL import Image
from concurrent.futures import Future

from retroshine.i18n import _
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
    QProgressBar,
    QMessageBox,
    QComboBox,
    QAbstractItemView,
)
from PyQt6.QtCore import pyqtSignal, Qt, QDir, QThread, QObject, QCollator, pyqtSlot, QItemSelectionModel
from retroshine.utils.autolevels_wrapper import process_image
from retroshine.utils.session import DeFuse, get_existing_directory
from retroshine.custom.icon_button import IconButton
from autolevels import next_free_path


class Worker(QObject):
    """Run a batch and report file results to the GUI."""

    error_occurred = pyqtSignal(str, str, object)
    callback_invoke = pyqtSignal(str, bool, str)
    finished = pyqtSignal(str, str)  # outcome, optional detail

    def __init__(
        self,
        input_paths: list[str],
        input_folder: str,
        parameters: dict,
        output_folder: str | None = None,
        output_suffix: str | None = None,
        loaded_model=None,
    ):
        super().__init__()
        self.input_paths = input_paths
        self.input_folder = input_folder
        self.parameters = parameters
        self.output_folder = output_folder
        self.output_suffix = output_suffix
        self.loaded_model = loaded_model
        self._num_processed = 0

    def _report_file(self, input_path, success, message) -> bool:
        self._num_processed += 1
        print(f"_report_file: success={success}, message={message}, _num_processed={self._num_processed}")
        self.callback_invoke.emit(str(input_path), success, str(message))
        return not QThread.currentThread().isInterruptionRequested()

    @pyqtSlot()
    def run(self):
        self._num_processed = 0
        always_continue = False
        outcome = "failed"
        detail = ""
        thread = QThread.currentThread()

        try:
            for _attempt in range(1000):
                if thread.isInterruptionRequested():
                    outcome = "stopped"
                    return

                success, message = process_image(
                    self.input_paths[self._num_processed:],
                    self.input_folder,
                    self.parameters,
                    self.output_folder,
                    self.output_suffix,
                    self.loaded_model,
                    self._report_file,
                )
                print(f"process_image returned sucess={success}, message={message}")

                if success:
                    outcome = "complete"
                    return

                if "user abort" in message:
                    outcome = "stopped"
                    return

                # process_image returned a failure before reporting this file.
                input_path = self.input_paths[self._num_processed]
                keep_going = self._report_file(input_path, False, message)

                if self._num_processed == len(self.input_paths):
                    outcome = "complete"
                    detail = message
                    return

                if not keep_going:
                    outcome = "stopped"
                    return

                if not always_continue:
                    reply = Future()
                    self.error_occurred.emit(message, str(input_path), reply)
                    decision = reply.result()

                    if decision == "abort" or thread.isInterruptionRequested():
                        outcome = "stopped"
                        return

                    always_continue = decision == "always_continue"

            detail = _("Batch interuption limit reached.")

        except Exception as exc:
            detail = str(exc)
            print(f"autolevels_wrapper.process_image raised an exception: {exc}")

        finally:
            self.finished.emit(outcome, detail)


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
        browse_folder_button = IconButton('folder-open.svg', refs=(self.folder_path,))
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
        Image.init()  # Load all available format plugins.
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

        browse_output_button = IconButton('folder-open.svg', refs=(self.output_dir,))
        browse_output_button.clicked.connect(self._browse_output_dir)

        output_dir_layout.addWidget(self.output_dir)
        output_dir_layout.addWidget(browse_output_button)

        # TODO: turn into option "Keep subfolders of Input Files", visible when '/' in file_filter
        # Not supported by autolevels 1.0 though!
        self.keep_input_subfolders = False

        # Output Suffix Section
        suffix_label = QLabel(_("Output Format and Suffix"))
        self.output_format = QComboBox()
        self.output_format.addItem(_("Keep"), userData=dict(ext="", export=None))
        self.output_format.insertSeparator(self.output_format.count())
        output_formats = [
            dict(name="AVIF", ext=".avif", export=None),
            dict(name="BLP", ext=".blp", export=None),
            dict(name="BMP", ext=".bmp", export=None),
            dict(name="DDS", ext=".dds", export=None),
            dict(name="DIB", ext=".dib", export=None),
            #dict(name="EPS", ext=".eps", export=None),
            dict(name="GIF", ext=".gif", export=None),
            #dict(name="ICNS", ext=".icns", export=None),
            dict(name="ICO", ext=".ico", export=None),
            dict(name="JPEG", ext=".jpg", export=None),
            dict(name="JPEG2000", ext=".jp2", export=None),
            dict(name="MPO", ext=".mpo", export=None),
            #dict(name="MSP", ext=".msp", export=None),
            #dict(name="PCX", ext=".pcx", export=None),
            dict(name="PNG", ext=".png", export=None),
            dict(name="PPM", ext=".ppm", export=None),
            dict(name="QOI", ext=".qoi", export=None),
            #dict(name="SGI", ext=".sgi", export=None),
            dict(name="TIFF", ext=".tif", export=None),
            dict(name="TGA", ext=".tga", export=None),
            dict(name="WEBP", ext=".webp", export=None),
            #dict(name="WMF", ext=".emf", export=None),
            #dict(name="XBM", ext=".xbm", export=None),
            dict(name="darktable (XMP)", ext=".xmp", export="darktable"),
            dict(name="RawTherapee (PP3)", ext=".*.pp3", export="rawtherapee"),
            dict(name="Adobe Lightroom (XMP)", ext=".lightroom.xmp", export="lightroom"),
            dict(name="ACV (GIMP, Adobe Photoshop)", ext=".acv", export="acv"),
            dict(name="1D LUT (CUBE)", ext=".cube", export="cube"),
        ]

        # Check the list is still up-to-date
        pil_writable_formats = set(fmt for fmt in extensions.values() if fmt in Image.SAVE)
        pil_deprecated_formats = {'IM',}
        inappropriate_formats = {'SGI', 'EPS', 'WMF', 'ICNS', 'XBM', 'MSP', 'PCX'}
        inappropriate_formats.update(pil_deprecated_formats)
        defined_output_formats = set(f['name'] for f in output_formats if f['export'] is None)
        for fmt in pil_writable_formats - inappropriate_formats - defined_output_formats:
            print(f"Info: PIL supports another output format {fmt}")
        for fmt in defined_output_formats - pil_writable_formats:
            print(f"Warning: output format {fmt} no longer supported by PIL")

        for fmt in output_formats:
            if fmt["export"] == "darktable":
                self.output_format.insertSeparator(self.output_format.count())
            self.output_format.addItem(fmt["name"], userData=fmt)

        self.output_format.currentIndexChanged.connect(self._update_output_suffix)
        #self.output_settings = QToolButton()  # not used yet
        #self.output_settings.setText("⚙")
        #self.output_settings.setToolTip("Output settings")
        #self.output_settings.clicked.connect(self._open_output_settings)
        self.output_suffix = QLineEdit()
        self.output_suffix.setPlaceholderText("_al.*")
        self.output_suffix.textChanged.connect(self._update_file_lists)
        output_layout = QHBoxLayout()
        output_layout.addWidget(self.output_format)
        #output_layout.addWidget(self.output_settings)
        output_layout.addWidget(self.output_suffix)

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
        layout.addLayout(output_layout)
        layout.addWidget(create_separator())
        layout.addWidget(output_preview_label)
        layout.addWidget(self.output_list, stretch=1)
        layout.addWidget(self.progress_bar)
        layout.addLayout(write_layout)

        # Tracking variables for batch processing
        self.total_files = 0
        self.completed_files = 0
        self.files_with_errors = 0
        self.current_parameters = {}

        # Panel default state
        self.defaults = {
            "folder_path_portal": "",
            "file_filter": "*.*",
            "filter_combo": 1,
            "output_dir_portal": "",
            "output_format": 1,
            "output_suffix": "",
        }

    def _browse_folder(self):
        start_folder = self.folder_path_portal or os.getenv('SNAP_REAL_HOME') or QDir.homePath()
        s = get_existing_directory(
            self,
            _("Select Input Folder"),
            start_folder,
        )
        self.folder_path_portal = s or self.folder_path_portal  # keep if cancelled
        folder_path_ui = DeFuse.get_ui_path(self.folder_path_portal)
        self.folder_path.setText(folder_path_ui)

    def _browse_output_dir(self):
        start_folder = self.output_dir_portal or self.folder_path_portal or os.getenv('SNAP_REAL_HOME') or QDir.homePath()
        s = get_existing_directory(
            self,
            _("Select Output Directory"),
            start_folder,
        )
        self.output_dir_portal = s or self.output_dir_portal  # keep if cancelled
        output_dir_ui = DeFuse.get_ui_path(self.output_dir_portal)
        self.output_dir.setText(output_dir_ui)

    def _open_output_settings(self):
        pass

    def _update_file_filter(self, _current_text):
        self.file_filter.setText(self.filter_combo.currentData())

    def _update_output_suffix(self, _index):
        fmt = self.output_format.currentData()
        ext, export = fmt["ext"], fmt["export"]
        suffix = self.output_suffix.text() or '_al.*'
        if export == 'darktable':
            # There are two suffices that darktable recognizes:
            suffix = '_??.*.xmp' if '?' in suffix else '.*.xmp'
            # "??" is replaced by the next available number, "*" by the input file extension.
        else:
            # Sanitize previous suffix, append ext
            suffix = suffix.removesuffix(".lightroom.xmp")
            suffix = suffix.removesuffix(".*.xmp")
            suffix = suffix.removesuffix(".*.pp3")
            suffix = suffix.rsplit(".", 1)[0] + ext
        self.output_suffix.setText(suffix)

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
                if '.*' in output_suffix:
                    output_suffix = output_suffix.replace('.*', input_path.suffix)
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
            if self.show_output_path:
                # DeFuse does not work on non-existing output files, replace output_dir-part instead
                rel_path = output_path.relative_to(output_dir)
                output_dir_ui = self.output_dir.text() or self.folder_path.text()
                display_path = os.path.join(output_dir_ui, rel_path)
                item_text = f"{status} {display_path}"
            else:
                item_text = f"{status} {output_path.name}"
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
            if current_row is not None and current_row >= 0:
                # Pitfall: setCurrentRow() alters the selection unless this command (SelectionFlag) passed:
                self.input_list.setCurrentRow(current_row, QItemSelectionModel.SelectionFlag.NoUpdate)
                self.output_list.setCurrentRow(current_row, QItemSelectionModel.SelectionFlag.NoUpdate)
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
        control_panel = main_window.control_panel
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
        ask_mode = control_panel.ask_before_processing.currentData()
        should_ask = False
        num_overwitten = 0
        input_and_output_folder_are_identical = Path(self.output_dir_portal) == Path(self.folder_path_portal)
        if ask_mode == "always":
            should_ask = True
        elif ask_mode == "only if files are overwritten":
            # Check if any output files already exist
            for i in indices:
                item = self.output_list.item(i)
                output_path = Path(item.data(Qt.ItemDataRole.UserRole))
                if output_path.exists():
                    should_ask = True
                    num_overwitten += 1
        elif ask_mode == "only if input and output folder are identical":
            if self.output_dir_portal is None or input_and_output_folder_are_identical:
                should_ask = True

        if should_ask:
            message = _("Process {N} images with current settings?\n\n"
                "Outputs will be written to \n  {folder}").format(
                    N=N,
                    folder=self.output_dir.text() or 'original folder')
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

        # Update control_panel.current_parameters but don't trigger preview update
        control_panel.blockSignals(True)
        control_panel._on_parameters_changed()
        control_panel.blockSignals(False)

        # Get the current parameters from the control panel
        self.current_parameters = control_panel.current_parameters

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
        thread = QThread()
        worker = Worker(
            input_paths,
            folder_path,
            parameters=self.current_parameters,
            output_folder=self.output_dir_portal,
            output_suffix=self.output_suffix.text(),
        )

        self.batch_processor_with_model_thread = thread
        self.batch_processor_with_model_worker = worker
        worker.moveToThread(thread)

        queued = Qt.ConnectionType.QueuedConnection
        thread.started.connect(worker.run)
        worker.callback_invoke.connect(self._on_batch_processing_complete, queued)
        worker.error_occurred.connect(self._on_batch_processing_error, queued)
        worker.finished.connect(self._report_batch_outcome, queued)
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self._reset_batch_ui, queued)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self._reset_batch_ui, Qt.ConnectionType.QueuedConnection)

        thread.start()

    def _abort_processing(self):
        thread = getattr(self, "batch_processor_with_model_thread", None)
        if thread is not None:
            thread.requestInterruption()
            self.abort_button.setEnabled(False)

    @pyqtSlot(str, str)
    def _report_batch_outcome(self, outcome, detail):
        if outcome == "complete":
            heading = _("Batch processing complete.")
        elif outcome == "stopped":
            heading = _("Batch processing stopped.")
        else:
            heading = _("Batch processing aborted.")

        if self.files_with_errors:
            counts = _("{N} files processed, {M} with errors.").format(
                N=self.completed_files,
                M=self.files_with_errors,
            )
        else:
            counts = _("{N} files processed.").format(N=self.completed_files)

        messages = [heading, counts]
        if detail:
            if outcome == "complete":
                messages.append(_("Last one with {error_message}").format(
                    error_message=detail,
                ))
            else:
                messages.append(detail)

        self.status_updated.emit(" ".join(messages))

    @pyqtSlot()
    def _reset_batch_ui(self):
        thread = self.batch_processor_with_model_thread
        if thread is None or self.sender() is not thread:
            return

        thread.wait()
        thread.deleteLater()

        self.batch_processor_with_model_worker = None
        self.batch_processor_with_model_thread = None
        self.write_selected_button.show()
        self.write_all_button.show()
        self.abort_button.hide()
        self.progress_bar.hide()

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
        input_path_ui = DeFuse.get_ui_path(input_path)
        if success:
            status += str(input_path_ui) + _(" - Success")
        else:
            status += str(input_path_ui) + _(" - Failed: ") + str(message)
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
                    # DeFuse is slow and does not work on non-existing output files, just replace status
                    display_path = item.text()[4:]
                    item_text = f"{status} {display_path}" if self.show_output_path else f"{status} {output_path.name}"
                    item.setText(item_text)

                    # Emit signal to update output view if it shows this image
                    if success and exists:
                        main_window = self.window()
                        preview_panel = main_window.preview
                        view_mode = preview_panel.current_view_mode
                        displayed_output = preview_panel.current_output_path  # FUSE path
                        if view_mode == "output" and displayed_output == output_path:
                            self.file_selected.emit(input_path, output_path)
                    break

    @pyqtSlot(str, str, object)
    def _on_batch_processing_error(self, message, input_path, reply):
        """Handle batch processing error when autolevels was called with --model option and multiple input files"""
        decision = "abort"
        try:
            thread = self.batch_processor_with_model_thread
            if thread is None or thread.isInterruptionRequested():
                return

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

            clicked = msgBox.clickedButton()
            if clicked == continue_allButton:
                decision = "always_continue"
            elif clicked == continueButton:
                decision = "continue"
        finally:
            reply.set_result(decision)

    def get_processing_parameters(self) -> dict:
        """Get parameters needed for autolevels processing."""
        return {
            "folder": self.folder_path_portal,
            "files": self.file_filter.text() or "*.jpeg",
            "output_dir": self.output_dir_portal
        }
