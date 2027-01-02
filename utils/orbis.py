from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from network.ftp_functions import FTPps
    from network.socket_functions import SocketPS

import re
import aiofiles
import aiofiles.os
import os
import struct
import shutil
from collections.abc import Iterator, Iterable
from enum import Enum
from dataclasses import dataclass
from functools import partial
from itertools import batched
from Crypto.Cipher import AES

from data.crypto.helpers import extra_reregion_pre, extra_reregion_pre_needs_folder, extra_reregion_post
from utils.constants import (
    MOUNT_LOCATION, MANDATORY_SCE_SYS_CONTENTS, SCE_SYS_NAME,
    MAX_FILENAME_LEN, MAX_PATH_LEN, RANDOMSTRING_LENGTH, PS_UPLOADDIR,
    SAVESIZE_MB_MIN, SAVESIZE_MB_MAX, CECIE_PS5
)
from utils.extras import completed_print, randify_path
from utils.exceptions import OrbisError
from utils.conversions import bytes_to_saveblocks, mb_to_bytes, mb_to_saveblocks, saveblocks_to_bytes, round_half_up
from utils.orbis_sfo import SFOContext

SAVEDIR_RE = re.compile(r"^[a-zA-Z0-9\-_.\@]+$")
TITLE_ID_RE = re.compile(r"^CUSA\d{5}$")
TITLE_ID_PS5_RE = re.compile(r"^PPSA\d{5}$")
ACCID_RE = re.compile(r"^[0-9a-fA-F]+$")

type Save = tuple[str, str] | tuple[str]
SAVE_MAX_FILES_SINGLE = 2

@dataclass
class SaveBatch:
    fInstance: FTPps
    sInstance: SocketPS
    user_id: str
    entry: list[Save]
    mount_paths: list[str]
    new_download_encrypted_path: str

    async def construct(self) -> None:
        dname = os.path.dirname(self.entry[0][0])
        self.rand_str = os.path.basename(dname)
        self.fInstance.upload_encrypted_path = dname
        self.fInstance.download_encrypted_path = os.path.join(self.new_download_encrypted_path, self.rand_str)

        if not await aiofiles.os.path.exists(self.fInstance.download_encrypted_path) and self.new_download_encrypted_path:
            await aiofiles.os.mkdir(self.fInstance.download_encrypted_path)

        self.mount_location = MOUNT_LOCATION + "/" + self.rand_str
        self.mount_paths.append(self.mount_location)
        self.location_to_scesys = self.mount_location + f"/{SCE_SYS_NAME}"

        self.entry = [
            tuple(map(os.path.basename, save)) for save in self.entry
        ]
        self.savecount = len(self.entry)
        self.printed = completed_print(self.entry)
        self.uploaded_files: list[str] = []

    def __iter__(self) -> Iterator[Save]:
        return iter(self.entry)

    def __len__(self) -> int:
        return len(self.entry)

