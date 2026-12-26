/*
 * KohakuTerrarium Android — reads sentences of the page aloud with the voices of the phone.
 *
 * Events: ``voices`` once they are there, and ``said`` ``{id, state}`` with
 * ``begun``, ``ended`` or ``failed`` for each sentence.
 */
package org.kohaku.terrarium;

import android.content.Context;
import android.content.Intent;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.function.BiConsumer;

final class Voice {
    private static final String TAG = "KtVoice";

    private final Context context;
    private final BiConsumer<String, JSONObject> tell;
    // Until the voices are there the sentences wait.
    private final List<JSONObject> waiting = new ArrayList<>();
    private TextToSpeech speech = null;
    private boolean ready = false;
    private boolean failed = false;

    Voice(Context context, BiConsumer<String, JSONObject> tell) {
        this.context = context;
        this.tell = tell;
    }

    static boolean can(Context context) {
        Intent speaks = new Intent(TextToSpeech.Engine.INTENT_ACTION_TTS_SERVICE);
        return !context.getPackageManager().queryIntentServices(speaks, 0).isEmpty();
    }

    private void begin() {
        if (speech != null) return;
        speech = new TextToSpeech(context, this::begun);
        speech.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override
            public void onStart(String id) {
                said(id, "begun");
            }

            @Override
            public void onDone(String id) {
                said(id, "ended");
            }

            @Override
            public void onStop(String id, boolean interrupted) {
                said(id, "ended");
            }

            @Override
            public void onError(String id) {
                said(id, "failed");
            }
        });
    }

    private synchronized void begun(int status) {
        ready = status == TextToSpeech.SUCCESS;
        failed = !ready;
        for (JSONObject one : waiting) speak(one);
        waiting.clear();
        tell.accept("voices", new JSONObject());
    }

    /** ``[{id, name, language, away}]``, empty until ``voices`` was told. */
    synchronized JSONArray voices() throws JSONException {
        begin();
        JSONArray all = new JSONArray();
        Set<android.speech.tts.Voice> there = null;
        try {
            if (ready) there = speech.getVoices();
        } catch (RuntimeException e) {
            // Some services of phone makers fail at this.
            Log.w(TAG, "the voices are not told", e);
        }
        if (there == null) return all;
        for (android.speech.tts.Voice one : there) {
            if (one.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED)) continue;
            all.put(new JSONObject()
                .put("id", one.getName())
                .put("name", one.getName())
                .put("language", one.getLocale().toLanguageTag())
                .put("away", one.isNetworkConnectionRequired()));
        }
        return all;
    }

    /** Say ``{id, text, language, voice, rate}`` after what is being said. */
    synchronized void say(JSONObject what) {
        begin();
        if (ready || failed) speak(what);
        else waiting.add(what);
    }

    private void speak(JSONObject what) {
        String id = what.optString("id");
        boolean taken = false;
        try {
            if (ready) {
                choose(what.optString("voice"), what.optString("language"));
                speech.setSpeechRate((float) what.optDouble("rate", 1));
                taken = speech.speak(what.optString("text"), TextToSpeech.QUEUE_ADD, null, id)
                    == TextToSpeech.SUCCESS;
            }
        } catch (RuntimeException e) {
            Log.w(TAG, "a sentence was not said", e);
        }
        if (!taken) said(id, "failed");
    }

    private void choose(String voice, String language) {
        Set<android.speech.tts.Voice> all = voice.isEmpty() ? null : speech.getVoices();
        if (all != null) {
            for (android.speech.tts.Voice one : all) {
                if (!one.getName().equals(voice)) continue;
                speech.setVoice(one);
                return;
            }
        }
        if (!language.isEmpty()) speech.setLanguage(Locale.forLanguageTag(language));
    }

    synchronized void stop() {
        for (JSONObject one : waiting) said(one.optString("id"), "ended");
        waiting.clear();
        if (speech != null) speech.stop();
    }

    synchronized void end() {
        waiting.clear();
        if (speech != null) speech.shutdown();
        speech = null;
        ready = false;
    }

    private void said(String id, String state) {
        try {
            tell.accept("said", new JSONObject().put("id", id).put("state", state));
        } catch (JSONException e) {
            Log.w(TAG, "a value that is none", e);
        }
    }
}
