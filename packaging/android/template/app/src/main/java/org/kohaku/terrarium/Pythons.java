/*
 * KohakuTerrarium Android — starts the Python of a process of this app.
 *
 * The first start after an update unpacks files that all processes use, so
 * only one of them does it at a time.
 */
package org.kohaku.terrarium;

import android.app.Application;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.channels.FileLock;

final class Pythons {
    private Pythons() {}

    /** The Python of this process, with ``variables`` in its environment. */
    static Python begin(Application app, String[][] variables) throws IOException {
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
