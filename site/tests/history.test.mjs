import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import fs from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { after, before, test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { promisify } from 'node:util'

const run = promisify(execFile)
const site = fileURLToPath(new URL('..', import.meta.url))
const CONFIG = `export default { docsDir: '../docs', url: 'https://docs.example', defaultLocale: 'en', locales: { en: { label: 'English', homePage: 'README.md', site: { title: 'Small' }, home: { title: 'Small' }, sidebar: [{ text: 'Docs', items: ['README.md', 'page.md'] }] } } }\n`
const BUILD = process.platform === 'win32' ? ['cmd', ['/d', '/c', 'npm run build']] : ['npm', ['run', 'build']]
let folder

const git = (cwd, ...args) => run('git', ['-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'commit.gpgsign=false', '-C', cwd, ...args])

/** A repository with docs from 2020 and a later commit, built by the build command of this site without its downloads. */
before(async () => {
  folder = await fs.mkdtemp(path.join(os.tmpdir(), 'kt-history-'))
  const source = path.join(folder, 'source')
  for (const name of ['docs/en', 'site/tools']) await fs.mkdir(path.join(source, name), { recursive: true })
  for (const name of ['README', 'page']) await fs.writeFile(path.join(source, `docs/en/${name}.md`), `# ${name}\n\nText.\n`)
  await fs.writeFile(path.join(source, 'site/docs.config.js'), CONFIG)
  await fs.writeFile(path.join(source, '.gitignore'), 'node_modules\ndist\n')
  await fs.copyFile(path.join(site, 'tools/history.mjs'), path.join(source, 'site/tools/history.mjs'))
  const own = JSON.parse(await fs.readFile(path.join(site, 'package.json'), 'utf8'))
  own.scripts.build = own.scripts.build.replace(' && node tools/get.mjs', '')
  await fs.writeFile(path.join(source, 'site/package.json'), JSON.stringify(own))
  await run('git', ['init', '-q', source])
  await git(source, 'config', 'uploadpack.allowFilter', 'true')
  await git(source, 'add', '.')
  process.env.GIT_COMMITTER_DATE = '2020-03-04T12:00:00Z'
  await git(source, 'commit', '-qm', 'one')
  delete process.env.GIT_COMMITTER_DATE
  await fs.writeFile(path.join(source, 'later.txt'), 'later\n')
  await git(source, 'add', '.')
  await git(source, 'commit', '-qm', 'two')
})
after(() => fs.rm(folder, { recursive: true, force: true }))

for (const [name, dated, says] of [
  ['with a remote', true, /^Fetched the history/m],
  ['without a remote', false, /^Building without the dates .*no remote$/m],
]) {
  test(`a shallow clone ${name} builds, ${dated ? 'with' : 'without'} the dates of the pages, and says so`, async () => {
    const clone = path.join(folder, dated ? 'near' : 'alone')
    await run('git', ['clone', '-q', '--depth', '1', pathToFileURL(path.join(folder, 'source')).href, clone])
    if (!dated) await git(clone, 'remote', 'remove', 'origin')
    const modules = path.join(clone, 'site/node_modules')
    await fs.symlink(path.join(site, 'node_modules'), modules, 'junction')
    try {
      const { stdout } = await run(...BUILD, { cwd: path.join(clone, 'site') })
      assert.match(stdout, says)
    } finally {
      await fs.unlink(modules)
    }
    const page = await fs.readFile(path.join(clone, 'site/dist/en/docs/page.html'), 'utf8')
    assert.match(page, /Text\./)
    assert.equal(page.includes('Mar 4, 2020'), dated)
  })
}
