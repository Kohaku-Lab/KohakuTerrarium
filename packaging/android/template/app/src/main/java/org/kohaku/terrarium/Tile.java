/*
 * KohakuTerrarium Android — the tile among the quick settings: write to KohakuTerrarium.
 */
package org.kohaku.terrarium;

import android.app.PendingIntent;
import android.app.StatusBarManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Icon;
import android.os.Build;
import android.service.quicksettings.TileService;

public class Tile extends TileService {
    @Override
    public void onStartListening() {
        android.service.quicksettings.Tile tile = getQsTile();
        if (tile == null) return;
        tile.setLabel(Words.of(this, "tile"));
        tile.setState(android.service.quicksettings.Tile.STATE_INACTIVE);
        tile.updateTile();
    }

    @Override
    public void onClick() {
        if (isLocked()) unlockAndRun(this::open);
        else open();
    }

    @SuppressWarnings("deprecation")
    private void open() {
        Intent write = Door.to(this, "", "", "", Door.WRITE);
        if (Build.VERSION.SDK_INT >= 34) {
            startActivityAndCollapse(PendingIntent.getActivity(
                this, 0, write, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT
            ));
        } else {
            startActivityAndCollapse(write);
        }
    }

    /** Offer it to the user, who needs not look for it; since Android 13. */
    static boolean offer(Context context) {
        if (Build.VERSION.SDK_INT < 33) return false;
        context.getSystemService(StatusBarManager.class).requestAddTileService(
            new ComponentName(context, Tile.class),
            Words.of(context, "tile"),
            Icon.createWithResource(context, Words.id(context, "drawable", "kt_notice")),
            context.getMainExecutor(),
            (done) -> {}
        );
        return true;
    }
}
