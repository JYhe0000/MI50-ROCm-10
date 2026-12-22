# Experimental gfx906 forward ports

The stable distribution is deliberately conservative: it routes MI50 GEMM
through rocBLAS/Tensile and does not ship a newer-ISA library merely because a
host compiler can build it. Candidate components are built in an isolated
prefix, inspected for native `gfx906` code objects, and admitted to the stable
package only after runtime correctness and performance tests on a real card.

## hipBLASLt device path

The pinned ROCm 10.0 `hipblaslt` source accepts `GPU_TARGETS=gfx906` and the
host/device project configures successfully with the following policy:

```text
HIPBLASLT_ENABLE_DEVICE=ON
HIPBLASLT_ENABLE_EXTOPS=OFF
HIPBLASLT_ENABLE_MATRIX_TRANSFORM=OFF
HIPBLASLT_ENABLE_CLIENT=OFF
HIPBLASLT_ENABLE_HOST=ON
GPU_TARGETS=gfx906
```

The source checkout shipped without a `vega20`/gfx906 solution catalog, so a
plain device build emitted a zero-byte `.text` hsaco and
`build_hipblaslt_gfx906_experimental.sh` rejected it with exit status 78.

gfx906 catalog 已随本轮独立开关构建进入新包。

- Logic: `vega20` TensileLite YAML generated from derived non-MI Solutions
  (`ScheduleName=vega20`, `ArchitectureName=gfx906`, `Device 66a1`,
  `GridBased` matching; 5 exact-size keys 256³/1024³/3072³/2048×1024×512/
  257×255×129).
- Non-MFMA lowering: f32 (`v_fmac_f32`), f64 (`v_fma_f64`), and f16-HPA via
  `v_dot2_f32_f16` (`UseDotInstruction`, enabled for ISA 9.0.6 by patch 0031;
  gfx906 has that instruction). The stale `FMA_F16_HPA_MAD_MIX` component is
  ported to the current rocisa API by patch 0030. Every hsaco has a non-empty
  `.text` and zero MFMA instructions.
- Device library: `TensileCreateLibrary --architecture=gfx906` emits
  `library/gfx906/Kernels.so-000-gfx906.hsaco` plus lazy-load
  `TensileLibrary_*.dat.zlib` data.
- Runtime: a standalone host `libhipblaslt.so` (built with
  `HIPBLASLT_ENABLE_DEVICE=OFF`) plus `HIPBLASLT_TENSILE_LIBPATH=<gfx906 dir>`
  dispatches solution 0 on the MI50. Correctness: f32, f16-HPA and f64 GEMM
  match a CPU reference exactly (max_abs_err=0) at all four tested shapes,
  including the odd 257×255×129 tail case. An empty-libpath negative control
  fails with `hipModuleLoad failed`, proving the result came from this library.
- Performance (3072³, 130 W, 5 iterations, same-process rocBLAS baseline):
  f32 10.8 TFLOPS (~99% of rocBLAS 10.9), f16-HPA 20.8 (~94% of 22.1),
  f64 4.1 (~80% of 5.1). Buffers in the bench driver are zero-filled, so these
  are same-conditions relative numbers, not hardware-peak claims.
- Patches: `0030-hipblaslt-tensilelite-port-FMA_F16_HPA_MAD_MIX-to-rocisa-api.patch`
  and `0031-hipblaslt-tensilelite-enable-dot2-HPA-on-gfx906.patch`.

## 本轮打包与验证

全图构建与打包 exit 0，`MI50_ENABLE_OPENCL=ON`、`MI50_ENABLE_HIPBLASLT_GFX906=ON`，`MI50_ENABLE_EXPERIMENTAL_NEW_ISA_PORTS=OFF`。新 tar SHA256 `b00cc57af2eca808dfede4b2654d6fd90d7ddcf644bfbfcf992fabe4bebe5956`，2,341,673,843 bytes、30,168 entries。新包 `lib/libhipblaslt.so.1` 配合 gfx906 catalog 的 `verify_nn` 16/16 零误差且负控 PASS；OpenCL `vecadd-package` N=1024、bad=0，guard PASS。CK/hipTensor 未纳入此 tar。

当前 `/home/jyhe/rocm-mi50-10.0.0-mi50.5` 仍为旧安装，尚未用新 tar 替换。旧安装的 19/19 suite 结果不自动覆盖新包。

PyTorch relocatable wheel 的 archive、RECORD 与 ELF 重定位校验通过。父代理运行 `/home/jyhe/ck-w1/test_relocatable_torch.py` 完成受守卫小规模验收，exit 0、`RESULT PASS`。`torch.__file__` 断言来自临时解包 wheel，`LD_LIBRARY_PATH` 限定为新 `build/dist/rocm` 的 lib、sysdeps、llvm 库路径。sum=6，FP32/FP16/FP64 各 64×64 GEMM 对 CPU double reference 的 `max_abs_error=0`。测试环境出现缺少 NumPy 的警告；范围仅限这些小规模算子，完整回归与新包安装替换仍待完成。证据为 `artifacts/pytorch/relocatable/runtime-smoke.guard.jsonl` 及对应 `.stdout`。

## Other candidates

候选组件按实际验证范围记录，P0/P1 尚未全部完成。

- CK 独立安装 `/home/jyhe/ck-w1/install`，profiler 过滤为 25 个算子。守卫下 `run_gpu_smoke.py` 仅验证 f32/f16 × RowRow/RowCol 四组 128³ GEMM，均启用 CPU reference、exit 0，运行真实 23+ DL 实例。`time_kernel=0` 的 0 ms/inf 不属于性能结果；其他算子和尺寸待验证。
- hipTensor 独立 partial 安装 `/home/jyhe/hiptensor-stride-fix/install`，permutation(512)、binary(512)、reduction(32) 及单点负控通过。output stride 修复已进入补丁 0035，SHA256 `ef3e56096040daf1247b1cb0113365876e4f098d59105c510ba8a4e560712b0b`，source/patch locks 与队列校验通过。contraction API 仍返回 `NOT_SUPPORTED`；独立 DL 原型 12 用例 GPU 通过，public API 编译与验证待完成。
- AOTriton / flash attention: audited the upstream checkout
  (`AOTRITON_SUPPORTED_GPUS` has gfx90a/942/950/gfx11xx/gfx12xx/1250 only, no
  gfx906); the flash kernels are per-architecture flydsl/MFMA kernels. A
  gfx906 port is new wave64 non-MFMA kernel development, not a data-only
  forward port. PyTorch therefore keeps eager/math SDPA.
- hipSPARSELt: structured-sparse implementation requires MFMA; rocSPARSE
  remains the fallback.
- OpenCL / ocl-clr 已完成启用后的全图重编与打包，包内 vector-add 验证范围见上文。

本轮仅取消用户单卡范围外的 P2 多设备任务，其余未验证项继续保留。
