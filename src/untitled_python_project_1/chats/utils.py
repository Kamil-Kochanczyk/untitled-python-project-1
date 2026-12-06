def get_html_frontend() -> str:
    return """
    <!DOCTYPE html>
    <html lang="en">
        <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <title>WebSocket chat test client</title>
            <style>
                body { font-family: sans-serif; margin: 2rem auto; max-width: 48rem; padding: 0 1rem; }
                label { display: block; margin: 1rem 0 0.25rem; }
                input { box-sizing: border-box; padding: 0.5rem; width: 100%; }
                button { margin: 1rem 0.5rem 0 0; padding: 0.5rem 0.75rem; }
                #messages { border: 1px solid #bbb; min-height: 8rem; padding: 0.75rem 2rem; }
                #status { font-weight: bold; }
            </style>
        </head>
        <body>
            <h1>WebSocket chat test client</h1>
            <p>
                Get a short-lived token from <code>GET /auth/ws-token</code> using an
                authenticated API client, then paste it below. Enter a chat ID that you
                belong to.
            </p>
            <label for="token">WebSocket token</label>
            <input id="token" type="password" autocomplete="off">
            <label for="chatId">Chat ID</label>
            <input id="chatId" autocomplete="off">
            <button id="connectButton" type="button">Connect</button>
            <button id="disconnectButton" type="button">Disconnect</button>
            <p id="status">Disconnected</p>
            <form id="messageForm">
                <label for="messageText">Message</label>
                <input id="messageText" maxlength="3000" autocomplete="off">
                <button type="submit">Send message</button>
            </form>
            <h2>Events</h2>
            <ul id="messages"></ul>
            <script>
                let socket = null;
                let currentUid = null;

                function logEvent(value) {
                    const item = document.createElement("li");
                    item.textContent = typeof value === "string" ? value : JSON.stringify(value);
                    document.getElementById("messages").appendChild(item);
                }

                function getTokenSubject(token) {
                    const parts = token.split(".");
                    if (parts.length !== 3) {
                        throw new Error("The token is not a JWT.");
                    }
                    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
                    const padded = base64 + "=".repeat((4 - base64.length % 4) % 4);
                    const subject = JSON.parse(atob(padded)).sub;
                    if (typeof subject !== "string") {
                        throw new Error("The token does not contain a user ID.");
                    }
                    return subject;
                }

                document.getElementById("connectButton").addEventListener("click", () => {
                    const token = document.getElementById("token").value.trim();
                    if (!token) {
                        logEvent("Enter a WebSocket token first.");
                        return;
                    }
                    if (socket && socket.readyState !== WebSocket.CLOSED) {
                        socket.close();
                    }

                    try {
                        currentUid = getTokenSubject(token);
                    } catch (error) {
                        logEvent(error.message);
                        return;
                    }

                    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
                    const url = `${protocol}//${location.host}/chats/ws/users?token=${encodeURIComponent(token)}`;
                    socket = new WebSocket(url);
                    socket.addEventListener("open", () => {
                        document.getElementById("status").textContent = "Connected";
                        logEvent("WebSocket connected.");
                    });
                    socket.addEventListener("message", (event) => {
                        try {
                            logEvent(JSON.parse(event.data));
                        } catch {
                            logEvent(event.data);
                        }
                    });
                    socket.addEventListener("error", () => logEvent("WebSocket error."));
                    socket.addEventListener("close", (event) => {
                        document.getElementById("status").textContent = "Disconnected";
                        logEvent(`WebSocket closed (${event.code}): ${event.reason || "no reason"}`);
                    });
                    document.getElementById("status").textContent = "Connecting...";
                });

                document.getElementById("disconnectButton").addEventListener("click", () => {
                    if (socket) {
                        socket.close();
                    }
                });

                document.getElementById("messageForm").addEventListener("submit", (event) => {
                    event.preventDefault();
                    if (!socket || socket.readyState !== WebSocket.OPEN) {
                        logEvent("Connect before sending a message.");
                        return;
                    }

                    const chatId = document.getElementById("chatId").value.trim();
                    const content = document.getElementById("messageText").value.trim();
                    if (!chatId || !content) {
                        logEvent("Enter both a chat ID and a message.");
                        return;
                    }

                    socket.send(JSON.stringify({
                        message: {
                            kind: "chat_message_create_in",
                            payload: { cid: chatId, uid: currentUid, content: content }
                        }
                    }));
                    document.getElementById("messageText").value = "";
                });
            </script>
        </body>
    </html>
    """
