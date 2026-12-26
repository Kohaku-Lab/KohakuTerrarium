---
name: android
description: What this Android phone can do for you through the tool `python`. Use it for its sensors and battery, to make a PDF or look at the pages of one, to change photos (HEIC too), to make a video from pictures, and to set an alarm or a timer in its clock.
---

# Android

You run in the KT app on a phone. The tool `python` reaches the classes of Android with
`from java import jclass`. Each block below runs as it stands; change the names and values.
Files belong into the working folder, where the user finds them in KT.

What needs a permission the app does not have (position, microphone, contacts, messages) raises
a `SecurityException`; tell the user that KT on the phone cannot do it.

## The battery

```python
from java import jclass
app = jclass("com.chaquo.python.Python").getPlatform().getApplication()
battery = app.getSystemService("batterymanager")
print(battery.getIntProperty(4), "percent, charging:", battery.isCharging())
```

## Sensors

This prints which there are, then one value of each kind in `wanted`. Kinds:
1 acceleration (m/s²), 2 magnetic field (µT), 4 turning (rad/s), 5 light (lux),
6 air pressure (hPa), 8 nearness (cm), 9 gravity, 11 position in space, 12 humidity (%),
13 temperature of the air (°C).

```python
import threading
from java import dynamic_proxy, jclass
app = jclass("com.chaquo.python.Python").getPlatform().getApplication()
manager = app.getSystemService("sensor")
wanted = [5, 1, 6]
print([sensor.getName() for sensor in manager.getSensorList(-1).toArray()])

class Listener(dynamic_proxy(jclass("android.hardware.SensorEventListener"))):
    def __init__(self):
        super().__init__()
        self.values, self.came = None, threading.Event()

    def onSensorChanged(self, event):
        self.values = list(event.values)
        self.came.set()

    def onAccuracyChanged(self, sensor, accuracy):
        pass

for kind in wanted:
    sensor = manager.getDefaultSensor(kind)
    if sensor is None:
        print(kind, "is not in this phone")
        continue
    listener = Listener()
    manager.registerListener(listener, sensor, 3)
    listener.came.wait(5)
    manager.unregisterListener(listener)
    print(sensor.getName(), listener.values)
```

To follow a value, collect in `onSensorChanged` and wait as long as you need.

## Make a PDF

A4 at 72 points an inch. `StaticLayout` breaks the lines; what does not fit goes on the next page.

```python
from java import jclass
text = open("report.md", encoding="utf-8").read()
Layout = jclass("android.text.StaticLayout$Builder")
paint = jclass("android.text.TextPaint")()
paint.setTextSize(11.0)
width, height, edge = 595, 842, 56
laid = Layout.obtain(text, 0, len(text.encode("utf-16-le")) // 2, paint, width - 2 * edge).build()
document = jclass("android.graphics.pdf.PdfDocument")()
line, number = 0, 1
while line < laid.getLineCount():
    top, last = laid.getLineTop(line), line
    while last < laid.getLineCount() and laid.getLineBottom(last) - top <= height - 2 * edge:
        last += 1
    info = jclass("android.graphics.pdf.PdfDocument$PageInfo$Builder")(width, height, number).create()
    page = document.startPage(info)
    canvas = page.getCanvas()
    canvas.clipRect(edge, edge, width - edge, edge + laid.getLineTop(last) - top)
    canvas.translate(float(edge), float(edge - top))
    laid.draw(canvas)
    document.finishPage(page)
    line, number = max(last, line + 1), number + 1
out = jclass("java.io.FileOutputStream")("report.pdf")
document.writeTo(out)
out.close()
document.close()
print(number - 1, "pages")
```

A picture goes on a page with
`canvas.drawBitmap(jclass("android.graphics.BitmapFactory").decodeFile("photo.jpg"), None, jclass("android.graphics.Rect")(56, 56, 539, 400), None)`.

## Look at a page of a PDF

It becomes a picture, which you can look at with the tool `read`.

```python
from java import jclass, jint
File = jclass("java.io.File")
Bitmap = jclass("android.graphics.Bitmap")
opened = jclass("android.os.ParcelFileDescriptor").open(File("report.pdf"), 0x10000000)
pages = jclass("android.graphics.pdf.PdfRenderer")(opened)
page = pages.openPage(0)
picture = Bitmap.createBitmap(page.getWidth() * 2, page.getHeight() * 2, jclass("android.graphics.Bitmap$Config").ARGB_8888)
picture.eraseColor(jint(-1))
page.render(picture, None, None, 1)
out = jclass("java.io.FileOutputStream")("page-1.png")
picture.compress(jclass("android.graphics.Bitmap$CompressFormat").PNG, 100, out)
out.close()
page.close()
print(pages.getPageCount(), "pages")
pages.close()
```

