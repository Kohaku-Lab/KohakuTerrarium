/*
 * KohakuTerrarium Android — the addresses of one computer.
 *
 * The app was paired at the first one, which stays the name of the computer
 * here.  The page of the computer tells of others that lead to the same
 * KohakuTerrarium, and each lets the app in by a login of its own.
 * It needs nothing of Android, so that a test on a computer can run it.
 */
package org.kohaku.terrarium;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class Addresses {
    private static final String STAYS = "stays ";
    private static final String CHANGES = "changes ";
    private static final String PROVES = "proves ";
    private static final String DOUBTED = "doubted ";

    private final String paired;
    // Each address that lets the app in, and whether it is the same one after a restart.
    private final Map<String, Boolean> known = new LinkedHashMap<>();
    // Those that prove that they are the computer.
    private final Set<String> proving = new LinkedHashSet<>();
    // Those of them that did not the last time: they get a new login when they can.
    private final Set<String> doubted = new LinkedHashSet<>();
    private String now;

    /** ``kept`` is what ``kept()`` gave, or empty for a computer that was just paired. */
    Addresses(String paired, String kept) {
        this.paired = paired;
        now = paired;
        for (String line : kept.split("\n")) {
            if (line.startsWith(STAYS)) known.put(line.substring(STAYS.length()), true);
            else if (line.startsWith(CHANGES)) known.put(line.substring(CHANGES.length()), false);
            else if (line.startsWith(PROVES)) proving.add(line.substring(PROVES.length()));
            else if (line.startsWith(DOUBTED)) doubted.add(line.substring(DOUBTED.length()));
            else if (!line.isEmpty()) now = line;
        }
        if (known.isEmpty()) known.put(paired, true);
    }

    synchronized String kept() {
        StringBuilder text = new StringBuilder(now);
        known.forEach((address, stays) ->
            text.append('\n').append(stays ? STAYS : CHANGES).append(address));
        for (String address : proving) text.append('\n').append(PROVES).append(address);
        for (String address : doubted) text.append('\n').append(DOUBTED).append(address);
        return text.toString();
    }

    /** The one used last. */
    synchronized String now() {
        return now;
    }

    synchronized boolean leadsTo(String address) {
        return paired.equals(address) || known.containsKey(address);
    }

    /** Whether ``address`` leads to the computer, or did and has to prove itself since. */
    synchronized boolean concerns(String address) {
        return leadsTo(address) || proving.contains(address);
    }

    /**
     * The computer of ``all``, their names with what is kept of each, that ``address``
     * belongs to; where it has to prove itself for one of them, that one.  Empty for none.
     */
    static String ownerOf(String address, Map<String, String> all) {
        String owner = "";
        for (Map.Entry<String, String> one : all.entrySet()) {
            Addresses known = new Addresses(one.getKey(), one.getValue());
            if (!known.concerns(address)) continue;
            owner = one.getKey();
            if (!known.mayShow(address)) break;
        }
        return owner;
    }

    /** ``address`` is on the page now. */
    synchronized void use(String address) {
        if (!leadsTo(address)) return;
        known.putIfAbsent(address, true);
        now = address;
    }

    synchronized void letsIn(String address, boolean stays) {
        known.put(address, stays);
        if (Proof.isNeeded(address)) proving.add(address);
        doubted.remove(address);
    }

    /**
     * Whether the login is used at ``address``, which answered the question for its proof so.
     */
    synchronized boolean trusts(String address, Proof.Result answer) {
        if (answer == Proof.Result.PROVEN) {
            proving.add(address);
            doubted.remove(address);
            return true;
        }
        if (answer == Proof.Result.SILENT) return false;
        if (proving.contains(address)) doubted.add(address);
        return !proving.contains(address);
    }

    /** Whether ``address`` may be shown without a proof. */
    synchronized boolean mayShow(String address) {
        return !Proof.isNeeded(address) || !proving.contains(address);
    }

    /** The user reads a new code of ``address``: it begins anew. */
    synchronized void pairsAnew(String address) {
        proving.remove(address);
        doubted.remove(address);
    }

    /** ``address`` does not know the app any more. */
    synchronized void refuses(String address) {
        known.remove(address);
        if (known.isEmpty()) known.put(paired, true);
        if (now.equals(address)) now = known.keySet().iterator().next();
    }

    /**
     * Which of the ``open`` ones do not let the app in yet.  One that is another each time
     * and is not open any more never comes back, so it is forgotten.
     */
    synchronized List<String> missing(Collection<String> open) {
        known.entrySet().removeIf((one) ->
            !one.getValue() && !open.contains(one.getKey()) && !one.getKey().equals(now));
        List<String> missing = new ArrayList<>(open);
        missing.removeIf((address) ->
            (known.containsKey(address) || address.equals(now)) && !doubted.contains(address));
        return missing;
    }

    /** All of them in the order to try them: the home network, the one used last, the rest. */
    synchronized List<String> inOrder() {
        List<String> all = new ArrayList<>();
        for (String address : known.keySet()) if (address.startsWith("http://")) all.add(address);
        if (known.containsKey(now) && !all.contains(now)) all.add(now);
        for (String address : known.keySet()) if (!all.contains(address)) all.add(address);
        return all;
    }
}
