#!/usr/bin/env python3
import sys
from PyQt6.QtWidgets import QApplication
from retroshine.gui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)

    # Set application name (not sure this is necessary)
    app.setApplicationName("RetroShine")

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
