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

import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Consumer;

final class Reach {
    private static final String TAG = "KtReach";
    private static final String FILE = "addresses";
    // An address at home answers at once, or the phone is somewhere else.
    private static final int HOME_MS = 2_500;
    private static final int LOOK_MS = 7_000;

    /** The address found, empty for none; ``unpaired``: one answered, but gave no proof. */
    static final class Found {
        final String address;
        final boolean unpaired;

        Found(String address, boolean unpaired) {
            this.address = address;
            this.unpaired = unpaired;
        }
    }

    /** How a computer answers: ``UNPAIRED`` where it may not let this phone in any more. */
    enum State { ANSWERS, UNPAIRED, SILENT }

    private Reach() {}

    private static SharedPreferences kept(Context context) {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    /** The computers of which anything is kept, by the address each was paired at. */
    static synchronized Set<String> names(Context context) {
        return kept(context).getAll().keySet();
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

    /** The computer that ``address`` is known to lead to; empty for every other address. */
    static synchronized String ownerOf(Context context, String address) {
        return address.isEmpty() ? "" : all(context).ownerOf(address);
    }

    /** Whether ``address`` is of a computer other than the one in use at ``at``. */
    static synchronized boolean isLeft(Context context, String at, String address) {
        return all(context).isLeft(at, address);
    }

    /** Whether ``address`` may be shown without a proof. */
    static synchronized boolean mayShow(Context context, String address) {
        return all(context).mayShow(address);
    }

    /** Whether the login of ``computer`` is used at ``address``, which answered so. */
    static synchronized boolean trusts(
        Context context, String computer, String address, Proof.Result answer
    ) {
        Computers all = all(context);
        boolean trusted = all.trusts(computer, address, answer);
        keep(context, all);
        return trusted;
    }

    /** The user reads a new code of ``address``: it begins anew for every computer. */
    static synchronized void pairsAnew(Context context, String address) {
        Computers all = all(context);
        all.pairsAnew(address);
        keep(context, all);
    }

    private static Computers all(Context context) {
        Map<String, String> all = new LinkedHashMap<>();
        // The one used last may have nothing kept yet.
        String last = new Places(context).computer();
        if (!last.isEmpty()) all.put(last, "");
        kept(context).getAll().forEach((name, text) -> all.put(name, String.valueOf(text)));
        return new Computers(all);
    }

    private static void keep(Context context, Computers all) {
        SharedPreferences.Editor now = kept(context).edit();
        all.kept().forEach((name, text) -> {
            if (!text.equals(of(context, name).kept())) now.putString(name, text);
        });
        now.apply();
    }

    static synchronized void forget(Context context, String computer) {
        kept(context).edit().remove(computer).apply();
    }

    /**
     * The address of ``computer`` that answers and knows this app, the home network first.
     * ``but`` is not found, only asked for its proof.  Blocks.
     */
    static Found find(Context context, String computer, String but) {
        List<String> all = of(context, computer).inOrder();
        if (!but.isEmpty() && !all.contains(but)) all.add(but);
        if (all.isEmpty()) return new Found("", false);
        AtomicBoolean unpaired = new AtomicBoolean();
        // All at once, so that one that hangs costs nothing but its own turn.
        ExecutorService asking = Executors.newFixedThreadPool(all.size());
        Map<String, Future<Boolean>> answers = new LinkedHashMap<>();
        for (String address : all) {
            answers.put(address, asking.submit(() ->
                knowsUs(context, computer, address, unpaired) && !address.equals(but)));
        }
        asking.shutdown();
        long began = System.nanoTime();
        for (Map.Entry<String, Future<Boolean>> one : answers.entrySet()) {
            long wait = one.getKey().startsWith("http://") ? HOME_MS : LOOK_MS;
            long left = wait - TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - began);
            try {
                if (one.getValue().get(Math.max(left, 0), TimeUnit.MILLISECONDS)) {
                    return new Found(one.getKey(), false);
                }
            } catch (TimeoutException | ExecutionException e) {
                Log.i(TAG, "an address does not answer");
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                break;
            }
        }
        return new Found("", unpaired.get());
    }

    /** How ``computer`` answers now, at any of its addresses.  Blocks. */
    static State stateOf(Context context, String computer) {
        Found found = find(context, computer, "");
        if (!found.address.isEmpty()) return State.ANSWERS;
        if (found.unpaired) return State.UNPAIRED;
        for (String address : of(context, computer).inOrder()) {
            if (!mayShow(context, address)) continue;
            try {
                return Kt.isStranger(Kt.look(address)) ? State.UNPAIRED : State.ANSWERS;
            } catch (IOException e) {
                Log.i(TAG, "an address does not answer");
            }
        }
        return State.SILENT;
    }

    private static boolean knowsUs(
        Context context, String computer, String address, AtomicBoolean unpaired
    ) {
        Proof.Result met = Kt.prove(context, computer, address, Proof.WAIT_MS);
        if (met == Proof.Result.WRONG) unpaired.set(true);
        if (met != Proof.Result.PROVEN) return false;
        try {
            Kt.Answer answer = Kt.askProven(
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

    /**
     * Use the ticket that the page of ``device`` got at ``address``; from then on the app
     * may come in there.  Blocks.
     */
    static void enter(
        Context context, String computer, String address, boolean stays, String device,
        String ticket
    ) {
        try {
            if (!Kt.enter(address, device, ticket)) {
                Log.i(TAG, "a ticket was not brought or not taken");
                return;
            }
            change(context, computer, (all) -> all.letsIn(address, stays));
        } catch (IOException | JSONException e) {
            // The phone is not where this address leads; the page brings another ticket later.
            Log.i(TAG, "an address of the computer is not reached from here");
        }
    }
}
