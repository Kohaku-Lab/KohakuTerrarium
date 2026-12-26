"""``docs/redirects.mjs``: without its rules the site answers apt and dnf with a web page."""

import shutil
import subprocess

import pytest

from tests.helpers.scripts import ROOT

RULES = (
    (ROOT / "packaging/linux/repository/redirects.txt")
    .read_text(encoding="utf-8")
    .split("\n")
)
# As kohaku-docs: the settings are loaded first, the file of the rules is written last.
BUILD = """
import { writeFileSync } from "node:fs"
import { pathToFileURL } from "node:url"
const [config, file, own] = process.env.TRIAL.split("|")
const settings = (await import(pathToFileURL(config).href)).default
const rules = own ? settings.redirects.map((rule) => `${rule.join(" ")}\\n`).join("") : ""
writeFileSync(file, `${rules}/* /index.html 200\\n`)
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
@pytest.mark.parametrize(
    "own", ["", "own"], ids=["0.3 knows no setting", "0.4 takes the setting"]
)
def test_the_built_site_leads_apt_and_dnf_to_the_index(tmp_path, own):
    builder, site = tmp_path / "builder.mjs", tmp_path / "site"
    site.mkdir()
    builder.write_text(BUILD, encoding="utf-8")
    trial = "|".join([str(ROOT / "docs/docs.config.js"), str(site / "_redirects"), own])
    done = subprocess.run(
        [
            shutil.which("node"),
            str(builder),
            "build",
            str(ROOT / "docs"),
            "--out-dir",
            str(site),
        ],
        env={"TRIAL": trial, "SYSTEMROOT": "C:/Windows"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    written = (site / "_redirects").read_text(encoding="utf-8").splitlines()
    assert written == [*filter(None, RULES), "/* /index.html 200"]
