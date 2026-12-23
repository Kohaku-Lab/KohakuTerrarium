const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')

const made = []

process.on('exit', () => {
  for (const folder of made) fs.rmSync(folder, { recursive: true, force: true, maxRetries: 3 })
})

/** A new temporary folder that is gone when the test file ends, also after a failure. */
function tempFolder(prefix) {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), prefix))
  made.push(folder)
  return folder
}

module.exports = { tempFolder }
