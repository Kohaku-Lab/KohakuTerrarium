/*
 * KohakuTerrarium Android — what was shared, until the page has it.
 *
 * Copied into the cache, since the other app lets its files be read only for
 * a while.  The page reads each as ``/kt-given/<id>/<number>`` of its own
 * address, which MainActivity answers from here; the id is known to it alone.
 */
package org.kohaku.terrarium;

import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.util.Log;
import android.webkit.MimeTypeMap;
import android.webkit.WebResourceResponse;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Collections;
import java.util.List;
import java.util.regex.Pattern;

final class Given {
    static final String TEXT = "kt_given_text";
    // How many files were not taken on.
    static final String REFUSED = "kt_given_refused";
    private static final String TAG = "KtGiven";
    private static final String PATH = "kt-given";
    private static final String ABOUT = "about.json";
    private static final long KEPT_MS = 24 * 60 * 60 * 1000L;
    private static final Pattern ID = Pattern.compile("[0-9a-f-]{36}");

    private Given() {}

    private static File folder(Context context) {
        return new File(context.getCacheDir(), "given");
    }

    /** Copy what ``intent`` brings under ``id``; blocks.  False when nothing of it came. */
    static boolean take(Context context, String id, Intent intent) {
        tidy(context);
        if (!ID.matcher(id).matches()) return false;
        File into = new File(folder(context), id);
        // Android brings the same intent again when it makes the app anew.
        if (into.exists() || !into.mkdirs()) return false;
        JSONArray files = new JSONArray();
        ClipData clip = intent.getClipData();
        try {
            for (int at = 0; clip != null && at < clip.getItemCount(); at++) {
                Uri from = clip.getItemAt(at).getUri();
                File copy = new File(into, String.valueOf(files.length()));
                String type = context.getContentResolver().getType(from);
                try (InputStream in = context.getContentResolver().openInputStream(from)) {
                    Files.copy(in, copy.toPath());
                } catch (IOException | RuntimeException e) {
                    Log.w(TAG, "a shared file could not be read", e);
                    copy.delete();
                    continue;
                }
                files.put(new JSONObject()
                    .put("name", nameOf(context, from, type, at))
                    .put("type", type == null ? "application/octet-stream" : type)
                    .put("size", copy.length()));
            }
            String text = intent.getStringExtra(TEXT);
            int meant = intent.getIntExtra(REFUSED, 0) + (clip == null ? 0 : clip.getItemCount());
            JSONObject about = new JSONObject()
                .put("id", id)
                .put("text", text == null ? "" : text)
                .put("files", files)
                // So many could not be read.
                .put("missing", meant - files.length());
            Files.write(
                new File(into, ABOUT).toPath(), about.toString().getBytes(StandardCharsets.UTF_8)
            );
            return true;
        } catch (IOException | JSONException e) {
            Log.w(TAG, "what was shared is not kept", e);
            drop(context, id);
            return false;
        }
    }

    private static String nameOf(Context context, Uri from, String type, int at) {
        String[] wanted = {OpenableColumns.DISPLAY_NAME};
        try (Cursor row = context.getContentResolver().query(from, wanted, null, null, null)) {
            if (row != null && row.moveToFirst() && row.getString(0) != null) {
                return row.getString(0).replace('/', '_');
            }
        } catch (RuntimeException e) {
            Log.i(TAG, "a shared file without a name", e);
        }
        String ending = MimeTypeMap.getSingleton().getExtensionFromMimeType(type);
        return "shared-" + (at + 1) + (ending == null ? "" : "." + ending);
    }

    /** ``{id, text, files, missing}``; null once it is gone. */
    static JSONObject about(Context context, String id) {
        if (!ID.matcher(id).matches()) return null;
        File file = new File(new File(folder(context), id), ABOUT);
        try {
            byte[] said = Files.readAllBytes(file.toPath());
            return new JSONObject(new String(said, StandardCharsets.UTF_8));
        } catch (IOException | JSONException e) {
            return null;
        }
    }

    static void drop(Context context, String id) {
        if (ID.matcher(id).matches()) remove(new File(folder(context), id));
    }

    /** Nobody took these. */
    private static void tidy(Context context) {
        File[] all = folder(context).listFiles();
        long old = System.currentTimeMillis() - KEPT_MS;
        for (File one : all == null ? new File[0] : all) {
            if (one.lastModified() < old) remove(one);
        }
    }

    private static void remove(File folder) {
        File[] inside = folder.listFiles();
        for (File one : inside == null ? new File[0] : inside) one.delete();
        folder.delete();
    }

    /** The answer for a request of the page; null when it asks for something else. */
    static WebResourceResponse answer(Context context, Uri asked) {
        List<String> parts = asked.getPathSegments();
        if (parts.size() != 3 || !PATH.equals(parts.get(0))) return null;
        JSONObject about = about(context, parts.get(1));
        try {
            int at = Integer.parseInt(parts.get(2));
            JSONObject file = about.getJSONArray("files").getJSONObject(at);
            File copy = new File(new File(folder(context), about.getString("id")),
                String.valueOf(at));
            return new WebResourceResponse(
                file.getString("type"), null, 200, "OK",
                Collections.singletonMap("Cache-Control", "no-store"), new FileInputStream(copy)
            );
        } catch (IOException | JSONException | RuntimeException e) {
            return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found",
                Collections.emptyMap(), null);
        }
    }
}
