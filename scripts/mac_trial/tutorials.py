"""Follow the tutorials on this Mac: their commands, their files, and their keys."""

import argparse
import asyncio
import json
import os
import plistlib
import re
import shlex
import subprocess
import sys
from pathlib import Path

from questions import answer_all, titles_of
from report import Report, only_on_a_runner, photograph

from tests.helpers.models.fake_model_server import Answer, fake_model_server

HERE = Path(__file__).parent
PAGES = HERE.parents[1] / "docs" / "en" / "tutorials"
# A file the page shows: its path in backquotes, then a block with what is in it.
SHOWN = re.compile(
    r"^(?:\w+ )?`([\w./-]+\.\w+|[\w./-]*\.gitignore)`:\n\n```\w+\n(.*?)^```$",
    re.M | re.S,
)
KEYS = ("option+up", "option+down", "option+2", "option+b", "option+return", "ctrl+c")
TERMINAL = "Terminal"
ITERM, ITS_DOMAIN = Path("/Applications/iTerm.app"), "com.googlecode.iterm2"
PROFILE = "kohakuterrarium-trial"
# What a shell says of its language, by name; None: it says nothing.
SHELLS = {"no LANG": None, "en_US": "en_US.UTF-8", "zh_TW": "zh_TW.UTF-8", "C": "C"}


