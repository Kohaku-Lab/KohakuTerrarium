/*
 * KohakuTerrarium Android — what there is to tell, in short, for the widget and the tile.
 *
 * ``GET /api/push/now`` of the KohakuTerrarium in use.  The last answer is
 * kept, so that there is something to show while it does not answer.
 */
package org.kohaku.terrarium;

import android.content.Context;

import org.json.JSONObject;

import java.io.IOException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

final class Glance {
    private static final String KEPT = "glance";
    private static final ExecutorService ASKS = Executors.newSingleThreadExecutor();
    // One that waits its turn stands for all that are wished for meanwhile.
    private static final AtomicBoolean WISHED = new AtomicBoolean();

    private Glance() {}

    static JSONObject last(Context context, String kt) {
        JSONObject kept = Kt.known(context, kt).optJSONObject(KEPT);
        return kept == null ? new JSONObject() : kept;
    }

    /** Ask again, and draw what shows it; nobody is asked while nothing does. */
    static void renew(Context context) {
        Context app = context.getApplicationContext();
        if (!Widget.isShown(app) || !WISHED.compareAndSet(false, true)) return;
        ASKS.execute(() -> {
            WISHED.set(false);
            String kt = Kt.inUse(app);
            try {
                Kt.Answer answer = Kt.send(app, kt, "GET", "api/push/now", null);
                if (answer.status == 200) Kt.keep(app, kt, KEPT, answer.said);
            } catch (IOException ignored) {
                // The last one stays.
            }
            Widget.draw(app, kt);
        });
    }
}
