/*
 * KohakuTerrarium Android — what the page and the rest of the phone want of each other.
 *
 * The page asks with one call, ``KohakuBridge.hand(what, json)``, and hears
 * with one event, ``kt-hand``, whose detail names ``what`` it is about.  Here
 * is also where every way in from outside (Door) arrives.
 */
package org.kohaku.terrarium;

import android.Manifest;
import android.app.Activity;
import android.app.NotificationManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.speech.RecognizerIntent;
import android.util.Log;

import com.google.android.gms.common.ConnectionResult;
import com.google.android.gms.common.GoogleApiAvailability;
import com.google.mlkit.vision.barcode.common.Barcode;
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions;
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

final class AtHand {
    private static final String TAG = "KtAtHand";
    private static final int SPEAK = 21;
    static final int NOTICES_ASKED = 22;

    /** What MainActivity does for it. */
    interface Page {
        /** Show the page of ``kt``, if it is not that one. */
        void goTo(String kt);

        /** Show the list of places over the page of a computer. */
        void showPlaces();

        /** Run a script on the page. */
        void run(String script);
    }

    private final Activity activity;
    private final Page page;
    private final Tilt tilt;
    private final Tags tags;
    private final Microphone microphone;
    private final Voice voice;
    // Whose page is shown; empty while one comes.
    private volatile String shown = "";
    private JSONObject wanted;
    private String wantedAt = "";

    AtHand(Activity activity, Page page) {
        this.activity = activity;
        this.page = page;
        tilt = new Tilt(activity, (x, y) -> tell("tilt", with("x", x, "y", y)));
        tags = new Tags(activity, (became) -> tell("tag", with("became", became)));
        microphone = new Microphone(activity, (heard) -> tell("mic", heard));
        voice = new Voice(activity.getApplicationContext(), this::tell);
    }

    // ── from outside ─────────────────────────────────────────────────

    /** Take up what an intent asks for; false when it is no Door. */
    boolean take(Intent intent) {
        Door door = Door.of(intent);
        if (door == null) return false;
        // Another app may write such an intent too: only a KohakuTerrarium of the user counts.
        boolean known = Kt.PHONE.equals(door.kt) || Kt.isKnown(activity, door.kt);
        String kt = known ? door.kt : Kt.inUse(activity);
        if (known) page.goTo(kt);
        if (door.given.isEmpty()) {
            want(kt, with("place", door.place, "act", door.act));
            return true;
        }
        new Thread(() -> {
            if (!Given.take(activity.getApplicationContext(), door.given, intent)) return;
            JSONObject about = Given.about(activity, door.given);
            activity.runOnUiThread(() ->
                want(kt, with("place", door.place, "act", door.act, "given", about)));
        }, "kt-given").start();
        return true;
    }

    private synchronized void want(String kt, JSONObject what) {
        wanted = what;
        wantedAt = kt;
        if (kt.equals(shown)) tell("wanted", new JSONObject());
    }

    /** What the page is to show, once, and only the page it is meant for. */
    private synchronized JSONObject takeWanted() {
        if (wanted == null || !wantedAt.equals(shown)) return new JSONObject();
        JSONObject found = wanted;
        wanted = null;
        return found;
    }

    /** The page of ``kt`` is shown now; empty while another one comes. */
    void arrived(String kt) {
        // The page before is gone, and what it had asked for.
        microphone.stop();
        voice.stop();
        shown = kt;
    }

    /** The list of computers is another one. */
    void listed() {
        tell("computers", new JSONObject());
    }

    void inFront(boolean front) {
        tilt.inFront(front);
        if (front) {
            Errands.hurry(activity);
            Member.resume(activity);
            ChargeJob.watch(activity);
            Whereabouts.watch(activity);
            tags.listen();
            if (!shown.isEmpty()) Notices.leftBehind(activity, shown);
        } else {
            microphone.leave();
            Glance.renew(activity);
        }
    }

