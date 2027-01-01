/**
 * PlantUML diagrams in the formatted view of a Markdown file. Only a server draws them: each one
 * stands there as its text, with a key that has plantuml.com draw those of the file while it is open.
 */

import { toRaw } from "vue"

const SERVER = "https://www.plantuml.com/plantuml/svg/"
const STANDARD = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
const PLANTUML = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_0"

/** The open files whose diagrams are drawn. */
const drawn = new WeakSet()
/** For each editor element, its `{ file, t }`. */
const editors = new WeakMap()
/** The text of each diagram on the page, by its element. */
const texts = new WeakMap()
let count = 0

/** Where plantuml.com shows the diagram of `text`: the whole text is in the address. */
export async function addressOf(text) {
  const packed = new Blob([text]).stream().pipeThrough(new CompressionStream("deflate-raw"))
  const bytes = new Uint8Array(await new Response(packed).arrayBuffer())
  const code = btoa(Array.from(bytes, (byte) => String.fromCharCode(byte)).join(""))
  return `${SERVER}${code.replace(/./g, (sign) => PLANTUML[STANDARD.indexOf(sign)])}`
}

function element(tag, className, text = "") {
  const made = document.createElement(tag)
  made.className = className
  made.textContent = text
  return made
}

function showText(place, { file, t }, failed = false) {
  const key = element(
    "button",
    "min-h-7 max-sm:min-h-11 px-2.5 rounded-md border border-solid border-warm-300 dark:border-warm-600 bg-transparent font-sans kt-text-caption text-warm-700 dark:text-warm-200 hover:border-iolite hover:text-iolite dark:hover:text-iolite-light cursor-pointer",
    t("ws.plantuml.draw"),
  )
  key.type = "button"
  key.dataset.test = "plantuml-draw"
  const line = element("div", "flex flex-wrap items-center gap-x-2.5 gap-y-1 mt-2 font-sans")
  // Vditor takes what is pressed inside a block for the wish to edit it.
  for (const kind of ["mousedown", "click", "keydown"])
    line.addEventListener(kind, (event) => event.stopPropagation())
  key.addEventListener("click", () => {
    drawn.add(toRaw(file()))
    const editor = place.closest(".vditor")
    for (const one of editor.querySelectorAll(".kt-plantuml")) void draw(one, editors.get(editor))
  })
  const said = t(failed ? "ws.plantuml.failed" : "ws.plantuml.who")
  line.append(key, element("span", "kt-text-caption text-warm-500 dark:text-warm-400", said))
  place.replaceChildren(element("div", "whitespace-pre-wrap font-mono", texts.get(place)), line)
}

async function draw(place, editor) {
  const text = texts.get(place)
  const picture = element("img", "max-w-full")
  picture.alt = text
  picture.addEventListener("error", () => showText(place, editor, true))
  try {
    picture.src = await addressOf(text)
    place.replaceChildren(picture)
  } catch {
    showText(place, editor, true)
  }
}

/** Takes the place of Vditor's own drawing, which would ask plantuml.com at once. */
class Instead extends Error {
  constructor(text) {
    super()
    this.id = `kt-plantuml-${++count}`
    queueMicrotask(() => {
      const place = document.getElementById(this.id)?.parentElement
      const editor = editors.get(place?.closest(".vditor"))
      if (!editor) return
      place.className = "kt-plantuml text-left"
      texts.set(place, text)
      if (drawn.has(toRaw(editor.file()))) void draw(place, editor)
      else showText(place, editor)
    })
  }

  // Vditor writes what it catches into the place of the diagram.
  toString() {
    return `<i id="${this.id}"></i>`
  }
}

export const plantumlEncoder = {
  encode(text) {
    throw new Instead(text)
  },
}

/** Show the diagrams in the editor at `el`; `file` gives the open file it is on. */
export function showPlantuml(el, file, t) {
  editors.set(el, { file, t })
}
