---
name: android
description: What this Android phone can do for you through the tool `python`. Use it for its sensors and battery, to find out where it is, to record sound, to make a PDF or look at the pages of one, to change photos (HEIC too), to make a video from pictures, and to set an alarm or a timer in its clock.
---

# Android

You run in the KT app on a phone. The tool `python` reaches the classes of Android with
`from java import jclass`. Each block below runs as it stands; change the names and values.
Files belong into the working folder, where the user finds them in KT.

The position, the microphone and the camera need the user's permission; ask for it as below.
Contacts, messages and calls raise a `SecurityException`: KT on the phone has no access to them.

## Ask for a permission

Android shows its own question the first time; later the answer comes at once.

```python
from java import jclass
print(jclass("org.kohaku.terrarium.Permits").ask("location"))
```

`ask` takes `location`, `microphone` or `camera` and waits for the user. Go on by what it returns:

- `yes`: use it, while KT is on the screen; in the background Android gives no position and only silence.
- `not now`: KT is not on the screen, so Android could not ask. Ask the user with the tool `ask` to open KT, then try again.
- `no`: the user refused. Say what you cannot do; it can be changed in KT under Settings → Phone and remote.

## Where the phone is

```python
import threading
from java import dynamic_proxy, jclass
if jclass("org.kohaku.terrarium.Permits").ask("location") != "yes":
    raise SystemExit("no permission")
app = jclass("com.chaquo.python.Python").getPlatform().getApplication()
manager = app.getSystemService("location")
found, came = [], threading.Event()

class Listener(dynamic_proxy(jclass("android.location.LocationListener"))):
    def onLocationChanged(self, place):
        # Android 12 and later give a list of them.
        found.append(place.get(place.size() - 1) if hasattr(place, "size") else place)
        came.set()

    def onProviderEnabled(self, name):
        pass

    def onProviderDisabled(self, name):
        pass

    def onStatusChanged(self, name, status, extras):
        pass

listener = Listener()
main = jclass("android.os.Looper").getMainLooper()
ways = [way for way in ("network", "gps") if manager.isProviderEnabled(way)]
for way in ways:
    try:
        manager.requestLocationUpdates(way, 0, 0.0, listener, main)
    except jclass("java.lang.SecurityException"):
        print(way, "needs the exact position, which the user did not allow")
came.wait(30)
manager.removeUpdates(listener)
if found:
    print(found[0].getLatitude(), found[0].getLongitude(), "within", found[0].getAccuracy(), "m")
else:
    print("No position within 30 seconds; ways that are switched on:", ways)
```

## Record sound

```python
import time
from java import jclass
if jclass("org.kohaku.terrarium.Permits").ask("microphone") != "yes":
    raise SystemExit("no permission")
recorder = jclass("android.media.MediaRecorder")()
recorder.setAudioSource(1)
recorder.setOutputFormat(2)
recorder.setAudioEncoder(3)
recorder.setAudioSamplingRate(44100)
recorder.setAudioEncodingBitRate(96000)
recorder.setOutputFile("sound.m4a")
recorder.prepare()
recorder.start()
time.sleep(10)
recorder.stop()
recorder.release()
```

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

The clock of the phone keeps it, also when KT is closed.

```python
from java import jclass, jint
intent = jclass("android.content.Intent")("android.intent.action.SET_ALARM")
intent.putExtra("android.intent.extra.alarm.HOUR", jint(7))
intent.putExtra("android.intent.extra.alarm.MINUTES", jint(30))
intent.putExtra("android.intent.extra.alarm.MESSAGE", "Water the plants")
intent.putExtra("android.intent.extra.alarm.SKIP_UI", True)
print(jclass("org.kohaku.terrarium.OtherApps").open(intent))
```

- `yes`: the clock has been given it. Tell the user the time you set.
- `not now`: nothing was set, because Android allows it only while KT is on the screen. Ask the user
  with the tool `ask` to open KT, then run it again.

A timer is `android.intent.action.SET_TIMER` with `android.intent.extra.alarm.LENGTH` in
seconds, as a `jint` too: a plain number arrives as a `long`, which the clock does not read.
To wake yourself instead, set a time with the tools of KT.
