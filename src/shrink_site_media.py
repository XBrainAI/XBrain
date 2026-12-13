#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SPEC-056 四季景点存量媒体瘦身：超 50MB 子站先备份（仓库外全量镜像 + SHA256）
再分档压缩至单站 ≤ 预算；PNG 照片型转 JPEG 并按引用逐处替换（含门户页）。

用法：
  python src/shrink_site_media.py --site "花都周末家庭游-new"            # 实际执行
  python src/shrink_site_media.py --site "<站名>" --dry-run              # 只盘点
  python src/shrink_site_media.py --site "<站名>" --start-tier D         # 指定起步档
档位阶梯（逐档加深，视频一律从备份原件重压、不叠压）：
  A: 图长边2048/Q85 视频1080 CRF23 medium aac128k
  B: 图长边1600/Q80 视频1080 CRF28 medium aac96k
  C: 图长边1280/Q78 视频720  CRF30 fast   aac96k
  D: 图长边1024/Q75 视频480  CRF32 fast   aac64k （底线；仍超预算则停并呈报残余）
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MEDIA_RE = re.compile(r'["\'(]([^"\'()\s]+\.(?:jpe?g|png|webp|gif|mp4|webm|mov|m4v|avi))["\')]', re.IGNORECASE)
TIERS = {
    'A': dict(img_long=2048, img_q=85, vid_short=1080, crf=23, preset='medium', audio_k=128),
    'B': dict(img_long=1600, img_q=80, vid_short=1080, crf=28, preset='medium', audio_k=96),
    'C': dict(img_long=1280, img_q=78, vid_short=720,  crf=30, preset='fast',   audio_k=96),
    'D': dict(img_long=1024, img_q=75, vid_short=480,  crf=32, preset='fast',   audio_k=64),
    # E 兜底档（SPEC-056 v2）：仅当 D 仍超 50MiB 硬限且差距可控时使用，画质预期显著下降
    'E': dict(img_long=800,  img_q=70, vid_short=480,  crf=34, preset='fast',   audio_k=64,
              fps_cap=24, mono=True),
}
TIER_ORDER = ['A', 'B', 'C', 'D', 'E']
BUDGET = 48 * 1024 * 1024   # 工作预算 48MiB
HARD = 50 * 1024 * 1024     # 终验硬口径 50MiB = 52,428,800 字节


def human(n):
    return f"{n / 1048576:.1f}MB"


def is_media(p):
    return p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp', '.gif',
                                '.mp4', '.webm', '.mov', '.m4v', '.avi'}


def find_media(site_dir):
    return sorted(p for p in site_dir.rglob('*') if p.is_file() and is_media(p))


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def total_size(files):
    return sum(p.stat().st_size for p in files)


def scope_files(site_dir):
    """引用替换与断链扫描作用域：站内 html/md/js + 门户 + 根 index.html。"""
    exts = {'.html', '.md', '.js'}
    files = [p for p in site_dir.rglob('*') if p.is_file() and p.suffix.lower() in exts]
    for extra in [PROJECT_ROOT / '四季景点' / 'index.html', PROJECT_ROOT / 'index.html']:
        if extra.is_file() and extra not in files:
            files.append(extra)
    return files


def probe_video(path):
    try:
        out = subprocess.run(
            ['ffprobe', '-v', 'error', '-print_format', 'json', '-show_streams', str(path)],
            capture_output=True, text=True, timeout=120)
        streams = json.loads(out.stdout or '{}').get('streams', [])
        v = next((s for s in streams if s.get('codec_type') == 'video'), None)
        a = next((s for s in streams if s.get('codec_type') == 'audio'), None)
        if v is None:
            return None
        return dict(codec=v.get('codec_name'), w=int(v.get('width', 0)), h=int(v.get('height', 0)),
                    has_audio=a is not None)
    except Exception:
        return None


def video_scale_filter(short_cap):
    """限制短边 ≤ short_cap 且不放大、取偶数（横屏限高、竖屏限宽）。"""
    return ("scale='if(gt(iw,ih),-2,trunc(min({n},ih)/2)*2)'"
            ":'if(gt(iw,ih),trunc(min({n},iw)/2)*2,-2)'").format(n=short_cap)


