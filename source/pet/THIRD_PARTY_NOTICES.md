# 小羽桌宠 · 第三方组件与版权声明

本项目自身代码以 **GNU GPL-3.0** 分发，完整许可证见项目根目录 `LICENSE`；对应源码获取地址：<https://github.com/fornow330/xiaoyu-pet>。

本文件用于说明「小羽桌宠」引用的开源软件、模型、素材和服务，以及分发时需要保留的版权与许可信息。项目自身代码、角色立绘、界面与领域插画由项目作者创作或使用 AI 图像工具生成后自行处理；不含第三方角色、商标、字体或音乐素材。

## 1. 运行与构建依赖

| 组件 | 本项目使用版本 | 许可证 | 版权 / 来源 | 用途与分发说明 |
|---|---|---|---|---|
| Python | 3.13.16 | PSF-2.0 | © Python Software Foundation | 运行时；PyInstaller 打包时一并分发，保留 PSF 许可 |
| PyQt5 | 5.15.11（内置 Qt 5.15.2） | PyQt5：GPL-3.0 / 商业双许可；Qt：LGPL-3.0 / GPL-3.0 / 商业 | © Riverbank Computing；Qt © The Qt Company | 界面、透明窗口、托盘、多媒体。**PyQt5 的 GPL 义务不能用 Qt 的 LGPL 绕过**：分发 exe 时要么整体按 GPL-3.0 并提供源码，要么购买 PyQt 商业许可 |
| numpy | 2.5.4 | BSD-3-Clause（另含 0BSD、MIT、Zlib、CC0 等，见包内 LICENSE） | © NumPy Developers | 图像 alpha、形变计算 |
| scipy | 1.18.1 | BSD-3-Clause | © SciPy Developers | 构建期抠图/腐蚀膨胀；不进入运行时 |
| Pillow | 13.0.0 | MIT-CMU | © Secret Labs AB / Pillow contributors | 构建期素材处理；不进入运行时 |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause | © Python Cryptographic Authority | 素材包解密校验（AES-GCM/PBKDF2） |
| requests | 2.34.2 | Apache-2.0 | © Kenneth Reitz 及贡献者 | 工具脚本可能使用；主程序网络请求主要用标准库 urllib |
| websockets | 17.4 | BSD-3-Clause | © Aymeric Augustin 及贡献者 | 开发者模式连接桌面文心 CDP |
| psutil | 7.2.2 | BSD-3-Clause | © Giampaolo Rodola | 领域信息板的 CPU/内存/网络/磁盘 |
| pycaw | 20260927 | MIT | © Andre Miras | 读取 Windows 音频会话，判断是否在播放音乐/视频 |
| comtypes | 1.4.17 | MIT | © Thomas Heller / Comtypes Developers | pycaw 的 COM 依赖 |
| pywin32 | 312 | PSF-2.0 | © Mark Hammond | Windows 托盘/窗口等系统接口（按环境使用） |
| PyAudio | 0.2.14 | MIT | © Hubert Pham；PortAudio © PortAudio 社区 | 麦克风录音，语音陪聊 |
| edge-tts | 7.3.1 | **LGPL-3.0**（仅 `srt_composer.py` 为 MIT） | © rany2 及贡献者 | 在线语音合成。分发时保留 LGPL 文本与源码获取方式；不要把微软音色当成本项目资产 |
| Microsoft Edge 朗读音色 | `zh-CN-XiaoyiNeural` 等 | Microsoft 在线服务条款 | © Microsoft Corporation | 仅作为在线接口参数调用；不随程序分发任何语音模型文件 |
| Vosk | 0.3.45 | Apache-2.0 | © Alpha Cephei Inc. | 离线中文语音识别 |
| vosk-model-small-cn-0.22 | 0.22 | Apache-2.0（按 Vosk 模型发布页） | © Alpha Cephei Inc. | 中文识别模型，放在 `pet\models\`；分发时保留 Apache 许可与 NOTICE |
| llama.cpp | b12283（CPU x64） | MIT | © Georgi Gerganov 及贡献者 | 本地 MNN-Pocket-0.3B 运行时；`pet\models\llm\runtime\` |
| LLVM OpenMP（libomp.dll） | 随 llama.cpp 运行时 | Apache-2.0 WITH LLVM-exception | © LLVM Project | 运行时依赖；许可证见 `runtime\LICENSE-LLVM-OpenMP` |
| MNN-Pocket-0.3B-GGUF | Q4_1，183MB | Apache-2.0 | © 阿里巴巴 MNN 团队 | 本地聊天模型；首次使用自动下载，分发安装包时按实际是否内置处理 |
| onnxruntime | 1.31.1 | MIT | © Microsoft Corporation | RapidOCR 的本地推理运行时 |
| opencv-python | 5.0.0.93 | Apache-2.0（wheel 内第三方组件按包内许可） | © OpenCV team | RapidOCR 的图像预处理；wheel 可能带入 FFmpeg 等组件，分发时以包内许可为准 |
| rapidocr_onnxruntime | 1.2.3 | Apache-2.0 | © RapidAI / RapidOCR contributors | 本地中文 OCR；不联网、不上传截图 |
| Shapely | 2.2.0 | BSD-3-Clause；wheel 捆绑 GEOS（LGPL-2.1） | © Shapely contributors；GEOS © GEOS contributors | RapidOCR 文本框几何处理；分发时保留 Shapely 与 GEOS 许可 |
| pyclipper | 1.4.0 | MIT | © fonttools / pyclipper contributors | RapidOCR 多边形裁剪 |
| PyInstaller | 6.22.3 | GPL-2.0-or-later，附特殊例外 | © PyInstaller Development Team | 仅构建工具；其例外允许打包并分发非自由程序，但仍需保留声明 |
| ffmpeg / ffplay | 本机 `D:\soft\ffmpeg`，仅调试 | LGPL/GPL（取决于编译选项） | © FFmpeg 项目及贡献者 | 没有随本项目分发；仅本地调试转 wav 时调用 |

> `requests`、`scipy`、`Pillow`、`PyInstaller` 等主要出现在构建或工具脚本中；如果最终安装包没有带入这些包，可不在安装包内重复许可文本，但项目文档仍保留完整清单，便于审计。

### 1.1 随直接依赖带入的传递依赖

| 组件 | 版本 | 许可证 | 带入方式 |
|---|---|---|---|
| aiohttp | 3.14.5 | Apache-2.0 AND MIT | edge-tts 的异步 HTTP |
| aiohappyeyeballs | 2.7.1 | PSF-2.0 | aiohttp |
| aiosignal | 1.4.0 | Apache-2.0 | aiohttp |
| attrs | 26.1.0 | MIT | aiohttp |
| frozenlist | 1.8.0 | Apache-2.0 | aiohttp |
| multidict | 7.2.1 | Apache-2.0 | aiohttp |
| propcache | 0.5.4 | Apache-2.0 | aiohttp/yarl |
| yarl | 1.25.1 | Apache-2.0 | aiohttp |
| idna | 3.20 | BSD-3-Clause | aiohttp / requests |
| certifi | 2026.10.23 | MPL-2.0 | aiohttp / requests 的 CA 证书包 |
| tabulate | 0.10.0 | MIT | edge-tts 的表格输出 |
| typing_extensions | 4.16.0 | PSF-2.0 | 多个包的兼容层 |
| cffi | 2.1.1 | MIT-0 | cryptography / vosk |
| pycparser | 3.12 | BSD-3-Clause | cffi |
| PyQt5-sip | 12.20.0 | BSD-2-Clause | PyQt5 |
| charset-normalizer | 3.5.2 | MIT | requests |
| urllib3 | 2.8.0 | MIT | requests |

这些传递依赖的版权行和完整许可证以其发行包内 `LICENSE`/`METADATA` 为准；分发时至少保留本清单、对应许可证文本和包内版权声明。`MPL-2.0` 原文见 `licenses\MPL-2.0.txt`。

## 2. 模型与语音服务的额外说明

- **edge-tts** 调用 Microsoft Edge 在线朗读服务，程序本身不包含 Microsoft 的语音模型。音色名只是调用参数；服务可用性、使用范围和地域限制以 Microsoft 的条款为准。
- **Vosk 模型**和 **MNN-Pocket-0.3B** 是独立发布的模型文件，不是本项目原创。再分发模型时，必须同时保留其 Apache-2.0 许可证、版权声明和模型来源说明，不能把模型说成本项目自制。
- **llama.cpp** 是本地推理运行时，不是本项目自研引擎。分发 `runtime\` 时保留 MIT 许可证；`libomp.dll` 另按 LLVM 许可证处理。
- 模型生成的内容由模型能力决定；本项目只做提示词约束和后处理清洗。若对外提供服务，使用方仍需自行评估生成内容的合规责任。
- 在线大模型 API（豆包·火山方舟、DeepSeek 等）是可选服务，不随本项目分发；程序只按用户填写的 Base URL 和 Key 发起 OpenAI 兼容请求，使用范围以对应服务商条款为准。桌面文心（AlwaysMyCage 开发者模式）通过本机已安装应用的调试端口转交任务，本项目不附带文心客户端，也不分发其内容。

## 3. 图片、字体与其他素材

- `pet\assets\*.png`（角色立绘、动作帧、翅膀、局部头像等）与 `pet\assets\domain\*.jpg`（星海、雨夜、极光巨像）均由项目作者使用 AI 图像工具生成，再由项目脚本抠图、裁切、调色。未使用第三方动漫角色、游戏截图、商业图库或他人摄影作品。
- 项目没有随包分发字体文件。界面使用 Qt 默认字体与 Windows 系统字体（如微软雅黑），字体版权归各自厂商，本项目只在本机调用，不再分发字体文件。
- 项目没有随包分发音乐、音效或第三方配音。语音由 edge-tts 在线合成或本机缓存产生；缓存只在用户本机，不作为项目素材分发。
- 项目中的 `fornow.cc` 等外链只是文本链接，不包含或再分发目标网站内容。

## 4. 分发检查清单

如果要发布源码或 exe：

1. 保留本文件 `THIRD_PARTY_NOTICES.md`、项目根 `LICENSE` 和 `licenses/` 目录。
2. 本项目当前按 **GPL-3.0** 分发：发布 exe 时必须同时提供完整对应源码（含 `pet/`、`tests/`、`tools/` 与构建脚本），并在“关于”或发布页写明源码获取方式；如果以后要闭源/商业分发，先购买 PyQt 商业许可，不能只换一个许可证文件。
3. 分发 `pet\models\`、`pet\models\llm\runtime\` 时，保留 Vosk、llama.cpp、libomp、MNN-Pocket-0.3B 的许可证与版权行；`pet\models\llm\LICENSE-MNN-Pocket-0.3B.txt` 必须随包。
4. 不要把 Microsoft 音色、Vosk 模型、MNN-Pocket 模型说成本项目原创；不要移除模型文件中的版权信息。
5. 若修改 edge-tts、llama.cpp 等 LGPL/MIT 组件，保留修改记录与许可证；LGPL 组件需让接收者能获取对应源码。
6. 新增任何第三方图片、字体、音乐、代码或模型前，先在本文件补充组件名、版本、许可证、版权和来源。

## 5. 许可证原文位置

- 项目根 `LICENSE`：本项目自身的 GPL-3.0 全文与源码获取说明
- `licenses\Apache-2.0.txt`：Apache License 2.0
- `licenses\MIT.txt`：MIT 通用模板（具体组件版权行见上表）
- `licenses\MIT-comtypes.txt`：comtypes 的 MIT 许可证原文
- `licenses\MIT-PyAudio.txt`：PyAudio / PortAudio 的 MIT 许可证原文
- `licenses\MIT-0.txt`：MIT No Attribution（cffi）
- `licenses\BSD-3-Clause.txt`：BSD 3-Clause
- `licenses\BSD-3-Clause-Shapely.txt`：Shapely 的 BSD 3-Clause 原文
- `licenses\LGPL-2.1-GEOS.txt`：Shapely wheel 捆绑 GEOS 的 LGPL-2.1 原文
- `licenses\BSD-2-Clause.txt`：BSD 2-Clause（PyQt5-sip）
- `licenses\LGPL-3.0.txt`：LGPL-3.0（edge-tts 包内原文，含其 MIT 部分说明）
- `licenses\GPL-3.0.txt`：GPL-3.0（PyQt5 分发适用）
- `licenses\PSF-2.0.txt`：Python 软件基金会许可证
- `licenses\MPL-2.0.txt`：Mozilla Public License 2.0（certifi）
- `pet\models\llm\runtime\LICENSE-LLVM-OpenMP`：LLVM OpenMP 许可证
- `pet\models\llm\runtime\LICENSE-llama.cpp.txt`：llama.cpp MIT 许可证
- `pet\models\llm\LICENSE-MNN-Pocket-0.3B.txt`：MNN-Pocket-0.3B 的 Apache-2.0 许可证
- `pet\models\vosk-model-small-cn-0.22\LICENSE`：Vosk 中文模型的 Apache-2.0 许可证

如许可证文本与组件官方发布页不一致，以组件官方发布页为准，并应更新本文件。
