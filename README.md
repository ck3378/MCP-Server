Custom MCP Server

A custom Model Context Protocol (MCP) server implemented in Python using the built-in http.server module and Streamable HTTP transport, without using an MCP library.

Features

This server exposes four tools:

today — Returns the current date formatted according to a supplied Python strftime format.

weekday — Returns the weekday for a given date.

timer — Runs a timer, sends periodic updates every 10 seconds, and signals when the timer finishes.

calculator — Evaluates mathematical expressions using the bc command-line calculator.

The server also handles MCP tool discovery and returns an error for unknown tools.

Requirements

Python 3

bc command-line utility

Node.js and npm/npx (for testing with MCP Inspector)
