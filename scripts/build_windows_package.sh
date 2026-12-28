#!/usr/bin/env bash
# Rebuild the self-contained Windows USB package in dist/DeepDeep-Windows.
#
# What it bundles:
#   app\python\             Windows embeddable Python 3.11 + preinstalled win_amd64 packages
#   app\model\              Qwen2.5-1.5B-Instruct (ModelScope mirror — fast from China)
#   app\...                 DeepDeep source, templates, static, docs
#   launchers + guide       from packaging/windows and docs/WINDOWS-GUIDE.md
#
# Requires: macOS/Linux host with Python 3.10+, zip, curl, unzip.
# Download the model manually if curl cannot resume on your network.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$ROOT/dist/DeepDeep-Windows"
APP="$DIST/app"
SITE="$APP/python/Lib/site-packages"
MODEL_BASE="https://modelscope.cn/models/Qwen/Qwen2.5-1.5B-Instruct/resolve/master"
PYPI="https://mirrors.aliyun.com/pypi/simple/"
TORCH_WHEEL="https://mirrors.aliyun.com/pytorch-wheels/cpu/torch-2.14.0%2Bcpu-cp311-cp311-win_amd64.whl"

echo "==> Cleaning dist"
rm -rf "$DIST"
mkdir -p "$APP/python" "$APP/model" "$APP/data/docs" "$APP/docs"

echo "==> Python 3.11 embeddable"
curl -sL -o /tmp/pyembed.zip https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip
unzip -q -o /tmp/pyembed.zip -d "$APP/python"
printf 'python311.zip\n.\nLib\\site-packages\nimport site\n' > "$APP/python/python311._pth"

echo "==> Windows packages (win_amd64 / cp311)"
python3 -m pip install --progress-bar off \
  --target "$SITE" \
  --only-binary=:all: --platform win_amd64 --implementation cp \
  --python-version 3.11 --abi cp311 \
  -i "$PYPI" \
  "$TORCH_WHEEL" "transformers==4.57.6" "huggingface-hub>=0.24" \
  "colorama>=0.4.6" "Markdown>=3.7" "Flask>=3.0"
rm -rf "$SITE/bin"

echo "==> Model (Qwen2.5-1.5B-Instruct, ~3.1 GB)"
for f in config.json generation_config.json merges.txt tokenizer.json \
         tokenizer_config.json vocab.json LICENSE README.md model.safetensors; do
  curl -sL --retry 3 -C - -o "$APP/model/$f" "$MODEL_BASE/$f"
done

echo "==> App sources"
for f in main.py brain.py config.py memory.py rag.py websearch.py application.py cli.py gui.py requirements.txt README.md; do
  cp "$ROOT/$f" "$APP/$f"
done
cp -R "$ROOT/templates" "$ROOT/static" "$APP/"
cp "$ROOT/docs/WINDOWS-GUIDE.md" "$APP/docs/"
touch "$APP/data/docs/.gitkeep"

echo "==> Launchers and guides"
cp "$ROOT/packaging/windows/START DeepDeep.bat" "$DIST/"
cp "$ROOT/packaging/windows/START DeepDeep (Terminal).bat" "$DIST/"
cp "$ROOT/packaging/windows/CHECK setup.bat" "$DIST/"
cp "$ROOT/packaging/windows/README.txt" "$DIST/"
[ -f "$ROOT/packaging/windows/START HERE.html" ] && cp "$ROOT/packaging/windows/START HERE.html" "$DIST/"

echo "==> Zip"
cd "$ROOT/dist"
rm -f DeepDeep-Windows.zip
zip -r -1 -q DeepDeep-Windows.zip DeepDeep-Windows
ls -lh DeepDeep-Windows.zip
