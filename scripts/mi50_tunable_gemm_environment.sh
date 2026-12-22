#!/usr/bin/env bash
# Source from the MI50 final-prefix environment after ROCM_PATH is set.
# Validator-bound PyTorch TunableOp winners for this MI50 installation.
if [[ "${MI50_TUNABLE_GEMM:-1}" == "1" ]]; then
  export PYTORCH_TUNABLEOP_ENABLED=1
  export PYTORCH_TUNABLEOP_TUNING=0
  export PYTORCH_TUNABLEOP_RECORD_UNTUNED=0
  export PYTORCH_TUNABLEOP_HIPBLASLT_ENABLED=0
  export PYTORCH_TUNABLEOP_FILENAME="${ROCM_PATH}/../tunable/gfx906-default-validated.csv"
else
  export PYTORCH_TUNABLEOP_ENABLED=0
fi
