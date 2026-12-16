#!/usr/bin/env python3
import sys

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QScreen
from retroshine.gui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)

    # Set application name (not sure this is necessary)
    app.setApplicationName("RetroShine")

    # Decide layout based on screen size
    screen = app.primaryScreen()
    if screen:
        size = screen.size()
        rect = screen.availableGeometry() # without taskbars/docks
        screen_width = rect.width()
        screen_height = rect.height()
        print(f"Full Resolution: {size.width()} x {size.height()}")
        print(f"Available Space: {screen_width} x {screen_height}")
    else:
        print("No screen detected, trying with tkinter...")
        try:
            import tkinter  # standard lib, but libtk8.6 no on all Linux distros
            root = tkinter.Tk()
            screen_width = root.winfo_screenwidth()
            screen_height = root.winfo_screenheight()
            root.destroy()
        except Exception as e:
            print(f"Failed to get screen size with tkinter: {e}")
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
