import { expect, it } from "vitest"

import { wheelAlong } from "@/design/dom/wheelAlong"

/** A row 100 px wide in a page, holding `width` px; answers how far it went and whether the page kept still. */
function turn({ from = 0, width = 300, height = 20, ...wheel }) {
  const row = document.createElement("div")
  let left = from
  Object.defineProperties(row, {
    clientWidth: { value: 100 },
    scrollWidth: { value: width },
    clientHeight: { value: 20 },
    scrollHeight: { value: height },
    scrollLeft: { get: () => left, set: (to) => (left = Math.min(Math.max(to, 0), width - 100)) },
  })
  row.addEventListener("wheel", wheelAlong)
  const event = new WheelEvent("wheel", { cancelable: true, ...wheel })
  row.dispatchEvent(event)
  return [left, event.defaultPrevented]
}

it.each([
  ["a turn moves the row and not the page", { deltaY: 80 }, [80, true]],
  ["back again", { from: 90, deltaY: -40 }, [50, true]],
  ["a wheel that counts in lines", { deltaY: 3, deltaMode: 1 }, [48, true]],
  ["at the end the page has it", { from: 200, deltaY: 80 }, [200, false]],
  ["a row that fits leaves it to the page", { width: 100, deltaY: 80 }, [0, false]],
  ["a trackpad that goes sideways moves it by itself", { deltaX: 30, deltaY: 10 }, [0, false]],
  ["Ctrl is for the zoom", { deltaY: 80, ctrlKey: true }, [0, false]],
  ["what also scrolls down does so", { height: 60, deltaY: 80 }, [0, false]],
])("%s", (_name, wheel, result) => {
  expect(turn(wheel)).toEqual(result)
})
