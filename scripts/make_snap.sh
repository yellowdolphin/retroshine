#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
version=$(awk '/__version__/{print($NF)}' src/retroshine/version.py | sed 's/"//g' | sed "s/'//g")

# Check if snapcraft is installed
if ! command -v snapcraft &> /dev/null; then
    echo "snapcraft not found, installing..."
    sudo snap install snapcraft --classic
fi

# Create clean build
if [ -d build ]; then rm -r build; fi
mkdir -p build/snap
cp -rp dist/RetroShine build/
# wrapper with proper perl env for exiftool
mv build/RetroShine/_internal/exiftool/exiftool build/RetroShine/_internal/exiftool/exiftool.pl
cat << "EOF" > build/RetroShine/_internal/exiftool/exiftool
#!/bin/bash
# OK # PERL5LIB="$SNAP/usr/share/perl/5.38:$SNAP/usr/lib/x86_64-linux-gnu/perl-base:$SNAP/usr/lib/x86_64-linux-gnu/perl/5.38:$SNAP/etc/perl"
PERL5LIB="$SNAP/usr/share/perl/5.38:$SNAP/usr/lib/x86_64-linux-gnu/perl-base:$SNAP/usr/lib/x86_64-linux-gnu/perl/5.38"
export PERL5LIB
exec $SNAP/usr/bin/perl $SNAP/usr/bin/_internal/exiftool/exiftool.pl "$@"
EOF
chmod +x build/RetroShine/_internal/exiftool/exiftool

mkdir build/resources
cp -rp icons build/resources/
cat << EOF > build/resources/retroshine.desktop
[Desktop Entry]
Name=RetroShine
Exec=retroshine
Icon=retroshine
Type=Application
Categories=Graphics;
Comment=Restore your old photos with one click
EOF

# Create snapcraft.yaml
cat << EOF > build/snap/snapcraft.yaml
name: retroshine
version: '$version'
title: RetroShine
icon: resources/icons/icon256.png
summary: Restore your old photos with one click
description: |
  RetroShine is an image batch-processing program with advanced automatic color correction.
  RetroShine restores colors and contrast to bring analog memories back to life, naturally and beautifully.

  **Features**
  - Smart color correction based on image content
  - Simple interface – no editing experience needed
  - Fast batch processing for entire folders
  - Preserves EXIF, IPTC, XMP metadata and ICC profile
  - Color management (input/output/display) and 16-bit support
  - Export RGB curves to darktable, RawTherapee, ACV, CUBE, Adobe Lightroom Classic (XMP develop presets)

grade: stable
confinement: strict
base: core24

# Store Metadata
contact:
  - contact@retroshine.eu
  - https://retroshine.eu/contact.html
website:
  - https://retroshine.eu
donation:
  - https://retroshine.eu/donate.html
source-code: https://github.com/yellowdolphin/retroshine
issues:
  - https://retroshine.eu/contact.html
  - https://github.com/yellowdolphin/retroshine/issues
  - https://github.com/yellowdolphin/autolevels/issues
license: GPL-3.0-only

# App configuration
apps:
  retroshine:
    command: usr/bin/retroshine
    desktop: usr/share/applications/retroshine.desktop
    extensions: [gnome]  # adds D-Bus, theme integration, Wayland/X11, takes 8 min, no Gtk needed
    plugs:
      - home
      #- removable-media

# Parts configuration
parts:
  retroshine:
    plugin: dump
    source: RetroShine/
    organize:
      RetroShine: usr/bin/retroshine
      _internal: usr/bin/_internal
    stage-packages:
      - perl       # for exiftool
      - perl-base  # optional

  resources:
    plugin: dump
    source: resources/
    organize:
      icons: usr/bin/resources/icons
      retroshine.desktop: usr/share/applications/retroshine.desktop
      icons/retroshine.png: usr/share/icons/hicolor/256x256/apps/retroshine.png
EOF

# Build the snap
cd build
echo "Building snap package..."
set +e
snapcraft clean && snapcraft -v pack > craft.log 2>&1
#snapcraft -v pack > craft.log 2>&1
set -e
cd -

if [ -f "build/retroshine_${version}_amd64.snap" ]; then
    mv "build/retroshine_${version}_amd64.snap" "dist/retroshine_${version}rc_amd64.snap"
    echo "Successfully built dist/retroshine_${version}rc_amd64.snap"
    echo 'To submit to snapstore:'
    echo "  mv dist/retroshine_${version}rc_amd64.snap dist/retroshine_${version}_amd64.snap"
    echo '  snapcraft login'
    echo "  snapcraft upload --release=stable dist/retroshine_${version}_amd64.snap"
else
    echo "Snap package build failed"
    cat build/craft.log
    echo
    echo "see leftover containers with"
    echo "    sudo lxc list --project snapcraft"
fi
echo "Logfile: build/craft.log"
echo "Cleanup LXD containers:"
echo "    lxc list --project snapcraft"
echo "    lxc list --project snapcraft '^snapcraft-retroshine-amd64-.*$' status=stopped --format csv -c n | xargs"
echo "    lxc list --project snapcraft '^snapcraft-retroshine-amd64-.*$' status=stopped --format csv -c n | xargs -r lxc delete --project snapcraft"

