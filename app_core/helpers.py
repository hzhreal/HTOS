import os
import shutil
from aiofiles.os import mkdir, makedirs, listdir
from aiofiles.ospath import exists, isfile, isdir, getsize

from utils.orbis import Save, save_get_from_path, save_change_dirname
from utils.constants import RANDOMSTRING_LENGTH
from utils.extras import generate_random_string

async def get_files_nonrecursive(folder_path: str) -> list[str]:
    files = []
    for basename in await listdir(folder_path):
        full_path = os.path.join(folder_path, basename)
        if await isfile(full_path):
            files.append(full_path)
    return files

async def get_files_recursive(folder: str, files: list[str] | None = None) -> list[str]:
    if files is None:
        files = []

    filelist = await listdir(folder)

    for entry in filelist:
        entry_path = os.path.join(folder, entry)

        if await isfile(entry_path):
            files.append(entry_path)
        elif await isdir(entry_path):
            await get_files_recursive(entry_path, files)
    return files

async def get_files(folder: str, recursivity: bool) -> list[str]:
    if recursivity:
        files = await get_files_recursive(folder)
    else:
        files = await get_files_nonrecursive(folder)
    return files

async def prepare_save_input_folder(folder_path: str, output_folder_path: str, recursivity: bool) -> list[list[Save]]:
    finished_files = []

    if recursivity:
        files = await get_files_recursive(folder_path)
    else:
        files = await get_files_nonrecursive(folder_path)
    saves = await save_get_from_path(files)

    # no files in output root, only folder for each batch
    cur_output_dir = os.path.join(output_folder_path, os.path.basename(output_folder_path))
    await mkdir(cur_output_dir)

    finished_files_cycle = []
    for save in saves:
        save_dst = save_change_dirname(save, cur_output_dir)
        already_exists = False
        for x in save_dst:
            if not await exists(x):
                continue
            already_exists = True
            break
        if already_exists:
            cur_output_dir = os.path.join(output_folder_path, generate_random_string(RANDOMSTRING_LENGTH))
            await mkdir(cur_output_dir)
            finished_files.append(finished_files_cycle)
            finished_files_cycle = []
            save_dst = save_change_dirname(save, cur_output_dir)
        for src, dst in zip(save, save_dst):
            shutil.copyfile(src, dst)
        finished_files_cycle.append(save_dst)
    finished_files.append(finished_files_cycle)
    return finished_files

async def prepare_files_input_folder(folder_path: str, output_folder_path: str, recursivity: bool) -> list[list[str]]:
    finished_files = []

    if recursivity:
        files = await get_files_recursive(folder_path)
    else:
        files = await get_files_nonrecursive(folder_path)

    cur_output_dir = os.path.join(output_folder_path, os.path.basename(output_folder_path))
    await mkdir(cur_output_dir)

    finished_files_cycle = []
    for file in files:
        filename = os.path.basename(file)
        filepath_out = os.path.join(cur_output_dir, filename)
        if await exists(filepath_out):
            cur_output_dir = os.path.join(output_folder_path, generate_random_string(RANDOMSTRING_LENGTH))
            await mkdir(cur_output_dir)
            filepath_out = os.path.join(cur_output_dir, filename)
            finished_files.append(finished_files_cycle)
            finished_files_cycle = []

        shutil.copyfile(file, filepath_out)
        finished_files_cycle.append(filepath_out)
    finished_files.append(finished_files_cycle)
    return finished_files

async def calculate_foldersize(folder_path: str, recursivity: bool) -> tuple[int, list[str]]:
    if recursivity:
        files = await get_files_recursive(folder_path)
    else:
        files = await get_files_nonrecursive(folder_path)

    size = 0
    for f in files:
        size += await getsize(f)
    return size, files

async def copy_files_dir(src_files: list[str], src_dir: str, dst_dir: str) -> None:
    for f in src_files:
        rel = os.path.relpath(f, src_dir)
        rel_dir = os.path.dirname(os.path.join(dst_dir, rel))
        if not await exists(rel_dir):
            await makedirs(rel_dir, exist_ok=True)
        dst = os.path.join(dst_dir, rel)
        shutil.copyfile(f, dst)

async def prepare_single_save_folder(save: Save, output_folder_path: str) -> Save:
    output_dir = os.path.join(output_folder_path, os.path.basename(output_folder_path))
    await mkdir(output_dir)

    save_dst = save_change_dirname(save, output_dir)
    for src, dst in zip(save, save_dst):
        shutil.copyfile(src, dst)
    return save_dst

def int_validation(s: str | int, min_: int | None, max_: int | None) -> bool:
    if type(s) == str and s.lower().startswith("0x"):
        s = s[2:]
        try:
            n = int(s, 16)
        except ValueError:
            return False
    else:
        try:
            n = int(s)
        except ValueError:
            return False
    if min_ is None:
        m1 = float("-inf")
    else:
        m1 = min_
    if max_ is None:
        m2 = float("inf")
    else:
        m2 = max_
    assert m1 < m2
    return m1 <= n <= m2

