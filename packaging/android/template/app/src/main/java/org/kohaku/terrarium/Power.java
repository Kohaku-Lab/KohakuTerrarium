/*
 * KohakuTerrarium Android — whether the phone is plugged in, and when that changes.
 *
 * Android tells it only to a part of the app that runs; ChargeJob is for
 * the time when none does.
 */
package org.kohaku.terrarium;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;

import java.util.function.Consumer;

final class Power {
    private final Context context;
    private final BroadcastReceiver receiver;

    /** Tell ``changed`` on the main thread, until ``end``. */
    Power(Context context, Consumer<Boolean> changed) {
        this.context = context;
        receiver = new BroadcastReceiver() {
            @Override
            public void onReceive(Context ignored, Intent intent) {
                changed.accept(Intent.ACTION_POWER_CONNECTED.equals(intent.getAction()));
            }
        };
        IntentFilter both = new IntentFilter(Intent.ACTION_POWER_CONNECTED);
        both.addAction(Intent.ACTION_POWER_DISCONNECTED);
        context.registerReceiver(receiver, both);
    }

    void end() {
        context.unregisterReceiver(receiver);
    }

    static boolean now(Context context) {
        Intent last = context.registerReceiver(
            null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED)
        );
        return last != null && last.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
    }
}
