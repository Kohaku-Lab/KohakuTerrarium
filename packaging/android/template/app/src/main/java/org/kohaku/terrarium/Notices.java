/*
 * KohakuTerrarium Android — the notifications of what a KohakuTerrarium tells.
 *
 * A message comes from the server (``api/push/notices.py``): through the push
 * service from a computer, in the process from the KohakuTerrarium of the
 * phone.  What is shown is the only thing kept: each notification carries its
 * message, so that an answer can be drawn into it.
 */
package org.kohaku.terrarium;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Person;
import android.app.RemoteInput;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Icon;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.service.notification.StatusBarNotification;
import android.util.Log;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

public final class Notices {
    private static final String TAG = "KtNotices";
    private static final int ID = 2;
    private static final String ASKS = "kt_asks";
    private static final String NEWS = "kt_news";
    private static final String WORKS = "kt_works";
    private static final String KT = "kt_of";
    private static final String MESSAGE = "kt_message";
    // What became of the answer; while there is one, the end of the question is no news.
    private static final String STATE = "kt_state";
    // Android shows three; one is for words.
    private static final int BUTTONS = 2;
    private static final long DONE_MS = 5_000;
    private static final long WORKS_MS = 6 * 60 * 60 * 1000L;
    static final int AMBER = 0xFFD4920A;

    private Notices() {}

    // ── what comes ───────────────────────────────────────────────────

    /** A message of the KohakuTerrarium on this phone; Python calls it. */
    public static void take(String text) {
        take(((AndroidPlatform) Python.getPlatform()).getApplication(), Kt.PHONE, text);
    }

    static void take(Context context, String kt, String text) {
        try {
            JSONObject message = new JSONObject(text);
            if ("close".equals(message.optString("do"))) close(context, kt, message.optString("id"));
            else show(context, kt, message);
        } catch (JSONException | RuntimeException e) {
            Log.e(TAG, "a message was not shown", e);
        }
        // The line is there again: what could not be sent before may go now.
        Errands.hurry(context);
        Glance.renew(context);
    }

    static NotificationManager manager(Context context) {
        return context.getSystemService(NotificationManager.class);
    }

    /** The kinds as the settings of Android name them, in the language of the phone. */
    static void makeKinds(Context context) {
        kind(context, ASKS, "kind_asks", NotificationManager.IMPORTANCE_HIGH);
        kind(context, NEWS, "kind_news", NotificationManager.IMPORTANCE_DEFAULT);
        kind(context, WORKS, "kind_works", NotificationManager.IMPORTANCE_LOW);
    }

    private static void kind(Context context, String id, String word, int importance) {
        manager(context).createNotificationChannel(
            new NotificationChannel(id, Words.of(context, word), importance)
        );
    }

    /** A message that comes once more, after its KohakuTerrarium was ended, makes no sound again. */
    private static void show(Context context, String kt, JSONObject message) {
        makeKinds(context);
        Bundle before = extrasOf(context, tagOf(kt, message));
        boolean again = before != null && message.optString("id").equals(idOf(before));
        // What became of the answer given here says more than the question.
        if (again && !before.getString(STATE, "").isEmpty()) return;
        post(context, kt, message, build(context, kt, message).setOnlyAlertOnce(again), "");
    }

    /**
     * Take away what is about ``id``, unless it tells of an answer of this phone. One that was
     * accepted ends by its own time: Android keeps one that goes right after typed words.
     */
    private static void close(Context context, String kt, String id) {
        for (StatusBarNotification shown : manager(context).getActiveNotifications()) {
            Bundle extras = shown.getNotification().extras;
            if (!kt.equals(extras.getString(KT)) || !id.equals(idOf(extras))) continue;
            if (extras.getString(STATE, "").isEmpty()) manager(context).cancel(shown.getTag(), ID);
        }
    }

