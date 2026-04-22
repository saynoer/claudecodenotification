# PYTHON_STACK.md - Python 技术栈选型

## 设计原则

1. **最小依赖**：优先使用标准库，减少运行时依赖
2. **跨平台**：统一接口，平台特定实现隔离
3. **简单运行**：无需复杂环境配置

## 技术栈选择

### 核心语言

- **Python**: 3.10+
- **包管理**: 尽量用 pip，尽量少的第三方包

### 音频播放

#### 方案 A：pygame（推荐）
```python
import pygame.mixer
pygame.mixer.init()
pygame.mixer.music.load("sound.mp3")
pygame.mixer.music.play()
```
- 优点：支持多种格式，安装简单
- 缺点：需要安装 pygame

#### 方案 B：playsound
```python
from playsound import playsound
playsound("sound.mp3")
```
- 优点：极简依赖
- 缺点：仅支持 MP3/WAV

#### 方案 C：标准库 + subprocess
```python
import subprocess
# Windows
subprocess.run(["powershell", "-c", "(New-Object Media.SoundPlayer).SoundLocation='sound.wav'; Play()"])
# Linux
subprocess.run(["aplay", "sound.wav"])
```
- 优点：零额外依赖
- 缺点：依赖系统工具

**推荐**：方案 C（零依赖）或 方案 B（如果需要简单的话）

### 通知系统

#### Windows

方案 A：win10toast（第三方库）
```python
from win10toast import ToastNotifier
toaster = ToastNotifier()
toaster.show_toast("Title", "Message")
```

方案 B：PowerShell 调用（零依赖）
```python
import subprocess
subprocess.run([
    "powershell", "-c",
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
    "$template = [Windows.UI.Notifications.ToastTemplateType]::ToastText02; "
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Claude').Show([Windows.UI.Notifications.ToastNotification]::new($template))"
])
```

**推荐**：方案 B（零依赖）

#### Linux

方案 A：dbus-python（第三方库）
```python
import dbus
session_bus = dbus.SessionBus()
notifier = session_bus.get_object('org.freedesktop.Notifications', '/org/freedesktop/Notifications')
notifier.Notify("app-name", 0, "icon", "title", "body", [], [], -1)
```

方案 B：notify-send（零依赖）
```python
import subprocess
subprocess.run(["notify-send", "Title", "Body"])
```

**推荐**：方案 B（零依赖）

### Click-to-Focus

#### Windows

使用 PowerShell + Win32 API：
```python
import subprocess
# 通过 Win32 API 查找窗口并聚焦
```

#### Linux

使用 wmctrl 或 xdotool：
```python
import subprocess
subprocess.run(["wmctrl", "-a", "window_name"])
```

### 配置管理

使用标准库 `json` 或 `configparser`：
```python
import json
with open("config.json") as f:
    config = json.load(f)
```

### Webhooks

使用标准库：
```python
import urllib.request
import json

data = json.dumps({"text": "message"}).encode()
req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
urllib.request.urlopen(req)
```

### 进程间通信

使用标准库：
- stdin/stdout：读取 JSON 协议
- 文件锁：fcntl (Unix) / msvcrt (Windows)

### 依赖总结

#### 最简化方案（零外部依赖）

| 功能 | Python 标准库方案 |
|-----|-----------------|
| 音频 | subprocess + 系统工具 |
| 通知 | subprocess + notify-send/powershell |
| Webhook | urllib.request |
| 配置 | json |
| 窗口聚焦 | subprocess + wmctrl/xdotool |

#### 推荐最小集

```txt
# requirements.txt (最小化)
pygame==2.5.0          # 音频播放（如果 subprocess 不够用）
```

### 项目结构（Python 版）

```
claude_notifications/
├── __init__.py
├── main.py              # 入口点
├── protocol.py         # 协议解析
├── config.py           # 配置管理
├── notifier.py         # 通知调度
├── audio.py            # 音频播放
├── webhook.py          # Webhook 支持
├── dedup.py            # 去重
├── git.py              # Git 集成
├── platform/           # 平台特定
│   ├── __init__.py
│   ├── windows.py     # Windows 实现
│   └── linux.py       # Linux 实现
└── sounds/            # 声音文件
```

### 运行方式

```bash
# 直接运行
python -m claude_notifications

# 或安装后运行
pip install -e .
claude-notifications
```
