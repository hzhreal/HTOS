import asyncio
import os
import re
import shutil
from pathlib import Path

import aiofiles.os

from network.exceptions import SocketError
from network.ftp_functions import FTPps
from utils.constants import (
    KEYSTONE_SIZE,
    LOCAL_EXECUTOR_ROOT,
    LOCAL_EXECUTOR_TIMEOUT,
    MAX_FILES_MOUNTPOINT,
    PARAM_NAME,
    PS4SAVE_RS,
    PS4SAVE_RS_CWD,
    SCE_SYS_NAME,
    SYS_FILE_MAX,
)

_ACCOUNT_ID_RE = re.compile(r"^[0-9a-fA-F]{16}$")
_TITLE_ID_RE = re.compile(r"^CUSA\d{5}$")


def _remote_path(path: str) -> Path:
    root = Path(LOCAL_EXECUTOR_ROOT).resolve()
    candidate = (root / path.lstrip("/")).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as error:
        raise SocketError("Invalid local executor path.") from error
    return candidate


async def _copy(source: str | Path, destination: str | Path) -> None:
    source = Path(source)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(shutil.copy2, source, destination)


async def _run(*args: str) -> str:
    process = await asyncio.create_subprocess_exec(
        PS4SAVE_RS,
        *args,
        cwd=PS4SAVE_RS_CWD,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(
            process.communicate(), timeout=LOCAL_EXECUTOR_TIMEOUT
        )
    except TimeoutError:
        process.kill()
        await process.wait()
        raise SocketError("Local executor timed out.")
    output = stdout.decode(errors="replace").strip()
    if process.returncode != 0:
        detail = stderr.decode(errors="replace").strip() or output
        raise SocketError(detail or "Local executor failed.")
    return output


def _decrypted_root(base: Path) -> Path:
    candidates = [
        path.parent.parent
        for path in base.rglob(PARAM_NAME)
        if path.parent.name == SCE_SYS_NAME
    ]
    if len(candidates) != 1:
        raise SocketError("Local executor returned an unexpected decrypted layout.")
    return candidates[0]


def _encrypted_pair(base: Path) -> tuple[Path, Path]:
    pairs = []
    for key in base.rglob("*.bin"):
        image = key.with_suffix("")
        if image.is_file():
            pairs.append((image, key))
    if len(pairs) != 1:
        raise SocketError("Local executor returned an unexpected encrypted layout.")
    return pairs[0]


class LocalSocketPS:
    def __init__(self) -> None:
        self._pending_creates = {}

    async def send_tcp_message_with_response(self, *args, **kwargs):
        raise SocketError("Raw socket messages are unavailable with the local executor.")

    async def test_connection(self) -> None:
        Path(LOCAL_EXECUTOR_ROOT).mkdir(parents=True, exist_ok=True)
        await _run("check-config")

    async def socket_dump(self, folder: str, savename: str) -> None:
        from utils.constants import PS_UPLOADDIR

        target = _remote_path(folder)
        if savename in self._pending_creates:
            target.mkdir(parents=True, exist_ok=True)
            (target / SCE_SYS_NAME).mkdir(exist_ok=True)
            return
        image = _remote_path(os.path.join(PS_UPLOADDIR, savename))
        output = target.parent / f".local-decrypt-{target.name}"
        shutil.rmtree(output, ignore_errors=True)
        try:
            await _run("decrypt", str(image), str(output), "--no-second-layer")
            source = _decrypted_root(output)
            target.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(shutil.copytree, source, target, dirs_exist_ok=True)
        finally:
            shutil.rmtree(output, ignore_errors=True)

    async def socket_update(self, folder: str, savename: str) -> None:
        from utils.constants import PS_UPLOADDIR

        source = _remote_path(folder)
        image = _remote_path(os.path.join(PS_UPLOADDIR, savename))
        blocks = self._pending_creates.get(savename)
        if blocks is None:
            if not image.is_file():
                raise SocketError("Encrypted save is missing from the local executor.")
            blocks = image.stat().st_size // 0x8000
        output = source.parent / f".local-encrypt-{source.name}"
        shutil.rmtree(output, ignore_errors=True)
        try:
            await _run("encrypt", str(source), str(output), "--blocks", str(blocks), "--no-second-layer")
            encrypted, sealed_key = _encrypted_pair(output)
            await _copy(encrypted, image)
            await _copy(sealed_key, Path(str(image) + ".bin"))
            self._pending_creates.pop(savename, None)
        finally:
            shutil.rmtree(output, ignore_errors=True)

    async def socket_keyset(self) -> int:
        return 8

    async def socket_createsave(self, folder: str, savename: str, blocks: int) -> None:
        if blocks <= 0:
            raise SocketError("Invalid save block count.")
        self._pending_creates[savename] = blocks

    async def socket_decryptsdkey(self, sealed_key) -> None:
        raise SocketError("Standalone sealed-key decryption requires the console backend.")


class LocalFTPps(FTPps):
    async def download_file_streamed(self, file_to_download: str, receive_path: str) -> None:
        await _copy(_remote_path(file_to_download), receive_path)

    async def upload_file_streamed(self, file_to_upload: str, receive_path: str) -> None:
        await _copy(file_to_upload, _remote_path(receive_path))

    async def replacer(self, local_filepath: str, remote_folderpath: str, remote_filename: str) -> None:
        await _copy(local_filepath, _remote_path(os.path.join(remote_folderpath, remote_filename)))

    async def retrieve_keystone(self, location_to_scesys: str) -> None:
        source = _remote_path(location_to_scesys) / "keystone"
        if not source.is_file() or source.stat().st_size != KEYSTONE_SIZE:
            raise SocketError("Invalid keystone size!")
        await _copy(source, self.keystone_file_path)

    async def upload_keystone(self, location_to_scesys: str) -> None:
        await _copy(self.keystone_file_path, _remote_path(location_to_scesys) / "keystone")

    async def download_sfo(self, location_to_scesys: str) -> None:
        source = _remote_path(location_to_scesys) / PARAM_NAME
        if not source.is_file() or not 0 < source.stat().st_size <= SYS_FILE_MAX:
            raise SocketError("Invalid param.sfo size!")
        await _copy(source, self.sfo_file_path)

    async def upload_sfo(self, location_to_scesys: str) -> None:
        await _copy(self.sfo_file_path, _remote_path(location_to_scesys) / PARAM_NAME)

    async def delete_folder_contents(self, folder_path: str) -> None:
        await asyncio.to_thread(shutil.rmtree, _remote_path(folder_path), True)

    async def make1(self, path: str) -> None:
        target = _remote_path(path)
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True, exist_ok=True)

    async def swap_png(self, location_to_scesys: str) -> None:
        await _copy(self.png_file_path, _remote_path(location_to_scesys) / "icon0.png")

    async def download_folder(self, folder_path: str, downloadpath: str, ignore_scesys: bool) -> None:
        await self.list_files(folder_path)
        source = _remote_path(folder_path)
        Path(downloadpath).mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(shutil.copytree, source, downloadpath, dirs_exist_ok=True)
        if ignore_scesys:
            shutil.rmtree(Path(downloadpath) / SCE_SYS_NAME, ignore_errors=True)

    async def upload_folder(self, folderpath: str, local_path: str) -> None:
        target = _remote_path(folderpath)
        target.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(shutil.copytree, local_path, target, dirs_exist_ok=True)

    async def dlencrypted_bulk(self, account_id: str, savename: str, title_id: str) -> str:
        if not _ACCOUNT_ID_RE.fullmatch(account_id) or not _TITLE_ID_RE.fullmatch(title_id):
            raise SocketError("Invalid account or title ID.")
        output = Path(self.download_encrypted_path) / "PS4" / "SAVEDATA" / account_id / title_id
        output.mkdir(parents=True, exist_ok=True)
        new_savename = savename.rsplit("_", 1)[0]
        source = _remote_path(self.savepair_remote_path) / savename
        destination = output / new_savename
        await _copy(source, destination)
        await _copy(Path(str(source) + ".bin"), Path(str(destination) + ".bin"))
        return str(destination)

    async def uploadencrypted_bulk(self, savename: str) -> None:
        source = Path(self.upload_encrypted_path) / savename
        target = _remote_path(self.savepair_remote_path) / savename
        await _copy(source, target)
        await _copy(Path(str(source) + ".bin"), Path(str(target) + ".bin"))

    async def upload_scesys_contents(self, ctx, filepaths: list[str], sce_sys_path: str) -> None:
        from utils.embeds import embuplSuccess
        from utils.helpers import embed_edit

        for index, filepath in enumerate(filepaths, 1):
            filename = os.path.basename(filepath)
            await _copy(filepath, _remote_path(sce_sys_path) / filename)
            await embed_edit(
                ctx,
                embuplSuccess,
                description_kwargs={"filename": filename, "i": index, "filecount": len(filepaths)},
            )

    async def list_files(self, target_path: str, recursive: bool = True) -> list[str]:
        target = _remote_path(target_path)
        if not target.exists():
            return []
        paths = target.rglob("*") if recursive else target.iterdir()
        files = []
        for path in paths:
            if len(files) >= MAX_FILES_MOUNTPOINT:
                raise SocketError("There are too many files inside the save!")
            relative = path.relative_to(target)
            if SCE_SYS_NAME in relative.parts or not path.is_file():
                continue
            files.append(os.path.join(target_path, relative.as_posix()))
        return files

    async def delete_list(self, upload_dir: str, file_list: list[str]) -> None:
        base = _remote_path(upload_dir)
        for filename in file_list:
            path = _remote_path(os.path.join(upload_dir, filename))
            path.relative_to(base)
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)

    async def test_connection(self) -> None:
        Path(LOCAL_EXECUTOR_ROOT).mkdir(parents=True, exist_ok=True)
        await aiofiles.os.path.isdir(LOCAL_EXECUTOR_ROOT)
