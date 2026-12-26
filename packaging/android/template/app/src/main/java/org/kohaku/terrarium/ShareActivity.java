/*
 * KohakuTerrarium Android — takes what another app shares, and text that is selected in one.
 *
 * It has no screen: Android starts it among the pages of the other app, and
 * it hands on to MainActivity, with the right to read what was shared.
 */
package org.kohaku.terrarium;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.UUID;

public class ShareActivity extends Activity {
    @Override
    protected void onCreate(Bundle before) {
        super.onCreate(before);
        Intent shared = getIntent();
        if (shared != null && before == null) hand(shared);
        finish();
    }

    @SuppressWarnings("deprecation")
    private void hand(Intent shared) {
        String text = textOf(shared);
        List<Uri> files = new ArrayList<>();
        if (Intent.ACTION_SEND_MULTIPLE.equals(shared.getAction())) {
            ArrayList<Uri> several = shared.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (several != null) files.addAll(several);
        } else if (Intent.ACTION_SEND.equals(shared.getAction())) {
            files.add(shared.getParcelableExtra(Intent.EXTRA_STREAM));
        }
        files.removeIf(Objects::isNull);
        int meant = files.size();
        // A path would be read with the rights of this app, its own files too.
        files.removeIf((one) -> !"content".equals(one.getScheme()));
        files.removeIf((one) -> isOwn(one.getAuthority()));
        if (text.isEmpty() && meant == 0) return;

        String[] to = People.chosen(this, shared.getStringExtra(Intent.EXTRA_SHORTCUT_ID));
        String id = UUID.randomUUID().toString();
        Intent on = Door.to(this, to == null ? "" : to[0], to == null ? "" : to[1], id, "");
        on.putExtra(Given.TEXT, text);
        on.putExtra(Given.REFUSED, meant - files.size());
        if (!files.isEmpty()) {
            ClipData clip = ClipData.newRawUri("", files.get(0));
            for (Uri one : files.subList(1, files.size())) clip.addItem(new ClipData.Item(one));
            on.setClipData(clip);
            on.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        }
        try {
            startActivity(on);
        } catch (SecurityException e) {
            // The other app gave no right to one of them; the page says how many are missing.
            on.setFlags(on.getFlags() & ~Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(on);
        }
    }

    /** Whether it is a file of this app; Android takes ``0@name`` for the same as ``name``. */
    private boolean isOwn(String authority) {
        if (authority == null) return true;
        return authority.substring(authority.lastIndexOf('@') + 1).startsWith(getPackageName());
    }

    private static String textOf(Intent shared) {
        boolean selected = Intent.ACTION_PROCESS_TEXT.equals(shared.getAction());
        CharSequence said = shared.getCharSequenceExtra(
            selected ? Intent.EXTRA_PROCESS_TEXT : Intent.EXTRA_TEXT
        );
        String text = said == null ? "" : said.toString().trim();
        String title = shared.getStringExtra(Intent.EXTRA_SUBJECT);
        // A browser names the page here and gives only its address as the text.
        if (title == null || title.trim().isEmpty() || text.contains(title.trim())) return text;
        return (title.trim() + "\n" + text).trim();
    }
}
