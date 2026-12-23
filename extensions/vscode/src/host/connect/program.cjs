/** KT as a program of this computer: where its command is, starting it, and installing it. */

const { spawn } = require('node:child_process')
const fs = require('node:fs/promises')
const os = require('node:os')
const path = require('node:path')

const { runFolder } = require('./folders.cjs')
const { readDaemonState } = require('./local.cjs')

const INSTALLERS = 'https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable'
const START_MS = 120_000
const MOST_OUTPUT = 4000

const windows = process.platform === 'win32'
const names = windows ? ['kt.exe', 'kt.cmd', 'kt.bat'] : ['kt']

/** Where the one-line install and `pip install --user` put commands, also before PATH says so. */
function usualFolders(env) {
  return windows
    ? [env.LOCALAPPDATA && path.join(env.LOCALAPPDATA, 'KohakuTerrarium', 'bin')].filter(Boolean)
    : [path.join(env.HOME || os.homedir(), '.local', 'bin')]
}

const isFile = (file) =>
  fs.stat(file).then(
    (found) => found.isFile(),
    () => false,
  )

/** The `kt` command: `chosen` when the user names one, else the first one found, or "". */
async function findCommand({ chosen = '', env = process.env } = {}) {
  if (chosen) return (await isFile(chosen)) ? chosen : ''
  const paths = (env.PATH || env.Path || '').split(path.delimiter).filter((one) => path.isAbsolute(one))
  for (const folder of [...paths, ...usualFolders(env)])
    for (const name of names) {
      const file = path.join(folder, name)
      if (await isFile(file)) return file
    }
  return ''
}

/** The environment without what VS Code sets for its own processes. */
function plainEnv(env) {
  return Object.fromEntries(Object.entries(env).filter(([name]) => !/^(ELECTRON_|VSCODE_)/i.test(name)))
}

/** Run `kt serve start`; it leaves a server behind that goes on without VS Code. */
function runStart(command, env) {
  // A batch file only runs through cmd, with quotes around the whole line.
  const [file, args, extra] = /\.(cmd|bat)$/i.test(command)
    ? [process.env.ComSpec || 'cmd.exe', ['/d', '/s', '/c', `""${command}" serve start"`], { windowsVerbatimArguments: true }]
    : [command, ['serve', 'start'], {}]
  return new Promise((resolve, reject) => {
    const running = spawn(file, args, {
      cwd: os.homedir(),
      env: plainEnv(env),
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
      timeout: START_MS,
      ...extra,
    })
    let said = ''
    const hear = (chunk) => (said = (said + chunk).slice(-MOST_OUTPUT))
    running.stdout.on('data', hear)
    running.stderr.on('data', hear)
    running.on('error', reject)
    running.on('exit', (code) => (code === 0 ? resolve() : reject(Error(said.trim() || `kt serve start: ${code}`))))
  })
}

/** Start KT and wait until it says where it listens; throws with what it said when it does not start. */
async function start(command, { env = process.env, patience = START_MS } = {}) {
  await runStart(command, env)
  for (const until = Date.now() + patience; Date.now() < until;) {
    if ((await readDaemonState(env))?.bound === true) return
    await new Promise((resolve) => setTimeout(resolve, 250))
  }
  throw Error(`kt serve start: ${path.join(runFolder(env), 'web.log')}`)
}

/** `{line, file, args}` of the one-line install: what the user reads, and how it is run. */
function installer() {
  if (windows) {
    const line = `irm ${INSTALLERS}/install.ps1 | iex`
    return { line, file: 'powershell.exe', args: ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', line] }
  }
  const from = `${INSTALLERS}/install.sh`
  return { line: `curl -fsSL ${from} | sh`, file: '/bin/sh', args: ['-c', `(curl -fsSL ${from} || wget -qO- ${from}) | sh`] }
}

module.exports = { findCommand, installer, start }
