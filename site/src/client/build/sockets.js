/** The lines from slot to slot: across on a wide page, down on a narrow one. Returns what redraws them. */
export function sockets(section) {
  const map = section.querySelector('.map')
  const flow = section.querySelector('.flow')
  const narrow = matchMedia('(max-width: 960px)')
  const column = ['at-trigger', 'at-input', 'at-plugin', 'core', 'at-tool', 'at-subagent', 'at-output']

  return () => {
    const box = map.getBoundingClientRect()
    const [trigger, input, plugin, core, tool, subagent, output] = column.map((name) => {
      const { left, right, top, bottom } = map.querySelector(`.${name}`).getBoundingClientRect()
      return { left: left - box.left, right: right - box.left, top: top - box.top, bottom: bottom - box.top, x: (left + right) / 2 - box.left, y: (top + bottom) / 2 - box.top }
    })
    const across = (from, to) => {
      const middle = (from.right + to.left) / 2
      return `M${from.right} ${from.y}C${middle} ${from.y} ${middle} ${to.y} ${to.left} ${to.y}`
    }
    const down = (from, to) => `M${from.x} ${from.bottom}V${to.top}`
    const lines = narrow.matches
      ? [down(trigger, input), down(input, plugin), down(plugin, core), down(core, tool), down(tool, subagent), down(subagent, output)]
      : [across(trigger, plugin), across(input, plugin), across(plugin, core), across(core, tool), across(core, subagent), across(core, output)]
    flow.innerHTML = lines.map((path) => `<path d="${path}"/>`).join('')
  }
}
