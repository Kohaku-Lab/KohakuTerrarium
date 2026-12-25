/** The six stops of a turn at which a plugin can step in, with the hooks of each. */
export const STOPS = Object.freeze([
  { id: "hears", hooks: ["on_event"] },
  { id: "before", hooks: ["pre_llm_call"], brings: ["prompt"] },
  { id: "thinks", hooks: ["on_request", "post_llm_call"] },
  { id: "acts", hooks: ["pre_tool_execute", "pre_subagent_run"] },
  {
    id: "acted",
    hooks: ["post_tool_execute", "post_subagent_run", "on_call_end", "on_task_promoted"],
  },
  { id: "ends", hooks: ["on_turn_end", "on_interrupt", "on_compact_start", "on_compact_end"] },
])

/** The stops with `here` where a plugin with these `hooks` acts, or what it `brings` is read. */
export const stopsOf = ({ hooks, brings }) =>
  STOPS.map((stop) => ({
    id: stop.id,
    here:
      stop.hooks.some((one) => hooks?.includes(one)) ||
      !!stop.brings?.some((one) => brings?.includes(one)),
  }))

/** What it brings that is at no stop. */
export const besides = (brings) => (brings || []).filter((one) => one !== "prompt")
