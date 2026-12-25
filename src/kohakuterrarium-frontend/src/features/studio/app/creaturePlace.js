import { PROJECT_REF, SERVER_PROJECT_REF } from "@/features/studio/app/useStudioRoute"

/**
 * Where Studio finds the files of a running `creature`, `{workspace, name}`: the project
 * of the server, an installed package ("@name") or a folder of this machine. Null for a creature
 * that is not kept in a `creatures` folder, or in one of another machine.
 */
export function creaturePlace(creature) {
  const [, workspace, name] =
    /^(.*?)[\\/]creatures[\\/]([^\\/]+)[\\/]?$/.exec(creature?.config_ref || "") || []
  if (!workspace) return null
  const here = (creature.home_node || "_host") === "_host"
  if (workspace === PROJECT_REF) return { workspace: SERVER_PROJECT_REF, name }
  return here || workspace.startsWith("@") ? { workspace, name } : null
}
