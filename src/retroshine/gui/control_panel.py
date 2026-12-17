import sys
import os
from pathlib import Path
from PIL import Image
import numpy as np
import pyqtgraph

from retroshine.i18n import _
from retroshine.version import __version__
from retroshine.utils.session import set_state
from retroshine.custom.animated_toggle import AnimatedToggle
from retroshine.custom.icon_button import IconButton
from retroshine.utils.packaging import resource_path
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QToolButton,
    QPushButton,
    QFileDialog,
    QSpinBox,
    QDoubleSpinBox,
    QComboBox,
    QCheckBox,
    QGroupBox,
    QTabWidget,
    QMessageBox,
    QApplication,
)
from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtGui import QPixmap, QPalette

DEFAULT_MODEL = 'free_xcittiny_wa14.onnx'  # ignored if not found

class ControlPanel(QWidget):
    parameters_changed = pyqtSignal(dict)
    model_changed = pyqtSignal(str)

    def __init__(self, small_screen):
        super().__init__()
        self.current_parameters = {}

        # Create main layout with tabs
        main_layout = QVBoxLayout(self)
        self.tab_widget = QTabWidget()  # make instance attr for setEnabled toggle

        # Switch between "plot" and "about" widget above the tabs on tab change
        def show_plot_or_about(index):
            if index == 3:
                pw.hide()
                about_group.show()
            else:
                about_group.hide()
                pw.show()
        self.tab_widget.currentChanged.connect(show_plot_or_about)

        # Remove margins in favour of handle widths
        main_layout.setContentsMargins(0, 0, -1, 0)  # left, top, right, bottom

        # Create tabs
        basic_tab = QWidget()
        levels_tab = QWidget()
        advanced_tab = QWidget()
        help_tab = QWidget()
        preferences_tab = QWidget()

        # Setup tab layouts
        basic_layout = QVBoxLayout(basic_tab)
        levels_layout = QVBoxLayout(levels_tab)
        advanced_layout = QVBoxLayout(advanced_tab)
        help_layout = QVBoxLayout(help_tab)
        preferences_layout = QVBoxLayout(preferences_tab)

        # ===== BASIC TAB =====

        # Curve Model Selection
        model_group = QGroupBox(_("Curve Correction"))
        model_layout = QVBoxLayout(model_group)

        # Add automatic/manual switch
        highlight_color = self.palette().color(QPalette.ColorRole.Highlight)
        self.automatic_curve_correction = AnimatedToggle(checked_color=highlight_color)
        self.automatic_curve_correction.setFixedSize(self.automatic_curve_correction.sizeHint())
        self.automatic_curve_correction.setChecked(True)
        self.automatic_curve_correction.stateChanged.connect(self._on_parameters_changed)

        automatic_curve_correction_layout = QHBoxLayout()
        automatic_curve_correction_layout.addStretch()
        automatic_curve_correction_layout.addWidget(QLabel(_("Manual/Levels")))
        automatic_curve_correction_layout.addWidget(self.automatic_curve_correction)
        automatic_curve_correction_layout.addWidget(QLabel(_("Automatic")))
        automatic_curve_correction_layout.addStretch()

        model_layout.addLayout(automatic_curve_correction_layout)

        # Define curves cache
        self.curves_cache = {}

        # Add curve plot using pyqtgraph
        pw = pyqtgraph.PlotWidget()
        pw.setFixedHeight(194 if small_screen else 300)
        pw.setBackground("#333333")
        plot = pw.getPlotItem()

        # Disable mouse and autoscale button
        plot.getViewBox().setMouseEnabled(x=False, y=False)
        plot.hideButtons()

        # Hide axis labels, configure grid, axes
        for ax in ['bottom', 'left']:
            axis = plot.getAxis(ax)
            # weirdly, color applies to grid, alpha to "spine" (y-axis)
            axis.setPen(pyqtgraph.mkPen(color='#00000000'))
            axis.setStyle(showValues=False)
        plot.getAxis('bottom').setTickSpacing(major=255/4, minor=255/8)
        plot.getAxis('left').setTickSpacing(major=1/4, minor=1/8)
        plot.showGrid(x=True, y=True, alpha=0.3)

        # Remove padding around plot data
        plot.setXRange(0, 255, padding=0)
        plot.setYRange(0, 1, padding=0)

        # Initialize curve_plot
        self.curve_plot = []
        hidden_data = - np.ones((3, 256), dtype=np.float32)
        # Plot layers are not blended additively, BRG looks better than RGB
        hist_colors = ((0, 0, 255, 100), (255, 0, 0, 72), (0, 255, 0, 57))  # BRG
        curve_colors = ((0, 0, 255, 255), (255, 0, 0, 150), (0, 255, 0, 110))  # BRG
        for hist, color in zip(hidden_data, hist_colors):
            self.curve_plot.append(plot.plot(range(257), hist, stepMode=True, fillLevel=0,
                                             brush=color, pen=None, antialias=True))
        for curve, color in zip(hidden_data, curve_colors):
            self.curve_plot.append(plot.plot(curve, pen=pyqtgraph.mkPen(color, width=3, antialias=True)))

        # Gamma Correction
        gamma_group = QGroupBox(_("Gamma Correction"))
        gamma_layout = QVBoxLayout(gamma_group)

        # Main gamma control
        main_gamma_layout = QHBoxLayout()
        main_gamma_layout.addWidget(QLabel(_("Gamma")))
        self.gamma_spin = QDoubleSpinBox()
        self.gamma_spin.setRange(0.1, 5.0)
        self.gamma_spin.setSingleStep(0.1)
        self.gamma_spin.setValue(1.0)
        self.gamma_spin.valueChanged.connect(self._on_parameters_changed)
        main_gamma_layout.addWidget(self.gamma_spin)

        # RGB gamma controls
        rgb_gamma_container = QWidget()
        rgb_gamma_layout = QHBoxLayout(rgb_gamma_container)

        # Create and configure RGB spin boxes
        self.gamma_r_spin = QDoubleSpinBox()
        self.gamma_g_spin = QDoubleSpinBox()
        self.gamma_b_spin = QDoubleSpinBox()
        for label_text, spin in [(_("Red"), self.gamma_r_spin),
                                 (_("Green"), self.gamma_g_spin),
                                 (_("Blue"), self.gamma_b_spin)]:
            rgb_gamma_layout.addWidget(QLabel(label_text))
            spin.setRange(0.1, 5.0)
            spin.setSingleStep(0.1)
            spin.setValue(1.0)
            spin.valueChanged.connect(self._on_parameters_changed)
            rgb_gamma_layout.addWidget(spin)
            if spin in [self.gamma_r_spin, self.gamma_g_spin]:
                rgb_gamma_layout.addStretch()

        # Add both main and RGB layouts to gamma_layout
        gamma_layout.addLayout(main_gamma_layout)
        gamma_layout.addWidget(rgb_gamma_container)

        # Saturation
        saturation_group = QGroupBox(_("Saturation"))
        saturation_layout = QVBoxLayout(saturation_group)

        sat_value_layout = QHBoxLayout()
        saturation_label = QLabel(_("Saturation"))
        self.saturation_spin = QDoubleSpinBox()
        self.saturation_spin.setRange(0.0, 3.0)
        self.saturation_spin.setSingleStep(0.1)
        self.saturation_spin.setValue(1.0)
        self.saturation_spin.valueChanged.connect(self._on_parameters_changed)

        sat_value_layout.addWidget(saturation_label)
        sat_value_layout.addWidget(self.saturation_spin)

        saturation_layout.addLayout(sat_value_layout)

        # Add groups to basic tab
        basic_layout.addWidget(model_group)
        basic_layout.addWidget(gamma_group)
        basic_layout.addWidget(saturation_group)
        basic_layout.addStretch()

        # ===== LEVELS TAB =====

        # Black/White point
        points_group = QGroupBox(_("Target Values for Black/White Point"))
        points_layout = QGridLayout(points_group)

        # Black point
        blackpoint_label = QLabel(_("Target black"))
        self.blackpoint_spin = QSpinBox()
        self.blackpoint_spin.setRange(0, 120)
        self.blackpoint_spin.setValue(14)
        self.blackpoint_spin.valueChanged.connect(self._on_parameters_changed)

        # White point
        whitepoint_label = QLabel(_("Target white"))
        self.whitepoint_spin = QSpinBox()
        self.whitepoint_spin.setRange(140, 255)
        self.whitepoint_spin.setValue(255)
        self.whitepoint_spin.valueChanged.connect(self._on_parameters_changed)

        self.keep_whitepoint = QCheckBox(_("Preserve original white point"))
        self.keep_whitepoint.stateChanged.connect(self._on_parameters_changed)

        points_layout.addWidget(blackpoint_label, 0, 0)
        points_layout.addWidget(self.blackpoint_spin, 0, 1)
        points_layout.addWidget(whitepoint_label, 1, 0)
        points_layout.addWidget(self.whitepoint_spin, 1, 1)
        points_layout.addWidget(self.keep_whitepoint, 2, 0, 1, 2)

        # Clip settings
        clip_group = QGroupBox(_("Clipping Settings"))
        clip_layout = QGridLayout(clip_group)

        blackclip_label = QLabel(_("Below black"))
        self.blackclip_spin = QDoubleSpinBox()
        self.blackclip_spin.setRange(0.0, 0.999)
        self.blackclip_spin.setSingleStep(0.001)
        self.blackclip_spin.setDecimals(3)
        self.blackclip_spin.setValue(0.002)
        self.blackclip_spin.valueChanged.connect(self._on_parameters_changed)

        whiteclip_label = QLabel(_("Above white"))
        self.whiteclip_spin = QDoubleSpinBox()
        self.whiteclip_spin.setRange(0.0, 0.999)
        self.whiteclip_spin.setSingleStep(0.001)
        self.whiteclip_spin.setDecimals(3)
        self.whiteclip_spin.setValue(0.001)
        self.whiteclip_spin.valueChanged.connect(self._on_parameters_changed)

        clip_layout.addWidget(blackclip_label, 0, 0)
        clip_layout.addWidget(self.blackclip_spin, 0, 1)
        clip_layout.addWidget(whiteclip_label, 1, 0)
        clip_layout.addWidget(self.whiteclip_spin, 1, 1)

        # Shift limits
        shift_group = QGroupBox(_("Limits for Low-Contrast Images"))
        shift_layout = QGridLayout(shift_group)

        maxblack_label = QLabel(_("Max black for full correction"))
        maxblack_info = InfoButton()
        maxblack_info.clicked.connect(self._show_maxblack_info)
        self.maxblack_spin = QSpinBox()
        self.maxblack_spin.setRange(0, 255)
        self.maxblack_spin.setValue(44)  # Default: blackpoint + max_blackshift
        self.maxblack_spin.valueChanged.connect(self._on_parameters_changed)

        max_blackshift_label = QLabel(_("Max black point change"))
        max_blackshift_info = InfoButton()
        max_blackshift_info.clicked.connect(self._show_max_blackshift_info)
        self.max_blackshift_spin = QSpinBox()
        self.max_blackshift_spin.setRange(0, 255)
        self.max_blackshift_spin.setValue(30)
        self.max_blackshift_spin.valueChanged.connect(self._on_parameters_changed)

        minwhite_label = QLabel(_("Min white for full correction"))
        minwhite_info = InfoButton()
        minwhite_info.clicked.connect(self._show_minwhite_info)
        self.minwhite_spin = QSpinBox()
        self.minwhite_spin.setRange(0, 255)
        self.minwhite_spin.setValue(240)
        self.minwhite_spin.valueChanged.connect(self._on_parameters_changed)

        max_whiteshift_label = QLabel(_("Max white point change"))
        max_whiteshift_info = InfoButton()
        max_whiteshift_info.clicked.connect(self._show_max_whiteshift_info)
        self.max_whiteshift_spin = QSpinBox()
        self.max_whiteshift_spin.setRange(0, 255)
        self.max_whiteshift_spin.setValue(255)
        self.max_whiteshift_spin.valueChanged.connect(self._on_parameters_changed)

        shift_layout.addWidget(maxblack_label, 0, 0)
        shift_layout.addWidget(maxblack_info, 0, 1)
        shift_layout.addWidget(self.maxblack_spin, 0, 2)
        shift_layout.addWidget(max_blackshift_label, 1, 0)
        shift_layout.addWidget(max_blackshift_info, 1, 1)
        shift_layout.addWidget(self.max_blackshift_spin, 1, 2)
        shift_layout.addWidget(minwhite_label, 2, 0)
        shift_layout.addWidget(minwhite_info, 2, 1)
        shift_layout.addWidget(self.minwhite_spin, 2, 2)
        shift_layout.addWidget(max_whiteshift_label, 3, 0)
        shift_layout.addWidget(max_whiteshift_info, 3, 1)
        shift_layout.addWidget(self.max_whiteshift_spin, 3, 2)

        # Add groups to levels tab
        levels_layout.addWidget(points_group)
        levels_layout.addWidget(clip_group)
        levels_layout.addWidget(shift_group)
        levels_layout.addStretch()

        # ===== ADVANCED TAB =====
        # Sampling Mode

        # Title + InfoButton for mode_group
        mode_label = QLabel(_("Black/White Point Sampling Mode"))
        mode_info = InfoButton()
        mode_info.clicked.connect(self._show_mode_info)
        mode_header_layout = QHBoxLayout()
        mode_header_layout.setContentsMargins(-1, -1, -1, 0)  # left, top, right, bottom
        mode_header_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)  # button placement
        mode_header_layout.addWidget(mode_label)
        mode_header_layout.addWidget(mode_info)

        mode_group = QGroupBox()
        mode_layout = QHBoxLayout(mode_group)

        mode_label = QLabel(_("Mode"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["smooth", "smoother", "histogram", "perceptive"])
        self.mode_combo.setCurrentText("perceptive")
        self.mode_combo.currentTextChanged.connect(self._on_parameters_changed)

        mode_layout.addWidget(mode_label)
        mode_layout.addWidget(self.mode_combo)

        # Model selection (moved from Basic tab)
        model_selection_group = QGroupBox(_("Curve Model"))
        model_selection_layout = QVBoxLayout(model_selection_group)

        # Model selection
        model_description = QLabel(_("Select model for automatic correction"))
        model_description.setWordWrap(False)

        model_info = InfoButton()
        model_info.clicked.connect(self._show_model_info)

        model_description_layout = QHBoxLayout()  # Place InfoButton
        model_description_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        model_description_layout.addWidget(model_description)
        model_description_layout.addWidget(model_info)

        # Model selection dropdown
        model_selector_layout = QHBoxLayout()
        model_label = QLabel(_("Model"))
        self.model_combo = QComboBox()

        # Scan for model files
        models_dir = resource_path("models")
        if models_dir.exists():
            for model_file in sorted(models_dir.glob("*.onnx")):
                self.model_combo.addItem(model_file.name, str(model_file))
        if self.model_combo.count() == 0:
            QMessageBox.warning(
                self,
                _("No Curve Models Found"),
                "\n\n".join([
                    _("No curve model files (*.onnx) were found in the models directory."),
                    str(models_dir),
                    _("Automatic Curve Correction will not be available."),
                    _("Please download a curve model file and place it in the models directory."),
                ]),
                QMessageBox.StandardButton.Ok
            )
            self.model_combo.addItem("No models folder", "")
            # Disconnect and disable automatic_curve_correction toggle switch
            self.automatic_curve_correction.stateChanged.disconnect(self._on_parameters_changed)
            self.automatic_curve_correction.setChecked(False)
            self.automatic_curve_correction.setEnabled(False)
            self.automatic_curve_correction.setToolTip(_("Automatic Curve Correction unavailable - no models found"))

        self.model_combo.setCurrentText(DEFAULT_MODEL)  # ignored if not found

        self.model_combo.currentIndexChanged.connect(self._on_model_selected)
        self.model_combo.currentIndexChanged.connect(self._on_parameters_changed)

        model_selector_layout.addWidget(model_label)
        model_selector_layout.addWidget(self.model_combo)

        model_selection_layout.addLayout(model_description_layout)
        model_selection_layout.addLayout(model_selector_layout)

        # Add Color Management Section
        icc_group = QGroupBox(_("Color Management"))
        icc_layout = QVBoxLayout(icc_group)
        BUILTIN_ICC_PROFILES = [
            'Adobe RGB (1998)', 'Apple RGB', 'Best RGB', 'Beta RGB', 'Bruce RGB',
            'CIE RGB', 'ColorMatch RGB', 'Don RGB 4', 'ECI RGB v2', 'Ekta Space PS5',
            'Linear Rec709 RGB', 'Linear Rec2020 RGB', 'NTSC RGB', 'PAL/SECAM RGB',
            'ProPhoto RGB', 'Rec2020 RGB', 'Rec709 RGB', 'SMPTE-C RGB',
            'sRGB', 'sRGB v4 ICC preference', 'Wide Gamut RGB', 'D50 XYZ']

        # Input color profile
        icc_in_description = QLabel(_("Assign source color profile"))
        icc_in_description.setWordWrap(False)
        icc_in_info = InfoButton()
        icc_in_info.clicked.connect(self._show_icc_in_info)

        icc_in_description_layout = QHBoxLayout()  # place InfoButton
        icc_in_description_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        icc_in_widgets_layout = QHBoxLayout()
        self.icc_in = QComboBox()
        self.icc_in.addItem(_("From input image or sRGB"))
        for profile in BUILTIN_ICC_PROFILES:
            self.icc_in.addItem(profile, userData=profile)
        self.icc_in.currentIndexChanged.connect(self._on_parameters_changed)

        # Add custom attr to identify user-added items in utils.session.get_state
        self.icc_in.builtin_items = [self.icc_in.itemText(i) for i in range(self.icc_in.count())]

        # for speed: use combo with least items as height reference
        browse_icc_in_button = IconButton('folder-open.svg', refs=(self.mode_combo,))
        browse_icc_in_button.clicked.connect(lambda: self._browse_icc(self.icc_in))

        icc_in_description_layout.addWidget(icc_in_description)
        icc_in_description_layout.addWidget(icc_in_info)
        icc_in_widgets_layout.addWidget(self.icc_in)
        icc_in_widgets_layout.addWidget(browse_icc_in_button)

        # Output color profile
        icc_out_description = QLabel(_("Set target color profile"))
        icc_out_description.setWordWrap(False)
        icc_out_info = InfoButton()
        icc_out_info.clicked.connect(self._show_icc_out_info)

        icc_out_description_layout = QHBoxLayout()
        icc_out_description_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        icc_out_widgets_layout = QHBoxLayout()
        self.icc_out = QComboBox()
        self.icc_out.addItem(_("Keep source color profile"))
        for profile in BUILTIN_ICC_PROFILES:
            self.icc_out.addItem(profile, userData=profile)
        self.icc_out.currentIndexChanged.connect(self._on_parameters_changed)

        # add custom attr to identify user-added items in utils.session.get_state
        self.icc_out.builtin_items = [self.icc_out.itemText(i) for i in range(self.icc_out.count())]

        # for speed: use combo with least items as height reference
        browse_icc_out_button = IconButton('folder-open.svg', refs=(self.model_combo,))
        browse_icc_out_button.clicked.connect(lambda: self._browse_icc(self.icc_out))

        icc_out_description_layout.addWidget(icc_out_description)
        icc_out_description_layout.addWidget(icc_out_info)
        icc_out_widgets_layout.addWidget(self.icc_out)
        icc_out_widgets_layout.addWidget(browse_icc_out_button)

        # Rendering intent
        rendering_intent_description = QLabel(_("Rendering Intent"))
        rendering_intent_description.setWordWrap(False)
        rendering_intent_info = InfoButton()
        rendering_intent_info.clicked.connect(self._show_rendering_intent_info)

        self.rendering_intent = QComboBox()
        self.rendering_intent.addItem(_("Recommended"))
        self.rendering_intent.addItem(_("Perceptual"), userData="perceptual")
        self.rendering_intent.addItem(_("Relative colorimetric"), userData="relative")
        self.rendering_intent.addItem(_("Saturation"), userData="saturation")
        self.rendering_intent.addItem(_("Absolute colorimetric"), userData="absolute")
        self.rendering_intent.currentIndexChanged.connect(self._on_parameters_changed)

        rendering_intent_widgets_layout = QHBoxLayout()
        rendering_intent_widgets_layout.addWidget(rendering_intent_description)
        rendering_intent_widgets_layout.addWidget(rendering_intent_info)
        rendering_intent_widgets_layout.addStretch()
        rendering_intent_widgets_layout.addWidget(self.rendering_intent)

        # Model space
        model_space_description = QLabel(_("Model input adaptation"))
        model_space_description.setWordWrap(False)
        model_space_info = InfoButton()
        model_space_info.clicked.connect(self._show_model_space_info)

        model_space_widgets_layout = QHBoxLayout()
        self.model_space = QComboBox()
        self.model_space.addItem(_("Default"), userData="sRGB")
        self.model_space.addItem(_("Only Gamma"), userData="gamma")
        self.model_space.addItem(_("Off"), userData="none")
        self.model_space.currentIndexChanged.connect(self._on_parameters_changed)

        model_space_widgets_layout.addWidget(model_space_description)
        model_space_widgets_layout.addWidget(model_space_info)
        model_space_widgets_layout.addStretch()
        model_space_widgets_layout.addWidget(self.model_space)

        icc_layout.addLayout(icc_in_description_layout)
        icc_layout.addLayout(icc_in_widgets_layout)
        icc_layout.addLayout(icc_out_description_layout)
        icc_layout.addLayout(icc_out_widgets_layout)
        icc_layout.addLayout(rendering_intent_widgets_layout)
        icc_layout.addLayout(model_space_widgets_layout)

        # Add the groups to the advanced tab
        advanced_layout.addWidget(model_selection_group)
        advanced_layout.addLayout(mode_header_layout)
        advanced_layout.addWidget(mode_group)
        advanced_layout.addWidget(icc_group)
        advanced_layout.addStretch()

        # ===== HELP TAB =====
        # About section
        about_group = QGroupBox()
        about_layout = QVBoxLayout()
        about_layout.addStretch()

        # Add logo
        logo_label = QLabel()
        logo_icon_size = 64 if small_screen else 128
        logo_pixmap = QPixmap(str(resource_path(f"icons/icon{logo_icon_size}.png")))
        if logo_pixmap.isNull():
            print("DEBUG: logo_pixmap is null")
            icon_path = resource_path(f"icons/icon{logo_icon_size}.png")
            print(f"icon path: {icon_path}")
            print(f"exists: {icon_path.exists()}")
        logo_label.setPixmap(logo_pixmap)
        about_layout.addWidget(logo_label, alignment=Qt.AlignmentFlag.AlignCenter)

        # Version and copyright
        version_label = QLabel(f"Version {__version__}")
        version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        about_layout.addWidget(version_label)

        copyright_label = QLabel("Copyright © 2026 Marius Wanko.\nAll rights reserved.")
        copyright_label.setWordWrap(True)
        copyright_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        about_layout.addWidget(copyright_label)

        about_layout.addStretch()
        about_group.setLayout(about_layout)
        about_group.setFixedHeight(pw.height())

        # Privacy Policy section
        privacy_group = QGroupBox(_("Privacy Policy"))
        privacy_layout = QVBoxLayout()

        privacy_text = QLabel(_("No ads, no trackers, no third-party services.<br>"
            "See <a href='https://retroshine.eu/privacy_policy.html'>Privacy Policy</a> "
            "for more information."))
        privacy_text.setWordWrap(True)
        privacy_text.setOpenExternalLinks(True)
        privacy_layout.addWidget(privacy_text)

        privacy_group.setLayout(privacy_layout)
        help_layout.addWidget(privacy_group)

        # License section
        license_group = QGroupBox(_("License"))
        license_layout = QVBoxLayout()

        autolevels_text = QLabel(_("RetroShine uses <a href='https://pypi.org/project/autolevels/'>"
            "AutoLevels</a> as its backend processing engine."))
        autolevels_text.setWordWrap(True)
        autolevels_text.setOpenExternalLinks(True)
        license_layout.addWidget(autolevels_text)

        license_info = QLabel(_("<a href='https://github.com/yellowdolphin/retroshine'>RetroShine</a> and "
            "<a href='https://github.com/yellowdolphin/autolevels'>AutoLevels</a> are free, open-source software "
            "available on <a href='https://github.com/yellowdolphin'>GitHub</a>. RetroShine is licensed "
            "under <a href='https://github.com/yellowdolphin/retroshine/blob/master/LICENSE'>GPL-3.0-only</a>. "
            "Licenses of dynamically linked libraries can be found "
            "<a href='https://github.com/yellowdolphin/retroshine/blob/master/NOTICE.txt'>here</a>."))
        license_info.setWordWrap(True)
        license_info.setOpenExternalLinks(True)
        license_layout.addWidget(license_info)

        # Bugs and feature requests
        bugs_group = QGroupBox(_("Bugs && Feature Requests"))
        bugs_layout = QVBoxLayout()
        bugs_label = QLabel(_("Bugs and feature requests are welcome! Raise an issue "
            "<a href='https://github.com/yellowdolphin/autolevels/issues'>here</a> "
            "or send an email to <a href='mailto:contact@retroshine.eu'>contact@retroshine.eu</a>"))
        bugs_label.setWordWrap(True)
        bugs_label.setOpenExternalLinks(True)
        bugs_layout.addWidget(bugs_label)
        bugs_group.setLayout(bugs_layout)
        help_layout.addWidget(bugs_group)

        license_group.setLayout(license_layout)
        help_layout.addWidget(license_group)

        # Uninstall button (Linux only)
        if sys.platform.startswith('linux'):
            globally_installed = Path('/usr/share/applications/retroshine.desktop').exists()
            locally_installed = (Path.home() / '.local/share/applications/retroshine.desktop').exists()
            if globally_installed or locally_installed:
                self.uninstall_button = QPushButton(_("Uninstall"))
                self.uninstall_button.clicked.connect(self._uninstall_linux)
                help_layout.addWidget(self.uninstall_button)

        help_layout.addStretch()

        # ===== PREFERENCES TAB =====
        self.resume_sessions = QCheckBox(_("Resume sessions"))
        self.resume_sessions.stateChanged.connect(self._on_parameters_changed)

        self.show_output_path = QCheckBox(_("Show full path of output files"))
        self.show_output_path.stateChanged.connect(self._update_file_lists)

        ask_before_processing_layout = QVBoxLayout()
        ask_before_processing_combo_layout = QHBoxLayout()
        ask_before_processing_label = QLabel(_("Ask before processing files"))
        self.ask_before_processing = QComboBox()
        self.ask_before_processing.addItem(_("Always"), userData="always")
        self.ask_before_processing.addItem(_("Only if files are overwritten"), userData="only if files are overwritten")
        self.ask_before_processing.addItem(_("Only if input and output folder are identical"), userData="only if input and output folder are identical")
        self.ask_before_processing.addItem(_("Never"), userData="never")
        self.ask_before_processing.currentIndexChanged.connect(self._on_parameters_changed)
        ask_before_processing_layout.addWidget(ask_before_processing_label)
        ask_before_processing_combo_layout.addStretch()
        ask_before_processing_combo_layout.addWidget(self.ask_before_processing)
        ask_before_processing_layout.addLayout(ask_before_processing_combo_layout)
        icc_display_description = QLabel(_("Display ICC profile"))
        self.icc_display = QComboBox()
        self.icc_display.addItem("sRGB", userData="sRGB")  # default
        self.icc_display.currentIndexChanged.connect(self._on_parameters_changed)

        # for speed: use combo with least items as height reference
        browse_icc_display_button = IconButton('folder-open.svg', refs=(self.mode_combo,))
        browse_icc_display_button.clicked.connect(lambda: self._browse_icc(self.icc_display))
        icc_display_layout = QHBoxLayout()
        icc_display_layout.addWidget(icc_display_description)
        icc_display_layout.addWidget(self.icc_display)
        icc_display_layout.addWidget(browse_icc_display_button)

        # Add custom attr to identify user-added items in utils.session.get_state
        self.icc_display.builtin_items = [self.icc_display.itemText(i) for i in range(self.icc_display.count())]

        preferences_layout.addWidget(self.resume_sessions)
        preferences_layout.addWidget(self.show_output_path)
        preferences_layout.addLayout(ask_before_processing_layout)
        preferences_layout.addLayout(icc_display_layout)
        preferences_layout.addStretch()

        # Add tabs to tab widget
        self.tab_widget.addTab(basic_tab, _("Basic"))
        self.tab_widget.addTab(levels_tab, _("Levels"))
        self.tab_widget.addTab(advanced_tab, _("Advanced"))
        self.tab_widget.addTab(help_tab, _("Help"))
        self.tab_widget.addTab(preferences_tab, "☰")

        # Place curve_plot widget above the tabs
        control_panel_layout = QVBoxLayout()
        control_panel_layout.addWidget(pw)
        control_panel_layout.addWidget(about_group)
        control_panel_layout.addWidget(self.tab_widget)

        # Add tab widget to main layout
        main_layout.addLayout(control_panel_layout)

        # Add reset button
        reset_button = QPushButton(_("Reset to Defaults"))
        reset_button.clicked.connect(self._reset_parameters)
        main_layout.addWidget(reset_button)

        # Panel default state: UI parameters (not params parameters!)
        self.defaults = {
            "mode_combo": "perceptive",
            "gamma_spin": 1.0,
            "gamma_r_spin": 1.0,
            "gamma_g_spin": 1.0,
            "gamma_b_spin": 1.0,
            "saturation_spin": 1.0,
            "blackpoint_spin": 14,
            "whitepoint_spin": 255,
            "blackclip_spin": 0.002,
            "whiteclip_spin": 0.001,
            "max_blackshift_spin": 30,
            "max_whiteshift_spin": 30,
            "maxblack_spin": 44,
            "minwhite_spin": 240,
            "icc_in": 0,
            "icc_out": 0,
            "icc_display": 0,
            "rendering_intent": 0,
            "model_space": 0,
            "model_combo": DEFAULT_MODEL,
            "automatic_curve_correction": True,
            "show_output_path": True,
            "ask_before_processing": 0,
        }

        # Initialize parameters with defaults
        self._on_parameters_changed()

    def _on_model_selected(self, index=None):
        """Handle model selection from combo box."""
        model_path = self.model_combo.currentData()
        if model_path != self.current_parameters["model"]:
            self.model_changed.emit(model_path)


    def _reset_parameters(self):
        """Reset all GUI controls to default values"""
        set_state(self, self.defaults)

        # Reset ROI
        main_window = self.window()
        if hasattr(main_window, 'preview') and hasattr(main_window.preview, 'image_display'):
            main_window.preview.image_display.reset_roi()

        # Update parameters
        self._on_parameters_changed()

    def _update_file_lists(self):
        """Update file lists when `show output path` preference changes."""
        main_window = self.window()
        if main_window and hasattr(main_window, 'file_panel'):
            main_window.file_panel._update_file_lists()

    def _on_parameters_changed(self, *args, **kwargs):
        """Update parameters when any control changes."""
        # Update parameters
        params = {}

        # Model
        automatic_curve_correction = self.automatic_curve_correction.isChecked()
        model_path = self.model_combo.currentData()
        if model_path and automatic_curve_correction:
            params["model"] = model_path
            self.tab_widget.setTabEnabled(1, False)
            self.mode_combo.setEnabled(False)
        else:
            self.tab_widget.setTabEnabled(1, True)
            self.mode_combo.setEnabled(True)

        # Mode
        params["mode"] = self.mode_combo.currentText()
        if params["mode"] == "histogram":
            params["mode"] = "hist"
        if params["mode"] in ["smooth", "smoother"]:
            self.blackclip_spin.setEnabled(False)
            self.whiteclip_spin.setEnabled(False)
            self.blackclip_spin.setToolTip(_('no clipping in mode “{mode}”').format(mode=params["mode"]))
            self.whiteclip_spin.setToolTip(_('no clipping in mode “{mode}”').format(mode=params["mode"]))
        else:
            self.blackclip_spin.setEnabled(True)
            self.whiteclip_spin.setEnabled(True)
            self.blackclip_spin.setToolTip("")
            self.whiteclip_spin.setToolTip("")

        # Region Of Interest
        main_window = self.window()
        if hasattr(main_window, 'preview') and hasattr(main_window.preview, 'roi'):
            roi = main_window.preview.roi
            if roi != (0, 1, 0, 1):
                params["roi"] = roi

        # export
        if hasattr(main_window, 'file_panel') and hasattr(main_window.file_panel, 'output_format'):
            export = main_window.file_panel.output_format.currentData()['export']
            if export:
                params['export'] = export

        # Gamma
        gamma = self.gamma_spin.value()
        gamma_r = self.gamma_r_spin.value() * gamma
        gamma_g = self.gamma_g_spin.value() * gamma
        gamma_b = self.gamma_b_spin.value() * gamma
        if any(val != 1.0 for val in (gamma_r, gamma_g, gamma_b)):
            params["gamma"] = f'{gamma_r:.2f} {gamma_g:.2f} {gamma_b:.2f}'.split()

        # Saturation
        saturation = self.saturation_spin.value()
        if saturation != 1.0:
            params["saturation"] = str(saturation)

        # Black/White points
        blackpoint = self.blackpoint_spin.value()
        if blackpoint != 14:
            params["blackpoint"] = str(blackpoint)

        if self.keep_whitepoint.isChecked():
            # grey out whitepoint spin box
            self.whitepoint_spin.setEnabled(False)
        else:
            # enable whitepoint spin box
            self.whitepoint_spin.setEnabled(True)
            whitepoint = self.whitepoint_spin.value()
            params["whitepoint"] = str(whitepoint)

        # Clip settings
        blackclip = self.blackclip_spin.value()
        if blackclip != 0.002:
            params["blackclip"] = str(blackclip)

        whiteclip = self.whiteclip_spin.value()
        if whiteclip != 0.001:
            params["whiteclip"] = str(whiteclip)

        # Shift limits
        max_blackshift = self.max_blackshift_spin.value()
        if max_blackshift != 30:
            params["max_blackshift"] = str(max_blackshift)

        max_whiteshift = self.max_whiteshift_spin.value()
        if max_whiteshift != 30:
            params["max_whiteshift"] = str(max_whiteshift)

        maxblack = self.maxblack_spin.value()
        if maxblack != 44:
            params["maxblack"] = str(maxblack)

        minwhite = self.minwhite_spin.value()
        if minwhite != 240:
            params["minwhite"] = str(minwhite)

        # Input ICC profile
        if self.icc_in.currentIndex() > 0:
            params["input_icc_profile"] = self.icc_in.currentData()
        else:
            params.pop("input_icc_profile", None)

        # Output ICC profile
        if self.icc_out.currentIndex() > 0:
            params["output_icc_profile"] = self.icc_out.currentData()
        else:
            params.pop("output_icc_profile", None)

        # Display ICC profile (always required for preview)
        params["display_icc_profile"] = self.icc_display.currentData()

        # Rendering intent
        if self.rendering_intent.currentIndex() > 0:
            params["rendering_intent"] = self.rendering_intent.currentData()
            print(f"param rendering_intent set to {params['rendering_intent']}")
        else:
            params.pop("rendering_intent", None)

        # Model space
        if 'model' in params:
            params["model_space"] = self.model_space.currentData()
        else:
            params.pop("model_space", None)

        # Update current parameters and emit signal
        self.current_parameters = params
        self.parameters_changed.emit(params)

    def _browse_icc(self, combo):
        filter_icc_str = ' '.join(f'*{e} *{e.upper()}' for e in ['.icc', '.icm'])
        filter_images_str = ' '.join(f'*{e} *{e.upper()}' for e in Image.registered_extensions())
        most_common_icc_path = r'C:\Windows\System32\spool\drivers\color' if (os.name == 'nt') else '/usr/share/color/icc/colord'
        file_path, __ = QFileDialog.getOpenFileName(
            self,
            _("Select ICC Profile"),
            combo.currentData() if (combo.currentIndex() > 0) else most_common_icc_path,
            f"Image or ICC Files ({filter_icc_str} {filter_images_str})"
        )
        if file_path:
            index = combo.findData(file_path)
            if index == -1:
                # Create new item with this path and select it
                combo.addItem(Path(file_path).stem, file_path)
                combo.setCurrentIndex(combo.count() - 1)
            else:
                # Path already registered, select it
                combo.setCurrentIndex(index)

    def _show_maxblack_info(self):
        """Show help information about the max black."""
        QMessageBox.information(self, _("Max black for full correction"),
                                _('Some images have a very high black point because they show '
                                  'scenes with naturally low contrast. You can use this parameter '
                                  'to set an upper limit for what is considered “black”.<br><br>'
                                  'If the measured black point is higher than this value, '
                                  'it will only be shifted by a smaller amount, defined by the '
                                  '“<code>Max black point change</code>” parameter below.'))

    def _show_max_blackshift_info(self):
        """Show help information about the max black shift."""
        QMessageBox.information(self, _("Max black point change"),
                                _("If an image has low contrast, this parameter limits the "
                                  "correction of shadows by setting an upper limit for the "
                                  "shift applied to the black point.<br><br>"
                                  "The same limit applies either to all color channels or to none (if "
                                  "no low contrast is detected)."))

    def _show_minwhite_info(self):
        """Show help information about the min white."""
        QMessageBox.information(self, _("Min white for full correction"),
                                _('Most photos (JPEG, 8-bit, sRGB) that were not professionally '
                                  'edited have clipped highlights (areas with a pixel value of 255) '
                                  'or are underexposed. This is particularly true for outdoor scenes, '
                                  'which typically have a much larger dynamic range (range of '
                                  'light intensities) than JPEG can handle. <br><br>'
                                  'Sometimes only some of the three color channels '
                                  'reach a value of 255 because white balance has been '
                                  'adjusted without proper highlight reconstruction. In this case, '
                                  'the best option is to restore the white point '
                                  '(“<code>Target white</code>”) and adjust white balance using '
                                  '<i>Gamma Correction</i>.<br><br>'
                                  'This parameter sets a lower limit for what is considered “white”. '
                                  'If the measured white point is lower than this value (in any '
                                  'channel), RetroShine preserves hue and saturation of the white '
                                  'point instead of shifting all three channels to '
                                  '“<code>Target white</code>”.'))

    def _show_max_whiteshift_info(self):
        """Show help information about the max white shift."""
        QMessageBox.information(self, _("Max white point change"),
                                _('This parameter limits the maximum shift applied to the white point '
                                  'in underexposed images.'))

    def _show_model_info(self):
        """Show help information about the curve model."""
        QMessageBox.information(self, _("Curve Model Info"),
                                _("The curve model predicts for each image an optimal set of curves, "
                                "one per color channel. You can download a free curve model from "
                                "<a href='https://github.com/yellowdolphin/darktable-autolevels-module/releases/download/v1.0.0rc/free_xcittiny_wa14.onnx'>github</a> "
                                "or our <a href='https://retroshine.eu/download/free_xcittiny_wa14.onnx'>webpage</a>."
                                "<br><br>Automatic Curve Correction disables the manual settings on the "
                                '“Levels” tab.'))

    def _show_mode_info(self):
        """Show help information about the sampling mode."""
        QMessageBox.information(self, _("Black/White Point Sampling Mode"),
                                _('When black and white points are simply calculated as minimum '
                                '(maximum) pixel values, the result is strongly affected by '
                                'noise, sharpening, and compression artifacts. To avoid '
                                'this, select one of the following methods:'
                                "<dl><dt><b>smooth</b></dt><dd style='margin-bottom: 12px;'>"
                                'Takes the pixel min/max values from a copy of the image '
                                'smoothened with a 3×3 envelope to compensate for '
                                'noise/sharpen effects.</dd>'
                                "<dt><b>smoother</b></dt><dd style='margin-bottom: 12px;'>"
                                'Does the same with a 5×5 envelope.</dd>'
                                "<dt><b>histogram</b></dt><dd style='margin-bottom: 12px;'>"
                                'Allows a certain fraction of pixels (clipping threshold) to be darker '
                                '(brighter) than the black (white) point, respectively. '
                                'The clipping thresholds can be set on the “Levels” tab (Clipping Settings). </dd>'
                                "<dt><b>perceptive</b></dt><dd style='margin-bottom: 12px;'>"
                                'Does the same with a weighted histogram, '
                                'which is slower but can improve the black point of '
                                'images with color cast.</dd></dl>'))

    def _show_icc_in_info(self):
        """Show help information about input ICC profiles."""
        QMessageBox.information(self, _("Input ICC Profile Info"),
                                _(
                                "Color profiles help to correctly display and process images.<br><br>"
                                "By default, RetroShine looks for an ICC profile embedded in your "
                                "input images as metadata. If none is found, sRGB is used as the default. "
                                "You can assign a different profile (for all images) by selecting either "
                                "a built-in profile or browsing for an ICC/ICM file or another image that "
                                "contains an embedded ICC profile (its pixel content is ignored).<br><br>"
                                "<em>Pro Tip</em>: When scanning images, the raw data is usually converted to sRGB "
                                "color space by the scan software using a generic device ICC profile for your "
                                "scanner model. This conversion loses information and is irreversible. "
                                "Alternatively, you can disable color adaptation in the scan program "
                                "and save the images in the original/RAW color space. Then you can specify "
                                "the ICC file for your scanner here to apply it <em>after</em> "
                                "curve corrections, which yields better results.<br><br>"
                                "If you still experience high black points or color casts, try changing "
                                "<em>Model input adaptation</em>."))

    def _show_icc_out_info(self):
        """Show help information about output ICC profiles."""
        QMessageBox.information(self, _("Output ICC Profile Info"),
                                _("Specify a color profile for the processed image. "
                                "By default, the color profile is not changed. You can convert "
                                "the output images to a different ICC profile by selecting either "
                                "a built-in profile, browsing for an ICC/ICM file, or another image file "
                                "that contains the ICC profile you want.<br><br>"
                                "The processed images are always saved with their ICC profiles embedded "
                                "(as long as the profile is known)."))

    def _show_rendering_intent_info(self):
        """Show help information about rendering intents."""
        QMessageBox.information(self, _("Rendering Intent Info"),
                                _("Specify the rendering intent for color conversion. "
                                "The rendering intent determines how colors are mapped when converting "
                                "from one color space to another.<br><br>"
                                "<b>Recommended</b>: Automatically selects the most appropriate rendering intent "
                                "based on your source and target color spaces.<br><br>"
                                "<b>Perceptual</b>: Preserves the visual relationship between colors, useful for "
                                "images where color relationships are more important than absolute accuracy.<br><br>"
                                "<b>Relative colorimetric</b>: Maintains the exact color values for colors that "
                                "can be reproduced in the target space, while mapping out-of-gamut colors "
                                "to the closest reproducible ones.<br><br>"
                                "<b>Saturation</b>: Emphasizes color intensity and contrast, useful for graphics "
                                "and images where vibrant colors are desired.<br><br>"
                                "<b>Absolute colorimetric</b>: Similar to relative colorimetric but includes "
                                "correction for the illuminant, useful for proofing and color-critical "
                                "applications."))

    def _show_model_space_info(self):
        """Show help information about model input adaptation."""
        QMessageBox.information(self, _("Model input adaptation Info"),
                                _("Some device ICC profiles with lookup tables produce artifacts that can confuse "
                                "the curve prediction model for automatic curve correction. This leads to incomplete "
                                "removal of color casts or artificially high black points.<br><br>"
                                "In this case, try the <b>Only Gamma</b> option. The <b>Off</b> setting only works "
                                "for input images that were saved with a display gamma of 2.2."))

    def _uninstall_linux(self):
        reply = QMessageBox.question(
            self,
            _("Uninstall RetroShine"),
            _("Are you sure you want to uninstall RetroShine from your system?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        from subprocess import run, CalledProcessError
        try:
            result = run(['dpkg', '-l', 'retroshine'], capture_output=True, text=True)
            if 'ii  retroshine' in result.stdout:
                # Let GUI process events before showing auth dialog to avoid "unresponsive" popup
                QApplication.processEvents()
                try:
                    run(['pkexec', 'apt', 'remove', 'retroshine', '-y'], check=True)
                except CalledProcessError as e:
                    if e.returncode == 126:  # PolicyKit authentication failed
                        QMessageBox.warning(
                            self,
                            _("Authentication Failed"),
                            _("Authentication was cancelled or failed. Uninstallation aborted."),
                            QMessageBox.StandardButton.Ok
                        )
                    else:
                        QMessageBox.warning(
                            self,
                            _("Uninstall Failed"),
                            f"{_('Failed to remove package:')} {e}",
                            QMessageBox.StandardButton.Ok
                        )
                    return
        except CalledProcessError as e:
            print(f"Failed to check or remove deb package: {e}")
            return

        if Path('/usr/share/applications/retroshine.desktop').exists():
            # Run uninstall script inside AppImage to remove global install
            script_path = Path(__file__).parent.parent.parent.parent / 'uninstall.sh'
            if not script_path.exists():
                print(f"Error: {script_path} not found or no access.")
            try:
                run(['bash', script_path], check=True)
            except CalledProcessError as e:
                print(f"Uninstallation failed: {e}")
                return

        if (Path.home() / '.local/share/applications/retroshine.desktop').exists():
            local_files = [
                'bin/retroshine.AppImage',
                'share/icons/retroshine.png',
                'share/applications/retroshine.desktop',
            ]
            for fn in local_files:
                (Path.home() / '.local' / fn).unlink(missing_ok=True)

        QMessageBox.information(self, _("Uninstall Complete"), _("RetroShine has been removed from your system."))

        # Hide uninstall button after uninstallation
        if hasattr(self, 'uninstall_button'):
            self.uninstall_button.hide()


class InfoButton(QPushButton):
    def __init__(self, text="?", parent=None):
        super().__init__(text, parent)
        self.setFixedSize(18, 18)
        self.setStyleSheet("""
            QPushButton {
                background-color: #226590;  /* Blue */
                color: white;
                font: bold 14px;
                border-radius: 9px;  /* Half of FixedSize */
                /* border: 2px solid #2980b9; */
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:pressed {
                background-color: #1f6690;
            }
        """)
