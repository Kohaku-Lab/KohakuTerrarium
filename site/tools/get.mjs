/**
 * Last step of `npm run build`: puts what `/get/` hands on into the built site, `dist` or the folder given. What does
 * not come is left out and named; `functions/get/` fetches it when somebody asks.
 */
import fs from 'node:fs/promises'
import path from 'node:path'
import { archiveOf, fileOf, keyOf, sha256, versionsIn } from '../src/get/copies.mjs'
import { CHANNELS, MARKET, RELEASE_FILES, sourceOf } from '../src/get/places.mjs'

const out = path.resolve(process.argv[2] || 'dist', 'get')

async function read(url) {
  try {
    const answer = await fetch(url, { signal: AbortSignal.timeout(60_000) })
    if (answer.ok) return Buffer.from(await answer.arrayBuffer())
    console.warn(`[get] ${answer.status} ${url}`)
  } catch (error) {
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
