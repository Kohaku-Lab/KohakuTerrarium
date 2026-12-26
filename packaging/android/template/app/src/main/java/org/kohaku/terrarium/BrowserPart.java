/*
 * KohakuTerrarium Android — the part of Android that shows the page.
 *
 * It is an app of its own, "Android System WebView" or Chrome, and only its
 * updates bring it up to date, whatever the Android of the phone is.  The page
 * of KohakuTerrarium, of this phone or of a computer, needs one that is new enough.
 */
package org.kohaku.terrarium;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.util.Log;
import android.webkit.WebView;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class BrowserPart {
    private static final String TAG = "KtBrowserPart";
    // Before it a conversation does not open; found as in device-checks.md, 0d.
    private static final int OLDEST = 97;
    // Every maker numbers the package as it likes; this is the number of Chromium.
    private static final Pattern CHROMIUM = Pattern.compile("Chrome/(\\d{1,6})");
    private static final String USUAL = "com.google.android.webview";
    private static final String[] STORES = {
        "market://details?id=", "https://play.google.com/store/apps/details?id=",
    };

    private BrowserPart() {}

    static boolean isTooOld(WebView view) {
        Matcher number = CHROMIUM.matcher(view.getSettings().getUserAgentString());
        return number.find() && Integer.parseInt(number.group(1)) < OLDEST;
    }

    /** Its name as the phone and the store show it. */
    static String name(Context context) {
        PackageInfo part = WebView.getCurrentWebViewPackage();
        return part == null || part.applicationInfo == null
            ? "Android System WebView"
            : part.applicationInfo.loadLabel(context.getPackageManager()).toString();
    }

    /** Its page in the store of the phone, or on the web where there is no store. */
    static void openStore(Activity activity) {
        PackageInfo part = WebView.getCurrentWebViewPackage();
        for (String store : STORES) {
            Uri page = Uri.parse(store + (part == null ? USUAL : part.packageName));
            try {
                activity.startActivity(new Intent(Intent.ACTION_VIEW, page));
                return;
            } catch (ActivityNotFoundException e) {
                Log.w(TAG, "no app opens " + page);
            }
        }
    }
}
