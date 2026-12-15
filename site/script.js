const http = require("node:http");
const { readFile } = require("node:fs/promises");
const path = require("node:path");

const port = Number(process.env.PORT || 3000);
const apiKey = process.env.OPENAI_API_KEY;
const model = process.env.OPENAI_MODEL || "gpt-4o-mini";
const indexPath = path.join(__dirname, "index.html");
const maxBodyBytes = 1_000_000;

function sendJson(response, status, body) {
  response.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store"
  });
  response.end(JSON.stringify(body));
}

async function readJsonBody(request) {
  const chunks = [];
  let bytes = 0;

  for await (const chunk of request) {
    bytes += chunk.length;
    if (bytes > maxBodyBytes) {
      const error = new Error("Request body is too large.");
      error.status = 413;
      throw error;
    }
    chunks.push(chunk);
  }

  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8"));
  } catch {
    const error = new Error("Request body must be valid JSON.");
    error.status = 400;
    throw error;
  }
}

const server = http.createServer(async (request, response) => {
  const url = new URL(request.url, `http://${request.headers.host || "localhost"}`);

  if (request.method === "GET" && url.pathname === "/") {
    try {
      const html = await readFile(indexPath);
      response.writeHead(200, {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-store"
      });
      response.end(html);
    } catch (error) {
      console.error("Could not read index.html:", error);
      sendJson(response, 500, { error: "The chat page could not be loaded." });
    }
    return;
  }

  if (url.pathname !== "/api/chat") {
    sendJson(response, 404, { error: "Not found." });
    return;
  }
  if (request.method !== "POST") {
    response.setHeader("Allow", "POST");
    sendJson(response, 405, { error: "Use POST for chat messages." });
    return;
  }
  if (!apiKey) {
    sendJson(response, 503, { error: "The server needs an OPENAI_API_KEY environment variable." });
    return;
  }

  try {
    const body = await readJsonBody(request);
    const messages = body?.messages;
    if (
      !Array.isArray(messages) ||
      messages.length === 0 ||
      messages.length > 50 ||
      messages.some((message) =>
        !message ||
        !["user", "assistant"].includes(message.role) ||
        typeof message.content !== "string" ||
        message.content.length > 20_000
      )
    ) {
      sendJson(response, 400, { error: "Provide up to 50 valid user/assistant messages." });
      return;
    }

    const upstream = await fetch("https://api.openai.com/v1/chat/completions", {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${apiKey}`,
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        model,
        messages: [
          {
            role: "system",
            content: "You are Aven, a thoughtful and helpful AI assistant. Be clear, practical, and warm."
          },
          ...messages
        ]
      })
    });

    if (!upstream.ok) {
      console.error(`OpenAI API returned HTTP ${upstream.status}.`);
      sendJson(response, 502, { error: "The AI service could not complete that request." });
      return;
    }

    const result = await upstream.json();
    const reply = result.choices?.[0]?.message?.content;
    if (typeof reply !== "string" || !reply.trim()) {
      console.error("OpenAI API response did not contain a reply.");
      sendJson(response, 502, { error: "The AI service returned an empty reply." });
      return;
    }
    sendJson(response, 200, { reply });
  } catch (error) {
    if (error.status) {
      sendJson(response, error.status, { error: error.message });
      return;
    }
    console.error("Chat request failed:", error);
    sendJson(response, 500, { error: "The chat request failed. Please try again." });
  }
});

server.listen(port, () => {
  console.log(`Aven Chat is running at http://localhost:${port}`);
});
