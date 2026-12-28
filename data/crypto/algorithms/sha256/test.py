import sys
from os.path import dirname as dn
rootdir = dn(dn(dn(dn(dn(__file__)))))
sys.path.append(rootdir)

import hashlib
from data.crypto.algorithms.sha256.sha256 import SHA256

BIG_NUMBER = 10_000

if __name__ == "__main__":
    m = {
        b"": bytes.fromhex("E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855")
    }
    for preimage, digest in m.items():
        h = SHA256(data=preimage).digest()
        assert h == digest, f"got {h.hex()}, expected {digest.hex()}"

    preimage = b"HTOS IS COOL!" * BIG_NUMBER
    digest = hashlib.sha256(preimage).digest()
    md5 = SHA256()
    for b in preimage:
        md5.update(bytes([b]))
    h = md5.digest()
    assert h == digest, f"got {h.hex()}, expected {digest.hex()}"

