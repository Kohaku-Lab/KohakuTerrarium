"""A repository on this disk that packages are installed from."""

from dulwich import porcelain
from dulwich.repo import Repo

AUTHOR = b"Test <test@example.invalid>"


class Origin:
    """A bare repository of one package and the folder its author works in."""

    def __init__(self, folder, name="walker"):
        self.name = name
        self.bare = folder / f"{name}.git"
        self._work = folder / "author"
        porcelain.init(str(self.bare), bare=True).close()
        porcelain.init(str(self._work)).close()
        for repo in (self.bare, self._work):
            with Repo(str(repo)) as opened:
                opened.refs.set_symbolic_ref(b"HEAD", b"refs/heads/master")

    @property
    def url(self) -> str:
        return self.bare.as_posix()

    def publish(self, version: str, *, tag: bool = False) -> str:
        """Commit and push a version; give its commit."""
        work = str(self._work)
        manifest = self._work / "kohaku.yaml"
        manifest.write_text(
            f"name: {self.name}\nversion: {version}\ntools: [{{name: t}}]\n",
            encoding="utf-8",
        )
        porcelain.add(work, [str(manifest)])
        signed = {"author": AUTHOR, "committer": AUTHOR}
        commit = porcelain.commit(work, message=version.encode(), **signed)
        specs = [b"refs/heads/master:refs/heads/master"]
        if tag:
            name = f"v{version}".encode()
            porcelain.tag_create(
                work, name, author=AUTHOR, message=name, annotated=True
            )
            specs.append(b"refs/tags/" + name + b":refs/tags/" + name)
        for spec in specs:
            porcelain.push(work, str(self.bare), spec)
        return commit.decode()

    def branch(self, name: str, commit: str) -> None:
        with Repo(str(self.bare)) as repo:
            repo.refs[f"refs/heads/{name}".encode()] = commit.encode()


def version_at(folder) -> str:
    """The version of the package in ``folder``."""
    text = (folder / "kohaku.yaml").read_text(encoding="utf-8")
    return text.split("version: ")[1].split("\n")[0]
