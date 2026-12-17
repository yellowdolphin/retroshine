import os
from types import SimpleNamespace
from pathlib import Path
import tempfile
import threading
import h5py
import math
import numpy as np
from PIL import Image, ImageCms
import imageio.v3 as iio
import lcms2
import cv2

from retroshine.i18n import _
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QScrollArea,
    QHBoxLayout,
    QPushButton,
    QButtonGroup,
    QFrame,
    QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QObject, QSize
from PyQt6.QtGui import QPixmap, QPalette, QImage, QColorSpace
from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen

from retroshine.utils.autolevels_wrapper import process_image
from retroshine.utils.session import DeFuse
from retroshine.custom.icon_button import IconButton


QIMAGE_FORMAT_TABLE = {
    (1, 1): QImage.Format.Format_Grayscale8,
    (1, 3): QImage.Format.Format_RGB888,
    (1, 4): QImage.Format.Format_RGBA8888,
    (2, 1): QImage.Format.Format_Grayscale16,
    (2, 3): QImage.Format.Format_RGBX64,
    (2, 4): QImage.Format.Format_RGBA64,
}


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

        # Image display with Region Of Interest overlay
        self.image_display = RoiLabel()
        self.scroll_area.setWidget(self.image_display)

        # Region Of Interest, synchronized with the displayed overlay
        self.roi = self.image_display.roi  # x0, x1, y0, y1 (relative coordinates)
        self.image_display.roi_changed.connect(self._on_roi_changed)
        self.image_display.roi_committed.connect(self._on_roi_committed)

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
        self.view_buttons_layout.addStretch()
        self.view_buttons_layout.addWidget(show_label)

        # Create the three view mode buttons
        self.input_button = QPushButton(_("Original"))
        self.input_button.setCheckable(True)
        self.preview_button = QPushButton(_("Preview"))
        self.preview_button.setCheckable(True)
        self.output_button = QPushButton(_("Output"))
        self.output_button.setCheckable(True)

        # Create the ROI frame activating button
        self.roi_button = IconButton("scan.svg", refs=(self.output_button,))
        self.roi_button.setToolTip(_("Select region of interest"))
        self.roi_button.setCheckable(True)
        self.roi_button.toggled.connect(self.image_display.set_roi_enabled)

        # Add buttons to button group
        self.view_button_group.addButton(self.input_button)
        self.view_button_group.addButton(self.preview_button)
        self.view_button_group.addButton(self.output_button)

        # Add buttons to layout
        self.view_buttons_layout.addWidget(self.input_button)
        self.view_buttons_layout.addWidget(self.preview_button)
        self.view_buttons_layout.addWidget(self.output_button)
        self.view_buttons_layout.addStretch()
        self.view_buttons_layout.addWidget(self.roi_button)

        # Connect button signals
        self.input_button.clicked.connect(self._on_input_button_clicked)
        self.preview_button.clicked.connect(self._on_preview_button_clicked)
        self.output_button.clicked.connect(self._on_output_button_clicked)

        # Add widgets to layout
        layout.addWidget(self.scroll_area, stretch=1)
        #layout.addWidget(separator)
        layout.addLayout(self.view_buttons_layout)

        self.current_input_path = self.current_output_path = None
        self.current_parameters = {}
        self.model = ModelWrapper()

        # don't use tempfile.gettempdir(): causes access violation in snaps,
        # use tempfile.mkdtemp(prefix="retroshine_cache_") instead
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

        # ICC Profile for the display, needed for view_mode "input" and "output"
        self.display_profile = None

    def _on_roi_changed(self, roi):
        self.roi = roi

    def _on_roi_committed(self, roi):
        """Update histogram based on new region of interest."""
        self.roi = roi

        if self.current_view_mode == "preview":
            # Update also preview image
            self.current_parameters['roi'] = roi
            self._show_processing()
        else:
            # Update only histogram on control_panel
            # Use the pixmap already displayed, avoiding image loading/processing.
            pixmap = self.image_display.pixmap()
            if pixmap is None or pixmap.isNull():
                return

            if not hasattr(self, 'histograms'):
                return
            control_panel = self._find_control_panel()
            if control_panel is None:
                return

            self._calculate_histogram(pixmap, roi=roi)

            curve_plot = control_panel.curve_plot
            for plot_data_item, idx in zip(curve_plot[:3], (2, 0, 1)):
                plot_data_item.setData(range(-1, 256), self.histograms[idx])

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
        control_panel = self._find_control_panel()
        if not control_panel:
            return

        if self.current_view_mode == "input":
            input_path = self.current_input_path
            if not input_path:
                return

            # Show input image, clear curves, plot histogram
            curve_plot = control_panel.curve_plot
            for plot_data_item in curve_plot[3:6]:
                plot_data_item.setData([])
            if Path(input_path).is_file():
                # Two sources for input icc profile: current_parameters['input_icc_profile'] and icc_in
                icc_profile_cp = control_panel.current_parameters.get('input_icc_profile', None)
                icc_profile_ui = control_panel.icc_in.currentData() if control_panel.icc_in.currentIndex() > 0 else None
                if icc_profile_cp != icc_profile_ui:
                    print(f"Input ICC: UI has {icc_profile_ui} but current_parameters has {icc_profile_cp}")
                icc_profile = icc_profile_cp
                self._show_image(input_path, "input", assigned_input_profile=icc_profile)
                if not hasattr(self, 'histograms'):
                    return
                for plot_data_item, idx in zip(curve_plot[:3], (2, 0, 1)):
                    plot_data_item.setData(range(-1, 256), self.histograms[idx])
            else:
                self.status_updated.emit(
                    _("Input file does not exist anymore: {path}").format(path=Path(input_path).name))
                self.image_display.clear()
                for plot_data_item in curve_plot[:3]:
                    plot_data_item.setData([])

        elif self.current_view_mode == "preview":
            if not self.current_input_path:
                return
            preview_path = self._get_preview_path(self.current_input_path)

            if preview_path.exists() and str(preview_path) in control_panel.curves_cache:
                # Show cached preview, curves, histograms for preview image
                self._show_image(str(preview_path), "preview")
                curve_plot = control_panel.curve_plot
                curves = control_panel.curves_cache[str(preview_path)]

                # Plot histograms and curves in order Blue, Red, Green
                if not hasattr(self, 'histograms'):
                    return
                for plot_data_item, idx in zip(curve_plot[:3], (2, 0, 1)):
                    plot_data_item.setData(range(-1, 256), self.histograms[idx])
                for plot_data_item, idx in zip(curve_plot[3:6], (2, 0, 1)):
                    plot_data_item.setData(curves[idx])
            else:
                # Generate preview
                self._show_processing()

        elif self.current_view_mode == "output":
            output_path = self.current_output_path
            if not output_path:
                return

            # Show output image, clear curves, plot histogram
            curve_plot = control_panel.curve_plot
            for plot_data_item in curve_plot[3:6]:
                plot_data_item.setData([])
            if Path(output_path).exists():
                self._show_image(output_path, "output")
                if not hasattr(self, 'histograms'):
                    return
                for plot_data_item, idx in zip(curve_plot[:3], (2, 0, 1)):
                    plot_data_item.setData(range(-1, 256), self.histograms[idx])
            else:
                self.status_updated.emit(
                    _("Output file does not exist yet: {path}").format(path=Path(output_path).name))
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

    def _get_preview_path(self, input_path: str) -> Path:
        """
        Generate preview path from input_path.

        DANGER: All preview images must have output_suffix '_al.jpg'.
        """
        return self.temp_dir / (Path(input_path).stem + '_al.jpg')

    def update_preview(self, input_path: Path, output_path: Path):
        if not (input_path and output_path):
            print("Warning: input or output file path missing")
            return

        # Analyse: better to just pass these?
        self.current_input_path = input_path
        self.current_output_path = output_path
        self._update_display_for_current_mode()

    @staticmethod
    def array_to_qimage(array: np.ndarray) -> QImage:
        """
        Convert an (h, w) or (h, w, c) uint8/uint16 array into a QImage

        The tightest matching native Qt format is used.

        dtype=uint8:
            c=1 (or 2D) -> Format_Grayscale8
            c=3         -> Format_RGB888     (tightly packed, no padding byte)
            c=4         -> Format_RGBA8888   (real alpha)

        dtype=uint16:
            c=1 (or 2D) -> Format_Grayscale16
            c=3         -> Format_RGBX64     (Qt has no packed RGB48; 4th word forced to 0xFFFF)
            c=4         -> Format_RGBA64     (real alpha)

        c=2 (gray+alpha) is rejected at both bit depths: Qt has no matching native
        format. Expand to 4 channels yourself if you need it (R=G=B=gray, A=alpha).
        """
        if array.dtype not in (np.uint8, np.uint16):
            raise ValueError(f"array_to_qimage: expected uint8 or uint16 array, got {array.dtype}")

        if array.ndim == 2:
            array = array[..., None]
        if array.ndim != 3:
            raise ValueError(f"array_to_qimage: expected 2D or 3D array, got shape {array.shape}")

        h, w, channels = array.shape
        itemsize = array.dtype.itemsize  # 1 (8-bit) or 2 (16-bit)

        if channels == 2:
            raise ValueError(
                f"array_to_qimage: no native {'8' if itemsize == 1 else '16'}-bit grayscale+alpha "
                "QImage format exists in Qt; expand to (h, w, 4) RGBA yourself if needed"
            )
        key = (itemsize, channels)
        if key not in QIMAGE_FORMAT_TABLE:
            raise ValueError(f"array_to_qimage: unsupported combination: dtype={array.dtype}, channels={channels}")

        qt_format = QIMAGE_FORMAT_TABLE[key]
        qimg = QImage(w, h, qt_format)

        # RGBX64/RGBA64 always store 4 words/pixel even when only 3 channels are meaningful.
        # RGB888/RGBA8888/Grayscale8/16 store exactly `channels` units/pixel -- no padding.
        needs_padding_channel = (itemsize == 2 and channels == 3)
        stored_channels = 4 if (itemsize == 2 and channels in (3, 4)) else channels

        ptr = qimg.bits()
        ptr.setsize(qimg.sizeInBytes())
        np_dtype = np.uint8 if itemsize == 1 else np.uint16
        stride_units = qimg.bytesPerLine() // itemsize

        buf = np.frombuffer(ptr, dtype=np_dtype).reshape(h, stride_units)
        buf = buf[:, : w * stored_channels].reshape(h, w, stored_channels)  # view; handles row padding

        if needs_padding_channel:
            buf[..., 0:3] = array
            buf[..., 3] = 0xFFFF
        else:
            buf[...] = array

        return qimg

    @staticmethod
    def conversion_needed(display_profile: ImageCms.core.CmsProfile, assigned_profile: str, icc_bytes: Image.Image|bytes) -> bool:
        """pil_image needs to be converted if its ICC profile differs from display profile

        precedence: assigned profile > embedded profile > sRGB
        """
        # Quick checks
        target_description = display_profile.profile_description if display_profile else 'sRGB'
        embedded_profile = (
            icc_bytes if isinstance(icc_bytes, bytes) else
            icc_bytes.info.get("icc_profile") if isinstance(icc_bytes, Image.Image) else
            None)
        embedded_profile = lcms2.Profile(embedded_profile) if embedded_profile else SimpleNamespace(description=None)

        source_description = assigned_profile or embedded_profile.description or 'sRGB'

        source_description = source_description.removeprefix('Compatible with ').removesuffix(' built-in')
        target_description = target_description.removeprefix('Compatible with ').removesuffix(' built-in')
        if target_description == source_description:
            return False

        if True:
            # Complete profile comparison takes up to 1 ms
            from autolevels.icc.icc import profiles_differ, get_icc_profile
            source_profile = get_icc_profile(assigned_profile) if assigned_profile else embedded_profile
            if display_profile:
                target_profile = lcms2.Profile(ImageCms.ImageCmsProfile(display_profile).tobytes())
            else:
                target_profile = lcms2.Profile('sRGB')
            return profiles_differ(source_profile, target_profile)
        else:
            # Quick check: Use AutoLevels criterion for equivalent profile descriptions
            from autolevels.icc.icc import profiles_differ
            return profiles_differ(SimpleNamespace(description=target_description), SimpleNamespace(description=source_description))

    @staticmethod
    def _qpixmap_from_array(array: np.ndarray, display_profile: ImageCms.core.CmsProfile, input_profile: str=None, icc_bytes: bytes=None) -> QPixmap:
        """
        Converts a PIL Image object into a PyQt6 QPixmap object.

        :param array: The image to convert.
        :param display_profile: The display ICC profile.
        :param input_profile: A user-assigned ICC profile for pil_image.
        :param icc_bytes: Embedded ICC profile (if any)
        :return: A PyQt6 QPixmap object.
        """
        # Convert to display color space, but only if necessary
        # Performance bottle neck is conversion, rest is negligible.
        conversion_needed = PreviewWidget.conversion_needed(display_profile, input_profile, icc_bytes)
        #print(f"display conversion needed: {conversion_needed}")
        #print(f"  display_profile:   {display_profile} {display_profile.profile_description}")
        #print(f"  input_profile:     {input_profile}")

        # QImage and lcms2 expect channels in last axis
        if array.ndim == 2:
            array = array[:, :, None]

        if conversion_needed:
            # Get source profile: user-assigned or embedded or sRGB
            if input_profile:
                from autolevels.icc.icc import get_icc_profile
                source_lcms_profile = get_icc_profile(input_profile)
                icc_bytes = source_lcms_profile.to_bytes()
            else:
                source_lcms_profile = lcms2.Profile(icc_bytes)
            if icc_bytes is None:
                source_lcms_profile = lcms2.Profile('sRGB')
                icc_bytes = source_lcms_profile.to_bytes()

            # Convert image to display color space
            source_color_space = icc_bytes[16:20].decode("ascii", errors="replace").strip()
            display_color_space = 'RGB'
            cmm = 'lcms2' if (source_color_space == 'XYZ') else 'QColorSpace'

            if cmm == 'QColorSpace':  # sRGB2014 -> sRGB built-in: 360 ms, Rec2020-V4-g10 -> sRGB built-in: 40 ms, resized: ~ 10 ms sRGB -> sRGB v4
                # XYZ source not supported
                source_qcolorspace = QColorSpace.fromIccProfile(icc_bytes)
                if not source_qcolorspace.isValid():
                    raise ValueError("PyQt6 failed to parse the image ICC profile.")
                display_qcolorspace = QColorSpace.fromIccProfile(ImageCms.ImageCmsProfile(display_profile).tobytes())
                if not display_qcolorspace.isValid():
                    raise ValueError("PyQt6 failed to parse the display ICC profile.")
            elif cmm == 'lcms2':  # sRGB2014 -> sRGB built-in: 380 ms, Rec2020-V4-g10 -> sRGB built-in: 85 ms, resized: ~ 22 ms sRGB -> sRGB v4
                display_profile = lcms2.Profile(ImageCms.ImageCmsProfile(display_profile).tobytes())
                #print(f"    Converting from {source_lcms_profile.description} to {display_profile.description} with lcms2, dtype: {array.dtype}")
                if source_color_space == 'XYZ' and suffix_source == '8':
                    # avoid invalid data format: lcms2 only supports XYZ_16
                    suffix_source = '16'
                    array = array.astype(np.uint16) * 256
                array = lcms2.convert(array, source_lcms_profile, display_profile)

        # array -> QImage
        qimage = PreviewWidget.array_to_qimage(array)
        #print(f"dtype: {array.dtype}, qimage.format(): {qimage.format()} shape: {array.shape}")

        if conversion_needed and cmm == 'QColorSpace':
            #print(f"    Converting from {source_lcms_profile.description} to {display_profile.profile_description} with QColorSpace, dtype: {array.dtype}, shape: {array.shape}")
            qimage.setColorSpace(source_qcolorspace)
            qimage.convertToColorSpace(display_qcolorspace)
            #print(f"qimage.pixelFormat(): {qimage.pixelFormat().bitsPerPixel(), qimage.format()}")
            if qimage.colorSpace() != display_qcolorspace:
                raise ValueError("Conversion to display color space is not possible")

        # Prevent array from being garbage collected
        # qimage.ndarray = array

        return QPixmap.fromImage(qimage)

    def _show_image(self, path, mode, assigned_input_profile=None):
        """
        Open image from `path`, convert to QPixmap and put on self.image_display

        Parameters:
            path: str or Path: path to the image
            mode: 'input' or 'preview' or 'output', the current view mode
            assigned_input_profile: str or None: user-assigned ICC profile (only if display_mode=="input")
        """
        path = Path(path)
        if not path.is_file():
            self.status_updated.emit(_("Error: File not found: {path}").format(path=path))
            self.image_display.clear()
            return

        if self.display_profile is None:
            self.update_display_profile(-1, update_display=False)
            if self.display_profile is None:
                return  # don't continue after failed assignment to keep error message in status

        if mode == 'preview':
            # preview images are alreay resized and converted to display profile by autolevels
            assigned_input_profile = self.display_profile.profile_description
        else:
            viewport = self.scroll_area.viewport().size()
            viewport_height, viewport_width = viewport.height(), viewport.width()

        # Load image with ImageIO (PIL as fallback), resize for speed and to avoid limit of QPixmap (256 MB)
        # Convert to display profile if necessary.
        #from time import perf_counter
        #t0 = perf_counter()
        try:
            if path.suffix.lower() == '.png':
                array = iio.imread(path, plugin='opencv', flags=-1)
            else:
                array = iio.imread(path)
            if array.dtype.kind == 'f':
                array = (array.clip(0, 1) * 65535).astype(np.uint16)
            icc_bytes = None

            # Try to extract an embedded ICC profile
            if path.suffix.lower() in {'.tif', '.tiff'} and assigned_input_profile is None:
                import tifffile
                with tifffile.TiffFile(path) as tif:
                    page = tif.pages[0]
                    icc_tag = page.tags.get(34675)
                    if icc_tag is not None:
                        icc_bytes = icc_tag.value
            else:
                try:
                    with Image.open(path) as pil_image:
                        icc_bytes = pil_image.info.get('icc_profile', None)
                except Exception:
                    pass

            if mode != 'preview':
                # Resize to fit into current viewport size
                array = cv2_resize(array, viewport_height, viewport_width)

        except Exception as e:
            print(f"Warning: ImageIO pipeline failed ({e}), using PIL instead")
            try:
                with Image.open(path) as pil_image:
                    if mode != 'preview':
                        # Resize to fit into current viewport size
                        pil_image = pil_resize(pil_image, viewport_height, viewport_width)
                    array = np.array(pil_image)
                    icc_bytes = pil_image.info.get('icc_profile', None)

            except Exception as e:
                print(f"Error loading image with PIL: {e}")
                self.status_updated.emit(_("Error: Could not load image {path}").format(path=f'{path.name} ({e})'))
                self.image_display.clear()
                return

        try:
            pixmap = self._qpixmap_from_array(array, self.display_profile, assigned_input_profile, icc_bytes)
            assert pixmap and not pixmap.isNull(), 'unknown error, no pixmap'
        except Exception as e:
            self.status_updated.emit(_("Error: Could not load image {path}").format(path=f'{path.name} ({e})'))
            self.image_display.clear()
            return

        #t1 = perf_counter()
        #print(f"Image load + resize: {(t1-t0)*1000:.0f} ms")

        self.cached_pixmap = pixmap  # cache for resize

        self._calculate_histogram(pixmap, roi=self.roi)

        self.image_display.setPixmap(pixmap)  # resize in RoiLabel

        # For curve plots (reading curves from h5 file): need to infer RGB or grayscale
        self.is_grayscale = array.ndim == 2 or (array.ndim == 3 and array.shape[-1] == 1)
        if not self.is_grayscale:
            # Above test is sufficient only if the display_profile is sRGB and the input image has
            # no embedded/assigned profile (is treated as sRGB and its preview is not converted).
            # Hence, test channel-equality, which takes ~1 ms for gray, much less for color images.
            self.is_grayscale = (array[..., 0] == array[..., 1]).all() and (array[..., 1] == array[..., 2]).all()

        self.status_updated.emit(_("Showing {filename}").format(filename=DeFuse.get_ui_path(path)))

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

    def _calculate_histogram(self, pixmap, roi=(0, 1, 0, 1), max_pixels=147_456):
        """Calculate an RGB histogram, shape (3, 256), of a QImage and update self.histograms.

        Only consider pixels with the region of interest.
        Resize large pixmaps to max_pixels.
        """
        if pixmap.isNull():
            self.histograms = np.zeros((3, 256), dtype=float)
            return

        if not isinstance(max_pixels, int) or max_pixels < 1:
            raise ValueError("max_pixels must be a positive integer")

        x0, x1, y0, y1 = roi
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise ValueError(
                "roi must satisfy 0 <= x0 < x1 <= 1 "
                "and 0 <= y0 < y1 <= 1"
            )
        roi = None if roi == (0, 1, 0, 1) else roi

        # Crop to region of interest
        if roi is not None:
            # Convert normalized coordinates to pixel coordinates.
            width, height = pixmap.width(), pixmap.height()
            left, right = math.floor(x0 * width), math.ceil(x1 * width)
            top, bottom = math.floor(y0 * height), math.ceil(y1 * height)

            pixmap = pixmap.copy(
                left, top, right - left, bottom - top
            )

        # Resize large images
        width, height = pixmap.width(), pixmap.height()
        if width * height > max_pixels:
            scale = math.sqrt(max_pixels / (width * height))

            # Keep the pixel cap even for extremely wide or tall images.
            scaled_width = min(max_pixels, max(1, int(width * scale)))
            scaled_height = min(
                max_pixels // scaled_width,
                max(1, int(height * scale)),
            )

            pixmap = pixmap.scaled(
                QSize(scaled_width, scaled_height),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

        q_image = pixmap.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        ptr = q_image.bits()
        ptr.setsize(q_image.sizeInBytes())  # make the sip.voidptr behave as a bytes-like object

        # Copy the data into numpy-managed memory
        image = np.frombuffer(bytes(ptr), np.uint8).copy()  # crashes if q_image has already been garbage-collected
        image = image.reshape(q_image.height(), q_image.width(), 4)[..., :3]  # prevent q_image from being garbage collected

        # np.bincount is faster than PIL.histogram
        histograms = np.stack([np.bincount(image[..., channel].ravel(), minlength=256) for channel in range(3)])

        # Normalize to peak at 1
        peak = histograms.max()
        self.histograms = histograms / peak if peak else histograms.astype(float)

    def _show_processing(self):
        """Start processing an image but keep showing existing preview until new one is ready.

        DANGER: Ignore custom suffix, use output_suffix '_al.jpg' for all preview images."""
        # Make a local copy of paths and current parameters to ensure we can detect changes
        input_path = self.current_input_path
        output_path = self.current_output_path
        current_params = self.current_parameters.copy()
        if not (input_path and output_path):
            return
        if not Path(input_path).is_absolute():
            raise ValueError("_show_processing: self.current_input_path must be absolute")

        # Update status but don't clear the current image
        self.status_updated.emit(_("Processing preview for {filename}").format(filename=output_path.name))

        # Make sure .autolevels_exported_curves.h5 exists
        self.exported_curves.touch(exist_ok=True)

        # Get the current viewport dims
        viewport = self.scroll_area.viewport().size()
        viewport = viewport.height(), viewport.width()

        # Process the image asynchronously using the preview processor instead of AsyncProcessor
        self.preview_processor.process_preview(
            process_image,
            input_path,
            current_params,
            output_folder=str(self.temp_dir),
            output_suffix='_al.jpg',
            loaded_model=self.model.loaded_model,
            viewport=viewport,
        )

    def _on_preview_processing_complete(self, input_path, success, message=None, params_used=None):
        """
        Called when a preview processing task completes.

        First checks if the preview is still needed, then if it was successfully created.
        If obsolete, creates an updated preview.
        Updates status (success or failure).
        If success, displays the preview.
        """

        # Check if we are still in preview mode
        if self.current_view_mode != "preview":
            return

        # Check if the same file is still selected
        if self.current_input_path != input_path:
            # Not our task, selection change will trigger another preview
            return

        # Check if parameters have changed during processing
        if params_used is not None and self.current_parameters != params_used:
            if self.current_output_path and self.current_view_mode == "preview":
                # Regenerate preview with current parameters
                self._show_processing()
                return

        # Update status if no success
        if not success and message:
            self.status_updated.emit(_("Error: {message}").format(message=message))
            return

        # Success and preview still relevant, let's update the display!
        preview_path = self._get_preview_path(input_path)  # TODO: _show_processing should return preview_path!
        if preview_path and preview_path.exists():
            self._show_image(str(preview_path), "preview")
            if message:
                self.status_updated.emit(message)
            else:
                self.status_updated.emit(_("Preview generated for") + self.current_output_path.name)
        else:
            # Why success and message "Processing complete" but preview file does not exist?
            print(f"Warning: Preview file does not exist at {preview_path}")
            self.status_updated.emit(f"Processing failed, no preview for {Path(input_path).name}.")
            return

        # After showing the preview, update the curve_plot
        control_panel = self._find_control_panel()
        curve_plot = control_panel.curve_plot
        gamma = control_panel.gamma_spin.value()
        gamma_r = control_panel.gamma_r_spin.value() * gamma
        gamma_g = control_panel.gamma_g_spin.value() * gamma
        gamma_b = control_panel.gamma_b_spin.value() * gamma
        gamma = 1 / np.array([gamma_r, gamma_g, gamma_b], dtype=np.float32)[:, None]
        if control_panel.automatic_curve_correction.isChecked():
            # Update with last AutoLevels curves
            num_channels = 1 if self.is_grayscale else 3
            try:
                with h5py.File(str(self.exported_curves), 'r') as hdf_file:
                    curves = np.array(hdf_file['001'])[-num_channels:]
            except OSError as e:
                print(f"Error reading curves from file: {e}")  # batch process is writing h5
                return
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
        control_panel.curves_cache[str(preview_path)] = curves

        # Plot histograms and curves in order Blue, Red, Green
        if not hasattr(self, 'histograms'):
            return
        for plot_data_item, idx in zip(curve_plot[:3], (2, 0, 1)):
            plot_data_item.setData(range(-1, 256), self.histograms[idx])
        for plot_data_item, idx in zip(curve_plot[3:6], (2, 0, 1)):
            plot_data_item.setData(curves[idx])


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

    def update_display_profile(self, _index, update_display=True):
        """
        Assign an ImageCms.core.CmsProfile to the display_profile attribute.

        Refresh the display in input/output mode (previews are already converted to display ICC).
        """
        control_panel = self._find_control_panel()
        if not control_panel:
            return

        # Create or read profile, show status message on error
        if control_panel.icc_display.currentIndex() == 0:
            self.display_profile = ImageCms.createProfile("sRGB")  # ImageCms.core.CmsProfile
        else:
            icc_path = control_panel.icc_display.currentData()
            if Path(icc_path).is_file():
                self.display_profile = ImageCms.getOpenProfile(icc_path).profile  # ImageCms.core.CmsProfile
                #self.display_profile = ImageCms.ImageCmsProfile(icc_path)
            else:
                print(f"Error: display profile not found: {icc_path}")
                self.status_updated.emit(_("Error: display profile not found: {icc_path}").format(icc_path=icc_path))
                return

        if update_display:
            if self.current_view_mode == "preview":
                print("parameter change should trigger preview update")
            else:
                self._update_display_for_current_mode()

    def update_parameters(self, params):
        """Update processing parameters and regenerate any active preview."""
        # Check if parameters actually changed
        if self.current_parameters != params:
            current_input_icc_profile = self.current_parameters.get('input_icc_profile')
            self.current_parameters = params.copy()  # Make a copy

            # Purge the temporary directory of (now outdated) preview files
            self._cleanup_temp_dir()

            # If currently in preview mode, regenerate the preview
            if self.current_view_mode == "preview":
                self._show_processing()

            # If currently in input mode, regenerate display if input_icc_profile changed
            if self.current_view_mode == "input" and params.get('input_icc_profile') != current_input_icc_profile:
                self._update_display_for_current_mode()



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
    processing_complete = pyqtSignal(object, bool, str, dict)  # input_path, success, message, params_used

    def __init__(self):
        super().__init__()
        self.lock = threading.Lock()
        self.processing = False
        self.black_white_points = np.array([[0, 0, 0], [0, 0, 0], [255, 255, 255], [255, 255, 255]])[:, :, None]

    def process_preview(self, process_func, input_path, params,
                        output_folder, output_suffix, loaded_model, viewport):
        """Process a preview task on a background thread."""
        # If already processing, don't start another thread
        with self.lock:
            if self.processing:
                return
            self.processing = True

        # Make local copies for thread safety
        _process_func = process_func
        _input_path = Path(input_path).name
        _input_folder = os.fspath(Path(input_path).parent)
        _params = params.copy() if params else {}
        _output_folder = os.fspath(output_folder)
        _output_suffix = output_suffix
        _viewport = viewport

        def preview_callback(*args):
            """Send black and white points from AutoLevels callback message to curve plotter."""
            if len(args) < 2 or not args[1]:
                # AutoLevels failed
                return True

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
            return True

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
                        viewport=_viewport,
                    )
                    if isinstance(result, tuple) and len(result) == 2:
                        # Normal return from process_image wrapper
                        success, message = result
                    else:
                        success = bool(result)
                        message = _("Preview generated successfully") if success else _("Failed to generate preview")
                        if not success:
                            print(f"Error during preview processing: {result}")
                except Exception as e:
                    print(f"Exception during preview processing: {e}")
                    success = False
                    message = str(e)
                finally:
                    # Emit directly from the QThread, including input_path and parameters used
                    self.parent.processing_complete.emit(input_path, success, message, _params)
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


