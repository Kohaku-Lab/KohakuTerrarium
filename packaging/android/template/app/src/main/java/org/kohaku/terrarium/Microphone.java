/*
 * KohakuTerrarium Android — the microphone for the page, which a browser view gives none.
 *
 * Events ``mic``: ``{state: "on", echo}``, then ``{pcm}`` ten times a second
 * (base64 of 16 bit samples, 16000 a second, one channel), ``{state: "off"}``
 * after the last of them; or ``denied`` or ``taken`` in place of ``on``.
 */
package org.kohaku.terrarium;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Context;
import android.content.pm.PackageManager;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.media.audiofx.AcousticEchoCanceler;
import android.util.Base64;
import android.util.Log;
import android.view.WindowManager;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.function.Consumer;

final class Microphone {
    private static final String TAG = "KtMicrophone";
    private static final int RATE = 16_000;
    private static final int PIECE_BYTES = RATE / 10 * 2;

    private final Activity activity;
    private final Consumer<JSONObject> tell;
    // The recording that is wanted; another one, or none, ends the one before.
    private volatile Object wanted = null;
    private volatile boolean records = false;

    Microphone(Activity activity, Consumer<JSONObject> tell) {
        this.activity = activity;
        this.tell = tell;
    }

    static boolean can(Context context) {
        return context.getPackageManager().hasSystemFeature(PackageManager.FEATURE_MICROPHONE);
    }

    /** Record until ``stop``; Android asks the user the first time. */
    void start() {
        if (wanted != null) return;
        Object mine = new Object();
        wanted = mine;
        new Thread(() -> {
            String state;
            try {
                state = Permits.YES.equals(Permits.ask(activity, "microphone"))
                    ? record(mine) : "denied";
            } catch (InterruptedException | RuntimeException e) {
                Log.w(TAG, "nothing is recorded", e);
                state = "taken";
            }
            if (wanted == mine) wanted = null;
            say("state", state);
        }, "kt-microphone").start();
    }

    void stop() {
        wanted = null;
    }

    /** The app is left: nothing is heard in the background. Android's own question leaves it too. */
    void leave() {
        if (records) stop();
    }

    /** Hand over what is heard while ``mine`` is wanted; how it ended. */
    @SuppressLint("MissingPermission")
    private String record(Object mine) {
        records = true;
        // Left between the question of Android and now.
        if (wanted != mine || !Permits.isInFront(activity)) {
            records = false;
            return "off";
        }
        int room = Math.max(4 * PIECE_BYTES, AudioRecord.getMinBufferSize(
            RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT
        ));
        AudioRecord from = new AudioRecord(
            MediaRecorder.AudioSource.VOICE_COMMUNICATION, RATE,
            AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, room
        );
        AcousticEchoCanceler echo = null;
        try {
            if (from.getState() != AudioRecord.STATE_INITIALIZED) return "taken";
            if (AcousticEchoCanceler.isAvailable()) {
                echo = AcousticEchoCanceler.create(from.getAudioSessionId());
                if (echo != null) echo.setEnabled(true);
            }
            from.startRecording();
            if (from.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) return "taken";
            keepScreenOn(true);
            say("state", "on", "echo", echo != null && echo.getEnabled());
            byte[] piece = new byte[PIECE_BYTES];
            while (wanted == mine) {
                int got = from.read(piece, 0, piece.length);
                if (got <= 0) break;
                say("pcm", Base64.encodeToString(piece, 0, got, Base64.NO_WRAP));
            }
            from.stop();
            return "off";
        } finally {
            records = false;
            keepScreenOn(false);
            if (echo != null) echo.release();
            from.release();
        }
    }

    /** A talk goes on without a touch, and a dark screen would end it. */
    private void keepScreenOn(boolean on) {
        activity.runOnUiThread(() -> activity.getWindow().setFlags(
            on ? WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON : 0,
            WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
        ));
    }

    private void say(Object... pairs) {
        JSONObject told = new JSONObject();
        try {
            for (int at = 0; at < pairs.length; at += 2) told.put((String) pairs[at], pairs[at + 1]);
        } catch (JSONException e) {
            Log.w(TAG, "a value that is none", e);
        }
        tell.accept(told);
    }
}
