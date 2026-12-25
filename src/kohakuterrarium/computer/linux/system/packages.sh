#!/bin/sh
# Install what a KohakuTerrarium desktop needs on Debian; run as root.
set -e
export DEBIAN_FRONTEND=noninteractive
# go on where an earlier run was cut off
dpkg --configure -a || :
apt-get -o APT::Update::Error-Mode=any update
apt-get install -y --fix-broken
apt-get install -y --no-install-recommends \
    xvfb x11-utils x11-xserver-utils openbox tint2 xterm pcmanfm chromium \
    dbus-x11 iproute2 python3 python3-xlib python3-pil tesseract-ocr \
    python3-numpy python3-onnxruntime \
    libgl1-mesa-dri libglx-mesa0 libegl-mesa0 ffmpeg \
    fonts-dejavu fonts-noto-cjk pulseaudio pulseaudio-utils \
    ca-certificates curl sudo unzip zip xclip procps
apt-get clean
rm -rf /var/lib/apt/lists/*
# where the programs of a desk find its sound, those of root too
mkdir -p /etc/pulse/client.conf.d
printf 'default-server = unix:/run/kt/sound\nautospawn = no\n' \
    > /etc/pulse/client.conf.d/kohakuterrarium.conf
id kt >/dev/null 2>&1 || useradd --create-home --shell /bin/bash kt
echo 'kt ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/kt
chmod 440 /etc/sudoers.d/kt
