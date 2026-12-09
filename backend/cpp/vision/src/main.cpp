// dog_vision: reads a USB webcam, estimates the person's pose, and sends only EVENTS
// (person present, posture changes, health) to the Python backend. No images leave this process.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdio>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "backend_link.h"
#include "capture.h"
#include "config.h"
#include "events.h"
#include "posture.h"
#include "tracker.h"
#include "yolo_pose.h"

using namespace vision;
using Clock = std::chrono::steady_clock;

static std::atomic<bool> g_stop{false};
static void on_signal(int) { g_stop = true; }

static void send_event(BackendLink& link, const Event& e) {
    link.send(msg::type_of(e), msg::payload_of(e), e.ts_ms);
}

int main(int argc, char** argv) {
    std::signal(SIGINT, on_signal);
    std::signal(SIGTERM, on_signal);
    const Config cfg = Config::load(argc, argv);

    PostureTracker tracker(cfg.person_frames, cfg.posture_frames);
    std::mutex tracker_mu;  // the link's reconnect callback reads the tracker from another thread

    BackendLink link(
        cfg.url, msg::hello("0.1.0", cfg.video_file.empty() ? cfg.device : cfg.video_file, cfg.width, cfg.height),
        [&] {
            std::lock_guard<std::mutex> lk(tracker_mu);
            for (const Event& e : tracker.snapshot(BackendLink::now_ms())) send_event(link, e);
        },
        cfg.print_events);

    std::unique_ptr<YoloPose> pose;
    std::string model_error;
    try {
        pose = std::make_unique<YoloPose>(cfg.model, cfg.model_size, cfg.min_person_score);
    } catch (const std::exception& ex) {
        model_error = "cannot load pose model '" + cfg.model + "'";
        std::fprintf(stderr, "%s: %s\n", model_error.c_str(), ex.what());
    }

    Capture capture(cfg);
    capture.start();
    link.start();
    if (!pose) link.send("fault", msg::fault("model_load_failed", model_error));

    const auto period = std::chrono::duration<double>(1.0 / cfg.infer_fps);
    auto next_heartbeat = Clock::now();
    auto fps_window = Clock::now();
    int analysed = 0;
    double inference_fps = 0;
    uint64_t last_seq = 0;
    cv::Mat frame;
    std::vector<Keypoint> kp;

    while (!g_stop) {
        const auto cycle_start = Clock::now();

        if (pose && capture.latest(frame, last_seq)) {
            Sample s;
            s.ts_ms = BackendLink::now_ms();
            try {
                s.person = pose->estimate(frame, kp);
            } catch (const std::exception& ex) {
                std::fprintf(stderr, "inference failed: %s\n", ex.what());
                s.person = false;
            }
            if (s.person) {
                const PostureResult r = classify(kp, frame.cols, frame.rows);
                s.posture = r.posture;
                s.confidence = r.confidence;
                s.torso_angle = r.torso_angle;
            }
            std::vector<Event> events;
            {
                std::lock_guard<std::mutex> lk(tracker_mu);
                events = tracker.update(s);
            }
            for (const Event& e : events) send_event(link, e);
            ++analysed;
        }

        const auto now = Clock::now();
        const double win = std::chrono::duration<double>(now - fps_window).count();
        if (win >= 1.0) {
            inference_fps = analysed / win;
            analysed = 0;
            fps_window = now;
        }
        if (now >= next_heartbeat) {
            msg::Health h;
            const bool streaming = capture.streaming();
            h.camera_state = streaming ? "streaming" : "disconnected";
            h.camera_fps = capture.fps();
            h.inference_fps = inference_fps;
            if (!pose) { h.state = "error"; h.message = model_error; }
            else if (!streaming) { h.state = "degraded"; h.message = "no camera frames"; }
            link.send("heartbeat", msg::heartbeat(h));
            next_heartbeat = now + std::chrono::seconds(1);
        }

        const auto spent = Clock::now() - cycle_start;
        std::this_thread::sleep_for(std::min(
            std::chrono::duration_cast<Clock::duration>(period - spent), Clock::duration(std::chrono::milliseconds(200))));
    }

    capture.stop();
    link.stop();
    return 0;
}
