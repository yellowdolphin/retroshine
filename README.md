<p align="center">
  <a href="https://retroshine.eu" target="_blank" rel="noopener noreferrer">
    <img src="images/retroshine-logo-github.svg" alt="RetroShine Logo" height="280"/>
  </a>
</p>

<p align="center">Enhance your scanned photos with professional precision.</p>

<p align="center">
  <a href="https://retroshine.eu"><img src="https://img.shields.io/badge/Website-RetroShine.eu-1661b9" alt="Website - RetroShine.eu"></a>
  <a href="https://github.com/yellowdolphin/retroshine/releases"><img src="https://img.shields.io/badge/dynamic/json?url=https://api.github.com/repos/yellowdolphin/retroshine/releases/latest&query=$.tag_name&label=Release&color=1661b9" alt="Latest Release"/></a>
  <a href="https://github.com/yellowdolphin/autolevels"><img src="https://img.shields.io/badge/GUI_for-AutoLevels-1661b9?logo=github" alt="GUI for - AutoLevels"></a>
  <a href="https://pypi.org/project/autolevels"><img src="https://img.shields.io/badge/Python_package-autolevels-1661b9?logo=pypi&logoColor=b99616" alt="Python package - autolevels"></a>
  <a href="https://snapcraft.io/retroshine"><img src="https://img.shields.io/badge/snap-RetroShine-1661b9?logo=snapcraft" alt="snap - RetroShine"></a>
  <a href="https://apps.microsoft.com/detail/9n664n9488js"><img src="https://img.shields.io/badge/Windows-RetroShine-1661b9" alt="Windows - RetroShine"></a>
  <a href="https://retroshine.eu/download.html"><img src="https://img.shields.io/badge/macOS-RetroShine-1661b9?logo=macOS" alt="macOS - RetroShine"></a>
</p>


RetroShine intelligently restores color and contrast to digitized analog photos — clean, accurate, and built for photographers and archivists. Historically faithful, refined for today's standards.


| ![Before restoration](images/before_m2_42.jpg) | ![After restoration](images/after_m2_42.jpg) |
|--------|-------|
| Before | After |

## Key Features

- **Auto Correction** - Intelligent curve adjustment based on image content
- **Manual Control** - Advanced tools for perfect results
- **Batch Processing** - Process entire folders at once
- **Full Quality** - 16-bit support, preserves complete metadata (EXIF, ICC, XMP, IPTC)
- **Color Management** - Source/Target/Display ICC profile, embedded/ICC/ICM/built-in color profiles
- **Simple Interface** - No editing experience needed

## What RetroShine Fixes

### Recover Bleached Colors

Aged color films often suffer from dye bleaching and loss of contrast. RetroShine analyzes color spectrum and content to find the optimal correction curve for each channel. It rebalances the image to restore natural skin tones and vivid scenery without artifacts.

