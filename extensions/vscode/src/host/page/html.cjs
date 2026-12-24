/** The documents a view shows: KT's page from this package, or a word on why there is none. */

const fs = require('node:fs/promises')
const path = require('node:path')

const escapeHtml = (text) => String(text).replace(/[&<>"']/g, (char) => `&#${char.charCodeAt(0)};`)
// JSON inside a script element: no "</script>" can end it early.
const scriptJson = (value) => JSON.stringify(value).replace(/</g, '\\u003c')

/**
 * What the page may load. Its files come from this package alone; `https:` is for pictures and
 * for the apps creatures write, which run in frames with a policy of their own inside this one.
 */
function policy(source) {
  return [
    "default-src 'none'",
    `script-src ${source} 'unsafe-inline' https:`,
    `style-src ${source} 'unsafe-inline' https:`,
    `font-src ${source} data: https:`,
    `img-src ${source} data: blob: https:`,
    'media-src data: blob:',
    'worker-src blob:',
    'frame-src blob: data:',
    `connect-src ${source} data: blob:`,
  ].join('; ')
}

/**
 * KT's page. `folder` holds its files, `fileUri(...parts)` gives the address of a file of the
 * package's `dist`, `source` is where those lie, and `told` is what the page is told of the editor.
 */
async function pageHtml({ folder, fileUri, source, told }) {
  const built = await fs.readFile(path.join(folder, 'index.html'), 'utf8')
  // Its own address is left out: no request for a file of KT may go where the webview's files come from.
  const files = String(source)
    .replace(/'self'\s*/g, '')
    .trim()
  const at = `${fileUri('page')}/`
  const head = `<meta http-equiv="Content-Security-Policy" content="${escapeHtml(policy(files))}">
    <script type="application/json" id="kt-editor">${scriptJson(told)}</script>
    <script src="${escapeHtml(fileUri('bridge.js'))}"></script>`
  return built
    .replace(/<link rel="manifest"[^>]*>/, '')
    .replace(/(["'(])\.?\/(?=(?:assets|ext-shared|favicon)[/.-])/g, `$1${at}`)
    .replace('<head>', `<head>\n    ${head}`)
}

const NOTE_STYLE = `body{margin:0;padding:32px 20px;font-family:var(--vscode-font-family);font-size:var(--vscode-font-size);line-height:1.5;color:var(--vscode-foreground)}
main{max-width:340px;margin:0 auto}
img{display:block;width:64px;height:64px;margin:0 auto 20px}
p{margin:0 0 12px}
p:first-of-type{font-size:1.15em;font-weight:600;text-align:center}
pre{margin:0 0 16px;padding:8px 10px;max-height:40vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;font-family:var(--vscode-editor-font-family);font-size:.92em;color:var(--vscode-foreground);background:var(--vscode-textCodeBlock-background);border-radius:4px}
button{display:block;width:100%;margin:0 0 8px;padding:7px 14px;border:1px solid var(--vscode-button-border,transparent);border-radius:4px;font:inherit;cursor:pointer;color:var(--vscode-button-secondaryForeground);background:var(--vscode-button-secondaryBackground)}
button:hover{background:var(--vscode-button-secondaryHoverBackground)}
button:first-of-type{color:var(--vscode-button-foreground);background:var(--vscode-button-background)}
button:first-of-type:hover{background:var(--vscode-button-hoverBackground)}
button:focus-visible{outline:1px solid var(--vscode-focusBorder);outline-offset:2px}
progress{display:block;width:120px;height:3px;margin:4px auto 16px;border:0;background:transparent;accent-color:var(--vscode-progressBar-background)}`

/**
 * A short text with buttons; a press sends `{kt: id}`. `lines` and `detail`, a command or
 * what a program said, are plain text; `busy` shows that something goes on; `picture` is an
 * address in `source`.
 */
function noteHtml({ nonce, source, picture, lines, detail = '', buttons = [], busy = false }) {
  const style = `style-src 'nonce-${nonce}'`
  return `<!doctype html>
<html>
<head>
  <meta charset="UTF-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src ${escapeHtml(source)}; ${style}; script-src 'nonce-${nonce}'">
  <style nonce="${nonce}">${NOTE_STYLE}</style>
</head>
<body>
<main>
<img src="${escapeHtml(picture)}" alt="">
${lines.map((line) => `<p>${escapeHtml(line)}</p>`).join('\n')}
${busy ? '<progress></progress>' : ''}
${detail ? `<pre>${escapeHtml(detail)}</pre>` : ''}
${buttons.map(({ id, text }) => `<button data-id="${escapeHtml(id)}">${escapeHtml(text)}</button>`).join('\n')}
</main>
<script nonce="${nonce}">const editor=acquireVsCodeApi();for(const one of document.querySelectorAll('button'))one.onclick=()=>editor.postMessage({kt:one.dataset.id})</script>
</body>
</html>`
}

module.exports = { noteHtml, pageHtml }
