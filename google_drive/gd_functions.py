import os
import discord
import asyncio
import json
import aiofiles
import aiofiles.os
import re
import datetime
import aiohttp
import errno

from sys import argv
from discord.ext import tasks
from aiogoogle import Aiogoogle, auth, HTTPError, models
from dateutil import parser
from enum import Enum, auto
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google.auth.exceptions import RefreshError
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from google_drive.exceptions import GDapiError
from utils.orbis import validate_save, Save
from utils.fileinfo import FileInfo, fileinfo_process
from utils.extras import generate_random_string
from utils.constants import (
    SAVESIZE_MAX, GENERAL_CHUNKSIZE,
    RANDOMSTRING_LENGTH, SCE_SYS_CONTENTS, MAX_FILES, SCE_SYS_NAME,
    logger
)
from utils.embeds import (
    gd_upl_progress_emb, embgddone
)
from utils.exceptions import FileError
from utils.conversions import gb_to_bytes, bytes_to_mb, round_half_up, minutes_to_seconds

FOLDER_ID_RE = re.compile(r"/folders/([\w-]+)")
GD_LINK_RE = re.compile(r"https://drive\.google\.com/.*")
BOT_FOLDER_NAME = "HTOS_Bot"  # Dedicated folder for bot operations

class GDapi:
    class AccountType(Enum):
        SERVICE_ACCOUNT = auto()
        PERSONAL_ACCOUNT = auto()

    """Async functions to interact with the Google Drive API."""
    SAVEGAME_MAX = SAVESIZE_MAX
    TOTAL_SIZE_LIMIT = gb_to_bytes(2)
    MAX_USER_NESTING = 100 # how deep a user can go when uploading files to create a save with
    MAX_FILES_IN_DIR = MAX_FILES
    MAX_ENTRIES = MAX_FILES + 100
    UPLOAD_CHUNKSIZE = GENERAL_CHUNKSIZE
    UPLOAD_CHUNK_TIMEOUT = aiohttp.ClientTimeout(
        total=minutes_to_seconds(10),
        sock_connect=30
    )
    RANGE_PATTERN = re.compile(r"bytes=(\d+)-(\d+)")
    TAG_KEY = "purpose"
    TAG_VALUE = "HTOS"

    def __init__(self) -> None:
        assert self.UPLOAD_CHUNKSIZE % (256 * 1024) == 0
        self.creds:        dict[str, Any]    | None = None
        self.account_type: GDapi.AccountType | None = None

        if not self.authorize():
            return

        # Initialize the bot's dedicated folder on startup
        try:
            self.bot_folder_id = asyncio.run(self.get_bot_folder_id()) # Cached bot folder ID
        except HTTPError as e:
            logger.error(f"Failed to initialize bot folder: {e}")
            raise GDapiError(self.get_err_str_HTTPERROR(e))
        logger.info("Google Drive bot folder initialized successfully")

    def is_available(self) -> bool:
        return self.creds is not None and self.account_type is not None

    def is_available_check(self) -> dict[str, Any]:
        if not self.is_available():
            raise GDapiError("Google Drive is unavailable on the bot's end!")
        return self.creds

    def authorize(self) -> bool:
        CREDENTIALS_PATH = os.getenv("GOOGLE_DRIVE_JSON_PATH")
        if not CREDENTIALS_PATH:
            print("Google Drive credentials are unavailable.")
            return False

        SCOPE = ["https://www.googleapis.com/auth/drive"]

        if not os.path.isfile(CREDENTIALS_PATH):
            raise GDapiError("Credentials path does not exist or is not a file!")

        # check if it is a service account
        serviceacc_creds = {
            "scopes": SCOPE,
            **json.load(open(CREDENTIALS_PATH))
        }
        acc_type = serviceacc_creds.get("type", "")
        if acc_type == "service_account":
            self.creds = {"service_account_creds": serviceacc_creds}
            self.account_type = self.AccountType.SERVICE_ACCOUNT
            return True

        CACHED_CREDENTIALS_PATH = os.path.join(os.path.dirname(CREDENTIALS_PATH), "token.json")

        # try to get cached oauth credentials
        if os.path.isfile(CACHED_CREDENTIALS_PATH):
            try:
                creds = Credentials.from_authorized_user_file(CACHED_CREDENTIALS_PATH, SCOPE)
            except ValueError:
                creds = None
        else:
            creds = None

        if not creds or not creds.valid:
            # refresh or obtain oauth credentials
            if creds and creds.expired and creds.refresh_token:
                try:
                    creds.refresh(Request())
                except RefreshError:
                    creds = None
            else:
                creds = None
            if not creds:
                flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPE)
                creds = flow.run_local_server(port=0)
            with open(CACHED_CREDENTIALS_PATH, "w") as token:
                token.write(creds.to_json())
        build("drive", "v3", credentials=creds)

        client_creds = auth.creds.ClientCreds(
            creds.client_id,
            creds.client_secret,
            creds.scopes
        )
        user_creds = auth.creds.UserCreds(
            refresh_token=creds.refresh_token,
            scopes=creds.scopes,
            id_token=creds.id_token,
            token_uri=creds.token_uri
        )
        self.creds = {"client_creds": client_creds, "user_creds": user_creds}
        self.account_type = self.AccountType.PERSONAL_ACCOUNT
        return True

    async def get_bot_folder_id(self) -> str:
        """Get or create the bot's dedicated folder."""
        creds = self.is_available_check()

        async with Aiogoogle(**creds) as aiogoogle:
            drive_v3 = await aiogoogle.discover("drive", "v3")

            # Search for existing bot folder
            req = drive_v3.files.list(
                q=f"name='{BOT_FOLDER_NAME}' and mimeType='application/vnd.google-apps.folder' and trashed=false",
                fields="files(id, name)",
                pageSize=1
            )
            res = await self.send_req(aiogoogle, req)
            files = res.get("files", [])

            if files:
                # Folder exists, use it
                bot_folder_id = files[0]["id"]
                logger.info(f"Found existing bot folder: {bot_folder_id}")
            else:
                # Create new folder
                req = drive_v3.files.create(
                    json={
                        "name": BOT_FOLDER_NAME,
                        "mimeType": "application/vnd.google-apps.folder"
                    },
                    fields="id"
                )
                res = await self.send_req(aiogoogle, req)
                bot_folder_id = res["id"]
                logger.info(f"Created bot folder: {bot_folder_id}")

        return bot_folder_id

    async def send_req(self, aiogoogle: Aiogoogle, req: models.Request, full_res: bool = False) -> models.Response:
        assert self.is_available()

        match self.account_type:
            case self.AccountType.SERVICE_ACCOUNT:
                return await aiogoogle.as_service_account(req, full_res=full_res)
            case self.AccountType.PERSONAL_ACCOUNT:
                return await aiogoogle.as_user(req, full_res=full_res)

    @staticmethod
    def get_folderid(folder_link: str) -> str:
        if not folder_link:
            raise GDapiError("Invalid folder link!")
        match = FOLDER_ID_RE.search(folder_link)
        if not match:
            raise GDapiError("Invalid folder link!")
        folder_id = match.group(1)
        return folder_id

    @staticmethod
    def is_google_drive_link(text: str) -> bool:
        return bool(GD_LINK_RE.fullmatch(text))

    @staticmethod
    def get_err_str_HTTPERROR(e: HTTPError) -> str:
        if e.res is None:
            return "HTTPError!"

        err = e.res.content.get("error")
        if isinstance(err, dict):
            err_code = err.get("code")
        else:
            logger.error(f"Unexpected GD error (1): {err}")
            return "UNEXPECTED GD ERROR."

        err_msg = []

        err_list = err.get("errors")
        if isinstance(err_list, list):
            for error in err_list:
                err_msg.append(error.get("reason"))
        else:
            logger.error(f"Unexpected GD error (2): {err_list}")

        if len(err_msg) == 1:
            err_msg = err_msg[0]
        else:
            err_msg = ", ".join(err_msg)

        return f"Google Drive: HTTPERROR ({err_code}): {err_msg}."

    @staticmethod
    def parse_HTTPERROR_simple(e: HTTPError) -> tuple[int, str]:
        if e.res is None:
            raise GDapiError("Failed to upload to Google Drive, please try again.")

        err = e.res.content.get("error")
        if not isinstance(err, dict):
            logger.error(f"Unexpected GD error (1): {err}")
            raise GDapiError("Unexpected GD error!")
        err_code = err.get("code")

        err_list = err.get("errors")
        if not isinstance(err_list, list):
            logger.error(f"Unexpected GD error (2): {err_list}")
            raise GDapiError("Unexpected GD error!")
        err_reason = err_list[0].get("reason")

        return err_code, err_reason

    async def list_dir(
              self,
              folder_id: str,
              max_files: int,
              sys_files: bool = False,
              cur_nesting: int = 0,
              entry_cnt: int = 0,
              rel_path: str | None = None,
              files: list[dict[str, str | int]] | None = None
            ) -> tuple[list[dict[str, str | int]], int, int]:
        creds = self.is_available_check()

        if files is None:
            files = []

        if cur_nesting > self.MAX_USER_NESTING:
            raise FileError(f"Max level nesting of {self.MAX_USER_NESTING} reached!")

        total_filesize = 0

        entries = []
        next_page_token = ""

        async with Aiogoogle(**creds) as aiogoogle:
            drive_v3 = await aiogoogle.discover("drive", "v3")

            for _ in range(self.MAX_FILES_IN_DIR // 1000 + 20):
                req = drive_v3.files.list(
                    q=f"'{folder_id}' in parents and trashed=false",
                    fields="files(name, id, size, mimeType), nextPageToken",
                    pageSize=1000,
                    pageToken=next_page_token
                )

                res = await self.send_req(aiogoogle, req)
                entries.extend(res.get("files", []))

                if len(entries) > self.MAX_FILES_IN_DIR:
                    raise FileError(f"Maximum entries in one directory is {self.MAX_FILES_IN_DIR}!")

                next_page_token = res.get("nextPageToken")
                if not next_page_token:
                    break
            else:
                raise GDapiError("Unexpected error when listing dir!")

        for file_info in entries:
            mimetype = file_info["mimeType"]
            name = file_info["name"]
            id_ = file_info["id"]
            file_size = int(file_info.get("size", 0))

            if mimetype == "application/vnd.google-apps.folder":
                folder_name = name
                sub_folder_id = id_
                if folder_name in (".", "..") or folder_name == SCE_SYS_NAME:
                    continue
                if any(c in folder_name for c in ("/", "\\")):
                    raise FileError("Folder name has invalid characters!")
                entry_cnt += 1
                if entry_cnt > self.MAX_ENTRIES:
                    raise FileError(f"Maximum total entries is {self.MAX_ENTRIES}!")

                if rel_path is not None:
                    sub_rel_path = os.path.join(rel_path, folder_name)
                else:
                    sub_rel_path = folder_name
                sub_rel_path = os.path.normpath(sub_rel_path)

                _, sub_size, entry_cnt = await self.list_dir(
                    sub_folder_id, max_files, sys_files,
                    cur_nesting + 1, entry_cnt, sub_rel_path, files
                )
                total_filesize += sub_size
            else:
                file_name = name
                file_id = id_
                if file_size == 0 or file_name in (".", "..") or (file_name in SCE_SYS_CONTENTS and not sys_files):
                    continue
                if any(c in file_name for c in ("/", "\\")):
                    raise FileError("File name has invalid characters!")
                entry_cnt += 1
                if entry_cnt > self.MAX_ENTRIES:
                    raise FileError(f"Maximum total entries is {self.MAX_ENTRIES}!")

                if rel_path is not None:
                    file_path = os.path.join(rel_path, file_name)
                else:
                    file_path = file_name
                file_path = os.path.normpath(file_path)

                if len(files) >= max_files:
                    raise FileError(f"Max files of {max_files} has been exceeded!")
                file_data = {"filepath": file_path, "fileid": file_id, "filesize": file_size, "folderid": folder_id}
                files.append(file_data)
                total_filesize += file_size

        return files, total_filesize, entry_cnt

    async def list_drive(self) -> list[dict[str, str]]:
        """List all files within the bot's dedicated folder only."""
        creds = self.is_available_check()

        async with Aiogoogle(**creds) as aiogoogle:
            drive_v3 = await aiogoogle.discover("drive", "v3")

            files = []
            next_page_token = ""

            while next_page_token is not None:
                req = drive_v3.files.list(
                    q=f"'me' in owners and appProperties has {{ key='{self.TAG_KEY}' and value='{self.TAG_VALUE}' }}",
                    pageSize=1000,
                    fields="nextPageToken, files(id, createdTime)",
                    pageToken=next_page_token
                )

                res = await self.send_req(aiogoogle, req)
                files.extend(res.get("files", []))
                next_page_token = res.get("nextPageToken")

            return files

    async def clear_drive(self, files: list[dict[str, str]] | None = None) -> None:
        """Clear files only related to the bot."""

        if files is None:
            try:
                files = await self.list_drive()
            except HTTPError as e:
                logger.error(f"Failed to list files in drive related to the bot: {e}")
                return

        logger.info(f"Clearing {len(files)} files in drive related to the bot")
        for file in files:
            file_id = file["id"]
            try:
                await self.delete_file(file_id)
            except HTTPError:
                pass

    async def check_drive_storage(self) -> bool:
        creds = self.is_available_check()

        async with Aiogoogle(**creds) as aiogoogle:
            try:
                drive_v3 = await aiogoogle.discover("drive", "v3")

                req = drive_v3.about.get(
                    fields="storageQuota"
                )
                res = await self.send_req(aiogoogle, req)
            except HTTPError as e:
                logger.error(f"GD-Error while checking drive storage: {e}")
                raise GDapiError("Failed to check drive storage!")
        storage_quota = res["storageQuota"]
        if storage_quota:
            limit = int(storage_quota["limit"])
            usage = int(storage_quota["usage"])
            return (limit - usage) >= self.TOTAL_SIZE_LIMIT
        return False

    async def delete_file(self, fileid: str) -> None:
        creds = self.is_available_check()

        async with Aiogoogle(**creds) as aiogoogle:
            drive_v3 = await aiogoogle.discover("drive", "v3")

            req = drive_v3.files.get(fileId=fileid, fields="capabilities")
            res = await self.send_req(aiogoogle, req)

            can_delete = res.get("capabilities", {}).get("canDelete", False)

            if can_delete:
                req = drive_v3.files.delete(fileId=fileid)
                await self.send_req(aiogoogle, req)

    async def check_writeperm(self, folderid: str) -> bool:
        creds = self.is_available_check()

        async with Aiogoogle(**creds) as aiogoogle:
            drive_v3 = await aiogoogle.discover("drive", "v3")

            req = drive_v3.permissions.list(fileId=folderid, fields="permissions")
            try:
                res = await self.send_req(aiogoogle, req)
            except HTTPError as e:
                code, reason = self.parse_HTTPERROR_simple(e)
                if code == 403 and reason == "insufficientFilePermissions":
                    return False
                raise GDapiError(self.get_err_str_HTTPERROR(e))

        if res["permissions"][0]["role"] != "writer":
            return False
        return True

    async def parse_sharedfolder_link(self, link: str) -> str:
        if not link:
            return ""
        folderid = self.get_folderid(link)
        writeperm = await self.check_writeperm(folderid)
        if not writeperm:
            raise GDapiError("Shared folder has insufficent permissions! Enable write permission.")
        return folderid

    async def uploadzip(self,
              ctx: discord.ApplicationContext | discord.Message,
              file_path: str,
              file_name: str,
              shared_folderid: str = ""
            ) -> str:
        creds = self.is_available_check()

        metadata = {"name": file_name}
        if shared_folderid:
            metadata["parents"] = [shared_folderid]
        else:
            # Default to bot's dedicated folder
            metadata["parents"] = [self.bot_folder_id]
        # Tag metadata with appProperties
        metadata["appProperties"] = {
            self.TAG_KEY: self.TAG_VALUE
        }

        filesize = await aiofiles.os.path.getsize(file_path)

        # Initial request for resumable upload
        async with Aiogoogle(**creds) as aiogoogle:
            try:
                drive_v3 = await aiogoogle.discover("drive", "v3")
                req_init = models.Request(
                    method="POST",
                    url="https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id&supportsAllDrives=True",
                    json=metadata,
                    headers={
                        "X-Upload-Content-Length": str(filesize),
                        "Content-Type": "application/json; charset=UTF-8",
                    },
                    upload_file_content_type="application/zip"
                )
                res_init = await self.send_req(aiogoogle, req_init, full_res=True)
                location = res_init.headers["Location"]
            except HTTPError as e:
                raise GDapiError(self.get_err_str_HTTPERROR(e))

        # Upload in chunks
        file_id = None
        start_pos = 0
        file = await aiofiles.open(file_path, "rb")
        emb = gd_upl_progress_emb.copy()
        async with aiohttp.ClientSession(timeout=self.UPLOAD_CHUNK_TIMEOUT) as session:
            while start_pos < filesize:
                emb.description = f"{round_half_up((start_pos / filesize) * 100)}%"
                await ctx.edit(embed=emb)

                await file.seek(start_pos)
                chunk = await file.read(self.UPLOAD_CHUNKSIZE)
                chunk_size = len(chunk)
                end_pos = start_pos + chunk_size - 1

                try:
                    async with session.put(
                        url=location,
                        data=chunk,
                        headers={
                            "Content-Length": str(chunk_size),
                            "Content-Range": f"bytes {start_pos}-{end_pos}/{filesize}"
                        }
                    ) as upload_res:
                        if upload_res.status >= 400:
                            try:
                                body = await upload_res.json()
                            except aiohttp.ContentTypeError:
                                body = await upload_res.text()
                            logger.error(
                                f"Google Drive upload failed:\n"
                                f"Status: {upload_res.status} {upload_res.reason}\n"
                                f"Response body: {body}"
                            )
                            raise GDapiError(f"Upload failed with status code {upload_res.status}!")

                        if upload_res.status == 308:
                            range_header = upload_res.headers.get("Range", "")
                            range_pos = self.RANGE_PATTERN.fullmatch(range_header)
                            if not range_pos:
                                # If Range is not present then no bytes were receieved, but we will not be retrying
                                raise GDapiError("Unexpected error!")
                            start_pos = int(range_pos.group(2)) + 1
                        elif upload_res.status in (200, 201):
                            try:
                                body = await upload_res.json()
                            except aiohttp.ContentTypeError:
                                raise GDapiError("Unexpected error!")
                            file_id = body["id"]
                            emb.description = "100%"
                            await ctx.edit(embed=emb)
                            logger.info(f"Uploaded {file_path} to google drive")
                            break
                        else:
                            logger.error(
                                f"Google Drive upload: Unexpected status code:\n"
                                f"Status: {upload_res.status} {upload_res.reason}\n"
                                f"Response body: {body}"
                            )
                            raise GDapiError(f"Upload failed with status code {upload_res.status}!")
                except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                    await file.close()
                    logger.error(f"GD chunk upload request error: {e}")
                    raise GDapiError("Error while uploading chunk!")
                except Exception:
                    await file.close()
                    raise
        await file.close()

        # Set permissions
        async with Aiogoogle(**creds) as aiogoogle:
            try:
                drive_v3 = await aiogoogle.discover("drive", "v3")

                perm_req = drive_v3.permissions.create(
                    fileId=file_id,
                    json={"role": "reader", "type": "anyone", "allowFileDiscovery": False}
                )
                await self.send_req(aiogoogle, perm_req)
            except HTTPError as e:
                raise GDapiError(self.get_err_str_HTTPERROR(e))

        file_url = f"https://drive.google.com/file/d/{file_id}"
        return file_url

    async def downloadsaves_recursive(
              self,
              ctx: discord.ApplicationContext | discord.Message,
              folder_id: str,
              download_dir: str,
              max_files: int,
              sys_files: bool,
              ps_save_pair_upload: bool,
              allow_duplicates: bool = False
            ) -> list[ list[Save] ]:
        """Setting `ps_save_pair_upload` to `True` will also set `allow_duplicates` to `True`."""
        creds = self.is_available_check()
        from utils.helpers import embed_edit

        if ps_save_pair_upload:
            allow_duplicates = True

        files, total_filesize, _ = await self.list_dir(folder_id, max_files, sys_files)
        uploaded_file_paths = []
        if len(files) == 0:
            raise FileError("Invalid files uploaded, or no files found!")
        elif total_filesize > self.TOTAL_SIZE_LIMIT:
            raise FileError(f"Total size cannot exceed {bytes_to_mb(self.TOTAL_SIZE_LIMIT)} MB!")

        valid_files: list[tuple[ tuple[str, str] ] | tuple[ tuple[str, str], tuple[str, str] ]] \
        = fileinfo_process(
            (FileInfo(
                dirname=os.path.dirname(f["filepath"]),
                dir_id=f["folderid"],
                basename=os.path.basename(f["filepath"]),
                size=f["filesize"],
                file_id=(os.path.basename(f["filepath"]), f["fileid"])
            ) for f in files),
            self.SAVEGAME_MAX, 0,
            ps_save_pair_upload,
            sys_files,
            ignore_total_size_checks=True # we check total_filesize after calling list_dir above
        )
        filecount = len(valid_files)
        if filecount == 0:
            raise FileError("Invalid files uploaded!")

        if allow_duplicates:
            # enforce no files in root, only dirs
            cur_download_dir = os.path.join(download_dir, os.path.basename(download_dir))
            await aiofiles.os.mkdir(cur_download_dir)
        else:
            cur_download_dir = download_dir

        download_cycle = []
        i = 1
        async with Aiogoogle(**creds) as aiogoogle:
            drive_v3 = await aiogoogle.discover("drive", "v3")

            for files in valid_files:
                already_exists = False
                for file_name, file_id in files:
                    if not file_name or file_name in (".", ".."):
                        raise FileError("Invalid file uploaded!")
                    if not already_exists:
                        download_path = os.path.join(cur_download_dir, file_name)
                        if await aiofiles.os.path.exists(download_path):
                            already_exists = True

                if already_exists:
                    if not allow_duplicates:
                        raise FileError("Duplicate found!")
                    cur_download_dir = os.path.join(download_dir, generate_random_string(RANDOMSTRING_LENGTH))
                    await aiofiles.os.mkdir(cur_download_dir)
                    uploaded_file_paths.append(download_cycle)
                    download_cycle = []

                save = []
                for file_name, file_id in files:
                    download_path = os.path.join(cur_download_dir, file_name)
                    try:
                        async with aiofiles.open(download_path, "wb") as file:
                            req = drive_v3.files.get(
                                fileId=file_id, pipe_to=file, alt="media"
                            )
                            await self.send_req(aiogoogle, req)
                    except OSError as e:
                        if e.errno == errno.EINVAL:
                            raise FileError(f"A filename is unsupported!")
                        raise
                    save.append(download_path)
                save = tuple(save)

                if ps_save_pair_upload:
                    await validate_save(save)

                savename = files[0][0]
                await embed_edit(
                    ctx, embgddone,
                    description_kwargs=dict(
                        filename=savename, i=i, filecount=filecount
                    )
                )

                download_cycle.append(save)
                i += 1
        uploaded_file_paths.append(download_cycle)
        return uploaded_file_paths

    async def downloadfiles_recursive(
              self,
              ctx: discord.ApplicationContext | discord.Message,
              dst_local_dir: str,
              folder_id: str,
              max_files: int,
            ) -> list[list[Save]]:
        """For encrypt & createsave command."""
        creds = self.is_available_check()
        from utils.helpers import embed_edit

        files, total_filesize, _ = await self.list_dir(folder_id, max_files)
        if len(files) == 0:
            raise FileError("Invalid files uploaded, or no files found!")
        elif total_filesize > self.TOTAL_SIZE_LIMIT:
            raise FileError(f"Total size cannot exceed: {self.TOTAL_SIZE_LIMIT}!")

        valid_files: list[tuple[ tuple[str, str] ] ] \
        = fileinfo_process(
            (FileInfo(
                dirname=os.path.dirname(f["filepath"]),
                dir_id=f["folderid"],
                basename=os.path.basename(f["filepath"]),
                size=f["filesize"],
                file_id=(f["filepath"], f["fileid"])
            ) for f in files),
            self.SAVEGAME_MAX, 0,
            save_pair=False,
            sys_files=False,
            ignore_total_size_checks=True # we check total_filesize after calling list_dir above
        )
        filecount = len(valid_files)
        if filecount == 0:
            raise FileError("Invalid files uploaded!")

        ld = os.path.realpath(dst_local_dir)
        uploaded_file_paths = []
        async with Aiogoogle(**creds) as aiogoogle:
            drive_v3 = await aiogoogle.discover("drive", "v3")

            i = 1
            for file in valid_files:
                file_path, file_id = file[0]

                download_path = os.path.join(dst_local_dir, file_path)
                dp = os.path.realpath(download_path)
                if os.path.commonpath([ld, dp]) != ld:
                    raise FileError("Invalid file uploaded!")
                try:
                    await aiofiles.os.makedirs(os.path.dirname(download_path), exist_ok=True)
                except OSError as e:
                    if hasattr(e, "winerror") and e.winerror == 123:
                        raise FileError(f"The folderpath {os.path.dirname(file_path)} is unsupported!")
                    raise
                if await aiofiles.os.path.isdir(download_path):
                    raise FileError("Invalid file uploaded!")
                try:
                    async with aiofiles.open(download_path, "wb") as file:
                        req = drive_v3.files.get(
                            fileId=file_id,
                            pipe_to=file,
                            alt="media"
                        )
                        await self.send_req(aiogoogle, req)
                except OSError as e:
                    if e.errno == errno.EINVAL:
                        raise FileError(f"The filename {os.path.basename(file_path)} is unsupported!")
                    raise

                uploaded_file_paths.append((download_path,))

                await embed_edit(
                    ctx, embgddone,
                    description_kwargs=dict(
                        filename=file_path, i=i, filecount=filecount
                    )
                )
                i += 1

        return [uploaded_file_paths]

gdapi: GDapi | None
if os.path.basename(argv[0]) == "bot.py":
    gdapi = GDapi()
else:
    gdapi = None

@tasks.loop(count=1, reconnect=False)
async def clean_GDrive() -> None:
    await gdapi.clear_drive()

@tasks.loop(hours=1, reconnect=False)
async def check_GDrive() -> None:
    if clean_GDrive.is_running():
        return

    cur_time = datetime.datetime.now()
    try:
        files = await gdapi.list_drive()
    except HTTPError as e:
        logger.error(f"GD-Error while listing drive (unexpected): {e}")
        print("Failed to check drive, check logs.")
        return

    for file in files:
        file_id = file["id"]

        created_time = parser.isoparse(file["createdTime"]) # RFC3339
        day_ahead = created_time + datetime.timedelta(days=1)

        if cur_time.date() >= day_ahead.date():
            try:
                await gdapi.delete_file(file_id)
            except HTTPError:
                pass