    /** The page of ``kt`` is before the user: what only told something is seen with that. */
    static void leftBehind(Context context, String kt) {
        for (StatusBarNotification shown : manager(context).getActiveNotifications()) {
            Bundle extras = shown.getNotification().extras;
            boolean works = WORKS.equals(shown.getNotification().getChannelId());
            if (works && kt.equals(extras.getString(KT))) manager(context).cancel(shown.getTag(), ID);
        }
    }

    /** Take away those of ``kt`` with one of ``ids``, or without it those that ask nothing of ``scopes``. */
    static void clear(Context context, String kt, JSONArray ids, JSONArray scopes) {
        for (StatusBarNotification shown : manager(context).getActiveNotifications()) {
            Bundle extras = shown.getNotification().extras;
            if (!kt.equals(extras.getString(KT))) continue;
            JSONObject message = messageOf(extras);
            boolean read = message.optString("asks").isEmpty()
                && has(scopes, message.optString("scope"));
            if (read || has(ids, message.optString("id"))) {
                manager(context).cancel(shown.getTag(), ID);
            }
        }
    }

    /** ``[{id, scope, asks}]`` of all that ``kt`` shows here. */
    static JSONArray shownOf(Context context, String kt) throws JSONException {
        JSONArray found = new JSONArray();
        for (StatusBarNotification shown : manager(context).getActiveNotifications()) {
            Bundle extras = shown.getNotification().extras;
            if (!kt.equals(extras.getString(KT))) continue;
            JSONObject message = messageOf(extras);
            found.put(new JSONObject()
                .put("id", message.optString("id"))
                .put("scope", message.optString("scope"))
                .put("asks", message.optString("asks"))
                .put("at", shown.getPostTime()));
        }
        return found;
    }

    private static boolean has(JSONArray some, String one) {
        for (int at = 0; some != null && at < some.length(); at++) {
            if (one.equals(some.optString(at))) return true;
        }
        return false;
    }

    private static JSONObject messageOf(Bundle extras) {
        try {
            return new JSONObject(extras.getString(MESSAGE, "{}"));
        } catch (JSONException e) {
            return new JSONObject();
        }
    }

    private static String idOf(Bundle extras) {
        return messageOf(extras).optString("id");
    }

    // ── what became of an answer ─────────────────────────────────────

    /** The user has answered: the notification shows it, and that it is on its way. */
    static void sending(Context context, JSONObject about) {
        redraw(context, about, "sending", Words.of(context, "answer_sending"), 0);
    }

    /** ``status`` as in Errands, or ``held`` for ``machine``. */
    static void became(Context context, JSONObject about, String status, String machine) {
        String kt = about.optString("kt");
        String said;
        long ends = 0;
        switch (status) {
            case Errands.ACCEPTED:
                said = Words.of(context, "answer_given");
                ends = DONE_MS;
                break;
            case "held":
                said = Words.of(context, "answer_held", machine);
                break;
            case Errands.OPEN:
                said = Words.of(context, "answer_open");
                break;
            case Errands.WAITS:
                said = Kt.PHONE.equals(kt)
                    ? Words.of(context, "answer_sending") : Words.of(context, "answer_waits");
                break;
            default:
                said = Words.of(context, "answer_over");
        }
        redraw(context, about, status, said, ends);
    }

    private static void redraw(
        Context context, JSONObject about, String state, String line, long endsAfter
    ) {
        String kt = about.optString("kt");
        JSONObject message = about.optJSONObject("message");
        if (message == null) return;
        String tag = tagOf(kt, message);
        // Wiped away by the user since: that is the end of it.
        if (!state.equals("sending") && extrasOf(context, tag) == null) return;
        Notification.MessagingStyle talk = talk(context, kt, message);
        // Without a sender it is the user's own.
        String said = about.optString("said") + " · " + line;
        talk.addMessage(said, System.currentTimeMillis(), (CharSequence) null);
        Notification.Builder next = base(context, kt, message, ASKS)
            .setStyle(talk)
            .setOnlyAlertOnce(true);
        if (endsAfter > 0) next.setTimeoutAfter(endsAfter);
        post(context, kt, message, next, state);
    }

