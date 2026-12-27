"""The files of Playwright for each system; written by ``scripts/browser_wheels.py``."""

from kohakuterrarium.utils.fetching.wheels import FILES, Wheel

VERSION = "1.66.1"
PLAYWRIGHT = {
    "linux-amd64": Wheel(
        f"{FILES}0b/55/27d1c79fe0f0b9d4049fa74913ae5f27cf5ffddb71d2416b17f532aed987/"
        "playwright-1.66.1-py3-none-manylinux1_x86_64.whl",
        "e7914239af3b60589b8f6c19ee6fb04a9d65ee094d1be30e7e839f5e71440aa7",
        54767847,
    ),
    "linux-arm64": Wheel(
        f"{FILES}8d/32/e331728501b29e696e158c7c98b252c552acbd6080dc504da9f8412207a8/"
        "playwright-1.66.1-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.whl",
        "097918a80904f811c6a7c1f192b6e43c08a9dbd1aa9e9a1c47c0e281659ddc46",
        53951834,
    ),
    "mac-amd64": Wheel(
        f"{FILES}5e/95/68843e42572d0ff91cec511cde39a33c164abca3c74d25f7e6e1346c017d/"
        "playwright-1.66.1-py3-none-macosx_10_13_x86_64.whl",
        "eaa9ede6f1b3f2c8382717284e5380d0cca778bce853f2226f797a69fc48d1e1",
        50556292,
    ),
    "mac-arm64": Wheel(
        f"{FILES}83/95/b4dcab5f199128fe8fadd86e9c28bffdd4125f81a380d1e6da8a9f422980/"
        "playwright-1.66.1-py3-none-macosx_11_0_arm64.whl",
        "b39d82771387f78de4e8af24663dfe2f521951c0438e2d99288e0a4d4c7585a3",
        48985742,
    ),
    "win-amd64": Wheel(
        f"{FILES}87/ce/8e0ad92509795caa7114e1111afeb4b50ed78d3fbf7481b83c38044663a3/"
        "playwright-1.66.1-py3-none-win_amd64.whl",
        "da81808829484d9986f571d8cf85781d12e9d747e44a77c2bc2abd5ae13e31db",
        42943590,
    ),
    "win-arm64": Wheel(
        f"{FILES}3c/fb/2a3140b761b0705684b0d7132bd515acfd5ffc206ae0abc71a8ed34af6f3/"
        "playwright-1.66.1-py3-none-win_arm64.whl",
        "5946c85d1bc1181fc87098c03314e75cb0db9039938f7b2bd10df3146f36ad8e",
        38398343,
    ),
}
GREENLET = {
    "cp310-linux-amd64": Wheel(
        f"{FILES}94/5c/092682ae7ca1aadd44aa36b0bc35c48c9ed55f9ffebb5794980b1e2ae74b/"
        "greenlet-3.5.6-cp310-cp310-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl",
        "eed88b64a5e5da72d6a71cdc5aaeefaa5ced9b748f8d19f89800b339961dad39",
        622813,
    ),
    "cp310-linux-arm64": Wheel(
        f"{FILES}1d/05/dc0d54e90af2f192724936799cee990687792ff54a4638d3ae0e0a0145c0/"
        "greenlet-3.5.6-cp310-cp310-manylinux_2_24_aarch64.manylinux_2_28_aarch64.whl",
        "b7d501d5eb5d4f67207df364752ad697465b834268744be7581c18d81d35d41d",
        609284,
    ),
    "cp310-mac-amd64": Wheel(
        f"{FILES}a7/4f/4af258e1ce388eb64be82d6466b7d0b3bc3eede154e14c3360a76a759b71/"
        "greenlet-3.5.6-cp310-cp310-macosx_11_0_universal2.whl",
        "95e7c44d072db623a1aab04ce488cf9533294a77ed9d072cd503a3596f4106ac",
        292967,
    ),
    "cp310-mac-arm64": Wheel(
        f"{FILES}a7/4f/4af258e1ce388eb64be82d6466b7d0b3bc3eede154e14c3360a76a759b71/"
        "greenlet-3.5.6-cp310-cp310-macosx_11_0_universal2.whl",
        "95e7c44d072db623a1aab04ce488cf9533294a77ed9d072cd503a3596f4106ac",
        292967,
    ),
    "cp310-win-amd64": Wheel(
        f"{FILES}7a/33/c57855a6abada0c7bfb9c6c0f33df1fbed8e5224708478dbcdff6c5db490/"
        "greenlet-3.5.6-cp310-cp310-win_amd64.whl",
        "dad3d233d441a022c1f7155f0fb9d5aff7b97c1ea8c7dfa02cce586b16ab2d0b",
        322896,
    ),
    "cp311-linux-amd64": Wheel(
        f"{FILES}ec/d3/63d4477ce31dff2fd802a9a20240f6606aac85977e0fb18443aae33de3f6/"
        "greenlet-3.5.6-cp311-cp311-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl",
        "1c20ea32a73d17b9b60e3371240e17b0068120c98a5ec01a224a7dd8c89733ba",
        624428,
    ),
    "cp311-linux-arm64": Wheel(
        f"{FILES}f8/7b/b509624970909294cd064ff7346148ca9941c21bec9026d7873dd254e9fa/"
        "greenlet-3.5.6-cp311-cp311-manylinux_2_24_aarch64.manylinux_2_28_aarch64.whl",
        "45bfd2b51e38aaa5f9849f114d9c7c1d75f69187c849b3549cd64c465283abfa",
        613429,
    ),
    "cp311-mac-amd64": Wheel(
        f"{FILES}f1/d7/41511ee2696f14be4200b524d9553dc4295e2bdeb20aa8962c3cb25e71c6/"
        "greenlet-3.5.6-cp311-cp311-macosx_11_0_universal2.whl",
        "a6a4b98a9132e0f45c9fc245a63894cfd8c45fb7a0d6bffc5eab3ec327cf7324",
        294075,
    ),
    "cp311-mac-arm64": Wheel(
        f"{FILES}f1/d7/41511ee2696f14be4200b524d9553dc4295e2bdeb20aa8962c3cb25e71c6/"
        "greenlet-3.5.6-cp311-cp311-macosx_11_0_universal2.whl",
        "a6a4b98a9132e0f45c9fc245a63894cfd8c45fb7a0d6bffc5eab3ec327cf7324",
        294075,
    ),
    "cp311-win-amd64": Wheel(
        f"{FILES}ce/6c/019d2ef898f4b9ac845167f1c6f73229e9a4e2439362a5e2ce50205a19b0/"
        "greenlet-3.5.6-cp311-cp311-win_amd64.whl",
        "a6b4ff33f7e011bbaa148238d131c4fd4f8afbab3c104ddfbdb2b12b74ff7016",
        323317,
    ),
    "cp311-win-arm64": Wheel(
        f"{FILES}5a/7a/439df999455e3bdf02b1c68f3848d4020385ef0a01f89f706b07bf148a65/"
        "greenlet-3.5.6-cp311-cp311-win_arm64.whl",
        "59deccd347735a7774223b05a93773fddbb298aba3cea21be4337fb4752dbe32",
        307739,
    ),
    "cp312-linux-amd64": Wheel(
        f"{FILES}66/6a/1594f3869c57c149abdb380492529e04d4c0229b5e4d79572c5bd0aaa673/"
        "greenlet-3.5.6-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl",
        "975736b002ed080d124cf81a79cb7e05cb26d6b3f5c7a7b651c0fcce70353aa1",
        621404,
    ),
    "cp312-linux-arm64": Wheel(
        f"{FILES}27/89/366d2af5061eeefa5012f510d95a99c8620dcc457609838db4d538820318/"
        "greenlet-3.5.6-cp312-cp312-manylinux_2_24_aarch64.manylinux_2_28_aarch64.whl",
        "e85880b538e59a59f55117b81f208a6660ad5ac328aad9305f812d9b8bc67a0f",
        611700,
    ),
    "cp312-mac-amd64": Wheel(
        f"{FILES}72/18/3fc6d951466ae9a2a688edcddde3b2e388da0a8244e0caf7117bbeb0eb95/"
        "greenlet-3.5.6-cp312-cp312-macosx_11_0_universal2.whl",
        "a5876d0a60355af98d535c47f6cd6eb0f8a432396dab26845d380b92f8412422",
        295668,
    ),
    "cp312-mac-arm64": Wheel(
        f"{FILES}72/18/3fc6d951466ae9a2a688edcddde3b2e388da0a8244e0caf7117bbeb0eb95/"
        "greenlet-3.5.6-cp312-cp312-macosx_11_0_universal2.whl",
        "a5876d0a60355af98d535c47f6cd6eb0f8a432396dab26845d380b92f8412422",
        295668,
    ),
    "cp312-win-amd64": Wheel(
        f"{FILES}c3/71/d79f1791f824f8ff15c2978746640467ae932a2365e0201069f7f272395f/"
        "greenlet-3.5.6-cp312-cp312-win_amd64.whl",
        "7ac4abb3877c43af320392c664774eef6fa2cc063c79a55fc02d844a3cbe7395",
        324203,
    ),
    "cp312-win-arm64": Wheel(
        f"{FILES}63/af/42aca4d56e8cb321912203069d8d34734cb288222f10ad2ae102718cc577/"
        "greenlet-3.5.6-cp312-cp312-win_arm64.whl",
        "301102a49120b095e72a7838792b41233975fc1c155daec6d98f81c00c9280e0",
        308310,
    ),
    "cp313-linux-amd64": Wheel(
        f"{FILES}85/cb/ab0c123c514ed4e94c0dc9ee2e86362633e6b998cfc05de7fc9ac2eb9690/"
        "greenlet-3.5.6-cp313-cp313-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl",
        "f98e8215e172f567ce80eeaed9107fb4d32b6c44f26983d9b8334658136a205a",
        623779,
    ),
    "cp313-linux-arm64": Wheel(
        f"{FILES}eb/c3/58187858df41354a11e6a55b421e7af9059798abdab3a384cc51b8567c38/"
        "greenlet-3.5.6-cp313-cp313-manylinux_2_24_aarch64.manylinux_2_28_aarch64.whl",
        "c75116c9de79949de23006e2d9b35ee82874c594fcf5c0311b439acaa14b8441",
        614356,
    ),
    "cp313-mac-amd64": Wheel(
        f"{FILES}f1/a1/e720a38852366c589e1a46cf570b886507ad2cf591050c203365638baab0/"
        "greenlet-3.5.6-cp313-cp313-macosx_11_0_universal2.whl",
        "f96f0e30b5a95c7631b12bfe214cbc90ec8fe8cfa36920596c10514a65743519",
        294627,
    ),
    "cp313-mac-arm64": Wheel(
        f"{FILES}f1/a1/e720a38852366c589e1a46cf570b886507ad2cf591050c203365638baab0/"
        "greenlet-3.5.6-cp313-cp313-macosx_11_0_universal2.whl",
        "f96f0e30b5a95c7631b12bfe214cbc90ec8fe8cfa36920596c10514a65743519",
        294627,
    ),
    "cp313-win-amd64": Wheel(
        f"{FILES}86/da/b7669b09586365654083a62bd0724cf06cb74bd5085a15cdd161271f992f/"
        "greenlet-3.5.6-cp313-cp313-win_amd64.whl",
        "5b602b4201b965a8354d74e232364a66ff243dd142e350d035f46169bb36e13d",
        324086,
    ),
    "cp313-win-arm64": Wheel(
        f"{FILES}e5/5d/c9663cfe84a2a9e0aa96f066f5b0594c227ea4c647511e087e2e11d4ac0a/"
        "greenlet-3.5.6-cp313-cp313-win_arm64.whl",
        "876077e7ebb8c84ed068e2b23d4c62ebb010d60df84b9591af1be2f39010ffb2",
        308211,
    ),
    "cp314-linux-amd64": Wheel(
        f"{FILES}45/ac/28fa7a9e50f2859466214c4ac584d776db52c1604ad4dd158960a5af2a1f/"
        "greenlet-3.5.6-cp314-cp314-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl",
        "9a09d59bef1db94f384b5bcc2d523694d338f3df6b757aeeaf7baca5d0c0be88",
        670773,
    ),
    "cp314-linux-arm64": Wheel(
        f"{FILES}18/18/eb54be16b9cc3971e09ca5b73334e1b8c804a4630d9addaaf218a4fe300f/"
        "greenlet-3.5.6-cp314-cp314-manylinux_2_24_aarch64.manylinux_2_28_aarch64.whl",
        "c59acfa8eb73a1e0d484392dc002bdf001fd4ce73394e0132df3d1ab6093d7cb",
        660992,
    ),
    "cp314-mac-amd64": Wheel(
        f"{FILES}66/c0/d254544ae2b8bdd311aef000fafc02828c2771b17d994b3075620ea7cc6e/"
        "greenlet-3.5.6-cp314-cp314-macosx_11_0_universal2.whl",
        "8cddea1b8339451c2fb3388e138347b6126744f33b611bdb55b7357361cfef46",
        295221,
    ),
    "cp314-mac-arm64": Wheel(
        f"{FILES}66/c0/d254544ae2b8bdd311aef000fafc02828c2771b17d994b3075620ea7cc6e/"
        "greenlet-3.5.6-cp314-cp314-macosx_11_0_universal2.whl",
        "8cddea1b8339451c2fb3388e138347b6126744f33b611bdb55b7357361cfef46",
        295221,
    ),
    "cp314-win-amd64": Wheel(
        f"{FILES}c9/9e/019642432e6ae283301df1361227d47610709d2dc69a38f95edef266d713/"
        "greenlet-3.5.6-cp314-cp314-win_amd64.whl",
        "f8f0bd690e1a41294ac87905e8121c81a3761ec2583c768f13467428606c8c7a",
        327473,
    ),
    "cp314-win-arm64": Wheel(
        f"{FILES}e9/7f/8aafc7bf70c948786dba7221d0dc0838e5329bebc6d434ef2208b4f0e760/"
        "greenlet-3.5.6-cp314-cp314-win_arm64.whl",
        "8cda13494d86a4f12429641117cb6ac4bbbc9c30a33f711f7d3a2e5fbe4b0b7e",
        311095,
    ),
    "cp315-linux-amd64": Wheel(
        f"{FILES}fb/16/ac9e547b611539aaed1870eb1d6ddc57abdd5924b3a99bb9b5f0b44176b8/"
        "greenlet-3.5.6-cp315-cp315-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl",
        "ccadce0130fd813ec86ebfe969a6c58b42acc1d0fe55a47525375b740e07b605",
        675927,
    ),
    "cp315-linux-arm64": Wheel(
        f"{FILES}10/1f/be4d957d8a9b90bcbe8db206548a42134d96222d43e5ed3fc4708fb6e24b/"
        "greenlet-3.5.6-cp315-cp315-manylinux_2_24_aarch64.manylinux_2_28_aarch64.whl",
        "602024dae6d77e161f4b89491b62ca1d4f19949d79d47b2db057e476d21179d6",
        666910,
    ),
    "cp315-mac-amd64": Wheel(
        f"{FILES}cd/72/3882855a75838faeb54a58aeef4fd77d20b2a86d4bad570c70d41b565dcf/"
        "greenlet-3.5.6-cp315-cp315-macosx_11_0_universal2.whl",
        "3ac3494c381dab876cad7d0b22f3a722f3e0c8deb3a65b9e7f35ad7f58b8fcb3",
        295926,
    ),
    "cp315-mac-arm64": Wheel(
        f"{FILES}cd/72/3882855a75838faeb54a58aeef4fd77d20b2a86d4bad570c70d41b565dcf/"
        "greenlet-3.5.6-cp315-cp315-macosx_11_0_universal2.whl",
        "3ac3494c381dab876cad7d0b22f3a722f3e0c8deb3a65b9e7f35ad7f58b8fcb3",
        295926,
    ),
    "cp315-win-amd64": Wheel(
        f"{FILES}de/56/12941ed2711400451c89d544e10f831800a2770f19dd55eac8f0f7f2003b/"
        "greenlet-3.5.6-cp315-cp315-win_amd64.whl",
        "7969bffa322c097bd46ae595ada6a931cefda613f18ba64587e9cff4cb320756",
        327739,
    ),
    "cp315-win-arm64": Wheel(
        f"{FILES}c5/3b/576b9ed5ac929252e340cf60b4bcb6a8515350dc20797064b1922dc4ea75/"
        "greenlet-3.5.6-cp315-cp315-win_arm64.whl",
        "8dba0129b93e7091dfefaf4cf7000172741bff7f47bf6326fcf17f32fbb54d6b",
        311715,
    ),
}
# The Chromium of this Playwright: SHA-256 by the end of the address.
CHROMIUM_OF = "1.66.1"
CHROMIUM = {
    "161.0.8219.4/linux-arm64/chrome-linux-arm64.zip": "bf01cb7c4e50570e919d53017cd5f546c65879fe7c68ff84698ef836b2944174",
    "161.0.8219.4/linux64/chrome-linux64.zip": "bab3d35844e4db61a3393fef2347fb6c8f41d2e8a5eaafb2aa87e4696684d859",
    "161.0.8219.4/mac-arm64/chrome-mac-arm64.zip": "8a19ebf4f00a0c1a45565d5bdba8d256dcdca26c1abc467515b01e0ad95a85bf",
    "161.0.8219.4/mac-x64/chrome-mac-x64.zip": "4409170ff479014c6404d35de9bb9cee90406d3b3454dfadb5a367981fc27c5b",
    "161.0.8219.4/win64/chrome-win64.zip": "9d85b561e6bcf0e5997a7abc86ace7187acfa6aca82f7808e21434bd16044af9",
}
