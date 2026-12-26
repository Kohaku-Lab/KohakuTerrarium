/*
 * KohakuTerrarium Android — notices that the phone charges while no part of the app runs.
 *
 * Android starts it at 90 % at once, below that 15 minutes after the level rose, and lets it
 * run for some minutes at a time; it begins again at once as long as the
 * phone charges, so that it notices the end too.
 */
package org.kohaku.terrarium;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;

public class ChargeJob extends JobService {
    private static final int JOB = 72;
    private Power power;

    /** Have Android start it whenever the phone charges, also after the phone was restarted. */
    static void watch(Context context) {
        Happenings.begin(context);
        JobScheduler jobs = context.getSystemService(JobScheduler.class);
        if (jobs.getPendingJob(JOB) == null) schedule(context);
    }

    private static void schedule(Context context) {
        context.getSystemService(JobScheduler.class).schedule(
            new JobInfo.Builder(JOB, new ComponentName(context, ChargeJob.class))
                .setRequiresCharging(true)
                .setPersisted(true)
                .build()
        );
    }

    @Override
    public boolean onStartJob(JobParameters job) {
        Happenings.power(this, true);
        Whereabouts.watch(this);
        power = new Power(this, (plugged) -> Happenings.power(this, plugged));
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters job) {
        power.end();
        if (Power.now(this)) Happenings.lookAway(this);
        else Happenings.power(this, false);
        Context app = getApplicationContext();
        // A job that is just stopped cannot be scheduled anew from within.
        new Handler(Looper.getMainLooper()).post(() -> schedule(app));
        return false;
    }
}
