from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from network.ftp_functions import FTPps

import discord
import asyncio
import os
import aiohttp
import aiofiles
import aiofiles.os
import errno

from collections.abc import Awaitable, Callable
from discord.ext import pages
from dataclasses import dataclass
from typing import Any
from enum import Enum
from discord.ui.item import Item
from psnawp_api.core.psnawp_exceptions import PSNAWPNotFoundError, PSNAWPAuthenticationError

from google_drive.gd_functions import gdapi
from data.crypto.helpers import extra_import
from utils.orbis import validate_save, checkid, handle_accid, get_path_len, Save, save_get_name
from utils.constants import (
    logger, blacklist_logger, bot, psnawp,
    NPSSO_global, UPLOAD_TIMEOUT, DISCORD_SAVEGAME_MAX, OTHER_TIMEOUT, MAX_FILES, BLACKLIST_MESSAGE, GENERAL_TIMEOUT, GENERAL_CHUNKSIZE,
    BOT_DISCORD_UPLOAD_LIMIT, MAX_PATH_LEN, MAX_FILENAME_LEN, PSN_USERNAME_RE, RANDOMSTRING_LENGTH, CON_FAIL_MSG, EMBED_DESC_LIMIT, EMBED_FIELD_LIMIT,
    EMBED_TITLE_LIMIT, DISCORD_TOTAL_SIZE_LIMIT
)
from utils.embeds import (
    embUtimeout, embnt, emb8, embvalidpsn, cancel_notify_emb,
    embe, embuplSuccess, embencupl,
    embenc_out, embencinst, embgdout, embgames, embgame, embwlcom,
)
from utils.exceptions import PSNIDError, FileError, WorkspaceError, TaskCancelledError
from utils.workspace import (
    fetch_accountid_db, write_accountid_db, cleanup, cleanup_simple,
    write_threadid_db, blacklist_check_db, fetch_threadid_db_thread, StoredSaves
)
from utils.extras import generate_random_string
from utils.instance_lock import INSTANCE_LOCK_global
from utils.zip_archive import zip_pack
from utils.fileinfo import FileInfo, fileinfo_process

@dataclass
class DiscordContext:
    ctx: discord.ApplicationContext
    msg: discord.Message

class TimeoutHelper:
    """Utilities to pause the process for the user to choose an option, used for discord buttons."""
    def __init__(self, embTimeout: discord.Embed) -> None:
        self.done = False
        self.embTimeout = embTimeout

    async def await_done(self) -> None:
        try:
            while not self.done:  # Continue waiting until done is True
                await asyncio.sleep(1)  # Sleep for 1 second to avoid busy-waiting
        except asyncio.CancelledError:
            pass  # Handle cancellation if needed

    async def handle_timeout(self, ctx: discord.ApplicationContext | discord.Message) -> None:
        await asyncio.sleep(2)
        if not self.done:
            try:
                await ctx.edit(embed=self.embTimeout, view=None)
            except discord.HTTPException as e:
                logger.info(f"Error while editing msg: {e}", exc_info=True)

            await asyncio.sleep(4) # make sure user is aware of msg
            self.done = True

