// Dependency-free unit tests (no OpenCV, no network). Run: ctest, or ./vision_tests
#include <cstdio>
#include <cstdlib>
#include <nlohmann/json.hpp>

#include "events.h"
#include "posture.h"
#include "tracker.h"

using namespace vision;

static int failures = 0;
#define CHECK(cond)                                                          \
    do {                                                                     \
        if (!(cond)) {                                                       \
            std::fprintf(stderr, "FAIL %s:%d  %s\n", __FILE__, __LINE__, #cond); \
            ++failures;                                                      \
        }                                                                    \
    } while (0)

// Builds COCO keypoints: shoulders (y=sy), hips (y=hy), knees (y=ky); x spread given per group.
static std::vector<Keypoint> body(float sx, float sy, float hx, float hy, float ky, float score = 0.9f) {
    std::vector<Keypoint> k(kCocoKeypoints);
    k[kLShoulder] = {sx - 0.03f, sy, score};
    k[kRShoulder] = {sx + 0.03f, sy, score};
    k[kLHip] = {hx - 0.03f, hy, score};
    k[kRHip] = {hx + 0.03f, hy, score};
    k[kLKnee] = {hx - 0.03f, ky, score};
    k[kRKnee] = {hx + 0.03f, ky, score};
    return k;
}

static void test_classify() {
    // Standing: shoulders 0.2, hips 0.5, knees 0.75 (far below hips)
    CHECK(classify(body(0.5f, 0.2f, 0.5f, 0.5f, 0.75f), 640, 480).posture == Posture::Upright);
    // Sitting: knees at hip level
    CHECK(classify(body(0.5f, 0.2f, 0.5f, 0.5f, 0.55f), 640, 480).posture == Posture::Sitting);
    // Lying: shoulder-hip line horizontal
    PostureResult lying = classify(body(0.2f, 0.6f, 0.6f, 0.62f, 0.62f), 640, 480);
    CHECK(lying.posture == Posture::Lying);
    CHECK(lying.torso_angle > 45);
    // Torso not visible
    CHECK(classify(body(0.5f, 0.2f, 0.5f, 0.5f, 0.75f, 0.2f), 640, 480).posture == Posture::Unknown);
    // Too few keypoints
    CHECK(classify({}, 640, 480).posture == Posture::Unknown);
}

static Sample person(Posture p, int64_t ts) {
    Sample s;
    s.person = true;
    s.posture = p;
    s.confidence = 0.9f;
    s.torso_angle = 5;
    s.ts_ms = ts;
    return s;
}
static Sample nobody(int64_t ts) {
    Sample s;
    s.ts_ms = ts;
    return s;
}

static void test_tracker() {
    PostureTracker t(3, 3);
    // Needs 3 consecutive samples before anything is reported
    CHECK(t.update(person(Posture::Upright, 0)).empty());
    CHECK(t.update(person(Posture::Upright, 200)).empty());
    auto ev = t.update(person(Posture::Upright, 400));
    CHECK(ev.size() == 2);  // presence + posture
    CHECK(ev[0].kind == Event::Kind::PersonPresent && ev[0].present && ev[0].ts_ms == 0);
    CHECK(ev[1].kind == Event::Kind::PostureChanged && ev[1].posture == Posture::Upright);
    CHECK(ev[1].previous == Posture::Unknown && ev[1].ts_ms == 0);

    // A single odd frame is ignored
    CHECK(t.update(person(Posture::Lying, 600)).empty());
    CHECK(t.update(person(Posture::Upright, 800)).empty());

    // Real change: three lying frames; ts is when it started
    t.update(person(Posture::Lying, 1000));
    t.update(person(Posture::Lying, 1200));
    ev = t.update(person(Posture::Lying, 1400));
    CHECK(ev.size() == 1 && ev[0].posture == Posture::Lying && ev[0].previous == Posture::Upright);
    CHECK(ev[0].ts_ms == 1000);

    // Person leaves after 3 empty frames; posture resets
    t.update(nobody(1600));
    t.update(nobody(1800));
    ev = t.update(nobody(2000));
    CHECK(ev.size() == 1 && ev[0].kind == Event::Kind::PersonPresent && !ev[0].present);
    CHECK(!t.present() && t.posture() == Posture::Unknown);

    // Snapshot of current state for reconnects
    CHECK(t.snapshot(5).size() == 1);
}

static void test_messages() {
    using nlohmann::json;
    Event e{Event::Kind::PostureChanged};
    e.posture = Posture::Lying;
    e.previous = Posture::Upright;
    e.confidence = 0.9f;
    e.torso_angle = 80;
    e.ts_ms = 123;
    json j = json::parse(msg::envelope(msg::type_of(e), "vision", e.ts_ms, 7, msg::payload_of(e)));
    CHECK(j["v"] == 1 && j["type"] == "posture_changed" && j["seq"] == 7 && j["source"] == "vision");
    CHECK(j["payload"]["posture"] == "lying" && j["payload"]["previous"] == "upright");
    json h = json::parse(msg::hello("0.1.0", "/dev/video0", 640, 480));
    CHECK(h["protocol"] == 1 && h["camera"]["width"] == 640);
}

int main() {
    test_classify();
    test_tracker();
    test_messages();
    if (failures) {
        std::fprintf(stderr, "%d check(s) failed\n", failures);
        return 1;
    }
    std::puts("all vision tests passed");
    return 0;
}
