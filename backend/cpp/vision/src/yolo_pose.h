#pragma once
#include <string>
#include <vector>

#include <opencv2/core.hpp>
#include <opencv2/dnn.hpp>

#include "posture.h"

namespace vision {

// Single-person pose estimation with a YOLOv8-pose ONNX model run through OpenCV's DNN module.
// Output: 17 COCO keypoints, normalised to the input frame.
class YoloPose {
public:
    // Throws cv::Exception if the model cannot be loaded.
    YoloPose(const std::string& onnx_path, int input_size, float min_person_score);

    // Returns false if no person was found.
    bool estimate(const cv::Mat& bgr, std::vector<Keypoint>& out);

private:
    cv::dnn::Net net_;
    int size_;
    float min_score_;
};

}  // namespace vision
