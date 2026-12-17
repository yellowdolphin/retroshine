#!/usr/bin/env python3
import sys

from PyQt6.QtWidgets import QApplication

def main():
    app = QApplication(sys.argv)

    from retroshine import i18n  # import after app instantiation, before importing UI modules
    from retroshine.gui.main_window import MainWindow

    # Set application name (not sure this is necessary)
    app.setApplicationName("RetroShine")

    # Decide layout based on screen size
    screen = app.primaryScreen()
    if screen:
        size = screen.availableSize()  # Wayland: same as size
        if size.height() != screen.size().height():
            print(f"Info: detected availableSize {size}")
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
        window_size = 1366, 768 - max_window_decoration_height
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
