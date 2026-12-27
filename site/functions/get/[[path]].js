/**
 * `/get/…`: the file as it is at its source now, kept for a few minutes, else the copy of the last build of the site.
 * So a release and a new package are there without a build, and an outage of GitHub is not seen here.
 */
import { archiveOf, bytesOf, fileOf, keyOf, sha256, versionsIn } from '../../src/get/copies.mjs'
import { INDEX_TYPE, MARKET, OLD_INDEX_TYPE, pageOf, sourceOf, typeOf, withFiles } from '../../src/get/places.mjs'

const MINUTES = 60
const DAY = 24 * 60 * MINUTES
/** `NEW_AT_ONCE` of these are held at once, of the 128 MB there are. A larger package waits for the next build. */
const LARGEST = 5_000_000
/** Cloudflare gives one request of a visitor 50 requests of its own. */
const NEW_AT_ONCE = 10

const ask = (url, seconds, more) => fetch(url, { cf: { cacheEverything: true, cacheTtlByStatus: { '200-299': seconds, '400-599': 0 } }, headers: { 'User-Agent': 'KohakuTerrarium-site', ...more } })

async function live(url, seconds, more) {
  try {
    const answer = await ask(url, seconds, more)
    return answer.ok ? answer : null
  } catch {
    return null
  }
}

const built = async ({ request, env }, name) => {
  const answer = await env.ASSETS.fetch(new URL(`/get/${name}`, request.url))
  return answer.ok ? answer : null
}

const give = (body, name, seconds = 5 * MINUTES) =>
  new Response(body, { headers: { 'Content-Type': typeOf(name), 'Cache-Control': `public, max-age=${seconds}`, 'X-Content-Type-Options': 'nosniff' } })

/** Every copy with its checksum: those of the build, and what the marketplace has got since. */
async function listed(context) {
  const kept = await built(context, 'packages/copies.json')
  const copies = kept ? (await kept.json()).copies : {}
  const market = await live(MARKET, 5 * MINUTES)
  const missing = market ? versionsIn(await market.text()).filter((version) => !copies[keyOf(version)]) : []
  await Promise.all(
    missing.slice(0, NEW_AT_ONCE).map(async (version) => {
      const answer = await live(archiveOf(version), DAY)
      const bytes = answer && (await bytesOf(answer, LARGEST).catch(() => null))
      if (bytes) copies[keyOf(version)] = { file: fileOf(version), sha256: await sha256(bytes) }
    }),
  )
  return copies
}

async function archive(context, name) {
  const kept = await built(context, name)
  if (kept) return kept.body
  const market = await live(MARKET, 5 * MINUTES)
  const version = market && versionsIn(await market.text()).find((one) => `packages/${fileOf(one)}` === name)
  return version ? (await live(archiveOf(version), DAY))?.body : null
}

async function library({ page, files }, accepted) {
  const type = !accepted || /json|\*\/\*/.test(accepted) ? INDEX_TYPE : OLD_INDEX_TYPE
  // Cloudflare keeps one answer for an address, whatever was accepted.
  const answer = await live(type === INDEX_TYPE ? page : `${page}?old`, 5 * MINUTES, { Accept: type })
  if (!answer?.headers.get('Content-Type')?.startsWith(type)) return null
  return new Response(withFiles(await answer.text(), files), { headers: { 'Content-Type': type, Vary: 'Accept', 'Cache-Control': `public, max-age=${5 * MINUTES}` } })
}

export async function onRequestGet(context) {
  const name = [context.params.path || []].flat().filter(Boolean).join('/')
  const page = pageOf(name)
  if (page) return (await library(page, context.request.headers.get('Accept'))) || new Response('Not found', { status: 404 })
  if (name === 'packages/copies.json') return give(JSON.stringify({ copies: await listed(context) }), name)
  if (name.startsWith('packages/')) {
    const body = await archive(context, name)
    return body ? give(body, name, DAY) : new Response('Not found', { status: 404 })
  }
  const source = sourceOf(name)
  const answer = source && ((await live(source, 5 * MINUTES)) || (await built(context, name)))
  return answer ? give(answer.body, name, name.startsWith('wheels/') ? DAY : undefined) : new Response('Not found', { status: 404 })
}
