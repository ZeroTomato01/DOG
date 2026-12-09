#pragma once
#include <cstdint>
#include <vector>

#include "posture.h"

namespace vision {

// One analysed camera frame.
struct Sample {
    bool person = false;
    Posture posture = Posture::Unknown;
    float confidence = 0;
    float torso_angle = -1;
    int64_t ts_ms = 0;
};

struct Event {
    enum class Kind { PersonPresent, PostureChanged } kind;
    bool present = false;                 // PersonPresent
    Posture posture = Posture::Unknown;   // PostureChanged
    Posture previous = Posture::Unknown;
    float confidence = 0;
    float torso_angle = -1;
    int64_t ts_ms = 0;  // when the new state *started* (first sample of the stable run)
};

// Turns noisy per-frame results into a few stable events. A new state must hold for
// N consecutive samples before it is reported. While nobody is present the posture is Unknown.
class PostureTracker {
public:
    PostureTracker(int person_frames = 3, int posture_frames = 3);

    std::vector<Event> update(const Sample& s);

    bool present() const { return present_; }
    Posture posture() const { return posture_; }
    // Current confirmed state as events (used to resync the backend after a reconnect).
    std::vector<Event> snapshot(int64_t ts_ms) const;

private:
    int person_frames_, posture_frames_;

    bool present_ = false;
    int present_count_ = 0;
    int64_t present_start_ = 0;

    Posture posture_ = Posture::Unknown;
    Posture cand_ = Posture::Unknown;
    int cand_count_ = 0;
    int64_t cand_start_ = 0;
    float cand_conf_ = 0, cand_angle_ = -1;
};

}  // namespace vision
