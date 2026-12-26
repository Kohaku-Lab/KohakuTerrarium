/*
 * KohakuTerrarium Android — starts the Python of a process of this app.
 *
 * The first start after an update unpacks files that all processes use, so
 * only one of them does it at a time.
 */
package org.kohaku.terrarium;

import android.app.Application;
import android.content.Context;
import android.os.Build;
import android.system.Os;
import android.system.OsConstants;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.channels.FileLock;

final class Pythons {
    private Pythons() {}

    /**
     * What the user reads on a phone where Python cannot run; empty elsewhere.
     *
     * Some libraries are laid out for memory pages of 4 KB.  With larger ones Android 15
     * ends the app while it loads them; from Android 16 on the manifest asks for the
     * mode that runs them (pageSizeCompat).
     */
    static String refusal(Context context) {
        boolean small = Os.sysconf(OsConstants._SC_PAGESIZE) <= 4096;
        return small || Build.VERSION.SDK_INT >= 36 ? "" : Words.of(context, "host_pages");
    }

    /** The Python of this process, with ``variables`` in its environment. */
    static Python begin(Application app, String[][] variables) throws IOException {
        String refusal = refusal(app);
        if (!refusal.isEmpty()) throw new IOException(refusal);
        if (!Python.isStarted()) {
            File file = new File(app.getFilesDir(), "python.lock");
            try (RandomAccessFile open = new RandomAccessFile(file, "rw");
                 FileLock ignored = open.getChannel().lock()) {
                Python.start(new AndroidPlatform(app));
            }
        }
        Python py = Python.getInstance();
        // Set in Python: where the ARM code of the app is translated
        // (emulators, Chromebooks), it does not see Os.setenv.
        PyObject environ = py.getModule("os").get("environ");
        for (String[] pair : variables) {
            environ.callAttr("__setitem__", pair[0], pair[1]);
        }
        return py;
    }
}
