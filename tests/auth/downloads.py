"""Test inputs fetched at test time, never committed: public-domain NASA portraits and freely licensed
Piper voices. Each is checked by SHA-256 and kept in `JARVIS_TEST_CACHE`."""

from __future__ import annotations

import hashlib
import os
import urllib.request
from pathlib import Path

# NASA still images are generally not copyrighted (https://www.nasa.gov/nasa-brand-center/images-and-media/).
# SAME_1 and SAME_2 show one person five years apart; OTHER shows someone else.
_NASA = "https://images-assets.nasa.gov/image/{0}/{0}~medium.jpg"
SAME_1 = (_NASA.format("s87-45893"), "78701f683c563df2f20e28e4d0960534c02585ee6e061c28221b27b33205f9a0")
SAME_2 = (_NASA.format("S92-40463"), "8510da6b60000ab49ea7e9ffe281cf3565517fe1522694089c28c2b8a113a089")
OTHER = (_NASA.format("S84-37256"), "5a9b7a2729e766ec9fa4a8899d51d0ff0385a44b02f018427720f33b57d1923e")

# Model cards: joe CC0; norman, ljspeech, kristin and john public-domain datasets; cori (British) CC BY 4.0.
_VOICES = "https://huggingface.co/rhasspy/piper-voices/resolve/6992629d6fdfcf57cbf19cae34e747a532a390f6/en"
_PIPER = _VOICES + "/en_US/{0}/medium/en_US-{0}-medium.onnx{1}"
_CORI = _VOICES + "/en_GB/cori/medium/en_GB-cori-medium.onnx"
VOICES = {
    "joe": (
        (_PIPER.format("joe", ""), "abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2"),
        (_PIPER.format("joe", ".json"), "9b91a652090ffa8a49e36569afa9acc8ead2b3a22a950e8e6ca11914f3e85d56"),
    ),
    "norman": (
        (_PIPER.format("norman", ""), "b9739443232a80a59c7d18810dd856899bf16a7964725f5ab81ea49b1351cb71"),
        (_PIPER.format("norman", ".json"), "6c2db7f558a4a8deb9fe822583c1c5105f6c4e834dd0f9de8ad17a888ee9fe1d"),
    ),
    "ljspeech": (
        (_PIPER.format("ljspeech", ""), "6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22"),
        (_PIPER.format("ljspeech", ".json"), "141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860"),
    ),
    "kristin": (
        (_PIPER.format("kristin", ""), "5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4"),
        (_PIPER.format("kristin", ".json"), "5681426d4aead22195de70531eeeeddb46493cfaffc5764b2ea3db73428b651c"),
    ),
    "john": (
        (_PIPER.format("john", ""), "789c6c875726e627ddee93d51d8727859abe9c091c3d141591f4b83c2072e988"),
        (_PIPER.format("john", ".json"), "af60f177b6b550f3d7a302720c0fb89e7f94a82b5dca464775ef63b1c69ba09a"),
    ),
    "cori": (
        (_CORI, "2e0a55e140de672aa19b182602b407607bd2e6c35fc6020c0b1516053c02e995"),
        (_CORI + ".json", "7204f5ead17759278419129290e51ebb414f09f7ac6cd0e567532592956bbbac"),
    ),
}


def fetch(source: tuple[str, str], name: str) -> Path:
    url, expected = source
    folder = Path(os.environ["JARVIS_TEST_CACHE"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
        return path
    request = urllib.request.Request(url, headers={"User-Agent": "jarvis-tests"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    assert hashlib.sha256(data).hexdigest() == expected, f"{name} is not the expected file"
    path.write_bytes(data)
    return path
