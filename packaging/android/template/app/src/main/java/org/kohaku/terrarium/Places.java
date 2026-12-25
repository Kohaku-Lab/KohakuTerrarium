/*
 * KohakuTerrarium Android — where the page of the app comes from.
 *
 * The app shows one KohakuTerrarium at a time: the one that runs on this
 * phone, or the page of a computer, opened at the computer's own address as
 * a browser would.  This class remembers which, over restarts of the app;
 * MainActivity loads it.
 *
 * Main thread only, but for ``toJson``.
 */
package org.kohaku.terrarium;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;

import org.json.JSONException;
import org.json.JSONObject;

final class Places {
    private static final String FILE = "places";
    private static final int NAME_MAX = 100;

    private final SharedPreferences kept;
    private String phone = "";
    // The computer used last, also while the phone is on the page.
    private String computer;
    private String name;
    private boolean atComputer;
    // The page left the computer because it did not answer.
    private boolean lost = false;

    Places(Context context) {
        kept = context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
        computer = kept.getString("computer", "");
        name = kept.getString("name", "");
        atComputer = kept.getBoolean("at_computer", false) && !computer.isEmpty();
    }

    /** ``scheme://host:port`` of an address; empty when it is none of the web. */
    static String originOf(String address) {
        if (address == null) return "";
        Uri uri = Uri.parse(address);
        String scheme = uri.getScheme();
        String place = uri.getEncodedAuthority();
        if (place == null || place.isEmpty()) return "";
        if (!"http".equalsIgnoreCase(scheme) && !"https".equalsIgnoreCase(scheme)) return "";
        return scheme.toLowerCase() + "://" + place.toLowerCase();
    }

    synchronized boolean isAtComputer() {
        return atComputer;
    }

    synchronized String computer() {
        return computer;
    }

    /** What to call the computer. */
    synchronized String computerName() {
        if (!name.isEmpty()) return name;
        String host = Uri.parse(computer).getHost();
        return host == null ? computer : host;
    }

    synchronized boolean isPhone(String address) {
        return !phone.isEmpty() && phone.equals(originOf(address));
    }

    /** Whether the page itself comes from ``address``: the phone, or the computer in use. */
    synchronized boolean isOwn(String address) {
        return isPhone(address) || (atComputer && computer.equals(originOf(address)));
    }

    synchronized void setPhone(String origin) {
        phone = origin;
    }

    /** Go to the computer at ``address``; false when that is no web address. */
    synchronized boolean goToComputer(String address, String called) {
        String origin = originOf(address);
        if (origin.isEmpty()) return false;
        if (called != null) name = shortened(called);
        else if (!origin.equals(computer)) name = "";
        computer = origin;
        atComputer = true;
        lost = false;
        keep();
        return true;
    }

    /** The computer answers under another address of the same host, such as with https. */
    synchronized void movedTo(String address) {
        String origin = originOf(address);
        String host = Uri.parse(computer).getHost();
        if (!atComputer || origin.isEmpty() || host == null) return;
        if (!host.equalsIgnoreCase(Uri.parse(origin).getHost())) return;
        computer = origin;
        keep();
    }

    synchronized void goToPhone() {
        atComputer = false;
        lost = false;
        keep();
    }

    /** The computer does not answer: show the phone, and try the computer again next time. */
    synchronized void lose() {
        atComputer = false;
        lost = true;
    }

    synchronized void setName(String called) {
        if (!atComputer) return;
        name = shortened(called);
        keep();
    }

    /** The user removed this computer at the phone. */
    synchronized void forget(String address) {
        if (atComputer || !computer.equals(originOf(address))) return;
        computer = "";
        name = "";
        lost = false;
        keep();
    }

    /** What the page asks for: ``phone``, ``computer``, ``name`` and ``lost``. */
    synchronized String toJson() {
        try {
            return new JSONObject()
                .put("phone", phone)
                .put("computer", computer)
                .put("name", name)
                .put("lost", lost)
                .toString();
        } catch (JSONException e) {
            return "{}";
        }
    }

    private static String shortened(String text) {
        String one = text == null ? "" : text.trim();
        return one.length() > NAME_MAX ? one.substring(0, NAME_MAX) : one;
    }

    private void keep() {
        kept.edit()
            .putString("computer", computer)
            .putString("name", name)
            .putBoolean("at_computer", atComputer)
            .apply();
    }
}
