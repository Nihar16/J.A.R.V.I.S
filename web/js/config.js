/* Jarvis UI settings. Edit these, then reload the page.
 * apiUrl:   where chat messages go. "api/chat" is Jarvis itself when the page is
 *           served by `python webserver.py` (or by Docker, which forwards
 *           /api to it). If something else serves it, like VS Code's Live
 *           Server, the page looks for Jarvis on port 8000 of the same
 *           computer. Leave empty for demo replies with no backend.
 * apiToken: optional bearer token sent as "Authorization: Bearer <token>".
 *           Anything here is visible to anyone who can load the page,
 *           so only use it on a private network.
 * ttsUrl:   the Piper voice server. "tts" works with the Docker setup (nginx
 *           forwards /tts to it). Without Docker use "http://localhost:5000".
 *           Leave empty to use only the browser's own voices.
 */
window.JARVIS_CONFIG = {
  apiUrl: "api/chat",
  apiToken: "",
  ttsUrl: "tts"
};