@dataclass
class SaveFile:
    class ElementChoice(Enum):
        SFO = 0
        KEYSTONE = 1

    save: Save
    batch: SaveBatch
    reregion_check: bool = False
    validity_check: bool = True

    async def construct(self) -> None:
        self.savename = save_get_name(self.save)
        randify = partial(randify_path, self.batch.rand_str)
        self.save_randstr: Save = tuple(map(randify, self.save))
        self.batch.uploaded_files.extend(self.save_randstr)
        self.savename_randstr = save_get_name(self.save_randstr)
        self.title_id = None
        self.sfo_ctx = None
        self.downloaded_sys_elements = set()

        for src, dst in zip(self.save, self.save_randstr):
            src = os.path.join(self.batch.fInstance.upload_encrypted_path, src)
            dst = os.path.join(self.batch.fInstance.upload_encrypted_path, dst)
            await aiofiles.os.rename(src, dst)

    async def dump(self) -> None:
        await self.batch.fInstance.uploadencrypted_bulk(self.save_randstr)
        await self.batch.fInstance.make1(self.batch.mount_location)
        await self.batch.sInstance.socket_dump(self.batch.mount_location, self.savename_randstr)
        if self.validity_check:
            sys_files = await self.batch.fInstance.list_files(self.batch.location_to_scesys, recursive=False)
            sys_files_validator(sys_files)

    async def resign(self) -> None:
        if not self.ElementChoice.SFO in self.downloaded_sys_elements:
            await self.batch.fInstance.download_sfo(self.batch.location_to_scesys)
        if self.sfo_ctx is None:
            self.sfo_ctx = await sfo_ctx_create(self.batch.fInstance.sfo_file_path)
        if self.title_id is None:
            self.title_id = obtainCUSA(self.sfo_ctx)
        format = sfo_ctx_get_format(self.sfo_ctx)
        resign(self.sfo_ctx, self.batch.user_id)
        if self.reregion_check:
            if self.ElementChoice.KEYSTONE in self.downloaded_sys_elements:
                await self.batch.fInstance.upload_keystone(self.batch.location_to_scesys)
            await self.__reregion()
        await sfo_ctx_write(self.sfo_ctx, self.batch.fInstance.sfo_file_path)
        await self.batch.fInstance.upload_sfo(self.batch.location_to_scesys)
        await self.batch.sInstance.socket_update(self.batch.mount_location, self.savename_randstr)
        savepath = await self.batch.fInstance.dlencrypted_bulk(self.batch.user_id, self.save_randstr, self.title_id)
        if self.reregion_check:
            sp = await extra_reregion_post(savepath, self.title_id, sfo_format_has_bin(format))
            if sp:
                savepath = sp
        if sfo_format_get_console(format) == "PS4":
            await fix_pfs_auth_code_info(savepath)

    async def download_sys_elements(self, elements: list[ElementChoice]) -> None:
        for element in elements:
            match element:
                case self.ElementChoice.SFO:
                    await self.batch.fInstance.download_sfo(self.batch.location_to_scesys)
                    self.sfo_ctx = await sfo_ctx_create(self.batch.fInstance.sfo_file_path)
                    self.title_id = obtainCUSA(self.sfo_ctx)
                    self.downloaded_sys_elements.add(self.ElementChoice.SFO)
                case self.ElementChoice.KEYSTONE:
                    await self.batch.fInstance.retrieve_keystone(self.batch.location_to_scesys)
                    self.downloaded_sys_elements.add(self.ElementChoice.KEYSTONE)

    async def __reregion(self) -> None:
        dec_path = ""
        if extra_reregion_pre_needs_folder(self.title_id):
            dec_path = self.batch.fInstance.download_decrypted_path
            await self.batch.fInstance.download_folder(self.batch.mount_location, dec_path, True)
        await reregion_write(self.sfo_ctx, self.title_id, dec_path)
        if dec_path:
            await self.batch.fInstance.upload_folder(self.batch.mount_location, dec_path)
            shutil.rmtree(dec_path)
            await aiofiles.os.mkdir(dec_path)

def save_get_name(save: Save) -> str:
    return save[0]

def save_has_bin(save: Save) -> bool:
    return len(save) == 2

def save_get_console_name(save: Save):
    if len(save) == 2:
        return "PS4"
    else:
        return "PS5"

def save_change_dirname(save: Save, dirname: str) -> Save:
    f = lambda s: os.path.join(dirname, os.path.basename(s))
    return tuple(map(f, save))

def save_change_dirname_many(saves: Iterable[Save], dirname: str) -> list[Save]:
    f = lambda s: os.path.join(dirname, os.path.basename(s))
    return [tuple(map(f, save)) for save in saves]

def save_flatten(saves: Iterable[Save]) -> list[str]:
    x = []
    for s in saves:
        x.extend(s)
    return x

