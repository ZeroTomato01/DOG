#pragma once
// Builds the JSON messages described in docs/protocol.md. Never contains image data.
#include <cstdint>
#include <string>

#include "tracker.h"

namespace vision::msg {

constexpr int kProtocol = 1;

struct Health {
    std::string state = "ok";             // ok | degraded | error
    std::string camera_state = "streaming";  // streaming | disconnected
    double camera_fps = 0, inference_fps = 0;
    std::string message;
};

// Each returns the JSON payload for one message type (the envelope is added by BackendLink).
std::string hello(const std::string& version, const std::string& device, int width, int height);
std::string heartbeat(const Health& h);
std::string fault(const std::string& code, const std::string& message);
// `type` is "person_present" or "posture_changed".
const char* type_of(const Event& e);
std::string payload_of(const Event& e);

// Wraps a payload (already JSON text) in the versioned envelope.
std::string envelope(const std::string& type, const std::string& source, int64_t ts_ms, uint64_t seq,
                     const std::string& payload_json);

}  // namespace vision::msg
