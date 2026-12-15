# RetroShine

A modern GUI for the autolevels image processing tool.

## Features

- Batch process multiple images
- Live preview of adjustments
- Easy-to-use interface for autolevels parameters
- Cross-platform support (Windows & macOS)

## Development

### Prerequisites

- [uv package manager](https://docs.astral.sh/uv/)
- For Linux: libxcb-cursor0 (`sudo apt install libxcb-cursor0`)
- For Windows: [Microsoft Visual C++ Redistributable (x64)](https://aka.ms/vs/17/release/vc_redist.x64.exe)

### Installation

Clone this repository:

    git clone https://github.com/yellowdolphin/retroshine-gpl.git
    cd retroshine-gpl

Create a virtual environment with all dependencies:

    uv sync --python 3.13

Activate the virtual environment (**Linux**):

    source .venv/bin/activate

Activate the virtual environment (**Windows**):

    venv\Scripts\activate

Download ONNX model [free_xcittiny_wa14.onnx](https://retroshine.eu/download/free_xcittiny_wa14.onnx) and move it into the `models` folder

On **Windows**: delete the following files:

    del .venv\Lib\site-packages\PyQt6\Qt6\bin\msvcp*.dll
    del .venv\Lib\site-packages\PyQt6\Qt6\bin\vcruntime*.dll

To run the package in development mode:

    python -m retroshine.main

To get debug output:

    QT_LOGGING_RULES='qt.qpa.*=true' python -m retroshine.main

To test on Wayland or XCB:

    QT_LOGGING_RULES='qt.qpa.*=true' python -m retroshine.main 2>&1 | grep 'Successfully loaded Qt platform'

To update NOTICE.txt, run:

    uvx pip-licenses --python .venv/bin/python --without-license-paths 

### Build Linux app (AppImage, deb)

    pyinstaller src/retroshine/main.py --name "RetroShine" \
        --add-data=models:models --add-data=icons:icons \
        --add-data=LICENSE:. --add-data=NOTICE.txt:.
    scripts/make_AppImage.sh
    scripts/make_deb.sh

### Build Windows app

    pyinstaller src\retroshine\main.py --name "RetroShine" ^
        --icon=icons\retroshine.ico --windowed --manifest app.manifest ^
        --add-data=models:models --add-data=icons:icons ^
        --add-data=LICENSE:. --add-data=NOTICE.txt:.

