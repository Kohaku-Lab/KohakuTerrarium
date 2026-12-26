/** Completes the history of a shallow clone: the build reads from it when each page of the docs last changed. */
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'

const run = promisify(execFile)
const MINUTES = 5

async function git(...args) {
  const { stdout } = await run('git', args, { env: { ...process.env, GIT_TERMINAL_PROMPT: '0' }, timeout: MINUTES * 60_000, maxBuffer: 1 << 26 })
  return stdout.trim()
}
const shallow = async () => (await git('rev-parse', '--is-shallow-repository')) === 'true'

try {
  if (await shallow()) {
    const [remote] = (await git('remote')).split('\n')
    if (!remote) throw new Error('the clone has no remote')
    // Commits and folders only: the dates need no contents of files.
    await git('fetch', '--quiet', '--unshallow', '--no-tags', '--filter=blob:none', remote, await git('rev-parse', 'HEAD'))
    if (await shallow()) throw new Error('the clone is still shallow')
    console.log('Fetched the history of the repository for the dates of the pages.')
  }
} catch (error) {
  const reason = (error.stderr?.trim() || error.message).split('\n')[0]
  console.log(`Building without the dates of the pages, the history of the repository is missing: ${reason}`)
}
