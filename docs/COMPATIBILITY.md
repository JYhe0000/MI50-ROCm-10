# MI50 compatibility delta

This project is an unofficial ROCm 10.x user-space forward-port for `gfx906`.
It is not an AMD-supported ROCm release and it does not replace Linux
`amdgpu`/KFD or the required Vega20 firmware.

## Baselines

TheRock's current publication layout identifies ROCm 10.0 as the stable
release stream and ROCm 10.1 as a nightly stream. This project therefore keeps
the reproducible 10.0 lock as its release base; a 10.1 change is admitted only
as a commit-pinned cherry-pick after gfx906 code-generation, dispatch and
hardware evidence exists. A mutable nightly package or branch is never used as
an implicit dependency. See TheRock's [release-stream layout](https://github.com/ROCm/TheRock/blob/main/docs/development/s3_buckets.md).

| Area | Last upstream MI50-oriented baseline | This project |
| --- | --- | --- |
| ROCm user space | ROCm 5.7 was the last broadly supported `gfx906` release; later releases kept varying legacy pieces but removed MI50 from the official matrix | ROCm/TheRock 10.0.0 sources, pinned in `sources.lock.json`, with a gfx906-only build and a small patch queue |
| Kernel/runtime | Linux `amdgpu`/KFD and LLVM still understand Vega20/gfx906 | Reuses the host driver and builds target-scoped ROCr, COMGR, HIP and device libraries; no `HSA_OVERRIDE_GFX_VERSION` |
| GEMM | Mature gfx906 rocBLAS/Tensile data in older releases | Rebuilds/validates Vega20 assets, returns `NOT_IMPLEMENTED` instead of aborting if data is missing, and keeps rocBLAS as the correctness fallback; FP16/FP32/FP64 are in the main smoke and INT8→INT32 `rocblas_gemm_ex` is isolated as a validate-per-kernel path |
| Sparse/solver | Legacy rocSPARSE SpMV v1 was the broadly available route | Probes ROCm 10 SpMV-v2 (two-stage analysis/compute) on gfx906 and uses v1 only as an explicit `NOT_IMPLEMENTED` fallback; rocSOLVER LU remains native-tested |
| Runtime execution | HIP streams/events and synchronous launches were the baseline | Adds a separate HIP graph-capture/instantiate/launch gate using native gfx906 code; graph support is not promoted until MI50 execution passes |
| Runtime compilation | Ahead-of-time `hipcc` was the only pre-hardware compiler check | Adds HIPRTC COMGR compilation and module-launch coverage for a real gfx906 code object; module execution remains hardware-gated |
| BLAS front end | hipBLAS could inherit a newer hipBLASLt provider on newer builds | Adds a native hipBLAS SGEMM gate with hipBLASLt explicitly disabled, proving the supported gfx906→rocBLAS dispatch once hardware is present |
| INT8 ISA primitive | Higher-level INT8 support is catalog-dependent | Adds a native GCN5.1 packed dot4 correctness gate as a fallback building block; it does not promote full INT8 GEMM or quantized LLM support by itself |
| INT8 fallback GEMM | No guaranteed ROCm 10 gfx906 INT8 catalog | Adds a correctness-only packed-dot4 INT8→INT32 GEMM fallback with scalar tail handling; performance and integration remain hardware-gated |
| Deep learning | MIOpen legacy/assembly paths were the practical MI50 route | Retains those paths where the ROCm 10 source data exists; newer kernels must pass gfx906 code-object and hardware tests |
| PyTorch | Older ROCm/PyTorch combinations are the known compatibility route | PyTorch is built against this stack with `PYTORCH_ROCM_ARCH=gfx906`, eager/math SDPA defaults, and flash/AOTriton disabled until ported |
| LLM inference | No official ROCm 10 MI50 package | llama.cpp HIP with native gfx906 is the primary pre-hardware packaging target; FP16/FP32 and tested quantized GGUF are supported paths |
| OpenCL | Optional ROCm runtime component; not required for HIP/LLM inference | Disabled by default in the minimal Linux builder because ocl-clr requires host OpenGL development packages; opt in with `MI50_ENABLE_OPENCL=ON` when those dependencies are provisioned |
| Windows | No qualified native Windows MI50 ROCm product path | Deferred. Linux is v1; WSL is useful for builds but is not a GPU-support claim |

## Forward-port policy

