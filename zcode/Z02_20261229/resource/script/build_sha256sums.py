"""把新增原件补进 SHA256SUMS.txt：已有条目逐字节保留并逐件复核，未登记的原件按路径排序追加在后面。
原件只读。前 66 行是 V1 交接（2026-12-29 22:27）时主审回执引用的版本，嵌套仓库历史保留该版本。

用法: python -I build_sha256sums.py <Z02 批次目录>            只检查：复核已有条目，列出将要新增的条目
      python -I build_sha256sums.py <Z02 批次目录> --write   复核通过后追加
"""
import hashlib, os, sys
from pathlib import Path

B = Path(sys.argv[1]); WRITE = "--write" in sys.argv[2:]
S = B / "SHA256SUMS.txt"; RAW = B / "00_raw_original"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


old = S.read_bytes()
if not old.endswith(b"\n"):
    sys.exit("SHA256SUMS.txt 末尾没有换行，不处理")
listed, bad = {}, []
for ln in old.decode("utf-8").splitlines():
    h, p = ln.split("  ", 1)
    f = B / p
    if not f.is_file():
        bad.append((p, "文件不存在")); continue
    if sha(f) != h:
        bad.append((p, "摘要不符"))
    listed.setdefault(Path(p).as_posix(), h)
if bad:
    sys.exit("已有条目复核失败，不写入：" + repr(bad))

new = []
for dp, _, fs in os.walk(RAW):
    for n in fs:
        f = Path(dp) / n; rel = f.relative_to(B).as_posix()
        if rel not in listed:
            new.append((rel, sha(f)))
new.sort()

def total(paths):
    return sum((B / p).stat().st_size for p in paths)

print(f"已有条目 {len(listed)} 件 {total(listed):,} B，复核通过；未登记原件 {len(new)} 件 {total(p for p, _ in new):,} B")
for rel, _ in new:
    print("  +", rel)
if WRITE:
    with open(S, "ab") as f:
        for rel, h in new:
            f.write(f"{h}  {rel}\n".encode("utf-8"))
    assert S.read_bytes().startswith(old), "写入后原有内容变了"
    print(f"已写入：SHA256SUMS.txt 现 {len(listed) + len(new)} 件 {total(listed) + total(p for p, _ in new):,} B，原 {len(listed)} 行逐字节保留")
else:
    print("未写入（加 --write 追加）")
