/*
 * KohakuTerrarium Android — the proof of an address, kept for some seconds.
 *
 * A page asks for many things at once; its address proves itself once for
 * them.  A change of the network ends that.
 * It needs nothing of Android, so that a test on a computer can run it.
 */
package org.kohaku.terrarium;

import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;

final class KeptProof {
    static final long KEEP_MS = 10_000;
    // An address that does not prove itself now may do so in a moment.
    static final long AGAIN_MS = 1_000;
    private static final int TRIES = 3;

    private final LongSupplier clock;
    // Goes up each time that nothing of before counts any more.
    private final AtomicInteger begun = new AtomicInteger();
    private String address = "";
    private boolean proven;
    private int provenOn;
    private long until;

    KeptProof(LongSupplier clock) {
        this.clock = clock;
    }

    /** In another network, or for a code that the user reads: a running question is asked again. */
    void beginsAnew() {
        begun.incrementAndGet();
    }

    /** Whether ``asked`` is proven; ``ask`` finds it out, and whoever comes meanwhile waits. */
    synchronized boolean holds(String asked, BooleanSupplier ask) {
        boolean kept = asked.equals(address) && provenOn == begun.get();
        if (kept && clock.getAsLong() < until) return proven;
        for (int tried = 0; tried < TRIES; tried++) {
            int on = begun.get();
            boolean answer = ask.getAsBoolean();
            if (on != begun.get()) continue;
            address = asked;
            provenOn = on;
            proven = answer;
            until = clock.getAsLong() + (answer ? KEEP_MS : AGAIN_MS);
            return answer;
        }
        return false;
    }
}
