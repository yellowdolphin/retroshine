import tempfile
import threading
import gettext
import h5py
import numpy as np
from PIL import Image

from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QScrollArea,
    QHBoxLayout,
    QPushButton,
    QButtonGroup,
    QFrame
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QObject, QLocale
from PyQt6.QtGui import QPixmap, QPalette, QImage
from pathlib import Path
from retroshine.utils.autolevels_wrapper import process_image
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

        # Create image display (QLabel with QPixmap)
        self.image_display = QLabel()
        self.image_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setWidget(self.image_display)

        # Create view mode buttons
        self.view_buttons_layout = QHBoxLayout()

        # Create a separator
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)

        # Create button group for mutually exclusive selection
        self.view_button_group = QButtonGroup(self)

        # Create "Show" label
        show_label = QLabel(_("Show:"))
        self.view_buttons_layout.addWidget(show_label)

        # Create the three buttons
        self.input_button = QPushButton(_("Original"))
        self.input_button.setCheckable(True)
        self.preview_button = QPushButton(_("Preview"))
        self.preview_button.setCheckable(True)
        self.output_button = QPushButton(_("Output"))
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
        self.exported_curves = self.temp_dir / '.autolevels_exported_curves.h5'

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
        control_panel = self._find_control_panel()
        if not (file_panel and control_panel):
            return

        if self.current_view_mode == "input":
            # Get input_path
            if isinstance(self.current_file, tuple):
                # We have an output file selected, find corresponding input
                output_path, __ = self.current_file
                output_idx = self._find_output_index(file_panel, output_path)
                if output_idx is None:
                    print(f"Error: no output item found for output file {output_path}")
                    return
                input_item = file_panel.input_list.item(output_idx)
                if input_item is None:
                    print(f"Error: no input item found for output file {output_path}")
                    return
                input_path = str(Path(file_panel.folder_path_portal) / input_item.text())
            else:
                # We already have an input file selected
                input_path = self.current_file

            # Show input image, clear curves, plot histogram
            curve_plot = control_panel.curve_plot
            for plot_data_item in curve_plot[3:6]:
                plot_data_item.setData([])
            if Path(input_path).exists():
                self._show_image(input_path)
                for plot_data_item, idx in zip(curve_plot[:3], (2, 0, 1)):
                    plot_data_item.setData(range(-1, 256), self.histograms[idx])
            else:
                self.status_updated.emit(
                    _("Input file does not exist anymore: {path}").format(path=input_path))
                self.image_display.clear()
                for plot_data_item in curve_plot[:3]:
                    plot_data_item.setData([])

        elif self.current_view_mode == "preview":
            # Get preview_path
            if isinstance(self.current_file, tuple):
                # We have an output file selected
                output_path, exists = self.current_file
                preview_path = self._get_preview_path(output_path)
            else:
                # We have an input file selected, find corresponding output
                input_path = self.current_file
                for i in range(file_panel.input_list.count()):
                    item = file_panel.input_list.item(i)
                    if str(Path(file_panel.folder_path_portal) / item.text()) == input_path:
                        output_item = file_panel.output_list.item(i)
                        break
                else:
                    print(f"Error: no output item found for input file {input_path}")
                    return
                output_path = output_item.data(Qt.ItemDataRole.UserRole)
                preview_path = self._get_preview_path(output_path)

            if preview_path.exists() and str(preview_path) in control_panel.curves_cache:
                # Show cached preview, curves, histograms for preview image
                self._show_image(str(preview_path))
                curve_plot = control_panel.curve_plot
                curves = control_panel.curves_cache[str(preview_path)]

                # Plot histograms and curves in order Blue, Red, Green
                for plot_data_item, idx in zip(curve_plot[:3], (2, 0, 1)):
                    plot_data_item.setData(range(-1, 256), self.histograms[idx])
                for plot_data_item, idx in zip(curve_plot[3:6], (2, 0, 1)):
                    plot_data_item.setData(curves[idx])
            else:
                # Generate preview
                self._show_processing(output_path)

        elif self.current_view_mode == "output":
            # Get output_path
            if isinstance(self.current_file, tuple):
                # We have an output file selected
                output_path, exists = self.current_file
            else:
                # We have an input file selected, find corresponding output file
                input_path = self.current_file
                for i in range(file_panel.input_list.count()):
                    item = file_panel.input_list.item(i)
                    if str(Path(file_panel.folder_path_portal) / item.text()) == input_path:
                        output_item = file_panel.output_list.item(i)
                        break
                else:
                    print(f"Error: no output item found for input file {input_path}")
                    return
                output_path = output_item.data(Qt.ItemDataRole.UserRole)

            # Show output image, clear curves, plot histogram
            curve_plot = control_panel.curve_plot
            for plot_data_item in curve_plot[3:6]:
                plot_data_item.setData([])
            if Path(output_path).exists():
                self._show_image(output_path)
                for plot_data_item, idx in zip(curve_plot[:3], (2, 0, 1)):
                    plot_data_item.setData(range(-1, 256), self.histograms[idx])
            else:
                self.status_updated.emit(
                    _("Output file does not exist yet: {path}").format(path=output_path))
                self.image_display.clear()
                for plot_data_item in curve_plot[:3]:
                    plot_data_item.setData([])

    def _cleanup_temp_dir(self, rmdir=False):
        """Clean up the temporary directory by removing all preview files."""
        # Create the directory if it doesn't exist
        if not rmdir:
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
        # print("Preview images purged.")

        if rmdir:
            try:
                self.temp_dir.rmdir()
            except Exception as e:
                print(f"Error removing temporary directory: {e}")

    def _get_preview_path(self, output_path: str) -> Path:
        """Generate preview path from output path.

        DANGER: Returns None if input_path cannot be inferred.
        DANGER: All preview images have output_suffix '_al.jpg'."""
        output_path = Path(output_path)
        # print(f"Getting preview path for output: {output_path}")

        # Find the corresponding input file from the file management panel
        file_panel = self._find_file_panel()
        if not file_panel:
            self.status_updated.emit(_("Error: Could not access file management panel"))
            return None

        # Get the output list index
        output_idx = self._find_output_index(file_panel, output_path)
        if output_idx is None:
            self.status_updated.emit(_("Error: Could not find output file in list"))
            return None

        # Get corresponding input file at same index
        input_item = file_panel.input_list.item(output_idx)
        if not input_item:
            self.status_updated.emit(_("Error: Could not find corresponding input file"))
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
                output_path, __ = file_info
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

    @staticmethod
    def _qpixmap_from_pil(pil_image: Image.Image) -> QPixmap:
        """
        Converts a PIL Image object into a PyQt6 QPixmap object.

        :param pil_image: The PIL Image object to convert.
        :return: A PyQt6 QPixmap object.
        """
        # 1. Ensure the image is in a standard format (e.g., RGB or RGBA)
        # This step is often necessary for reliable conversion, especially from
        # images with palettes (P) or grayscale (L).
        if pil_image.mode not in ('RGB', 'RGBA'):
            # Convert to an RGBA copy to handle transparency, if needed
            pil_image = pil_image.convert('RGBA')

        # 2. Get the raw image data
        # Use io.BytesIO to save the image data temporarily in memory as a PNG.
        # This is a robust way to handle the conversion across different PIL modes
        # and ensures that Qt's QImage.loadFromData can interpret it correctly.
        from io import BytesIO
        img_byte_arr = BytesIO()
        # Save the PIL image to the in-memory buffer as a PNG
        pil_image.save(img_byte_arr, format='PNG')

        # Get the bytes from the buffer
        image_data = img_byte_arr.getvalue()

        # 3. Create a QImage from the raw data
        qimage = QImage()
        # Load the PNG data into the QImage
        qimage.loadFromData(image_data)

        # 4. Create a QPixmap from the QImage
        qpixmap = QPixmap.fromImage(qimage)

        return qpixmap

    def _show_image(self, path):
        if not Path(path).exists():
            self.status_updated.emit(_("Error: File not found: {path}").format(path=path))
            self.image_display.clear()
            return

        pixmap = QPixmap(path)
        if pixmap.isNull():
            # Try loading with PIL, resize preview to avoid limit of QPixmap (256 MB)
            # The limit for input/output is set in autolevels (PIL MAX_IMAGE_PIXELS)
            print(f"Could not load image {path} with QPixmap, trying PIL.")
            try:
                with Image.open(path) as pil_image:
                    if pil_image.width * pil_image.height > 18662400:
                        # Resize to max of 4320 x 4320 (8K screen height)
                        if pil_image.width > pil_image.height:
                            new_width = 4320
                            new_height = new_width * pil_image.height // pil_image.width
                        else:
                            new_height = 4320
                            new_width = new_height * pil_image.width // pil_image.height
                        pil_image = pil_image.resize((new_width, new_height))
                    pixmap = self._qpixmap_from_pil(pil_image)
            except Exception as e:
                print(f"Error loading image: {e}")
                pixmap = None

            if not pixmap or pixmap.isNull():
                self.status_updated.emit(_("Error: Could not load image {path}").format(path=path))
                self.image_display.clear()
                return
        self.cached_pixmap = pixmap  # cache for resize

        # Scale pixmap to fit viewport while maintaining aspect ratio
        scaled_pixmap = pixmap.scaled(
            self.scroll_area.viewport().size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        if scaled_pixmap.width() * scaled_pixmap.height() < pixmap.width() * pixmap.height():
            self._calculate_histogram(scaled_pixmap)
        else:
            self._calculate_histogram(pixmap)
        self.image_display.setPixmap(scaled_pixmap)
        self.status_updated.emit(_("Showing {filename}").format(filename=path))

    def _resize_preview(self):
        # Skip if nothing is displayed or pixmap is not cached
        display_pixmap = self.image_display.pixmap()
        cached_pixmap = self.cached_pixmap
        if (cached_pixmap is None or cached_pixmap.isNull() or
            display_pixmap is None or display_pixmap.isNull()):
            return

        scaled_pixmap = cached_pixmap.scaled(
            self.scroll_area.viewport().size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )
        self.image_display.setPixmap(scaled_pixmap)

    def _calculate_histogram(self, pixmap):
        """Return an RGB histogram of a QImage, shape (3, 256)."""
        q_image = pixmap.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        ptr = q_image.bits()
        ptr.setsize(q_image.width() * q_image.height() * 4)  # make the sip.voidptr behave as a bytes-like object

        # copy the data into numpy-managed memory
        image = np.frombuffer(bytes(ptr), np.uint8).copy()  # crashes if q_image has already been garbage-collected
        image = image.reshape(q_image.height(), q_image.width(), 4)[..., :3]  # prevent q_image from being garbage collected

        try:
            histograms = np.array(Image.fromarray(image).histogram()).reshape(3, 256)
        except Exception as e:
            print(f"PIL histogram failed ({e}), using Numpy instead")
            histograms = []
            for channel in range(3):
                histograms.append(np.histogram(image[:, :, channel], bins=256, range=(0, 256))[0])
            histograms = np.stack(histograms, axis=0)

        self.histograms = histograms / histograms.max()  # normalize to peak at 1

    def _show_processing(self, output_path):
        """Start processing an image but keep showing existing preview until new one is ready.

        DANGER: Ignore custom suffix, use output_suffix '_al.jpg' for all preview images."""
        # Update status but don't clear the current image
        self.status_updated.emit(_("Processing preview for {filename}").format(filename=output_path))

        # Find the corresponding input file from the file management panel
        file_panel = self._find_file_panel()
        if not file_panel:
            self.status_updated.emit(_("Error: Could not access file management panel"))
            return

        # Get the output list index
        output_idx = self._find_output_index(file_panel, output_path)
        if output_idx is None:
            self.status_updated.emit(_("Error: Could not find output file in list"))
            return

        # Get corresponding input file at same index
        input_item = file_panel.input_list.item(output_idx)
        if not input_item:
            self.status_updated.emit(_("Error: Could not find corresponding input file"))
            return

        input_path = input_item.text()  # This is already relative to folder

        # Make a copy of current parameters to ensure we can detect changes
        current_params_copy = self.current_parameters.copy()

        # Make sure .autolevels_exported_curves.h5 exists
        self.exported_curves.touch(exist_ok=True)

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

        # Check if we are still in preview mode
        if self.current_view_mode != "preview":
            return

        # Check if parameters have changed during processing
        if params_used is not None and self.current_parameters != params_used:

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

        # Check if this is the preview for our current file
        current_input_path = None
        if isinstance(self.current_file, tuple):
            # We have an output file selected, find corresponding input
            current_output_path, __ = self.current_file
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

        # If this is the preview for our current file and we're in preview mode, update the display
        if current_input_path == input_path and success:
            if self.current_view_mode == "preview":
                preview_path = self._get_preview_path(output_path)
                if preview_path and preview_path.exists():
                    self._show_image(str(preview_path))
                    if message:
                        self.status_updated.emit(message)
                    else:
                        self.status_updated.emit(_("Preview generated for") + output_path)
                else:
                    # Why success and message "Processing complete" but preview file does not exist?
                    print(f"Warning: Preview file does not exist at {preview_path}")
                    self.status_updated.emit(f"Processing failed, no preview for {input_path}.")

        # If this is the preview for our current file, update curve_plot
        if current_input_path == input_path and success:
            control_panel = self._find_control_panel()
            curve_plot = control_panel.curve_plot
            gamma = control_panel.gamma_spin.value()
            gamma_r = control_panel.gamma_r_spin.value() * gamma
            gamma_g = control_panel.gamma_g_spin.value() * gamma
            gamma_b = control_panel.gamma_b_spin.value() * gamma
            gamma = 1 / np.array([gamma_r, gamma_g, gamma_b], dtype=np.float32)[:, None]
            if control_panel.automatic_curve_correction.isChecked():
                # Update with last AutoLevels curves
                with h5py.File(str(self.exported_curves), 'r') as hdf_file:
                    curves = np.array(hdf_file['001'])[-3:]
                # Exported curves from autolevels are missing gamma correction
                curves = np.power(curves, gamma)

            else:
                # Update with manual gamma curves
                blackpoint, target_black, whitepoint, target_white = self.preview_processor.black_white_points

                # Make target black/white points gamma-agnostic
                black = 255 * np.power(target_black / 255, 1 / gamma)
                white = 255 * np.power(target_white / 255, 1 / gamma)

                shift = (blackpoint - black) * white / (white - black)
                stretch_factor = white / np.clip(whitepoint - shift, 0, None)  # inf handled gracefully

                curves = np.tile(np.arange(256, dtype=np.float32), (3, 1))
                curves = (curves - shift) * stretch_factor
                #if (shift < 0).any():
                #    # small gamma results in a low black point => upper limit for target_black!
                #    channels = [name for name, s in zip('RGB', shift) if s < 0]
                #    print(f'{fn} WARNING: lower black point or increase gamma for channel(s)', *channels)

                curves = np.clip(curves / 255, 0, 1)
                curves = np.power(curves, gamma)

            # Cache curves for this preview image
            preview_path = self._get_preview_path(output_path)
            control_panel.curves_cache[str(preview_path)] = curves

            # Plot histograms and curves in order Blue, Red, Green
            for plot_data_item, idx in zip(curve_plot[:3], (2, 0, 1)):
                plot_data_item.setData(range(-1, 256), self.histograms[idx])
            for plot_data_item, idx in zip(curve_plot[3:6], (2, 0, 1)):
                plot_data_item.setData(curves[idx])

        # Update status if this is for our current file
        if current_input_path == input_path:
            if not success and message:
                self.status_updated.emit(_("Error: {message}").format(message=message))

        # Check if parameters have changed
        if params_used and self.current_parameters != params_used:
            # print(f"Parameters have changed. Regenerating preview for: {output_path}")
            self._show_processing(output_path)

    def _find_file_panel(self):
        """Find the FileManagementPanel instance in the application."""
        # Try to get the main window from active window
        main_window = self.window()

        # If we got a valid main window with file_panel, return it
        if main_window and hasattr(main_window, 'file_panel'):
            return main_window.file_panel

        # Might be obsolete: Walk up the parent chain to find the main window
        if not main_window:
            print("DEBUG: no self.window, searching file_panel in parents")
        else:
            print("DEBUG: self.window has no file_panel")
        parent = self.parent()
        while parent:
            if hasattr(parent, 'file_panel'):
                return parent.file_panel
            parent = parent.parent()

    def _find_control_panel(self):
        """Find the ControlPanel instance in the application."""
        main_window = self.window()

        # If we got a valid main window with control_panel, return it
        if main_window and hasattr(main_window, 'control_panel'):
            return main_window.control_panel

        # Might be obsolete: Walk up the parent chain to find the main window
        if not main_window:
            print("DEBUG: no self.window, searching control_panel in parents")
        else:
            print("DEBUG: self.window has no control_panel")
        parent = self.parent()
        while parent:
            if hasattr(parent, 'control_panel'):
                return parent.control_panel
            parent = parent.parent()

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
                    output_path, __ = self.current_file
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
        self.black_white_points = np.array([[0, 0, 0], [0, 0, 0], [255, 255, 255], [255, 255, 255]])[:, :, None]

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

        def preview_callback(*args):
            """Send black and white points from AutoLevels callback message to curve plotter."""
            if len(args) < 2 or not args[1]:
                # AutoLevels failed
                return

            # Extract black/white points/targets from 2nd and 3rd item of callback message
            self.black_white_points = np.array([[0, 0, 0], [0, 0, 0], [255, 255, 255], [255, 255, 255]])[:, :, None]
            for part in args[2][1:]:
                point, target = part.split('point: [')[1].split('] -> [')
                point = [int(s) for s in point.lstrip(' ').split()]
                target = [int(s) for s in target.rstrip(' ]').split()]
                if 'black point: [' in part:
                    self.black_white_points[0, :, 0] = point   # blackpoint
                    self.black_white_points[1, :, 0] = target  # target_black
                else:
                    self.black_white_points[2, :, 0] = point   # whitepoint
                    self.black_white_points[3, :, 0] = target  # target_white

        # Use QThread directly to ensure proper Qt signal handling
        class WorkerThread(QThread):
            def __init__(self, parent):
                super().__init__(parent)
                self.parent = parent

            def run(self):
                success = False
                message = ""
                try:
                    result = _process_func(
                        _input_path,
                        _input_folder,
                        _params,
                        output_folder=_output_folder,
                        output_suffix=_output_suffix,
                        loaded_model=loaded_model,
                        callback=preview_callback,
                    )
                    if isinstance(result, tuple) and len(result) == 2:
                        success, message = result
                    else:
                        success = bool(result)
                        message = _("Preview generated successfully") if success else _("Failed to generate preview")
                except Exception as e:
                    print(f"Exception during preview processing: {str(e)}")
                    success = False
                    message = str(e)
                finally:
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
