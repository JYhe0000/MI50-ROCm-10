# MI50-ROCm-10

简体中文 | [English](README.en.md)

MI50（Vega20 / gfx906）单卡 16GB 的 ROCm 10.x 前向移植项目，版本 `10.0.0+mi50.5`。

本项目仅适配单卡 16GB MI50。

本目录不包含编译产物。

仓库地址：`git@github.com:JYhe0000/MI50-ROCm-10.git`

许可证：MIT，见 [LICENSE](LICENSE)。

## 目录结构

| 路径                        | 内容                                                                                                                                             |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `patches/`                  | 39 个按序应用的 ROCm 10 → gfx906 补丁（`0001`–`0039`），逐项说明见 `patches/README.md`；`patches/downstream/pytorch/` 另有 4 个 PyTorch 下游补丁 |
| `scripts/`                  | 构建、打包、安装、校验与门禁脚本；全图构建入口 `scripts/build_therock_gfx906.sh`，`scripts/build/{pytorch,llama.cpp,hiptensor}/` 为上层构建包装  |
| `tests/`                    | host 单测与 HIP / rocBLAS / MIOpen / RCCL smoke 源码                                                                                             |
| `catalog/hipblaslt/gfx906/` | hipBLASLt gfx906 Tensile catalog（`vega20_nt_{f16,f32,f64}.yaml`、`vega20_nn_f16_staggeru16.yaml`）                                              |
| `docs/`                     | 兼容性、实验性移植、硬件验证、构建恢复等文档；原始脚手架 README 存档为 `docs/SCAFFOLD_README.md`                                                 |
| `support-matrix.json`       | 机器可读的组件支持矩阵（`project_version`、组件状态、策略）                                                                                      |
| `sources.lock.json`         | 上游仓库 pin、补丁 SHA-256、政策与 catalog 输入                                                                                                  |
| `downstream.lock.json`      | 下游（PyTorch）补丁锁                                                                                                                            |
| `IMPLEMENTATION_STATUS.md`  | 实现状态说明                                                                                                                                     |
| `containers/ubuntu-24.04/`  | 可复现构建容器定义                                                                                                                               |
| `requirements-dev.txt`      | host 测试依赖（pytest）                                                                                                                          |

## 上游源码 pin

全部记录在 `sources.lock.json`，构建前用 `scripts/verify_source_lock.py` 严格核对。

| 仓库           | commit                                     |
| -------------- | ------------------------------------------ |
| TheRock        | `16adc4d875fd4f65ea23c7c84e1c66706fde3047` |
| rocm-libraries | `8d1ae90eff7d022f26019ec55b2ec6a7674b3112` |
| rocm-systems   | `6b0e43f341195e203754e08f850e437ff2fc09f9` |
| llvm-project   | `8f497e0992fb7513f7f78a6f6b6f1056c375e961` |

## 复现入口

1. 按 `sources.lock.json` 检出上述仓库到锁定 commit（含子模块映射）。
2. `scripts/verify_source_lock.py`、`scripts/verify_patch_lock.py` 严格模式通过。
3. `scripts/apply_patch_queue.py` 应用 `patches/` 队列（39 项）。
4. `scripts/build_therock_gfx906.sh` 全图构建（开关 `MI50_ENABLE_OPENCL`、`MI50_ENABLE_HIPBLASLT_GFX906`）；无 sudo 构建所需的工具链与环境变量见 `docs/BUILD_RECOVERY.md`。
5. `scripts/install_rocm_mi50.py`（需 `LC_ALL=C LANG=C`）安装到前缀并复核 ELF 依赖；验证套件 `scripts/mi50_validation_suite.py`。

## 浮点性能

![MI50 浮点性能对比](docs/images/mi50-floating-point-performance-comparison.png)