    /** The app shows no page any more. */
    void end() {
        microphone.stop();
        voice.end();
    }

    // ── what the page asks ───────────────────────────────────────────

    /** Answers at once; what takes longer comes as an event.  Not on the main thread. */
    String hand(String what, String json) {
        String kt = shown;
        // A page asks this as soon as it loads, and keeps the answer.
        if (kt.isEmpty() && !"can".equals(what)) return "{}";
        try {
            JSONObject given = new JSONObject(json == null || json.isEmpty() ? "{}" : json);
            return String.valueOf(answer(kt, what, given));
        } catch (JSONException e) {
            Log.w(TAG, "asked for " + what + " in a way that is none", e);
            return "{}";
        }
    }

    private JSONObject answer(String kt, String what, JSONObject given) throws JSONException {
        switch (what) {
            case "can":
                return new JSONObject()
                    .put("scan", canScan())
                    .put("speak", speech().resolveActivity(activity.getPackageManager()) != null)
                    .put("mic", Microphone.can(activity))
                    .put("voice", Voice.can(activity))
                    .put("tile", Build.VERSION.SDK_INT >= 33)
                    .put("nfc", Tags.can(activity))
                    .put("places", true)
                    .put("addresses", true)
                    .put("computers", Listed.all(activity).size())
                    .put("member", true)
                    .put("files", Folders.areThere(activity))
                    .put("notices", mayNotify());
            // The page of a computer learns nothing of the files of the phone.
            case "filesHave":
                return with("ok", Kt.PHONE.equals(kt)
                    && Folders.have(activity, given.optString("path")));
            case "filesShow":
                return with("ok", Kt.PHONE.equals(kt)
                    && Folders.show(activity, given.optString("path")));
            // The other addresses of the computer on the page, see ``Reach``.
            case "openNow":
                if (!Kt.PHONE.equals(kt)) {
                    aside(() -> Kt.isTheOne(activity, kt, Kt.origin(activity, kt)));
                }
                return with("missing", missing(kt, given.getJSONArray("open")));
            case "enter": {
                String address = Places.originOf(given.getString("address"));
                String ticket = given.getString("ticket"), device = given.getString("device");
                boolean stays = given.optBoolean("stays");
                if (Kt.PHONE.equals(kt) || address.isEmpty()) break;
                aside(() -> Reach.enter(activity, kt, address, stays, device, ticket));
                break;
            }
            // The page of the phone asks for a computer, that of a computer for itself.
            case "reach": {
                String computer = Kt.PHONE.equals(kt) ? given.optString("computer") : kt;
                String but = given.optString("but");
                aside(() -> {
                    Reach.Found found = Reach.find(activity, computer, but);
                    tell("reached", with("computer", computer, "address", found.address,
                        "unpaired", found.unpaired));
                });
                break;
            }
            // The page of a computer learns how many there are, and none of them.
            case "computers":
                return Kt.PHONE.equals(kt) ? Listed.told(activity) : new JSONObject();
            case "called":
                if (Kt.PHONE.equals(kt)) {
                    Listed.change(activity, (all) ->
                        all.call(Places.originOf(given.optString("url")), given.optString("name")));
                }
                break;
            case "list":
                activity.runOnUiThread(page::showPlaces);
                break;
            case "wanted":
                return takeWanted();
            case "taken":
                Given.drop(activity, given.optString("id"));
                break;
            case "people":
                People.keep(activity, kt, given.getJSONArray("people"));
                break;
            case "pin":
                return with("ok", People.pin(activity, kt, given));
            case "widget":
                return with("ok", Widget.pin(activity));
            case "tile":
                activity.runOnUiThread(() -> Tile.offer(activity));
                break;
            case "allow":
                activity.runOnUiThread(this::askToNotify);
                break;
            case "noticesOn":
                begin(kt, given);
                break;
            case "headers":
                Kt.keep(activity, kt, "headers", given.opt("headers"));
                break;
            case "noticesKept":
                Kt.keep(activity, kt, PushDoor.RENEWAL, given.opt("body"));
                break;
            case "renewedAs": {
                JSONObject renewal = Kt.known(activity, kt).optJSONObject(PushDoor.RENEWAL);
                return with("was", renewal == null ? "" : renewal.optString("was"));
            }
            case "noticesOff":
                if (!Kt.PHONE.equals(kt)) PushDoor.end(activity, kt);
                Notices.clear(activity, kt, idsOf(Notices.shownOf(activity, kt)), null);
                break;
            case "shown":
                return with("notices", Notices.shownOf(activity, kt));
            case "clear":
                Notices.clear(activity, kt, given.optJSONArray("ids"), given.optJSONArray("scopes"));
                break;
            case "speak":
                activity.runOnUiThread(() -> speak(given.optString("language")));
                break;
            case "mic-start":
                microphone.start();
                break;
            case "mic-stop":
                microphone.stop();
                break;
            case "voices":
                return new JSONObject().put("voices", voice.voices());
            case "say":
                voice.say(given);
                break;
            case "say-stop":
                voice.stop();
                break;
            case "scan":
                activity.runOnUiThread(this::scan);
                break;
            case "member":
                return Member.told(activity);
            case "memberOn":
                Member.begin(activity, given.put("kt", kt));
                break;
            case "memberOff":
                Member.end(activity);
                break;
            case "tagWrite": {
                String name = given.getString("name").trim();
                Tags.keep(activity, name, kt, given.optString("opens"));
                activity.runOnUiThread(() -> tags.write(name));
                break;
            }
            case "tagEnd":
                activity.runOnUiThread(() -> tags.write(null));
                break;
            case "nfcSettings":
                activity.startActivity(new Intent(Settings.ACTION_NFC_SETTINGS));
                break;
            case "places":
                return Whereabouts.told(activity);
            case "placeAdd":
                Whereabouts.add(
                    activity, given.getString("name"), given.optInt("meters"),
                    (became) -> tell("place", with("became", became))
                );
                break;
            case "placeDrop":
                Whereabouts.drop(activity, given.getString("name"));
                break;
            case "permits":
                return Permits.told(activity).put("notifications", "granted".equals(mayNotify()));
            case "permitSettings":
                activity.startActivity(new Intent(
                    Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.fromParts("package", activity.getPackageName(), null)
                ));
                break;
            case "tilt":
                activity.runOnUiThread(() -> tilt.want(given.optBoolean("on")));
                break;
            default:
                Log.i(TAG, "the page asks for " + what + ", which this app does not know");
        }
        return new JSONObject();
    }

