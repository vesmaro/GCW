// Minimal MCP-style HTTP server template (Node.js). Adapt and secure before use.
const http = require('http');
const port = process.env.PORT || 3001;

const server = http.createServer(async (req, res) => {
  if (req.method === 'POST' && req.url === '/list-users') {
    // Example: return a static list — replace with DB call
    const payload = JSON.stringify({ users: [{ id: 1, name: 'Alice' }] });
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(payload);
    return;
  }
  res.writeHead(404);
  res.end();
});

server.listen(port, () => console.log(`MCP template server listening ${port}`));
