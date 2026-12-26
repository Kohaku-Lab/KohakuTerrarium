/*
 * KohakuTerrarium Android — a KohakuTerrarium the app speaks to without a page.
 *
 * Its name here is ``phone``, or the address of a computer.  The page of
 * each leaves what a request needs beside the cookies of the WebView, so
 * a message is never what says where a request goes.
 */
package org.kohaku.terrarium;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.SystemClock;
import android.util.Log;
import android.webkit.CookieManager;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.Set;

final class Kt {
    static final String PHONE = "phone";
    private static final String FILE = "known_kt";
    private static final int CONNECT_MS = 6_000;
    // A session that sleeps is resumed for an answer.
    private static final int READ_MS = 60_000;
    // That of the phone takes seconds to start, longer with many conversations.
    private static final long STARTS_MS = 60_000;
    private static volatile long startsUntil;

    /** What came back: ``status`` of HTTP, and the JSON, empty when it was none. */
    static final class Answer {
        final int status;
        final JSONObject said;

        Answer(int status, JSONObject said) {
            this.status = status;
            this.said = said;
        }
    }

    private Kt() {}

    private static SharedPreferences kept(Context context) {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    /** What its page left; empty for one that left nothing. */
    static JSONObject known(Context context, String kt) {
        try {
            return new JSONObject(kept(context).getString(kt, "{}"));
        } catch (JSONException e) {
            return new JSONObject();
        }
    }

    static boolean isKnown(Context context, String kt) {
        return kept(context).contains(kt);
    }

    static void keep(Context context, String kt, String what, Object value) {
        try {
            JSONObject all = known(context, kt).put(what, value);
            kept(context).edit().putString(kt, all.toString()).apply();
        } catch (JSONException ignored) {
            // Only a number that is none does this.
        }
    }

    static void forget(Context context, String kt) {
        kept(context).edit().remove(kt).apply();
    }

    /** All that may be told something: those whose page left something, and the one in use. */
    static Set<String> all(Context context) {
        Set<String> all = new LinkedHashSet<>(kept(context).getAll().keySet());
        all.add(inUse(context));
        // Without an address it does not run, and is not started for this.
        if (origin(context, PHONE).isEmpty()) all.remove(PHONE);
        return all;
    }

    /** The one whose page the app shows, or would show when it is opened. */
    static String inUse(Context context) {
        Places places = new Places(context);
        return places.isAtComputer() ? places.computer() : PHONE;
    }

    /** Start that of the phone; the user has just done something, so Android lets it begin. */
    static void wakePhone(Context context) {
        startsUntil = SystemClock.elapsedRealtime() + STARTS_MS;
        try {
            context.startForegroundService(new Intent(context, KohakuHostService.class));
        } catch (RuntimeException e) {
            Log.w("KtKnown", "KohakuTerrarium was not started", e);
        }
    }

    /** Whether that of the phone was woken so lately that it may answer in a moment. */
    static boolean starts(String kt) {
        return PHONE.equals(kt) && SystemClock.elapsedRealtime() < startsUntil;
    }

    /** Where it answers; empty while that of the phone does not run. */
    static String origin(Context context, String kt) {
        if (!PHONE.equals(kt)) return kt;
        File port = new File(
            new File(context.getFilesDir(), ".kohakuterrarium"), KohakuHostService.PORT_FILENAME
        );
        try {
            String said = new String(Files.readAllBytes(port.toPath()), StandardCharsets.UTF_8);
            return "http://127.0.0.1:" + Integer.parseInt(said.trim());
        } catch (IOException | NumberFormatException e) {
            return "";
        }
    }

    /** Ask it for ``path`` below its address; blocks.  ``body`` null reads. */
    static Answer send(Context context, String kt, String method, String path, JSONObject body)
            throws IOException {
        String origin = origin(context, kt);
        if (origin.isEmpty()) throw new IOException("KohakuTerrarium does not run here");
        if (!path.startsWith("api/")) throw new IOException("not a path of the API");
        String address = origin + "/" + path;
        HttpURLConnection asked = (HttpURLConnection) new URL(address).openConnection();
        asked.setConnectTimeout(CONNECT_MS);
        asked.setReadTimeout(READ_MS);
        asked.setInstanceFollowRedirects(false);
        asked.setRequestMethod(method);
        JSONObject headers = known(context, kt).optJSONObject("headers");
        for (Iterator<String> names = headers == null ? null : headers.keys();
            names != null && names.hasNext();) {
            String name = names.next();
            asked.setRequestProperty(name, headers.optString(name));
        }
        String cookies = CookieManager.getInstance().getCookie(address);
        if (cookies != null) asked.setRequestProperty("Cookie", cookies);
        try {
            if (body != null) {
                asked.setDoOutput(true);
                asked.setRequestProperty("Content-Type", "application/json");
                try (OutputStream out = asked.getOutputStream()) {
                    out.write(body.toString().getBytes(StandardCharsets.UTF_8));
                }
            }
            int status = asked.getResponseCode();
            InputStream from = status < 400 ? asked.getInputStream() : asked.getErrorStream();
            return new Answer(status, json(from));
        } finally {
            asked.disconnect();
        }
    }

    private static JSONObject json(InputStream from) throws IOException {
        if (from == null) return new JSONObject();
        ByteArrayOutputStream all = new ByteArrayOutputStream();
        byte[] part = new byte[1 << 14];
        for (int count = from.read(part); count >= 0; count = from.read(part)) {
            all.write(part, 0, count);
        }
        try {
            return new JSONObject(new String(all.toByteArray(), StandardCharsets.UTF_8));
        } catch (JSONException e) {
            return new JSONObject();
        }
    }
}
