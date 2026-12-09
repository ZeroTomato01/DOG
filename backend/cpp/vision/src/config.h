#pragma once
#include <string>

namespace vision {

struct Config {
    // Camera: a generic USB (UVC) webcam through V4L2, as used by the Reva prototype.
    std::string device = "/dev/video0";  // or a stable path: /dev/v4l/by-id/...-video-index0
    int width = 640, height = 480;
    double fps = 25;
    std::string video_file;  // --video: replay a file instead of the camera (dev/testing)

    // Pose estimation
    std::string model = "models/yolov8n-pose.onnx";
    int model_size = 320;     // must match the size the ONNX model was exported with
    double infer_fps = 5;     // max analyses per second
    float min_person_score = 0.4f;

    // Debouncing: consecutive analysed frames a new state must hold before it is reported
    int person_frames = 3, posture_frames = 3;

    // Backend
    std::string url = "ws://127.0.0.1:8000/api/ws/services/vision";
    bool print_events = false;  // --print: also write every message to stdout

    // Environment variables (VISION_*) first, then command-line flags override. Exits on --help / bad flags.
    static Config load(int argc, char** argv);
};

}  // namespace vision
