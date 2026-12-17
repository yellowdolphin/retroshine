#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
version=$(awk '/__version__/{print($NF)}' src/retroshine/version.py | sed 's/"//g' | sed "s/'//g")

rm -r build
mkdir -p build/retroshine/DEBIAN
mkdir -p build/retroshine/usr/local/bin
mkdir -p build/retroshine/usr/share/applications  # For desktop entry (optional)

# Maybe add also to Depends
# libxcb-xinerama0, libxcb-randr0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxkbcommon-x11-0
cat << EOF > build/retroshine/DEBIAN/control
Package: RetroShine
Version: $version
Section: graphics
Priority: optional
Architecture: amd64
Depends: libxcb-cursor0
Maintainer: Marius Wanko <contact@retroshine.eu>
Homepage: https://retroshine.eu
Description: Image batch processing tool
 Restore your old photos with one click – RetroShine enhances colors and contrast
 to bring analog memories back to life, naturally and beautifully.
EOF

cp dist/RetroShine/RetroShine build/retroshine/usr/local/bin/retroshine
cp -r dist/RetroShine/_internal build/retroshine/usr/local/bin/
cp icons/icon128.png build/retroshine/usr/local/bin/retroshine.png

cat << 'EOF' > build/retroshine/usr/share/applications/retroshine.desktop
[Desktop Entry]
Name=RetroShine
Exec=/usr/local/bin/retroshine
Icon=/usr/local/bin/retroshine.png
Type=Application
Categories=Graphics;
EOF

# Make executable
chmod 755 build/retroshine/DEBIAN
chmod 755 build/retroshine/usr/local/bin/retroshine
find build/retroshine -type d -exec chmod 755 {} \;

cd build || exit
dpkg-deb --build retroshine
cd -

if [ -f build/retroshine.deb ]; then
    mv build/retroshine.deb dist/retroshine_${version}rc_amd64.deb
    echo "successfully built dist/retroshine_${version}rc_amd64.deb"
else
    echo "debian package build failed"
fi
