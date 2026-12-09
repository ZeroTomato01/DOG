#include "config.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace vision {
namespace {

void env_str(const char* name, std::string& v) {
    if (const char* e = std::getenv(name); e && *e) v = e;
}
void env_int(const char* name, int& v) {
    if (const char* e = std::getenv(name); e && *e) v = std::atoi(e);
}
void env_dbl(const char* name, double& v) {
    if (const char* e = std::getenv(name); e && *e) v = std::atof(e);
}

void usage() {
    std::puts(
        "dog_vision - camera event service\n\n"
        "  --device PATH        camera (default /dev/video0)\n"
        "  --width N --height N --fps N\n"
        "  --video FILE         replay a video file instead of the camera\n"
        "  --model FILE         ONNX YOLOv8-pose model\n"
        "  --model-size N       model input size (default 320)\n"
        "  --infer-fps N        max analyses per second (default 5)\n"
        "  --url URL            backend WebSocket (default ws://127.0.0.1:8000/api/ws/services/vision)\n"
        "  --print              also print every message to stdout\n\n"
        "Environment: VISION_DEVICE, VISION_WIDTH, VISION_HEIGHT, VISION_FPS, VISION_MODEL,\n"
        "VISION_MODEL_SIZE, VISION_INFER_FPS, VISION_URL");
}

}  // namespace

Config Config::load(int argc, char** argv) {
    Config c;
    env_str("VISION_DEVICE", c.device);
    env_int("VISION_WIDTH", c.width);
    env_int("VISION_HEIGHT", c.height);
    env_dbl("VISION_FPS", c.fps);
    env_str("VISION_MODEL", c.model);
    env_int("VISION_MODEL_SIZE", c.model_size);
    env_dbl("VISION_INFER_FPS", c.infer_fps);
    env_str("VISION_URL", c.url);

    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "missing value for %s\n", a.c_str());
                std::exit(2);
            }
            return argv[++i];
        };
        if (a == "--help" || a == "-h") { usage(); std::exit(0); }
        else if (a == "--device") c.device = next();
        else if (a == "--width") c.width = std::atoi(next());
        else if (a == "--height") c.height = std::atoi(next());
        else if (a == "--fps") c.fps = std::atof(next());
        else if (a == "--video") c.video_file = next();
        else if (a == "--model") c.model = next();
        else if (a == "--model-size") c.model_size = std::atoi(next());
        else if (a == "--infer-fps") c.infer_fps = std::atof(next());
        else if (a == "--url") c.url = next();
        else if (a == "--print") c.print_events = true;
        else { std::fprintf(stderr, "unknown option %s\n", a.c_str()); usage(); std::exit(2); }
    }
    c.width = std::clamp(c.width, 160, 1920);
    c.height = std::clamp(c.height, 120, 1080);
    c.fps = std::clamp(c.fps, 1.0, 60.0);
    c.infer_fps = std::clamp(c.infer_fps, 0.5, 15.0);
    c.model_size = std::clamp(c.model_size, 160, 1280);
    return c;
}

}  // namespace vision
