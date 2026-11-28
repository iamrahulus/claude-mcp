"""Create a low level JSON RPC based MCP client for Server.py"""
import asyncio

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

class MCPClient:
    """A low level JSON RPC based MCP client for Server.py"""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader = reader
        self.writer = writer

    async def initialize(self, env: Optional[Dict[str, str]] = None) -> None:
        """Send an initialize request to the server."""
        params = {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {
                    "name": "wire-demo",
                    "version": "0.1.0",
                },
        }

        response = await self.send_request("initialize", params)
        print(f"Received response: {response}")
        if "error" in response:
            raise RuntimeError(f"Failed to initialize: {response['error']}")
        
        await self.send_request("notifications/initialized", {})
        tools_list = await self.send_request("tools/list", {})
        print(f"Received response: {tools_list}")
        tools = tools_list['result']['tools']
        for tool in tools:
            print(f"Tool: {tool['name']}")
            if (tool['name'] == 'geocode_city'):
                print(f"Invoking tool: {tool['name']}")
                result = await self.send_request("tools/call", {
                    "name": tool['name'],
                    "arguments": {
                        "city": "Melbourne",
                    },
                })
                print(f"Received response: {result}")

    def get_tool_by_name(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """Get a tool by name."""
        request = {
            "jsonrpc": "2.0",
            "method": "tools/list",
            "params": {},
            "id": os.urandom(8).hex(),
        }
        print(f"Sending request: {request}")
        self.writer.write((json.dumps(request) + "\n").encode())
        asyncio.run(self.writer.drain())
        while True:
            line = asyncio.run(self.reader.readline())
            if not line:
                raise ConnectionError("Connection closed by server")
            response = json.loads(line.decode())
            if response.get("id") == request["id"]:
                tools = response['result']['tools']
                for tool in tools:
                    if tool['name'] == tool_name:
                        return tool
                return None
    def invoke_tool(self, tool_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Invoke a tool on the server."""
        request = {
            "jsonrpc": "2.0",
            "method": "tools/invoke",
            "params": {
                "toolId": tool_id,
                "params": params,
            },
            "id": os.urandom(8).hex(),
        }
        print(f"Sending request: {request}")
        self.writer.write((json.dumps(request) + "\n").encode())
        asyncio.run(self.writer.drain())
        while True:
            line = asyncio.run(self.reader.readline())
            if not line:
                raise ConnectionError("Connection closed by server")
            response = json.loads(line.decode())
            if response.get("id") == request["id"]:
                return response


            
    async def send_request(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        request_id = os.urandom(8).hex()
        request = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
        }
        if request_id is not None:
            request["id"] = request_id
        print(f"Sending request: {request}")
        self.writer.write((json.dumps(request) + "\n").encode())
        await self.writer.drain()
        if method == "notifications/initialized":
            return {}
        while True:
            line = await self.reader.readline()
            if not line:
                raise ConnectionError("Connection closed by server")
            response = json.loads(line.decode())
            if response.get("id") == request_id:
                return response

if __name__ == "__main__":
    async def main():
        """Run server.py
            Launch server.py with WEATHER_MODE=mock, connect to it over stdio, list tools, and call one.
        """
        env = os.environ.copy()
        env["WEATHER_MODE"] = "mock"
        popen = subprocess.Popen([sys.executable, Path(__file__).parent / "server.py"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
        print(f"Started server.py with PID {popen.pid}")

        # popen.wait()  # Wait for the server to start
        # print(f"Server exited with code {popen.returncode}")
        reader = asyncio.StreamReader()
        reader_protocol = asyncio.StreamReaderProtocol(reader)
        loop = asyncio.get_event_loop()
        # await loop.run_until_complete(loop.connect_read_pipe(lambda: reader_protocol, popen.stdout))
        # write_transport, writer_protocol = loop.run_until_complete(loop.connect_write_pipe(asyncio.streams.FlowControlMixin, popen.stdin))
        
        await loop.connect_read_pipe(lambda: reader_protocol, popen.stdout)
        write_transport, writer_protocol = await loop.connect_write_pipe(
            asyncio.streams.FlowControlMixin, popen.stdin
        )

        get_running_loop = asyncio.get_running_loop
        loop = get_running_loop()
        loop.set_debug(True)
        writer = asyncio.StreamWriter(write_transport, writer_protocol, reader, loop)
        # reader, writer =  asyncio.open_connection("localhost", 8080)
        client = MCPClient(reader, writer)
        await client.initialize()

        # Cleanly close stdin when finished so the server knows to exit gracefully
        writer.close()
        await loop.run_in_executor(None, popen.wait)
        # popen.wait()  # Wait for the server to exit
    asyncio.run(main())