图中公开 ROCm 7.0.2 参考数据来源于 [MI50TorchRecipe](https://github.com/ToJupiter/MI50TorchRecipe)，本项目数据来自当前仓库的 PyTorch 浮点矩阵乘法测试。

| 浮点精度    | 矩阵尺寸      | 本项目  |
| ----------- | -------------:| -------:|
| FP32 单精度 | 4096 × 4096   | 9.2913  |
| FP32 单精度 | 8192 × 8192   | 9.5806  |
| FP32 单精度 | 16384 × 16384 | 9.2590  |
| FP16 半精度 | 4096 × 4096   | 13.7749 |
| FP16 半精度 | 8192 × 8192   | 16.8894 |
| FP16 半精度 | 16384 × 16384 | 16.7827 |

### 与 Windows ZLUDA 的浮点成绩对照

![MI50 Linux ROCm 10 与 Windows ZLUDA 浮点性能对比](docs/images/mi50-floating-point-windows-zluda-comparison.png)

双方测试方法、软件栈和运行条件存在差异。Windows 数据见 [ComfyUI Aki Bundle on AMD MI50 的 Precision and performance 章节](https://github.com/Bosco1262/ComfyUI-aki-Deployment-for-AMD-MI50#precision-and-performance-measured)。

运行环境及配置加载方法见 [GEMM 使用说明](docs/TUNABLE_GEMM.md)。

## 功能支持清单

### 支持（已在 MI50 验证）

| 功能               | 说明                                                                                                                                                                                                                                                                                      |
| ------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 内核驱动与固件     | inbox `amdgpu`/KFD，Vega20 固件；`gfx906:sramecc+:xnack-`，60 CU，wave64，16 GiB HBM                                                                                                                                                                                                      |
| 编译器与运行时     | LLVM/AMDGPU gfx906 codegen、ROCr、HIP runtime/comgr、HIPRTC、graph、RDC；HIP 7.15.26333；不使用 `HSA_OVERRIDE_*`                                                                                                                                                                          |
| 数学库             | rocBLAS/Tensile（f16/f32/f64；INT8 按 kernel）、hipBLAS（rocBLAS 回退）、rocSOLVER、rocSPARSE（非 hipSPARSELt）、rocFFT、rocRAND、rocPRIM/rocThrust                                                                                                                                       |
| 深度学习库         | MIOpen（保留的 gfx906 数据库，legacy/assembly solver）                                                                                                                                                                                                                                    |
| 通信               | RCCL 单设备 all-reduce（仅单卡）                                                                                                                                                                                                                                                          |
| OpenCL             | OpenCL / ocl-clr（`MI50_ENABLE_OPENCL=ON`）；vecadd N=1024，bad=0                                                                                                                                                                                                                         |
| 诊断               | rocminfo、amd-smi（marketing name 为 Radeon Pro VII，VBIOS 已刷）                                                                                                                                                                                                                         |
| 分发               | 历史验证使用主 tar `rocm-10.0.0+mi50.5-mi50-gfx906-linux.tar.gz`、wheel `rocm_sdk_core` / `rocm_sdk_libraries` / `rocm_sdk_devel` / `rocm_sdk_device_gfx906` / `rocm_profiler` 与 `<install-prefix>` 安装；1281 个 ELF 依赖审计通过，正式 GPU 套件 19/19；这些 tar/wheel 不随当前源码交付 |
| 上层推理           | llama.cpp HIP（全 gfx906 device bundle，含 wave64 非 MFMA `fattn-vec`/`fattn-tile` flash-attn 内核）+ LLama-GUI Custom backend；9B Q8_0 生成 68.5–69.5 t/s、pp ~857 t/s                                                                                                                   |
| PyTorch            | 2.13.0a0+gitcf30153 可重定位 wheel（gfx906，math SDPA）；sum 与 f32/f16/f64 64² GEMM 对 CPU 参考零误差；`is_bf16_supported()` / `is_tf32_supported()` 在 gfx906 返回 False                                                                                                                |
| rocBLAS 客户端范数 | 补丁 0037 修复 xLASSQ/xCOMBSSQ 平方缩放比例与零参考相对范数；GTest 10/10、18 项 norm 重测全部有限值                                                                                                                                                                                       |
| 交互式工具美化     | 补丁 0038（`amd-smi version`、`rocm-smi`、`rocm-smi --version`）与 0039（`hipconfig --version`）：stdout 为 TTY 且未设 `MI50_CLI_PLAIN=1` 时打印 MI50 字符画与美化表格；非 TTY、管道、脚本保持原始输出；`NO_COLOR`/`TERM=dumb` 关闭颜色                                                   |

### 部分支持 / 实验性（forward-port-candidate，范围受限）

| 功能                                  | 已验证范围                                                                                                                                                               | 未覆盖 / 限制                                                                                                                                                        |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| hipBLASLt gfx906                      | 独立开关 `MI50_ENABLE_HIPBLASLT_GFX906=ON`（实验总开关 OFF）；catalog NT f16/f32/f64 + NN f16（补丁 0030–0034）；verify_nn 16/16 零误差 + 负控                           | 其他 shape/类型性能未验；rocBLAS 仍为默认后端                                                                                                                        |
| Composable Kernel                     | gfx906 DL kernels（补丁 `0032`）；f32/f16 × RowRow/RowCol 四组 128³ GEMM smoke；历史验证使用独立 addon `ck-gfx906.tar.gz`                                                | 其他算子、尺寸、性能未验；未入主 tar，addon 不随当前源码交付                                                                                                         |
| hipTensor                             | partial 后端 + DL addon（补丁 0035/0036）；permutation/binary/reduction、DL 12 用例；contraction 仅 FP32 packed / K%32=0 / Scale / Bilinear（4 数值 + 4 负控 + 10 拒绝） | 其他 contraction 返回 `NOT_SUPPORTED`；public API 编译验证未完成；未入主 tar，重定位性未完整验收                                                                     |
| PyTorch 扩展能力                      | 下游补丁 0001–0004（gfx906 bf16/tf32 查询、hipBLASLt 仅 fp16 非 batched 形状窗口）                                                                                       | 完整回归未跑；参考验证环境未包含 NumPy，tensor/NumPy 互操作未验收                                                                                                    |
| llama.cpp / GUI（`<install-prefix>`） | `--list-devices` 在 `<install-prefix>` 中可用                                                                                                                            | `<install-prefix>` 中实际模型生成未重验（模型由用户加载）；`Qwen4-35B…IQ2_XS.gguf`（arch `qwen4exp`）缺 `per_layer_token_embd.weight`，需更新 llama.cpp 快照或换模型 |
| DPM / 功耗                            | 手动配置，SCLK 1153–1700 MHz，MCLK 1000 MHz，190 W；目标系统提供 `mi50-gfx-profile.service` 配置                                                                         | UE 根因未确认（系统级 DPM 绕行）；开机自动应用待目标系统重启后核验                                                                                                   |

### 不支持（硬件限制或明确排除）

| 功能                                                                                             | 原因 / 处置                                                                                                                      |
| ------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------- |
| BF16 原生算术、FP8                                                                               | gfx906 无原生硬件支持（`unsupported-native`）                                                                                    |
| rocWMMA                                                                                          | 上游标记 gfx906 根本不兼容                                                                                                       |
| hipSPARSELt 结构化稀疏                                                                           | ROCm 10 仅新 MFMA 逻辑；rocSPARSE 回退                                                                                           |
| AOTriton / flash-attention（MFMA 版）                                                            | 无 gfx906 内核；PyTorch 保持 math SDPA。新写 wave64 非 MFMA 内核技术可行（gfx906 支持 `v_dot2_f32_f16`、`v_pk_fma_f16`），未立项 |
| Triton / FlyDSL、ComfyUI、vLLM、SGLang、AMD Primus、ROCm.AI（Hyperloom / AMD Skills / ROCm CLI） | 不在锁定 ROCm 10.0 源或本项目交付范围；PyTorch 构建 `USE_TRITON=0`；vLLM 上游为 `unsupported-on-gfx906`（仅实验 fork）           |
| 原生 Windows                                                                                     | Linux-first；WSL 仅可作构建主机（`docs/WINDOWS_WSL.md`）                                                                         |
| 多卡 / rocSHMEM                                                                                  | 范围明确取消，仅单卡                                                                                                             |
| VCN 媒体编解码                                                                                   | 缺 `vega20_vcn.bin` 固件                                                                                                         |
| 新硬件（RX 9050 等）、ROCm 10.1/10.2 后续优化                                                    | 项目锁定 TheRock 10.0 源，仅针对 MI50/gfx906                                                                                     |

### 未覆盖 

- 把 0037 纳入主分发 tar 与 wheels，重打包并更新溯源；0038/0039 同样尚未进入 tar。参考验证使用过的前缀部署状态不构成当前源码交付物。
- 在目标系统重启后核验 `mi50-gfx-profile.service` 自动应用 DPM；确认 UE 根因。
- 长期稳定性 / 跨 boot soak。
- CK、hipTensor 扩大覆盖；独立 addon 可重定位性。
- `<install-prefix>` 下 GUI 实际生成重验（需用户授权加载模型）；PyTorch 完整回归 + 补 NumPy。

支持矩阵与兼容性边界：`support-matrix.json`、`docs/COMPATIBILITY.md`、`docs/EXPERIMENTAL_PORTS.md`。



### Buy me a coffee

[点击Buy me a coffee](https://jyhe0000.github.io/coffee/)
