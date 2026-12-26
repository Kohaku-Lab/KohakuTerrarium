/*
 * KohakuTerrarium Android — messages of a computer while the app does not run.
 *
 * The push service is the one of Google where the phone has it, else that of
 * an app such as ntfy (UnifiedPush).  It carries sealed bytes: only this app
 * has the key.  Each computer has a registration of its own, called by its
 * address.
 */
package org.kohaku.terrarium;

import android.content.Context;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;
import org.unifiedpush.android.connector.FailedReason;
import org.unifiedpush.android.connector.PushService;
import org.unifiedpush.android.connector.UnifiedPush;
import org.unifiedpush.android.connector.data.PushEndpoint;
import org.unifiedpush.android.connector.data.PushMessage;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.function.Consumer;

public class PushDoor extends PushService {
    private static final String TAG = "KtPushDoor";
    // What the page left to renew a registration with, as notices-sw.js has it.
    static final String RENEWAL = "renewal";
    // The page that waits for a registration; it gets ``{endpoint, keys}`` or ``{failed}``.
    private static volatile Consumer<JSONObject> waiting = null;
    private static volatile String waitsFor = "";

    /** Register for ``kt``, whose public key is ``key``. */
    static void begin(Context context, String kt, String key, Consumer<JSONObject> answer) {
        waiting = answer;
        waitsFor = kt;
        String chosen = UnifiedPush.getSavedDistributor(context);
        List<String> there = UnifiedPush.getDistributors(context);
        if (chosen == null || !there.contains(chosen)) {
            // The one inside the app needs Google's services, and is listed only with them.
            chosen = there.contains(context.getPackageName()) ? context.getPackageName()
                : there.isEmpty() ? null : there.get(0);
        }
        if (chosen == null) {
            tell(kt, failed("service"));
            return;
        }
        UnifiedPush.saveDistributor(context, chosen);
        UnifiedPush.register(context, kt, null, key);
    }

    static void end(Context context, String kt) {
        UnifiedPush.unregister(context, kt);
        Kt.keep(context, kt, RENEWAL, null);
    }

    private static JSONObject failed(String why) {
        try {
            return new JSONObject().put("failed", why);
        } catch (JSONException e) {
            return new JSONObject();
        }
    }

    /** False when no page waits for it. */
    private static boolean tell(String kt, JSONObject answer) {
        Consumer<JSONObject> page = kt.equals(waitsFor) ? waiting : null;
        waiting = null;
        waitsFor = "";
        if (page != null) page.accept(answer);
        return page != null;
    }

    @Override
    public void onNewEndpoint(PushEndpoint endpoint, String kt) {
        try {
            if (endpoint.getPubKeySet() == null) {
                tell(kt, failed("service"));
                return;
            }
            JSONObject keys = new JSONObject()
                .put("p256dh", endpoint.getPubKeySet().getPubKey())
                .put("auth", endpoint.getPubKeySet().getAuth());
            JSONObject given = new JSONObject().put("endpoint", endpoint.getUrl()).put("keys", keys);
            if (tell(kt, given)) return;
            renew(getApplicationContext(), kt, given);
        } catch (JSONException e) {
            Log.e(TAG, "a registration that is none", e);
        }
    }

    /** The push service gave another address while no page was open. */
    private static void renew(Context context, String kt, JSONObject given) {
        JSONObject body = Kt.known(context, kt).optJSONObject(RENEWAL);
        if (body == null) return;
        new Thread(() -> {
            try {
                body.put("endpoint", given.get("endpoint")).put("keys", given.get("keys"));
                Kt.Answer answer = Kt.send(context, kt, "PUT", "api/push/devices", body);
                if (answer.status != 200) return;
                Kt.keep(context, kt, RENEWAL, body.put("was", answer.said.optString("id")));
            } catch (IOException | JSONException e) {
                // The next start of the page renews it.
                Log.i(TAG, "a registration was not renewed: " + e.getMessage());
            }
        }, "kt-push-renewal").start();
    }

    @Override
    public void onMessage(PushMessage message, String kt) {
        if (!message.getDecrypted() || !Kt.isKnown(this, kt)) return;
        Notices.take(
            getApplicationContext(), kt, new String(message.getContent(), StandardCharsets.UTF_8)
        );
    }

    @Override
    public void onRegistrationFailed(FailedReason why, String kt) {
        Log.i(TAG, "no registration: " + why);
        tell(kt, failed("service"));
    }

    @Override
    public void onUnregistered(String kt) {}
}
