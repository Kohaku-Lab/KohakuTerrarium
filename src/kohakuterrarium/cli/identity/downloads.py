"""``kt config downloads``: where KT downloads from."""

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.studio.identity.downloads import load_downloads, save_downloads


def show_cli() -> int:
    """Print the setting, and what comes from another place on this network."""
    told = load_downloads()
    print(f"kind: {told['kind']}")
    for start, address in told["own"].items():
        print(f"own: {start}={address}")
    if above := told["from_environment"]:
        print(f"KT_DOWNLOAD_SOURCES={above}")
    for name, host in told["now"].items():
        print(say("{name}: from {host} on this network", name=say(name), host=host))
    return 0


def set_cli(field: str, values: list[str]) -> int:
    """Set ``kind`` or ``own``; ``default`` brings the default back."""
    given = [value for value in values if value != "default"]
    new = given if field == "own" else (given or [None])[0]
    try:
        save_downloads({field: new})
    except ConfigError as exc:
        print(reason(exc))
        return 1
    return show_cli()
