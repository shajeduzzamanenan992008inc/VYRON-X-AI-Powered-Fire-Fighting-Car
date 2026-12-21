#pragma once
#include <cstdint>
#include <string>

#include "vyron/mcp_bridge.hpp"

namespace vyron::esp {

// TLS-protected MCP endpoint for the embedded voice board.
//
// Transport: HTTPS POST /mcp carrying one JSON-RPC 2.0 request per body
// (limit 8 KiB). Session tokens are created with the "session/open" method
// using the device token in the X-VYRON-Token header and are then passed in
// the X-VYRON-Session header. TLS 1.2+ is provided by ESP-IDF esp_https_server
// with the certificate and key from Kconfig.
//
// This server has not been built or run with an ESP-IDF toolchain in the
// Phase 12 workspace; it is marked NOT VERIFIED.
class HttpsMcpServer {
 public:
  bool start(vyron::mcp::McpBridge* bridge, const std::string& cert_pem,
             const std::string& key_pem, uint16_t port = 443);
  void stop();

 private:
  void* server_handle_ = nullptr;
};

}  // namespace vyron::esp
