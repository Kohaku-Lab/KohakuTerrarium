/**
 * The ``kt.app`` frame document: CSP, bridge bootstrap and theme, assembled
 * in front of the model-written HTML.
 *
 * The CSP meta comes first in the srcdoc so it applies before any app markup
 * is parsed. The allow-list only opens script, style, font and image loading from
 * bare HTTPS hosts; ``connect-src`` holds the hosts that the user allowed.
 */

import { arrivePage } from "./page/arrivePage.js"
import { besidePage } from "./page/besidePage.js"
import { closeWays } from "./page/closeWays.js"
import { fitPage } from "./page/fitPage.js"
import { onDisk } from "./page/onDisk.js"
import { fitWords } from "./page/fitWords.js"
import { withAddresses } from "./page/namedFiles.js"
import { withGems } from "./page/gems/gems.js"
import { restPage } from "./page/restPage.js"
import { placePointer } from "./placePointer.js"
import { savesToPhone } from "../../platform/device/phoneSaves.js"

const HOST_RE = /^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/

/** What the frame of an app may do. */
export const SANDBOX = "allow-scripts allow-forms allow-downloads"
/**
 * The same without saving: in the KT app of a phone, which saves the files of a frame itself, and
 * for the page of a file, whose host saves them.
 */
export const NO_SAVING_SANDBOX = "allow-scripts allow-forms"

/** Keep only bare host names; anything else could widen the policy. */
export function cleanHosts(hosts) {
  if (!Array.isArray(hosts)) return []
  const out = new Set()
  for (const host of hosts) {
    if (typeof host === "string" && HOST_RE.test(host)) out.add(host)
  }
  return [...out].sort()
}

/**
 * What a page may load: scripts, styles, fonts and pictures from `hosts`, and from `openHosts`,
 * which the user allowed, those and what it requests or sends itself. All that lies below the
 * address `beside`, for the page of a file.
 */
export function buildCsp(hosts, openHosts = [], beside = "") {
  const open = cleanHosts(openHosts)
  const files = beside && ` ${beside}`
  const extra =
    files +
    cleanHosts([...cleanHosts(hosts), ...open])
      .map((host) => ` https://${host}`)
      .join("")
  const requests =
    (beside && ` data: blob:${files}`) +
    open.map((host) => ` https://${host} wss://${host}`).join("")
  return [
    "default-src 'none'",
    `script-src 'unsafe-inline'${extra}`,
    `style-src 'unsafe-inline'${extra}`,
    `font-src data:${extra}`,
    `img-src data: blob:${extra}`,
    `media-src data: blob:${files}`,
    `connect-src${requests || " 'none'"}`,
    "frame-src 'none'",
    "worker-src blob:",
    "form-action 'none'",
    `base-uri${files || " 'none'"}`,
  ].join("; ")
}

/** JSON that is safe inside an inline ``<script>``. */
export function scriptJson(value) {
  return JSON.stringify(value ?? null)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029")
}

function escapeAttr(text) {
  return String(text).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;")
}

export const THEME_TOKENS = Object.freeze({
  "--kt-bg": "--color-bg",
  "--kt-fg": "--color-text",
  "--kt-muted": "--color-text-muted",
  "--kt-card": "--color-surface",
  "--kt-border": "--color-border",
  "--kt-accent": "--kg-solid-iolite",
  "--kt-accent-text": "--kg-mark-iolite",
  "--kt-done": "--kg-mark-sage",
  "--kt-done-text": "--kg-ink-sage",
  "--kt-waiting": "--kg-mark-amber",
  "--kt-waiting-text": "--kg-ink-amber",
  "--kt-failed": "--kg-mark-coral",
  "--kt-failed-text": "--kg-ink-coral",
  "--kt-font": "--font-sans",
  "--kt-mono": "--font-mono",
})

const THEME_FALLBACK = Object.freeze({
  "--kt-bg": "#ffffff",
  "--kt-fg": "#1f1d1b",
  "--kt-muted": "#6b625a",
  "--kt-card": "#f7f4f1",
  "--kt-border": "#e2dcd6",
  "--kt-accent": "#5a4fcf",
  "--kt-accent-text": "#5a4fcf",
  "--kt-done": "#5a9e6f",
  "--kt-done-text": "#3a6b48",
  "--kt-waiting": "#d4920a",
  "--kt-waiting-text": "#7c5300",
  "--kt-failed": "#d46b6b",
  "--kt-failed-text": "#a94646",
  "--kt-font": "system-ui, sans-serif",
  "--kt-mono": "ui-monospace, monospace",
})

