#include "tracker.h"

namespace vision {

PostureTracker::PostureTracker(int person_frames, int posture_frames)
    : person_frames_(person_frames < 1 ? 1 : person_frames),
      posture_frames_(posture_frames < 1 ? 1 : posture_frames) {}

std::vector<Event> PostureTracker::update(const Sample& s) {
    std::vector<Event> out;

    // --- presence ---
    if (s.person == present_) {
        present_count_ = 0;
    } else {
        if (present_count_ == 0) present_start_ = s.ts_ms;
        if (++present_count_ >= person_frames_) {
            present_ = s.person;
            present_count_ = 0;
            Event e{Event::Kind::PersonPresent};
            e.present = present_;
            e.ts_ms = present_start_;
            out.push_back(e);
            if (!present_) {  // posture is meaningless without a person
                posture_ = cand_ = Posture::Unknown;
                cand_count_ = 0;
            }
        }
    }

    // --- posture ---
    if (!s.person) {
        cand_count_ = 0;
        return out;
    }
    if (s.posture == posture_) {
        cand_count_ = 0;
    } else if (cand_count_ > 0 && s.posture == cand_) {
        ++cand_count_;
        cand_conf_ = s.confidence;
        cand_angle_ = s.torso_angle;
    } else {
        cand_ = s.posture;
        cand_count_ = 1;
        cand_start_ = s.ts_ms;
        cand_conf_ = s.confidence;
        cand_angle_ = s.torso_angle;
    }
    if (present_ && cand_count_ >= posture_frames_) {
        Event e{Event::Kind::PostureChanged};
        e.posture = cand_;
        e.previous = posture_;
        e.confidence = cand_conf_;
        e.torso_angle = cand_angle_;
        e.ts_ms = cand_start_;
        posture_ = cand_;
        cand_count_ = 0;
        out.push_back(e);
    }
    return out;
}

std::vector<Event> PostureTracker::snapshot(int64_t ts_ms) const {
    std::vector<Event> out;
    Event p{Event::Kind::PersonPresent};
    p.present = present_;
    p.ts_ms = ts_ms;
    out.push_back(p);
    if (present_ && posture_ != Posture::Unknown) {
        Event e{Event::Kind::PostureChanged};
        e.posture = e.previous = posture_;
        e.confidence = 1.0f;  // not tracked for a snapshot; the state is already confirmed
        e.ts_ms = ts_ms;
        out.push_back(e);
    }
    return out;
}

}  // namespace vision
