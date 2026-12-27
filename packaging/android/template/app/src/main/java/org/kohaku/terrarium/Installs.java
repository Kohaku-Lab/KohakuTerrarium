/*
 * KohakuTerrarium Android — what the KohakuTerrarium of this phone installs just now.
 *
 * Python tells it (``hosting/on_phone/told.py``).  The notification of
 * KohakuHostService shows it, for the user is often in another app
 * meanwhile, and the phone does not fall asleep with the screen off.
 */
package org.kohaku.terrarium;

import android.app.Notification;
import android.content.Context;
import android.os.PowerManager;

import java.util.Map;
import java.util.TreeMap;

public final class Installs {
    // An installation that says nothing for so long does not keep the phone awake.
    private static final long SILENT_MS = 5 * 60_000;

    // By name, how much of each has arrived, in percent.
    private static final Map<String, Integer> RUNNING = new TreeMap<>();
    private static PowerManager.WakeLock awake;
    private static Runnable changed = () -> {};

    private Installs() {}

    /** ``whenChanged`` runs after every change, on any thread. */
    static synchronized void begin(Context context, Runnable whenChanged) {
        changed = whenChanged;
        if (awake != null) return;
        awake = context.getApplicationContext().getSystemService(PowerManager.class)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "kohakuterrarium:installs");
        awake.setReferenceCounted(false);
    }

    /** Called by Python: ``percent`` of ``name`` is there; -1 when nothing is done on it. */
    public static void now(String name, int percent) {
        Runnable tell;
        synchronized (Installs.class) {
            if (percent < 0) RUNNING.remove(name);
            else RUNNING.put(name, percent);
            keepAwake();
            tell = changed;
        }
        tell.run();
    }

    /** Python has ended, and with it all that it did. */
    static synchronized void end() {
        RUNNING.clear();
        keepAwake();
    }

    private static void keepAwake() {
        if (awake == null) return;
        if (!RUNNING.isEmpty()) awake.acquire(SILENT_MS);
        else if (awake.isHeld()) awake.release();
    }

    /** Write into ``note`` what is being installed; false when nothing is. */
    static synchronized boolean show(Context context, Notification.Builder note) {
        if (RUNNING.isEmpty()) return false;
        int sum = 0;
        for (int percent : RUNNING.values()) sum += percent;
        String names = String.join(", ", RUNNING.keySet());
        note.setContentTitle(Words.of(context, "note_installing", names))
            .setProgress(100 * RUNNING.size(), sum, sum == 0);
        return true;
    }
}
