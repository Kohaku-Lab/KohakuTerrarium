/*
 * KohakuTerrarium Android — the computers of the user.
 *
 * One is in it from the moment it let this phone in until the user removes
 * it; its address is the one it was paired or opened at.
 * It needs nothing of Android, so that a test on a computer can run it.
 */
package org.kohaku.terrarium;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

final class ComputerList {
    private static final int NAME_MAX = 100;

    static final class Computer {
        final String address;
        // What it calls itself, and what the user calls it.
        private String told = "";
        private String called = "";
        private long used = 0;

        private Computer(String address) {
            this.address = address;
        }

        String name() {
            if (!called.isEmpty()) return called;
            return told.isEmpty() ? address.replaceFirst("^https?://", "") : told;
        }

        private Computer at(String other) {
            Computer same = new Computer(other);
            same.told = told;
            same.called = called;
            same.used = used;
            return same;
        }
    }

    private final Map<String, Computer> all = new LinkedHashMap<>();

    /** ``kept`` is what ``kept()`` gave, or empty. */
    ComputerList(String kept) {
        for (String line : kept.split("\n")) {
            String[] parts = line.split("\t", -1);
            if (parts.length < 4) continue;
            Computer one = new Computer(parts[1]);
            one.used = Long.parseLong(parts[0]);
            one.told = parts[2];
            one.called = parts[3];
            all.put(one.address, one);
        }
    }

    String kept() {
        List<String> lines = new ArrayList<>();
        for (Computer one : all.values()) {
            lines.add(one.used + "\t" + one.address + "\t" + one.told + "\t" + one.called);
        }
        return String.join("\n", lines);
    }

    boolean has(String address) {
        return all.containsKey(address);
    }

    int size() {
        return all.size();
    }

    /** What to call the one at ``address``; empty for one that is not in it. */
    String nameOf(String address) {
        return has(address) ? all.get(address).name() : "";
    }

    /** The one used last comes first. */
    List<Computer> inOrder() {
        List<Computer> order = new ArrayList<>(all.values());
        order.sort((one, other) -> Long.compare(other.used, one.used));
        return order;
    }

    /** The one at ``address`` let the phone in, at the time ``now``. */
    void letsIn(String address, long now) {
        all.computeIfAbsent(address, Computer::new).used = now;
    }

    /** It says what it is called; what the user calls it stays. */
    void tells(String address, String name) {
        if (!has(address)) return;
        Computer one = all.get(address);
        one.told = shortened(name);
        if (one.called.equals(one.told)) one.called = "";
    }

    /** The user calls it ``name``; an empty one, or its address, gives it its own name again. */
    void call(String address, String name) {
        String said = shortened(name);
        if (has(address)) all.get(address).called = said.equals(address) ? "" : said;
    }

    /** One that an older app knew, with the name it had there. */
    void adopt(String address, String name) {
        Computer one = all.computeIfAbsent(address, Computer::new);
        String said = shortened(name);
        boolean isAddress = said.equals(address);
        if (one.called.isEmpty() && !isAddress && !said.equals(one.told)) one.called = said;
    }

    /** The one at ``from`` leads to ``to`` by itself now, such as with https. */
    void moves(String from, String to) {
        Computer one = all.remove(from);
        if (one != null) all.putIfAbsent(to, one.at(to));
    }

    void remove(String address) {
        all.remove(address);
    }

    private static String shortened(String text) {
        String one = text == null ? "" : text.replaceAll("\\s+", " ").trim();
        return one.length() > NAME_MAX ? one.substring(0, NAME_MAX) : one;
    }
}
