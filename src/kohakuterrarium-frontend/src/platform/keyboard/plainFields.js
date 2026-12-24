/**
 * Fields for names of models, commands, addresses and other words of a machine: the keyboard of
 * a phone or tablet starts them with no capital letter and corrects nothing.
 */

/** Every field of the settings, and each one that asks for no spelling. */
const PLAIN =
  '[data-settings-layout] :is(input, textarea), :is(input, textarea)[spellcheck="false"]'

/** Tell the keyboard before it opens. Returns the function that ends it. */
export function installPlainFields(root = document) {
  const tell = ({ target }) => {
    if (!target?.matches?.(PLAIN) || target.hasAttribute("autocapitalize")) return
    target.setAttribute("autocapitalize", "off")
    target.setAttribute("autocorrect", "off")
  }
  root.addEventListener("pointerdown", tell, true)
  root.addEventListener("focusin", tell, true)
  return () => {
    root.removeEventListener("pointerdown", tell, true)
    root.removeEventListener("focusin", tell, true)
  }
}
