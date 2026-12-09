#include "events.h"

#include <nlohmann/json.hpp>

namespace vision::msg {
using nlohmann::json;

std::string hello(const std::string& version, const std::string& device, int width, int height) {
    return json{{"service", "vision"},
                {"version", version},
                {"protocol", kProtocol},
                {"camera", {{"device", device}, {"width", width}, {"height", height}}}}
        .dump();
}

std::string heartbeat(const Health& h) {
    return json{{"state", h.state},
                {"camera_state", h.camera_state},
                {"camera_fps", h.camera_fps},
                {"inference_fps", h.inference_fps},
                {"message", h.message}}
        .dump();
}

std::string fault(const std::string& code, const std::string& message) {
    return json{{"code", code}, {"message", message}}.dump();
}

const char* type_of(const Event& e) {
    return e.kind == Event::Kind::PersonPresent ? "person_present" : "posture_changed";
}

std::string payload_of(const Event& e) {
    if (e.kind == Event::Kind::PersonPresent) return json{{"present", e.present}}.dump();
    json j{{"posture", to_string(e.posture)}, {"previous", to_string(e.previous)}, {"confidence", e.confidence}};
    if (e.torso_angle >= 0) j["torso_angle"] = e.torso_angle;
    return j.dump();
}

std::string envelope(const std::string& type, const std::string& source, int64_t ts_ms, uint64_t seq,
                     const std::string& payload_json) {
    json j{{"v", 1}, {"type", type}, {"ts", ts_ms}, {"seq", seq}, {"source", source}};
    j["payload"] = json::parse(payload_json);
    return j.dump();
}

}  // namespace vision::msg
