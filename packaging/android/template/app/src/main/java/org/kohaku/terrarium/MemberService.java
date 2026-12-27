/*
 * KohakuTerrarium Android — runs this phone as a machine of a computer.
 *
 * It has a process of its own (``:member`` in the manifest), for a machine
 * takes its keys and settings from its computer and the KohakuTerrarium of
 * the phone has others.  It goes on when the app is swiped away; the switch
 * of the page and the button of its notification end it.
 */
package org.kohaku.terrarium;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.net.Uri;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.Process;
import android.util.Log;

import com.chaquo.python.Python;

import org.json.JSONObject;

import java.io.File;

public class MemberService extends Service {
    static final String OFF = "off";
    private static final String TAG = "KtMemberService";
    private static final String CHANNEL_ID = "kt_member";
    private static final int NOTIFICATION_ID = 2;
    // The system may take the process right after onDestroy.
    private static final long SAVE_MS = 4000;

    private final Handler main = new Handler(Looper.getMainLooper());
    private Power power;
    private PowerManager.WakeLock awake;
    private Thread python;
    // What the Python that runs was started with.
    private String runsFor = "";

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        NotificationChannel channel = new NotificationChannel(
            CHANNEL_ID, Words.of(this, "member_kind"), NotificationManager.IMPORTANCE_LOW
        );
        channel.setDescription(Words.of(this, "note_kind_about"));
        getSystemService(NotificationManager.class).createNotificationChannel(channel);
        awake = getSystemService(PowerManager.class)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "kohakuterrarium:member");
        power = new Power(this, (plugged) -> {
            stayAwake(plugged);
            Happenings.sayPower(this, plugged);
        });
        stayAwake(Power.now(this));
    }

    /** On the battery the phone sleeps, and the computer shows it as away meanwhile. */
    private void stayAwake(boolean plugged) {
        if (plugged && !awake.isHeld()) awake.acquire();
        else if (!plugged && awake.isHeld()) awake.release();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && OFF.equals(intent.getAction())) Member.end(this);
        JSONObject wish = Member.wish(this);
        startForeground(NOTIFICATION_ID, notification(wish));
        if (python == null) {
            begin(wish);
        } else if (wish == null || !wish.toString().equals(runsFor)) {
            Member.stopPython(this);
        }
        return START_STICKY;
    }

    private void begin(JSONObject wish) {
        if (wish == null) {
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
            return;
        }
        runsFor = wish.toString();
        startForeground(NOTIFICATION_ID, notification(wish));
        python = new Thread(() -> {
            run(wish);
            main.post(this::over);
        }, "kt-member");
        python.start();
    }

    private void run(JSONObject wish) {
        Member.marker(this).delete();
        // Switched off since: the marker that was just removed said so.
        if (Member.wish(this) == null) return;
        File phone = new File(getFilesDir(), ".kohakuterrarium");
        Folders.begin(this);
        String libraries = getApplicationInfo().nativeLibraryDir;
        boolean brings = new File(libraries, "libbusybox.so").isFile();
        String[][] variables = {
            {"KT_PROFILE", "mobile"},
            {"KT_CONFIG_DIR", Member.folder(this).getAbsolutePath()},
            {"KT_PHONE_CONFIG_DIR", phone.getAbsolutePath()},
            {"KT_SANDBOX_BIN_DIR", brings ? libraries : new File(phone, "bin").getPath()},
            {"KT_NATIVE_LIB_DIR", libraries},
            {"KT_HOST_URL", wish.optString("host")},
            {"KT_HOST_TOKEN", wish.optString("token")},
            {"KT_CLIENT_NAME", wish.optString("name")},
            {"KT_MEMBER_SINCE", String.valueOf(wish.optDouble("since", 0))},
        };
        try {
            Python py = Pythons.begin(getApplication(), variables);
            CodeHost.begin(this, CodeHost.OF_MEMBER);
            py.getModule("kohakuterrarium.cli.worker.phone").callAttr("main");
        } catch (Throwable t) {
            Log.e(TAG, "the member crashed", t);
            Member.failed(this, String.valueOf(t.getMessage()));
        } finally {
            CodeHost.endAll();
        }
    }

    /** Python has returned: it was switched off, is for another computer now, or failed. */
    private void over() {
        python = null;
        JSONObject wish = Member.wish(this);
        begin(wish != null && wish.toString().equals(runsFor) ? null : wish);
    }

    @Override
    public void onDestroy() {
        main.removeCallbacksAndMessages(null);
        power.end();
        stayAwake(false);
        if (python != null) {
            Member.stopPython(this);
            try {
                python.join(SAVE_MS);
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
        }
        super.onDestroy();
        // Nothing else is in this process, and Python would keep its memory.
        Process.killProcess(Process.myPid());
    }

    private Notification notification(JSONObject wish) {
        String kt = wish == null ? "" : wish.optString("kt");
        String called = wish == null ? "" : wish.optString("called");
        String host = Uri.parse(kt).getHost();
        String computer = !called.isEmpty() ? called : host == null ? kt : host;
        PendingIntent off = PendingIntent.getService(
            this, 0, new Intent(this, MemberService.class).setAction(OFF),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT
        );
        return new Notification.Builder(this, CHANNEL_ID)
            .setContentTitle(Words.of(this, "member_of", computer))
            .setSmallIcon(Words.id(this, "drawable", "kt_notice"))
            .setContentIntent(Door.pending(this, kt, "", ""))
            .addAction(new Notification.Action.Builder(
                null, Words.of(this, "member_off"), off).build())
            .setOngoing(true)
            .build();
    }
}
