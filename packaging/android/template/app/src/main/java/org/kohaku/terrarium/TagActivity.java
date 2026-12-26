/*
 * KohakuTerrarium Android — an NFC tag of KohakuTerrarium was touched.
 *
 * It has no screen.  Android reads tags only while the phone is unlocked.
 */
package org.kohaku.terrarium;

import android.app.Activity;
import android.os.Bundle;
import android.widget.Toast;

public class TagActivity extends Activity {
    @Override
    protected void onCreate(Bundle before) {
        super.onCreate(before);
        String name = Tags.nameIn(getIntent());
        if (before == null && !name.isEmpty()) {
            Happenings.tell(this, Happenings.TAG_TOUCHED, name);
            Toast.makeText(
                getApplicationContext(), Words.of(this, "tag_told", name), Toast.LENGTH_SHORT
            ).show();
            String[] opens = Tags.opens(this, name);
            if (opens != null) startActivity(Door.to(this, opens[0], opens[1], "", ""));
        }
        finish();
    }
}
