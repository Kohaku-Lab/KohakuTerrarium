/*
 * KohakuTerrarium Android — which part of a page may call the app.
 *
 * A WebView gives its Java objects to every frame and does not say which one
 * calls.  So what belongs to the page alone wants a word, which a script that
 * runs before those of the page has only in the main frame.  There it makes
 * ``window.KohakuBridge``, whose calls bring the word.  A frame in the page
 * finds under this name the object that saves what the frame made itself.
 */
package org.kohaku.terrarium;

import android.util.Log;
import android.webkit.WebView;

import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;

import java.util.Collections;
import java.util.UUID;

final class PageBridge {
    private static final String TAG = "KtPageBridge";
    private static final String OF_FRAMES = "KohakuBridge";
    private static final String OF_PAGE = "KohakuPage";
    private static final String SCRIPT =
        "(() => {"
        + "  if (window !== window.top) return;"
        + "  const { %1$s: files, %2$s: app } = window;"
        + "  const bridge = {};"
        + "  for (const name of ['saveBegin', 'savePart', 'saveEnd'])"
        + "    bridge[name] = (...given) => files[name](...given);"
        + "  for (const name of ['place', 'nameComputer', 'forgetComputer', 'ground',"
        + "                      'saveUrl', 'licences', 'ackConnectUri', 'hand'])"
        + "    bridge[name] = (...given) => app[name]('%3$s', ...given);"
        + "  window.%1$s = bridge;"
        // On the page of a computer the app shows the list of places, see ``PlaceSheet``.
        + "  window.addEventListener('kt-open-host-picker', (asked) => {"
        + "    const page = asked.detail && asked.detail.page || 'list';"
        + "    if (page !== 'list' || JSON.parse(bridge.place()).phone === location.origin) return;"
        + "    asked.stopImmediatePropagation();"
        + "    bridge.hand('list', '{}');"
        + "  }, true);"
        + "})()";

    private final String word = UUID.randomUUID().toString();

    /** Whether a call with ``said`` comes from the page itself. */
    boolean isPage(String said) {
        return word.equals(said);
    }

    /** Give ``page`` to the page of ``view`` and ``frames`` to what is in it. */
    void connect(WebView view, Object page, Object frames) {
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
            Log.w(TAG, "this WebView is too old for the page of KohakuTerrarium");
            return;
        }
        view.addJavascriptInterface(frames, OF_FRAMES);
        view.addJavascriptInterface(page, OF_PAGE);
        WebViewCompat.addDocumentStartJavaScript(
            view,
            String.format(SCRIPT, OF_FRAMES, OF_PAGE, word),
            Collections.singleton("*")
        );
    }
}
