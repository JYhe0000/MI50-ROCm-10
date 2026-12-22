#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)"
SOURCE_ROOT="${SOURCE_ROOT:-${ROOT_DIR}/../fetch/TheRock/rocm-libraries/projects/hiptensor}"
BUILD_DIR="${BUILD_DIR:-${ROOT_DIR}/../build/hiptensor-dl-gfx906}"
INSTALL_PREFIX="${INSTALL_PREFIX:-${ROOT_DIR}/../artifacts/hiptensor-dl-gfx906}"
CK_PREFIX="${CK_PREFIX:-${ROOT_DIR}/../ck-w1/install}"
ROCM_ROOT="${ROCM_ROOT:-}"
JOBS="${JOBS:-4}"

if [[ "${1:-}" == "--help" ]]; then
  cat <<'HELP'
Usage: build_dl_addon.sh [--configure-only]

Builds the opt-in standalone hipTensor gfx906 FP32 DL add-on from the pinned
rocm-libraries source and local Composable Kernel/ROCm prefixes. It does not
install into or change a system ROCm prefix. Set SOURCE_ROOT, BUILD_DIR,
INSTALL_PREFIX, CK_PREFIX, ROCM_ROOT and JOBS to override paths.

Supported contraction is FP32 Scale/Bilinear for identity elementwise ops.
Tensor dimensions must fold into contiguous row-major matrices with positive
representable strides. Packed contractions require K divisible by 32. The
configured destination is a separate add-on install prefix.
HELP
  exit 0
fi

MODE="${1:-}"
if [[ -n "$MODE" && "$MODE" != "--configure-only" ]]; then
  echo "unknown argument: $MODE" >&2
  exit 2
fi
[[ -n "$ROCM_ROOT" ]] || { echo "set ROCM_ROOT to the existing ROCm prefix" >&2; exit 2; }
[[ "$JOBS" =~ ^[1-9][0-9]*$ ]] || { echo "JOBS must be positive" >&2; exit 2; }
for path in "$SOURCE_ROOT/CMakeLists.txt" "$CK_PREFIX/lib/cmake/composable_kernel/composable_kernelConfig.cmake" "$ROCM_ROOT/lib/cmake/hip/hip-config.cmake"; do
  [[ -f "$path" ]] || { echo "required input missing: $path" >&2; exit 2; }
done
cmake_bin="$(command -v cmake || true)"
if [[ -z "$cmake_bin" && -x "$ROOT_DIR/.venv-build/bin/cmake" ]]; then cmake_bin="$ROOT_DIR/.venv-build/bin/cmake"; fi
[[ -n "$cmake_bin" ]] || { echo "cmake not found" >&2; exit 2; }

export LC_ALL=C LANG=C
export CMAKE_BUILD_PARALLEL_LEVEL="$JOBS"
export PATH="$ROCM_ROOT/bin:$PATH"
export LD_LIBRARY_PATH="$ROCM_ROOT/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
"$cmake_bin" -S "$SOURCE_ROOT" -B "$BUILD_DIR" \
  -DCMAKE_CXX_COMPILER="$ROCM_ROOT/bin/amdclang++" \
  -DCMAKE_PREFIX_PATH="$CK_PREFIX;$ROCM_ROOT" \
  -DCMAKE_INSTALL_PREFIX="$INSTALL_PREFIX" \
  -DGPU_TARGETS=gfx906 \
  -DHIPTENSOR_ENABLE_CONTRACTION=OFF \
  -DHIPTENSOR_ENABLE_DL_CONTRACTION=ON \
  -DHIPTENSOR_BUILD_TESTS=OFF \
  -DHIPTENSOR_BUILD_SAMPLES=OFF \
  -DHIPTENSOR_DEFAULT_STRIDES_COL_MAJOR=OFF \
  -DCMAKE_BUILD_TYPE=Release
if [[ "$MODE" == "--configure-only" ]]; then exit 0; fi
"$cmake_bin" --build "$BUILD_DIR" --target hiptensor --parallel "$JOBS"
"$cmake_bin" --install "$BUILD_DIR"
