/*
 * KohakuTerrarium Android — the files the user gives to the page.
 *
 * A file field of the page opens the chooser of the phone, or its camera when
 * the field asks for a new photo.  Main thread only.
 */
package org.kohaku.terrarium;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.provider.MediaStore;
import android.util.Log;
import android.webkit.MimeTypeMap;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient.FileChooserParams;

import androidx.core.content.FileProvider;

import java.io.File;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

final class FilePicker {
    private static final String TAG = "KtFilePicker";
    private static final int FILES = 11;
    private static final int PHOTO = 12;
    static final int CAMERA_ASKED = 13;
    // The page has read a photo long before.
    private static final long PHOTO_KEPT_MS = 24 * 60 * 60 * 1000L;

    private final Activity activity;
    private ValueCallback<Uri[]> waiting;
    private String[] types = {};
    private boolean many = false;
    private File photo;

    FilePicker(Activity activity) {
        this.activity = activity;
    }

    /** Let the user choose for a field of the page; ``answer`` gets the files, or null. */
    void ask(ValueCallback<Uri[]> answer, FileChooserParams field) {
        give(null);
        waiting = answer;
        types = typesOf(field.getAcceptTypes());
        many = field.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE;
        boolean pictures = types.length == 1 && types[0].startsWith("image/");
        if (!field.isCaptureEnabled() || !pictures) {
            choose();
        } else if (activity.checkSelfPermission(Manifest.permission.CAMERA)
            == PackageManager.PERMISSION_GRANTED) {
            takePhoto();
        } else {
            activity.requestPermissions(
                new String[] {Manifest.permission.CAMERA}, CAMERA_ASKED
            );
        }
    }

    /** The user let the app have the camera, or not: then a picture that is there already will do. */
    void onCamera(boolean allowed) {
        if (waiting == null) return;
        if (allowed) takePhoto();
        else choose();
    }

    /** What the chooser or the camera came back with; false when it was not asked from here. */
    boolean onResult(int code, int result, Intent data) {
        if (code != FILES && code != PHOTO) return false;
        List<Uri> chosen = new ArrayList<>();
        if (result == Activity.RESULT_OK && code == PHOTO) {
            if (photo != null && photo.length() > 0) chosen.add(addressOf(photo));
        } else if (result == Activity.RESULT_OK && data != null) {
            ClipData clip = data.getClipData();
            for (int at = 0; clip != null && at < clip.getItemCount(); at++) {
                keep(chosen, clip.getItemAt(at).getUri());
            }
            if (chosen.isEmpty()) keep(chosen, data.getData());
        }
        give(chosen.isEmpty() ? null : chosen.toArray(new Uri[0]));
        return true;
    }

    private static void keep(List<Uri> chosen, Uri one) {
        // A path would be read with the rights of this app, its own files too.
        if (one != null && "content".equals(one.getScheme())) chosen.add(one);
    }

    private void give(Uri[] files) {
        ValueCallback<Uri[]> asked = waiting;
        waiting = null;
        if (asked != null) asked.onReceiveValue(files);
    }

    private void choose() {
        Intent ask = new Intent(Intent.ACTION_GET_CONTENT)
            .addCategory(Intent.CATEGORY_OPENABLE)
            .setType(types.length == 1 ? types[0] : "*/*")
            .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, many);
        if (types.length > 1) ask.putExtra(Intent.EXTRA_MIME_TYPES, types);
        try {
            activity.startActivityForResult(ask, FILES);
        } catch (ActivityNotFoundException e) {
            Log.w(TAG, "no app chooses files");
            give(null);
        }
    }

    private void takePhoto() {
        // The one folder that ``res/xml/file_paths.xml`` lets other apps write to.
        File folder = new File(activity.getCacheDir(), "shared");
        folder.mkdirs();
        File[] before = folder.listFiles();
        long old = System.currentTimeMillis() - PHOTO_KEPT_MS;
        for (File one : before == null ? new File[0] : before) {
            if (one.lastModified() < old) one.delete();
        }
        photo = new File(folder, "photo-" + System.currentTimeMillis() + ".jpg");
        Intent ask = new Intent(MediaStore.ACTION_IMAGE_CAPTURE)
            .putExtra(MediaStore.EXTRA_OUTPUT, addressOf(photo));
        try {
            activity.startActivityForResult(ask, PHOTO);
        } catch (ActivityNotFoundException e) {
            choose();
        }
    }

    private Uri addressOf(File file) {
        return FileProvider.getUriForFile(
            activity, activity.getPackageName() + ".fileprovider", file
        );
    }

    /** The types of a field's ``accept``; none when one of its endings is unknown to Android. */
    private static String[] typesOf(String[] accept) {
        Set<String> types = new LinkedHashSet<>();
        for (String entry : accept == null ? new String[0] : accept) {
            for (String part : entry.split(",")) {
                String one = part.trim().toLowerCase();
                if (one.isEmpty()) continue;
                String type = one.startsWith(".")
                    ? MimeTypeMap.getSingleton().getMimeTypeFromExtension(one.substring(1))
                    : one;
                if (type == null) return new String[0];
                types.add(type);
            }
        }
        return types.toArray(new String[0]);
    }
}
