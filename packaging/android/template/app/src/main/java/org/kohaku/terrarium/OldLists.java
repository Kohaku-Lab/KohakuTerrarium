/*
 * KohakuTerrarium Android — the lists of computers that the page kept.
 *
 * An older app left the list to the page of the phone, whose storage is
 * another one for each port that KohakuTerrarium had on the phone.
 */
package org.kohaku.terrarium;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.json.JSONTokener;

import java.util.ArrayList;
import java.util.List;

final class OldLists {
    // The ports that KohakuTerrarium tries one after the other: ``PORTS_TRIED`` in Python.
    private static final int FIRST = 8001;
    private static final int LAST = 8050;
    private static final String READ = "localStorage.getItem('kt.hosts.v1')";

    private OldLists() {}

    /** Take over what they have, unless that was done before; ``done`` follows then. */
    static void take(Context context, Runnable done) {
        if (Listed.isTaken(context)) return;
        List<String> origins = new ArrayList<>();
        for (int port = FIRST; port <= LAST; port++) origins.add("http://127.0.0.1:" + port);
        PageStorage.at(context, origins, READ, (said) -> keep(context, said), () -> {
            Listed.taken(context);
            done.run();
        });
    }

    private static void keep(Context context, String said) {
        try {
            Object text = new JSONTokener(said).nextValue();
            if (!(text instanceof String)) return;
            JSONArray hosts = new JSONObject((String) text).optJSONArray("hosts");
            for (int at = 0; hosts != null && at < hosts.length(); at++) {
                JSONObject host = hosts.optJSONObject(at);
                String address = host == null ? "" : Places.originOf(host.optString("url"));
                if (address.isEmpty() || !host.optBoolean("ownPage")) continue;
                Listed.change(context, (all) -> all.adopt(address, host.optString("name")));
            }
        } catch (JSONException e) {
            // Nothing that the page wrote.
        }
    }
}