class ThreadButton(discord.ui.View):
    """The panel that allows the user to create a thread to use the bot."""
    def __init__(self) -> None:
        super().__init__(timeout=None)

    async def on_error(self, e: Exception, _: Item, __: discord.Interaction) -> None:
        logger.info(f"Unexpected error while creating thread: {e}", exc_info=True)

    @discord.ui.button(label="Create thread", style=discord.ButtonStyle.primary, custom_id="CreateThread")
    async def callback(self, _: discord.Button, interaction: discord.Interaction) -> None:
        current_instance = INSTANCE_LOCK_global.instances.get(interaction.user.id)
        if current_instance is not None:
            await interaction.response.send_message("You can not create a new thread when you already have an active instance!", ephemeral=True)
            try:
                thread_id = await fetch_threadid_db_thread(interaction.user.id)
            except WorkspaceError as e:
                logger.error(f"Error while fetching from thread db: {e}")
                return
            if thread_id is not None:
                thread = interaction.channel.get_thread(thread_id)
                if thread is not None:
                    await thread.send(interaction.user.mention)
            return
        await interaction.response.send_message("Creating thread...", ephemeral=True)

        emb = embwlcom.copy()
        emb.description = emb.description.format(user=interaction.user.name)
        ids_to_remove = []

        try:
            thread = await interaction.channel.create_thread(name=interaction.user.name, auto_archive_duration=10080)
            await thread.send(interaction.user.mention)
            await thread.send(embed=emb)
            ids_to_remove = await write_threadid_db(interaction.user.id, thread.id)
            await interaction.edit_original_response(content=f"Thread created. Head over to {thread.mention}.")
        except (WorkspaceError, discord.Forbidden) as e:
            logger.error(f"Cannot create thread: {e}")
            await interaction.edit_original_response(content="Failed to create thread!")

        try:
            for thread_id in ids_to_remove:
                old_thread = bot.get_channel(thread_id)
                if old_thread is not None:
                    await old_thread.delete()
        except discord.Forbidden as e:
            logger.error(f"Cannot clear old thread: {e}")

class UploadMethod(Enum):
    DISCORD = 0
    GOOGLE_DRIVE = 1

class UploadGoogleDriveChoice(Enum):
    STANDARD = 0
    SPECIAL = 1

@dataclass
class UploadOpt:
    gd_choice: UploadGoogleDriveChoice
    gd_allow_duplicates: bool
    method: UploadMethod | None = None

async def clean_msgs(messages: list[discord.Message]) -> None:
    for msg in messages:
        try:
            await msg.delete()
        except discord.Forbidden:
            pass

async def error_handling(
          ctx: discord.ApplicationContext | discord.Message,
          error: str,
          workspace_folders: list[str] | None,
          uploaded_file_paths: list[str] | None,
          mount_paths: list[str] | None,
          C1ftp: FTPps | None
        ) -> None:
    # No exception should be raised from here

    emb = embe.copy()
    emb.description = emb.description.format(error=error)
    try:
        await ctx.edit(embed=emb)
    except discord.HTTPException as e:
        logger.info(f"Error while editing msg: {e}", exc_info=True)
    except Exception as e:
        logger.exception(f"Unexpected exception while editing msg: {e}")

    try:
        if C1ftp is not None and error != CON_FAIL_MSG:
            await cleanup(C1ftp, workspace_folders, uploaded_file_paths, mount_paths)
        else:
            await cleanup_simple(workspace_folders)
    except Exception as e:
        logger.exception(f"Unhandled exception while cleaning up: {e}")

DEFAULT_EXIT_VAL = "EXIT"
def is_exit(s: str, val: str = DEFAULT_EXIT_VAL) -> bool:
    return val.lower() in s.lower()

"""Makes the bot expect multiple files through discord or google drive."""
def upl_check(message: discord.Message, ctx: discord.ApplicationContext) -> bool:
    if message.author == ctx.author and message.channel == ctx.channel:
        return len(message.attachments) >= 1 or gdapi.is_google_drive_link(message.content) or is_exit(message.content)
    return False

"""Makes the bot expect a single file through discord or google drive."""
def upl1_check(message: discord.Message, ctx: discord.ApplicationContext) -> bool:
    if message.author == ctx.author and message.channel == ctx.channel:
        return len(message.attachments) == 1 or gdapi.is_google_drive_link(message.content) or is_exit(message.content)
    return False

def accid_input_check(message: discord.Message, ctx: discord.ApplicationContext) -> bool:
    if message.author == ctx.author and message.channel == ctx.channel:
        return checkid(message.content) or is_exit(message.content)
    return False

def exit_check(message: discord.Message, ctx: discord.ApplicationContext) -> bool:
    if message.author == ctx.author and message.channel == ctx.channel:
        return is_exit(message.content)
    return False

async def wait_for_msg(
          ctx: discord.ApplicationContext,
          check: Callable[[discord.Message, discord.ApplicationContext], bool],
          embed: discord.Embed | None,
          delete_response: bool = False,
          timeout: int | None = OTHER_TIMEOUT
    ) -> discord.Message:
    try:
        response = await bot.wait_for("message", check=lambda message: check(message, ctx), timeout=timeout)
        if delete_response:
            await response.delete()
    except asyncio.TimeoutError:
        if embed is not None:
            await ctx.edit(embed=embed)
            await asyncio.sleep(3)
        raise TimeoutError("TIMED OUT!")
    return response

