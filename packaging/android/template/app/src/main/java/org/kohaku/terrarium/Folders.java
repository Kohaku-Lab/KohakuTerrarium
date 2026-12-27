/*
 * KohakuTerrarium Android — the folders creatures write in, for the Files app and every other app of the phone.
 *
 * They lie in the private folder of the app, where links, git and programs
 * work.  Android shows them beside its own places as "KohakuTerrarium", and
 * another app gets one when the user picks it there.  ``Shown`` says which
 * files these are.  It works while KohakuTerrarium does not run.
 */
package org.kohaku.terrarium;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.res.AssetFileDescriptor;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.graphics.Point;
import android.net.Uri;
import android.os.CancellationSignal;
import android.os.FileObserver;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.provider.DocumentsContract.Path;
import android.provider.DocumentsContract.Root;
import android.provider.DocumentsProvider;
import android.util.Log;
import android.webkit.MimeTypeMap;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.LinkedList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class Folders extends DocumentsProvider {
    private static final String TAG = "KtFolders";
    private static final String ROOT = "kt";
    private static final String UNKNOWN_TYPE = "application/octet-stream";
    // Opens in an editor.  Android knows no ending for it, so a copy elsewhere keeps its name:
    // of ``text/plain`` it would make ``shop.ts.txt``.
    private static final String CODE_TYPE = "text/x-code";
    private static final int LOOK_BYTES = 1024;
    private static final long CALM_MS = 400;
    // Endings Android takes for a film and for something of a server.
    private static final List<String> CODE = Arrays.asList("ts", "rs");
    private static final String[] ROOT_COLUMNS = {
        Root.COLUMN_ROOT_ID, Root.COLUMN_DOCUMENT_ID, Root.COLUMN_TITLE, Root.COLUMN_SUMMARY,
        Root.COLUMN_ICON, Root.COLUMN_FLAGS, Root.COLUMN_AVAILABLE_BYTES
    };
    private static final String[] COLUMNS = {
        Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE,
        Document.COLUMN_SIZE, Document.COLUMN_LAST_MODIFIED, Document.COLUMN_FLAGS
    };

    private final Handler main = new Handler(Looper.getMainLooper());

    // ── for the rest of the app ──────────────────────────────────────

    /** KohakuTerrarium runs on this phone: its folder is there from now on. */
    static void begin(Context context) {
        new File(phone(context), "work").mkdirs();
        context.getContentResolver().notifyChange(
            DocumentsContract.buildRootsUri(authority(context)), null
        );
    }

    /** Whether there is a folder to show; an app that is only the screen of a computer has none. */
    static boolean areThere(Context context) {
        return new File(phone(context), "work").isDirectory();
    }

    /** Whether the file or folder at ``path`` is one that other apps can be given. */
    static boolean have(Context context, String path) {
        return new File(path).exists() && shown(context).idOf(new File(path)) != null;
    }

    /** Open the folder at ``path``, or the one a file lies in, in the Files app; false when no app does. */
    static boolean show(Activity activity, String path) {
        Shown shown = shown(activity);
        String id = path.isEmpty() ? Shown.TOP : shown.idOf(new File(path));
        if (id == null) return false;
        if (!path.isEmpty() && !new File(path).isDirectory()) id = shown.above(id);
        String authority = authority(activity);
        return open(activity, DocumentsContract.buildDocumentUri(authority, id), Document.MIME_TYPE_DIR)
            || open(activity, DocumentsContract.buildRootUri(authority, ROOT), Root.MIME_TYPE_ITEM);
    }

    private static boolean open(Activity activity, Uri what, String type) {
        try {
            activity.startActivity(new Intent(Intent.ACTION_VIEW)
                .setDataAndType(what, type)
                // Else a Files app that had this folder before shows where it was left.
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK
                    | Intent.FLAG_GRANT_READ_URI_PERMISSION
                    | Intent.FLAG_GRANT_WRITE_URI_PERMISSION));
            return true;
        } catch (ActivityNotFoundException | SecurityException e) {
            Log.i(TAG, "no app opens " + type, e);
            return false;
        }
    }

    private static File phone(Context context) {
        return new File(context.getFilesDir(), ".kohakuterrarium");
    }

    private static Shown shown(Context context) {
        return new Shown(phone(context), Member.folder(context));
    }

    private static String authority(Context context) {
        return context.getPackageName() + ".folders";
    }

    // ── what is there ────────────────────────────────────────────────

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public Cursor queryRoots(String[] columns) {
        Context context = getContext();
        MatrixCursor found = new MatrixCursor(columns == null ? ROOT_COLUMNS : columns);
        found.setNotificationUri(
            context.getContentResolver(), DocumentsContract.buildRootsUri(authority(context))
        );
        if (!areThere(context)) return found;
        found.newRow()
            .add(Root.COLUMN_ROOT_ID, ROOT)
            .add(Root.COLUMN_DOCUMENT_ID, Shown.TOP)
            .add(Root.COLUMN_TITLE, appName(context))
            .add(Root.COLUMN_SUMMARY, Words.of(context, "folders_about"))
            .add(Root.COLUMN_ICON, Words.id(context, "mipmap", "ic_launcher"))
            .add(Root.COLUMN_FLAGS, Root.FLAG_LOCAL_ONLY | Root.FLAG_SUPPORTS_CREATE
                | Root.FLAG_SUPPORTS_IS_CHILD)
            .add(Root.COLUMN_AVAILABLE_BYTES, phone(context).getUsableSpace());
        return found;
    }

    @Override
    public Cursor queryDocument(String id, String[] columns) throws FileNotFoundException {
        MatrixCursor found = new MatrixCursor(columns == null ? COLUMNS : columns);
        add(found, id);
        return found;
    }

    @Override
    public Cursor queryChildDocuments(String id, String[] columns, String order)
        throws FileNotFoundException {
        Shown shown = shown(getContext());
        Listing found = new Listing(columns == null ? COLUMNS : columns);
        for (String one : shown.inside(id)) {
            try {
                add(found, one);
            } catch (FileNotFoundException e) {
                Log.i(TAG, "gone while it was listed", e);
            }
        }
        found.follow(id, shown.file(id));
        return found;
    }

    @Override
    public boolean isChildDocument(String above, String id) {
        return shown(getContext()).isBelow(above, id);
    }

    /** The folders on the way to ``id``; without it the Files app opens at a place of its own. */
    @Override
    public Path findDocumentPath(String from, String id) throws FileNotFoundException {
        Shown shown = shown(getContext());
        shown.file(id);
        LinkedList<String> way = new LinkedList<>();
        way.add(id);
        while (!way.getFirst().equals(from) && !Shown.TOP.equals(way.getFirst())) {
            way.addFirst(shown.above(way.getFirst()));
        }
        if (from != null && !from.equals(way.getFirst())) throw new FileNotFoundException(id);
        return new Path(from == null ? ROOT : null, way);
    }

    @Override
    public String getDocumentType(String id) throws FileNotFoundException {
        return typeOf(shown(getContext()).file(id));
    }

    private void add(MatrixCursor found, String id) throws FileNotFoundException {
        Shown shown = shown(getContext());
        File file = shown.file(id);
        if (file != null && !file.exists()) throw new FileNotFoundException(id);
        String type = typeOf(file);
        boolean folder = Document.MIME_TYPE_DIR.equals(type);
        int flags = shown.isBase(id)
            ? 0 : Document.FLAG_SUPPORTS_DELETE | Document.FLAG_SUPPORTS_RENAME;
        if (folder && file != null) flags |= Document.FLAG_DIR_SUPPORTS_CREATE;
        if (!folder && file.canWrite()) flags |= Document.FLAG_SUPPORTS_WRITE;
        if (type.startsWith("image/")) flags |= Document.FLAG_SUPPORTS_THUMBNAIL;
        found.newRow()
            .add(Document.COLUMN_DOCUMENT_ID, id)
            .add(Document.COLUMN_DISPLAY_NAME, nameOf(shown, id, file))
            .add(Document.COLUMN_MIME_TYPE, type)
            .add(Document.COLUMN_SIZE, folder ? null : file.length())
            .add(Document.COLUMN_LAST_MODIFIED, file == null ? null : file.lastModified())
            .add(Document.COLUMN_FLAGS, flags);
    }

    private String nameOf(Shown shown, String id, File file) {
        Context context = getContext();
        if (Shown.TOP.equals(id)) return appName(context);
        if (!shown.isBase(id)) return file.getName();
        if (Shown.GEMS.equals(id)) return Words.of(context, "folders_gems");
        if (id.startsWith("project")) return Words.of(context, "folders_own");
        if (id.startsWith("buds")) return Words.of(context, "folders_buds");
        if (id.startsWith("member")) return Words.of(context, "folders_member");
        String gem = gemName(shown.gemOf(id));
        return id.endsWith("/changes") ? Words.of(context, "folders_ideas", gem) : gem;
    }

    private static String gemName(File gem) {
        try {
            byte[] said = Files.readAllBytes(new File(gem, "gem.json").toPath());
            String name = new JSONObject(new String(said, StandardCharsets.UTF_8)).optString("name");
            return name.isEmpty() ? gem.getName() : name;
        } catch (IOException | JSONException e) {
            return gem.getName();
        }
    }

    private static String appName(Context context) {
        return context.getApplicationInfo().loadLabel(context.getPackageManager()).toString();
    }

    private static String typeOf(File file) {
        if (file == null || file.isDirectory()) return Document.MIME_TYPE_DIR;
        String name = file.getName();
        String ending = name.substring(name.lastIndexOf('.') + 1).toLowerCase();
        String known = CODE.contains(ending)
            ? null : MimeTypeMap.getSingleton().getMimeTypeFromExtension(ending);
        if (known != null) return known;
        return isText(file) ? CODE_TYPE : UNKNOWN_TYPE;
    }

    private static boolean isText(File file) {
        if (!file.isFile()) return false;
        byte[] first = new byte[LOOK_BYTES];
        try (InputStream in = new FileInputStream(file)) {
            int count = in.read(first);
            for (int at = 0; at < count; at++) if (first[at] == 0) return false;
            return true;
        } catch (IOException e) {
            return false;
        }
    }

    // ── what another app does with it ────────────────────────────────

    @Override
    public ParcelFileDescriptor openDocument(String id, String mode, CancellationSignal stop)
        throws FileNotFoundException {
        Shown shown = shown(getContext());
        File file = shown.file(id);
        if (file == null || file.isDirectory()) throw new FileNotFoundException(id);
        int how = ParcelFileDescriptor.parseMode(mode);
        if (how == ParcelFileDescriptor.MODE_READ_ONLY) return ParcelFileDescriptor.open(file, how);
        try {
            return ParcelFileDescriptor.open(file, how, main, (wrong) -> changed(shown.above(id)));
        } catch (IOException e) {
            throw refused(e);
        }
    }

    @Override
    public AssetFileDescriptor openDocumentThumbnail(String id, Point size, CancellationSignal stop)
        throws FileNotFoundException {
        ParcelFileDescriptor file = openDocument(id, "r", stop);
        return new AssetFileDescriptor(file, 0, AssetFileDescriptor.UNKNOWN_LENGTH);
    }

    @Override
    public String createDocument(String at, String type, String name) throws FileNotFoundException {
        boolean folder = Document.MIME_TYPE_DIR.equals(type);
        String ending = MimeTypeMap.getSingleton().getExtensionFromMimeType(type);
        boolean lacks = !folder && ending != null && !UNKNOWN_TYPE.equals(type)
            && name.indexOf('.') < 0;
        try {
            String made = shown(getContext()).make(at, lacks ? name + "." + ending : name, folder);
            changed(at);
            return made;
        } catch (IOException e) {
            throw refused(e);
        }
    }

    @Override
    public String renameDocument(String id, String name) throws FileNotFoundException {
        Shown shown = shown(getContext());
        try {
            String now = shown.rename(id, name);
            if (now.equals(id)) return null;
            changed(shown.above(id));
            return now;
        } catch (IOException e) {
            throw refused(e);
        }
    }

    @Override
    public void deleteDocument(String id) throws FileNotFoundException {
        Shown shown = shown(getContext());
        try {
            shown.delete(id);
        } catch (IOException e) {
            throw refused(e);
        } finally {
            changed(shown.above(id));
        }
        revokeDocumentPermission(id);
    }

    private static FileNotFoundException refused(IOException why) {
        Log.i(TAG, "not done", why);
        if (why instanceof FileNotFoundException) return (FileNotFoundException) why;
        FileNotFoundException said = new FileNotFoundException(why.toString());
        said.initCause(why);
        return said;
    }

    private Uri listOf(String id) {
        return DocumentsContract.buildChildDocumentsUri(authority(getContext()), id);
    }

    private void changed(String id) {
        getContext().getContentResolver().notifyChange(listOf(id), null);
    }

    /** What a folder holds; who shows it hears when a creature changes something there. */
    private final class Listing extends MatrixCursor {
        private FileObserver watch;

        Listing(String[] columns) {
            super(columns);
        }

        @SuppressWarnings("deprecation")
        void follow(String id, File folder) {
            ContentResolver files = getContext().getContentResolver();
            setNotificationUri(files, listOf(id));
            if (folder == null) return;
            AtomicBoolean waits = new AtomicBoolean();
            int what = FileObserver.CREATE | FileObserver.DELETE | FileObserver.MOVED_FROM
                | FileObserver.MOVED_TO | FileObserver.CLOSE_WRITE;
            watch = new FileObserver(folder.getPath(), what) {
                @Override
                public void onEvent(int event, String name) {
                    // Many files at once are told once.
                    if (waits.getAndSet(true)) return;
                    main.postDelayed(() -> {
                        waits.set(false);
                        changed(id);
                    }, CALM_MS);
                }
            };
            watch.startWatching();
        }

        @Override
        public void close() {
            super.close();
            if (watch != null) watch.stopWatching();
        }
    }
}
