/*
 * KohakuTerrarium Android — the creatures the user speaks with, outside the page.
 *
 * The page draws faces and knows which conversations were used last; it
 * leaves both here.  They stand in the share sheet, behind a long press on the
 * icon, on the home screen when the user puts one there, and on notifications.
 */
package org.kohaku.terrarium;

import android.app.Person;
import android.content.Context;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.drawable.Icon;
import android.os.Build;
import android.util.Base64;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

final class People {
    /** As in ``res/xml/shortcuts.xml``. */
    static final String CATEGORY = "org.kohaku.terrarium.CREATURE";
    private static final String TAG = "KtPeople";
    private static final String PEOPLE = "people";
    // More than the share sheet shows stay out of it.
    private static final int MOST = 4;
    // An adaptive icon is cut to its middle two thirds.
    private static final int ICON = 216;
    private static final int FACE = 144;

    private People() {}

    /**
     * ``[{who, session, place, face, ground}]``, the one used last first. One without ``face``
     * looks as it did: the page knows the look of a creature that runs.
     */
    static void keep(Context context, String kt, JSONArray people) throws JSONException {
        for (int at = 0; at < people.length(); at++) {
            asBefore(context, kt, people.getJSONObject(at));
        }
        Kt.keep(context, kt, PEOPLE, people);
        publish(context, kt);
    }

    private static void asBefore(Context context, String kt, JSONObject one) throws JSONException {
        JSONArray before = all(context, kt);
        for (int at = 0; !one.has("face") && at < before.length(); at++) {
            JSONObject known = before.getJSONObject(at);
            if (one.optString("who").equals(known.optString("who"))
                && one.optString("session").equals(known.optString("session"))) {
                one.put("face", known.optString("face")).put("ground", known.optString("ground"));
            }
        }
    }

    /** Of the KohakuTerrarium in use; those of another one would open a page that is not there. */
    static void publish(Context context, String kt) {
        ShortcutManager manager = context.getSystemService(ShortcutManager.class);
        List<ShortcutInfo> all = new ArrayList<>();
        JSONArray people = all(context, kt);
        for (int at = 0; at < people.length() && all.size() < MOST; at++) {
            JSONObject one = people.optJSONObject(at);
            if (one.optString("place").isEmpty()) continue;
            all.add(shortcut(context, kt, one, all.size()));
        }
        try {
            manager.setDynamicShortcuts(all);
        } catch (RuntimeException e) {
            // Android takes only so many changes while the app is not before the user.
            Log.i(TAG, "the creatures are shown later", e);
        }
    }

    private static JSONArray all(Context context, String kt) {
        JSONArray people = Kt.known(context, kt).optJSONArray(PEOPLE);
        return people == null ? new JSONArray() : people;
    }

    private static String idOf(String kt, JSONObject one) {
        return kt + "|" + one.optString("place");
    }

    private static ShortcutInfo shortcut(Context context, String kt, JSONObject one, int rank) {
        String who = one.optString("who");
        String session = one.optString("session");
        String place = one.optString("place");
        Icon face = Icon.createWithAdaptiveBitmap(drawn(one));
        ShortcutInfo.Builder made = new ShortcutInfo.Builder(context, idOf(kt, one))
            .setShortLabel(who)
            .setLongLabel(session.isEmpty() || session.equals(who) ? who : who + " · " + session)
            .setIcon(face)
            .setRank(rank)
            .setCategories(Collections.singleton(CATEGORY))
            .setIntent(Door.to(context, kt, place, "", ""));
        if (Build.VERSION.SDK_INT >= 29) {
            made.setLongLived(true)
                .setPerson(new Person.Builder().setName(who).setIcon(face).build());
        }
        return made.build();
    }

    /** ``{kt, place}`` of a creature that was chosen in the share sheet; null for an unknown one. */
    static String[] chosen(Context context, String shortcut) {
        int bar = shortcut == null ? -1 : shortcut.indexOf('|');
        if (bar < 0) return null;
        return new String[] {shortcut.substring(0, bar), shortcut.substring(bar + 1)};
    }

    /** Put a creature on the home screen; Android asks the user. */
    static boolean pin(Context context, String kt, JSONObject one) throws JSONException {
        asBefore(context, kt, one);
        ShortcutManager manager = context.getSystemService(ShortcutManager.class);
        return manager.isRequestPinShortcutSupported()
            && manager.requestPinShortcut(shortcut(context, kt, one, 0), null);
    }

    /** The shortcut of the conversation a message is about; null when there is none. */
    static String shortcutOf(Context context, String kt, JSONObject message) {
        String session = message.optString("session");
        String who = message.optString("who");
        JSONArray people = all(context, kt);
        for (int at = 0; at < Math.min(MOST, people.length()); at++) {
            JSONObject one = people.optJSONObject(at);
            if (who.equals(one.optString("who")) && session.equals(one.optString("session"))) {
                return idOf(kt, one);
            }
        }
        return null;
    }

    static Icon faceOf(Context context, String kt, String who) {
        Bitmap face = pictureOf(context, kt, who);
        return face == null ? null : Icon.createWithAdaptiveBitmap(face);
    }

    /** The face of a creature on its ground; null for one the page did not name. */
    static Bitmap pictureOf(Context context, String kt, String who) {
        JSONArray people = all(context, kt);
        for (int at = 0; at < people.length(); at++) {
            JSONObject one = people.optJSONObject(at);
            if (who.equals(one.optString("who"))) return drawn(one);
        }
        return null;
    }

    private static Bitmap drawn(JSONObject one) {
        Bitmap made = Bitmap.createBitmap(ICON, ICON, Bitmap.Config.ARGB_8888);
        Canvas on = new Canvas(made);
        // Amber, where the page names no colour.
        String ground = one.optString("ground");
        on.drawColor(ground.startsWith("#") ? Color.parseColor(ground) : Notices.AMBER);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
        String face = one.optString("face");
        int comma = face.indexOf(',');
        Bitmap picture = null;
        if (comma > 0) {
            byte[] bytes = Base64.decode(face.substring(comma + 1), Base64.DEFAULT);
            picture = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
        }
        float edge = (ICON - FACE) / 2f;
        if (picture != null) {
            on.drawBitmap(picture, null, new RectF(edge, edge, edge + FACE, edge + FACE), paint);
            return made;
        }
        String who = one.optString("who");
        String first = who.isEmpty() ? "?" : who.substring(0, who.offsetByCodePoints(0, 1));
        paint.setColor(Color.WHITE);
        paint.setTextSize(FACE * 0.6f);
        paint.setTextAlign(Paint.Align.CENTER);
        float middle = ICON / 2f - (paint.ascent() + paint.descent()) / 2f;
        on.drawText(first, ICON / 2f, middle, paint);
        return made;
    }

    /** The user removed a computer: nothing leads to it any more. */
    static void forget(Context context, String kt) {
        ShortcutManager manager = context.getSystemService(ShortcutManager.class);
        List<String> gone = new ArrayList<>();
        for (ShortcutInfo one : manager.getPinnedShortcuts()) {
            if (one.getId().startsWith(kt + "|")) gone.add(one.getId());
        }
        if (!gone.isEmpty()) {
            manager.disableShortcuts(gone, Words.of(context, "computer_gone"));
        }
    }
}
