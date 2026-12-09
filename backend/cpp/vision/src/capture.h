#pragma once
#include <atomic>
#include <chrono>
#include <cstdint>
#include <mutex>
#include <thread>

#include <opencv2/core.hpp>

#include "config.h"

namespace vision {

// Reads frames on its own thread and keeps only the newest one, so slow inference
// never makes the camera buffer grow (same idea as the Reva prototype).
// Frames stay inside this process; they are never sent anywhere.
class Capture {
public:
    explicit Capture(const Config& cfg) : cfg_(cfg) {}
    ~Capture() { stop(); }

    void start();
    void stop();

    // True and fills `out` if there is a frame newer than `last_seq`.
    bool latest(cv::Mat& out, uint64_t& last_seq);

    // True while frames arrived within the last 2 seconds.
    bool streaming() const;
    double fps() const { return fps_.load(); }

private:
    void run();

    Config cfg_;
    std::thread thread_;
    std::atomic<bool> stop_{false};

    mutable std::mutex mu_;
    cv::Mat frame_;
    uint64_t seq_ = 0;
    std::chrono::steady_clock::time_point last_frame_{};

    std::atomic<double> fps_{0};
};

}  // namespace vision
