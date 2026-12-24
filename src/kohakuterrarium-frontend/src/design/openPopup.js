const visible = (el) =>
  el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden"

/** Whether an open dropdown, drawer or message box takes Escape first; hidden ones left in the page do not count. */
export function popupOpen() {
  return [...document.querySelectorAll(".el-select__popper, .el-overlay")].some(visible)
}
