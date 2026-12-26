/*
 * KohakuTerrarium Android — how the phone is held, for the pet on the page.
 *
 * Android tells it without a permission.  Listened to only while the page
 * asks for it and is before the user.
 */
package org.kohaku.terrarium;

import android.content.Context;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;

import java.util.function.BiConsumer;

final class Tilt implements SensorEventListener {
    private static final int EVERY_US = 100_000;
    // Less than this is the hand that holds it, in m/s².
    private static final float NEWS = 0.4f;

    private final SensorManager sensors;
    private final BiConsumer<Float, Float> tell;
    private boolean wanted = false;
    private boolean inFront = false;
    private boolean listens = false;
    private float x = 0;
    private float y = 0;

    Tilt(Context context, BiConsumer<Float, Float> tell) {
        sensors = context.getSystemService(SensorManager.class);
        this.tell = tell;
    }

    void want(boolean on) {
        wanted = on;
        look();
    }

    void inFront(boolean on) {
        inFront = on;
        look();
    }

    private void look() {
        boolean should = wanted && inFront;
        if (should == listens) return;
        listens = should;
        if (!should) {
            sensors.unregisterListener(this);
            return;
        }
        Sensor gravity = sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        if (gravity != null) sensors.registerListener(this, gravity, EVERY_US);
    }

    @Override
    public void onSensorChanged(SensorEvent now) {
        float nextX = now.values[0];
        float nextY = now.values[1];
        if (Math.abs(nextX - x) < NEWS && Math.abs(nextY - y) < NEWS) return;
        x = nextX;
        y = nextY;
        tell.accept(x, y);
    }

    @Override
    public void onAccuracyChanged(Sensor sensor, int accuracy) {}
}
