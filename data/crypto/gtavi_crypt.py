import aiofiles
import lz4.block
import os
import struct
from dataclasses import dataclass, astuple
from typing import ClassVar, Final

from data.crypto.common import CustomCrypto as CC
from data.crypto.exceptions import CryptoError
from utils.type_helpers import int8, uint32

class Crypt_GTAVI:
    SAVE_KEY = bytes([
        0x76, 0xA1, 0x50, 0x74, 0xD1, 0xDA, 0xEE, 0xA8,
        0x7A, 0x1D, 0x19, 0xEF, 0xAC, 0x61, 0xE8, 0xBA,
        0xB3, 0xCC, 0xE5, 0xA1, 0x96, 0x58, 0xC5, 0xF5,
        0xCB, 0x99, 0x8D, 0x22, 0x61, 0x91, 0x9E, 0xB2
    ])
    INITIAL_COUNTER = bytes([
        0x63, 0x70, 0xED, 0xC3, 0xC5, 0x8A, 0xA5, 0x6E,
        0xAA, 0xC4, 0x55, 0x0B, 0x68, 0x55, 0x6E, 0x06
    ])
    ASAV_ENCRYPTED = 1 << 7
    ASAV_INTEGRITY = 1 << 8
    TAG_SIZE = 32
    JSAV_MAGIC = b"JSAV"
    SUPPORTED_VERSIONS = (1,)

    IGNORE = ("player", "settingsprofilesettings")

    HEADER_MAGIC = uint32(b"ASAV", "little").value
    @dataclass
    class Header:
        magic                  : int
        version                : int
        kind                   : int
        mode                   : int
        flags                  : int
        header_size            : int
        clear_size             : int
        decoded_size           : int
        timestamp              : int
        title                  : bytes
        slot                   : bytes
        checksum               : int
        metadata_tail          : int
        end                    : int
        reserved               : int

        fmt__endianness        : ClassVar[Final[str]] = "<"
        fmt__magic             : ClassVar[Final[str]] = "I"
        fmt__version           : ClassVar[Final[str]] = "I"
        fmt__kind              : ClassVar[Final[str]] = "I"
        fmt__mode              : ClassVar[Final[str]] = "I"
        fmt__flags             : ClassVar[Final[str]] = "I"
        fmt__header_size       : ClassVar[Final[str]] = "I"
        fmt__clear_size        : ClassVar[Final[str]] = "I"
        fmt__decoded_size      : ClassVar[Final[str]] = "I"
        fmt__timestamp         : ClassVar[Final[str]] = "Q"
        fmt__title             : ClassVar[Final[str]] = "256s"
        fmt__slot              : ClassVar[Final[str]] = "56s"
        fmt__checksum          : ClassVar[Final[str]] = "I"
        fmt__metadata_tail     : ClassVar[Final[str]] = "I"
        fmt__end               : ClassVar[Final[str]] = "I"
        fmt__reserved          : ClassVar[Final[str]] = "I"

        fmt                    : ClassVar[Final[str]] = fmt__endianness + \
                                                        fmt__magic + \
                                                        fmt__version + \
                                                        fmt__kind + \
                                                        fmt__mode + \
                                                        fmt__flags + \
                                                        fmt__header_size + \
                                                        fmt__clear_size + \
                                                        fmt__decoded_size + \
                                                        fmt__timestamp + \
                                                        fmt__title + \
                                                        fmt__slot + \
                                                        fmt__checksum + \
                                                        fmt__metadata_tail + \
                                                        fmt__end + \
                                                        fmt__reserved

        sizeof__magic          : ClassVar[Final[int]] = struct.calcsize(fmt__magic)
        sizeof__version        : ClassVar[Final[int]] = struct.calcsize(fmt__version)
        sizeof__kind           : ClassVar[Final[int]] = struct.calcsize(fmt__kind)
        sizeof__mode           : ClassVar[Final[int]] = struct.calcsize(fmt__mode)
        sizeof__flags          : ClassVar[Final[int]] = struct.calcsize(fmt__flags)
        sizeof__header_size    : ClassVar[Final[int]] = struct.calcsize(fmt__header_size)
        sizeof__clear_size     : ClassVar[Final[int]] = struct.calcsize(fmt__clear_size)
        sizeof__decoded_size   : ClassVar[Final[int]] = struct.calcsize(fmt__decoded_size)
        sizeof__timestamp      : ClassVar[Final[int]] = struct.calcsize(fmt__timestamp)
        sizeof__title          : ClassVar[Final[int]] = struct.calcsize(fmt__title)
        sizeof__slot           : ClassVar[Final[int]] = struct.calcsize(fmt__slot)
        sizeof__checksum       : ClassVar[Final[int]] = struct.calcsize(fmt__checksum)
        sizeof__metadata_tail  : ClassVar[Final[int]] = struct.calcsize(fmt__metadata_tail)
        sizeof__end            : ClassVar[Final[int]] = struct.calcsize(fmt__end)
        sizeof__reserved       : ClassVar[Final[int]] = struct.calcsize(fmt__reserved)

        sizeof__self           : ClassVar[Final[int]] = struct.calcsize(fmt)

        offsetof__magic        : ClassVar[Final[int]] = 0
        offsetof__version      : ClassVar[Final[int]] = sizeof__magic
        offsetof__kind         : ClassVar[Final[int]] = offsetof__version + sizeof__version
        offsetof__mode         : ClassVar[Final[int]] = offsetof__kind + sizeof__kind
        offsetof__flags        : ClassVar[Final[int]] = offsetof__mode + sizeof__mode
        offsetof__header_size  : ClassVar[Final[int]] = offsetof__flags + sizeof__flags
        offsetof__clear_size   : ClassVar[Final[int]] = offsetof__header_size + sizeof__header_size
        offsetof__decoded_size : ClassVar[Final[int]] = offsetof__clear_size + sizeof__clear_size
        offsetof__timestamp    : ClassVar[Final[int]] = offsetof__decoded_size + sizeof__decoded_size
        offsetof__title        : ClassVar[Final[int]] = offsetof__timestamp + sizeof__timestamp
        offsetof__slot         : ClassVar[Final[int]] = offsetof__title + sizeof__title
        offsetof__checksum     : ClassVar[Final[int]] = offsetof__slot + sizeof__slot
        offsetof__metadata_tail: ClassVar[Final[int]] = offsetof__checksum + sizeof__checksum
        offsetof__end          : ClassVar[Final[int]] = offsetof__metadata_tail + sizeof__metadata_tail
        offsetof__reserved     : ClassVar[Final[int]] = offsetof__end + sizeof__end

        def __bytes__(self) -> bytes:
            return struct.pack(self.fmt, *astuple(self))

    @staticmethod
    def joaat(data: bytes | bytearray) -> int:
        assert len(data) <= CC.CHUNKSIZE
        h = uint32(0x4BF672ED)
        for b in data:
            char = int8(b).value
            h.value += char
            h.value += (h.value << 10)
            h.value ^= (h.value >> 6)
        h.value += (h.value << 3)
        h.value ^= (h.value >> 11)
        h.value += (h.value << 15)
        return h.value

    @staticmethod
    def pkcs7_pad(data: bytearray, n: int) -> None:
        assert 1 <= n <= 0xFF
        size_1 = len(data)
        size_2 = size_1 + (n - (size_1 % n))
        p = size_2 - size_1
        w = bytes([p] * p)
        data.extend(w)

    @staticmethod
    def _get_trailer_size(header: Header) -> int:
        if header.flags & (Crypt_GTAVI.ASAV_ENCRYPTED | Crypt_GTAVI.ASAV_INTEGRITY):
            s = Crypt_GTAVI.TAG_SIZE
        else:
            s = 0
        return s

    @staticmethod
    async def decrypt_file(filepath: str) -> None:
        if not Crypt_GTAVI.file_check(filepath):
            return

        h = Crypt_GTAVI.Header
        async with CC(filepath) as cc:
            header_buf = await cc.ext_read(0, h.sizeof__self)
            header = h(
                *struct.unpack(h.fmt, header_buf)
            )
            if header.magic != Crypt_GTAVI.HEADER_MAGIC:
                raise CryptoError("Invalid save! Unexpected format.")
            if header.header_size != h.sizeof__self:
                if header.version in Crypt_GTAVI.SUPPORTED_VERSIONS:
                    raise CryptoError("Invalid save!")
                raise CryptoError("Unsupported save!")
            trailer_size = Crypt_GTAVI._get_trailer_size(header)
            if header.end > cc.size or header.end - trailer_size < 0:
                raise CryptoError("Invalid save!")

            decomp_size = header.decoded_size - h.sizeof__self
            chunk_size = header.clear_size - h.sizeof__self
            if decomp_size < 0 or chunk_size < 0:
                raise CryptoError("Invalid save!")
            # cannot stream a single lz4 block
            if decomp_size > cc.CHUNKSIZE or chunk_size > cc.CHUNKSIZE:
                raise CryptoError("Unsupported save!")

            out_size = h.sizeof__self + decomp_size + trailer_size
            if out_size > cc.SAVESIZE_MAX:
                raise CryptoError("Unsupported save!")

            if header.flags & Crypt_GTAVI.ASAV_ENCRYPTED:
                # both header size and trailer size are multiples of AES block size so this is fine
                if header.end % cc.AES.block_size != 0:
                    raise CryptoError("Invalid save!")

                aes = cc.create_ctx_aes(
                    Crypt_GTAVI.SAVE_KEY, cc.AES.MODE_CTR,
                    nonce=bytes(), initial_value=Crypt_GTAVI.INITIAL_COUNTER
                )

                cc.set_ptr(h.sizeof__self)
                while await cc.read(stop_off=header.end - trailer_size):
                    cc.decrypt(aes)
                    await cc.write()

        async with CC(filepath, in_place=False) as cc:
            await cc.copy(0, header.end - trailer_size)
            if header.flags & Crypt_GTAVI.ASAV_ENCRYPTED:
                await cc.pkcs7_pad_post(cc.AES.block_size)
            chunk_size = await cc.w_stream.seek(0, 2) - h.sizeof__self
            if chunk_size > cc.CHUNKSIZE:
                raise CryptoError("Unsupported save!")
            comp = await cc.ext_read(h.sizeof__self, chunk_size)
            await cc.w_stream.truncate(h.sizeof__self)

            try:
                decomp = lz4.block.decompress(comp, uncompressed_size=decomp_size)
            except lz4.block.LZ4BlockError:
                raise CryptoError("Invalid save!")
            if len(decomp) != decomp_size:
                raise CryptoError("Invalid save!")

            await cc.w_stream.seek(h.sizeof__self)
            await cc.w_stream.write(decomp)
            await cc.copy(header.end - trailer_size, header.end)

    @staticmethod
    async def encrypt_file(filepath: str) -> None:
        if not Crypt_GTAVI.file_check(filepath):
            return

        h = Crypt_GTAVI.Header
        async with CC(filepath, in_place=False) as cc:
            header_buf = await cc.ext_read(0, h.sizeof__self)
            header = h(
                *struct.unpack(h.fmt, header_buf)
            )
            if header.magic != Crypt_GTAVI.HEADER_MAGIC:
                raise CryptoError("Invalid save! Unexpected format.")
            if header.header_size != h.sizeof__self:
                if header.version in Crypt_GTAVI.SUPPORTED_VERSIONS:
                    raise CryptoError("Invalid save!")
                raise CryptoError("Unsupported save!")
            trailer_size = Crypt_GTAVI._get_trailer_size(header)
            trailer = await cc.ext_read(cc.size - trailer_size, trailer_size)

            chunk_size = cc.size - h.sizeof__self - trailer_size
            if chunk_size < 0:
                raise CryptoError("Invalid save!")
            if chunk_size > cc.CHUNKSIZE:
                raise CryptoError("Unsupported save!")
            decoded_size = h.sizeof__self + chunk_size
            header.decoded_size = uint32(decoded_size).value
            if decoded_size != header.decoded_size:
                raise CryptoError("Invalid save!")

            chunk = await cc.ext_read(h.sizeof__self, chunk_size)
            chunk = lz4.block.compress(chunk, store_size=False, return_bytearray=True)
            clear_size = h.sizeof__self + len(chunk)
            header.clear_size = uint32(clear_size).value
            if clear_size != header.clear_size:
                raise CryptoError("Invalid save!")

            if header.flags & Crypt_GTAVI.ASAV_ENCRYPTED:
                # len(chunk) can exceed cc.CHUNKSIZE by 16 bytes but that's fine
                Crypt_GTAVI.pkcs7_pad(chunk, cc.AES.block_size)
                cc.AES.new(
                    Crypt_GTAVI.SAVE_KEY, cc.AES.MODE_CTR,
                    nonce=bytes(), initial_value=Crypt_GTAVI.INITIAL_COUNTER
                ).encrypt(chunk, chunk)

            end = h.sizeof__self + len(chunk) + trailer_size
            header.end = uint32(end).value
            if end != header.end:
                raise CryptoError("Invalid save!")
            # but we still enforce cc.SAVESIZE_MAX
            if end > cc.SAVESIZE_MAX:
                raise CryptoError("Unsupported save!")

            header.checksum = 0
            header.checksum = Crypt_GTAVI.joaat(bytes(header))

            await cc.w_stream.write(bytes(header))
            await cc.w_stream.write(chunk)
            await cc.w_stream.write(trailer)
        if not header.flags & Crypt_GTAVI.ASAV_INTEGRITY:
            return

        async with CC(filepath) as cc:
            sha256 = cc.create_ctx_sha256_any(
                H0=0x4710EAAA,
                H1=0x037CCC2C,
                H2=0x6F0951E4,
                H3=0xF47E5CAB,
                H4=0x4336B48A,
                H5=0xD406CCBD,
                H6=0xFFB06142,
                H7=0x3AB12B69,
                length=64
            )
            await cc.checksum(sha256, 0, cc.size - trailer_size)
            h = cc._get_ctx(sha256).obj.digest()
            h = cc.SHA256(
                H0=0x249F1D72,
                H1=0x38AF7FB4,
                H2=0xFB751A8B,
                H3=0x18CC9974,
                H4=0x1983CA88,
                H5=0x9600194A,
                H6=0x1F423665,
                H7=0x81B17751,
                length=64,
                data=h
            ).digest()
            await cc.ext_write(cc.size - trailer_size, h)

    @staticmethod
    async def check_dec_ps(folderpath: str) -> None:
        files = await CC.obtain_files(folderpath)
        files = Crypt_GTAVI.files_check(files)
        for filepath in files:
            async with aiofiles.open(filepath, "rb") as savegame:
                await savegame.seek(Crypt_GTAVI.Header.sizeof__self)
                magic = await savegame.read(len(Crypt_GTAVI.JSAV_MAGIC))
            if magic != Crypt_GTAVI.JSAV_MAGIC:
                await Crypt_GTAVI.decrypt_file(filepath)

    @staticmethod
    async def check_enc_ps(folderpath: str) -> None:
        files = await CC.obtain_files(folderpath)
        files = Crypt_GTAVI.files_check(files)
        for filepath in files:
            async with aiofiles.open(filepath, "rb") as savegame:
                await savegame.seek(Crypt_GTAVI.Header.sizeof__self)
                magic = await savegame.read(len(Crypt_GTAVI.JSAV_MAGIC))
            if magic == Crypt_GTAVI.JSAV_MAGIC:
                await Crypt_GTAVI.encrypt_file(filepath)

    @staticmethod
    def file_check(filepath: str) -> bool:
        filename = os.path.basename(filepath).lower()
        return not filename.startswith(Crypt_GTAVI.IGNORE)

    @staticmethod
    def files_check(files: list[str]) -> list[str]:
        valid = []
        for path in files:
            filename = os.path.basename(path).lower()
            if not filename.startswith(Crypt_GTAVI.IGNORE):
                valid.append(path)
        return valid

