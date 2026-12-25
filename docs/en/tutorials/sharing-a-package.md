---
title: Share a package
summary: Give a package to others from a git address, publish its next version, and list it in the marketplace.
tags:
  - tutorials
  - package
  - marketplace
---

# Share a Package

**Problem:** you made a package, [by hand](first-package.md) or [in Studio](first-package-in-studio.md),
and other people should get it, and its next versions too.

**End state:** anybody installs `plant-shop` from its address, gets your updates without
losing their own changes, and finds it in the marketplace if you want that.

**Prerequisites:** the folder `plant-shop` of one of those tutorials, and Git with an account
at GitHub. Steps 1 to 4 work with every other git server too.

For one friend a zip file of the folder is enough: they choose it under **Library** →
**Install from source**. It has no updates, though.

## Step 1: Try it as somebody who has nothing

On your computer everything is there already. An empty KT shows what a stranger gets:

```bash
export KT_CONFIG_DIR=/tmp/empty-kt        # PowerShell: $env:KT_CONFIG_DIR = "C:\empty-kt"
kt install ./plant-shop
kt validate @plant-shop
```

`kt install` tells what a stranger would miss: a file of your own project (`@/…`), another
package, a library that does not install. `kt validate` loads every part and builds each creature,
without a model, and says what is wrong with file and line. Close this terminal afterwards.

## Step 2: Say what it is

`plant-shop/kohaku.yaml` begins with what people see before they install:

```yaml
name: plant-shop
version: "0.1.0"
description: A clerk that reserves plants.
framework: ">=3.0,<4.0"
```

`framework` names the KohakuTerrarium versions you tried it with. With another one it is
installed all the same, with a note that you have not tried it.

Add a `README.md`, and a `LICENSE` that says what others may do with it. No keys belong in
the folder: everybody uses their own.

## Step 3: Give it an address

Create an empty public repository on GitHub, then:

```bash
cd plant-shop
git init -b main
git add .
git commit -m "First version"
git tag v0.1.0
git remote add origin https://github.com/you/plant-shop.git
git push -u origin main --tags
```

That is all others need, in **Library** → **Install from source** or in a terminal:

```bash
kt install https://github.com/you/plant-shop.git
kt run @plant-shop/creatures/clerk
```

## Step 4: The next version

Change something, write `version: "0.2.0"`, and:

```bash
git commit -am "Reserve several plants at once"
git tag v0.2.0
git push origin main --tags
```

Others press **Update** at the package, or run `kt update plant-shop`. What they changed in
their copy, such as another prompt, stays; where you changed the same file, yours counts and
theirs is put aside. The update tells them where.

## Step 5: List it in the marketplace

Then it stands under **Library** → **Browse**, and `kt install @plant-shop` is enough. The
marketplace, [TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket), is a list on
GitHub; your package stays in your own repository, which must be a public one at GitHub.

1. Fork TerrariumMarket.
2. Add `entries/plant-shop/entry.yaml`:

   ```yaml
   name: plant-shop
   repo: https://github.com/you/plant-shop
   description: A clerk that reserves plants.
   tags: [creatures, tools]
   author: you
   license: MIT
   framework: ">=3.0,<4.0"
   versions:
     - tag: v0.2.0
       released: "2027-01-15"
   ```

3. Add `entries/plant-shop/README.md`, a longer text about it.
4. Write the list anew, with Node.js. It puts your entry into `registry.yaml`, and the check
   of step 5 fails without it:

   ```bash
   npm install
   npm run build-index
   ```

5. Commit the three files and open a pull request. A check looks at the form of the entry, and
   a maintainer at the rest before merging it.

What the entry must say:

| In the entry | What it must be |
|---|---|
| the folder, `name` | the `name` in your `kohaku.yaml`: 3 to 40 lower-case letters, digits, `-` and `_`, a letter first |
| `description` | 10 to 200 characters |
| `tags` | 1 to 8, one of them `creatures`, `terrariums`, `plugins` or `tools` |
| `author` | your GitHub name |
| `license` | an [SPDX name](https://spdx.org/licenses/), such as `MIT` |
| `versions` | tags that exist, the newest first; `kohaku.yaml` at that tag has the same `version` and `framework` |

For your next version, add a tag at the top of `versions` in another pull request. To
withdraw one, write `yanked: true` below it: nobody gets it any more who does not ask for
exactly that version.

## Where to go after

- [Packages](../guides/packages.md): other packages yours needs, Python libraries, marketplaces
  of your own.
- [The rules of TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket/blob/main/CONTRIBUTING.md).
