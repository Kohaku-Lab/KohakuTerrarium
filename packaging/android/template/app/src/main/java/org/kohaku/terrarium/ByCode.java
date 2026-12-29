/*
 * KohakuTerrarium Android — the way to a computer by a code the user reads.
 *
 * The user waits for exactly this computer, so such a request always goes
 * through, and the computer gets more time to prove itself.
 * It needs nothing of Android, so that a test on a computer can run it.
 */
package org.kohaku.terrarium;

final class ByCode {
    static final int PROOF_MS = 8_000;
    // A new pairing goes to the very address its code was read at.
    private static final String CODE = "#pair=";

    // Until a page of the computer without the code is there.
    private volatile boolean comes;

    /** Whether ``address`` carries a pairing code: the computer is to be reached there. */
    static boolean isIn(String address) {
        return address != null && address.contains(CODE);
    }

    /**
     * Whether the app goes to ``address`` for the page of the phone, which stays, and may ask
     * again, while the app is ``underWay`` to a computer.
     */
    static boolean goes(String address, boolean underWay) {
        return !underWay || isIn(address);
    }

    /** ``address`` loads now. */
    void loads(String address) {
        comes = isIn(address);
    }

    /** ``address`` is on the screen. */
    void shows(String address) {
        if (!isIn(address)) comes = false;
    }

    /** How long the computer may take for its proof. */
    int proofMs() {
        return comes ? PROOF_MS : Proof.WAIT_MS;
    }

    /** How long the page may take; ``usualMs`` is for a computer that has proven itself. */
    int pageMs(int usualMs) {
        return comes ? usualMs + PROOF_MS : usualMs;
    }
}
