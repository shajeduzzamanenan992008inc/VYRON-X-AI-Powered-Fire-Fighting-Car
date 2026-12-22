#include "vyron_esp/https_mcp_server.hpp"

#if defined(ESP_PLATFORM)
#include <cJSON.h>
#include <esp_https_server.h>
#include <esp_log.h>
#include <esp_timer.h>

#include <cstdio>
#include <cstring>
#include <string>

namespace vyron::esp {
namespace {

constexpr const char* kTag = "vyron_mcp";
constexpr std::size_t kMaxBody = 8192;
vyron::mcp::McpBridge* g_bridge = nullptr;
httpd_handle_t g_server = nullptr;

uint32_t nowMs() { return static_cast<uint32_t>(esp_timer_get_time() / 1000); }

std::string headerValue(httpd_req_t* request, const char* name) {
  const std::size_t length = httpd_req_get_hdr_value_len(request, name);
  if (length == 0 || length > 512) return "";
  std::string value(length + 1, '\0');
  if (httpd_req_get_hdr_value_str(request, name, value.data(), value.size()) != ESP_OK) {
    return "";
  }
  value.resize(length);
  return value;
}

std::string jsonId(cJSON* id) {
  if (cJSON_IsString(id) && id->valuestring != nullptr) return id->valuestring;
  if (cJSON_IsNumber(id)) return std::to_string(static_cast<long long>(id->valuedouble));
  return "";
}

void sendJson(httpd_req_t* request, const std::string& body, int status = 200) {
  httpd_resp_set_status(request, status == 200 ? "200 OK" : "400 Bad Request");
  httpd_resp_set_type(request, "application/json");
  httpd_resp_send(request, body.c_str(), static_cast<ssize_t>(body.size()));
}

std::string jsonEscape(const std::string& input) {
  std::string out;
  out.reserve(input.size() + 8);
  for (const unsigned char ch : input) {
    switch (ch) {
      case '"': out += "\\\""; break;
      case '\\': out += "\\\\"; break;
      case '\n': out += "\\n"; break;
      case '\r': out += "\\r"; break;
      case '\t': out += "\\t"; break;
      default:
        if (ch < 0x20) {
          char buffer[7];
          std::snprintf(buffer, sizeof(buffer), "\\u%04x", ch);
          out += buffer;
        } else {
          out.push_back(static_cast<char>(ch));
        }
    }
  }
  return out;
}

std::string errorJson(const std::string& id, int code, const std::string& message) {
  return "{\"jsonrpc\":\"2.0\",\"id\":\"" + jsonEscape(id) + "\",\"error\":{\"code\":" +
         std::to_string(code) + ",\"message\":\"" + jsonEscape(message) + "\"}}";
}

std::string resultJson(const std::string& id, const std::string& result) {
  return "{\"jsonrpc\":\"2.0\",\"id\":\"" + jsonEscape(id) + "\",\"result\":" + result + "}";
}

esp_err_t mcpHandler(httpd_req_t* request) {
  if (g_bridge == nullptr) {
    sendJson(request, errorJson("", -32000, "bridge unavailable"), 400);
    return ESP_OK;
  }
  if (request->content_len <= 0 || request->content_len > kMaxBody) {
    sendJson(request, errorJson("", -32600, "request body is empty or too large"), 400);
    return ESP_OK;
  }
  std::string body(request->content_len, '\0');
  const int received = httpd_req_recv(request, body.data(), request->content_len);
  if (received != static_cast<int>(request->content_len)) {
    sendJson(request, errorJson("", -32600, "incomplete request body"), 400);
    return ESP_OK;
  }
  cJSON* root = cJSON_ParseWithLength(body.c_str(), body.size());
  if (root == nullptr) {
    sendJson(request, errorJson("", -32700, "parse error"), 400);
    return ESP_OK;
  }
  const std::string id = jsonId(cJSON_GetObjectItem(root, "id"));
  const cJSON* method = cJSON_GetObjectItem(root, "method");
  const cJSON* params = cJSON_GetObjectItem(root, "params");
  if (!cJSON_IsString(method)) {
    cJSON_Delete(root);
    sendJson(request, errorJson(id, -32600, "invalid request"), 400);
    return ESP_OK;
  }
  const std::string methodName = method->valuestring;
  const uint32_t now = nowMs();
  if (methodName == "initialize") {
    sendJson(request, resultJson(id, g_bridge->initializeResultJson()));
  } else if (methodName == "notifications/initialized") {
    sendJson(request, resultJson(id, "{}"));
  } else if (methodName == "tools/list") {
    sendJson(request, resultJson(id, g_bridge->toolListJson()));
  } else if (methodName == "session/open") {
    const auto opened = g_bridge->openSession(headerValue(request, "X-VYRON-Token"), now);
    if (!opened.ok) {
      sendJson(request, errorJson(id, opened.error_code, opened.error_message), 400);
    } else {
      sendJson(request, resultJson(id, "{\"session\":\"" + jsonEscape(opened.content_text) + "\"}"));
    }
  } else if (methodName == "session/close") {
    const auto closed = g_bridge->closeSession(headerValue(request, "X-VYRON-Session"), now);
    sendJson(request, closed.ok ? resultJson(id, "{}")
                                : errorJson(id, closed.error_code, closed.error_message), 400);
  } else if (methodName == "tools/call" && cJSON_IsObject(params)) {
    const cJSON* name = cJSON_GetObjectItem(params, "name");
    const cJSON* arguments = cJSON_GetObjectItem(params, "arguments");
    if (!cJSON_IsString(name)) {
      cJSON_Delete(root);
      sendJson(request, errorJson(id, -32602, "tool name is required"), 400);
      return ESP_OK;
    }
    vyron::mcp::ToolCall call;
    call.request_id = id;
    call.session_token = headerValue(request, "X-VYRON-Session");
    call.tool_name = name->valuestring;
    if (cJSON_IsObject(arguments)) {
      for (const cJSON* item = arguments->child; item != nullptr; item = item->next) {
        if (item->string == nullptr) continue;
        const std::string key = item->string;
        if (cJSON_IsBool(item)) {
          call.arguments[key] = cJSON_IsTrue(item);
        } else if (cJSON_IsNumber(item)) {
          call.arguments[key] = static_cast<int>(item->valuedouble);
        } else if (cJSON_IsString(item) && item->valuestring != nullptr) {
          call.arguments[key] = std::string(item->valuestring);
        } else if (cJSON_IsObject(item) && key == "args") {
          // Flatten the typed command args into args.<name> map keys.
          for (const cJSON* nested = item->child; nested != nullptr; nested = nested->next) {
            if (nested->string == nullptr) continue;
            const std::string nestedKey = "args." + std::string(nested->string);
            if (cJSON_IsNumber(nested)) {
              call.arguments[nestedKey] = static_cast<int>(nested->valuedouble);
            } else if (cJSON_IsString(nested) && nested->valuestring != nullptr) {
              call.arguments[nestedKey] = std::string(nested->valuestring);
            } else if (cJSON_IsBool(nested)) {
              call.arguments[nestedKey] = cJSON_IsTrue(nested);
            }
          }
        }
      }
    }
    const auto response = g_bridge->callTool(call, now);
    cJSON* envelope = cJSON_CreateObject();
    cJSON_AddStringToObject(envelope, "jsonrpc", "2.0");
    cJSON_AddStringToObject(envelope, "id", id.c_str());
    if (response.ok) {
      cJSON* result = cJSON_CreateObject();
      cJSON* content = cJSON_CreateArray();
      cJSON* text = cJSON_CreateObject();
      cJSON_AddStringToObject(text, "type", "text");
      cJSON_AddStringToObject(text, "text", response.content_text.c_str());
      cJSON_AddItemToArray(content, text);
      cJSON_AddItemToObject(result, "content", content);
      cJSON_AddBoolToObject(result, "isError", response.is_error);
      cJSON_AddItemToObject(envelope, "result", result);
      char* printed = cJSON_PrintUnformatted(envelope);
      sendJson(request, printed != nullptr ? printed : "{}");
      if (printed != nullptr) cJSON_free(printed);
    } else {
      cJSON* error = cJSON_CreateObject();
      cJSON_AddNumberToObject(error, "code", response.error_code);
      cJSON_AddStringToObject(error, "message", response.error_message.c_str());
      cJSON_AddItemToObject(envelope, "error", error);
      char* printed = cJSON_PrintUnformatted(envelope);
      sendJson(request, printed != nullptr ? printed : "{}", 400);
      if (printed != nullptr) cJSON_free(printed);
    }
    cJSON_Delete(envelope);
  } else {
    sendJson(request, errorJson(id, -32601, "method not implemented"), 400);
  }
  cJSON_Delete(root);
  return ESP_OK;
}

}  // namespace

bool HttpsMcpServer::start(vyron::mcp::McpBridge* bridge, const std::string& cert_pem,
                           const std::string& key_pem, uint16_t port) {
  if (bridge == nullptr || cert_pem.empty() || key_pem.empty() || server_handle_ != nullptr) {
    ESP_LOGE(kTag, "TLS certificate/key or bridge is missing");
    return false;
  }
  g_bridge = bridge;
  httpd_ssl_config_t config = HTTPD_SSL_CONFIG_DEFAULT();
  config.port_secure = port;
  config.servercert = reinterpret_cast<const uint8_t*>(cert_pem.data());
  config.servercert_len = cert_pem.size() + 1;
  config.prvtkey_pem = reinterpret_cast<const uint8_t*>(key_pem.data());
  config.prvtkey_len = key_pem.size() + 1;
  config.httpd.max_uri_handlers = 2;
  config.httpd.stack_size = 8192;
  httpd_handle_t server = nullptr;
  if (httpd_ssl_start(&server, &config) != ESP_OK) {
    ESP_LOGE(kTag, "HTTPS MCP server failed to start");
    return false;
  }
  httpd_uri_t uri = {};
  uri.uri = "/mcp";
  uri.method = HTTP_POST;
  uri.handler = mcpHandler;
  httpd_register_uri_handler(server, &uri);
  g_server = server;
  server_handle_ = server;
  return true;
}

void HttpsMcpServer::stop() {
  if (server_handle_ != nullptr) {
    httpd_ssl_stop(static_cast<httpd_handle_t>(server_handle_));
    server_handle_ = nullptr;
    g_server = nullptr;
    g_bridge = nullptr;
  }
}

}  // namespace vyron::esp

#else

namespace vyron::esp {

bool HttpsMcpServer::start(vyron::mcp::McpBridge*, const std::string&, const std::string&,
                           uint16_t) {
  return false;
}
void HttpsMcpServer::stop() {}

}  // namespace vyron::esp

#endif
