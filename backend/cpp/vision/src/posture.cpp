#include "posture.h"

#include <algorithm>
#include <cmath>

namespace vision {

const char* to_string(Posture p) {
    switch (p) {
        case Posture::Upright: return "upright";
        case Posture::Sitting: return "sitting";
        case Posture::Lying: return "lying";
        default: return "unknown";
    }
}

PostureResult classify(const std::vector<Keypoint>& kp, int width, int height, float min_score) {
    PostureResult r;
    if (static_cast<int>(kp.size()) < kCocoKeypoints || width <= 0 || height <= 0) return r;

    r.confidence = std::min({kp[kLShoulder].score, kp[kRShoulder].score, kp[kLHip].score, kp[kRHip].score});
    if (r.confidence < min_score) return r;  // Unknown

    auto mid = [&](int a, int b, double& x, double& y) {
        x = (kp[a].x + kp[b].x) / 2.0 * width;
        y = (kp[a].y + kp[b].y) / 2.0 * height;
    };
    double sx, sy, hx, hy, kx, ky;
    mid(kLShoulder, kRShoulder, sx, sy);
    mid(kLHip, kRHip, hx, hy);
    mid(kLKnee, kRKnee, kx, ky);

    const double dx = std::abs(sx - hx), dy = std::abs(sy - hy);
    r.torso_angle = static_cast<float>(std::atan2(dx, dy) * 180.0 / M_PI);
    if (dx > dy) {
        r.posture = Posture::Lying;
        return r;
    }
    const double torso = std::hypot(sx - hx, sy - hy);
    const bool knees_visible = std::min(kp[kLKnee].score, kp[kRKnee].score) > min_score;
    r.posture = (knees_visible && ky - hy < 0.5 * torso) ? Posture::Sitting : Posture::Upright;
    return r;
}

}  // namespace vision
