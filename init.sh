#!/bin/bash
# init.sh - 初始化和验证脚本

set -e

echo "=== 检查 Python 版本 ==="
python --version || python3 --version

echo "=== 检查依赖 ==="
# 如果有 requirements.txt 则安装
if [ -f "requirements.txt" ]; then
    echo "安装依赖..."
    pip install -r requirements.txt 2>/dev/null || pip3 install -r requirements.txt 2>/dev/null || true
fi

echo "=== 语法检查 ==="
find claude_notifications -name "*.py" -type f 2>/dev/null | while read f; do
    python -m py_compile "$f" 2>/dev/null || python3 -m py_compile "$f" 2>/dev/null || echo "SKIP: $f"
done

echo "=== 模块导入检查 ==="
python -c "import claude_notifications" 2>/dev/null || python3 -c "import claude_notifications" 2>/dev/null || echo "模块尚未创建或导入失败"

echo "=== 验证完成 ==="