def compress_image(src, dst, tier):
    """src=备份原件, dst=站内目标路径。返回 (new_size, renamed_to|None, note)。"""
    from PIL import Image
    t = TIERS[tier]
    orig = src.stat().st_size
    ext = src.suffix.lower()
    with Image.open(src) as im:
        has_alpha = im.mode in ('RGBA', 'LA', 'PA') or (im.mode == 'P' and 'transparency' in im.info)
        long_edge = max(im.size)
        resized = False
        if long_edge > t['img_long']:
            ratio = t['img_long'] / long_edge
            im = im.resize((max(1, round(im.width * ratio)), max(1, round(im.height * ratio))), Image.LANCZOS)
            resized = True
        if ext in ('.jpg', '.jpeg'):
            out = im.convert('RGB')
            tmp = dst.with_suffix(dst.suffix + '.tmp')
            out.save(tmp, 'JPEG', quality=t['img_q'], optimize=True)
        elif ext == '.png':
            if has_alpha:
                tmp = dst.with_suffix(dst.suffix + '.tmp')
                im.save(tmp, 'PNG', optimize=True)
            else:
                thumb = im.convert('RGB').resize((256, 256))
                colors = len(thumb.getcolors(maxcolors = 1 << 24) or [])
                if colors >= 4096:  # 照片型 → JPEG（沿 SPEC-014 口径），改名
                    new_dst = dst.with_suffix('.jpg')
                    tmp = new_dst.with_suffix('.jpg.tmp')
                    im.convert('RGB').save(tmp, 'JPEG', quality=t['img_q'], optimize=True)
                    return finish_image(tmp, dst, orig, renamed_to=new_dst)
                else:  # 截屏/图表型 → 保留 PNG
                    tmp = dst.with_suffix(dst.suffix + '.tmp')
                    im.save(tmp, 'PNG', optimize=True)
        else:  # webp/gif 存量未出现，兜底跳过
            return orig, None, 'skip:unsupported-ext'
        new_size = tmp.stat().st_size
        if new_size >= orig and not resized:
            tmp.unlink()
            return orig, None, 'keep:larger-or-equal'
        os.replace(tmp, dst)
        return new_size, None, 'ok'


def finish_image(tmp, dst, orig, renamed_to):
    new_size = tmp.stat().st_size
    final = tmp.with_suffix('')  # 去 .tmp
    if new_size >= orig:
        tmp.unlink()
        return orig, None, 'keep:larger-or-equal'
    os.replace(tmp, final)
    if dst.exists() and dst != final:
        dst.unlink()
    return new_size, final, 'ok:renamed'


def compress_video(src, dst, tier):
    """src=备份原件, dst=站内目标路径。返回 (new_size, renamed_to|None, note)。"""
    t = TIERS[tier]
    orig = src.stat().st_size
    info = probe_video(src)
    if info is None:
        return orig, None, 'skip:probe-failed'
    out_ext = '.mp4'
    new_dst = dst.with_suffix(out_ext) if dst.suffix.lower() != out_ext else dst
    tmp = new_dst.with_suffix('.tmp' + out_ext)
    cmd = ['ffmpeg', '-y', '-v', 'error', '-i', str(src),
           '-vf', (f"fps={t['fps_cap']}," if t.get('fps_cap') else '') + video_scale_filter(t['vid_short']),
           '-c:v', 'libx264', '-crf', str(t['crf']), '-preset', t['preset'],
           '-pix_fmt', 'yuv420p', '-movflags', '+faststart']
    if info['has_audio']:
        cmd += ['-c:a', 'aac', '-b:a', f"{t['audio_k']}k"]
        if t.get('mono'):
            cmd += ['-ac', '1']
    else:
        cmd += ['-an']
    cmd.append(str(tmp))
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not tmp.exists():
        if tmp.exists():
            tmp.unlink()
        return orig, None, f'fail:ffmpeg ({(r.stderr or "")[-200:]})'
    chk = probe_video(tmp)
    if chk is None or chk['codec'] != 'h264':
        tmp.unlink()
        return orig, None, 'fail:verify'
    new_size = tmp.stat().st_size
    if new_size >= orig * 0.98:  # 收益不足，保留原件
        tmp.unlink()
        return orig, None, 'keep:low-gain'
    os.replace(tmp, new_dst)
    if dst != new_dst and dst.exists():
        dst.unlink()
    return new_size, (new_dst if dst != new_dst else None), 'ok'


