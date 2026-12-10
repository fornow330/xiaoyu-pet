# -*- coding: utf-8 -*-
"""Qt 名称与动画、音乐控制器的集中导出。"""
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import (QEasingCurve, QEvent, QPoint, QRect, QThread, QTimer,
                          QVariantAnimation, Qt, pyqtSignal)
from PyQt5.QtGui import (QColor, QCursor, QFont, QIcon, QLinearGradient, QPainter,
                         QPixmap, QRegion)
from PyQt5.QtWidgets import (QAction, QApplication, QCheckBox, QComboBox,
                             QDialog, QDoubleSpinBox, QFileDialog, QGridLayout,
                             QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit,
                             QProgressBar, QPushButton, QProgressDialog, QRadioButton,
                             QScrollArea, QSizePolicy,
                             QSlider, QSpinBox, QSystemTrayIcon, QTabWidget,
                             QTextBrowser, QTextEdit, QVBoxLayout, QWidget)

from anim_controller import AnimController
from music_controller import MusicController


def publish(ns):
    ns.update({k: v for k, v in globals().items()
               if not k.startswith("__") and k != "publish"})