def pil_resize(pil_image: Image.Image, viewport_height: int, viewport_width: int) -> Image.Image:
    """Resize pil_image to fit inside viewport"""
    if pil_image.width < viewport_width and pil_image.height < viewport_height:
        return pil_image

    ar_image = pil_image.width / pil_image.height
    ar_viewport = viewport_width / viewport_height

    if ar_image > ar_viewport:
        new_width = viewport_width
        new_height = int(new_width / ar_image)
    else:
        new_height = viewport_height
        new_width = int(new_height * ar_image)

    return pil_image.resize((new_width, new_height))


def cv2_resize(array: np.ndarray, viewport_height: int, viewport_width: int) -> np.ndarray:
    """Resize image to fit inside viewport"""
    image_height, image_width = array.shape[:2]
    if image_width < viewport_width and image_height < viewport_height:
        return array

    ar_image = image_width / image_height
    ar_viewport = viewport_width / viewport_height

    if ar_image > ar_viewport:
        new_width = viewport_width
        new_height = int(new_width / ar_image)
    else:
        new_height = viewport_height
        new_width = int(new_height * ar_image)

    return cv2.resize(array, (new_width, new_height), cv2.INTER_AREA)


class RoiLabel(QLabel):
    roi_changed = pyqtSignal(tuple)
    roi_committed = pyqtSignal(tuple)  # update display, histogram

    HANDLE_SIZE = 8
    HIT_RADIUS = 9
    DEFAULT_ROI = (0.05, 0.95, 0.05, 0.95)
    FULL_IMAGE = (0.0, 1.0, 0.0, 1.0)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(1, 1)
        self.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Ignored,
        )

        # Public normalized coordinates: x0, x1, y0, y1
        self.roi = self.FULL_IMAGE
        self.previous_roi = self.DEFAULT_ROI
        self.roi_enabled = False
        self._drag = None

    def reset_roi(self):
        self.roi = self.DEFAULT_ROI if self.roi_enabled else self.FULL_IMAGE
        self.previous_roi = self.DEFAULT_ROI
        self.roi_changed.emit(self.roi)
        self.roi_committed.emit(self.roi)
        self.update()

    def set_roi_enabled(self, enabled):
        if enabled == self.roi_enabled:
            return

        current_roi = self.roi
        if enabled:
            self.roi = self.previous_roi
        else:
            self.previous_roi = self.roi
            self.roi = self.FULL_IMAGE

        self.roi_enabled = enabled
        self._drag = None
        self.unsetCursor()

        if self.roi != current_roi:
            self.roi_changed.emit(self.roi)
            self.roi_committed.emit(self.roi)

        self.update()

    def _image_rect(self):
        """Actual fitted image rectangle in widget coordinates."""
        pixmap = self.pixmap()
        if pixmap is None or pixmap.isNull():
            return QRectF()

        available = QRectF(self.contentsRect())
        size = pixmap.deviceIndependentSize()
        scale = min(
            available.width() / size.width(),
            available.height() / size.height(),
        )
        width = size.width() * scale
        height = size.height() * scale

        return QRectF(
            available.center().x() - width / 2,
            available.center().y() - height / 2,
            width,
            height,
        )

    def _roi_rect(self, image):
        x0, x1, y0, y1 = self.roi
        return QRectF(
            image.left() + x0 * image.width(),
            image.top() + y0 * image.height(),
            (x1 - x0) * image.width(),
            (y1 - y0) * image.height(),
        )

    def _handles(self, rect):
        cx, cy = rect.center().x(), rect.center().y()
        return {
            "tl": rect.topLeft(),
            "t": QPointF(cx, rect.top()),
            "tr": rect.topRight(),
            "r": QPointF(rect.right(), cy),
            "br": rect.bottomRight(),
            "b": QPointF(cx, rect.bottom()),
            "bl": rect.bottomLeft(),
            "l": QPointF(rect.left(), cy),
        }

    def _hit_test(self, position):
        image = self._image_rect()
        if not self.roi_enabled or image.isEmpty():
            return None

        rect = self._roi_rect(image)
        for name, point in self._handles(rect).items():
            if (
                abs(position.x() - point.x()) <= self.HIT_RADIUS
                and abs(position.y() - point.y()) <= self.HIT_RADIUS
            ):
                return name

        return "move" if rect.contains(position) else None

    def _update_cursor(self, hit):
        cursors = {
            "tl": Qt.CursorShape.SizeFDiagCursor,
            "br": Qt.CursorShape.SizeFDiagCursor,
            "tr": Qt.CursorShape.SizeBDiagCursor,
            "bl": Qt.CursorShape.SizeBDiagCursor,
            "l": Qt.CursorShape.SizeHorCursor,
            "r": Qt.CursorShape.SizeHorCursor,
            "t": Qt.CursorShape.SizeVerCursor,
            "b": Qt.CursorShape.SizeVerCursor,
            "move": Qt.CursorShape.SizeAllCursor,
        }
        if hit:
            self.setCursor(cursors[hit])
        else:
            self.unsetCursor()

    def paintEvent(self, event):
        image = self._image_rect()
        if image.isEmpty():
            super().paintEvent(event)
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        pixmap = self.pixmap()
        painter.drawPixmap(image, pixmap, QRectF(pixmap.rect()))

        if not self.roi_enabled:
            return

        rect = self._roi_rect(image)

        # Dim everything outside the ROI, within the image.
        shade = QPainterPath()
        shade.addRect(image)
        cutout = QPainterPath()
        cutout.addRect(rect)
        painter.fillPath(shade.subtracted(cutout), QColor(0, 0, 0, 110))

        # Clip handles to the image, including at its outer boundaries.
        painter.setClipRect(image)
        painter.setPen(QPen(Qt.GlobalColor.black, 3))
        painter.drawRect(rect)
        painter.setPen(QPen(Qt.GlobalColor.white, 1))
        painter.drawRect(rect)

        painter.setBrush(Qt.GlobalColor.white)
        painter.setPen(QPen(Qt.GlobalColor.black, 1))
        half = self.HANDLE_SIZE / 2
        for point in self._handles(rect).values():
            painter.drawRect(
                QRectF(
                    point.x() - half,
                    point.y() - half,
                    self.HANDLE_SIZE,
                    self.HANDLE_SIZE,
                )
            )

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            hit = self._hit_test(event.position())
            if hit:
                self._drag = (hit, event.position(), self.roi)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is None:
            self._update_cursor(self._hit_test(event.position()))
            super().mouseMoveEvent(event)
            return

        image = self._image_rect()
        if image.isEmpty():
            return

        hit, start, original = self._drag
        x0, x1, y0, y1 = original
        dx = (event.position().x() - start.x()) / image.width()
        dy = (event.position().y() - start.y()) / image.height()

        if hit == "move":
            dx = max(-x0, min(dx, 1.0 - x1))
            dy = max(-y0, min(dy, 1.0 - y1))
            x0, x1 = x0 + dx, x1 + dx
            y0, y1 = y0 + dy, y1 + dy
        else:
            # Minimum selection size: 12 display pixels where possible.
            min_w = min(1.0, 12 / image.width())
            min_h = min(1.0, 12 / image.height())

            if "l" in hit:
                x0 = max(0.0, min(x0 + dx, x1 - min_w))
            if "r" in hit:
                x1 = min(1.0, max(x1 + dx, x0 + min_w))
            if "t" in hit:
                y0 = max(0.0, min(y0 + dy, y1 - min_h))
            if "b" in hit:
                y1 = min(1.0, max(y1 + dy, y0 + min_h))

        updated = (x0, x1, y0, y1)
        if updated != self.roi:
            self.roi = updated
            self.roi_changed.emit(updated)
            self.update()
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._drag:
            original_roi = self._drag[2]
            self._drag = None
            self._update_cursor(self._hit_test(event.position()))

            if self.roi != original_roi:
                self.roi_committed.emit(self.roi)

            event.accept()
            return

        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        if self._drag is None:
            self.unsetCursor()
        super().leaveEvent(event)