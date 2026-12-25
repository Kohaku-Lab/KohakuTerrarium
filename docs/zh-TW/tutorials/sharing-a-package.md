---
title: 分享套件
summary: 用 git 位址把套件給別人、發布下一個版本，並上架到市集。
tags:
  - tutorials
  - package
  - marketplace
---

# 分享套件

**問題：** 你已經[自己動手](first-package.md)或[在 Studio](first-package-in-studio.md) 做好了一個套件，想讓別人也拿得到，之後的新版本也一樣。

**結果：** 任何人都能用位址安裝 `plant-shop`，更新時不會弄丟自己的修改；你願意的話，也能在市集裡找到它。

**先備條件：** 上面任一篇教學做出來的資料夾 `plant-shop`，還有 Git 和 GitHub 帳號。步驟 1 到 4 用其他 git 伺服器也可以。

只給一個朋友的話，把資料夾壓成 zip 檔就夠了：對方在**資源庫** → **從來源安裝**選這個檔案。不過這樣沒有更新。

## 步驟 1：當一次什麼都沒有的人

你的電腦上什麼都已經有了。用一個空的 KT，就知道陌生人會拿到什麼：

```bash
export KT_CONFIG_DIR=/tmp/empty-kt        # PowerShell：$env:KT_CONFIG_DIR = "C:\empty-kt"
kt install ./plant-shop
kt validate @plant-shop
```

`kt install` 會說陌生人缺了什麼：你自己專案裡的檔案（`@/…`）、別的套件，或裝不起來的函式庫。`kt validate` 會載入每個部分、組裝每隻生物，不需要模型，並說明哪個檔案的哪一行有問題。做完就把這個終端機關掉。

## 步驟 2：說明它是什麼

`plant-shop/kohaku.yaml` 的開頭，是別人安裝之前會看到的：

```yaml
name: plant-shop
version: "0.1.0"
description: A clerk that reserves plants.
framework: ">=3.0,<4.0"
```

`framework` 寫的是你試過的 KohakuTerrarium 版本。用其他版本也裝得起來，只是會提醒你還沒試過。

再加一份 `README.md`，以及說明別人能怎麼使用的 `LICENSE`。資料夾裡不要放任何金鑰：每個人用自己的。

## 步驟 3：給它一個位址

在 GitHub 上建立一個空的公開 repository，然後：

```bash
cd plant-shop
git init -b main
git add .
git commit -m "First version"
git tag v0.1.0
git remote add origin https://github.com/you/plant-shop.git
git push -u origin main --tags
```

別人需要的就只有這個位址，填在**資源庫** → **從來源安裝**，或在終端機執行：

```bash
kt install https://github.com/you/plant-shop.git
kt run @plant-shop/creatures/clerk
```

## 步驟 4：下一個版本

改好之後，把版本寫成 `version: "0.2.0"`，然後：

```bash
git commit -am "Reserve several plants at once"
git tag v0.2.0
git push origin main --tags
```

別人在套件上按**更新**，或執行 `kt update plant-shop`。他們在自己那份裡改過的東西（例如另一段提示詞）會留著；你也改了同一個檔案時，用你的，他們的會另外收好，更新時會說放在哪裡。

## 步驟 5：上架到市集

上架之後，它會出現在**資源庫** → **瀏覽**，只要 `kt install @plant-shop` 就能安裝。市集 [TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket) 是 GitHub 上的一份清單；套件還是放在你自己的 repository，而且必須是 GitHub 上公開的 repository。

1. Fork TerrariumMarket。
2. 加上 `entries/plant-shop/entry.yaml`：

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

3. 加上 `entries/plant-shop/README.md`，寫長一點的介紹。
4. 用 Node.js 重新產生清單。它會把你的條目寫進 `registry.yaml`，沒有做的話，步驟 5 的檢查不會過：

   ```bash
   npm install
   npm run build-index
   ```

5. 提交這三個檔案，開一個 pull request。檢查會自動看條目的格式，其他的由維護者看過再合併。

條目要這樣寫：

| 條目裡的 | 必須是 |
|---|---|
| 資料夾名稱、`name` | 你的 `kohaku.yaml` 裡的 `name`：3 到 40 個小寫字母、數字、`-`、`_`，字母開頭 |
| `description` | 10 到 200 個字元 |
| `tags` | 1 到 8 個，其中一個是 `creatures`、`terrariums`、`plugins` 或 `tools` |
| `author` | 你的 GitHub 名稱 |
| `license` | [SPDX 名稱](https://spdx.org/licenses/)，例如 `MIT` |
| `versions` | 已經存在的 tag，最新的放最前面；那個 tag 的 `kohaku.yaml` 要有相同的 `version` 和 `framework` |

出下一個版本時，再開一個 pull request，把新的 tag 加在 `versions` 最上面。要收回某個版本，就在它底下寫 `yanked: true`：除非有人指名要那個版本，否則不會再裝到它。

## 接下來

- [套件](../guides/packages.md)：需要的其他套件、Python 函式庫，以及自己的市集。
- [TerrariumMarket 的規則](https://github.com/Kohaku-Lab/TerrariumMarket/blob/main/CONTRIBUTING.md)。
