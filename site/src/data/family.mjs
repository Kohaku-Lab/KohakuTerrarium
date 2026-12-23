/** Creatures of kt-biome and the example of the creature guide. `own` is what each did not inherit, `at` its place in the tree. */
const general = { tools: 18, triggers: 2, subagents: 2 }

export default {
  general: { parts: general, at: [0, 1.5] },
  swe: {
    base: 'general',
    parts: general,
    own: { prompt: true, model: true },
    at: [1, 1.5],
    file: 'name: swe\nbase_config: "@kt-biome/creatures/general"\ncontroller:\n  reasoning_effort: high\nsystem_prompt_file: prompts/system.md',
  },
  researcher: {
    base: 'general',
    parts: general,
    own: { prompt: true },
    at: [1, 0],
    file: 'name: researcher\nbase_config: "@kt-biome/creatures/general"\nsystem_prompt_file: prompts/system.md',
  },
  root: {
    base: 'general',
    parts: { tools: 3, triggers: 0, subagents: 0, privileged: true },
    own: { prompt: true, tools: 3 },
    at: [1, 3],
    file: 'base_config: "@kt-biome/creatures/general"\nsystem_prompt_file: prompts/root.md\nno_inherit: [tools, subagents]\ntools:\n  - ask_user\n  - info\n  - stop_task',
  },
  reviewer: {
    base: 'swe',
    parts: general,
    own: { prompt: true },
    at: [2, 0.9],
    file: 'name: reviewer\nbase_config: "@kt-biome/creatures/swe"\nsystem_prompt_file: prompts/reviewer.md',
  },
  'my-swe': {
    base: 'swe',
    parts: { ...general, tools: 19 },
    own: { tools: 1 },
    at: [2, 2.1],
    file: 'name: my-swe\nbase_config: "@kt-biome/creatures/swe"\ntools:\n  - name: my_tool\n    type: custom\n    module: ./tools/my_tool.py\n    class: MyTool',
  },
}
