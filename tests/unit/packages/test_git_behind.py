"""Whether a cloned package is behind its repository, asked without a fetch."""

import shutil
from pathlib import Path

from dulwich import porcelain
from dulwich.repo import Repo

from kohakuterrarium.packages import git_backend


def _build_bare_repo(tmp_path: Path) -> tuple[str, dict[str, str]]:
    """Create a local bare repo with two commits, a tag, and a branch.

    Returns ``(bare_url, refs)`` where ``refs`` carries the SHAs of
    the two commits keyed by content marker ("v1", "v2").  The bare
    URL is just the absolute path — dulwich's local-clone accepts
    plain paths.
    """
    bare = tmp_path / "origin.git"
    bare_repo = porcelain.init(str(bare), bare=True)
    bare_repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/master")
    bare_repo.close()

    work = tmp_path / "work"
    work_repo = porcelain.clone(str(bare), str(work))
    work_repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/master")
    work_repo.close()

    author = b"Test <test@example.com>"

    # Commit v1 + push.
    (work / "v1.txt").write_text("version one")
    porcelain.add(str(work), [str(work / "v1.txt")])
    porcelain.commit(str(work), message=b"v1", author=author, committer=author)
    porcelain.push(str(work), str(bare), b"refs/heads/master:refs/heads/master")
    repo = Repo(str(work))
    sha_v1 = repo.head().decode()
    repo.close()

    # Tag v1.0 at v1 + push tag.
    porcelain.tag_create(
        str(work),
        b"v1.0",
        author=author,
        message=b"v1.0 release",
        annotated=True,
    )
    porcelain.push(str(work), str(bare), b"refs/tags/v1.0:refs/tags/v1.0")

    # Commit v2 on master + push.
    (work / "v2.txt").write_text("version two")
    porcelain.add(str(work), [str(work / "v2.txt")])
    porcelain.commit(str(work), message=b"v2", author=author, committer=author)
    porcelain.push(str(work), str(bare), b"refs/heads/master:refs/heads/master")
    repo = Repo(str(work))
    sha_v2 = repo.head().decode()
    repo.close()

    # Feature branch off v1 with its own commit, then push.
    porcelain.branch_create(str(work), "feature", objectish=sha_v1)
    porcelain.update_head(str(work), "feature")
    reset_repo = Repo(str(work))
    porcelain.reset(reset_repo, "hard", sha_v1.encode())
    reset_repo.close()
    (work / "feature.txt").write_text("on a feature branch")
    porcelain.add(str(work), [str(work / "feature.txt")])
    porcelain.commit(str(work), message=b"feature", author=author, committer=author)
    porcelain.push(str(work), str(bare), b"refs/heads/feature:refs/heads/feature")

    # Drop the working clone — tests only need the bare URL.
    shutil.rmtree(work, ignore_errors=True)
    return str(bare), {"v1": sha_v1, "v2": sha_v2}


def test_what_the_repository_has_beyond_a_clone(tmp_path):
    """The newest commit is asked for without a fetch, and told from one that is here."""
    bare_url, refs = _build_bare_repo(tmp_path)
    target = tmp_path / "out_behind"
    git_backend.clone_repo(bare_url, target)
    assert git_backend.upstream_commit(target) == refs["v2"]
    assert git_backend.contains(target, refs["v2"])

    repo = Repo(str(target))
    repo.refs[b"refs/heads/master"] = refs["v1"].encode()
    repo.close()
    assert git_backend.upstream_commit(target) == refs["v2"]
    assert not git_backend.contains(target, refs["v2"])

    shutil.rmtree(bare_url)
    assert git_backend.upstream_commit(target) == ""