    private static JSONArray idsOf(JSONArray notices) {
        JSONArray ids = new JSONArray();
        for (int at = 0; at < notices.length(); at++) {
            ids.put(notices.optJSONObject(at).optString("id"));
        }
        return ids;
    }

    private void begin(String kt, JSONObject given) throws JSONException {
        Kt.keep(activity, kt, "notices", true);
        Consumer<JSONObject> answer = (found) -> tell("registered", found);
        if (Kt.PHONE.equals(kt)) {
            JSONObject none = with("p256dh", "", "auth", "");
            answer.accept(with("endpoint", "app:this-phone", "keys", none));
        } else {
            PushDoor.begin(activity, kt, given.getString("key"), answer);
        }
    }

    private JSONArray missing(String kt, JSONArray open) throws JSONException {
        if (Kt.PHONE.equals(kt)) return new JSONArray();
        List<String> addresses = new ArrayList<>();
        for (int at = 0; at < open.length(); at++) addresses.add(open.getString(at));
        JSONArray missing = new JSONArray();
        Reach.change(activity, kt, (all) -> all.missing(addresses).forEach(missing::put));
        return missing;
    }

    private static void aside(Runnable what) {
        new Thread(what, "kt-addresses").start();
    }

    private JSONObject with(Object... pairs) {
        JSONObject made = new JSONObject();
        try {
            for (int at = 0; at < pairs.length; at += 2) made.put((String) pairs[at], pairs[at + 1]);
        } catch (JSONException e) {
            Log.w(TAG, "a value that is none", e);
        }
        return made;
    }

