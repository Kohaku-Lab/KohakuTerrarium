import { fileURLToPath } from "node:url"

const inWorker = fileURLToPath(new URL("../src/platform/elk/inWorker.js", import.meta.url))

/**
 * Gives whoever imports ELK the one that works in a worker, so that its file
 * is there once. An alias would also hold where the dev server bundles Mermaid beforehand, and
 * there a `?url` cannot be loaded.
 */
export function oneElk() {
  return {
    name: "kt-one-elk",
    enforce: "pre",
    resolveId: {
      filter: { id: /^elkjs\/lib\/elk\.bundled\.js$/ },
      handler: () => inWorker,
    },
  }
}
