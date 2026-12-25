/*
 * KohakuTerrarium Android — persistent foreground service.
 *
 * Owns the embedded Python host's lifecycle.  Earlier design split
 * Python boot into MainActivity + notification into Service; that
 * was wrong because:
 *
 *   - When the user backgrounds the app, the Activity can be
 *     destroyed but the Service stays — under the old split,
 *     Python's MainActivity-owned thread died with the Activity,
 *     leaving a notification with no host.
 *   - When the OS kills the Service for memory and ``START_STICKY``
 *     restarts it, the new Service has no Activity context to
 *     boot Python from.
 *
 * The correct split: **Service owns Python**.  The Activity is
 * just a WebView UI that polls the port file the Service's
 * Python writes.  Activity death is harmless; Service is killed
 * only when the user actively swipes the app away
 * (``onTaskRemoved``), when its time in the background is used up
 * (``onTimeout``) or the system reclaims memory.
 *
 * Lifecycle:
 *
 *   Service.onStartCommand (the Activity becomes visible)
 *     - startForeground(notification)
 *     - the first one boots Python on a worker thread (Chaquopy);
 *       Python writes port.txt → Activity polls + loads WebView
 *
 *   The end: Service.onTaskRemoved (user swipe) or
 *   Service.onTimeout (Android 15: six hours of ``dataSync`` in the
 *   background)
 *     - endHost() — touches <configDir>/shutdown; Python cuts the
 *       open requests, saves the sessions and returns
 *     - hostOver() — only then stopSelfResult().  Until then the
 *       service stays in the foreground, so the system keeps the
 *       process.  When the app was opened again meanwhile, Python
 *       boots again instead.
 *
 *   Service.onDestroy
 *     - after such an end there is nothing left to wait for
 *     - when the system stops the service by itself: endHost() and
 *       a short wait, because the process may go right after it
 *
 *   System-killed + restarted via START_STICKY
 *     - fresh Python boot (Python.isStarted() is process-scoped; the
 *       new process has a fresh interpreter), unless the shutdown
 *       marker is still there: then the user had ended it
 */
package org.kohaku.terrarium;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.res.AssetManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.util.Log;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

public class KohakuHostService extends Service {
    private static final String TAG = "KtHostService";
    private static final String CHANNEL_ID = "kt_host";
    private static final int NOTIFICATION_ID = 1;
    static final String PORT_FILENAME = "port.txt";
    static final String SHUTDOWN_FILENAME = "shutdown";

    private File configDir;
    private File portFile;
    private File shutdownFile;

    // How long the main thread may wait for Python in onDestroy; input
    // that is not handled for 5 s counts as "not responding".  Python
    // needs PHONE_REQUESTS_SECONDS (hosting/ending.py) and the saving.
    private static final long DESTROY_WAIT_MS = 4000;
    // After onTimeout the system allows "a few seconds" until stopSelf.
    private static final long TIMEOUT_WAIT_MS = 5000;

    // The thread Python runs on.  It belongs to the process: a new
    // service instance may come while the last one's Python still saves.
    // Main thread only.
    private static Thread hostThread;
    // The last host that was booted has returned or crashed.
    static volatile boolean hostDown = false;

    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable stopNow = this::stopUnlessWanted;
    private boolean booted = false;
    private volatile boolean ending = false;
    // The system has been told to stop this instance, or has done so.
    private boolean gone = false;
    private int lastStart;
    private int startBeforeEnd;

    @Override
    public IBinder onBind(Intent intent) {
        return null;  // not a bound service; clients use file polling
    }

    @Override
    public void onCreate() {
        super.onCreate();
        createNotificationChannel();
        // startForeground must run within 5s of startForegroundService
        // or the system ANRs us.  Extraction and Python boot go
        // off-thread so a slow eMMC or large APK doesn't blow the
        // deadline.
        showNotification();
        configDir = new File(getFilesDir(), ".kohakuterrarium");
        configDir.mkdirs();
        portFile = new File(configDir, PORT_FILENAME);
        shutdownFile = new File(configDir, SHUTDOWN_FILENAME);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        lastStart = startId;
        // Every startForegroundService asks for it again.
        showNotification();
        // A host that stopped by itself comes back when the app is opened.
        if (!booted || (hostDown && !ending)) {
            // Restarted by the system (no intent) after the process went
            // while an end was asked for: the user wanted it gone.
            if (intent == null && shutdownFile.exists()) {
                stopSelf();
                return START_NOT_STICKY;
            }
            booted = true;
            bootPython();
        }
        return START_STICKY;
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        // User swiped the app away from Recents — treat this as
        // "fully shut down, don't auto-restart."
        Log.i(TAG, "task removed; ending the host");
        endHost();
        if (!gone) updateNotification();
        super.onTaskRemoved(rootIntent);
    }