def get_name_attachment(attachment: discord.Attachment) -> str:
    _, ext = os.path.splitext(attachment.filename)
    name = attachment.title + ext if attachment.title is not None else attachment.filename
    basename = os.path.basename(name)
    if not basename or basename in (".", ".."):
        raise FileError("Invalid filename!")
    return basename

async def download_attachment(attachment: discord.Attachment, folderpath: str, filename: str | None = None) -> str:
    if filename is None:
        basename = get_name_attachment(attachment)
        filepath = os.path.join(folderpath, basename)
    else:
        assert os.path.basename(filename) == filename
        filepath = os.path.join(folderpath, filename)

    fp = os.path.realpath(folderpath)
    p = os.path.realpath(filepath)
    if os.path.commonpath([fp, p]) != fp:
        raise FileError("Invalid file!")
    if await aiofiles.os.path.isdir(filepath):
        raise FileError("Invalid file!")

    try:
        async with aiofiles.open(filepath, "wb") as out:
            async for chunk in attachment.read_chunked(chunksize=GENERAL_CHUNKSIZE):
                await out.write(chunk)
    except asyncio.TimeoutError:
        raise TimeoutError("TIMED OUT!")
    except aiohttp.ClientError:
        raise FileError("Failed to download file.")
    except OSError as e:
        if e.errno == errno.EINVAL:
            raise FileError(f"A filename is unsupported!")
        raise
    logger.info(f"Saved {attachment.filename} to {filepath}")
    return filepath

async def task_handler(d_ctx: DiscordContext, ordered_tasks: list[Callable[[], Awaitable[Any]]], ordered_embeds: list[discord.Embed]) -> list[Any]:
    tasks_len = len(ordered_tasks)
    embeds_len = len(ordered_embeds)
    assert tasks_len >= embeds_len

    result = []
    cancel_task = None
    for i in range(tasks_len):
        embed = None
        if i < embeds_len:
            embed = ordered_embeds[i]

        main_task = asyncio.create_task(ordered_tasks[i]())
        if cancel_task is None:
            cancel_task = asyncio.create_task(wait_for_msg(d_ctx.ctx, exit_check, None, timeout=GENERAL_TIMEOUT))

        if embed is not None:
            await embed_edit(d_ctx.msg, embed, ignore_exc=True)

        done, _ = await asyncio.wait(
            {main_task, cancel_task},
            return_when=asyncio.FIRST_COMPLETED
        )
        if main_task in done:
            try:
                res = await main_task
                result.append(res)
            except Exception:
                cancel_task.cancel()
                try:
                    await cancel_task
                except (asyncio.CancelledError, TimeoutError):
                    pass
                except Exception as e:
                    logger.exception(f"Unexpected error: {e}")
                raise
        else:
            main_task.cancel()
            try:
                await main_task
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.exception(f"Unexpected error: {e}")

            try:
                await cancel_task
            except TimeoutError as e:
                raise TaskCancelledError(e)
            raise TaskCancelledError("CANCELLED!")

    if cancel_task is None:
        return result

    cancel_task.cancel()
    try:
        await cancel_task
    except (asyncio.CancelledError, TimeoutError):
        pass
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")

    return result

