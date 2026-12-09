#pragma once
#include <atomic>
#include <cstdint>
#include <functional>
#include <mutex>
#include <string>

#include <ixwebsocket/IXWebSocket.h>

namespace vision {

// WebSocket client to the Python backend. Reconnects automatically. Messages sent while
// disconnected are dropped; on every (re)connect `on_connected` runs so the caller can
// resend its current state instead of replaying history.
class BackendLink {
public:
    BackendLink(std::string url, std::string hello_payload, std::function<void()> on_connected, bool print);
    ~BackendLink() { stop(); }

    void start();
    void stop();
    bool connected() const { return connected_; }

    // `payload_json` is the JSON text of the payload. `ts_ms` 0 = now.
    void send(const std::string& type, const std::string& payload_json, int64_t ts_ms = 0);

    static int64_t now_ms();

private:
    void on_message(const ix::WebSocketMessagePtr& msg);

    ix::WebSocket ws_;
    std::string hello_;
    std::function<void()> on_connected_;
    bool print_;
    std::atomic<bool> connected_{false};
    std::mutex mu_;
    uint64_t seq_ = 0;
};

}  // namespace vision
