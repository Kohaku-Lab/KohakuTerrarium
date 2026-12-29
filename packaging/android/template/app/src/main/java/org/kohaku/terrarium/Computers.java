/*
 * KohakuTerrarium Android — the addresses of every computer the app knows.
 *
 * One address can stand under two computers: the app learned it from the
 * page of one, and was paired at it later.  Whether it has to prove itself
 * is the same for both.
 * It needs nothing of Android, so that a test on a computer can run it.
 */
package org.kohaku.terrarium;

import java.util.LinkedHashMap;
import java.util.Map;

final class Computers {
    private final Map<String, Addresses> all = new LinkedHashMap<>();

    /** ``kept`` has what ``Addresses.kept`` gave for each, by the name of the computer. */
    Computers(Map<String, String> kept) {
        kept.forEach((name, text) -> all.put(name, new Addresses(name, text)));
    }

    Map<String, String> kept() {
        Map<String, String> kept = new LinkedHashMap<>();
        all.forEach((name, addresses) -> kept.put(name, addresses.kept()));
        return kept;
    }

    /** The computer that ``address`` is known to lead to; empty for every other address. */
    String ownerOf(String address) {
        for (Map.Entry<String, Addresses> one : all.entrySet()) {
            if (one.getValue().concerns(address)) return one.getKey();
        }
        return "";
    }

    /**
     * Whether ``address`` is of a computer other than the one in use at ``at``.  The same
     * host with https is none: a server sends there who came with http.
     */
    boolean isLeft(String at, String address) {
        boolean secured = at.startsWith("http://") && address.startsWith("https://")
            && hostOf(at).equals(hostOf(address));
        return !at.equals(address) && !secured && !ownerOf(address).isEmpty();
    }

    private static String hostOf(String address) {
        return address.replaceFirst("^https?://", "").replaceFirst(":[0-9]+$", "");
    }

    /** Whether ``address`` may be shown without a proof. */
    boolean mayShow(String address) {
        for (Addresses one : all.values()) if (!one.mayShow(address)) return false;
        return true;
    }

    /** Whether the login of ``computer`` is used at ``address``: see ``Addresses.trusts``. */
    boolean trusts(String computer, String address, Proof.Result answer) {
        Addresses asked = all.computeIfAbsent(computer, (name) -> new Addresses(name, ""));
        boolean trusted = asked.trusts(address, answer);
        for (Addresses one : all.values()) {
            if (one != asked && one.concerns(address)) trusted &= one.trusts(address, answer);
        }
        return trusted;
    }

    /** The user reads a new code of ``address``: it begins anew. */
    void pairsAnew(String address) {
        for (Addresses one : all.values()) one.pairsAnew(address);
    }
}
