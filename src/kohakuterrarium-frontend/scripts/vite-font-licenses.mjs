/** Vite plugin that puts the license of every bundled font in the build, as `licenses/<font>.txt`. */

import { readFileSync } from "node:fs"
import { createRequire } from "node:module"

const FONTS = ["inter", "jetbrains-mono"]
const { resolve } = createRequire(import.meta.url)

export function fontLicenses() {
  return {
    name: "kt-font-licenses",
    apply: "build",
    generateBundle() {
      for (const font of FONTS)
        this.emitFile({
          type: "asset",
          fileName: `licenses/${font}.txt`,
          source: readFileSync(resolve(`@fontsource-variable/${font}/LICENSE`)),
        })
    },
  }
}
