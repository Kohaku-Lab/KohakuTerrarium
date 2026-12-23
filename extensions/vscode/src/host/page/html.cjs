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
  return built.replace(/(["'(])\.?\/(?=(?:assets|ext-shared|favicon)[/.-])/g, `$1${at}`).replace('<head>', `<head>\n    ${head}`)
}

const NOTE_STYLE = `body{margin:0;padding:24px 20px;font-family:var(--vscode-font-family);font-size:var(--vscode-font-size);color:var(--vscode-foreground)}
button{margin-top:8px;padding:6px 14px;border:0;border-radius:2px;font:inherit;cursor:pointer;color:var(--vscode-button-foreground);background:var(--vscode-button-background)}
button:hover{background:var(--vscode-button-hoverBackground)}`

/** A short text with buttons; a press sends `{kt: id}`. `lines` are plain text. */
function noteHtml({ nonce, lines, buttons = [] }) {
  const style = `style-src 'nonce-${nonce}'`
  return `<!doctype html>
<html>
<head>
  <meta charset="UTF-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; ${style}; script-src 'nonce-${nonce}'">
  <style nonce="${nonce}">${NOTE_STYLE}</style>
</head>
<body>
${lines.map((line) => `<p>${escapeHtml(line)}</p>`).join('\n')}
${buttons.map(({ id, text }) => `<button data-id="${escapeHtml(id)}">${escapeHtml(text)}</button>`).join('\n')}
<script nonce="${nonce}">const editor=acquireVsCodeApi();for(const one of document.querySelectorAll('button'))one.onclick=()=>editor.postMessage({kt:one.dataset.id})</script>
</body>
</html>`
}

module.exports = { noteHtml, pageHtml }
