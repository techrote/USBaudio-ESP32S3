#include "fir.hpp"

#include <algorithm>
#include <array>
#include <cinttypes>
#include <cstdint>

#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "sdkconfig.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace {
constexpr std::size_t kBlockFrames = 48;
constexpr std::size_t kChannels = 2;
constexpr std::size_t kBlocks = 3000;
constexpr std::int64_t kPeriodUs = 1000;
constexpr std::uint32_t kSeedLeft = 0xD15EA5E5U;
constexpr std::uint32_t kSeedRight = 0x9E3779B9U;
constexpr std::size_t kObserverPairsPerSample = 1000;
constexpr char kTag[] = "dsp0102";

struct Profile {
    std::array<std::uint32_t, kBlocks> kernel_us{};
    std::array<std::uint32_t, kBlocks> service_us{};
    std::array<std::uint32_t, kBlocks> wake_late_us{};
    std::uint32_t missed_periods = 0;
    std::uint32_t deadline_misses = 0;
    std::uint32_t transition_drops = 0;
    std::uint64_t checksum = 0;
    std::uint32_t heap_free_start = 0;
    std::uint32_t heap_free_end = 0;
    std::uint32_t largest_block_end = 0;
    std::uint32_t stack_watermark_units = 0;
};

TaskHandle_t audio_task_handle = nullptr;
portMUX_TYPE release_mux = portMUX_INITIALIZER_UNLOCKED;
std::int64_t latest_release_us = 0;
std::uint32_t release_sequence = 0;
esp_timer_handle_t period_timer = nullptr;
std::array<std::uint32_t, kBlocks> timer_pair_ns{};
std::uint32_t stop_boundary_releases = 0;
volatile std::uint64_t observer_sink = 0;
Profile float_profile{};
Profile fixed_profile{};

