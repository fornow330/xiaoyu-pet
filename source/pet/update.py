# -*- coding: utf-8 -*-
"""小羽桌宠的更新检查。

版本清单：https://github.com/fornow330/xiaoyu-pet 的 version.json。
同时并发查多条线路（jsDelivr 多个节点、GitHub raw、镜像、短链），取所有
成功结果里最高的版本号；全部失败才按“没新版”处理，不弹错误打扰用户。
"""
import base64
import hashlib
import json
import os
import queue
import re
import shutil
import softlog
import threading
import time
import urllib.parse
import urllib.request
import zipfile

# 更新清单签名公钥（Ed25519，Raw 32 字节的 base64）。私钥只在发布者手里，
# 见 tools/make_update_key.py 与 tools/sign_update.py。清单里的 sha256 若被连
# 同安装包一起替换，签名会对不上，下载前的校验才真正有意义。
UPDATE_PUBKEY_B64 = "nfQ1bZp+03UQO6ElH6vPGSBRp6kJNBMcGfXXF2Wsu4o="

# 参与签名的字段；只取这些，发布时改排版/加注释都不会让签名失效。
SIGNED_FIELDS = ("versionName", "downloadUrl", "sha256", "size", "minVersion", "notes")


def manifest_payload(data):
    """把清单里的关键字段规范化成待签字节串（签名与校验共用）。"""
    body = {}
    for k in SIGNED_FIELDS:
        if k in data and data.get(k) is not None:
            body[k] = data.get(k)
    return json.dumps(body, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def verify_manifest(data, pubkey_b64=None):
    """校验清单签名，返回 (状态, 说明)，状态为 ok / unsigned / unavailable / invalid。"""
    sig = str(data.get("sigEd25519") or "").strip()
    if not sig:
        return "unsigned", "清单没有签名，只能校验 SHA256"
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except Exception:
        # 没装 cryptography 不等于清单是伪造的；按“无法校验签名”处理并继续走
        # SHA256 校验，否则这类安装永远收不到更新（此前被误判成 invalid）。
        return "unavailable", "本机缺少 cryptography，跳过签名校验，只校验 SHA256"
    try:
        raw = base64.b64decode(str(pubkey_b64 or UPDATE_PUBKEY_B64), validate=True)
        Ed25519PublicKey.from_public_bytes(raw).verify(
            base64.b64decode(sig, validate=True), manifest_payload(data))
        return "ok", "清单签名已验证"
    except Exception as exc:
        return "invalid", "清单签名不对：%s" % (type(exc).__name__,)

_BASE = "https://raw.githubusercontent.com/fornow330/xiaoyu-pet/main/version.json"
MANIFEST_URLS = (
    "https://cdn.jsdelivr.net/gh/fornow330/xiaoyu-pet@main/version.json",
    "https://fastly.jsdelivr.net/gh/fornow330/xiaoyu-pet@main/version.json",
    "https://gcore.jsdelivr.net/gh/fornow330/xiaoyu-pet@main/version.json",
    _BASE,
    "https://ghproxy.net/" + _BASE,
    "https://gh-proxy.com/" + _BASE,
    "https://cdn.statically.io/gh/fornow330/xiaoyu-pet/main/version.json",
    "https://shturl.cc/CxnaHMZGGxbgCpCRyqOXAqOm9fdFGkgV64nC",
)
DOWNLOAD_URL = "https://my.feishu.cn/drive/folder/IkO2f5YHOlnLJEdaNnScSfqOnse"

# 只允许从发布链路信任的域名下载更新包；避免清单被替换后把 stage_update
# 指向任意服务器。GitHub Release 的资产会 302 到 objects.githubusercontent.com。
DOWNLOAD_HOSTS = (
    "github.com",
    "objects.githubusercontent.com",
    "github-releases.githubusercontent.com",
    "raw.githubusercontent.com",
    "cdn.jsdelivr.net",
    "fastly.jsdelivr.net",
    "gcore.jsdelivr.net",
    "ghproxy.net",
    "gh-proxy.com",
    "cdn.statically.io",
    "shturl.cc",
    "feishu.cn",
    "my.feishu.cn",
)


def _host_allowed(host):
    host = str(host or "").lower().strip()
    for allowed in DOWNLOAD_HOSTS:
        if host == allowed or host.endswith("." + allowed):
            return True
    return False


def url_allowed(url):
    """更新包只接受 HTTPS + 白名单域名，拒绝任意 URL 进入暂存流程。"""
    try:
        p = urllib.parse.urlsplit(str(url or ""))
    except Exception:
        return False
    if p.scheme != "https" or not p.netloc:
        return False
    return _host_allowed(p.hostname)

_TIMEOUT = 4
_TOTAL_TIMEOUT = 3.5
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) XiaoyuPet/updater"
_VERSION_RE = re.compile(r"(?<!\d)(\d+\.\d+(?:\.\d+)?(?:\.\d+)?)")


