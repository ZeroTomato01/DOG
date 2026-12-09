#include "yolo_pose.h"

#include <algorithm>

#include <opencv2/imgproc.hpp>

namespace vision {

YoloPose::YoloPose(const std::string& onnx_path, int input_size, float min_person_score)
    : net_(cv::dnn::readNetFromONNX(onnx_path)), size_(input_size), min_score_(min_person_score) {
    net_.setPreferableBackend(cv::dnn::DNN_BACKEND_OPENCV);
    net_.setPreferableTarget(cv::dnn::DNN_TARGET_CPU);
}

bool YoloPose::estimate(const cv::Mat& bgr, std::vector<Keypoint>& out) {
    out.clear();
    if (bgr.empty()) return false;

    // Letterbox to a square input without distorting the aspect ratio.
    const float scale = std::min(static_cast<float>(size_) / bgr.cols, static_cast<float>(size_) / bgr.rows);
    const int nw = std::max(1, static_cast<int>(bgr.cols * scale));
    const int nh = std::max(1, static_cast<int>(bgr.rows * scale));
    const int padx = (size_ - nw) / 2, pady = (size_ - nh) / 2;
    cv::Mat resized, boxed;
    cv::resize(bgr, resized, cv::Size(nw, nh));
    cv::copyMakeBorder(resized, boxed, pady, size_ - nh - pady, padx, size_ - nw - padx, cv::BORDER_CONSTANT,
                       cv::Scalar(114, 114, 114));

    cv::Mat blob = cv::dnn::blobFromImage(boxed, 1.0 / 255.0, cv::Size(size_, size_), cv::Scalar(), true, false);
    net_.setInput(blob);
    cv::Mat raw = net_.forward();

    // Expected layout [1, 56, N]: 4 box values, 1 person score, 17 * (x, y, score).
    // Some exports give [1, N, 56]; handle both.
    if (raw.dims != 3 || raw.size[0] != 1) return false;
    cv::Mat m = raw.reshape(1, raw.size[1]);  // rows = size[1], cols = size[2]
    if (m.cols == 56 && m.rows != 56) m = m.t();
    if (m.rows != 56) return false;

    int best = -1;
    float best_score = min_score_;
    for (int i = 0; i < m.cols; ++i) {
        const float s = m.at<float>(4, i);
        if (s > best_score) { best_score = s; best = i; }
    }
    if (best < 0) return false;

    out.resize(kCocoKeypoints);
    for (int k = 0; k < kCocoKeypoints; ++k) {
        const float x = (m.at<float>(5 + 3 * k, best) - padx) / scale;
        const float y = (m.at<float>(6 + 3 * k, best) - pady) / scale;
        out[k] = {std::clamp(x / bgr.cols, 0.0f, 1.0f), std::clamp(y / bgr.rows, 0.0f, 1.0f),
                  m.at<float>(7 + 3 * k, best)};
    }
    return true;
}

}  // namespace vision