async def upload2(
          d_ctx: DiscordContext,
          save_location: str,
          max_files: int,
          sys_files: bool,
          ps_save_pair_upload: bool,
          opt: UploadOpt | None = None
        ) -> list[ list[Save] ]:

    if opt is None:
        opt = UploadOpt(UploadGoogleDriveChoice.STANDARD, False)

    message = await wait_for_msg(d_ctx.ctx, upl_check, embUtimeout, timeout=UPLOAD_TIMEOUT)

    if len(message.attachments) > max_files:
        raise FileError(f"Attachments uploaded cannot exceed {max_files}!")

    elif len(message.attachments) >= 1:
        uploaded_file_paths = []
        download_cycle = []

        valid_attachments: list[tuple[discord.Attachment, discord.Attachment] | tuple[discord.Attachment]] \
        = fileinfo_process(
            (FileInfo(
                dirname="", dir_id=None, basename=get_name_attachment(a), size=a.size, file_id=a
            ) for a in message.attachments),
            DISCORD_SAVEGAME_MAX, DISCORD_TOTAL_SIZE_LIMIT,
            ps_save_pair_upload,
            sys_files
        )
        filecount = len(valid_attachments)
        if filecount == 0:
            raise FileError("Invalid files uploaded!")

        await d_ctx.msg.edit(embed=cancel_notify_emb)
        await asyncio.sleep(1)

        i = 1
        for attachment in valid_attachments:
            task = [lambda a=a: download_attachment(a, save_location) for a in attachment]
            file_paths: Save = tuple(await task_handler(d_ctx, task, []))

            if ps_save_pair_upload:
                await validate_save(file_paths)

            save = attachment[0]
            await embed_edit(
                d_ctx.msg,
                embuplSuccess, description_kwargs=dict(
                    filename=get_name_attachment(save), i=i, filecount=filecount
                )
            )

            download_cycle.append(file_paths)
            i += 1
        uploaded_file_paths.append(download_cycle)
        opt.method = UploadMethod.DISCORD
        await message.delete() # delete afterwards for reliability

    elif is_exit(message.content):
        raise TimeoutError("EXITED!")

    else:
        google_drive_link = message.content
        await message.delete()
        folder_id = gdapi.get_folderid(google_drive_link)
        if opt.gd_choice == UploadGoogleDriveChoice.STANDARD:
            task = [lambda: gdapi.downloadsaves_recursive(
                d_ctx.msg,
                folder_id,
                save_location,
                max_files,
                sys_files,
                ps_save_pair_upload,
                opt.gd_allow_duplicates
            )]
        else:
            task = [lambda: gdapi.downloadfiles_recursive(d_ctx.msg, save_location, folder_id, max_files)]
        await d_ctx.msg.edit(embed=cancel_notify_emb)
        await asyncio.sleep(1)
        try:
            uploaded_file_paths = (await task_handler(d_ctx, task, []))[0]
        except asyncio.TimeoutError:
            raise TimeoutError("TIMED OUT!")
        opt.method = UploadMethod.GOOGLE_DRIVE

    return uploaded_file_paths

