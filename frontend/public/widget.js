/*
 * AI Support Copilot: website chat widget (M48).
 *
 * Paste on any page, just before </body>:
 *   <script src="https://<your-copilot-domain>/widget.js"
 *           data-assistant-id="..." data-key="pk_..." data-color="#0d9488" defer></script>
 *
 * Shows a round chat button in the corner; pressing it opens the assistant's chat
 * (the /embed page) in a panel. Everything lives in a Shadow DOM, so the website's CSS
 * can't break the widget and the widget's CSS can't touch the website.
 */
(function () {
  "use strict";

  var script = document.currentScript;
  if (!script || window.__supportCopilotWidget) return; // loaded twice: keep the first
  window.__supportCopilotWidget = true;

  var assistantId = script.getAttribute("data-assistant-id");
  var key = script.getAttribute("data-key");
  if (!assistantId || !key) {
    console.warn("[Support Copilot] The widget needs data-assistant-id and data-key.");
    return;
  }
  var color = script.getAttribute("data-color") || "";
  if (!/^#[0-9a-f]{6}$/i.test(color)) color = "#0d9488";
  var side = script.getAttribute("data-position") === "left" ? "left" : "right";

  var base = new URL(script.src, window.location.href).origin; // where widget.js comes from
  var chatUrl =
    base + "/embed/" + encodeURIComponent(assistantId) + "?key=" + encodeURIComponent(key);

  // Black or white icon on the brand colour, whichever reads better (WCAG luminance)
  function textOn(hex) {
    var channels = [1, 3, 5].map(function (i) {
      var c = parseInt(hex.slice(i, i + 2), 16) / 255;
      return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    });
    var luminance = 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
    return 1.05 / (luminance + 0.05) >= (luminance + 0.05) / 0.0601 ? "#ffffff" : "#18181b";
  }

  var CHAT_ICON =
    '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/></svg>';
  var CLOSE_ICON =
    '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>';

  var host = document.createElement("div");
  host.setAttribute("data-support-copilot", "");
  host.style.cssText =
    "position:fixed;bottom:20px;" + side + ":20px;z-index:2147483000;width:0;height:0;";
  var root = host.attachShadow({ mode: "open" });

  root.innerHTML =
    "<style>" +
    ":host{all:initial}" +
    ".bubble{position:absolute;bottom:0;" + side + ":0;width:56px;height:56px;border:0;border-radius:50%;" +
    "display:flex;align-items:center;justify-content:center;cursor:pointer;" +
    "background:" + color + ";color:" + textOn(color) + ";" +
    "box-shadow:0 6px 20px rgba(0,0,0,.22);transition:transform .15s ease}" +
    ".bubble:hover{transform:scale(1.06)}" +
    ".bubble:focus-visible{outline:3px solid " + color + ";outline-offset:3px}" +
    ".panel{position:absolute;bottom:72px;" + side + ":0;width:380px;" +
    "height:min(600px,calc(100vh - 112px));border-radius:16px;overflow:hidden;background:#fff;" +
    "box-shadow:0 16px 48px rgba(0,0,0,.2);opacity:0;transform:translateY(8px);" +
    "transition:opacity .16s ease,transform .16s ease}" +
    ".panel.open{opacity:1;transform:none}" +
    ".panel[hidden]{display:none}" +
    "iframe{display:block;width:100%;height:100%;border:0}" +
    // Phones: the chat fills the screen and has its own close button, so the bubble hides
    "@media (max-width:480px){.panel{position:fixed;inset:0;width:auto;height:auto;border-radius:0}" +
    ".panel.open~.bubble{display:none}}" +
    "@media (prefers-reduced-motion:reduce){.bubble,.panel{transition:none}}" +
    "</style>" +
    '<div class="panel" hidden></div>' +
    '<button type="button" class="bubble" aria-label="Open chat" aria-expanded="false">' +
    CHAT_ICON +
    "</button>";

  var panel = root.querySelector(".panel");
  var button = root.querySelector(".bubble");
  var iframe = null;
  var isOpen = false;

  function open() {
    if (!iframe) {
      // Created on first open: websites don't pay for the chat until a visitor wants it
      iframe = document.createElement("iframe");
      iframe.src = chatUrl;
      iframe.title = "Support chat";
      iframe.setAttribute("allow", "clipboard-write");
      panel.appendChild(iframe);
    }
    isOpen = true;
    panel.hidden = false;
    requestAnimationFrame(function () {
      panel.classList.add("open");
    });
    button.setAttribute("aria-expanded", "true");
    button.setAttribute("aria-label", "Close chat");
    button.innerHTML = CLOSE_ICON;
    iframe.focus();
  }

  function close() {
    isOpen = false;
    panel.classList.remove("open");
    panel.hidden = true;
    button.setAttribute("aria-expanded", "false");
    button.setAttribute("aria-label", "Open chat");
    button.innerHTML = CHAT_ICON;
    button.focus();
  }

  button.addEventListener("click", function () {
    if (isOpen) close();
    else open();
  });

  // The chat's own close button (needed on phones, where the panel covers the screen)
  window.addEventListener("message", function (event) {
    if (event.origin !== base || !event.data) return; // only from our chat iframe
    if (event.data.type === "support-copilot:close" && isOpen) close();
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && isOpen) close();
  });

  if (document.body) document.body.appendChild(host);
  else document.addEventListener("DOMContentLoaded", function () {
    document.body.appendChild(host);
  });
})();
