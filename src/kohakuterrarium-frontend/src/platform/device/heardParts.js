/** What a screen reader hears of a part that has the focus: nothing twice, and what is chosen in a list of Element Plus. */

import { ElIcon } from "element-plus"

const SELECT = ".el-select [role=combobox]"
const CHOSEN = ".el-select__selection"
/** A box with a question is read as a whole; any other dialog only by its title. */
const DIALOG = "[role=dialog][aria-describedby]:is(.el-dialog, .el-drawer, .el-overlay-dialog)"

let ids = 0

/** A choice list says what is chosen in it. */
function tellChosen(field) {
  const chosen = field.closest(".el-select").querySelector(CHOSEN)
  if (!chosen || field.hasAttribute("aria-describedby")) return
  chosen.id ||= `el-chosen-${++ids}`
  field.setAttribute("aria-describedby", chosen.id)
}

/** The hint for the mouse is no second description of a part whose name says it already. */
function sayOnce(el) {
  const told = el.getAttribute("aria-label")
  const described = el.hasAttribute("aria-describedby") || el.hasAttribute("aria-description")
  if (told && el.title && told.includes(el.title) && !described)
    el.setAttribute("aria-description", " ")
}

function onFocusin({ target }) {
  if (!target.matches) return
  sayOnce(target)
  if (target.matches(SELECT)) tellChosen(target)
  target.closest(DIALOG)?.removeAttribute("aria-describedby")
}

export function installHeardParts() {
  const hide = {
    mounted() {
      this.$el.setAttribute?.("aria-hidden", "true")
    },
  }
  ElIcon.mixins = [...(ElIcon.mixins || []), hide]
  window.addEventListener("focusin", onFocusin, true)
}
