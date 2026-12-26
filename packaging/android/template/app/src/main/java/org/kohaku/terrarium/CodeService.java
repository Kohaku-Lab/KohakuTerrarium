/*
 * A process of its own for the code of one call of the `python` tool.
 *
 * Android cannot start the Python of the app as a program, but it can
 * start a service of the app in another process.  Each class below names
 * one such process in the manifest (postcreate.py).  KT itself never runs
 * here: only the interpreter and `utils/process/in_app/inside.py`.
 *
 * The process lives as long as CodeHost is bound to it.  Its main thread
 * stays free for the callbacks of sensors and system services.
 */
package org.kohaku.terrarium;

import android.app.Service;
import android.content.Intent;
import android.os.Binder;
import android.os.IBinder;
import android.os.Parcel;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.RemoteException;
import android.util.Log;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.FileOutputStream;
import java.io.IOException;
import java.io.PrintStream;

public class CodeService extends Service {
    /** The call that brings the socket to the host, and something that dies with it. */
    static final int BEGIN = IBinder.FIRST_CALL_TRANSACTION;
    private static final String TAG = "KtCode";

    public static class A extends CodeService {}
    public static class B extends CodeService {}
    public static class C extends CodeService {}
    public static class D extends CodeService {}
    public static class E extends CodeService {}
    public static class F extends CodeService {}
    public static class G extends CodeService {}
    public static class H extends CodeService {}

    private final Binder door = new Binder() {
        @Override
        protected boolean onTransact(int what, Parcel in, Parcel out, int flags)
                throws RemoteException {
            if (what != BEGIN) return super.onTransact(what, in, out, flags);
            ParcelFileDescriptor socket = in.readFileDescriptor();
            in.readStrongBinder().linkToDeath(CodeService::end, 0);
            begin(socket.detachFd());
            return true;
        }
    };

    @Override
    public IBinder onBind(Intent intent) {
        return door;
    }

    /** The host has no more use for this process, or is gone. */
    @Override
    public boolean onUnbind(Intent intent) {
        end();
        return false;
    }

    /** It was let go before it was used. */
    @Override
    public void onDestroy() {
        end();
    }

    private static void end() {
        Process.killProcess(Process.myPid());
    }

    /** Write `error` where the code writes its own; System.err goes to the log. */
    private static void tell(Throwable error) {
        try (ParcelFileDescriptor out = ParcelFileDescriptor.fromFd(2)) {
            error.printStackTrace(
                new PrintStream(new FileOutputStream(out.getFileDescriptor()), true));
        } catch (IOException e) {
            Log.w(TAG, "the output of the code is closed", e);
        }
    }

    private void begin(int socket) {
        // The handler of Android would tell the user that KT keeps stopping.
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> {
            Log.w(TAG, "the code failed in " + thread.getName(), error);
            tell(error);
            Runtime.getRuntime().halt(1);
        });
        // For Python the thread that starts it is the main one.
        new Thread(() -> {
            if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplication()));
            Python.getInstance()
                .getModule("kohakuterrarium.utils.process.in_app.inside")
                .callAttr("main", socket);
        }, "python").start();
    }
}