    private void tell(String what, JSONObject detail) {
        JSONObject said = with("what", what, "detail", detail);
        // Both end a line for JavaScript, but not for JSON.
        String safe = said.toString().replace("\u2028", "\\u2028").replace("\u2029", "\\u2029");
        String script = "window.dispatchEvent(new CustomEvent('kt-hand', { detail: " + safe + " }))";
        activity.runOnUiThread(() -> page.run(script));
    }

    // ── notifications ────────────────────────────────────────────────

    /** ``granted``, ``default`` while Android was not asked, or ``denied``. */
    private String mayNotify() {
        NotificationManager manager = Notices.manager(activity);
        if (manager.areNotificationsEnabled()) return "granted";
        boolean asked = activity.getSharedPreferences("at_hand", 0).getBoolean("asked", false);
        return Build.VERSION.SDK_INT >= 33 && !asked ? "default" : "denied";
    }

    /** Ask once; later only the settings of Android can change it, so they open. */
    private void askToNotify() {
        if ("default".equals(mayNotify())) {
            activity.requestPermissions(
                new String[] {Manifest.permission.POST_NOTIFICATIONS}, NOTICES_ASKED
            );
        } else if ("denied".equals(mayNotify())) {
            activity.startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, activity.getPackageName()));
            tell("allowed", with("notices", "denied"));
        } else {
            tell("allowed", with("notices", "granted"));
        }
    }

    /** The user answered Android. */
    void onAsked(int code) {
        if (code != NOTICES_ASKED) return;
        activity.getSharedPreferences("at_hand", 0).edit().putBoolean("asked", true).apply();
        tell("allowed", with("notices", mayNotify()));
        // That KohakuTerrarium runs here is told by a notification that was hidden until now.
        if (!Kt.origin(activity, Kt.PHONE).isEmpty()) Kt.wakePhone(activity);
    }

    // ── speaking ─────────────────────────────────────────────────────

    private static Intent speech() {
        return new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(
            RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM
        );
    }

    /** The screen of the phone listens and writes; this app gets the text and no sound. */
    private void speak(String language) {
        Intent listen = speech();
        if (!language.isEmpty()) listen.putExtra(RecognizerIntent.EXTRA_LANGUAGE, language);
        try {
            activity.startActivityForResult(listen, SPEAK);
        } catch (ActivityNotFoundException e) {
            tell("spoken", with("text", ""));
        }
    }

    /** False when it was not asked from here. */
    boolean onResult(int code, int result, Intent data) {
        if (code != SPEAK) return false;
        ArrayList<String> heard = result != Activity.RESULT_OK || data == null
            ? null : data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
        tell("spoken", with("text", heard == null || heard.isEmpty() ? "" : heard.get(0)));
        return true;
    }

    // ── a QR code ────────────────────────────────────────────────────

    private boolean canScan() {
        return GoogleApiAvailability.getInstance().isGooglePlayServicesAvailable(activity)
            == ConnectionResult.SUCCESS;
    }

    /** The screen of Google's services holds the camera; ``failed`` leaves it to the page's own. */
    private void scan() {
        GmsBarcodeScannerOptions codes = new GmsBarcodeScannerOptions.Builder()
            .setBarcodeFormats(Barcode.FORMAT_QR_CODE).enableAutoZoom().build();
        GmsBarcodeScanning.getClient(activity, codes).startScan()
            .addOnSuccessListener((found) -> tell("scanned", with("text", found.getRawValue())))
            .addOnCanceledListener(() -> tell("scanned", with("text", "")))
            .addOnFailureListener((why) -> {
                Log.i(TAG, "no screen to scan with", why);
                tell("scanned", with("failed", true));
            });
    }
}
