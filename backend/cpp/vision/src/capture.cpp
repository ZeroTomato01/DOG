#include "capture.h"

#include <cstdio>
#include <cstdlib>

#include <opencv2/videoio.hpp>

namespace vision {
using Clock = std::chrono::steady_clock;

void Capture::start() { thread_ = std::thread(&Capture::run, this); }

void Capture::stop() {
    stop_ = true;
    if (thread_.joinable()) thread_.join();
}

bool Capture::latest(cv::Mat& out, uint64_t& last_seq) {
    std::lock_guard<std::mutex> lk(mu_);
    if (frame_.empty() || seq_ == last_seq) return false;
    frame_.copyTo(out);
    last_seq = seq_;
    return true;
}

bool Capture::streaming() const {
    std::lock_guard<std::mutex> lk(mu_);
    return !frame_.empty() && Clock::now() - last_frame_ < std::chrono::seconds(2);
}

void Capture::run() {
    const bool replay = !cfg_.video_file.empty();
    while (!stop_) {
        cv::VideoCapture cap;
        if (replay) {
            cap.open(cfg_.video_file);
        } else {
            // A numeric device means /dev/videoN; otherwise treat it as a path.
            char* end = nullptr;
            const long idx = std::strtol(cfg_.device.c_str(), &end, 10);
            if (end && *end == '\0' && !cfg_.device.empty()) cap.open(static_cast<int>(idx), cv::CAP_V4L2);
            else cap.open(cfg_.device, cv::CAP_V4L2);
        }
        if (!cap.isOpened()) {
            std::fprintf(stderr, "camera: cannot open %s, retrying\n",
                         replay ? cfg_.video_file.c_str() : cfg_.device.c_str());
            for (int i = 0; i < 20 && !stop_; ++i) std::this_thread::sleep_for(std::chrono::milliseconds(100));
            continue;
        }
        if (!replay) {
            // MJPEG keeps USB bandwidth low on a Pi; the camera may ignore these hints.
            cap.set(cv::CAP_PROP_FOURCC, cv::VideoWriter::fourcc('M', 'J', 'P', 'G'));
            cap.set(cv::CAP_PROP_FRAME_WIDTH, cfg_.width);
            cap.set(cv::CAP_PROP_FRAME_HEIGHT, cfg_.height);
            cap.set(cv::CAP_PROP_FPS, cfg_.fps);
            cap.set(cv::CAP_PROP_BUFFERSIZE, 1);
        }
        const double src_fps = replay && cap.get(cv::CAP_PROP_FPS) > 1 ? cap.get(cv::CAP_PROP_FPS) : cfg_.fps;
        const auto period = std::chrono::duration<double>(1.0 / src_fps);

        int count = 0;
        auto window = Clock::now();
        while (!stop_) {
            const auto begin = Clock::now();
            cv::Mat f;
            if (!cap.read(f) || f.empty()) {
                if (replay) break;  // end of file: reopen and loop
                std::fprintf(stderr, "camera: no frame, reconnecting\n");
                {
                    std::lock_guard<std::mutex> lk(mu_);
                    frame_.release();
                }
                fps_ = 0;
                break;
            }
            {
                std::lock_guard<std::mutex> lk(mu_);
                frame_ = std::move(f);
                ++seq_;
                last_frame_ = Clock::now();
            }
            ++count;
            const double secs = std::chrono::duration<double>(Clock::now() - window).count();
            if (secs >= 1.0) {
                fps_ = count / secs;
                count = 0;
                window = Clock::now();
            }
            if (replay) std::this_thread::sleep_for(period - (Clock::now() - begin));
        }
        cap.release();
        for (int i = 0; i < 20 && !stop_; ++i) std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }
}

}  // namespace vision
