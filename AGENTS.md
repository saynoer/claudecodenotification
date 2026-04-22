# AGENTS.md - claude-notifications-go Python Rewrite

## 项目目标

将 claude-notifications-go (Go 语言) 重写为 Python 语言实现，保持核心功能：
- 跨平台通知（Windows/Linux，非 macOS）
- 6 种通知类型：Task Complete, Review Complete, Question, Plan Ready, Session Limit, API Error
- Click-to-focus（Windows/Linux）
- Git branch 显示在通知标题
- Webhooks（Slack, Discord, Telegram 等）
- 音频播放（MP3/WAV/FLAC/OGG/AIFF）

## 技术约束

- **Python 版本**：Python 3.10+
- **依赖策略**：尽量少依赖外部库，优先使用标准库
- **平台支持**：Windows 10+, Linux (x64 & ARM64)，暂不支持 macOS
- **音频库**：可考虑用 `pygame` 或 `playsound`（如果需要）
- **通知库**：Windows 用 `win10toast` 或直接调用 PowerShell；Linux 用 `notify-send` 或 DBus
- **跨平台**：统一接口，平台特定实现隔离

## 启动流程

开始工作前：
1. 读取 ARCHITECTURE.md 了解原项目架构
2. 读取 PYTHON_STACK.md 了解技术选型
3. 读取 feature_list.json 了解功能清单和状态
4. 读取 progress.md 了解当前进度

## 工作规则

- **一次一个功能**：按 feature_list.json 的顺序逐个实现
- **验证优先**：每个功能实现后必须验证再claiming done
- **模块隔离**：平台特定代码放在单独的 module/package 中
- **更新状态**：每次完成功能后更新 feature_list.json 和 progress.md

## 功能优先级

1. **Phase 1 - 核心基础设施**
   - 项目结构搭建
   - 配置管理
   - 协议解析（与 Claude Code 的通信协议）

2. **Phase 2 - 通知系统**
   - 基础通知发送
   - Windows 通知
   - Linux 通知（DBus/notify-send）
   - Click-to-focus

3. **Phase 3 - 音频**
   - 音频播放
   - 音量控制
   - 音频设备选择

4. **Phase 4 - Webhooks**
   - 基础 webhook 框架
   - Slack/Discord/Telegram 支持
   - 重试、熔断、限流

5. **Phase 5 - Git 集成**
   - Git branch 检测
   - 通知标题格式化

## 会话结束前

1. 更新 progress.md
2. 更新 feature_list.json
3. 记录阻塞和风险
4. 提交变更（如果是在 git 仓库中）

## Definition of Done

一个功能完成当且仅当：
- [ ] 代码实现完成
- [ ] 基本单元测试通过
- [ ] 功能验证通过（手动或自动）
- [ ] 已记录证据
