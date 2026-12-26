/*
 * KohakuTerrarium Android — goes on after the phone was restarted or the app updated.
 */
package org.kohaku.terrarium;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class BeginAgain extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        Member.resume(context);
        ChargeJob.watch(context);
        Whereabouts.watch(context);
    }
}
