/*
 * KohakuTerrarium Android — what the phone has to tell a KohakuTerrarium.
 *
 * An answer given on a notification, something that happened at the phone.
 * Each is a file until the KohakuTerrarium has said what became of it; it
 * is tried at once, then by a job of Android, and whenever the app opens or
 * a message comes.
 */
package org.kohaku.terrarium;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.os.SystemClock;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class Errands extends JobService {
    /** What an answer came to, beside what the server says by itself. */
    static final String ACCEPTED = "accepted";
    static final String OVER = "over";
    static final String OPEN = "open";
    static final String WAITS = "waits";

    private static final String TAG = "KtErrands";
    private static final String FOLDER = "errands";
    private static final int JOB = 71;
    private static final long AGAIN_MS = 30_000;
    private static final long LOOK_MS = 400;
    // One after the other, in the order in which they were given.
    private static final ExecutorService LINE = Executors.newSingleThreadExecutor();

    /**
     * POST ``body`` to ``path`` of ``kt``.  ``about`` comes back to Notices with
     * what became of it, null for what nobody waits for.  After ``until`` (ms,
     * 0 for never) it is worth nothing any more.
     */
    static void send(
        Context context, String kt, String path, JSONObject body, JSONObject about, long until
    ) {
        Context app = context.getApplicationContext();
        try {
            JSONObject errand = new JSONObject()
                .put("kt", kt).put("path", path).put("body", body).put("until", until);
            if (about != null) errand.put("about", about);
            String name = String.format("%019d-%s", System.currentTimeMillis(), UUID.randomUUID());
            File folder = folder(app);
            File half = new File(folder, name + ".part");
            Files.write(half.toPath(), errand.toString().getBytes(StandardCharsets.UTF_8));
            Files.move(half.toPath(), new File(folder, name + ".json").toPath(),
                StandardCopyOption.ATOMIC_MOVE);
        } catch (JSONException | IOException e) {
            Log.e(TAG, "an errand was not kept", e);
        }
        hurry(app);
    }

    /** Try all that is left, now. */
    static void hurry(Context context) {
        hurry(context, () -> {});
    }

    /** ``after`` runs once each was tried. */
    static void hurry(Context context, Runnable after) {
        Context app = context.getApplicationContext();
        LINE.execute(() -> {
            try {
                // First, for the process may end while it is tried.
                later(app);
                if (runAll(app)) app.getSystemService(JobScheduler.class).cancel(JOB);
            } catch (RuntimeException e) {
                Log.e(TAG, "the errands stopped", e);
            } finally {
                after.run();
            }
        });
    }

    private static File folder(Context context) {
        File folder = new File(context.getFilesDir(), FOLDER);
        folder.mkdirs();
        return folder;
    }

    private static void later(Context context) {
        JobInfo job = new JobInfo.Builder(JOB, new ComponentName(context, Errands.class))
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
            .setMinimumLatency(AGAIN_MS)
            .setBackoffCriteria(AGAIN_MS, JobInfo.BACKOFF_POLICY_EXPONENTIAL)
            .build();
        context.getSystemService(JobScheduler.class).schedule(job);
    }

    /** Whether nothing is left. */
    private static boolean runAll(Context context) {
        File[] all = folder(context).listFiles((folder, name) -> name.endsWith(".json"));
        if (all == null) return true;
        Arrays.sort(all);
        boolean done = true;
        // Each that does not answer is waited for once.
        Set<String> away = new HashSet<>();
        for (File file : all) {
            if (!run(context, file, away)) done = false;
        }
        return done;
    }

    /** Whether it needs no further try by itself. */
    private static boolean run(Context context, File file, Set<String> away) {
        JSONObject errand;
        try {
            errand = new JSONObject(
                new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8)
            );
        } catch (IOException | JSONException e) {
            Log.w(TAG, "an errand cannot be read", e);
            file.delete();
            return true;
        }
        long until = errand.optLong("until");
        if (until > 0 && System.currentTimeMillis() > until) {
            file.delete();
            return true;
        }
        JSONObject about = errand.optJSONObject("about");
        String status;
        JSONObject said = new JSONObject();
        String kt = errand.optString("kt");
        try {
            if (away.contains(kt)) throw new IOException("away a moment ago");
            Kt.Answer answer = ask(context, errand);
            said = answer.said;
            status = statusOf(answer);
        } catch (IOException e) {
            Log.i(TAG, "not reached: " + e.getMessage());
            away.add(kt);
            status = WAITS;
        }
        // What waits for a login or a decision goes on when the app is opened.
        boolean stays = status.equals(WAITS) || status.equals(OPEN);
        if (!stays || about == null && !status.equals(WAITS)) file.delete();
        if (about != null) Notices.became(context, about, status, said.optString("machine"));
        return !status.equals(WAITS);
    }

    /** Send it; to a KohakuTerrarium that starts as soon as it answers. */
    private static Kt.Answer ask(Context context, JSONObject errand) throws IOException {
        String kt = errand.optString("kt");
        while (true) {
            try {
                return Kt.send(
                    context, kt, "POST", errand.optString("path"), errand.optJSONObject("body")
                );
            } catch (IOException e) {
                if (!Kt.starts(kt)) throw e;
                SystemClock.sleep(LOOK_MS);
            }
        }
    }

    private static String statusOf(Kt.Answer answer) {
        if (answer.status == 401 || answer.status == 403) return OPEN;
        // The session or the question is gone, or was answered.
        if (answer.status == 404 || answer.status == 409) return OVER;
        if (answer.status >= 300 && answer.status < 400) return OPEN;
        if (answer.status == 408 || answer.status == 429 || answer.status >= 500) return WAITS;
        if (answer.status >= 400) return OVER;
        String said = answer.said.optString("status", ACCEPTED);
        return said.equals("superseded") || said.equals("unknown") ? OVER : said;
    }

    @Override
    public boolean onStartJob(JobParameters job) {
        Context app = getApplicationContext();
        LINE.execute(() -> {
            boolean done = false;
            try {
                done = runAll(app);
            } finally {
                jobFinished(job, !done);
            }
        });
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters job) {
        return true;
    }
}
