"""The English words of each finding: a title, and what it means."""

TEXTS: dict[str, tuple[str, str]] = {
    "reach.no_login": (
        "Other computers can open KohakuTerrarium without a login",
        "It listens on {address}. Anyone who can reach this address can run "
        "commands on this computer. If this computer has a public IP address, that is "
        "everyone on the internet: typing the address is enough.",
    ),
    "reach.tunnel": (
        "A tunnel is open: this computer can be reached from the internet",
        "At {address} only paired devices get in ({devices} so far). Each of them can "
        "do what you can do here, the terminal too.",
    ),
    "reach.agents": (
        "Agents elsewhere can use this computer",
        "Only agents you allowed get in at {address} ({agents} so far). They can "
        "change files and run commands on this computer.",
    ),
    "reach.home": (
        "Paired devices on your own network can use this computer",
        "At {address} only paired devices get in ({devices} so far). Each of them can "
        "do what you can do here, the terminal too.",
    ),
    "reach.machines": (
        "Other machines can join at an address on your network",
        "At {address} a machine gets in only with the pass code. Creatures can then run "
        "there, with their conversations and the model logins they need. Creatures on "
        "other machines now: {creatures}; they go on there when you switch this off.",
    ),
    "reach.machines_afar": (
        "Paired computers can come in from other networks",
        "At {address} a computer gets in only with a key that somebody here allowed; the "
        "page of KT is not there. Paired: {machines}. Creatures can run on them, with "
        "their conversations and the model logins they need.",
    ),
    "devices.unused": (
        "Paired devices not used for {days} days",
        "They can still get in. The date is the last use; remove a device you no "
        "longer have.",
    ),
    "reach.public_allowed": (
        "Requests from the internet and from websites are answered without a login",
        "“I protect it myself” is chosen. Whoever your tunnel or proxy lets through, and "
        "a website open in a browser on this computer, can run commands here.",
    ),
    "reach.let_in": (
        "KohakuTerrarium answers at {name} without a login",
        "You let this address in. Whoever your own proxy lets through there can run "
        "commands on this computer.",
    ),
    "reach.token_local": (
        "This computer is not asked for the server token",
        "Requests from this computer are answered without it, also those from a website open in a browser here. Other computers need the token.",
    ),
    "reach.page_refused": (
        "Refused: requests from the website {page} ({count})",
        "It is the website that was refused last since KohakuTerrarium started. If it is "
        "yours, allow it with a code under Phone and remote.",
    ),
    "settings.unread": (
        "Settings with a value that KohakuTerrarium does not know",
        "They count as not set. Behind each is what it takes: correct it where "
        "KohakuTerrarium is started, or in config.toml, and start it again.",
    ),
    "settings.login_kept": (
        "config.toml cannot be read: the login settings it had before go on",
        "{fault}. Correct the file and start KohakuTerrarium again.",
    ),
    "settings.login_unknown": (
        "config.toml cannot be read: KohakuTerrarium answers only this computer",
        "{fault}. The file says who may come in. Once it is correct, other devices "
        "get in again by themselves.",
    ),
    "settings.damaged": (
        "Settings files that KohakuTerrarium could not fully read",
        "A changed setting starts a new file. What was in the old one is kept under "
        "these names: copy back what you need, then delete the kept file and it is no "
        "longer listed here.",
    ),
    "accounts.open_registration": (
        "Anyone who can open the page can make an account",
        "Registration is open. With an invitation link you decide who joins.",
    ),
    "accounts.full": (
        "{count} accounts besides the administrators may do everything here",
        "They can run commands and in effect read everything on this computer. A "
        "limited account gets only the folders you name.",
    ),
    "accounts.unsaved_logins": (
        "The disk is full: {count} logins are not saved",
        "They work until KohakuTerrarium stops; after that these people log in again. "
        "Free some space, then they are saved by themselves.",
    ),
    "lab.unencrypted": (
        "Machines connected without encryption",
        "Others on the network between can read what is sent: the laboratory token, "
        "conversations and model logins. This does not matter inside a VPN.",
    ),
    "approvals.off": (
        "New sessions do not ask before creatures change something",
        "Files are changed and commands run without asking you.",
    ),
    "creatures.free": (
        "Running creatures that change things without asking",
        "They change files and run commands without asking you.",
    ),
    "approvals.remembered": (
        "Tools you always allow",
        "In these sessions the tool is no longer asked about.",
    ),
    "packages.full_access": (
        "Installed packages can do everything KohakuTerrarium can",
        "Their code runs without a limit, also with your keys and files. Keep only "
        "the ones you trust.",
    ),
    "packages.untried": (
        "Packages not tried with this version",
        "Their authors have not tried them with this KohakuTerrarium. They may work "
        "all the same; look for an update when something is wrong.",
    ),
    "sandbox.commands": (
        "The sandbox does not hold back commands on this computer",
        "Only macOS and newer Linux can confine a command. Here the sandbox checks "
        "the file and web tools, but not what a shell command does.",
    ),
    "browser.own_servers": (
        "Browsers that may open KohakuTerrarium itself",
        "A web page the creature visits could then control KohakuTerrarium. Turn "
        "allow_host_api off in the options of the browser plugin.",
    ),
}

__all__ = ["TEXTS"]
