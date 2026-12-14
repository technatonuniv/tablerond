#!/bin/sh
set -eu
cd "${0%/*}"
case "$(/usr/bin/uname -m)" in
  arm64) arch=arm64 ;;
  x86_64) arch=x64 ;;
  *) echo "Unsupported Mac architecture"; exit 1 ;;
esac
export TABLEROND_HOME="${TABLEROND_HOME:-$PWD/data}"
exec "$PWD/runtime/Tablerond-macOS-$arch" "$@"
