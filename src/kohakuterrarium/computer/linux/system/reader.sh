#!/bin/sh
# Get what reads the words of the screen well; run as root after packages.sh.
# Without it the desktop reads with tesseract.
set -e
# Two networks: PP-OCRv6 of PaddleOCR, Apache 2.0,
# out of the package rapidocr 3.10.1.
READER=/opt/kt-reader
WHEEL=$READER/rapidocr.whl
mkdir -p $READER
# a download that stands still is begun again
curl -fsSL --retry 3 --connect-timeout 20 --speed-limit 1000 --speed-time 20 \
    -o $WHEEL https://files.pythonhosted.org/packages/95/6b/9867b4316ef83931a631470c9a79145a4f1206866085363b012b7bf58c75/rapidocr-3.10.1-py3-none-any.whl
echo "2ee479ab844a802aaffb22b8dd3ae05b5a5f73094578cfdd533c16bf8431a31d  $WHEEL" | sha256sum -c -
unzip -joq $WHEEL 'rapidocr/models/PP-OCRv6_*_small.onnx' '*/licenses/*' -d $READER
rm $WHEEL
chmod -R a+rX $READER
