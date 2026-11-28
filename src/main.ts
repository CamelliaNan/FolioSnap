import "./styles/paper.css";
import { renderMainView } from "./views/mainView";
import { renderBorderView, renderMiniBarView } from "./views/monitorViews";
import { renderReviewView, renderScrollReviewView } from "./views/reviewViews";
import { renderSelectorView } from "./views/selectorView";

async function bootstrap() {
  const root = document.getElementById("app")!;
  const searchParams = new URLSearchParams(window.location.search);
  const viewParam = searchParams.get("view");

  // Support both ?view=... (Windows WebView2 safe) and #... fallback
  const hash = window.location.hash || "";
  const [hashRoute, hashQuery] = hash.split("?");
  const params = viewParam ? searchParams : new URLSearchParams(hashQuery || "");
  const route = viewParam || hashRoute.replace(/^#/, "") || "main";

  switch (route) {
    case "selector": {
      const id = Number(params.get("id") || "0");
      await renderSelectorView(root, id);
      break;
    }
    case "border":
      await renderBorderView(root);
      break;
    case "minibar": {
      const mode = params.get("mode") === "scroll" ? "scroll" : "page";
      const rawLayout = params.get("layout");
      const layout = rawLayout === "v" || rawLayout === "mini" ? rawLayout : "h";
      await renderMiniBarView(root, mode, layout);
      break;
    }
    case "review":
      await renderReviewView(root);
      break;
    case "scroll-review":
      await renderScrollReviewView(root);
      break;
    default:
      await renderMainView(root);
      break;
  }
}

void bootstrap();
