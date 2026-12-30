"""Options of ``kt config``."""

import argparse

from kohakuterrarium.cli.parser.base import add_home_dir
from kohakuterrarium.cli.parser.model import add_device_auth
from kohakuterrarium.core.config.attention import RULE_KEYS


def add_config_subparser(subparsers):
    """Register configuration management commands."""
    parser = subparsers.add_parser(
        "config",
        help="Manage KohakuTerrarium configuration (providers, models, keys, MCP)",
    )
    sub = parser.add_subparsers(dest="config_command")

    sub.add_parser("show", help="Show all configuration file paths")
    path_parser = sub.add_parser("path", help="Print the path of a config file")
    path_parser.add_argument("name", nargs="?", default=None)
    edit_parser = sub.add_parser("edit", help="Open a config file in EDITOR")
    edit_parser.add_argument("name", nargs="?", default=None)

    provider_parser = sub.add_parser(
        "provider",
        aliases=["backend"],
        help="Manage LLM providers",
    )
    provider_sub = provider_parser.add_subparsers(dest="config_provider_command")
    provider_sub.add_parser("list", help="List providers")
    catalog = provider_sub.add_parser("models", help="Discover models from a provider")
    catalog.add_argument("name")
    catalog.add_argument("--save", metavar="MODEL_ID", help="Add this model to yours")
    p_add = provider_sub.add_parser("add", help="Add or update a provider")
    p_add.add_argument("name", nargs="?", default=None)
    p_edit = provider_sub.add_parser("edit", help="Edit an existing provider")
    p_edit.add_argument("name")
    p_out = provider_sub.add_parser(
        "outage", help="How a provider that does not answer is asked again"
    )
    p_out.add_argument("name", nargs="?", default=None)
    p_out.add_argument("state", nargs="?", choices=("on", "off", "default"))
    p_out.add_argument("--tries", type=int, help="How many times; 0 has no end")
    p_out.add_argument(
        "--first-wait",
        type=float,
        metavar="SECONDS",
        help="The wait before the first try; later ones grow with it",
    )
    p_del = provider_sub.add_parser("delete", help="Delete a provider")
    p_del.add_argument("name")
    p_del.add_argument(
        "--presets",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Delete its models too, or keep them; asked in a terminal",
    )

    llm_parser = sub.add_parser(
        "llm",
        aliases=["model", "preset"],
        help="Manage models",
    )
    llm_sub = llm_parser.add_subparsers(dest="config_llm_command")
    l_list = llm_sub.add_parser("list", help="List models")
    l_list.add_argument(
        "--all",
        dest="include_builtins",
        action="store_true",
        help="Include the models of providers without a key",
    )
    l_show = llm_sub.add_parser("show", help="Show one model")
    l_show.add_argument("name")
    l_add = llm_sub.add_parser("add", help="Add or update a model")
    l_add.add_argument("name", nargs="?", default=None)
    l_edit = llm_sub.add_parser("edit", help="Edit a model")
    l_edit.add_argument("name")
    l_del = llm_sub.add_parser("delete", help="Delete a model")
    l_del.add_argument("name")
    l_def = llm_sub.add_parser("default", help="Get or set the default model")
    l_def.add_argument("name", nargs="?", default=None)

    key_parser = sub.add_parser("key", help="Manage stored API keys")
    key_sub = key_parser.add_subparsers(dest="config_key_command")
    key_sub.add_parser("list", help="List providers with key status")
    k_set = key_sub.add_parser("set", help="Set the API key for a provider")
    k_set.add_argument("provider")
    k_set.add_argument("value", nargs="?", default=None)
    k_set.add_argument(
        "--name",
        help="Its name among several keys: add it, or change the one of the name",
    )
    k_del = key_sub.add_parser("delete", help="Delete the stored key")
    k_del.add_argument("provider")
    k_del.add_argument("--name", help="Which of several keys")
    k_first = key_sub.add_parser(
        "first", help="Use one of several keys before the others"
    )
    k_first.add_argument("provider")
    k_first.add_argument("name", help="Which of several keys")
    k_rotate = key_sub.add_parser(
        "rotate", help="Whether KT goes on with the next key when one is refused"
    )
    k_rotate.add_argument("provider")
    k_rotate.add_argument("switch", choices=["on", "off"])

    login_parser = sub.add_parser("login", help="Authenticate with a provider")
    login_parser.add_argument("provider", nargs="?", default="")
    add_device_auth(login_parser)

    drive_parser = sub.add_parser("drive", help="Manage Drive runtime settings")
    drive_sub = drive_parser.add_subparsers(dest="config_drive_command")
    drive_sub.add_parser("show", help="Show Drive runtime + registration settings")
    drive_sub.add_parser("registrations", help="List installed Drive registrations")
    d_set = drive_sub.add_parser(
        "set", help="Set a runtime field or toggle a registration"
    )
    d_set.add_argument("field", nargs="?", default=None)
    d_set.add_argument("value", nargs="?", default=None)
    drive_sub.add_parser(
        "apply", help="Validate saved settings (reports restart_required)"
    )

    spawn_parser = sub.add_parser(
        "spawn", help="How many creatures may live below a spawned one"
    )
    spawn_sub = spawn_parser.add_subparsers(dest="config_spawn_command")
    spawn_sub.add_parser("show", help="Show the limits, generation by generation")
    s_set = spawn_sub.add_parser("set", help="Set the first generation or the ratio")
    s_set.add_argument("field", choices=["first", "ratio"])
    s_set.add_argument("value", help="a number, 'unlimited' (first) or 'default'")

    attention_parser = sub.add_parser(
        "attention", help="Which creatures read a channel message at once"
    )
    attention_sub = attention_parser.add_subparsers(dest="config_attention_command")
    attention_sub.add_parser(
        "show", help="Show who reads at once and when the others do"
    )
    a_set = attention_sub.add_parser("set", help="Set the mode or a number of it")
    a_set.add_argument("field", choices=RULE_KEYS)
    a_set.add_argument(
        "value",
        help="mode: addressed (those it is for), everyone or named (only who is named); "
        "the others: a number; 'default' brings the default back",
    )

    compaction_parser = sub.add_parser(
        "compaction", help="How long conversations are summarized"
    )
    compaction_sub = compaction_parser.add_subparsers(dest="config_compaction_command")
    compaction_sub.add_parser("show", help="Show the settings")
    c_set = compaction_sub.add_parser(
        "set", help="Set the model, or from where on idle conversations are summarized"
    )
    c_set.add_argument("field", choices=["model", "when_idle"])
    c_set.add_argument(
        "value",
        help="model: provider/name or 'default' (each creature's own); when_idle: a "
        "number of tokens, 'on' or 'off'",
    )

    voice_parser = sub.add_parser(
        "voice", help="The model that writes down what you say, and your own words"
    )
    voice_sub = voice_parser.add_subparsers(dest="config_voice_command")
    voice_sub.add_parser("show", help="Show the settings")
    v_list = voice_sub.add_parser("list", help="List the models for speech")
    v_list.add_argument(
        "--all", action="store_true", help="Also those that need a key or a download"
    )
    v_set = voice_sub.add_parser("set", help="Choose the model for speech")
    v_set.add_argument("model", help="provider/model, or 'default'")
    v_words = voice_sub.add_parser(
        "words", help="Names you say; without any, show those that are kept"
    )
    v_words.add_argument("words", nargs="*", metavar="WORD")
    v_words.add_argument(
        "--remove", action="store_true", help="Take these words out of the list"
    )
    v_add = voice_sub.add_parser("add", help="Add a model for speech to a provider")
    v_add.add_argument("provider")
    v_add.add_argument("model")
    for name, does in (
        ("download", "Get a model for this computer"),
        ("delete", "Delete a model of this computer, or one you added"),
    ):
        voice_sub.add_parser(name, help=does).add_argument("name")
    pictures_parser = sub.add_parser(
        "pictures", help="The model that draws, for every creature"
    )
    pictures_sub = pictures_parser.add_subparsers(dest="config_pictures_command")
    pictures_sub.add_parser("show", help="Show the settings")
    i_list = pictures_sub.add_parser("list", help="List the models that draw")
    i_list.add_argument(
        "--all", action="store_true", help="also those without a sign-in or a key"
    )
    i_set = pictures_sub.add_parser(
        "set", help="Set the model, or how many of the last pictures go along"
    )
    i_set.add_argument("field", choices=["model", "last_pictures"])
    i_set.add_argument(
        "value",
        help="model: provider/model or 'default' (the service with a sign-in or a key); "
        "last_pictures: 0 to 16 or 'default' (the creature decides)",
    )
    i_add = pictures_sub.add_parser(
        "add", help="Add a model that is not in the list to a provider"
    )
    i_add.add_argument("provider")
    i_add.add_argument("model")
    i_add.add_argument(
        "--format",
        choices=["openai", "gemini", "codex"],
        default="",
        help="how it is asked; without it as is usual at the provider",
    )
    i_delete = pictures_sub.add_parser("delete", help="Remove a model you added")
    i_delete.add_argument("provider")
    i_delete.add_argument("model")

    node_parser = sub.add_parser("node", help="Where the creatures of a server run")
    node_sub = node_parser.add_subparsers(dest="config_node_command")
    node_sub.add_parser("show", help="Show the setting")
    n_set = node_sub.add_parser("set", help="Set where creatures run")
    n_set.add_argument("field", choices=["process", "idle_minutes"])
    n_set.add_argument(
        "value",
        help="process: same (in the server), separate (in a process of their own) or "
        "default; idle_minutes: minutes, 0 for never, or default",
    )

    logs_parser = sub.add_parser("logs", help="How long log files are kept")
    logs_sub = logs_parser.add_subparsers(dest="config_logs_command")
    logs_sub.add_parser("show", help="Show the setting and the folder")
    g_set = logs_sub.add_parser("set", help="Set after how many days they are deleted")
    g_set.add_argument("field", choices=["keep_days"])
    g_set.add_argument("value", help="a number of days, 0 (keep all) or 'default'")

    downloads_parser = sub.add_parser("downloads", help="Where KT downloads from")
    downloads_sub = downloads_parser.add_subparsers(dest="config_downloads_command")
    downloads_sub.add_parser(
        "show", help="Show the setting and what is good on this network"
    )
    s_set = downloads_sub.add_parser("set", help="Set where files come from")
    s_set.add_argument("field", choices=["kind", "own"])
    s_set.add_argument(
        "values",
        nargs="+",
        metavar="value",
        help="kind: automatic, official or china (mirrors there first); own: "
        "https://START/=https://MIRROR/ for each address of your own; or 'default'",
    )

    moved_parser = sub.add_parser("moved", help="Tell KT that a folder was moved")
    moved_parser.add_argument(
        "old", nargs="?", default="", help="where the folder was, as KT shows it"
    )
    moved_parser.add_argument(
        "new", nargs="?", default="", help="where it is now; the old place to forget it"
    )

    mcp_parser = sub.add_parser("mcp", help="Manage MCP servers")
    mcp_sub = mcp_parser.add_subparsers(dest="config_mcp_command")
    mcp_sub.add_parser("list", help="List MCP servers")
    m_add = mcp_sub.add_parser("add", help="Add or update an MCP server")
    m_add.add_argument(
        "words",
        nargs=argparse.REMAINDER,
        metavar="[NAME] COMMAND | URL | JSON",
        help="what the README of the server gives; without it, kt asks",
    )
    m_test = mcp_sub.add_parser("test", help="Start an MCP server once")
    m_test.add_argument("name")
    m_edit = mcp_sub.add_parser("edit", help="Edit an existing MCP server")
    m_edit.add_argument("name")
    m_del = mcp_sub.add_parser("delete", help="Delete an MCP server")
    m_del.add_argument("name")
    add_home_dir(parser)