std::uint32_t xorshift32(std::uint32_t& state) {
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

std::int16_t next_sample(std::uint32_t& state) {
    return static_cast<std::int16_t>(static_cast<std::int32_t>(xorshift32(state) >> 16) - 32768);
}

void period_callback(void*) {
    const std::int64_t release = esp_timer_get_time();
    portENTER_CRITICAL(&release_mux);
    latest_release_us = release;
    ++release_sequence;
    portEXIT_CRITICAL(&release_mux);
    if (audio_task_handle != nullptr) xTaskNotifyGive(audio_task_handle);
}

void read_latest_release(std::uint32_t& sequence, std::int64_t& release_us) {
    portENTER_CRITICAL(&release_mux);
    sequence = release_sequence;
    release_us = latest_release_us;
    portEXIT_CRITICAL(&release_mux);
}

std::uint32_t percentile(const std::array<std::uint32_t, kBlocks>& values, unsigned p) {

    const std::size_t rank = (values.size() * p + 99U) / 100U;
    return values[rank == 0 ? 0 : rank - 1];
}

void run_profile(bool floating_point, Profile& profile, std::uint32_t& last_release_sequence) {
    dsp0102::FirFloat32 float_left, float_right;
    dsp0102::FirFixedQ15 fixed_left, fixed_right;
    std::array<std::int16_t, kBlockFrames * kChannels> input{};
    std::array<std::int16_t, kBlockFrames * kChannels> output{};
    std::uint32_t state_left = kSeedLeft;
    std::uint32_t state_right = kSeedRight;
    profile.heap_free_start = heap_caps_get_free_size(MALLOC_CAP_8BIT);

    std::size_t block = 0;
    while (block < kBlocks) {
        static_cast<void>(ulTaskNotifyTake(pdTRUE, portMAX_DELAY));
        std::uint32_t current_release_sequence = 0;
        std::int64_t release = 0;
        read_latest_release(current_release_sequence, release);
        const std::uint32_t elapsed_periods = current_release_sequence - last_release_sequence;
        if (elapsed_periods == 0) continue;
        last_release_sequence = current_release_sequence;
        const std::int64_t service_start = esp_timer_get_time();
        const std::int64_t wake_delay = service_start - release;
        profile.wake_late_us[block] = static_cast<std::uint32_t>(wake_delay > 0 ? wake_delay : 0);
        if (elapsed_periods > 1) {
            profile.missed_periods += elapsed_periods - 1;
            profile.deadline_misses += elapsed_periods - 1;
        }

        for (std::size_t frame = 0; frame < kBlockFrames; ++frame) {
            input[frame * kChannels] = next_sample(state_left);
            input[frame * kChannels + 1] = next_sample(state_right);
        }
        const std::int64_t kernel_start = esp_timer_get_time();
        if (floating_point) {
            for (std::size_t frame = 0; frame < kBlockFrames; ++frame) {
                output[frame * 2] = float_left.process(input[frame * 2]);
                output[frame * 2 + 1] = float_right.process(input[frame * 2 + 1]);
            }
        } else {
            for (std::size_t frame = 0; frame < kBlockFrames; ++frame) {
                output[frame * 2] = fixed_left.process(input[frame * 2]);
                output[frame * 2 + 1] = fixed_right.process(input[frame * 2 + 1]);
            }
        }
        const std::int64_t kernel_end = esp_timer_get_time();
        for (const auto sample : output) {
            profile.checksum = (profile.checksum * 33U) ^ static_cast<std::uint16_t>(sample);
        }
        const std::int64_t service_end = esp_timer_get_time();
        profile.kernel_us[block] = static_cast<std::uint32_t>(kernel_end - kernel_start);
        profile.service_us[block] = static_cast<std::uint32_t>(service_end - service_start);
        if ((service_end - service_start) + wake_delay > kPeriodUs) ++profile.deadline_misses;
        ++block;
    }
    profile.heap_free_end = heap_caps_get_free_size(MALLOC_CAP_8BIT);
    profile.largest_block_end = heap_caps_get_largest_free_block(MALLOC_CAP_8BIT);
    profile.stack_watermark_units = static_cast<std::uint32_t>(uxTaskGetStackHighWaterMark(nullptr));
}

void print_profile(const char* name, const Profile& profile) {
    ESP_LOGI(kTag,
        "RESULT,{\"profile\":\"%s\",\"sample_rate\":48000,\"channels\":2,"
        "\"frames_per_block\":%u,\"period_us\":%lld,\"blocks\":%u,"
        "\"kernel_us\":{\"p50\":%u,\"p95\":%u,\"p99\":%u,\"max\":%u},"
        "\"service_us\":{\"p50\":%u,\"p95\":%u,\"p99\":%u,\"max\":%u},"
        "\"wake_late_us_max\":%u,\"missed_periods\":%u,\"deadline_misses\":%u,\"transition_drops\":%u,"
        "\"heap_free_start\":%u,\"heap_free_end\":%u,\"largest_block_end\":%u,\"stack_watermark_units\":%u,"
        "\"checksum\":%llu}",
        name, static_cast<unsigned>(kBlockFrames), static_cast<long long>(kPeriodUs),
        static_cast<unsigned>(kBlocks), percentile(profile.kernel_us, 50),
        percentile(profile.kernel_us, 95), percentile(profile.kernel_us, 99),
        *std::max_element(profile.kernel_us.begin(), profile.kernel_us.end()),
        percentile(profile.service_us, 50), percentile(profile.service_us, 95),
        percentile(profile.service_us, 99), *std::max_element(profile.service_us.begin(), profile.service_us.end()),
        *std::max_element(profile.wake_late_us.begin(), profile.wake_late_us.end()),
        profile.missed_periods, profile.deadline_misses, profile.transition_drops, profile.heap_free_start,
        profile.heap_free_end, profile.largest_block_end, profile.stack_watermark_units,
        static_cast<unsigned long long>(profile.checksum));
}

void audio_task(void*) {
    esp_timer_create_args_t timer_args{};
    timer_args.callback = period_callback;
    timer_args.dispatch_method = ESP_TIMER_TASK;
    timer_args.name = "fir_period";
    ESP_ERROR_CHECK(esp_timer_create(&timer_args, &period_timer));
    ESP_ERROR_CHECK(esp_timer_start_periodic(period_timer, kPeriodUs));
    std::uint32_t last_release_sequence = 0;
    run_profile(true, float_profile, last_release_sequence);
    std::uint32_t transition_sequence = 0;
    std::int64_t unused_release_time = 0;
    read_latest_release(transition_sequence, unused_release_time);
    const std::uint32_t transition_drops = transition_sequence - last_release_sequence;
    float_profile.transition_drops += transition_drops;
    float_profile.missed_periods += transition_drops;
    float_profile.deadline_misses += transition_drops;
    last_release_sequence = transition_sequence;
    run_profile(false, fixed_profile, last_release_sequence);
    ESP_ERROR_CHECK(esp_timer_stop_blocking(period_timer, portMAX_DELAY));
    std::uint32_t stop_sequence = 0;
    read_latest_release(stop_sequence, unused_release_time);
    stop_boundary_releases = stop_sequence - last_release_sequence;
    for (auto& elapsed_ns : timer_pair_ns) {
        const std::int64_t begin = esp_timer_get_time();
        std::uint64_t sink = 0;
        for (std::size_t pair = 0; pair < kObserverPairsPerSample; ++pair) {
            const std::int64_t first = esp_timer_get_time();
            const std::int64_t second = esp_timer_get_time();
            sink += static_cast<std::uint64_t>(second - first);
        }
        const std::int64_t end = esp_timer_get_time();
        observer_sink = sink;
        elapsed_ns = static_cast<std::uint32_t>(
            (end - begin) * 1000 / static_cast<std::int64_t>(kObserverPairsPerSample));
    }
    std::sort(timer_pair_ns.begin(), timer_pair_ns.end());
    ESP_LOGI(kTag,
        "OBSERVER,{\"avg_timer_pair_ns_including_loop\":{\"p50\":%u,\"p95\":%u,\"p99\":%u,\"max\":%u},"
        "\"pairs_per_sample\":%u,\"samples\":%u,\"sink\":%llu}",
        percentile(timer_pair_ns, 50), percentile(timer_pair_ns, 95), percentile(timer_pair_ns, 99),
        timer_pair_ns.back(), static_cast<unsigned>(kObserverPairsPerSample), static_cast<unsigned>(kBlocks),
        static_cast<unsigned long long>(observer_sink));
    std::sort(float_profile.kernel_us.begin(), float_profile.kernel_us.end());
    std::sort(float_profile.service_us.begin(), float_profile.service_us.end());
    std::sort(float_profile.wake_late_us.begin(), float_profile.wake_late_us.end());
    std::sort(fixed_profile.kernel_us.begin(), fixed_profile.kernel_us.end());
    std::sort(fixed_profile.service_us.begin(), fixed_profile.service_us.end());
    std::sort(fixed_profile.wake_late_us.begin(), fixed_profile.wake_late_us.end());
    print_profile("float32", float_profile);
    print_profile("fixed_q15", fixed_profile);
    ESP_LOGI(kTag,
        "END,target_stream=task-paced-not-usb,block_period_us=1000,cpu_mhz=%u,core=1,stop_boundary_releases=%u",
        static_cast<unsigned>(CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ), static_cast<unsigned>(stop_boundary_releases));
    ESP_ERROR_CHECK(esp_timer_delete(period_timer));
    vTaskDelete(nullptr);
}
}  // namespace

extern "C" void app_main(void) {
    ESP_LOGI(kTag,
        "BEGIN,DSP-01/02-FIR-STREAM-001,seed_left=0x%08" PRIx32 ",seed_right=0x%08" PRIx32 ",taps=%u,block_frames=%u,period_us=1000,cpu_mhz=%u,core=1",
        kSeedLeft, kSeedRight, static_cast<unsigned>(dsp0102::kTaps), static_cast<unsigned>(kBlockFrames), static_cast<unsigned>(CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ));
    const BaseType_t created = xTaskCreatePinnedToCore(
        audio_task, "fir_stream", 8192, nullptr, configMAX_PRIORITIES - 3, &audio_task_handle, 1);
    if (created != pdPASS) ESP_LOGE(kTag, "FAIL: could not create streaming workload task");
}