async def save_get_from_path(p: str | list[str]) -> list[Save]:
    PFS_MAGIC = 0x01332A0B

    out = []
    if isinstance(p, str):
        if await aiofiles.os.path.isdir(p):
            ss = map(lambda f: os.path.join(p, f), await aiofiles.os.listdir(p))
        elif await aiofiles.os.path.isfile(p):
            ss = [p]
        else:
            ss = []
    else:
        ss = p
    for sp in ss:
        if not await aiofiles.os.path.isfile(sp):
            continue
        size = await aiofiles.os.path.getsize(sp)
        if size < 1440:
            continue
        async with aiofiles.open(sp, "rb") as pfs:
            ver = struct.unpack("<Q", await pfs.read(8))[0]
            magic = struct.unpack("<Q", await pfs.read(8))[0]
        if magic != PFS_MAGIC:
            continue

        needs_bin = ver == 1
        if needs_bin:
            sp_sk = sp + ".bin"
            if not await aiofiles.os.path.isfile(sp_sk):
                continue
            save = (sp, sp_sk)
        else:
            save = (sp,)

        await validate_save(save)
        out.append(save)
    return out

def keyset_str(keyset: str) -> str:
    # cecie pkg
    keyset = keyset.split(" ")
    if len(keyset) == 1:
        return "sealedkey=1 (PS4)"

    # cecie payload
    names = ("PS4", "PS5")
    keyset = batched(keyset, 2, strict=True)
    s = ""
    for i, (sk, sd) in enumerate(keyset):
        name = names[i]
        if s:
            s += ", "
        s += f"sealedkey={sk},savedata={sd} ({name})"
    return s

def keyset_to_max_fw(keyset: str) -> str:
    # cecie pkg
    fws = (
        "1.00",
        "4.50",
        "4.70",
        "5.00",
        "5.50",
        "6.00",
        "6.50",
        "7.00",
        "7.50",
        "8.00",
    )
    keyset = keyset.split(" ")
    if len(keyset) == 1:
        keyset = int(keyset[0])
        if not (1 <= keyset <= len(fws)):
            return "?"
        if keyset == len(fws):
            max_fw = "Any"
        else:
            max_fw = fws[keyset]
        return f"{max_fw} (PS4)"

    # cecie payload
    m = (
        {
            (1, 1): (2, 1),
            (2, 1): (3, 2),
            (3, 2): (4, 3),
            (4, 3): (5, 4),
            (5, 4): (6, 5),
            (6, 5): (7, 6),
            (7, 6): (8, 7),
            (8, 7): (9, 8),
            (9, 8): (10, 9),
            (10, 9): (-1, -1)
        },
        {
            (1, 1): (-1, -1)
        }
    )
    fws = (
        {
            "NAME": "PS4",
            (0, 0): "None",
            (1, 1): "1.00",
            (2, 1): "4.50",
            (3, 2): "4.70",
            (4, 3): "5.00",
            (5, 4): "5.50",
            (6, 5): "6.00",
            (7, 6): "6.50",
            (8, 7): "7.00",
            (9, 8): "7.50",
            (10, 9): "8.00"
        },
        {
            "NAME": "PS5",
            (0, 0): "None",
            (1, 1): "1.00"
        }
    )

    keyset = batched(keyset, 2, strict=True)
    s = ""
    for i, (sk, sd) in enumerate(keyset):
        name = fws[i]["NAME"]
        sk = int(sk)
        sd = int(sd)

        ks = (sk, sd)
        fw = fws[i].get(ks, "?")
        if fw not in ("?", "None"):
            next_ks = m[i][ks]
            if next_ks == (-1, -1):
                fw = "Any"
            else:
                fw = fws[i][next_ks]
        if s:
            s += ", "
        s += f"{fw} {name}"
    return s

def checkid(accid: str) -> bool:
    if accid.lower().startswith("0x"):
        accid = accid[2:]
    return len(accid) == 16 and bool(ACCID_RE.fullmatch(accid))

