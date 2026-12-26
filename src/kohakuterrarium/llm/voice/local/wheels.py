"""The files of transcribe.cpp by system; written by ``scripts/voice_wheels.py``."""

from kohakuterrarium.utils.fetching.wheels import FILES, Wheel

VERSION = "0.6.0"
PYTHON = Wheel(
    f"{FILES}a0/92/2350316ca99dde116d9e596161ad06df46899e982db027a5da379b22cb34/"
    "transcribe_cpp-0.6.0-py3-none-any.whl",
    "332a5bd73a62b6d63d6b2f06e4b52d9b3c2322de3674ba34609e75947cfae6b1",
    53215,
)
NATIVE = {
    "linux-amd64": Wheel(
        f"{FILES}dd/91/ef1aaf3a0c59aab00cee9c0c7fc86491684b0d2a8f290a9a9fb9b34eed43/"
        "transcribe_cpp_native-0.6.0-py3-none-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl",
        "3e3bad2ba39de3ba6ebd3e9bee2a7a8bc50cf90e016394ba5be4d9703af90fbb",
        22884839,
    ),
    "linux-arm64": Wheel(
        f"{FILES}17/b6/905482118cf5a6ea1a26fd59ef6aa3aa80f12b9d0e30ca9e08ab2aa04557/"
        "transcribe_cpp_native-0.6.0-py3-none-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl",
        "31e6657b3d9f10c2feb9a2b5988f08dda54ffd6c055c583bce774ab9ebc5f789",
        18510152,
    ),
    "mac-amd64": Wheel(
        f"{FILES}f1/e8/33404c69d30d24dc1284877f4259b72ca0e363e69f8d13db37a965548aed/"
        "transcribe_cpp_native-0.6.0-py3-none-macosx_11_0_x86_64.whl",
        "be75e6640b4cde75d05aec55c8498f64bfab6d945c45cc5fde8946afe40b9d51",
        1925999,
    ),
    "mac-arm64": Wheel(
        f"{FILES}83/61/045b4540cae41707f09c71b584cf2dfcca9662b874f48fe8ce8a082fba6d/"
        "transcribe_cpp_native-0.6.0-py3-none-macosx_11_0_arm64.whl",
        "cd55e62b8f164acb44d2a097c1b45ae919d37d819f2b6d86150b08bef44595f8",
        2838179,
    ),
    "win-amd64": Wheel(
        f"{FILES}c1/f5/ec28c26e2b922bf108620beff7526b222820f6ed9608ab3216de38f7cb8f/"
        "transcribe_cpp_native-0.6.0-py3-none-win_amd64.whl",
        "962831b15077339d2b2fbf3a70d8ade163e67941577f5ffbee3797e5a7d20d4f",
        18283895,
    ),
}
