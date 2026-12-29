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

    private final Context context;
    private final SharedPreferences kept;
    private String phone = "";
    // The computer used last, also while the phone is on the page, by the address it was
    // paired at.
    private String computer;
    // The one of its addresses that is used now.
    private String at;
    private boolean atComputer;
    private final LetIn letIn;
    // The page left the computer because it did not answer.
    private boolean lost = false;
    // It answered, but gave no proof: this phone may not be paired with it any more.
    private boolean unpaired = false;

    Places(Context context) {
        this.context = context.getApplicationContext();
        kept = context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
        computer = kept.getString("computer", "");
        at = Reach.of(context, computer).now();
        // An app of before kept no more than the name a computer tells once the phone is in.
        letIn = new LetIn(kept.getBoolean("let_in", !keptName().isEmpty()));
        atComputer = kept.getBoolean("at_computer", false) && letIn.is() && !computer.isEmpty();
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

    /** What an app of before ``Listed`` calls the computer; empty for nothing. */
    String keptName() {
        return kept.getString("name", "");
    }

    /** What to call the computer. */
    synchronized String computerName() {
        String name = Listed.all(context).nameOf(computer);
        if (!name.isEmpty()) return name;
        String host = Uri.parse(computer).getHost();
        return host == null ? computer : host;
    }

    synchronized boolean isPhone(String address) {
        return !phone.isEmpty() && phone.equals(originOf(address));
    }

    /** Whether the page itself comes from ``address``: the phone, or the computer in use. */
    synchronized boolean isOwn(String address) {
        return isPhone(address) || (atComputer && at.equals(originOf(address)));
    }

    /** The address of the computer in use; empty while the phone is on the page. */
    synchronized String at() {
        return atComputer ? at : "";
    }

    /** Whether the computer in use has let this phone in. */
    synchronized boolean isLetIn() {
        return letIn.is();
    }

    /** Another page of the computer comes. */
    synchronized void loads() {
        letIn.loads();
    }

    /** The page of the computer at ``address`` is there. */
    synchronized void shows(String address) {
        if (!atComputer || !at.equals(originOf(address))) return;
        letIn.shows();
        if (letIn.is()) {
            Listed.change(context, (all) -> all.letsIn(computer, System.currentTimeMillis()));
        }
        keep();
    }

    /** The computer answered with an error instead of its page. */
    synchronized void refuses(int status) {
        if (!atComputer) return;
        letIn.refuses(status);
        keep();
    }

    synchronized void setPhone(String origin) {
        phone = origin;
    }

    /** Go to the computer at ``address``; false when that is no web address. */
    synchronized boolean goToComputer(String address) {
        String origin = originOf(address);
        if (origin.isEmpty()) return false;
        letIn.goesTo(address, Listed.all(context).has(origin));
        computer = origin;
        at = Reach.of(context, computer).now();
        atComputer = true;
        lost = false;
        keep();
        return true;
    }

    /** Use another address of the computer; false when it does not lead there. */
    synchronized boolean use(String address) {
        if (!atComputer || !Reach.of(context, computer).leadsTo(address)) return false;
        at = address;
        Reach.change(context, computer, (all) -> all.use(address));
        return true;
    }

    /** The computer answers under another address of the same host, such as with https. */
    synchronized void movedTo(String address) {
        if (!at.equals(computer)) return;
        String origin = originOf(address);
        String host = Uri.parse(computer).getHost();
        if (!atComputer || origin.isEmpty() || host == null) return;
        if (!host.equalsIgnoreCase(Uri.parse(origin).getHost())) return;
        String before = computer;
        Listed.change(context, (all) -> all.moves(before, origin));
        computer = origin;
        at = origin;
        keep();
    }

    synchronized void goToPhone() {
        atComputer = false;
        lost = false;
        keep();
    }

    /** The computer does not answer: show the phone, and try the computer again next time. */
    synchronized void lose(boolean unpaired) {
        atComputer = false;
        lost = true;
        this.unpaired = unpaired;
    }

    synchronized void setName(String called) {
        if (!atComputer) return;
        Listed.change(context, (all) -> all.tells(computer, called));
        keep();
    }

    /** The user removed this computer at the phone. */
    synchronized void forget(String address) {
        if (atComputer || !computer.equals(originOf(address))) return;
        computer = "";
        at = "";
        lost = false;
        keep();
    }

    /** What the page asks for: ``phone``, ``computer``, ``name``, ``lost`` and ``unpaired``. */
    synchronized String toJson() {
        try {
            return new JSONObject()
                .put("phone", phone)
                .put("computer", computer)
                .put("name", Listed.all(context).nameOf(computer))
                .put("lost", lost)
                .put("unpaired", lost && unpaired)
                .toString();
        } catch (JSONException e) {
            return "{}";
        }
    }

    private void keep() {
        kept.edit()
            .putString("computer", computer)
            .putString("name", Listed.all(context).nameOf(computer))
            .putBoolean("at_computer", atComputer)
            .putBoolean("let_in", letIn.is())
            .apply();
    }
}
