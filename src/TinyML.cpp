#include <stdint.h>

#include "global.h"
#include "TinyML.h"
#include "scaler.h"

#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/tflite_bridge/micro_error_reporter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/schema/schema_generated.h"

namespace {
    // TensorFlow Lite Micro
    tflite::ErrorReporter *error_reporter = nullptr;
    tflite::MicroErrorReporter micro_error_reporter;

    const tflite::Model *tflite_model = nullptr;
    tflite::MicroInterpreter *interpreter = nullptr;

    TfLiteTensor *input = nullptr;
    TfLiteTensor *output = nullptr;

    // Model configuration
    constexpr int WINDOW = 24;
    constexpr int FEATURES = 9;
    constexpr uint8_t OUTPUTS = 3;

    constexpr int kTensorArenaSize = 20 * 1024;

    alignas(16) uint8_t tensor_arena[kTensorArenaSize];

    // Model operator resolver
    tflite::MicroMutableOpResolver<1> resolver;

    // Sensor data buffer
    float soil[WINDOW] = {0};
    float temp[WINDOW] = {0};
    float hum[WINDOW] = {0};

    uint8_t idx = 0;
    uint8_t count = 0;

    bool ready = false;

    bool validate_scalers() {
        for (uint8_t i = 0; i < FEATURES; i++) {
            if (!isfinite(scaler_mean[i]) ||
                !isfinite(scaler_scale[i]) ||
                scaler_scale[i] <= 0.0f) 

                return false;
        }
        for (uint8_t i = 0; i < OUTPUTS; i++) {
            if (!isfinite(target_mean[i]) ||
                !isfinite(target_scale[i]) ||
                target_scale[i] <= 0.0f) 

                return false;
        }
        return true;
    }
}

bool tinyml_begin() {
    Serial.println("TensorFlow Lite Micro Init...");
    error_reporter = &micro_error_reporter;
    ready = false;

    if (!validate_scalers()) {
        error_reporter->Report("Invalid scaler values");
        return false;
    }

    // Load model
    tflite_model = tflite::GetModel(::model);
    if (tflite_model == nullptr){
        error_reporter->Report("Model is NULL");
        return false;
    }

    // Check model version
    if (tflite_model->version() != TFLITE_SCHEMA_VERSION){
        error_reporter->Report(
            "Model schema version mismatch: %d != %d",
            tflite_model->version(),
            TFLITE_SCHEMA_VERSION
        );
        return false;
    }

    // Register required operators
    if (resolver.AddFullyConnected() != kTfLiteOk){
        error_reporter->Report("AddFullyConnected failed");
        return false;
    }

    // Create interpreter
    static tflite::MicroInterpreter static_interpreter(
        tflite_model, resolver, tensor_arena, kTensorArenaSize);

    interpreter = &static_interpreter;

    // Allocate tensors
    TfLiteStatus allocate_status = interpreter->AllocateTensors();
    if (allocate_status != kTfLiteOk){
        error_reporter->Report("AllocateTensors() failed");
        return false;
    }

    // Get input and output tensors
    input = interpreter->input(0);
    output = interpreter->output(0);

    if (input == nullptr || output == nullptr){
        error_reporter->Report("Input or output tensor is NULL");
        return false;
    }

    // Check tensor data type and size
    if (input->type != kTfLiteFloat32 ||
        input->bytes != FEATURES * sizeof(float)) {
        error_reporter->Report("Invalid input tensor format");
        return false;
    }

    if (input->dims == nullptr ||
        input->dims->size != 2 ||
        input->dims->data[0] != 1 ||
        input->dims->data[1] != FEATURES) {
        error_reporter->Report("Invalid input tensor shape");
        return false;
    }

    if (output->type != kTfLiteFloat32 ||
        output->bytes != OUTPUTS * sizeof(float)) {
        error_reporter->Report("Invalid output tensor format");
        return false;
    }

    if (output->dims == nullptr ||
        output->dims->size != 2 ||
        output->dims->data[0] != 1 ||
        output->dims->data[1] != OUTPUTS) {
        error_reporter->Report("Invalid output tensor shape");
        return false;
    }

    ready = true;

    Serial.println("TensorFlow Lite Micro initialized!");
    Serial.println("TinyML model is ready.");

    return true;
}

// check tinyml status
bool tinyml_ready() {return ready;}

// get number of collected samples
uint8_t tinyml_sample_count() {return count;}

// add sensor sample and predict soil
bool tinyml_add_sample(float temperature, float humidity,
                       int soilRaw, float &predictedSoilRaw,
                       float &predictedTemperature, 
                       float &predictedHumidity) {
    if (!ready || input == nullptr || output == nullptr) 
        return false;
    if (!isfinite(temperature) || !isfinite(humidity)) 
        return false;
    
    // Save sensor data
    soil[idx] = (float)soilRaw;
    temp[idx] = temperature;
    hum[idx] = humidity;

    idx = (idx + 1) % WINDOW;

    if (count < WINDOW) count++;

    if (count < WINDOW) return false;

    float sm = 0.0f, tm = 0.0f, hm = 0.0f;

    for (int i = 0; i < WINDOW; i++) {
        sm += soil[i];
        tm += temp[i];
        hm += hum[i];
    }

    sm /= WINDOW;
    tm /= WINDOW;
    hm /= WINDOW;

    int last = (idx + WINDOW - 1) % WINDOW;

    float features[FEATURES] = {
        sm, soil[last], soil[last] - sm,
        tm, temp[last], temp[last] - tm,
        hm, hum[last], hum[last] - hm
    };

    // Chuẩn hóa dữ liệu
    for (int i = 0; i < FEATURES; i++) {
        if (!isfinite(features[i])) {
            error_reporter->Report("Invalid input feature");
            return false;
        }
        input->data.f[i] = (features[i] - scaler_mean[i]) / scaler_scale[i];
    }

    // Chạy dự đoán
    TfLiteStatus invoke_status = interpreter->Invoke();
    if (invoke_status != kTfLiteOk){
        error_reporter->Report("Invoke() failed");
        return false;
    }

    predictedSoilRaw = output->data.f[0];
    if (!isfinite(predictedSoilRaw)){
        error_reporter->Report("Invalid prediction result");
        return false;
    }

    float output_soil = output->data.f[0] * target_scale[0] + target_mean[0];
    float output_temperature = output->data.f[1] * target_scale[1] + target_mean[1];
    float output_humidity = output->data.f[2] * target_scale[2] + target_mean[2];

    if (!isfinite(output_soil) ||
        !isfinite(output_temperature) ||
        !isfinite(output_humidity)) {
        error_reporter->Report("Invalid prediction result");
        return false;
    }

    predictedSoilRaw = output_soil;
    predictedTemperature = output_temperature;
    predictedHumidity = output_humidity;

    return true;
}
