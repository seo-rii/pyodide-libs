#include <emscripten/emscripten.h>
#include <onnxruntime_c_api.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct {
    OrtEnv *env;
    OrtSession *session;
    OrtMemoryInfo *memory;
} Session;

static const OrtApi *ort(void) {
    return OrtGetApiBase()->GetApi(ORT_API_VERSION);
}

static int check_status(OrtStatus *status, char *error, size_t error_size) {
    if (status == NULL) {
        return 0;
    }
    snprintf(error, error_size, "%s", ort()->GetErrorMessage(status));
    ort()->ReleaseStatus(status);
    return 1;
}

EMSCRIPTEN_KEEPALIVE
const char *pw_ort_version(void) {
    return OrtGetApiBase()->GetVersionString();
}

EMSCRIPTEN_KEEPALIVE
void pw_ort_close(Session *session) {
    if (session == NULL) {
        return;
    }
    if (session->memory != NULL) {
        ort()->ReleaseMemoryInfo(session->memory);
    }
    if (session->session != NULL) {
        ort()->ReleaseSession(session->session);
    }
    if (session->env != NULL) {
        ort()->ReleaseEnv(session->env);
    }
    free(session);
}

EMSCRIPTEN_KEEPALIVE
int pw_ort_open(const void *model, size_t bytes, Session **output,
                char *error, size_t error_size) {
    Session *session = calloc(1, sizeof(*session));
    if (session == NULL) {
        snprintf(error, error_size, "%s", "Cannot allocate an ONNX Runtime session");
        return 1;
    }
    const OrtApi *api = ort();
    OrtSessionOptions *options = NULL;
    int failed =
        check_status(api->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "onnxruntime_on_pyodide", &session->env), error, error_size) ||
        check_status(api->CreateSessionOptions(&options), error, error_size) ||
        check_status(api->SetIntraOpNumThreads(options, 1), error, error_size) ||
        check_status(api->SetSessionGraphOptimizationLevel(options, ORT_DISABLE_ALL), error, error_size) ||
        check_status(api->CreateSessionFromArray(session->env, model, bytes, options, &session->session), error, error_size) ||
        check_status(api->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &session->memory), error, error_size);
    if (options != NULL) {
        api->ReleaseSessionOptions(options);
    }
    if (failed) {
        pw_ort_close(session);
        return 1;
    }
    *output = session;
    return 0;
}

EMSCRIPTEN_KEEPALIVE
int pw_ort_output_count(const Session *session, size_t *count, char *error, size_t error_size) {
    return check_status(ort()->SessionGetOutputCount(session->session, count), error, error_size);
}

EMSCRIPTEN_KEEPALIVE
int pw_ort_output_name(const Session *session, size_t index, char **name, char *error, size_t error_size) {
    OrtAllocator *allocator = NULL;
    return check_status(ort()->GetAllocatorWithDefaultOptions(&allocator), error, error_size) ||
           check_status(ort()->SessionGetOutputName(session->session, index, allocator, name), error, error_size);
}

EMSCRIPTEN_KEEPALIVE
void pw_ort_free_name(char *name) {
    OrtAllocator *allocator = NULL;
    OrtStatus *status = ort()->GetAllocatorWithDefaultOptions(&allocator);
    if (status != NULL) {
        ort()->ReleaseStatus(status);
        return;
    }
    allocator->Free(allocator, name);
}

EMSCRIPTEN_KEEPALIVE
int pw_ort_tensor(const Session *session, void *data, size_t bytes, const int64_t *shape,
                  size_t rank, int type, OrtValue **output, char *error, size_t error_size) {
    return check_status(ort()->CreateTensorWithDataAsOrtValue(session->memory, data, bytes, shape, rank, type, output),
                        error, error_size);
}

EMSCRIPTEN_KEEPALIVE
int pw_ort_run(const Session *session, const char *const *input_names, const OrtValue *const *inputs,
               size_t input_count, const char *const *output_names, size_t output_count,
               OrtValue **outputs, char *error, size_t error_size) {
    return check_status(ort()->Run(session->session, NULL, input_names, inputs, input_count,
                                  output_names, output_count, outputs), error, error_size);
}

EMSCRIPTEN_KEEPALIVE
int pw_ort_tensor_info(const OrtValue *value, OrtTensorTypeAndShapeInfo **info, size_t *rank,
                       size_t *size, ONNXTensorElementDataType *type, char *error, size_t error_size) {
    const OrtApi *api = ort();
    return check_status(api->GetTensorTypeAndShape(value, info), error, error_size) ||
           check_status(api->GetDimensionsCount(*info, rank), error, error_size) ||
           check_status(api->GetTensorShapeElementCount(*info, size), error, error_size) ||
           check_status(api->GetTensorElementType(*info, type), error, error_size);
}

EMSCRIPTEN_KEEPALIVE
int pw_ort_tensor_data(OrtValue *value, const OrtTensorTypeAndShapeInfo *info, size_t rank,
                       int64_t *shape, void **data, char *error, size_t error_size) {
    const OrtApi *api = ort();
    return check_status(api->GetDimensions(info, shape, rank), error, error_size) ||
           check_status(api->GetTensorMutableData(value, data), error, error_size);
}

EMSCRIPTEN_KEEPALIVE
void pw_ort_free_info(OrtTensorTypeAndShapeInfo *info) {
    ort()->ReleaseTensorTypeAndShapeInfo(info);
}

EMSCRIPTEN_KEEPALIVE
void pw_ort_free_value(OrtValue *value) {
    ort()->ReleaseValue(value);
}