    /** What the notification ``tag`` carries; null when none is shown. */
    private static Bundle extrasOf(Context context, String tag) {
        for (StatusBarNotification shown : manager(context).getActiveNotifications()) {
            if (tag.equals(shown.getTag())) return shown.getNotification().extras;
        }
        return null;
    }

    // ── how it looks ─────────────────────────────────────────────────

    private static String tagOf(String kt, JSONObject message) {
        return kt + "|" + message.optString("tag", message.optString("id"));
    }

    private static void post(
        Context context, String kt, JSONObject message, Notification.Builder made, String state
    ) {
        Bundle own = new Bundle();
        own.putString(KT, kt);
        own.putString(MESSAGE, message.toString());
        own.putString(STATE, state);
        manager(context).notify(tagOf(kt, message), ID, made.addExtras(own).build());
    }

    private static Notification.Builder build(Context context, String kt, JSONObject message) {
        String kind = message.optString("kind", message.optString("asks").isEmpty() ? "" : "waits");
        switch (kind) {
            case "waits":
                return asking(context, kt, message);
            case "works":
                return working(context, kt, message);
            default:
                Notification.Builder news = base(context, kt, message, NEWS);
                if (!message.optString("says").isEmpty() && !message.optString("who").isEmpty()) {
                    return news.setStyle(talk(context, kt, message));
                }
                String body = message.optString("body");
                return news.setContentTitle(message.optString("title")).setContentText(body)
                    .setStyle(new Notification.BigTextStyle().bigText(body));
        }
    }

    private static Notification.Builder base(
        Context context, String kt, JSONObject message, String kind
    ) {
        String place = Door.placeOf(message.optJSONArray("place"));
        // On a locked phone Android shows only this, where the user hides the rest.
        Notification hidden = new Notification.Builder(context, kind)
            .setSmallIcon(Words.id(context, "drawable", "kt_notice"))
            .setColor(AMBER)
            .setContentTitle(Words.of(context, ASKS.equals(kind) ? "hidden_asks" : "hidden_news"))
            .build();
        Notification.Builder made = new Notification.Builder(context, kind)
            .setSmallIcon(Words.id(context, "drawable", "kt_notice"))
            .setColor(AMBER)
            .setContentIntent(Door.pending(context, kt, place, ""))
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setPublicVersion(hidden)
            .setAutoCancel(true);
        double at = message.optDouble("at", 0);
        if (at > 0) made.setWhen((long) (at * 1000)).setShowWhen(true);
        String person = People.shortcutOf(context, kt, message);
        if (person != null) made.setShortcutId(person);
        return made;
    }

    /** The creature and what it says, as Android shows a conversation. */
    private static Notification.MessagingStyle talk(
        Context context, String kt, JSONObject message
    ) {
        String who = message.optString("who", message.optString("title"));
        String session = message.optString("session");
        String says = message.optString("says", message.optString("body")) + options(message);
        double at = message.optDouble("at", 0);
        long when = at > 0 ? (long) (at * 1000) : System.currentTimeMillis();
        boolean several = !session.isEmpty() && !session.equals(who);
        String you = Words.of(context, "you");
        if (Build.VERSION.SDK_INT < 28) {
            Notification.MessagingStyle plain = new Notification.MessagingStyle(you);
            if (several) plain.setConversationTitle(session);
            return plain.addMessage(says, when, who);
        }
        Person.Builder asker = new Person.Builder().setName(who).setKey(kt + "|" + who);
        Icon face = People.faceOf(context, kt, who);
        if (face != null) asker.setIcon(face);
        Notification.MessagingStyle talk =
            new Notification.MessagingStyle(new Person.Builder().setName(you).build());
        if (several) talk.setConversationTitle(session).setGroupConversation(true);
        return talk.addMessage(says, when, asker.build());
    }

