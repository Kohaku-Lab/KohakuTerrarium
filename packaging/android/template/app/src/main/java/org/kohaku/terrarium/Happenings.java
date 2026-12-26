/*
 * KohakuTerrarium Android — tells what happens at this phone: it charges, a tag is
 * touched, it arrives at a place or leaves it.
 *
 * Each KohakuTerrarium the app knows is told, and wakes who waits for it.
 * What cannot be told within the hour is over.
 */
package org.kohaku.terrarium;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.concurrent.atomic.AtomicBoolean;

/** The receiver takes what the process of MemberService noticed: only one sends errands. */
public class Happenings extends BroadcastReceiver {
    static final String CHARGING = "charging";
    static final String UNPLUGGED = "unplugged";
    static final String TAG_TOUCHED = "tag";
    static final String ARRIVED = "arrived";
    static final String LEFT = "left";
    private static final String TAG = "KtHappenings";
    private static final String FILE = "happenings";
    private static final String PLUGGED = "plugged";
    private static final String AWAY = "away";
    private static final long WORTH_MS = 3_600_000;
    // Longer than Android takes to go on with ChargeJob.
    private static final long GAP_MS = 120_000;
    private static final long HELD_MS = 9_000;

    /** ``which`` names the tag or the place. */
    static void tell(Context context, String what, String which) {
        long now = System.currentTimeMillis();
        try {
            JSONObject body = new JSONObject()
                .put("source", Build.MODEL).put("what", what).put("which", which)
                .put("at", now / 1000.0);
            for (String kt : Kt.all(context)) {
                Errands.send(context, kt, "api/happenings", body, null, now + WORTH_MS);
            }
        } catch (JSONException e) {
            Log.e(TAG, "not told", e);
        }
    }

    /**
     * Take the phone as it is now, and tell nothing.  A phone that charges already when the app
     * looks for the first time begins nothing; one taken off while the process of the app was
     * gone counts as unplugged, so that plugging it in is told again.
     */
    static synchronized void begin(Context context) {
        SharedPreferences kept = context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
        boolean plugged = Power.now(context);
        if (!kept.contains(PLUGGED) || !plugged) {
            kept.edit().putBoolean(PLUGGED, plugged).remove(AWAY).apply();
        }
    }

    /** The phone is plugged in or is not; tells it once, however often it is noticed. */
    static synchronized void power(Context context, boolean plugged) {
        SharedPreferences kept = context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
        long away = kept.getLong(AWAY, 0);
        boolean unseen = away > 0 && System.currentTimeMillis() - away > GAP_MS;
        boolean same = kept.getBoolean(PLUGGED, false) == plugged;
        kept.edit().putBoolean(PLUGGED, plugged).remove(AWAY).apply();
        // Plugged in now and before a time nobody looked: it was taken off meanwhile.
        if (!same || plugged && unseen) tell(context, plugged ? CHARGING : UNPLUGGED, "");
    }

    /** ChargeJob stops for a moment although the phone charges. */
    static synchronized void lookAway(Context context) {
        context.getSharedPreferences(FILE, Context.MODE_PRIVATE).edit()
            .putLong(AWAY, System.currentTimeMillis()).apply();
    }

    /** ``power`` from another process of the app. */
    static void sayPower(Context context, boolean plugged) {
        context.sendBroadcast(new Intent(context, Happenings.class).putExtra(PLUGGED, plugged));
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        power(context, intent.getBooleanExtra(PLUGGED, false));
        hold(context, goAsync());
    }

    /** The process stays until what was told is sent once; then a job goes on with it. */
    static void hold(Context context, PendingResult held) {
        AtomicBoolean ended = new AtomicBoolean();
        Runnable end = () -> {
            if (ended.compareAndSet(false, true)) held.finish();
        };
        Errands.hurry(context, end);
        new Handler(Looper.getMainLooper()).postDelayed(end, HELD_MS);
    }
}