| ![Before](https://retroshine.eu/images/m1_34_raw.jpg) | ![After](https://retroshine.eu/images/m1_34_icc.jpg) |
|--------|-------|
| Before | After |

### Restore Underexposed Photos

Underexposed photos are often developed longer to compensate for darkness. This leads to artificially high black points. RetroShine's advanced algorithm detects this and carefully adjusts shadows and highlights, revealing hidden details without producing glow effects.

| ![Underexposed photo before](https://retroshine.eu/images/m2_25_before.jpg) | ![Underexposed photo after](https://retroshine.eu/images/m2_25_after.jpg) |
|--------|-------|
| Before | After |

### Scanner Software vs. RetroShine

All examples above were produced with the same settings, running Retroshine in full-auto mode. Standard scanner software features automatic correction functions that often fail to produce consistent results. We developed RetroShine to avoid the time-consuming tinkering with consumer-level scan and editing software. Let RetroShine's algorithm take over, you have better things to do!

| ![Scanner software](https://retroshine.eu/images/m1_07_orig.jpg) | ![RetroShine](https://retroshine.eu/images/m1_07_wa14.jpg) |
|------------------|------------|
| Scanner Software | RetroShine |

## Pro Workflow

For maximum quality, save your scans in a 16-bit format (PNG or TIFF). You can assign your scanner's ICC profile inside RetroShine for best results. It will convert the images to the desired target color space (sRGB by default) after processing all corrections.

Using a WideGamut display? In RetroShine you can specify an ICC profile for your monitor to see colors correctly.

While RetroShine aims at ease of use, its underlying AutoLevels engine is a command-line tool that seamlessly fits into professional automated archiving workflows. Perfect for museums, archives, and professional photographers.

**[Learn About AutoLevels](https://github.com/yellowdolphin/autolevels)**

| ![16-bit scanner raw image](https://retroshine.eu/images/m1_41_raw.jpg) | ![Automatic Curve Correction](https://retroshine.eu/images/m1_41_wa14.jpg) | ![sRGB output image](https://retroshine.eu/images/m1_41_icc.jpg) |
|----------|----------------------------|-------------------|
| Raw Scan | Automatic Curve Correction | Final sRGB Output |


## Ready to Bring Your Photos to Life?

No subscriptions. No ads. No data collection. Your privacy is guaranteed.

**[Download for Desktop](https://retroshine.eu/download.html)** | **[Try Web App](https://web.retroshine.eu)**


## Resources

- **Website**: [https://retroshine.eu](https://retroshine.eu)
- **FAQ**: [https://retroshine.eu/faq.html](https://retroshine.eu/faq.html)
- **Tutorial**: [https://retroshine.eu/tutorial.html](https://retroshine.eu/tutorial.html)
- **Contact**: [contact@retroshine.eu](mailto:contact@retroshine.eu)
- **Donate**: [https://retroshine.eu/donate.html](https://retroshine.eu/donate.html)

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

    uv sync --python 3.14

Activate the virtual environment (**Linux**):

    source .venv/bin/activate

Activate the virtual environment (**Windows**):

    venv\Scripts\activate

Download ONNX model [free_xcittiny_wa14.onnx](https://retroshine.eu/download/free_xcittiny_wa14.onnx) and move it into the `models` folder

On **Windows**: delete the following files:

    del .venv\Lib\site-packages\PyQt6\Qt6\bin\msvcp*.dll
    del .venv\Lib\site-packages\PyQt6\Qt6\bin\vcruntime*.dll

Download exiftool, extract in folder exiftool (Windows: rename executable to exiftool.exe),
delete earlier versions. Expected location: `exiftool/any_subfolder/exiftool(.exe)

To generate mo files for GUI translation run:

    python scripts/build-mo.py

To run the package in development mode:

    python -m retroshine.main

To test translation:

    LANG=es LANGUAGE=es python -m retroshine.main

To get debug output:

    QT_LOGGING_RULES='qt.qpa.*=true' python -m retroshine.main

To test on Wayland or XCB:

    QT_LOGGING_RULES='qt.qpa.*=true' python -m retroshine.main 2>&1 | grep 'Successfully loaded Qt platform'

To update NOTICE.txt, run:

    uvx pip-licenses@5.5.5 --python .venv/bin/python --no-license-path

### Build Linux app (AppImage, deb)

    pyinstaller src/retroshine/main.py --name "RetroShine" \
        --add-data=models:models --add-data=icons:icons \
        --add-data=LICENSE:. --add-data=NOTICE.txt:. \
        --add-data=translations/mo:locale \
        --add-data=exiftool/Image-ExifTool-13.58:exiftool \
        --collect-data autolevels --hidden-import autolevels.data --collect-submodules=autolevels.export \
        --copy-metadata imageio --collect-all imagecodecs --collect-data lcms2

    scripts/make_AppImage.sh

    scripts/make_deb.sh

### Build Windows app

    pyinstaller src\retroshine\main.py --name "RetroShine" ^
        --icon=icons\retroshine.ico --windowed --manifest app.manifest ^
        --add-data=models:models --add-data=icons:icons ^
        --add-data=LICENSE:. --add-data=NOTICE.txt:. ^
        --add-data=translations/mo:locale ^
        --add-data=exiftool\exiftool-13.58_64:exiftool ^
        --collect-data autolevels --hidden-import autolevels.data --collect-submodules=autolevels.export ^
        --copy-metadata imageio --collect-all imagecodecs --collect-data lcms2

For debugging with console output, skip the `--windowed` option, add `--onedir --debug=all`.

## Legal

- [Privacy Policy](https://retroshine.eu/privacy_policy.html)
- [Legal Notice](https://retroshine.eu/legal_notice.html)

---

© 2026 RetroShine team. All rights reserved.
