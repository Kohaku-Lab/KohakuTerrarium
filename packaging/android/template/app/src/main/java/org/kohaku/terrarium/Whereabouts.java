/*
 * KohakuTerrarium Android — the places the user named, and that the phone arrives there or leaves.
 *
 * Android watches them, with Google's services or without, some minutes late;
 * the position stays on the phone and only the name of a place is told.
 */
package org.kohaku.terrarium;

import android.annotation.SuppressLint;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Looper;
import android.provider.Settings;
import android.util.Log;

import com.google.android.gms.common.ConnectionResult;
import com.google.android.gms.common.GoogleApiAvailabilityLight;
import com.google.android.gms.location.Geofence;
import com.google.android.gms.location.GeofencingClient;
import com.google.android.gms.location.GeofencingEvent;
import com.google.android.gms.location.GeofencingRequest;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.tasks.Task;
import com.google.android.gms.tasks.Tasks;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.Consumer;

public class Whereabouts extends BroadcastReceiver {
    private static final String TAG = "KtWhereabouts";
    private static final String FILE = "whereabouts";
    private static final String PLACES = "places";
    // Since which start of the phone and with which app Android watches them.
    private static final String WATCHED = "watched";
    private static final String SCHEME = "ktplace";
    private static final int NAME_MAX = 100;
    // Below this Android mistakes a walk around the house for one away from it.
    private static final int LEAST_METERS = 100;
    private static final int LATE_MS = 60_000;
    private static final int SURE_METERS = 40;
    private static final int LOOK_SECONDS = 20;
    private static final int TAKE_SECONDS = 20;

    // ── what the page sees ───────────────────────────────────────────

    /** ``{places: [{name, meters}], trouble}``. */
    static JSONObject told(Context context) throws JSONException {
        JSONArray shown = new JSONArray();
        JSONArray all = all(context);
        for (int at = 0; at < all.length(); at++) {
            JSONObject one = all.getJSONObject(at);
            shown.put(new JSONObject()
                .put("name", one.getString("name")).put("meters", one.getInt("meters")));
        }
        String trouble = trouble(context);
        if (trouble.isEmpty() && all.length() > 0 && !isWatched(context, all)) trouble = "failed";
        return new JSONObject().put("places", shown).put("trouble", trouble);
    }

    /** Why nothing can be noticed: ``no``, ``rough``, ``always``, ``off``, or empty. */
    private static String trouble(Context context) {
        if (!Permits.has(context, Permits.LOCATION)) return "no";
        if (!Permits.has(context, Permits.EXACTLY)) return "rough";
        if (!Permits.has(context, Permits.ALWAYS)) return "always";
        return providers(context).isEmpty() ? "off" : "";
    }

    /** Name the place where the phone is now; ``became`` hears ``kept`` or what was wrong. */
    static void add(Context context, String name, int meters, Consumer<String> became) {
        new Thread(() -> {
            String word;
            try {
                word = add(context, name, Math.max(meters, LEAST_METERS));
            } catch (InterruptedException | ExecutionException | TimeoutException
                     | JSONException | RuntimeException e) {
                Log.w(TAG, "a place is not watched", e);
                word = "failed";
            }
            became.accept(word);
        }, "kt-place").start();
    }

    private static String add(Context context, String given, int meters)
        throws InterruptedException, ExecutionException, TimeoutException, JSONException {
        String name = given.replace('"', ' ').trim().replaceAll("\\s+", " ");
        if (name.isEmpty()) return "failed";
        if (name.length() > NAME_MAX) name = name.substring(0, NAME_MAX);
        for (String what : new String[] {Permits.EXACTLY, Permits.ALWAYS}) {
            if (!Permits.has(context, what)) Permits.ask(context, what);
            // Without the first the second leads the user to a page that is of no use.
            if (!Permits.has(context, what)) return trouble(context);
        }
        String trouble = trouble(context);
        if (!trouble.isEmpty()) return trouble;
        Location here = here(context);
        if (here == null || here.getAccuracy() > meters / 2f) return "lost";
        synchronized (Whereabouts.class) {
            JSONArray all = without(all(context), name);
            all.put(new JSONObject()
                .put("name", name).put("meters", meters).put("inside", true)
                .put("lat", here.getLatitude()).put("lon", here.getLongitude()));
            keep(context, all);
        }
        Tasks.await(begin(context), TAKE_SECONDS, TimeUnit.SECONDS);
        return "kept";
    }

