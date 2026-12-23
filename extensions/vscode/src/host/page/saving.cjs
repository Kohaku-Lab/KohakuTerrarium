/** Writes what the page offers for download to a place the user chooses. */

const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { pipeline } = require('node:stream/promises')
const http = require('node:http')
const https = require('node:https')

const plainName = (name) => path.basename(String(name || '').replace(/[\\/:*?"<>|\u0000-\u001f]/g, '_')) || 'download'

function answerOf(url, headers) {
  return new Promise((resolve, reject) => {
    const { get } = url.startsWith('https:') ? https : http
    get(url, { headers }, (answer) => {
      if (answer.statusCode === 200) return resolve(answer)
      answer.resume()
      reject(Error(`KT answered ${answer.statusCode}`))
    }).on('error', reject)
  })
}

/** `target(path)` gives `{url, headers}` of a file KT has; `data` is one the page made. */
async function save({ vscode, target, t }, { name, url, data }) {
  const folder = vscode.workspace.workspaceFolders?.[0]?.uri || vscode.Uri.file(os.homedir())
  const place = await vscode.window.showSaveDialog({ defaultUri: vscode.Uri.joinPath(folder, plainName(name)) })
  if (!place) return
  try {
    if (data) return await vscode.workspace.fs.writeFile(place, new Uint8Array(data))
    const { url: address, headers } = await target(url)
    const answer = await answerOf(address, headers)
    if (place.scheme === 'file') await pipeline(answer, fs.createWriteStream(place.fsPath))
    else {
      const chunks = []
      for await (const chunk of answer) chunks.push(chunk)
      await vscode.workspace.fs.writeFile(place, Buffer.concat(chunks))
    }
  } catch (error) {
    void vscode.window.showErrorMessage(t('KohakuTerrarium: the file could not be saved: {0}', error.message))
  }
}

module.exports = { save }
