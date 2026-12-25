/*
 * KohakuTerrarium Android — what the app itself says.
 */
package org.kohaku.terrarium;

import android.content.Context;

final class Words {
    private Words() {}

    /** One of ``res/values/kohaku_words.xml`` in the language of the phone. */
    static String of(Context context, String name, Object... values) {
        return context.getString(id(context, "string", name), values);
    }

    /** The number of a resource; the class R of the build has a package that Briefcase names. */
    static int id(Context context, String kind, String name) {
        return context.getResources().getIdentifier(name, kind, context.getPackageName());
    }
}