def update_references(site_dir, files, rename_map):
    """按引用逐处解析路径后替换（防同名不同文件误替换）。返回每文件替换计数。"""
    counts = {}
    norm = os.path.normcase
    renames = {}
    for old_path, new_path in rename_map.items():
        renames[norm(str(old_path.resolve()))] = (old_path, new_path)
    for f in files:
        text = f.read_text(encoding='utf-8', errors='surrogateescape')
        hits = []
        for m in MEDIA_RE.finditer(text):
            ref = m.group(1)
            low = ref.lower()
            if low.startswith(('http://', 'https://', 'data:', '#', '/')):
                continue
            resolved = os.path.normpath(str((f.parent / ref).resolve()))
            key = norm(resolved)
            if key in renames:
                old_p, new_p = renames[key]
                new_ref = ref[: len(ref) - len(old_p.name)] + new_p.name
                hits.append((m.start(1), m.end(1), ref, new_ref))
        if hits:
            for s, e, _, new_ref in reversed(hits):
                text = text[:s] + new_ref + text[e:]
            f.write_text(text, encoding='utf-8', errors='surrogateescape')
            counts[str(f)] = len(hits)
    return counts


def link_scan(site_dir, files):
    """断链扫描：作用域文件中引用的本地媒体必须存在。返回缺失清单。"""
    missing = []
    for f in files:
        text = f.read_text(encoding='utf-8', errors='surrogateescape')
        for m in MEDIA_RE.finditer(text):
            ref = m.group(1)
            low = ref.lower()
            if low.startswith(('http://', 'https://', 'data:', '#', '/')):
                continue
            resolved = Path(os.path.normpath(str((f.parent / ref))))
            if not resolved.exists():
                missing.append(f"{f}: {ref}")
    return missing


def backup_site(site_dir, bak_dir, manifest_path):
    """全量镜像备份 + SHA256 核对（已有有效清单则复用）。"""
    media = find_media(site_dir)
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        ok = True
        for rel, sha in manifest.items():
            p = bak_dir / rel
            if not p.exists() or sha256(p) != sha:
                ok = False
                break
        if ok and len(manifest) == len(media):
            return media, manifest, 'reused-verified'
    manifest = {}
    for p in media:
        rel = p.relative_to(site_dir).as_posix()
        dst = bak_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        manifest[rel] = sha256(p)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    return media, manifest, 'fresh'