async def upload2_special(d_ctx: DiscordContext, save_location: str, max_files: int, splitvalue: str) -> list[Save]:
    message = await wait_for_msg(d_ctx.ctx, upl_check, embUtimeout, timeout=UPLOAD_TIMEOUT)

    if len(message.attachments) > max_files:
        raise FileError(f"Attachments uploaded cannot exceed {max_files}!")

    elif len(message.attachments) >= 1:
        uploaded_file_paths = []

        valid_attachments: list[tuple[discord.Attachment]] \
        = fileinfo_process(
            (FileInfo(
                dirname="", dir_id=None, basename=get_name_attachment(a), size=a.size, file_id=a
            ) for a in message.attachments),
            DISCORD_SAVEGAME_MAX, DISCORD_TOTAL_SIZE_LIMIT,
            save_pair=False,
            sys_files=False
        )
        filecount = len(valid_attachments)
        if filecount == 0:
            raise FileError("Invalid files uploaded!")

        await d_ctx.msg.edit(embed=cancel_notify_emb)
        await asyncio.sleep(1)

        out_fpaths = set()
        sl = os.path.realpath(save_location)
        for (attachment,) in valid_attachments:
            basename = get_name_attachment(attachment)
            rel_file_path = basename.split(splitvalue)
            rel_file_path = "/".join(rel_file_path)
            rel_file_path = os.path.normpath(rel_file_path)
            path_len = get_path_len(rel_file_path)

            file_name = os.path.basename(rel_file_path)
            if not file_name or file_name in (".", ".."):
                raise FileError("Invalid file detected!")
            if len(file_name) > MAX_FILENAME_LEN:
                raise FileError(f"The length of a file name is exceeding {MAX_FILENAME_LEN}!")

            if path_len > MAX_PATH_LEN:
                raise FileError(f"The length of a path is exceeding {MAX_PATH_LEN}!")

            fp = os.path.join(save_location, rel_file_path)
            fp = os.path.realpath(fp)
            if os.path.commonpath([sl, fp]) != sl:
                raise FileError("Invalid file detected!")
            # assume files inside save containers are case insensitive by default (which is the scope of this method)
            # this should be a case insensitive check
            # that works on both case sensitive and case insensitive filesystems
            if rel_file_path.lower() in out_fpaths:
                raise FileError("Duplicate file detected (case-insensitive check)!")
            out_fpaths.add(rel_file_path.lower())
        i = 1
        for (attachment,) in valid_attachments:
            basename = get_name_attachment(attachment)
            rel_file_path = basename.split(splitvalue)
            rel_file_path = "/".join(rel_file_path)
            rel_file_path = os.path.normpath(rel_file_path)
            file_name = os.path.basename(rel_file_path)
            dir_path = os.path.join(save_location, os.path.dirname(rel_file_path))

            await aiofiles.os.makedirs(dir_path, exist_ok=True)
            task = [lambda: download_attachment(attachment, dir_path, file_name)]
            full_path = (await task_handler(d_ctx, task, []))[0]

            await embed_edit(
                d_ctx.msg,
                embuplSuccess, description_kwargs=dict(
                    filename=rel_file_path, i=i, filecount=filecount
                )
            )

            uploaded_file_paths.append((full_path,))
            i += 1

        await message.delete()

    elif is_exit(message.content):
        raise TimeoutError("EXITED!")

    else:
        google_drive_link = message.content
        await message.delete()
        folder_id = gdapi.get_folderid(google_drive_link)
        task = [lambda: gdapi.downloadfiles_recursive(d_ctx.msg, save_location, folder_id, max_files)]
        await d_ctx.msg.edit(embed=cancel_notify_emb)
        await asyncio.sleep(1)
        try:
            uploaded_file_paths = (await task_handler(d_ctx, task, []))[0][0]
        except asyncio.TimeoutError:
            raise TimeoutError("TIMED OUT!")

    return uploaded_file_paths

async def psusername(ctx: discord.ApplicationContext, username: str) -> str:
    """Used to obtain an account ID, either through converting from username (utilizes PSN API), obtaining from db, or manually."""
    async def on_fail(msg: str) -> str:
        e = emb8.copy()
        e.description = e.description.format(msg=msg)
        await ctx.respond(embed=e)
        res = await wait_for_msg(ctx, accid_input_check, embnt, delete_response=True)
        if is_exit(res.content):
            raise PSNIDError("EXITED!")
        if res.content.lower().startswith("0x"):
            n = 2
        else:
            n = 0
        return res.content[n:].lower()

    user_id = ""
    delmsg = True

    if username == "":
        user_id = await fetch_accountid_db(ctx.author.id)
        if user_id is not None:
            # check blacklist while we are at it
            search = await blacklist_check_db(None, user_id)
            if search[0]:
                blacklist_logger.info(f"{ctx.author.name} ({ctx.author.id}) used a blacklisted account ID: {user_id}")
                msg = BLACKLIST_MESSAGE
                reason = search[1]
                if reason is not None:
                    msg += f"\n{reason}"
                raise PSNIDError(msg)
            return user_id
        else:
            user_id = await on_fail("Failed to find stored account ID")
    else:
        if (len(username) < 3 or len(username) > 16) or (not bool(PSN_USERNAME_RE.fullmatch(username))):
            user_id = await on_fail("Invalid username")

    if NPSSO_global.val and not user_id:
        try:
            user = psnawp.user(online_id=username)
            user_id = user.account_id
            user_id = handle_accid(user_id)
            delmsg = False
        except PSNAWPNotFoundError:
            user_id = await on_fail("Failed to search for username")
        except PSNAWPAuthenticationError as e:
            logger.exception(f"NPSSO disabled: {e}")
            NPSSO_global.val = ""

    # if `NPSSO_global.val` is falsy or `PSNAWPAuthenticationError` was raised
    if not user_id:
        user_id = await on_fail("Account ID fetcher is unavailable")

    if delmsg:
        # an embed has already been sent, edit it
        await ctx.edit(embed=embvalidpsn)
    else:
        # no embeds has been sent yet, we are currently deferring
        await ctx.respond(embed=embvalidpsn)

    # check blacklist while we are at it
    search = await blacklist_check_db(None, user_id)
    if search[0]:
        blacklist_logger.info(f"{ctx.author.name} ({ctx.author.id}) used a blacklisted account ID: {user_id}")
        msg = BLACKLIST_MESSAGE
        reason = search[1]
        if reason is not None:
            msg += f"\n{reason}"
        raise PSNIDError(msg)

    await write_accountid_db(ctx.author.id, user_id.lower())
    return user_id.lower()

