# -*- coding: utf-8 -*-
"""关于窗口：版本信息、检查更新、下载校验、暂存与应用重启。

从 main.py 拆出；版本号、更新通道、配置目录和打开文件能力由 build(globals()) 注入。
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import webbrowser

from PyQt5 import QtCore, QtGui
from PyQt5.QtCore import QTimer, Qt, pyqtSignal
from PyQt5.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout,
                             QLabel, QMessageBox, QPushButton, QVBoxLayout)

import softlog
from ui_kit import _OutsideCloseMixin, attach_outside_close


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v
class AboutDialog(_OutsideCloseMixin, QDialog):
    """关于窗：保留原信息，并加一个不阻塞界面的更新检查。"""

    update_result = pyqtSignal(object)
    stage_result = pyqtSignal(object)
    stage_progress = pyqtSignal(int)

    def __init__(self, parent=None, info=""):
        super().__init__(parent)
        self._closing = False
        self._busy = False
        self._thread = None
        self._download_url = pet_update.DOWNLOAD_URL
        self._pkg_sha = ""
        self._latest = ""
        self._signed = False
        self._stage_thread = None
        self._stage_dir = ""
        self.setWindowTitle("关于 · " + PET_NAME)
        self.setMinimumWidth(390)
        self.setMaximumWidth(430)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)

        title = QLabel("%s · 桌面小天使" % PET_NAME)
        f = title.font()
        f.setPointSize(f.pointSize() + 3)
        f.setBold(True)
        title.setFont(f)
        lay.addWidget(title)

        body = QLabel(info)
        body.setWordWrap(True)
        body.setTextFormat(Qt.RichText)
        body.setOpenExternalLinks(False)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        body.linkActivated.connect(self._on_body_link)
        lay.addWidget(body)

        self.lbl_update = QLabel("正在检查更新…")
        self.lbl_update.setWordWrap(True)
        self.lbl_update.setStyleSheet("color:#666;")
        lay.addWidget(self.lbl_update)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_check = QPushButton("检查更新")
        self.btn_check.clicked.connect(self.check_update)
        row.addWidget(self.btn_check)
        self.btn_download = QPushButton("下载新版")
        self.btn_download.clicked.connect(self.open_download)
        self.btn_download.hide()
        row.addWidget(self.btn_download)
        self.btn_verify = QPushButton("校验下载包")
        self.btn_verify.setToolTip("选刚下载的安装包，按版本清单里的 SHA256 核对是否完整、有没有被替换")
        self.btn_verify.clicked.connect(self.verify_download)
        self.btn_verify.hide()
        row.addWidget(self.btn_verify)
        self.btn_stage = QPushButton("暂存新版")
        self.btn_stage.setToolTip("下载到配置目录并校验 SHA256，解压到独立目录，不覆盖正在运行的版本")
        self.btn_stage.clicked.connect(self.start_stage)
        self.btn_stage.hide()
        row.addWidget(self.btn_stage)
        self.btn_stage_dir = QPushButton("打开暂存目录")
        self.btn_stage_dir.clicked.connect(self.open_stage_dir)
        self.btn_stage_dir.hide()
        row.addWidget(self.btn_stage_dir)
        self.btn_apply = QPushButton("应用并重启")
        self.btn_apply.setToolTip("生成替换脚本后退出；旧目录改名为备份，复制失败自动回滚")
        self.btn_apply.clicked.connect(self.apply_staged)
        self.btn_apply.hide()
        row.addWidget(self.btn_apply)
        row.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.close)
        row.addWidget(btn_close)
        lay.addLayout(row)

        self.update_result.connect(self._on_update_result)
        self.stage_result.connect(self._on_stage_result)
        self.stage_progress.connect(self._on_stage_progress)
        QTimer.singleShot(100, self.check_update)
        attach_outside_close(self)

    def check_update(self):
        if self._busy:
            return
        self._busy = True
        self.btn_check.setEnabled(False)
        self.btn_check.show()
        self.btn_download.hide()
        self.btn_verify.hide()
        self.btn_stage.hide()
        self.btn_stage_dir.hide()
        self.btn_apply.hide()
        self.lbl_update.setStyleSheet("color:#666;")
        self.lbl_update.setText("正在检查更新…")
        self._thread = threading.Thread(target=self._check_worker, daemon=True)
        self._thread.start()

    def _check_worker(self):
        result = pet_update.check_update(VERSION)
        if not self._closing:
            self.update_result.emit(result)

    def _on_update_result(self, result):
        self._busy = False
        self.btn_check.setEnabled(True)
        if result.get("ok"):
            latest = result.get("latest") or ""
            self._latest = latest
            self._download_url = result.get("url") or pet_update.DOWNLOAD_URL
            self._pkg_sha = str(result.get("sha256") or "")
            self._signed = bool(result.get("signed"))
            if result.get("newer"):
                extra = ""
                if self._pkg_sha:
                    extra = "\n包 SHA256：%s…（下载后可核对）" % self._pkg_sha[:16]
                if result.get("notes"):
                    extra += "\n%s" % str(result.get("notes"))[:160]
                if result.get("signed"):
                    extra += "\n清单签名：已验证"
                else:
                    extra += "\n清单未签名：只有 SHA256 可比对，发布端补签名更稳妥"
                self.lbl_update.setStyleSheet("color:#b35c00;")
                self.lbl_update.setText(
                    "发现新版 v%s，点「下载新版」去云盘下载。%s" % (latest, extra)
                )
                self.btn_download.setToolTip("下载地址：%s" % self._download_url)
                self.btn_download.show()
                self.btn_check.hide()
                can_stage = bool(self._pkg_sha) and str(
                    self._download_url).lower().split("?")[0].endswith(
                    (".zip", ".7z", ".exe"))
                self.btn_stage.setVisible(can_stage)
                if can_stage:
                    self.btn_stage.setToolTip(
                        "下载到 %APPDATA%\\XiaoyuPet\\updates\\" + str(latest) +
                        " 并校验，不会覆盖正在运行的版本")
                if self._pkg_sha:
                    self.btn_verify.show()
                else:
                    self.btn_verify.hide()
                try:
                    self.parent().bubble.show_text(
                        "有新版 v%s 了，去云盘下载吧。" % latest,
                        self.parent().tail_point(), 2600)
                except Exception:
                    softlog.log_exception('main.AboutDialog._on_update_result@6948', gap=60)
                    pass
            else:
                self.lbl_update.setStyleSheet("color:#2e7d32;")
                self.lbl_update.setText("没新版，当前已是最新版本 v%s。" % VERSION)
                self.btn_check.show()
                self.btn_verify.hide()
        else:
            self.lbl_update.setStyleSheet("color:#666;")
            self.lbl_update.setText("没新版。")

    def open_download(self):
        url = str(self._download_url or "").strip()
        if url.lower().startswith(("http://", "https://")):
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))
        else:
            # 版本源没返回 url 时是空串，直接 openUrl 会静默失败，用户以为点了没反应
            self.lbl_update.setStyleSheet("color:#b35c00;")
            self.lbl_update.setText("下载地址不可用，请到官网或云盘手动下载。")

    def _on_body_link(self, target):
        if target == "license":
            self._open_license()
        elif target == "qqgroup":
            self._open_qq_group()
        elif str(target).lower().startswith(("http://", "https://")):
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(target))

    def _open_license(self):
        path = os.path.join(APP_DIR, "THIRD_PARTY_NOTICES.md")
        if not os.path.isfile(path):
            path = os.path.join(APP_DIR, "pet", "THIRD_PARTY_NOTICES.md")
        if os.path.isfile(path) and open_path(path):
            return
        lic = os.path.join(APP_DIR, "LICENSE")
        if os.path.isfile(lic) and open_path(lic):
            return
        QMessageBox.information(
            self, PET_NAME + " · 开源许可",
            "没有找到随包的 THIRD_PARTY_NOTICES.md 或 LICENSE。\n"
            "正常情况下它们和程序放在同一目录，licenses 目录里是各组件许可证原文。")

    def _open_qq_group(self):
        group = "728403008"
        try:
            QApplication.clipboard().setText(group)
        except Exception:
            softlog.log_exception('main.AboutDialog._open_qq_group@6780', gap=60)
        # QQ 客户端注册的群名片协议；能唤起时直接落到群资料页，点“加群”即可。
        for uri in (
                "mqqapi://card/show_pslcard?src_type=internal&version=1"
                "&uin=%s&card_type=group&source=qrcode" % group,
                "tencent://message/?uin=%s&Site=&Menu=yes" % group):
            try:
                if QtGui.QDesktopServices.openUrl(QtCore.QUrl(uri)):
                    return
            except Exception:
                softlog.log_exception('main.AboutDialog._open_qq_group@6790', gap=60)
        # 没装 QQ 或协议没注册时退到群搜索页，群号已复制，可直接粘贴。
        try:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl("https://id.qq.com/groupv2/"))
        except Exception:
            webbrowser.open("https://id.qq.com/groupv2/")

    def start_stage(self):
        """后台下载 + SHA256 + 解压到 updates/<version>/，不碰运行中的程序。"""
        if self._stage_thread is not None and self._stage_thread.is_alive():
            return
        if not self._pkg_sha:
            QMessageBox.information(self, PET_NAME + " · 暂存",
                                    "版本清单没写 SHA256，不能暂存未校验的包。")
            return
        if not self._signed:
            box = QMessageBox(self)
            box.setWindowTitle(PET_NAME + " · 暂存")
            box.setIcon(QMessageBox.Warning)
            box.setText("这个版本的清单没有发布者签名。")
            box.setInformativeText(
                "SHA256 只能证明下载到的文件和清单一致；如果清单本身被替换，"
                "SHA256 也会一起被换掉。\n\n仍然继续下载并暂存吗？")
            box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            box.setDefaultButton(QMessageBox.No)
            if box.exec_() != QMessageBox.Yes:
                return
        if not self._latest:
            return
        self.btn_stage.setEnabled(False)
        self.btn_stage.setText("暂存中…")
        self.lbl_update.setStyleSheet("color:#666;")
        self.lbl_update.setText("开始下载 v%s …" % self._latest)
        self._stage_thread = threading.Thread(target=self._stage_worker,
                                              daemon=True)
        self._stage_thread.start()

    def _stage_worker(self):
        result = pet_update.stage_update(
            self._download_url, self._pkg_sha, DATA_DIR, self._latest,
            progress=lambda n: self.stage_progress.emit(int(n)))
        if not self._closing:
            self.stage_result.emit(result)

    def _on_stage_progress(self, size):
        self.lbl_update.setText("已下载 %.1f MB，正在校验/解压…" %
                                (size / 1024.0 / 1024.0))

    def _on_stage_result(self, result):
        self.btn_stage.setEnabled(True)
        self.btn_stage.setText("暂存新版")
        if result.get("ok"):
            self._stage_dir = result.get("unpacked") or ""
            self.lbl_update.setStyleSheet("color:#2e7d32;")
            self.lbl_update.setText(
                "v%s 已暂存并校验通过。\n点“应用并重启”会退出小羽、备份旧目录并替换；"
                "复制失败会自动回滚。\n%s" %
                (result.get("version"), self._stage_dir))
            self.btn_stage.hide()
            self.btn_stage_dir.show()
            if getattr(sys, "frozen", False):
                self.btn_apply.show()
        else:
            self.lbl_update.setStyleSheet("color:#b00020;")
            self.lbl_update.setText("暂存失败：%s" % (result.get("error") or "未知错误"))
            self.btn_stage.setEnabled(True)

    def open_stage_dir(self):
        if self._stage_dir and os.path.isdir(self._stage_dir):
            open_path(self._stage_dir)

    def _staged_app_root(self):
        """压缩包有时多套一层同名目录；找到真正放 exe 的那层。"""
        root = self._stage_dir
        for _ in range(2):
            if not root or not os.path.isdir(root):
                return root
            if os.path.isfile(os.path.join(root, "小羽桌宠.exe")):
                return root
            subs = [os.path.join(root, d) for d in os.listdir(root)
                    if os.path.isdir(os.path.join(root, d))]
            if len(subs) != 1:
                return root
            root = subs[0]
        return root

    def apply_staged(self):
        """退出前生成替换脚本：等待本进程结束 → 备份 → 覆盖 → 失败回滚。"""
        if not getattr(sys, "frozen", False):
            QMessageBox.information(self, PET_NAME + " · 应用更新",
                                    "开发模式不支持一键替换；请打开暂存目录手动替换。")
            return
        root = self._staged_app_root()
        if not root or not os.path.isfile(os.path.join(root, "小羽桌宠.exe")):
            self.lbl_update.setStyleSheet("color:#b00020;")
            self.lbl_update.setText("暂存目录里没找到 小羽桌宠.exe，不敢替换。")
            return
        if QMessageBox.question(
                self, PET_NAME + " · 应用更新",
                "现在退出小羽并替换为 v%s？\n旧目录会改名为备份，复制失败自动回滚。" % self._latest,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            script = pet_update.write_apply_script(
                APP_DIR, root, self._latest, os.getpid(),
                exe_name="小羽桌宠.exe")
            flags = 0
            for name in ("DETACHED_PROCESS", "CREATE_NEW_PROCESS_GROUP"):
                flags |= int(getattr(subprocess, name, 0))
            subprocess.Popen(["cmd", "/c", script], creationflags=flags,
                             close_fds=True, cwd=root)
            self.lbl_update.setStyleSheet("color:#2e7d32;")
            self.lbl_update.setText("替换脚本已启动，小羽即将退出并重启。")
            QTimer.singleShot(500, QApplication.instance().quit)
        except Exception as e:
            self.lbl_update.setStyleSheet("color:#b00020;")
            self.lbl_update.setText("启动替换脚本失败：%s" % e)

    def verify_download(self):
        """下载后先核对 SHA256，再决定要不要覆盖旧版本。"""
        if not self._pkg_sha:
            QMessageBox.information(self, PET_NAME + " · 校验",
                                    "这份版本清单没写 sha256，暂时只能核对大小；"
                                    "建议先解压到临时目录试跑，再替换旧版。")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "选择刚下载的安装包", os.path.expanduser("~/Downloads"),
            "压缩包/安装包 (*.zip *.7z *.exe);;所有文件 (*)")
        if not path:
            return
        ok = pet_update.verify_file(path, self._pkg_sha)
        if ok:
            QMessageBox.information(self, PET_NAME + " · 校验",
                                    "校验通过：文件完整，可以替换旧版本。\n" + path)
        else:
            QMessageBox.warning(self, PET_NAME + " · 校验",
                                "校验不通过：文件可能没下完或被替换。\n"
                                "别覆盖旧版本，重新下载后再试一次。\n" + path)

    def closeEvent(self, event):
        self._closing = True
        event.accept()



def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return AboutDialog
