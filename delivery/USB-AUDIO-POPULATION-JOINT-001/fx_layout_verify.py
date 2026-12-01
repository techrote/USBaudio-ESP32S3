"""Offline FX image-path witness. No device access; temporary layout only."""
import argparse, hashlib, io, json, re, tempfile, zipfile
from pathlib import Path

SOURCE = 'a2a1e172adaf7cc57eb27d408bbe761743f9bc58'
OWNER = (15376040519, '82000041373a6387ae08f9cd3d59e97bfb713f36cf974d0403e338ba59de2c34')
PINS = {
    5: (15374301381, 'b0c14661d2a9dd80d2787ceb75ae4a79d2fa8b3f18bf9aadad3dffe450709b0b', '7eac4bee8284a316c1df51a108c8309b3381284375f950356da59578ea759232'),
    6: (15374661408, 'df03b66ff79fc1f123829a84611a33e1060689fa60cdee32910a6aaab544a629', 'e3bd1d4ccce8cf522d343a724d28ceefd0700f1f1b740aaac46f6110915edaf1'),
    7: (15375455588, '300f6ba8f3571f6d933454281428c65f24621e5e7700107844421986c724ae10', 'defbe6b145564f9e208bbd7eb8e330eed069b63a7297f6910c76f3a8daa8a60a'),
    8: (15374537029, '08a3bfaf708128e24477567e2a91351e8ff4c230c8de87a26f4a1d3a6576d8eb', '7f7887460df57c1437acfd61c91508b442405758bb9cb156283aad75df60ef8e'),
    9: (15375620715, 'e8a8c328d8bb4983f3e19aa3d78e513a23ad60b31d51fd0613bb902b39f07d6b', '76f9797694182de4828301865dd249e3c2cffaf3656b87785106e7d8be59ad7a'),
    10: (15374591760, '6558b8d079a04345842fabff3fcd4750f334a3d491d19549faa12b01d5f3510a', '5f2df8351dbd49f9e36e023bca6bf4844fd20a23226fa0eac66b2ab62d57690c'),
}

def need(ok, why):
    if not ok:
        raise ValueError(why)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def pinned(root, pin):
    p = root / ('github-actions-artifact-%d.zip' % pin[0])
    need(p.stat().st_size <= 100*1024*1024, 'archive size')
    data = p.read_bytes()
    need(sha(data) == pin[1], 'outer archive digest: '+p.name)
    return data

def unique(pairs):
    d = {}
    for k, v in pairs:
        need(k not in d, 'duplicate JSON key')
        d[k] = v
    return d

def manifest(data):
    d = {}
    for line in data.decode('ascii').splitlines():
        m = re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9_./-]+)', line)
        need(m is not None, 'manifest syntax')
        h, n = m.groups()
        need(n not in d, 'duplicate manifest path')
        d[n] = h
    return d

def members(z):
    names = z.namelist()
    need(len(names) == len(set(n.casefold() for n in names)), 'duplicate/case collision')
    return set(names)

def verify(n, target, expanded):
    app = 'fx%02d_uac.bin' % n
    elf = 'fx%02d_uac.elf' % n
    prefix = 'USB-FX-POPULATION-001/FX-%02d/firmware/' % n
    paths = {'bootloader': ('0x0', 'bootloader.bin', 'bootloader/bootloader.bin'),
             'partition-table': ('0x8000', 'partition-table.bin', 'partition_table/partition-table.bin'),
             'app': ('0x10000', app, app)}
    names = members(target)
    members(expanded)
    need(target.read('source.txt').decode().strip() == SOURCE, 'source identity')
    raw = target.read('flasher_args.json')
    need(raw == expanded.read(prefix+'flasher_args.json'), 'expanded arguments differ')
    args = json.loads(raw, object_pairs_hook=unique)
    need(args['flash_files'] == {o: d for o, _, d in paths.values()}, 'unexpected image map')
    need(args['extra_esptool_args']['chip'] == 'esp32s3', 'unexpected chip')
    for role, (o, _, d) in paths.items():
        need(args[role]['offset'] == o and args[role]['file'] == d, 'role mismatch')
    flat = manifest(target.read('SHA256SUMS'))
    nested = manifest(expanded.read(prefix+'SHA256SUMS'))
    need(set(flat) == {x[1] for x in paths.values()} | {elf}, 'flat manifest coverage')
    need(set(nested) == {x[2] for x in paths.values()} | {elf}, 'expanded manifest coverage')
    need(sha(target.read(elf)) == flat[elf] == nested[elf] == sha(expanded.read(prefix+elf)), 'ELF mismatch')
    result = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for role, (offset, old, new) in paths.items():
            need(old in names and (old == new or new not in names), 'unexpected target layout')
            b = target.read(old)
            h = sha(b)
            need(h == flat[old] == nested[new] == sha(expanded.read(prefix+new)), 'image mismatch: '+role)
            if role == 'app':
                need(h == PINS[n][2], 'application pin')
            dest = root / new
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b)
            need(sha(dest.read_bytes()) == h, 'staged readback')
            result[role] = dict(offset=offset, archived=old, declared=new, sha256=h, bytes=len(b))
        need({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()} == {v[2] for v in paths.values()}, 'staged coverage')
    return result

def run(root):
    with zipfile.ZipFile(io.BytesIO(pinned(root, OWNER))) as outer:
        need(members(outer) == {'USB-FX-POPULATION-001.zip', 'USB-FX-POPULATION-001.zip.sha256'}, 'owner archive layout')
        data = outer.read('USB-FX-POPULATION-001.zip')
        need(manifest(outer.read('USB-FX-POPULATION-001.zip.sha256')) == {'USB-FX-POPULATION-001.zip': sha(data)}, 'inner archive digest')
    out = {}
    with zipfile.ZipFile(io.BytesIO(data)) as expanded:
        for n, pin in PINS.items():
            with zipfile.ZipFile(io.BytesIO(pinned(root, pin))) as target:
                out['FX-%02d' % n] = dict(artifact=pin[0], images=verify(n, target, expanded))
    return dict(status='OFFLINE-LAYOUT-VERIFIED', source=SOURCE, owner_artifact=OWNER[0], physical='HOLD', deployment='HOLD', profiles=out)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifacts', type=Path)
    a = parser.parse_args()
    try:
        print(json.dumps(run(a.artifacts), indent=2))
    except (ValueError, KeyError, OSError, zipfile.BadZipFile) as e:
        parser.exit(1, 'REJECTED: '+str(e)+'\n')