## Pictures

Pillow is there for all it can read. A photo of a phone is often HEIC, which only Android reads:

```python
from java import jclass
from PIL import Image
decoder = jclass("android.graphics.ImageDecoder")
source = decoder.createSource(jclass("java.io.File")("photo.heic"))
picture = decoder.decodeBitmap(source)
out = jclass("java.io.FileOutputStream")("photo.jpg")
picture.copy(jclass("android.graphics.Bitmap$Config").ARGB_8888, False).compress(jclass("android.graphics.Bitmap$CompressFormat").JPEG, 90, out)
out.close()
small = Image.open("photo.jpg")
small.thumbnail((1600, 1600))
small.save("small.jpg", quality=85)
print(small.size)
```

## A video from pictures

There is no ffmpeg; Android has its own encoder. The pictures get one size with even numbers.

```python
import glob
import numpy
from java import jclass
from PIL import Image
files, size, rate = sorted(glob.glob("frames/*.png")), (1280, 720), 24
MediaCodec, MediaFormat = jclass("android.media.MediaCodec"), jclass("android.media.MediaFormat")
wide, high = size
form = MediaFormat.createVideoFormat("video/avc", wide, high)
form.setInteger("color-format", 2135033992)
form.setInteger("bitrate", 4_000_000)
form.setInteger("frame-rate", rate)
form.setInteger("i-frame-interval", 1)
codec = MediaCodec.createEncoderByType("video/avc")
codec.configure(form, None, None, 1)
codec.start()
muxer = jclass("android.media.MediaMuxer")("video.mp4", 0)
info, track = jclass("android.media.MediaCodec$BufferInfo")(), None

def fill(plane, values):
    buffer, row, step = plane.getBuffer(), plane.getRowStride(), plane.getPixelStride()
    lines = numpy.zeros((values.shape[0], row), numpy.uint8)
    lines[:, : values.shape[1] * step : step] = values
    if step == 2:  # the other colour lies between; keep what is there
        there = numpy.array(bytearray(buffer.remaining()), numpy.uint8)
        kept = jclass("java.nio.ByteBuffer").allocate(buffer.remaining())
        kept.put(buffer.duplicate())
        there[:] = numpy.frombuffer(bytes(kept.array()), numpy.uint8)
        flat = lines.reshape(-1)[: there.size]
        there[::2] = flat[::2]
        buffer.rewind()
        buffer.put(there.tobytes())
    else:
        buffer.put(lines.tobytes()[: buffer.remaining()])

def drain(until_end):
    global track
    while True:
        at = codec.dequeueOutputBuffer(info, 10000)
        if at == -2:
            track = muxer.addTrack(codec.getOutputFormat())
            muxer.start()
        elif at >= 0:
            if info.size and not info.flags & 2:
                muxer.writeSampleData(track, codec.getOutputBuffer(at), info)
            codec.releaseOutputBuffer(at, False)
            if info.flags & 4:
                return
        elif not until_end:
            return

for number, name in enumerate(files + [None]):
    while (at := codec.dequeueInputBuffer(10000)) < 0:
        drain(False)
    time = number * 1_000_000 // rate
    if name is None:
        codec.queueInputBuffer(at, 0, 0, time, 4)
        break
    y, blue, red = Image.open(name).convert("RGB").resize(size).convert("YCbCr").split()
    planes = codec.getInputImage(at).getPlanes()
    half = (wide // 2, high // 2)
    for plane, part in zip(planes, (y, blue.resize(half), red.resize(half))):
        fill(plane, numpy.asarray(part))
    codec.queueInputBuffer(at, 0, wide * high * 3 // 2, time, 0)
    drain(False)
drain(True)
codec.stop()
codec.release()
muxer.stop()
muxer.release()
print(len(files) / rate, "seconds")
```

## An alarm or a timer

The clock of the phone keeps it, also when KT is closed. Android lets KT do this only while its
page is in front, and says nothing otherwise: ask the user whether the clock has it.

```python
from java import jclass, jint
app = jclass("com.chaquo.python.Python").getPlatform().getApplication()
intent = jclass("android.content.Intent")("android.intent.action.SET_ALARM")
intent.putExtra("android.intent.extra.alarm.HOUR", jint(7))
intent.putExtra("android.intent.extra.alarm.MINUTES", jint(30))
intent.putExtra("android.intent.extra.alarm.MESSAGE", "Water the plants")
intent.putExtra("android.intent.extra.alarm.SKIP_UI", True)
intent.addFlags(0x10000000)
app.startActivity(intent)
```

A timer is `android.intent.action.SET_TIMER` with `android.intent.extra.alarm.LENGTH` in
seconds, as a `jint` too: a plain number arrives as a `long`, which the clock does not read.
To wake yourself instead, set a time with the tools of KT.
