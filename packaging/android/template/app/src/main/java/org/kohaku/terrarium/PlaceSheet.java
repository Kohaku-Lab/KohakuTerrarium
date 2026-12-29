/*
 * KohakuTerrarium Android — the list of places over the page of a computer.
 *
 * The page comes from that computer, so it does not learn what the others
 * are called and where they are: the app draws the list itself, in the
 * colours of the page.
 */
package org.kohaku.terrarium;

import android.app.Activity;
import android.app.Dialog;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

final class PlaceSheet {
    /** What a choice leads to; a computer is named by its address, the phone by ``Kt.PHONE``. */
    interface Chosen {
        void open(String kt);

        void add();

        void remove(String kt);
    }

    private static final int WIDEST = 560;

    private final Activity activity;
    private final String here;
    private final Chosen chosen;
    private final Dialog dialog;
    private final LinearLayout body;
    private final ExecutorService asking = Executors.newCachedThreadPool();
    // How each answers; none before that is known.
    private final Map<String, Reach.State> answers = new HashMap<>();
    private final int ground;
    private final int ink;
    private final int quiet;
    private final int accent;
    private final int warning;
    private final int good;
    private final int waiting;
    private final int card;
    private final int line;
    private boolean editing = false;

    /** ``here`` is the computer on the page, whose bar has the colour ``ground``. */
    PlaceSheet(Activity activity, String here, int ground, Chosen chosen) {
        this.activity = activity;
        this.here = here;
        this.chosen = chosen;
        this.ground = ground;
        boolean light = Color.luminance(ground) > 0.5f;
        ink = light ? 0xFF24211D : 0xFFF3EFE9;
        quiet = light ? 0xFF655E57 : 0xFFA8A29A;
        accent = light ? 0xFF5A4FCF : 0xFFA9A0F2;
        warning = light ? 0xFFA94646 : 0xFFEBA9A9;
        good = light ? 0xFF2E8B74 : 0xFF7FD1BC;
        waiting = light ? 0xFFB07A12 : 0xFFE0A42A;
        card = light ? 0xFFFFFFFF : 0xFF2C2826;
        line = (ink & 0xFFFFFF) | 0x24000000;

        body = column();
        body.setPadding(dp(16), dp(20), dp(16), dp(20));
        ScrollView scroll = new ScrollView(activity);
        scroll.addView(body);
        scroll.setBackground(shape(ground, 0, 20));
        dialog = new Dialog(activity);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dialog.setContentView(scroll);
        dialog.setCanceledOnTouchOutside(true);
        dialog.setOnDismissListener((over) -> asking.shutdownNow());
        dialog.setOnKeyListener((over, key, event) -> {
            if (key != KeyEvent.KEYCODE_BACK || !editing) return false;
            if (event.getAction() == KeyEvent.ACTION_UP) list();
            return true;
        });
        Window window = dialog.getWindow();
        window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        window.setGravity(Gravity.BOTTOM);
        int wide = activity.getResources().getDisplayMetrics().widthPixels;
        window.setLayout(Math.min(wide, dp(WIDEST)), ViewGroup.LayoutParams.WRAP_CONTENT);
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
    }

    void show() {
        list();
        dialog.show();
        for (ComputerList.Computer one : Listed.all(activity).inOrder()) {
            asking.execute(() -> {
                Reach.State answer = Reach.stateOf(activity.getApplicationContext(), one.address);
                activity.runOnUiThread(() -> {
                    answers.put(one.address, answer);
                    if (dialog.isShowing() && !editing) list();
                });
            });
        }
    }

    boolean isShowing() {
        return dialog.isShowing();
    }

    void close() {
        dialog.dismiss();
    }

    // ── the list ─────────────────────────────────────────────────────

    private void list() {
        editing = false;
        body.removeAllViews();
        title(words("place_title"));
        row(Kt.PHONE, words("place_phone"), "", words("place_rests"), quiet);
        for (ComputerList.Computer one : Listed.all(activity).inOrder()) {
            Reach.State answer = answers.get(one.address);
            row(one.address, one.name(), addressBelow(one.address, one.name()),
                words(wordOf(answer)), colourOf(answer));
        }
        body.addView(button(words("place_add"), ink, () -> {
            close();
            chosen.add();
        }), below(12, false));
    }

    /** The address for the line below ``name``; empty where that is the address itself. */
    private static String addressBelow(String kt, String name) {
        String address = kt.replaceFirst("^https?://", "");
        return address.equals(name) ? "" : address;
    }

