# MI50 hardware validation gate

Run these checks only on a Linux host with the stock-VBIOS card installed.
The repository's `mi50_hardware_gate.py` intentionally remains
`GPU-test-pending` when `/dev/kfd` is absent.

## Bring-up order

1. Confirm passive-card airflow, the card's PCIe power connectors, one usable PCIe
   x16 slot, current `linux-firmware` and the inbox `amdgpu`/KFD driver. Run
   `python3 scripts/mi50_kernel_readiness.py --output kernel-readiness.json`
   and resolve any explicit firmware/module failures before starting ROCr.
2. Run `python3 scripts/mi50_hardware_gate.py --require-gpu --output
   hardware-gate.json`, then `python3 scripts/mi50_runtime_validation.py
   --require-gpu --output runtime-validation.json`; require native `gfx906` in
   `rocminfo` before proceeding.
3. Run `rocminfo`, `hipconfig --full`, then
   `bash scripts/run_hip_runtime_smoke.sh` for allocation, memcpy,
   stream/event, kernel-launch and result checks. Run
   `bash scripts/run_mi50_device_matrix_smoke.sh` for single-device FP32/FP64
   correctness; run `bash scripts/run_mi50_memory_smoke.sh` with the default
   bounded allocation (or a reviewed `MI50_MEMORY_TEST_MIB` value), then follow
   with graph, RTC and single-card process tests.
4. Check ECC/RAS, clocks, power, temperature and reset behavior with `amd-smi`.
5. Run `bash scripts/run_mi50_rocblas_smoke.sh`, then cover FP16/FP32/FP64
   and representative LLM GEMM shapes through rocBLAS. Run
   `bash scripts/run_mi50_library_abi_smoke.sh` before the individual
   rocFFT/rocRAND/rocSPARSE/rocSOLVER/MIOpen correctness suites. The native
   `bash scripts/run_mi50_fft_rand_smoke.sh` tier covers rocFFT and rocRAND
   output correctness first.
   then MIOpen, rocFFT, rocRAND, rocSPARSE and rocSOLVER tests.
6. Run `bash scripts/run_mi50_rccl_smoke.sh` to validate the single-device RCCL
   all-reduce API. Run all smoke scripts with one visible card; the project
   target is a single MI50 16GB card.
7. Run PyTorch GEMM/convolution/math-SDPA/Transformers and llama.cpp inference
   on the single MI50 16GB card.
8. Soak repeated model load/unload and inference on that card for 24 hours while
   recording throughput, memory, power, temperature and error/reset counts.

The ordered steps can be captured in one report with:

```bash
python3 scripts/mi50_validation_suite.py \
  --rocm /opt/rocm-mi50-10.0.0-mi50.5/rocm \
  --output validation-suite.json --require-gpu
```

Without `--require-gpu`, the same command is safe before acquisition: native
compilation still runs where possible and missing `/dev/kfd` is recorded as
`GPU-test-pending`. An `unsupported-on-gfx906` result is retained as a partial
capability outcome and never counted as a successful fallback.

The first two gates also parse `rocminfo` and record the native agent contract:
at least one `gfx906` agent and a reported wavefront size of 64. A contradictory
wavefront report fails the gate; if a vendor tool omits the field, the report is
kept for manual review rather than inventing a result.

No test may set `HSA_OVERRIDE_GFX_VERSION`. A missing or mismatched device
object is a failure, not a reason to masquerade as a newer GPU.

## Release gates

Compare with ROCm 6.3.3 and the closest working ROCm 10.x gfx906 build. Record
prompt throughput, decode tokens/s, time-to-first-token, memory use, power and
error rate. Reject regressions over 5% unless a correctness or stability fix
justifies them. This project targets one MI50 with 16 GB of HBM.

## Recorded run (2026-12-19)

Host `jyhe` (Xeon E5-2698B v3, 15 GiB RAM at the time — upgraded to 32 GiB on
2026-12-21; PSU replaced 2026-12-20 and cap restored to 190 W; CPU parallel
builds/GPU concurrency no longer power/RAM limited, kernel 7.0.0-14-generic, inbox
`amdgpu`/KFD), one AMD Instinct MI50 16GB (`gfx906:sramecc+:xnack-`, 60 CU,
wavefront 64; rocminfo marketing name `AMD Radeon Pro VII`), package
`rocm-10.0.0+mi50.5-mi50-gfx906-linux.tar.gz`
(`sha256:c368e2ab2eec927a5594049aeaf9cf6bf103846c110b3348e4bc651aa286a0a7`)
installed with `scripts/install_rocm_mi50.py` into
`/home/jyhe/rocm-mi50-10.0.0-mi50.5`:

```
python3 scripts/mi50_validation_suite.py \
  --rocm /home/jyhe/rocm-mi50-10.0.0-mi50.5 \
  --output out/validation-suite.json --require-gpu
# -> status pass, summary {pass: 19, pending: 0, unsupported: 0, fail: 0}
```

`rocblas-bench -f gemm -m 1024 -n 1024 -k 1024 --precision f16_r --verify 1`:
10648.9 GFlops, 201.7 us, `norm_error_1 = 0.0079`. Kernel readiness:
`ready-for-rocr` (warning only: `vega20_vcn.bin` media firmware absent).
RCCL completed the single-device all-reduce API smoke. Evidence JSONs are in
`artifacts/hardware-validation/` (suite report: `validation-suite.json`). The
archive was installed with `scripts/install_rocm_mi50.py`; the tested card
reports 16 GiB of HBM. This project is scoped to one MI50 16GB card.
Note: `rocminfo_parser` currently reports an empty `wavefront_sizes` list even
though `rocminfo` prints `Wavefront Size: 64(0x40)`; the gates passed on the
other native-gfx906 fields and the 64-byte wavefront was confirmed from raw
`rocminfo` output.
