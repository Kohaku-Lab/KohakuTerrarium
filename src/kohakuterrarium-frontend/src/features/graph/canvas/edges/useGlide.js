/** The points a line is drawn along: those it is led along, and for a moment the way there when it takes another course. */

import { computed, onBeforeUnmount, shallowRef, watch } from "vue"

import { glideOf } from "@/features/graph/model/layout/route/glide"

const DURATION_MS = 150
/** A line that goes no farther than this, and than the node it follows, is simply there. */
const NEAR = 24

const between = (p, q) => Math.max(Math.abs(p.x - q.x), Math.abs(p.y - q.y))
const calm = () => window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches
const eased = (t) => 1 - (1 - t) ** 3

/**
 * @param points    getter of the points the line is led along, or null
 * @param direction getter of the way the drawing runs
 */
export function useGlide(points, direction) {
  const drawn = shallowRef(null)
  let frame = 0
  let until = 0

  function stop() {
    cancelAnimationFrame(frame)
    drawn.value = null
    until = 0
  }

  function run(glide) {
    cancelAnimationFrame(frame)
    const start = performance.now()
    const step = () => {
      const now = performance.now()
      if (now >= until) return stop()
      drawn.value = glide.at(eased((now - start) / (until - start)))
      frame = requestAnimationFrame(step)
    }
    step()
  }

  function follow(now, before) {
    if (!now || !before) return stop()
    const moved = [between(before[0], now[0]), between(before.at(-1), now.at(-1))]
    if (Math.min(...moved) >= 0.5) return stop()
    const glide = glideOf(drawn.value || before, now, direction())
    if (!glide) return stop()
    if (!drawn.value) {
      if (glide.far <= NEAR + Math.max(...moved) || calm()) return
      until = performance.now() + DURATION_MS
    }
    run(glide)
  }
  watch(points, follow)
  onBeforeUnmount(stop)

  return computed(() => drawn.value || points())
}
