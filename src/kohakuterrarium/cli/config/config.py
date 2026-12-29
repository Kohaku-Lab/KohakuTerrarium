"""``kt config`` dispatcher — argparse wiring for identity sub-commands."""

from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.deferred import deferred

login_cli = deferred("kohakuterrarium.cli.auth:login_cli")
_backend_add_cli = deferred("kohakuterrarium.cli.identity.backend:add_or_update_cli")
_backend_delete_cli = deferred("kohakuterrarium.cli.identity.backend:delete_cli")
_backend_list_cli = deferred("kohakuterrarium.cli.identity.backend:list_cli")
_outage_cli = deferred("kohakuterrarium.cli.identity.outage:outage_cli")
models_cli = deferred("kohakuterrarium.cli.identity.discovery:models_cli")
_keys_delete_cli = deferred("kohakuterrarium.cli.identity.keys:delete_cli")
_keys_list_cli = deferred("kohakuterrarium.cli.identity.keys:list_cli")
_downloads_set_cli = deferred("kohakuterrarium.cli.identity.downloads:set_cli")
_downloads_show_cli = deferred("kohakuterrarium.cli.identity.downloads:show_cli")
_keys_first_cli = deferred("kohakuterrarium.cli.identity.keys:first_cli")
_keys_rotate_cli = deferred("kohakuterrarium.cli.identity.keys:rotate_cli")
_keys_set_cli = deferred("kohakuterrarium.cli.identity.keys:set_cli")
_llm_add_cli = deferred("kohakuterrarium.cli.identity.llm:add_or_update_cli")
_llm_default_cli = deferred("kohakuterrarium.cli.identity.llm:default_cli")
_llm_delete_cli = deferred("kohakuterrarium.cli.identity.llm:delete_cli")
_llm_list_cli = deferred("kohakuterrarium.cli.identity.llm:list_cli")
_llm_show_cli = deferred("kohakuterrarium.cli.identity.llm:show_cli")
_logs_set_cli = deferred("kohakuterrarium.cli.identity.logs:set_cli")
_logs_show_cli = deferred("kohakuterrarium.cli.identity.logs:show_cli")
_mcp_add_cli = deferred("kohakuterrarium.cli.identity.mcp:add_cli")
_mcp_edit_cli = deferred("kohakuterrarium.cli.identity.mcp:add_or_update_cli")
_mcp_test_cli = deferred("kohakuterrarium.cli.identity.mcp:test_cli")
_mcp_delete_cli = deferred("kohakuterrarium.cli.identity.mcp:delete_cli")
_mcp_list_cli = deferred("kohakuterrarium.cli.identity.mcp:list_cli")
_moved_cli = deferred("kohakuterrarium.cli.identity.moved:moved_cli")
_compaction_set_cli = deferred("kohakuterrarium.cli.identity.compaction:set_cli")
_compaction_show_cli = deferred("kohakuterrarium.cli.identity.compaction:show_cli")
_voice_cli = deferred("kohakuterrarium.cli.identity.voice:voice_cli")
_pictures_add_cli = deferred("kohakuterrarium.cli.identity.pictures:add_cli")
_pictures_delete_cli = deferred("kohakuterrarium.cli.identity.pictures:delete_cli")
_pictures_list_cli = deferred("kohakuterrarium.cli.identity.pictures:list_cli")
_pictures_set_cli = deferred("kohakuterrarium.cli.identity.pictures:set_cli")
_pictures_show_cli = deferred("kohakuterrarium.cli.identity.pictures:show_cli")
_drive_apply_cli = deferred("kohakuterrarium.cli.identity.drive:apply_cli")
_drive_regs_cli = deferred("kohakuterrarium.cli.identity.drive:registrations_cli")
_drive_set_cli = deferred("kohakuterrarium.cli.identity.drive:set_cli")
_drive_show_cli = deferred("kohakuterrarium.cli.identity.drive:show_cli")
_node_set_cli = deferred("kohakuterrarium.cli.identity.node:set_cli")
_node_show_cli = deferred("kohakuterrarium.cli.identity.node:show_cli")
_settings_edit_cli = deferred("kohakuterrarium.cli.identity.settings:edit_cli")
_settings_path_cli = deferred("kohakuterrarium.cli.identity.settings:path_cli")
_settings_show_cli = deferred("kohakuterrarium.cli.identity.settings:show_cli")
_attention_set_cli = deferred("kohakuterrarium.cli.identity.attention:set_cli")
_attention_show_cli = deferred("kohakuterrarium.cli.identity.attention:show_cli")
_spawn_set_cli = deferred("kohakuterrarium.cli.identity.spawn:set_cli")
_spawn_show_cli = deferred("kohakuterrarium.cli.identity.spawn:show_cli")


def _usage(command: str) -> int:
    print(say("Usage: {usage}", usage=command))
    return 1


def _lacks(name: str) -> int:
    print(say("Missing: {what}", what=name))
    return 1


