/*
 * KohakuTerrarium Android — takes a button or the words given on a notification.
 */
package org.kohaku.terrarium;

import android.app.RemoteInput;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.concurrent.atomic.AtomicBoolean;

public class AnswerReceiver extends BroadcastReceiver {
    static final String KT = "kt";
    static final String MESSAGE = "message";
    static final String OPTION = "option";
    static final String LABEL = "label";
    static final String WORDS = "words";
    private static final String TAG = "KtAnswer";
    private static final long HELD_MS = 9_000;

    @Override
    public void onReceive(Context context, Intent intent) {
        try {
            JSONObject message = new JSONObject(intent.getStringExtra(MESSAGE));
            String kt = intent.getStringExtra(KT);
            String option = intent.getStringExtra(OPTION);
            JSONObject values = new JSONObject();
            String said = intent.getStringExtra(LABEL);
            if (option != null) {
                values.put("selected", new JSONArray().put(option));
            } else {
                Bundle typed = RemoteInput.getResultsFromIntent(intent);
                CharSequence words = typed == null ? null : typed.getCharSequence(WORDS);
                if (words == null || words.toString().trim().isEmpty()) return;
                said = words.toString().trim();
                values.put("text", said);
            }
            JSONObject body = new JSONObject()
                .put("action", "submit")
                .put("values", values)
                .put("ts", System.currentTimeMillis() / 1000.0);
            JSONObject about = new JSONObject()
                .put("kt", kt).put("message", message).put("said", said);
            Notices.sending(context, about);
            if (Kt.PHONE.equals(kt)) Kt.wakePhone(context);
            String path = message.getJSONObject("ask").getString("to");
            Errands.send(context, kt, path, body, about, 0);
            // The process stays until the first try is over; Android waits for no more
            // than ten seconds, and a job goes on with it.
            PendingResult held = goAsync();
            AtomicBoolean ended = new AtomicBoolean();
            Runnable end = () -> {
                if (ended.compareAndSet(false, true)) held.finish();
            };
            Errands.hurry(context, end);
            new Handler(Looper.getMainLooper()).postDelayed(end, HELD_MS);
        } catch (JSONException e) {
            Log.e(TAG, "an answer without a question", e);
        }
    }
}