    /** The options that have no button, numbered: a typed number is an answer. */
    private static String options(JSONObject message) {
        JSONObject ask = message.optJSONObject("ask");
        JSONArray all = ask == null ? null : ask.optJSONArray("options");
        if (all == null || all.length() <= BUTTONS) return "";
        StringBuilder lines = new StringBuilder();
        for (int at = 0; at < all.length(); at++) {
            JSONArray one = all.optJSONArray(at);
            lines.append('\n').append(one.optString(0)).append(". ").append(one.optString(1));
        }
        if (ask.optBoolean("more")) lines.append("\n…");
        // Closed, Android shows the first line and cuts it to have room for its dots.
        return "\u2003" + lines;
    }

    private static Notification.Builder asking(Context context, String kt, JSONObject message) {
        Notification.Builder made = base(context, kt, message, ASKS)
            .setCategory(Notification.CATEGORY_MESSAGE);
        if (message.optString("says").isEmpty()) {
            return made.setContentTitle(message.optString("title"))
                .setContentText(message.optString("body"));
        }
        made.setStyle(talk(context, kt, message));
        JSONObject ask = message.optJSONObject("ask");
        if (ask == null) return made;
        JSONArray options = ask.optJSONArray("options");
        int count = options == null ? 0 : options.length();
        for (int at = 0; count <= BUTTONS && at < count; at++) {
            JSONArray one = options.optJSONArray(at);
            Intent press = answer(context, kt, message, String.valueOf(at))
                .putExtra(AnswerReceiver.OPTION, one.optString(0))
                .putExtra(AnswerReceiver.LABEL, one.optString(1));
            PendingIntent pressed = PendingIntent.getBroadcast(
                context, 0, press, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT
            );
            made.addAction(new Notification.Action.Builder(null, one.optString(1), pressed).build());
        }
        RemoteInput words = new RemoteInput.Builder(AnswerReceiver.WORDS)
            .setLabel(Words.of(context, count > BUTTONS ? "answer_number" : "answer_label"))
            .build();
        // Android writes the words into it.
        int changes = Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0;
        PendingIntent typed = PendingIntent.getBroadcast(
            context, 0, answer(context, kt, message, WORDS),
            changes | PendingIntent.FLAG_UPDATE_CURRENT
        );
        made.addAction(
            new Notification.Action.Builder(null, Words.of(context, "answer_write"), typed)
                .addRemoteInput(words).setAllowGeneratedReplies(true).build()
        );
        return made;
    }

    private static final String WORDS = "words";

    private static Intent answer(Context context, String kt, JSONObject message, String which) {
        // Two intents that differ only in what they carry would be one for Android.
        Uri name = new Uri.Builder().scheme("ktanswer").authority("of")
            .appendPath(kt).appendPath(message.optString("id")).appendPath(which).build();
        return new Intent(context, AnswerReceiver.class)
            .setData(name)
            .putExtra(AnswerReceiver.KT, kt)
            .putExtra(AnswerReceiver.MESSAGE, message.toString());
    }

    /** A turn that runs, with a clock that Android lets go on by itself. */
    private static Notification.Builder working(Context context, String kt, JSONObject message) {
        Bundle live = new Bundle();
        // Asks Android 16 to show it as a Live Update.
        live.putBoolean("android.requestPromotedOngoing", true);
        return base(context, kt, message, WORKS)
            .setContentTitle(message.optString("title"))
            .setContentText(message.optString("body"))
            .setCategory(Notification.CATEGORY_PROGRESS)
            .setUsesChronometer(true)
            .setAutoCancel(false)
            .setOngoing(true)
            // Should its end not arrive.
            .setTimeoutAfter(WORKS_MS)
            .addExtras(live);
    }
}
