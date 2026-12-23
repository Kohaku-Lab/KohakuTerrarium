/**
 * The controls a guide can point at. Each has `data-control` with its name in the page; a
 * name that ends with ":" is one of many and goes on with the thing it belongs to
 * (`key.edit:openai`). The managers read the same list (`studio/manage/point`).
 */
import CONTROLS from "../../../../kohakuterrarium/studio/manage/point/controls.json"

export { CONTROLS }

/** What is known about the control `name`; undefined when no page has it. */
export function controlOf(name) {
  const at = name.indexOf(":")
  return CONTROLS[at < 0 ? name : name.slice(0, at + 1)]
}