    private void row(String kt, String name, String address, String state, int colour) {
        boolean isHere = kt.equals(here);
        LinearLayout row = new LinearLayout(activity);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackground(shape(card, isHere ? accent : line, 12));
        row.setClipToOutline(true);

        LinearLayout use = new LinearLayout(activity);
        use.setGravity(Gravity.CENTER_VERTICAL);
        use.setMinimumHeight(dp(64));
        use.setPadding(dp(16), dp(10), dp(8), dp(10));
        press(use, () -> {
            close();
            if (!isHere) chosen.open(kt);
        });
        View dot = new View(activity);
        dot.setBackground(shape(colour, 0, 4));
        LinearLayout.LayoutParams small = new LinearLayout.LayoutParams(dp(8), dp(8));
        small.setMarginEnd(dp(12));
        use.addView(dot, small);
        LinearLayout said = column();
        said.addView(oneLine(name, 16, ink, true));
        if (!address.isEmpty()) said.addView(oneLine(address, 13, quiet, false));
        said.addView(oneLine(state, 13, quiet, false));
        use.addView(said, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        if (isHere) {
            TextView mark = text("✓", 18, accent, true);
            mark.setContentDescription(words("place_here"));
            use.addView(mark);
        }
        row.addView(use, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        if (!Kt.PHONE.equals(kt)) {
            TextView more = text("⋮", 22, quiet, true);
            more.setGravity(Gravity.CENTER);
            more.setContentDescription(words("place_edit", name));
            press(more, () -> edit(kt, false));
            row.addView(more, new LinearLayout.LayoutParams(dp(48), ViewGroup.LayoutParams.MATCH_PARENT));
        }
        body.addView(row, below(8, true));
    }

    private static String wordOf(Reach.State answer) {
        if (answer == null) return "place_asking";
        switch (answer) {
            case ANSWERS: return "place_answers";
            case UNPAIRED: return "place_unpaired";
            default: return "place_silent";
        }
    }

    private int colourOf(Reach.State answer) {
        if (answer == null) return quiet;
        switch (answer) {
            case ANSWERS: return good;
            case UNPAIRED: return waiting;
            default: return warning;
        }
    }

    // ── one computer ─────────────────────────────────────────────────

    private void edit(String kt, boolean removing) {
        editing = true;
        body.removeAllViews();
        title(Listed.all(activity).nameOf(kt));
        String address = addressBelow(kt, Listed.all(activity).nameOf(kt));
        if (!address.isEmpty()) body.addView(oneLine(address, 13, quiet, false));

        body.addView(text(words("place_name"), 14, ink, true), below(20, false));
        EditText name = new EditText(activity);
        name.setText(Listed.all(activity).nameOf(kt));
        name.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        name.setTextColor(ink);
        name.setTextSize(16);
        name.setPadding(dp(12), dp(10), dp(12), dp(10));
        name.setBackground(shape(card, line, 8));
        name.setContentDescription(words("place_name"));
        body.addView(name, below(6, true));
        body.addView(button(words("place_save"), accent, () -> {
            Listed.change(activity, (all) -> all.call(kt, name.getText().toString()));
            list();
        }), below(12, false));

        if (!removing) {
            body.addView(button(words("place_remove"), warning, () -> edit(kt, true)), below(20, false));
            return;
        }
        body.addView(text(words("place_remove_ask"), 14, ink, false), below(20, true));
        LinearLayout both = new LinearLayout(activity);
        both.addView(button(words("place_cancel"), ink, () -> edit(kt, false)));
        LinearLayout.LayoutParams next = below(0, false);
        next.setMarginStart(dp(8));
        both.addView(button(words("place_remove_yes"), warning, () -> {
            if (kt.equals(here)) close();
            chosen.remove(kt);
            if (dialog.isShowing()) list();
        }), next);
        body.addView(both, below(8, true));
    }

    // ── its parts ────────────────────────────────────────────────────

    private String words(String name, Object... values) {
        return Words.of(activity, name, values);
    }

    private int dp(int size) {
        return Math.round(size * activity.getResources().getDisplayMetrics().density);
    }

    private LinearLayout column() {
        LinearLayout column = new LinearLayout(activity);
        column.setOrientation(LinearLayout.VERTICAL);
        return column;
    }

    private void title(String said) {
        TextView title = text(said, 18, ink, true);
        if (Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
        body.addView(title);
    }

    private TextView text(String said, int size, int colour, boolean strong) {
        TextView text = new TextView(activity);
        text.setText(said);
        text.setTextSize(size);
        text.setTextColor(colour);
        if (strong) text.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return text;
    }

    private TextView oneLine(String said, int size, int colour, boolean strong) {
        TextView text = text(said, size, colour, strong);
        text.setSingleLine(true);
        text.setEllipsize(TextUtils.TruncateAt.END);
        return text;
    }

    private TextView button(String said, int colour, Runnable what) {
        TextView button = text(said, 15, colour, true);
        button.setGravity(Gravity.CENTER);
        button.setMinHeight(dp(44));
        button.setPadding(dp(16), 0, dp(16), 0);
        button.setBackground(shape(Color.TRANSPARENT, line, 8));
        press(button, what);
        return button;
    }

    private void press(View view, Runnable what) {
        Drawable shape = view.getBackground();
        ColorStateList ripple = ColorStateList.valueOf(line);
        view.setBackground(new RippleDrawable(ripple, shape, shape == null ? shape(Color.WHITE, 0, 0) : shape));
        view.setOnClickListener((pressed) -> what.run());
    }

    private GradientDrawable shape(int fill, int edge, int round) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(round));
        if (edge != 0) shape.setStroke(dp(1), edge);
        return shape;
    }

    private LinearLayout.LayoutParams below(int space, boolean wide) {
        LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(
            wide ? ViewGroup.LayoutParams.MATCH_PARENT : ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        );
        at.topMargin = dp(space);
        return at;
    }
}