def handle_accid(user_id: str) -> str:
    user_id = hex(int(user_id)) # convert decimal to hex
    user_id = user_id[2:] # remove 0x
    user_id = user_id.zfill(16) # pad to 16 length with zeros

    return user_id

async def sfo_ctx_create(sfo_path: str) -> SFOContext:
    async with aiofiles.open(sfo_path, "rb") as sfo:
        sfo_data = bytearray(await sfo.read())
    ctx = SFOContext()
    ctx.read(sfo_data)
    return ctx

async def sfo_ctx_write(ctx: SFOContext, sfo_path: str) -> None:
    sfo_data = ctx.write()
    async with aiofiles.open(sfo_path, "wb") as sfo:
        await sfo.write(sfo_data)

def sfo_ctx_patch_parameters(ctx: SFOContext, **patches: int | str) -> None:
    # ignore parameters with no value
    filtered_patches = {key: value for key, value in patches.items() if value}

    for key in filtered_patches:
        ctx.patch_parameter(key, filtered_patches[key])

def sfo_ctx_get_format(ctx: SFOContext) -> str:
    format = ctx.get_param_value("FORMAT")
    if format not in ("obs", "ppr"):
        raise OrbisError("Invalid sfo parameter: FORMAT!")
    if not {
        "obs": True,
        "ppr": CECIE_PS5
    }[format]:
        raise OrbisError("Unsupported save format (PS5 saves are not supported)!")
    return format

def sfo_ctx_get_system_blocks(ctx: SFOContext, format: str) -> int:
    if format == "ppr":
        s = ctx.get_param_value("SYSTEM_BLOCKS")
    else:
        s = 0
    return s

def sfo_ctx_patch_blocks(ctx: SFOContext, format: str, savedata_blocks: int, system_blocks: int) -> None:
    ctx.patch_parameter("SAVEDATA_BLOCKS", savedata_blocks)
    if format == "ppr":
        ctx.patch_parameter("SYSTEM_BLOCKS", system_blocks)

def sfo_format_has_bin(format: str) -> bool:
    return format == "obs"

def sfo_format_get_console(format: str) -> str:
    c = {
        "obs": "PS4",
        "ppr": "PS5"
    }.get(format)
    assert c is not None
    return c

def obtainCUSA(ctx: SFOContext) -> str:
    """Obtains TITLE_ID from sfo file."""

    title_id = ctx.get_param_value("TITLE_ID")
    if not check_titleid(title_id):
        raise OrbisError("Invalid title id!")

    return title_id

def check_titleid(title_id: str) -> bool:
    return any(x.fullmatch(title_id) for x in [TITLE_ID_RE, TITLE_ID_PS5_RE])

def resign(ctx: SFOContext, account_id: str) -> None:
    """Traditional resigning."""
    ctx.patch_parameter("ACCOUNT_ID", account_id)

async def reregion_write(ctx: SFOContext, title_id: str, dec_files_folder: str) -> None:
    """Writes the new title id in the sfo file, changes the SAVEDATA_DIRECTORY for the games needed."""

    ctx.patch_parameter("TITLE_ID", title_id)

    p = ctx.get_PARAMS()
    title_id_bytes = title_id.encode("ascii")
    p.title_id_1 = title_id_bytes.ljust(len(p.title_id_1), b"\x00")
    p.title_id_2 = title_id_bytes.ljust(len(p.title_id_2), b"\x00")
    ctx.patch_parameter("PARAMS", bytes(p).hex())

    savepairname = ctx.get_param_value("SAVEDATA_DIRECTORY")
    new_name = await extra_reregion_pre(dec_files_folder, title_id, savepairname)
    if new_name:
        ctx.patch_parameter("SAVEDATA_DIRECTORY", new_name)

def is_valid_savedirname(savename: str) -> bool:
    return bool(SAVEDIR_RE.fullmatch(savename))

def validate_savedirname(savename: str) -> None:
    if not bool(SAVEDIR_RE.fullmatch(savename)):
        raise OrbisError("Invalid savename!")

