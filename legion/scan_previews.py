"""Generate a small JPEG from an inventory-identified source file."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from PIL import Image, ImageOps

CACHE = Path.home() / 'Library/Caches/LEGION Deposit/scan-previews-v1'
ALTERNATE_FILE = Path(__file__).with_name('alternates.json')
ALTERNATES = json.loads(ALTERNATE_FILE.read_text(encoding='utf-8')) if ALTERNATE_FILE.is_file() else {}
FORMATS = {'JPEG', 'TIFF', 'HEIC', 'PDF'}

def preview_path(digest, size):
    if not re.fullmatch('[a-f0-9]{32}', digest) or not isinstance(size, int) or size <= 0:
        raise ValueError('This record has no valid content identifier.')
    return CACHE / digest[:2] / f'{digest}-{size}.jpg'

def locate(scan, drive_root):
    folder, filename, drive_id = scan
    if not filename or Path(filename).name != filename:
        raise ValueError('Invalid inventory filename.')
    paths = [Path(folder) / filename]
    if drive_id in ALTERNATES:
        alternate = Path(ALTERNATES[drive_id][1])
        if alternate != paths[0]:
            paths.append(alternate)
    for rel in paths:
        if not rel.parts or rel.is_absolute() or '..' in rel.parts or rel.parts[0] != 'Meine Ablage':
            continue
        yield drive_root / rel

def render(scan, digest, size, drive_root):
    target = preview_path(digest, size)
    if target.is_file():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    if drive_root is None:
        raise FileNotFoundError('Select a local Drive folder to render this preview.')
    for source in locate(scan, drive_root):
        try:
            if source.stat().st_size != size:
                continue
        except FileNotFoundError:
            continue
        # Read through the app's selected Drive folder. The renderer receives only the
        # exact local bytes that matched the identifier in the inventory.
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            local = Path(tmp) / ('source' + source.suffix)
            checksum = hashlib.md5()
            with source.open('rb') as original, local.open('wb') as copy:
                for chunk in iter(lambda: original.read(1024 * 1024), b''):
                    checksum.update(chunk)
                    copy.write(chunk)
            if checksum.hexdigest() != digest:
                continue
            raw = Path(tmp)/'render.jpg'
            subprocess.run(['/usr/bin/sips','-s','format','jpeg','-s','formatOptions','82',
                            '-Z','384',str(local),'--out',str(raw)],
                           stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=100,check=True)
            with Image.open(raw) as image:
                thumbnail = ImageOps.exif_transpose(image).convert('RGB')
                thumbnail.thumbnail((384,384),Image.Resampling.LANCZOS)
                if min(thumbnail.size)<1:
                    raise ValueError('The source has no renderable image.')
                result = Path(tmp)/'preview.jpg'
                thumbnail.save(result,'JPEG',quality=84,optimize=True)
            os.replace(result,target)
        return target
    raise FileNotFoundError('The inventory file is unavailable on Google Drive or its content has changed.')