async def replace_decrypted(
          d_ctx: DiscordContext,
          fInstance: FTPps,
          files: list[str],
          titleid: str,
          mount_location: str,
          upload_individually: bool,
          local_download_path: str,
          savepairname: str,
          ignore_secondlayer_checks: bool
        ) -> list[str]:

    """Used in the encrypt command to replace files one by one, or how many you want at once."""

    completed = []
    if upload_individually:
        for file in files:
            full_path = mount_location + "/" + file
            cwd_here = full_path.split("/")
            last_N = cwd_here.pop(len(cwd_here) - 1)
            cwd_here = "/".join(cwd_here)

            await embed_edit(
                d_ctx.msg, embencupl,
                title_kwargs=dict(
                    savename=savepairname
                ),
                description_kwargs=dict(
                    filename=file
                )
            )

            attachment_path = save_get_name(
                (
                    await upload2(
                        d_ctx, local_download_path,
                        max_files=1, sys_files=False, ps_save_pair_upload=False
                    )
                )[0][0]
            )
            new_path = os.path.join(local_download_path, last_N)
            await aiofiles.os.replace(attachment_path, new_path) # use replace to prevent collision

            if not ignore_secondlayer_checks:
                await extra_import(titleid, new_path, savepairname)

            task = [lambda: fInstance.replacer(new_path, cwd_here, last_N)]
            await task_handler(d_ctx, task, [])
            completed.append(file)
    else:
        async def send_chunk(msg_container: list[discord.Message], chunk: str) -> None:
            if len(msg_container) >= 100:
                raise FileError("Unsupported save!")
            emb = embenc_out.copy()
            emb.title = emb.title.format(savename=savepairname)
            emb.description = emb.description = chunk
            msg = await d_ctx.ctx.send(embed=emb)
            msg_container.append(msg)
            await asyncio.sleep(0.5)

        SPLITVALUE = "SLASH"

        await embed_edit(
            d_ctx.msg, embencinst,
            title_kwargs=dict(
                savename=savepairname
            ),
            description_kwargs=dict(
                splitvalue=SPLITVALUE
            )
        )
        await asyncio.sleep(2)

        msg_container: list[discord.Message] = []
        current_chunk = ""
        for line in files:
            if len(current_chunk) + len(line) + 1 > EMBED_DESC_LIMIT:
                await send_chunk(msg_container, current_chunk)
                current_chunk = ""

            if current_chunk:
                current_chunk += "\n"
            current_chunk += line
        if current_chunk:
            await send_chunk(msg_container, current_chunk)

        opt = UploadOpt(UploadGoogleDriveChoice.SPECIAL, False)
        try:
            uploaded_file_paths = (
                await upload2(
                    d_ctx, local_download_path,
                    max_files=MAX_FILES, sys_files=False, ps_save_pair_upload=False, opt=opt
                )
            )[0]
        finally:
            for msg in msg_container:
                await msg.delete(delay=0.5)

        if opt.method == UploadMethod.DISCORD:
            for save in uploaded_file_paths:
                path = save_get_name(save)
                file = os.path.basename(path)
                file_constructed = file.split(SPLITVALUE)
                if file_constructed[0] == "":
                    file_constructed = file_constructed[1:]
                file_constructed = "/".join(file_constructed)

                if file_constructed not in files:
                    raise FileError("A file uploaded has no match inside the savefile!")

            for save in uploaded_file_paths:
                path = save_get_name(save)
                file = os.path.basename(path)
                file_constructed = file.split(SPLITVALUE)
                if file_constructed[0] == "":
                    file_constructed = file_constructed[1:]
                file_constructed = "/".join(file_constructed)

                last_N = os.path.basename(file_constructed)
                cwd_here = file_constructed.split("/")
                cwd_here = cwd_here[:-1]
                cwd_here = "/".join(cwd_here)
                cwd_here = mount_location + "/" + cwd_here

                new_path = os.path.join(local_download_path, last_N)
                # prevent collision
                if await aiofiles.os.path.exists(new_path):
                    new_folder = os.path.join(local_download_path, generate_random_string(RANDOMSTRING_LENGTH))
                    await aiofiles.os.mkdir(new_folder)
                    new_path = os.path.join(new_folder, last_N)
                await aiofiles.os.rename(path, new_path)

                if not ignore_secondlayer_checks:
                    await extra_import(titleid, new_path, savepairname)

                task = [lambda: fInstance.replacer(new_path, cwd_here, last_N)]
                await task_handler(d_ctx, task, [])
                completed.append(last_N)
                await aiofiles.os.remove(new_path) # remove to decrease chance of collison
        else:
            if not ignore_secondlayer_checks:
                await extra_import(titleid, local_download_path, savepairname)
            task = [lambda: fInstance.upload_folder(mount_location, local_download_path)]
            await task_handler(d_ctx, task, [])
            idx = len(local_download_path) + (local_download_path[-1] != os.path.sep)
            completed.extend([x[idx:] for x in uploaded_file_paths])

    assert len(completed) != 0
    return completed

