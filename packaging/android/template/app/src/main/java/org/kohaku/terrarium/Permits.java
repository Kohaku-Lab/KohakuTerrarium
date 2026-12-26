/*
 * KohakuTerrarium Android — what Android lets this app use, asked for when it is needed.
 *
 * Code of a creature calls ``ask`` from whatever process it runs in; the
 * question is Android's own and stands over the page.  Without the page
 * before the user Android shows none, and the answer is ``not now``.
 */
package org.kohaku.terrarium;

import android.Manifest;
import android.app.ActivityManager;
import android.app.ActivityManager.RunningAppProcessInfo;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.ResultReceiver;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.TimeUnit;

public final class Permits {
    public static final String YES = "yes";
    public static final String NO = "no";
    public static final String NOT_NOW = "not now";
    static final String LOCATION = "location";
    // What the places need beyond the rough position; no creature can ask for it.
    static final String EXACTLY = "exactly";
    static final String ALWAYS = "always";
    static final String WHAT = "what";
    static final String ANSWER = "answer";
    private static final long ANSWER_MINUTES = 5;
    // Any one of its names is enough: the user may give the rough position only.
    private static final Map<String, String[]> ALL = new LinkedHashMap<>();

    static {
        ALL.put("microphone", new String[] {Manifest.permission.RECORD_AUDIO});
        ALL.put(LOCATION, new String[] {
            Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION
        });
        ALL.put("camera", new String[] {Manifest.permission.CAMERA});
    }

    private Permits() {}

    /** {@link #ask(Context, String)} for code in Python. */
    public static String ask(String what) throws InterruptedException {
        if (!ALL.containsKey(what)) {
            throw new IllegalArgumentException(what + " is none of " + ALL.keySet());
        }
        return ask(((AndroidPlatform) Python.getPlatform()).getApplication(), what);
    }

    /**
     * ``yes``, ``no`` or ``not now``.  For ``ALWAYS`` Android opens a page of its settings.
     * Waits for the user, so never on the main thread.
     */
    static String ask(Context context, String what) throws InterruptedException {
        if (has(context, what)) return YES;
        if (!isInFront(context)) return NOT_NOW;
        BlockingQueue<String> answers = new ArrayBlockingQueue<>(1);
        ResultReceiver answer = new ResultReceiver(new Handler(Looper.getMainLooper())) {
            @Override
            protected void onReceiveResult(int code, Bundle said) {
                answers.offer(said.getString(ANSWER, NOT_NOW));
            }
        };
        context.startActivity(new Intent(context, PermitActivity.class)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            .putExtra(WHAT, what)
            .putExtra(ANSWER, answer));
        String said = answers.poll(ANSWER_MINUTES, TimeUnit.MINUTES);
        return said == null ? NOT_NOW : said;
    }

    static String[] namesOf(String what) {
        if (EXACTLY.equals(what)) return ALL.get(LOCATION);
        if (ALWAYS.equals(what)) return new String[] {Manifest.permission.ACCESS_BACKGROUND_LOCATION};
        return ALL.get(what);
    }

    static boolean has(Context context, String what) {
        if (EXACTLY.equals(what)) {
            return context.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
        }
        // Until Android 9 the position is there in the background too.
        if (ALWAYS.equals(what) && Build.VERSION.SDK_INT < 29) return has(context, LOCATION);
        for (String name : namesOf(what)) {
            if (context.checkSelfPermission(name) == PackageManager.PERMISSION_GRANTED) return true;
        }
        return false;
    }

    /** ``{microphone: true, …}``. */
    static JSONObject told(Context context) throws JSONException {
        JSONObject all = new JSONObject();
        for (String what : ALL.keySet()) all.put(what, has(context, what));
        return all;
    }

    /** Whether the page is on the screen; the process of the caller may be another one. */
    static boolean isInFront(Context context) {
        List<RunningAppProcessInfo> all =
            context.getSystemService(ActivityManager.class).getRunningAppProcesses();
        if (all == null) return false;
        for (RunningAppProcessInfo one : all) {
            // One that only has a service that runs lies between these two.
            boolean seen = one.importance == RunningAppProcessInfo.IMPORTANCE_FOREGROUND
                || one.importance == RunningAppProcessInfo.IMPORTANCE_VISIBLE;
            if (seen && one.processName.equals(context.getPackageName())) return true;
        }
        return false;
    }
}
