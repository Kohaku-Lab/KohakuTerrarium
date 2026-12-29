/*
 * KohakuTerrarium Android — where the list of the user's computers is kept.
 *
 * The app keeps it, whichever page is shown: the page of the phone shows it
 * and changes it, the page of a computer only learns how many there are and
 * has the app show it (``PlaceSheet``).  What an older app knew is taken over
 * once, see also ``OldLists``.
 */
package org.kohaku.terrarium;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.LinkedHashSet;
import java.util.Set;
import java.util.function.Consumer;

final class Listed {
    private static final String FILE = "computers";
    private static final String ALL = "all";
    // The lists that the page of the phone kept itself are read.
    private static final String TAKEN = "taken";

    private Listed() {}

    private static SharedPreferences kept(Context context) {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    static synchronized ComputerList all(Context context) {
        return new ComputerList(kept(context).getString(ALL, ""));
    }

    static synchronized void change(Context context, Consumer<ComputerList> how) {
        ComputerList all = all(context);
        String before = all.kept();
        how.accept(all);
        if (!all.kept().equals(before)) kept(context).edit().putString(ALL, all.kept()).apply();
    }

    /** At the first start: the computers that other parts of the app know by their address. */
    static synchronized void begin(Context context) {
        if (kept(context).contains(ALL)) return;
        Set<String> known = new LinkedHashSet<>(Reach.names(context));
        known.addAll(Kt.names(context));
        ComputerList all = all(context);
        for (String address : known) if (!Kt.PHONE.equals(address)) all.adopt(address, "");
        Places places = new Places(context);
        if (places.isLetIn() && !places.computer().isEmpty()) {
            all.letsIn(places.computer(), System.currentTimeMillis());
            all.tells(places.computer(), places.keptName());
        }
        kept(context).edit().putString(ALL, all.kept()).apply();
    }

    static boolean isTaken(Context context) {
        return kept(context).getBoolean(TAKEN, false);
    }

    static void taken(Context context) {
        kept(context).edit().putBoolean(TAKEN, true).apply();
    }

    /** For the page of the phone; nothing until its own old lists are read. */
    static JSONObject told(Context context) throws JSONException {
        JSONObject told = new JSONObject();
        if (!isTaken(context)) return told;
        JSONArray computers = new JSONArray();
        for (ComputerList.Computer one : all(context).inOrder()) {
            computers.put(new JSONObject().put("url", one.address).put("name", one.name()));
        }
        return told.put("computers", computers);
    }
}