async def send_final(d_ctx: DiscordContext, file_name: str, zip_dir: str, shared_gd_folderid: str = "", extra_msg: str = "") -> None:
    """Zips path and uploads file through discord or google drive depending on the size."""
    final_file = await zip_pack(zip_dir, file_name)
    final_size = await aiofiles.os.path.getsize(final_file)

    if final_size < BOT_DISCORD_UPLOAD_LIMIT and not shared_gd_folderid:
        try:
            task = [lambda: d_ctx.ctx.send(content=extra_msg, file=discord.File(final_file), reference=d_ctx.msg)]
            await task_handler(d_ctx, task, [])
        except asyncio.TimeoutError:
            raise TimeoutError("TIMED OUT!")
        except aiohttp.ClientError:
            raise FileError("Failed to upload file.")
    else:
        task = [lambda: gdapi.uploadzip(d_ctx.msg, final_file, file_name, shared_gd_folderid)]
        file_url = (await task_handler(d_ctx, task, []))[0]
        emb = embed_construct(
            embgdout, description_kwargs=dict(
                url=file_url, extra_msg=extra_msg
            )
        )
        await d_ctx.ctx.send(embed=emb, reference=d_ctx.msg)

def qr_check(message: discord.Message, ctx: discord.ApplicationContext, max_index: int, exit_val: str = DEFAULT_EXIT_VAL) -> bool:
    if message.author == ctx.author and message.channel == ctx.channel:
        if is_exit(message.content, exit_val):
            return True
        try:
            index = int(message.content)
            return 1 <= index <= max_index
        except ValueError:
            return False
    return False

async def qr_interface_main(d_ctx: DiscordContext, stored_saves: StoredSaves) -> tuple[str, dict[str, dict[str, list[Save]]]]:
    game_desc = ""
    game_msgs = []
    selection = {}
    entries_added = 0

    emb = embgames.copy()

    for game, _ in stored_saves.items():
        game_info = f"\n{entries_added + 1}. {game}"
        if len(game_desc + game_info) <= EMBED_DESC_LIMIT:
            game_desc += game_info
        else:
            emb.description = game_desc
            msg = await d_ctx.ctx.respond(embed=emb)
            game_msgs.append(msg)
            game_desc = game_info
        selection[entries_added] = game
        entries_added += 1
    if game_desc:
        emb.description = game_desc
        msg = await d_ctx.ctx.respond(embed=emb)
        game_msgs.append(msg)

    if entries_added == 0:
        raise WorkspaceError("NO STORED SAVES!")

    try:
        message: discord.Message = await bot.wait_for(
            "message",
            check=lambda message: qr_check(message, d_ctx.ctx, entries_added),
            timeout=OTHER_TIMEOUT
        )
    except asyncio.TimeoutError:
        await clean_msgs(game_msgs)
        raise TimeoutError("TIMED OUT!")

    await message.delete()
    await clean_msgs(game_msgs)

    if is_exit(message.content):
        return "", {}

    game = selection[int(message.content) - 1]
    selected_game = stored_saves.get(game)
    if not selected_game:
        raise WorkspaceError("Could not find game!")
    return game, selected_game

