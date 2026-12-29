/*
 * KohakuTerrarium Android — whether the computer in use has let this phone in.
 *
 * The app comes back to a computer at its next start only when it has: a
 * pairing that nobody answered is over with the app.
 * It needs nothing of Android, so that a test on a computer can run it.
 */
package org.kohaku.terrarium;

final class LetIn {
    // What a computer answers a device that is not paired with it.
    static final int STRANGER = 401;

    private boolean in;
    // The page that is there now is an answer of refusal, such as the one that asks to pair.
    private boolean refused = false;

    LetIn(boolean before) {
        in = before;
    }

    boolean is() {
        return in;
    }

    /** The app goes to ``address``; ``known`` says that this computer let the phone in before. */
    void goesTo(String address, boolean known) {
        in = known && !ByCode.isIn(address);
        refused = false;
    }

    /** Another page of the computer comes. */
    void loads() {
        refused = false;
    }

    /** The page came with ``status``, which is that of an error. */
    void refuses(int status) {
        refused = true;
        if (status == STRANGER) in = false;
    }

    /** The page is there. */
    void shows() {
        if (!refused) in = true;
    }
}