def _dispatch_provider(args):
    """Dispatch provider configuration commands."""
    sub = getattr(args, "config_provider_command", None) or "list"
    name = getattr(args, "name", None)
    match sub:
        case "models":
            return models_cli(name, args.save)
        case "list":
            return _backend_list_cli()
        case "add" | "edit":
            return _backend_add_cli(name)
        case "delete":
            return _backend_delete_cli(name, getattr(args, "presets", None))
        case "outage":
            return _outage_cli(name, args.state, args.tries, args.first_wait)
    return _usage("kt config provider")


def _dispatch_llm(args):
    """Dispatch LLM preset configuration commands."""
    sub = getattr(args, "config_llm_command", None) or "list"
    name = getattr(args, "name", None)
    match sub:
        case "list":
            return _llm_list_cli(
                include_builtins=getattr(args, "include_builtins", False)
            )
        case "show":
            return _llm_show_cli(name) if name else _lacks("NAME")
        case "add" | "edit":
            return _llm_add_cli(name)
        case "delete":
            return _llm_delete_cli(name) if name else _lacks("NAME")
        case "default":
            return _llm_default_cli(name)
    return _usage("kt config llm")


def _dispatch_key(args):
    """Dispatch stored API-key commands."""
    sub = getattr(args, "config_key_command", None) or "list"
    provider = getattr(args, "provider", None)
    match sub:
        case "list":
            return _keys_list_cli()
        case "set":
            if not provider:
                return _lacks("PROVIDER")
            value, name = getattr(args, "value", None), getattr(args, "name", None)
            return _keys_set_cli(provider, value, name)
        case "delete":
            if not provider:
                return _lacks("PROVIDER")
            return _keys_delete_cli(provider, getattr(args, "name", None))
        case "first":
            return _keys_first_cli(provider, args.name)
        case "rotate":
            return _keys_rotate_cli(provider, args.switch == "on")
    return _usage("kt config key")


def _dispatch_mcp(args):
    """Dispatch MCP server configuration commands."""
    sub = getattr(args, "config_mcp_command", None) or "list"
    name = getattr(args, "name", None)
    match sub:
        case "list":
            return _mcp_list_cli()
        case "add":
            return _mcp_add_cli(args.words)
        case "edit":
            return _mcp_edit_cli(name)
        case "test":
            return _mcp_test_cli(name)
        case "delete":
            return _mcp_delete_cli(name) if name else _lacks("NAME")
    return _usage("kt config mcp")


def _dispatch_drive(args):
    """Dispatch Drive runtime configuration commands."""
    sub = getattr(args, "config_drive_command", None) or "show"
    match sub:
        case "show":
            return _drive_show_cli()
        case "registrations":
            return _drive_regs_cli()
        case "set":
            return _drive_set_cli(
                getattr(args, "field", None), getattr(args, "value", None)
            )
        case "apply":
            return _drive_apply_cli()
    return _usage("kt config drive {show|registrations|set|apply}")


def _dispatch_pictures(args):
    """Dispatch the commands for the model that draws."""
    match getattr(args, "config_pictures_command", None) or "show":
        case "show":
            return _pictures_show_cli()
        case "list":
            return _pictures_list_cli(args.all)
        case "set":
            return _pictures_set_cli(args.field, args.value)
        case "add":
            return _pictures_add_cli(args.provider, args.model, args.format)
        case "delete":
            return _pictures_delete_cli(args.provider, args.model)
    return _usage("kt config pictures")


def config_cli(args):
    """Dispatch the top-level configuration command."""
    command = getattr(args, "config_command", None)
    match command:
        case None | "show":
            return _settings_show_cli()
        case "path":
            return _settings_path_cli(getattr(args, "name", None))
        case "edit":
            return _settings_edit_cli(getattr(args, "name", None))
        case "provider" | "backend":
            return _dispatch_provider(args)
        case "llm" | "model" | "preset":
            return _dispatch_llm(args)
        case "key":
            return _dispatch_key(args)
        case "login":
            return login_cli(
                getattr(args, "provider", ""), getattr(args, "device_auth", False)
            )
        case "mcp":
            return _dispatch_mcp(args)
        case "drive":
            return _dispatch_drive(args)
        case "attention" if getattr(args, "config_attention_command", None) == "set":
            return _attention_set_cli(args.field, args.value)
        case "attention":
            return _attention_show_cli()
        case "spawn" if getattr(args, "config_spawn_command", None) == "set":
            return _spawn_set_cli(args.field, args.value)
        case "spawn":
            return _spawn_show_cli()
        case "compaction" if getattr(args, "config_compaction_command", None) == "set":
            return _compaction_set_cli(args.field, args.value)
        case "compaction":
            return _compaction_show_cli()
        case "voice":
            return _voice_cli(args)
        case "pictures":
            return _dispatch_pictures(args)
        case "node" if getattr(args, "config_node_command", None) == "set":
            return _node_set_cli(args.field, args.value)
        case "node":
            return _node_show_cli()
        case "logs" if getattr(args, "config_logs_command", None) == "set":
            return _logs_set_cli(args.field, args.value)
        case "logs":
            return _logs_show_cli()
        case "downloads" if getattr(args, "config_downloads_command", None) == "set":
            return _downloads_set_cli(args.field, args.values)
        case "downloads":
            return _downloads_show_cli()
        case "moved":
            return _moved_cli(args.old, args.new)
    return _usage("kt config")
