/**
 * Writes a Brotli copy, `<name>.br`, beside every text asset of the build, but not beside what the
 * Markdown editor loads for one rare kind of drawing: the server packs that when it is asked for.
 * The server sends it to clients that accept Brotli.
 *
 * Usage: node scripts/compress-assets.mjs [distDir]
 */

import { readFile, readdir, writeFile } from "node:fs/promises"
import { dirname, extname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { promisify } from "node:util"
import { brotliCompress, constants } from "node:zlib"

const compress = promisify(brotliCompress)
const TEXT = new Set([".css", ".html", ".js", ".json", ".mjs", ".svg", ".ttf", ".txt", ".wasm"])
const MIN_BYTES = 1024
const RARE = /[\\/]vditor-[^\\/]+[\\/]dist[\\/]js[\\/](?!lute|icons|i18n)/

/** Compress the assets of `dist`, also those in folders; returns how many files, and bytes before and after. */
export async function compressAssets(dist) {
  const entries = await readdir(join(dist, "assets"), { recursive: true, withFileTypes: true })
  const files = entries
    .filter((entry) => entry.isFile() && TEXT.has(extname(entry.name)))
    .map((entry) => join(entry.parentPath, entry.name))
    .filter((file) => !RARE.test(file))
  const total = { files: 0, plain: 0, packed: 0 }
  await Promise.all(
    files.map(async (file) => {
      const plain = await readFile(file)
      if (plain.length < MIN_BYTES) return
      const packed = await compress(plain, {
        params: {
          [constants.BROTLI_PARAM_QUALITY]: constants.BROTLI_MAX_QUALITY,
          [constants.BROTLI_PARAM_SIZE_HINT]: plain.length,
        },
      })
      await writeFile(`${file}.br`, packed)
      total.files++
      total.plain += plain.length
      total.packed += packed.length
    }),
  )
  return total
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const here = dirname(fileURLToPath(import.meta.url))
  const total = await compressAssets(
    process.argv[2] || join(here, "../../kohakuterrarium/web_dist"),
  )
  const kb = (bytes) => Math.round(bytes / 1024)
  console.log(`brotli: ${total.files} files, ${kb(total.plain)} KB to ${kb(total.packed)} KB`)
}
