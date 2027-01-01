/*
 * KohakuTerrarium Android — an address proves that it is the computer.
 *
 * It does so before the app uses its login there: the app sends a number,
 * and the address answers with an HMAC over that number and the address.
 * It needs nothing of Android, so that a test on a computer can run it.
 */
package org.kohaku.terrarium;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.LinkedHashSet;
import java.util.Set;
import java.util.function.Supplier;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

final class Proof {
    enum Result { PROVEN, SILENT, WRONG }

    private static final String PATH = "/pair/proof";
    static final int WAIT_MS = 2_500;
    private static final int LONGEST = 8_192;
    // The id of a device, as this app and KohakuTerrarium write it.
    private static final Pattern ID = Pattern.compile("[\\w-]{1,100}");
    // The logins of this app at an address without TLS, whose ports share their cookies:
    // those of other computers' addresses may be among them.
    private static final Pattern LOGIN =
        Pattern.compile("(?:^|;\\s*)kt_device(?:_[^=;]*)?=([^.;]+\\.[^;]+)");
    private static final Pattern ANSWER = Pattern.compile("\\b[0-9a-f]{64}\\b");

    private Proof() {}

    /** Whether ``address`` has to prove itself; one with TLS has a certificate. */
    static boolean isNeeded(String address) {
        return !address.startsWith("https://");
    }

    /**
     * Ask ``address`` for its proof by the logins that ``cookies`` have; again when there is
     * another one meanwhile, as at a pairing.  Blocks, for each up to ``waitMs``.
     */
    static Result ask(String address, Supplier<String> cookies, int waitMs) {
        Set<String> before = loginsOf(cookies);
        Result answer = askBy(address, before, waitMs);
        Set<String> now = loginsOf(cookies);
        now.removeAll(before);
        return now.isEmpty() ? answer : askBy(address, now, waitMs);
    }

    private static Set<String> loginsOf(Supplier<String> cookies) {
        String all = cookies.get();
        Matcher login = LOGIN.matcher(all == null ? "" : all);
        Set<String> found = new LinkedHashSet<>();
        while (login.find()) found.add(login.group(1));
        return found;
    }

    private static Result askBy(String address, Set<String> logins, int waitMs) {
        for (String login : logins) {
            int dot = login.indexOf('.');
            Result answer = ask(address, login.substring(0, dot), login.substring(dot + 1), waitMs);
            if (answer != Result.WRONG) return answer;
        }
        return Result.WRONG;
    }

    /** Ask ``address`` for its proof to ``device``, by the ``secret`` both know; blocks. */
    static Result ask(String address, String device, String secret, int waitMs) {
        if (!ID.matcher(device).matches()) return Result.WRONG;
        byte[] random = new byte[32];
        new SecureRandom().nextBytes(random);
        String number = hex(random);
        String said;
        try {
            said = post(address + PATH,
                "{\"device\":\"" + device + "\",\"number\":\"" + number + "\"}", waitMs);
        } catch (IOException e) {
            return Result.SILENT;
        }
        byte[] right = of(secret, address, number).getBytes(StandardCharsets.US_ASCII);
        Matcher found = ANSWER.matcher(said);
        while (found.find()) {
            byte[] one = found.group().getBytes(StandardCharsets.US_ASCII);
            if (MessageDigest.isEqual(right, one)) return Result.PROVEN;
        }
        return Result.WRONG;
    }

    /** What ``Address.proof`` of KohakuTerrarium says. */
    static String of(String secret, String address, String number) {
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256")
                .digest(secret.getBytes(StandardCharsets.UTF_8));
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(hex(hash).getBytes(StandardCharsets.US_ASCII), "HmacSHA256"));
            String text = "kt-address\n" + address + "\n" + number;
            return hex(mac.doFinal(text.getBytes(StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String post(String address, String body, int waitMs) throws IOException {
        HttpURLConnection asked = (HttpURLConnection) new URL(address).openConnection();
        asked.setConnectTimeout(waitMs);
        asked.setReadTimeout(waitMs);
        asked.setInstanceFollowRedirects(false);
        asked.setRequestMethod("POST");
        asked.setDoOutput(true);
        asked.setRequestProperty("Content-Type", "application/json");
        try {
            try (OutputStream out = asked.getOutputStream()) {
                out.write(body.getBytes(StandardCharsets.UTF_8));
            }
            if (asked.getResponseCode() != 200) return "";
            try (InputStream from = asked.getInputStream()) {
                ByteArrayOutputStream all = new ByteArrayOutputStream();
                byte[] part = new byte[1024];
                for (int count = from.read(part); count >= 0 && all.size() < LONGEST;
                    count = from.read(part)) {
                    all.write(part, 0, count);
                }
                return new String(all.toByteArray(), StandardCharsets.UTF_8);
            }
        } finally {
            asked.disconnect();
        }
    }

    private static String hex(byte[] bytes) {
        StringBuilder text = new StringBuilder();
        for (byte one : bytes) text.append(String.format("%02x", one & 0xff));
        return text.toString();
    }
}
