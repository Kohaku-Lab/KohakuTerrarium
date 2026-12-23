const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const { execFileSync } = require('node:child_process')
const yauzl = require('yauzl')
const { tempFolder } = require('./tempFolder.cjs')

const ROOT = path.resolve(__dirname, '..')

function read(relative) {
  return fs.readFileSync(path.join(ROOT, relative), 'utf8')
}

function normalizeNewlines(text) {
  return text.replace(/\r\n/g, '\n')
}

function readZipEntry(archive, entryName) {
  return new Promise((resolve, reject) => {
    yauzl.open(archive, { lazyEntries: true }, (openError, zip) => {
      if (openError) return reject(openError)
      let settled = false
      const finish = (error, value) => {
        if (settled) return
        settled = true
        zip.close()
        if (error) reject(error)
        else resolve(value)
      }
      zip.readEntry()
      zip.on('entry', (entry) => {
        if (entry.fileName !== entryName) return zip.readEntry()
        zip.openReadStream(entry, (streamError, stream) => {
          if (streamError) return finish(streamError)
          const chunks = []
          stream.on('data', (chunk) => chunks.push(chunk))
          stream.on('end', () => finish(null, Buffer.concat(chunks).toString('utf8')))
          stream.on('error', finish)
        })
      })
      zip.on('end', () => finish(Error(`${entryName} not found in ${archive}`)))
      zip.on('error', finish)
    })
  })
}

test('every text of the package is there in all six languages', () => {
  const manifest = read('package.json')
  const names = [...manifest.matchAll(/"%([^%]+)%"/g)].map((match) => match[1])
  const languages = ['zh-tw', 'zh-cn', 'ja', 'ko', 'de']
  for (const file of ['package.nls.json', ...languages.map((one) => `package.nls.${one}.json`)])
    assert.deepEqual(
      names.filter((name) => !JSON.parse(read(file))[name]),
      [],
      file,
    )

  const sources = fs.readdirSync(path.join(ROOT, 'src', 'host'), { recursive: true }).filter((name) => name.endsWith('.cjs'))
  const said = sources.flatMap((name) =>
    [...read(path.join('src', 'host', name)).matchAll(/\bt\(\s*'((?:[^'\\]|\\.)+)'/g)].map((match) => match[1]),
  )
  assert.ok(said.length > 5)
  for (const language of languages) {
    const words = JSON.parse(read(`l10n/bundle.l10n.${language}.json`))
    assert.deepEqual(
      said.filter((text) => !words[text]),
      [],
      language,
    )
  }
})

test('packaged VSIX carries the repository license', async () => {
  const folder = tempFolder('kt-license-')
  for (const name of [
    'package.json',
    '.vscodeignore',
    'README.md',
    'LICENSE',
    'media',
    'l10n',
    ...fs.readdirSync(ROOT).filter((one) => one.startsWith('package.nls')),
  ]) {
    fs.cpSync(path.join(ROOT, name), path.join(folder, name), { recursive: true })
  }
  fs.mkdirSync(path.join(folder, 'dist'))
  fs.writeFileSync(path.join(folder, 'dist', 'extension.cjs'), '')
  const archive = path.join(folder, 'extension.vsix')
  execFileSync(
    process.execPath,
    [path.join(ROOT, 'node_modules', '@vscode', 'vsce', 'vsce'), 'package', '--no-dependencies', '--out', archive],
    { cwd: folder, stdio: 'pipe' },
  )
  assert.equal(normalizeNewlines(await readZipEntry(archive, 'extension/LICENSE.txt')), normalizeNewlines(read('LICENSE')))
})
