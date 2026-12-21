idf_component_register(
  SRCS "src/audio.cpp" "src/safety.cpp" "src/mcp_bridge.cpp"
  INCLUDE_DIRS "include"
  REQUIRES freertos
)
