from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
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
import sys
from pathlib import Path
from retroshine.version import __version__
from retroshine.custom.animated_toggle import AnimatedToggle
from retroshine.utils.packaging import resource_path

DEFAULT_MODEL = 'free_xcittiny_wa14.onnx'  # ignored if not found


class ControlPanel(QWidget):
    parameters_changed = pyqtSignal(dict)
    model_changed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.current_parameters = {}

        # Create main layout with tabs
        main_layout = QVBoxLayout(self)
        tab_widget = QTabWidget()

        # Remove margins in favour of handle widths
        main_layout.setContentsMargins(0, -1, -1, -1)  # left, top, right, bottom

        # Create tabs
        basic_tab = QWidget()
        levels_tab = QWidget()
        advanced_tab = QWidget()
        help_tab = QWidget()

        # Setup tab layouts
        basic_layout = QVBoxLayout(basic_tab)
        levels_layout = QVBoxLayout(levels_tab)
        advanced_layout = QVBoxLayout(advanced_tab)
        help_layout = QVBoxLayout(help_tab)

        # ===== BASIC TAB =====

        # Curve Model Selection
        model_group = QGroupBox("Curve Correction")
        model_layout = QVBoxLayout(model_group)

        # Add enable/disable switch
        highlight_color = self.palette().color(QPalette.ColorRole.Highlight)
        self.automatic_curve_correction = AnimatedToggle(checked_color=highlight_color)
        self.automatic_curve_correction.setFixedSize(self.automatic_curve_correction.sizeHint())
        self.automatic_curve_correction.setChecked(True)
        self.automatic_curve_correction.stateChanged.connect(self._on_parameters_changed)

        automatic_curve_correction_layout = QHBoxLayout()
        automatic_curve_correction_layout.addStretch()
        automatic_curve_correction_layout.addWidget(QLabel("Manual/Levels"))
        automatic_curve_correction_layout.addWidget(self.automatic_curve_correction)
        automatic_curve_correction_layout.addWidget(QLabel("Automatic"))
        automatic_curve_correction_layout.addStretch()

        model_layout.addLayout(automatic_curve_correction_layout)

        # Gamma Correction
        gamma_group = QGroupBox("Gamma Correction")
        gamma_layout = QHBoxLayout(gamma_group)

        gamma_label = QLabel("Gamma:")
        self.gamma_spin = QDoubleSpinBox()
        self.gamma_spin.setRange(0.1, 5.0)
        self.gamma_spin.setSingleStep(0.1)
        self.gamma_spin.setValue(1.0)
        self.gamma_spin.valueChanged.connect(self._on_parameters_changed)

        gamma_layout.addWidget(gamma_label)
        gamma_layout.addWidget(self.gamma_spin)

        # Saturation
        saturation_group = QGroupBox("Saturation")
        saturation_layout = QVBoxLayout(saturation_group)

        sat_value_layout = QHBoxLayout()
        saturation_label = QLabel("Saturation:")
        self.saturation_spin = QDoubleSpinBox()
        self.saturation_spin.setRange(0.0, 3.0)
        self.saturation_spin.setSingleStep(0.1)
        self.saturation_spin.setValue(1.0)
        self.saturation_spin.valueChanged.connect(self._on_parameters_changed)

        sat_value_layout.addWidget(saturation_label)
        sat_value_layout.addWidget(self.saturation_spin)

        self.saturation_first = QCheckBox("Apply saturation before other corrections")
        self.saturation_first.stateChanged.connect(self._on_parameters_changed)

        saturation_layout.addLayout(sat_value_layout)
        saturation_layout.addWidget(self.saturation_first)

        # Add groups to basic tab
        basic_layout.addWidget(model_group)
        basic_layout.addWidget(gamma_group)
        basic_layout.addWidget(saturation_group)
        basic_layout.addStretch()

        # ===== LEVELS TAB =====

        # Black/White point
        points_group = QGroupBox("Black/White Points")
        points_layout = QGridLayout(points_group)

        # Black point
        blackpoint_label = QLabel("Black point:")
        self.blackpoint_spin = QSpinBox()
        self.blackpoint_spin.setRange(0, 100)
        self.blackpoint_spin.setValue(14)
        self.blackpoint_spin.valueChanged.connect(self._on_parameters_changed)

        # White point
        whitepoint_label = QLabel("White point:")
        self.whitepoint_spin = QSpinBox()
        self.whitepoint_spin.setRange(150, 255)
        self.whitepoint_spin.setValue(255)
        self.whitepoint_spin.valueChanged.connect(self._on_parameters_changed)

        points_layout.addWidget(blackpoint_label, 0, 0)
        points_layout.addWidget(self.blackpoint_spin, 0, 1)
        points_layout.addWidget(whitepoint_label, 1, 0)
        points_layout.addWidget(self.whitepoint_spin, 1, 1)

        # Clip settings
        clip_group = QGroupBox("Clip Settings")
        clip_layout = QGridLayout(clip_group)

        blackclip_label = QLabel("Black clip:")
        self.blackclip_spin = QDoubleSpinBox()
        self.blackclip_spin.setRange(0.0, 0.1)
        self.blackclip_spin.setSingleStep(0.001)
        self.blackclip_spin.setDecimals(3)
        self.blackclip_spin.setValue(0.002)
        self.blackclip_spin.valueChanged.connect(self._on_parameters_changed)

        whiteclip_label = QLabel("White clip:")
        self.whiteclip_spin = QDoubleSpinBox()
        self.whiteclip_spin.setRange(0.0, 0.1)
        self.whiteclip_spin.setSingleStep(0.001)
        self.whiteclip_spin.setDecimals(3)
        self.whiteclip_spin.setValue(0.001)
        self.whiteclip_spin.valueChanged.connect(self._on_parameters_changed)

        clip_layout.addWidget(blackclip_label, 0, 0)
        clip_layout.addWidget(self.blackclip_spin, 0, 1)
        clip_layout.addWidget(whiteclip_label, 1, 0)
        clip_layout.addWidget(self.whiteclip_spin, 1, 1)

        # Shift limits
        shift_group = QGroupBox("Shift Limits")
        shift_layout = QGridLayout(shift_group)

        max_blackshift_label = QLabel("Max black shift:")
        self.max_blackshift_spin = QSpinBox()
        self.max_blackshift_spin.setRange(0, 100)
        self.max_blackshift_spin.setValue(30)
        self.max_blackshift_spin.valueChanged.connect(self._on_parameters_changed)

        max_whiteshift_label = QLabel("Max white shift:")
        self.max_whiteshift_spin = QSpinBox()
        self.max_whiteshift_spin.setRange(0, 100)
        self.max_whiteshift_spin.setValue(30)
        self.max_whiteshift_spin.valueChanged.connect(self._on_parameters_changed)

        maxblack_label = QLabel("Max black:")
        self.maxblack_spin = QSpinBox()
        self.maxblack_spin.setRange(0, 100)
        self.maxblack_spin.setValue(44)  # Default: blackpoint + max_blackshift
        self.maxblack_spin.valueChanged.connect(self._on_parameters_changed)

        minwhite_label = QLabel("Min white:")
        self.minwhite_spin = QSpinBox()
        self.minwhite_spin.setRange(150, 255)
        self.minwhite_spin.setValue(240)
        self.minwhite_spin.valueChanged.connect(self._on_parameters_changed)

        shift_layout.addWidget(max_blackshift_label, 0, 0)
        shift_layout.addWidget(self.max_blackshift_spin, 0, 1)
        shift_layout.addWidget(max_whiteshift_label, 1, 0)
        shift_layout.addWidget(self.max_whiteshift_spin, 1, 1)
        shift_layout.addWidget(maxblack_label, 2, 0)
        shift_layout.addWidget(self.maxblack_spin, 2, 1)
        shift_layout.addWidget(minwhite_label, 3, 0)
        shift_layout.addWidget(self.minwhite_spin, 3, 1)

        # Add groups to levels tab
        levels_layout.addWidget(points_group)
        levels_layout.addWidget(clip_group)
        levels_layout.addWidget(shift_group)
        levels_layout.addStretch()

        # ===== ADVANCED TAB =====
        # Sampling Mode

        # Title + InfoButton for mode_group
        mode_label = QLabel("Black/White Point Sampling Mode")
        mode_info = InfoButton()
        mode_info.clicked.connect(self._show_mode_info)
        mode_header_layout = QHBoxLayout()
        mode_header_layout.setContentsMargins(-1, -1, -1, 0)  # left, top, right, bottom
        mode_header_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)  # button placement
        mode_header_layout.addWidget(mode_label)
        mode_header_layout.addWidget(mode_info)

        mode_group = QGroupBox()
        mode_layout = QHBoxLayout(mode_group)

        mode_label = QLabel("Mode:")
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["smooth", "smoother", "hist", "perceptive"])
        self.mode_combo.setCurrentText("smooth")
        self.mode_combo.currentTextChanged.connect(self._on_parameters_changed)

        mode_layout.addWidget(mode_label)
        mode_layout.addWidget(self.mode_combo)

        # Model selection (moved from Basic tab)
        model_selection_group = QGroupBox("Curve Model")
        model_selection_layout = QVBoxLayout(model_selection_group)

        # Model selection
        model_description = QLabel("Select model for automatic correction")
        model_description.setWordWrap(False)

        model_info = InfoButton()
        model_info.clicked.connect(self._show_model_info)

        model_description_layout = QHBoxLayout()  # Place InfoButton
        model_description_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        model_description_layout.addWidget(model_description)
        model_description_layout.addWidget(model_info)

        # Model selection dropdown
        model_selector_layout = QHBoxLayout()
        model_label = QLabel("Model:")
        self.model_combo = QComboBox()

        # Scan for model files
        models_dir = resource_path("_internal/models")
        if models_dir.exists():
            for model_file in sorted(models_dir.glob("*.onnx")):
                self.model_combo.addItem(model_file.name, str(model_file))
        if self.model_combo.count() == 0:
            QMessageBox.warning(
                self,
                "No Curve Models Found",
                "No curve model files (*.onnx) were found in the models directory.\n\n"
                "Automatic Curve Correction will not be available.\n\n"
                "Please download a curve model file and place it in the models directory.",
                QMessageBox.StandardButton.Ok
            )
            self.model_combo.addItem("No models folder", "")
            # Disconnect and disable automatic_curve_correction toggle switch
            self.automatic_curve_correction.stateChanged.disconnect(self._on_parameters_changed)
            self.automatic_curve_correction.setChecked(False)
            self.automatic_curve_correction.setEnabled(False)
            self.automatic_curve_correction.setToolTip("Automatic Curve Correction unavailable - no models found")

        self.model_combo.setCurrentText(DEFAULT_MODEL)  # ignored if not found

        self.model_combo.currentIndexChanged.connect(self._on_model_selected)
        self.model_combo.currentIndexChanged.connect(self._on_parameters_changed)

        model_selector_layout.addWidget(model_label)
        model_selector_layout.addWidget(self.model_combo)

        model_selection_layout.addLayout(model_description_layout)
        model_selection_layout.addLayout(model_selector_layout)

        # Add ICC profile selection
        icc_group = QGroupBox("ICC Profile")
        icc_layout = QVBoxLayout(icc_group)

        icc_description = QLabel("Convert to sRGB color space")
        icc_description.setWordWrap(False)
        icc_info = InfoButton()
        icc_info.clicked.connect(self._show_icc_info)

        icc_description_layout = QHBoxLayout()  # Place InfoButton
        icc_description_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        icc_file_layout = QHBoxLayout()
        self.icc_path = QLineEdit()
        self.icc_path.setPlaceholderText("Select ICC profile file (.icc, .icm)")
        self.icc_path.textChanged.connect(self._on_parameters_changed)

        browse_icc_button = QPushButton("Browse...")
        browse_icc_button.clicked.connect(self._browse_icc)

        icc_description_layout.addWidget(icc_description)
        icc_description_layout.addWidget(icc_info)
        icc_file_layout.addWidget(self.icc_path)
        icc_file_layout.addWidget(browse_icc_button)

        icc_layout.addLayout(icc_description_layout)
        icc_layout.addLayout(icc_file_layout)

        # Add the groups to the advanced tab
        advanced_layout.addWidget(model_selection_group)
        advanced_layout.addLayout(mode_header_layout)
        advanced_layout.addWidget(mode_group)
        advanced_layout.addWidget(icc_group)
        advanced_layout.addStretch()

        # ===== HELP TAB =====
        # About section
        about_group = QGroupBox("About RetroShine")
        about_layout = QVBoxLayout()

        # Add logo
        logo_label = QLabel()
        logo_pixmap = QPixmap(str(resource_path("_internal/icons/icon128.png")))
        logo_label.setPixmap(logo_pixmap.scaled(128, 128, Qt.AspectRatioMode.KeepAspectRatio))
        about_layout.addWidget(logo_label, alignment=Qt.AlignmentFlag.AlignCenter)

        # Version and copyright
        version_label = QLabel(f"Version {__version__}")
        version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        about_layout.addWidget(version_label)

        copyright_label = QLabel("Copyright © 2025 Marius Wanko.\nAll rights reserved.")
        copyright_label.setWordWrap(True)
        copyright_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        about_layout.addWidget(copyright_label)

        about_group.setLayout(about_layout)
        help_layout.addWidget(about_group)

        # Privacy Policy section
        privacy_group = QGroupBox("Privacy Policy")
        privacy_layout = QVBoxLayout()

        privacy_text = QLabel("No ads, no trackers, no third-party services.<br>"
            "See <a href='https://retroshine.eu/privacy_policy.html'>Privacy Policy</a> "
            "for more information.")
        privacy_text.setWordWrap(True)
        privacy_text.setOpenExternalLinks(True)
        privacy_layout.addWidget(privacy_text)

        privacy_group.setLayout(privacy_layout)
        help_layout.addWidget(privacy_group)

        # License section
        license_group = QGroupBox("License")
        license_layout = QVBoxLayout()

        autolevels_text = QLabel("RetroShine uses <a href='https://pypi.org/project/autolevels/'>"
            "AutoLevels</a> as its backend processing engine.")
        autolevels_text.setWordWrap(True)
        autolevels_text.setOpenExternalLinks(True)
        license_layout.addWidget(autolevels_text)

        license_info = QLabel("<a href='https://github.com/yellowdolphin/retroshine'>RetroShine</a> and "
            "<a href='https://github.com/yellowdolphin/autolevels'>AutoLevels</a> are free, open-source software "
            "available on <a href='https://github.com/yellowdolphin'>GitHub</a>. RetroShine is licensed "
            "under <a href='https://github.com/yellowdolphin/retroshine/blob/master/LICENSE'>GPL-3.0-only</a>. "
            "Licenses of dynamically linked libraries can be found "
            "<a href='https://github.com/yellowdolphin/retroshine/blob/master/NOTICE.txt'>here</a>.")
        license_info.setWordWrap(True)
        license_info.setOpenExternalLinks(True)
        license_layout.addWidget(license_info)

        # Bugs and feature requests
        bugs_group = QGroupBox("Bugs && Feature Requests")
        bugs_layout = QVBoxLayout()
        bugs_label = QLabel("Bugs and feature requests are welcome! Raise an issue "
            "<a href='https://github.com/yellowdolphin/autolevels/issues'>here</a> "
            "or send an email to <a href='mailto:contact@retroshine.eu'>contact@retroshine.eu</a>")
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
                self.uninstall_button = QPushButton("Uninstall")
                self.uninstall_button.clicked.connect(self._uninstall_linux)
                help_layout.addWidget(self.uninstall_button)

        help_layout.addStretch()

        # Add tabs to tab widget
        tab_widget.addTab(basic_tab, "Basic")
        tab_widget.addTab(levels_tab, "Levels")
        tab_widget.addTab(advanced_tab, "Advanced")
        tab_widget.addTab(help_tab, "Help")

        # Add tab widget to main layout
        main_layout.addWidget(tab_widget)

        # Add reset button
        reset_button = QPushButton("Reset to Defaults")
        reset_button.clicked.connect(self._reset_parameters)
        main_layout.addWidget(reset_button)

        # Initialize parameters with defaults
        self._on_parameters_changed()

    def _on_model_selected(self, index=None):
        """Handle model selection from combo box."""
        model_path = self.model_combo.currentData()
        if model_path != self.current_parameters["model"]:
            self.model_changed.emit(model_path)

    def _reset_parameters(self):
        # Reset all controls to default values
        self.mode_combo.setCurrentText("smooth")
        self.gamma_spin.setValue(1.0)
        self.saturation_spin.setValue(1.0)
        self.blackpoint_spin.setValue(14)
        self.whitepoint_spin.setValue(255)
        self.blackclip_spin.setValue(0.002)
        self.whiteclip_spin.setValue(0.001)
        self.max_blackshift_spin.setValue(30)
        self.max_whiteshift_spin.setValue(30)
        self.maxblack_spin.setValue(44)
        self.minwhite_spin.setValue(240)
        self.saturation_first.setChecked(False)
        self.icc_path.clear()  # Clear ICC profile path
        self.model_combo.setCurrentText(DEFAULT_MODEL)
        self.automatic_curve_correction.setChecked(True)

        # Clear preview files
        self._clear_preview_files()

        # Update parameters
        self._on_parameters_changed()

    def _clear_preview_files(self):
        """Delete all preview files when parameters change."""
        temp_dir = Path(Path.home()) / ".cache" / "retroshine_preview"
        if temp_dir.exists():
            for file in temp_dir.glob("*"):
                try:
                    file.unlink()
                except Exception as e:
                    print(f"Could not delete preview file {file}: {e}")

    def _on_parameters_changed(self, *args, **kwargs):
        """Update parameters when any control changes."""
        # Clear preview files first
        self._clear_preview_files()

        # Update parameters
        params = {}

        # Model
        automatic_curve_correction = self.automatic_curve_correction.isChecked()
        model_path = self.model_combo.currentData()
        if model_path and automatic_curve_correction:
            params["model"] = model_path

        # Mode
        params["mode"] = self.mode_combo.currentText()

        # Gamma
        gamma = self.gamma_spin.value()
        if gamma != 1.0:
            params["gamma"] = str(gamma)

        # Saturation
        saturation = self.saturation_spin.value()
        if saturation != 1.0:
            params["saturation"] = str(saturation)

        # Black/White points
        blackpoint = self.blackpoint_spin.value()
        if blackpoint != 14:
            params["blackpoint"] = str(blackpoint)

        whitepoint = self.whitepoint_spin.value()
        if whitepoint != 255:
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

        # Saturation options
        if self.saturation_first.isChecked():
            params["saturation_first"] = True

        # ICC profile
        if self.icc_path.text():
            params["icc_profile"] = self.icc_path.text()

        # Update current parameters and emit signal
        self.current_parameters = params
        self.parameters_changed.emit(params)

    def _browse_icc(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select ICC Profile",
            str(Path.home()),
            "ICC Profiles (*.icc *.icm *.ICC *.ICM)"
        )
        if file_path:
            self.icc_path.setText(file_path)

    def _show_model_info(self):
        """Show help information about the curve model."""
        QMessageBox.information(self, "Curve Model Info",
                                "The curve model predicts for each image an optimal set of curves, "
                                "one per color channel. You can download a free curve model from "
                                "<a href='https://www.kaggle.com/models/greendolphin/freecin'>here</a>."
                                "<br><br>Automatic Curve Correction disables the manual settings on the "
                                '"Levels" tab.')

    def _show_mode_info(self):
        """Show help information about the sampling mode."""
        QMessageBox.information(self, "Black/White Point Sampling Mode",
                                'When black and white points are simply calculated as minimum '
                                '(maximum) pixel values, the result is strongly affected by '
                                'noise, sharpening, and compression artifacts. To mitigate '
                                'this, select one of the following methods:'
                                '<dl><dt><b>smooth</b></dt><dd style="margin-bottom: 12px;">'
                                'Takes the pixel min/max values from a copy of the image '
                                'smoothened with a 3x3 envelope to compensate for '
                                'noise/sharpen effects.</dd>'
                                '<dt><b>smoother</b></dt><dd style="margin-bottom: 12px;">'
                                'Does the same with a 5x5 envelope.</dd>'
                                '<dt><b>hist</b></dt><dd style="margin-bottom: 12px;">'
                                'Calculates the values at which a certain '
                                'fraction of pixels is darker '
                                '(brighter) than the black (white) point, respectively. '
                                'The fractions can be set on the "Levels" tab (Clip Settings). </dd>'
                                '<dt><b>perceptive</b></dt><dd style="margin-bottom: 12px;">'
                                'Does the same with a weighted histogram, '
                                'which is slower but can improve the blackpoint of '
                                'images with color cast.</dd></dl>')

    def _show_icc_info(self):
        """Show help information about the ICC profiles."""
        QMessageBox.information(self, "ICC Profile Info",
                                "When scanning images, the raw data is usually converted to sRGB "
                                "color space by the scan software using an ICC profile calibrated to "
                                "the device. Alternatively, you can try disabling the color conversion "
                                "and save the images in the original color space. Then you can specify "
                                "the ICC file for your scanner here to do the conversion <em>after</em> "
                                "curve corrections, which yields better results.<br><br>"
                                "The reason is technical: ICC profiles modify all three color channels "
                                "simultaneously, which channel-wise curve corrections cannot fully "
                                "reverse. Once the color channels are mixed, information is lost and "
                                "any existing color cast becomes difficult to correct without "
                                "introducing visual artifacts.<br><br>"
                                "Note: this option disables 48-bit output.")

    def _uninstall_linux(self):
        reply = QMessageBox.question(
            self,
            "Uninstall RetroShine",
            "Are you sure you want to uninstall RetroShine from your system?",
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
                            "Authentication Failed",
                            "Authentication was cancelled or failed. Uninstallation aborted.",
                            QMessageBox.StandardButton.Ok
                        )
                    else:
                        QMessageBox.warning(
                            self,
                            "Uninstall Failed",
                            f"Failed to remove package: {e}",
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

        QMessageBox.information(self, "Uninstall Complete", "RetroShine has been removed from your system.")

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
