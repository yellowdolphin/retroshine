# Changelog
### v1.4.1
Release date:
- Based on Python 3.14.11, autolevels 1.6.1
- Support AppStream

### v1.4.0
Release date: 2026-12-18
- Based on Python 3.14.11, autolevels 1.6.0
- Add region of interest
- Add Output Format selection and smart Suffix (`*` and `?` substitution)
- Add export for darktable, RawTherapee, ACV, CUBE, Adobe Lightroom Classic (XMP develop presets)
- Remove `saturation_first` option
- Migrate to python-lcms2 0.7

### v1.3.1
Release date: 2026-11-06
- Add flatpak pipeline with FUSE path translation (os.getxattr)
- Fix: Window too tall on small displays
- Fix: Alt+Tab crashes flatpak due to bundled libxkbcommon incompatibility
- Fix: No keyboard input in flatpak (same cause)
- Fix: Browser starts in incorrect folder (flatpak)

### v1.3.0
Release date: 2026-07-12
- Complete color management: source, target, display ICC profiles
- 8-bit, 16-bit, float-formats for all supporting image formats
- Metadata preserved whenever possible (exiftool)
- Continue last session, user prefereces
- Improved UI: Interactive error handling, batch-process control
- File format filter presets
- New languages: Νέα Ελληνικά, Magyar

### v1.2.4
Release date: 2026-05-10
- Based on Python 3.14, autolevels 1.3.6
- EXIF, IPTC, XMP metadata and ICC profile are preserved for all formats (whenever possible)
- Fix: frombuffer runtime crash on Windows
- Fix: replace 256 MB size limit (QPixmap) to PIL limit of 1 GB RGBA (178,956,970 pixels)

### v1.2.3
Release date: 2025-12-19
- Based on Python 3.13.9, autolevels 1.3.4 (7915ade)
- Keep current value when QFileDialog is cancelled
- Fix: missing .autolevels_exported_curves
- Fix: cached curves plotted in wrong order
- Fix: always append missing extension

### v1.2.2
Release date: 2025-12-10
- Based on Python 3.13.9, autolevels 1.3.4
- Fix: run autolevels/export curves in temp_dir

### v1.2.1
Release date: 2025-12-09
- Based on Python 3.13.9, autolevels 1.3.4
- Tweak layout
- Screenresolution-dependent size/icon/maximize
- Fix: onnx Download url

### v1.2.0
Release date: 2025-12-08
- Based on Python 3.13.9, autolevels 1.3.4
- Translations into 12 european languages
- Allow setting RGB values for gamma correction
- Add curve chart with image histogram
- Fix: "cannot access local variable 'status_message' where it is not associated with a value"
- Remove temp dir on close event
- disable inactive tabs and parameters
- fix: load images with PIL if QPixmap fails

### v1.1.2
Release date: 2025-11-21
- Based on Python 3.13.9, autolevels 1.3.3
- Rename mode "hist" -> "histogram"
- Disable redundant previews purges
- Fix/improve status updates
- Fix output file status update
- Clean temp dir on close event

### v1.1.1
Relase date: 2025-07-09
- Based on Python 3.12, autolevels 1.2.1