    static synchronized void drop(Context context, String name) throws JSONException {
        keep(context, without(all(context), name));
        if (hasGoogle(context)) {
            google(context).removeGeofences(List.of(name));
        }
        manager(context).removeProximityAlert(notice(context, name));
    }

    // ── what Android watches ─────────────────────────────────────────

    /** Have Android watch them, if it does not; the phone or the app may have begun anew. */
    static synchronized void watch(Context context) {
        JSONArray all = all(context);
        if (all.length() == 0) return;
        if (!trouble(context).isEmpty()) {
            // Android drops them with the permission; they are watched again once it is back.
            forget(context);
            return;
        }
        try {
            if (!isWatched(context, all)) begin(context);
        } catch (JSONException e) {
            Log.e(TAG, "the places cannot be read", e);
        }
    }

    /** Give them to Android; the task fails when it does not take them. */
    @SuppressLint("MissingPermission")
    private static synchronized Task<Void> begin(Context context) {
        JSONArray all = all(context);
        // Whether it stands where it stood is told at once; ``moved`` compares.
        kept(context).edit().putString(WATCHED, since(context)).apply();
        Task<Void> taken;
        try {
            if (hasGoogle(context)) {
                GeofencingRequest asked = new GeofencingRequest.Builder()
                    .setInitialTrigger(GeofencingRequest.INITIAL_TRIGGER_ENTER
                        | GeofencingRequest.INITIAL_TRIGGER_EXIT)
                    .addGeofences(fences(all))
                    .build();
                taken = google(context).addGeofences(asked, notice(context, ""));
            } else {
                for (int at = 0; at < all.length(); at++) {
                    JSONObject one = all.getJSONObject(at);
                    PendingIntent notice = notice(context, one.getString("name"));
                    // One at another spot would stand beside the new one.
                    manager(context).removeProximityAlert(notice);
                    manager(context).addProximityAlert(
                        one.getDouble("lat"), one.getDouble("lon"), one.getInt("meters"), -1, notice
                    );
                }
                taken = Tasks.forResult(null);
            }
        } catch (JSONException | RuntimeException e) {
            taken = Tasks.forException(e);
        }
        return taken.addOnFailureListener((e) -> {
            Log.w(TAG, "the places are not watched", e);
            forget(context);
        });
    }

    private static List<Geofence> fences(JSONArray all) throws JSONException {
        List<Geofence> fences = new ArrayList<>();
        for (int at = 0; at < all.length(); at++) {
            JSONObject one = all.getJSONObject(at);
            fences.add(new Geofence.Builder()
                .setRequestId(one.getString("name"))
                .setCircularRegion(one.getDouble("lat"), one.getDouble("lon"), one.getInt("meters"))
                .setTransitionTypes(
                    Geofence.GEOFENCE_TRANSITION_ENTER | Geofence.GEOFENCE_TRANSITION_EXIT)
                .setExpirationDuration(Geofence.NEVER_EXPIRE)
                .setNotificationResponsiveness(LATE_MS)
                .build());
        }
        return fences;
    }

    /** Whether Android has all of them; it drops them when the user stops the app by force. */
    private static boolean isWatched(Context context, JSONArray all) throws JSONException {
        if (!since(context).equals(kept(context).getString(WATCHED, ""))) return false;
        if (hasGoogle(context)) return hasNotice(context, "");
        for (int at = 0; at < all.length(); at++) {
            if (!hasNotice(context, all.getJSONObject(at).getString("name"))) return false;
        }
        return true;
    }

    /** The next look has Android watch them anew. */
    private static void forget(Context context) {
        kept(context).edit().remove(WATCHED).apply();
    }

    private static String since(Context context) {
        String by = hasGoogle(context) ? "google " : "android ";
        int starts = Settings.Global.getInt(
            context.getContentResolver(), Settings.Global.BOOT_COUNT, 0);
        try {
            return by + starts + " " + context.getPackageManager()
                .getPackageInfo(context.getPackageName(), 0).lastUpdateTime;
        } catch (android.content.pm.PackageManager.NameNotFoundException e) {
            return by + starts;
        }
    }

