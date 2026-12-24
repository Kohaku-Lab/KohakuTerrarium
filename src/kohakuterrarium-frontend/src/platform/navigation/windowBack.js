/**
 * Where Back leads through pages, it does what the close button of the topmost window
 * over them does; a window that cannot be closed stays, and so does the page. In the
 * desktop app and VS Code these windows leave Back alone.
 */

import { toValue } from "vue"

import { useBackClose } from "@/platform/navigation/useBackClose"
import { useShellKind } from "@/platform/device/useShellKind"
import { closeOverlay, keepsPages, openOverlay } from "@/platform/navigation/touchHistory"

const QUESTIONS = ["alert", "confirm", "prompt"]
let asked = 0

/** Whether Back closes every window here. */
export const windowsFollowBack = () => useShellKind().compact.value || keepsPages()

/** Let Back call `close` for a window that opened just now; the result is to be called once it is gone. */
export function windowOpened(close) {
  const overlay = { close, levels: 1 }
  if (windowsFollowBack()) openOverlay(overlay)
  return () => closeOverlay(overlay)
}

/** The same for a window drawn by a component: `isOpen` (a ref or getter) says when it shows. */
export function useWindowBack(close, isOpen = true) {
  useBackClose(close, () => Boolean(toValue(isOpen)) && windowsFollowBack())
}

/** The options of one question with `mark` among its classes. */
const marked = (options, mark) => ({
  ...options,
  customClass: [options?.customClass, mark].filter(Boolean).join(" "),
})

/** Every question of `box`, Element Plus's message box. */
export function closeQuestionsOnBack(box) {
  for (const kind of QUESTIONS) {
    const ask = box[kind]
    box[kind] = (message, title, options, appContext) => {
      const mark = `kt-question-${++asked}`
      const untitled = title !== null && typeof title === "object"
      const answer = untitled
        ? ask(message, marked(title, mark), undefined, appContext)
        : ask(message, title, marked(options, mark), appContext)
      const gone = windowOpened(() =>
        document.querySelector(`.${mark} .el-message-box__headerbtn`)?.click(),
      )
      return answer.finally(gone)
    }
  }
}