    /**
     * Android 15 and later; an app that goes on after it is crashed.
     * The service is no longer in the foreground here and must not ask
     * for it, so the notification stays as it is.
     */
    @Override
    public void onTimeout(int startId, int fgsType) {
        Log.i(TAG, "time in the background used up; ending the host");
        endHost();
        main.postDelayed(stopNow, TIMEOUT_WAIT_MS);
    }

    @Override
    public void onDestroy() {
        gone = true;
        main.removeCallbacksAndMessages(null);
        endHost();
        try {
            if (hostThread != null) hostThread.join(DESTROY_WAIT_MS);
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        }
        super.onDestroy();
    }

    /** Ask Python to save and return; hostOver() follows when it has. */
    private void endHost() {
        startBeforeEnd = lastStart;
        if (ending) return;
        ending = true;
        // An Activity that opens now must not find the host that goes.
        portFile.delete();
        try {
            shutdownFile.createNewFile();
        } catch (IOException e) {
            Log.w(TAG, "could not write shutdown marker", e);
        }
        if (hostThread == null || !hostThread.isAlive()) hostOver();
    }

    /** Python has returned.  Stop, unless the app was opened again since. */
    private void hostOver() {
        if (gone || !ending) return;
        Log.i(TAG, "the host has saved and returned");
        main.removeCallbacks(stopNow);
        if (stopUnlessWanted()) return;
        Log.i(TAG, "opened again while saving; booting a new host");
        ending = false;
        updateNotification();
        bootPython();
    }

    /** Stop; false when the app was opened again since the end was asked for. */
    private boolean stopUnlessWanted() {
        if (!gone) gone = stopSelfResult(startBeforeEnd);
        return gone;
    }

    private void extractSandbox() throws IOException {
        File binDir = new File(configDir, "bin");
        binDir.mkdirs();

        AssetManager am = getAssets();
        String[] available = am.list("sandbox/bin");
        if (available == null || available.length == 0) {
            Log.w(TAG, "no sandbox assets bundled in APK");
            return;
        }
        String chosenAbi = pickSupportedAbi(available);
        if (chosenAbi == null) {
            Log.w(TAG, "no bundled ABI matches device: " +
                joinSimple(Build.SUPPORTED_ABIS));
            return;
        }
        String[] binaries = am.list("sandbox/bin/" + chosenAbi);
        if (binaries == null) return;
        for (String name : binaries) {
            File target = new File(binDir, name);
            if (target.exists() && target.length() > 0 && target.canExecute()) {
                continue;
            }
            try (
                InputStream in = am.open("sandbox/bin/" + chosenAbi + "/" + name);
                OutputStream out = new FileOutputStream(target)
            ) {
                byte[] buf = new byte[64 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) {
                    out.write(buf, 0, n);
                }
            }
            if (!target.setExecutable(true, false)) {
                Log.w(TAG, "setExecutable failed for " + target);
            }
        }
    }

    private String pickSupportedAbi(String[] bundledAbis) {
        for (String deviceAbi : Build.SUPPORTED_ABIS) {
            for (String bundled : bundledAbis) {
                if (deviceAbi.equals(bundled)) return bundled;
            }
        }
        return null;
    }

