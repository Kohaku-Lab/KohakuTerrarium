import { onBeforeUnmount, watch } from "vue"

const CONTROLS =
  'input:not([type="hidden"], [type="file"]), select, textarea, [role="switch"], [role="combobox"]'

const BUTTONS = "button:not([aria-describedby]), a[href]:not([aria-describedby])"

const isNamed = (el) =>
  Boolean(
    el.getAttribute("aria-label") || el.getAttribute("aria-labelledby") || el.closest("label"),
  )

/** Gives the controls inside the ref `el` that have no name of their own the text of `nameId`, and `hintId` as what is said about them; its buttons keep their words and are told to be about `nameId`. */
export function useRowName(el, nameId, hintId) {
  let looks = null
  function name() {
    for (const control of el.value?.querySelectorAll(CONTROLS) || []) {
      if (isNamed(control)) continue
      control.setAttribute("aria-labelledby", nameId)
      if (!control.hasAttribute("aria-describedby"))
        control.setAttribute("aria-describedby", hintId)
    }
    for (const button of el.value?.querySelectorAll(BUTTONS) || [])
      button.setAttribute("aria-describedby", nameId)
  }
  watch(
    el,
    (box) => {
      looks?.disconnect()
      if (!box) return
      name()
      looks = new MutationObserver(name)
      looks.observe(box, { childList: true, subtree: true })
    },
    { flush: "post" },
  )
  onBeforeUnmount(() => looks?.disconnect())
}
