"""The files of PyAV by Python and system; written by ``scripts/converter_wheels.py``."""

from kohakuterrarium.utils.fetching.wheels import FILES, Wheel

VERSION = "17.1.0"
PYAV = {
    "cp310-linux-amd64": Wheel(
        f"{FILES}04/a4/542d4bfd9f4aec5f3265985b9dbc6b259d45c2e668f9714e5f4e05b71e64/"
        "av-17.1.0-cp310-cp310-manylinux_2_28_x86_64.whl",
        "90c49bc9608377d01e82e747377505419a229464873341db18202d5dddecce5a",
        36647600,
    ),
    "cp310-linux-arm64": Wheel(
        f"{FILES}eb/17/27c85b12e9ffa8f3f6854358b3eabcd91f3c29c7dac36843fa1376e833f4/"
        "av-17.1.0-cp310-cp310-manylinux_2_28_aarch64.whl",
        "22dff0ae582d10ef08c75c2150a4fd27cfc26653b54930c7c27b9f7b3aa20723",
        34519101,
    ),
    "cp310-mac-amd64": Wheel(
        f"{FILES}ca/92/c9d0cea4f6f8f93f5b15a39f99d2d593f922484f22a2d98a8d482283e15b/"
        "av-17.1.0-cp310-cp310-macosx_11_0_x86_64.whl",
        "19c84fd72af5ef81a20f18fbc6f9aedff9e1455e53a7062c1d4c95926d73da4e",
        22622703,
    ),
    "cp310-mac-arm64": Wheel(
        f"{FILES}dc/57/74399770aa103ee4b5ff6da1781440c91a41901d89abb2433fe88773246e/"
        "av-17.1.0-cp310-cp310-macosx_14_0_arm64.whl",
        "19264c9bb4bee404accc7ce9ec461f2044b7f577a70234d29aafde31ed17de46",
        18273538,
    ),
    "cp310-win-amd64": Wheel(
        f"{FILES}01/6a/5980e7bbeeadfd7a9db8e38e9f1140a3e0c392fccc31bd7b1e4a75cf5a96/"
        "av-17.1.0-cp310-cp310-win_amd64.whl",
        "3453b06075c7bb973fdb6de52563f7692ff05cbc64c0bb45f4fd6e8709131f2f",
        28126516,
    ),
    "cp311-linux-amd64": Wheel(
        f"{FILES}77/43/96b35170bf2e64e00a41748c6400ff73232dc0fc62ded283679fb07c7fe0/"
        "av-17.1.0-cp311-abi3-manylinux_2_28_x86_64.whl",
        "f9a65d1f48b818323fb411e80358f89d77dec340b01d27c6b2dfbb9cbf4b779f",
        35370183,
    ),
    "cp311-linux-arm64": Wheel(
        f"{FILES}ad/13/64f6c466471cea225b8b2f4cdc51a571f8a286984b55a08d169b932fda5d/"
        "av-17.1.0-cp311-abi3-manylinux_2_28_aarch64.whl",
        "6a20658ec7d96a70e14b1196eff00b7cdd8831ac3b99868e16b8ba8b24090847",
        33224427,
    ),
    "cp311-mac-amd64": Wheel(
        f"{FILES}ec/87/8036b5c781bc3639ea04ef42d4e26da253bd4bd4311d8705b6a1c8824047/"
        "av-17.1.0-cp311-abi3-macosx_11_0_x86_64.whl",
        "ad7b4aa011093324b7118245f50ac6db244cfe9900d4072508a5245a2b0d3f41",
        22460847,
    ),
    "cp311-mac-arm64": Wheel(
        f"{FILES}6d/af/dfdf6fc7b17814b50d0aa9e7a7e37b87be91be3890f44b0d525433cd1fd1/"
        "av-17.1.0-cp311-abi3-macosx_14_0_arm64.whl",
        "43ebbe977f19a7f2d2bd1a4e119675a0b15e05852cf7309846b6ab922ba7ffe9",
        18159115,
    ),
    "cp311-win-amd64": Wheel(
        f"{FILES}6b/f2/53a7cd34adb6a971d7e6d99663e74db286966c9db8afdca17472fdf0f98e/"
        "av-17.1.0-cp311-abi3-win_amd64.whl",
        "5df5c1172ef1cf65a1529d612f7da7798ce2cf82c1ff7212466b538a6cc7214c",
        28036393,
    ),
    "cp311-win-arm64": Wheel(
        f"{FILES}66/47/cd9ae0edf2206351c1251bb94b5ec58728e42c5f6ee16c03c412f3a1bb3e/"
        "av-17.1.0-cp311-abi3-win_arm64.whl",
        "ee98534242a74da847af78624779ac5a3177dc7c69f956a4da9e6f0fdb37d7f6",
        21174601,
    ),
    "cp314t-linux-amd64": Wheel(
        f"{FILES}fb/32/7312854868b318b9d1b1dcbd1bddb460aaaeac7d57f816e11efec3bef5b1/"
        "av-17.1.0-cp314-cp314t-manylinux_2_28_x86_64.whl",
        "efe9b1397300b67b644ad220c89df4892a76f2debe70f16bae1749fa20526e63",
        38479390,
    ),
    "cp314t-linux-arm64": Wheel(
        f"{FILES}a2/23/391dcfa75c1ae1977efca44b753a11b929399b558826670c16a8808dd0e3/"
        "av-17.1.0-cp314-cp314t-manylinux_2_28_aarch64.whl",
        "f997e3351bdf51127c07a74e21741a2996e9230cbeb2d81c14acde761b116c9c",
        36582649,
    ),
    "cp314t-mac-amd64": Wheel(
        f"{FILES}36/90/b5668cddb3c401fcf22553bc495d5b0c6d8a01d118624b26f0db1d0b8653/"
        "av-17.1.0-cp314-cp314t-macosx_11_0_x86_64.whl",
        "5327807c1219293803ef0c5d1578ff3ae1cf638c09e5998962026e1a554ec240",
        22699499,
    ),
    "cp314t-mac-arm64": Wheel(
        f"{FILES}e0/7e/7be6bfddb823d045ff9fd5d4deb922ee3847605e162c3882e6c45b4c35ff/"
        "av-17.1.0-cp314-cp314t-macosx_14_0_arm64.whl",
        "6c9b71fe5c0c5a8d303b1588d4d8ce9397d6b023f467cfef95000ba1f75507fa",
        18366696,
    ),
    "cp314t-win-amd64": Wheel(
        f"{FILES}a1/25/9d42da561b7b8f7dabdfaebba07b52977bee58c5c7e4285ac991abcfaa72/"
        "av-17.1.0-cp314-cp314t-win_amd64.whl",
        "ec630be6321b04e317862f6082e84812bbd801e55a3c2298312e3fc8a0a4af4f",
        28355673,
    ),
    "cp314t-win-arm64": Wheel(
        f"{FILES}a8/41/562a61d5a61fba3ffb273a115e249f1d8471b9515c59fcc38b4b9deda238/"
        "av-17.1.0-cp314-cp314t-win_arm64.whl",
        "b41647e42884bf543b8e8d0a1dabd4d1b006c99183eb1a2d7afc5b01f73eeff4",
        21324700,
    ),
}
