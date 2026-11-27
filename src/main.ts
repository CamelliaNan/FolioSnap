import "./styles/paper.css";
import { renderMainView } from "./views/mainView";
import { renderBorderView, renderMiniBarView } from "./views/monitorViews";
import { renderReviewView, renderScrollReviewView } from "./views/reviewViews";
import { renderSelectorView } from "./views/selectorView";

async function bootstrap() {
  const root = document.getElementById("app")!;
  const hash = window.location.hash || "#main";
  const [route, queryStr] = hash.split("?");
  const params = new URLSearchParams(queryStr || "");

  switch (route) {
    case "#selector": {
      const id = Number(params.get("id") || "0");
      await renderSelectorView(root, id);
      break;
    }
    case "#border":
      await renderBorderView(root);
      break;
    case "#minibar": {
      const mode = params.get("mode") === "scroll" ? "scroll" : "page";
      await renderMiniBarView(root, mode);
      break;
    }
    case "#review":
      await renderReviewView(root);
      break;
    case "#scroll-review":
      await renderScrollReviewView(root);
      break;
    default:
      await renderMainView(root);
      break;
  }
}

void bootstrap();
