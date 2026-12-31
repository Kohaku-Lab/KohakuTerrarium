/**
 * The files that a page names as its disk does: `D:/a/b.mp4`, `file:///D:/a/b.mp4`,
 * `../b.mp4`. `root` is the whole path of the folder that loads from the address `base`, and
 * `own` the name of the page below it; `elsewhere` holds, by their whole path, the names below
 * `base` of files outside that folder.
 *
 * `wholeOf(address)` is the whole path that an address stands for, `addressOf` that from which
 * it loads; null when there is none. `learn(more)` adds to `elsewhere`.
 *
 * The app frame gets this function as text, so it uses nothing outside itself.
 */
export function onDisk(win, { base, own, root = "", elsewhere = {} }) {
  const drive = /^[a-z]:(?=\/)/i.exec(root)?.[0] || ""
  const same = (path) => (drive || root.startsWith("//") ? path.toLowerCase() : path)
  const known = new win.Map()

  const learn = (more) => {
    for (const [path, name] of win.Object.entries(more)) known.set(same(path), name)
  }
  learn(elsewhere)

  const plain = (text) => {
    try {
      return decodeURIComponent(text)
    } catch {
      return text
    }
  }
  const slashes = (text) => text.replace(/\\/g, "/").replace(/(?!^)\/{2,}/g, "/")

  const wholeOf = (address) => {
    let text = String(address)
      .slice(0, 9000)
      .trim()
      .replace(/[?#].*/s, "")
    const isUrl = /^file:/i.test(text)
    if (!root || !text) return null
    if (!isUrl && /^(\/\/|(?![a-z]:[\\/])[a-z][a-z\d+.-]*:)/i.test(text)) return null
    if (isUrl) text = text.replace(/^file:(\/\/(localhost)?(?=\/))?/i, "")
    text = slashes(plain(text)).replace(/^\/(?=[a-z]:\/)/i, "")
    if (/^\/(?!\/)/.test(text)) text = drive + text
    else if (!/^(\/\/|[a-z]:\/)/i.test(text)) text = root + own.replace(/[^/]*$/, "") + text
    const steps = []
    for (const step of text.split("/")) {
      if (step === "..") steps.length > 1 && steps.pop()
      else if (step !== ".") steps.push(step)
    }
    return steps.join("/")
  }

  const addressOf = (address) => {
    const whole = wholeOf(address)
    if (whole === null) return null
    const isBelow = same(whole).startsWith(same(root))
    const name = isBelow ? whole.slice(root.length) : known.get(same(whole))
    if (name === undefined) return null
    const rest = /[?#].*$/s.exec(String(address).trim())?.[0] || ""
    return base + name.split("/").map(encodeURIComponent).join("/") + rest
  }

  return { wholeOf, addressOf, learn }
}
