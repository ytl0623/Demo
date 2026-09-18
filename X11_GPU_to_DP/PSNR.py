#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PSNR.py - 比較兩個資料夾內同名 BMP 圖片的相近程度 (PSNR / MSE)

用法:
    python3 PSNR.py <資料夾A> <資料夾B>
    python3 PSNR.py ./single ./single_ref --channels --csv result.csv
    python3 PSNR.py A B --threshold 40          # 低於 40 dB 標記 FAIL
    python3 PSNR.py A B --sort --recursive

說明:
    * 以「檔名」配對兩邊的圖片 (預設只比對 *.bmp)
    * PSNR = 10 * log10(MAX^2 / MSE), MAX = 255 (8-bit)
    * 兩張圖完全相同時 MSE = 0, PSNR = inf
    * 影像解析度或通道數不同則跳過並提示

相依套件:
    優先使用 OpenCV 或 Pillow 讀檔; 兩者都沒有時會退回內建的 BMP 解析器
    (支援未壓縮 8/24/32-bit BMP), 只需要 numpy。
"""

import argparse
import csv
import math
import os
import struct
import sys

try:
    import numpy as np
except ImportError:
    sys.exit("[錯誤] 需要 numpy, 請先安裝:  pip3 install numpy")

# ----------------------------------------------------------------------------
# 影像讀取: cv2 > PIL > 內建解析器
# ----------------------------------------------------------------------------
_BACKEND = None
try:
    import cv2  # type: ignore
    _BACKEND = "opencv"
except ImportError:
    try:
        from PIL import Image  # type: ignore
        _BACKEND = "pillow"
    except ImportError:
        _BACKEND = "builtin"


def _read_bmp_builtin(path):
    """最小 BMP 解析器: 未壓縮 8-bit(調色盤) / 24-bit / 32-bit, 回傳 RGB ndarray。"""
    with open(path, "rb") as f:
        data = f.read()

    if len(data) < 54 or data[:2] not in (b"BM", b"BA"):
        raise ValueError("不是合法的 BMP 檔")

    pix_offset = struct.unpack_from("<I", data, 10)[0]
    dib_size = struct.unpack_from("<I", data, 14)[0]
    if dib_size < 40:
        raise ValueError("不支援的 BMP 標頭 (BITMAPCOREHEADER)")

    width, height = struct.unpack_from("<ii", data, 18)
    bpp = struct.unpack_from("<H", data, 28)[0]
    compression = struct.unpack_from("<I", data, 30)[0]
    clr_used = struct.unpack_from("<I", data, 46)[0]

    if compression not in (0, 3):  # BI_RGB / BI_BITFIELDS
        raise ValueError("不支援的 BMP 壓縮格式 (compression=%d)" % compression)
    if bpp not in (8, 24, 32):
        raise ValueError("不支援的 BMP 色深 (%d bpp)" % bpp)

    bottom_up = height > 0
    height = abs(height)
    stride = ((bpp * width + 31) // 32) * 4
    need = stride * height
    if len(data) - pix_offset < need:
        raise ValueError("BMP 像素資料不足 (檔案可能損毀)")

    raw = np.frombuffer(data, dtype=np.uint8, count=need, offset=pix_offset)
    raw = raw.reshape(height, stride)

    if bpp == 8:
        pal_off = 14 + dib_size
        n_colors = clr_used if clr_used else 256
        pal = np.frombuffer(data, dtype=np.uint8,
                            count=n_colors * 4, offset=pal_off).reshape(n_colors, 4)
        idx = raw[:, :width]
        img = pal[idx][:, :, 2::-1]              # BGRA 調色盤 -> RGB
    else:
        nch = bpp // 8
        img = raw[:, :width * nch].reshape(height, width, nch)
        img = img[:, :, 2::-1] if nch == 3 else img[:, :, [2, 1, 0]]  # BGR(A) -> RGB

    if bottom_up:
        img = img[::-1]
    return np.ascontiguousarray(img)


def load_image(path):
    """讀成 uint8 ndarray, shape = (H, W) 或 (H, W, 3)。"""
    if _BACKEND == "opencv":
        img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if img is None:
            raise ValueError("無法讀取影像")
        if img.ndim == 3:
            img = img[:, :, 2::-1] if img.shape[2] >= 3 else img[:, :, 0]
    elif _BACKEND == "pillow":
        with Image.open(path) as im:
            if im.mode not in ("L", "RGB"):
                im = im.convert("L" if im.mode in ("1", "I;16", "P") and
                                "transparency" not in im.info else "RGB")
            img = np.asarray(im)
    else:
        img = _read_bmp_builtin(path)

    if img.dtype != np.uint8:
        img = np.clip(img, 0, 255).astype(np.uint8)
    return img


# ----------------------------------------------------------------------------
# PSNR 計算
# ----------------------------------------------------------------------------
MAX_VALUE = 255.0


def mse_to_psnr(mse):
    if mse <= 0:
        return float("inf")
    return 10.0 * math.log10((MAX_VALUE ** 2) / mse)


def compare(img_a, img_b, want_channels=False):
    """回傳 dict: mse / psnr / max_diff / diff_pixels / 各通道 psnr。"""
    a = img_a.astype(np.float64)
    b = img_b.astype(np.float64)
    diff = a - b
    sq = diff * diff

    result = {
        "mse": float(sq.mean()),
        "max_diff": float(np.abs(diff).max()),
        "diff_pixels": int(np.count_nonzero(np.any(diff != 0, axis=-1))
                           if diff.ndim == 3 else np.count_nonzero(diff)),
        "total_pixels": int(diff.shape[0] * diff.shape[1]),
    }
    result["psnr"] = mse_to_psnr(result["mse"])

    if want_channels and diff.ndim == 3 and diff.shape[2] >= 3:
        for i, name in enumerate(("R", "G", "B")):
            result["psnr_" + name] = mse_to_psnr(float(sq[:, :, i].mean()))
    return result


# ----------------------------------------------------------------------------
# 檔案配對
# ----------------------------------------------------------------------------
def list_images(folder, pattern_exts, recursive):
    """回傳 {相對路徑(小寫key): 實際相對路徑}"""
    found = {}
    if recursive:
        walker = os.walk(folder)
    else:
        walker = [(folder, [], os.listdir(folder))]
    for root, _dirs, files in walker:
        for fn in files:
            if os.path.splitext(fn)[1].lower() in pattern_exts:
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, folder)
                found[rel.replace("\\", "/").lower()] = rel
    return found


def fmt_psnr(v):
    return "   inf   " if math.isinf(v) else "%9.4f" % v


def main():
    ap = argparse.ArgumentParser(
        description="比較兩個資料夾內同名 BMP 圖片的 PSNR",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="範例:\n"
               "  python3 PSNR.py ./single ./single_golden\n"
               "  python3 PSNR.py A B --channels --threshold 40 --csv psnr.csv\n")
    ap.add_argument("dir_a", help="資料夾 A (參考組)")
    ap.add_argument("dir_b", help="資料夾 B (待測組)")
    ap.add_argument("-e", "--ext", default=".bmp",
                    help="比對副檔名, 逗號分隔 (預設 .bmp; 用 .bmp,.png 可多種)")
    ap.add_argument("-r", "--recursive", action="store_true", help="包含子資料夾")
    ap.add_argument("-c", "--channels", action="store_true", help="額外顯示 R/G/B 各通道 PSNR")
    ap.add_argument("-t", "--threshold", type=float, default=None,
                    help="PSNR 門檻 (dB), 低於此值標記 FAIL 並以 exit code 1 結束")
    ap.add_argument("-s", "--sort", action="store_true", help="依 PSNR 由低到高排序輸出")
    ap.add_argument("--csv", metavar="FILE", help="將結果另存成 CSV")
    ap.add_argument("-q", "--quiet", action="store_true", help="只輸出摘要")
    args = ap.parse_args()

    for d in (args.dir_a, args.dir_b):
        if not os.path.isdir(d):
            sys.exit("[錯誤] 找不到資料夾: %s" % d)

    exts = {e if e.startswith(".") else "." + e
            for e in (x.strip().lower() for x in args.ext.split(",")) if e}

    files_a = list_images(args.dir_a, exts, args.recursive)
    files_b = list_images(args.dir_b, exts, args.recursive)

    common = sorted(set(files_a) & set(files_b))
    only_a = sorted(set(files_a) - set(files_b))
    only_b = sorted(set(files_b) - set(files_a))

    if not common:
        sys.exit("[錯誤] 兩個資料夾沒有同名的 %s 檔案可比對" % "/".join(sorted(exts)))

    print("A: %s  (%d 張)" % (os.path.abspath(args.dir_a), len(files_a)))
    print("B: %s  (%d 張)" % (os.path.abspath(args.dir_b), len(files_b)))
    print("可比對: %d 張    影像讀取後端: %s\n" % (len(common), _BACKEND))

    rows, skipped = [], []
    for key in common:
        name = files_a[key]
        pa = os.path.join(args.dir_a, files_a[key])
        pb = os.path.join(args.dir_b, files_b[key])
        try:
            ia, ib = load_image(pa), load_image(pb)
        except Exception as exc:                       # noqa: BLE001
            skipped.append((name, str(exc)))
            continue
        if ia.shape != ib.shape:
            skipped.append((name, "尺寸不同 %s vs %s" % (ia.shape, ib.shape)))
            continue
        r = compare(ia, ib, args.channels)
        r["name"] = name
        r["size"] = "%dx%d" % (ia.shape[1], ia.shape[0])
        rows.append(r)

    if args.sort:
        rows.sort(key=lambda r: r["psnr"])

    # ---- 明細 ----
    if not args.quiet and rows:
        head = "%-24s %-11s %10s %12s %8s %12s" % (
            "FILE", "SIZE", "PSNR(dB)", "MSE", "MAXDIFF", "DIFF PIXELS")
        if args.channels:
            head += " %9s %9s %9s" % ("PSNR_R", "PSNR_G", "PSNR_B")
        if args.threshold is not None:
            head += "  RESULT"
        print(head)
        print("-" * len(head))
        for r in rows:
            line = "%-24s %-11s %10s %12.6f %8.0f %6d/%-6d" % (
                r["name"][:24], r["size"], fmt_psnr(r["psnr"]), r["mse"],
                r["max_diff"], r["diff_pixels"], r["total_pixels"])
            if args.channels:
                line += " %9s %9s %9s" % (fmt_psnr(r.get("psnr_R", float("nan"))),
                                          fmt_psnr(r.get("psnr_G", float("nan"))),
                                          fmt_psnr(r.get("psnr_B", float("nan"))))
            if args.threshold is not None:
                line += "  %s" % ("PASS" if r["psnr"] >= args.threshold else "FAIL")
            print(line)
        print()

    # ---- 摘要 ----
    finite = [r["psnr"] for r in rows if not math.isinf(r["psnr"])]
    identical = sum(1 for r in rows if math.isinf(r["psnr"]))
    print("== 摘要 ==")
    print("比對張數    : %d" % len(rows))
    print("完全相同    : %d 張 (PSNR = inf)" % identical)
    if finite:
        worst = min(rows, key=lambda r: r["psnr"])
        print("平均 PSNR   : %.4f dB  (不含完全相同者)" % (sum(finite) / len(finite)))
        print("最低 PSNR   : %.4f dB  <- %s" % (worst["psnr"], worst["name"]))
        print("最高 PSNR   : %.4f dB" % max(finite))
        # 全域 MSE -> 全域 PSNR
        g_mse = sum(r["mse"] for r in rows) / len(rows)
        print("整體 PSNR   : %s dB  (以平均 MSE 計算)" % fmt_psnr(mse_to_psnr(g_mse)).strip())
    if skipped:
        print("\n[略過] %d 張:" % len(skipped))
        for n, why in skipped:
            print("  - %s : %s" % (n, why))
    if only_a:
        print("\n[只在 A] %d 張: %s" % (len(only_a), ", ".join(files_a[k] for k in only_a[:10])
                                        + (" ..." if len(only_a) > 10 else "")))
    if only_b:
        print("[只在 B] %d 張: %s" % (len(only_b), ", ".join(files_b[k] for k in only_b[:10])
                                      + (" ..." if len(only_b) > 10 else "")))

    # ---- CSV ----
    if args.csv:
        cols = ["name", "size", "psnr", "mse", "max_diff", "diff_pixels", "total_pixels"]
        if args.channels:
            cols += ["psnr_R", "psnr_G", "psnr_B"]
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow(r)
        print("\nCSV 已輸出: %s" % os.path.abspath(args.csv))

    if args.threshold is not None:
        fails = [r for r in rows if r["psnr"] < args.threshold]
        print("\n門檻 %.2f dB -> %d PASS / %d FAIL" % (
            args.threshold, len(rows) - len(fails), len(fails)))
        return 1 if fails else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())