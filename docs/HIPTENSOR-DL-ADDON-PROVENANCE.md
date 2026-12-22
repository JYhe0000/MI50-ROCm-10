# hipTensor DL patch provenance

- Base source is rocm-libraries commit `8d1ae90eff7d022f26019ec55b2ec6a7674b3112`, after queue patch 0035.
- `library/src/include/dl/contraction_dl_adapter.hpp` and `factory.hpp` are the standalone integration adapter, extracted from `/home/jyhe/hiptensor-dl-integration/src/library/src/include/dl/` and reviewed against the API smoke that passed on MI50. The headers adapt the existing CK `DeviceGemmMultipleD_Dl` implementation to hipTensor's contraction interface.
- The only CK file carried by this patch is `projects/hiptensor/library/src/include/ck/tensor_operation/gpu/grid/gridwise_gemm_dl_multiple_d.hpp`. Its source baseline is rocm-libraries commit `8d1ae90eff7d022f26019ec55b2ec6a7674b3112`, `projects/composablekernel/include/ck/tensor_operation/gpu/grid/gridwise_gemm_dl_multiple_d.hpp`, SHA-256 `ac566f37037d0b9d9548d9f5c32ad99c0d84c7bc463f5c690e05c52182c4269a`. The focused change enables coordinate reset for the nested D-slice transfer; no CK tree was copied.
- The public-API smoke source and any local build/cache paths are excluded from patch 0036.
- Packed FP32 contractions require K divisible by 32. Scale and Bilinear identity-op paths are the supported add-on cases.
