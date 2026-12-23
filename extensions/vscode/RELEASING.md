# Releasing the extension

One package, `kohakuterrarium.vsix`, goes to two stores: the Visual Studio Marketplace (VS Code) and Open VSX (Cursor, VSCodium and other editors built on VS Code). The first version, 3.0.0, is uploaded by hand. Later ones are published by [`vscode-extension.yml`](../../.github/workflows/vscode-extension.yml), which both stores then trust; no password or token is stored.

Do the parts in this order: the Marketplace first, because Open VSX accepts the extension there as proof of who owns the name.

## 1. Before every release

1. `pyproject.toml` has the version of KohakuTerrarium whose page goes into the package. For 3.0.0 it must say 3.x: a page of another main version tells every user to update.
2. Set the version of the extension, always higher than the last one and numbers only: in `extensions/vscode`, `npm version 3.0.1 --no-git-tag-version`. For the first release it is already 3.0.0. A store never takes the same version twice.
3. Push to `main`.

## 2. Get the package

On GitHub: `Actions` > `VS Code extension` > `Run workflow`, branch `main`, `Publish the package` off. The finished run offers `vscode-extension` for download; it is a zip with `kohakuterrarium.vsix` in it. The summary of the run shows both versions and the SHA-256 of the file.

On your own computer instead (Node 22 or newer):

```bash
cd src/kohakuterrarium-frontend && npm ci
cd ../../extensions/vscode && npm ci && npm run package -- --out kohakuterrarium.vsix
```

Try it once before it goes out: in VS Code and in Cursor or VSCodium, `Extensions: Install from VSIX...` in the command palette.

## 3. Visual Studio Marketplace, first version

At <https://marketplace.visualstudio.com/manage>, signed in with the account of the publisher.

Publisher, if it is still to be filled in. ID and Name are required, the ID cannot be changed later, and the rest is optional (its labels may read a little differently).

| Field | Enter |
| --- | --- |
| ID | `kohaku-lab` |
| Name | `Kohaku-Lab` |
| Description | `Makers of KohakuTerrarium, a framework and app for agents that work together.` |
| Website | `https://github.com/Kohaku-Lab/KohakuTerrarium` |
| Support | `https://github.com/Kohaku-Lab/KohakuTerrarium/issues` |
| Source code repository | `https://github.com/Kohaku-Lab/KohakuTerrarium` |
| Logo | `extensions/vscode/media/kohaku-icon.png` |

Upload: choose the publisher, `New extension` > `Visual Studio Code`, and give it `kohakuterrarium.vsix`. There is nothing else to fill in: name, texts, icon, links and categories are read from the package (see part 7). The store checks the file before it shows the page.

The page is then at <https://marketplace.visualstudio.com/items?itemName=kohaku-lab.kohakuterrarium-vscode>.

## 4. Open VSX, first version

1. **Eclipse account.** Register at <https://accounts.eclipse.org/user/register>. `GitHub Username` must be the GitHub account you use at Open VSX.
2. **Agreement.** Log in with GitHub at <https://open-vsx.org>, open `Settings` > `Profile`, press `Log in with Eclipse`, then `Show Publisher Agreement` and `Agree`.
3. **Namespace.** `Settings` > `Namespaces`:
   - `kohaku-lab` is in your list: go on.
   - It is not in the list: press `Create namespace` and enter `kohaku-lab` as `Namespace Name`. If the answer is that it exists already, do part 5 now and come back when it is granted.
4. **Upload.** Drop `kohakuterrarium.vsix` on <https://open-vsx.org/publish>. Here too everything else is read from the package.

The page is then at <https://open-vsx.org/extension/kohaku-lab/kohakuterrarium-vscode>. It says that the namespace is not verified until part 5 is done.

If the website refuses the upload, the command line does the same with a token from `Settings` > `Access Tokens`. Delete the token afterwards.

```bash
npx ovsx publish kohakuterrarium.vsix -p <token>
```

## 5. Own the namespace at Open VSX

