/*
 * KohakuTerrarium Android — the files the user takes out of the page.
 *
 * A WebView saves nothing itself.  What the page made (``blob:``) comes from
 * the page in parts, see ``platform/device/phoneSaves.js``.  A file at an
 * address is fetched here from the KT of this phone, which needs no network,
 * and where only the server says its name.  From anywhere else Android's own
 * downloads get it: they go on when the app is left.  All of them end in the
 * folder Downloads.
 */
package org.kohaku.terrarium;

import android.app.DownloadManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.util.Base64;
import android.util.Log;
import android.webkit.CookieManager;
import android.webkit.MimeTypeMap;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class Saves {
    private static final String TAG = "KtSaves";
    private static final String UNKNOWN_TYPE = "application/octet-stream";
    private static final int NAME_MAX = 120;
    private static final Pattern NAME_CODED =
        Pattern.compile("filename\\*\\s*=\\s*utf-8''([^;\\s]+)", Pattern.CASE_INSENSITIVE);
    private static final Pattern NAME_PLAIN =
        Pattern.compile("filename\\s*=\\s*(?:\"([^\"]*)\"|([^;\\s]+))", Pattern.CASE_INSENSITIVE);

    private final Context context;
    private final Places places;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Map<Integer, Target> open = new ConcurrentHashMap<>();
    // No part of a page can guess the number of what another one saves.
    private final SecureRandom numbers = new SecureRandom();
    // Main thread only; the next word does not wait behind it.
    private Toast told = null;

    Saves(Context context, Places places) {
        this.context = context.getApplicationContext();
        this.places = places;
    }

    // ── what the page made, in parts ─────────────────────────────────

    /** Begin a file; the number its parts come under, 0 when it cannot be written. */
    int begin(String name, String type) {
        try {
            Target target = new Target(name, type);
            int id = 1 + numbers.nextInt(Integer.MAX_VALUE);
            open.put(id, target);
            return id;
        } catch (IOException | RuntimeException e) {
            failed(name, e);
            return 0;
        }
    }

    boolean part(int id, String base64) {
        Target target = open.get(id);
        if (target == null) return false;
        try {
            target.out.write(Base64.decode(base64, Base64.DEFAULT));
            return true;
        } catch (IOException | RuntimeException e) {
            open.remove(id);
            target.drop();
            failed(target.name, e);
            return false;
        }
    }

    /** The last part has come, or, with ``whole`` false, no more will. */
    void end(int id, boolean whole) {
        Target target = open.remove(id);
        if (target == null) return;
        try {
            if (!whole) throw new IOException("the page gave up");
            target.keep();
        } catch (IOException | RuntimeException e) {
            target.drop();
            failed(target.name, e);
        }
    }

    /** The page is gone, and the rest of what it was giving with it. */
    void close() {
        for (Integer id : open.keySet()) {
            Target target = open.remove(id);
            if (target != null) target.drop();
        }
        worker.shutdown();
    }

    // ── what lies at an address ──────────────────────────────────────

    /** Save what lies at ``address``; without a ``name`` it has that of ``disposition`` or of its address. */
    void url(String address, String name, String disposition, String type) {
        try {
            if (address.startsWith("data:")) {
                data(address, name);
            } else if (places.isPhone(address) || orElse(name, disposition).isEmpty()) {
                later(orElse(name, lastOf(address)), () -> fetch(address, name));
            } else if (!Places.originOf(address).isEmpty()) {
                String kept = orElse(name, nameIn(disposition), lastOf(address));
                later(kept, () -> {
                    meet(address);
                    enqueue(address, kept, type);
                });
            } else {
                throw new IOException("nothing to read at " + Uri.parse(address).getScheme());
            }
        } catch (IOException | RuntimeException e) {
            failed(orElse(name, lastOf(address)), e);
        }
    }

    /** Save what the ``data:`` address holds; no other address is read here. */
    void data(String address, String name) {
        try {
            if (address == null || !address.startsWith("data:")) {
                throw new IOException("no data address");
            }
            later(name, () -> decode(address, name));
        } catch (IOException | RuntimeException e) {
            failed(name, e);
        }
    }

    private interface Work {
        void run() throws IOException;
    }

    /** Do ``task`` in the worker; what goes wrong there is told and does not end the app. */
    private void later(String name, Work task) {
        worker.execute(() -> {
            try {
                task.run();
            } catch (IOException | RuntimeException | OutOfMemoryError e) {
                failed(name, e);
            }
        });
    }

    private void decode(String address, String name) throws IOException {
        int comma = address.indexOf(',');
        if (comma < 0) throw new IOException("a data address without data");
        String head = address.substring("data:".length(), comma);
        String body = address.substring(comma + 1);
        byte[] bytes = head.endsWith(";base64")
            // Android's own decoder leaves out what is no base64 and would save the rest.
            ? java.util.Base64.getDecoder().decode(Uri.decode(body).replaceAll("\\s", ""))
            : Uri.decode(body).getBytes(StandardCharsets.UTF_8);
        write(name, head.split(";")[0], new ByteArrayInputStream(bytes));
    }

    /** An address of a computer proves itself before the login goes with a request. */
    private void meet(String address) throws IOException {
        String origin = Places.originOf(address);
        if (!Proof.isNeeded(origin)) return;
        String computer = Reach.ownerOf(context, origin);
        if (!computer.isEmpty() && !Kt.isTheOne(context, computer, origin)) {
            throw new IOException("the computer does not answer");
        }
    }

    private void fetch(String address, String name) throws IOException {
        meet(address);
        HttpURLConnection answer = (HttpURLConnection) new URL(address).openConnection();
        String cookies = CookieManager.getInstance().getCookie(address);
        if (cookies != null) answer.setRequestProperty("Cookie", cookies);
        try (InputStream from = answer.getInputStream()) {
            String said = nameIn(answer.getHeaderField("Content-Disposition"));
            String kept = orElse(name, said, lastOf(address));
            if (!places.isPhone(address)) tell("file_saving", kept);
            write(kept, answer.getContentType(), from);
        } finally {
            answer.disconnect();
        }
    }

    private void write(String name, String type, InputStream from) {
        Target target = null;
        try {
            target = new Target(name, type);
            byte[] part = new byte[1 << 16];
            for (int count = from.read(part); count >= 0; count = from.read(part)) {
                target.out.write(part, 0, count);
            }
            target.keep();
        } catch (IOException | RuntimeException e) {
            if (target != null) target.drop();
            failed(name, e);
        }
    }

    private void enqueue(String address, String name, String type) {
        String kept = plain(name, type);
        DownloadManager.Request wanted = new DownloadManager.Request(Uri.parse(address))
            .setTitle(kept)
            .setMimeType(typeOf(kept, type))
            .setNotificationVisibility(
                DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED
            );
        String cookies = CookieManager.getInstance().getCookie(address);
        if (cookies != null) wanted.addRequestHeader("Cookie", cookies);
        String folder = Environment.DIRECTORY_DOWNLOADS;
        // The common folder takes files of an app without a permission since Android 10.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            wanted.setDestinationInExternalPublicDir(folder, kept);
        } else {
            wanted.setDestinationInExternalFilesDir(context, folder, kept);
        }
        context.getSystemService(DownloadManager.class).enqueue(wanted);
        tell("file_saving", kept);
    }

    // ── one file on its way ──────────────────────────────────────────

    private final class Target {
        final OutputStream out;
        final String name;
        private final String type;
        // Where it lies: a row of the phone's files since Android 10, a file before.
        private Uri row = null;
        private File file = null;

        Target(String wanted, String said) throws IOException {
            name = plain(wanted, said);
            type = typeOf(name, said);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                ContentValues values = new ContentValues();
                values.put(MediaStore.Downloads.DISPLAY_NAME, name);
                values.put(MediaStore.Downloads.MIME_TYPE, type);
                values.put(MediaStore.Downloads.IS_PENDING, 1);
                ContentResolver files = context.getContentResolver();
                row = files.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                out = row == null ? null : files.openOutputStream(row);
            } else {
                File folder = context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
                file = folder == null ? null : free(folder, name);
                out = file == null ? null : new FileOutputStream(file);
            }
            if (out == null) throw new IOException("no place to write to");
        }

        void keep() throws IOException {
            out.close();
            if (row == null) {
                // Lists it under Downloads, with a notification that opens it.
                context.getSystemService(DownloadManager.class).addCompletedDownload(
                    file.getName(), file.getName(), true, type, file.getPath(),
                    file.length(), true
                );
                tell("file_saved", file.getName());
                return;
            }
            ContentValues values = new ContentValues();
            values.put(MediaStore.Downloads.IS_PENDING, 0);
            context.getContentResolver().update(row, values, null, null);
            tell("file_saved", nameOf(row));
        }

        void drop() {
            try {
                out.close();
            } catch (IOException e) {
                Log.i(TAG, "not closed: " + e);
            }
            try {
                if (row != null) context.getContentResolver().delete(row, null, null);
                if (file != null) file.delete();
            } catch (RuntimeException e) {
                Log.i(TAG, "not removed: " + e);
            }
        }

        /** What Android calls it; a second file of one name gets a number. */
        private String nameOf(Uri kept) {
            String[] wanted = {MediaStore.Downloads.DISPLAY_NAME};
            try (Cursor found = context.getContentResolver().query(kept, wanted, null, null, null)) {
                return found != null && found.moveToFirst() ? found.getString(0) : name;
            }
        }
    }

    private static File free(File folder, String name) {
        int dot = name.lastIndexOf('.');
        String stem = dot > 0 ? name.substring(0, dot) : name;
        String ending = dot > 0 ? name.substring(dot) : "";
        File file = new File(folder, name);
        for (int at = 1; file.exists(); at++) {
            file = new File(folder, stem + " (" + at + ")" + ending);
        }
        return file;
    }

    // ── names and words ──────────────────────────────────────────────

    /** ``name`` as one file name, with the ending of ``type`` when it has none. */
    private static String plain(String name, String type) {
        String one = orElse(name, "").replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", "_").trim();
        if (one.isEmpty()) one = "download";
        if (endingOf(one).isEmpty()) {
            String ending = MimeTypeMap.getSingleton().getExtensionFromMimeType(bare(type));
            if (ending != null) one += "." + ending;
        }
        String ending = endingOf(one);
        if (one.length() <= NAME_MAX || ending.length() > NAME_MAX / 2) {
            return one.substring(0, Math.min(one.length(), NAME_MAX));
        }
        return one.substring(0, NAME_MAX - ending.length() - 1) + "." + ending;
    }

    /** The type that belongs to the ending: with another one Android adds an ending of its own. */
    private static String typeOf(String name, String said) {
        String ending = endingOf(name).toLowerCase();
        String type = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ending);
        if (type != null) return type;
        return ending.isEmpty() && !bare(said).isEmpty() ? bare(said) : UNKNOWN_TYPE;
    }

    private static String endingOf(String name) {
        String ending = name.substring(name.lastIndexOf('.') + 1);
        return ending.equals(name) || !ending.matches("[A-Za-z0-9]+") ? "" : ending;
    }

    private static String bare(String type) {
        return type == null ? "" : type.split(";")[0].trim().toLowerCase();
    }

    private static String nameIn(String disposition) {
        if (disposition == null) return "";
        Matcher coded = NAME_CODED.matcher(disposition);
        if (coded.find()) return Uri.decode(coded.group(1));
        Matcher named = NAME_PLAIN.matcher(disposition);
        if (!named.find()) return "";
        return orElse(named.group(1), named.group(2));
    }

    private static String lastOf(String address) {
        if (address == null || !Uri.parse(address).isHierarchical()) return "";
        String part = Uri.parse(address).getLastPathSegment();
        return part == null ? "" : part;
    }

    private static String orElse(String... names) {
        for (String name : names) if (name != null && !name.isEmpty()) return name;
        return "";
    }

    private void failed(String name, Throwable why) {
        Log.w(TAG, "a file was not saved", why);
        tell("file_not_saved", plain(name, ""));
    }

    private void tell(String word, String name) {
        main.post(() -> {
            if (told != null) told.cancel();
            told = Toast.makeText(context, Words.of(context, word, name), Toast.LENGTH_LONG);
            told.show();
        });
    }
}
