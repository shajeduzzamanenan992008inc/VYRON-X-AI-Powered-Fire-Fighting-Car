# Third-Party Notices

## XiaoZhi ESP32 MCP sources

The following VYRON-X files are adapted from the XiaoZhi ESP32 project:

- `VYRON_X_Fire_Fighting_Car/src/mcp/mcp_server.cc`
- `VYRON_X_Fire_Fighting_Car/src/mcp/mcp_server.h`
- `VYRON_X_Fire_Fighting_Car/src/mcp/mcp_tools.cc`
- `VYRON_X_Fire_Fighting_Car/src/mcp/mcp_tools.h`
- `VYRON_X_Fire_Fighting_Car/src/connectivity/web_search_format.h`

Upstream: [78/xiaozhi-esp32](https://github.com/78/xiaozhi-esp32), including
the MCP source reference recorded in
[`PHASE_7_AUTHORITATIVE_BASE_RECONCILIATION_REPORT.md`](PHASE_7_AUTHORITATIVE_BASE_RECONCILIATION_REPORT.md).
The inspected reference archive `xiaozhi-esp32-main.zip` has SHA-256
`09FF7B093D9E30AC327D7AE8DC8A9D60204F0A9748F91E3EB39E5B8F2371F867`.
The upstream repository identifies these materials as MIT-licensed. The
adapted files are not relicensed by VYRON-X's project license.

The source is isolated from Arduino builds because it depends on XiaoZhi and
ESP-IDF application/board APIs that are not present in this repository. It is
not an operational firmware MCP integration. Any future integration must
provide an authenticated transport, enforce tool authorization, bound request
sizes, and build against a documented ESP-IDF project.

MIT License

Copyright (c) 2025 Shenzhen Xinzhi Future Technology Co., Ltd.
Copyright (c) 2025 Project Contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