    /** What Android sends; ``name`` is empty for Google's, which brings the names itself. */
    private static PendingIntent notice(Context context, String name) {
        return notice(context, name, PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private static boolean hasNotice(Context context, String name) {
        return notice(context, name, PendingIntent.FLAG_NO_CREATE) != null;
    }

    private static PendingIntent notice(Context context, String name, int how) {
        Intent to = new Intent(context, Whereabouts.class);
        if (!name.isEmpty()) to.setData(Uri.fromParts(SCHEME, name, null));
        int changes = Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0;
        return PendingIntent.getBroadcast(
            context, 0, to, how | changes);
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent.getData() != null) {
            boolean inside = intent.getBooleanExtra(LocationManager.KEY_PROXIMITY_ENTERING, false);
            moved(context, intent.getData().getSchemeSpecificPart(), inside);
        } else {
            GeofencingEvent event = GeofencingEvent.fromIntent(intent);
            if (event == null) return;
            if (event.hasError() || event.getTriggeringGeofences() == null) {
                // Location was switched off: Android watches none of them any more.
                forget(context);
                return;
            }
            boolean inside = event.getGeofenceTransition() == Geofence.GEOFENCE_TRANSITION_ENTER;
            for (Geofence one : event.getTriggeringGeofences()) {
                moved(context, one.getRequestId(), inside);
            }
        }
        Happenings.hold(context, goAsync());
    }

    /** Tell it when it is news: a phone that began anew says where it stands. */
    private static synchronized void moved(Context context, String name, boolean inside) {
        JSONArray all = all(context);
        try {
            for (int at = 0; at < all.length(); at++) {
                JSONObject one = all.getJSONObject(at);
                if (!one.getString("name").equals(name) || one.getBoolean("inside") == inside) continue;
                one.put("inside", inside);
                keep(context, all);
                Happenings.tell(context, inside ? Happenings.ARRIVED : Happenings.LEFT, name);
            }
        } catch (JSONException e) {
            Log.e(TAG, "not told", e);
        }
    }

    // ── where the phone is ───────────────────────────────────────────

    /** The best position within some seconds, or null. */
    @SuppressLint("MissingPermission")
    private static Location here(Context context) throws InterruptedException {
        LocationManager manager = manager(context);
        CountDownLatch sure = new CountDownLatch(1);
        Location[] best = {null};
        // Not a lambda: Android 8 to 10 call the other methods too.
        LocationListener listener = new LocationListener() {
            @Override
            public void onLocationChanged(Location now) {
                if (best[0] == null || now.getAccuracy() < best[0].getAccuracy()) best[0] = now;
                if (now.getAccuracy() <= SURE_METERS) sure.countDown();
            }

            @Override
            public void onStatusChanged(String provider, int status, Bundle extras) {}

            @Override
            public void onProviderEnabled(String provider) {}

            @Override
            public void onProviderDisabled(String provider) {}
        };
        for (String provider : providers(context)) {
            manager.requestLocationUpdates(provider, 0, 0, listener, Looper.getMainLooper());
        }
        try {
            sure.await(LOOK_SECONDS, TimeUnit.SECONDS);
        } finally {
            manager.removeUpdates(listener);
        }
        return best[0];
    }

    private static List<String> providers(Context context) {
        List<String> on = new ArrayList<>(manager(context).getProviders(true));
        on.remove(LocationManager.PASSIVE_PROVIDER);
        return on;
    }

    private static LocationManager manager(Context context) {
        return context.getSystemService(LocationManager.class);
    }

    private static boolean hasGoogle(Context context) {
        return GoogleApiAvailabilityLight.getInstance().isGooglePlayServicesAvailable(context)
            == ConnectionResult.SUCCESS;
    }

    private static GeofencingClient google(Context context) {
        return LocationServices.getGeofencingClient(context);
    }

    // ── what is kept ─────────────────────────────────────────────────

    private static SharedPreferences kept(Context context) {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    private static JSONArray all(Context context) {
        try {
            return new JSONArray(kept(context).getString(PLACES, "[]"));
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    private static void keep(Context context, JSONArray all) {
        kept(context).edit().putString(PLACES, all.toString()).apply();
    }

    private static JSONArray without(JSONArray all, String name) throws JSONException {
        JSONArray left = new JSONArray();
        for (int at = 0; at < all.length(); at++) {
            if (!all.getJSONObject(at).getString("name").equals(name)) left.put(all.get(at));
        }
        return left;
    }
}