def parse_version(text):
    if not text:
        return None
    m = _VERSION_RE.search(str(text))
    return m.group(1) if m else None


def _version_key(version):
    parts = []
    for part in str(version).split("."):
        try:
            parts.append(int(part))
        except ValueError:
            return ()
    return tuple(parts)


def is_newer(latest, current):
    a, b = _version_key(latest), _version_key(current)
    if not a or not b:
        return False
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def _safe_int(value, default=0):
    try:
        n = int(float(str(value).strip())) if isinstance(value, str) else int(value)
    except Exception:
        return max(0, int(default))
    return max(0, n)


def _normalize_sha(value):
    s = str(value or "").strip().lower()
    s = re.sub(r"[^0-9a-f]", "", s)
    return s if len(s) == 64 else ""


def verify_file(path, expected_sha256):
    """下载完成后校验安装包：256KB 分块读，避免大包一次性占内存。"""
    expected = _normalize_sha(expected_sha256)
    if not expected:
        return False
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while True:
                chunk = f.read(256 * 1024)
                if not chunk:
                    break
                h.update(chunk)
    except Exception:
        return False
    return h.hexdigest() == expected


def _fetch_one(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": _UA, "Accept": "application/json,text/plain,*/*"},
    )
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        body = resp.read(256 * 1024).decode("utf-8", "ignore")
    data = json.loads(body.lstrip("\ufeff \t\r\n"))
    if not isinstance(data, dict):
        raise ValueError("manifest is not an object")
    sig_state, sig_note = verify_manifest(data)
    if sig_state == "invalid":
        # 有签名但对不上，比没签名更危险：直接拒绝这个版本源。
        raise ValueError(sig_note)
    latest = parse_version(data.get("versionName") or data.get("version"))
    if not latest:
        raise ValueError("missing versionName")
    return {
        "latest": latest,
        "url": str(data.get("downloadUrl") or DOWNLOAD_URL),
        "notes": str(data.get("notes") or ""),
        "source": url,
        "sha256": _normalize_sha(data.get("sha256") or data.get("sha256sum")),
        "size": _safe_int(data.get("size")),
        "minVersion": parse_version(data.get("minVersion")) or "",
        "signed": sig_state == "ok",
    }


def stage_update(url, expected_sha256, stage_root, version, timeout=30,
                 progress=None):
    """下载到 .part，SHA256 校验通过后再原子改名并解压到独立目录。

    返回 {ok, version, package, unpacked, sha256, size, error}。
    不直接覆盖正在运行的 exe；真正替换交给安装器或下次启动前的 swap_in。
    """
    stage = os.path.join(stage_root, "updates", str(version))
    os.makedirs(stage, exist_ok=True)
    package = os.path.join(stage, "package.zip")
    part = package + ".part"
    unpacked = os.path.join(stage, "unpacked")
    try:
        if not url_allowed(url):
            raise ValueError("下载地址不在更新白名单：%s" % str(url)[:160])
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        h = hashlib.sha256()
        size = 0
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(part, "wb") as f:
            final_url = resp.geturl()
            if not url_allowed(final_url):
                raise ValueError("下载被重定向到白名单外：%s" % str(final_url)[:160])
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                size += len(chunk)
                if callable(progress):
                    try:
                        progress(size)
                    except Exception:
                        softlog.log_exception('update.stage_update@179', gap=60)
                        pass
            f.flush()
            os.fsync(f.fileno())
        digest = h.hexdigest()
        expected = _normalize_sha(expected_sha256)
        if not expected:
            raise ValueError("缺少 SHA256，拒绝安装未校验的包")
        if digest != expected:
            raise ValueError("SHA256 不匹配：%s != %s" % (digest, expected))
        os.replace(part, package)
        if os.path.isdir(unpacked):
            shutil.rmtree(unpacked, ignore_errors=True)
        os.makedirs(unpacked, exist_ok=True)
        with zipfile.ZipFile(package) as z:
            total = 0
            for info in z.infolist():
                name = info.filename
                target = os.path.realpath(os.path.join(unpacked, name))
                if not target.startswith(os.path.realpath(unpacked) + os.sep):
                    raise ValueError("压缩包包含越界路径：%s" % name)
                total += max(0, int(info.file_size or 0))
                if total > 4 * 1024 ** 3:
                    # 压缩炸弹：解压后超过 4GB 直接放弃，别把用户磁盘写满
                    raise ValueError("压缩包解压体积异常（超过 4GB）")
            z.extractall(unpacked)
        ready = {"version": str(version), "sha256": digest, "size": size,
                 "package": package, "unpacked": unpacked,
                 "ready_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        ready_path = os.path.join(stage, "ready.json")
        # 先写临时文件再替换：更新脚本读到半个 JSON 会判成“包坏了”，白下一次
        tmp_ready = ready_path + ".tmp"
        with open(tmp_ready, "w", encoding="utf-8") as f:
            json.dump(ready, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_ready, ready_path)
        return {"ok": True, "error": "", **ready}
    except Exception as e:
        try:
            if os.path.exists(part):
                os.remove(part)
        except Exception:
            softlog.log_exception('update.stage_update@209', gap=60)
            pass
        return {"ok": False, "error": str(e), "version": str(version),
                "package": "", "unpacked": "", "sha256": "", "size": 0}


def prune_backups(app_dir, keep=3):
    """只保留最近 keep 个「<app>.old.*」备份目录，返回删掉的数量。

    目录换新后旧版会越积越多，每个都是完整程序目录；只留近几版够回滚。
    删不掉（被占用/权限）只记日志，不让更新失败。
    """
    app_dir = os.path.abspath(app_dir).rstrip("\\/")
    prefix = os.path.basename(app_dir) + ".old."
    parent = os.path.dirname(app_dir) or "."
    pattern = re.compile(r"^%s\d[\d.]*$" % re.escape(prefix))
    items = []
    try:
        names = os.listdir(parent)
    except Exception:
        return 0
    for name in names:
        if not pattern.match(name):
            continue
        path = os.path.join(parent, name)
        if not os.path.isdir(path):
            continue
        try:
            mtime = os.path.getmtime(path)
        except Exception:
            mtime = 0
        items.append((mtime, path))
    items.sort(reverse=True)
    removed = 0
    for _mtime, path in items[int(keep):]:
        try:
            shutil.rmtree(path)
            removed += 1
        except Exception:
            softlog.log_exception("update.prune_backups", detail=path, gap=60)
    return removed


def swap_in(app_dir, staged_dir, backup_dir):
    """把已解压的新版目录换到 app_dir；失败自动回滚。

    必须在应用退出后由外部安装器调用；运行中的 exe 不能被覆盖。
    """
    app_dir = os.path.abspath(app_dir)
    staged_dir = os.path.abspath(staged_dir)
    backup_dir = os.path.abspath(backup_dir)
    if not os.path.isdir(staged_dir):
        return False, "暂存目录不存在"
    if os.path.exists(backup_dir):
        shutil.rmtree(backup_dir, ignore_errors=True)
    moved_old = False
    try:
        if os.path.exists(app_dir):
            os.replace(app_dir, backup_dir)
            moved_old = True
        os.replace(staged_dir, app_dir)
        prune_backups(app_dir)
        return True, ""
    except Exception as e:
        try:
            if os.path.exists(app_dir) and not moved_old:
                shutil.rmtree(app_dir, ignore_errors=True)
            if moved_old and os.path.exists(backup_dir) and not os.path.exists(app_dir):
                os.replace(backup_dir, app_dir)
        except Exception:
            softlog.log_exception('update.swap_in@240', gap=60)
            pass
        return False, str(e)


def write_apply_script(app_dir, staged_dir, version, pid, exe_name="小羽桌宠.exe",
                       script_path=None):
    """生成退出后替换用的批处理：等本进程退出 → 旧目录改名备份 → 覆盖 → 失败回滚。

    只在打包版使用；调用方负责先启动该脚本再退出应用。
    """
    app_dir = os.path.abspath(app_dir)
    staged_dir = os.path.abspath(staged_dir)
    backup_dir = app_dir.rstrip("\\/") + ".old." + str(version)
    # 批处理里 exe 名直接拼进 set "EXE=..."：引号/百分号/换行会把脚本改坏
    exe_name = re.sub(r'["%^&\r\n\t]', "", str(exe_name or "")) or "小羽桌宠.exe"
    if not script_path:
        script_path = os.path.join(staged_dir, "apply_update.cmd")
    content = """@echo off
chcp 65001 >nul
setlocal
set "PID=%s"
set "TARGET=%s"
set "STAGED=%s"
set "BACKUP=%s"
set "EXE=%s"
for /L %%%%i in (1,1,120) do (
  tasklist /FI "PID eq %%PID%%" /NH 2>nul | findstr /R /C:" %%PID%% " >nul
  if errorlevel 1 goto apply
  timeout /t 1 /nobreak >nul
)
goto fail_locked
:apply
if exist "%%BACKUP%%" rd /s /q "%%BACKUP%%" >nul 2>&1
move "%%TARGET%%" "%%BACKUP%%" >nul 2>&1
if errorlevel 1 goto fail_move
xcopy "%%STAGED%%\\*" "%%TARGET%%\\" /e /i /y /q >nul 2>&1
if errorlevel 1 goto rollback
start "" "%%TARGET%%\\%%EXE%%"
exit /b 0
:rollback
if exist "%%TARGET%%" rd /s /q "%%TARGET%%" >nul 2>&1
move "%%BACKUP%%" "%%TARGET%%" >nul 2>&1
:fail_move
echo 更新失败，旧版已保留：%%BACKUP%%
pause
exit /b 1
:fail_locked
echo 等待旧进程退出超时，未做替换。
pause
exit /b 1
""" % (int(pid), app_dir, staged_dir, backup_dir, exe_name)
    os.makedirs(os.path.dirname(script_path), exist_ok=True)
    with open(script_path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(content)
    return script_path


def check_update(current_version):
    """并发查全部版本源，返回最高版本；最多等 3.5 秒，全部失败按没新版。"""
    results = []
    errors = []
    q = queue.Queue()

    def work(url):
        try:
            q.put((True, _fetch_one(url)))
        except Exception as exc:
            q.put((False, str(exc) or "版本源不可用"))

    for url in MANIFEST_URLS:
        threading.Thread(target=work, args=(url,), daemon=True).start()
    deadline = time.time() + _TOTAL_TIMEOUT
    for _ in range(len(MANIFEST_URLS)):
        left = deadline - time.time()
        if left <= 0:
            break
        try:
            ok, payload = q.get(timeout=left)
        except queue.Empty:
            break
        if ok:
            results.append(payload)
        else:
            errors.append(payload)
    if not results:
        return {
            "ok": False,
            "latest": None,
            "newer": False,
            "url": DOWNLOAD_URL,
            "notes": "",
            "source": "",
            "error": (errors[-1] if errors else "版本源不可用"),
            "sha256": "",
            "size": 0,
            "minVersion": "",
            "signed": False,
        }
    # 只要有一个来源签名验证通过，就只在已签名的结果里挑最高版本；
    # 否则一个被篡改、但版本号写得更高的无签名清单会直接盖过真清单。
    signed = [r for r in results if r.get("signed")]
    best = max(signed or results, key=lambda r: _version_key(r["latest"]))
    return {
        "ok": True,
        "latest": best["latest"],
        "newer": is_newer(best["latest"], current_version),
        "url": best["url"],
        "notes": best["notes"],
        "source": best["source"],
        "error": "",
        "sha256": best.get("sha256") or "",
        "size": _safe_int(best.get("size")),
        "minVersion": best.get("minVersion") or "",
        "signed": bool(best.get("signed")),
    }
