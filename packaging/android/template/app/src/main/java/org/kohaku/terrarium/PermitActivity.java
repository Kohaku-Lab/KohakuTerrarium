/*
 * KohakuTerrarium Android — carries one question of Android to the user, see Permits.
 *
 * It shows nothing itself; the page stays behind the question.
 */
package org.kohaku.terrarium;

import android.app.Activity;
import android.os.Bundle;
import android.os.ResultReceiver;

public class PermitActivity extends Activity {
    private String what;
    private ResultReceiver answer;

    @Override
    @SuppressWarnings("deprecation")
    protected void onCreate(Bundle before) {
        super.onCreate(before);
        what = getIntent().getStringExtra(Permits.WHAT);
        answer = getIntent().getParcelableExtra(Permits.ANSWER);
        if (answer == null || Permits.namesOf(what) == null) finish();
        else if (before == null) requestPermissions(Permits.namesOf(what), 1);
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] asked, int[] answers) {
        super.onRequestPermissionsResult(code, asked, answers);
        // Without answers the question was taken away before the user saw to it.
        say(answers.length == 0 ? Permits.NOT_NOW
            : Permits.has(this, what) ? Permits.YES : Permits.NO);
        finish();
    }

    @Override
    protected void onDestroy() {
        // Only the first answer counts, so that this one is for the caller that got none.
        if (isFinishing()) say(Permits.NOT_NOW);
        super.onDestroy();
    }

    private void say(String word) {
        if (answer == null) return;
        Bundle said = new Bundle();
        said.putString(Permits.ANSWER, word);
        answer.send(0, said);
    }
}
