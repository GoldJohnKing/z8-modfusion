import { render } from "preact";
import "./app.css";
import { App } from "./App";

if (navigator.userAgent.includes("Windows")) {
  document.documentElement.classList.add("webview2");
}

render(<App />, document.getElementById("app")!);