/** Other names that pages use for a theme variable. */
const THEME_SYNONYMS = [
  ["--kt-text", "--kt-fg"],
  ["--kt-foreground", "--kt-fg"],
  ["--kt-background", "--kt-bg"],
  ["--kt-surface", "--kt-card"],
  ["--kt-panel", "--kt-card"],
  ["--kt-text-muted", "--kt-muted"],
]
  .map(([name, meant]) => `${name}:var(${meant})`)
  .join(";")

/**
 * Puts what the scripts of the frame use of the browser into names of their own, at their
 * start: a page may declare a `const URL` or a `const parent` for itself.
 */
const BROWSER_NAMES = (
  "Date DOMException Error Event JSON Map Math Number Object Promise Proxy ResizeObserver " +
  "Set String TextEncoder URL WeakSet confirm getComputedStyle parent parseFloat setTimeout"
).split(" ")
const OWN_NAMES = `var ${BROWSER_NAMES.map((name) => `${name}=window.${name}`).join(",")};`

/** The words of the theme on a light and on a dark ground, whichever theme is on. */
const WORDS = {
  dark: "--kt-fg:#2e2a26;--kt-muted:#5a534c;--kt-accent-text:#5a4fcf;--kt-done-text:#3a6b48;--kt-waiting-text:#7c5300;--kt-failed-text:#a94646",
  light:
    "--kt-fg:#e8e0d8;--kt-muted:#a8a29a;--kt-accent-text:#9d94f0;--kt-done-text:#a8d5b5;--kt-waiting-text:#f0cf8c;--kt-failed-text:#eba9a9",
}
const WORDS_ON = Object.fromEntries(
  Object.entries(WORDS).map(([which, vars]) => [which, `${vars};${THEME_SYNONYMS}`]),
)

/** ``{scheme, vars}`` from the dashboard's current CSS tokens. */
export function readTheme(doc = globalThis.document) {
  const vars = { ...THEME_FALLBACK }
  let scheme = "light"
  if (doc?.documentElement) {
    scheme = doc.documentElement.classList.contains("dark") ? "dark" : "light"
    const style = globalThis.getComputedStyle?.(doc.documentElement)
    for (const [kt, source] of Object.entries(THEME_TOKENS)) {
      const value = style?.getPropertyValue(source)?.trim()
      if (value) vars[kt] = value
    }
  }
  return { scheme, vars }
}

/**
 * The theme in front of the page's own styles. The margin of the body stays the
 * browser's, and its ground covers the whole frame, so both are the page's to change.
 */
export function themeCss(theme) {
  const vars = Object.entries(theme?.vars || {})
    .filter(([k, v]) => /^--kt-[a-z-]+$/.test(k) && !/[;{}<>]/.test(String(v)))
    .map(([k, v]) => `${k}:${v}`)
    .join(";")
  const scheme = theme?.scheme === "dark" ? "dark" : "light"
  return `:root{${vars};${THEME_SYNONYMS};--kt-accent-fg:#fff;color-scheme:${scheme};color:var(--kt-fg);font-family:var(--kt-font)}body{background:var(--kt-bg)}`
}

/**
 * Bootstrap that runs inside the frame before the app: ``window.kt`` and the JSON-RPC bridge.
 *
 * ``fitScript`` follows it and takes ``window.__ktInside``, its way to the host.
 *
 * A page that is not a frame (a VS Code editor-tab webview) installs
 * ``window.__ktTransport = {post, accept}`` first; the bootstrap takes it and
 * removes it, so the app's own code never reaches the transport.
 *
 * `linesBefore` is how many lines stand before the app's document; the line of
 * a script error counts from there, and is 0 when it is not in the document.
 */
