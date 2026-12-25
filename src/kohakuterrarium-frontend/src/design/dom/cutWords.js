/** Words that do not fit and end in "…" show their whole text as a title under the mouse. */

const LONGEST = 600
const ABOVE = 4
// The mouse rests this long (ms) on something before it is measured; a title comes later than that.
const REST_MS = 120

/** The nearest element around `start` whose words end in "…"; null when they fit. */
function cutAround(start) {
  let element = start
  for (let i = 0; element instanceof HTMLElement && i < ABOVE; i++) {
    const style = getComputedStyle(element)
    const lines = Number(style.webkitLineClamp) > 0
    if (lines && element.scrollHeight > element.clientHeight + 1) return element
    if (style.textOverflow === "ellipsis" && element.scrollWidth > element.clientWidth)
      return element
    element = element.parentElement
  }
  return null
}

/** Watch the mouse on the page. Returns what ends that. */
export function installCutWords(root = document) {
  const ours = new WeakSet()
  let timer = 0
  const onOver = ({ target }) => {
    clearTimeout(timer)
    if (target instanceof HTMLElement) timer = setTimeout(look, REST_MS, target)
  }
  const look = (target) => {
    const titled = target.closest("[title], .el-tooltip__trigger")
    if (titled && !ours.has(titled)) return
    if (titled) {
      titled.removeAttribute("title")
      ours.delete(titled)
    }
    const cut = cutAround(target)
    const words = cut?.textContent.trim()
    if (!words) return
    cut.title = words.slice(0, LONGEST)
    ours.add(cut)
  }
  root.addEventListener("mouseover", onOver, { passive: true })
  return () => {
    clearTimeout(timer)
    root.removeEventListener("mouseover", onOver)
  }
}
