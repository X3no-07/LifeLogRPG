"""Fetch the pinned OFL Noto Sans SC font used only in Web exports."""
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen

URL = ('https://raw.githubusercontent.com/notofonts/noto-cjk/'
       '523d033d6cb47f4a80c58a35753646f5c3608a78/Sans/SubsetOTF/SC/NotoSansSC-Regular.otf')
EXPECTED = 'faa6c9df652116dde789d351359f3d7e5d2285a2b2a1f04a2d7244df706d5ea9'
DEST = Path(__file__).resolve().parent.parent / 'assets/fonts/NotoSansSC-Regular.otf'
if DEST.is_file() and sha256(DEST.read_bytes()).hexdigest() == EXPECTED:
    print('Web font already verified.')
else:
    with urlopen(Request(URL, headers={'User-Agent': 'LifeLogRPG-WebBuild/1.0'}), timeout=60) as response:
        data = response.read(10_000_001)
    if len(data) > 10_000_000 or sha256(data).hexdigest() != EXPECTED:
        raise RuntimeError('Noto Sans SC font failed integrity verification')
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_bytes(data)
    print('Installed verified Noto Sans SC for Web export.')
