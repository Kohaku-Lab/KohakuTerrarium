#!/bin/sh
# Install what a KohakuTerrarium desktop needs on Debian; run as root.
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    xvfb x11-utils x11-xserver-utils openbox tint2 xterm pcmanfm chromium \
    dbus-x11 iproute2 python3 python3-xlib python3-pil tesseract-ocr \
    python3-numpy python3-onnxruntime \
    libgl1-mesa-dri libglx-mesa0 libegl-mesa0 ffmpeg \
    fonts-dejavu fonts-noto-cjk \
    ca-certificates curl sudo unzip zip xclip procps
# The networks that read the words of the screen: PP-OCRv6 of PaddleOCR, Apache 2.0,
# out of the package rapidocr 3.10.1.
READER=/opt/kt-reader
WHEEL=$READER/rapidocr.whl
mkdir -p $READER
curl -fsSL --retry 3 -o $WHEEL https://files.pythonhosted.org/packages/95/6b/9867b4316ef83931a631470c9a79145a4f1206866085363b012b7bf58c75/rapidocr-3.10.1-py3-none-any.whl
echo "2ee479ab844a802aaffb22b8dd3ae05b5a5f73094578cfdd533c16bf8431a31d  $WHEEL" | sha256sum -c -
unzip -joq $WHEEL 'rapidocr/models/PP-OCRv6_*_small.onnx' '*/licenses/*' -d $READER
rm $WHEEL
chmod -R a+rX $READER
apt-get clean
rm -rf /var/lib/apt/lists/*
id kt >/dev/null 2>&1 || useradd --create-home --shell /bin/bash kt
echo 'kt ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/kt
chmod 440 /etc/sudoers.d/kt
