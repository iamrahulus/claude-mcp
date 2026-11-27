"""Create a low level JSON RPC based MCP client for Server.py"""
import asyncio

import json
import os
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

class MCPClient:
    """A low level JSON RPC based MCP client for Server.py"""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader = reader
        self.writer = writer

    def initialize(self, env: Optional[Dict[str, str]] = None) -> None:
        """Send an initialize request to the server."""
        params = {"env": env or {}}
        response = asyncio.run(self.send_request("initialize", params))
        if "error" in response:
            raise RuntimeError(f"Failed to initialize: {response['error']}")



    async def send_request(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        request_id = os.urandom(8).hex()
        request = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
            "id": request_id,
        }
        self.writer.write((json.dumps(request) + "\n").encode())
        await self.writer.drain()

        while True:
            line = await self.reader.readline()
            if not line:
                raise ConnectionError("Connection closed by server")
            response = json.loads(line.decode())
            if response.get("id") == request_id:
                return response

if __name__ == "__main__":
        """Run server.py
            Launch server.py with WEATHER_MODE=mock, connect to it over stdio, list tools, and call one.
        """
        env = os.environ.copy()
        env["WEATHER_MODE"] = "mock"
        popen = subprocess.Popen([sys.executable, "src/server.py"], env=env)
        print(f"Started server.py with PID {popen.pid}")
        popen.wait()  # Wait for the server to start
        print(f"Server exited with code {popen.returncode}")
        reader = asyncio.StreamReader()
        protocol = asyncio.StreamReaderProtocol(reader)
        loop = asyncio.get_event_loop()
        transport, _ = loop.run_until_complete(loop.connect_read_pipe(lambda: protocol, popen.stdout))
        writer = asyncio.StreamWriter(transport, protocol, reader, loop)
        # reader, writer =  asyncio.open_connection("localhost", 8080)
        client = MCPClient(reader, writer)
        client.initialize()