/** What a request of an extension over `kt.api` may say. */

const TAKES =
  "params headers timeout signal responseType onUploadProgress keepalive method url data".split(" ")
const ANSWERS = ["", "json", "text", "blob", "arraybuffer"]

const told = new Set()

function tellOnce(pkg, what) {
  const line = `[ui-extensions] ${pkg}: kt.api leaves out ${what}`
  if (told.has(line)) return
  told.add(line)
  console.warn(line)
}

/** The part of `config` that `kt.api` takes; the console names the rest once for each extension. */
export function requestOptions(pkg, config) {
  const taken = {}
  for (const [name, value] of Object.entries(config || {})) {
    if (value === undefined) continue
    if (!TAKES.includes(name)) tellOnce(pkg, `the option "${name}"`)
    else if (name === "responseType" && !ANSWERS.includes(value ?? ""))
      tellOnce(pkg, `the responseType "${value}"`)
    else taken[name] = value
  }
  return taken
}
