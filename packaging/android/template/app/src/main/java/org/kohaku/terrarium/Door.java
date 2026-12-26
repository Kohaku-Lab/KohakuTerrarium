/*
 * KohakuTerrarium Android — the one way in from outside the page.
 *
 * A notification, a creature on the home screen, the widget, the tile, a
 * share or a tag all make the same intent: which KohakuTerrarium, which
 * place in it (as ``/?open=`` of the page names it), what was shared, and
 * what to begin there.  AtHand takes it up in MainActivity.
 */
package org.kohaku.terrarium;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;

import org.json.JSONArray;

final class Door {
    /** Begin to write in the message box. */
    static final String WRITE = "write";
    private static final String SCHEME = "ktapp";
    private static final String HOST = "open";

    final String kt;
    final String place;
    final String given;
    final String act;

    private Door(String kt, String place, String given, String act) {
        this.kt = kt;
        this.place = place;
        this.given = given;
        this.act = act;
    }

    /** ``kt`` is Kt.PHONE, the address of a computer, or empty for the one in use. */
    static Intent to(Context context, String kt, String place, String given, String act) {
        Uri where = new Uri.Builder().scheme(SCHEME).authority(HOST)
            .appendQueryParameter("kt", kt)
            .appendQueryParameter("place", place)
            .appendQueryParameter("given", given)
            .appendQueryParameter("act", act)
            .build();
        return new Intent(Intent.ACTION_VIEW, where, context, MainActivity.class)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP
                | Intent.FLAG_ACTIVITY_SINGLE_TOP);
    }

    static PendingIntent pending(Context context, String kt, String place, String act) {
        return PendingIntent.getActivity(
            context, 0, to(context, kt, place, "", act),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT
        );
    }

    /** What an intent asks for; null when it is none of these. */
    static Door of(Intent intent) {
        Uri where = intent == null ? null : intent.getData();
        if (where == null || !SCHEME.equals(where.getScheme())) return null;
        if (!HOST.equals(where.getHost())) return null;
        return new Door(part(where, "kt"), part(where, "place"), part(where, "given"),
            part(where, "act"));
    }

    private static String part(Uri where, String name) {
        String said = where.getQueryParameter(name);
        return said == null ? "" : said;
    }

    /** ``["session", "a b"]`` as the page writes it into its address. */
    static String placeOf(JSONArray names) {
        StringBuilder place = new StringBuilder();
        for (int at = 0; names != null && at < names.length(); at++) {
            if (at > 0) place.append('/');
            place.append(names.optString(at));
        }
        return place.toString();
    }
}