class Trial:
    def __init__(self, out: Path, provider) -> None:
        self.report = Report(out / "tutorials")
        self.provider = provider
        self.folder = out / "followed"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.environment = {**os.environ, "KT_CONFIG_DIR": str(out / "kt")}

    async def check(self, name: str, does) -> None:
        await self.report.check(name, does, self.picture, 900.0)

    async def picture(self, name: str) -> None:
        await asyncio.to_thread(photograph, self.report.folder / f"{name}.png")

    def said(self, *command: str, check: bool = True, **variables) -> str:
        environment = {**self.environment, **variables}
        done = subprocess.run(
            command,
            cwd=self.folder,
            env={k: v for k, v in environment.items() if v is not None},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=600,
        )
        if check and done.returncode:
            raise RuntimeError(
                f"{shlex.join(command)} ended with {done.returncode}:\n{done.stdout}"
            )
        return done.stdout

    def write_files_of(self, page: str) -> list[str]:
        """The files a tutorial shows; of one shown twice the last counts."""
        text = (PAGES / f"{page}.md").read_text(encoding="utf-8")
        shown = dict(SHOWN.findall(text))
        for name, content in shown.items():
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        return list(shown)

    async def person(self, *words: str) -> None:
        await asyncio.to_thread(
            self.said, sys.executable, str(HERE / "person.py"), *words
        )

    async def in_a_window(self, name: str, *command: str) -> Path:
        """Run a command in a window of Terminal; the file it leaves when it ends."""
        start, ended = self.script(name, *command)
        subprocess.run(["/usr/bin/open", "-a", TERMINAL, start], check=True, timeout=60)
        await asyncio.sleep(15)
        return ended

    def script(self, name: str, *command: str) -> tuple[Path, Path]:
        """A script that does a command, and the file it leaves when that ended."""
        ended = self.report.folder / f"{name}.ended"
        start = self.folder / f"{name}.command"
        start.write_text(
            "#!/bin/bash\n"
            f"export KT_CONFIG_DIR={shlex.quote(self.environment['KT_CONFIG_DIR'])}\n"
            f"export PATH={shlex.quote(os.environ['PATH'])}\n"
            f"cd {shlex.quote(str(self.folder))}\nclear\n{shlex.join(command)}\n"
            f"echo $? > {shlex.quote(str(ended))}\nsleep 3\n",
            encoding="utf-8",
        )
        start.chmod(0o755)
        return start, ended

    async def a_new_shell_has_python(self):
        """Which names of Python and pip somebody finds who opens Terminal."""
        plain = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}
        looks = (
            "for one in python python3 pip pip3 git; do echo $one: $(which $one); done"
        )
        return self.said("/bin/zsh", "-lc", looks, **plain)

    async def the_language_of_kt(self):
        """What ``kt`` speaks with macOS in Traditional Chinese, by the shell's LANG."""
        chinese = ("-g", "AppleLanguages", "-array", "zh-Hant-TW", "en-US")
        english = ("-g", "AppleLanguages", "-array", "en-US")
        self.said("/usr/bin/defaults", "write", *chinese)
        spoken = {}
        try:
            for name, language in SHELLS.items():
                about = {"LANG": language, "LC_ALL": None, "LC_CTYPE": None}
                spoken[name] = self.said("kt", "--help", **about)[:600]
        finally:
            self.said("/usr/bin/defaults", "write", *english)
        assert "生物" in spoken["zh_TW"], spoken
        return spoken

    async def connects_a_model(self):
        server = ("--source", "server", "--url", self.provider.base_url)
        rest = ("--model", "test-model", "--start", "ready", "--approvals", "ask")
        return self.said("kt", "setup", *server, *rest)

    async def first_creature(self):
        installed = self.said(
            "kt", "install", "https://github.com/Kohaku-Lab/kt-biome.git", check=False
        )
        listed = self.said("kt", "list")
        assert "kt-biome" in listed and "swe" in listed, (installed, listed)
        self.provider.script.append(Answer("The answer of the run."))
        ran = self.said("kt", "run", "@kt-biome/creatures/swe", "--task", "Say it.")
        assert "The answer of the run." in ran, ran
        files = self.write_files_of("first-creature")
        checked = self.said("kt", "validate", "creatures/my-swe")
        return installed, listed, ran, files, checked

    async def in_ktui_and_back(self):
        """Ctrl+C twice ends it, and ``kt resume --last`` has the conversation."""
        self.provider.reply = "Nothing but pears here."
        ended = await self.in_a_window("creature", "kt", "ui", "creatures/my-swe")
        await self.person("--type", "list the files", "--press", "return")
        await asyncio.sleep(6)
        await self.picture("ktui-with-an-answer")
        chats = len(self.provider.chats)
        await self.person("--press", "ctrl+c", "ctrl+c", "--pause", "0.4")
        await asyncio.sleep(6)
        await self.picture("ktui-ended")
        assert ended.exists(), "ctrl+c twice did not end ktui"
        again = await self.in_a_window("resumed", "kt", "resume", "--last")
        await self.picture("ktui-resumed")
        await self.person("--type", "/exit")
        await asyncio.sleep(1)
        await self.picture("ktui-resumed-and-exit-typed")
        await self.person("--press", "return")
        await asyncio.sleep(6)
        assert chats and again.exists(), (chats, again)

    async def first_package(self):
        said = [self.said("kt", "extension", "new", "shopkit")]
        there = {p: p.read_text("utf-8") for p in self.folder.glob("shopkit/**/*.py")}
        files = self.write_files_of("first-package")
        differ = [str(p) for p, text in there.items() if p.read_text("utf-8") != text]
        said.append(self.said("kt", "validate", "./shopkit"))
        said.append(self.said("kt", "install", "-e", "./shopkit"))
        call = ("reserve", {"item": "fern", "quantity": 3})
        self.provider.script += [Answer(call=call), Answer("Only two at once.")]
        clerk = ("@shopkit/creatures/clerk", "--task", "Please reserve three ferns.")
        said.append(self.said("kt", "run", *clerk))
        heard = str(self.provider.chats[-1]["messages"])
        said.append(self.said(sys.executable, "-m", "pytest", "-q", "shopkit"))
        assert not differ, differ
        assert "At most 2 in one call." in heard, heard[-2000:]
        return files, said

    async def first_terrarium(self):
        """Step 5 of the page, in full screen, with the keys it names."""
        files = self.write_files_of("first-terrarium")
        team = "terrariums/writer-team.yaml"
        checked = self.said("kt", "validate", team, check=False)
        ended = await self.in_a_window("team", "kt", "ui", team)
        await self.picture("team")
        for key in ("option+down", "option+2"):
            await self.person("--press", key)
            await asyncio.sleep(2)
            await self.picture(f"team-after-{key}")
        # the first ctrl+c takes away what option+2 wrote
        await self.person("--press", "ctrl+c")
        await asyncio.sleep(3)
        await self.person("--press", "ctrl+c", "ctrl+c", "--pause", "0.4")
        await asyncio.sleep(6)
        assert ended.exists(), "ctrl+c twice did not end ktui"
        return files, checked

    async def _keys_in(self, name: str, log: Path) -> list[str]:
        assert log.exists(), f"nothing ran for {name}"
        came = {}
        for key in KEYS:
            before = log.read_text(encoding="utf-8")
            await self.person("--press", key)
            await asyncio.sleep(0.7)
            came[key] = log.read_text(encoding="utf-8")[len(before) :].split("\n")[:-1]
        await self.person("--press", "q")
        assert came["ctrl+c"], (f"no key reached {name}", came)
        return came

    async def _keys_in_terminal(self, name: str) -> list[str]:
        log = self.report.folder / f"keys-{name}.txt"
        script = str(HERE / "keys_here.py")
        await self.in_a_window(f"keys-{name}", sys.executable, script, str(log))
        return await self._keys_in(name, log)

    async def option_key_in_terminal(self):
        return await self._keys_in_terminal("terminal")

    async def option_key_in_iterm(self):
        """iTerm as it comes, with a profile that starts the script by itself."""
        assert ITERM.exists(), "iTerm is not installed"
        log = self.report.folder / "keys-iterm.txt"
        script = str(HERE / "keys_here.py")
        start, _ = self.script("keys-iterm", sys.executable, script, str(log))
        self.said("/usr/bin/xattr", "-dr", "com.apple.quarantine", str(ITERM))
        profiles = Path.home() / "Library/Application Support/iTerm2/DynamicProfiles"
        profiles.mkdir(parents=True, exist_ok=True)
        profile = {"Name": PROFILE, "Guid": PROFILE}
        profile |= {"Custom Command": "Yes", "Command": f"/bin/bash {start}"}
        (profiles / f"{PROFILE}.json").write_text(json.dumps({"Profiles": [profile]}))
        for name, value in {
            "Default Bookmark Guid": ("-string", PROFILE),
            "SUEnableAutomaticChecks": ("-bool", "false"),
            "SUHasLaunchedBefore": ("-bool", "true"),
        }.items():
            self.said("/usr/bin/defaults", "write", ITS_DOMAIN, name, *value)
        subprocess.run(["/usr/bin/open", "-a", ITERM], check=True, timeout=60)
        await asyncio.sleep(20)
        await self.picture("iterm")
        asked = answer_all()
        subprocess.run(["/usr/bin/open", "-a", ITERM], check=True, timeout=60)
        await asyncio.sleep(3)
        return asked, await self._keys_in("iterm", log)

    async def option_as_meta_in_terminal(self):
        """The same with the check box of Terminal's profile ticked."""
        subprocess.run(["/usr/bin/killall", TERMINAL], check=False)
        await asyncio.sleep(2)
        domain = "com.apple.Terminal"
        known = subprocess.run(
            ["/usr/bin/defaults", "export", domain, "-"],
            capture_output=True,
            check=True,
        )
        about = plistlib.loads(known.stdout)
        profile = about.get("Default Window Settings", "Basic")
        fresh = {"name": profile, "type": "Window Settings"}
        settings = about.setdefault("Window Settings", {}).setdefault(profile, fresh)
        settings["useOptionAsMetaKey"] = True
        about["Startup Window Settings"] = profile
        subprocess.run(
            ["/usr/bin/defaults", "import", domain, "-"],
            input=plistlib.dumps(about),
            check=True,
        )
        return profile, await self._keys_in_terminal("terminal-meta")

    async def option_arrow_in_ktui(self):
        """With that box ticked an arrow with Option goes to another conversation."""
        await self.in_a_window("team-meta", "kt", "ui", "terrariums/writer-team.yaml")
        seen = [titles_of(TERMINAL)[0]]
        for key in ("option+down", "option+down", "option+up"):
            await self.person("--press", key)
            await asyncio.sleep(2)
            seen.append(titles_of(TERMINAL)[0])
            await self.picture(f"team-meta-{len(seen) - 1}-{key}")
        await self.person("--press", "ctrl+c", "ctrl+c", "--pause", "0.4")
        await asyncio.sleep(6)
        first, second, _, back = (title.split("·")[0] for title in seen)
        assert first != second == back, seen
        return seen

    async def run(self) -> int:
        for does in (
            *(self.a_new_shell_has_python, self.the_language_of_kt),
            *(self.connects_a_model, self.first_creature, self.in_ktui_and_back),
            *(self.first_package, self.first_terrarium),
            *(self.option_key_in_terminal, self.option_as_meta_in_terminal),
            *(self.option_arrow_in_ktui, self.option_key_in_iterm),
        ):
            await self.check(does.__name__.strip("_").replace("_", " "), does)
        return self.report.failed


def main() -> None:
    only_on_a_runner()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out.resolve()
    with fake_model_server() as provider:
        failed = asyncio.run(Trial(out, provider).run())
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
