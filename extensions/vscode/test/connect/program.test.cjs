const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')

const { readDaemonState } = require('../../src/host/connect/local.cjs')
const { findCommand, start } = require('../../src/host/connect/program.cjs')
const { tempFolder } = require('../tempFolder.cjs')

const windows = process.platform === 'win32'

/** Puts a `kt` into `folder` that runs `body`, a script for Node. */
function putKt(folder, body) {
  fs.mkdirSync(folder, { recursive: true })
  const script = path.join(folder, 'kt-body.cjs')
  fs.writeFileSync(script, body)
  const command = path.join(folder, windows ? 'kt.cmd' : 'kt')
  fs.writeFileSync(
    command,
    windows ? `@"${process.execPath}" "${script}" %*\r\n` : `#!/bin/sh\nexec "${process.execPath}" "${script}" "$@"\n`,
  )
  fs.chmodSync(command, 0o755)
  return command
}

test('KT is found where the installer puts it, starts, and says what is wrong when it does not', async () => {
  const home = tempFolder('kt home ')
  const env = {
    ...process.env,
    PATH: '',
    Path: '',
    HOME: home,
    LOCALAPPDATA: home,
    KT_CONFIG_DIR: path.join(home, 'config'),
    KT_SERVER_RUN_DIR: '',
    ELECTRON_RUN_AS_NODE: '1',
    VSCODE_PID: '1',
  }
  assert.equal(await findCommand({ env }), '')

  const place = windows ? path.join(home, 'KohakuTerrarium', 'bin') : path.join(home, '.local', 'bin')
  const command = putKt(
    place,
    `const fs = require('node:fs')
     const run = process.env.KT_CONFIG_DIR + '/run'
     fs.mkdirSync(run, { recursive: true })
     const left = Object.keys(process.env).filter((name) => /^(ELECTRON|VSCODE)_/.test(name))
     fs.writeFileSync(run + '/web.json', JSON.stringify({ bound: true, args: process.argv.slice(2), left }))`,
  )
  assert.equal(await findCommand({ env }), command)
  await start(command, { env })
  assert.deepEqual(await readDaemonState(env), { bound: true, args: ['serve', 'start'], left: [] })

  putKt(place, `console.log('Port 8001 is taken'); process.exit(1)`)
  await assert.rejects(start(command, { env }), /Port 8001 is taken/)
  assert.equal(await findCommand({ env, chosen: path.join(home, 'nothing') }), '')
})
