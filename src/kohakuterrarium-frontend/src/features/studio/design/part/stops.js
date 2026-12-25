/** The six stops of a turn at which a plugin can step in, with the hooks of each. */
export const STOPS = Object.freeze([
  { id: "hears", hooks: ["on_event"] },
  { id: "before", hooks: ["pre_llm_call"] },
  { id: "thinks", hooks: ["on_request", "post_llm_call"] },
  { id: "acts", hooks: ["pre_tool_execute", "pre_subagent_run"] },
  { id: "acted", hooks: ["post_tool_execute", "post_subagent_run", "on_call_end"] },
  { id: "ends", hooks: ["on_turn_end"] },
])

/** The stops with `here` where one of `hooks` acts. */
export const stopsOf = (hooks) =>
  STOPS.map(({ id, hooks: at }) => ({ id, here: at.some((one) => hooks.includes(one)) }))

/** The hooks a class defines, read from its code; they are not known to the catalog. */
export const hooksIn = (source) =>
  [...String(source || "").matchAll(/^\s+(?:async\s+)?def\s+(\w+)\s*\(/gm)].map(([, name]) => name)
