"""Read-only preflight of the exact extracted joint HOLD package. Python 3.9+."""
import hashlib, re, sys
from pathlib import Path, PurePosixPath
MANIFEST='b4587f96b0e4846fda971bbb3eb02526f4bf0ae14e6c86b584588f381d36d5a5'
def need(value, message):
    if not value: raise ValueError(message)
def sha(data): return hashlib.sha256(data).hexdigest()
def parse(data):
    rows={}; folded=set(); dirs={}
    for line in data.decode('utf-8').splitlines():
        h,n=line.split('  ',1); p=PurePosixPath(n)
        need(re.fullmatch('[0-9a-f]{64}',h) and p.parts and str(p)==n and not p.is_absolute(),'manifest syntax')
        for s in p.parts:
            need(s not in ('.','..') and not s.endswith(('.', ' ')) and not re.search(r'[<>:"\\|?*\x00-\x1f]',s) and not re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\..*)?',s),'unsafe path')
        k=n.casefold(); need(k not in folded,'duplicate path'); folded.add(k); rows[n]=h
        for d in p.parents:
            if str(d)=='.': continue
            k=str(d).casefold(); need(k not in dirs or dirs[k]==str(d),'directory case collision'); dirs[k]=str(d)
    need(not folded.intersection(dirs) and 'sha256sums' not in folded,'file/directory or manifest collision')
    return rows
def linked(p):
    return p.is_symlink() or bool(getattr(p.lstat(),"st_file_attributes",0) & 0x400)
def check(root, expected=MANIFEST):
    root=Path(root); need(root.is_dir() and not linked(root),'root directory')
    m=root/'SHA256SUMS'; need(m.is_file() and not linked(m),'manifest file'); data=m.read_bytes(); need(sha(data)==expected,'manifest pin'); rows=parse(data)
    actual=set()
    for p in root.rglob('*'):
        need(not linked(p),'symlink/junction'); need(p.is_dir() or p.is_file(),'nonregular path')
        if p.is_file(): actual.add(p.relative_to(root).as_posix())
    need(actual==set(rows)|{'SHA256SUMS'},'file set differs')
    for n,h in rows.items(): need(sha((root/n).read_bytes())==h,'payload hash: '+n)
    return len(actual)
if __name__=='__main__':
    try: print('PASS: offline package integrity only;',check(sys.argv[1]),'files. No physical acceptance.')
    except (OSError, ValueError, IndexError) as e: print('FAIL:',e,file=sys.stderr); sys.exit(1)
