/** Vite plugin that puts the license of every bundled font, of the Markdown editor and of the figures in the build, in `licenses/`. */

import { readFileSync } from "node:fs"
import { createRequire } from "node:module"

const { resolve } = createRequire(import.meta.url)
const LICENSES = {
  "inter.txt": resolve("@fontsource-variable/inter/LICENSE"),
  "jetbrains-mono.txt": resolve("@fontsource-variable/jetbrains-mono/LICENSE"),
  "noto-sans-tc.txt": resolve("@fontsource-variable/noto-sans-tc/LICENSE"),
  "vditor.txt": resolve("vditor/LICENSE"),
  "figures.md": new URL("../../../LICENSE-figures.md", import.meta.url),
}

export function licenses() {
  return {
    name: "kt-licenses",
    apply: "build",
    generateBundle() {
      for (const [name, file] of Object.entries(LICENSES))
        this.emitFile({ type: "asset", fileName: `licenses/${name}`, source: readFileSync(file) })
    },
  }
}
