#!/bin/zsh
set -eu
export LC_ALL=C LANG=C
umask 077
export PATH="/opt/homebrew/opt/postgresql@16/bin:/opt/homebrew/bin:$HOME/.local/bin:$PATH"
cd "${0:A:h}"
export ASTRAEA_HOME="$PWD/.local"
venv="$ASTRAEA_HOME/venv"
if [[ "${ASTRAEA_SECURE:-}" == 1 ]]; then
 export ASTRAEA_HOME="$ASTRAEA_HOME/private"
 export ASTRAEA_PORT=18767
fi
mkdir -p "$ASTRAEA_HOME"
if [[ ! -x "$venv/bin/python" ]]; then
 uv venv "$venv" --python 3.12
 uv pip install -p "$venv/bin/python" -r requirements.txt --index-url https://pypi.tuna.tsinghua.edu.cn/simple || uv pip install -p "$venv/bin/python" -r requirements.txt
fi
exec "$venv/bin/python" launcher.py "$@"