def get_savedirname_filename_len(savename: str) -> int:
    filename = f"{savename}_{'X' * RANDOMSTRING_LENGTH}"
    try:
        filename = filename.encode()
    except UnicodeEncodeError:
        raise OrbisError("Savename must be valid UTF-8!")
    return len(filename)

def get_savedirname_path_len(savename: str) -> int:
    filename = f"{savename}_{'X' * RANDOMSTRING_LENGTH}"
    path = PS_UPLOADDIR + "/" + filename + "/"
    try:
        path = path.encode()
    except UnicodeEncodeError:
        raise OrbisError("Savename must be valid UTF-8!")
    return len(path)

def get_filename_len(filename: str) -> int:
    try:
        filename = filename.encode()
    except UnicodeEncodeError:
        raise OrbisError("Filename must be valid UTF-8.")
    return len(filename)

def get_path_len(rel_path: str) -> int:
    path = MOUNT_LOCATION + f"/{'X' * RANDOMSTRING_LENGTH}/" + rel_path + "/"
    try:
        path = path.encode()
    except UnicodeEncodeError:
        raise OrbisError("Path must be valid UTF-8!")
    return len(path)

def validate_savedirname_path(savename: str) -> None:
    filename_bin_len = get_savedirname_filename_len(savename)
    path_len = get_savedirname_path_len(savename)

    if filename_bin_len > MAX_FILENAME_LEN:
        raise OrbisError(f"The length of the savename will exceed {MAX_FILENAME_LEN}!")
    if path_len > MAX_PATH_LEN:
        raise OrbisError(f"The length of the path the save creates will exceed {MAX_PATH_LEN}!")

async def validate_save(save: Save) -> None:
    has_bin = len(save) == 2
    if has_bin:
        img, sk = save
    else:
        img, = save

    ver = await validate_pfs(img)
    # only ver 1 saves should have a corresponding bin file
    if ver == 1 and not has_bin:
        raise OrbisError(f"Save \"{os.path.basename(img)}\" is missing its corresponding bin file!")
    elif ver > 1 and has_bin:
        raise OrbisError(f"Save \"{os.path.basename(img)}\" does not need a corresponding bin file!")

    if has_bin:
        await validate_sealedkey(sk)

async def validate_pfs(pfs_path: str) -> int:
    name = os.path.basename(pfs_path)
    async with aiofiles.open(pfs_path, "rb") as pfs:
        version = struct.unpack("<Q", await pfs.read(8))[0]
        magic = struct.unpack("<Q", await pfs.read(8))[0]

        await pfs.seek(0x20)
        block_size = struct.unpack("<I", await pfs.read(4))[0]

    if magic != 0x01332A0B:
        raise OrbisError(f"Save \"{name}\" is invalid!")

    VER_BS_MAP = {
        1: 0x8_000,
        2: 0x10_000
    }
    VER_SUPPORTED_MAP = {
        1: True,
        2: CECIE_PS5
    }
    if (bs := VER_BS_MAP.get(version)) is None:
        raise OrbisError(f"Save \"{name}\" has an invalid version!")
    else:
        if block_size != bs:
            raise OrbisError(f"Save \"{name}\" has an unsupported block size!")
    if not VER_SUPPORTED_MAP[version]:
        raise OrbisError(f"Save \"{name}\" is unsupported (PS5 saves are not supported)!")

    return version

async def validate_sealedkey(key: str | bytes | bytearray) -> None:
    """Size is validated beforehand."""

    if isinstance(key, str):
        err = f"Invalid sealed key: \"{os.path.basename(key)}\"!"
        async with aiofiles.open(key, "rb") as sk:
            key = await sk.read()
    else:
        err = "Invalid sealed key!"

    MAGIC = b"pfsSKKey"
    if key[:len(MAGIC)] != MAGIC:
        raise OrbisError(err)

