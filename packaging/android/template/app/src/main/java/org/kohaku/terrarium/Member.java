/*
 * KohakuTerrarium Android — this phone as a machine of a computer.
 *
 * The page of the computer switches it on.  What it takes is a file, which
 * MemberService in its own process reads; while the file is there, the phone
 * is to be a machine.
 */
package org.kohaku.terrarium;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.List;

final class Member {
    /** The end of the name of its process, as the manifest has it. */
    static final String PROCESS = ":member";
    private static final String TAG = "KtMember";
    private static final String WISH = "member-of.json";
    // Of cli/worker/phone.py.
    private static final String STATE = "member.json";
    private static final String MARKER = "shutdown";

    private Member() {}

    /** Its settings and sessions, apart from those of the KohakuTerrarium of the phone. */
    static File folder(Context context) {
        File folder = new File(context.getFilesDir(), ".kohakuterrarium-member");
        folder.mkdirs();
        return folder;
    }

    /** ``{kt, host, token, name, since}`` of the computer whose machine it is to be; null for none. */
    static JSONObject wish(Context context) {
        return read(new File(context.getFilesDir(), WISH));
    }

    static void begin(Context context, JSONObject wish) throws JSONException {
        // Later than a disconnection at the computer: the user wants it back.
        wish.put("since", System.currentTimeMillis() / 1000.0);
        File file = new File(context.getFilesDir(), WISH);
        File half = new File(context.getFilesDir(), WISH + ".part");
        try {
            Files.write(half.toPath(), wish.toString().getBytes(StandardCharsets.UTF_8));
            new File(folder(context), STATE).delete();
            Files.move(half.toPath(), file.toPath(), StandardCopyOption.ATOMIC_MOVE,
                StandardCopyOption.REPLACE_EXISTING);
        } catch (IOException e) {
            Log.e(TAG, "not kept", e);
            return;
        }
        start(context);
    }

    static void end(Context context) {
        // In this order: whoever sees the marker finds that nothing is wanted any more.
        new File(context.getFilesDir(), WISH).delete();
        stopPython(context);
    }

    /** The user removed the computer ``kt`` from the app. */
    static void leave(Context context, String kt) {
        JSONObject wish = wish(context);
        if (wish != null && kt.equals(wish.optString("kt"))) end(context);
    }

    /** Ask the Python that runs to save and return. */
    static void stopPython(Context context) {
        try {
            marker(context).createNewFile();
        } catch (IOException e) {
            Log.w(TAG, "could not write the marker", e);
        }
    }

    /** Python ended without a word of its own. */
    static void failed(Context context, String why) {
        try {
            JSONObject state = new JSONObject().put("state", "failed").put("why", why);
            Files.write(new File(folder(context), STATE).toPath(),
                state.toString().getBytes(StandardCharsets.UTF_8));
        } catch (JSONException | IOException e) {
            Log.w(TAG, "not told why it failed", e);
        }
    }

    static File marker(Context context) {
        return new File(folder(context), MARKER);
    }

    /** Start it where it is wanted and does not run: the app was opened, the phone started. */
    static void resume(Context context) {
        if (wish(context) != null && !runs(context)) start(context);
    }

    private static void start(Context context) {
        try {
            context.startForegroundService(new Intent(context, MemberService.class));
        } catch (RuntimeException e) {
            Log.w(TAG, "not started", e);
        }
    }

    private static boolean runs(Context context) {
        List<ActivityManager.RunningAppProcessInfo> ours =
            context.getSystemService(ActivityManager.class).getRunningAppProcesses();
        if (ours == null) return false;
        for (ActivityManager.RunningAppProcessInfo one : ours) {
            if (one.processName.endsWith(PROCESS)) return true;
        }
        return false;
    }

    /**
     * For the page: ``of``, the computer; ``state`` is ``starting``, or what
     * cli/worker/phone.py tells, with its ``why``; ``name``, what to call this phone.
     */
    static JSONObject told(Context context) throws JSONException {
        JSONObject told = new JSONObject().put("name", Build.MODEL);
        JSONObject wish = wish(context);
        if (wish == null) return told;
        JSONObject state = read(new File(folder(context), STATE));
        boolean ended = state != null && "failed".equals(state.optString("state"));
        if (state == null || !runs(context) && !ended) {
            state = new JSONObject().put("state", "starting");
        }
        return told.put("of", wish.optString("kt"))
            .put("name", wish.optString("name"))
            .put("state", state.optString("state"))
            .put("why", state.optString("why"));
    }

    private static JSONObject read(File file) {
        try {
            return new JSONObject(
                new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8)
            );
        } catch (IOException | JSONException e) {
            return null;
        }
    }
}
