#include "backend_link.h"

#include <chrono>
#include <cstdio>
#include <utility>

#include "events.h"

namespace vision {

BackendLink::BackendLink(std::string url, std::string hello_payload, std::function<void()> on_connected, bool print)
    : hello_(std::move(hello_payload)), on_connected_(std::move(on_connected)), print_(print) {
    ws_.setUrl(url);
    ws_.enableAutomaticReconnection();
    ws_.setMinWaitBetweenReconnectionRetries(500);
    ws_.setMaxWaitBetweenReconnectionRetries(5000);
    ws_.setPingInterval(15);
    ws_.setOnMessageCallback([this](const ix::WebSocketMessagePtr& m) { on_message(m); });
}

int64_t BackendLink::now_ms() {
    using namespace std::chrono;
    return duration_cast<milliseconds>(system_clock::now().time_since_epoch()).count();
}

void BackendLink::start() { ws_.start(); }

void BackendLink::stop() {
    connected_ = false;
    ws_.stop();
}

void BackendLink::send(const std::string& type, const std::string& payload_json, int64_t ts_ms) {
    std::string text;
    {
        std::lock_guard<std::mutex> lk(mu_);
        text = msg::envelope(type, "vision", ts_ms ? ts_ms : now_ms(), seq_, payload_json);
        if (connected_) ++seq_;
    }
    if (print_) std::puts(text.c_str());
    if (connected_) ws_.sendText(text);
}

void BackendLink::on_message(const ix::WebSocketMessagePtr& m) {
    switch (m->type) {
        case ix::WebSocketMessageType::Open:
            {
                std::lock_guard<std::mutex> lk(mu_);
                seq_ = 0;  // sequence numbers restart per connection
            }
            connected_ = true;
            send("hello", hello_);
            if (on_connected_) on_connected_();
            std::fprintf(stderr, "backend: connected\n");
            break;
        case ix::WebSocketMessageType::Close:
            connected_ = false;
            std::fprintf(stderr, "backend: closed (%s)\n", m->closeInfo.reason.c_str());
            break;
        case ix::WebSocketMessageType::Error:
            connected_ = false;
            std::fprintf(stderr, "backend: %s\n", m->errorInfo.reason.c_str());
            break;
        case ix::WebSocketMessageType::Message:
            // The backend replies only to report an invalid message.
            std::fprintf(stderr, "backend says: %s\n", m->str.c_str());
            break;
        default:
            break;
    }
}

}  // namespace vision
