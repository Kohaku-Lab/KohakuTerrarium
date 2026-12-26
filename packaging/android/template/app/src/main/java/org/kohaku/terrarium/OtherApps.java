/*
 * KohakuTerrarium Android — opens a page of another app for the code of a creature,
 * such as the one that sets an alarm in the clock.
 *
 * Android lets an app do so only while it is on the screen, and drops the
 * request without a word otherwise.
 */
package org.kohaku.terrarium;

import android.content.Context;
import android.content.Intent;
import android.os.Build;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

public final class OtherApps {
    private OtherApps() {}

    /** ``yes`` when the other app was given it, ``not now`` while KT is not on the screen. */
    public static String open(Intent intent) {
        Context context = ((AndroidPlatform) Python.getPlatform()).getApplication();
        // Until Android 9 an app may do it from the background too.
        if (Build.VERSION.SDK_INT >= 29 && !Permits.isInFront(context)) return Permits.NOT_NOW;
        context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        return Permits.YES;
    }
}
