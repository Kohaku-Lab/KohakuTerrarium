/*
 * KohakuTerrarium Android — the ground under the page.
 *
 * The bars of the system, and the app itself while it has no page, have the
 * colour of the page's own bar.  The page tells it whenever its theme changes;
 * until it has, the app takes the one of the last start, or that of
 * ``colors.xml`` of the app when the phone has changed between
 * light and dark since.
 */
package org.kohaku.terrarium;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Color;
import android.os.Build;
import android.view.View;
import android.view.Window;
import android.widget.Button;
import android.widget.TextView;

import androidx.core.view.WindowInsetsControllerCompat;

final class Look {
    private static final String FILE = "look";
    private static final int INK_ON_LIGHT = 0xFF24211D;
    private static final int INK_ON_DARK = 0xFFF3EFE9;

    private final Activity activity;
    private final SharedPreferences kept;
    private final View root;
    private final TextView status;
    private final Button button;
    // What the page on the screen said; null before it.
    private Integer said = null;
    private boolean night;

    Look(Activity activity, View root, TextView status, Button button) {
        this.activity = activity;
        this.root = root;
        this.status = status;
        this.button = button;
        kept = activity.getSharedPreferences(FILE, Context.MODE_PRIVATE);
        night = isNight();
        paint();
    }

    int ground() {
        if (said != null) return said;
        int own = activity.getColor(Words.id(activity, "color", "kohaku_ground"));
        return kept.getBoolean("night", !night) == night ? kept.getInt("ground", own) : own;
    }

    /** The page has the ground ``colour``, written as in CSS: ``#rrggbb``. */
    void setGround(String colour) {
        try {
            said = Color.parseColor(colour) | 0xFF000000;
        } catch (IllegalArgumentException | NullPointerException e) {
            return;
        }
        kept.edit().putInt("ground", said).putBoolean("night", night).apply();
        paint();
    }

    /** The phone may have changed between light and dark; what the page asks for its theme "System" follows. */
    void followPhone() {
        if (night == isNight()) return;
        night = !night;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) activity.getTheme().rebase();
        paint();
    }

    private boolean isNight() {
        int mode = activity.getResources().getConfiguration().uiMode;
        return (mode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
    }

    private void paint() {
        int ground = ground();
        boolean light = Color.luminance(ground) > 0.5f;
        int ink = light ? INK_ON_LIGHT : INK_ON_DARK;
        root.setBackgroundColor(ground);
        status.setTextColor(ink);
        button.setTextColor(ink);
        button.setBackgroundTintList(ColorStateList.valueOf((ink & 0xFFFFFF) | 0x26000000));
        Window window = activity.getWindow();
        window.setStatusBarColor(ground);
        window.setNavigationBarColor(ground);
        WindowInsetsControllerCompat bars =
            new WindowInsetsControllerCompat(window, window.getDecorView());
        bars.setAppearanceLightStatusBars(light);
        bars.setAppearanceLightNavigationBars(light);
    }
}
