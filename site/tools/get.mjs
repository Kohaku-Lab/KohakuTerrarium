/**
 * Last step of `npm run build`: puts what `/get/` hands on into the built site, `dist` or the folder given. What does
 * not come, or is too large, is left out and named; `functions/get/` fetches it when somebody asks.
 */
import fs from 'node:fs/promises'
import path from 'node:path'
import { archiveOf, bytesOf, fileOf, keyOf, sha256, versionsIn } from '../src/get/copies.mjs'
import { CHANNELS, MARKET, RELEASE_FILES, sourceOf } from '../src/get/places.mjs'

const out = path.resolve(process.argv[2] || 'dist', 'get')

/** Cloudflare Pages refuses a whole deploy for one file over 25 MiB. */
const LARGEST = 20_000_000
/** So many without an answer in a row, and the others are not asked: a build has 20 minutes. */
const ENOUGH = 3
let silent = 0

async function read(url) {
  if (silent >= ENOUGH) return null
  try {
    const answer = await fetch(url, { signal: AbortSignal.timeout(30_000) })
    const bytes = answer.ok ? await bytesOf(answer, LARGEST) : null
    silent = 0
    if (bytes) return Buffer.from(bytes)
    console.warn(`[get] ${answer.ok ? `over ${LARGEST / 1e6} MB` : answer.status} ${url}`)
  } catch (error) {
    silent += 1
    console.warn(`[get] ${url}: ${error.cause?.code || error.message}`)
  }
  return null
}

async function put(name, bytes) {
  const file = path.join(out, name)
  await fs.mkdir(path.dirname(file), { recursive: true })
  await fs.writeFile(file, bytes)
}

const names = ['market/registry.yaml', 'models/api.json', ...CHANNELS.flatMap((channel) => [`${channel}.json`, ...RELEASE_FILES].map((file) => `releases/${channel}/${file}`))]
for (const name of names) {
  const bytes = await read(sourceOf(name))
  if (bytes) await put(name, bytes)
}

const market = await read(MARKET)
const copies = {}
for (const version of market ? versionsIn(market.toString('utf8')) : []) {
  const bytes = await read(archiveOf(version))
  if (!bytes) continue
  await put(`packages/${fileOf(version)}`, bytes)
  copies[keyOf(version)] = { file: fileOf(version), sha256: await sha256(bytes) }
}
await put('packages/copies.json', JSON.stringify({ copies }))
console.log(`[get] ${Object.keys(copies).length} packages`)