export function bootstrapScript(init, linesBefore = 0) {
  return `(function(){
${OWN_NAMES}
var init=${scriptJson(init)};
var tx=window.__ktTransport||null;try{delete window.__ktTransport}catch(e){window.__ktTransport=undefined}
var seq=0,pending={},listeners={},state=init.state||{};
function post(m){if(tx)tx.post(m);else parent.postMessage(m,"*")}
function note(method,params){post({jsonrpc:"2.0",method:method,params:params||{}})}
function call(method,params){return new Promise(function(ok,fail){var id=++seq;pending[id]={ok:ok,fail:fail};post({jsonrpc:"2.0",id:id,method:method,params:params||{}})})}
function applyTheme(t){var r=document.documentElement,v=(t&&t.vars)||{};for(var k in v){if(/^--kt-[a-z-]+$/.test(k)&&!/[;{}<>]/.test(String(v[k])))r.style.setProperty(k,String(v[k]))}r.style.colorScheme=t&&t.scheme==="dark"?"dark":"light"}
function emit(name,value){(listeners[name]||[]).forEach(function(fn){try{fn(value)}catch(e){}})}
var kt={widgetId:init.widgetId,title:init.title,data:init.data,theme:init.theme,viewport:init.viewport||null,
state:{get:function(){return JSON.parse(JSON.stringify(state))},set:function(patch){if(patch&&typeof patch==="object"){for(var k in patch)state[k]=patch[k];note("kt/state.set",{patch:patch})}}},
send:function(name,data){return call("kt/send",{name:String(name),data:data===undefined?{}:data})},
openLink:function(url){note("kt/openLink",{url:String(url)})},
on:function(name,fn){(listeners[name]=listeners[name]||[]).push(fn)}};
window.kt=kt;window.__ktInside={call:call,note:note,files:init.files||{},folder:init.folder,alone:!!tx};
window.addEventListener("message",function(e){if(tx?!tx.accept(e):e.source!==parent)return;var m=e.data;if(!m||m.jsonrpc!=="2.0")return;
if(m.id&&pending[m.id]){var p=pending[m.id];delete pending[m.id];if(m.error)p.fail(new Error(m.error.message||"failed"));else p.ok(m.result);return}
if(m.method==="kt/theme"){kt.theme=m.params;applyTheme(m.params);emit("theme",m.params)}
else if(m.method==="kt/data"){kt.data=m.params.data;emit("data",kt.data)}
else if(m.method==="kt/state"){state=m.params.state||{};emit("state",kt.state.get())}
else if(m.method==="kt/viewport"){kt.viewport=m.params;emit("viewport",m.params)}});
window.addEventListener("error",function(e){if(/^ResizeObserver loop/.test(e.message))return;note("kt/error",{message:String(e.message||"script error"),line:Math.max(0,(e.lineno||0)-${linesBefore})})});
window.addEventListener("unhandledrejection",function(e){note("kt/error",{message:String(e.reason&&e.reason.message||e.reason)})});
var ro=typeof ResizeObserver==="function"?new ResizeObserver(function(){size()}):null,watched=false;
function size(){var b=document.body;if(!b){note("kt/resize",{height:Math.ceil(document.documentElement.scrollHeight)});return}
if(ro&&!watched){ro.observe(b);watched=true}
var cs=getComputedStyle(b),h=Math.max(b.scrollHeight,b.getBoundingClientRect().height)+(parseFloat(cs.marginTop)||0)+(parseFloat(cs.marginBottom)||0);
note("kt/resize",{height:Math.ceil(h)})}
if(ro){ro.observe(document.documentElement)}
window.addEventListener("DOMContentLoaded",size);
window.addEventListener("load",size);
kt.ready=call("ui/initialize",{protocolVersion:"kt-app/1"}).then(function(r){if(r&&r.viewport){kt.viewport=r.viewport;emit("viewport",r.viewport)}return r},function(){return init});
})();`
}

/** The text of a function that writes scripts, as it can stand in one. */
const inScript = (fn) => String(fn).replace(/<(\/?)s(?=cript)/g, "<$1\\x73")

