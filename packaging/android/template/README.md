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

- ``Addresses.java``, ``Reach.java``, beside it — a computer can have
  several addresses at once.  It keeps the name of the one the app was
  paired at; the page brings a ticket for each other one, for which that
  address gives the app a login.  ``Reach`` looks which of them answers, the
  home network first.  By ``Proof.java`` an address proves that it is
  the computer before the app uses its login there, any of those that
  the cookies of the host have; ``KeptProof.java``
  keeps that for some seconds for the page on the screen.
  ``Computers.java`` keeps what is known of an address in step where
  it stands under two computers.  ``ByCode.java`` is what is different
  while the app goes to a computer whose code the user reads.  What a
  page asks for at an address without a proof fails by ``Unreached.java``.
  ``LetIn.java`` knows whether the computer has let this phone in: until
  then Back leads to the phone, and the next start of the app does too.
  ``Addresses``, ``Computers``, ``Proof``, ``KeptProof``, ``ByCode``,
  ``ComputerList`` and ``LetIn`` use nothing of Android, and
  ``tests/integration/outside/test_android_proof.py``,
  ``tests/unit/packaging/test_android_addresses.py`` and
  ``tests/unit/packaging/test_android_computers.py`` run them on a
  computer with a JDK.

- ``ComputerList.java``, ``Listed.java``, beside it — the computers of
  the user: each is in the list from the moment it let the phone in until
  the user removes it.  The page of the phone shows the list (``computers``
  in ``AtHand.java``).  The page of a computer comes from that computer, so
  it learns only how many there are, and ``PlaceSheet.java`` draws the list
  over it.  ``OldLists.java`` takes over once what the page of the phone kept
  for an older app, under each port it had; ``PageStorage.java`` reaches the
  storage of an address.  ``Logins.java`` takes back the logins of a removed
  computer.

- ``Look.java``, beside it — the bars of the system and the app
  itself have the ground of the page, which the page tells
  (``platform/device/phoneApp.js``).

- ``BrowserPart.java`` — whether "Android System WebView" or Chrome is
  new enough for the page; if not, the activity says so and opens
  its page in the store.

- ``PageBridge.java`` — only the page itself may call the app; a
  frame in it, such as that of a Pearl, saves what it made and no
  more.

- ``Saves.java`` — puts what the page saves into Downloads; a
  WebView does not do it.  The page hands over what it made
  (``platform/device/phoneSaves.js``).

- ``FilePicker.java`` — the chooser of the phone, or its camera, for
  a file field of the page.

- ``Words.java`` — looks up what the app says.

- ``Folders.java``, ``Shown.java`` — the folders creatures write in,
  as Android's Files app and the file choosers of other apps show
  them: a ``DocumentsProvider``, which works while KohakuTerrarium
  does not run.  ``Shown`` alone says which files these are and that no
  link or name leads out of them; it uses nothing of Android, and
  ``tests/unit/packaging/test_android_folders.py`` runs it on a
  computer with a JDK.

KohakuTerrarium outside of its page.  Each of these names a
KohakuTerrarium ``phone`` or by the address of its computer:

- ``Kt.java`` — the ones the app knows: where each answers, a request
  to it with the login of its page, and what is kept of it.
- ``AtHand.java`` — what the page asks of the phone and what the app
  tells the page (``hand`` in ``platform/device/phoneHands.js``).
- ``Door.java`` — the one way in: a notification, a creature on the
  home screen, the widget, the tile and a share open a place of
  KohakuTerrarium by it.  ``ShareActivity.java`` takes what another
  app shares, ``Given.java`` keeps it until the page has it.
- ``Notices.java`` — the notifications: questions with their options,
  what goes on, what is new.  From a computer they come by
  ``PushDoor.java`` (UnifiedPush, over Google's service or an app
  such as ntfy), from the KohakuTerrarium on the phone by a call.
- ``AnswerReceiver.java`` — an answer given on a notification.
  ``Errands.java`` keeps it as a file until it has arrived, also when
  the computer is off or the app does not run.
- ``People.java`` — the creatures as Android shows them: in the share
  sheet, at a long press on the icon, on the home screen.
- ``Widget.java``, ``Glance.java``, ``Tile.java`` — who waits for the
  user, on the home screen; writing, from the quick settings.
- ``Permits.java``, ``PermitActivity.java`` — the microphone, the
  position and the camera for what the code of a creature does: asks
  with Android's own question while the page is before the user.
- ``OtherApps.java`` — opens a page of another app for the code of a
  creature, such as an alarm for the clock; tells it when Android
  would not, because KT is not on the screen.
- ``Microphone.java``, ``Voice.java`` — the microphone for the page
  and the voices of the phone, which a WebView does not have
  (``features/voice/`` of the page).
- ``Tilt.java`` — how the phone is held, for the figure in the chat.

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
  has saved the sessions, and only then stops itself.  Its notification
  says what is being installed (``Installs.java``, told by
  ``hosting/on_phone/told.py``); as long the phone does not sleep.

- ``MemberService.java``, ``Member.java`` — a second foreground
  service in the process ``:member``, with a Python of its own that
  runs ``kohakuterrarium.cli.worker.phone.main()``: the phone as a
  machine of a computer.  It goes on after a swipe and a restart of
  the phone, and has its settings and sessions in
  ``.kohakuterrarium-member``.

- ``Happenings.java`` — what happens at the phone goes to each
  KohakuTerrarium the app knows (``POST /api/happenings``):
  ``TagActivity.java`` and ``Tags.java`` for NFC tags, ``Power.java``
  in a service that runs and ``ChargeJob.java`` while none does,
  ``Whereabouts.java`` for places, whose position stays on the phone.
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
  FOREGROUND_SERVICE_SPECIAL_USE, POST_NOTIFICATIONS,
  POST_PROMOTED_NOTIFICATIONS, CAMERA, RECORD_AUDIO,
  ACCESS_COARSE_LOCATION, ACCESS_FINE_LOCATION, NFC,
  RECEIVE_BOOT_COMPLETED, WAKE_LOCK).  The user is asked for the
  notifications, the camera, the microphone and the position, each
  when it is first needed
- ``<service>``, ``<receiver>`` and ``<activity>`` declarations of what
  Android itself starts.  The two services that run KohakuTerrarium
  are of the type ``specialUse``, which has no time limit, unlike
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
