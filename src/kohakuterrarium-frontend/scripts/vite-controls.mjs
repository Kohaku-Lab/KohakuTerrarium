/**
 * Vite plugin that leaves out of the page what only the managers on the server read in the
 * list of controls a guide can point at.
 */

const LIST = /studio\/manage\/point\/controls\.json$/

export function controlsOfPage() {
  return {
    name: "kt-controls-of-page",
    apply: "build",
    enforce: "pre",
    transform(code, id) {
      if (!LIST.test(id.replaceAll("\\", "/"))) return null
      const forPage = Object.entries(JSON.parse(code)).map(([name, { what: _, ...rest }]) => [
        name,
        rest,
      ])
      return { code: JSON.stringify(Object.fromEntries(forPage)), map: null }
    },
  }
}
