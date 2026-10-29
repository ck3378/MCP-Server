
from http.server import HTTPServer, BaseHTTPRequestHandler
import json

from urllib.parse import urlparse
from datetime import datetime
from datetime import date as Date
import subprocess
import time
import sys


PROTOCOL_VERSION = "2026-07-28"

TOOLS = [
    {
        "name": "today",
        "description": "Returns today's date in the requested format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {"type": "string"}
            },
            "required": ["format"]
        }
    },
    {
        "name": "weekday",
        "description": "Returns the weekday for a given date.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "date": {"type": "string"}
            },
            "required": ["date"]
        }
    },
    {
        "name": "timer",
        "description": "Runs a timer and sends periodic updates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alarm": {"type": "integer"}
            },
            "required": ["alarm"]
        }
    },
    {
        "name": "calculator",
        "description": "Evaluates a mathematical expression using bc.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"}
            },
            "required": ["expression"]
        }
    }
]

#Tools 
def get_today(date_format):
    return datetime.now().strftime(date_format)


def get_weekday(date_string):
    given_date = Date.fromisoformat(date_string)
    return given_date.strftime("%A")


def calculate(expression):
    result = subprocess.run(
        ["bc", "-l"],
        input=expression + "\n",
        capture_output=True,
        text=True,
        check=True
    )
    return result.stdout.strip()



def run_timer(alarm):
    alarm = int(alarm)

    if alarm < 0:
        raise ValueError("Alarm duration cannot be negative")

    remaining = alarm

    while remaining > 0:
        wait_time = min(10, remaining)
        time.sleep(wait_time)
        remaining -= wait_time

        if remaining > 0:
            print(f"Timer update: {remaining} seconds remaining")

    print("Alarm!")
    return "Alarm!"


def execute_tool(tool_name, arguments):
    if tool_name == "today":
        return get_today(arguments.get("format"))

    elif tool_name == "weekday":
        return get_weekday(arguments.get("date"))

    elif tool_name == "calculator":
        return calculate(arguments.get("expression"))

    elif tool_name == "timer":
        return run_timer(arguments.get("alarm"))

    else:
        raise ValueError(f"Unknown tool: {tool_name}")




class McpServer(BaseHTTPRequestHandler):

    def send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    
    def send_sse(self, event_data):
        message = f"data: {json.dumps(event_data)}\n\n"
        self.wfile.write(message.encode("utf-8"))
        self.wfile.flush()

    
    def start_sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        
    
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        request = json.loads(self.rfile.read(length))

        method = request.get("method")
        request_id = request.get("id")
        version = self.headers.get("MCP-Protocol-Version")

        if method == "server/discover":
            params = request.get("params", {})
            metadata = params.get("_meta", {})
            discovered_version = metadata.get(
                "io.modelcontextprotocol/protocolVersion"
            )

            if discovered_version != PROTOCOL_VERSION:
                self.send_json({
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {
                        "code": -32022,
                        "message": "Unsupported or missing protocol version"
                    }
                }, 400)
                return

            response = {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "resultType": "complete",
                    "supportedVersions": [PROTOCOL_VERSION],
                    "capabilities": {
                        "tools": {
                            "listChanged": False
                        }
                    },
                    "ttlMs": 3600000,
                    "cacheScope": "public"
                }
            }
            self.send_json(response)
            return

        if version != PROTOCOL_VERSION:
            self.send_json({
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32022,
                    "message": "Unsupported or missing protocol version"
                }
            }, 400)
            return

        method_header = self.headers.get("Mcp-Method")

        if method_header is not None and method_header != method:
            self.send_json({
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32020,
                    "message": "Mcp-Method header does not match request method"
                }
            }, 400)
            return

        if method == "tools/list":
            response = {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "resultType": "complete",
                    "cacheScope": "public",
                    "ttlMs": 3600000,
                    "tools": TOOLS
                }
            }
            self.send_json(response)
            return


        elif method == "tools/call":
            params = request.get("params", {})
            tool_name = params.get("name")
            arguments = params.get("arguments", {})
            name_header = self.headers.get("Mcp-Name")

            if name_header != tool_name:
                self.send_json({
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {
                        "code": -32020,
                        "message": "Mcp-Name header does not match tool name"
                    }
                }, 400)
                return

            if tool_name == "timer":
                try:
                    alarm = int(arguments.get("alarm", 0))

                    if alarm < 0:
                        self.send_json({
                            "jsonrpc": "2.0",
                            "id": request_id,
                            "error": {
                                "code": -32602,
                                "message": "Alarm duration cannot be negative"
                            }
                        }, 400)
                        return

                    self.start_sse()
                    remaining = alarm

                    while remaining > 0:
                        wait_time = min(10, remaining)
                        time.sleep(wait_time)
                        remaining -= wait_time

                        if remaining > 0:
                            self.send_sse({
                                "jsonrpc": "2.0",
                                "method": "notifications/progress",
                                "params": {"remaining": remaining}
                            })

                    self.send_sse({
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "result": {
                            "resultType": "complete",
                            "ttlMs": 3600000,
                            "content": [
                                {
                                    "type": "text",
                                    "text": "Alarm!"
                                }
                            ]
                        }
                    })

                except Exception as error:
                    print(f"Timer error: {error}")
                return

            if tool_name not in [tool["name"] for tool in TOOLS]:
                self.send_json({
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {
                        "code": -32602,
                        "message": f"Unknown tool: {tool_name}"
                    }
                }, 404)
                return

            try:
                result = execute_tool(tool_name, arguments)

                response = {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": {
                        "resultType": "complete",
                        "ttlMs": 3600000,
                        "content": [
                            {
                                "type": "text",
                                "text": str(result)
                            }
                        ]
                    }
                }
                self.send_json(response)

            except Exception as error:
                self.send_json({
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {
                        "code": -32602,
                        "message": str(error)
                    }
                }, 400)

        else:
            self.send_json({
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32601,
                    "message": "Method not found"
                }
            }, 404)




    def log_message(self, format, *args):
        print(f"{self.address_string()} - {format % args}")


port = int(sys.argv[1]) if len(sys.argv) > 1 else 10041

server = HTTPServer(("0.0.0.0", port), McpServer)
print(f"Server listening on port {port}")
server.serve_forever()
