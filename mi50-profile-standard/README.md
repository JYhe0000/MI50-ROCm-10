# MI50：开机应用 profile_standard（可选）

这是 Linux amdgpu 的系统级绕过方案，独立于 ROCm 构建补丁。每次进入 `graphical.target` 时应用一次，不常驻、不制造 GPU 负载，不写固件、电压、功耗上限或 RAS 计数。驱动重载、休眠恢复或其他工具改写策略后，应重新核对模式。

**适用范围**：单卡 16 GB MI50、amdgpu、systemd、Python 3。本机 PCI 地址 `0000:06:00.0`，ID `1002:66a1`。先用 `lspci -Dnnk` 核对实物和地址；不同地址须先修改脚本 `DEVICE` 及下方核验路径。同 ID 不保证同一实物板卡。脚本最多等 60 秒，检查驱动、PCI ID 和 GFX/UMC UE 读数，写入后回读；检查失败即报错，不回退 manual。不替代 RAS/AER 守卫。

本机曾连续 4 小时空载验证通过，平均功耗约 68 W（旧策略约 27 W），核心约 1313 MHz，显存约 1000 MHz。此为单机观察，不保证其他设备的时钟、功耗或稳定性。可能增加待机功耗或影响峰值性能。未确认根因，仍需重启、长期及实际负载验证。[内核接口说明](https://docs.kernel.org/gpu/amdgpu/thermal.html#power-dpm-force-performance-level)

## 安装（本机已部署，无需重复安装）

在本目录操作。先运行 `python3 -B test_profile.py`（只使用临时文件），检查 `systemctl cat mi50-gfx-profile.service`。如有旧 HIP 微负载服务，使用普通用户执行 `systemctl --user disable --now mi50-idle-heartbeat.service`，保留原 RAS 守卫。先备份已有配置，不覆盖其他同名文件。以下两种方式**二选一**，均不在当前启动周期立即写入 GPU。

### 已有本项目的 manual 服务（本机方案）

保留原 unit 和 `/usr/local/libexec/apply-mi50-dpm.py`，通过 drop-in 清空原 ExecStart 再指定新脚本。

```bash
sudo install -D -m 0644 mi50-standard.py /usr/local/libexec/mi50-standard.py
sudo install -D -m 0644 90-profile-standard.conf /etc/systemd/system/mi50-gfx-profile.service.d/90-profile-standard.conf
sudo systemctl daemon-reload
sudo systemctl enable mi50-gfx-profile.service
```

### 新机器，没有旧 unit

```bash
sudo install -D -m 0644 mi50-standard.py /usr/local/libexec/mi50-standard.py
sudo install -m 0644 mi50-gfx-profile.service /etc/systemd/system/mi50-gfx-profile.service
sudo systemctl daemon-reload
sudo systemctl enable mi50-gfx-profile.service
```

## 重启后核验

```bash
systemctl is-enabled mi50-gfx-profile.service
systemctl status mi50-gfx-profile.service --no-pager
journalctl -b -u mi50-gfx-profile.service --no-pager
d=/sys/bus/pci/devices/0000:06:00.0
cat "$d/power_dpm_force_performance_level" "$d/pp_dpm_sclk" "$d/pp_dpm_mclk"
cat "$d/ras/gfx_err_count" "$d/ras/umc_err_count"
systemctl --user is-active mi50-ras-watch.service
```

应为 `active (exited)`、退出码 0，模式回读为 `profile_standard`。仅 enabled 不代表执行成功。确认 RAS 基线、PCIe AER、当前 boot 守卫健康后再运行任务。若模式不符、UE 非零或守卫异常，不启动负载，不清计数。

## 回滚（下次重启生效）

- **已有 manual 服务**：只移除本补丁的 `/etc/systemd/system/mi50-gfx-profile.service.d/90-profile-standard.conf`，保留原服务和原脚本。
- **全新安装**：执行 `sudo systemctl disable mi50-gfx-profile.service`，只移除本补丁安装的 `/etc/systemd/system/mi50-gfx-profile.service`。

两种方式均执行 `sudo systemctl daemon-reload`，确认没有 unit 再引用新脚本后，可删除 `/usr/local/libexec/mi50-standard.py`。自行重启并核对，不自动恢复旧 heartbeat。
