/*
 * KohakuTerrarium Android — MainActivity (UI only).
 *
 * Replaces Briefcase Android's default MainActivity.  Sole job:
 * show the WebView pointed at the loopback host that
 * KohakuHostService maintains, or at the page of a computer
 * (``Places``).  Does NOT boot Python — that's
 * the service's job (see the lifecycle docstring on
 * ``KohakuHostService``).
 *
 * Flow:
 *
 *   1. onCreate
 *     - Build the UI (status text + WebView) + the probe thread
 *
 *      onStart, each time the app becomes visible
 *     - ``startForegroundService(KohakuHostService)`` — kicks off
 *       Python boot + notification on the service side, also when
 *       the system ended the service while the app was away
 *     - The probe thread polls the service's port file + hits
 *       ``/healthz``; once 200, ``loadFrontend(port)``, unless this
 *       very host is on the page already
 *     - While a computer is in use, none of this: its page needs
 *       nothing that runs on the phone
 *
 *   2. onNewIntent — handles ``ktconnect://`` deep links (the
 *      activity is ``singleTop`` per the manifest so re-entries
 *      hit here instead of stacking).
 *
 *   3. onDestroy — tears down WebView + probe thread.  Does NOT
 *      shut Python down; the host keeps running so the
 *      foreground notification accurately reflects "host live".
 *      The host stops only when the user actively swipes the app
 *      from Recents (KohakuHostService.onTaskRemoved).
 *
 * Deep-link ack: ``window.KohakuBridge.ackConnectUri()`` from JS
 * stops the URI replay loop.  Vue's ``useConnectIntent.consume()``
 * calls the bridge as part of the consume step.
 *
 * What the page asks of the app (``platform/device/phoneApp.js``):
 *
 *   ``KohakuBridge.place()``        where it is, see ``Places.toJson``
 *   ``KohakuBridge.nameComputer(name)``, ``.forgetComputer(address)``
 *   ``ktapp://computer?url=&name=`` open the page of a computer
 *   ``ktapp://phone?show=``         back to the KT on this phone, with
 *                                   ``#place=<show>`` in its address
 *   ``ktapp://share?text=``         the share sheet of the phone
 *
 * The bridge is in every frame of a page, so what moves the app is an
 * address instead: only the page itself can go to one, not a frame in it.
 */
package org.kohaku.terrarium;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.util.Log;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.File;
import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.file.Files;
import java.util.Arrays;

public class MainActivity extends Activity {
    private static final String TAG = "KtMainActivity";
    private static final String APP_SCHEME = "ktapp";
    private static final int CAMERA_ASKED = 1;
    // How long a computer may take to begin its page.
    private static final int COMPUTER_MS = 12_000;
    private static final int HOST_BOOT_POLL_MS = 250;
    // From here on the page says that it takes longer, and asks less often.
    private static final int HOST_BOOT_LONG_MS = 30_000;
    private static final int HOST_BOOT_LONG_POLL_MS = 1000;

    private static final int CONNECT_URI_REPLAY_INTERVAL_MS = 1500;
    private static final int CONNECT_URI_REPLAY_MAX_TRIES = 30;  // ~45s ceiling

    private WebView webView;
    private TextView statusView;
    private Button computerButton;
    private Places places;
    private PermissionRequest cameraRequest;
    // Stands before the status while the phone starts because a computer is lost.
    private String lostNote = "";
    // Added to the address of the phone's page when it loads next.
    private String phoneShow = "";
    private final Runnable computerLate = () -> loseComputer("no page in time");
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private HandlerThread probeThread;
    private Handler probeHandler;
    private File configDir;
    private File portFile;
    private String pendingConnectUri;
    private int connectUriReplayCount = 0;
    private boolean webViewLoaded = false;
    // When the host on the page wrote its port file; 0 for none.
    private volatile long shownHost = 0;
    private volatile boolean destroyed = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        configDir = new File(getFilesDir(), ".kohakuterrarium");
        configDir.mkdirs();
        portFile = new File(configDir, KohakuHostService.PORT_FILENAME);
        places = new Places(this);

        setupUi();

        probeThread = new HandlerThread("kt-host-probe");
        probeThread.start();
        probeHandler = new Handler(probeThread.getLooper());

