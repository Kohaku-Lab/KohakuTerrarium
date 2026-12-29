/*
 * KohakuTerrarium Android — an answer that is none.
 *
 * What a page asks for fails with it as without a connection.  An answer
 * with a status would tell the page that its computer is there.
 */
package org.kohaku.terrarium;

import android.webkit.WebResourceResponse;

import java.io.IOException;
import java.io.InputStream;

final class Unreached extends InputStream {
    private Unreached() {}

    static WebResourceResponse answer() {
        return new WebResourceResponse("text/plain", "utf-8", new Unreached());
    }

    /** Asked for before the page hears of an answer. */
    @Override
    public int available() throws IOException {
        throw new IOException("not reached");
    }

    @Override
    public int read() throws IOException {
        throw new IOException("not reached");
    }
}
