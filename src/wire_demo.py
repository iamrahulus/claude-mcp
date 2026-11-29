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
        
        

    async def get_tool_by_name(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """Get a tool by name."""
        request = {
            "jsonrpc": "2.0",
            "method": "tools/list",
            "params": {},
            "id": os.urandom(8).hex(),
        }
        print(f"Sending request: {request}")
        response = await self.send_request("tools/list", request)
        print(f"Received response: {response}")
        results = response.get("result", [])
        if 'tools' in results:
            results = results['tools']
        print(f"Tools available: {results}")
        for tool in results:
            if tool.get("name") == tool_name:
                return tool
        if "error" in response:
            raise RuntimeError(f"Failed to get tool by name {tool_name}: {response['error']}")
        return None
    
    async def invoke_tool(self, tool_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Invoke a tool on the server."""
        params = { 
            
                "name": tool_name,
                "arguments": params
            }


        response = await self.send_request("tools/call", params)
        print(f"Received response: {response}")
        if "error" in response:
            raise RuntimeError(f"Failed to call tool {tool_name}: {response['error']}")
        return response.get("result", {})
    
    async def send_notification(self, method: str, params: Dict[str, Any]) -> None:
        notification = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
        }
        print(f"Sending notification: {notification}")
        self.writer.write((json.dumps(notification) + "\n").encode())
        await self.writer.drain()
        return

            
    async def send_request(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        request_id = os.urandom(8).hex()
        request = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
        }
        if method != "notifications/initialized":
            request["id"] = request_id
        print(f"Sending request: {request}")
        self.writer.write((json.dumps(request) + "\n").encode())
        await self.writer.drain()

        while True:
            line = await self.reader.readline()
            print(f"Received line: {line}")
            if not line:
                raise ConnectionError("Connection closed by server")
            response = json.loads(line.decode())
            if response.get("id") == request_id:
                return response

    async def call_geocode_city(self, city: str) -> Dict[str, Any]:
        """Call the geocode_city tool on the server."""
        tool = await self.get_tool_by_name("geocode_city")
        if not tool:
            raise ValueError("Tool 'geocode_city' not found")
        tool_name = tool["name"]
        params = {"city": city}
        response = await self.invoke_tool(tool_name, params)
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
        writer = asyncio.StreamWriter(write_transport, writer_protocol, reader, loop)
        # reader, writer =  asyncio.open_connection("localhost", 8080)
        client = MCPClient(reader, writer)
        await client.initialize()
        await client.send_notification("notifications/initialized", {})
        
        await client.call_geocode_city("Melbourne")
        
        # Cleanly close stdin when finished so the server knows to exit gracefully
        writer.close()
        await loop.run_in_executor(None, popen.wait)
        # popen.wait()  # Wait for the server to exit
    asyncio.run(main())