import discord
import asyncio
import os
import shutil
import aiofiles.os
from discord.ext import commands
from discord import Option
from aiogoogle import HTTPError
from network.socket_functions import C1socket
from network.ftp_functions import FTPps
from network.exceptions import SocketError, FTPError
from google_drive.gd_functions import gdapi
from google_drive.exceptions import GDapiError
from data.crypto.helpers import extra_import
from data.crypto.exceptions import CryptoError
from data.cheats.quickcodes import QuickCodes
from data.cheats.exceptions import QuickCheatsError, QuickCodesError
from utils.constants import (
    IP, PORT_FTP, PS_UPLOADDIR, MAX_FILES, BOT_DISCORD_UPLOAD_LIMIT, BASE_ERROR_MSG,
    ZIPOUT_NAME, PS_ID_DESC, SHARED_GD_LINK_DESC, CON_FAIL, CON_FAIL_MSG, COMMAND_COOLDOWN,
    SCE_SYS_NAME, PARAM_NAME, MOUNT_LOCATION, IGNORE_SECONDLAYER_DESC,
    logger
)
from utils.embeds import (
    emb_upl_savegame, embTimedOut, working_emb, embExit,
    embresb, embresbs, embRdone, embLoading, embApplied,
    embqcCompleted, embchLoading, embzip1, embc_bulk, embCRdone_bulk
)
from utils.workspace import init_workspace, make_workspace, cleanup, cleanup_simple, list_stored_saves
from utils.helpers import (
    DiscordContext, psusername, upload2, error_handling, TimeoutHelper, send_final,
    run_qr_paginator, UploadGoogleDriveChoice, UploadOpt, task_handler,
    download_attachment, embed_construct, embed_edit
)
from utils.orbis import (
    SaveBatch, SaveFile,
    sfo_ctx_create, sfo_ctx_write, sfo_ctx_get_format, sfo_format_has_bin, sfo_format_get_console, obtainCUSA,
    sfo_ctx_get_system_blocks, validate_savedirname, validate_savedirname_path, sfo_ctx_patch_blocks, resign,
    fix_pfs_auth_code_info, save_get_name, save_change_dirname_many
)
from utils.exceptions import PSNIDError
from utils.namespaces import Cheats
from utils.extras import completed_print
from utils.exceptions import FileError, OrbisError, WorkspaceError, TaskCancelledError
from utils.instance_lock import INSTANCE_LOCK_global
from utils.zip_archive import zip_unpack, zip_unpack_sfo