    /** Comma-joiner that doesn't require API 26's ``String.join``. */
    private static String joinSimple(String[] parts) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < parts.length; i++) {
            if (i > 0) sb.append(',');
            sb.append(parts[i]);
        }
        return sb.toString();
    }

    /**
     * Boot CPython via Chaquopy on a worker thread, then call
     * ``kohakuterrarium.serving.android.main()`` which binds
     * uvicorn + writes the port file.
     */
    private void bootPython() {
        final Thread before = hostThread;
        hostDown = false;
        hostThread = new Thread(() -> {
            try {
                // One host per process: the last one saves to its end.
                if (before != null) before.join();
                // The files of the last run.  endHost() sets ``ending``
                // before it writes its marker, so no end gets lost here.
                portFile.delete();
                shutdownFile.delete();
                if (ending) return;
                // Native libraries packaged under ``jniLibs/<abi>/`` get
                // extracted by Android's PackageManager into
                // ``ApplicationInfo.nativeLibraryDir`` at install time
                // — the ONLY directory in the app's installation that
                // escapes Android 10+'s W^X / noexec policy on data
                // dirs.  ``libbusybox.so`` lives there; the Python
                // bash tool reads ``KT_SANDBOX_BIN_DIR`` and invokes
                // it via ``subprocess.Popen(executable=…)`` with
                // ``argv[0]="busybox"`` so busybox's multicall
                // dispatcher still recognises its own applet name.
                //
                // The legacy ``extractSandbox()`` (copy from assets
                // → configDir/bin/, chmod +x) is kept as a fallback
                // for dev / emulator installs where the jniLibs
                // path is empty, but its output is no longer the
                // primary lookup target — Python's
                // ``utils.mobile_sandbox.sandbox_binary`` probes
                // ``libbusybox.so`` first and ``busybox`` second.
                String nativeLibDir = getApplicationInfo().nativeLibraryDir;
                File jniBusybox = new File(nativeLibDir, "libbusybox.so");
                String sandboxBinDir = jniBusybox.isFile()
                    ? nativeLibDir
                    : new File(configDir, "bin").getAbsolutePath();
                if (!jniBusybox.isFile()) {
                    Log.w(TAG,
                        "libbusybox.so missing from nativeLibraryDir " + nativeLibDir
                        + "; falling back to legacy asset extraction (bash tool "
                        + "will fail with execve EACCES on Android 10+ data dirs)");
                    try {
                        extractSandbox();
                    } catch (IOException e) {
                        Log.e(TAG, "sandbox extraction failed; bash tool unavailable", e);
                    }
                }
                if (!Python.isStarted()) {
                    Python.start(new AndroidPlatform(getApplication()));
                }
                Python py = Python.getInstance();
                // Set in Python: where the ARM code of the app is translated
                // (emulators, Chromebooks), it does not see Os.setenv.
                PyObject environ = py.getModule("os").get("environ");
                String[][] variables = {
                    {"KT_PROFILE", "mobile"},
                    {"KT_CONFIG_DIR", configDir.getAbsolutePath()},
                    {"KT_SANDBOX_BIN_DIR", sandboxBinDir},
                    {"KT_NATIVE_LIB_DIR", nativeLibDir},
                    {"KT_PORT_FILE", portFile.getAbsolutePath()},
                    {"KT_SERVE_PORT", "8001"},
                };
                for (String[] pair : variables) {
                    environ.callAttr("__setitem__", pair[0], pair[1]);
                }
                py.getModule("kohakuterrarium.serving.android")
                    .callAttr("main");
            } catch (Throwable t) {
                Log.e(TAG, "Python host crashed", t);
            } finally {
                final Thread self = Thread.currentThread();
                main.post(() -> {
                    if (hostThread == self) hostDown = true;
                    hostOver();
                });
            }
        }, "kt-python-host");
        hostThread.setDaemon(false);
        hostThread.start();
    }

    private void showNotification() {
        startForeground(NOTIFICATION_ID, buildNotification());
    }

    private void updateNotification() {
        NotificationManager nm =
            (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) nm.notify(NOTIFICATION_ID, buildNotification());
    }

    private void createNotificationChannel() {
        // minSdk = 26, so we always have NotificationChannel.
        NotificationManager nm =
            (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null && nm.getNotificationChannel(CHANNEL_ID) == null) {
            NotificationChannel chan = new NotificationChannel(
                CHANNEL_ID,
                "KohakuTerrarium host",
                NotificationManager.IMPORTANCE_LOW
            );
            chan.setDescription("Keeps the agent host running in the background");
            nm.createNotificationChannel(chan);
        }
    }

    private Notification buildNotification() {
        Intent openIntent = new Intent(this, MainActivity.class);
        openIntent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent pending = PendingIntent.getActivity(
            this,
            0,
            openIntent,
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT
        );
        return new Notification.Builder(this, CHANNEL_ID)
            .setContentTitle("KohakuTerrarium")
            .setContentText(ending
                ? "Saving the sessions.  Stops by itself."
                : "Host running.  Tap to open.")
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentIntent(pending)
            .setOngoing(true)
            .build();
    }
}
