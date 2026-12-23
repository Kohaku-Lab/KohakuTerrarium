/** Pieces of HTML that several pages use. */
import { plain } from '../words/index.mjs'

const LOCAL = 'https://terrarium.kohaku-lab.org'
/** The one-line installs of the terminal product. */
export const INSTALL = {
  unix: `curl -fsSL ${LOCAL}/install.sh | sh`,
  windows: `irm ${LOCAL}/install.ps1 | iex`,
}
const COPY = '<svg class="icon" viewBox="0 0 32 32" aria-hidden="true"><use href="#icon-copy"/></svg>'

export const escape = (text) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;')

/** A command with a button that copies it. */
export const command = (line, t) => `<figure class="line"><pre tabindex="0"><code>${line}</code></pre><button type="button" class="tool" data-copy aria-label="${plain(t('copy'))}">${COPY}</button></figure>`

/** Puts the visitor's own system first, before the page is drawn. */
export const ORDER = `<script>{
const agent = navigator.userAgent, touch = navigator.maxTouchPoints > 1
const own = /Android|iPhone|iPad/.test(agent) || (/Mac/.test(agent) && touch) ? "phone" : /Win/.test(agent) ? "windows" : /Mac/.test(agent) ? "macos" : "linux"
document.querySelectorAll('[data-for~="' + own + '"]').forEach((part) => { part.dataset.own = ""; part.parentElement.prepend(part) })
}</script>`

/** Data that the script of a page reads with `pageData`. */
export const data = (value) => `<script type="application/json" id="page-data">${JSON.stringify(value).replace(/</g, '\\u003c')}</script>`

/** A config file; the lines that inherit are marked. */
export const config = (text) => escape(text).replace(/^(\s*(?:- )?)(base_config|no_inherit)(:.*)$/gm, '$1<b>$2$3</b>')

/** The end of a page: licence and maker. */
export const foot = (t) => `<footer class="foot"><p>${t('foot.lic')}</p><p>${t('foot.lab')}</p></footer>`
