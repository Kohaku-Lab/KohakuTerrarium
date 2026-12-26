/*
 * KohakuTerrarium Android — NFC tags: writes a name on one, and knows what else it opens here.
 *
 * On the tag stands only ``kohakuterrarium://tag/<name>``.  Which conversation
 * a touch also opens stays in this app.
 */
package org.kohaku.terrarium;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.nfc.FormatException;
import android.nfc.NdefMessage;
import android.nfc.NdefRecord;
import android.nfc.NfcAdapter;
import android.nfc.Tag;
import android.nfc.tech.Ndef;
import android.nfc.tech.NdefFormatable;
import android.util.Log;

import java.io.IOException;
import java.util.function.Consumer;

final class Tags {
    static final String WRITTEN = "written";
    private static final String TAG = "KtTags";
    private static final String FILE = "tags";
    private static final String SCHEME = "kohakuterrarium";
    private static final String HOST = "tag";
    private static final int KINDS = NfcAdapter.FLAG_READER_NFC_A | NfcAdapter.FLAG_READER_NFC_B
        | NfcAdapter.FLAG_READER_NFC_F | NfcAdapter.FLAG_READER_NFC_V;

    private final Activity activity;
    private final Consumer<String> became;
    private volatile NdefMessage message;

    /**
     * ``became`` hears of each tag that is held to the phone: ``written``, ``locked``,
     * ``small``, ``other`` for one that takes no words, or ``again`` when it was gone too soon.
     */
    Tags(Activity activity, Consumer<String> became) {
        this.activity = activity;
        this.became = became;
    }

    /** ``none``, ``off`` in the settings of the phone, or ``on``. */
    static String can(Context context) {
        NfcAdapter nfc = NfcAdapter.getDefaultAdapter(context);
        return nfc == null ? "none" : nfc.isEnabled() ? "on" : "off";
    }

    /** Write ``name`` on the next tag; null for none.  Main thread. */
    void write(String name) {
        message = name == null ? null : new NdefMessage(NdefRecord.createUri(
            new Uri.Builder().scheme(SCHEME).authority(HOST).appendPath(name).build()
        ));
        listen();
    }

    /** Android forgets it whenever another screen is in front. */
    void listen() {
        NfcAdapter nfc = NfcAdapter.getDefaultAdapter(activity);
        if (nfc == null || activity.isDestroyed()) return;
        if (message == null) nfc.disableReaderMode(activity);
        else nfc.enableReaderMode(activity, this::found, KINDS, null);
    }

    private void found(Tag tag) {
        NdefMessage words = message;
        if (words == null) return;
        String result = put(tag, words);
        if (result.equals(WRITTEN)) message = null;
        became.accept(result);
    }

    private static String put(Tag tag, NdefMessage words) {
        Ndef ready = Ndef.get(tag);
        NdefFormatable fresh = NdefFormatable.get(tag);
        try {
            if (ready != null) {
                ready.connect();
                if (!ready.isWritable()) return "locked";
                if (ready.getMaxSize() < words.getByteArrayLength()) return "small";
                ready.writeNdefMessage(words);
            } else if (fresh != null) {
                fresh.connect();
                fresh.format(words);
            } else {
                return "other";
            }
            return WRITTEN;
        } catch (IOException | SecurityException e) {
            Log.i(TAG, "the tag was gone", e);
            return "again";
        } catch (FormatException e) {
            return "other";
        } finally {
            close(ready);
            close(fresh);
        }
    }

    private static void close(java.io.Closeable tag) {
        try {
            if (tag != null) tag.close();
        } catch (IOException ignored) {
            // It is gone.
        }
    }

    /** The name on the tag that started ``intent``; empty for another one. */
    static String nameIn(Intent intent) {
        Uri said = intent == null ? null : intent.getData();
        if (said == null || !SCHEME.equals(said.getScheme()) || !HOST.equals(said.getHost())) {
            return "";
        }
        String name = said.getLastPathSegment();
        return name == null ? "" : name.trim();
    }

    /** Have a touch open ``place`` of ``kt`` too; an empty one opens nothing. */
    static void keep(Context context, String name, String kt, String place) {
        context.getSharedPreferences(FILE, Context.MODE_PRIVATE).edit()
            .putString(name, place.isEmpty() ? null : kt + "\n" + place).apply();
    }

    /** ``{kt, place}`` that a touch opens; null for nothing. */
    static String[] opens(Context context, String name) {
        String kept = context.getSharedPreferences(FILE, Context.MODE_PRIVATE)
            .getString(name, null);
        return kept == null ? null : kept.split("\n", 2);
    }
}
