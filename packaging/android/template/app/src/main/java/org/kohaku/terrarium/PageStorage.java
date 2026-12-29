/*
 * KohakuTerrarium Android — what a page keeps in the storage of its address.
 *
 * Android gives it only to a page at that address, so an empty one is opened
 * there for each, in a view that nobody sees.  No server is asked for it.
 */
package org.kohaku.terrarium;

import android.annotation.SuppressLint;
import android.content.Context;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.util.Iterator;
import java.util.List;
import java.util.function.Consumer;

final class PageStorage {
    private final WebView view;
    private final Iterator<String> left;
    private final Runnable done;
    // Where the empty page is; null once all are done.
    private String at;

    @SuppressLint("SetJavaScriptEnabled")
    private PageStorage(
        Context context, List<String> origins, String script, Consumer<String> heard, Runnable done
    ) {
        this.done = done;
        left = origins.iterator();
        view = new WebView(context);
        view.getSettings().setJavaScriptEnabled(true);
        view.getSettings().setDomStorageEnabled(true);
        view.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView of, String url) {
                final String asked = at;
                if (asked == null || !asked.equals(Places.originOf(url))) return;
                view.evaluateJavascript(script, (said) -> {
                    if (!asked.equals(at)) return;
                    heard.accept(said);
                    next();
                });
            }
        });
        next();
    }

    /**
     * Run ``script`` at each of ``origins``, one after the other; ``heard`` gets what it gives
     * as JSON.  On the main thread.
     */
    static void at(
        Context context, List<String> origins, String script, Consumer<String> heard, Runnable done
    ) {
        new PageStorage(context, origins, script, heard, done);
    }

    private void next() {
        at = left.hasNext() ? left.next() : null;
        if (at == null) {
            view.destroy();
            done.run();
            return;
        }
        String page = at + "/";
        view.loadDataWithBaseURL(page, "<!DOCTYPE html>", "text/html", "utf-8", page);
    }
}
