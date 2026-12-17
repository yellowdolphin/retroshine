import os
import sys
from pathlib import Path

from PyQt6.QtWidgets import QDoubleSpinBox, QWidget, QLineEdit, QComboBox, QCheckBox, QSpinBox
from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QDialog, QFileDialog
from retroshine.custom.animated_toggle import AnimatedToggle


class DeFuse:
    _host_to_portal = {}

    @classmethod
    def get_ui_path(cls, path):
        if sys.platform != "linux":
            return path

        original = os.fspath(path)

        try:
            raw = os.getxattr(
                original,
                "user.document-portal.host-path",
            )
        except OSError:
            return path

        host_path = os.fsdecode(raw.rstrip(b"\0"))
        if not host_path:
            return path

        cls._host_to_portal[host_path] = original
        return Path(host_path) if isinstance(path, Path) else host_path

    @classmethod
    def get_portal_path(cls, path):
        portal_path = cls._host_to_portal.get(os.fspath(path))

        if portal_path is None:
            return path

        return Path(portal_path) if isinstance(path, Path) else portal_path


def get_existing_directory(parent, title, start_folder=""):
    """Open file browser, return the selected directory, or an empty string on cancellation.

    Set the initial directory after dialog construction to bypass Qt's
    static-helper path validation, which can reject portal FUSE paths
    when their parent directories are inaccessible inside the sandbox.

    Use DeFuse's host path, when available, as the initial-location hint
    to avoid portal versions translating a FUSE directory to its parent.
    The selected path is returned unchanged for filesystem access.
    """
    dialog = QFileDialog(parent, title)
    dialog.setFileMode(QFileDialog.FileMode.Directory)
    dialog.setOption(QFileDialog.Option.ShowDirsOnly, True)

    if start_folder:
        hint = DeFuse.get_ui_path(os.fspath(start_folder))
        dialog.setDirectoryUrl(QUrl.fromLocalFile(str(hint)))

    if dialog.exec() == QDialog.DialogCode.Accepted:
        return dialog.selectedUrls()[0].toLocalFile()
    return ""


def get_state(parent: QWidget, parameter_list: list) -> dict:
    """Extracts state from specific widgets on the parent based on a list of names."""
    state = {}
    for name in parameter_list:
        if not hasattr(parent, name):
            print(f"Warning: {name} not found on parent {parent}")
            continue
        widget = getattr(parent, name)

        if isinstance(widget, QLineEdit):
            state[name] = widget.text()
        elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
            state[name] = widget.value()
        elif isinstance(widget, (QCheckBox, AnimatedToggle)):
            state[name] = widget.isChecked()
        elif isinstance(widget, QComboBox) and not hasattr(widget, 'builtin_items'):
            state[name] = widget.currentIndex()
        elif isinstance(widget, QComboBox) and hasattr(widget, 'builtin_items'):
            # For dynamic QComboBoxes: grab the list of user-added items AND the active index
            # Skip built-in items, which might be translated
            builtins = set(widget.builtin_items)
            items = {widget.itemText(i): widget.itemData(i) for i in range(widget.count()) if not widget.itemText(i) in builtins}

            # Filter None values, they are either the default item (with key renamed) or invalid
            items = {key: value for key, value in items.items() if value is not None}

            state[name] = {
                "items": items,
                "index": widget.currentIndex()
            }
        elif isinstance(widget, str):
            # folder_path_portal, output_dir_portal are just str
            state[name] = widget
        else:
            print(f"No state getter for {name}: unknown type {type(widget)}")
    return state


def set_state(parent: QWidget, parameter_dict: dict):
    """Applies a dictionary of states to the corresponding widgets on the parent."""
    for name, value in parameter_dict.items():
        if not hasattr(parent, name):
            continue
        widget = getattr(parent, name)

        if isinstance(widget, QLineEdit):
            widget.setText(str(value))
        elif isinstance(widget, QSpinBox):
            widget.setValue(int(value))
        elif isinstance(widget, QDoubleSpinBox):
            widget.setValue(float(value))
        elif isinstance(widget, (QCheckBox, AnimatedToggle)):
            widget.setChecked(bool(value))
        elif isinstance(widget, QComboBox):
            # Check if we are passing a dynamic state (dict) or a simple index/text
            if isinstance(value, dict) and "items" in value and "index" in value:
                widget.blockSignals(True) # Prevent unintended trigger friction while reloading
                #widget.clear()
                # Sanitize after code changes: filter default and standard_items
                if not hasattr(widget, 'builtin_items'):
                    print(f"Warning: ignoring session state for {name}: widget is no longer dynamic")
                    continue
                builtins = set(widget.builtin_items)  # custom attr that holds all built-in items
                value['items'] = {k: v for k, v in value['items'].items() if v is not None and k not in builtins}

                # Add user-added items to widget and restore current item
                for text, data in value['items'].items():
                    widget.addItem(text, userData=data)
                widget.setCurrentIndex(value["index"])
                widget.blockSignals(False)
            elif isinstance(value, int):
                if 0 <= value < widget.count():
                    widget.setCurrentIndex(value)
                else:
                    print(f"Warning: index {value} out of range for {name}, keeping current/default")
        elif isinstance(widget, str):
            # folder_path_portal, output_dir_portal are just str
            setattr(parent, name, value)
            if name == 'folder_path_portal':
                folder_path_ui = DeFuse.get_ui_path(value)
                parent.folder_path.setText(folder_path_ui)
            if name == 'output_dir_portal':
                output_dir_ui = DeFuse.get_ui_path(value)
                parent.output_dir.setText(output_dir_ui)
        else:
            print(f"No state setter for {name}: unknown type {type(widget)}")
