#!/usr/bin/env python3
import sys

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QLoggingCategory
QLoggingCategory.setFilterRules("qt.qpa.wayland.textinput=false")  # avoid focus-change messages

from retroshine.version import __version__


def main():
    if sys.argv[1:] == ["--self-test"]:
        from retroshine.self_test import run
        sys.exit(run())

    app = QApplication(sys.argv)

    from retroshine import i18n  # import after app instantiation, before importing UI modules
    from retroshine.gui.main_window import MainWindow

    # Set application attributes
    app.setApplicationName("RetroShine")  # affects QStandardPaths for session.json etc.
    app.setStyle("Fusion")  # more OS-agnostic

    # Decide layout based on screen size
    screen = app.primaryScreen()
    if screen:
        size = screen.availableSize()
        if size.height() != screen.size().height():
            print(f"Info: detected availableSize {size}")
            # X11: start_menu height is subtracted from availableSize
            # Wayland: size and availableSize are the same
        screen_width = size.width()
        screen_height = size.height()
    else:
        print("Info: no screen detected, using large-screen layout")
        screen_width = 1600
        screen_height = 890

    max_window_decoration_height = 40
    if screen_width < 1600 or screen_height < 890:
        # Adapt to screensize of older laptops (1366x768)
        small_screen = True
        window_size = min(1366, screen_width), min(768, screen_height) - max_window_decoration_height
    else:
        small_screen = False
        window_size = 1600, 890 - max_window_decoration_height

    window = MainWindow(small_screen, window_size)
    if small_screen:
        window.showMaximized()
    else:
        window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
