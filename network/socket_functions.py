import asyncio
import json
from typing import Any

from network.exceptions import SocketError
from utils.constants import IP, PORT_CECIE, CECIE_PS5, logger
from utils.conversions import minutes_to_seconds

type Res = dict[str, str | int | list[int]]

class SocketPS:
    """Async functions to mainly interact with cecie."""
    def __init__(self, host: str, port: int, max_connections: int = 16) -> None:
        self.host = host
        self.port = port
        self.semaphore = asyncio.Semaphore(max_connections) # Maximum 16 mounts at once
        self.semaphore_alt = asyncio.Semaphore(max_connections) # For operations that does not need a mount slot
    CONNECTION_TIMEOUT = 30 # seconds
    READ_TIMEOUT = minutes_to_seconds(5)
    async def _send_req(self, payload: bytes, semaphore: asyncio.Semaphore) -> Res:
        writer = None
        try:
            async with semaphore:
                reader, writer = await asyncio.wait_for(asyncio.open_connection(self.host, self.port), timeout=self.CONNECTION_TIMEOUT)
                writer.write(payload)
                await writer.drain()
                response = await asyncio.wait_for(reader.read(1024), timeout=self.READ_TIMEOUT)

        except TimeoutError:
            logger.exception("Timed out while connecting to socket (Cecie)!")
            raise SocketError("Error communicating with socket.")
        except OSError:
            logger.exception(f"An error occured while sending tcp payload (Cecie)!")
            raise SocketError("Error communicating with socket.")

        finally:
            if writer is not None:
                writer.close()
                await writer.wait_closed()

        logger.info(response)
        response: Res = json.loads(response)
        self._check_res_error(response)
        return response

    def _check_res_error(self, res: Res) -> None:
        if res["ResponseType"] == "srInvalid":
            raise SocketError(res["code"])

    @staticmethod
    def _make_payload(request_type: str, params_name: str | None, params: dict[str, Any] | None) -> bytes:
        x = {"RequestType": request_type}
        if params_name and params:
            x[params_name] = params
        return json.dumps(x).encode() + b"\r\n"

    async def test_connection(self) -> None:
        writer = None
        try:
            async with self.semaphore_alt:
                _, writer = await asyncio.wait_for(asyncio.open_connection(self.host, self.port), timeout=self.CONNECTION_TIMEOUT)
        finally:
            if writer is not None:
                writer.close()
                await writer.wait_closed()

    async def socket_dump(self, folder: str, savename: str) -> None:
        payload = self._make_payload(
            "rtDumpSave",
            "dump",
            {
                "saveName": savename,
                "targetFolder": folder,
                "selectOnly": []
            }
        )
        _ = await self._send_req(payload, self.semaphore)

    async def socket_update(self, folder: str, savename: str) -> None:
        payload = self._make_payload(
            "rtUpdateSave",
            "update",
            {
                "saveName": savename,
                "sourceFolder": folder,
                "selectOnly": []
            }
        )
        _ = await self._send_req(payload, self.semaphore)

    async def socket_keyset(self) -> str:
        payload = self._make_payload("rtKeySet", None, None)
        response = await self._send_req(payload, self.semaphore_alt)
        return str(response["keyset"])

    async def socket_createsave(self, folder: str, savename: str, blocks: int, system_blocks: int, format: str) -> None:
        x = {
            "saveName": savename,
            "sourceFolder": folder,
            "blocks": blocks
        }
        if CECIE_PS5:
            x["ppr"] = format == "ppr"
            x["systemBlocks"] = system_blocks
        payload = self._make_payload(
            "rtCreateSave",
            "create",
            x
        )
        _ = await self._send_req(payload, self.semaphore)

    async def socket_decryptsdkey(self, sealed_key: bytes | bytearray) -> bytes:
        payload = self._make_payload(
            "rtDecryptSealedKey",
            "decsdkey",
            {"sealedKey": list(sealed_key)}
        )
        response = await self._send_req(payload, self.semaphore_alt)
        return bytes(json.loads(response["json"]))

C1socket = SocketPS(IP, PORT_CECIE)

