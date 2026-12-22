// Single-device RCCL all-reduce smoke for MI50/gfx906.

#include <hip/hip_runtime.h>
#include <rccl/rccl.h>

#include <cmath>
#include <cstdio>
#include <cstring>

namespace {

int fail_hip(const char* operation, hipError_t error) {
  std::fprintf(stderr, "%s failed: %s\n", operation, hipGetErrorString(error));
  return 1;
}

int fail_nccl(const char* operation, ncclResult_t error) {
  std::fprintf(stderr, "%s failed: %s\n", operation, ncclGetErrorString(error));
  return 1;
}

bool is_gfx906_wave64(const hipDeviceProp_t& properties) {
  return std::strstr(properties.gcnArchName, "gfx906") != nullptr && properties.warpSize == 64;
}

}  // namespace

int main() {
  int device_count = 0;
  hipError_t hip_error = hipGetDeviceCount(&device_count);
  if (hip_error != hipSuccess) return fail_hip("hipGetDeviceCount", hip_error);
  if (device_count != 1) {
    std::fprintf(stderr, "single-device RCCL smoke requires exactly one visible GPU (found %d)\n",
                 device_count);
    return 77;
  }

  hipDeviceProp_t properties{};
  hip_error = hipGetDeviceProperties(&properties, 0);
  if (hip_error != hipSuccess) return fail_hip("hipGetDeviceProperties", hip_error);
  if (!is_gfx906_wave64(properties)) {
    std::fprintf(stderr, "device 0 is %s/wave%d, expected gfx906/wave64\n",
                 properties.gcnArchName, properties.warpSize);
    return 2;
  }

  ncclUniqueId unique_id{};
  ncclResult_t nccl_error = ncclGetUniqueId(&unique_id);
  if (nccl_error != ncclSuccess) return fail_nccl("ncclGetUniqueId", nccl_error);

  ncclComm_t communicator = nullptr;
  nccl_error = ncclCommInitRank(&communicator, 1, unique_id, 0);
  if (nccl_error != ncclSuccess) return fail_nccl("ncclCommInitRank", nccl_error);

  constexpr std::size_t count = 4096;
  float host_input[count];
  float host_output[count] = {};
  for (std::size_t index = 0; index < count; ++index) {
    host_input[index] = 1.0f + static_cast<float>(index) * 0.001f;
  }

  hipStream_t stream = nullptr;
  float* device_input = nullptr;
  float* device_output = nullptr;
  hip_error = hipSetDevice(0);
  if (hip_error == hipSuccess) hip_error = hipStreamCreate(&stream);
  if (hip_error == hipSuccess)
    hip_error = hipMalloc(reinterpret_cast<void**>(&device_input), count * sizeof(float));
  if (hip_error == hipSuccess)
    hip_error = hipMalloc(reinterpret_cast<void**>(&device_output), count * sizeof(float));
  if (hip_error == hipSuccess)
    hip_error = hipMemcpyAsync(device_input, host_input, count * sizeof(float),
                               hipMemcpyHostToDevice, stream);
  if (hip_error != hipSuccess) return fail_hip("RCCL input setup", hip_error);

  nccl_error = ncclAllReduce(device_input, device_output, count, ncclFloat32, ncclSum,
                             communicator, stream);
  if (nccl_error != ncclSuccess) return fail_nccl("ncclAllReduce", nccl_error);

  hip_error = hipStreamSynchronize(stream);
  if (hip_error == hipSuccess)
    hip_error = hipMemcpy(host_output, device_output, count * sizeof(float),
                          hipMemcpyDeviceToHost);
  if (hip_error != hipSuccess) return fail_hip("RCCL output synchronization", hip_error);

  for (std::size_t index = 0; index < count; ++index) {
    if (std::fabs(host_output[index] - host_input[index]) > 1e-4f) {
      std::fprintf(stderr, "all-reduce mismatch index=%zu got=%f expected=%f\n", index,
                   host_output[index], host_input[index]);
      return 3;
    }
  }

  hipFree(device_output);
  hipFree(device_input);
  hipStreamDestroy(stream);
  ncclCommDestroy(communicator);
  std::printf("MI50 single-device RCCL all-reduce smoke passed: gfx906 wave64\n");
  return 0;
}
