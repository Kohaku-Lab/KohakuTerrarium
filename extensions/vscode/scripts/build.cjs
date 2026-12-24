/** Builds the extension into `dist`: its own code, the bridge of the page, and KT's page itself. */

const { execFileSync } = require('node:child_process')
const fs = require('node:fs')
const path = require('node:path')
const esbuild = require('esbuild')

const root = path.resolve(__dirname, '..')
const dist = path.join(root, 'dist')
const repository = path.resolve(root, '..', '..')
const frontend = path.join(repository, 'src', 'kohakuterrarium-frontend')

/** The version of KT whose page is packed. */
function ktVersion() {
  const project = fs.readFileSync(path.join(repository, 'pyproject.toml'), 'utf8')
  return /^version = "([^"]+)"/m.exec(project)[1]
}

async function buildCode() {
  await esbuild.build({
    entryPoints: [path.join(root, 'src', 'extension.cjs')],
    outfile: path.join(dist, 'extension.cjs'),
    bundle: true,
    platform: 'node',
    format: 'cjs',
    target: 'node20',
    external: ['vscode'],
    define: { KT_MADE: JSON.stringify(ktVersion()) },
    sourcemap: true,
  })
  await esbuild.build({
    entryPoints: [path.join(root, 'src', 'bridge', 'index.mjs')],
    outfile: path.join(dist, 'bridge.js'),
    bundle: true,
    format: 'iife',
    target: 'chrome120',
  })
}

function buildPage() {
  const page = path.join(dist, 'page')
  const run = (...args) => execFileSync(process.execPath, args, { cwd: frontend, stdio: 'inherit' })
  run('node_modules/vite/bin/vite.js', 'build', '--base', './', '--outDir', page, '--emptyOutDir')
  run('scripts/fix-surrogate-escapes.mjs', page)
  run('scripts/check-startup-assets.mjs', page)
}

async function main() {
  const codeOnly = process.argv.includes('--code')
  if (!codeOnly) fs.rmSync(dist, { recursive: true, force: true })
  fs.mkdirSync(dist, { recursive: true })
  await buildCode()
  if (!codeOnly) buildPage()
}

main().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
