# Briefcase Android template overrides

Briefcase Android does NOT have a native "merge a tree of files
into the generated project" key in ``pyproject.toml``.  Instead
this directory holds source files that
``packaging/android/postcreate.py`` copies into the
Briefcase-generated tree between ``briefcase create android`` and
``briefcase update android``.

## What we drop in

- ``app/src/main/res/mipmap-anydpi-v26/``, ``drawable*/kt_*`` — the
  launcher icon with its blue ground and the shape in one colour for
  themed icons, and the mark of the notification.  All but the two
  small XML files of the launcher icon are written by
  ``packaging/icons/make_icons.py``.

- ``app/src/main/java/org/kohaku/terrarium/MainActivity.java`` —
  UI-only activity.  Opens the page of a computer when one was
  used last; otherwise a WebView host that polls
  ``<configDir>/port.txt`` for the bound port the host service
  writes, then loads ``http://127.0.0.1:<port>/``.  Handles
  ``ktconnect://`` deep links via ``onNewIntent`` (the manifest
  declares ``android:launchMode="singleTop"`` to keep deep-link
  re-entries on the same Activity instance).

- ``app/src/main/java/org/kohaku/terrarium/Places.java`` — which
  KohakuTerrarium the app shows: the one on the phone, or the page
  of a computer at the computer's own address.  Kept over restarts.

- ``Look.java``, beside it — the bars of the system and the app
  itself have the ground of the page, which the page tells
  (``platform/device/phoneApp.js``).

- ``PageBridge.java`` — only the page itself may call the app; a
  frame in it, such as that of a Pearl, saves what it made and no
  more.

- ``Saves.java`` — puts what the page saves into Downloads; a
  WebView does not do it.  The page hands over what it made
  (``platform/device/phoneSaves.js``).

- ``FilePicker.java`` — the chooser of the phone, or its camera, for
  a file field of the page.

- ``Words.java`` — looks up what the app says.

- ``app/src/main/res/values*/{colors,styles}.xml`` — the theme:
  light or dark as the phone is, which also is what the page gets
  for its theme "System".

- ``app/src/main/res/xml/network_security_config.xml`` — permits
  addresses without TLS, which a KT in the home network has.  The
  file Briefcase generates permits only the phone itself.

- ``app/src/main/res/values*/kohaku_words.xml`` — what the activity
  says while it has no page to show, of files it saves, and in the
  notification of the service, in the languages of the page.

- ``app/src/main/java/org/kohaku/terrarium/KohakuHostService.java`` —
  foreground service that owns Python's lifecycle.  Copies
  what ``assets/sandbox/bin/`` names to ``<configDir>/bin``, starts
  Chaquopy, runs
  ``kohakuterrarium.serving.android.main()``.  The service
  outlives the activity (the activity is just chrome).  When the
  user swipes the app from Recents (``onTaskRemoved``), it writes a shutdown marker, stays until Python
  has saved the sessions, and only then stops itself.

- ``MemberService.java``, ``Member.java`` — a second foreground
  service in the process ``:member``, with a Python of its own that
  runs ``kohakuterrarium.cli.worker.phone.main()``: the phone as a
  machine of a computer.  It goes on after a swipe and a restart of
  the phone, and has its settings and sessions in
  ``.kohakuterrarium-member``.

- ``Happenings.java`` — what happens at the phone goes to each
  KohakuTerrarium the app knows (``POST /api/happenings``):
  ``TagActivity.java`` and ``Tags.java`` for NFC tags, ``Power.java``
  in a service that runs and ``ChargeJob.java`` while none does.
  Only the main process sends (``Errands.java``).

There's no ``PythonHost.java`` anymore — an earlier iteration
used reflection to discover a JNI bootstrap class.  Chaquopy
provides the JNI bootstrap directly via
``com.chaquo.python.Python``, so the indirection went away.

## What we inject via Briefcase's cookiecutter vars (in `pyproject.toml`)

These come through Briefcase's documented
``android_manifest_*_extra_content`` knobs and don't need
``postcreate.py``:

- ``<uses-permission>`` lines (FOREGROUND_SERVICE,
  FOREGROUND_SERVICE_SPECIAL_USE, POST_NOTIFICATIONS, CAMERA, NFC,
  RECEIVE_BOOT_COMPLETED, WAKE_LOCK); the user is asked for the
  notifications and the camera only
- ``<service>`` declarations.  The two that run KohakuTerrarium are of
  the type ``specialUse``, which has no time limit, unlike
  ``dataSync``, and say why in a property
- ``<intent-filter>`` for ``ktconnect://`` on the launcher
  activity
- ``android:launchMode="singleTop"`` on the activity
- ``android:usesCleartextTraffic="true"`` on ``<application>``

## What `postcreate.py` does (because Briefcase has no knob for it)

- Copies the ``.java`` files and the resources above into the
  generated tree
- Puts the programs of ``packaging/android/bin/`` into
  ``app/src/main/jniLibs/``, the rest of it, with the licences that
  the app shows, under ``app/src/main/assets/sandbox/bin/``; fails
  when the licences are not there
- Names in the manifest every change that the activity lives
  through, so that turning, dark mode, a split screen or a keyboard
  do not load the page anew
- Patches the generated manifest's launcher
  ``android:name=".MainActivity"`` to point at our package
- Flips ``android:allowBackup`` from Briefcase's default
  ``true`` → ``false`` (agent state may contain auth tokens that
  shouldn't roundtrip through Google Drive backup; the audit
  caught the duplicate-attribute clash that prevented injecting
  this via extras)
- Removes Briefcase's default
  ``org/beeware/android/MainActivity.java`` so it doesn't ship
  alongside ours

## Running the template locally

After ``briefcase create android`` writes
``build/kohakuterrarium/android/gradle/app/``, run::

    python packaging/android/postcreate.py

then continue with ``briefcase update android`` + ``briefcase
build android``.  The CI workflow runs this sequence
automatically.
