# MI50-ROCm-10

[简体中文](README.md) | English

A forward-port project for ROCm 10.x on a single 16GB MI50 (Vega20 / gfx906), version `10.0.0+mi50.5`.

This project supports only a single 16GB MI50.

This directory does not contain build artifacts.

Repository: `git@github.com:JYhe0000/MI50-ROCm-10.git`

License: MIT, see [LICENSE](LICENSE).

## Directory structure

| Path                        | Contents                                                                                                                                                                                                               |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `patches/`                  | 39 sequentially applied ROCm 10 → gfx906 patches (`0001`–`0039`), with itemized notes in `patches/README.md`; `patches/downstream/pytorch/` contains 4 additional PyTorch downstream patches                           |
| `scripts/`                  | Build, packaging, installation, verification, and gate scripts; the full-tree entry point is `scripts/build_therock_gfx906.sh`, and `scripts/build/{pytorch,llama.cpp,hiptensor}/` contains upper-layer build wrappers |
| `tests/`                    | Host unit tests and HIP / rocBLAS / MIOpen / RCCL smoke-test sources                                                                                                                                                   |
| `catalog/hipblaslt/gfx906/` | hipBLASLt gfx906 Tensile catalog (`vega20_nt_{f16,f32,f64}.yaml`, `vega20_nn_f16_staggeru16.yaml`)                                                                                                                     |
| `docs/`                     | Compatibility, experimental port, hardware validation, build recovery, and other documentation; the original scaffold README is archived as `docs/SCAFFOLD_README.md`                                                  |
| `support-matrix.json`       | Machine-readable component support matrix (`project_version`, component status, and policy)                                                                                                                            |
| `sources.lock.json`         | Upstream repository pins, patch SHA-256 values, policies, and catalog inputs                                                                                                                                           |
| `downstream.lock.json`      | Downstream (PyTorch) patch lock                                                                                                                                                                                        |
| `IMPLEMENTATION_STATUS.md`  | Implementation status                                                                                                                                                                                                  |
| `containers/ubuntu-24.04/`  | Reproducible build container definition                                                                                                                                                                                |
| `requirements-dev.txt`      | Host test dependency (pytest)                                                                                                                                                                                          |

## Upstream source pins

All pins are recorded in `sources.lock.json`. Run `scripts/verify_source_lock.py` before building for strict verification.

| Repository     | commit                                     |
| -------------- | ------------------------------------------ |
| TheRock        | `16adc4d875fd4f65ea23c7c84e1c66706fde3047` |
| rocm-libraries | `8d1ae90eff7d022f26019ec55b2ec6a7674b3112` |
| rocm-systems   | `6b0e43f341195e203754e08f850e437ff2fc09f9` |
| llvm-project   | `8f497e0992fb7513f7f78a6f6b6f1056c375e961` |

## Reproduction entry point

1. Check out the repositories listed in `sources.lock.json` at their locked commits, including submodule mappings.
2. Pass strict mode in `scripts/verify_source_lock.py` and `scripts/verify_patch_lock.py`.
3. Apply the `patches/` queue with `scripts/apply_patch_queue.py` (39 items).
4. Build the full tree with `scripts/build_therock_gfx906.sh` using the `MI50_ENABLE_OPENCL` and `MI50_ENABLE_HIPBLASLT_GFX906` switches. The toolchain and environment variables needed for a no-sudo build are described in `docs/BUILD_RECOVERY.md`.
5. Install to a prefix with `scripts/install_rocm_mi50.py` with `LC_ALL=C LANG=C`, then recheck ELF dependencies. Use `scripts/mi50_validation_suite.py` for the validation suite.

## Floating-point performance

![MI50 floating-point performance comparison](docs/images/mi50-floating-point-performance-comparison.png)

