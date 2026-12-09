#pragma once
#include <vector>

namespace vision {

enum class Posture { Upright, Sitting, Lying, Unknown };
const char* to_string(Posture p);

// Normalised image coordinates (0..1) plus detector confidence.
struct Keypoint {
    float x = 0, y = 0, score = 0;
};

// COCO-17 keypoint order, as produced by YOLO-pose / MoveNet.
enum CocoIndex { kLShoulder = 5, kRShoulder = 6, kLHip = 11, kRHip = 12, kLKnee = 13, kRKnee = 14 };
constexpr int kCocoKeypoints = 17;

struct PostureResult {
    Posture posture = Posture::Unknown;
    float confidence = 0;      // lowest score among the torso keypoints used
    float torso_angle = -1;    // degrees from vertical; -1 if torso not visible
};

// Same rules as the Reva prototype (camera.py `houding`), ported to COCO indices:
//  - shoulders/hips not clearly visible -> Unknown
//  - shoulder-hip line more horizontal than vertical -> Lying
//  - knees visible and close to hip level -> Sitting, otherwise Upright
PostureResult classify(const std::vector<Keypoint>& kp, int width, int height, float min_score = 0.5f);

}  // namespace vision
