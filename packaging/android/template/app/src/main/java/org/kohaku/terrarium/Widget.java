/*
 * KohakuTerrarium Android — the widget: who waits for the user, else what goes on.
 */
package org.kohaku.terrarium;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffXfermode;
import android.view.View;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONObject;

public class Widget extends AppWidgetProvider {
    @Override
    public void onUpdate(Context context, AppWidgetManager manager, int[] ids) {
        draw(context, Kt.inUse(context));
        Glance.renew(context);
    }

    private static ComponentName me(Context context) {
        return new ComponentName(context, Widget.class);
    }

    static boolean isShown(Context context) {
        return AppWidgetManager.getInstance(context).getAppWidgetIds(me(context)).length > 0;
    }

    /** Put it on the home screen; Android asks the user. */
    static boolean pin(Context context) {
        AppWidgetManager manager = AppWidgetManager.getInstance(context);
        return manager.isRequestPinAppWidgetSupported()
            && manager.requestPinAppWidget(me(context), null, null);
    }

    static void draw(Context context, String kt) {
        JSONObject told = Glance.last(context, kt);
        JSONObject first = null;
        String kind = "";
        for (String one : new String[] {"waits", "works", "told"}) {
            JSONArray rows = told.optJSONArray(one);
            if (rows == null || rows.length() == 0) continue;
            first = rows.optJSONObject(0);
            kind = one;
            break;
        }
        int count = told.optInt("count");
        String title;
        String line = "";
        String place = "";
        if (first == null) {
            title = Words.of(context, told.length() == 0 ? "glance_none" : "glance_quiet");
        } else {
            String who = first.optString("who");
            title = kind.equals("waits") ? Words.of(context, "glance_waits", who)
                : kind.equals("works") ? Words.of(context, "glance_works", who)
                : Words.of(context, "glance_told", who);
            line = first.optString("text");
            if (line.isEmpty()) line = first.optString("session");
            if (!first.optString("tool").isEmpty()) {
                line = Words.of(context, "glance_tool", first.optString("tool"));
            }
            place = Door.placeOf(first.optJSONArray("place"));
        }
        RemoteViews view = new RemoteViews(
            context.getPackageName(), Words.id(context, "layout", "kt_widget")
        );
        int face = Words.id(context, "id", "face");
        Bitmap picture = first == null
            ? null : People.pictureOf(context, kt, first.optString("who"));
        if (picture != null) view.setImageViewBitmap(face, round(picture));
        else view.setImageViewResource(face, Words.id(context, "drawable", "kt_icon_mark"));
        view.setTextViewText(Words.id(context, "id", "title"), title);
        view.setTextViewText(Words.id(context, "id", "line"), line);
        view.setViewVisibility(
            Words.id(context, "id", "line"), line.isEmpty() ? View.GONE : View.VISIBLE
        );
        int badge = Words.id(context, "id", "count");
        view.setTextViewText(badge, count > 9 ? "9+" : String.valueOf(count));
        view.setViewVisibility(badge, count > 1 ? View.VISIBLE : View.GONE);
        PendingIntent open = Door.pending(context, kt, place, "");
        view.setOnClickPendingIntent(Words.id(context, "id", "widget"), open);
        AppWidgetManager.getInstance(context).updateAppWidget(me(context), view);
    }

    /** The middle of an adaptive picture, as a circle. */
    private static Bitmap round(Bitmap from) {
        int size = from.getWidth();
        int edge = size / 6;
        int side = size - 2 * edge;
        Bitmap made = Bitmap.createBitmap(side, side, Bitmap.Config.ARGB_8888);
        Canvas on = new Canvas(made);
        Paint paint =
            new Paint(Paint.ANTI_ALIAS_FLAG);
        on.drawCircle(side / 2f, side / 2f, side / 2f, paint);
        paint.setXfermode(new PorterDuffXfermode(
            PorterDuff.Mode.SRC_IN
        ));
        on.drawBitmap(from, -edge, -edge, paint);
        return made;
    }
}
