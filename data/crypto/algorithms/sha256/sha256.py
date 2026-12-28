import struct
from collections.abc import Sequence
from typing import Literal

# first 4 bytes of the fractional parts of the square roots
# of the first 8 primes 2..19
H0 = 0x6A09E667
H1 = 0xBB67AE85
H2 = 0x3C6EF372
H3 = 0xA54FF53A
H4 = 0x510E527F
H5 = 0x9B05688C
H6 = 0x1F83D9AB
H7 = 0x5BE0CD19

# first 4 bytes of the fractional parts of the cube roots
# of the first 64 primes 2..311
K = (
   0x428A2F98, 0x71374491, 0xB5C0FBCF, 0xE9B5DBA5,
   0x3956C25B, 0x59F111F1, 0x923F82A4, 0xAB1C5ED5,
   0xD807AA98, 0x12835B01, 0x243185BE, 0x550C7DC3,
   0x72BE5D74, 0x80DEB1FE, 0x9BDC06A7, 0xC19BF174,
   0xE49B69C1, 0xEFBE4786, 0x0FC19DC6, 0x240CA1CC,
   0x2DE92C6F, 0x4A7484AA, 0x5CB0A9DC, 0x76F988DA,
   0x983E5152, 0xA831C66D, 0xB00327C8, 0xBF597FC7,
   0xC6E00BF3, 0xD5A79147, 0x06CA6351, 0x14292967,
   0x27B70A85, 0x2E1B2138, 0x4D2C6DFC, 0x53380D13,
   0x650A7354, 0x766A0ABB, 0x81C2C92E, 0x92722C85,
   0xA2BFE8A1, 0xA81A664B, 0xC24B8B70, 0xC76C51A3,
   0xD192E819, 0xD6990624, 0xF40E3585, 0x106AA070,
   0x19A4C116, 0x1E376C08, 0x2748774C, 0x34B0BCB5,
   0x391C0CB3, 0x4ED8AA4A, 0x5B9CCA4F, 0x682E6FF3,
   0x748F82EE, 0x78A5636F, 0x84C87814, 0x8CC70208,
   0x90BEFFFA, 0xA4506CEB, 0xBEF9A3F7, 0xC67178F2
)

class SHA256:
    def __init__(
        self,
        H0: int = H0,
        H1: int = H1,
        H2: int = H2,
        H3: int = H3,
        H4: int = H4,
        H5: int = H5,
        H6: int = H6,
        H7: int = H7,
        K: Sequence[int] = K,
        MASK: int = 0xFF_FF_FF_FF,
        endianness: Literal["little", "big", "None"] = "big",
        length: int = 0,
        data: bytes | bytearray | None = None
    ) -> None:
        self._h0 = H0
        self._h1 = H1
        self._h2 = H2
        self._h3 = H3
        self._h4 = H4
        self._h5 = H5
        self._h6 = H6
        self._h7 = H7
        self._K = K
        self._MASK = MASK
        self._fmt = {
            "little": "<",
            "big": ">",
            "None": ""
        }[endianness]

        self._chunk = bytearray()
        self._length = length

        if data is not None:
            self.update(data)

    def _process(self) -> None:
        K = self._K
        M = self._MASK
        fmt = self._fmt
        chunk = self._chunk

        while len(chunk) >= 64:
            w = list(struct.unpack(fmt + "16I", chunk[:64])) + [0] * (64 - 16)
            del chunk[:64]
            for i in range(16, 64):
                x = w[i - 15]
                rotr0 = ( (x >>  7) | (x << (32 -  7)) ) & M
                rotr1 = ( (x >> 18) | (x << (32 - 18)) ) & M
                s0 = rotr0 ^ rotr1 ^ (x >> 3)

                x = w[i - 2]
                rotr0 = ( (x >> 17) | (x << (32 - 17)) ) & M
                rotr1 = ( (x >> 19) | (x << (32 - 19)) ) & M
                s1 = rotr0 ^ rotr1 ^ (x >> 10)

                w[i] = (w[i - 16] + s0 + w[i - 7] + s1) & M

            a = self._h0
            b = self._h1
            c = self._h2
            d = self._h3
            e = self._h4
            f = self._h5
            g = self._h6
            h = self._h7

            for i in range(64):
                rotr0 = ( (e >>  6) | (e << (32 -  6)) ) & M
                rotr1 = ( (e >> 11) | (e << (32 - 11)) ) & M
                rotr2 = ( (e >> 25) | (e << (32 - 25)) ) & M
                s1 = rotr0 ^ rotr1 ^ rotr2

                ch = (e & f) ^ ((e ^ M) & g)
                t1 = (h + s1 + ch + K[i] + w[i]) & M

                rotr0 = ( (a >>  2) | (a << (32 -  2)) ) & M
                rotr1 = ( (a >> 13) | (a << (32 - 13)) ) & M
                rotr2 = ( (a >> 22) | (a << (32 - 22)) ) & M
                s0 = rotr0 ^ rotr1 ^ rotr2

                maj = (a & b) ^ (a & c) ^ (b & c)
                t2 = (s0 + maj) & M

                h = g
                g = f
                f = e
                e = (d + t1) & M
                d = c
                c = b
                b = a
                a = (t1 + t2) & M

            self._h0 = (self._h0 + a) & M
            self._h1 = (self._h1 + b) & M
            self._h2 = (self._h2 + c) & M
            self._h3 = (self._h3 + d) & M
            self._h4 = (self._h4 + e) & M
            self._h5 = (self._h5 + f) & M
            self._h6 = (self._h6 + g) & M
            self._h7 = (self._h7 + h) & M

    def update(self, data: bytes | bytearray) -> None:
        self._chunk.extend(data)
        self._length = (self._length + len(data)) & 0xFF_FF_FF_FF_FF_FF_FF_FF

        self._process()

    def digest(self) -> bytes:
        # we do the pre-processing part now since we are at the end of the stream
        l = (self._length * 8) & 0xFF_FF_FF_FF_FF_FF_FF_FF
        self._chunk.append(0b10000000)
        r = len(self._chunk) & 0x3F # % 64
        if r > 56:
            k = (64 - r) + 56
        else:
            k = 56 - r
        self._chunk.extend(bytes(k))
        self._chunk.extend(struct.pack(self._fmt + "Q", l))

        self._process()
        return struct.pack(
            self._fmt + "8I",
            self._h0 & 0xFF_FF_FF_FF,
            self._h1 & 0xFF_FF_FF_FF,
            self._h2 & 0xFF_FF_FF_FF,
            self._h3 & 0xFF_FF_FF_FF,
            self._h4 & 0xFF_FF_FF_FF,
            self._h5 & 0xFF_FF_FF_FF,
            self._h6 & 0xFF_FF_FF_FF,
            self._h7 & 0xFF_FF_FF_FF,
        )

