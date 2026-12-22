# gfx906 显式 GEMM 调优配置

## 当前验证范围

实验配置在 `catalog/tunable/gfx906-8192-experimental.json`，使用现有 rocBLAS Tensile 解选择。配置针对连续二维 8192³ NN FP32 与 FP16。性能证据来自低温短批次。完整的公开参考 5 次预热、20 次计时及持续测试验收仍待完成。

FP16 输入使用 FP32 计算。已通过三个随机种子的独立 CPU double 抽样校验，每种精度覆盖 `torch.matmul` 和带非默认 alpha/beta 的 `torch.addmm`，共 12 项，每项 1024 个随机样本并包含首尾元素。验证最高55°C。样本覆盖无法替代全矩阵验证。低温配对短测使用1次预热、1次计时、6轮交替，FP32 默认9.12796、候选9.72421 TFLOP/s，FP16 默认16.41014、候选17.59764 TFLOP/s，分别提升6.53%与7.24%，最高56°C。原始汇总和库指纹见 `catalog/tunable/gfx906-8192-evidence.json`。

配置以 PyTorch、HIP、hipBLASLt、rocBLAS 和 gfx906 特征字符串绑定当前安装版本。相同版本字符串下重新生成的 catalog 仍可能改变解编号，重新构建后应复测并重新导出配置。

## 显式启用

在已经配置正确 ROCm 动态库与 gfx906 catalog 的 PyTorch 环境中，先在受守卫的 GPU 窗口导出当前 validators。

```python
import json
import torch.cuda.tunable as tunable
with open('runtime-validators.json', 'w') as stream:
    json.dump(dict(tunable.get_validators()), stream)
```

运行纯 CPU 导出工具，版本或参数校验失败时保留现有输出文件。

```bash
python scripts/export_tunable_profile.py \
  catalog/tunable/gfx906-8192-experimental.json \
  runtime-validators.json \
  selected.csv
```

随后在使用矩阵乘法之前显式加载。

```python
import torch
import torch.cuda.tunable as tunable

tunable.enable(True)
tunable.tuning_enable(False)
tunable.record_untuned_enable(False)
tunable.set_filename('/absolute/path/selected.csv', insert_device_ordinal=False)
assert tunable.read_file()
print(tunable.get_results())
```

运行前将 `PYTORCH_TUNABLEOP_TUNING=0` 与 `PYTORCH_TUNABLEOP_HIPBLASLT_ENABLED=0` 设入该进程环境，避免环境变量覆盖 API 及额外注册其他后端。保持 FP32 IEEE 计算设置。

## 使用边界

- 配置只匹配列出的 dtype、布局、尺寸及 leading dimensions。其他 key 在关闭 tuning 时使用默认实现。
- TunableOp 对命中的 solution 执行失败缺少可靠自动回退保证。升级或替换库后需重新验证实际输出。
- 相同 key 可能被带不同 alpha/beta 的 addmm 使用，已做有限测试。地址对齐与 workspace 条件仍需按应用验证。
- 用户本轮要求低温运行。实验按 edge、junction、mem 最高温监测，60°C 提前停止，目标上限65°C。短批次成绩需与相同冷却方法的默认解配对比较。
- 16384³ 触发温停后暂停该尺寸测试。现有4096³ FP16路径保持原配置。

本工具仅生成显式配置，使用时需由调用进程加载。复现测试应保存配置、源码锁、已加载库、温度与时钟记录。

## 2026-12-22 profile_standard 后续探测

本轮保持 `profile_standard`、1316 MHz SCLK、1000 MHz MCLK、190 W，风扇自动模式。最初由助手选定的35°C起跑条件过严，仅造成调度等待，并非硬件故障；随后改为三传感器最高温≤53°C起跑、60°C请求停止。0 RPM读数不用于判断风扇故障。

- FP32 4096³：完成默认加16个候选的单次短筛，1024点CPU double抽样和负控通过。250 ms独立采样漏掉短峰，worker同步读数最高69°C，因此整轮不作为温控合规性能证据，也不发布新配置。普通PyTorch切换候选时同key缓存未更新，第二候选归属不能确认；不得将其当作第二候选有效比较。未执行正式5预热/20计时/3轮验收。
- FP32与FP16 16384³：独立温控加密为20 ms请求间隔（实际包含读取与systemctl耗时），初始化分阶段同步/冷却并以CPU double点积作1024点参考。两者均完成随机初始化与抽样，随后在单次默认GEMM执行窗口触发61°C/60°C温停，精确worker unit确认退出；按单kernel触线暂停，不重复尝试候选或formal。采样和停止有延迟，不保证峰值绝不越过60°C。
- GFX与UMC UE维持0；不能据此认定历史TD_SS_FIFO_HI错误根因已修复。原8192实验配置和FP16 4096路径未改。

本机原始证据：`/home/jyhe/mi50-debug-logs/optimization-standard-20261222/`，包括`final-report.json`、`results.jsonl`、`thermal-events.jsonl`、两份`probe-*-16384.jsonl`与`guard-*.jsonl`。这些路径是现场日志位置，不是可移植配置依赖。