当前构建按独立开关启用 OpenCL 和 hipBLASLt，实验总开关保持 OFF。rocBLAS 默认继续使用 gfx906 Tensile；hipSPARSELt、rocWMMA 和当前矩阵核心专用路径维持原有边界。

全图构建与打包 exit 0，`MI50_ENABLE_OPENCL=ON`、`MI50_ENABLE_HIPBLASLT_GFX906=ON`，`MI50_ENABLE_EXPERIMENTAL_NEW_ISA_PORTS=OFF`。新 tar SHA256 `b00cc57af2eca808dfede4b2654d6fd90d7ddcf644bfbfcf992fabe4bebe5956`，2,341,673,843 bytes、30,168 entries。新包 `lib/libhipblaslt.so.1` 配合 gfx906 catalog 的 `verify_nn` 16/16 零误差且负控 PASS；OpenCL `vecadd-package` N=1024、bad=0，guard PASS。CK/hipTensor 未纳入此 tar。

当前 `/home/jyhe/rocm-mi50-10.0.0-mi50.5` 仍为旧安装，尚未用新 tar 替换。旧安装的 19/19 suite 结果不自动覆盖新包。

CK 独立安装 `/home/jyhe/ck-w1/install`，profiler 过滤为 25 个算子。守卫下 `run_gpu_smoke.py` 仅验证 f32/f16 × RowRow/RowCol 四组 128³ GEMM，均启用 CPU reference、exit 0，运行真实 23+ DL 实例。`time_kernel=0` 的 0 ms/inf 不属于性能结果；其他算子和尺寸待验证。

hipTensor 独立 partial 安装 `/home/jyhe/hiptensor-stride-fix/install`，permutation(512)、binary(512)、reduction(32) 及单点负控通过。output stride 修复已进入补丁 0035，SHA256 `ef3e56096040daf1247b1cb0113365876e4f098d59105c510ba8a4e560712b0b`，source/patch locks 与队列校验通过。contraction API 仍返回 `NOT_SUPPORTED`；独立 DL 原型 12 用例 GPU 通过，public API 编译与验证待完成。

PyTorch relocatable wheel 的 archive、RECORD 与 ELF 重定位校验通过。父代理运行 `/home/jyhe/ck-w1/test_relocatable_torch.py` 完成受守卫小规模验收，exit 0、`RESULT PASS`。`torch.__file__` 断言来自临时解包 wheel，`LD_LIBRARY_PATH` 限定为新 `build/dist/rocm` 的 lib、sysdeps、llvm 库路径。sum=6，FP32/FP16/FP64 各 64×64 GEMM 对 CPU double reference 的 `max_abs_error=0`。测试环境出现缺少 NumPy 的警告；范围仅限这些小规模算子，完整回归与新包安装替换仍待完成。证据为 `artifacts/pytorch/relocatable/runtime-smoke.guard.jsonl` 及对应 `.stdout`。

单卡范围内的 P0/P1 尚未全部完成，仅 P2 多设备任务取消。历史实验性能见 `EXPERIMENTAL_PORTS.md`，不可作为本轮新包的全套性能验证。

The important non-negotiable difference is feature honesty: MI50 has wave64
GCN5.1 execution but no matrix cores and no native BF16/FP8 instructions. The
stack therefore reports BF16/FP8/WMMA as unsupported rather than silently
emulating or pretending that a newer ISA is present.

## What “latest compatible” means here

The target is not to copy every ROCm 10 label onto MI50. A feature is accepted
only when all of the following are true:

1. Its compiler/device library code can emit a real `gfx906` code object.
2. Runtime dispatch does not select a newer-ISA object or assume matrix cores.
3. Package validation finds the required target data and no forbidden override.
4. A real MI50 correctness test passes when hardware is available.
5. Performance is compared with the closest working MI50 baseline; a regression
   greater than 5% needs a documented correctness/stability justification.

Until item 4 is complete, reports and artifacts carry the explicit
`GPU-test-pending`/artifact-only status.

References: [ROCm release notes](https://rocm.docs.amd.com/en/develop/about/release-notes.html),
[TheRock GPU readiness](https://github.com/ROCm/TheRock/blob/main/SUPPORTED_GPUS.md),
[LLVM AMDGPU usage](https://rocm.docs.amd.com/projects/llvm-project/en/latest/LLVM/llvm/html/AMDGPUUsage.html).