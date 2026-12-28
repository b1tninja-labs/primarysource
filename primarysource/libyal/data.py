"""The pinned file lists, generated from the GitHub git-tree API (see catalogue.py). Not by hand."""

from __future__ import annotations

# tree -> (repository, commit, date, ((path, size, git blob sha1, copyright notice read in the file header), ...))
DATA: dict[str, tuple[str, str, str, tuple[tuple[str, int, str, str], ...]]] = {
    "libfsntfs": (
        "libyal/libfsntfs",
        "8bb4c488fa8d11b6b5242436afda04ad6fb64b6c",
        "2026-12-18",
        (
            (
                "documentation/New Technologies File System (NTFS).asciidoc",
                136980,
                "926840c828fb32e681526716e8d7d81d5ac14909",
                "Copyright (C) 2009-2025, Joachim Metz",
            ),
        ),
    ),
    "libewf": (
        "libyal/libewf",
        "d186413973e5f868ab2c89ccd025baa027b23e27",
        "2026-12-13",
        (
            (
                "documentation/Expert Witness Compression Format (EWF).asciidoc",
                144417,
                "4c1d605fd7266f86f4025af55de339c0d81e3903",
                "Copyright (C) 2006-2026, Joachim Metz",
            ),
            (
                "documentation/Expert Witness Compression Format 2 (EWF2).asciidoc",
                61761,
                "7c6c3a6575632e540d2e1e5039eb33f57076b65e",
                "Copyright (C) 2012-2019, Joachim Metz",
            ),
        ),
    ),
    "libvhdi": (
        "libyal/libvhdi",
        "5259c2f91f7bd3dcd12c0fbfd85e45c02785d016",
        "2026-12-13",
        (
            (
                "documentation/Virtual Hard Disk (VHD) image format.asciidoc",
                34051,
                "5dea7608827c9d4b7b698aca9c6b8c101fd8d1b5",
                "Copyright (C) 2012-2024, Joachim Metz",
            ),
            (
                "documentation/Virtual Hard Disk version 2 (VHDX) image format.asciidoc",
                36987,
                "75e22dd4c1a541f028435f07bdc0060db80f5253",
                "Copyright (C) 2020-2024, Joachim Metz",
            ),
        ),
    ),
    "libfvde": (
        "libyal/libfvde",
        "2b6b65040640483368689e0c2abec69d5d073a8e",
        "2026-12-11",
        (
            (
                "documentation/FileVault Drive Encryption (FVDE).asciidoc",
                89962,
                "737224bd395669b7c0e789ee61655b09306c8798",
                "Copyright (C) 2011-2022, Omar Choudary and Joachim Metz",
            ),
        ),
    ),
    "libvmdk": (
        "libyal/libvmdk",
        "72e6c0594af91618699fb56f4850300f5080c994",
        "2026-12-17",
        (
            (
                "documentation/VMWare Virtual Disk Format (VMDK).asciidoc",
                53324,
                "2c869ab500d0de03c2ffc5d12bc4e1ef6c4eacbb",
                "Copyright (C) 2009-2022, Joachim Metz",
            ),
        ),
    ),
    "libqcow": (
        "libyal/libqcow",
        "95c95b18bda1ff93e61610e24931b0b93f4f7386",
        "2026-12-13",
        (
            (
                "documentation/QEMU Copy-On-Write file format.asciidoc",
                42937,
                "9ab8a153f6369ee527ab2f9a339cbf584fdbdcb9",
                "Copyright (C) 2010-2026, Joachim Metz",
            ),
        ),
    ),
    "libbde": (
        "libyal/libbde",
        "e43dece172e6bb509d6368e3f9f82f76d7622fd6",
        "2026-12-10",
        (
            (
                "documentation/BitLocker Drive Encryption (BDE) format.asciidoc",
                65603,
                "6582e88f2fb5faf82afdd34e82186a1ea2bee6be",
                "Copyright (C) 2011-2026, Joachim Metz",
            ),
        ),
    ),
    "libmodi": (
        "libyal/libmodi",
        "597e79a9d022cc647a0f55da872b599224a785ec",
        "2026-12-12",
        (
            (
                "documentation/Mac OS disk image types.asciidoc",
                39583,
                "c2337bfaca5743f9153b60390d4a1f0dc740dc03",
                "Copyright (C) 2012-2026, Joachim Metz",
            ),
        ),
    ),
    "libfsapfs": (
        "libyal/libfsapfs",
        "2d80bd04eccf5f605f4341b844d920fa2583dcf8",
        "2026-12-22",
        (
            (
                "documentation/Apple File System (APFS).asciidoc",
                126964,
                "1388403089c92a71c706284d9f914a9e6cb0a2b1",
                "Copyright (C) 2018-2026, Joachim Metz",
            ),
        ),
    ),
    "libfsext": (
        "libyal/libfsext",
        "b459434b7ebac82e48d32b6794e363e35712ebb3",
        "2026-12-18",
        (
            (
                "documentation/Extended File System (EXT).asciidoc",
                77617,
                "c4de15c2dc956199fcc9b633a5942ab5d61b3fc5",
                "Copyright (C) 2010-2024, Joachim Metz",
            ),
        ),
    ),
    "libfsfat": (
        "libyal/libfsfat",
        "2f4e71fba7f9567f984d4bdb65fd7c9c9c3133f2",
        "2026-12-18",
        (
            (
                "documentation/File Allocation Table (FAT) format.asciidoc",
                44750,
                "769afe31e1e28f05376f75a03742aa6e43bb9431",
                "Copyright (C) 2021-2026, Joachim Metz",
            ),
        ),
    ),
    "libluksde": (
        "libyal/libluksde",
        "040077d57c67a66178a13c12ca63b8a4677fefb2",
        "2026-12-11",
        (
            (
                "documentation/Linux Unified Key Setup (LUKS) Disk Encryption format.asciidoc",
                39334,
                "f193f8053f05ea66c6eeb0493887bb3d2bba7335",
                "Copyright (C) 2013-2020, Joachim Metz",
            ),
        ),
    ),
    "libvslvm": (
        "libyal/libvslvm",
        "f75e2cc27e77c4a8d7cf6db357c0513058f6d0bd",
        "2026-12-11",
        (
            (
                "documentation/Logical Volume Manager (LVM) format.asciidoc",
                41926,
                "efc2ab2aaa9759bbed8b8acdd15ad40ec928546f",
                "Copyright (C) 2013-2020, Joachim Metz",
            ),
        ),
    ),
}
