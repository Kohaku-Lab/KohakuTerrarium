import { closeOverlay, openOverlay } from "@/nav/touchHistory"

const KINDS = ["alert", "confirm", "prompt"]
let asked = 0

/** The options of one question with `mark` among its classes. */
const marked = (options, mark) => ({
  ...options,
  customClass: [options?.customClass, mark].filter(Boolean).join(" "),
})

/**
 * Let the browser's Back close an open question of `box` (Element Plus's
 * message box), as its close button does; one without that button stays.
 */
export function closeQuestionsOnBack(box) {
  for (const kind of KINDS) {
    const ask = box[kind]
    box[kind] = (message, title, options, appContext) => {
      const mark = `kt-question-${++asked}`
      const overlay = {
        close: () => document.querySelector(`.${mark} .el-message-box__headerbtn`)?.click(),
        levels: 1,
      }
      const untitled = title !== null && typeof title === "object"
      const answer = untitled
        ? ask(message, marked(title, mark), undefined, appContext)
        : ask(message, title, marked(options, mark), appContext)
      openOverlay(overlay)
      return answer.finally(() => closeOverlay(overlay))
    }
  }
}