The public ROCm 7.0.2 reference data in the chart comes from [MI50TorchRecipe](https://github.com/ToJupiter/MI50TorchRecipe). The project data comes from the PyTorch floating-point matrix multiplication tests in this repository.

| Floating-point precision | Matrix size   | This project |
| ------------------------ | -------------:| ------------:|
| FP32 single precision    | 4096 × 4096   | 9.2913       |
| FP32 single precision    | 8192 × 8192   | 9.5806       |
| FP32 single precision    | 16384 × 16384 | 9.2590       |
| FP16 half precision      | 4096 × 4096   | 13.7749      |
| FP16 half precision      | 8192 × 8192   | 16.8894      |
| FP16 half precision      | 16384 × 16384 | 16.7827      |

### Floating-point results compared with Windows ZLUDA

![MI50 floating-point performance comparison between Linux ROCm 10 and Windows ZLUDA](docs/images/mi50-floating-point-windows-zluda-comparison.png)

Benchmark methods, software stacks, and operating conditions differ. The Windows measurements are documented in the [Precision and performance section of ComfyUI Aki Bundle on AMD MI50](https://github.com/Bosco1262/ComfyUI-aki-Deployment-for-AMD-MI50#precision-and-performance-measured).

See [GEMM usage guide](docs/TUNABLE_GEMM.md) for the runtime environment and configuration-loading method.

## Feature support matrix

### Supported (validated on MI50)

| Feature                       | Description                                                                                                                                                                                                                                                                                                                                                                                   |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Kernel driver and firmware    | Inbox `amdgpu`/KFD, Vega20 firmware; `gfx906:sramecc+:xnack-`, 60 CU, wave64, 16 GiB HBM                                                                                                                                                                                                                                                                                                      |
| Compiler and runtime          | LLVM/AMDGPU gfx906 codegen, ROCr, HIP runtime/comgr, HIPRTC, graph, RDC; HIP 7.15.26333; does not use `HSA_OVERRIDE_*`                                                                                                                                                                                                                                                                        |
| Math libraries                | rocBLAS/Tensile (f16/f32/f64; INT8 by kernel), hipBLAS (rocBLAS fallback), rocSOLVER, rocSPARSE (not hipSPARSELt), rocFFT, rocRAND, rocPRIM/rocThrust                                                                                                                                                                                                                                         |
| Deep learning libraries       | MIOpen (retained gfx906 database, legacy/assembly solver)                                                                                                                                                                                                                                                                                                                                     |
| Communication                 | RCCL single-device all-reduce (single-card only)                                                                                                                                                                                                                                                                                                                                              |
| OpenCL                        | OpenCL / ocl-clr (`MI50_ENABLE_OPENCL=ON`); vecadd N=1024, bad=0                                                                                                                                                                                                                                                                                                                              |
| Diagnostics                   | rocminfo, amd-smi (marketing name is Radeon Pro VII, VBIOS reflashed)                                                                                                                                                                                                                                                                                                                         |
| Distribution                  | Historical validation used the main tar `rocm-10.0.0+mi50.5-mi50-gfx906-linux.tar.gz`, wheels `rocm_sdk_core` / `rocm_sdk_libraries` / `rocm_sdk_devel` / `rocm_sdk_device_gfx906` / `rocm_profiler`, and `<install-prefix>` installation. The 1281-ELF dependency audit passed and the formal GPU suite was 19/19. These tar/wheel artifacts are not included in the current source delivery |
| Upper-layer inference         | llama.cpp HIP (full gfx906 device bundle, including wave64 non-MFMA `fattn-vec`/`fattn-tile` flash-attention kernels) + LLama-GUI Custom backend; 9B Q8_0 generation 68.5–69.5 t/s, pp ~857 t/s                                                                                                                                                                                               |
| PyTorch                       | 2.13.0a0+gitcf30153 relocatable wheel (gfx906, math SDPA); sum and f32/f16/f64 64² GEMM have zero error against the CPU reference; `is_bf16_supported()` / `is_tf32_supported()` return False on gfx906                                                                                                                                                                                       |
| rocBLAS client norms          | Patch 0037 fixes xLASSQ/xCOMBSSQ square-scaling ratio and zero-reference relative norms; GTest 10/10, all 18 norm retests finite                                                                                                                                                                                                                                                              |
| Interactive tool presentation | Patch 0038 (`amd-smi version`, `rocm-smi`, `rocm-smi --version`) and 0039 (`hipconfig --version`) print MI50 character art and formatted tables when stdout is a TTY and `MI50_CLI_PLAIN=1` is unset. Non-TTY output, pipes, and scripts retain the original output. `NO_COLOR`/`TERM=dumb` disable colors                                                                                    |

### Partially supported / experimental (forward-port-candidate, limited scope)

| Feature                              | Validated scope                                                                                                                                                                                         | Not covered / limitations                                                                                                                                                                                                                          |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| hipBLASLt gfx906                     | Separate switch `MI50_ENABLE_HIPBLASLT_GFX906=ON` (experimental master switch OFF); catalog NT f16/f32/f64 + NN f16 (patches 0030–0034); verify_nn 16/16 zero error + negative control                  | Performance of other shapes/types not tested; rocBLAS remains the default backend                                                                                                                                                                  |
| Composable Kernel                    | gfx906 DL kernels (patch `0032`); f32/f16 × RowRow/RowCol four 128³ GEMM smoke tests; historical validation used the separate addon `ck-gfx906.tar.gz`                                                  | Other operators, sizes, and performance not tested; not included in the main tar, and the addon is not included in the current source delivery                                                                                                     |
| hipTensor                            | Partial backend + DL addon (patches 0035/0036); permutation/binary/reduction, 12 DL cases; contraction only FP32 packed / K%32=0 / Scale / Bilinear (4 numerical + 4 negative controls + 10 rejections) | Other contractions return `NOT_SUPPORTED`; public API compilation verification is incomplete; not included in the main tar, relocation has not been fully accepted                                                                                 |
| PyTorch extensions                   | Downstream patches 0001–0004 (gfx906 bf16/tf32 queries, hipBLASLt fp16-only non-batched shape window)                                                                                                   | Full regression not run. NumPy was not included in the reference validation environment, so tensor/NumPy interoperability has not been accepted                                                                                                    |
| llama.cpp / GUI (`<install-prefix>`) | `--list-devices` works in `<install-prefix>`                                                                                                                                                            | Actual model generation in `<install-prefix>` has not been retested, as the model is loaded by the user. `Qwen4-35B…IQ2_XS.gguf` (arch `qwen4exp`) lacks `per_layer_token_embd.weight` and requires an updated llama.cpp snapshot or another model |
| DPM / power                          | Manual configuration, SCLK 1153–1700 MHz, MCLK 1000 MHz, 190 W. The target system provides the `mi50-gfx-profile.service` configuration                                                                 | UE root cause is unconfirmed (system-level DPM workaround). Automatic application at boot remains to be checked after reboot on the target system                                                                                                  |

### Unsupported (hardware limitation or explicitly excluded)

| Feature                                                                                         | Reason / handling                                                                                                                                                                             |
| ----------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Native BF16 arithmetic, FP8                                                                     | gfx906 has no native hardware support (`unsupported-native`)                                                                                                                                  |
| rocWMMA                                                                                         | Upstream marks gfx906 as fundamentally incompatible                                                                                                                                           |
| hipSPARSELt structured sparsity                                                                 | ROCm 10 has only newer MFMA logic; rocSPARSE fallback                                                                                                                                         |
| AOTriton / flash-attention (MFMA version)                                                       | No gfx906 kernel; PyTorch keeps math SDPA. New wave64 non-MFMA kernels are technically feasible (`v_dot2_f32_f16`, `v_pk_fma_f16` are supported by gfx906), but no work item has been created |
| Triton / FlyDSL, ComfyUI, vLLM, SGLang, AMD Primus, ROCm.AI (Hyperloom / AMD Skills / ROCm CLI) | Outside the locked ROCm 10.0 source or this project's delivery scope; PyTorch builds with `USE_TRITON=0`; upstream vLLM is `unsupported-on-gfx906` (experimental fork only)                   |
| Native Windows                                                                                  | Linux-first; WSL can only serve as a build host (`docs/WINDOWS_WSL.md`)                                                                                                                       |
| Multi-card / rocSHMEM                                                                           | Scope explicitly removed, single-card only                                                                                                                                                    |
| VCN media encode/decode                                                                         | Missing `vega20_vcn.bin` firmware                                                                                                                                                             |
| New hardware (RX 9050, etc.) and later ROCm 10.1/10.2 optimizations                             | The project locks TheRock 10.0 source and targets MI50/gfx906 only                                                                                                                            |

### Not covered

- Include 0037 in the main distribution tar and wheels, repackage, and update provenance. 0038/0039 are likewise not in the tar. Deployment state from reference validation does not form part of the current source delivery.
- Check automatic DPM application by `mi50-gfx-profile.service` after reboot on the target system and confirm the UE root cause.
- Long-term stability and cross-boot soak.
- Expand CK and hipTensor coverage, and verify relocation of the separate addon.
- Retest actual GUI generation under `<install-prefix>`, which requires the user to authorize loading a model. Run the complete PyTorch regression and add NumPy.

Support matrix and compatibility boundaries are in `support-matrix.json`, `docs/COMPATIBILITY.md`, and `docs/EXPERIMENTAL_PORTS.md`.



###  Buy me a coffee

[点击Buy me a coffee](https://jyhe0000.github.io/coffee/)