/** Runs after the bootstrap: makes the page fit in, and hides its way to the host from the app's own code. */
export function fitScript() {
  return `(function(){${OWN_NAMES}var inside=window.__ktInside,arriving=window.__ktArriving;delete window.__ktInside;delete window.__ktArriving;if(inside.folder){(${inScript(closeWays)})(window);var disk=(${onDisk})(window,inside.folder);if(arriving)arriving(disk.learn);inside.go=(${besidePage})(window,inside,inside.folder,disk)}(${fitPage})(window,inside);(${fitWords})(window,${scriptJson(WORDS_ON)})})();`
}

/** Lets the host ask for a place in the page: `kt/point` turns pointing on, `kt/pointed` answers. */
export function pointerScript() {
  return `(function(){
${OWN_NAMES}
function tell(params){parent.postMessage({jsonrpc:"2.0",method:"kt/pointed",params:params},"*")}
var pointer=(${placePointer})(document.documentElement,{onPlace:tell,onCancel:function(){tell({cancelled:true})}});
window.addEventListener("message",function(e){var m=e.data;if(e.source===parent&&m&&m.jsonrpc==="2.0"&&m.method==="kt/point")pointer.set(!!(m.params&&m.params.on))});
})();`
}

/**
 * The full srcdoc: CSP meta first, then the bridge, theme and the app document.
 * In a `pointable` one the user can point at a place; one `inPhone` saves its files
 * through the KT app of the phone. `folder` is that of the page of a file,
 * `{base, own}`: `base` the address of what it may load, `own` its name below it, and
 * with `hash` the place in it to begin at. With `root` and `elsewhere` (see `onDisk`) it also
 * loads the files that it names by their place on the disk. One that is `arriving` has its text
 * from the host once it runs (`arrivePage`), each piece as `pieceText` makes it, with the same in
 * front of it: the policy first, before and after the frame writes its page. A browser counts the
 * lines of a page that is written from each script anew, so its errors come without one.
 */
export function buildSrcdoc({
  html,
  hosts,
  openHosts,
  init,
  theme,
  bridge = true,
  pointable = false,
  resting = false,
  inPhone = false,
  folder = null,
  arriving = false,
}) {
  const policy = `<meta http-equiv="Content-Security-Policy" content="${escapeAttr(buildCsp(hosts, openHosts, folder?.base))}">`
  const head = (linesBefore) => [
    policy,
    `<meta charset="utf-8">`,
    // The name of a host that is looked up could carry what the page read.
    ...(folder ? ['<meta http-equiv="x-dns-prefetch-control" content="off">'] : []),
    ...(folder ? [`<base href="${escapeAttr(folderAddress(folder))}">`] : []),
    `<style>${themeCss(theme)}</style>`,
    ...(resting ? [`<script>(function(){${OWN_NAMES}(${restPage})(window)})();</script>`] : []),
    ...(inPhone
      ? [`<script>(function(){${OWN_NAMES}(${savesToPhone})(window,true)})();</script>`]
      : []),
    ...(pointable ? [`<script>${pointerScript()}</script>`] : []),
    ...(bridge
      ? [
          `<script>${bootstrapScript(init, linesBefore)}</script>`,
          `<script>${fitScript()}</script>`,
        ]
      : []),
  ]
  const linesBefore = arriving ? Infinity : head(0).join("").split("\n").length - 1
  const inFront = head(linesBefore).join("")
  const page = arriving
    ? `${policy}<script>"use strict";(${arrivePage})(window,${scriptJson(inFront)})</script>`
    : inFront + pieceText(html, folder)
  return folder ? shutIn(page, folder.base) : page
}

/**
 * The text of the page `html` as it stands in its frame, or that of a piece of it: `framed` as
 * for `closeWays`, and with `hasGems` a piece before it has the style sheet of the gems.
 */
export function pieceText(html, folder, { framed = false, hasGems = false } = {}) {
  const text = String(html ?? "")
  const named = folder?.root ? withAddresses(text, onDisk(globalThis, folder)) : text
  return withGems(folder ? closeWays(null, framed)(named) : named, hasGems)
}

const FRAME_OPENS = 'referrerpolicy="no-referrer" srcdoc="'
const FRAME_ENDS = '"></iframe>'