def process_site(site_dir, backup_root, budget, hard, start_tier=None, dry=False):
    name = site_dir.name
    bak_dir = backup_root / name
    manifest_path = backup_root / f"manifest-{name}.json"
    ledger = dict(site=name, baseline_bytes=None, final_bytes=None, tier=None,
                  images=0, videos=0, kept=0, failures=[], renames=[], residual=False)
    media = find_media(site_dir)
    baseline = total_size(media)
    ledger['baseline_bytes'] = baseline
    ratio = baseline / budget
    if start_tier is None:
        start_tier = 'A' if ratio < 2 else 'B' if ratio < 4 else 'C' if ratio < 8 else 'D'
    print(f"[{name}] 基线 {human(baseline)}（{len(media)} 文件，超标 {ratio:.1f}×）→ 起步档 {start_tier}")
    if dry:
        ledger['dry_run'] = True
        return ledger
    media, manifest, bmode = backup_site(site_dir, bak_dir, manifest_path)
    print(f"[{name}] 备份 {bmode}：{len(manifest)} 文件 → {bak_dir}")
    if bmode != 'reused-verified':
        for rel, sha in manifest.items():
            p = bak_dir / rel
            if sha256(p) != sha:
                raise RuntimeError(f"备份核验失败: {rel}")
    tiers = TIER_ORDER[TIER_ORDER.index(start_tier):]
    final_total = None
    used_tier = None
    for tier in tiers:
        t0 = time.time()
        rename_map = {}
        n_img = n_vid = kept = 0
        for rel in sorted(manifest):
            src = bak_dir / rel
            dst = site_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            ext = src.suffix.lower()
            try:
                if ext in ('.jpg', '.jpeg', '.png'):
                    size, renamed, note = compress_image(src, dst, tier)
                    n_img += 1
                elif ext in ('.mp4', '.mov', '.m4v', '.avi', '.webm'):
                    size, renamed, note = compress_video(src, dst, tier)
                    n_vid += 1
                else:
                    continue
            except Exception as e:
                ledger['failures'].append(f"{rel}: {e}")
                continue
            if note.startswith('keep') or note.startswith('skip'):
                kept += 1
            if renamed:
                rename_map[dst] = renamed
            if note.startswith('fail'):
                ledger['failures'].append(f"{rel}: {note}")
        # 引用替换（快照 → 替换 → 异常回滚文本）
        scope = scope_files(site_dir)
        snaps = {f: f.read_text(encoding='utf-8', errors='surrogateescape') for f in scope}
        try:
            ref_counts = update_references(site_dir, scope, rename_map)
        except Exception:
            for f, txt in snaps.items():
                f.write_text(txt, encoding='utf-8', errors='surrogateescape')
            raise
        for old, new in rename_map.items():
            ledger['renames'].append(f"{old.name} → {new.name}")
        cur = find_media(site_dir)
        final_total = total_size(cur)
        used_tier = tier
        secs = time.time() - t0
        print(f"[{name}] 档{tier}：图{n_img}(留{kept}) 视频{n_vid} 改名{len(rename_map)} 引用{sum(ref_counts.values())}处 → {human(final_total)}（{secs:.0f}s）")
        if final_total <= budget:
            break
    ledger['final_bytes'] = final_total
    ledger['tier'] = used_tier
    ledger['images'], ledger['videos'], ledger['kept'] = ledger.get('images', 0) or 0, ledger.get('videos', 0) or 0, ledger.get('kept', 0)
    ledger['residual'] = final_total is not None and final_total > hard
    miss = link_scan(site_dir, scope_files(site_dir))
    ledger['broken_links'] = miss
    print(f"[{name}] 终态 {human(final_total)}（{'超硬限!' if ledger['residual'] else '达标'}） 断链 {len(miss)}")
    for mline in miss[:10]:
        print(f"    断链: {mline}")
    return ledger


def main():
    ap = argparse.ArgumentParser(description='SPEC-056 存量媒体瘦身（备份→分档压缩→≤50MiB）')
    ap.add_argument('--site', action='append', required=True, help='站目录名（可重复）')
    ap.add_argument('--root', default='四季景点', help='站目录父目录（相对项目根）')
    ap.add_argument('--backup-root', default=str(PROJECT_ROOT.parent / '_media_bak' / 'SPEC-056'))
    ap.add_argument('--budget-mib', type=float, default=48)
    ap.add_argument('--hard-mib', type=float, default=50)
    ap.add_argument('--start-tier', choices=TIER_ORDER + ['E'], default=None)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--ledger', default=str(Path(PROJECT_ROOT.parent / '_media_bak' / 'SPEC-056' / 'ledger.json')))
    args = ap.parse_args()
    backup_root = Path(args.backup_root)
    backup_root.mkdir(parents=True, exist_ok=True)
    all_ledgers = []
    for name in args.site:
        site_dir = PROJECT_ROOT / args.root / name
        if not site_dir.is_dir():
            print(f"[!] 站目录不存在: {site_dir}", file=sys.stderr)
            sys.exit(2)
        led = process_site(site_dir, backup_root, int(args.budget_mib * 1048576),
                           int(args.hard_mib * 1048576), args.start_tier, args.dry_run)
        all_ledgers.append(led)
        lp = backup_root / f"ledger-{name}.json"
        lp.write_text(json.dumps(led, ensure_ascii=False, indent=1), encoding='utf-8')
    if not args.dry_run:
        Path(args.ledger).write_text(json.dumps(all_ledgers, ensure_ascii=False, indent=1), encoding='utf-8')
    print('\n===== 汇总 =====')
    for led in all_ledgers:
        b, f_ = led['baseline_bytes'], led['final_bytes']
        tag = '未执行(dry)' if f_ is None else ('达标' if f_ <= int(args.hard_mib * 1048576) else '超硬限!')
        print(f"{led['site']}: {human(b)} → {'—' if f_ is None else human(f_)} 档{led.get('tier') or '-'} {tag}"
              + (f" 失败{len(led['failures'])}" if led['failures'] else ''))


if __name__ == '__main__':
    main()
