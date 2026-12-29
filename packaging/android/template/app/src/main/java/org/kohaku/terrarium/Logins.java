/*
 * KohakuTerrarium Android — the logins that a removed computer leaves.
 *
 * They are in the cookies and the storage of its pages, at each address the
 * app came in by.
 */
package org.kohaku.terrarium;

import android.content.Context;
import android.net.Uri;
import android.webkit.CookieManager;

import java.util.List;

final class Logins {
    private static final String CLEAR = "localStorage.clear()";

    private Logins() {}

    /** Take back those of ``computer``, which is in the list no more. */
    static void forget(Context context, String computer) {
        List<String> left = Reach.of(context, computer).inOrder();
        left.removeIf((address) -> Listed.all(context).has(address));
        for (String address : left) if (!isShared(context, address)) dropCookies(address);
        PageStorage.at(context, left, CLEAR, (said) -> {}, () -> {});
    }

    /** Whether another computer has the same host, whose ports share their cookies. */
    private static boolean isShared(Context context, String address) {
        String host = Uri.parse(address).getHost();
        for (ComputerList.Computer one : Listed.all(context).inOrder()) {
            for (String other : Reach.of(context, one.address).inOrder()) {
                if (String.valueOf(host).equals(Uri.parse(other).getHost())) return true;
            }
        }
        return false;
    }

    private static void dropCookies(String address) {
        CookieManager cookies = CookieManager.getInstance();
        String all = cookies.getCookie(address);
        if (all == null) return;
        for (String one : all.split(";")) {
            cookies.setCookie(address, one.split("=", 2)[0].trim() + "=; Path=/; Max-Age=0");
        }
        cookies.flush();
    }
}