Trusted publishing needs an owner of the namespace; who only created it is a contributor. If `Settings` > `Namespaces` says that you are the owner, skip this part. Otherwise the form is the same whether the name is in your list or not. Ownership is asked for in public, with the form `Claim namespace ownership` at <https://github.com/EclipseFdn/open-vsx.org/issues/new/choose>, from the same GitHub account:

| Field | Enter |
| --- | --- |
| Title | `Claiming namespace kohaku-lab` |
| Namespace | `kohaku-lab` |
| Ownership | tick (Open VSX shows the namespace as not verified) |
| Account Age | tick, if the account has 12 months of public history |
| Option 1, VS Code Publisher with Repo | tick (true once part 3 is done) |
| Options 2 to 4 | leave empty |
| Claim evidence | the text below, with the address of any commit of yours in the repository |

```text
Marketplace: https://marketplace.visualstudio.com/items?itemName=kohaku-lab.kohakuterrarium-vscode
Repository named in its package.json: https://github.com/Kohaku-Lab/KohakuTerrarium
Commit by the account of this request: https://github.com/Kohaku-Lab/KohakuTerrarium/commit/<commit>
```

When it is granted, `Settings` > `Namespaces` > `kohaku-lab` takes the public details: `Display name`, `Description`, `Website`, `Support link` and `GitHub` (`Kohaku-Lab`), with the same texts as in part 3.

## 6. Let the workflow publish

Once per store.

**Marketplace:** <https://marketplace.visualstudio.com/manage> > `kohaku-lab` > `Trusted Publishing` > `Create`.

| Field | Enter |
| --- | --- |
| Policy name | `KohakuTerrarium extension` |
| Repository owner | `Kohaku-Lab` |
| Repository | `KohakuTerrarium` |
| Workflow | `vscode-extension.yml` |
| Environment | `extension-stores` |

**Open VSX:** <https://open-vsx.org/user-settings/trusted-publishers>, namespace `kohaku-lab`, extension `kohakuterrarium-vscode`, provider GitHub Actions. An entry cannot be edited, only deleted and made again.

| Field | Enter |
| --- | --- |
| Organization or User name | `Kohaku-Lab` |
| Repository name | `KohakuTerrarium` |
| Workflow filename | `vscode-extension.yml` |
| Environment name | `extension-stores` |

**GitHub:** `Settings` > `Environments` > `New environment`, name `extension-stores`. Under `Deployment branches and tags` allow only `main`: both stores accept the workflow from any branch, so this is what keeps other branches from publishing. It needs no secrets.

From then on a release is part 1 and then `Run workflow` with `Publish the package` on and `Where to publish` at `both`. If one store fails, use `Re-run failed jobs` of the same run: it publishes the same file and leaves the other store alone.

Renaming the workflow file or the environment breaks both entries.

## 7. Where the texts of the store pages come from

| On the page | Source |
| --- | --- |
| Name, description, categories, search words, colour of the head | `package.json`; the description is in `package.nls.json` |
| Page text, with what the extension sends and where | `README.md` |
| Icon | `media/kohaku-icon.png` |
| Pictures | `media/store/` on the branch `main` of the repository, not in the package. `README.md` links to them, so they have to be pushed before the upload |
| Licence | `LICENSE` |
| Links to source, problems and home page | `repository`, `bugs` and `homepage` in `package.json` |

A text changes in the stores only with a new version. Both stores require that `README.md` stays true about the data the extension reads and sends, and that it says what the extension installs or starts.

## Rules of the stores

- Marketplace: [publishing](https://code.visualstudio.com/api/working-with-extensions/publishing-extension), [trusted publishing](https://developer.microsoft.com/blog/trusted-publishing-visual-studio-marketplace/)
- Open VSX: [publishing](https://github.com/eclipse/openvsx/wiki/Publishing-Extensions), [namespaces](https://github.com/eclipse/openvsx/wiki/Namespace-Access), [trusted publishing](https://github.com/eclipse-openvsx/openvsx/wiki/Trusted-Publishing)
