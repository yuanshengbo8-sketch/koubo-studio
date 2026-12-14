#!/bin/bash
cd "$(dirname "$0")"
echo "=================================================="
echo "  口播工作台 · 安装（只需要运行一次）"
echo "=================================================="

# 1. 找 Python：只用 3.10–3.12（3.13 及以上有些组件还没有安装包）
pyver() { "$1" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null; }
ok_ver() { case "$1" in 3.10|3.11|3.12) return 0;; *) return 1;; esac; }
PY=""; SEEN=""
for c in python3.12 python3.11 python3.10 \
         /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 \
         /Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11 \
         /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 /usr/local/bin/python3.12 /usr/local/bin/python3.11 \
         python3; do
  if command -v "$c" >/dev/null 2>&1; then
    v=$(pyver "$c")
    [ -n "$v" ] && SEEN="$SEEN $v"
    if ok_ver "$v"; then PY="$c"; break; fi
  fi
done
if [ -z "$PY" ]; then
  echo ""
  if [ -n "$SEEN" ]; then
    echo "❌ 你电脑上的 Python 版本是:$SEEN，太新或太旧，有些组件装不上。"
  else
    echo "❌ 没找到 Python。"
  fi
  echo "   请到 https://www.python.org/downloads/ 往下翻，下载安装 Python 3.12（不用卸载已有的版本），"
  echo "   装好后重新双击本脚本。"
  read -p "按回车退出"; exit 1
fi
echo "使用 Python $(pyver "$PY")（$PY）"

# 2. 独立运行环境：版本不对或坏了就重建
if [ -x .venv/bin/python ] && ! ok_ver "$(pyver .venv/bin/python)"; then
  echo "旧的运行环境版本不对，重新创建……"; rm -rf .venv
fi
if [ ! -x .venv/bin/python ]; then
  echo "[1/2] 创建独立运行环境……"
  "$PY" -m venv .venv || { echo "❌ 创建运行环境失败"; read -p "按回车退出"; exit 1; }
else
  echo "[1/2] 运行环境已存在，继续安装组件……"
fi
VPY=.venv/bin/python
$VPY -m pip install -q -U pip --timeout 30 >/dev/null 2>&1 || $VPY -m pip install -q -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple >/dev/null 2>&1

# 3. 安装 requirements.txt 里列的组件：先官方源，失败再用清华镜像
echo "[2/2] 安装组件……"
BAD=0
if grep -qE '^[^#[:space:]]' requirements.txt 2>/dev/null; then
  $VPY -m pip install -q -r requirements.txt --timeout 30 || {
    echo "   官方源失败，改用清华镜像重试……"
    $VPY -m pip install -q -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --timeout 30 || BAD=1
  }
fi
chmod +x start_mac.command 2>/dev/null

echo ""
if [ "$BAD" -eq 0 ]; then
  echo "✅ 安装完成！以后双击 start_mac.command 启动。"
else
  echo "⚠️  有组件没装上（多半是网络问题）。直接再双击一次本脚本就行。"
  echo "   如果还是失败，把这个窗口截图发给作者。"
fi
read -p "按回车关闭"
