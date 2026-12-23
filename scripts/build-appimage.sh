#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

# SOURCE_ROOT may point to a checkout of the original Linux build's commit.
SOURCE_ROOT="${SOURCE_ROOT:-$PWD}"
APP_VERSION="${APP_VERSION:?Set APP_VERSION to the source version}"
APPIMAGETOOL="${APPIMAGETOOL:?Set APPIMAGETOOL to the appimagetool executable}"
[[ "$APP_VERSION" =~ ^[A-Za-z0-9][A-Za-z0-9._+-]*$ ]] || exit 1
test -x "$APPIMAGETOOL"
test -x dist/RetroShine/RetroShine
test -d dist/RetroShine/_internal
test -f "$SOURCE_ROOT/icons/icon128.png"
test -f /usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0

echo "Preparing AppDir..."
AppDir="build/AppDir"
rm -rf $AppDir
mkdir -p ${AppDir}/usr/bin
mkdir -p ${AppDir}/opt/retroshine

echo "Copying PyInstaller output to ${AppDir}/usr/bin/ ..."
cp -a dist/RetroShine/_internal ${AppDir}/usr/bin/ || exit
cp dist/RetroShine/RetroShine ${AppDir}/usr/bin/retroshine || exit

echo "Copying libxcb-cursor0..."
mkdir -p "${AppDir}/usr/lib/x86_64-linux-gnu/"
cp /usr/lib/x86_64-linux-gnu/libxcb-cursor.so.* "${AppDir}/usr/lib/x86_64-linux-gnu/" || exit

echo "Creating AppRun script..."
cat << 'EOF' > ${AppDir}/AppRun
#!/bin/bash

APPIMAGE_PATH="$(readlink -f "${APPIMAGE:-$0}")"

# Check if already installed
if [ ! -f "$HOME/.local/share/applications/retroshine.desktop" ] && \
    [ ! -f "/usr/share/applications/retroshine.desktop" ] && \
    command -v zenity >/dev/null 2>&1; then
    # Show installer dialog for 10 sec, then continue without installation
    timeout 10s zenity --question --text="Run or Install?" \
        --ok-label="Install" --cancel-label="Run"
    if [ $? -eq 0 ]; then
        # Ask whether to do user or global install
        zenity --question --text="For all users on this computer (requires sudo password) or just for you?" \
            --ok-label="For all users" --cancel-label="Just for me"
        if [ $? -eq 0 ]; then
            # Install globally in /opt/retroshine
            sudo mkdir -p "/opt/retroshine" "/usr/share/applications"

            # Copy AppImage
            sudo cp "$APPIMAGE_PATH" "/opt/retroshine/retroshine.AppImage"

            # Copy desktop file (sudo has no access to files inside AppDir)
            install_tmp="$(mktemp -d)" || exit 1
            cp "$APPDIR/retroshine.desktop" "$install_tmp/" || exit 1
            sudo cp "$install_tmp/retroshine.desktop" /usr/share/applications/ || exit 1
            sudo sed -i 's|^Exec=.*|Exec=/opt/retroshine/retroshine.AppImage|; s|^Icon=.*|Icon=/opt/retroshine/retroshine.png|' /usr/share/applications/retroshine.desktop

            # Copy icon (sudo has no access to files inside AppDir)
            cp "$APPDIR/opt/retroshine/retroshine.png" "$install_tmp/" || exit 1
            sudo cp "$install_tmp/retroshine.png" /opt/retroshine/ || exit 1
            rm -rf "$install_tmp"

            zenity --info --width=400 --text="RetroShine has been installed in /opt/retroshine.\nUse the Uninstall button in RetroShine for clean removal."
        else
            # Install in user space
            mkdir -p "$HOME/.local/bin" \
                     "$HOME/.local/share/applications" \
                     "$HOME/.local/share/icons"

            # Copy AppImage
            cp "$APPIMAGE_PATH" "$HOME/.local/bin/retroshine.AppImage"

            # Adopt desktop file
            sed "s_Exec=.*_Exec=$HOME/.local/bin/retroshine.AppImage_" "$APPDIR/retroshine.desktop" | sed \
                "s_Icon=.*_Icon=$HOME/.local/share/icons/retroshine.png_" > "$HOME/.local/share/applications/retroshine.desktop"

            # Copy icon
            cp "$APPDIR/opt/retroshine/retroshine.png" "$HOME/.local/share/icons/"

            zenity --info --width=400 --text="RetroShine has been installed in $HOME/.local/bin.\nUse the Uninstall button in RetroShine for clean removal."
        fi
    fi
