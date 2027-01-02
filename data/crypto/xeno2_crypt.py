import aiofiles
import os
from data.crypto.common import CustomCrypto as CC
from data.crypto.exceptions import CryptoError
from utils.type_helpers import uint8, uint32

class Crypt_Xeno2:
    SAVE_HEADER_KEY = b"PR]-<Q9*WxHsV8rcW!JuH7k_ug:T5ApX"
    SAVE_HEADER_INITIAL_VALUE = b"_Y7]mD1ziyH#Ar=0"
    SAVE_HEADER_SIZE = 0x80
    DEC_MAGIC = b"#SAV"
    COLLABO_PASSWORD = b"Cardrag0n6a11rot"
    COLLABO_MAGIC = b"xv2_clb"

    @staticmethod
    def collabo_derive_key_iv(salt: bytes) -> tuple[bytes, bytes]:
        password = Crypt_Xeno2.COLLABO_PASSWORD
        buf = bytearray()
        for _ in range(4):
            x = CC.hashlib.sha256(buf + password + salt).digest()
            buf.extend(x)

        key = x
        iv = buf[:16]
        return key, iv

    @staticmethod
    def is_collabo(filepath: str) -> bool:
        return os.path.basename(filepath).lower() == "collabo.dat"

    @staticmethod
    async def decrypt_file(filepath: str) -> None:
        if Crypt_Xeno2.is_collabo(filepath):
            async with CC(filepath, in_place=False) as cc:
                salt = await cc.ext_read(0, 16)
                key, iv = Crypt_Xeno2.collabo_derive_key_iv(salt)
                x = bytearray(await cc.ext_read(16, 256))
                cc.AES.new(key, cc.AES.MODE_CBC, iv=iv).decrypt(x, x)
                try:
                    record = bytes.fromhex(x.decode("ascii"))
                except (UnicodeDecodeError, ValueError):
                    raise CryptoError("Invalid save!")
                size = uint32(record[0x14:0x14 + 4], "little").value
                if size != 0x68:
                    raise CryptoError("Invalid save!")
                await cc.w_stream.write(salt)
                await cc.w_stream.write(record)
            return

        async with CC(filepath) as cc:
            aes_header = cc.AES.new(Crypt_Xeno2.SAVE_HEADER_KEY, cc.AES.MODE_CTR, initial_value=Crypt_Xeno2.SAVE_HEADER_INITIAL_VALUE, nonce=bytes())
            await cc.r_stream.seek(0x20)
            header = bytearray(await cc.r_stream.read(Crypt_Xeno2.SAVE_HEADER_SIZE))
            aes_header.decrypt(header, header)
            if header[5] & 0x4:
                key_off = 0x4C
            else:
                key_off = 0x1C
            key = header[key_off:key_off + 0x20]
            iv = header[(key_off + 0x20):(key_off + 0x20) + 0x10]
            aes = cc.create_ctx_aes(key, cc.AES.MODE_CTR, initial_value=iv, nonce=bytes())

            await cc.w_stream.seek(0x20)
            await cc.w_stream.write(header)
            cc.set_ptr(0x20 + Crypt_Xeno2.SAVE_HEADER_SIZE)
            while await cc.read():
                cc.decrypt(aes)
                await cc.write()

    @staticmethod
    async def encrypt_file(filepath: str) -> None:
        if Crypt_Xeno2.is_collabo(filepath):
            async with CC(filepath, in_place=False) as cc:
                salt = await cc.ext_read(0, 16)
                key, iv = Crypt_Xeno2.collabo_derive_key_iv(salt)
                record = bytearray(await cc.ext_read(16, 128))
                size = uint32(record[0x14:0x14 + 4], "little").value
                if size != 0x68:
                    raise CryptoError("Invalid save!")
                h = cc.xxhash.xxh64(record[0x18:], 0x87A9D7927F5F12D1).digest()[::-1]
                record[0x08:0x08 + 8] = h
                x = bytearray(record.hex().upper().encode())
                cc.AES.new(key, cc.AES.MODE_CBC, iv=iv).encrypt(x, x)
                await cc.w_stream.write(salt)
                await cc.w_stream.write(x)
            return

        async with CC(filepath) as cc:
            aes_header = cc.AES.new(Crypt_Xeno2.SAVE_HEADER_KEY, cc.AES.MODE_CTR, initial_value=Crypt_Xeno2.SAVE_HEADER_INITIAL_VALUE, nonce=bytes())
            md5 = cc.create_ctx_md5()

            await cc.r_stream.seek(0x20)
            header = bytearray(await cc.r_stream.read(Crypt_Xeno2.SAVE_HEADER_SIZE))

            # checksum 8
            chks = uint8(0)
            for i in range(5, cc.size // 0x20):
                await cc.r_stream.seek(i * 0x20)
                b = (await cc.r_stream.read(1))[0]
                chks.value += b
            header[0x1A] = chks.value

            if header[5] & 0x4:
                key_off = 0x4C
            else:
                key_off = 0x1C
            key = header[key_off:key_off + 0x20]
            iv = header[(key_off + 0x20):(key_off + 0x20) + 0x10]
            aes = cc.create_ctx_aes(key, cc.AES.MODE_CTR, initial_value=iv, nonce=bytes())
            cc.set_ptr(0x20 + Crypt_Xeno2.SAVE_HEADER_SIZE)
            while await cc.read():
                cc.encrypt(aes)
                await cc.write()

            # checksums 1-7 calculated over encrypted data
            await Crypt_Xeno2.add_checksums(cc, header)

            aes_header.encrypt(header, header)
            await cc.w_stream.seek(0x20)
            await cc.w_stream.write(header)

            # md5 over encrypted data
            await cc.checksum(md5, 0x20, cc.size)
            await cc.write_checksum(md5, 0x10)

    @staticmethod
    async def check_dec_ps(folderpath: str) -> None:
        files = await CC.obtain_files(folderpath)
        for filepath in files:
            async with aiofiles.open(filepath, "rb") as savegame:
                if Crypt_Xeno2.is_collabo(filepath):
                    off = 0x10
                    magic = Crypt_Xeno2.COLLABO_MAGIC
                else:
                    off = 0x20
                    magic = Crypt_Xeno2.DEC_MAGIC
                await savegame.seek(off)
                magic_ = await savegame.read(len(magic))
            if magic_ != magic:
                await Crypt_Xeno2.decrypt_file(filepath)

    @staticmethod
    async def check_enc_ps(folderpath: str) -> None:
        files = await CC.obtain_files(folderpath)
        for filepath in files:
            async with aiofiles.open(filepath, "rb") as savegame:
                if Crypt_Xeno2.is_collabo(filepath):
                    off = 0x10
                    magic = Crypt_Xeno2.COLLABO_MAGIC
                else:
                    off = 0x20
                    magic = Crypt_Xeno2.DEC_MAGIC
                await savegame.seek(off)
                magic_ = await savegame.read(len(magic))
            if magic_ == magic:
                await Crypt_Xeno2.encrypt_file(filepath)

    @staticmethod
    def reregion_get_new_name(title_id: str) -> str:
        return title_id + "01"

    @staticmethod
    async def add_checksums(cc: CC, header: bytearray) -> None:
        chks = uint8(0)

        # checksum 7
        for i in range(14):
            chks.value += header[0x6 + i]
        header[0x15] = chks.value
        chks.value = 0

        # checksum 6
        for i in range(8):
            chks.value += header[0x1C + (i * 4)]
        header[0x16] = chks.value
        chks.value = 0

        # checksum 5
        for i in range(8):
            chks.value += header[0x4C + (i * 4)]
        header[0x17] = chks.value
        chks.value = 0

        # checksum 4
        for i in range(4):
            chks.value += header[0x3C + (i * 4)]
        header[0x18] = chks.value
        chks.value = 0

        # checksum 3
        for i in range(4):
            chks.value += header[0x6C + (i * 4)]
        header[0x19] = chks.value
        chks.value = 0

        # checksum 2
        for i in range(5, cc.size // 0x20):
            await cc.r_stream.seek(i * 0x20)
            b = (await cc.r_stream.read(1))[0]
            chks.value += b
        header[0x1B] = chks.value
        chks.value = header[0x5]

        # checksum 1
        for i in range(7):
            chks.value += header[0x15 + i]
        header[0x14] = chks.value