class Quick(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    quick_group = discord.SlashCommandGroup("quick")

    @quick_group.command(description="Resign pre stored saves.")
    @commands.cooldown(1, COMMAND_COOLDOWN, commands.BucketType.user)
    async def resign(
              self,
              ctx: discord.ApplicationContext,
              playstation_id: Option(str, description=PS_ID_DESC, default=""),
              shared_gd_link: Option(str, description=SHARED_GD_LINK_DESC, default="")
            ) -> None:
        newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED, newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH = init_workspace()
        workspace_folders = [newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED,
                            newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH]
        try: await make_workspace(ctx, workspace_folders, ctx.channel_id)
        except (WorkspaceError, discord.HTTPException): return
        C1ftp = FTPps(IP, PORT_FTP, PS_UPLOADDIR, newDOWNLOAD_DECRYPTED, newUPLOAD_DECRYPTED, newUPLOAD_ENCRYPTED,
                    newDOWNLOAD_ENCRYPTED, newPARAM_PATH, newKEYSTONE_PATH, newPNG_PATH)
        mount_paths = []

        msg = ctx

        try:
            user_id = await psusername(ctx, playstation_id)
            await asyncio.sleep(0.5)
            shared_gd_folderid = await gdapi.parse_sharedfolder_link(shared_gd_link)
            msg = await ctx.edit(embed=working_emb)
            msg = await ctx.fetch_message(msg.id) # fetch for paginator.edit()
            d_ctx = DiscordContext(ctx, msg)
            stored_saves = await list_stored_saves()
            saves = await run_qr_paginator(d_ctx, stored_saves)
        except (PSNIDError, WorkspaceError, TimeoutError, GDapiError) as e:
            await error_handling(msg, e, workspace_folders, None, None, None)
            logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return
        except Exception as e:
            await error_handling(msg, BASE_ERROR_MSG, workspace_folders, None, None, None)
            logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return

        if not saves:
            await embed_edit(msg, embExit, ignore_exc=True)
            await cleanup_simple(workspace_folders)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return

        entry = []
        batch = SaveBatch(C1ftp, C1socket, user_id, entry, mount_paths, newDOWNLOAD_ENCRYPTED)
        savefile = SaveFile("", batch)

        saves_dst = save_change_dirname_many(saves, newUPLOAD_ENCRYPTED)
        try:
            for src, dst in zip(saves, saves_dst):
                for s, d in zip(src, dst):
                    shutil.copyfile(s, d)
                entry.append(dst)

            await batch.construct()

            i = 1
            for save in batch:
                savefile.save = save
                await savefile.construct()

                emb = embed_construct(
                    embresb, description_kwargs=dict(
                        savename=savefile.savename, i=i, savecount=batch.savecount
                    )
                )
                tasks = [
                    savefile.dump,
                    savefile.resign
                ]
                await task_handler(d_ctx, tasks, [emb])

                await embed_edit(
                    msg, embresbs,
                    description_kwargs=dict(
                        savename=savefile.savename, id=playstation_id or user_id, i=i, savecount=batch.savecount
                    ), ignore_exc=True
                )
                i += 1
        except (SocketError, FTPError, OrbisError, OSError, TaskCancelledError) as e:
            status = "expected"
            if isinstance(e, OSError) and e.errno in CON_FAIL:
                e = CON_FAIL_MSG
            elif isinstance(e, OSError):
                e = BASE_ERROR_MSG
                status = "unexpected"
            elif isinstance(e, OrbisError):
                logger.error(f"There are invalid save(s) in {saves}") # If OrbisError is raised you have stored an invalid save

            await error_handling(msg, e, workspace_folders, batch.uploaded_files, mount_paths, C1ftp)
            if status == "expected":
                logger.info(f"{e} - {ctx.user.name} - ({status})", exc_info=True)
            else:
                logger.exception(f"{e} - {ctx.user.name} - ({status})")
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return
        except Exception as e:
            await error_handling(msg, BASE_ERROR_MSG, workspace_folders, batch.uploaded_files, mount_paths, C1ftp)
            logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return

        await embed_edit(
            msg, embRdone,
            description_kwargs=dict(
                printed=batch.printed, id=playstation_id or user_id
            ), ignore_exc=True
        )

        zipname = ZIPOUT_NAME[0] + f"_{batch.rand_str}_1" + ZIPOUT_NAME[1]

        try:
            await send_final(d_ctx, zipname, C1ftp.download_encrypted_path, shared_gd_folderid)
        except (GDapiError, discord.HTTPException, TaskCancelledError, FileError, TimeoutError) as e:
            if isinstance(e, discord.HTTPException):
                e = BASE_ERROR_MSG
            await error_handling(msg, e, workspace_folders, batch.uploaded_files, mount_paths, C1ftp)
            logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return
        except Exception as e:
            await error_handling(msg, BASE_ERROR_MSG, workspace_folders, batch.uploaded_files, mount_paths, C1ftp)
            logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return

        await cleanup(C1ftp, workspace_folders, batch.uploaded_files, mount_paths)
        await INSTANCE_LOCK_global.release(ctx.author.id)

    @quick_group.command(description="Create a save using a provided folder uploaded as a ZIP file.")
    @commands.cooldown(1, COMMAND_COOLDOWN, commands.BucketType.user)
    async def createsave(
              self,
              ctx: discord.ApplicationContext,
              playstation_id: Option(str, description=PS_ID_DESC, default=""),
              shared_gd_link: Option(str, description=SHARED_GD_LINK_DESC, default=""),
              ignore_secondlayer_checks: Option(bool, description=IGNORE_SECONDLAYER_DESC, default=False)
            ) -> None:

        newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED, newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH = init_workspace()
        workspace_folders = [newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED,
                            newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH]
        try: await make_workspace(ctx, workspace_folders, ctx.channel_id)
        except (WorkspaceError, discord.HTTPException): return
        C1ftp = FTPps(IP, PORT_FTP, PS_UPLOADDIR, newDOWNLOAD_DECRYPTED, newUPLOAD_DECRYPTED, newUPLOAD_ENCRYPTED,
                    newDOWNLOAD_ENCRYPTED, newPARAM_PATH, newKEYSTONE_PATH, newPNG_PATH)

        msg = ctx

        try:
            user_id = await psusername(ctx, playstation_id)
            await asyncio.sleep(0.5)
            shared_gd_folderid = await gdapi.parse_sharedfolder_link(shared_gd_link)
            msg = await ctx.edit(embed=embzip1)
            msg = await ctx.fetch_message(msg.id) # use message id instead of interaction token, this is so our command can last more than 15 min
            d_ctx = DiscordContext(ctx, msg) # this is for passing into functions that need both

            # download archives
            opt = UploadOpt(UploadGoogleDriveChoice.STANDARD, True)
            uploaded_file_paths = await upload2(
                d_ctx, newUPLOAD_ENCRYPTED,
                max_files=MAX_FILES, sys_files=False, ps_save_pair_upload=False,
                opt=opt
            )

            # populate sfo data
            archives: list[tuple[str, str, str, str, int]] = [] # (path, format, title id, savename, system_blocks)
            for entry in uploaded_file_paths:
                for archive in entry:
                    archive = save_get_name(archive)
                    # grab and validate savename
                    sfo_path = await zip_unpack_sfo(archive, newPARAM_PATH)
                    sfo = await sfo_ctx_create(sfo_path)
                    format = sfo_ctx_get_format(sfo)
                    title_id = obtainCUSA(sfo)
                    savename = sfo.get_param_value("SAVEDATA_DIRECTORY")
                    validate_savedirname(savename)
                    if sfo_format_has_bin(format):
                        validate_savedirname_path(savename + ".bin")
                    else:
                        validate_savedirname_path(savename)
                    system_blocks = sfo_ctx_get_system_blocks(sfo, format)
                    archives.append(
                        (archive, format, title_id, savename, system_blocks)
                    )

            # divide into batches to deal with dupe output saves
            # for this to behave the same on case sensitive and case insensitive filesystems
            # make batch dupe check condition case-insensitive
            inp = archives
            archive_batches: list[list[tuple[str, str, str, str, int]]] = []
            cur_batch: list[tuple[str, str, str, str, int]] = []
            next_batch: list[tuple[str, str, str, str, int]] = []
            cur_batch_map: set[tuple[str, str]] = set() # (title_id, savename.lower())
            i = 0
            while len(inp) != 0:
                if i == len(inp):
                    archive_batches.append(cur_batch)
                    cur_batch = []
                    inp = next_batch
                    next_batch = []
                    cur_batch_map = set()
                    i = 0
                    continue
                archive, format, title_id, savename, system_blocks = inp[i]
                if (title_id, savename.lower()) in cur_batch_map:
                    next_batch.append((archive, format, title_id, savename, system_blocks))
                    i += 1
                    continue
                cur_batch.append((archive, format, title_id, savename, system_blocks))
                cur_batch_map.add((title_id, savename.lower()))
                i += 1
        except HTTPError as e:
            err = gdapi.get_err_str_HTTPERROR(e)
            await error_handling(msg, err, workspace_folders, None, None, None)
            logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return
        except (PSNIDError, TimeoutError, GDapiError, FileError, TaskCancelledError, OrbisError) as e:
            await error_handling(msg, e, workspace_folders, None, None, None)
            logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return
        except Exception as e:
            await error_handling(msg, BASE_ERROR_MSG, workspace_folders, None, None, None)
            logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return

        batches = len(archive_batches)
        i = 1
        for batch in archive_batches:
            mount_paths = []
            uploaded_file_paths = []
            savenames = []

            savecount = len(batch)
            j = 1
            for archive, format, title_id, savename, system_blocks in batch:
                savenames.append(savename)
                try:
                    # unzip archive
                    saveblocks, sysblocks = await zip_unpack(archive, newUPLOAD_DECRYPTED, format, system_blocks)

                    # process sfo (there are no duplicate entries in archive, no need to grab savename and title_id again)
                    sfo_path = os.path.join(newUPLOAD_DECRYPTED, SCE_SYS_NAME, PARAM_NAME)
                    sfo = await sfo_ctx_create(sfo_path)
                    sfo_ctx_patch_blocks(sfo, format, saveblocks, sysblocks)
                    resign(sfo, user_id)
                    await sfo_ctx_write(sfo, sfo_path)

                    # perform second layer checks
                    if not ignore_secondlayer_checks:
                        await extra_import(title_id, newDOWNLOAD_DECRYPTED, savename)

                    # createsave
                    await embed_edit(
                        msg, embc_bulk,
                        description_kwargs=dict(
                            savename=savename, j=j, savecount=savecount, i=i, batches=batches
                        ), ignore_exc=True
                    )

                    rand_str = os.path.basename(newUPLOAD_DECRYPTED)
                    temp_savename = savename + f"_{rand_str}"
                    mount_location_new = MOUNT_LOCATION + "/" + rand_str
                    location_to_scesys = mount_location_new + f"/{SCE_SYS_NAME}"

                    uploaded_file_paths.append(temp_savename)
                    if has_bin := sfo_format_has_bin(format):
                        uploaded_file_paths.append(temp_savename + ".bin")
                    task = [lambda: C1socket.socket_createsave(PS_UPLOADDIR, temp_savename, saveblocks, sysblocks, format)]
                    await task_handler(d_ctx, task, [])

                    mount_paths.append(mount_location_new)
                    tasks = [
                        # now mount save and get ready to upload files to it
                        lambda: C1ftp.make1(mount_location_new),
                        lambda: C1ftp.make1(location_to_scesys),
                        # dump
                        lambda: C1socket.socket_dump(mount_location_new, temp_savename),
                        # upload
                        lambda: C1ftp.upload_folder(mount_location_new, newUPLOAD_DECRYPTED),
                        lambda: C1socket.socket_update(mount_location_new, temp_savename)
                    ]
                    await task_handler(d_ctx, tasks, [])

                    # save is ready, delete unpacked archive
                    shutil.rmtree(newUPLOAD_DECRYPTED)
                    await aiofiles.os.mkdir(newUPLOAD_DECRYPTED)

                    # make paths for save
                    console = sfo_format_get_console(format)
                    save_dirs = os.path.join(newDOWNLOAD_ENCRYPTED, console, "SAVEDATA", user_id, title_id)
                    await aiofiles.os.makedirs(save_dirs, exist_ok=True)

                    # download save at real filename path
                    savepath = os.path.join(save_dirs, savename)
                    tasks = [lambda: C1ftp.download_file_streamed(PS_UPLOADDIR + "/" + temp_savename, savepath)]
                    if has_bin:
                        tasks.append(lambda: C1ftp.download_file_streamed(PS_UPLOADDIR + "/" + temp_savename + ".bin", savepath + ".bin"))
                    await task_handler(d_ctx, tasks, [])
                    if console == "PS4":
                        await fix_pfs_auth_code_info(savepath)
                    j += 1
                except (SocketError, FTPError, OSError, OrbisError, TaskCancelledError, FileError, CryptoError) as e:
                    status = "expected"
                    if isinstance(e, OSError) and e.errno in CON_FAIL:
                        e = CON_FAIL_MSG
                    elif isinstance(e, OSError):
                        e = BASE_ERROR_MSG
                        status = "unexpected"
                    await error_handling(msg, e, workspace_folders, uploaded_file_paths, mount_paths, C1ftp)
                    if status == "expected":
                        logger.info(f"{e} - {ctx.user.name} - ({status})", exc_info=True)
                    else:
                        logger.exception(f"{e} - {ctx.user.name} - ({status})")
                    await INSTANCE_LOCK_global.release(ctx.author.id)
                    return
                except Exception as e:
                    await error_handling(msg, BASE_ERROR_MSG, workspace_folders, uploaded_file_paths, mount_paths, C1ftp)
                    logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
                    await INSTANCE_LOCK_global.release(ctx.author.id)
                    return

            await embed_edit(
                msg, embCRdone_bulk,
                description_kwargs=dict(
                    printed=completed_print(savenames), id=playstation_id or user_id, i=i, batches=batches
                ), ignore_exc=True
            )

            zipname = ZIPOUT_NAME[0] + f"_{rand_str}_1" + ZIPOUT_NAME[1]

            try:
                await send_final(d_ctx, zipname, newDOWNLOAD_ENCRYPTED, shared_gd_folderid)

                # clean output batch since we pass newDOWNLOAD_ENCRYPTED to send_final
                shutil.rmtree(newDOWNLOAD_ENCRYPTED)
                await aiofiles.os.mkdir(newDOWNLOAD_ENCRYPTED)
            except (GDapiError, discord.HTTPException, TaskCancelledError, FileError, TimeoutError) as e:
                if isinstance(e, discord.HTTPException):
                    e = BASE_ERROR_MSG
                await error_handling(msg, e, workspace_folders, uploaded_file_paths, mount_paths, C1ftp)
                logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
                await INSTANCE_LOCK_global.release(ctx.author.id)
                return
            except Exception as e:
                await error_handling(msg, BASE_ERROR_MSG, workspace_folders, uploaded_file_paths, mount_paths, C1ftp)
                logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
                await INSTANCE_LOCK_global.release(ctx.author.id)
                return

            await cleanup(C1ftp, None, uploaded_file_paths, mount_paths)
            i += 1
        await cleanup_simple(workspace_folders)
        await INSTANCE_LOCK_global.release(ctx.author.id)

    @quick_group.command(description="Apply save wizard quick codes to your save.")
    @commands.cooldown(1, COMMAND_COOLDOWN, commands.BucketType.user)
    async def codes(
              self,
              ctx: discord.ApplicationContext,
              codes: str,
              shared_gd_link: Option(str, description=SHARED_GD_LINK_DESC, default="")
            ) -> None:

        newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED, newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH = init_workspace()
        workspace_folders = [newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED,
                            newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH]
        try: await make_workspace(ctx, workspace_folders, ctx.channel_id)
        except (WorkspaceError, discord.HTTPException): return

        opt = UploadOpt(UploadGoogleDriveChoice.STANDARD, True)

        try:
            await ctx.respond(embed=emb_upl_savegame)
            msg = await ctx.edit(embed=emb_upl_savegame)
            msg = await ctx.fetch_message(msg.id)
            d_ctx = DiscordContext(ctx, msg)
            shared_gd_folderid = await gdapi.parse_sharedfolder_link(shared_gd_link)
            uploaded_file_paths = await upload2(
                d_ctx, newUPLOAD_DECRYPTED,
                max_files=MAX_FILES, sys_files=False, ps_save_pair_upload=False,
                opt=opt
            )
        except HTTPError as e:
            err = gdapi.get_err_str_HTTPERROR(e)
            await error_handling(msg, err, workspace_folders, None, None, None)
            logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return
        except (TimeoutError, GDapiError, FileError, TaskCancelledError) as e:
            await error_handling(msg, e, workspace_folders, None, None, None)
            logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return
        except Exception as e:
            await error_handling(msg, BASE_ERROR_MSG, workspace_folders, None, None, None)
            logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return

        batches = len(uploaded_file_paths)

        i = 1
        for entry in uploaded_file_paths:
            entry_count = len(entry)
            completed = []
            dname = os.path.dirname(save_get_name(entry[0]))
            out_path = dname
            rand_str = os.path.basename(dname)

            j = 1
            for savegame in entry:
                savegame = save_get_name(savegame)
                basename = os.path.basename(savegame)

                await embed_edit(
                    msg, embLoading,
                    description_kwargs=dict(
                        basename=basename, j=j, entry_count=entry_count, i=i, batches=batches
                    ), ignore_exc=True
                )

                try:
                    async with QuickCodes(savegame, codes) as qc:
                        await qc.apply_code()
                except QuickCodesError as e:
                    e = f"**{str(e)}**" + "\nThe code has to work on all the savefiles you uploaded!"
                    await error_handling(msg, e, workspace_folders, None, None, None)
                    logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
                    await INSTANCE_LOCK_global.release(ctx.author.id)
                    return
                except Exception as e:
                    await error_handling(msg, BASE_ERROR_MSG, workspace_folders, None, None, None)
                    logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
                    await INSTANCE_LOCK_global.release(ctx.author.id)
                    return

                await embed_edit(
                    msg, embApplied,
                    description_kwargs=dict(
                        basename=basename, j=j, entry_count=entry_count, i=i, batches=batches
                    ), ignore_exc=True
                )

                completed.append(basename)
                j += 1

            finished_files = completed_print(completed)

            await embed_edit(
                msg, embqcCompleted,
                description_kwargs=dict(
                    finished_files=finished_files, i=i, batches=batches
                ), ignore_exc=True
            )

            zipname = "savegame_CodeApplied" + f"_{rand_str}" + f"_{i}" + ZIPOUT_NAME[1]

            try:
                await send_final(d_ctx, zipname, out_path, shared_gd_folderid)
            except (GDapiError, discord.HTTPException, TaskCancelledError, FileError, TimeoutError) as e:
                if isinstance(e, discord.HTTPException):
                    e = BASE_ERROR_MSG
                await error_handling(msg, e, workspace_folders, None, None, None)
                logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
                await INSTANCE_LOCK_global.release(ctx.author.id)
                return
            except Exception as e:
                await error_handling(msg, BASE_ERROR_MSG, workspace_folders, None, None, None)
                logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
                await INSTANCE_LOCK_global.release(ctx.author.id)
                return

            i += 1
        await cleanup_simple(workspace_folders)
        await INSTANCE_LOCK_global.release(ctx.author.id)

    @quick_group.command(description="Add cheats to your save.")
    @commands.cooldown(1, COMMAND_COOLDOWN, commands.BucketType.user)
    async def cheats(self, ctx: discord.ApplicationContext, game: Option(str, choices=["GTA V", "RDR 2"]), savefile: discord.Attachment) -> None:
        newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED, newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH = init_workspace()
        workspace_folders = [newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED,
                            newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH]
        try: await make_workspace(ctx, workspace_folders, ctx.channel_id, skip_gd_check=True)
        except (WorkspaceError, discord.HTTPException): return

        emb = embed_construct(embchLoading, description_kwargs=dict(game=game))
        try:
            await ctx.respond(embed=emb)
            msg = await ctx.edit(embed=emb)
            msg = await ctx.fetch_message(msg.id)
        except discord.HTTPException as e:
            logger.info(e, exc_info=True)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return

        if savefile.size > BOT_DISCORD_UPLOAD_LIMIT:
            e = "File size is too large!" # may change in the future when a game with larger savefile sizes are implemented
            await error_handling(msg, e, workspace_folders, None, None, None)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return

        helper = TimeoutHelper(embTimedOut)

        try:
            savegame = await download_attachment(savefile, newUPLOAD_DECRYPTED)

            match game:
                case "GTA V":
                    platform = await Cheats.GTAV.init_savefile(savegame)
                    stats = await Cheats.GTAV.fetch_stats(savegame, platform)
                    embLoaded = Cheats.GTAV.loaded_embed(stats)
                    await msg.edit(embed=embLoaded, view=Cheats.GTAV.CheatsButton(ctx, helper, savegame, platform))
                case "RDR 2":
                    platform = await Cheats.RDR2.init_savefile(savegame)
                    stats = await Cheats.RDR2.fetch_stats(savegame, platform)
                    embLoaded = Cheats.RDR2.loaded_embed(stats)
                    await msg.edit(embed=embLoaded, view=Cheats.RDR2.CheatsButton(ctx, helper, savegame, platform))
            await helper.await_done()

            await ctx.send(file=discord.File(savegame), reference=msg)
        except QuickCheatsError as e:
            await error_handling(msg, e, workspace_folders, None, None, None)
            logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return
        except Exception as e:
            await error_handling(msg, BASE_ERROR_MSG, workspace_folders, None, None, None)
            logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return

        await cleanup_simple(workspace_folders)
        await INSTANCE_LOCK_global.release(ctx.author.id)

def setup(bot: commands.Bot) -> None:
    bot.add_cog(Quick(bot))

