/**
 * In the touch shell, the browser's Back does what the close button of the
 * topmost window does; a window that cannot be closed stays, and so does the
 * page. On the desktop these windows leave Back alone.
 */

import { getCurrentInstance, ref, toValue, watch } from "vue"

import { useBackClose } from "@/composables/useBackClose"
import { useShellKind } from "@/composables/useShellKind"
import { closeOverlay, openOverlay } from "@/nav/touchHistory"

const QUESTIONS = ["alert", "confirm", "prompt"]
let asked = 0

/** Let Back call `close` for a window that opened just now; the result is to be called once it is gone. */
export function windowOpened(close) {
  const overlay = { close, levels: 1 }
  if (useShellKind().compact.value) openOverlay(overlay)
  return () => closeOverlay(overlay)
}

/** The same for a window drawn by a component: `isOpen` (a ref or getter) says when it shows. */
export function useWindowBack(close, isOpen = true) {
  const { compact } = useShellKind()
  useBackClose(close, () => compact.value && Boolean(toValue(isOpen)))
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

/** Every window of `component`, Element Plus's dialog or drawer. */
export function closeDialogsOnBack(component) {
  const { setup } = component
  component.setup = (props, context) => {
    const dialog = getCurrentInstance()
    const showing = ref(false)
    watch(
      () => props.modelValue,
      (open) => (showing.value = open),
      { immediate: true },
    )
    // `modelValue` stays true until a closing dialog has faded out.
    const { emit } = dialog
    dialog.emit = (event, ...args) => {
      if (event === "close") showing.value = false
      return emit(event, ...args)
    }
    const render = setup(props, context)
    useWindowBack(() => {
      if (props.showClose || props.closeOnClickModal) dialog.exposed.handleClose()
    }, showing)
    return render
  }
}
