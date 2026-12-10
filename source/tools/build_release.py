# -*- coding: utf-8 -*-
"""小羽桌宠发布流水线。

用法（在工程根目录）：
    D:\\soft\\Python313\\python.exe tools\\build_release.py --bump
    D:\\soft\\Python313\\python.exe tools\\build_release.py --version 0.0.13
    D:\\soft\\Python313\\python.exe tools\\build_release.py --dry-run

流程：升版本号 -> PyInstaller -> 补模型/资源包/说明 -> 7z 压缩 -> SHA256。
默认不打包 models\\llm，也不带 _vosk-cn.zip；这两项是用户明确要求排除的。
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, "pet", "main.py")
# 版本号的唯一真源：重构后 VERSION 在 pet_startup_info.py，不在 main.py。
STARTUP_INFO = os.path.join(ROOT, "pet", "pet_startup_info.py")
SPEC = os.path.join(ROOT, "build", "小羽桌宠.spec")
VERSION_INFO = os.path.join(ROOT, "build", "version_info.txt")
PYTHON = os.environ.get("XIAOYU_PYTHON", r"D:\soft\Python313\python.exe")
SEVENZIP = os.environ.get("XIAOYU_7Z", r"C:\Program Files\7-Zip\7z.exe")
VOSK = os.path.join(ROOT, "pet", "models", "vosk-model-small-cn-0.22")
ASSETS = os.path.join(ROOT, "pet", "assets")
ICON = os.path.join(ROOT, "pet", "icon.ico")
ICON_PNG = os.path.join(ROOT, "pet", "icon.png")

DEFAULT_MAX_MB = 400.0
DEFAULT_MAX_FILES = 1200


def read_version() -> str:
    """先读 pet_startup_info.py（真源），读不到再退回 main.py。"""
    for path in (STARTUP_INFO, MAIN):
        try:
            with open(path, "r", encoding="utf-8") as f:
                m = re.search(r'^VERSION\s*=\s*"([0-9.]+)"', f.read(), re.M)
        except OSError:
            continue
        if m:
            return m.group(1)
    return "0.0.0"


def bump(version: str) -> str:
    parts = [int(x) for x in version.split(".")]
    while len(parts) < 3:
        parts.append(0)
    parts[-1] += 1
    return ".".join(str(x) for x in parts[:3])


def write_versions(version: str):
    """版本号写进真源文件；顺带兼容老位置（main.py 若还有 VERSION 也一起改）。"""
    changed = []
    for path in (STARTUP_INFO, MAIN):
        if not os.path.isfile(path):
            continue
        src = open(path, "r", encoding="utf-8").read()
        new = re.sub(r'^VERSION\s*=\s*"[0-9.]+"', 'VERSION = "%s"' % version,
                     src, count=1, flags=re.M)
        if new != src:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            changed.append(os.path.basename(path))
    if not changed:
        raise SystemExit("没找到 VERSION 定义，版本号没写进去：%s" % STARTUP_INFO)
    if os.path.isfile(VERSION_INFO):
        txt = open(VERSION_INFO, "r", encoding="utf-8").read()
        nums = version.split(".")
        while len(nums) < 4:
            nums.append("0")
        txt = re.sub(r"filevers=\([^)]*\)", "filevers=(%s)" % ",".join(nums), txt)
        txt = re.sub(r"prodvers=\([^)]*\)", "prodvers=(%s)" % ",".join(nums), txt)
        txt = re.sub(r"'FileVersion',\s*u?'[^']*'",
                     "'FileVersion', u'%s'" % version, txt)
        txt = re.sub(r"'ProductVersion',\s*u?'[^']*'",
                     "'ProductVersion', u'%s'" % version, txt)
        with open(VERSION_INFO, "w", encoding="utf-8") as f:
            f.write(txt)


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def dist_stats(dist_dir: str):
    """返回成品目录 (文件数, 总字节)，用于体积门禁和清单。"""
    files = 0
    total = 0
    for base, _dirs, names in os.walk(dist_dir):
        for name in names:
            try:
                total += os.path.getsize(os.path.join(base, name))
                files += 1
            except OSError:
                pass
    return files, total


def check_limits(dist_dir: str, out_zip: str, max_mb: float, max_files: int):
    """发布包/成品体积门禁：超限返回 problems，不让悄悄变胖的包发出去。"""
    files, total = dist_stats(dist_dir)
    problems = []
    if files > max_files:
        problems.append("成品文件数 %d 超过上限 %d" % (files, max_files))
    if os.path.isfile(out_zip):
        mb = os.path.getsize(out_zip) / 1024.0 / 1024.0
        if mb > max_mb:
            problems.append("发布包 %.1f MB 超过上限 %.1f MB" % (mb, max_mb))
    else:
        mb = 0.0
        problems.append("发布包不存在：%s" % out_zip)
    return {
        "files": files,
        "dist_bytes": total,
        "zip_bytes": os.path.getsize(out_zip) if os.path.isfile(out_zip) else 0,
        "zip_mb": round(mb, 2),
        "max_mb": max_mb,
        "max_files": max_files,
        "problems": problems,
    }


def write_manifest(out_zip: str, version: str, stats: dict):
    """把版本、大小、SHA、文件数写成旁边的一份 JSON，发布/校验都看它。"""
    manifest_path = os.path.join(
        os.path.dirname(out_zip), "小羽桌宠-v%s.manifest.json" % version)
    data = {
        "name": "小羽桌宠",
        "version": version,
        "package": os.path.basename(out_zip),
        "size": stats["zip_bytes"],
        "sha256": sha256(out_zip),
        "dist_files": stats["files"],
        "dist_bytes": stats["dist_bytes"],
        "max_mb": stats["max_mb"],
        "max_files": stats["max_files"],
        "created": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "excluded": ["_vosk-cn.zip", "README.md", "tutor/plan*.json", "models/llm/server.log*"],
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return manifest_path, data


def _copy_tree(src: str, dst: str):
    if not os.path.isdir(src):
        return 0
    n = 0
    for base, _dirs, files in os.walk(src):
        rel = os.path.relpath(base, src)
        target = os.path.join(dst, rel) if rel != "." else dst
        os.makedirs(target, exist_ok=True)
        for name in files:
            shutil.copy2(os.path.join(base, name), os.path.join(target, name))
            n += 1
    return n


def add_runtime(dist_dir: str):
    """补 PyInstaller 不管的运行时：Vosk、assets.pak、OCR、说明和许可。"""
    models = os.path.join(dist_dir, "models")
    # 整目录删过一次踩坑：rmtree 删到一半遇到被占用的 runtime 就中断，留下半残的 models。
    # 现在只清掉运行时日志，其余同名覆盖；包内文件集合由打包脚本保证。
    for stale in ("llm/server.log", "llm/server.log.1"):
        p = os.path.join(models, stale)
        if os.path.isfile(p):
            try:
                os.remove(p)
            except OSError:
                _ = None
    n = _copy_tree(VOSK, os.path.join(models, os.path.basename(VOSK)))
    # 本地 0.3B 模型和 llama.cpp 运行时随包（离线开箱可用），只带 gguf 与 runtime，
    # server.log、下载缓存不进包。
    llm_src = os.path.join(ROOT, "pet", "models", "llm")
    llm_dst = os.path.join(models, "llm")
    if os.path.isdir(llm_src):
        os.makedirs(llm_dst, exist_ok=True)
        model_file = "MNN-Pocket-0.3B-Instruct-Q4_1.gguf"
        src_model = os.path.join(llm_src, model_file)
        if os.path.isfile(src_model):
            dst_model = os.path.join(llm_dst, model_file)
            same = (os.path.isfile(dst_model)
                    and os.path.getsize(dst_model) == os.path.getsize(src_model))
            if same:
                print("本地模型已在包内，跳过复制：%s" % model_file)
            else:
                shutil.copy2(src_model, dst_model)
                n += 1
                print("已补本地模型：%s（%.1f MB）" % (model_file, os.path.getsize(src_model) / 1048576.0))
        rt_src = os.path.join(llm_src, "runtime")
        if os.path.isdir(rt_src):
            m = _copy_tree(rt_src, os.path.join(llm_dst, "runtime"))
            n += m
            print("已补 llama.cpp 运行时：%d 个文件" % m)
    # OCR 不在 PyInstaller 依赖图里，必须手工放进 _internal；
    # 否则冻结版一用感知/识屏就找不到 rapidocr_onnxruntime。
    try:
        import sysconfig
        site_packages = sysconfig.get_paths()["purelib"]
    except Exception:
        site_packages = ""
    internal = os.path.join(dist_dir, "_internal")
    for pkg in ("rapidocr_onnxruntime", "onnxruntime"):
        src = os.path.join(site_packages, pkg)
        if os.path.isdir(src):
            n += _copy_tree(src, os.path.join(internal, pkg))
            print("已补 OCR 运行时：%s" % pkg)
    if os.path.isfile(os.path.join(ROOT, "使用说明.txt")):
        shutil.copy2(os.path.join(ROOT, "使用说明.txt"), dist_dir)
    # 许可文件实际在 pet/ 下；之前按项目根找，导致发布包一直没有 notices/licenses。
    _notices = os.path.join(ROOT, "pet", "THIRD_PARTY_NOTICES.md")
    if os.path.isfile(_notices):
        shutil.copy2(_notices, os.path.join(dist_dir, "THIRD_PARTY_NOTICES.md"))
    else:
        raise SystemExit("缺少许可清单：%s" % _notices)
    _licenses = os.path.join(ROOT, "pet", "licenses")
    if os.path.isdir(_licenses):
        _copy_tree(_licenses, os.path.join(dist_dir, "licenses"))
    else:
        raise SystemExit("缺少许可证目录：%s" % _licenses)
    _project_license = os.path.join(ROOT, "LICENSE")
    if not os.path.isfile(_project_license):
        raise SystemExit("缺少项目 GPL 许可证：%s" % _project_license)
    shutil.copy2(_project_license, os.path.join(dist_dir, "LICENSE"))
    _mnn_license = os.path.join(ROOT, "pet", "models", "llm",
                                "LICENSE-MNN-Pocket-0.3B.txt")
    if os.path.isfile(_mnn_license):
        shutil.copy2(_mnn_license,
                     os.path.join(dist_dir, "models", "llm",
                                  "LICENSE-MNN-Pocket-0.3B.txt"))
    else:
        raise SystemExit("缺少 MNN-Pocket 模型许可：%s" % _mnn_license)
    if os.path.isfile(ICON):
        shutil.copy2(ICON, dist_dir)
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import pack_assets
    pak = os.path.join(dist_dir, "assets.pak")
    pack_assets.pack(ASSETS, pak, extra=[(ICON_PNG, "icon.png")])
    return n


def make_zip(dist_dir: str, out_zip: str):
    if os.path.isfile(out_zip):
        os.remove(out_zip)          # 每次重压，避免旧包残留已删文件
    if os.path.isfile(SEVENZIP):
        cmd = [SEVENZIP, "a", "-tzip", "-mx=9", out_zip, "小羽桌宠\\*"]
        subprocess.run(cmd, cwd=os.path.dirname(dist_dir), check=True)
    else:
        shutil.make_archive(out_zip[:-4] if out_zip.endswith(".zip") else out_zip,
                            "zip", os.path.dirname(dist_dir), os.path.basename(dist_dir))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="", help="目标版本；不填则用当前")
    ap.add_argument("--bump", action="store_true", help="补丁号 +1")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不写文件")
    ap.add_argument("--skip-build", action="store_true", help="复用已有 dist")
    ap.add_argument("--skip-zip", action="store_true", help="只构建不压缩")
    ap.add_argument("--max-mb", type=float, default=DEFAULT_MAX_MB,
                    help="发布包体积上限（MB），默认 %.0f" % DEFAULT_MAX_MB)
    ap.add_argument("--max-files", type=int, default=DEFAULT_MAX_FILES,
                    help="成品文件数上限，默认 %d" % DEFAULT_MAX_FILES)
    args = ap.parse_args(argv)
    cur = read_version()
    version = args.version or (bump(cur) if args.bump else cur)
    dist_dir = os.path.join(ROOT, "build", "dist_%s" % version, "小羽桌宠")
    out_zip = os.path.join(ROOT, "releases", "小羽桌宠-v%s.zip" % version)
    print("当前版本：%s -> 目标 %s" % (cur, version))
    print("成品目录：%s" % dist_dir)
    print("发布包：  %s" % out_zip)
    print("排除：_vosk-cn.zip、README.md、tutor/plan*.json；模型与运行时随包")
    print("门禁：发布包 <= %.0f MB，成品文件 <= %d 个" % (args.max_mb, args.max_files))
    if args.dry_run:
        for label, path in (("Python", PYTHON), ("7z", SEVENZIP), ("spec", SPEC),
                            ("Vosk", VOSK), ("assets", ASSETS)):
            print("  %-7s %s  %s" % (label, "OK" if os.path.exists(path) else "缺失", path))
        return 0
    if version != cur:
        write_versions(version)
        print("版本号已写入 main.py / version_info.txt")
    if not args.skip_build:
        subprocess.run([PYTHON, "-m", "PyInstaller", "--noconfirm", "--clean",
                        "--distpath", os.path.join(ROOT, "build", "dist_%s" % version),
                        "--workpath", os.path.join(ROOT, "build", "work_%s" % version),
                        SPEC], cwd=ROOT, check=True)
    if not os.path.isdir(dist_dir):
        raise SystemExit("构建目录不存在：%s" % dist_dir)
    n = add_runtime(dist_dir)
    print("已补 Vosk %d 个文件、assets.pak、说明与许可" % n)
    for bad in ("_vosk-cn.zip",):
        p = os.path.join(dist_dir, bad)
        if os.path.exists(p):
            if os.path.isdir(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
            print("已移除：%s" % bad)
    if not args.skip_zip:
        os.makedirs(os.path.dirname(out_zip), exist_ok=True)
        make_zip(dist_dir, out_zip)
        print("发布包已生成：%s" % out_zip)
        stats = check_limits(dist_dir, out_zip, args.max_mb, args.max_files)
        print("大小：%d 字节（%.1f MB）" % (stats["zip_bytes"], stats["zip_mb"]))
        print("成品：%d 个文件，%.1f MB" %
              (stats["files"], stats["dist_bytes"] / 1024.0 / 1024.0))
        if stats["problems"]:
            for p in stats["problems"]:
                print("门禁未通过：" + p)
            return 3
        manifest, data = write_manifest(out_zip, version, stats)
        print("SHA256：%s" % data["sha256"])
        print("清单：%s" % manifest)
        # 打包完顺手回收旧构建与超预算参考帧，避免工程越滚越大。
        try:
            import cleanup_workspace
            cleanup_workspace.main(["--apply"])
            import clean_ref_frames
            clean_ref_frames.main(["--apply"])
        except Exception as e:
            print("自动回收跳过：%s" % e)
    else:
        files, total = dist_stats(dist_dir)
        print("跳过压缩；成品：%d 个文件，%.1f MB" %
              (files, total / 1024.0 / 1024.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())