/** What stands around the page `html` of `folder` in a document of `shutIn`: `{before, head, after}`. */
function partsAround(srcdoc, html, folder) {
  const begins = srcdoc.indexOf(FRAME_OPENS) + FRAME_OPENS.length
  const page = srcdoc.slice(begins, -FRAME_ENDS.length)
  const head = page.slice(0, page.length - escapeAttr(pieceText(html, folder)).length)
  const read = head
    .replace(/&lt;/g, "<")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&")
  return { before: srcdoc.slice(0, begins), head: read, after: FRAME_ENDS }
}

/** The address of the folder in which the page of a file lies. */
const folderAddress = ({ base, own }) =>
  base +
  own
    .split("/")
    .slice(0, -1)
    .map((part) => `${encodeURIComponent(part)}/`)
    .join("")

/**
 * A document that shows `page` and hands its messages on. A frame can lead itself to any
 * address, with what it read in it; only the policy of the document around it forbids that. Pages
 * of its own folder it may go to: the server has KT open those.
 */
function shutIn(page, base) {
  return [
    `<!doctype html><meta http-equiv="Content-Security-Policy" content="frame-src ${escapeAttr(base)}">`,
    '<meta charset="utf-8"><style>html,body{margin:0;height:100%;overflow:hidden}iframe{border:0;width:100%;height:100%;display:block}</style>',
    '<script>addEventListener("message",function(e){if(e.source===parent)frames[0].postMessage(e.data,"*");else if(e.source===frames[0])parent.postMessage(e.data,"*")})</script>',
    `<iframe sandbox="${NO_SAVING_SANDBOX}" ${FRAME_OPENS}${escapeAttr(page)}${FRAME_ENDS}`,
  ].join("")
}

/**
 * ``answer(m)`` of a page without an agent: ``kt.send`` is refused with
 * ``refusal`` and state changes stay in the page. The script around it has
 * ``init``, ``post`` and ``viewport``.
 */
function answerScript(refusal) {
  return `var mayOpen=function(){return true};function answer(m){if(!m||m.jsonrpc!=="2.0")return;
if(m.method==="ui/initialize"){var r=JSON.parse(JSON.stringify(init));r.viewport=viewport();post({jsonrpc:"2.0",id:m.id,result:r})}
else if(m.method==="kt/send"){post({jsonrpc:"2.0",id:m.id,error:{message:${scriptJson(refusal)}}})}
else if(m.method==="kt/openLink"&&/^https?:\\/\\//i.test(String(m.params&&m.params.url))&&mayOpen(String(m.params.url)))window.open(m.params.url,"_blank","noopener,noreferrer")
else if(m.id!=null&&m.method){post({jsonrpc:"2.0",id:m.id,error:{message:"unknown method "+m.method}})}}`
}

/**
 * Lets a tab with the page of a file save what the page gives, and show other pages of its
 * folder, with the way back of the browser; the address of the folder ends with it. `parts` are the document in the frame around the
 * page `html`, `{before, head, after}`. An address that does not stand in the page could carry
 * what it read, so the user sees it before it opens.
 */
function tabFolderScript({ base, own, hash }, parts, html) {
  return `
var base=${scriptJson(base)},parts=${scriptJson(parts)},text=${scriptJson(html)},first=${scriptJson({ path: own, hash })};
function address(path){return base+path.split("/").map(encodeURIComponent).join("/")}
function quoted(text){return text.replace(/&/g,"&amp;").replace(/"/g,"&quot;").replace(/</g,"&lt;")}
function folder(at){return JSON.stringify({base:base,own:at.path,hash:at.hash}).slice(0,-1).replace(/</g,"\\\\u003c").replace(/>/g,"\\\\u003e")}
function show(at){var path=at.path;fetch(address(path)).then(function(r){if(!r.ok)throw new Error(path);return r.text()}).then(function(html){
var head=parts.head.replace(/(<base href=")[^"]*/,function(m,a){return a+address(path).replace(/[^/]*$/,"")}).replace(folder(first),function(){return folder(at)});
var next=frame.cloneNode();next.srcdoc=parts.before+quoted(head+html)+parts.after;frame.replaceWith(next);frame=next;text=html}).catch(function(){alert(path)})}
function save(m){var a=document.createElement("a"),url=m.blob?URL.createObjectURL(m.blob):address(m.path);a.href=url;a.download=m.name||(m.path||"").split("/").pop();a.click()}
mayOpen=function(url){return text.replace(/&amp;/g,"&").indexOf(url)>=0||confirm(url)};
history.replaceState(first,"");
window.addEventListener("pagehide",function(e){if(!e.persisted)navigator.sendBeacon(base)});
window.addEventListener("popstate",function(e){if(e.state&&e.state.path)show(e.state)});
window.addEventListener("message",function(e){var m=e.data;if(e.source!==frame.contentWindow||!m||!m.params)return;
if(m.method==="kt/save")save(m.params);
if(m.method==="kt/openFile"){var at={path:String(m.params.path),hash:String(m.params.hash||"")};if(/\\.html?$/i.test(at.path)){history.pushState(at,"");show(at)}else window.open(address(at.path),"_blank","noopener")}});`
}

