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
 * What the page asks of the app (``platform/device/phoneApp.js``); only the
 * page itself can, see ``PageBridge``:
 *
 *   ``KohakuBridge.place()``        where it is, see ``Places.toJson``
 *   ``KohakuBridge.nameComputer(name)``, ``.forgetComputer(address)``
 *   ``KohakuBridge.ground(colour)`` the ground of its bar, see ``Look``
 *   ``KohakuBridge.saveBegin``, ``.savePart``, ``.saveEnd``, ``.saveUrl``
 *                                   a file for Downloads, see ``Saves``
 *   ``KohakuBridge.hand(what, json)``
 *                                   the rest of the phone, see ``AtHand``
 *   ``KohakuBridge.licences()``     the programs in the app, as JSON
 *   ``ktapp://computer?url=``       open the page of a computer
 *   ``ktapp://over?address=&path=`` go on at another address of this one
 *   ``ktapp://phone?show=``         back to the KT on this phone, with
 *                                   ``#place=<show>`` in its address
 *   ``ktapp://share?text=``         the share sheet of the phone
 *
 * A frame in the page has ``KohakuBridge.saveBegin``, ``.savePart`` and
 * ``.saveEnd``, and ``.saveUrl`` for ``data:``: it saves what it made itself.
 */
package org.kohaku.terrarium;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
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

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class MainActivity extends Activity {
    private static final String TAG = "KtMainActivity";
    private static final String APP_SCHEME = "ktapp";
    private static final int CAMERA_ASKED = 1;
    // Written by ``packaging/android/programs/build.py``.
    private static final String LICENCES = "sandbox/bin/licences.json";
    // How long a computer may take to begin its page.
    private static final int COMPUTER_MS = 12_000;
    // Marks an answer the app gave a page itself, and what an address says to everybody.
    private static final String FROM_APP = "X-KT-App";
    private static final String KNOWN_PATH = "/healthz";
    private static final int HOST_BOOT_POLL_MS = 250;
    // From here on the page says that it takes longer, and asks less often.
    private static final int HOST_BOOT_LONG_MS = 30_000;
    private static final int HOST_BOOT_LONG_POLL_MS = 1000;

    private static final int CONNECT_URI_REPLAY_INTERVAL_MS = 1500;
    private static final int CONNECT_URI_REPLAY_MAX_TRIES = 30;  // ~45s ceiling

    private WebView webView;
    private TextView statusView;
    private Button statusButton;
    private Places places;
    private final PageBridge pageBridge = new PageBridge();
    private Look look;
    private Saves saves;
    private FilePicker files;
    private AtHand atHand;
    private PermissionRequest cameraRequest;
    // Stands before the status while the phone starts because a computer is lost.
    private String lostNote = "";
    // Added to the address of the phone's page when it loads next.
    private String phoneShow = "";
    // That of the address the page of a computer comes from.
    private final KeptProof pageProof = new KeptProof(SystemClock::elapsedRealtime);
    private final ByCode byCode = new ByCode();
    private final ConnectivityManager.NetworkCallback networks =
        new ConnectivityManager.NetworkCallback() {
            @Override
            public void onAvailable(Network network) {
                pageProof.beginsAnew();
            }

            @Override
            public void onLost(Network network) {
                pageProof.beginsAnew();
            }

            @Override
            public void onLinkPropertiesChanged(Network network, LinkProperties now) {
                pageProof.beginsAnew();
            }
        };
    private final Runnable computerLate = () -> loseComputer("no page in time");
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private HandlerThread probeThread;
    private Handler probeHandler;
    private File configDir;
    private File portFile;
    private String pendingConnectUri;
    private int connectUriReplayCount = 0;
    private boolean webViewLoaded = false;
    // The page that comes next is of another KohakuTerrarium: Back does not lead to this one.
    private boolean pageMoves = false;
    // Goes up with each search for the computer and each page of it: an older search is over.
    private volatile int reaching = 0;
    // An address of the computer is being looked for: nothing of it loads yet.
    private boolean searching = false;
    // When the host on the page wrote its port file; 0 for none.
    private volatile long shownHost = 0;
    private volatile boolean destroyed = false;
    private PlaceSheet placeSheet;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        configDir = new File(getFilesDir(), ".kohakuterrarium");
        configDir.mkdirs();
        portFile = new File(configDir, KohakuHostService.PORT_FILENAME);
        Listed.begin(this);
        places = new Places(this);
        saves = new Saves(this, places);
        files = new FilePicker(this);

        atHand = new AtHand(this, new AtHand.Page() {
            @Override
            public void goTo(String kt) {
                if (Kt.PHONE.equals(kt)) openPhone("");
                else if (!places.isAtComputer() || !kt.equals(places.computer())) {
                    openComputer(kt);
                }
            }

            @Override
            public void showPlaces() {
                MainActivity.this.showPlaces();
            }

            @Override
            public void run(String script) {
                if (!destroyed && webView != null) webView.evaluateJavascript(script, null);
            }
        });

        getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(networks);
        setupUi();

        probeThread = new HandlerThread("kt-host-probe");
        probeThread.start();
        probeHandler = new Handler(probeThread.getLooper());

        handleConnectIntent(getIntent());
        // One that is made anew after the system ended it has done this already.
        if (savedInstanceState == null) atHand.take(getIntent());
        if (places.isAtComputer() && !pageMoves) reachComputer();
        OldLists.take(getApplicationContext(), atHand::listed);
    }

    @Override
    protected void onStart() {
        super.onStart();
        atHand.inFront(true);
        if (!places.isAtComputer()) beginPhone();
    }

    /** Start the host of this phone and show its page as soon as it answers. */
    private void beginPhone() {
        probeHandler.removeCallbacksAndMessages(null);
        if (saysTooOld()) return;
        String refusal = Pythons.refusal(this);
        if (!refusal.isEmpty()) {
            showStatus(lostNote + refusal);
            offerComputer();
            return;
        }
        startHostService();
        pollForHostReady();
    }

    @Override
    protected void onStop() {
        // onStart looks again.
        probeHandler.removeCallbacksAndMessages(null);
        // The system may end the app any time now.
        CookieManager.getInstance().flush();
        atHand.inFront(false);
        super.onStop();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleConnectIntent(intent);
        atHand.take(intent);
    }

    @Override
    public void onConfigurationChanged(Configuration now) {
        super.onConfigurationChanged(now);
        look.followPhone();
    }

    /**
     * A page or a sheet of the page is left first, as in a browser; what stands before a
     * computer, such as its pairing, is left for the phone.
     */
    @Override
    public void onBackPressed() {
        boolean onPage = webView != null && webView.getVisibility() == View.VISIBLE;
        if (onPage && places.isAtComputer()
            && !(places.isLetIn() && places.isOwn(webView.getUrl()))) openPhone("");
        else if (onPage && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onActivityResult(int asked, int result, Intent data) {
        if (files.onResult(asked, result, data) || atHand.onResult(asked, result, data)) return;
        super.onActivityResult(asked, result, data);
    }

    @Override
    protected void onDestroy() {
        if (atHand != null) atHand.end();
        destroyed = true;
        if (placeSheet != null) placeSheet.close();
        getSystemService(ConnectivityManager.class).unregisterNetworkCallback(networks);
        saves.close();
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
        statusButton = null;
        super.onDestroy();
    }

    private void setupUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);

        statusView = new TextView(this);
        statusView.setText(words("host_starting"));
        statusView.setPadding(48, 96, 48, 16);
        root.addView(statusView);

        statusButton = new Button(this);
        statusButton.setAllCaps(false);
        statusButton.setVisibility(View.GONE);
        LinearLayout.LayoutParams buttonParams = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        );
        buttonParams.setMargins(40, 16, 40, 16);
        root.addView(statusButton, buttonParams);

        webView = new WebView(this);
        webView.setVisibility(View.GONE);
        // The page shows itself what a keyboard is on; Android would lay a grey over all of it.
        webView.setDefaultFocusHighlightEnabled(false);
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

            @Override
            public boolean onShowFileChooser(
                WebView view, ValueCallback<Uri[]> answer, FileChooserParams field
            ) {
                files.ask(answer, field);
                return true;
            }
        });
        webView.setDownloadListener((url, agent, disposition, type, length) ->
            saves.url(url, "", disposition, type));
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                if (!request.isForMainFrame()) return false;
                boolean leaves =
                    leavesPage(view.getUrl(), request.getUrl(), request.isRedirect());
                if (!leaves) places.loads();
                return leaves;
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(
                WebView view, WebResourceRequest request
            ) {
                Uri asked = request.getUrl();
                if (places.isOwn(asked.toString())) {
                    WebResourceResponse given = Given.answer(MainActivity.this, asked);
                    if (given != null) return given;
                }
                if (KNOWN_PATH.equals(asked.getPath())) return null;
                String address = Places.originOf(asked.toString());
                final int mine = reaching;
                if (isProven(address)) return null;
                // The page takes this for a computer that does not answer.
                if (!request.isForMainFrame()) return Unreached.answer();
                mainHandler.post(() -> pageNotProven(address, mine));
                Map<String, String> headers = new HashMap<>();
                headers.put("Cache-Control", "no-store");
                headers.put(FROM_APP, "not proven");
                return new WebResourceResponse("text/plain", "utf-8", 503, "Not Proven",
                    headers, new ByteArrayInputStream(new byte[0]));
            }

            @Override
            public void onPageStarted(WebView view, String url, Bitmap icon) {
                super.onPageStarted(view, url, icon);
                atHand.arrived(
                    places.isPhone(url) ? Kt.PHONE : places.isOwn(url) ? places.computer() : ""
                );
            }

            @Override
            public void onPageCommitVisible(WebView view, String url) {
                super.onPageCommitVisible(view, url);
                // The page of before is not what the user waits for.
                if (destroyed || !places.isAtComputer() || searching || isLeft(url)) return;
                mainHandler.removeCallbacks(computerLate);
                byCode.shows(url);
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
                    && !places.isPhone(request.getUrl().toString())
                    && !searching && !isLeft(request.getUrl().toString())) {
                    loseComputer(why);
                }
            }

            @Override
            public void onReceivedHttpError(
                WebView view, WebResourceRequest request, WebResourceResponse answer
            ) {
                super.onReceivedHttpError(view, request, answer);
                if (request.isForMainFrame() && answer.getStatusCode() == LetIn.STRANGER
                    && asksToPair(request.getUrl().toString())) {
                    pageProof.beginsAnew();
                    reachComputer();
                    return;
                }
                if (request.isForMainFrame() && places.isOwn(request.getUrl().toString())) {
                    places.refuses(answer.getStatusCode());
                }
                Map<String, String> headers = answer.getResponseHeaders();
                boolean own = headers != null && headers.containsKey(FROM_APP);
                // A tunnel answers so while its computer is away.
                if (request.isForMainFrame() && answer.getStatusCode() >= 500 && !own
                    && !searching && !isLeft(request.getUrl().toString())) {
                    loseComputer("status " + answer.getStatusCode());
                }
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                if (pageMoves && places.isOwn(url)) {
                    pageMoves = false;
                    view.clearHistory();
                }
                places.shows(url);
                // Written by itself only after half a minute, and the pairing with a computer is in it.
                CookieManager.getInstance().flush();
                if (destroyed || webView == null || !places.isPhone(url)) return;
                webViewLoaded = true;
                replayConnectUri();
            }
        });
        pageBridge.connect(webView, new ForPage(), new ForFrames());

        LinearLayout.LayoutParams webParams = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            0,
            1.0f
        );
        root.addView(webView, webParams);
        look = new Look(this, root, statusView, statusButton);
        setContentView(root);
    }

    private String words(String name, Object... values) {
        return Words.of(this, name, values);
    }

    /** The page did not load: go on at another address, or say why there is none. */
    private void pageNotProven(String address, int asked) {
        if (destroyed || asked != reaching || searching || !places.isAtComputer()
            || isLeft(address)) return;
        if (Reach.mayShow(this, address)) loseComputer("no proof in time");
        else reachComputer();
    }

    /**
     * Whether a page may load from ``address``, whichever page asks and wherever the app is
     * going; not on the main thread.
     */
    private boolean isProven(String address) {
        if (!Proof.isNeeded(address)) return true;
        String computer = Reach.ownerOf(getApplicationContext(), address);
        return computer.isEmpty() || pageProof.holds(address, () ->
            Kt.isTheOne(getApplicationContext(), computer, address, byCode.proofMs()));
    }

    /**
     * Whether the page of ``address`` asks a phone to pair that was paired there: a code typed
     * into it would not get there without a proof, so the app says what is the matter.
     */
    private boolean asksToPair(String address) {
        return places.isAtComputer() && !searching && places.isOwn(address)
            && !Reach.mayShow(this, Places.originOf(address));
    }

    /** Whether ``address`` is one of a computer that the app is not at any more. */
    private boolean isLeft(String address) {
        return !places.isOwn(address)
            && Reach.isLeft(this, places.at(), Places.originOf(address));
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
                    if (destroyed || statusView == null || places.isAtComputer()) return;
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
        pageMoves = true;
        webView.setBackgroundColor(look.ground());
        webView.loadUrl("http://127.0.0.1:" + port + "/" + show);
    }

    private void showPage() {
        statusView.setVisibility(View.GONE);
        statusButton.setVisibility(View.GONE);
        webView.setVisibility(View.VISIBLE);
    }

    private void showStatus(String text) {
        webView.setVisibility(View.GONE);
        statusButton.setVisibility(View.GONE);
        statusView.setText(text);
        statusView.setVisibility(View.VISIBLE);
    }

    /** A button to the computer used last, while the phone has no page to offer it. */
    private void offerComputer() {
        if (places.computer().isEmpty()) return;
        offer(
            words("computer_open", places.computerName()),
            () -> openComputer(places.computer())
        );
    }

    private void offer(String text, Runnable what) {
        statusButton.setText(text);
        statusButton.setOnClickListener((view) -> what.run());
        statusButton.setVisibility(View.VISIBLE);
    }

    /** True where no page can be shown: the screen then says what to update. */
    private boolean saysTooOld() {
        if (!BrowserPart.isTooOld(webView)) return false;
        String name = BrowserPart.name(this);
        showStatus(words("browser_old", name));
        offer(words("browser_update", name), () -> BrowserPart.openStore(this));
        return true;
    }

    // ── from one KohakuTerrarium to another ──────────────────────────

    private void openComputer(String address) {
        if (destroyed || webView == null || !places.goToComputer(address)) return;
        probeHandler.removeCallbacksAndMessages(null);
        if (ByCode.isIn(address)) {
            Reach.pairsAnew(this, places.computer());
            pageProof.beginsAnew();
            places.use(places.computer());
            loadComputer(address);
        } else {
            reachComputer();
        }
    }

    /** The list of places over the page of a computer; that of the phone has one of its own. */
    private void showPlaces() {
        boolean shown = placeSheet != null && placeSheet.isShowing();
        if (destroyed || shown || !places.isAtComputer()) return;
        placeSheet = new PlaceSheet(this, places.computer(), look.ground(), new PlaceSheet.Chosen() {
            @Override
            public void open(String kt) {
                if (Kt.PHONE.equals(kt)) openPhone("chosen");
                else openComputer(kt);
            }

            @Override
            public void add() {
                openPhone("add");
            }

            @Override
            public void remove(String kt) {
                if (kt.equals(places.computer())) openPhone("list");
                forgetComputer(kt);
            }
        });
        placeSheet.show();
    }

    /** The user removed ``kt``: nothing of it stays in the app. */
    private void forgetComputer(String kt) {
        Listed.change(this, (all) -> all.remove(kt));
        places.forget(kt);
        Logins.forget(getApplicationContext(), kt);
        Reach.forget(this, kt);
        if (Kt.isKnown(this, kt)) {
            PushDoor.end(this, kt);
            People.forget(this, kt);
            Member.leave(this, kt);
            Kt.forget(this, kt);
        }
        atHand.listed();
    }

    /** Show the computer at the first of its addresses that answers. */
    private void reachComputer() {
        final String computer = places.computer();
        final List<String> all = Reach.of(this, computer).inOrder();
        if (all.size() < 2 && !Proof.isNeeded(all.get(0))) {
            places.use(all.get(0));
            loadComputer(all.get(0));
            return;
        }
        showStatus(words("computer_connecting", places.computerName()));
        final int mine = ++reaching;
        searching = true;
        new Thread(() -> {
            Reach.Found found = Reach.find(getApplicationContext(), computer, "");
            mainHandler.post(() -> {
                if (destroyed || mine != reaching || !places.isAtComputer()
                    || !computer.equals(places.computer())) return;
                searching = false;
                Addresses now = Reach.of(this, computer);
                boolean none = found.address.isEmpty();
                String address = none ? now.now() : found.address;
                if (none && !Reach.mayShow(this, address)) {
                    loseComputer("no address of it proves itself", found.unpaired);
                    return;
                }
                // Without an answer the page itself says what is in the way.
                places.use(address);
                loadComputer(address);
            });
        }, "kt-reach").start();
    }

    /** Go on with the computer on the page at another of its addresses. */
    private void changeOver(String address, String path) {
        final String computer = places.computer();
        if (address == null || searching || !Reach.of(this, computer).leadsTo(address)) return;
        final int mine = ++reaching;
        new Thread(() -> {
            boolean good = Kt.isTheOne(getApplicationContext(), computer, address);
            mainHandler.post(() -> {
                if (!good || destroyed || mine != reaching || !places.use(address)) return;
                loadComputer(path != null && path.startsWith("/") ? address + path : address);
            });
        }, "kt-reach").start();
    }

    private void loadComputer(String address) {
        if (saysTooOld()) return;
        reaching++;
        searching = false;
        shownHost = 0;
        showStatus(words("computer_connecting", places.computerName()));
        mainHandler.removeCallbacks(computerLate);
        byCode.loads(address);
        places.loads();
        mainHandler.postDelayed(computerLate, byCode.pageMs(COMPUTER_MS));
        pageMoves = true;
        // The login page of a tunnel may count on the white of a browser.
        webView.setBackgroundColor(Color.WHITE);
        webView.loadUrl(address);
    }

    /** The computer gives no page: show the phone's own, which says so and offers both. */
    private void loseComputer(String why) {
        loseComputer(why, false);
    }

    private void loseComputer(String why, boolean unpaired) {
        if (destroyed || webView == null || !places.isAtComputer()) return;
        Log.i(TAG, "the computer gives no page: " + why);
        places.lose(unpaired);
        String said = unpaired ? "computer_unpaired" : "computer_lost";
        lostNote = words(said, places.computerName()) + "\n\n";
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
        reaching++;
        searching = false;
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
        } else if (asked && "over".equals(target.getHost()) && places.isOwn(page)) {
            changeOver(target.getQueryParameter("address"), target.getQueryParameter("path"));
        } else if (asked && places.isPhone(page)) {
            if ("computer".equals(target.getHost())) {
                String to = target.getQueryParameter("url");
                if (ByCode.goes(to, places.isAtComputer())) {
                    openComputer(to);
                }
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
        boolean allowed = answers.length > 0
            && answers[0] == PackageManager.PERMISSION_GRANTED;
        if (code == FilePicker.CAMERA_ASKED) files.onCamera(allowed);
        atHand.onAsked(code);
        if (code != CAMERA_ASKED || cameraRequest == null) return;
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

    /** What a frame in the page may ask too, such as that of a Pearl. */
    private final class ForFrames {
        @JavascriptInterface
        public int saveBegin(String name, String type) {
            return saves.begin(name, type);
        }

        @JavascriptInterface
        public boolean savePart(int id, String base64) {
            return saves.part(id, base64);
        }

        @JavascriptInterface
        public void saveEnd(int id, boolean whole) {
            saves.end(id, whole);
        }

        @JavascriptInterface
        public void saveUrl(String address, String name) {
            saves.data(address, name);
        }
    }

    /** What only the page itself may ask: each call brings the word of ``PageBridge``. */
    private final class ForPage {
        private void ask(String word, Runnable what) {
            if (!pageBridge.isPage(word)) return;
            mainHandler.post(() -> {
                if (!destroyed) what.run();
            });
        }

        @JavascriptInterface
        public String place(String word) {
            return pageBridge.isPage(word) ? places.toJson() : "{}";
        }

        @JavascriptInterface
        public void nameComputer(String word, String name) {
            ask(word, () -> places.setName(name));
        }

        @JavascriptInterface
        public void forgetComputer(String word, String address) {
            ask(word, () -> {
                // The page of a computer removes none.
                if (!places.isAtComputer()) MainActivity.this.forgetComputer(Places.originOf(address));
            });
        }

        @JavascriptInterface
        public void ground(String word, String colour) {
            ask(word, () -> look.setGround(colour));
        }

        /** Data, or a file of the KohakuTerrarium on the page, fetched with the logins of the user. */
        @JavascriptInterface
        public void saveUrl(String word, String address, String name) {
            ask(word, () -> saves.url(address, name, "", ""));
        }

        @JavascriptInterface
        public String licences(String word) {
            if (!pageBridge.isPage(word)) return "[]";
            try (InputStream text = getAssets().open(LICENCES)) {
                byte[] bytes = new byte[text.available()];
                int read = 0;
                while (read < bytes.length) {
                    int more = text.read(bytes, read, bytes.length - read);
                    if (more < 0) break;
                    read += more;
                }
                return new String(bytes, 0, read, StandardCharsets.UTF_8);
            } catch (IOException e) {
                return "[]";
            }
        }

        /** Everything the page wants of the rest of the phone: see AtHand. */
        @JavascriptInterface
        public String hand(String word, String what, String json) {
            return pageBridge.isPage(word) ? atHand.hand(what, json) : "{}";
        }

        @JavascriptInterface
        public void ackConnectUri(String word) {
            ask(word, () -> {
                pendingConnectUri = null;
                Log.i(TAG, "JS acked connect URI; stopping replay");
            });
        }
    }
}
