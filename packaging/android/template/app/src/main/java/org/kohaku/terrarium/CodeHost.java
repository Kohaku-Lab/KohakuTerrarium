/*
 * Starts and ends the processes of CodeService for Python
 * (`utils/process/in_app/outside.py`), which decides when.  The KT of the
 * phone and the one that works for a computer are two processes, and each
 * has some of them for itself.
 */
package org.kohaku.terrarium;

import android.app.ActivityManager;
import android.app.ApplicationExitInfo;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.Binder;
import android.os.Build;
import android.os.IBinder;
import android.os.Parcel;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.RemoteException;
import android.os.SystemClock;
import android.util.Log;

import java.io.IOException;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

public final class CodeHost {
    private static final String TAG = "KtCode";
    static final Class<?>[] OF_PHONE = {
        CodeService.A.class, CodeService.B.class, CodeService.C.class, CodeService.D.class,
    };
    static final Class<?>[] OF_MEMBER = {
        CodeService.E.class, CodeService.F.class, CodeService.G.class, CodeService.H.class,
    };
    private static final Set<Bound> bound = new HashSet<>();
    // How long Android may take to write down why a process ended.
    private static final long REASON_WAIT_MS = 1000;
    // How long Android may take to notice that a killed process is gone.
    private static final long END_WAIT_MS = 2000;
    private static volatile Context context;
    private static volatile Class<?>[] services = {};
    private static volatile boolean serving = false;

    private CodeHost() {}

    /** This process serves from now on, and starts ``ours``. */
    static void begin(Context app, Class<?>[] ours) {
        context = app.getApplicationContext();
        services = ours;
        killLeft();
        serving = true;
    }

    /** No process outlives the host. */
    static void endAll() {
        Bound[] left;
        synchronized (bound) {
            serving = false;
            left = bound.toArray(new Bound[0]);
        }
        for (Bound one : left) one.release();
        killLeft();
    }

    /** Whether ``process`` has the name that the manifest gives one of ours. */
    private static boolean isOurs(String process) {
        for (Class<?> one : services) {
            if (process.endsWith(":code_" + one.getSimpleName().toLowerCase(Locale.ROOT))) return true;
        }
        return false;
    }

    /** Android keeps a process that was let go while it started, for later. */
    private static void killLeft() {
        // Ended before it had begun.
        if (context == null) return;
        ActivityManager manager = context.getSystemService(ActivityManager.class);
        List<ActivityManager.RunningAppProcessInfo> ours = manager.getRunningAppProcesses();
        if (ours == null) return;
        for (ActivityManager.RunningAppProcessInfo one : ours) {
            if (isOurs(one.processName)) Process.killProcess(one.pid);
        }
    }

    public static int count() {
        return services.length;
    }

    /**
     * Start process number `place` and give it a copy of `socket`; null when
     * Android does not.  Whether it comes shows at the other end of the socket.
     */
    public static Bound start(int place, int socket) throws IOException {
        Bound one;
        synchronized (bound) {
            if (!serving) return null;
            one = new Bound(ParcelFileDescriptor.fromFd(socket));
            bound.add(one);
        }
        Intent intent = new Intent(context, services[place]);
        boolean comes = context.bindService(
            intent, one, Context.BIND_AUTO_CREATE | Context.BIND_IMPORTANT);
        if (comes) return one;
        one.release();
        return null;
    }

    /** Why a process ended, as "reason status"; empty before Android 11, or when unknown. */
    public static String whyEnded(int pid) throws InterruptedException {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return "";
        ActivityManager manager = context.getSystemService(ActivityManager.class);
        long until = SystemClock.elapsedRealtime() + REASON_WAIT_MS;
        while (true) {
            List<ApplicationExitInfo> found =
                manager.getHistoricalProcessExitReasons(context.getPackageName(), pid, 1);
            // The end is noted first, its reason a moment later.
            if (!found.isEmpty()
                    && found.get(0).getReason() != ApplicationExitInfo.REASON_UNKNOWN) {
                return found.get(0).getReason() + " " + found.get(0).getStatus();
            }
            if (SystemClock.elapsedRealtime() > until) return "";
            Thread.sleep(50);
        }
    }

    /** The hold on one process, which does not outlive it. */
    public static final class Bound implements ServiceConnection {
        private final Binder life = new Binder();
        private ParcelFileDescriptor socket;
        private boolean connected = false;
        private boolean released = false;

        private Bound(ParcelFileDescriptor socket) {
            this.socket = socket;
        }

        @Override
        public synchronized void onServiceConnected(ComponentName name, IBinder door) {
            if (released || socket == null) return;
            connected = true;
            Parcel in = Parcel.obtain();
            try {
                in.writeFileDescriptor(socket.getFileDescriptor());
                in.writeStrongBinder(life);
                door.transact(CodeService.BEGIN, in, null, IBinder.FLAG_ONEWAY);
            } catch (RemoteException e) {
                Log.w(TAG, "the process went at once", e);
            } finally {
                in.recycle();
                closeSocket();
            }
        }

        /**
         * Let go of a process that was killed.  Until Android has seen its end, a
         * new one of the same name would be kept waiting for seconds.
         */
        public synchronized void end() throws InterruptedException {
            long until = SystemClock.elapsedRealtime() + END_WAIT_MS;
            while (connected && !released) {
                long left = until - SystemClock.elapsedRealtime();
                if (left <= 0) break;
                wait(left);
            }
            release();
        }

        /** It crashed or was killed; Android would start it again. */
        @Override
        public void onServiceDisconnected(ComponentName name) {
            release();
        }

        @Override
        public void onBindingDied(ComponentName name) {
            release();
        }

        private synchronized void release() {
            if (released) return;
            released = true;
            notifyAll();
            closeSocket();
            synchronized (bound) {
                bound.remove(this);
            }
            context.unbindService(this);
        }

        private void closeSocket() {
            if (socket == null) return;
            try {
                socket.close();
            } catch (IOException ignored) {
                // It is gone either way.
            }
            socket = null;
        }
    }
}