async def run_qr_paginator(d_ctx: DiscordContext, stored_saves: StoredSaves) -> list[Save]:
    while True:
        game, game_dict = await qr_interface_main(d_ctx, stored_saves)
        if not game and not game_dict:
            return []

        pages_list = []
        selection = {}
        entries_added = 0 # no limit
        fields_added = 0 # stays within limit
        emb = embgame.copy()
        emb.title = game

        for titleid, titleid_dict in game_dict.items():
            for savedesc, saves in titleid_dict.items():
                if fields_added == EMBED_FIELD_LIMIT:
                    pages_list.append(emb)
                    emb = emb.copy()
                    emb.clear_fields()
                    fields_added = 0

                emb.add_field(name=titleid, value=f"{entries_added + 1}. {savedesc}")
                selection[entries_added] = saves
                entries_added += 1
                fields_added += 1
        pages_list.append(emb)

        if entries_added == 0:
            raise WorkspaceError("NO STORED SAVES!")

        paginator = pages.Paginator(pages=pages_list, show_disabled=False, timeout=None)
        p_msg = await paginator.respond(d_ctx.ctx.interaction)

        try:
            message: discord.Message = await bot.wait_for(
                "message",
                check=lambda message: qr_check(message, d_ctx.ctx, entries_added, "BACK"),
                timeout=OTHER_TIMEOUT
            )
        except asyncio.TimeoutError:
            await paginator.disable(page=pages_list[0])
            await p_msg.delete()
            raise TimeoutError("TIMED OUT!")

        await message.delete()

        await paginator.disable(page=pages_list[0])
        await p_msg.delete()

        if is_exit(message.content, "BACK"):
            continue

        return selection[int(message.content) - 1]

def embed_construct(
    embed: discord.Embed,
    title_kwargs: dict[str, str] | None = None,
    description_kwargs: dict[str, str] | None = None,
) -> discord.Embed:
    e = embed.copy()
    MARKER = "\u2026"

    if title_kwargs is not None:
        s = e.title.format(**title_kwargs)
        if len(s) > EMBED_TITLE_LIMIT:
            # assume this is caused by the longest kwarg
            # just truncate it and add marker at the end
            k, v = max(title_kwargs.items(), key=lambda x: len(x[1]))
            n = len(s) + len(MARKER) - EMBED_TITLE_LIMIT
            v = v[:len(v) - n] + MARKER
            title_kwargs[k] = v
            s = e.title.format(**title_kwargs)
        e.title = s
    # same as above
    if description_kwargs is not None:
        s = e.description.format(**description_kwargs)
        if len(s) > EMBED_DESC_LIMIT:
            k, v = max(description_kwargs.items(), key=lambda x: len(x[1]))
            n = len(s) + len(MARKER) - EMBED_DESC_LIMIT
            v = v[:len(v) - n] + MARKER
            description_kwargs[k] = v
            s = e.description.format(**description_kwargs)
        e.description = s

    return e

async def embed_edit(
          ctx: discord.ApplicationContext | discord.Message,
          embed: discord.Embed,
          title_kwargs: dict[str, str] | None = None,
          description_kwargs: dict[str, str] | None = None,
          ignore_exc: bool = False
        ) -> None:
    e = embed_construct(embed, title_kwargs, description_kwargs)
    try:
        await ctx.edit(embed=e)
    except (discord.HTTPException, discord.NotFound):
        if not ignore_exc:
            raise

