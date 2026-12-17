from PyQt6.QtWidgets import QDoubleSpinBox, QWidget, QLineEdit, QComboBox, QCheckBox, QSpinBox
from retroshine.custom.animated_toggle import AnimatedToggle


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
                widget.setCurrentIndex(value)
        else:
            print(f"No state setter for {name}: unknown type {type(widget)}")
