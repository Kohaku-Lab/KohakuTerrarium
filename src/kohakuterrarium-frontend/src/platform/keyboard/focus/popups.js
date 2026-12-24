const visible = (el) =>
  el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden"

/** The dropdowns, drawers and message boxes that are open; hidden ones left in the page do not count. */
export const openPopups = () =>
  [...document.querySelectorAll(".el-select__popper, .el-dropdown__popper, .el-overlay")].filter(
    visible,
  )

/** Whether one of them takes Escape first. */
export const popupOpen = () => openPopups().length > 0
