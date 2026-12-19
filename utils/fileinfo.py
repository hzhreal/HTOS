import os
from collections import defaultdict
from collections.abc import Hashable, Iterable, Callable
from dataclasses import dataclass
from typing import Any

from utils.constants import MAX_FILENAME_LEN, MAX_PATH_LEN, SEALED_KEY_ENC_SIZE, SCE_SYS_CONTENTS, SYS_FILE_MAX
from utils.orbis import get_savedirname_filename_len, get_savedirname_path_len, get_filename_len, get_path_len
from utils.conversions import bytes_to_mb
from utils.exceptions import FileError

@dataclass
class FileInfo:
    dirname: str
    dir_id: Hashable
    basename: str
    size: int
    file_id: Any

# (dirname, dir_id)
type DirKey = tuple[str, Hashable]

def fileinfo_process(
    fileinfo: Iterable[FileInfo],
    max_savegame_size: int,
    max_total_size: int,
    save_pair: bool,
    sys_files: bool,
    ignore_total_size_checks: bool = False,
) -> list[tuple[Any, Any] | tuple[Any]]:
    total_size = 0

    fi_dict: defaultdict[DirKey, list[FileInfo]] = defaultdict(list)
    fi_key_dict: defaultdict[str, set[Hashable]] = defaultdict(set)
    for fi in fileinfo:
        k = (fi.dirname, fi.dir_id)
        fi_key_dict[fi.dirname].add(fi.dir_id)
        fi_dict[k].append(fi)
        if not ignore_total_size_checks:
            total_size += fi.size

    if total_size > max_total_size:
        raise FileError(f"Total size cannot exceed {bytes_to_mb(max_total_size)} MB!")

    case: Callable[[str], str]
    # assume the normal orbis filesystem is case sensitive
    # this should be a case sensitive check
    # that works on both case sensitive and case insensitive filesystems
    # that is because of batch logic (new batch is made if dupe exists on filesystem)
    if save_pair:
        case = lambda path: path
    # assume files inside save containers are case insensitive by default (which is the scope of this branch)
    # this should be a case insensitive check
    # that works on both case sensitive and case insensitive filesystems
    else:
        case = lambda path: path.lower()

    dirnames: set[str] = set()
    for dirname, s in fi_key_dict.items():
        # if there are multiple dir_ids for 1 dirname (case sensitive)
        # for example if you create two google drive folders with the exact same name
        if len(s) > 1:
            raise FileError("Duplicate directories found!")

        # when we download full paths it is usually to put inside save containers
        # which we assume are case insensitive (can technically be toggled)
        dn = case(dirname)
        if dn in dirnames:
            raise FileError("Duplicate dirname found!")
        dirnames.add(dn)

        # check the files in the folder for duplicates
        dir_id, = s
        k = (dirname, dir_id)
        seen = set()
        for f in fi_dict[k]:
            name = case(f.basename)
            if name in seen:
                raise FileError("Duplicate file found!")
            seen.add(name)

    # process files
    out: list[tuple[Any, Any] | tuple[Any]] = []
    for dir_entry in fi_dict.values():
        if save_pair:
            has_paired: set[str] = set()
        for fi in dir_entry:
            filepath = os.path.join(fi.dirname, fi.basename)
            if save_pair:
                is_paired = fi.basename in has_paired
                is_unpaired = not is_paired
                if is_unpaired and fi.size == SEALED_KEY_ENC_SIZE:
                    filename, ext = os.path.splitext(fi.basename)
                    if ext != ".bin":
                        raise FileError("Sealed key files must end with .bin!")
                    img = next((fi_ for fi_ in dir_entry if fi_.basename == filename), None)
                    if img is None:
                        raise FileError("A .bin file has no corresponding save!")
                    has_paired.add(img.basename)

                    x = (img.file_id, fi.file_id)
                elif is_unpaired:
                    filename_bin = fi.basename + ".bin"
                    sk = next((fi_ for fi_ in dir_entry if fi_.basename == filename_bin), None)
                    if sk is not None:
                        if sk.size != SEALED_KEY_ENC_SIZE:
                            raise FileError("Invalid .bin file uploaded!")
                        has_paired.add(sk.basename)

                        x = (fi.file_id, sk.file_id)
                    else:
                        x = (fi.file_id,)

                filename_len = get_savedirname_filename_len(fi.basename)
                path_len = get_savedirname_path_len(fi.basename)

            else:
                filename_len = get_filename_len(fi.basename)
                path_len = get_path_len(filepath)
                x = (fi.file_id,)

            if filename_len > MAX_FILENAME_LEN:
                raise FileError(f"The length of a file name exceeds {MAX_FILENAME_LEN}!")
            if path_len > MAX_PATH_LEN:
                raise FileError(f"The length of a path is exceeding {MAX_PATH_LEN}!")
            if sys_files and (filepath not in SCE_SYS_CONTENTS or fi.size > SYS_FILE_MAX):
                raise FileError("Invalid sce_sys file uploaded!")
            if fi.size > max_savegame_size:
                raise FileError(f"The size of a file exceeds {bytes_to_mb(max_savegame_size)} MB!")

            if save_pair and is_paired:
                continue
            out.append(x)
    return out