        handleConnectIntent(getIntent());
        if (places.isAtComputer()) loadComputer(places.computer());
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (!places.isAtComputer()) beginPhone();
    }

    /** Start the host of this phone and show its page as soon as it answers. */
    private void beginPhone() {
        startHostService();
        probeHandler.removeCallbacksAndMessages(null);
        pollForHostReady();
    }

    @Override
    protected void onStop() {
        // onStart looks again.
        probeHandler.removeCallbacksAndMessages(null);
        // The system may end the app any time now.
        CookieManager.getInstance().flush();
        super.onStop();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleConnectIntent(intent);
    }

    @Override
    protected void onDestroy() {
        destroyed = true;
        mainHandler.removeCallbacksAndMessages(null);
        if (probeHandler != null) {
            probeHandler.removeCallbacksAndMessages(null);
        }
        if (probeThread != null) {
            probeThread.quitSafely();
            probeThread = null;
            probeHandler = null;
        }
        if (webView != null) {
            webView.destroy();
            webView = null;
        }
        statusView = null;
        computerButton = null;
        super.onDestroy();
    }

    private void setupUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);

        statusView = new TextView(this);
        statusView.setText(words("host_starting"));
        statusView.setPadding(48, 96, 48, 16);
        root.addView(statusView);

        computerButton = new Button(this);
        computerButton.setAllCaps(false);
        computerButton.setVisibility(View.GONE);
        computerButton.setOnClickListener((view) -> openComputer(places.computer(), null));
        LinearLayout.LayoutParams buttonParams = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        );
        buttonParams.setMargins(40, 16, 40, 16);
        root.addView(computerButton, buttonParams);

        webView = new WebView(this);
        webView.setVisibility(View.GONE);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(PermissionRequest request) {
                mainHandler.post(() -> answerCamera(request));
            }
        });
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return request.isForMainFrame()
                    && leavesPage(view.getUrl(), request.getUrl(), request.isRedirect());
            }

            @Override
            public void onPageCommitVisible(WebView view, String url) {
                super.onPageCommitVisible(view, url);
                if (destroyed || !places.isAtComputer()) return;
                mainHandler.removeCallbacks(computerLate);
                places.movedTo(url);
                showPage();
            }

            @Override
            public void onReceivedError(
                WebView view, WebResourceRequest request, WebResourceError error
            ) {
                super.onReceivedError(view, request, error);
                String why = String.valueOf(error.getDescription());
                // Aborted: another page was asked for before this one came.
                if (request.isForMainFrame() && !why.contains("ERR_ABORTED")
                    && !places.isPhone(request.getUrl().toString())) {
                    loseComputer(why);
                }
            }

            @Override
            public void onReceivedHttpError(
                WebView view, WebResourceRequest request, WebResourceResponse answer
            ) {
                super.onReceivedHttpError(view, request, answer);
                // A tunnel answers so while its computer is away.
                if (request.isForMainFrame() && answer.getStatusCode() >= 500) {
                    loseComputer("status " + answer.getStatusCode());
                }
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                // Written by itself only after half a minute, and the pairing with a computer is in it.
                CookieManager.getInstance().flush();
                if (destroyed || webView == null || !places.isPhone(url)) return;
                webViewLoaded = true;
                replayConnectUri();
            }
        });
        webView.addJavascriptInterface(new JsBridge(), "KohakuBridge");

        LinearLayout.LayoutParams webParams = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            0,
            1.0f
        );
        root.addView(webView, webParams);
        setContentView(root);
    }

    /** One of ``res/values/kohaku_words.xml`` in the language of the phone. */
    private String words(String name, Object... values) {
        // The class R of the build has a package of its own, which Briefcase names.
        return getString(
            getResources().getIdentifier(name, "string", getPackageName()), values
        );
    }

    private void startHostService() {
        Intent serviceIntent = new Intent(this, KohakuHostService.class);
        // minSdk = 26, so startForegroundService is available.
        startForegroundService(serviceIntent);
    }

    private void pollForHostReady() {
        final long longFrom = System.currentTimeMillis() + HOST_BOOT_LONG_MS;
        Runnable check = new Runnable() {
            @Override
            public void run() {
                if (destroyed) return;
                final long host = portFile.lastModified();
                int port = readBoundPort();
                if (port > 0 && probeHost(port)) {
                    final int boundPort = port;
                    mainHandler.post(() -> {
                        if (destroyed || places.isAtComputer() || host == shownHost) return;
                        shownHost = host;
                        loadFrontend(boundPort);
                    });
                    return;
                }
                final boolean down = KohakuHostService.hostDown;
                final boolean late = System.currentTimeMillis() > longFrom;
                mainHandler.post(() -> {
                    if (destroyed || statusView == null) return;
                    statusView.setText(
                        lostNote + words(down ? "host_down" : late ? "host_late" : "host_starting")
                    );
                    if (down) offerComputer();
                });
                Handler handler = probeHandler;
                if (!destroyed && handler != null) {
                    handler.postDelayed(this,
                        down || late ? HOST_BOOT_LONG_POLL_MS : HOST_BOOT_POLL_MS);
                }
            }
        };
        Handler handler = probeHandler;
        if (!destroyed && handler != null) {
            handler.postDelayed(check, HOST_BOOT_POLL_MS);
        }
    }

    private int readBoundPort() {
        if (portFile == null || !portFile.exists()) return 0;
        try {
            String contents = new String(
                Files.readAllBytes(portFile.toPath())
            ).trim();
            return Integer.parseInt(contents);
        } catch (IOException | NumberFormatException e) {
            return 0;
        }
    }

    private boolean probeHost(int port) {
        try {
            URL url = new URL("http://127.0.0.1:" + port + "/healthz");
            HttpURLConnection conn = (HttpURLConnection) url.openConnection();
            conn.setConnectTimeout(500);
            conn.setReadTimeout(1000);
            try {
                return conn.getResponseCode() == 200;
            } finally {
                conn.disconnect();
            }
        } catch (Exception e) {
            return false;
        }
    }

    private void loadFrontend(int port) {
        if (destroyed || isDestroyed() || webView == null || statusView == null) return;
        places.setPhone("http://127.0.0.1:" + port);
        showPage();
        String show = phoneShow.isEmpty() ? "" : "#place=" + Uri.encode(phoneShow);
        phoneShow = "";
        webView.loadUrl("http://127.0.0.1:" + port + "/" + show);
    }

    private void showPage() {
        statusView.setVisibility(View.GONE);
        computerButton.setVisibility(View.GONE);
        webView.setVisibility(View.VISIBLE);
    }

    private void showStatus(String text) {
        webView.setVisibility(View.GONE);
        computerButton.setVisibility(View.GONE);
        statusView.setText(text);
        statusView.setVisibility(View.VISIBLE);
    }

    /** A button to the computer used last, while the phone has no page to offer it. */
    private void offerComputer() {
        if (places.computer().isEmpty()) return;
        computerButton.setText(words("computer_open", places.computerName()));
        computerButton.setVisibility(View.VISIBLE);
    }

    // ── from one KohakuTerrarium to another ──────────────────────────

    private void openComputer(String address, String name) {
        if (destroyed || webView == null || !places.goToComputer(address, name)) return;
        probeHandler.removeCallbacksAndMessages(null);
        loadComputer(address);
    }

    private void loadComputer(String address) {
        shownHost = 0;
        showStatus(words("computer_connecting", places.computerName()));
        mainHandler.removeCallbacks(computerLate);
        mainHandler.postDelayed(computerLate, COMPUTER_MS);
        webView.loadUrl(address);
    }

    /** The computer gives no page: show the phone's own, which says so and offers both. */
    private void loseComputer(String why) {
        if (destroyed || webView == null || !places.isAtComputer()) return;
        Log.i(TAG, "the computer gives no page: " + why);
        places.lose();
        lostNote = words("computer_lost", places.computerName()) + "\n\n";
        leaveComputer();
        offerComputer();
    }

    private void openPhone(String show) {
        if (destroyed || webView == null) return;
        boolean here = !places.isAtComputer();
        places.goToPhone();
        if (here) return;
        phoneShow = show == null ? "" : show;
        lostNote = "";
        leaveComputer();
    }

    private void leaveComputer() {
        mainHandler.removeCallbacks(computerLate);
        webView.stopLoading();
        shownHost = 0;
        showStatus(lostNote + words("host_starting"));
        beginPhone();
    }

    /** What the page asks of the app; true when ``target`` is not to load in its place. */
    private boolean leavesPage(String page, Uri target, boolean redirected) {
        String address = target.toString();
        boolean asked = APP_SCHEME.equals(target.getScheme());
        if (asked && "phone".equals(target.getHost())) {
            openPhone(target.getQueryParameter("show"));
        } else if (asked && places.isPhone(page)) {
            if ("computer".equals(target.getHost())) {
                openComputer(target.getQueryParameter("url"), target.getQueryParameter("name"));
            } else if ("share".equals(target.getHost())) {
                share(target.getQueryParameter("text"));
            } else if ("paste".equals(target.getHost())) {
                giveClipboard();
            }
        }
        if (asked) return true;
        // The login page in front of a tunnel comes by redirect and leads back.
        if (places.isOwn(address) || redirected || !places.isOwn(page)) return false;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, target));
        } catch (ActivityNotFoundException e) {
            Log.w(TAG, "no app opens " + target.getScheme());
        }
        return true;
    }

    private void share(String text) {
        if (text == null || text.isEmpty()) return;
        Intent send = new Intent(Intent.ACTION_SEND)
            .setType("text/plain")
            .putExtra(Intent.EXTRA_TEXT, text);
        startActivity(Intent.createChooser(send, null));
    }

    /** Hand the text of the clipboard to the page, which cannot read it by itself. */
    private void giveClipboard() {
        ClipData held = getSystemService(ClipboardManager.class).getPrimaryClip();
        CharSequence text = held == null || held.getItemCount() == 0
            ? "" : held.getItemAt(0).coerceToText(this);
        webView.evaluateJavascript(
            "window.dispatchEvent(new CustomEvent('kt-clipboard', { detail: "
                + jsString(String.valueOf(text)) + " }))",
            null
        );
    }

    // ── the camera, for the code a computer shows ────────────────────

    /** Give the camera to the phone's own page, once the user lets the app have it. */
    private void answerCamera(PermissionRequest request) {
        boolean camera = Arrays.asList(request.getResources())
            .contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE);
        if (destroyed || !camera || !places.isPhone(request.getOrigin().toString())) {
            request.deny();
        } else if (checkSelfPermission(Manifest.permission.CAMERA)
            == PackageManager.PERMISSION_GRANTED) {
            grantCamera(request);
        } else {
            cameraRequest = request;
            requestPermissions(new String[] {Manifest.permission.CAMERA}, CAMERA_ASKED);
        }
    }

    private static void grantCamera(PermissionRequest request) {
        request.grant(new String[] {PermissionRequest.RESOURCE_VIDEO_CAPTURE});
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] asked, int[] answers) {
        super.onRequestPermissionsResult(code, asked, answers);
        if (code != CAMERA_ASKED || cameraRequest == null) return;
        boolean allowed = answers.length > 0
            && answers[0] == PackageManager.PERMISSION_GRANTED;
        if (allowed) grantCamera(cameraRequest);
        else cameraRequest.deny();
        cameraRequest = null;
    }

    private void handleConnectIntent(Intent intent) {
        if (intent == null) return;
        Uri data = intent.getData();
        if (data == null) return;
        if (!"ktconnect".equalsIgnoreCase(data.getScheme())) return;
        pendingConnectUri = data.toString();
        connectUriReplayCount = 0;  // fresh URI → reset retry counter
        // The phone's own page takes the link.
        webViewLoaded = webViewLoaded && !places.isAtComputer();
        openPhone("");
        replayConnectUri();
    }

    private void replayConnectUri() {
        if (destroyed || pendingConnectUri == null || webView == null) return;
        if (!webViewLoaded) return;
        if (connectUriReplayCount >= CONNECT_URI_REPLAY_MAX_TRIES) {
            // Capped retries — Vue side never acked.  Most likely
            // the user navigated away from the host-picker route
            // before consuming the URI.  Drop it instead of
            // dispatching forever.
            Log.w(TAG, "connect URI replay timed out after "
                + CONNECT_URI_REPLAY_MAX_TRIES + " tries; dropping");
            pendingConnectUri = null;
            return;
        }
        connectUriReplayCount += 1;
        String js =
            "(function(){" +
            "  window.__KT_PENDING_CONNECT_URI = " +
            jsString(pendingConnectUri) +
            ";" +
            "  window.dispatchEvent(new Event('kt-connect-uri'));" +
            "})();";
        webView.evaluateJavascript(js, null);
        // Vue's host-picker listener may not be mounted yet;
        // keep replaying (capped) until JS calls
        // KohakuBridge.ackConnectUri() or we hit the ceiling.
        mainHandler.postDelayed(
            this::replayConnectUri, CONNECT_URI_REPLAY_INTERVAL_MS
        );
    }

    private static String jsString(String value) {
        return "\"" + value
            .replace("\\", "\\\\")
            .replace("\"", "\\\"")
            .replace("\n", "\\n")
            .replace("\r", "\\r") + "\"";
    }

    private final class JsBridge {
        @JavascriptInterface
        public String place() {
            return places.toJson();
        }

        @JavascriptInterface
        public void nameComputer(String name) {
            mainHandler.post(() -> places.setName(name));
        }

        @JavascriptInterface
        public void forgetComputer(String address) {
            mainHandler.post(() -> places.forget(address));
        }

        @JavascriptInterface
        public void ackConnectUri() {
            mainHandler.post(() -> {
                if (destroyed) return;
                pendingConnectUri = null;
                Log.i(TAG, "JS acked connect URI; stopping replay");
            });
        }
    }
}