fi

# Run the PyInstaller app
HERE="$(dirname "$(readlink -f "${0}")")"
export PATH="${HERE}"/usr/bin/:"${PATH}"
export LD_LIBRARY_PATH="${HERE}/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"
exec "$APPDIR/usr/bin/retroshine" "$@"
EOF
chmod +x ${AppDir}/AppRun

cat << 'EOF' > ${AppDir}/retroshine.desktop
[Desktop Entry]
Name=RetroShine
Exec=retroshine
Icon=retroshine
Type=Application
Terminal=false
StartupNotify=true
StartupWMClass=retroshine
Categories=Graphics;Photography;
EOF
desktop-file-validate ${AppDir}/retroshine.desktop

# Write metadata for AppStream (appimage.github.io)
# template: generated on https://docs.appimage.org/packaging-guide/optional/appstream.html
# <ul> group is my experiment
APP_ID=retroshine
mkdir -p ${AppDir}/usr/share/metainfo
cat << 'EOF' > ${AppDir}/usr/share/metainfo/${APP_ID}.appdata.xml
<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application">
  <id>retroshine</id>
  <metadata_license>CC0-1.0</metadata_license>
  <project_license>GPL-3.0-only</project_license>
  <name>RetroShine</name>
  <summary>Restore your old photos with one click</summary>
  <description>
    <p>RetroShine is an image batch-processing program with advanced automatic color correction.</p>
    <p>RetroShine restores colors and contrast to bring analog memories back to life, naturally and beautifully.</p>
    <p>Features:</p>
    <ul>
      <li>Smart color correction based on image content</li>
      <li>Simple interface – no editing experience needed</li>
      <li>Fast batch processing for entire folders</li>
      <li>Preserves EXIF, IPTC, XMP metadata and ICC profile</li>
      <li>Color management (input/output/display) and 16-bit support</li>
      <li>Export RGB curves to darktable, RawTherapee, ACV, CUBE, Adobe Lightroom Classic (XMP develop presets)</li>
    </ul>
  </description>
  <launchable type="desktop-id">retroshine.desktop</launchable>
  <url type="homepage">https://retroshine.eu/</url>
  <screenshots>
    <screenshot type="default">
      <image>https://retroshine.eu/screenshots/linux_1.4_a.png</image>
    </screenshot>
  </screenshots>
  <provides>
    <id>retroshine.desktop</id>
  </provides>
</component>
EOF
appstreamcli validate ${AppDir}/usr/share/metainfo/${APP_ID}.appdata.xml

# uninstaller for global installs
cat << 'EOF' > ${AppDir}/usr/bin/uninstall.sh
#!/bin/bash
sudo rm -r /opt/retroshine
sudo rm /usr/share/applications/retroshine.desktop
EOF

echo "Copying icon PNG..."
cp "$SOURCE_ROOT/icons/icon128.png" "${AppDir}/opt/retroshine/retroshine.png"
cp "${AppDir}/opt/retroshine/retroshine.png" "${AppDir}/retroshine.png"
ln -s retroshine.png "${AppDir}/.DirIcon"

echo "Running appimagetool to create AppImage file system..."
mkdir -p output
# Extract-and-run avoids a FUSE dependency on the CI host.
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$APPIMAGETOOL" \
  "$AppDir" "output/RetroShine-${APP_VERSION}-x86_64.AppImage"
chmod +x "output/RetroShine-${APP_VERSION}-x86_64.AppImage"
