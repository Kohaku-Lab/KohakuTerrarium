import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import path from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'

const site = fileURLToPath(new URL('..', import.meta.url))

test('every piece of code on the build page runs and prints what the page shows', () => {
  const run = spawnSync(process.env.KT_PYTHON || 'python', [path.join(site, 'tools/snippets/run.py')], { cwd: site, encoding: 'utf8' })
  assert.equal(run.status, 0, `${run.error ?? ''}${run.stdout}${run.stderr}\nKT_PYTHON names the Python that has KohakuTerrarium.`)
})