/** Host script of the "open in tab" page: the app is in a frame, whose size it follows. */
function tabHostScript(init, folderScript) {
  return `(function(){
var init=${scriptJson(init)},frame=document.getElementById("app");
function post(m){frame.contentWindow&&frame.contentWindow.postMessage(m,"*")}
function viewport(){return{width:frame.clientWidth,height:frame.clientHeight,mode:"tab"}}
${answerScript("this tab is read-only; use the app in the chat to send")}
window.addEventListener("message",function(e){if(e.source===frame.contentWindow)answer(e.data)});
window.addEventListener("resize",function(){post({jsonrpc:"2.0",method:"kt/viewport",params:viewport()})});${folderScript}
})();`
}

/**
 * A stand-alone page that runs ``srcdoc`` in the same sandboxed frame, for
 * "open in tab". The page itself carries no CSP: a srcdoc frame inherits its
 * embedder's policy, and the app's own CSP meta is already first in ``srcdoc``.
 * ``folder`` and the ``html`` in ``srcdoc`` are given for the page of a file.
 */
export function buildTabPage({ srcdoc, title, init, folder = null, html = "" }) {
  const name = escapeAttr(title || "App")
  const script = folder ? tabFolderScript(folder, partsAround(srcdoc, html, folder), html) : ""
  return [
    '<!doctype html><html><head><meta charset="utf-8">',
    '<meta name="viewport" content="width=device-width, initial-scale=1">',
    `<title>${name}</title>`,
    "<style>html,body{margin:0;height:100%;background:#fff}iframe{border:0;width:100%;height:100%;display:block}</style>",
    "</head><body>",
    `<iframe id="app" title="${name}" sandbox="${folder ? NO_SAVING_SANDBOX : SANDBOX}" referrerpolicy="no-referrer" srcdoc="${escapeAttr(srcdoc)}"></iframe>`,
    `<script>${tabHostScript(init, script)}</script>`,
    "</body></html>",
  ].join("")
}

/** The transport of a page that is its own host: it answers itself in the same window. */
function fileHostScript(init) {
  return `(function(){
${OWN_NAMES}
var init=${scriptJson(init)};
function post(m){window.postMessage(m,"*")}
function viewport(){return{width:window.innerWidth,height:window.innerHeight,mode:"tab"}}
${answerScript("this is a saved copy; use the page in KohakuTerrarium to send")}
window.__ktTransport={post:answer,accept:function(e){return e.source===window}};
window.addEventListener("resize",function(){post({jsonrpc:"2.0",method:"kt/viewport",params:viewport()})});
})();`
}

/**
 * The app as one HTML file that runs without a host, with its data and state
 * inside. The content policy of the frame holds in it too.
 */
export function buildPageFile({ html, hosts, openHosts, init, title }) {
  const source = String(html ?? "")
  const own = /<title[\s>]/i.test(source)
  return [
    "<!doctype html>",
    `<meta http-equiv="Content-Security-Policy" content="${escapeAttr(buildCsp(hosts, openHosts))}">`,
    '<meta charset="utf-8">',
    '<meta name="viewport" content="width=device-width, initial-scale=1">',
    ...(own ? [] : [`<title>${escapeAttr(title || "App")}</title>`]),
    `<style>${themeCss(init?.theme)}</style>`,
    `<script>${fileHostScript(init)}</script>`,
    `<script>${bootstrapScript(init)}</script>`,
    `<script>${fitScript()}</script>`,
    withGems(source),
  ].join("\n")
}
