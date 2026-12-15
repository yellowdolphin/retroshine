from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QScrollArea,
    QApplication,
    QHBoxLayout,
    QPushButton,
    QButtonGroup,
    QFrame
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QObject
from PyQt6.QtGui import QPixmap, QPalette
from pathlib import Path
from retroshine.utils.autolevels_wrapper import process_image
import tempfile
import threading


class PreviewWidget(QWidget):
    # Add a signal for status updates
    status_updated = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)  # maximize preview area

        # Create scrollable image area
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        # Set dark background for better image viewing
        palette = self.scroll_area.palette()
        palette.setColor(QPalette.ColorRole.Window, Qt.GlobalColor.darkGray)
        self.scroll_area.setPalette(palette)

        # Create image label
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setWidget(self.image_label)

        # Create view mode buttons
        self.view_buttons_layout = QHBoxLayout()

        # Create a separator
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)

        # Create button group for mutually exclusive selection
        self.view_button_group = QButtonGroup(self)

        # Create "Show" label
        show_label = QLabel("Show:")
        self.view_buttons_layout.addWidget(show_label)

        # Create the three buttons
        self.input_button = QPushButton("Input")
        self.input_button.setCheckable(True)
        self.preview_button = QPushButton("Preview")
        self.preview_button.setCheckable(True)
        self.output_button = QPushButton("Output")
        self.output_button.setCheckable(True)

        # Add buttons to button group
        self.view_button_group.addButton(self.input_button)
        self.view_button_group.addButton(self.preview_button)
        self.view_button_group.addButton(self.output_button)

        # Add buttons to layout
        self.view_buttons_layout.addWidget(self.input_button)
        self.view_buttons_layout.addWidget(self.preview_button)
        self.view_buttons_layout.addWidget(self.output_button)

        # Connect button signals
        self.input_button.clicked.connect(self._on_input_button_clicked)
        self.preview_button.clicked.connect(self._on_preview_button_clicked)
        self.output_button.clicked.connect(self._on_output_button_clicked)

        # Add widgets to layout
        layout.addWidget(self.scroll_area, stretch=1)
        layout.addWidget(separator)
        layout.addLayout(self.view_buttons_layout)

        self.current_file = None
        self.current_parameters = {}
        self.model = ModelWrapper()
        self.temp_dir = Path(tempfile.mkdtemp(prefix="retroshine_cache_"))
        print(f"Preview images will be cached in {self.temp_dir}")

        # Clean up any existing preview files from previous sessions
        #self._cleanup_temp_dir()
        # Not necessary, is called when setting model and mode params below.

        # Create cache for currently displayed preview image
        self.cached_pixmap = None

        # Track current view mode
        self.current_view_mode = "input"  # Default to input view
        self.input_button.setChecked(True)

        # Create preview processor for parameter-change triggered updates
        self.preview_processor = PreviewProcessor()
        self.preview_processor.processing_complete.connect(self._on_preview_processing_complete)

    def _on_input_button_clicked(self):
        """Handle input button click - switch to input view."""
        if self.current_view_mode == "input":
            return

        self.current_view_mode = "input"
        self._update_display_for_current_mode()

    def _on_preview_button_clicked(self):
        """Handle preview button click - switch to preview view."""
        if self.current_view_mode == "preview":
            return

        self.current_view_mode = "preview"
        self._update_display_for_current_mode()

    def _on_output_button_clicked(self):
        """Handle output button click - switch to output view."""
        if self.current_view_mode == "output":
            return

        self.current_view_mode = "output"
        self._update_display_for_current_mode()

    def _update_display_for_current_mode(self):
        """Update the display based on the current view mode."""
        if not self.current_file:
            return

        file_panel = self._find_file_panel()
        if not file_panel:
            return

        if self.current_view_mode == "input":
            # Show input file
            if isinstance(self.current_file, tuple):
                # We have an output file selected, find corresponding input
                output_path, _ = self.current_file
                output_idx = self._find_output_index(file_panel, output_path)
                if output_idx is not None:
                    input_item = file_panel.input_list.item(output_idx)
                    if input_item:
                        input_path = str(Path(file_panel.folder_path_portal) / input_item.text())
                        self._show_image(input_path)
            else:
                # We already have an input file selected
                self._show_image(self.current_file)

        elif self.current_view_mode == "preview":
            # Show preview
            if isinstance(self.current_file, tuple):
                # We have an output file selected
                output_path, exists = self.current_file
                preview_path = self._get_preview_path(output_path)
                if preview_path and preview_path.exists():
                    self._show_image(str(preview_path))
                else:
                    # Generate preview
                    self._show_processing(output_path)
            else:
                # We have an input file selected, find corresponding output
                input_path = self.current_file
                for i in range(file_panel.input_list.count()):
                    item = file_panel.input_list.item(i)
                    if str(Path(file_panel.folder_path_portal) / item.text()) == input_path:
                        output_item = file_panel.output_list.item(i)
                        if output_item:
                            output_path = output_item.data(Qt.ItemDataRole.UserRole)
                            preview_path = self._get_preview_path(output_path)
                            if preview_path and preview_path.exists():
                                self._show_image(str(preview_path))
                            else:
                                # Generate preview
                                self._show_processing(output_path)
                        break

        elif self.current_view_mode == "output":
            # Show output file
            if isinstance(self.current_file, tuple):
                # We have an output file selected
                output_path, exists = self.current_file
                if exists:
                    self._show_image(output_path)
                else:
                    self.status_updated.emit(f"Output file does not exist yet: {output_path}")
                    self.image_label.clear()
            else:
                # We have an input file selected, find corresponding output
                input_path = self.current_file
                for i in range(file_panel.input_list.count()):
                    item = file_panel.input_list.item(i)
                    if str(Path(file_panel.folder_path_portal) / item.text()) == input_path:
                        output_item = file_panel.output_list.item(i)
                        if output_item:
                            output_path = output_item.data(Qt.ItemDataRole.UserRole)
                            if Path(output_path).exists():
                                self._show_image(output_path)
                            else:
                                self.status_updated.emit(f"Output file does not exist yet: {output_path}")
                                self.image_label.clear()
                        break

    def _cleanup_temp_dir(self):
        """Clean up the temporary directory by removing all preview files."""
        # Create the directory if it doesn't exist
        self.temp_dir.mkdir(exist_ok=True)

        # Remove all files in the directory
        try:
            for file_path in self.temp_dir.glob('*'):
                if file_path.is_file():
                    try:
                        file_path.unlink()
                    except Exception as e:
                        print(f"Could not delete preview file {file_path}: {e}")
        except Exception as e:
            print(f"Error cleaning up temporary directory: {e}")
        print("Preview images purged.")


    def _get_preview_path(self, output_path: str) -> Path:
        """Generate preview path from output path.

        DANGER: Returns None if input_path cannot be inferred.
        DANGER: All preview images have output_suffix '_al.jpg'."""
        output_path = Path(output_path)
        # print(f"Getting preview path for output: {output_path}")

        # Find the corresponding input file from the file management panel
        file_panel = self._find_file_panel()
        if not file_panel:
            self.status_updated.emit("Error: Could not access file management panel")
            return None

        # Get the output list index
        output_idx = self._find_output_index(file_panel, output_path)
        if output_idx is None:
            self.status_updated.emit("Error: Could not find output file in list")
            return None

        # Get corresponding input file at same index
        input_item = file_panel.input_list.item(output_idx)
        if not input_item:
            self.status_updated.emit("Error: Could not find corresponding input file")
            return None

        input_path = Path(input_item.text())  # This is already relative to folder
        # print(f"Found corresponding input path: {input_path}")

        preview_path = self.temp_dir / (input_path.stem + '_al.jpg')
        # print(f"Preview path: {preview_path}")
        return preview_path

    def update_preview(self, file_info):
        # Update current file
        if isinstance(file_info, tuple):
            # Output file selected: (path, exists)
            self.current_file = file_info

            # Find corresponding input file and select it
            file_panel = self._find_file_panel()
            if file_panel:
                output_path, _ = file_info
                output_idx = self._find_output_index(file_panel, output_path)
                if output_idx is not None:
                    # Select the corresponding input file without triggering signals
                    file_panel.input_list.blockSignals(True)
                    file_panel.input_list.setCurrentRow(output_idx)
                    file_panel.input_list.blockSignals(False)
        else:
            # Input file selected (absolute path)
            self.current_file = file_info

            # Find corresponding output file and select it
            file_panel = self._find_file_panel()
            if file_panel:
                input_path = file_info
                # Find the index of this input file
                for i in range(file_panel.input_list.count()):
                    item = file_panel.input_list.item(i)
                    if str(Path(file_panel.folder_path_portal) / item.text()) == input_path:
                        # Select the corresponding output file without triggering signals
                        file_panel.output_list.blockSignals(True)
                        file_panel.output_list.setCurrentRow(i)
                        file_panel.output_list.blockSignals(False)
                        break

        # Update display based on current mode
        self._update_display_for_current_mode()

    def _show_image(self, path):
        if not Path(path).exists():
            self.status_updated.emit(f"Error: File not found - {path}")
            self.image_label.clear()
            return

        pixmap = QPixmap(path)
        if pixmap.isNull():
            self.status_updated.emit(f"Error: Could not load image - {path}")
            self.image_label.clear()
            return
        self.cached_pixmap = pixmap  # cache for resize

        # Scale pixmap to fit viewport while maintaining aspect ratio
        scaled_pixmap = pixmap.scaled(
            self.scroll_area.viewport().size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        self.image_label.setPixmap(scaled_pixmap)
        self.status_updated.emit(f"Showing: {path}")

    def _resize_preview(self):
        # Skip if nothing is displayed or pixmap is not cached
        label_pixmap = self.image_label.pixmap()
        cached_pixmap = self.cached_pixmap
        if (cached_pixmap is None or cached_pixmap.isNull() or
             label_pixmap is None or  label_pixmap.isNull()):
            return

        scaled_pixmap = cached_pixmap.scaled(
            self.scroll_area.viewport().size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )
        self.image_label.setPixmap(scaled_pixmap)

    def _show_processing(self, output_path):
        """Start processing an image but keep showing existing preview until new one is ready.

        DANGER: Ignore custom suffix, use output_suffix '_al.jpg' for all preview images."""
        # Update status but don't clear the current image
        self.status_updated.emit(f"Processing preview for: {output_path}...")

        # Find the corresponding input file from the file management panel
        file_panel = self._find_file_panel()
        if not file_panel:
            self.status_updated.emit("Error: Could not access file management panel")
            return

        # Get the output list index
        output_idx = self._find_output_index(file_panel, output_path)
        if output_idx is None:
            self.status_updated.emit("Error: Could not find output file in list")
            return

        # Get corresponding input file at same index
        input_item = file_panel.input_list.item(output_idx)
        if not input_item:
            self.status_updated.emit("Error: Could not find corresponding input file")
            return

        input_path = input_item.text()  # This is already relative to folder

        # Make a copy of current parameters to ensure we can detect changes
        current_params_copy = self.current_parameters.copy()

        # Process the image asynchronously using the preview processor instead of AsyncProcessor
        self.preview_processor.process_preview(
            process_image,
            input_path,
            file_panel.folder_path_portal,
            current_params_copy,
            output_folder=str(self.temp_dir),
            output_suffix='_al.jpg',
            loaded_model=self.model.loaded_model
        )

    def _on_preview_processing_complete(self, input_path, success, message=None, params_used=None):
        """Called when a preview processing task completes."""
        # print("=" * 50)
        # print(f"*** HANDLER CALLED: Preview processing complete for: {input_path}, success: {success}, message: {message}")
        # print("=" * 50)

        # Check if parameters have changed during processing
        if params_used is not None and self.current_parameters != params_used:
            # print("Parameters changed during processing. Regenerating preview with current parameters.")

            # Get file panel and output path
            file_panel = self._find_file_panel()
            if not file_panel:
                print("Error: Could not access file management panel")
                return

            # Find output path for this input file
            output_path = None
            for i in range(file_panel.input_list.count()):
                item = file_panel.input_list.item(i)
                if item.text() == input_path:
                    output_item = file_panel.output_list.item(i)
                    if output_item:
                        output_path = output_item.data(Qt.ItemDataRole.UserRole)
                    break

            if output_path and self.current_view_mode == "preview":
                # Regenerate preview with current parameters
                self._show_processing(output_path)
                return

        # Get file panel to identify currently selected file
        file_panel = self._find_file_panel()
        if not file_panel:
            print("Error: Could not access file management panel for output_files_list")
            return

        # Find the index of the input file that was just processed
        input_idx = None
        for i in range(file_panel.input_list.count()):
            item = file_panel.input_list.item(i)
            if item.text() == input_path:
                input_idx = i
                break

        if input_idx is None:
            print(f"Warning: Could not find input path {input_path} in file list")
            return

        # Get the corresponding output file
        output_item = file_panel.output_list.item(input_idx)
        if not output_item:
            print(f"Warning: No corresponding output item for index {input_idx}")
            return

        output_path = output_item.data(Qt.ItemDataRole.UserRole)
        # print(f"Corresponding output path: {output_path}")

        # Check if this is the preview for our current file
        current_input_path = None
        if isinstance(self.current_file, tuple):
            # We have an output file selected, find corresponding input
            current_output_path, _ = self.current_file
            output_idx = self._find_output_index(file_panel, current_output_path)
            if output_idx is not None:
                input_item = file_panel.input_list.item(output_idx)
                if input_item:
                    current_input_path = input_item.text()
        else:
            # We have an input file selected
            for i in range(file_panel.input_list.count()):
                item = file_panel.input_list.item(i)
                if str(Path(file_panel.folder_path_portal) / item.text()) == self.current_file:
                    current_input_path = item.text()
                    break

        # print(f"Current input path: {current_input_path}")
        # print(f"Current view mode: {self.current_view_mode}")

        # If this is the preview for our current file and we're in preview mode, update the display
        if current_input_path == input_path and success:
            # print(f"Match found! Updating preview display for {input_path}")
            if self.current_view_mode == "preview":
                preview_path = self._get_preview_path(output_path)
                # print(f"Preview path: {preview_path}, exists: {preview_path and preview_path.exists()}")
                if preview_path and preview_path.exists():
                    self._show_image(str(preview_path))
                    if message:
                        self.status_updated.emit(message)
                    else:
                        self.status_updated.emit(f"Preview generated for: {output_path}")
                else:
                    # Why success and message "Processing complete" but preview file does not exist?
                    print(f"Warning: Preview file does not exist at {preview_path}")
                    self.status_updated.emit(f"Processing failed, no preview for {input_path}.")

        # Update status if this is for our current file
        if current_input_path == input_path:
            if not success and message:
                self.status_updated.emit(f"Error: {message}")

        # Check if parameters have changed
        if params_used and self.current_parameters != params_used:
            # print(f"Parameters have changed. Regenerating preview for: {output_path}")
            self._show_processing(output_path)

    def _on_processing_complete(self, input_path, success, message=None):
        """Called when a background processing task completes.

        Updates preview if all of these apply:
            - currently selected file is in output list
            - preview of currently selected file coincides with generated file
            - success
            - generated file is a preview (not a final output)
        Emit status if all of these apply:
            - currently selected file is in output list
            - preview of currently selected file coincides with generated file
        """
        # print(f"preview_widget._on_processing_complete: input_path: {input_path} ({type(input_path)})")

        # Is the completed file (still) selected?
        if not self.current_file:
            self.status_updated.emit('Select input or output file to display')
            print('WARNING: A file was processed but no input or output file is selected!')
            return
        # print(f"selected: {self.current_file} ({type(self.current_file)})")

        # Get list of output files from the file management panel
        file_panel = self._find_file_panel()
        if not file_panel:
            print("Error: Could not access file management panel for output_files_list")
            return

        # Find the index of the input file that was just processed
        input_idx = None
        for i in range(file_panel.input_list.count()):
            item = file_panel.input_list.item(i)
            if item.text() == input_path:
                input_idx = i
                break

        if input_idx is None:
            return

        # Get the corresponding output file
        output_item = file_panel.output_list.item(input_idx)
        if not output_item:
            return

        output_path = output_item.data(Qt.ItemDataRole.UserRole)

        # Check if this is the preview for our current file
        current_input_path = None
        if isinstance(self.current_file, tuple):
            # We have an output file selected, find corresponding input
            current_output_path, _ = self.current_file
            output_idx = self._find_output_index(file_panel, current_output_path)
            if output_idx is not None:
                input_item = file_panel.input_list.item(output_idx)
                if input_item:
                    current_input_path = input_item.text()
        else:
            # We have an input file selected
            current_input_path = Path(self.current_file).name
            for i in range(file_panel.input_list.count()):
                item = file_panel.input_list.item(i)
                if str(Path(file_panel.folder_path_portal) / item.text()) == self.current_file:
                    current_input_path = item.text()
                    break

        # If this is the preview for our current file and we're in preview mode, update the display
        if current_input_path == input_path and success:
            if self.current_view_mode == "preview":
                preview_path = self._get_preview_path(output_path)
                if preview_path and preview_path.exists():
                    self._show_image(str(preview_path))
                    if message:
                        self.status_updated.emit(message)
                    else:
                        self.status_updated.emit(f"Preview generated for: {output_path}")

        # Update status if this is for our current file
        if current_input_path == input_path:
            if not success and message:
                self.status_updated.emit(f"Error: {message}")

    def _find_file_panel(self):
        """Find the FileManagementPanel instance in the application."""
        # Try to get the main window from active window
        main_window = QApplication.activeWindow()

        # If that fails, try to find it by traversing the widget hierarchy
        if not main_window or not hasattr(main_window, 'file_panel'):
            # Walk up the parent chain to find the main window
            parent = self.parent()
            while parent:
                if hasattr(parent, 'file_panel'):
                    return parent.file_panel
                parent = parent.parent()

        # If we got a valid main window with file_panel, return it
        if main_window and hasattr(main_window, 'file_panel'):
            return main_window.file_panel

        return None

    def _find_output_index(self, file_panel, output_path):
        """Find the index of the output file in the output list."""
        for i in range(file_panel.output_list.count()):
            item = file_panel.output_list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == str(output_path):
                return i
        return None

    def _get_output_files_list(self, file_panel):
        output_paths = []
        for i in range(file_panel.output_list.count()):
            item = file_panel.output_list.item(i)
            output_paths.append(item.data(Qt.ItemDataRole.UserRole))
        return output_paths

    def update_parameters(self, params):
        """Update processing parameters and regenerate any active preview."""
        # Check if parameters actually changed
        if self.current_parameters != params:
            self.current_parameters = params.copy()  # Make a copy

            # Purge the temporary directory of (now outdated) preview files
            self._cleanup_temp_dir()

            # If currently in preview mode, regenerate the preview
            if self.current_view_mode == "preview" and self.current_file:
                file_panel = self._find_file_panel()
                if not file_panel:
                    return

                # Get the corresponding output path
                output_path = None
                if isinstance(self.current_file, tuple):
                    # We already have an output file selected
                    output_path, _ = self.current_file
                else:
                    # We have an input file selected, find corresponding output
                    input_path = self.current_file
                    for i in range(file_panel.input_list.count()):
                        item = file_panel.input_list.item(i)
                        if str(Path(file_panel.folder_path_portal) / item.text()) == input_path:
                            output_item = file_panel.output_list.item(i)
                            if output_item:
                                output_path = output_item.data(Qt.ItemDataRole.UserRole)
                            break

                if output_path:
                    # Show processing and regenerate preview
                    self._show_processing(output_path)

    def load_model(self, file_path):
        # print(f"loading free curve model {file_path}...")
        self.model.load(file_path)
        print("Model loaded.")

    def resizeEvent(self, event):
        super().resizeEvent(event)

        # Adjust size of any displayed preview
        self._resize_preview()

    def closeEvent(self, event):
        """Clean up when the widget is closed."""
        self.preview_processor.shutdown()
        super().closeEvent(event)


class PreviewProcessor(QObject):
    # Signal emitted when processing is complete
    processing_complete = pyqtSignal(str, bool, str, dict)  # path, success, message, params_used

    def __init__(self):
        super().__init__()
        self.lock = threading.Lock()
        self.processing = False

    def process_preview(self, process_func, input_path, input_folder, params,
                        output_folder, output_suffix, loaded_model):
        """Process a preview task on a background thread."""
        # If already processing, don't start another thread
        with self.lock:
            if self.processing:
                return
            self.processing = True

        # Make local copies for thread safety
        _process_func = process_func
        _input_path = input_path
        _input_folder = input_folder
        _params = params.copy() if params else {}
        _output_folder = output_folder
        _output_suffix = output_suffix

        # Use QThread directly to ensure proper Qt signal handling
        class WorkerThread(QThread):
            def __init__(self, parent):
                super().__init__(parent)
                self.parent = parent

            def run(self):
                success = False
                message = ""
                try:
                    # print(f"Processing preview for: {_input_path}")
                    result = _process_func(
                        _input_path,
                        _input_folder,
                        _params,
                        output_folder=_output_folder,
                        output_suffix=_output_suffix,
                        loaded_model=loaded_model,
                    )
                    # print(f"Processing completed with result: {result}")

                    if isinstance(result, tuple) and len(result) == 2:
                        success, message = result
                    else:
                        success = bool(result)
                        message = "Preview generated successfully" if success else "Failed to generate preview"
                except Exception as e:
                    print(f"Exception during preview processing: {str(e)}")
                    success = False
                    message = str(e)
                finally:
                    # print(f"Thread finished, emitting signal for {_input_path}, success: {success}")
                    # Emit directly from the QThread, including the parameters used
                    self.parent.processing_complete.emit(_input_path, success, message, _params)
                    self.parent._processing_done()

        # Create and start thread
        self.worker_thread = WorkerThread(self)
        self.worker_thread.start()

    def _processing_done(self):
        """Mark processing as done."""
        with self.lock:
            self.processing = False

    def shutdown(self):
        """Wait for any running threads to complete."""
        if hasattr(self, 'worker_thread') and self.worker_thread.isRunning():
            self.worker_thread.wait()


class ModelWrapper(QObject):
    modelChanged = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._model = None

    def load(self, model_path):
        from autolevels.inference import get_model

        self._model = get_model(model_path)
        self.modelChanged.emit()

    def clear(self):
        self._model = None
        self.modelChanged.emit()

    @property
    def loaded_model(self):
        return self._model
