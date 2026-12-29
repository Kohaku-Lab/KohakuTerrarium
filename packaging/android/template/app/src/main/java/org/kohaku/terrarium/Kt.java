/*
 * KohakuTerrarium Android — a KohakuTerrarium the app speaks to without a page.
 *
 * Its name here is ``phone``, or the address a computer was paired at; ``Reach``
 * knows the others that lead there.  The page of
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
import java.util.Collections;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class Kt {
    static final String PHONE = "phone";
    // Where an address takes the ticket that another one of the same computer gave.
    private static final String ENTER = "pair/elsewhere";
    // Says that it is there, to everybody.
    private static final String LOOK = "healthz";
    // A tunnel says so while its computer is away.
    private static final int TUNNEL_DOWN = 530;
    private static final String NGROK_DOWN = "Ngrok-Error-Code";
    private static final String FILE = "known_kt";
    private static final int CONNECT_MS = 6_000;
    private static final int LOOK_MS = 7_000;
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

    /** All of which something is kept. */
    static Set<String> names(Context context) {
        return kept(context).getAll().keySet();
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

    /** Where it answered last; empty while that of the phone does not run. */
    static String origin(Context context, String kt) {
        if (!PHONE.equals(kt)) return Reach.of(context, kt).now();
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

    /** The request did not get to a KohakuTerrarium, so it may be sent by another way. */
    private static final class NotReached extends IOException {
        NotReached(String why, IOException cause) {
            super(why, cause);
        }
    }

    /** Whether the answer is that of an address where this app is not paired. */
    static boolean isStranger(Answer answer) {
        JSONObject detail = answer.said.optJSONObject("detail");
        return answer.status == 401 && detail != null
            && "pairing_required".equals(detail.optString("error"));
    }

    /**
     * Ask it for ``path`` below its address, by the first of its addresses that leads
     * there; blocks.  ``body`` null reads.
     */
    static Answer send(Context context, String kt, String method, String path, JSONObject body)
            throws IOException {
        if (!path.startsWith("api/")) throw new IOException("not a path of the API");
        String last = origin(context, kt);
        if (last.isEmpty()) throw new IOException("KohakuTerrarium does not run here");
        Set<String> ways = new LinkedHashSet<>(Collections.singleton(last));
        if (!PHONE.equals(kt)) ways.addAll(Reach.of(context, kt).inOrder());
        Answer refused = null;
        IOException silent = null;
        for (String origin : ways) {
            try {
                Answer answer = ask(context, kt, origin, method, path, body);
                if (!isStranger(answer)) return answer;
                refused = answer;
            } catch (NotReached e) {
                silent = e;
            }
        }
        if (silent != null) throw silent;
        return refused;
    }

    /** Ask ``kt`` at one of its addresses, once that has proven itself. */
    static Answer ask(
        Context context, String kt, String origin, String method, String path, JSONObject body
    ) throws IOException {
        if (!PHONE.equals(kt) && !isTheOne(context, kt, origin)) {
            throw new NotReached("the address does not prove itself", null);
        }
        return askProven(context, kt, origin, method, path, body);
    }

    /** The same, for a caller that has seen the proof. */
    static Answer askProven(
        Context context, String kt, String origin, String method, String path, JSONObject body
    ) throws IOException {
        return exchange(origin, method, path, body, known(context, kt).optJSONObject("headers"));
    }

    /** Whether ``origin`` is ``kt``; blocks where that has to be asked. */
    static boolean isTheOne(Context context, String kt, String origin) {
        return isTheOne(context, kt, origin, Proof.WAIT_MS);
    }

    static boolean isTheOne(Context context, String kt, String origin, int waitMs) {
        return prove(context, kt, origin, waitMs) == Proof.Result.PROVEN;
    }

    /** ``PROVEN`` for ``kt``, ``WRONG`` for an answer without its proof, or ``SILENT``; blocks. */
    static Proof.Result prove(Context context, String kt, String origin, int waitMs) {
        if (!Proof.isNeeded(origin)) return Proof.Result.PROVEN;
        Proof.Result answer = Proof.ask(
            origin, () -> CookieManager.getInstance().getCookie(origin), waitMs
        );
        return Reach.trusts(context, kt, origin, answer) ? Proof.Result.PROVEN : answer;
    }

    /** Bring ``ticket`` to ``origin`` and keep the login it gives for it; whether it did. */
    static boolean enter(String origin, String device, String ticket)
            throws IOException, JSONException {
        if (Proof.isNeeded(origin)
            && Proof.ask(origin, device, ticket, Proof.WAIT_MS) != Proof.Result.PROVEN) {
            return false;
        }
        JSONObject body = new JSONObject().put("ticket", ticket);
        return exchange(origin, "POST", ENTER, body, null).status == 200;
    }

    /** What ``origin`` says to a stranger: nothing of the user goes there. */
    static Answer look(String origin) throws IOException {
        return exchange(origin, "GET", LOOK, null, null);
    }

    /** One request, with ``headers`` unless they are null. */
    private static Answer exchange(
        String origin, String method, String path, JSONObject body, JSONObject headers
    ) throws IOException {
        boolean enters = ENTER.equals(path);
        String address = origin + "/" + path;
        HttpURLConnection asked = (HttpURLConnection) new URL(address).openConnection();
        asked.setConnectTimeout(CONNECT_MS);
        asked.setReadTimeout(LOOK.equals(path) ? LOOK_MS : READ_MS);
        asked.setInstanceFollowRedirects(false);
        asked.setRequestMethod(method);
        for (Iterator<String> names = headers == null ? null : headers.keys();
            names != null && names.hasNext();) {
            String name = names.next();
            asked.setRequestProperty(name, headers.optString(name));
        }
        String cookies = enters || LOOK.equals(path) ? null : CookieManager.getInstance().getCookie(address);
        if (cookies != null) asked.setRequestProperty("Cookie", cookies);
        if (body != null) {
            asked.setDoOutput(true);
            asked.setRequestProperty("Content-Type", "application/json");
        }
        try {
            try {
                asked.connect();
            } catch (IOException e) {
                throw new NotReached("no connection", e);
            }
            if (body != null) {
                try (OutputStream out = asked.getOutputStream()) {
                    out.write(body.toString().getBytes(StandardCharsets.UTF_8));
                }
            }
            int status = asked.getResponseCode();
            if (status == TUNNEL_DOWN || asked.getHeaderField(NGROK_DOWN) != null) {
                throw new NotReached("the tunnel leads nowhere now", null);
            }
            if (enters && status == 200) keepLogin(origin, asked.getHeaderFields());
            InputStream from = status < 400 ? asked.getInputStream() : asked.getErrorStream();
            return new Answer(status, json(from));
        } finally {
            asked.disconnect();
        }
    }

    private static void keepLogin(String origin, Map<String, List<String>> headers) {
        CookieManager cookies = CookieManager.getInstance();
        headers.forEach((name, values) -> {
            if (!"Set-Cookie".equalsIgnoreCase(name)) return;
            for (String value : values) cookies.setCookie(origin, value);
        });
        cookies.flush();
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
