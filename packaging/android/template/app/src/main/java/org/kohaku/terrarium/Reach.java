/*
 * KohakuTerrarium Android — by which of its addresses a computer is reached.
 *
 * Keeps the ``Addresses`` of every computer over restarts of the app, asks
 * which of them answers now, and brings the ticket of the page to one that
 * is new, which gives the app a login there.
 */
package org.kohaku.terrarium;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.Consumer;

final class Reach {
    private static final String TAG = "KtReach";
    private static final String FILE = "addresses";
    // An address at home answers at once, or the phone is somewhere else.
    private static final int HOME_MS = 2_500;
    private static final int LOOK_MS = 7_000;

    private Reach() {}

    private static SharedPreferences kept(Context context) {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    static synchronized Addresses of(Context context, String computer) {
        return new Addresses(computer, kept(context).getString(computer, ""));
    }

    static synchronized void change(Context context, String computer, Consumer<Addresses> how) {
        Addresses all = of(context, computer);
        String before = all.kept();
        how.accept(all);
        if (!all.kept().equals(before)) kept(context).edit().putString(computer, all.kept()).apply();
    }

    static synchronized void forget(Context context, String computer) {
        kept(context).edit().remove(computer).apply();
    }

    /**
     * The address of ``computer`` that answers and knows this app, the home network first;
     * empty when none does.  ``but`` is not asked.  Blocks.
     */
    static String find(Context context, String computer, String but) {
        List<String> all = of(context, computer).inOrder();
        all.remove(but);
        if (all.isEmpty()) return "";
        // All at once, so that one that hangs costs nothing but its own turn.
        ExecutorService asking = Executors.newFixedThreadPool(all.size());
        Map<String, Future<Boolean>> answers = new LinkedHashMap<>();
        for (String address : all) {
            answers.put(address, asking.submit(() -> knowsUs(context, computer, address)));
        }
        asking.shutdown();
        long began = System.nanoTime();
        for (Map.Entry<String, Future<Boolean>> one : answers.entrySet()) {
            long wait = one.getKey().startsWith("http://") ? HOME_MS : LOOK_MS;
            long left = wait - TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - began);
            try {
                if (one.getValue().get(Math.max(left, 0), TimeUnit.MILLISECONDS)) return one.getKey();
            } catch (TimeoutException | ExecutionException e) {
                Log.i(TAG, "an address does not answer");
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                return "";
            }
        }
        return "";
    }

    private static boolean knowsUs(Context context, String computer, String address) {
        try {
            Kt.Answer answer = Kt.ask(
                context, computer, address, "GET", "api/remote-access/self", null
            );
            if (Kt.isStranger(answer)) {
                change(context, computer, (all) -> all.refuses(address));
            }
            return answer.status == 200 && answer.said.optJSONObject("device") != null;
        } catch (IOException e) {
            return false;
        }
    }

    /** Use the page's ticket at ``address``; from then on the app may come in there.  Blocks. */
    static void enter(
        Context context, String computer, String address, boolean stays, String ticket
    ) {
        try {
            JSONObject body = new JSONObject().put("ticket", ticket);
            Kt.Answer answer = Kt.ask(context, computer, address, "POST", Kt.ENTER, body);
            if (answer.status != 200) {
                Log.i(TAG, "a ticket was not taken: " + answer.status);
                return;
            }
            change(context, computer, (all) -> all.letsIn(address, stays));
        } catch (IOException | JSONException e) {
            // The phone is not where this address leads; the page brings another ticket later.
            Log.i(TAG, "an address of the computer is not reached from here");
        }
    }
}
