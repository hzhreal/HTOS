import discord
import os
import asyncio
from discord.ext import commands
from discord import Option
from aiogoogle import HTTPError

from data.converter.exceptions import ConverterError
from google_drive.gd_functions import gdapi 
from google_drive.exceptions import GDapiError
from utils.namespaces import Converter
from utils.constants import (
    BASE_ERROR_MSG, SHARED_GD_LINK_DESC, MAX_FILES, ZIPOUT_NAME, COMMAND_COOLDOWN,
    logger
)
from utils.embeds import (
    embTimedOut, emb_conv_upl, emb_conv_choice,
    embCDone1, embCDone2, embCDone3, embconvCompleted
)
from utils.workspace import init_workspace, make_workspace, cleanup_simple
from utils.helpers import (
    error_handling, TimeoutHelper, DiscordContext, UploadOpt, UploadGoogleDriveChoice,
    upload2, send_final, embed_construct, embed_edit
)
from utils.orbis import save_get_name
from utils.extras import completed_print
from utils.exceptions import FileError, WorkspaceError, TaskCancelledError
from utils.instance_lock import INSTANCE_LOCK_global

class Convert(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @discord.slash_command(description="Convert a console savefile to PC or vice versa on supported games that needs converting.")
    @commands.cooldown(1, COMMAND_COOLDOWN, commands.BucketType.user)
    async def convert(
              self,
              ctx: discord.ApplicationContext,
              game: Option(str, choices=[
                  "GTA V", "RDR 2", "BL 3", "TTWL", "XENO 2"
              ], description="Choose what game the savefile belongs to."),
              shared_gd_link: Option(str, description=SHARED_GD_LINK_DESC, default="")
            ) -> None:

        newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED, newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH = init_workspace()
        workspace_folders = [newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED,
                            newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH]
        try: await make_workspace(ctx, workspace_folders, ctx.channel_id)
        except (WorkspaceError, discord.HTTPException): return

        emb = emb_conv_upl.copy()
        emb.title = emb.title.format(game=game)

        opt = UploadOpt(UploadGoogleDriveChoice.STANDARD, True)

        try:
            await ctx.respond(embed=emb)
            msg = await ctx.edit(embed=emb)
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

                emb = embed_construct(
                    emb_conv_choice,
                    title_kwargs=dict(
                        basename=basename
                    ),
                    description_kwargs=dict(
                        j=j, entry_count=entry_count, i=i, batches=batches
                    )
                )
                try:
                    match game:
                        case "GTA V":
                            result = await Converter.Rstar.convert_file_GTAV(savegame)

                        case "RDR 2":
                            result = await Converter.Rstar.convert_file_RDR2(savegame)

                        case "BL 3":
                            helper = TimeoutHelper(embTimedOut)
                            result = await Converter.BL3.convert_file(ctx, helper, savegame, False, emb)

                        case "TTWL":
                            helper = TimeoutHelper(embTimedOut)
                            result = await Converter.BL3.convert_file(ctx, helper, savegame, True, emb)

                        case "XENO 2":
                            result = await Converter.Xeno2.convert_file(savegame)
                except ConverterError as e:
                    await error_handling(ctx, e, workspace_folders, None, None, None)
                    logger.info(f"{e} - {ctx.user.name} - (expected)", exc_info=True)
                    await INSTANCE_LOCK_global.release(ctx.author.id)
                    return
                except Exception as e:
                    await error_handling(ctx, BASE_ERROR_MSG, workspace_folders, None, None, None)
                    logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
                    await INSTANCE_LOCK_global.release(ctx.author.id)
                    return

                ret = True
                if result == "TIMED OUT":
                    emb = embCDone1
                elif result == "ERROR":
                    emb = embCDone2
                else:
                    emb = embed_construct(
                        embCDone3, description_kwargs=dict(
                            result=result, basename=basename, j=j, entry_count=entry_count, i=i, batches=batches
                        )
                    )
                    ret = False
                await embed_edit(msg, emb, ignore_exc=True)

                await asyncio.sleep(1)
                if ret:
                    await cleanup_simple(workspace_folders)
                    await INSTANCE_LOCK_global.release(ctx.author.id)
                    return
                completed.append(basename)
                j += 1

            finished_files = completed_print(completed)

            await embed_edit(
                msg, embconvCompleted,
                description_kwargs=dict(
                    finished_files=finished_files, i=i, batches=batches
                ), ignore_exc=True
            )

            zipname = "savegame_Converted" + f"_{rand_str}" + f"_{i}" + ZIPOUT_NAME[1]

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

            await asyncio.sleep(1)
            i += 1
        await cleanup_simple(workspace_folders)
        await INSTANCE_LOCK_global.release(ctx.author.id)

def setup(bot: commands.Bot) -> None:
    bot.add_cog(Convert(bot))