def sys_files_validator(sys_files: list[str]) -> None:
    n = len(sys_files)
    n_mandatory = len(MANDATORY_SCE_SYS_CONTENTS)
    if n < n_mandatory:
        raise OrbisError("Not enough sce_sys files!")

    n = 0
    for file in sys_files:
        if n == n_mandatory:
            break

        sys_file_name = os.path.basename(file)
        if sys_file_name in MANDATORY_SCE_SYS_CONTENTS:
            n += 1
    if n != n_mandatory:
        raise OrbisError("All mandatory sce_sys files are not present!")

async def fix_pfs_auth_code_info(path: str) -> None:
    # we may assume that the savefile is valid (it has been processed by the console)
    HDR_HASH_OFF            = 0x380
    HDR_HASH_SIZE           = 0x20

    AUTH_CODE_OFF           = 0x7F90
    AUTH_CODE_HDR_HASH2_OFF = AUTH_CODE_OFF + 0x40
    AUTH_CODE_SIZE          = 0x70

    AUTH_CODE_MAGIC = bytes([
        0x79, 0x2B, 0x1A, 0xC1, 0xBB, 0x9B, 0x9A, 0x45
    ])
    KEY = bytes([
        0x2B, 0xCF, 0x69, 0x8E, 0x79, 0xCF, 0xDD, 0xFA,
        0xC2, 0x4D, 0x4C, 0x25, 0xBF, 0x35, 0x1E, 0x62
    ])

    async with aiofiles.open(path, "r+b") as pfs:
        await pfs.seek(AUTH_CODE_OFF)
        magic = await pfs.read(len(AUTH_CODE_MAGIC))
        if magic != AUTH_CODE_MAGIC:
            return

        await pfs.seek(HDR_HASH_OFF)
        hash = await pfs.read(HDR_HASH_SIZE)

        # we can start in the middle of the ciphertext
        await pfs.seek(AUTH_CODE_HDR_HASH2_OFF - 16)
        chunk = await pfs.read(16 + AUTH_CODE_SIZE - (AUTH_CODE_HDR_HASH2_OFF - AUTH_CODE_OFF))
        iv = chunk[:16]
        chunk = bytearray(chunk[16:])

        AES.new(KEY, AES.MODE_CBC, iv).decrypt(chunk, chunk)
        # fix pfs_hdr_hash2
        chunk[:HDR_HASH_SIZE] = hash
        # make sure copy_ctr is nonzero
        if chunk[HDR_HASH_SIZE:HDR_HASH_SIZE + 8] == bytes(8):
            chunk[HDR_HASH_SIZE:HDR_HASH_SIZE + 8] = b"\x01\x00\x00\x00\x00\x00\x00\x00"
        AES.new(KEY, AES.MODE_CBC, iv).encrypt(chunk, chunk)

        await pfs.seek(AUTH_CODE_HDR_HASH2_OFF)
        await pfs.write(chunk)

def get_min_saveblocks(format: str) -> int:
    return mb_to_saveblocks(SAVESIZE_MB_MIN, format)
def get_max_saveblocks(format: str) -> int:
    return mb_to_saveblocks(SAVESIZE_MB_MAX, format)

def compute_saveblocks(total_folder_size: int, entry_count: int, format: str) -> int:
    n = total_folder_size
    m = entry_count

    n = max(n, saveblocks_to_bytes(get_min_saveblocks(format), format))

    n = round_half_up(n * 1.1) + mb_to_bytes(2)
    block = saveblocks_to_bytes(1, format)
    r = block - n % block
    if r != block:
        n += r

    return bytes_to_saveblocks(n, format) + m

def compute_total_blocks(format: str, savedata_blocks: int, system_blocks: int, override: bool = False) -> int:
    b = savedata_blocks
    if format == "ppr" and system_blocks != 0:
        if override:
            x = system_blocks
        else:
            x = savedata_blocks
        b += x
    return b

def compute_system_blocks(total_blocks: int, savedata_blocks: int) -> int:
    return total_blocks - savedata_blocks

