"""Reassemble large experiment files after cloning; verify hashes."""
from pathlib import Path
import hashlib,json
P=Path(__file__).resolve().parent
for item in json.loads((P/'experiment_parts.json').read_text()):
    out=P/item['file'];temp=out.with_name(out.name+'.assembling');h=hashlib.sha256()
    with temp.open('wb') as f:
        for part in item['parts']:
            data=(P/part).read_bytes();h.update(data);f.write(data)
    assert h.hexdigest()==item['sha256'] and temp.stat().st_size==item['bytes']
    temp.replace(out);print(out)
